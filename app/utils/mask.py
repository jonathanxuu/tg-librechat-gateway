def mask_email(value: str) -> str:
    if "@" not in value:
        return "***"
    left, right = value.split("@", maxsplit=1)
    if len(left) <= 2:
        left_masked = left[0] + "***"
    else:
        left_masked = left[:2] + "***"
    return f"{left_masked}@{right}"


def mask_secret(value: str, prefix: int = 4, suffix: int = 4) -> str:
    if len(value) <= prefix + suffix:
        return "*" * len(value)
    return f"{value[:prefix]}{'*' * 8}{value[-suffix:]}"

