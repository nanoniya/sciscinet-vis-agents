import os

PRIVATE_KEYS = (
    "OPENROUTER_API_KEY", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN",
    "ANTHROPIC_BASE_URL", "OPENAI_API_KEY",
)


def sanitize() -> None:
    for key in PRIVATE_KEYS:
        os.environ.pop(key, None)
