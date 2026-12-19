import json


class FakeAiClient:

    def __init__(self, responses):
        self._responses = list(responses)
        self.calls = []

    def generate_json(self, instructions, user_input, schema_name, schema):
        self.calls.append({"instructions": instructions, "input": user_input, "schema_name": schema_name, "schema": schema})
        response = self._responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


class FakeSqsClient:

    def __init__(self, error=None):
        self.sent = []
        self._error = error

    def send_message(self, QueueUrl, MessageBody):
        if self._error:
            raise self._error
        self.sent.append((QueueUrl, json.loads(MessageBody)))


VALID = {"valid": True}
OUTLINE = {"title": "파일 이동", "question": "a.txt를 dir1로 옮기세요.", "hint": "mv를 사용하세요."}
ENVIRONMENT = {
    "dockerfile": "FROM ubuntu:latest\nRUN mkdir -p /home/dir1 && touch /home/a.txt\nWORKDIR /home",
    "verifyScript": "#!/bin/bash\nif [ -f /home/dir1/a.txt ]; then\n  exit 3\nfi\nexit 1",
    "solutionScript": "#!/bin/bash\nmv /home/a.txt /home/dir1/",
}
