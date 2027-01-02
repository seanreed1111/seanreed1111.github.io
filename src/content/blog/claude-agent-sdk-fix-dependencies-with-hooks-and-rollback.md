---
title: "Let a Claude agent fix your dependencies, and undo it when the tests fail"
description: Post 2 of the Claude Agent SDK series. The dependency agent from post 1 learns to edit files. Hooks check every edit and hold the agent to the project's own tests, and a rollback puts everything back when the result can't be proven good.
pubDate: 2026-12-26
isDateHidden: true
topic: building-agents
tags: [claude-agent-sdk, reliability]
---

**In short:** this post teaches an AI agent to fix a problem instead of only reporting it, and shows how to let it do that safely. The agent, `dep-doctor`, upgrades the outdated software libraries a Python project depends on. It then has to prove the project still works. If it can't, everything goes back to exactly how it was.

**The problem it solves:** knowing that a project uses old libraries with known security problems is the easy half. The slow half is upgrading them, because some new versions break the project and someone has to find out which. So the list grows and nothing gets fixed. An agent can do that tedious work. The hard question is how to let an AI change a real project without having to trust that it got everything right.

**The answer this post builds:** don't trust the agent, check it. Ordinary code compares every edit with a short list of allowed changes before it happens. The project's own tests decide whether the work is finished. And the program, not the AI, makes the final call to keep the changes or undo them.

**Where it stands:** the code is public on [GitHub](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/tree/82356676fefeeb431722b5ca6ed03e310ced9bcd/posts/02-fix-pins) under the MIT license, with every version pinned. 304 automated tests run without an API key. The most important ones drive the real Claude Code program, with a scripted stand-in for the AI model. The one thing not yet tested is the agent with the real model making the decisions. The post says so wherever it matters.

The rest of this post is for developers.

Looking for one topic? [This index](/blog/claude-agent-sdk-index/) lists all my Claude Agent SDK work, and why each part matters.

---

This is post 2 of a series on the Claude Agent SDK for Python, and [post 3](/blog/claude-agent-sdk-read-any-script/) is about reviewing agent code you didn't write. [Post 1](/blog/claude-agent-sdk-walkthrough/) built `dep-doctor` as a read-only auditor: it reads a project's pins, looks up new versions and advisories, and returns a validated report. You can follow this post without it, but it leans on ideas from there. Each time one comes back, a note like this links to the section that explains it:

> **From post 1:** an old idea, in a sentence, and what this post does with it.

What's new here is everything that happens once an agent can change things: the `Edit` tool, hooks that run after a tool call and when the agent wants to stop, and file checkpoints you can rewind to. Each has a catch that a read-only agent never runs into:

- The setting that makes a crashed hook block a tool call does nothing for the hook that runs at the end.
- The text a hook sends back reaches the model as guidance, not as data, so pasting test output into it gives strangers a loud voice.
- Asking for structured output, which post 1 did, lets the agent finish even when your hook says no.
- The obvious way to pick a checkpoint picks one that doesn't exist.

I found or confirmed each of these by running the Claude Code CLI that ships inside the SDK, and each has a test.

**What was checked:** the integration tests start the real bundled CLI (2.1.353) and point it at a scripted Messages API on localhost. In those tests the agent loop, the hooks, the permission checks and the checkpoints are real, and only the model's choices are scripted. The unit tests cover the plan, the policy and the rollback on their own. I also ran the whole fix on the example project with real uv, PyPI and pytest, again with a scripted model. The output below comes from that run. The live tests, which use the real model, are opt-in, cost money, and were not run for this post or for post 1. So nothing here is a claim about how well the model picks versions.

## Contents

- [Setup and the example project](#setup-and-the-example-project)
- [Before the agent: from report to plan](#before-the-agent-from-report-to-plan)
- [Step 1: let it edit, one checked edit at a time](#step-1-let-it-edit-one-checked-edit-at-a-time)
- [Step 2: quick feedback after each edit](#step-2-quick-feedback-after-each-edit)
- [Step 3: no finishing while the tests fail](#step-3-no-finishing-while-the-tests-fail)
- [Step 4: the program decides, and can undo everything](#step-4-the-program-decides-and-can-undo-everything)
- [What this does not protect against](#what-this-does-not-protect-against)
- [Testing hooks and rewinds without an API key](#testing-hooks-and-rewinds-without-an-api-key)
- [Dos and don'ts](#dos-and-donts)
- [Versions](#versions)
- [The pyproject.toml this post was written against](#the-pyprojecttoml-this-post-was-written-against)

## Setup and the example project

This section gets the code running and introduces the project the agent will fix.

```bash
git clone https://github.com/seanreed1111/claude-agent-sdk-walkthrough
cd claude-agent-sdk-walkthrough/posts/02-fix-pins
uv sync
```

Each post in the series has its own folder with its own pins. This one started as a copy of post 1's code, and the new work is four commits, one per step. Later commits add documentation and small fixes, and links to the finished version include them:

| Step | What it adds | Commit |
|---|---|---|
| 1 | Edits, each checked before it happens | [`a5905b0`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/tree/a5905b006e9b6b98790e8a19a7c35d8f25303ed6/posts/02-fix-pins) |
| 2 | Quick feedback after each edit | [`f3b95d9`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/tree/f3b95d92e5d0e7699188deccecd516a3e119e50f/posts/02-fix-pins) |
| 3 | No finishing while the tests fail | [`f653f95`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/tree/f653f957dc87a5be652dc20c2c2746860208f661/posts/02-fix-pins) |
| 4 | A final decision and a rollback | [`4a69e8d`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/tree/4a69e8dce1f6d9dfaff8d99ab2e2b2c0a019aad0/posts/02-fix-pins) |

[`docs/architecture.md`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/82356676fefeeb431722b5ca6ed03e310ced9bcd/posts/02-fix-pins/docs/architecture.md) covers the finished version piece by piece.

Use the finished version if you want to run this. The commits of the four steps still have an older path check from post 1. It let Glob list file names outside the project when the path was `~`, and it let Read open `.env` through a symlink with another name.

The examples below need no key until the agent itself runs. For that you need a Claude API key, in `ANTHROPIC_API_KEY` or a `.env` file, or a logged-in Claude Code.

The patient is a small project called `order-emails`. It fetches an order over HTTP and renders a confirmation email. Its three pins are old on purpose:

```toml
dependencies = [
    "requests==2.31.0",
    "urllib3==1.26.18",
    "jinja2==3.0.3",
]
```

Two of them can go straight to the latest release. The third is a trap, the kind real projects are full of:

```python
from jinja2 import Environment, contextfilter
```

Jinja2 3.1 removed `contextfilter`. Raise that pin to the latest version and the module no longer imports. Nothing in `pyproject.toml` hints at it, and the pins still install together without complaint. Only running the tests shows it.

## Before the agent: from report to plan

This section turns post 1's report into a short list of allowed changes, before any agent with write access starts.

```bash
uv run dep-doctor fix examples/order-emails --report examples/order-emails-report.json --dry-run
```

```text
Upgrade plan
  urllib3        1.26.18 -> up to 2.8.1  (high)
  requests       2.31.0 -> up to 2.34.2  (medium)
  jinja2         3.0.3 -> up to 3.1.6  (medium)
```

`--dry-run` asks PyPI for versions and stops there, so it needs no key and costs nothing. The versions on the right are the newest ones when you run it, so yours may be higher. The report in the example folder was written by hand from public advisory data. For your own project, `dep-doctor audit PATH --json report.json` writes one. Two things have to be true of that project: its pins are exact, `name==version` in `dependencies` under `[project]`, and its tests pass with `uv run python -m pytest`.

> **From post 1:** the audit ends in an `AuditReport`, structured output that Pydantic validates ([part 5](/blog/claude-agent-sdk-walkthrough/#part-5-validated-tool-inputs-and-a-structured-report)). That was so another program could act on it. This is that program.

A valid report is still something a model wrote. Validation says the fields have the right shape, not that they're true. So [`make_plan`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/82356676fefeeb431722b5ca6ed03e310ced9bcd/posts/02-fix-pins/src/dep_doctor/plan.py) checks each finding against the world:

- **The pin** must exist in the project, in one place only, at the version the report claims.
- **The highest allowed version**, the ceiling, comes from PyPI and not from the report.
- **Free text is dropped.** The report has a `recommendation` field, which is prose from a model that read files it didn't control. The agent with write access never sees it. Even advisory ids have to match the exact shape of a GHSA, CVE or PYSEC id.

So there are two agents with two sets of rights. The auditor reads widely and can't write. The fixer can write and gets a short, checked list. If something in a file misleads the first one, the most it can pass on is a real package name, a severity and some well-formed advisory ids.

## Step 1: let it edit, one checked edit at a time

This step gives the agent the `Edit` tool and makes sure the only thing it can do with it is move a planned pin.

The tempting way is one line, `permission_mode="acceptEdits"`. It would let the agent edit any file in the project without asking.

> **From post 1:** `acceptEdits` and `bypassPermissions` are the wrong choice for an agent that reads files it doesn't control ([part 2](/blog/claude-agent-sdk-walkthrough/#part-2-built-in-tools-behind-a-permission-gate)). This agent still reads such files, and now it writes too. So the rule matters more, not less.

The options instead look like this ([`fix_options.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/a5905b006e9b6b98790e8a19a7c35d8f25303ed6/posts/02-fix-pins/src/dep_doctor/fix_options.py)):

```python
policy = partial(fix_policy, project_dir, plan)
return ClaudeAgentOptions(
    ...
    tools=["Read", "Glob", "Edit"],
    permission_mode="default",
    can_use_tool=make_policy_callback(policy),
    hooks={"PreToolUse": [make_policy_hook(policy)]},
)
```

There's no Bash and no `Write`, so `Edit` is the only way to change anything. And `allowed_tools` is missing on purpose.

> **From post 1:** `tools` decides which tools exist, `allowed_tools` decides which run without asking, and the checks run in a fixed order: hooks, deny rules, ask rules, the permission mode, allow rules, then `can_use_tool` ([part 1](/blog/claude-agent-sdk-walkthrough/#part-1-a-first-agent-with-query-and-claudesdkclient) and [part 2](/blog/claude-agent-sdk-walkthrough/#part-2-built-in-tools-behind-a-permission-gate)).

In post 1 the callback hardly ever had anything to do, because reads inside the project are approved before it's asked. Edits are different. In `default` mode nothing approves an edit on its own, so every one reaches `can_use_tool`, and without a yes it doesn't happen. The two mechanisms finally have separate jobs:

| Mechanism | Its job here | Without it |
|---|---|---|
| `PreToolUse` hook | Say no. It runs first, for every tool, whatever the permission mode | An `acceptEdits` added by mistake would open every file |
| `can_use_tool` | Say yes. The edit needs an approval from somewhere | The edit is refused: "requested permissions to write" |

The tests show both. With `acceptEdits`, or with `"Edit"` in `allowed_tools`, the callback is never called and the hook still blocks a bad edit. With no callback, even a good edit fails.

**A path check isn't enough.** Post 1's policy looked at which file a call touches. For an edit, the right file with the wrong change is still wrong. So [`fix_policy.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/a5905b006e9b6b98790e8a19a7c35d8f25303ed6/posts/02-fix-pins/src/dep_doctor/fix_policy.py) applies the edit in memory first and judges the result:

```python
expected = before
for old, new in pairs:  # each dependency before and after the edit
    if old == new:
        continue
    if old is None or new is None or not _only_version_differs(old, new):
        return "only the version number of an exact == pin may change"
    upgrade = plan.find(old.name)
    if upgrade is None:
        return f"{old.name} is not in the upgrade plan"
    if not upgrade.allows(new.version):
        return f"... {new.version} is not allowed"
    ...
    expected = expected.replace(entry, entry.replace(old.entry, new.entry))
if expected != after:
    return "the edit may change planned version numbers and nothing else"
return None
```

The last check does the most work. It rebuilds the file from the approved version changes alone and compares that with what the edit would produce. If they differ in any way, the edit did something nobody approved: a changed build setting, an extra dependency, even a reworded comment. You don't have to think of every bad edit in advance, because the policy describes the good ones.

`upgrade.allows()` accepts the original version, or a final release above it and up to the ceiling. That range leaves the agent room to choose a lower version when the latest one breaks something, and lets it put a pin back.

A denial reaches the model as a failed tool call with the reason in it, so the reasons are written for the model: `urllib3 may be 1.26.18, or a release above it up to 2.8.1; 99.0 is not allowed`.

```mermaid
flowchart LR
  accTitle: Step 1, checked edits
  accDescr: The plan and the project feed the fixing agent. Each edit is simulated by the policy in the PreToolUse hook, then approved by can_use_tool, before pyproject.toml changes.
  P["upgrade plan"] --> A["fixing agent"]
  A -- "Edit" --> H{"PreToolUse hook: simulate the edit"}
  H -- "not in the plan: deny" --> A
  H -- "no objection" --> C{"can_use_tool: same policy"}
  C -- "allow" --> F["pyproject.toml"]
```

Code for this step: [`a5905b0`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/tree/a5905b006e9b6b98790e8a19a7c35d8f25303ed6/posts/02-fix-pins). At this point the agent can change pins, and nobody knows whether they work.

## Step 2: quick feedback after each edit

This step tells the agent right away when its pins don't fit together, and shows why what a hook says matters as much as when it runs.

Some mistakes are cheap to catch. If the agent writes a version that was never released, uv can tell in a moment, without running any of the project's code. A `PostToolUse` hook runs after a tool call has succeeded, which is the right time to look ([`fix_hooks.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/f3b95d92e5d0e7699188deccecd516a3e119e50f/posts/02-fix-pins/src/dep_doctor/fix_hooks.py)):

```python
# checks runs uv and pytest, behind a Protocol. log keeps the newest raw output.
async def check_pins_resolve(input_data, tool_use_id, context) -> HookJSONOutput:
    result = await checks.resolve(project_dir)  # uv pip compile --no-build
    log.output = result.output
    if result.ok:
        return {}
    return {"decision": "block", "reason": "The edit was made, but the check ... failed. ..."}

HookMatcher(matcher="Edit", hooks=[check_pins_resolve], timeout=..., on_failure="block")
```

The word `block` is misleading here. The edit has already happened, and neither `"decision": "block"` nor `on_failure="block"` undoes it. In a `PostToolUse` hook both mean "tell the model". A test confirms it for `decision`: the bad pin is still in the file after the hook has objected.

> **From post 1:** `on_failure="block"` makes a crashed `PreToolUse` hook stop the call, so a bug fails closed ([part 2](/blog/claude-agent-sdk-walkthrough/#part-2-built-in-tools-behind-a-permission-gate)). After the tool has run there's nothing left to stop. The option only makes sure the model hears that the check failed.

One gap: if this hook runs into its timeout, nobody is told, not even the model. That's acceptable here, because step 3 runs the project's tests anyway.

**Where a hook's words end up.** My first draft put uv's output straight into `reason`. Then I looked at the request the CLI sends to the model:

```json
{"role": "system", "content": [{"type": "text",
  "text": "PostToolUse:Edit hook blocking error from command: \"callback\": ..."}]}
```

With this post's default model, a hook's text arrives as a **system** message. Other models get it as a system reminder inside a user message. Either way it's presented as guidance to follow and not as tool data. Resolver output and test output are full of text from elsewhere: package metadata, error messages, whatever the project's tests print. Any of it could contain a sentence meant for an AI. Tool results are where a model expects outside data. A hook's text is where it expects directions.

So the hook's `reason` holds only fixed words of ours, and the raw output waits behind a tool the agent can call:

```python
@tool("last_output", "Return the raw output of the newest check on the project ...", ...)
async def last_output(args: dict[str, Any]) -> dict[str, Any]:
    return _text(log.output)
```

> **From post 1:** `@tool` and `create_sdk_mcp_server` turn a Python function into an MCP server inside your own process, and its full name comes from the key in `mcp_servers` ([part 3](/blog/claude-agent-sdk-walkthrough/#part-3-a-custom-tool-as-an-in-process-mcp-server)). Here the tool is `mcp__checks__last_output`. It isn't there to give the agent an ability. It's there to give untrusted text the right role.

This lowers the risk, it doesn't remove it: a model can still be swayed by a tool result. That's why step 1 limits what a misled agent could do. The worst it can manage is a poor choice of version within the plan.

One more detail about these commands. They run in a subprocess whose environment is built from nothing: a short `PATH`, a temporary `HOME` and uv cache, and whatever you list in `DEP_DOCTOR_FIX_CHECK_ENV`, such as a proxy. Your API key isn't in it.

> **From post 1:** the key comes from one `Settings` object and goes to the CLI through `ClaudeAgentOptions.env`, never through `os.environ` ([setup](/blog/claude-agent-sdk-walkthrough/#setup-one-settings-object-and-your-api-key)). A subprocess can still inherit it if you exported it in your shell, so the checks don't inherit anything.

```mermaid
flowchart LR
  accTitle: Step 2, quick feedback after each edit
  accDescr: After an approved edit changes pyproject.toml, a PostToolUse hook resolves the pins with uv. If that fails, the agent gets a fixed message and can fetch the raw output through an MCP tool.
  P["upgrade plan"] --> A["fixing agent"]
  A -- "Edit" --> H{"PreToolUse hook and can_use_tool"}
  H -- "deny" --> A
  H -- "allow" --> F["pyproject.toml"]
  F --> R{"PostToolUse hook: do the pins resolve?"}
  R -- "no: our own words" --> A
  R -- "raw output" --> L[("check log")]
  A -- "mcp__checks__last_output" --> L
```

Code for this step: [`f3b95d9`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/tree/f3b95d92e5d0e7699188deccecd516a3e119e50f/posts/02-fix-pins).

## Step 3: no finishing while the tests fail

This step runs the project's tests when the agent says it's done, and sends it back if they fail. It also shows three ways that isn't enough.

A `Stop` hook runs when the agent has finished responding. Returning `{"decision": "block", "reason": ...}` keeps the conversation going, with the reason as the next thing the model reads:

```python
async def hold_until_tests_pass(input_data, tool_use_id, context) -> HookJSONOutput:
    nonlocal retries
    result = await gate.check()  # never raises
    if result.ok or retries >= max_retries:
        return {}
    retries += 1
    return {
        "decision": "block",
        "reason": f"The project's tests fail with these pins, so you are not finished ...",
    }
```

[`Gate`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/82356676fefeeb431722b5ca6ed03e310ced9bcd/posts/02-fix-pins/src/dep_doctor/gate.py) runs the tests and remembers the result by the SHA-256 of `pyproject.toml`, so the same file is never tested twice. It also runs once before the agent starts. If the tests already fail, no later failure could be blamed on an upgrade, so `fix` stops there.

Here is the finished version, after step 4, on `order-emails`. Some lines are left out and long ones are shortened:

```text
Running the project's tests before changing anything
[tool call] Edit "urllib3==1.26.18" -> "urllib3==2.8.1"
[tool call] Edit "requests==2.31.0" -> "requests==2.34.2"
[tool call] Edit "jinja2==3.0.3" -> "jinja2==3.1.6"
All three pins are at their latest versions.
[sent back] Stop hook feedback:
The project's tests fail with these pins, so you are not finished (retry 1 of 3). ...
[tool call] mcp__checks__last_output {}
[tool call] Edit "jinja2==3.1.6" -> "jinja2==3.0.3"
urllib3 and requests are at their latest versions. jinja2 stays at 3.0.3.

Fixed, and the tests pass:
  requests       2.31.0 -> 2.34.2
  urllib3        1.26.18 -> 2.8.1

Still behind the latest release:
  jinja2 3.0.3 (latest is 3.1.6)
```

The model's lines in that run are scripted. The CLI, the hooks, uv and the failing pytest run are not. It shows that the loop works, not that a model will always walk through it this neatly.

**Set your own limit.** Claude Code stops honouring a `Stop` hook after it has kept the agent going eight times in a row. But the count starts over every time the agent calls a tool, and an agent that keeps trying other versions calls a tool on every round. So `fix_max_retries`, 3 by default, is counted in our own code.

**Running tests means running code.** This is the first time `dep-doctor` runs anything from the project it was pointed at. Tests are programs. They can read your files, use your network and run as you, and so can every dependency they import, including the versions the agent just picked. So `fix` refuses to start without a flag that says so:

```bash
cp -r examples/order-emails /tmp/order-emails   # fix changes files, so work on a copy
uv run dep-doctor fix /tmp/order-emails --report examples/order-emails-report.json --trust-project-code
```

The tests run on a throwaway copy, without `.git` and `.env` files, in the same bare environment as step 2. That prevents accidents, such as a test that overwrites a fixture. It is not a sandbox. For a project you don't trust, run all of this in a container.

**Three ways past the hook.** It's tempting to stop here, since the agent can't finish until the tests pass. It can:

1. **Limits end the run without asking.** When the agent hits `max_turns` or `max_budget_usd`, the run ends and the `Stop` hook isn't called.
2. **`Stop` hooks fail open.** `on_failure="block"` is accepted and ignored for this event. If the hook crashes or runs into its timeout, the agent stops as if the tests had passed. That's why `gate.check()` turns every exception into a failed result, and why the hook's timeout is longer than the tests' own.
3. **Structured output wins.** With `output_format` set, once the model has handed in an answer that matches the schema, the run can end even though the hook said block. In my test it does.

> **From post 1:** the auditor uses `output_format` so its answer is data ([part 5](/blog/claude-agent-sdk-walkthrough/#part-5-validated-tool-inputs-and-a-structured-report)). The fixer must not, or its test gate stops being a gate. That's no loss. "Which pins changed?" is a question the program can answer by reading the file, and it doesn't have to take the model's word for it.

```mermaid
flowchart LR
  accTitle: Step 3, a test gate at the end
  accDescr: When the agent wants to stop, a Stop hook runs the project's tests on a copy. If they fail, the agent is sent back up to three times. Turn and budget limits end the run without asking the hook.
  P["upgrade plan"] --> A["fixing agent"]
  A -- "Edit" --> H{"PreToolUse hook and can_use_tool"}
  H -- "deny" --> A
  H -- "allow" --> F["pyproject.toml"]
  F --> R{"PostToolUse hook: do the pins resolve?"}
  R -- "no" --> A
  A -- "finished" --> S{"Stop hook: do the tests pass?"}
  S -- "no, up to 3 times" --> A
  S -- "yes, or out of retries" --> E["run over"]
  A -. "turn or budget limit, hook not asked" .-> E
```

Code for this step: [`f653f95`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/tree/f653f957dc87a5be652dc20c2c2746860208f661/posts/02-fix-pins).

## Step 4: the program decides, and can undo everything

This step moves the decision out of the hooks and into the program. When the run is over, however it ended, the program looks at the file. It either proves the changes good or puts everything back.

The rule fits in a sentence: changes stay only if the run ended without an error, the whole file still matches the plan, and the tests passed for exactly the bytes on disk. That last check usually costs nothing, because the gate remembers the result from the `Stop` hook.

> **From post 1:** `query()` fits one-shot jobs, and `ClaudeSDKClient` fits when the program has to react during the session ([part 1](/blog/claude-agent-sdk-walkthrough/#part-1-a-first-agent-with-query-and-claudesdkclient)). This is such a case: the rewind is a method on the client, and it needs the session that made the edits.

Undoing uses the SDK's file checkpoints. Two options turn them on:

```python
enable_file_checkpointing=True,
extra_args={"replay-user-messages": None},
```

The first makes Claude Code back up a file before the agent's first edit to it. The second plays your own prompt back in the message stream with a `uuid`, and that id is the name of the checkpoint. In [`fixer.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/4a69e8dce1f6d9dfaff8d99ab2e2b2c0a019aad0/posts/02-fix-pins/src/dep_doctor/fixer.py):

```python
async with connect(options) as client:  # ClaudeSDKClient
    problem, checkpoint = await _run_agent(client, prompt, out)
    if problem is None:
        judged = target.read_bytes()
        problem = await _verdict(original, judged, plan, gate, out)
        ...
    if problem is not None:
        await _rewind(client, checkpoint, out)  # client.rewind_files(checkpoint)
```

**Keep the first id, not the latest.** One pattern in the SDK's documentation updates the checkpoint at every user message that isn't a tool result. With a `Stop` hook that goes wrong, because the hook's feedback also arrives as a `UserMessage` with a `uuid`, and it isn't a tool result either. Rewinding to that one fails with `No file checkpoint found for this message`. The first user message is your prompt, the state before any edit, and that's the one to keep.

**Mind the difference from `query()`.**

> **From post 1:** when a run fails, `query()` yields an error `ResultMessage` and then raises `ResultError` ([part 1](/blog/claude-agent-sdk-walkthrough/#part-1-a-first-agent-with-query-and-claudesdkclient)).

When I hit the turn limit with `ClaudeSDKClient`, I got the error `ResultMessage` and no exception. That's useful here, since the session stays open for the rewind. But code that waits for an exception would take a failed run for a good one. Check `result.is_error`.

**Then check the undo.** A rewind has limits of its own. It restores only what `Write`, `Edit` and `NotebookEdit` changed. It skips symlinks. It needs a connection to the session. So `fix` keeps the original bytes in memory, compares after the rewind, and writes them back if anything differs. A lost connection, Ctrl-C, `kill` or a closed terminal goes straight to that copy.

You could fairly ask why bother with the rewind, when the copy alone would do. For one file, it would. The rewind earns its place as soon as an agent edits files you didn't list in advance, because Claude Code backs up every file the agent changes with its edit tools. This example has both, so you can see how each works and how to test one against the other.

Here is the ending when the agent insists on a broken pin, from one of the offline tests:

```text
[rollback] rewound the agent's edits

Rolled back: the project's tests don't pass with the new pins.
```

```mermaid
flowchart LR
  accTitle: Step 4, the program decides
  accDescr: When the run is over, for any reason, the program compares the whole file with the plan and asks the test gate. If everything holds, the changes stay. Otherwise it rewinds to the checkpoint and verifies the file against a copy in memory.
  P["upgrade plan"] --> A["fixing agent"]
  A -- "Edit" --> H{"PreToolUse hook and can_use_tool"}
  H -- "deny" --> A
  H -- "allow" --> F["pyproject.toml"]
  F --> R{"PostToolUse hook: do the pins resolve?"}
  R -- "no" --> A
  A -- "finished" --> S{"Stop hook: do the tests pass?"}
  S -- "no, up to 3 times" --> A
  S --> V
  A -. "any other ending" .-> V{"program: no error, plan kept, tests passed on these bytes?"}
  V -- "yes" --> K["changes stay"]
  V -- "no" --> W["rewind_files()"]
  W --> X{"same as the original?"}
  X -- "no" --> M["write back the copy"]
```

Code for this step: [`4a69e8d`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/tree/4a69e8dce1f6d9dfaff8d99ab2e2b2c0a019aad0/posts/02-fix-pins).

It helps to see the layers side by side:

| Layer | When it runs | What it can do | If it crashes |
|---|---|---|---|
| `PreToolUse` hook | before a tool call | prevent it | blocks the call, with `on_failure="block"` |
| `can_use_tool` | when nothing has approved the call | approve or refuse it | the call is refused |
| `PostToolUse` hook | after the call | inform the model | the model is told, with `on_failure="block"`; a timeout is silent |
| `Stop` hook | when the agent wants to finish | send it back | the agent finishes anyway |
| Your program | after the run | decide, and undo | restores the copy it kept |

Hooks steer the agent. Only the last row can promise an outcome.

## What this does not protect against

This section lists what still needs a person, because "the tests pass" is a narrower promise than it sounds.

- **Weak tests.** The gate knows what the tests check and nothing else. A project with three tests gets three tests' worth of safety.
- **A bad release.** The plan allows any final release up to the latest on PyPI. If that release has been tampered with, running the tests runs it.
- **The project's own code.** The copy and the bare environment limit accidents, not attacks. Use a container for code you don't trust.
- **`kill -9` or a power cut.** Nothing gets to run after that, so an edit can stay behind. Commit before you start.
- **Code changes.** The agent leaves `jinja2` on an old version with known advisories, and says so. Moving on means replacing `contextfilter` with `pass_context`, and that edit is outside what this agent may do.

## Testing hooks and rewinds without an API key

This section shows how to test hooks, permissions and rewinds for real, offline, when their behaviour lives inside a program you didn't write.

> **From post 1:** fake what you don't own at the narrowest seam, and don't fake the SDK's internal `Transport` ([testing](/blog/claude-agent-sdk-walkthrough/#testing-an-agent-without-an-api-key)). Post 1's seam was a runner that yields hand-made messages. That can't show whether the CLI really ignores a crashed `Stop` hook, because the CLI never runs.

The seam moves one level out, to the HTTP API. [`scripted_api.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/82356676fefeeb431722b5ca6ed03e310ced9bcd/posts/02-fix-pins/tests/scripted_api.py) is a small server on localhost that answers each `POST /v1/messages` with the next scripted turn, streamed in the format the API uses. The tests start the real bundled CLI and point it there:

```python
env = {
    **options.env,
    "ANTHROPIC_BASE_URL": api.url,
    "CLAUDE_CONFIG_DIR": str(tmp_path / "claude-config"),
    "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
}
```

A test then reads like a short play:

```python
run = await harness.run(
    [
        [harness.read()],
        [harness.bump("jinja2", "3.0.3", "3.1.6")],
        [say("Done.")],          # the Stop hook disagrees
        [say("Still done.")],    # out of retries
    ],
    FakeChecks(passes=needs_jinja_30),
    fix_max_retries=1,
)
assert run.pyproject == harness.original
```

The server also records every request, which is how I found out where hook text ends up. When a page of documentation and your own assumption disagree, a test like this settles it for the exact version you've pinned.

```bash
uv run pytest                                                  # offline: 304 tests
DEP_DOCTOR_TESTS_USE_NETWORK=true uv run pytest -m network -s  # real uv, PyPI and pytest, scripted model, free
```

The live test uses the real model on a copy of `order-emails`. It costs money. The run stops once it has passed 0.50 US dollars, so it can end slightly over:

```bash
DEP_DOCTOR_TESTS_USE_LIVE_API=true uv run pytest -m live tests/live/test_live_fix.py -s
```

## Dos and don'ts

✅ **Do** describe the edits you allow, and rebuild the file from them. Anything left over is an edit you didn't approve.

✅ **Do** keep `permission_mode="default"` for an agent that writes, and let `can_use_tool` approve each edit.

✅ **Do** put the same policy in a `PreToolUse` hook with `on_failure="block"`, so a later change to the permission mode can't switch it off.

✅ **Do** keep hook messages to fixed text of your own, and hand raw output to the model through a tool.

✅ **Do** count retries yourself in a `Stop` hook, and give the hook a longer timeout than the check it runs.

✅ **Do** make the final decision in your program, from the file, after the run.

✅ **Do** compare the file after a rewind, and keep a way to restore it without the session.

✅ **Do** test hooks against the real CLI with a scripted API.

❌ **Don't** use `acceptEdits`, or put `Edit` in `allowed_tools`, and expect `can_use_tool` to see the edits.

❌ **Don't** expect a `PostToolUse` hook to undo anything. `block` only informs the model.

❌ **Don't** rely on `on_failure="block"` for a `Stop` hook. It's ignored.

❌ **Don't** combine `output_format` with a `Stop` hook that has to hold.

❌ **Don't** rewind to the latest user message. Hook feedback is a user message too.

❌ **Don't** wait for an exception from `ClaudeSDKClient` when a run fails. Check `is_error`.

❌ **Don't** run a project's tests with your API key in the environment, or call a clean environment a sandbox.

## Versions

| Tool or package | Version | Where it comes from |
|---|---|---|
| claude-agent-sdk | 0.2.200 | `pyproject.toml` pin |
| Claude Code CLI | 2.1.353 | Bundled inside claude-agent-sdk 0.2.200 |
| packaging | 26.4 | `pyproject.toml` pin; reads and compares versions |
| mcp | 2.4.0 | `pyproject.toml` pin; the audit's OSV server from post 1 |
| httpx2 | 2.18.1 | `pyproject.toml` pin |
| pydantic | 2.14.4 | `pyproject.toml` pin |
| pydantic-settings | 2.16.4 | `pyproject.toml` pin |
| anyio | 4.16.0 | `pyproject.toml` pin |
| pytest | 9.2.0 | dev pin, here and in the example project |
| ruff | 0.17.8 | dev pin |
| mypy | 2.5.0 | dev pin, strict mode |
| jsonschema | 4.26.0 | dev pin |
| uv | 0.14.0 | `required-version` in `pyproject.toml`; also runs the checks |
| Python | 3.12, 3.13, 3.14 | CI matrix; `requires-python = ">=3.12"` |
| requests, urllib3, jinja2 | 2.31.0, 1.26.18, 3.0.3 | The example's old pins; the run above ended on 2.34.2, 2.8.1 and 3.0.3 |
| Repository | commit `8235667` | What the tables and links here describe, unless a step's commit is named |

The exact dependency tree is in [`uv.lock`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/82356676fefeeb431722b5ca6ed03e310ced9bcd/posts/02-fix-pins/uv.lock), and `uv sync --frozen` installs exactly that.

## The pyproject.toml this post was written against

This is [`posts/02-fix-pins/pyproject.toml`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/82356676fefeeb431722b5ca6ed03e310ced9bcd/posts/02-fix-pins/pyproject.toml) exactly as it is at commit [`8235667`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/tree/82356676fefeeb431722b5ca6ed03e310ced9bcd/posts/02-fix-pins). Every dependency is pinned with `==`.

```toml
[project]
name = "dep-doctor-fix-pins"
version = "0.2.0"
description = "dep-doctor, post 2: a Claude Agent SDK agent that upgrades pins behind a test gate and rolls back what fails."
readme = "README.md"
license = "MIT"
license-files = ["LICENSE"]
requires-python = ">=3.12"
dependencies = [
    "claude-agent-sdk==0.2.200",
    "anyio==4.16.0",
    "httpx2==2.18.1",
    "mcp==2.4.0",
    "packaging==26.4",
    "pydantic==2.14.4",
    "pydantic-settings==2.16.4",
]

[project.scripts]
dep-doctor = "dep_doctor.cli:main"
osv-mcp = "osv_mcp.__main__:main"

[dependency-groups]
dev = [
    "jsonschema==4.26.0",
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
module-name = ["dep_doctor", "osv_mcp"]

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

[[tool.mypy.overrides]]
module = ["jsonschema", "jsonschema.*"]
ignore_missing_imports = true

[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = "-ra --strict-markers"
markers = [
    "live: calls the real Claude API (costs money); opt in with DEP_DOCTOR_TESTS_USE_LIVE_API=true",
    "network: installs packages from PyPI (free, no key); opt in with DEP_DOCTOR_TESTS_USE_NETWORK=true",
]
```
