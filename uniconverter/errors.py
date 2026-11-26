"""Errors that carry a friendly, plain-language message for the user."""


class ConversionError(Exception):
    """A problem we can explain to the user, ideally with what to do about it."""


def describe(exc: BaseException) -> str:
    """Turn any exception into a message that's safe to show the user."""
    if isinstance(exc, ConversionError):
        return str(exc)
    return f"Unexpected error ({type(exc).__name__}: {exc})"
