import os

DEFAULT_MODEL = "gpt-6.1-terra"

_cached_api_key = None


def result_queue_url():
    return os.environ["RESULT_QUEUE_URL"]


def openai_model():
    return os.environ.get("OPENAI_MODEL") or DEFAULT_MODEL


def openai_api_key(ssm_client_factory=None):
    global _cached_api_key
    if _cached_api_key:
        return _cached_api_key

    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        api_key = read_parameter(os.environ["OPENAI_API_KEY_PARAMETER"], ssm_client_factory)

    _cached_api_key = api_key
    return api_key


def read_parameter(name, ssm_client_factory=None):
    if ssm_client_factory is None:
        import boto3
        ssm_client_factory = lambda: boto3.client("ssm")

    response = ssm_client_factory().get_parameter(Name=name, WithDecryption=True)
    return response["Parameter"]["Value"]
