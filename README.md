# leviathan-AI

Leviathan의 AI 문제 생성 워커입니다. Spring 서버가 SQS에 넣은 요청을 Lambda가 받아 OpenAI API로 문제를 만들고, 결과를 결과용 SQS 큐로 돌려줍니다.

```
Spring ──(요청 큐)──▶ Lambda ──▶ OpenAI
   ▲                    │
   └────(결과 큐)────────┘
```

OpenAI API 키는 Lambda만 가지고, Spring 서버와 채점 워커는 가지지 않습니다.

## 메시지 형식

요청 (Spring → Lambda)

```json
{"taskId": "3f2b8c1e-7a4d-4e9b-9c55-0d1a2b3c4d5e", "prompt": "파일을 다른 디렉토리로 옮기는 문제", "level": 2}
```

결과 (Lambda → Spring)

```json
{"taskId": "3f2b8c1e-7a4d-4e9b-9c55-0d1a2b3c4d5e", "status": "COMPLETED", "title": "...", "question": "...", "hint": "...", "level": 2, "dockerfile": "...", "verifyScript": "...", "solutionScript": "..."}
```

```json
{"taskId": "3f2b8c1e-7a4d-4e9b-9c55-0d1a2b3c4d5e", "status": "FAILED", "errorType": "INVALID_PROMPT", "errorMessage": "..."}
```

| errorType | 의미 |
|---|---|
| `INVALID_PROMPT` | 리눅스 실습 문제로 만들 수 없는 요청, 또는 프롬프트·난이도 형식 오류 |
| `AI_API_ERROR` | OpenAI API 호출 실패 (재시도 후에도 실패) |
| `INVALID_AI_RESPONSE` | 모델 응답이 형식에 맞지 않거나 모델이 거부함 |
| `UNKNOWN_ERROR` | 그 외 |

## 처리 단계

1. 주제 필터: 리눅스 명령어 실습으로 만들 수 있는 요청인지 판단
2. 문제 개요 생성: 제목, 본문, 힌트 (난이도는 요청값을 그대로 사용)
3. 실행 환경 생성: Dockerfile, verify.sh

각 단계는 Responses API의 Structured Outputs(`json_schema`, `strict`)로 JSON을 받습니다. 사용자가 입력한 텍스트는 지시문과 분리해 user 메시지로만 보냅니다.

Dockerfile은 `FROM`으로 시작하고 `CMD`/`ENTRYPOINT`가 없어야 하며, verify.sh는 `exit 3`(정답)을 포함하고 `eval`을 쓰지 않아야 합니다. 형식이 맞지 않으면 해당 단계를 한 번 더 시도합니다.

## 구조

```
src/leviathan_ai/
  handler.py    Lambda 진입점, SQS 레코드 처리와 결과 전송
  pipeline.py   3단계 생성 흐름과 결과 검증
  prompts.py    단계별 지시문과 응답 JSON 스키마
  openai_client.py  OpenAI Responses API 호출, 재시도, 응답 파싱
  config.py     환경 변수와 API 키 조회
  errors.py     오류 유형
tests/
template.yaml   SAM 템플릿 (요청 큐, DLQ, 결과 큐, Lambda)
```

런타임 의존성은 Lambda에 기본 포함된 boto3뿐이라 `requirements.txt`는 비어 있습니다.

## 테스트

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -t .
```

## 배포

1. OpenAI API 키를 SSM Parameter Store에 SecureString으로 저장합니다.

   ```bash
   aws ssm put-parameter --name /leviathan/openai/api-key --type SecureString --value '<API 키>'
   ```

2. SAM으로 배포합니다.

   ```bash
   sam build
   sam deploy --guided
   ```

3. 출력된 `RequestQueueUrl`, `ResultQueueUrl`을 Spring 서버 환경 변수에 넣습니다.

   ```
   AWS_SQS_ENABLED=true
   AWS_REGION=ap-northeast-2
   AWS_SQS_REQUEST_QUEUE_URL=<RequestQueueUrl>
   AWS_SQS_RESULT_QUEUE_URL=<ResultQueueUrl>
   ```

4. Spring 서버(EC2)의 IAM 역할에 아래 권한을 줍니다.

   ```json
   {
     "Version": "2012-10-17",
     "Statement": [
       {"Effect": "Allow", "Action": "sqs:SendMessage", "Resource": "<RequestQueueArn>"},
       {"Effect": "Allow", "Action": ["sqs:ReceiveMessage", "sqs:DeleteMessage"], "Resource": "<ResultQueueArn>"}
     ]
   }
   ```

## 환경 변수

| 이름 | 설명 |
|---|---|
| `RESULT_QUEUE_URL` | 결과를 보낼 SQS 큐 URL |
| `OPENAI_API_KEY_PARAMETER` | OpenAI API 키가 들어 있는 SSM 파라미터 이름 |
| `OPENAI_API_KEY` | 로컬 실행용. 설정하면 SSM 대신 이 값을 사용 |
| `OPENAI_MODEL` | 사용할 모델 (기본 `gpt-6.1-terra`) |
