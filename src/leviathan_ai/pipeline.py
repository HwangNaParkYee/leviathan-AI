from leviathan_ai.errors import InvalidAiResponseError, InvalidPromptError
from leviathan_ai import prompts

MAX_PROMPT_LENGTH = 500
MIN_LEVEL = 1
MAX_LEVEL = 5
MAX_STAGE_ATTEMPTS = 2
INTERACTIVE_COMMANDS = {"vi", "vim", "nano", "emacs", "read", "less", "more", "top"}


def generate_problem(client, prompt, level):
    validate_request(prompt, level)

    if not is_valid_topic(client, prompt):
        raise InvalidPromptError("The request is not suitable for a Linux exercise")

    outline = run_stage(lambda: generate_outline(client, prompt, level))
    environment = run_stage(lambda: generate_environment(client, outline["question"]))

    return {
        "title": outline["title"],
        "question": outline["question"],
        "hint": outline["hint"],
        "level": level,
        "dockerfile": environment["dockerfile"],
        "verifyScript": environment["verifyScript"],
        "solutionScript": environment["solutionScript"],
    }


def validate_request(prompt, level):
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > MAX_PROMPT_LENGTH:
        raise InvalidPromptError("The prompt is empty or too long")
    if isinstance(level, bool) or not isinstance(level, int) or not MIN_LEVEL <= level <= MAX_LEVEL:
        raise InvalidPromptError("The level must be between 1 and 5")


def is_valid_topic(client, prompt):
    answer = client.generate_json(prompts.FILTER_INSTRUCTIONS, prompt, "topic_filter", prompts.FILTER_SCHEMA)
    return answer.get("valid") is True


def generate_outline(client, prompt, level):
    outline = client.generate_json(prompts.outline_instructions(level), prompt, "problem_outline", prompts.OUTLINE_SCHEMA)
    return {
        "title": require_text(outline, "title"),
        "question": require_text(outline, "question"),
        "hint": optional_text(outline, "hint"),
    }


def generate_environment(client, question):
    environment = client.generate_json(prompts.ENVIRONMENT_INSTRUCTIONS, question, "problem_environment",
                                       prompts.ENVIRONMENT_SCHEMA)
    dockerfile = require_text(environment, "dockerfile")
    verify_script = require_text(environment, "verifyScript")
    solution_script = require_text(environment, "solutionScript")

    validate_dockerfile(dockerfile)
    validate_verify_script(verify_script)
    validate_solution_script(solution_script)

    return {"dockerfile": dockerfile, "verifyScript": verify_script, "solutionScript": solution_script}


def validate_dockerfile(dockerfile):
    instructions = [line.strip().split(None, 1)[0].upper() for line in dockerfile.splitlines()
                    if line.strip() and not line.strip().startswith("#")]
    if not instructions or instructions[0] != "FROM":
        raise InvalidAiResponseError("Dockerfile must start with FROM")
    if "CMD" in instructions or "ENTRYPOINT" in instructions:
        raise InvalidAiResponseError("Dockerfile must not define CMD or ENTRYPOINT")


def validate_verify_script(verify_script):
    if "exit 3" not in verify_script:
        raise InvalidAiResponseError("verify.sh never reports a correct answer")
    if "eval" in verify_script.split():
        raise InvalidAiResponseError("verify.sh must not use eval")


def validate_solution_script(solution_script):
    commands = [line.strip() for line in solution_script.splitlines()
                if line.strip() and not line.strip().startswith("#")]
    if not commands:
        raise InvalidAiResponseError("solution.sh has no commands")
    if any(command.split()[0] in INTERACTIVE_COMMANDS for command in commands):
        raise InvalidAiResponseError("solution.sh must not use interactive commands")


def run_stage(stage):
    for attempt in range(1, MAX_STAGE_ATTEMPTS + 1):
        try:
            return stage()
        except InvalidAiResponseError:
            if attempt == MAX_STAGE_ATTEMPTS:
                raise


def require_text(source, key):
    value = source.get(key)
    if not isinstance(value, str) or not value.strip():
        raise InvalidAiResponseError(f"Missing field: {key}")
    return value.strip()


def optional_text(source, key):
    value = source.get(key)
    return value.strip() if isinstance(value, str) else ""
