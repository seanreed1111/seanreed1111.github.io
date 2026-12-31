from refund_desk.decisions import who_decides


def test_the_assistant_pays_a_small_refund():
    assert who_decides(2_000) == "assistant"


def test_a_person_decides_on_a_large_refund():
    assert who_decides(8_000) == "person"
