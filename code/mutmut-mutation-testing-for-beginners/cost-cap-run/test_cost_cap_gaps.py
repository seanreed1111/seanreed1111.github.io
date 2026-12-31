"""Tests that close the gaps mutmut found in the cost cap code of agentic-rag-step-by-step."""

import asyncio
import time
from datetime import date

from anthropic.types import Usage

from agentic_rag.budget import Limits, Prices, QuestionBudget, context_size
from agentic_rag.models import Answer, Run
from agentic_rag.wallet import MemoryWallet, answer_for

LIMITS = Limits(
    max_cost=1_000,
    max_turns=10,
    max_seconds=60,
    max_output_tokens=10,
    max_calls_per_turn=1,
    max_result_tokens=10,
)
PRICES = Prices(input=1, cache_write=1, cache_read=0, output=1)
ANSWER = Answer(text="Done.", citations=[], not_in_documents=False)


async def never() -> Run:
    raise AssertionError("no money was set aside, so nothing may run")


async def test_what_one_user_spent_does_not_count_against_another():
    wallet = MemoryWallet(per_user=100, everyone=1_000)
    hold = await wallet.reserve("ana", 100)
    assert hold is not None
    await wallet.settle(hold, 100)
    assert await wallet.reserve("ben", 100)


async def test_waiting_only_makes_sense_when_the_amount_can_still_fit():
    wallet = MemoryWallet(per_user=100, everyone=150)
    for user, cost in (("ana", 60), ("ben", 70)):
        hold = await wallet.reserve(user, cost)
        assert hold is not None
        await wallet.settle(hold, cost)
    assert await wallet.may_fit_later("cy", 20)  # exactly what everyone has left
    assert not await wallet.may_fit_later("cy", 21)
    assert not await wallet.may_fit_later("ana", 41)

    roomy = MemoryWallet(per_user=100, everyone=1_000)
    hold = await roomy.reserve("ana", 60)
    assert hold is not None
    await roomy.settle(hold, 60)
    assert await roomy.may_fit_later("ana", 40)  # exactly what Ana has left
    assert not await roomy.may_fit_later("ana", 41)
    assert await roomy.may_fit_later("ben", 100)


async def test_a_question_that_can_never_fit_is_refused_at_once_with_the_reason():
    wallet = MemoryWallet(per_user=100, everyone=100)
    before = time.monotonic()
    run = await answer_for("ana", wallet, 101, never, wait_seconds=5)
    assert time.monotonic() - before < 1
    assert (run.status, run.stopped_by) == ("refused", "daily limit")


async def test_a_user_who_is_out_of_money_does_not_wait_for_other_users():
    wallet = MemoryWallet(per_user=100, everyone=1_000)
    hold = await wallet.reserve("ana", 100)
    assert hold is not None
    await wallet.settle(hold, 100)
    before = time.monotonic()
    await answer_for("ana", wallet, 1, never, wait_seconds=5)
    assert time.monotonic() - before < 1


async def test_a_user_waits_for_their_own_money_whatever_others_spent():
    wallet = MemoryWallet(per_user=100, everyone=1_000)
    ben = await wallet.reserve("ben", 100)
    ana = await wallet.reserve("ana", 100)
    assert ben is not None and ana is not None
    await wallet.settle(ben, 100)

    async def free() -> Run:
        return Run(status="complete", answer=ANSWER)

    waiting = asyncio.create_task(answer_for("ana", wallet, 50, free, wait_seconds=5))
    await asyncio.sleep(0.05)
    await wallet.settle(ana, 10)
    assert (await waiting).status == "complete"


def test_the_day_changes_at_midnight_utc_wherever_the_server_is(monkeypatch):
    monkeypatch.setenv("TZ", "America/New_York")
    time.tzset()
    try:
        wallet = MemoryWallet(per_user=1, everyone=1, clock=lambda: 86_400.0)
        assert wallet.today() == date(1970, 1, 2)  # still January 1 in New York
    finally:
        monkeypatch.undo()
        time.tzset()


def test_a_reply_without_cache_counts_costs_only_what_it_used():
    usage = Usage(input_tokens=3, output_tokens=4)
    assert context_size(usage) == 7
    assert Prices(input=1, cache_write=1, cache_read=1, output=1).cost(usage) == 7


def test_new_text_counts_when_checking_that_a_call_is_affordable():
    budget = QuestionBudget(LIMITS, PRICES)
    # 990 tokens in and 10 out, at one micro-dollar each, is exactly the limit of 1,000.
    assert budget.can_afford(new_chars=1_980)
    assert not budget.can_afford(new_chars=1_982)


def test_a_failed_call_counts_the_conversation_and_the_new_text():
    budget = QuestionBudget(LIMITS, PRICES)
    budget.context = 100
    assert budget.record_failure(new_chars=100) == 160  # 100 + 50 in, 10 out
    assert budget.record_failure(new_chars=100) == 160
    assert (budget.spent, budget.turns) == (320, 2)


def test_searching_may_go_on_when_the_answer_still_fits_exactly():
    budget = QuestionBudget(LIMITS, PRICES)
    # This call: 100 in, 10 out. The answer after it: 100 + 20 in, 10 out. Together 240.
    budget.spent = 1_000 - 240
    assert budget.reason_to_stop(new_chars=200) is None
    budget.spent += 1
    assert budget.reason_to_stop(new_chars=200) == "cost limit"
