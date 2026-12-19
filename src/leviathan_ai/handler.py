import json
import logging

from leviathan_ai import config
from leviathan_ai.errors import GenerationError
from leviathan_ai.openai_client import OpenAiClient
from leviathan_ai.pipeline import generate_problem

logger = logging.getLogger()
logger.setLevel(logging.INFO)

STATUS_COMPLETED = "COMPLETED"
STATUS_FAILED = "FAILED"

_sqs_client = None


def lambda_handler(event, context):
    failures = []
    for record in event.get("Records", []):
        try:
            process_record(record, build_ai_client(), build_sqs_client(), config.result_queue_url())
        except Exception:
            logger.exception("Failed to process record. messageId=%s", record.get("messageId"))
            failures.append({"itemIdentifier": record.get("messageId")})

    return {"batchItemFailures": failures}


def process_record(record, ai_client, sqs_client, result_queue_url):
    request = parse_request(record)
    if request is None:
        logger.warning("Dropping unreadable request. messageId=%s", record.get("messageId"))
        return

    result = run_generation(ai_client, request)
    sqs_client.send_message(QueueUrl=result_queue_url, MessageBody=json.dumps(result, ensure_ascii=False))
    logger.info("Finished generation. taskId=%s status=%s", result["taskId"], result["status"])


def parse_request(record):
    try:
        body = json.loads(record["body"])
    except (KeyError, TypeError, ValueError):
        return None

    if not isinstance(body, dict) or body.get("taskId") is None:
        return None
    return body


def run_generation(ai_client, request):
    task_id = request["taskId"]
    try:
        problem = generate_problem(ai_client, request.get("prompt"), request.get("level"))
        return {"taskId": task_id, "status": STATUS_COMPLETED, **problem}
    except GenerationError as e:
        logger.warning("Generation failed. taskId=%s errorType=%s message=%s", task_id, e.error_type, e.message)
        return failed(task_id, e.error_type, e.message)
    except Exception:
        logger.exception("Unexpected generation error. taskId=%s", task_id)
        return failed(task_id, GenerationError.error_type, "Unexpected error")


def failed(task_id, error_type, error_message):
    return {"taskId": task_id, "status": STATUS_FAILED, "errorType": error_type, "errorMessage": error_message}


def build_ai_client():
    return OpenAiClient(config.openai_api_key(), config.openai_model())


def build_sqs_client():
    global _sqs_client
    if _sqs_client is None:
        import boto3
        _sqs_client = boto3.client("sqs")
    return _sqs_client
