from refund_desk.refunds import Order, Policy, refund_cents


def refund(days: int, price: int = 8_000, paid: int = 8_000, is_damaged: bool = False) -> int:
    order = Order(
        price_cents=price, paid_cents=paid, days_since_delivery=days, is_damaged=is_damaged
    )
    return refund_cents(order, Policy())


def test_a_recent_order_gets_the_full_price_back():
    assert refund(days=5) == 8_000


def test_an_older_order_gets_half_back():
    assert refund(days=45) == 4_000


def test_a_very_old_order_gets_nothing():
    assert refund(days=100) == 0


def test_damaged_goods_get_the_full_price_back():
    assert refund(days=100, is_damaged=True) == 8_000


def test_a_coupon_limits_the_refund():
    assert refund(days=5, paid=6_000) == 6_000


def test_day_30_still_gets_the_full_price_back():
    assert refund(days=30) == 8_000


def test_day_60_still_gets_half_back():
    assert refund(days=60) == 4_000


def test_half_of_an_odd_price_is_rounded_down():
    assert refund(days=45, price=8_001, paid=8_001) == 4_000


def test_day_31_gets_half_back():
    assert refund(days=31) == 4_000


def test_day_61_gets_nothing():
    assert refund(days=61) == 0
