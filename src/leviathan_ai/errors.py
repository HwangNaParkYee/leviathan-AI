class GenerationError(Exception):
    error_type = "UNKNOWN_ERROR"

    def __init__(self, message=""):
        super().__init__(message)
        self.message = message


class InvalidPromptError(GenerationError):
    error_type = "INVALID_PROMPT"


class AiApiError(GenerationError):
    error_type = "AI_API_ERROR"

    def __init__(self, message="", retryable=False):
        super().__init__(message)
        self.retryable = retryable


class InvalidAiResponseError(GenerationError):
    error_type = "INVALID_AI_RESPONSE"
