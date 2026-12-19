import io
import json
import unittest
import urllib.error

from leviathan_ai.errors import AiApiError, InvalidAiResponseError
from leviathan_ai.openai_client import OpenAiClient, extract_text, parse_json
from leviathan_ai.prompts import ENVIRONMENT_SCHEMA, FILTER_SCHEMA, OUTLINE_SCHEMA


class FakeResponse:

    def __init__(self, body):
        self._body = body

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def response_body(text, status="completed"):
    return json.dumps({
        "status": status,
        "output": [
            {"type": "reasoning", "summary": []},
            {"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": text}]},
        ],
    }).encode("utf-8")


def http_error(code):
    return urllib.error.HTTPError("https://example.invalid", code, "error", {}, io.BytesIO(b""))


class FakeOpener:

    def __init__(self, outcomes):
        self._outcomes = list(outcomes)
        self.requests = []

    def __call__(self, request, timeout):
        self.requests.append(request)
        outcome = self._outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return FakeResponse(outcome)


class OpenAiClientTest(unittest.TestCase):

    def client(self, opener):
        return OpenAiClient("test-key", "test-model", opener=opener, sleep=lambda seconds: None)

    def generate(self, opener):
        return self.client(opener).generate_json("instructions", "user text", "topic_filter", FILTER_SCHEMA)

    def test_builds_responses_request_with_strict_schema(self):
        opener = FakeOpener([response_body('{"valid": true}')])

        result = self.generate(opener)

        request = opener.requests[0]
        body = json.loads(request.data)
        self.assertEqual({"valid": True}, result)
        self.assertEqual("https://api.openai.com/v1/responses", request.full_url)
        self.assertEqual("Bearer test-key", request.get_header("Authorization"))
        self.assertEqual("test-model", body["model"])
        self.assertFalse(body["store"])
        self.assertEqual([{"role": "system", "content": "instructions"}, {"role": "user", "content": "user text"}],
                         body["input"])
        self.assertEqual({"type": "json_schema", "name": "topic_filter", "schema": FILTER_SCHEMA, "strict": True},
                         body["text"]["format"])

    def test_retries_retryable_status_then_succeeds(self):
        opener = FakeOpener([http_error(503), http_error(429), response_body('{"valid": true}')])

        self.assertEqual({"valid": True}, self.generate(opener))
        self.assertEqual(3, len(opener.requests))

    def test_gives_up_after_max_attempts(self):
        opener = FakeOpener([http_error(503), http_error(503), http_error(503)])

        with self.assertRaises(AiApiError):
            self.generate(opener)
        self.assertEqual(3, len(opener.requests))

    def test_does_not_retry_auth_or_bad_request(self):
        for code in [400, 401, 403, 404]:
            opener = FakeOpener([http_error(code)])
            with self.subTest(code=code):
                with self.assertRaises(AiApiError) as raised:
                    self.generate(opener)
                self.assertFalse(raised.exception.retryable)
                self.assertEqual(1, len(opener.requests))

    def test_network_failure_is_retryable(self):
        opener = FakeOpener([urllib.error.URLError("down"), response_body('{"valid": false}')])

        self.assertEqual({"valid": False}, self.generate(opener))

    def test_error_message_never_contains_the_key(self):
        opener = FakeOpener([http_error(401)])

        with self.assertRaises(AiApiError) as raised:
            self.generate(opener)
        self.assertNotIn("test-key", raised.exception.message)


class ParsingTest(unittest.TestCase):

    def test_extract_text_reads_message_output(self):
        self.assertEqual('{"a": 1}', extract_text(json.loads(response_body('{"a": 1}'))))

    def test_extract_text_rejects_refusal_incomplete_and_empty(self):
        refusal = {"status": "completed", "output": [{"type": "message", "content": [{"type": "refusal", "refusal": "no"}]}]}
        for payload in [refusal, json.loads(response_body('{"a": 1}', status="incomplete")), {"status": "completed"},
                        {"status": "completed", "output": []}, json.loads(response_body("   ")), []]:
            with self.subTest(payload=payload):
                with self.assertRaises(InvalidAiResponseError):
                    extract_text(payload)

    def test_parse_json_requires_object(self):
        self.assertEqual({"a": 1}, parse_json('{"a": 1}'))
        for text in ["[1, 2]", "not json", '"text"']:
            with self.subTest(text=text):
                with self.assertRaises(InvalidAiResponseError):
                    parse_json(text)


class SchemaTest(unittest.TestCase):

    def test_schemas_meet_strict_mode_requirements(self):
        for schema in [FILTER_SCHEMA, OUTLINE_SCHEMA, ENVIRONMENT_SCHEMA]:
            with self.subTest(schema=schema):
                self.assertEqual("object", schema["type"])
                self.assertFalse(schema["additionalProperties"])
                self.assertEqual(sorted(schema["properties"]), sorted(schema["required"]))


if __name__ == "__main__":
    unittest.main()
