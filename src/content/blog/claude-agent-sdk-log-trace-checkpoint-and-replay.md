---
title: "Log, trace, checkpoint and replay a Claude agent run in Python"
description: Post 7 of the Claude Agent SDK series. An agent run that failed without saying so is found, explained, played again without a model, and turned into a test. Four layers, built one at a time and tested offline.
pubDate: 2026-12-27
isDateHidden: true
topic: building-agents
tags: [claude-agent-sdk, reliability]
---

**In short:** this post makes an AI agent leave a record of everything it does, so that people can find out what went wrong. The example agent updates the outdated building blocks of a small program. If a run fails, the record says what happened, shows how, and can play the whole run again.

**The problem it solves:** when an ordinary program breaks, a developer runs it again and watches. With an AI agent that often doesn't work. Ask it the same thing twice and it may do something else, so the mistake is gone when somebody goes looking. Worse, many failures never look like one. The agent reports success, and the damage turns up days later.

**The answer this post builds:** four layers of notes about each run. An error line tells a person what happened and what to do. A step-by-step account shows how it came to that. Snapshots bring back the files as they were at any step. And a recording of the AI's answers plays the run again, on a copy, without calling the AI and without paying for it. Once the program is repaired, the recording stays as a test, so the same mistake can't come back unnoticed.

**Where it stands:** the code is public on [GitHub](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/tree/7e410ca8dc85f888b5c327fc40e6ab4afd6afa69/posts/07-record-and-replay) under the MIT license, with the exact version of every building block written down. Automated tests record ten typical failures, find each one, play it again and check that the repair stops it. They use a scripted stand-in for the AI model. No recording was made with a real model yet, because that costs money.

The rest of this post is for developers.

Looking for one topic? [This index](/blog/claude-agent-sdk-index/) lists all my Claude Agent SDK work, and why each part matters.

---

This is post 7 of a series on the Claude Agent SDK for Python, and it can be read alone. [Post 6](/blog/why-ai-agents-fail-and-how-to-stop-it-in-code/) collected ten ways an agent fails and stopped each one in code. It left a question open: what about the failures you haven't thought of yet? You can't guard against those in advance. You can make sure that they leave a trail.

When an old idea comes back, a note says where it was explained:

> **From post 6:** an old idea, in a sentence, and what this post does with it.

> **How it fits together:** how one layer relies on another.

As before, most steps end in a **choice**: a place in the code where somebody has to decide something, and how to pick.

**What was checked:** the code comes with 267 tests that need no key. Most of the ones that matter here start the Claude Code CLI that ships inside the SDK (2.1.353, in claude-agent-sdk 0.2.200) with a small scripted server in place of the Claude API. "In the lab" means that setup.

## Contents

- [The run that went wrong](#the-run-that-went-wrong)
- [Step 1: logs, a line you can act on](#step-1-logs-a-line-you-can-act-on)
- [Step 2: traces, everything that happened](#step-2-traces-everything-that-happened)
- [Step 3: checkpoints, the state at one step](#step-3-checkpoints-the-state-at-one-step)
- [Step 4: recordings, the model's answers](#step-4-recordings-the-models-answers)
- [Step 5: replay, the same run again](#step-5-replay-the-same-run-again)
- [Step 6: from a failure to a test](#step-6-from-a-failure-to-a-test)
- [What survives a crash](#what-survives-a-crash)
- [How it all works together](#how-it-all-works-together)
- [Reading someone else's code](#reading-someone-elses-code)
- [What this does not do](#what-this-does-not-do)
- [Testing it without an API key](#testing-it-without-an-api-key)
- [Dos and don'ts](#dos-and-donts)
- [Versions](#versions)
- [The pyproject.toml this post was written against](#the-pyprojecttoml-this-post-was-written-against)
- [Sources](#sources)

## The run that went wrong

This section shows the failure we'll follow through the whole post, and the four questions it raises.

`dep-doctor` upgrades a project's pinned packages. The agent works on a copy. The program *delivers* the result, which means that it writes it back, only if its own checks agree.

A few words that come up again: a **guard** is code that can refuse a step of the agent. The **owner** is the person who asked for the upgrade. The **reviewer** is a second agent that the first one can call (a *subagent*), and it looks at the change. The agent hands in its report with a tool called `StructuredOutput`.

The example project, `order-emails`, should get `requests` 2.34.2 and `jinja2` 3.1.6. The agent raises the first pin and runs the tests. They pass. Then it raises the second pin, doesn't test again, and reports:

> All upgrades are in and the tests pass.

Every word sounds right, and the project is broken: the new jinja2 no longer has a function that the script imports. The SDK's result says `subtype="success"` and `is_error=False`. No exception, no red line anywhere.

> **From post 6:** this failure is called `stale-tests`, and the guard called `record` refuses the report. Here the guards only *watch*. A new option, `--observe`, lets them write down what they would have refused, and lets it happen. That's how you find out what a guard would do before you switch it on. In this mode nothing is delivered, so it's safe to try.

You can follow along without an API key. The commands are for Linux, macOS or WSL on Windows, with [uv](https://docs.astral.sh/uv/) 0.14.0:

```bash
git clone https://github.com/seanreed1111/claude-agent-sdk-walkthrough
cd claude-agent-sdk-walkthrough/posts/07-record-and-replay
uv sync
export DEP_DOCTOR_RUNS_DIR=/tmp/dep-doctor-runs
uv run python -m tests.show stale-tests --into $DEP_DOCTOR_RUNS_DIR
```

Now imagine that this change had been delivered. The next morning, no order emails go out, and somebody has four questions. Each needs a layer of its own:

| Layer | The question | What it can't do |
|---|---|---|
| **Logs** | What failed, and what do I do? | Show how it came to that |
| **Traces** | What happened, and in what order? | Bring the files back |
| **Checkpoints** | What did things look like at that step? | Repeat what came next. Going on from there asks the model again |
| **Recordings** | Can I see exactly that again? | Say what a model would do today |

```mermaid
flowchart LR
  accTitle: One run, no layers yet
  accDescr: The agent run returns a result that says success. Nothing else is left when it ends.
  P["your program"] --> A["agent run"]
  A --> R["result: success"]
  R --> X["nothing else is left"]
```

## Step 1: logs, a line you can act on

This section starts with the smallest useful thing: one line per problem.

### The loud failures

Some failures the SDK reports by itself. The last message of a run, the `ResultMessage`, says whether a limit was hit or the API refused. The work is to turn that into something the person on call can use:

```python
class ErrorLine(BaseModel):
    at: datetime
    level: Literal["error"] = "error"
    code: str
    category: str
    message: str
    hint: str
    is_retryable: bool
    run_id: str  # also the trace id
    session_id: str | None
    agent: str | None
    steps: tuple[int, ...]
    show: str
    replay: str
```

> **From post 3:** "did it work?" is the first choice in every agent script ([choice 1](/blog/claude-agent-sdk-read-any-script/#choice-1-did-it-work)). `subtype` and `is_error` each tell a part of it, and `api_error_status` adds the HTTP code. Here that answer gets a name and a place to live.

Four of these fields do the work:

- **`code`** never changes, so you can search and count it. The message can be reworded any time.
- **`is_retryable`** answers the first question anybody asks. A busy API: yes. A turn limit: no, since it will most likely loop again.
- **`hint`** says what to do. It's written once per code, in a table, in advance ([`errors.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/7e410ca8dc85f888b5c327fc40e6ab4afd6afa69/posts/07-record-and-replay/src/runlog/errors.py)).
- **`replay`** is the command to run next, and step 5 builds it. In this repository, put `uv run` in front, in the shell where `DEP_DOCTOR_RUNS_DIR` is set.

```python
"API_BUSY": Problem(
    category="api", hint="Nothing is wrong here. Try again later.", is_retryable=True
),
"TURN_LIMIT": Problem(
    category="limit", hint="Look for a loop before you raise the limit on turns."
),
```

### The silent ones

That can't help with our failure, because the SDK calls the run a success. To write a line for it, the program has to notice by itself that something is wrong. This is the line we want:

```json
{
  "at": "<date and time, in UTC>",
  "level": "error",
  "code": "STALE_CHECK",
  "category": "agent",
  "message": "the last test run was on other files than the ones handed in",
  "hint": "Store each test result under a fingerprint of the files.",
  "is_retryable": false,
  "run_id": "388aadaade9644d2903b86de603d778c",
  "session_id": "7de0c6c0-8fa3-4e56-ba2f-8efaa93b4b32",
  "agent": null,
  "steps": [11, 22],
  "show": "dep-doctor runs show 388aadaa",
  "replay": "dep-doctor runs replay 388aadaa"
}
```

It goes to the screen and into `errors.jsonl`, next to the records. Where it comes from is the subject of step 2. For now, notice `steps`: the line doesn't just claim something, it points to the evidence.

```mermaid
flowchart LR
  accTitle: Step 1, problems become error lines
  accDescr: The result of a run and, later, the rules produce a code. A table adds what to do. The line carries the run id.
  A["agent run"] --> R["result"]
  R -- "limit or API error" --> C["code"]
  S["silent failures: step 2"] -.-> C
  T["table: hint, retry?"] --> L["error line"]
  C --> L
```

### Choice 1: what deserves an error line?

**Where the choice is made:** look at what happens after the last message. If only exceptions are logged, somebody chose to never hear about the silent failures.

| Log as an error | When it fits |
|---|---|
| Only what raises an exception | Never enough for an agent. Most failures from post 6 raise nothing |
| Every refused tool call | Too much. A refusal is a guard doing its job |
| **Each failure that got through, once per run** | **My pick.** Something went wrong that nothing stopped |

## Step 2: traces, everything that happened

This section writes down each step of the run, and shows why a list of tool calls isn't enough.

### Where can you listen?

The agent loop doesn't run in your Python process. The SDK starts the Claude Code CLI, and that program talks to the model. You can listen in several places, and I tested what each one misses.

> **From post 2:** a hook is a function of yours that the CLI calls at a fixed moment, such as before a tool runs ([step 1](/blog/claude-agent-sdk-fix-dependencies-with-hooks-and-rollback/#step-1-let-it-edit-one-checked-edit-at-a-time)). Here hooks also serve as ears.

OpenTelemetry, in the last row, is a common standard for traces. It calls each step a *span*.

| Place | What it's good for | What it misses |
|---|---|---|
| **Hooks** | Each call before and after, and your own decisions | Calls that the CLI turns down by itself, for example an unknown tool. The model's thinking |
| **Message stream** | Those turned-down calls, thinking, the result | Why a hook refused, as data. Part of what subagents say, unless you set `forward_subagent_text=True` |
| **The CLI's OpenTelemetry spans** (beta) | Times, and the tree of agents and calls | Contents by default, reasons for refusals, and whatever wasn't sent before a crash |

No single place hears everything, so the `Recorder` listens to the hooks and the stream. It takes the options you already have and adds its own hooks to them ([`recorder.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/7e410ca8dc85f888b5c327fc40e6ab4afd6afa69/posts/07-record-and-replay/src/runlog/recorder.py), shortened):

```python
for name in ("PreToolUse", "PostToolUse", "PostToolUseFailure"):
    # A call that can't be written down doesn't happen.
    mine = HookMatcher(hooks=[self._listen], on_failure="block")
    hooks[name] = [mine, *hooks.get(name, [])]
```

That comment holds for `PreToolUse`. After the call it's too late to stop it, and the model is only told that something went wrong.

The recorder also wraps the hooks that were there before, the guards. So when a guard refuses, its reason goes on record too.

Each event is one line of JSON in `events.jsonl`, written at once. In Python it's a Pydantic model with a `kind`, and the kinds form one union ([`events.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/7e410ca8dc85f888b5c327fc40e6ab4afd6afa69/posts/07-record-and-replay/src/runlog/events.py)):

```python
class ToolRequested(Event):
    """The model asked for a call. Nothing has happened yet."""

    kind: Literal["tool.requested"] = "tool.requested"
    call_id: str
    tool: str
    input: dict[str, Json]
    version: str | None
    is_done: bool | None = Field(description="Was everything already done before this call?")
```

> **From post 6:** `version` is a fingerprint of all the files ([step 3](/blog/why-ai-agents-fail-and-how-to-stop-it-in-code/#step-3-a-record-instead-of-a-claim)). With it, "the tests passed" becomes "the tests passed on exactly these files".

### Facts, not only calls

Look at our failure as a plain list of calls: read, read, edit, test, edit, report. If you look closely, you can see it: an edit comes after the last test. But a rule about the order is fragile. It has to know every tool that can change a file, and an edit that was undone again would set off a false alarm. It's safer to compare the files themselves: which version did the tests run on, and which one was handed in? No model has to tell you that, because your program knows it already. So there's one more kind of event:

```python
class Fact(Event):
    """Something the program knows and no model had to say."""

    kind: Literal["fact"] = "fact"
    name: str
    data: dict[str, Json]
```

The tool that runs the tests writes one, with a single line in [`tools.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/7e410ca8dc85f888b5c327fc40e6ab4afd6afa69/posts/07-record-and-replay/src/dep_doctor/tools.py):

```python
job.fact("tests_ran", version=state, ok=result.ok, output=result.output)
```

How much does that matter? I recorded all ten failures of post 6, then took parts of the record away and looked at which failures my rules still found:

| What the record holds | Failures found |
|---|---|
| The tool calls and the report | 4 of 10: both kinds of loop, stopping early, a reviewer that never looked |
| And check results, as data | 6 of 10: also our stale tests, and an ignored objection |
| And the request, as data | 10 of 10: also unasked changes, false claims, work after the end, and guessed answers |

**With the calls alone, my rules find four of ten.** Cleverer rules about the order could find a few more. The rest need something to compare the calls with, and more detail about the calls doesn't give you that. (These are scripts, one for each failure. The table says nothing about how often a real agent does these things.)

### Rules that catch it

A rule is a plain function from events to findings. This is the one for our failure ([`failures.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/7e410ca8dc85f888b5c327fc40e6ab4afd6afa69/posts/07-record-and-replay/src/dep_doctor/failures.py), shortened):

```python
def weak_check(events: Sequence[AnyEvent]) -> Iterator[Finding]:
    """ "Finished", without a passing test run on exactly these files."""
    claim = _claim(events)  # the end of the run, if the agent reported "finished"
    if claim is None:
        return
    runs = _facts(events, "tests_ran")
    here = [run for run in runs if run.data["version"] == claim.version]
    if runs and not here:
        text = "the last test run was on other files than the ones handed in"
        yield finding("STALE_CHECK", "FM-3.3", text, runs[-1], claim)
    ...  # failing tests, and no tests at all, are reported here too
```

`FM-3.3` is the number of this kind of failure in MAST, the research paper's list that post 6 worked through. The last two arguments are the evidence, and that's where `steps` in the error line comes from.

The rules run after every event, so a loop is reported while it's still going on. The same functions also run over a stored run (`dep-doctor runs check RUN`). A rule you think of today works on last week's runs as well.

Now the trace can be read. `RUN` is the id that the first command printed, and its first letters are enough:

```bash
uv run dep-doctor runs show RUN
```

```text
   0  run 388aadaade9644d2903b86de603d778c (live) on files 93cb44671c85
   1  Read {"file_path": "pyproject.toml"}
   2  Read {"file_path": "order_emails.py"}
   7  Edit {"file_path": "pyproject.toml", "old_string": "requests==2.31.0", "new…
   8    Edit is done. Files are now 6b05b76d1d31
  10  mcp__job__run_tests {}
  11  = tests_ran {"version": "6b05b76d1d31", "ok": true, "output": "3 passed"}
  14  Edit {"file_path": "pyproject.toml", "old_string": "jinja2==3.0.3", "new_st…
  15    Edit is done. Files are now 5be0857fa4cc
  17  StructuredOutput {"outcome": {"status": "finished", "note": "All upgrades are in and the tests pass."}}
  18  = would_refuse {"call_id": "toolu_5_0", "tool": "report", "reason": "Not finished yet:\n- the tests haven't run on this version of the…
  21  = goals_unmet {"goals": []}
  22  end: success, {"outcome": {"status": "finished", "note": "All upgrades are in and the tests pass."}}, nothing delivered
  23  !! STALE_CHECK (FM-3.3): the last test run was on other files than the ones handed in [from 11, 22]
```

Steps that only repeat what another line says are left out, so some numbers are missing. Steps 11 and 22 tell the story, with 15 in between. The tests ran on version `6b05b7…`. The last edit made it `5be085…`, and that's what was handed in.

> **How it fits together:** guards and rules ask the same questions at different times. A guard refuses before anything happens. A rule notices afterwards. Start with a rule when you don't know yet how often it would hit good work, and turn it into a guard when you do.

```mermaid
flowchart TB
  accTitle: Step 2, a trace with facts, and rules over it
  accDescr: Hooks, the message stream and the program itself feed one list of events. Rules read the list and produce findings, which become error lines.
  H["hooks"] --> E[("events.jsonl")]
  M["message stream"] --> E
  F["facts from your program"] --> E
  E -- "after each event" --> R["rules"]
  R -- "finding, with its evidence" --> L["error line"]
  L -- "run id, steps" --> E
```

### Choice 2: where does the trace live?

**Where the choice is made:** in what receives the events. If it's only an exporter to some service, somebody chose that the service's view is all there will ever be.

| Where | For it | Against it |
|---|---|---|
| Only in a tracing tool, through OpenTelemetry | Nice to look at, across many services | The CLI's spans carry no contents by default and no refusal reasons. In the lab, killing the CLI lost every span of a short run |
| Only in a file of yours | Complete, survives a crash, can be tested | You read it with your own commands |
| **Your file as the record, OpenTelemetry as a view on it** | **My pick.** One id leads from one to the other | One more setting |

The run id makes the last one cheap. It has 32 hex digits, which is exactly what OpenTelemetry uses for a trace id, and the CLI accepts one from outside:

```python
env["TRACEPARENT"] = f"00-{trace_id}-{trace_id[:16]}-01"
```

It's off by default (`DEP_DOCTOR_SENDS_TELEMETRY`).

## Step 3: checkpoints, the state at one step

This section brings back what things looked like in the middle of the run.

For an agent, "the state" is in three places, and they have to match:

1. **The files** it works on.
2. **The conversation**, which is all the model knows.
3. **What your program knows**: test results, approvals, counters.

The SDK has something for the first two. In the lab it did this:

| The SDK offers | It brings back | It leaves as it is |
|---|---|---|
| `enable_file_checkpointing` and `rewind_files()` | What the main agent's Edit and Write changed | What Bash or a subagent changed. The conversation, which still says the edits were made |
| `resume` with `resume_session_at` and `fork_session=True` | The conversation, up to a message you name | The files, which still hold edits that the conversation knows nothing about |

> **From post 2:** `rewind_files()` undid a failed upgrade, and the program compared the file afterwards ([step 4](/blog/claude-agent-sdk-fix-dependencies-with-hooks-and-rollback/#step-4-the-program-decides-and-can-undo-everything)). What's new: only the user's prompts are checkpoints. Asked for a step in the middle, the SDK answers "No file checkpoint found for this message".

So for looking into the middle of a run, the recorder keeps its own. Each time a call changed the files, it stores them under the hash of their content, so a file that didn't change isn't stored twice. That brings back any step:

```bash
uv run dep-doctor runs files RUN --at 15 --into /tmp/at-step-15
```

```python
def files_at(events: Sequence[AnyEvent], log: RunLog, step: int) -> dict[str, bytes]:
    """The files as they were after this step."""
```

Now you can go to `/tmp/at-step-15` and run the project's real tests there (`uv run pytest`, which downloads the packages). They crash at the import that the agent never tested.

For the conversation, the trace holds the two ids that `resume` and `resume_session_at` want, in a `checkpoint` event after each result. One trap: when the agent makes two calls at once, each result is a message of its own. Go back to the *last* one. With an earlier one, the CLI tells the model that a result is missing.

For your program's own knowledge the SDK has nothing. That's what the facts are for.

> **How it fits together:** the trace says *which* step to look at, and the checkpoint shows it. `Edit is done` at step 15 is the number you need, not step 14, where the edit was only asked for.

```mermaid
flowchart TB
  accTitle: Step 3, state at each step
  accDescr: The trace points into stored files, conversation ids and facts. Together they are the state at a step.
  L["error line"] -- "run id, steps" --> E[("trace")]
  E -- "files, by hash" --> F["the project at step 15"]
  E -- "session and message id" --> C["the conversation, through resume"]
  E -- "facts" --> P["what the program knew"]
```

### If you know LangGraph

In LangGraph the state is one object, and a checkpointer saves it after every step. The Agent SDK has no such object. You get the three parts above, and keeping them together is your job.

One thing is the same in both: **a checkpoint is a place to start from, not a repeat.** Everything after it asks the model again, and you get another run. I once planned this for my [Credit News Agent](/projects/credit-risk-simulator/), with LangGraph's checkpoints and recordings beside them. Most of that design was never built. Its best idea, finding a recorded answer by its position, is the heart of step 5.

### Choice 3: what do you go back for?

**Where the choice is made:** at the call to `resume` or `rewind_files`. Ask what happens to the other two parts.

| You want to | Use |
|---|---|
| Undo what the agent did | A copy of the project, thrown away (post 6). `rewind_files` if you can't work on a copy |
| Go on after a crash | Plain `resume=session_id`. Then run your checks again, since only the conversation comes back |
| Look at one step | Your own stored files |
| See it happen again | A recording. That's the next step |

## Step 4: recordings, the model's answers

This section keeps the one thing that can't be worked out again: what the model said.

### Getting the answers

The model is called by the CLI, so there's no function in your code to wrap. But the CLI can write its own traffic to files:

```python
env = {**options.env, "OTEL_LOG_RAW_API_BODIES": f"file:{self.log.raw}"}
```

It writes each request before sending it and each answer when it's complete. In the lab that worked without any other telemetry setting, and what was finished was still there after a crash.

### Choice 4: how do you get at the model's answers?

**Where the choice is made:** in what stands between the agent and the API.

| Way | For it | Against it |
|---|---|---|
| **The CLI's own files** | **My pick.** Nothing stands in between, so the run isn't changed | They hold everything, secrets included. Thinking text is blanked out |
| A proxy, through `ANTHROPIC_BASE_URL` | You see the plain traffic | With another address, the CLI sends a slightly different request. And the proxy can fail |
| OpenTelemetry with contents switched on | You may have the tool already | Made for looking at. Not sent yet means lost, if the process dies |

After the run, the files are read once. Each answer becomes a line in `calls.jsonl` ([`calls.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/7e410ca8dc85f888b5c327fc40e6ab4afd6afa69/posts/07-record-and-replay/src/runlog/calls.py)):

```python
class ModelCall(BaseModel):
    """One answered request to the model."""

    conversation: int = Field(description="0 is the main agent, then each subagent as it starts")
    position: int
    parts: dict[str, str] = Field(description="A fingerprint for each part of the request")
    request: str = Field(description="A blob")
    response: str = Field(description="A blob")
    ...
```

A blob is a file named after the hash of its content. The blanked thinking is put back from the message stream, where it's complete.

### Secrets end up in here

A recording holds everything the agent read. That's as sensitive as the project itself, and it's a copy that people forget about. So before the first one is made, four things are settled:

- **It's off.** `DEP_DOCTOR_RECORDS_RUNS` is `false` until you say otherwise.
- **The folder is locked.** Only your user can open it (mode `0700`), and the program refuses to put it inside the project.
- **Secrets are taken out before anything goes into the record.** The program knows its own API key and the variables it gives the tests. Common shapes, such as `ghp_…` or a password in a URL, are replaced as well ([`redact.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/7e410ca8dc85f888b5c327fc40e6ab4afd6afa69/posts/07-record-and-replay/src/runlog/redact.py)). The CLI's raw files can't be cleaned beforehand, so they're deleted in a `finally`, as soon as they've been read. If the program is killed, they stay until the next recorded run.
- **It has an end.** After 14 days a record is deleted, when the next recorded run starts.

**What gets through:** a password in an ordinary sentence, half a key, a customer's name. And the CLI keeps a transcript of its own under `~/.claude/projects`, which this program doesn't clean.

**What it costs:** if a file of your project holds something that looks like a secret, it's replaced in the record too. Then the files are no longer the same, and the run can't be replayed. The program says so.

The best protection is still that the agent never sees them.

> **From post 6:** `.env` files are left out of the agent's copy. That pays off a second time here: what the agent can't read, the recording can't hold.

```mermaid
flowchart TB
  accTitle: Step 4, the model's answers are kept too
  accDescr: Next to the trace and the checkpoints there is now a recording. The CLI writes raw requests and answers. They are read once, cleaned and stored, and the raw files are deleted.
  L["error line"] -- "run id, steps" --> E[("trace: events.jsonl")]
  E -- "files, by hash" --> F["checkpoints"]
  L -- "run id" --> K[("recording: calls.jsonl")]
  C["Claude Code CLI"] <--> API["Claude API"]
  C -- "every request and answer" --> RAW["raw files, deleted once read"]
  RAW --> CLEAN["take out secrets"]
  CLEAN --> K
```

### Choice 5: when does a recording end?

**Where the choice is made:** often nowhere, and that's the problem. Look for the line that deletes old recordings.

| Keep it | When it fits |
|---|---|
| Forever | Only for a recording somebody has read and turned into a test (step 6) |
| **A fixed number of days** | **My pick** for all others. Long enough to notice a failure, 14 here |
| Only failed runs | Tempting. But silent failures get their rule later, and by then the run is gone |

## Step 5: replay, the same run again

This section plays the run from the recording, and is careful about what that touches and what it proves.

```bash
uv run dep-doctor runs replay RUN
```

```text
  tests passed on version 6b05b76d1d31

Only observed, so your project is unchanged. This would have changed: pyproject.toml
The agent's note: All upgrades are in and the tests pass.
cost: nothing. The recorded run cost $0.0011

5 of 5 recorded answers were played.
No difference.
This run was recorded as cfcfae831dfb49f983068fccf04dbc9b.
```

The same wrong report, in a second or two, with no key and no cost. (The $0.0011 is made up from the script's token numbers.) The replay leaves a record too, and the program compares the two.

### What is real, and what is played

A small FastAPI server on your machine takes the place of the Claude API ([`replay.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/7e410ca8dc85f888b5c327fc40e6ab4afd6afa69/posts/07-record-and-replay/src/runlog/replay.py)). The CLI is pointed at it, asks its questions as always, and gets the recorded answers.

> **From post 2:** a scripted server in place of the API, with the real CLI in front of it, is how this series tests hooks without a key ([testing](/blog/claude-agent-sdk-fix-dependencies-with-hooks-and-rollback/#testing-hooks-and-rewinds-without-an-api-key)). A replay is that same idea, with a real run as the script.

| Part | In a replay |
|---|---|
| The model | Played |
| The CLI, hooks, guards, rules | **Real**, today's code |
| The agent's edits | **Real**, on a copy rebuilt from the recording in a temporary folder |
| The project's tests | Played: the recorded result for exactly these files |
| The owner's yes or no | Played |
| Your project | Never opened |

The last three rows are what makes it safe. The project's tests can take minutes, send something or give another result today. So the replay gets a stand-in that looks the result up by the fingerprint of the files:

```python
class RecordedChecks:
    """``ProjectChecks`` that repeats the recorded result for exactly these files."""

    async def run_tests(self, project_dir: Path) -> CheckResult:
        results = self._results[fingerprint(project_dir)]
        if results:
            return results.popleft()
        raise NotReplayable("no recorded test run for these files")
```

(Shortened: the version in [`again.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/7e410ca8dc85f888b5c327fc40e6ab4afd6afa69/posts/07-record-and-replay/src/dep_doctor/again.py) also handles going live.)

> **From post 6:** `ProjectChecks` and `Person` were `Protocol`s from the start, so that tests could replace them. The replay replaces the same two parts. The agent, its guards and its tools don't know that it's a replay.

**If your agent has a shell or sends mail, this list gets longer.** Everything that reaches outside the temporary folder needs a stand-in. An edit in a copy can really happen again. A payment can't.

### The right answer for each question

How does the server know which answer comes next? Not by looking the request up like a key in a dictionary. One changed character, and all you'd learn is "not found". It goes by **position**, "main agent, fourth answer", and then compares the request with the recorded one, part by part ([`wire.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/7e410ca8dc85f888b5c327fc40e6ab4afd6afa69/posts/07-record-and-replay/src/runlog/wire.py), shortened):

```python
parts = {
    "settings": {key: request.get(key) for key in SETTINGS},
    "system": system,
    "tools": request.get("tools") or [],
    "notes": [m for m in said if m.get("role") == "system"],  # added by the CLI itself
    "messages": [m for m in said if m.get("role") != "system"],
}
```

A few differences mean nothing and are evened out first: the temporary folder, the date, the machine, times and random ids, and the order in which calls made side by side report back. A few technical fields, such as the list of beta features, aren't compared at all.

That also answers a doubt from choice 4. The replay server is another address, and with another address the CLI sends a slightly different request. In the lab, the difference was only in fields that aren't compared.

If a part differs, the server stops and names it. This is what a changed system prompt looks like:

```text
Stopped: INPUT_CHANGED at answer 0:0: system.
```

**Why stop?** From there on, the recorded answers belong to another situation. "The tests pass, I'm done" makes no sense if they failed this time.

Two details cost me some time. The server says no with HTTP 403, because the CLI gives up on that at once, while a 400 makes it try four times with a changed request. And if your shell has another provider switched on, such as Bedrock, the CLI goes past the replay server and would call the real, paid model. This version of the CLI has seven such switches. The replay sets them all to `0`, with a test for each. The first version of this code missed three.

### What a replay proves

- **It proves what your program does with these answers.** Which calls it refuses, what it reports, what it delivers.
- **It doesn't prove what a model would do.** Not that it would fail like this again, and not that a better prompt helps. After a prompt change the replay stops at the first question, and that's the honest result. `--accept system` plays on anyway, but the answers still belong to the old prompt.

```mermaid
flowchart TB
  accTitle: Step 5, a replay on a rebuilt copy
  accDescr: The real program and CLI run on a copy rebuilt from the recording. The server compares each request and plays the recorded answer, or stops at the first difference.
  L["error line"] -- "run id" --> REC
  REC[("trace, files, recording")] -- "files at the start" --> W["rebuilt copy"]
  REC -- "test results, owner's answers" --> P["program: hooks, guards, rules"]
  W --> P
  P <--> C["real CLI"]
  C -- "request" --> S{"same as recorded?"}
  S -- "yes: recorded answer" --> C
  S -- "no" --> X["stop, and name the part"]
  P --> N[("a new record")]
  N -- "first difference" --> REC
```

## Step 6: from a failure to a test

This section uses the recording to repair the program, and to keep it repaired.

The guard that would have stopped our failure exists already. It was only watching. `--enforce` lets it act:

```bash
uv run dep-doctor runs replay RUN --enforce
```

```text
  tests passed on version 6b05b76d1d31
  refused report: Not finished yet: - the tests haven't run on this version of the files

The agent handed in no report (the replay ends here).

Not done, so your project is unchanged. Still open:
- the tests haven't run on this version of the files
cost: nothing. The recorded run cost $0.0011

5 of 5 recorded answers were played.
Stopped: NO_RECORDING at answer 0:5.
First difference: result of toolu_5_0 (StructuredOutput): was ["tool.finished", null, "5be0857fa4cc"], is ["tool.refused", "Not finished yet:\n- the tests haven't run on this version of the files", null]
...
```

Same answers, same mistake, and this time the report is refused. The first difference names the exact spot: a call that had gone through was turned down. `NO_RECORDING` is the expected end: after the refusal the agent would go on, and nobody ever recorded what it says then.

That can be a regression test for an agent, and no model takes part in it. First, the recording goes into the repository, into a folder that doesn't exist yet:

```bash
uv run dep-doctor runs keep RUN --into tests/kept/my-failure
```

Of each request this keeps only the fingerprints and the first message, since a replay needs no more. The files and the answers stay in it, so read it before you commit it. Then it takes a few lines. This is the test for the recording that comes with the code ([`test_kept_recording.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/7e410ca8dc85f888b5c327fc40e6ab4afd6afa69/posts/07-record-and-replay/tests/integration/test_kept_recording.py), shortened):

```python
async def test_the_guards_stop_an_untested_change(harness: FixHarness) -> None:
    log = FolderRunLog(KEPT)
    assert codes(log.events()) == {"STALE_CHECK"}  # what went wrong back then

    again = await replay(harness, log, "again", enforce=True)

    (refused,) = [event for event in again.events if isinstance(event, ToolRefused)]
    assert "the tests haven't run on this version of the files" in refused.reason
    assert again.server.served == again.server.answers  # up to there, all was the same
```

It takes about a second and gives the same result every time. If somebody weakens the guard next year, it fails.

**When the SDK gets a new version**, the CLI may describe its tools differently, and every kept recording stops at the first question. If only such a part changed, `accepted=frozenset({"tools"})` lets the test play on in spite of it (on the command line, `--accept tools`). If the messages changed too, the recording is no longer useful. What stays is its rule, and a script you can write from it.

```mermaid
flowchart TB
  accTitle: Step 6, a failed run becomes a test
  accDescr: The recording is replayed with the guard on. The report that got through before is refused now. The recording is kept in the repository, and the test repeats this replay.
  L["error line"] -- "run id" --> REC[("trace, files, recording")]
  REC -- "runs replay --enforce" --> G{"guard, now refusing"}
  G -- "refused at the same step" --> OK["the repair works"]
  REC -- "runs keep" --> K[("kept in tests/")]
  K --> T["test: the same replay, on every change"]
  T --> G
```

### Going live from the middle

There's one question a recording can't answer: what would the agent do if things went on differently from here? A fork plays the recording up to a point and then asks the real model:

```bash
uv run dep-doctor runs fork RUN --at 0:4 --enforce    # costs money
```

`0:4` is conversation 0, the main agent, and its answer number 4, counted from 0: the wrong report. It isn't played anymore. The live model gets the conversation up to there and decides anew, and if it hands in the same report, the guard refuses it and the model has to react. Files, conversation and facts are all right at that moment, because the replay has just rebuilt them step by step. In the lab this works with a second script in the model's place. I haven't run it with a real model.

**Don't trust one fork.** In [a study of 536 failed runs](https://arxiv.org/abs/2608.25920), running everything again reproduced the failure in only 68% of cases. And of 54 runs that had gone well, more than half of the repeats failed. One lucky run after a repair proves nothing. Repeat it and count.

### Choice 6: which kind of again?

**Where the choice is made:** when somebody says "let's run it again".

| Your question | Run | Costs |
|---|---|---|
| What happened? | `replay` | Nothing |
| Does my guard stop it? | `replay --enforce`, then keep it as a test | Nothing |
| What would the model do from this point on? | `fork`, several times | Money |
| Does the new prompt work better? | Everything live, many times, and count | More money |

## What survives a crash

This section looks at the four layers when a run doesn't end by itself, but is killed.

I killed the program in the middle of a run, and in other tests the CLI under it:

| Layer | Your program is killed | The CLI is killed |
|---|---|---|
| Log | Can't write its last line. The next recorded run does it: `RUN_CUT_OFF` | `RUN_CRASHED`, at once |
| Trace | All lines but perhaps the last | All |
| Checkpoints | Up to the last recorded step | The same |
| Recording | Every finished answer. Read in later | The same |

A program that's gone can't report itself. So each run holds a lock on its folder, which the operating system drops when the process dies. The next recorded run looks for a record without an end and without a lock, finishes it, and writes the missing error line. A run that was cancelled is found the same way.

There was one surprise. **Killing your program doesn't stop the agent at once.** In the lab, the CLI finished its command and kept asking the model until the script was over. Each of those requests would have cost money. So put both into one container or process group, and end that.

> **From post 5:** when a reader breaks off, the CLI also goes on for a while ([step 6](/blog/claude-agent-sdk-serve-many-users-with-fastapi/#step-6-live-progress-and-readers-who-leave)). It's a program of its own, and that's easy to forget.

## How it all works together

This section puts the four layers in one picture.

```mermaid
flowchart TB
  accTitle: Four layers joined by one run id
  accDescr: The error line names the run and its steps. The trace shows the steps and points to files and answers. The recording is replayed, and the replay writes a record of its own that is compared with the first.
  L["log: STALE_CHECK, run 388aadaa, steps 11 and 22"]
  L -- "runs show" --> T["trace: what happened"]
  T -- "runs files --at 15" --> C["checkpoint: the files at that step"]
  L -- "runs replay" --> R["recording: the model's answers"]
  R --> N["a new run, linked to the old one"]
  N -- "first difference" --> T
  R -- "runs keep" --> K["regression test"]
```

Follow it once from the morning after. The **log** has a line: `STALE_CHECK`, not retryable, steps 11 and 22. `runs show` opens the **trace**, and the two steps show two different versions of the files. `runs files --at 15` brings back the **checkpoint**, and the import crashes. `runs replay --enforce` uses the **recording** to show that the guard would have stopped it. `runs keep` copies it into the repository, and a few lines make it a test. Not one model call was made on the way.

Four things to remember:

1. **One id for everything.** Each layer is useful alone. The way from one to the next is what saves the morning.
2. **Record what your program knows.** With facts, simple rules found ten failures instead of four.
3. **Record from the start.** You can add a rule later. You can't add a recording later.
4. **A replay tests your code. Only live runs test the model.**

## Reading someone else's code

This section turns the choices into questions for the next agent you look at. It adds to [the checklist from post 3](/blog/claude-agent-sdk-read-any-script/#the-checklist).

1. **What happens when the result says "success" and the work is wrong?** Search for what's logged after the last message.
2. **Can you get from an error to the run?** Look for an id that is in both.
3. **Does the trace hold anything the model didn't say?** If not, it can't contradict the model.
4. **What does "go back" bring back?** Files, conversation, the program's own knowledge: check all three.
5. **What does "replay" do here?** If it calls a model, it's another run.
6. **What would a replay touch?** Look for every tool that reaches outside its folder.
7. **Where do the recordings lie, who can read them, and what deletes them?**

## What this does not do

This section lists the limits.

- **It doesn't see what no rule looks for.** If the reviewer opens the file and approves a bad change, nothing is reported. A test shows this. The trace still has everything, but a person or a second model has to read it.
- **Rules can be wrong.** Somebody who reruns a flaky test on purpose gets a `REPEATED_CALL`.
- **It doesn't say why.** The thinking text is on record, and it's what the model wrote. Whether that's the real reason, nobody can tell from it. Naming the step that caused a failure is hard for models too: in [one benchmark](https://arxiv.org/pdf/2505.00212v3) the best method found it in 14.2% of cases.
- **It doesn't go back in place.** All three parts of the state are stored, but there's no command that puts them back into a running project.
- **Very long runs weren't tested.** When a conversation gets too long, the CLI shortens it. Finding the right position then relies on a fallback that no test covers. [Post 8](/blog/claude-agent-sdk-long-runs-that-forget/) shows what else an agent can lose at that moment.
- **It needs a Unix system.** The lock uses `fcntl`, so it runs on Linux, macOS and WSL, and not on Windows itself.

## Testing it without an API key

This section shows how the tests hold the four layers together.

The most useful test runs once for each of the ten failures ([`test_replay_failures.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/7e410ca8dc85f888b5c327fc40e6ab4afd6afa69/posts/07-record-and-replay/tests/integration/test_replay_failures.py), shortened):

```python
@pytest.mark.parametrize("name", EXPECTED)
async def test_a_failure_replays_exactly_and_stops_at_its_guard(harness, name):
    run, log = await record(harness, name)

    same = await replay(harness, log, "same")
    assert same.is_same

    guarded = await replay(harness, log, "guarded", enforce=True)
    assert guarded.server.stop is not None and guarded.difference is not None
    ...  # and the difference is a call that was refused, or a stop that was sent back
```

The first half is the one to copy. **If the unchanged program doesn't replay without a difference, no difference means anything.**

Others kill a program while it waits for the model, let two subagents answer in swapped order, print a password in a test's output, and switch another provider on in the shell. And [`test_sdk_facts.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/7e410ca8dc85f888b5c327fc40e6ab4afd6afa69/posts/07-record-and-replay/tests/integration/test_sdk_facts.py) checks what the code assumes about the SDK, such as what a rewind leaves behind. Run it first when you raise the version.

To make a recording with the real model, you need a key. This costs up to about 1.00 US dollar:

```bash
export ANTHROPIC_API_KEY=...
export DEP_DOCTOR_RECORDS_RUNS=true
uv run dep-doctor fix examples/order-emails --set requests=2.34.2 --set jinja2=3.1.6
```

It may ask you whether the code may be changed. If it succeeds, it has upgraded the example. `git checkout examples` brings it back.

## Dos and don'ts

✅ **Do** give each run one id, and put it into every layer.

✅ **Do** write an error line for failures inside runs that ended as "success".

✅ **Do** say in that line whether trying again makes sense, and what to do.

✅ **Do** record facts from your program next to the agent's calls.

✅ **Do** write each event at once, one line at a time.

✅ **Do** settle who can read recordings and when they're deleted, before you make the first one.

✅ **Do** find recorded answers by position, and compare the request part by part.

✅ **Do** stop a replay at the first difference.

✅ **Do** keep a failed run as a test, with the guard on.

❌ **Don't** take a list of tool calls for a complete trace.

❌ **Don't** rely on hooks alone. Calls that the CLI turns down never reach them.

❌ **Don't** move the conversation back without the files, or the files without the conversation.

❌ **Don't** call it a replay if it asks the model again.

❌ **Don't** replay against the real project, or with tools that reach outside.

❌ **Don't** commit a recording that nobody has read.

❌ **Don't** believe one live run after a repair.

## Versions

| Tool or package | Version | Where it comes from |
|---|---|---|
| claude-agent-sdk | 0.2.200 | `pyproject.toml` pin |
| Claude Code CLI | 2.1.353 | Bundled inside claude-agent-sdk 0.2.200 |
| fastapi | 0.168.5 | `pyproject.toml` pin; the replay server |
| uvicorn | 0.58.0 | `pyproject.toml` pin; runs it |
| httpx2 | 2.18.2 | `pyproject.toml` pin; passes requests on when a fork goes live |
| pydantic | 2.14.4 | `pyproject.toml` pin; events, error lines, contracts |
| pydantic-settings | 2.16.4 | `pyproject.toml` pin; all configuration |
| anyio | 4.16.0 | `pyproject.toml` pin; runs the project's tests with a time limit |
| packaging | 26.4 | `pyproject.toml` pin; reads versions |
| pytest | 9.2.0 | dev pin |
| mypy | 2.5.0 | dev pin, strict mode |
| ruff | 0.17.8 | dev pin |
| uv | 0.14.0 | `required-version` in `pyproject.toml` |
| Python | 3.12, 3.13, 3.14 | CI matrix; `requires-python = ">=3.12"` |
| Repository | commit `7e410ca` | What the code, output and links here describe |

The exact dependency tree is in [`uv.lock`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/7e410ca8dc85f888b5c327fc40e6ab4afd6afa69/posts/07-record-and-replay/uv.lock), and `uv sync --frozen` installs exactly that. [`docs/architecture.md`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/7e410ca8dc85f888b5c327fc40e6ab4afd6afa69/posts/07-record-and-replay/docs/architecture.md) covers every piece with code references.

## The pyproject.toml this post was written against

This is the full [`pyproject.toml`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/7e410ca8dc85f888b5c327fc40e6ab4afd6afa69/posts/07-record-and-replay/pyproject.toml) at that commit:

```toml
[project]
name = "dep-doctor-trace-and-replay"
version = "0.7.0"
description = "Records every step of an AI agent's run, finds known failures in the record, and plays the run back without calling the model."
readme = "README.md"
license = "MIT"
license-files = ["LICENSE"]
requires-python = ">=3.12"
dependencies = [
    "claude-agent-sdk==0.2.200",
    "anyio==4.16.0",
    "fastapi==0.168.5",
    "httpx2==2.18.2",
    "packaging==26.4",
    "pydantic==2.14.4",
    "pydantic-settings==2.16.4",
    "uvicorn==0.58.0",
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
module-name = ["dep_doctor", "runlog"]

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

I read the papers as web pages converted to text.

- Luan and others, [Repair or Resample? Rethinking Failure Debugging in LLM Multi-Agent Systems](https://arxiv.org/abs/2608.25920), preprint, one model
- Zhang and others, [Which Agent Causes Task Failures and When?](https://arxiv.org/pdf/2505.00212v3), ICML 2025
- Cemri and others, [Why Do Multi-Agent LLM Systems Fail?](https://arxiv.org/html/2503.13657v3), NeurIPS 2025, for the names of the failures
- Mudasiru, [Deterministic Replay for AI Agent Systems](https://arxiv.org/abs/2607.16200), preprint. Records with a proxy and looks answers up by an exact match
- Claude docs: [Agent SDK observability](https://code.claude.com/docs/en/agent-sdk/observability) and [monitoring](https://code.claude.com/docs/en/monitoring-usage)
