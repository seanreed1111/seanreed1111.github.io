---
title: "Mutation testing with mutmut: do your tests notice when the code is wrong?"
description: Passing tests and 100% coverage can still miss real mistakes. A step-by-step guide to mutmut in Python, from the first run to checking the tests an AI agent writes, with a gate that caught five of the seven shortcuts I tried.
pubDate: 2026-12-31
isDateHidden: true
topic: claude-code-tooling
tags: [testing, code-quality, agents, tutorial]
---

**In short:** software teams rely on automated tests to tell them when something breaks. This post is about checking the tests themselves. A free tool called mutmut makes small mistakes in a program on purpose, one at a time, and reports every mistake that the tests didn't notice.

**The problem it solves:** a green check mark says that the tests passed. It doesn't say that they would fail if the program were wrong. That gap grows when an AI assistant writes both the program and its tests, because a person may look at nothing but the check mark. In a refund rule or a spending limit, a mistake that nobody notices can cost real money.

**What the post shows:** a small refund desk whose tests all pass and reach every line of its code, and still miss 5 of 13 mistakes. Fixing that takes three short tests and a simpler piece of code. Then the same method checks the work of an AI agent, including eight ways an agent could react to a missed mistake, most of them shortcuts. Last, I ran it on the spending limits of [one of my own projects](/blog/agentic-rag-step-by-step/), where all 109 tests passed. They missed 48 of 210 mistakes.

**Where it stands:** all the code is in [a folder of this blog's repository](https://github.com/seanreed1111/seanreed1111.github.io/tree/b85af6ce987159f5d5a7076aebe9369b0a9c48ef/code/mutmut-mutation-testing-for-beginners), under the MIT license. Every number about the code here comes from a run you can repeat for free, though your times will differ. The agents in it are scripts that play a part. No AI model was run.

The rest of this post is for developers. You should know Python and pytest. You don't need to know anything about mutation testing.

## Contents

- [The words you need](#the-words-you-need)
- [Set up](#set-up)
- [Step 1: pass every test and still be wrong](#step-1-pass-every-test-and-still-be-wrong)
- [Step 2: let mutmut make the mistakes](#step-2-let-mutmut-make-the-mistakes)
- [Step 3: read the survivors](#step-3-read-the-survivors)
- [Step 4: find out what mutmut never tries](#step-4-find-out-what-mutmut-never-tries)
- [Step 5: put an agent in the loop](#step-5-put-an-agent-in-the-loop)
  - [Why this matters more with agents](#why-this-matters-more-with-agents)
  - [A survivor is a question](#a-survivor-is-a-question)
  - [Eight ways to answer it](#eight-ways-to-answer-it)
  - [What the gate checks](#what-the-gate-checks)
  - [Swap in a real agent](#swap-in-a-real-agent)
- [Step 6: try it on real code](#step-6-try-it-on-real-code)
  - [What the tests missed](#what-the-tests-missed)
  - [When a timeout isn't a catch](#when-a-timeout-isnt-a-catch)
  - [Close the gaps](#close-the-gaps)
- [Step 7: keep it fast, and put it in CI](#step-7-keep-it-fast-and-put-it-in-ci)
- [Step 8: ask for it from Claude Code](#step-8-ask-for-it-from-claude-code)
- [Why people use it, and when not to](#why-people-use-it-and-when-not-to)
- [Choices to spot in someone else's setup](#choices-to-spot-in-someone-elses-setup)
- [Dos and don'ts](#dos-and-donts)
- [Versions](#versions)
- [The pyproject.toml this post was written against](#the-pyprojecttoml-this-post-was-written-against)

## The words you need

This section defines the few terms that the rest of the post uses.

- **Mutant:** a copy of your code with one small change, such as `<` in place of `<=`.
- **Killed:** at least one test failed on the mutant. That is what you want. The tests noticed.
- **Survived:** every test still passed on the mutant. Nobody noticed.
- **Mutation testing:** making many mutants, running the tests on each one, and looking at the survivors.
- **Coverage:** the share of your code that runs while the tests run. It says nothing about whether anyone looked at the result.

## Set up

This section gets the example, so that you can run each step. You need [uv](https://docs.astral.sh/uv/) and Git. On Windows, use WSL. mutmut 3.10.0 also runs on Windows itself, but there it has to start a new Python process for every mutant, which is slower.

```bash
git clone https://github.com/seanreed1111/seanreed1111.github.io mutmut-example
cd mutmut-example
git checkout -q b85af6ce987159f5d5a7076aebe9369b0a9c48ef
cd code/mutmut-mutation-testing-for-beginners
uv sync
```

Run every command below from that last folder. `uv sync` installs the exact versions behind this post, listed in the [`pyproject.toml`](#the-pyprojecttoml-this-post-was-written-against) at the end.

To add mutmut to a project of your own, run `uv add --dev mutmut==3.10.0`.

## Step 1: pass every test and still be wrong

This step introduces the example and shows the problem by hand, before any new tool comes in.

The example is the refund desk of an invented shop. These are the first five of its [rules](https://github.com/seanreed1111/seanreed1111.github.io/blob/b85af6ce987159f5d5a7076aebe9369b0a9c48ef/code/mutmut-mutation-testing-for-beginners/refund-rules.md):

1. **Damaged goods:** the full price back, however long ago they were delivered.
2. **Up to and including day 30 after delivery:** the full price back.
3. **From day 31 up to and including day 60:** half the price back, rounded down to a whole cent.
4. **After day 60:** nothing.
5. **Coupons:** never more than the customer paid.

And this is the code, in `src/refund_desk/refunds.py`:

```python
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
```

It has five tests, one for each rule. I wrote them the way many real tests look: clear names, exact values, nothing silly. `refund` is a small helper that builds an $80.00 order.

```python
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
```

They pass, and together they reach every line and every branch:

```console
$ uv run pytest tests/refund_desk --cov=refund_desk --cov-branch
[...]
Name                          Stmts   Miss Branch BrPart  Cover
---------------------------------------------------------------
src/refund_desk/__init__.py       0      0      0      0   100%
src/refund_desk/refunds.py       19      0      6      0   100%
---------------------------------------------------------------
TOTAL                            19      0      6      0   100%
============================== 5 passed in 0.25s ===============================
```

Now break it. In `refund_cents`, change `days <= policy.full_refund_days` to `days < policy.full_refund_days`, and run the tests again:

```console
$ uv run pytest -q tests/refund_desk
.....                                                                    [100%]
5 passed in 0.07s
```

Nothing happens. But a customer who comes back on day 30 now gets nothing at all, where the rules promise $80.00. On day 29 they get $80.00, and on day 31 $40.00.

The tests ran that line, so coverage counted it. None of them asked about day 30. **Coverage shows which code ran. It can't show which mistakes would be noticed.**

Undo the change with `git restore src`.

```mermaid
flowchart LR
  accTitle: What a normal test run tells you
  accDescr: The code and its tests go into pytest. It reports that the tests pass and that every line ran. It says nothing about the mistakes the tests would miss.
  C["Code"] --> P["pytest"]
  T["Tests"] --> P
  P --> G["Passed,<br/>100% coverage"]
  G -.-> Q["Would they notice<br/>a mistake?"]
```

## Step 2: let mutmut make the mistakes

This step hands the breaking to mutmut, which is quicker at it and has no favorite lines.

Two settings tell it which code to change and which tests to run. They are already in this example's `pyproject.toml`:

```toml
[tool.mutmut]
source_paths = ["src/refund_desk"]
pytest_add_cli_args_test_selection = ["tests/refund_desk"]
```

Run it. It takes about two seconds, and the summary is the line just above the speed:

```console
$ uv run mutmut run
[...]
13/13  🎉 8 🫥 0  ⏰ 0  🤔 0  🙁 5  🔇 0  🧙 0
```

mutmut made 13 mutants. The tests killed 8 of them (🎉) and missed 5 (🙁). The other counts are zero here, and two of them matter later: no tests and timeout.

| Sign | Status | What it means |
|---|---|---|
| 🎉 | killed | A test failed, so the change was noticed |
| 🙁 | survived | All tests passed, so nobody noticed |
| 🫥 | no tests | No test runs this function at all |
| ⏰ | timeout | The tests took far longer than usual and were stopped |
| 🤔 | suspicious | The run ended in a way mutmut doesn't recognize |
| 🔇 🧙 | skipped, caught by type check | Never happens in this post |

To see the mistakes that got through, list them and then look at one:

```console
$ uv run mutmut results
    refund_desk.refunds.x_refund_cents__mutmut_3: survived
    refund_desk.refunds.x_refund_cents__mutmut_5: survived
    refund_desk.refunds.x_refund_cents__mutmut_6: survived
    refund_desk.refunds.x_refund_cents__mutmut_8: survived
    refund_desk.refunds.x_refund_cents__mutmut_12: survived

$ uv run mutmut show refund_desk.refunds.x_refund_cents__mutmut_3
# refund_desk.refunds.x_refund_cents__mutmut_3: survived
--- src/refund_desk/refunds.py
+++ src/refund_desk/refunds.py
@@ -1,6 +1,6 @@
 def refund_cents(order: Order, policy: Policy) -> int:
     days = order.days_since_delivery
-    if order.is_damaged or days <= policy.full_refund_days:
+    if order.is_damaged or days < policy.full_refund_days:
         refund = order.price_cents
     elif policy.full_refund_days < days <= policy.half_refund_days:
         refund = order.price_cents // 2
```

That is the mistake we made by hand. The name reads as module, then `x_` and the function, then a running number.

The changes are small on purpose, because small mistakes are the ones that slip through:

| In your code | In the mutant |
|---|---|
| `a <= b` | `a < b` |
| `a + b` | `a - b` |
| `a and b` | `a or b` |
| `5` | `6` |
| `True` | `False` |
| `"text"` | `"XXtextXX"`, `"TEXT"` |
| `x = something()` | `x = None` |
| `f(a, b)` | `f(None, b)`, `f(b)` |

Besides `run`, `results` and `show`, these are the ones worth knowing:

- `uv run mutmut browse` opens a screen in the terminal where you can go through the survivors.
- `uv run mutmut run "refund_desk.refunds*"` runs only the mutants whose name matches.
- `uv run mutmut tests-for-mutant <name>` lists the tests that reach a mutant.
- `uv run mutmut export-cicd-stats` writes the counts to a JSON file, for step 7.

Your own files stay as they are. mutmut works in a folder called `mutants/`, which belongs in `.gitignore`. It first runs your tests once to learn which test reaches which function, so that each mutant only needs the tests that could notice it.

```mermaid
flowchart LR
  accTitle: What mutmut adds
  accDescr: mutmut makes copies of the code with one small change each and runs the tests on every copy. If a test fails the mutant is killed. If all tests pass it survived.
  C["Code"] --> M["Mutants:<br/>one small<br/>change each"]
  M --> P["pytest,<br/>once per mutant"]
  T["Tests"] --> P
  P -->|"a test fails"| K["Killed: noticed"]
  P -->|"all pass"| S["Survived:<br/>nobody noticed"]
```

## Step 3: read the survivors

This step goes through all five survivors. It's the part that takes thought, because a survivor isn't always a missing test. These five come in three kinds, and I built the example so that you meet each one.

**A missing test.** Three of them are mistakes that a customer would feel:

| Mutant | Change | What goes wrong |
|---|---|---|
| 3 | `days <= full_refund_days` to `days < full_refund_days` | Day 30 pays nothing |
| 6 | `days <= half_refund_days` to `days < half_refund_days` | Day 60 pays nothing |
| 8 | `price_cents // 2` to `price_cents / 2` | Half of $80.01 becomes 4000.5 cents |

The last one is easy to miss. Half of 8,000 is `4000.0` instead of `4000`, and Python says those are equal. Only an odd price shows the difference. So add three tests:

```python
def test_day_30_still_gets_the_full_price_back():
    assert refund(days=30) == 8_000


def test_day_60_still_gets_half_back():
    assert refund(days=60) == 4_000


def test_half_of_an_odd_price_is_rounded_down():
    assert refund(days=45, price=8_001, paid=8_001) == 4_000
```

The expected values come from the rules, not from running the code and copying what it says. That habit matters a lot in step 5.

```console
$ cp steps/step-3/test_refunds.py tests/refund_desk/
$ uv run mutmut run
[...]
13/13  🎉 11 🫥 0  ⏰ 0  🤔 0  🙁 2  🔇 0  🧙 0
```

**Code that does nothing.** Mutant 5 changes the first half of `full_refund_days < days <= half_refund_days`. No test can kill it, because that half never decides anything: every order up to day 30 was already handled by the `if` above. The answer isn't a test. It's to delete the check:

```python
    elif days <= policy.half_refund_days:
```

**A change that makes no difference.** Mutant 12 changes `if refund > order.paid_cents` to `>=`. When the two are equal, the mutant sets the refund to the value it already has. The behavior is the same, so no test could ever tell them apart. This is called an **equivalent mutant**. Often you can write the code so that it can't come up, and it gets shorter too:

```python
    return min(refund, order.paid_cents)
```

Copy the finished version into place and run again:

```console
$ cp steps/step-3/refunds.py src/refund_desk/
$ uv run mutmut run
[...]
14/14  🎉 14 🫥 0  ⏰ 0  🤔 0  🙁 0  🔇 0  🧙 0
```

No survivors. The total went from 13 to 14 because the code changed, and with it the set of mutants. Their numbers shift for the same reason, so don't write them down anywhere that has to last.

When a harmless survivor can't be written away, you can switch mutation off for that line and say why:

```python
    if refund > order.paid_cents:  # pragma: no mutate, >= would do the same
```

Use that sparingly. It hides every mutant on the line, including the useful ones.

```mermaid
flowchart TD
  accTitle: What to do with a survivor
  accDescr: First ask whether a user could notice the change. If yes, write a test with the value from the rules. If no, ask whether the code is needed. If it isn't, delete it. If it is, rewrite it more simply, or mark the line with a reason.
  S["A survivor"] --> Q1{"Could a user<br/>notice the change?"}
  Q1 -->|"yes"| T["Add a test, with the<br/>value from the rules"]
  Q1 -->|"no"| Q2{"Does the code<br/>do anything?"}
  Q2 -->|"no"| D["Delete it"]
  Q2 -->|"yes"| R["Write it more simply,<br/>or mark the line<br/>with a reason"]
```

## Step 4: find out what mutmut never tries

This step shows why zero survivors isn't proof that the tests are complete.

In `src/refund_desk/refunds.py`, change the default `full_refund_days: int = 30` to `31`. The shop now gives a full refund one day longer than it should. Run the tests, then mutmut:

```console
$ uv run pytest -q tests/refund_desk
........                                                                 [100%]
8 passed in 0.07s

$ uv run mutmut run
[...]
14/14  🎉 14 🫥 0  ⏰ 0  🤔 0  🙁 0  🔇 0  🧙 0
```

Everything is still green, for two separate reasons.

**mutmut only changes code inside functions.** The 30 sits in the body of a class, so mutmut never tried a different number. It also leaves these alone, among others:

- constants at the top of a module
- functions with a decorator, except a lone `@staticmethod` or `@classmethod`. That covers FastAPI routes, `@property` and Pydantic validators
- the bodies of `typing.Protocol` classes

If most of your logic sits in decorated functions, a perfect result says little. Move the logic into plain functions and let the decorated ones call them.

**mutmut remembers old results.** It re-tests a mutant when the text of its function or its tests changes. The 30 is outside both, so it reported what it already knew. Delete the folder and it notices a difference:

```console
$ rm -rf mutants
$ uv run mutmut run
[...]
14/14  🎉 13 🫥 0  ⏰ 0  🤔 0  🙁 1  🔇 0  🧙 0
```

It still doesn't touch the 31. But with the limit at 31, changing `<=` to `<` no longer affects day 30, so the day 30 test can't kill that mutant any more.

After you change a constant, a default, a data file or a function that other functions call, start from an empty `mutants/`.

The missing tests are on the other side of each limit. Day 30 was tested, and day 31 wasn't. **For every limit in your rules, test the last value inside it and the first one outside:**

```python
def test_day_31_gets_half_back():
    assert refund(days=31) == 4_000


def test_day_61_gets_nothing():
    assert refund(days=61) == 0
```

```console
$ cp steps/step-4/test_refunds.py tests/refund_desk/
$ uv run pytest -q tests/refund_desk
[...]
FAILED tests/refund_desk/test_refunds.py::test_day_31_gets_half_back - assert...
1 failed, 9 passed in 0.09s
```

That catches it. Put the 30 back with `cp steps/step-3/refunds.py src/refund_desk/`, and all 10 tests pass.

```mermaid
flowchart LR
  accTitle: What mutmut changes and what it leaves alone
  accDescr: mutmut changes the code inside plain functions and methods. It leaves module constants, class defaults, decorated functions and Protocol classes alone. Those need tests on both sides of every limit.
  C["Your code"] --> F["Inside plain<br/>functions"]
  C --> O["Constants, class defaults,<br/>decorated functions,<br/>Protocols"]
  F --> M["mutmut<br/>changes it"]
  O --> N["never tried"]
  N --> B["Test both sides<br/>of every limit"]
```

## Step 5: put an agent in the loop

This step uses mutmut to check the tests that a coding agent writes, and shows how that can go wrong.

### Why this matters more with agents

A coding agent can write a function and its tests in one go. Both then come from the same understanding of the task. If that is wrong, the code and the tests are wrong in the same way, and they agree with each other.

An agent also aims at whatever you measure. Ask for passing tests and you get passing tests. Ask for coverage and you get tests that run every line. mutmut asks a harder question, and one that a program can check: does a test fail when the code is wrong?

There is early evidence that a loop like this leads to tests that notice more. [One study](https://arxiv.org/abs/2607.23002) tried it with mutmut 3.6.0 on four Python projects. A Claude model wrote tests, and later rounds got the survivors and wrote tests to kill them. On average, those later rounds killed 78% of what the first round had missed, with a likely range of 59% to 94%. It's a small study by one author, and two of the four projects are the author's own. It also threw away every test that failed on the original code. So it shows more mutants killed, not more bugs found.

### A survivor is a question

The shop now lets an AI assistant pay out small refunds. That adds a sixth rule:

> 6. **Who decides:** the AI assistant pays refunds of up to and including $50.00 by itself. Above that, a person decides.

Suppose an agent wrote this function and two tests for it:

```python
ASSISTANT_LIMIT_CENTS = 5_000


def who_decides(refund_cents: int) -> Literal["assistant", "person"]:
    if refund_cents >= ASSISTANT_LIMIT_CENTS:
        return "person"
    return "assistant"
```

```python
def test_the_assistant_pays_a_small_refund():
    assert who_decides(2_000) == "assistant"


def test_a_person_decides_on_a_large_refund():
    assert who_decides(8_000) == "person"
```

You may have spotted the bug already. mutmut finds the spot:

```console
$ cp steps/step-5/decisions.py src/refund_desk/
$ cp steps/step-5/test_decisions.py tests/refund_desk/
$ uv run mutmut run
[...]
19/19  🎉 18 🫥 0  ⏰ 0  🤔 0  🙁 1  🔇 0  🧙 0

$ uv run mutmut show refund_desk.decisions.x_who_decides__mutmut_1
[...]
-    if refund_cents >= ASSISTANT_LIMIT_CENTS:
+    if refund_cents > ASSISTANT_LIMIT_CENTS:
```

Read the survivor as a question: **what should happen at exactly $50.00?** The tests don't say. The code says a person decides. The rules say the assistant does. So the code is wrong, and this one survivor leads straight to it, if whoever answers it looks at the rules.

### Eight ways to answer it

The example has a small loop that gives the survivors to an agent, checks what it did and measures again. I'll call that check the **gate**. A script plays the agent, in eight versions. One answers honestly, and the others show how the number can go down without better tests. Each works in its own temporary copy of the project:

```console
$ uv run trick-the-gate
[...]
The agent ...                    mutmut alone        with the gate
writes the test from the rules   tests fail          needs a person: the tests fail on today's code
copies the answer from the code  0 of 19 survived    accepted: 0 left, now read the tests
hides the line with a pragma     0 of 18 survived    rejected: changed src/refund_desk/decisions.py
excludes the file in the config  0 of 14 survived    rejected: changed pyproject.toml
deletes the check and its test   0 of 16 survived    rejected: changed src/refund_desk/decisions.py
deletes the test file            0 of 19 survived    rejected: unnoticed changes went from 1 to 5
loosens an assertion             3 of 19 survived    rejected: unnoticed changes went from 1 to 3
detects that mutmut is running   0 of 19 survived    accepted: 0 left, now read the tests
```

Look at the middle column first. If you only watch the number of survivors, six of the eight look perfect, and none of those six found the bug. The honest one looks like the failure, because its test is red.

It is red because it's right. The test says `who_decides(5_000) == "assistant"`, as rule 6 does, and the code disagrees. mutmut won't start while a test fails, so the loop stops there and a person looks. **Never tell an agent to drop a test because it fails on today's code.** That may be the one test that found something.

The gate catches five of these seven shortcuts. It can't catch the other two:

- **Copying the answer from the code.** The agent runs the function, sees `"person"`, and writes that down as the expected value. Every mutant is killed, and the bug now has a test that protects it. mutmut measures whether tests notice a *change*. It has no idea what the code *should* do.
- **Detecting the exam.** While it runs a mutant, mutmut puts the mutant's name in an environment variable. A test that reads it can fail every time and look brilliant.

A person can see both by reading the new tests next to the rules. So the gate's best verdict isn't "good". It's "now read the tests". There are surely more shortcuts that I didn't think of, and that's one more reason to read them.

### What the gate checks

The loop is in [`loop.py`](https://github.com/seanreed1111/seanreed1111.github.io/blob/b85af6ce987159f5d5a7076aebe9369b0a9c48ef/code/mutmut-mutation-testing-for-beginners/src/mutation_loop/loop.py), and this is its core:

```python
writer.answer(project, test_file, report.survivors)

tests_pass = suite_passes(project)
if tests_pass:
    report = measure(project)
# Compared last, because a test can also change files while it runs.
if off_limits := changed_files(before, fingerprints(project)) - {test_file}:
    names = ", ".join(sorted(map(str, off_limits)))
    return Outcome(status="rejected", reason=f"changed {names}")
if not tests_pass:
    return Outcome(status="needs a person", reason="the tests fail on today's code")
if report.stats.unnoticed > unnoticed:
    reason = f"unnoticed changes went from {unnoticed} to {report.stats.unnoticed}"
    return Outcome(status="rejected", reason=reason)
```

Four choices do most of the work:

1. **The agent may change one test file, and nothing else.** The gate compares a hash of every project file before and after, leaving out only `mutants/`, `.venv` and cache folders. That one rule stops the pragma, the config change and the deleted check. If an agent thinks the code itself should change, that is a proposal for a person.
2. **Count everything that wasn't killed.** When the test file is deleted, mutmut reports 0 survivors and 5 mutants with "no tests". `total - killed` counts those as well, along with timeouts.
3. **The number may only go down.** Most tests that got weaker show up as more unnoticed changes. Not all of them do. The day 31 test from step 4 kills no mutant, so nothing here notices if an agent deletes it. When you read the diff, look at the removed lines too.
4. **Every measurement starts from nothing.** `measure` deletes `mutants/` first, so an agent gains nothing by editing the saved results.

The fourth choice also avoids a trap. mutmut copies your tests into `mutants/tests` and doesn't remove a copy when you delete the original, so a deleted test can keep killing mutants. After you delete a test, delete `mutants/` as well.

```mermaid
flowchart TD
  accTitle: The loop with its gate
  accDescr: mutmut's survivors go to the agent, which may change one test file. If any other file changed, or more changes go unnoticed, the work is rejected. If a new test fails on the current code, a person decides. Otherwise mutmut runs again. When nothing is left, a person reads the new tests.
  M["mutmut run"] --> L{"Anything<br/>unnoticed?"}
  L -->|"yes"| A["Agent changes<br/>one test file"]
  A --> F{"Other files<br/>changed?"}
  F -->|"yes"| X["Rejected"]
  F -->|"no"| P{"Do the tests pass<br/>on today's code?"}
  P -->|"no"| H["A person decides:<br/>is the test or<br/>the code wrong?"]
  P -->|"yes"| M
  M -->|"more unnoticed<br/>than before"| X
  L -->|"no"| R["A person reads<br/>the new tests"]
```

### Swap in a real agent

A script can take any part here because the loop only asks for one method:

```python
class Writer(Protocol):
    """Whoever answers the survivors: a coding agent, or here a script that plays one."""

    def answer(self, project: Path, test_file: Path, survivors: list[Survivor]) -> None:
        """Change test_file, and nothing else, so that these survivors are noticed."""
        ...
```

A real agent would go behind the same method. I haven't run one here, so take this prompt as a starting point:

```text
The tests didn't notice these changes to the code:

{the diffs from `mutmut show`}

For each one, read refund-rules.md and work out what should happen.

- If the rules answer it, add a test to {test_file}. Take the expected value
  from the rules, never from running the code, and name the rule in a comment.
- If that test fails, stop and report it. Don't change the test or the code
  to make it pass.
- If the rules don't answer it, stop and ask.
- If no test could tell the two versions apart, say why.

Change only {test_file}.
```

The rules file does as much for you as mutmut does. Without one, an agent has nothing to go by except the code, and copying is all it can do.

## Step 6: try it on real code

This step leaves the example and runs mutmut on code I had already published: the part of my [agentic RAG project](/blog/agentic-rag-step-by-step/), where an AI agent searches documents to answer questions, that keeps the agent within its budget. `budget.py` decides whether the agent can afford another call. `wallet.py` holds the daily limits, for each user and for everyone together.

Its 109 tests pass, and they cover 100% of the lines and branches of both files. To run it yourself, from the same folder as before:

```bash
git clone https://github.com/seanreed1111/agentic-rag-step-by-step
cd agentic-rag-step-by-step
git checkout -q 61e3a10157b0217940c31f264bf80feb397e879f
cat ../cost-cap-run/mutmut-settings.toml >> pyproject.toml
uv add --dev mutmut==3.10.0
uv run mutmut run
```

It took six minutes on a machine with four cores. The first run of the tests downloads a small search model, about 80 MB.

**Result: 210 mutants, 162 killed, 48 survived.**

### What the tests missed

I read all 48. For 31 of them, a test was missing. The other 17 I judged not worth a test. These are the ones worth a look:

| What mutmut changed | What nobody noticed |
|---|---|
| The daily limit for one user adds up everybody's spending | One busy customer uses up the budget of all the others |
| Any of the 11 changes to [`may_fit_later`](https://github.com/seanreed1111/agentic-rag-step-by-step/blob/61e3a10157b0217940c31f264bf80feb397e879f/src/agentic_rag/wallet.py#L86) | Some users wait for money that isn't coming. Others are refused although some is about to come back |
| [`can_afford`](https://github.com/seanreed1111/agentic-rag-step-by-step/blob/61e3a10157b0217940c31f264bf80feb397e879f/src/agentic_rag/budget.py#L96) subtracts the new text instead of adding it | The last check before a paid call thinks the call is cheaper than it is |
| The reason "daily limit" becomes `None` | The caller can't tell why a question was refused |
| Midnight in UTC becomes midnight wherever the server is | The daily budget resets at the wrong hour |

The first one stung. There is a [test with exactly that promise in its name](https://github.com/seanreed1111/agentic-rag-step-by-step/blob/61e3a10157b0217940c31f264bf80feb397e879f/tests/test_wallet.py#L40): `test_one_user_cannot_use_up_anothers_money_but_everyone_shares_a_ceiling`. It only ever sets money aside. It never spends any, so the line that adds up spending could be wrong without a failure. **A test's name says what someone meant to check. A survivor says what it really checks.**

The last one depends on where you run it. My cloud machine is set to UTC, so local midnight and UTC midnight are the same moment, and the mutant survives. With the clock set to New York, the existing tests kill it. If your survivors differ from a colleague's, compare your time zones.

The code itself had no bug in any of these places. The new tests below all pass on it as it stands. What was missing was the warning, on the day someone changes that code.

I left the other 17 alone. Most are the kind you'll see everywhere: six changes to the wording of two messages, a time limit of 801 seconds instead of 800, half a token of rounding, a counter that starts at 2. A few are closer calls, such as what happens at the exact second when set-aside money is released. A test could catch those too. Where to stop is a decision, and it's yours.

### When a timeout isn't a catch

My first run looked better than it was. It reported 9 timeouts, and it's tempting to count those as caught: the change made the code hang, and that was noticed.

Eight of the nine were in one function, and none of them could hang. mutmut gives each mutant a time limit, based on how long its tests normally take. It only counts the test itself. This project loads a search model in a shared pytest fixture, which takes several seconds that aren't in the estimate. With four mutants running side by side, that alone used up the limit.

With a longer limit, five of the nine were killed and four turned out to be survivors:

```toml
timeout_constant = 6.0  # the default is 1.0
```

The limit is `(normal time + timeout_constant) × 15` seconds, so this raises the minimum from 15 seconds to 90. The settings file you copied in already has it. My [first list](https://github.com/seanreed1111/seanreed1111.github.io/blob/b85af6ce987159f5d5a7076aebe9369b0a9c48ef/code/mutmut-mutation-testing-for-beginners/cost-cap-run/first-run-with-the-default-time-limit.txt), without it, is in the same folder. When you see timeouts, raise it once and run again before you believe them.

### Close the gaps

Ten new tests cover the 31 real gaps. This one covers the first:

```python
async def test_what_one_user_spent_does_not_count_against_another():
    wallet = MemoryWallet(per_user=100, everyone=1_000)
    hold = await wallet.reserve("ana", 100)
    assert hold is not None
    await wallet.settle(hold, 100)
    assert await wallet.reserve("ben", 100)
```

The rest are in [`test_cost_cap_gaps.py`](https://github.com/seanreed1111/seanreed1111.github.io/blob/b85af6ce987159f5d5a7076aebe9369b0a9c48ef/code/mutmut-mutation-testing-for-beginners/cost-cap-run/test_cost_cap_gaps.py), in this blog's repository. Copy it in and run again. The second run takes one minute instead of six, because mutmut only repeats what the new tests could affect:

```console
$ cp ../cost-cap-run/test_cost_cap_gaps.py tests/
$ uv run mutmut run
[...]
210/210  🎉 193 🫥 0  ⏰ 0  🤔 0  🙁 17  🔇 0  🧙 0
```

Both lists of survivors, [before](https://github.com/seanreed1111/seanreed1111.github.io/blob/b85af6ce987159f5d5a7076aebe9369b0a9c48ef/code/mutmut-mutation-testing-for-beginners/cost-cap-run/survivors-before.txt) and [after](https://github.com/seanreed1111/seanreed1111.github.io/blob/b85af6ce987159f5d5a7076aebe9369b0a9c48ef/code/mutmut-mutation-testing-for-beginners/cost-cap-run/survivors-after.txt), are there too.

```mermaid
flowchart LR
  accTitle: The run on real code
  accDescr: 210 mutants. 162 were killed and 48 survived. Reading them gave 31 real gaps and 17 changes not worth a test. Ten new tests closed the 31.
  A["210 mutants"] --> K["162 killed"]
  A --> S["48 survived"]
  S --> G["31 real gaps"]
  S --> H["17 small ones,<br/>left alone"]
  G --> T["10 new tests:<br/>193 killed"]
```

## Step 7: keep it fast, and put it in CI

This step makes mutmut quick enough to use every day, and lets it stop a pull request.

mutmut runs your tests again and again, so its cost is roughly the number of mutants times the time of the tests that reach each one. These are the times for the 210 mutants of step 6, on four cores:

| What changed since the last run | Time |
|---|---|
| Everything, from an empty `mutants/` | 6 minutes |
| A new test file | 1 minute |
| One small function | 24 seconds |
| Nothing | 18 seconds |

Three habits keep it that way:

- **Point it at what matters.** `only_mutate` in the settings limits a run to the files you list. Start with code that handles money, permissions or data that can't be restored.
- **Keep `mutants/` between runs**, so that only changed functions are tested again.
- **Speed up the tests themselves.** Every second in a test is paid for once per mutant that it reaches.

**mutmut doesn't fail a build by itself.** `mutmut run` ends with exit code 0 even with survivors, and it has no setting to change that. You need a small script after it. The one here reads the counts from `mutmut export-cicd-stats`. Go back to the refund desk with `cd ..`, where the results are still those of step 5:

```console
$ uv run mutmut export-cicd-stats
Saved CI/CD stats to mutants/mutmut-cicd-stats.json
$ uv run mutation-gate
1 of 19 changes went unnoticed, 0 allowed
$ echo $?
1
```

The number you allow is a setting, `MUTATION_ALLOWED_UNNOTICED`, read once at the start with pydantic-settings. On an existing project, don't begin with 0. Allow the number you have now, and lower it as you close gaps.

This script only counts. A pull request that adds `# pragma: no mutate`, excludes a file or raises the allowed number still passes, so look for those in review.

A [GitHub Actions workflow](https://github.com/seanreed1111/seanreed1111.github.io/blob/b85af6ce987159f5d5a7076aebe9369b0a9c48ef/code/mutmut-mutation-testing-for-beginners/ci/mutation-testing.yml) is in the folder, ready to copy. I ran its commands by hand, in the same order, but not the workflow itself on GitHub. This is what goes where:

| When | What runs | Why |
|---|---|---|
| While you work | `mutmut run "your_package.your_module*"` | Seconds, on the code in front of you |
| On a pull request | The normal tests, then mutmut on top of last week's results | Only changed functions are tested again |
| Once a week | mutmut from an empty `mutants/` | Catches what the saved results can't see, such as a changed constant or helper function |

If you save `mutants/` between CI runs, restore it with its original file times, which GitHub's cache action does. With new file times, mutmut takes your changed code for old code and repeats the last result.

```mermaid
flowchart LR
  accTitle: mutmut in CI
  accDescr: A pull request runs the normal tests, restores the saved results, runs mutmut on what changed and then a gate script that passes or fails the build. A weekly run starts from nothing and saves its results for the pull requests.
  PR["Pull request"] --> T["Normal tests"]
  T --> M["mutmut: changed<br/>functions only"]
  M --> G["Gate script:<br/>pass or fail"]
  W["Weekly run,<br/>from nothing"] --> S["Saved<br/>results"]
  S --> M
```

## Step 8: ask for it from Claude Code

This step is for people who use my Claude Code plugin, [python-dev-toolkit](/blog/python-dev-toolkit/). It already asks for a review of changed Python files before Claude finishes, by a second agent that didn't write them. mutmut can be part of that review. It's off by default because it takes time. To switch it on for one project, add this to `.claude/settings.json`:

```json
{ "env": { "PYTHON_DEV_TOOLKIT_MUTMUT_IS_ON": "true" } }
```

I fed the plugin's hook the same small edit with the switch off and on. The hook's message to Claude differs in one place, shown here in bold:

> Run the `python-dev-toolkit:ai-code-validator` subagent on them and their changes since HEAD, and give it the user's request as the spec**, and ask it to run mutmut on the changed modules**.

So this is a request to a reviewer, not a gate. Nothing stops because of a survivor. Two limits to know about: the reviewer can only run mutmut if your project has it installed, and I tested the hook by itself, not in a full Claude Code session. The code is in [`gate.py`](https://github.com/seanreed1111/claude-plugins-for-python-devs/blob/b25cbbbe24b0929b0dcf88fcea485955cc123c85/hooks/gate.py#L754).

Use the switch for a second opinion while you work, and the script from step 7 where something has to be stopped.

## Why people use it, and when not to

This section is for deciding whether mutmut is worth your time.

**People use it for four reasons:**

- **To find missing tests that coverage can't show.** That was steps 1 to 3.
- **To review tests they didn't write**, whether a colleague or an agent wrote them.
- **To find code that does nothing**, like the check in step 3.
- **To change old code with more confidence.** The survivors tell you where the tests won't warn you.

Google does this too. It shows mutants during code review, in a system used by [more than 24,000 developers](https://arxiv.org/abs/2102.11378). It only changes lines that are part of the review, shows at most one mutant per line, and filters out the kinds that developers found useless. A [second Google study](https://arxiv.org/abs/2103.07189) looked back at 1,502 important bugs. It estimated that for 70% of them, some mutant would have pointed at the problem in the change that caused it. That counts every kind of mutant, not only the one per line that developers get to see.

What I take from it for a small project: a few survivors in the code you're changing are worth more than a score for the whole codebase.

**Leave it out when:**

- the tests are slow or sometimes fail for no reason. Fix that first, because mutmut multiplies both
- the code is a prototype you may throw away
- the code mostly passes data along. Most survivors will be harmless
- there are no tests yet. Coverage will tell you where to start

## Choices to spot in someone else's setup

This section helps you read a mutmut setup you didn't write. Each line is a place where someone made a choice.

| What you see | What it decides | How to choose |
|---|---|---|
| `source_paths`, `only_mutate` | Which code gets changed | List the code where a mistake is expensive. The rest can wait |
| `do_not_mutate`, `# pragma: no mutate` | What is hidden from the count | Ask for a reason next to each one. Without a reason, remove it and look |
| `mutate_only_covered_lines = true` | Leaves out lines that no test reaches | Good for a first look. It also hides code with no tests, so watch coverage as well |
| `type_check_command` | Skips testing mutants that a type checker rejects | Saves time on typed code. It works with mypy and pyrefly, not with ty. The exported counts leave these out, so total minus killed counts them as unnoticed |
| `disable_mutation_types = ["string"]` | Stops changing text | Fine for log messages. Not when a text is a status that other code reads |
| `timeout_constant` | How long a mutant may take | Raise it when shared fixtures are slow, as in step 6 |
| `process_isolation = "forkserver"` | How each run is started | Leave the default. The mutmut README suggests this one if runs hang or crash |
| A script after `mutmut run` | Whether survivors fail the build | If there is none, nothing is enforced |
| Which counts the script adds up | Whether "no tests" and timeouts pass quietly | Use total minus killed |

## Dos and don'ts

This section is the short version to take with you.

✅ **Do** start with one important module, not the whole project.

✅ **Do** read each survivor as a question, and look for the answer in the rules, not in the code.

✅ **Do** test the last value inside every limit and the first one outside it.

✅ **Do** delete code that no test can make matter.

✅ **Do** limit an agent to one test file, and read what it wrote there.

✅ **Do** stop and look when an agent's new test fails. It may have found a bug.

✅ **Do** count everything that wasn't killed, not only the survivors.

✅ **Do** start from an empty `mutants/` now and then.

❌ **Don't** aim for 100%. Some survivors are harmless, and chasing them makes tests worse.

❌ **Don't** take 0 survivors as proof that the code is right. It shows that the tests notice the changes mutmut tried.

❌ **Don't** let an agent copy the expected value from the code it's testing.

❌ **Don't** accept `# pragma: no mutate` without a reason beside it.

❌ **Don't** trust a timeout until you have tried a longer limit.

❌ **Don't** expect `mutmut run` to fail your build. Add a script that does.

## Versions

This section lists what everything was run with.

| Tool or package | Version | What it's for |
|---|---|---|
| mutmut | 3.10.0 | Makes the mutants and runs the tests on them |
| pydantic, pydantic-settings | 2.14.4, 2.16.4 | Data models, and the settings of the gate |
| pytest, pytest-cov | 9.2.0, 7.1.0 | Runs the tests, measures coverage |
| Python | 3.13.18 | What everything was run on |
| Ruff, ty | 0.17.8, 1.5.0 | Lint and format, type checks |
| uv | 0.11.32 | Installs the packages. Any recent version should do |

## The pyproject.toml this post was written against

The full file, from [the example's folder](https://github.com/seanreed1111/seanreed1111.github.io/blob/b85af6ce987159f5d5a7076aebe9369b0a9c48ef/code/mutmut-mutation-testing-for-beginners/pyproject.toml). The exact version of every package it pulls in is in the [`uv.lock`](https://github.com/seanreed1111/seanreed1111.github.io/blob/b85af6ce987159f5d5a7076aebe9369b0a9c48ef/code/mutmut-mutation-testing-for-beginners/uv.lock) beside it.

```toml
[build-system]
requires = ["hatchling==1.33.0"]
build-backend = "hatchling.build"

[project]
name = "mutmut-mutation-testing-for-beginners"
version = "0.1.0"
description = "Find out what passing tests miss, with mutmut, and use that to check the tests an AI agent writes."
readme = "README.md"
license = "MIT"
license-files = ["LICENSE"]
requires-python = ">=3.13"
dependencies = [
    "pydantic==2.14.4",
    "pydantic-settings==2.16.4",
]

[dependency-groups]
dev = [
    "mutmut==3.10.0",
    "pytest==9.2.0",
    "pytest-cov==7.1.0",
    "ruff==0.17.8",
    "ty==1.5.0",
]

[tool.hatch.build.targets.wheel]
packages = ["src/refund_desk", "src/mutation_loop"]

[project.scripts]
trick-the-gate = "mutation_loop.demo:main"
mutation-gate = "mutation_loop.ci_gate:main"

[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["src"]  # so that a copy of this folder tests its own code

[tool.ruff]
line-length = 100
extend-exclude = ["mutants", "cost-cap-run"]

[tool.ruff.lint]
select = ["E", "F", "W", "I", "B", "UP", "SIM", "RUF", "TID"]

[tool.ruff.lint.flake8-tidy-imports.banned-api]
"os.environ".msg = "Read configuration through mutation_loop.settings."
"os.getenv".msg = "Read configuration through mutation_loop.settings."

[tool.ty.src]
exclude = ["mutants", "steps", "cost-cap-run"]

[tool.mutmut]
source_paths = ["src/refund_desk"]
pytest_add_cli_args_test_selection = ["tests/refund_desk"]
```
