"""Who decides on a refund: the AI assistant or a person."""

from typing import Literal

ASSISTANT_LIMIT_CENTS = 5_000


def who_decides(refund_cents: int) -> Literal["assistant", "person"]:
    if refund_cents >= ASSISTANT_LIMIT_CENTS:
        return "person"
    return "assistant"
