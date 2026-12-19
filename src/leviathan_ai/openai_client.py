import json
import time
import urllib.error
import urllib.request

from leviathan_ai.errors import AiApiError, InvalidAiResponseError

RESPONSES_URL = "https://api.openai.com/v1/responses"
RETRYABLE_STATUS = {408, 409, 429, 500, 502, 503, 504}


class OpenAiClient:

    def __init__(self, api_key, model, timeout=60, max_attempts=3, backoff_seconds=1.5, opener=None, sleep=time.sleep):
        self._api_key = api_key
        self._model = model
        self._timeout = timeout
        self._max_attempts = max_attempts
        self._backoff_seconds = backoff_seconds
        self._opener = opener or urllib.request.urlopen
        self._sleep = sleep

    def generate_json(self, instructions, user_input, schema_name, schema):
        payload = self._request_with_retry(build_request(self._model, instructions, user_input, schema_name, schema))
        return parse_json(extract_text(payload))

    def _request_with_retry(self, body):
        for attempt in range(1, self._max_attempts + 1):
            try:
                return self._request(body)
            except AiApiError as e:
                if not e.retryable or attempt == self._max_attempts:
                    raise
                self._sleep(self._backoff_seconds * attempt)

    def _request(self, body):
        request = urllib.request.Request(
            RESPONSES_URL,
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self._api_key}"},
            method="POST",
        )

        try:
            with self._opener(request, timeout=self._timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            raise AiApiError(f"OpenAI API returned HTTP {e.code}", retryable=e.code in RETRYABLE_STATUS) from e
        except (urllib.error.URLError, TimeoutError) as e:
            raise AiApiError("OpenAI API is unreachable", retryable=True) from e
        except ValueError as e:
            raise AiApiError("OpenAI API returned a non-JSON body", retryable=True) from e


def build_request(model, instructions, user_input, schema_name, schema):
    return {
        "model": model,
        "store": False,
        "input": [
            {"role": "system", "content": instructions},
            {"role": "user", "content": user_input},
        ],
        "text": {"format": {"type": "json_schema", "name": schema_name, "schema": schema, "strict": True}},
    }


def extract_text(payload):
    if not isinstance(payload, dict):
        raise InvalidAiResponseError("OpenAI response is not an object")
    if payload.get("status") not in (None, "completed"):
        raise InvalidAiResponseError(f"OpenAI response status is {payload.get('status')}")

    texts = []
    for item in payload.get("output") or []:
        if not isinstance(item, dict) or item.get("type") != "message":
            continue
        for part in item.get("content") or []:
            if not isinstance(part, dict):
                continue
            if part.get("type") == "refusal":
                raise InvalidAiResponseError("OpenAI refused the request")
            if part.get("type") == "output_text":
                texts.append(part.get("text") or "")

    text = "".join(texts)
    if not text.strip():
        raise InvalidAiResponseError("OpenAI response has no text")
    return text


def parse_json(text):
    try:
        parsed = json.loads(text)
    except ValueError as e:
        raise InvalidAiResponseError("OpenAI response is not valid JSON") from e

    if not isinstance(parsed, dict):
        raise InvalidAiResponseError("OpenAI response is not a JSON object")
    return parsed
