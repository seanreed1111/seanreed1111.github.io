"""How much a customer gets back, by the shop's rules in refund-rules.md."""

from pydantic import BaseModel, Field


class Order(BaseModel, frozen=True):
    price_cents: int = Field(ge=0)
    paid_cents: int = Field(ge=0)  # less than the price when a coupon was used
    days_since_delivery: int = Field(ge=0)
    is_damaged: bool = False


class Policy(BaseModel, frozen=True):
    full_refund_days: int = 30
    half_refund_days: int = 60


def refund_cents(order: Order, policy: Policy) -> int:
    days = order.days_since_delivery
    if order.is_damaged or days <= policy.full_refund_days:
        refund = order.price_cents
    elif policy.full_refund_days < days <= policy.half_refund_days:
        refund = order.price_cents // 2
    else:
        refund = 0
    if refund > order.paid_cents:
        refund = order.paid_cents
    return refund
