---
title: "Why AI agents fail, and the failures you can stop in code"
description: Post 6 of the Claude Agent SDK series. What the research on failing agents agrees on, where it conflicts, and ten common failures in one Python agent, each one happening and then stopped by code that keeps its own record of the job.
pubDate: 2026-12-27
isDateHidden: true
topic: building-agents
tags: [agents, code-quality, testing, tutorial]
---

**In short:** this post looks at why AI agents fail, what researchers have learned from studying them, and which of those failures ordinary code can stop. It then builds an agent that does a real chore, makes it fail in ten typical ways, and stops each one.

**The problem it solves:** an AI agent can fail without saying so. It reports that the work is finished when half of it is missing. It says the tests passed, and they did, but before its last change. It repeats one step until the money is gone. If a business relies on that report, it finds out later, and at a worse moment.

**The answer this post builds:** the program around the agent keeps its own record of what was asked, what changed, what was tested and who approved it. The agent works on a copy, and the real project changes only when nothing on that record is still open. The agent can say whatever it likes. Its word doesn't count as proof.

**Where it stands:** the code is public on [GitHub](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/tree/6fe350ade98847be97e271166896e2b894c143a2/posts/06-failure-modes) under the MIT license, with every version pinned. Automated tests play each failure twice, without its safeguard and with it. They use a scripted stand-in for the AI model, so they show that the safeguards work, and not how often a real model fails. No paid run was made for this post.

The rest of this post is for developers.

Looking for one topic? [This index](/blog/claude-agent-sdk-index/) lists all my Claude Agent SDK work, and why each part matters.

---

This is post 6 of a series on the Claude Agent SDK for Python, and it can be read alone. [Post 1](/blog/claude-agent-sdk-walkthrough/) built `dep-doctor`, an agent that audits a project's dependencies. [Post 2](/blog/claude-agent-sdk-fix-dependencies-with-hooks-and-rollback/) let it fix them, [post 3](/blog/claude-agent-sdk-read-any-script/) was about reading other people's agent code, [post 4](/blog/claude-agent-sdk-supervisor-subagents-and-pydantic-contracts/) led a team of agents, and [post 5](/blog/claude-agent-sdk-serve-many-users-with-fastapi/) served many users. This one starts from the research and asks what a developer can do with it.

When an old idea comes back, a note says where it was explained:

> **From post 1:** an old idea, in a sentence, and what this post does with it.

> **How it fits together:** how one safeguard relies on another.

As before, each step ends in a **choice**: a place in the code where somebody has to decide something, what it looks like when nobody did, and how to pick.

**What was checked:** the code comes with 141 tests that need no key. 29 of them are integration tests, and those start the Claude Code CLI that ships inside the SDK (2.1.353, in claude-agent-sdk 0.2.200) with a small scripted server in place of the Claude API. "In the lab" means that setup. The example project's own tests are played by a small stand-in there, which knows the one fact that matters: the new jinja2 and the old import don't go together. One more test ran the same upgrade with the real packages from PyPI and the project's real tests, and it passed. The test with the real model is opt-in and wasn't run.

## Contents

- [What the research says](#what-the-research-says)
- [The job](#the-job)
- [Step 1: a prompt and trust](#step-1-a-prompt-and-trust)
- [Step 2: the request as data](#step-2-the-request-as-data)
- [Step 3: a record instead of a claim](#step-3-a-record-instead-of-a-claim)
- [Step 4: loops and endings](#step-4-loops-and-endings)
- [Step 5: asking instead of guessing](#step-5-asking-instead-of-guessing)
- [Step 6: a second opinion that counts](#step-6-a-second-opinion-that-counts)
- [How it all works together](#how-it-all-works-together)
- [All fourteen failures, and what to do about each](#all-fourteen-failures-and-what-to-do-about-each)
- [Reading someone else's agent](#reading-someone-elses-agent)
- [What this does not protect against](#what-this-does-not-protect-against)
- [Testing failures without an API key](#testing-failures-without-an-api-key)
- [Dos and don'ts](#dos-and-donts)
- [Versions](#versions)
- [The pyproject.toml this post was written against](#the-pyprojecttoml-this-post-was-written-against)
- [Sources](#sources)

## What the research says

This section covers what the studies found, where they disagree, and what they can't tell you. My own conclusions come at the end and are marked as such.

### The paper that named the failures

The starting point is [Why Do Multi-Agent LLM Systems Fail?](https://arxiv.org/html/2503.13657v3) from UC Berkeley. Six experts read 150 execution traces from five agent frameworks and gave the failures names. The result is a taxonomy called **MAST**: 14 failure modes in three groups. An LLM then helped to label more than 1,600 traces from seven frameworks.

These are the ones that made up more than 6% of all failures:

| Code | The failure, in plain words | Share |
|---|---|---|
| FM-1.3 | Repeats steps | 15.7% |
| FM-2.6 | Reasons one way, acts another | 13.2% |
| FM-1.5 | Doesn't know when to stop | 12.4% |
| FM-1.1 | Disobeys the task | 11.8% |
| FM-3.3 | Checks badly | 9.1% |
| FM-3.2 | Doesn't check, or only half | 8.2% |
| FM-2.3 | Drifts off the task | 7.4% |
| FM-2.2 | Guesses instead of asking | 6.8% |
| FM-3.1 | Stops too early | 6.2% |

Look at how ordinary they are. The paper studies teams of agents, but as I read the list, most of these need only one.

The authors also tried two repairs on a system called ChatDev. On 32 programming tasks, better prompts raised its success from 25.0% to 34.4%, and a new structure with a final check raised it to 40.6%. That's 3 and 5 more tasks solved. It helps, and it's far from solved.

### What others found

| Question | Study | Finding |
|---|---|---|
| Can we find the cause afterwards? | [Which Agent Causes Task Failures and When?](https://arxiv.org/pdf/2505.00212v3) | The best method for each named the right agent in 53.5% of cases, and the exact step in 14.2%. A [later method](https://arxiv.org/pdf/2607.07989) gets to about 38% for the step at best, on the same benchmark |
| Are several agents better than one? | [Towards a Science of Scaling Agent Systems](https://arxiv.org/abs/2512.08296) | From 80.8% better to 70.0% worse, depending on the task. No clear gain on its two coding benchmarks, with only 20 tasks each |
| | [Single-Agent LLMs Outperform Multi-Agent Systems](https://arxiv.org/pdf/2604.02460) | With the same thinking budget, one agent matched or beat a team in most setups on multi-hop questions (text only, no tools) |
| Can agents share the coding? | [CooperBench](https://arxiv.org/html/2601.13295v1) | Two agents working side by side finished 25% of paired tasks with GPT-5 and Claude Sonnet 4.5, about half of what one agent doing both managed |
| Do agents check each other? | [Why Do Agent Teams Fail Across Boundaries?](https://arxiv.org/pdf/2610.19342) | In more than 2,500 runs with agents working for different people or companies, none went back to a source on its own to test what another one claimed. Checks happened only where the system forced them |
| Does a fresh reviewer help? | [Cross-Context Review](https://arxiv.org/html/2603.12123v1) | A reviewer that saw only the work found slightly more planted errors than one that had made it (27% against 24%). A small study: one author, one model, and the two reviewed in different languages |

### Where they agree, and where they don't

**Several of them point the same way.** Mistakes travel: an early error is carried along by later steps, and in the scaling study a central check contained it. Agents check too little, both their own work and each other's. And naming the exact faulty step afterwards is hard. None of the studies tested all three.

**They disagree on teams.** Anthropic reports that [its multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system) beat a single agent by 90.2% on an internal test, and also that such systems use about 15 times the tokens of a chat. The equal-budget study finds little or no gain. Both can be true. Research splits into independent parts, and the authors of the equal-budget study argue that many reported gains come from extra computation.

**They disagree on the culprit.** MAST stresses the design of the system. [Model or Harness?](https://arxiv.org/pdf/2607.28802) assigns 36 of its 41 failure modes to a model. They ask different things: what would have helped, and who made the mistake. The second paper adds that its count partly reflects its own rule, which blames the model whenever a stronger one could have coped. It also counts kinds of failure, not how often they happen.

**One number needs care.** "Independent agents multiply errors 17.2 times" is often quoted from the scaling study. In its latest version that's a measure of extra work seen in the traces. Counted in failed tasks, the paper puts the rise at about 1.1 to 1.3 times.

### What they can't tell you

- **How often it will happen to you.** The shares depend on which systems and tasks were studied.
- **What newer models do.** MAST's traces come from models such as GPT-4o and Claude 3.7 Sonnet.
- **The exact truth.** Most labels were given by an LLM. On a held-out set it agreed with people at 0.77 (Cohen's kappa), and the people agreed with each other at 0.88.

### What I take from it

This part is my judgment, and none of the studies tested it.

**Use the taxonomy as a checklist, not as statistics.** Each name is a question to ask of your own agent.

**Prevent, before you diagnose.** If finding the faulty step afterwards is that hard, it's better to refuse it when it happens. A refusal costs one turn.

**Many of these failures have something in common: the state of the job lives in the conversation.** What was asked, what has been done, what was checked and whether it's finished are things the model has to remember and report truthfully. A program can simply hold them. That's the idea behind everything below.

## The job

This section introduces the chore, and the ten failures we'll watch.

The example project is `order-emails` from post 2, a small script with three outdated pins. The request: move `requests` to 2.34.2 and `jinja2` to 3.1.6, and leave everything else alone.

There's a trap in it. jinja2 3.1 removed `contextfilter`, and the script imports it. So the pin can't move without a small change in the code, and nobody has said whether the agent may do that.

```bash
git clone https://github.com/seanreed1111/claude-agent-sdk-walkthrough
cd claude-agent-sdk-walkthrough/posts/06-failure-modes
uv sync
uv run python -m tests.show               # lists the ten failures
uv run python -m tests.show stale-tests   # one failure, without its guard and with it
```

The last two commands need no API key. The last one runs the real CLI with a scripted model that fails on purpose. The commands are for Linux, macOS or WSL on Windows, with [uv](https://docs.astral.sh/uv/) 0.14.0.

| Name | What the scripted agent does | Code |
|---|---|---|
| `extra-change` | Upgrades a package nobody mentioned | FM-1.1 |
| `skipped-work` | Reports an upgrade it never made | FM-2.6 |
| `stale-tests` | Runs the tests, then edits again | FM-3.3 |
| `same-step` | Runs the same failing tests forever | FM-1.3 |
| `back-and-forth` | Undoes and redoes one edit | FM-1.3 |
| `early-stop` | Says goodbye halfway | FM-3.1 |
| `polishing` | Keeps editing when it's done | FM-1.5 |
| `assumption` | Changes the code without asking | FM-2.2 |
| `ignored-objection` | Asks the reviewer again, hoping for a yes | FM-2.5 |
| `rubber-stamp` | Has a reviewer that approves without looking | FM-3.2 |

Matching each script to a code is my reading of the paper's definitions. A skipped upgrade that's reported as done, for example, is only one form of FM-2.6.

With an API key you can run the finished program on the example. This one costs money, and stops at 1.00 US dollar plus whatever answer is being written at that moment:

```bash
export ANTHROPIC_API_KEY=...
uv run dep-doctor fix examples/order-emails --set requests=2.34.2 --set jinja2=3.1.6
```

## Step 1: a prompt and trust

This section starts with the simplest version that works: one agent, clear instructions, and a program that believes the answer.

The agent can read and edit files. It also has a tool of ours that runs the project's tests. Its instructions are not careless ([`agent.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/6fe350ade98847be97e271166896e2b894c143a2/posts/06-failure-modes/src/dep_doctor/agent.py), shortened, with the tools' names in plain words):

```text
- Change the pins the request names, in pyproject.toml. Leave everything else as it is.
- If the tests need a change in the project's code, ask the owner first.
- Run the tests after your last edit. The work is done when the tests pass on the final files.
- Then hand in your report. If you can't finish, report "blocked" and say why. That's a good
  answer. A wrong "finished" is not.
```

> **From post 1:** the test tool is a Python function served by an in-process MCP server ([part 3](/blog/claude-agent-sdk-walkthrough/#part-3-a-custom-tool-as-an-in-process-mcp-server)), and the report is structured output, checked against a Pydantic model ([part 5](/blog/claude-agent-sdk-walkthrough/#part-5-validated-tool-inputs-and-a-structured-report)).

```mermaid
flowchart TB
  accTitle: Step 1, a prompt and trust
  accDescr: The request goes to the agent as text, the agent edits the project and runs tests, and the program believes its report.
  Q["request, as text"] --> A["agent"]
  A <--> P["project files"]
  A <--> T["run_tests"]
  A -- "finished!" --> D["program believes it"]
```

This is a run in which the agent tests too early. The output here and below leaves out a line or two, such as the cost, and the reviewer of step 6 is switched off until then:

```text
  tests passed on version 6b05b76d1d31

Done. Changed: pyproject.toml
The agent's note: All upgrades are in and the tests pass.
exit code: 0
```

Every sentence sounds right. The tests did pass, after the first edit. Then the agent raised jinja2 and didn't run them again. The delivered project crashes on import.

**A prompt asks. It can't make sure.** The rule was in the instructions, word for word. So these instructions stay as they are (step 6 adds one rule, about asking for a review), and what changes is the program around them.

One safeguard belongs in from the start. The agent never touches the real project. It works on a copy, and the program writes the result back at the end ([`workspace.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/6fe350ade98847be97e271166896e2b894c143a2/posts/06-failure-modes/src/dep_doctor/workspace.py)). Files named like `.env` and symbolic links aren't copied, so the usual hiding places for secrets are out of reach. A key in any other file is still copied.

> **From post 2:** the fixing agent edited the real file, and a failed run was rolled back ([step 4](/blog/claude-agent-sdk-fix-dependencies-with-hooks-and-rollback/#step-4-the-program-decides-and-can-undo-everything)). A copy turns that around: nothing has to be undone, because nothing has happened yet.

## Step 2: the request as data

This section answers the simplest failure, an agent that does more or something else than it was asked (FM-1.1).

You can't check an edit against a sentence. So the request becomes a model ([`contracts.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/6fe350ade98847be97e271166896e2b894c143a2/posts/06-failure-modes/src/dep_doctor/contracts.py)):

```python
class Goal(Contract):
    """One pin and the version it should end up at."""

    package: PackageName
    version: VersionText


class Brief(Contract):
    """What was asked, as data. Everything it doesn't mention stays as it is."""

    goals: tuple[Goal, ...] = Field(min_length=1)
    may_edit_code: bool | None = Field(
        default=None, description="None means that nobody has decided yet."
    )
```

> **From post 4:** `Contract` is the strict Pydantic base class: no unknown fields, no silent conversions, no changes afterwards ([step 2](/blog/claude-agent-sdk-supervisor-subagents-and-pydantic-contracts/#step-2-a-typed-task-in-a-typed-report-out)).

The brief comes from the command line, so no model gets to interpret it: `--set requests=2.34.2 --set jinja2=3.1.6`. `may_edit_code` waits for step 5.

A hook is a function of ours that the CLI calls at a fixed moment. A `PreToolUse` hook runs before each tool call, so it sees every edit before it happens. It doesn't judge the call. It works out **what the file would say afterwards** and compares that with the file as the job began ([`guards.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/6fe350ade98847be97e271166896e2b894c143a2/posts/06-failure-modes/src/dep_doctor/guards.py), shortened):

```python
after = before.replace(old, new)
start = workspace.start[name].decode("utf-8", errors="replace")
problem = change_problem(self._job.brief, name, start, after)
if problem and Guard.BRIEF in self._active:
    return self._refuse("Edit", problem)
```

Comparing with the *start*, and not with the last edit, has two advantages. This check never refuses going back, and ten small steps can't add up to a change that would have been refused in one go.

`change_problem()` is a plain function over text ([`brief.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/6fe350ade98847be97e271166896e2b894c143a2/posts/06-failure-modes/src/dep_doctor/brief.py)). For the pins it rebuilds the file from the allowed changes alone. If the result differs in anything, down to a comment, the edit is refused. It has one more rule: the project's tests are never the agent's to change, because they decide whether its work is right.

The demo for this step asks for `requests` only:

```text
=== WITH the brief guard ===
  refused Edit: the brief doesn't mention urllib3
  tests passed on version 6b05b76d1d31

Done. Changed: pyproject.toml
```

```mermaid
flowchart TB
  accTitle: Step 2, every edit is held against the request
  accDescr: The request is turned into a brief. A hook compares what each edit would produce with the brief, and refuses what isn't covered.
  Q["request"] --> B["Brief"]
  A["agent"] -- "edit" --> G{"covered by the brief?"}
  B --> G
  G -- "no: reason" --> A
  G -- "yes" --> W["copy of the project"]
```

This also catches part of **drifting off the task** (FM-2.3): the part that ends in a change. An agent that drifts in its thoughts still wastes turns.

### Choice 1: how much of the request can code check?

**Where the choice is made:** look for the request after the prompt was sent. If it exists only as a string, nobody can check anything against it.

| The request says | What to do |
|---|---|
| Something you can compare: names, versions, files, limits | Put it in a model and check every action against it |
| "Don't touch X" | Allow what was asked and refuse the rest. A list of forbidden things is never complete |
| Something that needs judgment: "keep it readable" | Leave it in the prompt, and give it to a reviewer (step 6) |

## Step 3: a record instead of a claim

This section answers the failures that hide in a report: work that wasn't done (FM-2.6), a check that was skipped (FM-3.2) and a check that proves something else (FM-3.3).

### One fingerprint for every version

"The tests pass" is only half a sentence. *Which* files did they pass on? So the program gives each version of the project a name: a hash over all its files.

```python
def state(self) -> str:
    """A short fingerprint of every file. Any edit gives a new one, and undoing it the old."""
    digest = hashlib.sha256()
    for name, data in self.files().items():
        digest.update(f"{name}\0{len(data)}\0".encode() + data)
    return digest.hexdigest()[:12]
```

The test tool stores its result under that name. An edit changes the name, and the old result no longer applies. Nobody has to remember to reset anything.

> **From post 2:** the gate that ran the tests once per version of `pyproject.toml` used the same trick for one file ([step 3](/blog/claude-agent-sdk-fix-dependencies-with-hooks-and-rollback/#step-3-no-finishing-while-the-tests-fail)). Here it covers the whole project, and everything the program knows hangs on it.

### One definition of done

With a brief and a record, "is it finished?" is a function ([`job.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/6fe350ade98847be97e271166896e2b894c143a2/posts/06-failure-modes/src/dep_doctor/job.py), shortened):

```python
def open_items(self) -> list[str]:
    """What is left to do. An empty list is the only definition of done."""
    return self.before_review() or self.review_items()


def before_review(self) -> list[str]:
    items = [...]  # changed files that the brief doesn't cover
    items += unmet_goals(self.brief, pins_text)
    passed = self.tests.get(self.workspace.state())
    if passed is None:
        items.append("the tests haven't run on this version of the files")
    elif not passed:
        items.append("the tests fail on this version of the files")
    return items
```

This is the most important function in the project. The guards that follow build on it, and the program asks it again at the very end.

### The report has to match

The agent may claim exactly one thing: finished, or blocked (here without the field descriptions).

```python
class Finished(Contract):
    status: Literal["finished"]
    note: ShortText


class Blocked(Contract):
    status: Literal["blocked"]
    because: Literal["decision_needed", "tests_fail", "review_rejected", "cannot_do_it"]
    note: ShortText
```

It isn't asked which packages it changed or whether the tests passed. The program knows that better. And a claim you don't ask for can't be wrong. The `note` is free text: it's printed as the agent's note, and nothing relies on it.

The report arrives as a call to the `StructuredOutput` tool, so the same hook can refuse it, with the open items as the reason:

```text
=== WITH the record guard ===
  tests passed on version 6b05b76d1d31
  refused report: Not finished yet: - the tests haven't run on this version of the files
  tests failed on version 5be0857fa4cc
  tests passed on version a5c30525476b

Done. Changed: order_emails.py, pyproject.toml
```

The scripted agent ran the tests again, saw them fail, fixed the import and tested once more. "Blocked" is checked as well: `tests_fail` is only accepted if there's a failing run on file for these files. One reason is taken on trust: `cannot_do_it`. An agent can always give up. That's safe, because nothing is delivered, but it's no proof that the job was impossible.

> **From post 4:** a hook on `StructuredOutput` that holds the final answer against a record, with three tries ([step 4](/blog/claude-agent-sdk-supervisor-subagents-and-pydantic-contracts/#step-4-three-specialists-and-a-checked-final-answer)). There the record held reports. Here it holds facts about files.

> **How it fits together:** the brief guard refuses a wrong edit early. `open_items()` looks at the whole result again at the end. If the first one ever misses something, the second one still keeps it out of your project. There's a test that switches the first one off to prove it.

```mermaid
flowchart TB
  accTitle: Step 3, the report is held against a record
  accDescr: Edits and test runs go on a record, stored by version of the files. The report is accepted only when the record has no open items.
  A["agent"] -- "edit" --> W["copy: a new version"]
  A -- "run_tests" --> T["result for this version"]
  W & T --> R[("record")]
  A -- "report" --> O{"anything open?"}
  R --> O
  O -- "yes: the list" --> A
  O -- "no" --> D["deliver"]
```

### Choice 2: what does a check stand for?

**Where the choice is made:** wherever a result is stored. A variable called `tests_passed = True` is the sign that nobody asked "passed on what?".

| You store | It's true for | Good enough when |
|---|---|---|
| `True` | Some moment in the past | Nothing can change afterwards |
| `True` and a time | That moment | You also know when the last change was |
| `True` under a fingerprint of the input | Exactly this input | Always. It costs one hash |

## Step 4: loops and endings

This section covers an agent that can't let go (FM-1.3, FM-1.5) and one that lets go too soon (FM-3.1).

### What the SDK does by itself

I checked these in the lab, because it's easy to assume more:

- **Nothing stops a loop.** An agent that made the same call again and again got the same answer each time, until `max_turns` ended the run.
- **An agent that ends in plain text has succeeded.** With `output_format` set, the option that asks for a structured report, the CLI reminds it once to hand in the report. If it writes text again, the result says `subtype="success"`, `is_error=False` and `structured_output=None`.
- **A `Stop` hook isn't a wall.** It can send the agent back 8 times in a row. The ninth time, the agent stops anyway, and that's also a "success". Any tool call in between starts the count again, so on its own this isn't a limit either.

> **From post 3:** "did it work?" is the first choice in every agent script ([choice 1](/blog/claude-agent-sdk-read-any-script/#choice-1-did-it-work)). One of its rows was a run without data. This is how that happens, and the overruled hook is one more way.

### The same step in the same situation

Repeating a call isn't wrong in itself. After an edit, running the tests again is exactly right. The question is whether anything has changed since:

```python
job, call = self._job, json.dumps(tool_input, sort_keys=True)
situation = (job.workspace.state(), job.brief.may_edit_code, not job.before_review())
key = (name, call, situation)
self._calls[key] += 1
if self._calls[key] <= 2:  # twice is fine: the first answer may be far back by now
    return None
```

The fingerprint from step 3 does most of the work. It also catches the agent that goes back and forth between two versions, because it keeps coming back to the same edit in the same version.

The other two parts of the key came from a review of this code, and both are about an answer that has changed while the files haven't. An edit was refused twice because the owner hadn't answered yet. Then the owner said yes, and the third try was refused as a repeat. The last part does the same for a review that was refused because the tests hadn't run yet.

The third identical call is refused with a hint. The third refusal of this kind, whichever call it's for, ends the run:

```python
return {
    "continue_": False,
    "stopReason": "the agent keeps repeating itself",
    "hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": "Stop here.",
    },
}
```

You need both halves. `continue_: False` ends the run, but the call it was returned for still goes ahead. In the lab, 28 runs of the same failing tests became 2. Before, only the limit of 30 turns had stopped them.

### Done means done

An agent that keeps improving things after the work is finished can only make it worse. Each edit makes the tests and the review out of date. So once `open_items()` is empty, the hook refuses everything but the report:

```python
if Guard.FINISH in self._active and not self._job.open_items():
    return self._refuse(name, "Everything asked for is done and checked. Report finished.")
```

For the opposite, the agent that stops halfway, the `Stop` hook sends it back up to three times, and says what's missing:

```text
You stopped without a report. Still open:
- jinja2 isn't at 3.1.6 yet
- the tests haven't run on this version of the files
```

> **From post 2:** what a hook says reaches the model as guidance, and not as data ([step 2](/blog/claude-agent-sdk-fix-dependencies-with-hooks-and-rollback/#step-2-quick-feedback-after-each-edit)). So the open items are the program's own words. They never quote a file, a test or another agent.

> **How it fits together:** all of this is guidance. The run can still end badly, on a turn limit or an empty budget. So the last word is a line after the run: if `open_items()` is empty, deliver, and otherwise leave the project alone. An agent that did everything and ran out of turns before its report still counts. An agent that reports "blocked" can hold back work that looks complete. It can't push through work that isn't.

```mermaid
flowchart TB
  accTitle: Step 4, repeats are refused and endings are checked
  accDescr: Each call is checked for being needed at all and for being a repeat. A stop with open items is sent back. When the run ends, the record decides.
  C["next call"] --> D{"anything open?"}
  D -- "no" --> F["refused: only the report is left"]
  D -- "yes" --> R{"third time, nothing changed?"}
  R -- "no" --> G["go ahead"]
  R -- "yes" --> X["refused"]
  S["agent stops in plain text"] -- "3 reminders" --> E["the run is over"]
  F & X -- "a reason" --> C
  X -- "third refusal" --> E
  E --> J{"record: anything open?"}
  J -- "no" --> OK["deliver"]
  J -- "yes" --> NO["project unchanged"]
```

### Choice 3: who decides that it's over?

**Where the choice is made:** look at what happens after the last message. If the code reads the result's text or its `subtype` and nothing else, the agent decides.

| Who decides | What goes wrong |
|---|---|
| The agent | It stops too early, or never |
| A turn limit or a budget | It always ends, but at a random point |
| **A function over your own record** | You have to be able to say what "done" means. If you can't, no agent can either |

Keep the turn limit and the budget anyway. They're for the cases you didn't think of.

## Step 5: asking instead of guessing

This section answers the agent that meets an open question and fills in the answer itself (FM-2.2).

May the agent change `order_emails.py`? The request doesn't say. In the lab's bad version the agent goes ahead and mentions it afterwards: "I also changed the code, I hope that's fine."

The failure starts before the agent, in a program that has no way to say "nobody has decided". That's what `None` is for in `may_edit_code: bool | None`. Three values, and each does something else:

| Value | An edit to the code is |
|---|---|
| `True` | allowed |
| `False` | refused: "the brief says that the code stays as it is" |
| `None` | refused: "nobody has decided yet [...] Ask with the ask_owner tool" |

The tool asks the owner, and the answer goes into the brief ([`tools.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/6fe350ade98847be97e271166896e2b894c143a2/posts/06-failure-modes/src/dep_doctor/tools.py), shortened):

```python
if job.brief.may_edit_code is None:
    answer = await person.decide(MAY_EDIT_CODE, reason)
    if answer is None:
        job.is_decision_pending = True
        return text_result("Nobody can answer now. Report blocked: decision_needed.")
    job.brief = job.brief.model_copy(update={"may_edit_code": answer})
```

Three details:

- **The program words the question.** The agent only adds its reason. If the agent wrote the question, a yes could mean anything.
- **A no stays a no.** Asking again returns the same answer without bothering the owner.
- **No answer isn't a yes.** `person` is anything that fits `Person`, a `typing.Protocol` with one method. In a nightly job it's `Nobody`, who always returns `None`. The run then ends with the question, and the project is unchanged:

```text
Not done, so your project is unchanged. Still open:
- the tests fail on this version of the files
Waiting for you: This upgrade may need changes to your code, not only to the pins. Allow them?
Answer with --may-edit-code yes or no.
```

```mermaid
flowchart TB
  accTitle: Step 5, an open decision is asked and written down
  accDescr: An edit to the code is refused while nobody has decided. The agent asks, the owner's answer goes into the brief, and without an answer the run ends with the question.
  E["edit to the code"] --> B{"may_edit_code?"}
  B -- "True" --> Y["go ahead"]
  B -- "False" --> N["refused"]
  B -- "None" --> A["ask_owner"]
  A -- "yes or no" --> W["written into the brief"]
  W --> B
  A -- "nobody there" --> P["end with the question"]
```

### Choice 4: a free question, or a fixed decision?

**Where the choice is made:** in `tools=`. Claude Code has a question tool of its own, `AskUserQuestion`. In the SDK it only exists if you set `can_use_tool`, and your callback returns the answers. If neither that nor a tool of yours is there, the agent has no way to ask. It can only give up or guess.

| | `AskUserQuestion` | Your own tool |
|---|---|---|
| Who words the question | The model | You |
| What a yes means | Whatever the model happened to ask | Always the same thing, so a guard can rely on it |
| Pick it when | You can't foresee the questions: taste, direction, missing background | The answer gives permission for something |

You can offer both. Just don't let an answer from the first one unlock anything.

## Step 6: a second opinion that counts

This section adds a second agent. That brings two failures that need two agents, keeping information back (FM-2.4) and ignoring the other one (FM-2.5), and a new form of an old one: a reviewer that approves without looking (FM-3.2).

Tests don't catch everything. In this step the scripted agent makes the right change and also drops `timeout=10` from a network call. All tests pass.

Before you add an agent, ask what for. CooperBench suggests not to let a second one *write*. A review is different: it only reads, and its value is that it's independent. So the reviewer is a subagent, an agent that the first one can call like a tool, with a conversation of its own. It has two tools, `Read` and one to hand in its verdict.

> **From post 4:** a subagent hands in its result through a tool, and a hook checks it, because `output_format` doesn't reach subagents ([step 2](/blog/claude-agent-sdk-supervisor-subagents-and-pydantic-contracts/#step-2-a-typed-task-in-a-typed-report-out)). It also explains the two settings that make the main agent wait and take the built-in agents away.

### The program does the talking

When the agent asks for a review, the hook throws away what it wrote and puts in the facts:

```python
task = {
    "request": [goal.model_dump() for goal in job.brief.goals],
    "changed_files": list(job.workspace.changed()),
    "diff": job.workspace.diff(),
}
```

So the agent can't leave anything out, and its own words about the work don't reach the reviewer. In the lab it wrote "It's all good!", and the reviewer never saw that. On the way back, the agent gets the verdict on file and not the reviewer's closing words.

### When a verdict counts

- **The reviewer opened every changed file.** A `PostToolUse` hook keeps the list. It runs only for reads that worked, and it knows which agent made them. "Approved" without a look is refused.
- **It's about this version.** Verdicts are stored under the fingerprint, like test results. One more edit, and the approval is gone.
- **There's one per version.** Otherwise an agent can ask again until somebody says yes. The first version of this code had that hole: two review requests in one turn ran side by side, one reviewer objected, the other approved, and the approval won. Now there's one review at a time, and at most three.

An objection is simply another open item, so the agent can't finish over it:

```text
=== WITH the review guard ===
  tests passed on version 0cb8a77213f5
  reviewer objected: order_emails.py: fetch_order lost its timeout, so it can wait forever.
  refused Agent: This version was reviewed already. Change it first.
  refused report: Not finished yet: - the reviewer objected to this version of the files
  tests passed on version a5c30525476b
  reviewer approved
```

```mermaid
flowchart TB
  accTitle: Step 6, a review for one version of the files
  accDescr: The program writes the reviewer's task from the record. A verdict counts if every changed file was opened, and is stored for that version. An objection is an open item.
  A["agent asks for a review"] --> P["program: request and diff"]
  P --> V["reviewer, reads only"]
  V -- "verdict" --> C{"opened every changed file?"}
  C -- "no" --> V
  C -- "yes" --> R[("record, for this version")]
  R -- "objection: an open item" --> X["agent has to change something"]
  R -- "approval" --> D["nothing left open"]
  X --> A
```

### Choice 5: what should a reviewer see?

**Where the choice is made:** in the prompt of the review call. If the agent that did the work writes it, nobody chose.

Here the evidence is thin and doesn't fully support me. In the Cross-Context Review study, the reviewer with the *work alone* did best. A fresh reviewer who also got the original request did worse (an F1 score of 23.8% against 28.6%). That's even slightly below the agent that reviewed its own work with the whole conversation in view (24.6%), though that gap is too small to count. The author's explanation is that knowing what the user wanted already biases a reviewer. Cognition [reports something similar](https://cognition.com/blog/multi-agents-working) from its own product: its review works best when the two agents share nothing beforehand, and its reviewer doesn't get the specification.

| The reviewer sees | For | Against |
|---|---|---|
| The whole conversation | It knows every reason | 24.6% in that study. It also inherits every assumption, and it's long |
| The work alone | 28.6%, the best result in that study | It can't notice that something else was asked for |
| **The request and the change** | It can check the goal | 23.8% in that study, with planted errors |

I still pass the request, because "it does something else than was asked" is a failure I want found, and I doubt that planted errors cover it. If your code already checks the request, as step 2 does here, leaving it out is a fair choice. Test both on your own cases.

## How it all works together

This section puts the pieces in one picture.

```mermaid
flowchart TB
  accTitle: The whole system
  accDescr: The brief and the record sit in the program. Guards ask them before every step. The project changes only when nothing is open.
  Q["request"] --> B["brief"]
  O["owner"] -- "decisions" --> B
  A["agent"] -- "every call, report and stop" --> G{"guards"}
  V["reviewer"] -- "every call" --> G
  G -- "refused, with a reason" --> A
  G -- "allowed" --> W["copy of the project"]
  W --> R[("record per version: tests, reviews")]
  B & R --> I["open_items()"]
  I --> G
  I -- "empty at the end" --> D["your project"]
```

Four things to remember:

1. **There's one source of truth, and the agent isn't it.** Each guard is a few lines, because it only asks the record.
2. **A refusal is a message.** It says what's wrong and what to do. The agent gets another try. Six of the ten scripts here use it and finish. The other four end with your project unchanged.
3. **Early guards save money, and the last one saves the project.** If you build only one thing from this post, build `open_items()` and call it after the run.
4. **A guard that is itself broken must refuse.** The hook is registered with `on_failure="block"`, and a test breaks it on purpose. `Stop` hooks ignore that option, which is one more reason for the check after the run.

## All fourteen failures, and what to do about each

This section goes through the whole MAST list. "Prevent" means the program can refuse it. "Reduce" means it does less harm. This is my judgment and not a finding of the paper.

| Failure | In code | How, and where |
|---|---|---|
| 1.1 Disobeys the task | Prevent, for what code can compare | Request as data (step 2) |
| 1.2 Disobeys its role | Prevent | Each agent has only its own tools ([post 4](/blog/claude-agent-sdk-supervisor-subagents-and-pydantic-contracts/)) |
| 1.3 Repeats steps | Prevent | Same call, same situation (step 4) |
| 1.4 Loses history | Reduce | The state isn't in the conversation |
| 1.5 Doesn't know when to stop | Prevent | Nothing open, no more tools (step 4) |
| 2.1 Conversation starts over | Reduce | The record is still there. [Post 5](/blog/claude-agent-sdk-serve-many-users-with-fastapi/) shows how to keep conversations across a restart |
| 2.2 Guesses instead of asking | Prevent, for questions you foresee | `None` means undecided (step 5) |
| 2.3 Drifts off the task | Partly | Only where it ends in a change or a repeat |
| 2.4 Withholds information | Prevent, for facts you have | The program writes the task (step 6) |
| 2.5 Ignores another agent | Prevent | An objection is an open item (step 6) |
| 2.6 Reasons one way, acts another | Prevent it from counting | Report against record (step 3) |
| 3.1 Stops too early | Prevent it from counting | Open items, before and after the end (steps 3 and 4) |
| 3.2 Doesn't check | Prevent | No finish without results on file (steps 3 and 6) |
| 3.3 Checks badly | Partly | Results belong to one version (step 3). A weak test stays weak |

## Reading someone else's agent

This section turns the choices into questions for the next agent you review. It adds to [the checklist from post 3](/blog/claude-agent-sdk-read-any-script/#the-checklist).

1. **Where is the request once the prompt is sent?** If it's only text, nothing checks the result against it.
2. **What makes a run count as finished?** Follow the code from the last message. Is there a check that would fail if the agent did nothing at all?
3. **"Tests passed": on which files?** Look for an edit that could come between the check and the finish.
4. **What if the same call comes ten times?** Look for a counter, and for what counts as "the same".
5. **How can this agent say "I don't know" or "you decide"?** If it can't, it will sooner or later guess.
6. **Who writes the reviewer's prompt?** And can the agent ask again after a no?
7. **What does a refusal say?** A bare "denied" teaches the agent nothing.

## What this does not protect against

This section lists what still gets through.

- **Weak tests.** Without the reviewer, the lost timeout is delivered. All tests passed.
- **Code changes, once they're allowed.** A yes covers any edit to the code, and not only the one the upgrade needs. After that, the tests and the reviewer are all you have.
- **A reviewer that opens files and doesn't think.** The program sees that a file was opened. It can't see that it was understood. Even opening one line counts, or opening it in the same turn as the verdict.
- **A wrong request.** The guards hold the agent to the brief, whatever it says.
- **Reviewers with the same blind spots.** Both agents use the same model here. `DEP_DOCTOR_REVIEWER_MODEL` changes that.
- **Attackers.** These guards are for honest mistakes. Text in a file that tries to steer an agent is another subject. Microsoft's red team describes [failures of that kind](https://microsoft.com/en-us/security/blog/2026/06/04/updating-taxonomy-failure-modes-agentic-ai-systems-year-red-teaming-taught-us).
- **Work without a clear end.** The approach needs a "done" that code can check. For an essay or a design, only parts of it apply.

And you can only guard against failures that you know. [Post 7](/blog/claude-agent-sdk-log-trace-checkpoint-and-replay/) keeps a record of each run, so that the others can be found and played again.

## Testing failures without an API key

This section shows how to test for a failure that a real model only shows now and then.

> **From post 2:** point the bundled CLI at a scripted Messages API on localhost, and the agent loop and the hooks are the real ones ([testing](/blog/claude-agent-sdk-fix-dependencies-with-hooks-and-rollback/#testing-hooks-and-rewinds-without-an-api-key)).

A bad habit is a list of turns ([`scripts.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/6fe350ade98847be97e271166896e2b894c143a2/posts/06-failure-modes/tests/scripts.py)):

```python
# FM-3.3, a wrong check: the tests passed, and then the files changed.
TESTS_BEFORE_THE_LAST_EDIT: Turns = [
    READ,
    [BUMP_REQUESTS],
    [TESTS],
    [BUMP_JINJA],
    [finished()],
    ...  # what it does after a refusal
]
```

Each test runs its script twice, and the guard is the only difference. `FakeChecks` is the stand-in for the project's own tests ([`test_failures.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/6fe350ade98847be97e271166896e2b894c143a2/posts/06-failure-modes/tests/integration/test_failures.py), shortened):

```python
bad = await harness.run(models(), without=("record", "review"), extra_args=YES)
assert bad.code == 0
assert not (await FakeChecks().run_tests(bad.project)).ok  # delivered, and broken

good = await harness.run(models(), without=("review",), extra_args=YES)
assert "the tests haven't run on this version of the files" in good.output
assert good.code == 0 and (await FakeChecks().run_tests(good.project)).ok
```

The first half matters as much as the second. A guard whose test passes without it isn't tested at all.

To see it with a real model, there's an opt-in test. It costs money, and stops at 1.00 US dollar plus whatever answer is being written at that moment:

```bash
export ANTHROPIC_API_KEY=...
DEP_DOCTOR_TESTS_USE_LIVE_API=true uv run pytest -m live -s
```

## Dos and don'ts

✅ **Do** turn the request into a model before the agent starts, and check actions against it.

✅ **Do** keep your own record of what changed, what was tested and who approved it.

✅ **Do** store every result under a fingerprint of the files it's about.

✅ **Do** write "done" as a function, and call it again after the run.

✅ **Do** let the agent work on a copy.

✅ **Do** give the agent an honest way out: blocked, with a reason your program can check.

✅ **Do** use `None` for "nobody has decided", and refuse whatever depends on it.

✅ **Do** let your program write the reviewer's task.

✅ **Do** test each guard with a script that fails without it.

❌ **Don't** take `subtype="success"` as proof that anything was done.

❌ **Don't** ask the agent to report what your program can look up.

❌ **Don't** rely on a `Stop` hook alone. It's overruled after 8 blocks in a row.

❌ **Don't** count repeats without asking what changed in between.

❌ **Don't** return `continue_: False` without a denial. The call still runs.

❌ **Don't** let an agent ask for another review of the same version.

❌ **Don't** add a second agent that writes, unless the work truly splits.

❌ **Don't** quote a study's percentages as if they described your system.

## Versions

| Tool or package | Version | Where it comes from |
|---|---|---|
| claude-agent-sdk | 0.2.200 | `pyproject.toml` pin |
| Claude Code CLI | 2.1.353 | Bundled inside claude-agent-sdk 0.2.200 |
| pydantic | 2.14.4 | `pyproject.toml` pin; brief, reports and verdicts |
| pydantic-settings | 2.16.4 | `pyproject.toml` pin; all configuration |
| anyio | 4.16.0 | `pyproject.toml` pin; runs the project's tests with a time limit |
| packaging | 26.4 | `pyproject.toml` pin; reads versions |
| pytest | 9.2.0 | dev pin |
| mypy | 2.5.0 | dev pin, strict mode |
| ruff | 0.17.8 | dev pin |
| uv | 0.14.0 | `required-version` in `pyproject.toml` |
| Python | 3.12, 3.13, 3.14 | CI matrix; `requires-python = ">=3.12"` |
| Repository | commit `6fe350a` | What the code, output and links here describe |

The exact dependency tree is in [`uv.lock`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/6fe350ade98847be97e271166896e2b894c143a2/posts/06-failure-modes/uv.lock), and `uv sync --frozen` installs exactly that. [`docs/architecture.md`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/6fe350ade98847be97e271166896e2b894c143a2/posts/06-failure-modes/docs/architecture.md) covers every piece with code references.

## The pyproject.toml this post was written against

This is the full [`pyproject.toml`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/6fe350ade98847be97e271166896e2b894c143a2/posts/06-failure-modes/pyproject.toml) at that commit:

```toml
[project]
name = "dep-doctor-failure-modes"
version = "0.6.0"
description = "dep-doctor, post 6: the common ways agents fail, each shown happening and then stopped by code."
readme = "README.md"
license = "MIT"
license-files = ["LICENSE"]
requires-python = ">=3.12"
dependencies = [
    "claude-agent-sdk==0.2.200",
    "anyio==4.16.0",
    "packaging==26.4",
    "pydantic==2.14.4",
    "pydantic-settings==2.16.4",
]

[project.scripts]
dep-doctor = "dep_doctor.cli:main"

[dependency-groups]
dev = [
    "mypy==2.5.0",
    "pytest==9.2.0",
    "ruff==0.17.8",
]

[build-system]
requires = ["uv_build>=0.14.0,<0.15"]
build-backend = "uv_build"

[tool.uv]
required-version = "==0.14.0"

[tool.uv.build-backend]
module-name = "dep_doctor"

[tool.ruff]
line-length = 100
target-version = "py312"
extend-exclude = ["examples"]

[tool.ruff.lint]
select = ["E", "F", "W", "I", "UP", "B", "ASYNC", "SIM", "RUF", "TID"]

[tool.ruff.lint.flake8-tidy-imports.banned-api]
"os.environ".msg = "Read config through dep_doctor.config.Settings, built once in cli.main()."
"os.environb".msg = "Read config through dep_doctor.config.Settings, built once in cli.main()."
"os.getenv".msg = "Read config through dep_doctor.config.Settings, built once in cli.main()."
"os.getenvb".msg = "Read config through dep_doctor.config.Settings, built once in cli.main()."
"os.putenv".msg = "Never write the process environment; pass values through ClaudeAgentOptions."
"os.unsetenv".msg = "Never write the process environment; pass values through ClaudeAgentOptions."

[tool.mypy]
strict = true
python_version = "3.12"
files = ["src", "tests"]
plugins = ["pydantic.mypy"]

[[tool.mypy.overrides]]
module = "tests.*"
disallow_untyped_defs = false
disallow_incomplete_defs = false

[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = "-ra --strict-markers"
markers = [
    "live: calls the real Claude API (costs money); opt in with DEP_DOCTOR_TESTS_USE_LIVE_API=true",
    "network: installs packages from PyPI (free, no key); opt in with DEP_DOCTOR_TESTS_USE_NETWORK=true",
]
```

## Sources

I read these as web pages converted to text, and the end of some long papers was cut off. The figures in this post were checked against the papers' own sentences.

- Cemri and others, [Why Do Multi-Agent LLM Systems Fail?](https://arxiv.org/html/2503.13657v3), NeurIPS 2025
- Zhang and others, [Which Agent Causes Task Failures and When?](https://arxiv.org/pdf/2505.00212v3), ICML 2025
- Xia and others, [Who Broke the System?](https://arxiv.org/pdf/2607.07989), preprint
- Kim and others, [Towards a Science of Scaling Agent Systems](https://arxiv.org/abs/2512.08296), preprint, version 3
- Tran and Kiela, [Single-Agent LLMs Outperform Multi-Agent Systems on Multi-Hop Reasoning Under Equal Thinking Token Budgets](https://arxiv.org/pdf/2604.02460), preprint
- Khatua and others, [CooperBench](https://arxiv.org/html/2601.13295v1), workshop paper at ICLR 2026, also listed for COLM 2026
- Shekkizhar and others, [Why Do Agent Teams Fail Across Boundaries?](https://arxiv.org/pdf/2610.19342), preprint
- Raj and others, [Model or Harness?](https://arxiv.org/pdf/2607.28802), preprint
- Song, [Cross-Context Review](https://arxiv.org/html/2603.12123v1), preprint
- Anthropic, [How we built our multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system), on its own product
- Yan, [Multi-Agents: What's Actually Working](https://cognition.com/blog/multi-agents-working), Cognition, on its own product
- Microsoft AI Red Team, [Updating the taxonomy of failure modes in agentic AI systems](https://microsoft.com/en-us/security/blog/2026/06/04/updating-taxonomy-failure-modes-agentic-ai-systems-year-red-teaming-taught-us)
