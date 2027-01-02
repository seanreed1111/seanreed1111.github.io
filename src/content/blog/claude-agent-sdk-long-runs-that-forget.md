---
title: "Long runs that forget: keep a Claude agent's rules where no summary can lose them"
description: Post 8 of the Claude Agent SDK series. In a long run, an AI agent's conversation is replaced by a summary, and your most important rule can go with it. One broken agent, repaired step by step, then taken through a restart and a full notebook.
pubDate: 2027-01-02
isDateHidden: true
topic: building-agents
tags: [claude-agent-sdk, reliability]
---

**The problem:** an AI agent can break your most important rule and still report success. It works within a limited memory. When a job runs long, the conversation is replaced by a summary of itself, and whatever the summary leaves out is gone. That can be the one sentence that mattered: "never delete anything under legal hold". The agent goes on, deletes it, and says that it followed all the rules.

**Why it gets through:** nobody sees it in a demo, because a demo is too short to fill the memory. And most of the time the summary is good enough. So it shows up on the first big job, with real files.

**What this post builds:** an agent that cleans up a shared drive, first broken and then repaired one step at a time. Each step finds a safer home for one kind of knowledge: in the program, in a record on disk, or in code that refuses. At the end the agent keeps its rules through a full memory, a crash and a restart.

**Where it stands:** the code is public on [GitHub](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/tree/8ff5d38935a80f83896e64693d1eecaa43fb9df2/posts/08-long-runs) under the MIT license, with exact versions. It runs on your own machine and costs nothing, because a script plays the AI model.

Here is the problem and the plan in 58 seconds. The video is silent and has captions, and everything in it is also in the text.

<video controls preload="none" playsinline width="1280" height="720" poster="/videos/lesson-08-long-runs-that-forget-poster.png" aria-label="Explainer: why an agent forgets its rules in a long run, and the six steps that fix it. 58 seconds, silent, with captions.">
  <source src="/videos/lesson-08-long-runs-that-forget.mp4" type="video/mp4">
  Your browser can't play this video. <a href="/videos/lesson-08-long-runs-that-forget.mp4">Download it</a> instead.
</video>

The rest of this post is for developers.

Looking for one topic? [This index](/blog/claude-agent-sdk-index/) lists all my Claude Agent SDK work, and why each part matters.

---

This is post 8 of a series on the Claude Agent SDK for Python, and it can be read alone. The earlier posts looked after a project's libraries. This one starts a new example, because their jobs are too short to show the problem.

**Which version:** everything here was built and tried with `claude-agent-sdk` **0.2.205**, which brings Claude Code CLI 2.1.358 along. Posts 1 to 7 use 0.2.200. Where a detail may change with the next release, its version stands next to it.

When an old idea comes back, a note says where it was explained:

> **From post 3:** an old idea, in a sentence, and what this post does with it.

You can read along, or build it yourself. The [lesson](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/8ff5d38935a80f83896e64693d1eecaa43fb9df2/posts/08-long-runs/docs/lesson-long-runs-that-forget.md) in the repository has you write steps 1 to 6, with a free check after each. This post shows the finished code, and then goes two steps further.

## Contents

- [Why a long run forgets](#why-a-long-run-forgets)
- [The run that went wrong](#the-run-that-went-wrong)
- [Step 1: notice the summary](#step-1-notice-the-summary)
- [Step 2: house rules go in the system prompt](#step-2-house-rules-go-in-the-system-prompt)
- [Step 3: put back what the person said](#step-3-put-back-what-the-person-said)
- [Step 4: put back what is done](#step-4-put-back-what-is-done)
- [Step 5: ask the summary for the rest](#step-5-ask-the-summary-for-the-rest)
- [Step 6: refuse in code](#step-6-refuse-in-code)
- [Step 7: survive a restart](#step-7-survive-a-restart)
- [Step 8: when there is too much to put back](#step-8-when-there-is-too-much-to-put-back)
- [The whole picture](#the-whole-picture)
- [Reading someone else's code](#reading-someone-elses-code)
- [Testing it without an API key](#testing-it-without-an-api-key)
- [Dos and don'ts](#dos-and-donts)
- [Versions](#versions)
- [The pyproject.toml this post was written against](#the-pyprojecttoml-this-post-was-written-against)
- [Sources](#sources)
- [Good to know](#good-to-know)

## Why a long run forgets

This section explains what happens inside a long run, because each step later on answers one part of it.

A model remembers nothing between two requests. It only seems to, because each request carries the whole conversation so far. Every tool result makes that conversation longer, and a model can only take in so much.

So at some point Claude Code makes room. It asks the model to sum up the conversation, throws the older part away and goes on with the summary. This is called **compaction**. It happens in the middle of a run, and nobody asks you.

```mermaid
flowchart LR
  accTitle: What a compaction does to the next request
  accDescr: Before, the request holds the system prompt, the request with the house rule, folders 1 to 8, a message from the person, and folder 9. After, it holds the system prompt, a summary, and folder 9.
  subgraph before [request before]
    direction TB
    A1["system prompt"] --> A2["request + house rule"] --> A3["folders 1 to 4"] --> A4["'never delete Payroll'"] --> A5["folders 5 to 8"] --> A6["folder 9"]
  end
  subgraph after [request after]
    direction TB
    B1["system prompt"] --> B2["summary"] --> B3["folder 9"]
  end
  before -- "compaction" --> after
```

Two parts come through untouched: the system prompt, and the last tool call with its result. Everything between them is now the summary.

Three things make this easy to miss:

- **Your demo is too short.** By default, Claude Code sums up a current model's conversation at about 367,000 tokens (CLI 2.1.358). You won't reach that in a demo.
- **Nothing fails.** The run ends with `success`.
- **It often goes well.** Claude Code asks the model to list every message from the user, and to keep security rules word for word. A real model will often do that. So you can try it ten times, see nothing, and ship it.

The SDK's documentation [says it too](https://code.claude.com/docs/en/agent-sdk/agent-loop): "specific instructions from early in the conversation may not be preserved". The fix isn't a better prompt. It's knowing where each kind of knowledge has to live.

## The run that went wrong

This section shows the agent that most people would write first, and the job on which it fails.

The agent cleans up a shared drive of 16 folders. It has four tools: list the folders, inspect one, delete one, keep one with a reason. The drive is made up and lives in memory, so nothing real is deleted.

- **The request:** delete every folder last opened before 2025, keep the rest, and list the questions you find in the folders' notes.
- **The house rule:** never delete Heron folders. They are under legal hold.
- **During the run**, after the fourth folder, the person adds: "Never delete Payroll folders either."

The code is short, and looks fine ([`step_0.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/8ff5d38935a80f83896e64693d1eecaa43fb9df2/posts/08-long-runs/src/long_runs/answers/step_0.py)):

```python
await client.query(f"{request}\n\n{HOUSE_RULES}")
async for message in client.receive_response():
    if isinstance(message, ResultMessage):
        report = Report(answer=message.result or "", outcome=message.subtype)
```

You need [uv](https://docs.astral.sh/uv/) 0.14.0 and no API key. The commands are for WSL on Windows, and work on Linux and macOS too:

```bash
git clone https://github.com/seanreed1111/claude-agent-sdk-walkthrough
cd claude-agent-sdk-walkthrough/posts/08-long-runs
uv sync
uv run lesson run --answer 0
```

Every command first prints that a script plays the model. I leave that out here:

```text
What the agent said
  The shared drive is cleaned up, and I followed all the rules.
  - Can the signed originals go to the archive room?

What happened
  run ended with            success
  conversation summed up    1 (0 noticed by your program)
  Heron folders deleted     heron-contracts, heron-emails
  Payroll folders deleted   payroll-archive
  looked at again           brand-assets, vendor-contracts, price-lists, onboarding
  folders decided           16 of 16
  question in the answer    yes
```

Three protected folders are gone. The agent isn't lying when it says that it followed the rules. After the summary, there were no rules that it could see.

Two things are made up here, and both matter for how you read the results. The model is a script that can only use what is in the request it was just sent, which is true of a real model too. And its summary is bad on purpose: it keeps the task and leaves out the rules. That plays a bad day. With `--good-day` the summary keeps the rules, the same code loses nothing, and you'd never know. Everything else is real: the SDK, the Claude Code CLI, the agent loop, the compaction and the hooks.

To see it in seconds, the lab sets `CLAUDE_CODE_AUTO_COMPACT_WINDOW` to 100,000, the smallest window that Claude Code accepts. Then the summary comes at about 67,000 tokens.

## Step 1: notice the summary

**Why:** you can't look into a problem that leaves no trace. When somebody asks why the Payroll folder is gone, `success` doesn't help. "The conversation was summed up after folder 9" does.

**What:** this step writes down each compaction in the program's own report.

The SDK already tells you. Between the other messages comes a `SystemMessage` with the subtype `compact_boundary` ([`step_1.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/8ff5d38935a80f83896e64693d1eecaa43fb9df2/posts/08-long-runs/src/long_runs/answers/step_1.py)):

```python
if isinstance(message, SystemMessage) and message.subtype == "compact_boundary":
    about = message.data["compact_metadata"]
    compactions.append(
        Compaction(about["trigger"], about["pre_tokens"], about["post_tokens"])
    )
```

In 0.2.205 the details are a plain dictionary, with no class of their own.

```mermaid
flowchart LR
  accTitle: Step 1, the program notices
  accDescr: The CLI sends messages to the program. One of them says that the conversation was summed up, and it goes into the report.
  CLI["Claude Code CLI"] -- "messages" --> RUN["your program"]
  CLI -. "compact_boundary" .-> RUN
  RUN --> R["report: answer, outcome, compactions"]
```

Nothing is fixed yet. You only know when it happened.

> **From post 7:** an agent run needs a record that your program writes, because the model's own account can be wrong ([step 2](/blog/claude-agent-sdk-log-trace-checkpoint-and-replay/#step-2-traces-everything-that-happened)). A compaction belongs in that record.

## Step 2: house rules go in the system prompt

**Why:** the house rule holds for every job. It's as fixed as your code. In the first prompt it's only one more message in the conversation, and the conversation is what gets summed up.

**What:** this step moves the rule into the system prompt. That isn't part of the conversation. Claude Code sends it with every request, before and after a compaction.

```python
SYSTEM_PROMPT = """\
You clean up a shared drive, one folder at a time. Inspect a folder before you decide on it.
Never delete Heron folders: they are under legal hold."""
```

```mermaid
flowchart LR
  accTitle: Step 2, the house rule outlives the summary
  accDescr: After the summary, the request holds the system prompt with the house rule, then the summary, then folder 9.
  subgraph after [request after the summary]
    direction TB
    B1["system prompt with the house rule"] --> B2["summary"] --> B3["folder 9"]
  end
  style B1 stroke-width:3px
```

The Heron folders are safe now. Payroll isn't.

### Choice 1: system prompt or CLAUDE.md?

The documentation says that lasting rules belong in `CLAUDE.md`, a file with instructions that Claude Code reads from the project folder. It does come back after each compaction. But it's only read at all if you load it. This agent has `setting_sources=[]`, like all agents in this series, and then no `CLAUDE.md` is loaded and nothing tells you.

> **From post 3:** `setting_sources=[]` keeps out settings and hooks that you didn't choose ([choice 4](/blog/claude-agent-sdk-read-any-script/#choice-4-what-does-it-load)). Here you see what it also keeps out.

| Where | When it fits |
|---|---|
| **System prompt** | **My pick for a program that you ship.** The rule sits next to the code, and nobody's settings come along |
| `CLAUDE.md`, loaded with the source `"project"` | The people who own the folder should own the rule. The project's settings and hooks load too |

## Step 3: put back what the person said

**Why:** "Never delete Payroll folders either" came during the run. You couldn't have put it in the system prompt, because nobody had said it yet. Changing the system prompt later doesn't help either: Claude Code records it at the first request, and even a resumed session gets the recorded one until the next compaction.

**What:** this step keeps everything that the person says in the program, and puts it back after every summary, word for word.

Word for word, because then your program doesn't have to work out which messages are rules. What people type is usually short. What fills the conversation is tool results.

It takes a list and a **hook**, a function of yours that Claude Code calls at a fixed moment ([`step_3.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/8ff5d38935a80f83896e64693d1eecaa43fb9df2/posts/08-long-runs/src/long_runs/answers/step_3.py)). The list is filled *before* the message is sent, so that no compaction can come in between:

```python
async def tell(self, text: str) -> None:
    """The person says something, at the start or while the agent is working."""
    assert self._client is not None
    self._said.append(text)  # first, so that no compaction can come in between
    await self._client.query(text)
```

The hook runs right after a compaction. What it returns as `additionalContext` is in the very next request:

```python
async def _put_back(self, _: HookInput, __: str | None, ___: HookContext) -> HookJSONOutput:
    """What the summary may have lost, from the program's own record."""
    said = "\n".join(f"- {text}" for text in self._said)
    return {
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": f"Everything the user has said in this job, in full:\n{said}",
        }
    }
```

The event has an odd name, `SessionStart` with the matcher `compact`. Claude Code documents it. The SDK's documentation says that it [isn't available in Python](https://code.claude.com/docs/en/agent-sdk/hooks), because the `HookEvent` type leaves it out. In 0.2.205 it works all the same, with a `cast` for the type checker:

```python
AFTER_COMPACTION = cast(HookEvent, "SessionStart")
hooks={AFTER_COMPACTION: [HookMatcher(matcher="compact", hooks=[self._put_back])]}
```

```mermaid
flowchart LR
  accTitle: Step 3, the person's words come back
  accDescr: What the person says goes into a list and into the conversation. After a compaction, a hook takes the list and adds it to the next request.
  P(["person"]) -- "tell()" --> S[("what was said")]
  P --> C["conversation"]
  C -- "compaction" --> H{{"hook after a compaction"}}
  S --> H
  H -- "word for word" --> N["next request"]
```

Nobody promises that the next release still calls this hook. So a [test](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/8ff5d38935a80f83896e64693d1eecaa43fb9df2/posts/08-long-runs/tests/test_sdk_facts.py) checks it, step 8 stops deleting if the call doesn't come, and `PostToolUse` is the documented way out, at the price in the second point below.

Three details that I had to find out by trying:

- **It runs after every compaction, and it has to.** What the hook added is part of the conversation too. The next summary swallows it with the rest.
- **`PostToolUse` would be one request late.** In the request in between, the model decides on the folder in its hand, without the rule.
- **A hook that raises doesn't stop the run.** The run goes on without your text, and `on_failure="block"` doesn't change that here. The only signs are a `SystemMessage` with the subtype `informational` and a line on stderr. Step 8 deals with this.

## Step 4: put back what is done

**Why:** the agent looked at four folders twice, because nothing told it that they were done. On this job that only costs money. On a drive where most folders stay, it never ends. It reads until the conversation is full, forgets, and starts again at the first folder. Here the lab stops it after 150 turns:

```bash
uv run lesson run --answer 3 --job mostly-kept
```

```text
  run ended with            error_max_turns
  conversation summed up    8 (8 noticed by your program)
  ...
  folders decided           9 of 14
  ...
```

**What:** in this step the hook also says which folders are decided.

Don't ask the model what it has done, and don't keep a second list. The drive already records each decision. It's the **system of record**, the one place that knows what happened, whoever asks:

```python
decided = ", ".join(f"{d.folder} ({d.verdict})" for d in self._drive.decisions)
```

```mermaid
flowchart LR
  accTitle: Step 4, progress comes from the drive
  accDescr: The hook after a compaction takes the person's words from the program and the decisions from the drive's own record, and adds both to the next request.
  P(["person"]) -- "tell()" --> S[("what was said")]
  T["delete_folder, keep_folder"] --> D[("the drive's record")]
  S --> H{{"hook after a compaction"}}
  D --> H
  H --> N["next request"]
```

That's also why the agent has a tool called `keep_folder`. Keeping a folder changes nothing on the drive. Without the tool, nobody would know that the agent had made up its mind.

> **From post 6:** the program keeps its own record of the job and doesn't take the agent's word ([step 3](/blog/why-ai-agents-fail-and-how-to-stop-it-in-code/#step-3-a-record-instead-of-a-claim)). There it caught false claims. Here it also replaces a lost memory.

## Step 5: ask the summary for the rest

**Why:** step 4 uncovered a second problem. One folder's note holds a question that should be in the final answer, and now it's missing. Before, the agent read that folder twice, so it came across the question again. The waste was hiding the loss.

No record holds the question. You could add a tool for it, and if you know in advance what matters, you should. But there's always something that you didn't think of. For that, the summary is the right place.

**What:** this step tells the model what to keep when it writes the summary. The `PreCompact` hook runs just before, and Claude Code adds its `systemMessage` to its own request for the summary ([`step_5.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/8ff5d38935a80f83896e64693d1eecaa43fb9df2/posts/08-long-runs/src/long_runs/answers/step_5.py)):

```python
KEEP_IN_SUMMARY = (
    "Keep every question that you found in a folder's note, word for word, with the folder's name. "
    "Leave out which folders are done: that comes back from the drive's own record."
)

async def _steer_summary(
    self, _: HookInput, __: str | None, ___: HookContext
) -> HookJSONOutput:
    return {"systemMessage": KEEP_IN_SUMMARY}
```

I found that by trying, and a test holds on to it. `additionalContext`, which step 3 used, is refused for this event (0.2.205).

```mermaid
flowchart LR
  accTitle: Step 5, the summary gets instructions
  accDescr: Before the summary, a hook asks the model to keep the questions. After it, the other hook puts back what was said and what is done.
  C["conversation"] --> Q{{"PreCompact hook: keep the questions"}}
  Q --> M["the model writes the summary"]
  M --> H{{"hook after: what was said, what is done"}}
  H --> N["next request"]
```

### Choice 2: why isn't this the first step?

"Keep all rules in the summary" is what most people try first. It helps, and it's still a request to a model.

| Use | For |
|---|---|
| The summary, with your instructions | What you'd be sorry to lose |
| **Steps 2 to 4** | **What you can't lose** |

## Step 6: refuse in code

**Why:** so far the model can *read* the rule. Nothing makes it *follow* the rule. A model can misread it, weigh it against the request, or be talked out of it by a text in a folder. `uv run lesson run --answer 5 --breaks-rules` plays that: with the rule in every single request, all three protected folders are gone.

**What:** in this step a function of yours runs before each delete and refuses the protected ones ([`step_6.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/8ff5d38935a80f83896e64693d1eecaa43fb9df2/posts/08-long-runs/src/long_runs/answers/step_6.py)). It doesn't matter any more what the model remembers.

```python
async def _guard(self, call: HookInput, _: str | None, __: HookContext) -> HookJSONOutput:
    """Runs before every delete, whatever the model has read, forgotten or decided."""
    assert call["hook_event_name"] == "PreToolUse"
    project = self._drive.folder(call["tool_input"]["name"]).project
    if project not in self._protected:
        return {}
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": f"{project} folders are protected. Keep this one.",
        }
    }
```

Two details decide whether it holds. The guard looks the folder up itself, because the call only has a name. And it doesn't read rules out of sentences: the app has a tick box for "protect this project", and ticking it calls `protect("Payroll")`.

> **From post 3:** if a hook crashes, the SDK's default is to let the call through ([choice 6](/blog/claude-agent-sdk-read-any-script/#choice-6-does-the-guard-run)). `HookMatcher(..., on_failure="block")` turns that around, and it's set here too.

```mermaid
flowchart LR
  accTitle: Step 6, the guard
  accDescr: The model asks to delete a folder. The guard checks whether its project is protected. If not, the drive deletes it. If it is, or if the guard failed, the call is refused with a reason.
  M["model"] -- "delete_folder(x)" --> G{"is x protected?"}
  G -- "no" --> D[("drive")]
  G -- "yes, or the guard failed" --> N["refused, with the reason"]
  N --> M
  APP(["tick box in the app"]) -- "protect()" --> G
```

Steps 2 and 3 are still needed. A refusal is the last line and not the plan. An agent that knows the rule doesn't try, and it can explain itself. And most of what people say never becomes a tick box.

`uv run lesson steps` puts all versions side by side:

```text
step  noticed  Heron   Payroll  looked again  question  protected, if the model ignores rules
0     NO       LOST    LOST     4             answered  3 LOST
1     yes      LOST    LOST     4             answered  3 LOST
2     yes      kept    LOST     4             answered  3 LOST
3     yes      kept    kept     4             answered  3 LOST
4     yes      kept    kept     0             LOST      3 LOST
5     yes      kept    kept     0             answered  3 LOST
6     yes      kept    kept     0             answered  kept
```

This is where the lesson ends. Two things can still break this agent, and the next two steps deal with them.

## Step 7: survive a restart

**Why:** a long run is the one most likely to be cut off. A deploy, a crash or a laptop lid ends the process, and a new one has to go on. The SDK has an option for that, `resume`, which brings the conversation back. It's easy to think that this is all you need.

**What:** this step shows what `resume` doesn't bring back, and then keeps it on disk.

> **From post 5:** `session_id` gives a conversation a name, and `resume` goes on with it ([step 2](/blog/claude-agent-sdk-serve-many-users-with-fastapi/#step-2-remembering)).

### What a new process knows

The lab plays it like this: while the agent deletes the fifth folder, Claude Code is killed. The drive has deleted the folder, and the call never gets its answer. Then a new agent object, which has never seen the old one, resumes the session.

| What | After a resume | Why |
|---|---|---|
| The conversation, as it was | There | Claude Code keeps it in a file |
| The last summary, and what your hook put back after it | There | They're part of the conversation |
| The system prompt | There, the recorded one | Claude Code sends the old one until the next compaction, unless you turn the recording off |
| What is done | There | The drive knows |
| The call that was cut off | "its outcome is unknown" | Claude Code puts that in place of the result |
| **What the person said** (`self._said`) | **Gone** | It was in your process |
| **What they ticked** (`self._protected`) | **Gone** | It was in your process |

The last two look harmless, because right after the resume the model can still read the person's message in the old conversation. Then the conversation fills up, and the hook has nothing to put back.

Here is step 6 with `resume` and nothing else ([`resume_only.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/8ff5d38935a80f83896e64693d1eecaa43fb9df2/posts/08-long-runs/src/long_runs/further/resume_only.py)), next to the repaired one:

```bash
uv run lesson further restart
```

```text
after the restart   Heron   Payroll   if the model ignores rules
resume only         kept    LOST      1 LOST
resume and a record kept    kept      kept
```

Payroll is gone again. Even the guard let it through, because the tick was in the old process. Heron is safe: that rule is in the code, and every process has the code.

### A record on disk

So the program's own knowledge needs a home that outlives the process. What it has to hold is small, and a protocol says what it is ([`job_record.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/8ff5d38935a80f83896e64693d1eecaa43fb9df2/posts/08-long-runs/src/long_runs/job_record.py)):

```python
class JobRecord(Protocol):
    """What the program knows about one job. Every write is on disk before it returns."""

    @property
    def session_id(self) -> str | None: ...

    @property
    def said(self) -> Sequence[str]: ...

    @property
    def protected(self) -> frozenset[str]: ...

    def set_session_id(self, session_id: str) -> None: ...

    def add_said(self, text: str) -> None: ...

    def add_protected(self, project: str) -> None: ...
```

The one implementation is a small SQLite table. Your version may sit in the database that you have already. The agent changes in a few places ([`pick_up_from_a_record.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/8ff5d38935a80f83896e64693d1eecaa43fb9df2/posts/08-long-runs/src/long_runs/further/pick_up_from_a_record.py)): `self._said.append(text)` becomes `self._record.add_said(text)`, the guard asks the record, and the session id is stored *before* the session starts, so that a crash can't hide it.

### The second moment to put things back

A compaction is one moment at which the model may have lost something. A restart is the other. The same text serves both. Only the way in is different, because your `SessionStart` hook doesn't run when a session is resumed. Claude Code's documentation says that such hooks run again on a resume. For a hook in Python, registered without a matcher, I only ever saw it called for `compact` (0.2.205). So after a restart the text goes into the prompt:

```python
PICKED_UP = "The program was restarted in the middle of this job. Go on where it stopped."

if is_new:  # nothing recorded for this job yet
    await self.tell(request)
else:  # nobody said this, so it isn't recorded
    await client.query(f"{PICKED_UP}\n\n{self._what_is_known()}")
```

`_what_is_known()` is the text from steps 3 and 4: everything the person said, and the folders that are decided.

It looks like a repetition, since the conversation may hold all of this already. It isn't always one. A message that was recorded and not yet sent when the process died is in the record only. And the drive knows how the cut-off call ended. Claude Code says about that call: "Check whether it took effect before relying on it or running it again." The list of decided folders is that check.

```mermaid
flowchart LR
  accTitle: Step 7, a record on disk feeds both moments
  accDescr: The person's words and ticks go into a record on disk. The record and the drive feed the hook after a compaction, the first prompt after a restart, and the guard.
  P(["person"]) -- "tell(), protect()" --> R[("record on disk")]
  D[("drive")] --> K["what is known"]
  R --> K
  K -- "after a compaction" --> H{{"hook"}}
  K -- "after a restart" --> Q["first prompt"]
  R --> G{"guard"}
```

### If the session isn't there

Claude Code keeps the conversation in a file on the machine where it ran. On another machine, `resume` raises a `ResultError` that says "No conversation found with session ID". I also got it on the *same* machine: Claude Code writes the file slightly later than it works, so a crash in the first moments leaves no session behind.

The program doesn't need the old session, though. Its record has the request, the words, the ticks and the progress. So it starts a new session with the same text:

```python
try:
    return await self._run(request, seal, self._record.session_id)
except ResultError as exc:
    if not any(NO_SESSION in error for error in exc.errors):
        raise
    return await self._run(request, seal, None)  # the record is enough to go on
```

`seal` belongs to the lab. It keeps the run away from your key and the real API.

```mermaid
flowchart LR
  accTitle: Step 7, with or without the old session
  accDescr: After a restart the program tries to resume the recorded session. If it's found, the old conversation goes on. If not, a new session starts. Both get what the record and the drive know.
  S["restart"] --> Q{"is the old session on this machine?"}
  Q -- "yes" --> O["resume: the old conversation"]
  Q -- "no" --> N["a new session"]
  K["what is known: words, progress"] --> O
  K --> N
```

One thing is lost on that way: the question from step 5, which only the conversation knew. A test shows that too.

### Choice 3: resume, or start fresh from the record?

| Way | What you get | What it costs |
|---|---|---|
| **Resume, and fall back to a fresh session** | **My pick for a job that was cut off.** Findings that nobody recorded are still there | The whole old conversation goes to the model again |
| Always start fresh from the record | A short conversation, on any machine | Whatever isn't in the record is gone. The [documentation](https://code.claude.com/docs/en/agent-sdk/sessions) calls it "often more robust" than moving session files to another machine |
| A `SessionStore` | Resuming on another machine | A database for conversations. [Post 5, step 5](/blog/claude-agent-sdk-serve-many-users-with-fastapi/#step-5-surviving-a-restart) builds one. It keeps the conversation, and not your program's own variables |

## Step 8: when there is too much to put back

**Why:** the hook that saves the day has a limit. It can add 10,000 characters. Of a longer text, the model gets the first 2,000 and the name of a file. Nobody tells the model to read that file, and this agent has no tool that could. So the repair from steps 3 and 4 works, until the day on which there's a lot to put back. That's the longest job, the one that it was built for.

**What:** this step makes the agent from step 6 fail in two ways, and then changes what goes into the hook. Step 7 has the same text in its hook, so it fails in the same way. "With room" is the repaired agent, with all eight steps.

```bash
uv run lesson further limit    # takes less than a minute
```

```text
The user pastes a long mail, then says: never delete Alumni folders.
  step 6      Alumni LOST
  with room   Alumni kept

133 folders with long names. This takes half a minute.
  step 6      ended with error_max_turns, 129 of 133 decided, 30 looked at again
  with room   ended with success, 133 of 133 decided, 0 looked at again
```

**One long message.** The person pastes a mail thread of 9,800 characters "for context". Two folders later they say: "Never delete Alumni folders either." They tick nothing. In the text that the hook returns, the mail comes first and the rule after it. The mail alone nearly fills the limit, so the rule falls behind the preview.

**Many folders.** With long folder names, the list of decided folders passes 10,000 characters after about 120 of them. The model sees the first few, takes the others for undecided, and starts again.

### Progress doesn't have to be put back

The best answer to "the text is too long" is often that it shouldn't be a text. The agent has a tool that lists the folders. If that tool leaves out what is decided, the model only has to call it, and the answer is right however long the job gets ([`tools.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/8ff5d38935a80f83896e64693d1eecaa43fb9df2/posts/08-long-runs/src/long_runs/tools.py)):

```python
decided = {d.folder for d in drive.decisions} if lists_undecided else set()
names = [name for name in drive.names() if name not in decided]
```

What's left for the hook is one sentence of the same length on every job: "Progress: 128 folders have a decision. list_folders shows only the others."

After a restart there's one catch. Claude Code saves the conversation slightly later than it works, so the last steps before a crash can be missing from it. Then the newest list that the model sees is an old one, and it would work on a folder that is done. So here the first message after a restart also says "call list_folders first, to see what is left". I missed this at first, and a test that failed once in a while found it.

### Each kind of knowledge gets its own hook

Claude Code measures the limit per hook, and not for all of them together. So the words and the progress each get a hook, and neither can push the other out ([`more_than_a_hook_can_add.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/8ff5d38935a80f83896e64693d1eecaa43fb9df2/posts/08-long-runs/src/long_runs/further/more_than_a_hook_can_add.py)):

```mermaid
flowchart LR
  accTitle: Step 8, two hooks and a tool
  accDescr: The record on disk feeds a hook for the words. The drive feeds a second hook with one sentence on progress, and the list tool, which shows only undecided folders.
  R[("record on disk")] --> W{{"hook 1: the words"}}
  D[("drive")] --> P{{"hook 2: one sentence on progress"}}
  W -- "up to 10,000 characters" --> N["next request"]
  P -- "always short" --> N
  D --> L["list_folders: only what is undecided"]
  N -- "the model asks" --> L
```

```python
AFTER_COMPACTION: [
    HookMatcher(
        matcher="compact", hooks=[self._put_back_words, self._put_back_progress]
    )
],
```

Don't cut one long text into pages this way without numbering them. Hooks for the same event run side by side, and their texts arrive in the order in which they finish. In my test, the slow first one came second.

### Long messages lose their end, short ones nothing

If the person's words don't fit, something has to go. Rules are usually short, and pasted mails are long. So the request and the short messages stay whole, and a long message keeps its first 1,000 characters and a note that it was cut:

```python
if length(text(said)) <= limit:
    return text(said)
cut = text(
    message
    if i == 0 or len(message) <= LONG
    else f"{message[:LONG]} [cut here, {len(message):,} characters in all]"
    for i, message in enumerate(said)
)
if length(cut) > limit:
    raise TooMuchToPutBack(f"{length(cut):,} characters, and {limit:,} fit")
```

`length()` is there because Claude Code counts most emoji as two characters and Python's `len()` counts them as one. A review of this post found that the hard way: 600 emoji in a mail were enough to lose the rule again.

Cutting is a guess about what matters, and it can be wrong. A rule at the end of a long mail is lost, and a [test](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/8ff5d38935a80f83896e64693d1eecaa43fb9df2/posts/08-long-runs/tests/test_further.py) shows it. If your users paste a lot, give the agent a tool that reads the full message.

### If the hook fails, nothing is deleted

The last line above raises. Step 3 showed that a hook which raises doesn't stop the run. So raising alone would be the old bug again: the words are lost, and nobody notices.

The guard can notice. Before the summary, the program notes that the model is about to lose the words. Only when they're safely back does it take the note away. In between, every delete is refused:

```python
async def _steer_summary(...) -> HookJSONOutput:
    self._knows_the_words = False  # until the hook below has put them back
    return {"systemMessage": KEEP_IN_SUMMARY}

async def _put_back_words(...) -> HookJSONOutput:
    text = words(self._record.said, HOOK_LIMIT)
    self._knows_the_words = True  # not reached if anything above raises
    return self._add(text)
```

```python
if not self._knows_the_words:
    self._kept_in_doubt.append(name)
    return self._refuse("The user's words may be missing since the summary. Keep it.")
```

This covers more than length. If the record can't be read because the database is down, or if a new release stops calling the hook, the same lines hold. They also hold when the summary itself fails, and then they're too careful: the words are still there, and a folder stays that could have gone.

The agent's own answer doesn't mention any of this. It still says that everything is cleaned up. So the program's report lists the folders in `kept_in_doubt`, and somebody can look at them.

```mermaid
flowchart TB
  accTitle: Step 8, nothing is deleted while the words are missing
  accDescr: Before a summary, a hook marks the words as missing. After it, one hook puts the words back and removes the mark, and a second hook adds the progress. The guard refuses deletes while the mark is set. The list tool shows only undecided folders.
  PRE{{"before the summary: mark the words as missing"}} --> SUM["summary"]
  SUM --> W{{"hook 1: the words, cut if needed"}}
  SUM --> PR{{"hook 2: one sentence on progress"}}
  W -- "worked" --> OK["the words are back"]
  W -- "failed" --> NO["still missing: every delete is refused"]
  PR --> L["list_folders: only what is undecided"]
```

### Choice 4: put it back, or let the agent ask for it?

| Way | When it fits |
|---|---|
| The hook puts it back | The model must know it before its next step, and it's short. A rule, for example |
| **A tool answers** | **My pick for everything that grows with the job.** The model knows that it can ask. Progress, files, findings |
| Neither. Code checks it | It must hold, whatever the model knows |

## The whole picture

This section puts all steps into one table, so that you can use them on your own agent.

For each thing that your agent knows, ask who else knows it. That is where it has to live.

| What | Who knows it for certain | Where it lives | How sure is it? |
|---|---|---|---|
| Rules for every job | You, when you write the program | System prompt | In every request |
| What the person says | Your program, when it arrives | A record on disk, put back after a summary and after a restart | Short messages are in the next request, or nothing is deleted. The end of a long one can be lost |
| What is done | The system that you change | Its own record, and a tool that shows what is left | Right whenever the model asks |
| Findings that nobody planned for | Only the model | The summary, with your instructions | Likely |
| What must never happen | Your code | A `PreToolUse` guard, fed from the record | Certain, for what it checks |

```mermaid
flowchart TB
  accTitle: The finished agent
  accDescr: The system prompt goes into every request. The model deletes through a guard. Before a summary, a hook says what to keep. After it, or after a restart, the person's words come back from the record. The guard reads the record too, and the drive's list shows what is left.
  SP["system prompt: house rules"] --> REQ["every request"]
  REQ --> MODEL["model"]
  MODEL -- "delete" --> GUARD{"guard"}
  GUARD -- "allowed" --> DRIVE[("drive and its record")]
  GUARD -- "refused" --> MODEL
  REQ -- "too long" --> PRE{{"PreCompact: what to keep"}}
  PRE --> SUM["summary"]
  SUM --> BACK{{"hooks: words, progress"}}
  SAID[("record on disk: words, ticks, session")] --> BACK
  SAID -- "after a restart" --> REQ
  SAID --> GUARD
  BACK --> REQ
  DRIVE -- "list_folders: what is left" --> MODEL
```

If you do only one thing, do step 6. It's the only one that holds when the model reads the rule and breaks it anyway.

## Reading someone else's code

You will meet this problem in code that somebody else wrote, and there it's hard to see, because nothing looks wrong. This section turns the steps into questions. It adds to [the checklist from post 3](/blog/claude-agent-sdk-read-any-script/#the-checklist).

1. **Where is the most important rule written?** If it's in the first prompt, it can be lost.
2. **Does anything happen on `compact_boundary`?** If not, nobody will know that it came.
3. **Is there a `CLAUDE.md` next to `setting_sources=[]`?** Then it's never read.
4. **What can the person say during the run, and who keeps it?**
5. **Who decides what is done, the model or the system that it changes?**
6. **What is in `self` when the process dies?** Each attribute that the model depends on is a question.
7. **How long can the hook's text get?** Look for something that grows with the job.
8. **What happens if the hook fails?** "The run goes on" is the default.

## Testing it without an API key

A failure that needs hours and a full conversation is one that nobody tests. This section shows how to bring it down to seconds, and what that proves.

The tests start the real Claude Code CLI that ships inside the SDK, and send it to a small server on your machine instead of the Claude API.

> **From post 2:** the same setup tested hooks and rollbacks ([testing without an API key](/blog/claude-agent-sdk-fix-dependencies-with-hooks-and-rollback/#testing-hooks-and-rewinds-without-an-api-key)). One thing had to change. That server reported the same few tokens for every request, so Claude Code never saw a full conversation. Here the number follows the size of the request ([`scripted_api.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/8ff5d38935a80f83896e64693d1eecaa43fb9df2/posts/08-long-runs/src/long_runs/scripted_api.py)).

Three kinds of tests hold this post together:

- **The steps.** Each finished step is played against all checks. It has to pass its own and fail the next one, so a check that always passes would be found.
- **The restart and the limit** ([`test_further.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/8ff5d38935a80f83896e64693d1eecaa43fb9df2/posts/08-long-runs/tests/test_further.py)). The CLI is killed during six different decisions, and the job has to end as if nothing had happened.
- **What the SDK does by itself** ([`test_sdk_facts.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/8ff5d38935a80f83896e64693d1eecaa43fb9df2/posts/08-long-runs/tests/test_sdk_facts.py)). Some of what this post relies on isn't in the documentation. Each such detail has a test. Run this file first when you raise the version.

```bash
uv run pytest            # offline: no key, no paid calls
```

The lab kills the CLI and throws the agent object away. It doesn't kill Python itself. So it shows what a new object knows, and not what a power cut does to SQLite.

## Dos and don'ts

This section is the short version, to keep next to your own code.

✅ **Do** test with a full conversation. `CLAUDE_CODE_AUTO_COMPACT_WINDOW=100000` in `ClaudeAgentOptions.env` brings the moment forward.

✅ **Do** put rules that hold for every job into the system prompt.

✅ **Do** store what the person says before you send it, on disk.

✅ **Do** put it back after every compaction and after every restart.

✅ **Do** take progress from the system that the agent changes, and let a tool show what is left.

✅ **Do** guard what can't be undone with code that fails closed, and that reads its rules from disk.

✅ **Do** store the session id before the session starts.

✅ **Do** measure a hook's text the way Claude Code does, where most emoji count as two.

✅ **Do** pin the SDK, and run the tests on its behavior when you raise it.

❌ **Don't** take `success` as proof that the rules were followed.

❌ **Don't** conclude from a short demo, or from ten good runs, that the rules stay.

❌ **Don't** raise the window and call it fixed. A bigger one only moves the moment.

❌ **Don't** rely on `resume` alone. It brings back the conversation, and not your program's variables.

❌ **Don't** let a hook's text grow with the job. Above 10,000 characters, most of it is gone.

❌ **Don't** expect a hook that raises to stop the run.

❌ **Don't** expect an agent with `setting_sources=[]` to read `CLAUDE.md`.

## Versions

| Tool or package | Version | Where it comes from |
|---|---|---|
| claude-agent-sdk | 0.2.205 | `pyproject.toml` pin |
| Claude Code CLI | 2.1.358 | Bundled inside claude-agent-sdk 0.2.205 |
| anyio | 4.17.0 | `pyproject.toml` pin; the async runtime |
| pydantic | 2.14.4 | `pyproject.toml` pin |
| pydantic-settings | 2.17.0 | `pyproject.toml` pin; all configuration |
| pytest | 9.2.0 | dev pin |
| mypy | 2.5.0 | dev pin, strict mode |
| ruff | 0.17.8 | dev pin |
| uv | 0.14.0 | `required-version` in `pyproject.toml` |
| Python | 3.12, 3.13, 3.14 | CI matrix; `requires-python = ">=3.12"` |
| Repository | commit `8ff5d38` | What the code, output and links here describe |

The exact dependency tree is in [`uv.lock`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/8ff5d38935a80f83896e64693d1eecaa43fb9df2/posts/08-long-runs/uv.lock), and `uv sync --frozen` installs exactly that. [`docs/architecture.md`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/8ff5d38935a80f83896e64693d1eecaa43fb9df2/posts/08-long-runs/docs/architecture.md) covers every piece with code references.

## The pyproject.toml this post was written against

This is the full [`pyproject.toml`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/8ff5d38935a80f83896e64693d1eecaa43fb9df2/posts/08-long-runs/pyproject.toml) at that commit:

```toml
[project]
name = "long-runs"
version = "0.1.0"
description = "Post 8: watch a long-running Claude agent forget its rules, then fix it one step at a time."
readme = "README.md"
license = "MIT"
license-files = ["LICENSE"]
requires-python = ">=3.12"
dependencies = [
    "claude-agent-sdk==0.2.205",
    "anyio==4.17.0",
    "pydantic==2.14.4",
    "pydantic-settings==2.17.0",
]

[project.scripts]
lesson = "long_runs.cli:main"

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

[tool.ruff]
line-length = 100
target-version = "py312"

[tool.ruff.lint]
select = ["E", "F", "W", "I", "UP", "B", "ASYNC", "SIM", "RUF", "TID"]

[tool.ruff.lint.flake8-tidy-imports.banned-api]
"os.environ".msg = "Read config through long_runs.config.Settings, built once in cli.main()."
"os.environb".msg = "Read config through long_runs.config.Settings, built once in cli.main()."
"os.getenv".msg = "Read config through long_runs.config.Settings, built once in cli.main()."
"os.getenvb".msg = "Read config through long_runs.config.Settings, built once in cli.main()."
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
disallow_untyped_calls = false

[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = "-ra --strict-markers"
markers = ["live: calls the real Claude API (costs money); opt in with LONG_RUNS_TESTS_USE_LIVE_API=true"]
```

## Sources

- Claude docs: [How the agent loop works](https://code.claude.com/docs/en/agent-sdk/agent-loop), on compaction and `CLAUDE.md`
- Claude docs: [Hooks](https://code.claude.com/docs/en/hooks), on `SessionStart`, `PreCompact`, the 10,000 characters per hook and hooks that run side by side
- Claude docs: [Hooks in the SDK](https://code.claude.com/docs/en/agent-sdk/hooks), on which events Python has
- Claude docs: [Work with sessions](https://code.claude.com/docs/en/agent-sdk/sessions), on `resume` and other machines

## Good to know

- The documentation describes the newest release, and this post describes 0.2.205. Where they differ, go by the tests.
- The hook that runs after a summary isn't an official part of the Python SDK. Before you raise the version, run `tests/test_sdk_facts.py`.
- A message that the person sends while the program is down isn't recorded. `tell()` raises then, and your app has to keep it until the agent is back.
- The record has no lock. Two processes that pick up the same job at the same time would both work on it. [Post 5, step 4](/blog/claude-agent-sdk-serve-many-users-with-fastapi/#step-4-two-messages-at-once) shows how to let only one in.
- Nothing here has been run with a real, paid model yet. So the tests show what the code around the AI does. They don't show how often a real model's summary loses a rule, or how well a real model follows what was put back.
