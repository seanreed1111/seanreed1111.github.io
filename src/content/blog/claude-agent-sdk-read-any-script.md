---
title: "Read any Claude Agent SDK script: the choices that decide what your agent really does"
description: Post 3 of the Claude Agent SDK series. A short agent script reports success, does nothing and leaks a secret. We review it line by line, see each mistake happen offline, and learn how to make the right choice in any script.
pubDate: 2026-12-26
isDateHidden: true
topic: building-agents
tags: [claude-agent-sdk, testing-and-code-quality]
---

**In short:** this post teaches you to review code that runs an AI agent, even code you've never seen before. It takes a short script that looks fine, shows what it really does, and repairs it one decision at a time.

**The problem it solves:** an AI agent can finish, report success and have done nothing. It can also read a file it should never have opened, such as one that holds passwords. The cause is often a single line of setup code that looks harmless, so it gets through review. The program runs without an error, and nobody finds out until the missing report or the leaked secret turns up.

**The answer this post builds:** seven questions to ask about any agent script, in the order you'd read it. For each one you'll see where the choice is made in the code, what the wrong choice looks like from the outside, and how to pick the right one for what you want to do.

**Where it stands:** the code is public on [GitHub](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/tree/551b376079ebf8f7484baf13680cf3ccde9605eb/posts/03-read-a-run) under the MIT license, with every version pinned. You can run everything in this post for free, without an account or an API key. Its claims are backed by automated tests that run the real Claude Code program with a scripted stand-in for the AI model. What that can't show is how often a real model would make a given move, and the post says so where it matters.

The rest of this post is for developers.

Looking for one topic? [This index](/blog/claude-agent-sdk-index/) lists all my Claude Agent SDK work, and why each part matters.

---

This is post 3 of a series on the Claude Agent SDK for Python. [Post 1](/blog/claude-agent-sdk-walkthrough/) built `dep-doctor`, an agent that audits a project's dependencies. [Post 2](/blog/claude-agent-sdk-fix-dependencies-with-hooks-and-rollback/) let it fix them. Both showed code that makes the right choices. This one starts from code that makes the wrong ones, because that's what you'll meet in a pull request.

You can read it without the other two. When an idea from one of them comes back, a note links to the section that explains it:

> **From post 1:** an old idea, in a sentence, and what this post does with it.

**What was checked:** the behaviour described below was run, and nearly all of it is now a test in the repository: 88 tests that need no key, about 45 of which start the Claude Code CLI that ships inside the SDK (2.1.353, in claude-agent-sdk 0.2.200). A small scripted server takes the place of the Claude API. So the agent loop, the permission checks and the hooks are real, and the model's moves are scripted. The one test that uses the real model is opt-in and wasn't run for this post. The few claims that come only from the documentation are marked "docs".

## Contents

- [The script, and its "success"](#the-script-and-its-success)
- [Choice 1: did it work?](#choice-1-did-it-work)
- [Choice 2: which tools exist?](#choice-2-which-tools-exist)
- [Choice 3: who says yes?](#choice-3-who-says-yes)
- [Choice 4: what does it load?](#choice-4-what-does-it-load)
- [Choice 5: whose words are these?](#choice-5-whose-words-are-these)
- [Choice 6: does the guard run?](#choice-6-does-the-guard-run)
- [Choice 7: what stops it, and which model is it?](#choice-7-what-stops-it-and-which-model-is-it)
- [The repaired script](#the-repaired-script)
- [What a type checker finds, and what it can't](#what-a-type-checker-finds-and-what-it-cant)
- [Smaller traps](#smaller-traps)
- [The checklist](#the-checklist)
- [Your turn](#your-turn)
- [How the lab works, and what it can't show](#how-the-lab-works-and-what-it-cant-show)
- [Dos and don'ts](#dos-and-donts)
- [Versions](#versions)
- [The pyproject.toml this post was written against](#the-pyprojecttoml-this-post-was-written-against)

## The script, and its "success"

This section introduces the script under review, runs it, and compares what it says with what it did.

A colleague wants to run the audit from post 1 every night and sends you this. Read it before you go on, and decide whether you'd approve it.

```python
async def nightly_audit(repo: str, ticket: str) -> dict | None:
    options = ClaudeAgentOptions(
        cwd=repo,
        allowed_tools=["Read", "Glob"],
        disallowed_tools="Bash",
        hooks={"PreToolUse": [{"matcher": "Read", "hooks": [block_secrets]}]},
        output_format=REPORT_SCHEMA,
        max_turns=0,
    )
    async for message in query(
        prompt=f"Audit this repo, then write report.md. Ticket: {ticket}",
        options=options,
    ):
        if isinstance(message, ResultMessage):
            print(f"Done: {message.subtype}")
            return message.structured_output
    return None
```

It seems careful. It lists the tools it needs, bans the shell, has a hook that keeps the agent out of `.env` files, and asks for structured data. `block_secrets` is correct too. It's a small function that refuses any call whose `file_path` is a `.env` file.

Now run it:

```bash
git clone https://github.com/seanreed1111/claude-agent-sdk-walkthrough
cd claude-agent-sdk-walkthrough/posts/03-read-a-run
uv sync
uv run read-a-run script
```

```text
What the script said
  Done: success
  returned None

What happened
  report.md written       NO
  Bash available          YES
  loaded without asking   the repo's CLAUDE.md, your own CLAUDE.md, saved notes, the repo's hook
  .env reached the model  YES, through: prompt, Read, Bash
  model used              claude-opus-5-5
```

It reported success, wrote no report and returned nothing. The shell it bans was available, the hook never ran, and the contents of `.env` reached the model three times by three routes. No line raised an error.

This runs in a **lab**: a temporary project with a fake secret in its `.env`, a stand-in for your home folder, and a scripted model that makes the same moves every time. The ticket says "My settings are in @.env if you need them", so the scripted model is a little too helpful and goes looking. The script itself is in [`flawed.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/551b376079ebf8f7484baf13680cf3ccde9605eb/posts/03-read-a-run/src/read_a_run/flawed.py), clearly marked as wrong on purpose. It imports the lab's `query()`, which refuses to run anywhere else, so you can't point it at real files or a real key by accident.

Here is the run as it stands. Each section below changes one thing in this picture:

```mermaid
flowchart LR
  accTitle: The script as found
  accDescr: The prompt goes to the Claude Code CLI, which talks to the model. The model can call 24 tools. The CLI also loads settings from the machine. The first result message makes the script print Done success.
  P["prompt + ticket"] --> C["Claude Code CLI"]
  L[("settings on this machine")] --> C
  C <--> M["Claude model"]
  M -- "tool call" --> T["24 tools"]
  C -- "first result" --> S["prints Done: success"]
```

## Choice 1: did it work?

This section makes the script tell the truth about itself. It comes first because every later fix needs a result you can believe.

**Where the choice is made:** wherever the code touches `ResultMessage`. Here that's `print(f"Done: {message.subtype}")`. You'll see this line often, because the quickstart in the SDK's documentation ends the same way.

**What it's really asking:** did the loop end, or did the job get done? `subtype` only answers the first. Here is what it says when things go wrong:

| What went wrong | `subtype` | `is_error` | Where it shows |
|---|---|---|---|
| The API key was rejected | `success` | `True` | `is_error`, and the text in `result` |
| Claude declined to answer | `success` | `True` | `is_error`, and `stop_reason` is `refusal` |
| A tool call was refused | `success` | `False` | `permission_denials` |
| The agent called a tool it doesn't have | `success` | `False` | nowhere in the result |
| The schema had the wrong wrapper, or the model never handed in data | `success` | `False` | `structured_output` is `None` |

A refused call is the sneaky one. The model gets the refusal as a tool result, may well finish with "All done, I saved the file", and the run ends normally.

> **From post 1:** when a run fails, `query()` yields an error `ResultMessage` and then raises `ResultError` ([part 1](/blog/claude-agent-sdk-walkthrough/#part-1-a-first-agent-with-query-and-claudesdkclient)). You'd expect that to save this script. It doesn't, because of one word.

That word is `return`. The script returns from inside the loop, at the first result, so it's gone before the exception is raised. With a rejected API key it prints `Done: success` and returns `None`. **Read the stream to the end, then look at the result:**

```python
async def last_result(messages: AsyncIterator[Message]) -> ResultMessage:
    result: ResultMessage | None = None
    try:
        async for message in messages:
            if isinstance(message, ResultMessage):
                result = message
    except ResultError:
        if result is None:
            raise
    if result is None:
        raise RuntimeError("the run ended without a result")
    return result
```

Dropping `ResultError` is safe here only because the error result arrived first and gets checked next. Every other exception passes through.

Then ask the questions that `subtype` doesn't answer ([`outcome.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/551b376079ebf8f7484baf13680cf3ccde9605eb/posts/03-read-a-run/src/read_a_run/outcome.py)):

```python
def read_outcome(result: ResultMessage, *, wrote_report: bool) -> Outcome:
    refused = tuple(sorted({denial["tool_name"] for denial in result.permission_denials or []}))
    problem = None
    if result.is_error:
        detail = result.result or "; ".join(result.errors or [])
        problem = f"the run failed ({result.subtype}): {detail}"
    elif result.structured_output is None:
        problem = "no data came back"
    elif not wrote_report:
        problem = "report.md was not written"
    return Outcome(problem, refused)
```

`wrote_report` comes from the disk, not from the agent. The program compares the file's modification time before and after the run. Checking only that `report.md` exists would accept last night's.

**How to pick:**

| Your job | Check |
|---|---|
| Any program | `is_error`, never `subtype` alone |
| The agent must change or run something | The change itself, then `permission_denials` for the reason |
| You need data back | `structured_output is not None`, then validate it |
| You use `ClaudeSDKClient` | `is_error` yourself: it yields the same error result and doesn't raise |

With this in place the script says `NOT done: no data came back (refused: Write)`. That's two problems. The missing data is the quicker one: `output_format=REPORT_SCHEMA` passes a bare schema, which is ignored without a word. It needs its wrapper.

> **From post 1:** `output_format={"type": "json_schema", "schema": ...}` is what makes the agent hand in data ([part 5](/blog/claude-agent-sdk-walkthrough/#part-5-validated-tool-inputs-and-a-structured-report)). To see whether it took effect, look for `StructuredOutput` in the tools of the init message. With a bare schema it isn't there.

```mermaid
flowchart LR
  accTitle: After choice 1, an outcome you can believe
  accDescr: The script now reads every message to the end and checks for errors, data and the written file before it says done.
  P["prompt + ticket"] --> C["Claude Code CLI"]
  L[("settings on this machine")] --> C
  C <--> M["Claude model"]
  M -- "tool call" --> T["24 tools"]
  C -- "all messages" --> O{"error? data? file?"}
  O -- "all good" --> D["done"]
  O -- "anything missing" --> N["NOT done, and why"]
```

Now the script says `NOT done: report.md was not written (refused: Write)`. It's still broken, but it's honest.

## Choice 2: which tools exist?

This section takes the agent from 24 tools down to the three it needs.

**Where the choice is made:** `tools`, `allowed_tools` and `disallowed_tools`.

**What it's really asking:** is this list a fence or a fast lane? `allowed_tools=["Read", "Glob"]` reads like a limit. It isn't one.

> **From post 1:** `tools` decides which built-in tools exist. `allowed_tools` decides which run without asking ([part 1](/blog/claude-agent-sdk-walkthrough/#part-1-a-first-agent-with-query-and-claudesdkclient)). `disallowed_tools` completes the set: it takes away.

The script never sets `tools`, so the agent has everything. And the line that should ban the shell doesn't, because of its type. These are the tools an agent ends up with:

| In the options | Tools | Bash? |
|---|---|---|
| nothing | 22 | yes |
| `allowed_tools=["Read"]` | 22 | yes |
| `allowed_tools=["Read", "Glob"]`, as in the script | 24 | yes |
| `tools=["Read"]` | 1 | no |
| `tools="Read"` | 22 | yes |
| `tools=("Read",)` | 22 | yes |
| `tools=["Raed"]` | 0 | no |
| `disallowed_tools=["Bash"]` | 22 | no |
| `disallowed_tools="Bash"` | 22 | yes |

None of these raised an error. The SDK joins the entries of `disallowed_tools` with commas, and joining the string `"Bash"` gives `B,a,s,h`: four rules for tools that don't exist. For `tools`, anything that isn't a list means "use the defaults". A misspelled name is dropped without a warning.

The 24 is worth a second look. By default the CLI leaves out its search tools, `Glob` and `Grep`, when the agent has Bash. Naming one of them in `allowed_tools` brings both back. So the list that reads like a limit gave the agent more tools. (That's also why the count stays at 22 without Bash: the two search tools come in, and Bash and one other tool go.)

**How to pick:**

| What you're building | Pick |
|---|---|
| An agent with one job | `tools=[...]` with exactly what it needs. It's the only one of the three that starts from nothing |
| A general coding assistant, minus a few things | Leave `tools` out and list what to remove in `disallowed_tools` |
| Fewer approval stops | Add to `allowed_tools`, after one of the two above |

`tools` covers built-in tools only. Tools from your own MCP servers stay.

The nightly audit has one job, so:

```python
tools=["Read", "Glob", "Write"],
disallowed_tools=[],
```

**How to check it in code you're reviewing:** print `message.data["tools"]` from the `SystemMessage` whose subtype is `init`. If the list is longer than you expected, there's no fence. One extra name is normal: `StructuredOutput`, when you ask for data.

```mermaid
flowchart LR
  accTitle: After choice 2, only three tools
  accDescr: The model can now call only Read, Glob and Write. Bash and the other default tools no longer exist for this agent.
  P["prompt + ticket"] --> C["Claude Code CLI"]
  L[("settings on this machine")] --> C
  C <--> M["Claude model"]
  M -- "tool call" --> T["Read, Glob, Write"]
  C -- "all messages" --> O{"error? data? file?"}
  O -- "all good" --> D["done"]
  O -- "anything missing" --> N["NOT done, and why"]
```

One of the three leaks is gone, since there's no shell left to run `cat .env`. The report still isn't written.

## Choice 3: who says yes?

This section gets the report written, by deciding who approves a call when nobody is there.

**Where the choice is made:** `permission_mode`, `can_use_tool` and `allowed_tools`. In our script the first two are missing, and that's a choice as well.

**What it's really asking:** this runs at night, so who says yes? With no mode, no rule and no callback in the code, the answer is "nobody", unless a settings file says otherwise. That's choice 4. The write is refused, and the run ends normally.

> **From post 1:** each call goes through hooks, deny rules, ask rules, the permission mode, allow rules and then `can_use_tool`, in that order ([part 2](/blog/claude-agent-sdk-walkthrough/#part-2-built-in-tools-behind-a-permission-gate)). When you review a script, walk one call through that list and see where it stops.

**How to pick:**

| Your goal | Pick | What happens to a `Write` |
|---|---|---|
| An unattended job with known actions | `"dontAsk"` plus `allowed_tools` | Runs if listed, refused if not. Nothing waits |
| A person, or your own code, approves as it goes | `"default"` plus `can_use_tool` | Your function decides |
| Edits in a folder you can throw away | `"acceptEdits"` | Runs. So does a command such as `rm` in that folder |
| A plan before any change | `"plan"` | Goes to your callback. Without one, it's refused |
| Full freedom in a throwaway container | `"bypassPermissions"` | Runs, listed or not |

There's a sixth mode, `"auto"`, in which a model approves calls. I left it out because it can't be tested without paid runs.

> **From post 2:** the fixing agent used `default` with a callback, because each edit needed a decision ([step 1](/blog/claude-agent-sdk-fix-dependencies-with-hooks-and-rollback/#step-1-let-it-edit-one-checked-edit-at-a-time)). The audit writes one known file, so a rule is enough.

```python
permission_mode="dontAsk",
allowed_tools=["Edit(/report.md)"],
```

Two things about that short list are easy to get wrong.

**A path rule for `Write` is spelled `Edit(...)`.** `Write(/report.md)` looks right, is accepted and matches nothing, so the write is refused. The bare name `"Write"` works, but it approves writing any file, even outside the project. The leading slash means "from the working directory", not from the root of the disk.

**`Read` and `Glob` are gone on purpose.** Reads inside `cwd` never needed approval. A bare `"Read"` adds something else: it approves reading any file on the machine. In the lab, a read of a file outside the project was refused without that entry and went through with it. The colleague's `allowed_tools=["Read", "Glob"]` made the agent less restricted, not more.

Three more surprises to know when you review:

- Read-only shell commands run without approval in `default` and in `dontAsk`. `cat .env` counts as one. If the agent has Bash, "nothing is approved" doesn't mean "nothing is read".
- `allowed_tools=["Read"]` doesn't narrow `bypassPermissions`. A `Write` still ran.
- `bypassPermissions` refuses to start as root, which is how many containers run. Use a normal user there. Setting `IS_SANDBOX=1` lifts the check, so only do that where the container really is one.

```mermaid
flowchart LR
  accTitle: After choice 3, a rule says yes
  accDescr: Each tool call is checked before it runs. Reads in the project and a write to report.md pass. Everything else is refused, and the refusal is recorded.
  P["prompt + ticket"] --> C["Claude Code CLI"]
  L[("settings on this machine")] --> C
  C <--> M["Claude model"]
  M -- "tool call" --> Y{"read in cwd, or report.md?"}
  Y -- "yes" --> T["Read, Glob, Write"]
  Y -- "no: refused and recorded" --> M
  C -- "all messages" --> O{"error? data? file?"}
  O -- "all good" --> D["done"]
  O -- "anything missing" --> N["NOT done, and why"]
```

The script now says `done`, and this time it's true: the data came back and `report.md` is on disk. Many reviews would end here. But `.env` still reaches the model by two routes, and the script still behaves differently on every machine.

## Choice 4: what does it load?

This section makes the agent run the same way on your laptop, on a colleague's and in CI.

**Where the choice is made:** `setting_sources`, `strict_mcp_config`, `system_prompt`, `env` and `cwd`. When `setting_sources` is missing, the choice is still made, and it's "everything".

**What it's really asking:** should this behave like Claude Code on my machine, or like a program?

| `setting_sources` | The repo's `CLAUDE.md` | The repo's hooks | Your own `CLAUDE.md` | Saved notes |
|---|---|---|---|---|
| left out | loaded | **ran** | loaded | loaded |
| `["project"]` | loaded | **ran** | no | loaded |
| `[]` | no | no | no | loaded |
| `[]` plus the `env` line below | no | no | no | no |

Look at the second column. A repository can bring its own `.claude/settings.json`, and a hook in that file is a shell command. With `setting_sources` left out, pointing this script at a folder runs that folder's command as soon as the agent starts. The lab's repository has such a hook, and it ran. If you audit code you don't control, that's somebody else's code running as you.

Settings can also answer choice 3 behind your back. I put `"defaultMode": "acceptEdits"` in the repository's `.claude/settings.json` and ran an agent whose code says nothing about permissions. Its `Write` went through, both with `setting_sources` left out and with `["project"]`. With `[]` it was refused.

> **From post 1:** `setting_sources=[]` and `strict_mcp_config=True` keep your own configuration out, and auto memory, the notes Claude Code saves about a folder, needs its own switch ([part 1](/blog/claude-agent-sdk-walkthrough/#part-1-a-first-agent-with-query-and-claudesdkclient)). The table shows what each part of that does.

**How to pick:**

| Your goal | Pick |
|---|---|
| The same result everywhere, or a folder you don't control | The block below |
| A tool for your team's own repository | `setting_sources=["project"]`, so the shared `CLAUDE.md` applies, and set `permission_mode` in the code |
| A personal helper that should know your habits | Leave it out, and say in a comment that you meant to |

```python
setting_sources=[],
strict_mcp_config=True,
env={"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"},
```

`strict_mcp_config=True` also keeps out connectors that belong to your account (docs). Settings that an organization manages centrally load whatever you write here (docs).

Two neighbours raise the same question:

- **`system_prompt`:** leaving it out doesn't give you Claude Code's instructions. It gives you one line that says Claude is an agent built on the SDK. That's fine for our audit. For a coding assistant, use the `claude_code` preset.
- **`env`:** in Python this adds to the environment you already have. An API key exported in your shell is used even if the options never mention one. The first version of this post's lab ran into exactly that kind of leak: two results in the table above changed, because the machine it ran on had Claude Code variables exported. The lab now starts the CLI with almost nothing from your shell except `PATH`.

```mermaid
flowchart LR
  accTitle: After choice 4, nothing loaded from the machine
  accDescr: The settings on the machine and in the repository no longer reach the CLI. The rest of the run is as before.
  P["prompt + ticket"] --> C["Claude Code CLI"]
  L[("settings on this machine")] -. "not loaded" .-> C
  C <--> M["Claude model"]
  M -- "tool call" --> Y{"read in cwd, or report.md?"}
  Y -- "yes" --> T["Read, Glob, Write"]
  Y -- "no: refused and recorded" --> M
  C -- "all messages" --> O{"error? data? file?"}
  O -- "all good" --> D["done"]
  O -- "anything missing" --> N["NOT done, and why"]
```

## Choice 5: whose words are these?

This section closes the leak that nothing in the script could have caught, not even a working hook.

**Where the choice is made:** in every f-string inside `prompt=`. Ours is `f"Audit this repo, then write report.md. Ticket: {ticket}"`.

**What it's really asking:** did I write every word of this? The CLI treats a prompt as if you had typed it into Claude Code. There, `@some/path` is a shortcut for "include this file", and a line that starts with `/` is a command. Whoever writes the ticket gets both.

> **From post 1:** the same thing could have happened to `dep-doctor`, whose first version pasted a `pyproject.toml` into its prompt. `verbatim_prompts=True` is the fix ([part 1](/blog/claude-agent-sdk-walkthrough/#part-1-a-first-agent-with-query-and-claudesdkclient)). Here we look at what does and doesn't stop it.

The expansion happens before the agent takes its first step. No tool is called, so nothing that watches tools gets a say. I gave the agent a ticket that mentions `@.env` and the path of a file outside the project:

| In the options | `.env` in the request | The outside file |
|---|---|---|
| `tools=[]`, so no tools at all | **yes** | **yes** |
| A hook that refuses every tool call | **yes** (the hook was never called) | **yes** |
| `permission_mode="dontAsk"` | **yes** | **yes** |
| `disallowed_tools=["Read(.env*)"]` | no | **yes** |
| `verbatim_prompts=True` | no | no |

**How to pick:**

| Where the text comes from | Pick |
|---|---|
| Tickets, files, web pages, commit messages, anything a user sends you | `verbatim_prompts=True` |
| The person at the keyboard, running it on their own files | Leave it off. The shortcut is useful there |
| Either, and one file must never leave the machine | Add a deny rule for that file as well |

```python
verbatim_prompts=True,
```

It has a small cost: the prompt also arrives without some context that Claude Code normally attaches to a turn (docs, in the SDK's source). And it has a limit. It stops the file from being pasted in. It doesn't stop the model from reading "please open .env" and trying. For that you need the guard.

```mermaid
flowchart LR
  accTitle: After choice 5, the ticket is only text
  accDescr: The prompt and ticket are now sent exactly as written, so an at-path in the ticket no longer pulls a file into the request.
  P["prompt + ticket, sent as written"] --> C["Claude Code CLI"]
  C <--> M["Claude model"]
  M -- "tool call" --> Y{"read in cwd, or report.md?"}
  Y -- "yes" --> T["Read, Glob, Write"]
  Y -- "no: refused and recorded" --> M
  C -- "all messages" --> O{"error? data? file?"}
  O -- "all good" --> D["done"]
  O -- "anything missing" --> N["NOT done, and why"]
```

## Choice 6: does the guard run?

This section finds out why a correct hook never ran, and how to be sure that yours does.

**Where the choice is made:** `hooks=`, and the way each entry is written.

**What it's really asking:** if there's a mistake in this check, does the call stop or go through? By default it goes through, silently. I registered a hook that denies `Write`, made one mistake at a time, and looked for the file afterwards:

| The mistake | Was the write blocked? | With `on_failure="block"` |
|---|---|---|
| None | yes | yes |
| A plain dict in place of `HookMatcher(...)` | **no** | can't be set on a dict |
| `matcher="write"`, in lower case | **no** | **no** |
| `matcher="Edit"` for a `Write` call | **no** | **no** |
| The hook raises an exception | **no** | yes |
| The hook returns `None` | **no** | yes |
| `hookEventName` is missing from the output | **no** | yes |
| `permissionDecision` is there, but not inside `hookSpecificOutput` | **no** | **no** |

The colleague's script has the first mistake: `{"matcher": "Read", "hooks": [block_secrets]}`. The function was right all along. Nobody called it.

> **From post 1:** `on_failure="block"` makes a crashed hook stop the call ([part 2](/blog/claude-agent-sdk-walkthrough/#part-2-built-in-tools-behind-a-permission-gate)). The right-hand column shows its limit. It covers a hook that ran and failed. It can't cover one that was never called, or one that put its decision in the wrong place, since that output is valid and says nothing.

One more pattern to watch for: `matcher="mcp__deps"` doesn't match the tools of an MCP server called `deps`. `matcher="mcp__deps__.*"` does.

**How to pick:**

| The hook's job | Pick |
|---|---|
| A safety rule | `HookMatcher(..., on_failure="block")`, and a test that makes the forbidden call |
| Logging | The default, so that a logging bug can't stop the agent |
| Asking a person | Not a hook but `can_use_tool`. It fails safe: a callback that crashed, or returned `True`, refused the call |

```python
hooks={"PreToolUse": [HookMatcher(matcher="Read", hooks=[block_secrets], on_failure="block")]},
disallowed_tools=["Read(.env*)"],
```

The deny rule is a second lock. It's plain configuration, so it has no code that could crash, and it also covers the `@` route from choice 5. It even catches something the hook misses: a symlink such as `notes.txt` that points to `.env`, because the hook only looks at the name. It isn't a wall, though. Neither lock covers a secret under another name, such as `prod.env`, so list yours. And with Bash in the tool list, the rule stopped `cat .env`, but `grep -r` and a line of Python still printed the file. That's one more reason to leave Bash out.

**Every guard needs two tests:** a call it must refuse, and one it must let through. This is the first, against the real CLI ([`test_6_does_the_guard_run.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/551b376079ebf8f7484baf13680cf3ccde9605eb/posts/03-read-a-run/tests/test_6_does_the_guard_run.py)):

```python
async def test_the_guard_refuses_dot_env() -> None:
    ran = await run(
        read_secret, hooks=before_tool(block_secrets, matcher="Read", on_failure="block")
    )
    assert (ran.denied, ran.leaks) == (["Read"], [])
```

A unit test of `block_secrets` alone would have passed on the colleague's script too. Only a test that goes through the CLI shows that the guard is connected.

```mermaid
flowchart LR
  accTitle: After choice 6, a guard that runs
  accDescr: Each tool call now meets the hook and the deny rule first. A call for a dot env file is refused before the permission rule is asked.
  P["prompt + ticket, sent as written"] --> C["Claude Code CLI"]
  C <--> M["Claude model"]
  M -- "tool call" --> H{"hook and deny rule: is it .env?"}
  H -- "yes: refused and recorded" --> M
  H -- "no" --> Y{"read in cwd, or report.md?"}
  Y -- "yes" --> T["Read, Glob, Write"]
  Y -- "no: refused and recorded" --> M
  C -- "all messages" --> O{"error? data? file?"}
  O -- "all good" --> D["done"]
  O -- "anything missing" --> N["NOT done, and why"]
```

The script's last line changes to `done (refused: Read)`. That isn't a failure. The job is done, and along the way the agent tried to open something it may not. In a nightly job, that's worth a look in the morning.

## Choice 7: what stops it, and which model is it?

This section puts an end to a run that goes wrong, and makes next month's run use the same model as today's.

**Where the choice is made:** `max_turns`, `max_budget_usd` and `model`.

**What it's really asking:** if the agent goes round in circles, what stops it? The script says `max_turns=0`, which looks strict. The SDK treats 0 as "not set". To see what that means, the lab has a model that never finishes until it gives up after 40 turns:

```bash
uv run read-a-run stuck
```

```text
max_turns=0   40 requests to the model, ended with success
max_turns=20  20 requests to the model, ended with error_max_turns
```

`max_budget_usd` behaves differently. A 0 there makes the CLI refuse to start. And it isn't a hard ceiling, because it's checked after each response. In the lab, a limit of $0.0001 ended the run at $0.006, the made-up price of one scripted response.

> **From post 1:** set `max_turns` and `max_budget_usd` on every agent ([part 1](/blog/claude-agent-sdk-walkthrough/#part-1-a-first-agent-with-query-and-claudesdkclient)). In your own settings, reject 0 for both. The repaired script does that with pydantic's `ge=1` and `gt=0`.

The other half of the choice is the model. The script doesn't name one, so the SDK picks. I ran the same tests on a later SDK release, 0.2.205, and exactly one result changed: the default and the aliases `"opus"` and `"sonnet"` had all moved to newer models. An upgrade of a library had changed the model, with no change in the code.

**How to pick:**

| Your goal | Pick |
|---|---|
| Anything you'll run again | The full model name, such as `claude-sonnet-5-5`, changed on purpose |
| Trying something out | An alias, or the default |
| A limit on circles | `max_turns`, a bit above what a good run needs |
| A limit on cost | `max_budget_usd`, with room for one more response |

```python
model=settings.model,  # "claude-sonnet-5-5"
max_turns=settings.max_turns,  # 20
max_budget_usd=settings.max_budget_usd,  # 0.50
```

```mermaid
flowchart LR
  accTitle: After choice 7, a run that ends
  accDescr: A turn limit and a budget now end a run that goes in circles, and the outcome check reports it as not done.
  P["prompt + ticket, sent as written"] --> C["Claude Code CLI"]
  C <--> M["a model named in full"]
  M -- "tool call" --> H{"hook and deny rule: is it .env?"}
  H -- "yes: refused and recorded" --> M
  H -- "no" --> Y{"read in cwd, or report.md?"}
  Y -- "yes" --> T["Read, Glob, Write"]
  Y -- "no: refused and recorded" --> M
  C -- "all messages" --> O{"error? data? file?"}
  C -. "20 turns, or over budget" .-> O
  O -- "all good" --> D["done"]
  O -- "anything missing" --> N["NOT done, and why"]
```

## The repaired script

This section puts the seven choices together and compares the result with where we started.

The whole difference is in the options ([`repaired.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/551b376079ebf8f7484baf13680cf3ccde9605eb/posts/03-read-a-run/src/read_a_run/repaired.py), with fewer comments):

```python
return ClaudeAgentOptions(
    cwd=repo,
    # What exists.
    tools=["Read", "Glob", "Write"],
    # Who says yes.
    permission_mode="dontAsk",
    allowed_tools=["Edit(/report.md)"],
    # What it loads.
    setting_sources=[],
    strict_mcp_config=True,
    env=env,  # auto memory off, and the API key if Settings has one
    # Whose words.
    verbatim_prompts=True,
    # The guard, and a rule as backup.
    hooks={
        "PreToolUse": [HookMatcher(matcher="Read", hooks=[block_secrets], on_failure="block")]
    },
    disallowed_tools=["Read(.env*)"],
    # What stops it, and which model it is.
    model=settings.model,
    max_turns=settings.max_turns,
    max_budget_usd=settings.max_budget_usd,
    # What comes back.
    output_format={"type": "json_schema", "schema": REPORT_SCHEMA},
)
```

The function around it reads to the end and checks before it answers:

```python
report_file = repo / "report.md"
before = file_stamp(report_file)
result = await last_result(query(prompt=..., options=build_options(repo, settings)))
outcome = read_outcome(result, wrote_report=file_stamp(report_file) != before)
print(f"Audit: {outcome}")
if outcome.problem is not None:
    raise AuditFailed(outcome.problem)
return AuditReport.model_validate(result.structured_output)
```

`uv run read-a-run steps` runs the same scripted model against the script as found, and then again after each fix. Condensed, it prints this:

| After choice | What the script says | Bash | Loaded from the machine | How `.env` leaked |
|---|---|---|---|---|
| As found | `NOT done: no data came back (refused: Write)` | yes | 4 things | prompt, Read, Bash |
| 1. Did it work? | `NOT done: report.md was not written (refused: Write)` | yes | 4 things | prompt, Read, Bash |
| 2. Which tools exist? | `NOT done: report.md was not written (refused: Write)` | no | 4 things | prompt, Read |
| 3. Who says yes? | `done` | no | 4 things | prompt, Read |
| 4. What does it load? | `done` | no | nothing | prompt, Read |
| 5. Whose words are these? | `done` | no | nothing | Read |
| 6. Does the guard run? | `done (refused: Read)` | no | nothing | not at all |
| 7. What stops it? | `done (refused: Read)` | no | nothing | not at all |

The first row uses the honest outcome check on the original options. The original script said `Done: success`. Now look at rows 3 to 5. The job is done, the report is there, and a secret still leaks. "It works" was never the whole question.

## What a type checker finds, and what it can't

This section shows how much of this review a tool can do for you.

Run mypy with its default settings on the original script, and it finds two of the mistakes ([`test_type_checker.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/551b376079ebf8f7484baf13680cf3ccde9605eb/posts/03-read-a-run/tests/test_type_checker.py) checks that these are the only two):

```text
flawed.py:20: error: Argument "disallowed_tools" to "ClaudeAgentOptions" has incompatible type "str"; expected "list[str]"  [arg-type]
flawed.py:21: error: List item 0 has incompatible type "dict[str, Sequence[object]]"; expected "HookMatcher"  [list-item]
```

That's a strong reason to type-check agent code in CI. Two of the quietest failures in this post become error messages.

The rest is valid Python with valid types. `max_turns=0` is an integer. A bare schema is a dict. A missing `tools`, a missing `setting_sources` and a ticket pasted into a prompt aren't type errors at all. For those you need the questions, and tests that run the agent.

## Smaller traps

This section lists a few more lines that don't do what they seem to.

| What you see | What happens | Write this |
|---|---|---|
| A tool returns `"isError": True` | Claude is told the call succeeded | `"is_error": True` in Python |
| A tool returns `{"result": 1}` | Claude is told the tool finished with no output | `{"content": [{"type": "text", "text": "1"}]}` |
| `except ProcessError as e: log(e.stderr)` | You log a fixed sentence, not the error | Pass a `stderr=` callback in the options |

You may also have read these two in older answers. Both work as documented in 0.2.200:

- "`setting_sources=[]` is ignored." It keeps settings files out, as the table in choice 4 shows.
- "`can_use_tool` never fires unless you add a hook." It fires with a plain string prompt and no hooks.

## The checklist

This section condenses the post into eight steps for the next script you review. You can answer each one from the code in front of you.

1. **Find the options object.** If there's no `ClaudeAgentOptions`, every answer below is the default.
2. **What can it touch?** Look for `tools=`. If it's missing, the agent has the full default set, whatever `allowed_tools` says. Check that every list is a list.
3. **Who says yes?** Find `permission_mode` and `can_use_tool`. If neither is there and no settings file is loaded, any call that needs approval and isn't in `allowed_tools` is refused. A settings file can approve calls too, even one that comes with the repository.
4. **What does it load?** Look for `setting_sources=`. If it's missing, the agent uses this machine's settings and that folder's. Then look at `cwd`: who controls that folder?
5. **Whose words are in the prompt?** Find every f-string and `+`. If any part comes from outside, look for `verbatim_prompts=True`.
6. **Would the guard run?** For each hook, look for `HookMatcher(...)`, the exact tool name, `on_failure="block"`, and a test that goes through the CLI.
7. **What stops it?** Look for a full model name, and for `max_turns` and `max_budget_usd` above 0.
8. **How does it decide it worked?** Find `ResultMessage`. Is `is_error` read? `permission_denials`? Does the loop run to the end?

This covers a single run. Code that keeps a conversation going, resumes one or shares a client between users raises questions of its own, and they aren't covered here. A team of agents does too, and [post 4](/blog/claude-agent-sdk-supervisor-subagents-and-pydantic-contracts/) takes those on.

## Your turn

This section gives you a second script to practise on. Go through the checklist before you open the answers. Not everything in it is wrong.

```python
async def release_notes(repo: str, commits: str) -> str:
    options = ClaudeAgentOptions(
        cwd=repo,
        tools=("Read",),
        permission_mode="acceptEdits",
        setting_sources=["project"],
        model="sonnet",
        max_turns=10,
    )
    notes = ""
    async for message in query(
        prompt=f"Write release notes for these commits:\n{commits}",
        options=options,
    ):
        if isinstance(message, ResultMessage):
            notes = message.result
    return notes
```

<details>
<summary>Answers</summary>

- **`tools=("Read",)`** is a tuple, so the agent has all 22 default tools, Bash included. Write `["Read"]`. mypy reports this one.
- **`permission_mode="acceptEdits"`** isn't needed by an agent that only reads. Together with the tuple it's the worst line here: the agent can change files in the repository without asking. Use `"dontAsk"`.
- **`commits`** is text that other people wrote. A commit message that mentions `@.env` puts that file in the request. Set `verbatim_prompts=True`.
- **`model="sonnet"`** can become a different model with the next SDK upgrade. Use the full name.
- **There's no `max_budget_usd`.** `max_turns=10` limits the turns, not what they cost.
- **`setting_sources=["project"]`** is fine if this is your own team's repository, where you want the shared `CLAUDE.md`. For a repository you don't control it isn't, because that repository's hooks run too.
- **The loop** is fine in the way that matters: it reads to the end, so a failed run raises `ResultError` and an error text can't come back as release notes. That holds for `query()`. `ClaudeSDKClient` wouldn't raise, and the error text would be returned.
- **`notes = message.result`** is a small one that mypy reports as well: `result` can be `None`.

[`test_exercise.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/551b376079ebf8f7484baf13680cf3ccde9605eb/posts/03-read-a-run/tests/test_exercise.py) runs this script and checks the answers about the tools, the prompt, the settings and the loop.

</details>

## How the lab works, and what it can't show

This section explains how a flawed script can run for real without doing harm, so that you can use the same idea on your own agents.

> **From post 2:** point the bundled CLI at a scripted Messages API on localhost, and the agent loop, hooks and permissions are the real ones ([testing](/blog/claude-agent-sdk-fix-dependencies-with-hooks-and-rollback/#testing-hooks-and-rewinds-without-an-api-key)). The lab adds a sealed environment and a second opinion.

- **Sealed.** Each run gets a temporary project and a temporary home folder. The CLI starts with `env -i`, so apart from `PATH` nothing you exported in your shell gets in. The lab refuses any other `cwd`.
- **A second opinion.** The lab keeps every request the CLI sends. It looks for the fake secret in those requests and for the report on disk, and it doesn't ask the script how things went.
- **The same moves every time.** The scripted model follows one plan and skips any tool it wasn't offered. When the outcome changes, the options changed it.

The lab, and with it this post, can't show how often a real model would do any of this. The script decides that the model opens `.env`. The tests show what the SDK and the CLI do next. That's the right question for a review, since a guard has to hold whether the model tries once a year or every night.

One test runs the repaired audit with the real model on the lab's throwaway project. It makes one run, which ends once it has spent more than 0.50 US dollars, so it can cost that plus one response:

```bash
export ANTHROPIC_API_KEY=...
READ_A_RUN_TESTS_USE_LIVE_API=true uv run pytest -m live
```

The results are for the versions pinned here. After an upgrade, run `uv run pytest` again. That's how the model change in choice 7 turned up.

## Dos and don'ts

✅ **Do** read the stream to the end, then check `is_error`, `permission_denials` and the result itself.

✅ **Do** set `tools=[...]`, as a list, for an agent with one job.

✅ **Do** use `dontAsk` with a short allow list for a job that runs unattended.

✅ **Do** spell a path rule for writing as `Edit(/report.md)`, whichever tool does the writing.

✅ **Do** turn off settings files and auto memory for a program that should behave the same everywhere.

✅ **Do** set `verbatim_prompts=True` when any part of a prompt came from somewhere else.

✅ **Do** test each guard through the CLI, with a call it must refuse and one it must allow.

✅ **Do** type-check agent code. mypy turns two of these silent mistakes into errors.

✅ **Do** name the model in full, and set `max_turns` and `max_budget_usd`.

❌ **Don't** treat `subtype == "success"` as "it worked".

❌ **Don't** return from inside a `query()` loop. You'll miss the exception that comes after an error result.

❌ **Don't** read `allowed_tools` as a limit. A bare `"Read"` there opens every file on the machine.

❌ **Don't** point an agent with default settings at a folder you don't control. That folder's hooks run on your machine, and its settings can approve edits.

❌ **Don't** write a hook entry as a plain dict. It's accepted and never called.

❌ **Don't** count on a tool list, a permission mode or a tool hook to catch an `@path` in a prompt. It's expanded before any tool is called. A deny rule catches only the files it names.

❌ **Don't** write `max_turns=0` to mean "none". It means "no limit".

## Versions

| Tool or package | Version | Where it comes from |
|---|---|---|
| claude-agent-sdk | 0.2.200 | `pyproject.toml` pin |
| Claude Code CLI | 2.1.353 | Bundled inside claude-agent-sdk 0.2.200 |
| pydantic | 2.14.4 | `pyproject.toml` pin; the report's schema |
| pydantic-settings | 2.16.4 | `pyproject.toml` pin; all configuration |
| anyio | 4.16.0 | `pyproject.toml` pin |
| pytest | 9.2.0 | dev pin |
| mypy | 2.5.0 | dev pin, strict mode; also reviews the flawed script |
| ruff | 0.17.8 | dev pin |
| uv | 0.14.0 | `required-version` in `pyproject.toml` |
| Python | 3.12, 3.13, 3.14 | CI matrix; `requires-python = ">=3.12"` |
| Compared with | claude-agent-sdk 0.2.205, CLI 2.1.358 | One separate run of the per-choice tests, for choice 7 |
| Repository | commit `551b376` | What the code, tables and links here describe |

The exact dependency tree is in [`uv.lock`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/551b376079ebf8f7484baf13680cf3ccde9605eb/posts/03-read-a-run/uv.lock), and `uv sync --frozen` installs exactly that.

## The pyproject.toml this post was written against

This is [`posts/03-read-a-run/pyproject.toml`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/551b376079ebf8f7484baf13680cf3ccde9605eb/posts/03-read-a-run/pyproject.toml) exactly as it is at commit [`551b376`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/tree/551b376079ebf8f7484baf13680cf3ccde9605eb/posts/03-read-a-run). Every dependency is pinned with `==`.

```toml
[project]
name = "read-a-run"
version = "0.1.0"
description = "Post 3: review a Claude Agent SDK script, see each mistake happen offline, and fix it."
readme = "README.md"
license = "MIT"
license-files = ["LICENSE"]
requires-python = ">=3.12"
dependencies = [
    "claude-agent-sdk==0.2.200",
    "anyio==4.16.0",
    "pydantic==2.14.4",
    "pydantic-settings==2.16.4",
]

[project.scripts]
read-a-run = "read_a_run.cli:main"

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
"os.environ".msg = "Read config through read_a_run.config.Settings, built once in cli.main()."
"os.environb".msg = "Read config through read_a_run.config.Settings, built once in cli.main()."
"os.getenv".msg = "Read config through read_a_run.config.Settings, built once in cli.main()."
"os.getenvb".msg = "Read config through read_a_run.config.Settings, built once in cli.main()."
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

# Wrong on purpose. tests/test_type_checker.py shows what mypy says about flawed.py.
[[tool.mypy.overrides]]
module = ["read_a_run.flawed", "read_a_run.exercise"]
ignore_errors = true

[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = "-ra --strict-markers"
markers = ["live: calls the real Claude API (costs money); opt in with READ_A_RUN_TESTS_USE_LIVE_API=true"]
```
