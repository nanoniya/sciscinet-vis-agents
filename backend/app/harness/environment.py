import os

SUFFIXES = ("_API_KEY", "_AUTH_TOKEN", "_BASE_URL")


def sanitize() -> None:
    for key in list(os.environ):
        if key.endswith(SUFFIXES):
            os.environ.pop(key, None)
