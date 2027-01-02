---
title: "Which of your repos is worth mutation testing?"
description: Mutation testing shows what your tests miss, but on the wrong code it wastes your time. How I got from 17 repositories to three files and eight real gaps, why three of my first four conclusions were wrong, and a checklist for your own code.
pubDate: 2027-01-01
isDateHidden: true
topic: claude-code-tooling
tags: [testing, code-quality, tutorial]
---

**In short:** automated tests are supposed to warn a team when something breaks. Mutation testing checks whether they would: a tool makes small mistakes in a program on purpose and reports the ones that no test noticed. This post is about where to use it, and how to read what comes back without fooling yourself.

**The problem it solves:** the tool is thorough, and that makes it slow and wordy. Point it at the wrong code, and you wait a long time for a list that nobody acts on. Point it at the right code, and it shows you the few places where a mistake would reach your users in silence.

**What the post shows:** how I went from 17 of my own projects to three files in one of them, an [AI code reviewer](https://github.com/seanreed1111/agentic-code-review-bot) that I'm still building. Its job is to keep serious bugs in view, so a silent mistake in its rules could hide one. The tool tried 603 mistakes there. All but 35 were noticed, and of those 35 only eight were worth a test. Three new tests cover all eight.

**Where it stands:** the [new tests](https://github.com/seanreed1111/agentic-code-review-bot/pull/5), the [script that compares projects](https://github.com/seanreed1111/seanreed1111.github.io/tree/2fcc9438ea660cc3b602b1ca6bda1324e7c633fe/code/choose-a-repo-for-mutation-testing) and the full results are public, under the MIT license. You can repeat every run for free. No AI model is called anywhere.

The rest of this post is for developers. It builds on [my first post about mutmut](/blog/mutmut-mutation-testing-for-beginners/), which explains the tool step by step. You can read this one first, because the next section has the terms you need.

## Contents

- [The words you need](#the-words-you-need)
- [The checklist](#the-checklist)
- [Set up](#set-up)
- [Step 1: find where the decisions are](#step-1-find-where-the-decisions-are)
- [Step 2: ask what the numbers can't tell you](#step-2-ask-what-the-numbers-cant-tell-you)
- [Step 3: run it on three files](#step-3-run-it-on-three-files)
- [Step 4: ask the other tests first](#step-4-ask-the-other-tests-first)
- [Step 5: sort what is left](#step-5-sort-what-is-left)
  - [A real gap](#a-real-gap)
  - [Only wording](#only-wording)
  - [Makes no difference](#makes-no-difference)
  - [Too small to matter](#too-small-to-matter)
  - [My first list was mostly wrong](#my-first-list-was-mostly-wrong)
- [Step 6: write the tests and measure again](#step-6-write-the-tests-and-measure-again)
  - [A catch that wasn't one](#a-catch-that-wasnt-one)
- [Dos and don'ts](#dos-and-donts)
- [Versions](#versions)
- [The pyproject.toml this post was written against](#the-pyprojecttoml-this-post-was-written-against)

## The words you need

This section defines the few terms that the rest of the post uses.

- **mutmut:** the mutation testing tool for Python that I use.
- **Mutant:** a copy of your code with one small change, such as `<` in place of `<=`.
- **Killed:** at least one test failed on the mutant, so the change was noticed.
- **Survived:** every test still passed, so nobody noticed. I also call these the misses.
- **Decision:** a place where code compares two things or combines conditions. That is where a small mistake changes what the program does.

## The checklist

This section is the result, in case it's all you came for. The steps after it show where each question comes from.

Ask these about one file, not about a whole repository. The right unit is the handful of files where your rules live.

| | Question | How to check it quickly |
|---|---|---|
| 1 | Would a mistake here cost something? | Finish this sentence: "If `<=` became `<` here, then..." |
| 2 | Does the code make decisions, in plain functions? | Count them, as in step 1. mutmut leaves functions with a decorator alone |
| 3 | Do the tests call this code directly? | Open one. Look for a normal import, not for a subprocess or an HTTP request |
| 4 | Do those tests finish in seconds, without a database or a network? | Run only them, and look at the time |
| 5 | Do they pass every time? | Run them five times |
| 6 | Does something other than the code say what is right? | A README, a spec, a table of rules |
| 7 | Will somebody change this code again? | Look at the history, and at your plans |

What a "no" means depends on the question:

- **1, 2 or 7:** leave it, or put it at the end of the list. The survivors would be harmless, or nobody would act on them.
- **3, 4 or 5:** fix that first. mutmut runs the tests hundreds of times, so it multiplies whatever is wrong with them. Often you can move the rule into a plain function and test that.
- **6:** write the rules down first. Without them, a new test can only repeat what the code does today.

## Set up

This section gets the script and the repositories, so that you can follow along. You need [uv](https://docs.astral.sh/uv/) and Git. On Windows, use WSL.

```bash
git clone https://github.com/seanreed1111/seanreed1111.github.io choose-a-repo
cd choose-a-repo
git checkout -q 2fcc9438ea660cc3b602b1ca6bda1324e7c633fe
cd code/choose-a-repo-for-mutation-testing
uv sync
./get-the-repos.sh
```

The last line clones 17 of my public repositories into `repos/`, each at the exact commit that I looked at. It takes under a minute.

## Step 1: find where the decisions are

This step finds the files that make the most decisions, because those give mutmut something to work with.

A small script does the counting. It reads the code without running it, and counts comparisons, every `and` and `or`, and conditions that are neither, such as `if is_damaged`:

```console
$ uv run where-to-look repos/*
[...]
agentic-code-review-bot
decisions  decorated  test files  file
       78          0           2  src/review_bot/policy.py
       58          4           5  src/review_bot/proof/sandbox.py
       55          0           1  src/review_bot/proof/check_test.py
[...]
claude-plugins-for-python-devs
decisions  decorated  test files  file
      333          0           0  hooks/gate.py  (subprocess)
      165          0           2  plugins/code-health/server/src/codehealth/analysis.py
[...]
```

- **decisions:** how many there are in functions that mutmut changes.
- **decorated:** how many more sit in functions with a decorator, such as `@property` or a FastAPI route. mutmut doesn't touch those. The exception is a lone `@staticmethod` or `@classmethod`, which counts as plain.
- **test files:** how many test files import this one. A 0 means that you have to open the tests: they may load the file in some other way.
- **In brackets:** what the file itself imports to reach a database, a network, a model or another program.

To scan a project of your own, give its folder instead: `uv run where-to-look ~/code/my-project`.

In the 17 repositories, 470 files hold 7,263 decisions that mutmut can reach. Nobody wants to read the survivors of that. The top of each list is a much shorter place to start.

```mermaid
flowchart TD
  accTitle: Step 1, from repositories to candidate files
  accDescr: 17 repositories go into a script that counts decisions. What comes out is the handful of files in each repository with the most decisions.
  R["17 repositories,<br/>470 files"] --> W["where-to-look<br/>counts decisions"]
  W --> C["The top files<br/>of each one"]
```

## Step 2: ask what the numbers can't tell you

This step takes the best-looking files and puts the checklist to them. Most of them drop out.

| File | Decisions | What decided it |
|---|---|---|
| The hooks of my Claude Code plugin, [`gate.py`](https://github.com/seanreed1111/claude-plugins-for-python-devs/blob/b25cbbbe24b0929b0dcf88fcea485955cc123c85/hooks/gate.py) | 333 | **Question 3.** It has plenty of tests, but none of them imports it. They load the file by its path, or start it as a separate program |
| The code health checks, [`analysis.py`](https://github.com/seanreed1111/claude-plugins-for-python-devs/blob/b25cbbbe24b0929b0dcf88fcea485955cc123c85/plugins/code-health/server/src/codehealth/analysis.py) | 165 | **Question 1.** It passes the other six, but a wrong score is a nuisance and not a danger. So it comes second |
| The loan book of a loan agent, [`service.py`](https://github.com/seanreed1111/durable-loan-agent-mcp-hitl/blob/ea0b8ca28df052e58a65c01a9eb89c8ded72db80/src/loan_desk/loanbook/service.py) | 148 | **Question 4.** It has the highest stakes of all, but every test needs a real Postgres in Docker |
| The message checks of a practice project, [`models.py`](https://github.com/seanreed1111/toy-agent-harness/blob/a0feaf1170d370f8c610f7cddda44423672bfa38/src/intermediate_agentic_harness/models.py) | 109 | **Question 7.** The project is finished |
| The rules of the code reviewer, [`policy.py`](https://github.com/seanreed1111/agentic-code-review-bot/blob/79c072691a0bd774cbe3a66b449240ca74111f2a/src/review_bot/policy.py) | 78 | **Yes to all seven** |

The biggest file was the worst choice. mutmut first runs the tests once and writes down which test reaches which function. Both ways of testing that file get in the way:

- **Loaded by its path:** the tests know the module as `gate`, and mutmut knows it as `hooks.gate`. I tried it, and mutmut stopped with a message that says so.
- **Started as a separate program:** mutmut doesn't record what happens in there. On a tiny example with a good test, it reported "no tests" for the function and never tried its mutants.

`policy.py` is the file where the code reviewer decides how serious a problem is and where to show it. Here is how it does on the checklist:

1. **Cost:** with one `or` turned into an `and`, a critical bug could end up where nobody looks. Keeping those in view is the main promise of the project.
2. **Decisions:** 78, all in plain functions.
3. **Direct tests:** `test_policy.py` imports it and calls its functions.
4. **Fast:** no database, no network, no container.
5. **Every time:** yes, as far as five runs can show.
6. **Rules:** the [README](https://github.com/seanreed1111/agentic-code-review-bot/blob/79c072691a0bd774cbe3a66b449240ca74111f2a/README.md#how-it-works) says what must happen to a critical finding.
7. **Changes:** most of the project is still to be built.

I added two smaller files that it depends on. [`gate.py`](https://github.com/seanreed1111/agentic-code-review-bot/blob/79c072691a0bd774cbe3a66b449240ca74111f2a/src/review_bot/gate.py) checks that the code a finding quotes really exists. [`cited_code.py`](https://github.com/seanreed1111/agentic-code-review-bot/blob/79c072691a0bd774cbe3a66b449240ca74111f2a/src/review_bot/proof/cited_code.py) works out which lines a test has to run before it proves anything about a finding. If either is wrong, the rules decide on bad facts. Both pass the checklist too, with one weak spot: the tests of `gate.py` start git many times. That is quick, and it still came back to bite me, as you'll see in step 6.

```mermaid
flowchart TD
  accTitle: Step 2, the checklist added
  accDescr: The candidate files from step 1 go through the seven questions. Files with no stakes are left alone. Files with slow or indirect tests are fixed first. Three files of one repository remain.
  R["17 repositories,<br/>470 files"] --> W["where-to-look<br/>counts decisions"]
  W --> C["The top files<br/>of each one"]
  C --> Q{"Seven<br/>questions"}
  Q -->|"no to 1, 2 or 7"| L["Leave it"]
  Q -->|"no to 3, 4, 5 or 6"| F["Fix that first"]
  Q -->|"yes to all"| T["Three files<br/>of one repository"]
```

## Step 3: run it on three files

This step runs mutmut on those three files, with only the three test files that belong to them.

The settings say what to change and which tests to run:

```toml
[tool.mutmut]
source_paths = ["src/review_bot"]
only_mutate = ["src/review_bot/policy.py", "src/review_bot/gate.py", "src/review_bot/proof/cited_code.py"]
pytest_add_cli_args_test_selection = ["tests/unit/test_policy.py", "tests/unit/test_gate.py", "tests/unit/test_cited_code.py"]
also_copy = ["evals", "examples", "tests"]
timeout_constant = 20.0
```

`also_copy` is there because mutmut works in a copy of the project, and these tests need files from outside `src`. The last line gets [its own section](#a-catch-that-wasnt-one). If your run takes longer than five minutes, raise it.

The code reviewer insists on uv 0.14.0, so `uvx` fetches exactly that version for the install. It doesn't touch the uv that you have:

```bash
git clone https://github.com/seanreed1111/agentic-code-review-bot
cd agentic-code-review-bot
git checkout -q 79c072691a0bd774cbe3a66b449240ca74111f2a
cat ../review-bot-run/mutmut-settings.toml >> pyproject.toml
uvx uv@0.14.0 add --dev mutmut==3.10.0
source .venv/bin/activate
mutmut run
```

Those three test files hold 99 tests, and together they reach every line of `policy.py` and `cited_code.py`, and all but one of `gate.py`. By the usual measure there is nothing left to do.

```console
603/603  🎉 568 🫥 0  ⏰ 0  🤔 0  🙁 35  🔇 0  🧙 0
```

**603 mutants, 568 killed, 35 survived**, in about two and a half minutes on four cores.

## Step 4: ask the other tests first

This step throws out the false alarms before you spend time on them.

I ran only three test files because that is quick. The price is that a survivor now means "these three files didn't notice". The project has 17 other unit test files, and one of those may well have noticed. Rerunning all 603 mutants with every test would be slow, but the 35 survivors are enough:

```bash
mutmut results | sed 's/: survived//' > /tmp/missed.txt
sed -i 's|^pytest_add_cli_args_test_selection.*|pytest_add_cli_args_test_selection = ["tests/unit"]|' pyproject.toml
rm -rf mutants
mutmut run $(cat /tmp/missed.txt)
```

It took four and a half minutes, and eight of the 35 were killed. Among them were all three mutants that broke a citation of the very first or last line of a file. The tests of the gate never try that. The tests of the whole pipeline do, and 11 of them failed.

**27 of 603 changes got past every unit test.** That is the list to work on.

```mermaid
flowchart TD
  accTitle: Steps 3 and 4, a quick run and then a second opinion
  accDescr: mutmut runs on three files with three test files and leaves 35 survivors. Those 35 run again with all unit tests, which kill 8. 27 are left to sort.
  T["Three files,<br/>603 mutants"] --> M["mutmut with<br/>3 test files"]
  M --> S["35 survived"]
  S --> A["mutmut again,<br/>all unit tests"]
  A --> K["8 killed:<br/>false alarms"]
  A --> L["27 left<br/>to sort"]
```

## Step 5: sort what is left

This step goes through the 27 and decides what each one deserves. They fall into four groups, and only the first needs tests.

| Group | Mutants | What to do |
|---|---|---|
| [A real gap](#a-real-gap) | 8 | Write a test |
| [Only wording](#only-wording) | 7 | Leave it |
| [Makes no difference](#makes-no-difference) | 9 | Leave it, or simplify the code |
| [Too small to matter](#too-small-to-matter) | 3 | Leave it |

The [full list](https://github.com/seanreed1111/seanreed1111.github.io/blob/2fcc9438ea660cc3b602b1ca6bda1324e7c633fe/code/choose-a-repo-for-mutation-testing/review-bot-run/how-the-27-were-sorted.md) has every mutant by name with the reason for its group. To look at one yourself, run `mutmut show` with its name.

For each survivor I asked two questions, in this order: **can this change what the program does?** And if so, **would anybody care?**

### A real gap

Eight mutants change something that matters to the reader of a review. They come down to three spots.

**The comment lands on the wrong line.** A finding can quote several lines. The bot should put its comment at the quoted line nearest to the one that the finding names:

```python
line = min(near, key=lambda number: abs(number - draft.line))
```

mutmut broke this in four ways, for example by turning the `-` into a `+`. Every test that came this way quoted only one line that was close enough, and the nearest of one is always right.

**The report gives the wrong reason.** When a second check cites a line that doesn't exist, its answer doesn't count, and the report says why. Two mutants mix up "a line it cites is not there" with "it cites no line". The tests only looked for the words "doesn't count".

**A function without a docstring causes a crash.** To see whether a line belongs to a docstring, the bot looks at the first statement of a function:

```python
is_docstring = (
    isinstance(first, ast.Expr)
    and isinstance(first.value, ast.Constant)
    and isinstance(first.value.value, str)
)
```

Turn either `and` into an `or`, and it crashes on a function that starts with an `if`. The finding then loses its proof. None of the example functions in the tests started that way, although plenty of real ones do.

**The code is right in all three places.** What was missing is the warning on the day that somebody changes it.

### Only wording

Seven mutants change the text of a message, for example to capitals. A test could pin every word. Then each time you improve a sentence, a test fails, and you learn nothing from it. Test that the right message appears, not how it is worded.

There is one exception. If other code reads the text, such as a status or a key in a dictionary, it isn't wording any more.

### Makes no difference

Nine mutants can't be killed by any test, because the code they change never decides anything. Five of them point at one line:

```python
is_outside_change=is_confirmed
and not change.touches("head", kept.path, kept.line)
and not any(change.touches(item.ref, item.path, item.line) for item in evidence),
```

This asks whether a finding is about code outside the change. The second line asks it for the finding's own line, and the third for every line in its evidence. But a finding only counts as confirmed if its own line is one of those. So the third line has always answered the question already.

mutmut found a line that could go. I deleted it in a copy, and the tests still passed. In the project I left it in, because I wanted that pull request to contain tests and nothing else.

### Too small to matter

Three mutants only show when a file has exactly a million characters, or when it has no code after line 1. I could write those tests. I don't think anybody would thank me.

### My first list was mostly wrong

Before I did any of this, I read the 35 survivors once and wrote down four real gaps. Three of the four didn't hold up:

| What I wrote down | What it turned out to be |
|---|---|
| Citing the first or last line of a file | Tested, in another file |
| Critical findings pinned to the top of the report | Tested, in another file |
| Findings outside the change | A line of code that decides nothing |
| Picking the nearest quoted line | A real gap |

All four looked equally convincing in the diff. The two checks that sorted them out take minutes: run the survivors against all the tests, and try to describe an input for which the answer changes. **If you can't name such an input, you don't have a gap yet.**

```mermaid
flowchart TD
  accTitle: Step 5, sorting the survivors
  accDescr: For each survivor of all tests, ask whether any input gives a different result. If not, leave it or simplify the code. If yes, ask whether anybody would notice. If not, leave it. If yes, write a test.
  L["27 left<br/>to sort"] --> Q1{"Is there an input<br/>that gives a<br/>different result?"}
  Q1 -->|"no: 9"| D["Leave it, or<br/>simplify the code"]
  Q1 -->|"yes"| Q2{"Would anybody<br/>care?"}
  Q2 -->|"no: 7 wording,<br/>3 too small"| N["Leave it"]
  Q2 -->|"yes: 8"| T["Write a test"]
```

## Step 6: write the tests and measure again

This step closes the eight gaps and checks that they're really closed.

Three tests are enough. This one is for the nearest line:

```python
async def test_the_evidence_nearest_to_the_cited_line_decides_where_a_finding_goes(check):
    both = draft(cite("app.py", 7, "line 7"), cite("app.py", 9, "line 9"))
    (found,) = await check(both.model_copy(update={"line": 9}))
    assert found.line == 9
```

It quotes two lines instead of one. That is the whole trick, and it catches all four mutants. The other two are just as small, and all three are in [the pull request](https://github.com/seanreed1111/agentic-code-review-bot/pull/5). To measure them with all unit tests, take the test files from there:

```bash
git fetch -q origin 0ae65f36081777e5f4e1c8e683ecb207e759929f
git checkout -q FETCH_HEAD -- tests/unit
rm -rf mutants
mutmut run $(cat /tmp/missed.txt)
```

For the first row of this table, put the three test files back into the setting and run `mutmut run` without the list.

| 603 mutants | Missed before | Missed after |
|---|---|---|
| By the three test files | 35 | 25 |
| By all unit tests | 27 | 17 |

Ten fewer, not eight, because the test for the two reasons also happens to notice two changes in wording. The 17 that are left are five in wording, nine that make no difference and three too small to matter. **I stop here.** The number isn't the goal. A list on which I can defend every line is.

### A catch that wasn't one

One of my runs said 24 instead of 25. A mutant that no test can kill had been killed.

I ran it three more times by itself, and it survived each time. So some test had failed for a reason that had nothing to do with the mutant. It took a while to find out why.

mutmut gives each mutant a time limit. When the time is up, it sends a stop signal to the process with that number. In version 3.10.0 it does so even if that mutant finished long ago, because it never takes the timer back. Normally nobody has that number by then. But these tests start git thousands of times, and my machine has only 32,768 process numbers to give out, so they come round again within minutes. I logged the signals, and there it was: a stop signal for a finished mutant had hit a git command in another mutant's test.

The setting `timeout_constant = 20.0` makes the time limit at least five minutes. That is longer than the whole run took here, so no old timer can go off. The run after that had no stray signal. The price is that a mutant that really hangs holds things up for just as long, and here none does.

You may never meet this one. `cat /proc/sys/kernel/pid_max` shows how many numbers your machine has, and on many it's over four million. The lesson is more general: **a test that fails for an unrelated reason looks exactly like a catch.** Question 5 of the checklist finds tests that are unreliable by themselves. It wouldn't have found this, because it only happens while mutmut runs. So repeat the mutmut run as well before you trust its number, above all if your tests start other programs.

## Dos and don'ts

This section is the short version to take with you.

✅ **Do** choose files, not repositories. Three files were enough here.

✅ **Do** start with the code whose mistakes nobody would see.

✅ **Do** open one test before you start, and check that it calls the code directly.

✅ **Do** run the survivors against all your tests before you read them.

✅ **Do** name an input that gives a different result before you call something a gap.

✅ **Do** repeat a run before you publish or act on its number.

❌ **Don't** pick the file with the most decisions just because it has the most.

❌ **Don't** count on tests that start your code as a separate program. mutmut doesn't record what they reach.

❌ **Don't** pin the wording of a message to kill a mutant.

❌ **Don't** mix new tests with changes to the code in one pull request. The reader should see that the tests pass on the code as it was.

❌ **Don't** chase the last survivors. Write down why you left them, and stop.

## Versions

This section lists what everything was run with.

| Tool or package | Version | What it's for |
|---|---|---|
| mutmut | 3.10.0 | Makes the mutants and runs the tests on them |
| pytest, pytest-asyncio | 9.2.0, 1.5.0 | Run the tests of the code reviewer |
| Hypothesis | 6.179.0 | Makes up inputs for one of those tests |
| pytest-cov | 7.1.0 | Measured the coverage in step 3 |
| pydantic, pydantic-settings | 2.14.4, 2.16.4 | Data models and settings, in both projects |
| Python | 3.13.18 | What everything was run on |
| Ruff, ty | 0.17.8, 1.5.0 | Lint and format, type checks |
| uv | 0.11.32, and 0.14.0 for the code reviewer | Installs the packages |

## The pyproject.toml this post was written against

The full file of the script, from [its folder](https://github.com/seanreed1111/seanreed1111.github.io/blob/2fcc9438ea660cc3b602b1ca6bda1324e7c633fe/code/choose-a-repo-for-mutation-testing/pyproject.toml). The exact version of every package it pulls in is in the [`uv.lock`](https://github.com/seanreed1111/seanreed1111.github.io/blob/2fcc9438ea660cc3b602b1ca6bda1324e7c633fe/code/choose-a-repo-for-mutation-testing/uv.lock) beside it. The code reviewer has [its own](https://github.com/seanreed1111/agentic-code-review-bot/blob/79c072691a0bd774cbe3a66b449240ca74111f2a/pyproject.toml).

```toml
[build-system]
requires = ["hatchling==1.33.0"]
build-backend = "hatchling.build"

[project]
name = "choose-a-repo-for-mutation-testing"
version = "0.1.0"
description = "List the files of a Python project that make the most decisions, to choose where mutation testing is worth it."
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
    "pytest==9.2.0",
    "ruff==0.17.8",
    "ty==1.5.0",
]

[tool.hatch.build.targets.wheel]
packages = ["src/where_to_look"]

[project.scripts]
where-to-look = "where_to_look.cli:main"

[tool.pytest.ini_options]
testpaths = ["tests"]

[tool.ruff]
line-length = 100

[tool.ruff.lint]
select = ["E", "F", "W", "I", "B", "UP", "SIM", "RUF", "TID"]

[tool.ruff.lint.flake8-tidy-imports.banned-api]
"os.environ".msg = "Read configuration through where_to_look.cli.Settings."
"os.getenv".msg = "Read configuration through where_to_look.cli.Settings."
```
