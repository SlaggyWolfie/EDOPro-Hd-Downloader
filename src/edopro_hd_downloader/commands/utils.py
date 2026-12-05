def get_args(user_input: str) -> str:
    """Return all arguments while preserving whitespace within their values."""
    parts = user_input.split(maxsplit=1)
    return parts[1] if len(parts) == 2 else ""


def get_first_word(user_input: str) -> str:
    parts = user_input.split(maxsplit=1)
    return parts[0] if parts else ""
