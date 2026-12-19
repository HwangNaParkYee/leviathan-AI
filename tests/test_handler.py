import json
import unittest

from leviathan_ai.errors import AiApiError
from leviathan_ai.handler import parse_request, process_record, run_generation
from tests.fakes import ENVIRONMENT, OUTLINE, VALID, FakeAiClient, FakeSqsClient

QUEUE_URL = "https://sqs.example.invalid/result"


def record(body):
    return {"messageId": "m-1", "body": body if isinstance(body, str) else json.dumps(body)}


class ProcessRecordTest(unittest.TestCase):

    def test_sends_completed_result(self):
        sqs = FakeSqsClient()
        ai = FakeAiClient([VALID, OUTLINE, ENVIRONMENT])

        process_record(record({"taskId": 7, "prompt": "파일 이동 문제", "level": 2}), ai, sqs, QUEUE_URL)

        queue_url, result = sqs.sent[0]
        self.assertEqual(QUEUE_URL, queue_url)
        self.assertEqual(7, result["taskId"])
        self.assertEqual("COMPLETED", result["status"])
        self.assertEqual({"taskId", "status", "title", "question", "hint", "level", "dockerfile", "verifyScript", "solutionScript"},
                         set(result))

    def test_sends_failed_result_for_invalid_topic(self):
        sqs = FakeSqsClient()

        process_record(record({"taskId": 7, "prompt": "오늘 날씨", "level": 2}),
                       FakeAiClient([{"valid": False}]), sqs, QUEUE_URL)

        result = sqs.sent[0][1]
        self.assertEqual("FAILED", result["status"])
        self.assertEqual("INVALID_PROMPT", result["errorType"])

    def test_sends_failed_result_for_api_error(self):
        sqs = FakeSqsClient()

        process_record(record({"taskId": 7, "prompt": "파일 이동 문제", "level": 2}),
                       FakeAiClient([AiApiError("HTTP 503", retryable=True)]), sqs, QUEUE_URL)

        self.assertEqual("AI_API_ERROR", sqs.sent[0][1]["errorType"])

    def test_unexpected_error_is_reported_without_details(self):
        result = run_generation(FakeAiClient([RuntimeError("secret detail")]),
                                {"taskId": 7, "prompt": "파일 이동 문제", "level": 2})

        self.assertEqual("UNKNOWN_ERROR", result["errorType"])
        self.assertNotIn("secret detail", json.dumps(result))

    def test_drops_unreadable_request(self):
        for body in ["not json", "[]", json.dumps({"prompt": "no task id"})]:
            sqs = FakeSqsClient()
            with self.subTest(body=body):
                process_record(record(body), FakeAiClient([]), sqs, QUEUE_URL)
                self.assertEqual([], sqs.sent)

    def test_propagates_result_send_failure_so_sqs_retries(self):
        sqs = FakeSqsClient(error=RuntimeError("sqs down"))

        with self.assertRaises(RuntimeError):
            process_record(record({"taskId": 7, "prompt": "파일 이동 문제", "level": 2}),
                           FakeAiClient([VALID, OUTLINE, ENVIRONMENT]), sqs, QUEUE_URL)

    def test_parse_request_reads_task_id(self):
        self.assertEqual(7, parse_request(record({"taskId": 7, "prompt": "p", "level": 1}))["taskId"])
        self.assertIsNone(parse_request({}))


if __name__ == "__main__":
    unittest.main()
