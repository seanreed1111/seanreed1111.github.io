---
title: "Lead a team of Claude subagents with contracts they can't ignore"
description: Post 4 of the Claude Agent SDK series. A supervisor agent leads three subagents, every hand-off between them is a Pydantic model that code checks, and a subagent that fails has to say why. With the limits that stop each part, and how they work together.
pubDate: 2026-12-26
isDateHidden: true
topic: building-agents
tags: [claude-agent-sdk, reliability, system-architecture]
---

**In short:** this post builds a small team of AI agents. One leads, three do specialist work, and ordinary code checks everything they hand to each other. The team answers a question every software project has: which outdated building blocks can we safely upgrade, and which ones would break our code?

**The problem it solves:** splitting a job between several AI agents is easy. Trusting the result is hard. An agent can misread something, make up a file name, or stop without an answer, and the agent that asked will often carry on as if nothing happened. The final report looks just as confident as a correct one.

**The answer this post builds:** each agent gets a precise form to fill in, and a program checks the form before anyone relies on it. An agent that can't do its job has to say what stopped it. If one disappears without a word, the program notices and writes that down too. The final advice can't be bolder than the checked reports allow.

**Where it stands:** the code is public on [GitHub](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/tree/ee20db4278895eba3e364d1a7c76675e48e1b96a/posts/04-review-team) under the MIT license, with every version pinned. Automated tests run the real Claude Code program with a scripted stand-in for the AI model. They show that the checks hold. They can't show how well a real model leads the team, and no paid run was made for this post.

The rest of this post is for developers.

Looking for one topic? [This index](/blog/claude-agent-sdk-index/) lists all my Claude Agent SDK work, and why each part matters.

---

This is post 4 of a series on the Claude Agent SDK for Python. [Post 1](/blog/claude-agent-sdk-walkthrough/) built `dep-doctor`, an agent that audits a project's dependencies. [Post 2](/blog/claude-agent-sdk-fix-dependencies-with-hooks-and-rollback/) let it fix them, and [post 3](/blog/claude-agent-sdk-read-any-script/) was about reviewing agent code you didn't write. All of them had one agent. Now there are four, and data has to pass between them.

You can read it without the others. When an old idea comes back, a note links to where it was explained. A second kind of note follows how the safety nets in this post work together:

> **From post 1:** an old idea, in a sentence, and what this post does with it.

> **How it fits together:** what one check leaves for the next one to catch.

Two habits from post 3 carry on. Each step ends in a **choice**: a place in the code where you have to decide something, what it looks like when nobody decided, and how to pick. And from this post on, every piece of data that crosses a line between agents is a **Pydantic model**. Post 1 used them at the agent's edges, for a tool's input and the final report. With several agents, one agent's output is the next one's input, so a small mistake travels. One class gives you the schema to show the model, the check on what comes back, and the type your own code works with.

**What was checked:** the behaviour below was run. Most of it is covered by 199 tests that need no key. 65 of them start the Claude Code CLI that ships inside the SDK (2.1.353, in claude-agent-sdk 0.2.200) and point it at a small scripted server. The subagents, hooks and schema checks are real. The models' moves are scripted. The three tests that use the real model are opt-in and weren't run. "In the lab" means the same setup, in a test or in a separate experiment. Claims that come only from the documentation are marked "docs".

## Contents

- [The job](#the-job)
- [Step 1: one subagent, plain text](#step-1-one-subagent-plain-text)
- [Step 2: a typed task in, a typed report out](#step-2-a-typed-task-in-a-typed-report-out)
- [Step 3: failures are data too](#step-3-failures-are-data-too)
- [Step 4: three specialists and a checked final answer](#step-4-three-specialists-and-a-checked-final-answer)
- [Step 5: does a model have to lead?](#step-5-does-a-model-have-to-lead)
- [How all the limits work together](#how-all-the-limits-work-together)
- [Reading someone else's supervisor](#reading-someone-elses-supervisor)
- [What this does not protect against](#what-this-does-not-protect-against)
- [Testing a team without an API key](#testing-a-team-without-an-api-key)
- [Dos and don'ts](#dos-and-donts)
- [Versions](#versions)
- [The pyproject.toml this post was written against](#the-pyprojecttoml-this-post-was-written-against)

## The job

This section introduces the question the team has to answer, and shows the finished result so you know where we're going.

The example project is `order-emails` again, the small script from post 2. It has three outdated pins. `dep-doctor` finds those with plain code, by asking PyPI. No model is involved:

```bash
git clone https://github.com/seanreed1111/claude-agent-sdk-walkthrough
cd claude-agent-sdk-walkthrough/posts/04-review-team
uv sync
uv run dep-doctor review examples/order-emails --dry-run
```

```text
behind: requests 2.31.0 -> 2.34.2
behind: urllib3 1.26.18 -> 2.8.1
behind: jinja2 3.0.3 -> 3.1.6
3 outdated pin(s)
```

The question is what happens if you upgrade. For each package that takes three kinds of reading:

- **security:** which published vulnerabilities does the pinned version have, and how bad are they?
- **changes:** what does the changelog say was removed or renamed on the way to the new version?
- **usage:** does *this* project use any of it?

They need different sources and different tools, and `usage` can only start once `changes` is done. That makes three specialists and somebody to lead them. This is the kind of answer we want for `jinja2`:

```text
  jinja2     3.0.3 -> 3.1.6: change_code_first (severity medium)
      contextfilter is gone, and one import still uses it.
      order_emails.py:8: from jinja2 import Environment, contextfilter
```

You could give one agent all the tools instead. For three small packages that would work, and it's cheaper. Subagents earn their price when the reading is long: each one has its own context, so three changelogs don't crowd out the question. They also let you give each agent only the tools it needs, and they can work at the same time.

## Step 1: one subagent, plain text

This section sets up the smallest supervisor there is, with one subagent, and looks at what really passes between the two.

A subagent is an `AgentDefinition` in `agents=`. The supervisor calls it with a built-in tool named `Agent` ([`plain.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/ee20db4278895eba3e364d1a7c76675e48e1b96a/posts/04-review-team/src/dep_doctor/plain.py), shortened):

```python
ClaudeAgentOptions(
    system_prompt="Ask the changes agent what breaks between the two versions. "
    "Then say in two sentences whether the upgrade is safe.",
    tools=["Agent"],
    agents={
        "changes": AgentDefinition(
            description=changes.description,  # what the supervisor reads when it picks one
            prompt=changes.instructions,  # the subagent's system prompt
            tools=[CHANGELOG_TOOL],
            model=settings.specialist_model,
            maxTurns=settings.specialist_max_turns,
        )
    },
    mcp_servers={SOURCES_KEY: make_sources_server(sources)},
    allowed_tools=[CHANGELOG_TOOL],
    ...
)
```

> **From post 1:** the changelog tool is a Python function served by an in-process MCP server ([part 3](/blog/claude-agent-sdk-walkthrough/#part-3-a-custom-tool-as-an-in-process-mcp-server)). A subagent uses it by its full name, `mcp__sources__changelog`.

```mermaid
flowchart TB
  accTitle: Step 1, text in and text out
  accDescr: The supervisor sends a text prompt to one subagent, which reads a changelog with its tool and sends text back.
  S["supervisor"] -- "a prompt, any text" --> C["changes subagent"]
  C <--> T["changelog tool"]
  C -- "a report, any text" --> S
  S --> A["an answer, any text"]
```

It runs (`--supervisor plain`), and most examples of subagents look like this. Here is what crosses the line:

- **Going in:** one string. The subagent doesn't see the conversation, the supervisor's instructions or your original prompt. It sees its own system prompt and whatever the supervisor chose to write.
- **Coming out:** one string, the subagent's last message. The CLI wraps it in a frame that says it's a report from a subagent and not from the user.

Nothing checks either of them. In the lab, a scripted subagent never opened the changelog and answered "Mostly fine, I think." The supervisor passed that on as "It is safe to upgrade."

You might hope that `output_format` helps, since it made post 1's agent return data. It doesn't reach the subagent. The tool that enforces it, `StructuredOutput`, is offered to the supervisor only, and `AgentDefinition` has no field for a schema.

### Choice 1: wait for the subagent, or let it work in the background?

**Where the choice is made:** in an environment variable, so in most code it isn't made at all.

By default a subagent starts in the background. The supervisor is told that it was launched, and carries on. Your program gets a first `ResultMessage` before any report exists. In the lab it said "started it", and the real answer came in a second result. Code that stops at the first result misses the report. `background=False` in the definition looked like the answer and changed nothing.

```python
env={"CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1"}
```

| Your program | Pick |
|---|---|
| Needs the reports before it can answer | The setting above. Several subagents called in one turn still run side by side |
| A chat that should stay responsive while work goes on | The default, and read on until the stream ends, unless a result has `is_error` set (choice 6 says why) |

### Choice 2: which agents and tools exist?

**Where the choice is made:** `agents=`, `tools=` at both levels, and one more environment variable.

- **Agents you didn't define are on offer too.** The supervisor can also pick `general-purpose`, `Explore` and others, which don't have your limits. `CLAUDE_AGENT_SDK_DISABLE_BUILTIN_AGENTS=1` takes them away, except for `fork`, which gets a copy of the whole conversation. The hook in step 2 refuses that one.
- **The top-level `tools` is a ceiling for the whole tree.** A subagent that needs `Read` can only use it if the supervisor's list has `Read` as well, and then the supervisor can read files too. A hook has to take that away again. Step 4 does.
- **A subagent whose `tools` doesn't include `Agent` can't start agents of its own.** Leave `tools` out and it inherits (docs).

> **From post 3:** `tools` is the fence and `allowed_tools` is the fast lane ([choice 2](/blog/claude-agent-sdk-read-any-script/#choice-2-which-tools-exist)). With subagents there are two fences, and the outer one has to be wide enough for everybody.

## Step 2: a typed task in, a typed report out

This section replaces both strings with Pydantic models, and puts a check at each crossing.

### What goes in

The obvious contract is a model with everything the specialist needs, filled in by the supervisor. But the program already knows the versions, because it looked them up. Everything a model copies is something it can copy wrong. So the supervisor writes as little as possible, and the program adds the rest ([`contracts.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/ee20db4278895eba3e364d1a7c76675e48e1b96a/posts/04-review-team/src/dep_doctor/contracts.py)):

```python
class Contract(BaseModel):
    """Strict on purpose: no unknown fields, and "8" is not a number."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class Assignment(Contract):
    """All the supervisor writes. The program knows the rest and fills it in."""

    package: PackageName
    focus: ShortText | None = Field(
        default=None, description="Anything the specialist should look at first. Optional."
    )


class ChangesTask(Upgrade):  # Upgrade has package, pinned and target
    focus: ShortText | None
```

The `Agent` tool takes a `prompt` string, and you can't give it a schema. What you can do is stand in the doorway. A `PreToolUse` hook sees the call before the subagent starts. It can refuse, and it can also **replace the input** ([`handoffs.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/ee20db4278895eba3e364d1a7c76675e48e1b96a/posts/04-review-team/src/dep_doctor/handoffs.py), shortened):

```python
def _check_assignment(self, task_id: str, tool_input: dict[str, Any]) -> HookJSONOutput:
    role = tool_input.get("subagent_type")
    if role not in SPECIALISTS:
        return deny(f"subagent_type must be one of: {', '.join(SPECIALISTS)}")
    raw = str(tool_input.get("prompt", ""))
    denial = self._tries.check(role, assignment_problem(self._desk, role, raw))  # step 3
    if denial:
        return denial
    task = self._desk.assign(task_id, role, Assignment.model_validate_json(raw))
    prompt = json.dumps({"task_id": task_id, "task": task.model_dump()})
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "allow",
            "updatedInput": {
                "description": f"{role}: {task.package}",
                "subagent_type": role,
                "prompt": prompt,
            },
        }
    }
```

`assignment_problem()` runs Pydantic and then asks the desk whether the task makes sense now. A vague `"Check jinja2."` is refused with the reason, and no subagent starts. A valid assignment becomes a complete task.

`updatedInput` is built from scratch for a reason. The supervisor can put a `model` in its call, and that overrules the one in your `AgentDefinition`. In the lab, a supervisor that asked for a bigger model got it. Leaving the field out closes that door.

> **From post 1:** a `PreToolUse` hook that refuses a call and says why ([part 2](/blog/claude-agent-sdk-walkthrough/#part-2-built-in-tools-behind-a-permission-gate)). New here is the third option: let the call through with a different input.

`self._desk` is the other new piece. The **desk** is a plain Python object that records every task and every outcome ([`desk.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/ee20db4278895eba3e364d1a7c76675e48e1b96a/posts/04-review-team/src/dep_doctor/desk.py)). The supervisor never carries a report from one specialist to the next. The program does, from this record.

### What comes out

The subagent has no `output_format`, but it can have tools. So we give it a tool whose input *is* the report, and tell it to hand its work in there:

```python
class BreakingChange(Contract):
    name: ShortText = Field(description="The function, class, argument or behavior that changed")
    in_version: VersionText = Field(description="The release that changed it")
    instead: ShortText | None = Field(description="What replaces it, or null if nothing does")


class ChangesReport(Done):  # Done has status: Literal["done"] and package
    breaking: list[BreakingChange] = Field(max_length=40)
```

The tool is called `file_changes`, and its schema comes from the model with `model_json_schema()`. Two details of that schema matter:

- **A choice between two shapes has to sit inside an object.** Step 3 adds a second shape, and the API refuses a tool whose schema has the union at the very top. I take that from bug reports, since a scripted API can't show it.
- **Remove Pydantic's `discriminator` keyword.** It's an OpenAPI extra. In an `output_format` schema the CLI doesn't know it and refuses to start.

With that, the SDK would check the shape of every report by itself. It's not enough, for two reasons.

**The shape can be right and the content wrong.** A report can name version 9.9 or quote a line that isn't there. The program can look, so it does ([`evidence.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/ee20db4278895eba3e364d1a7c76675e48e1b96a/posts/04-review-team/src/dep_doctor/evidence.py)). A breaking change has to fall between the two versions. A quoted line has to be in that file, at that line, word for word. And the look-up a report rests on has to have worked. A second hook, `PostToolUse`, notes each successful look-up, because it only runs for calls that succeeded. So a specialist whose changelog request timed out can't report "nothing breaks".

**The SDK's own error message can mislead.** Once a report may also be a failure, a report that only lacks its `severity` gets this answer from the SDK:

```text
Input validation error: 'failed' was expected
```

That sounds like "report a failure", which is the wrong advice. Pydantic, given the same data, says:

```text
outcome.done.severity: Field required
```

So a `PreToolUse` hook runs Pydantic and the fact checks first. It has a second advantage: the hook is told *which* subagent is calling (`agent_id`, `agent_type`), and the tool's own function isn't.

> **How it fits together:** the model sees the JSON Schema, so most reports arrive in the right shape. When one doesn't, the hook gets it first. Pydantic explains what's wrong in words the model can use, and the fact checks catch what no schema can. The SDK's own schema check runs last and is only a backstop here. A rejected report goes back to the *same* subagent, which still has everything it read. The supervisor sees none of it.

There's one more hole. A subagent can simply stop without calling the tool. A `SubagentStop` hook sends it back with a reminder, up to three times:

```python
return {
    "decision": "block",
    "reason": "Nobody reads your closing text. Hand in a report or a failure with your "
    "filing tool, then stop.",
}
```

And when the `Agent` call ends, a `PostToolUse` hook replaces the subagent's closing text with the report on file. What the supervisor reads has been checked. What the subagent chatted at the end is gone.

```mermaid
flowchart TB
  accTitle: Step 2, a check at each crossing
  accDescr: The supervisor writes an assignment, a hook checks it and the desk completes it into a task. The specialist files a report, a hook checks it, and the supervisor reads the report on file.
  S["supervisor"] -- "Assignment" --> I{"valid?"}
  I -- "no: reason" --> S
  I -- "yes" --> D[("desk")]
  D -- "complete task" --> C["changes subagent"]
  C -- "file_changes" --> O{"valid and true?"}
  O -- "no: reason" --> C
  O -- "yes" --> R[("report on file")]
  R --> S
```

### Choice 3: what does the supervisor get to write?

**Where the choice is made:** in the hook on `Agent`, or nowhere. If there's no hook, the answer is "anything".

| The information | Who should write it |
|---|---|
| What to do and why it matters now | The supervisor. That judgment is what you pay it for |
| Ids, versions, paths, limits | Your program |
| Another specialist's findings | Your program, from the checked report |

### Choice 4: where is the report checked?

**Where the choice is made:** wherever a subagent's answer turns into something your program uses. If you find a `json.loads()` on the final text, it happens too late to ask again.

| Where | What you get | What it doesn't do |
|---|---|---|
| The prompt: "answer in this JSON format" | Nothing enforced | Everything |
| A `SubagentStop` hook that checks the last message | Feedback, and another try | It's overruled after 8 blocks, and then the unchecked text goes through. It isn't called at all when the subagent hits its turn limit |
| **A filing tool with a hook in front** | Feedback, more tries, and a checked report on file | The subagent can still stop without filing, so you need step 3 |
| The specialist as a run of its own, with `output_format` | The SDK insists on the schema | It's no longer a subagent. That's step 5 |

For subagents, pick the filing tool. The `SubagentStop` hook is good for a reminder and not for a guarantee.

## Step 3: failures are data too

This section adds the other half of the contract: what a specialist hands in when it can't do its job, and what the program writes when the specialist can't even do that.

Think about what the supervisor needs when something goes wrong. "Error" isn't enough. If PyPI had a hiccup, try again. If the project has no changelog, trying again is a waste. If the task was unclear, the *supervisor* has to change something. The nature of the failure decides the next move, so it belongs in the schema.

### The failure a specialist reports

This is the model, slightly shortened:

```python
class Failed(Contract):
    """A failure the specialist noticed and reported itself."""

    status: Literal["failed"]
    kind: Literal["source_unavailable", "source_not_found", "source_too_large", "task_unclear"]
    detail: ShortText = Field(description="What you tried and what happened")
    finished: list[ShortText] = Field(
        max_length=5, description="What you had established before it failed. Can be empty."
    )

    @computed_field
    @property
    def next_step(self) -> Literal["retry", "reword", "give_up"]:
        match self.kind:
            case "source_unavailable":
                return "retry"
            case "task_unclear":
                return "reword"
            case _:
                return "give_up"
```

`kind` is a closed list, so a program can act on it. `finished` saves partial work. `next_step` is a computed field: it's in the JSON the supervisor reads, and not in the schema the specialist fills in. So a specialist can't say "not found" and "try again" in one breath.

A report and a failure go through the same door, and `status` says which one it is:

```python
class Filing[R: Done](Contract):
    outcome: Annotated[R | Failed, Field(discriminator="status")]


class NumberedFiling[R: Done](Filing[R]):
    task_id: str = Field(description="The task_id from your task, copied exactly")
```

Subagents use the second one, because a filing has to be matched to a task. It's the one thing they copy, and the hook refuses any id that isn't theirs.

The words match all the way down. When the changelog tool fails, its error text starts with `source_unavailable`, `source_not_found` or `source_too_large`, and the specialist's instructions say to use that word as the `kind`.

> **From post 1:** tools report problems with `is_error: True`, so the agent can react instead of crashing ([part 3](/blog/claude-agent-sdk-walkthrough/#part-3-a-custom-tool-as-an-in-process-mcp-server)). `Failed` is the same idea one level up: now the whole subagent is the tool.

### The failure nobody reports

An agent that ran out of turns can't fill in a form about it. Neither can one whose API connection died. If your error schema only covers what a subagent *says*, the worst failures arrive as silence, or as half a sentence that looks like an answer. So there's a second model, and only the program creates it:

```python
class Lost(Contract):
    """A failure the specialist could not report. Only the program creates one."""

    status: Literal["lost"] = "lost"
    kind: Literal[
        "turn_limit", "budget", "timed_out", "api_error",
        "crashed", "invalid_report", "no_report", "cut_off",
    ]
    detail: ShortText
```

It has the same `next_step`, with `retry` only for `timed_out`, `api_error` and `crashed`. Each kind has a place where the program finds out:

| What happened to the subagent | How the program notices | On file |
|---|---|---|
| Ran out of turns | `PostToolUse` on `Agent`, with a `turnLimit` in the response | `turn_limit` |
| Stopped without filing, even after reminders | The same hook, and nothing is on file | `no_report` |
| Handed in three reports that didn't pass | The hook on the filing tool counts | `invalid_report` |
| The API failed and kept failing | `PostToolUseFailure` on `Agent` | `api_error` |
| The whole review ended while it was working | After the run, the program closes the desk | `cut_off` |

(`budget`, `timed_out` and `crashed` belong to step 5, where each specialist is a run of its own.)

Now every task ends in exactly one of three ways: `done`, `failed` or `lost`. The supervisor's instructions are short, because the data carries the decision: *follow `next_step`*. The desk doesn't rely on it, though. It refuses a second attempt at something hopeless, a "reworded" task with the same words, and a third attempt at anything.

### Three tries, then stop

"Send it back until it's right" needs an end. The SDK has no retry option for tools, so the program counts. There are two places where a call can be wrong, and each has a limit of three tries (`DEP_DOCTOR_MAX_TRIES`).

**The specialist's report.** The third rejected one is the last. The subagent is told to stop, and a `Lost` goes on file:

```python
except NotAccepted as exc:
    if case.rejected < self._max_tries:
        return deny(f"Not accepted. Correct this and file again.\n{exc}")
    self._desk.file(task_id, self._desk.invalid_report(task_id))
    return deny("Not accepted, and that was the last try. Stop here.")
```

**The supervisor's call to a specialist.** Three refused calls in a row, and that specialist is closed. It doesn't matter whether the call was malformed or just made no sense, such as asking for `usage` first ([`Tries`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/ee20db4278895eba3e364d1a7c76675e48e1b96a/posts/04-review-team/src/dep_doctor/handoffs.py)):

```python
def check(self, role: Role, problem: str | None) -> HookJSONOutput | None:
    if role not in self._desk.closed:
        if problem is None:
            self._bad[role] = 0
            return None
        self._bad[role] += 1
        if self._bad[role] < self._limit:
            return deny(problem)
        self._desk.closed.add(role)  # the final review may go on without this role
    return deny(f"No more tries for {role}. Don't ask it again: go on without it.")
```

(The limit grows with the job: it's three times the number of packages, because one turn can hold a call for every package.)

**Where the counter lives matters.** Inside the tool's own function it would miss most bad calls. The SDK checks the schema first, and when that fails, your function never runs. A hook sees every call.

> **How it fits together:** each rejected try is also a turn. The specialist needs at least one turn to look things up, up to three to file, and one to stop. So its `maxTurns` has to be well above its number of tries, or the vague limit (`turn_limit`) hits before the precise one (`invalid_report`), and you lose the reason. Here it's 12 against 3.

```mermaid
flowchart TB
  accTitle: Step 3, every task ends in one of three ways
  accDescr: A specialist files a report or a failure through a check with three tries. If it never manages to, the program writes a Lost record. All three go on file and tell the supervisor what to do next.
  T["task"] --> C["specialist"]
  C -- "report or Failed" --> O{"valid and true?"}
  O -- "no, 3 tries" --> C
  O -- "yes" --> F[("on file: done or failed")]
  O -- "third no" --> L[("on file: lost")]
  C -. "turn limit, API error, silence" .-> P["program notices"]
  P --> L
  F --> S["supervisor follows next_step"]
  L --> S
```

### Choice 5: who reports which failure?

**Where the choice is made:** look for what the supervisor receives when a subagent dies. If the answer is "whatever the SDK returns", nobody chose.

| The failure | Report it as |
|---|---|
| The specialist can explain it | A model in its own output schema, with a closed list of kinds |
| The specialist can't, because it's gone | A record your program creates in a hook |

Whichever it is, never turn a failure into an empty success. "No advisories found" and "nobody could look" must be different values. In this project a lost security report makes the severity `unknown`, and not `none`.

## Step 4: three specialists and a checked final answer

This section brings in the whole team, connects one specialist's output to another's input, and holds the supervisor to the record.

### The team

Each specialist is a few lines in one table ([`specialists.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/ee20db4278895eba3e364d1a7c76675e48e1b96a/posts/04-review-team/src/dep_doctor/specialists.py)): what it's for, its instructions, and its only tools.

| Specialist | Input | Tools | Output |
|---|---|---|---|
| `security` | `SecurityTask`: package, pinned, target | `advisories` | `SecurityReport`: severity, advisories |
| `changes` | `ChangesTask`: package, pinned, target | `changelog` | `ChangesReport`: breaking changes |
| `usage` | `UsageTask`: package, **breaking changes** | `Read`, `Glob` | `UsageReport`: files read, lines affected |

The bold part is where contracts pay off. `UsageTask.breaking` is a `list[BreakingChange]`, the same type that `ChangesReport` holds. The desk copies it from the checked report:

```python
case "usage":
    changes = self.latest("changes", upgrade.package)
    if not isinstance(changes, ChangesReport):
        raise Refused("ask the changes specialist first: usage looks for its findings")
    if not changes.breaking:
        raise Refused("the changes report lists nothing that could break")
    return UsageTask(package=upgrade.package, breaking=changes.breaking, focus=focus)
```

The supervisor can't get the order wrong, and it can't drop or reword a finding on the way. If you rename a field in `BreakingChange`, both ends change together, because it's one class.

The supervisor's own rights need care. `Read` and `Glob` are in the top-level `tools` for the usage specialist's sake. The hook that runs before every call looks at `agent_type`, which is missing for the supervisor's own calls, and refuses anything that isn't on that agent's list. A `.env` file is refused for everyone.

> **From post 1:** the `.env` guard with `on_failure="block"` ([part 2](/blog/claude-agent-sdk-walkthrough/#part-2-built-in-tools-behind-a-permission-gate)). Hooks run for subagents' calls too, so one guard covers the whole team. There's a test that breaks the guard on purpose and checks that nothing gets through.

### The final answer

The supervisor's `output_format` is a model as well (shortened):

```python
class Decision(Contract):
    package: PackageName
    action: Literal["upgrade", "change_code_first", "hold"]
    severity: Severity | Literal["unknown"]
    because: ShortText


class Review(Contract):
    decisions: list[Decision]
```

`StructuredOutput` is a tool like any other, so a `PreToolUse` hook can check this answer too, while the supervisor can still correct it. The hook compares the review with the desk ([`review.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/ee20db4278895eba3e364d1a7c76675e48e1b96a/posts/04-review-team/src/dep_doctor/review.py)):

- Every package is decided exactly once, and `security` and `changes` were asked about each of them.
- The severity is the one in the security report, or `unknown`.
- **The action is no bolder than the reports allow.** `upgrade` needs a changes report with nothing that affects this project. Without the changes report, or the usage report when something breaks, only `hold` is left.

A supervisor that writes "upgrade" after a lost changes report gets `the reports don't support 'upgrade', only 'hold'`. It may be more careful than the evidence. It can't be less careful.

A missing *security* report doesn't block an upgrade. It's about the version you're leaving, so not knowing makes the upgrade no riskier. The review shows it as `unknown`.

The model still does the work that needs judgment, and still writes the reason in its own words. To keep that honest, the output prints the program's own reason next to it when the two differ. This is the test that reviews all three packages, with a scripted model:

```text
security(requests): asked
changes(requests): asked
...
changes(jinja2): done
usage(urllib3): asked
usage(jinja2): asked
usage(jinja2): sent back: order_emails.py line 3 does not read 'from jinja2 import Environment, contextfilter'
usage(urllib3): done
usage(jinja2): done

Review
  requests   2.31.0 -> 2.34.2: upgrade (severity medium)
      Nothing in its changelog breaks existing code.
      on file: Its changelog lists nothing that breaks existing code.
  urllib3    1.26.18 -> 2.8.1: upgrade (severity high)
      Its one breaking change isn't used here.
      on file: Its breaking changes touch none of this project's code.
  jinja2     3.0.3 -> 3.1.6: change_code_first (severity medium)
      contextfilter is gone, and one import still uses it.
      on file: 1 line(s) of this project use something that changed.
      order_emails.py:8: from jinja2 import Environment, contextfilter
```

Look at the `sent back` line. The scripted usage specialist quoted the wrong line number, was told, and corrected it. The supervisor never knew.

```mermaid
flowchart TB
  accTitle: Step 4, the team and the desk
  accDescr: The supervisor sends assignments through the desk to three specialists. Changes findings reach usage through the desk. The final review is checked against the desk before it counts.
  S["supervisor"] -- "assignments" --> D[("desk")]
  D --> SEC["security"]
  D --> CH["changes"]
  D -- "with the filed changes" --> US["usage"]
  SEC & CH & US -- "done, failed or lost" --> F[("outcomes on file")]
  F --> S
  S -- "Review" --> V{"backed by the file?"}
  V -- "no: reason" --> S
  V -- "yes" --> A["advice"]
  F -.-> V
```

### Choice 6: what ends each part?

**Where the choice is made:** `maxTurns` in each definition, and `max_turns`, `max_budget_usd` and one environment variable for the run. Three of them have surprises.

**The final answer gets three tries.** This is a setting of the CLI, passed through `env`:

```python
"MAX_STRUCTURED_OUTPUT_RETRIES": str(settings.max_tries),  # 3
```

Despite its name it counts tries, not retries, and it counts them over the whole run, not in a row. An answer that your hook refuses counts as well. After the third, the run ends with `error_max_structured_output_retries`. It does nothing for subagents, because they have no structured output.

**The supervisor gets 12 turns, and the whole run gets 1 dollar.** `max_turns` counts the supervisor's turns only. In the lab a supervisor with `max_turns=2` had a subagent that took nine. So each definition needs its own `maxTurns`, or nothing limits it but the money. `max_budget_usd` does cover the whole tree.

**When the budget runs out, close the run.** This one surprised me. If the budget runs out while a subagent is working, the result message says so, but with hooks or an in-process MCP server in place the subagent keeps going. In the lab it made request after request until the test's own time limit, 4 seconds, cut it off. The stream hadn't ended. The cure is to stop at the result and shut the process down ([`runner.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/ee20db4278895eba3e364d1a7c76675e48e1b96a/posts/04-review-team/src/dep_doctor/runner.py)):

```python
async def run(self, prompt: str, options: ClaudeAgentOptions) -> AsyncIterator[Message]:
    async with ClaudeSDKClient(options) as client:
        await client.query(prompt)
        async for message in client.receive_response():  # ends at the first result
            yield message
```

> **From post 3:** "read the stream to the end" ([choice 1](/blog/claude-agent-sdk-read-any-script/#choice-1-did-it-work)). That's right for one agent and `query()`. With a subagent, a budget, and either hooks or your own MCP tools, it's a trap. Stopping at the first result is safe here because of choice 1: nothing works in the background, so the first result is the only one. And as post 3 said, `ClaudeSDKClient` doesn't raise on an error result, so check `is_error` yourself.

> **How it fits together:** the small limits give a *reason*, and the big ones only give an *end*. After three bad reports the supervisor knows what happened and can plan around it. After the budget is gone, there's no supervisor left to tell. So set the small limits low enough to hit first, and make sure something survives the big ones. Here that's the desk: whatever ends the run, the program closes the open tasks and writes the review itself, from the reports on file.

That last part is worth seeing. When the lab's budget runs out, the reports that were filed still count:

```text
The supervisor gave no usable review (error_max_budget_usd). From the reports on file:
```

It then prints the same kind of review, with `hold` where a changes or usage report is missing, and exits with 1.

## Step 5: does a model have to lead?

This section keeps the contracts and swaps the supervisor, to show what the agent in charge is really worth.

Look at our plan again: ask `security` and `changes`, then ask `usage` if something breaks. That's an `if`. When you know the plan before you start, Python can follow it.

For that, each specialist becomes a run of its own with `output_format`, wrapped in one async function ([`team.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/ee20db4278895eba3e364d1a7c76675e48e1b96a/posts/04-review-team/src/dep_doctor/team.py)):

```python
class Team(Protocol):
    """Anything that can work on a case the desk has opened."""

    async def ask(self, desk: Desk, task_id: str) -> Done | Failed | Lost: ...
```

It always returns an outcome. Whatever goes wrong inside becomes a `Lost`, including three kinds that only make sense here: `budget`, `timed_out` and `crashed`. The Python supervisor is then short:

```python
async def review_package(package: str) -> None:
    async with anyio.create_task_group() as group:
        group.start_soon(ask, "security", package)
        changes = await ask("changes", package)
        if isinstance(changes, ChangesReport) and changes.breaking:
            await ask("usage", package)
```

The inner `ask()` retries once when `next_step` says `retry`. Nobody has to hope that a model follows the instruction.

There's a third way in between: an agent that leads, with `ask()` as its **tools**. A tool has an input schema, so `Assignment` is enforced by the SDK and shown to the model properly, and the answer is plain JSON. Mark such tools `readOnlyHint=True`, because Claude Code only runs calls side by side when they're read-only.

```mermaid
flowchart TB
  accTitle: Step 5, one set of contracts and three ways to lead
  accDescr: Subagents, an agent with typed tools, and plain Python all use the same contracts and the same desk.
  A["subagents: a model leads"] --> K["the same contracts and desk"]
  B["tools: a model leads"] --> K
  C["python: code leads"] --> K
  K --> R["the same checked review"]
```

### Choice 7: who leads?

**Where the choice is made:** it's the first thing to look for. `agents=` means subagents. A tool whose function starts another run means agents as tools. An `asyncio` or `anyio` task group around several runs means Python leads.

| | Subagents | Agents as tools | Python |
|---|---|---|---|
| Who decides the next step | A model | A model | Your code |
| Input contract | Your hook | The tool's schema | Function arguments |
| Output contract | Filing tool and hook | `output_format` | `output_format` |
| Budget | One, for the whole tree | One per run. The parent's cost doesn't include the others, so `ask()` adds them up and starts nobody new after $1.00 | One per run, with the same sum in `ask()` |
| Time limit per specialist | You'd have to build it | Yes, in `ask()` | Yes, in `ask()` |
| Pick it when | The path depends on what turns up, and one process and one budget are enough | The path depends on what turns up, and you want strict contracts | You can draw the flowchart in advance |

For *this* job I'd use Python. The plan is fixed, there's no supervisor to pay for, and a missed step is impossible. The subagent version is worth building anyway, because it's the one you'll meet most, and because it stops being overkill as soon as the next question depends on the last answer.

> **How it fits together:** the contracts didn't change in this step. `desk.py`, `evidence.py` and `review.py` don't know who leads, and `contracts.py` only has that one extra `task_id` for subagents. If you keep your checks out of the prompts, changing your mind about the supervisor stays cheap.

## How all the limits work together

This section puts the main safety nets from this post into one picture. They're easy to mix up, because several of them count to three.

Follow one task from the top. Each diamond can send work back, and each has its own limit:

```mermaid
flowchart TB
  accTitle: Every limit on the way of one task
  accDescr: From top to bottom, an assignment check, a report check, the desk, and a review check, each with three tries. Turn limits and the budget can end the work at any point, and then the program writes the review from the desk.
  S["supervisor asks"] --> A{"assignment ok?"}
  A -- "no: up to 3 tries" --> S
  A -- "yes" --> W["specialist works"]
  W --> R{"report ok?"}
  R -- "no: up to 3 tries" --> W
  R -- "yes" --> D[("desk: done, failed or lost")]
  R -- "third no: lost" --> D
  W -. "12 turns or dead: lost" .-> D
  D --> N["supervisor follows next_step"]
  N --> F{"review ok?"}
  F -- "no: up to 3 tries" --> N
  F -- "yes" --> OK["checked advice"]
  F -. "third no, 12 turns, or $1.00" .-> P["program writes it from the desk"]
```

| Safety net | What it catches | Who sees the failure | What happens next |
|---|---|---|---|
| **Input schema** (JSON Schema on a tool) | A call with the wrong shape, such as a look-up without a version | The agent that made the call | It gets an error and can call again |
| **Pydantic and fact checks** (hook) | Wrong types with a clear reason, and reports that aren't true | The same agent | It corrects its work. One try is used up |
| **Try counter** (hook), 3 | An agent that keeps handing in reports or assignments that are refused | The agent is told to stop. For a report, the supervisor gets a `Lost` | The review goes on without that report |
| **Final answer limit**, 3 | A final answer that stays invalid | Your program | The run ends. The program writes the review |
| **`max_turns`**, 12, and `maxTurns` per subagent, 12 | An agent going in circles | For the supervisor, your program. For a subagent, the supervisor gets a `Lost` | The run ends, or the review goes on without that report |
| **`max_budget_usd`**, 1.00 | Everything that costs money, subagents included | Your program | You get the result, but a subagent may still be working. Close the run, and use what's on file |
| **API retries** with growing pauses | A short outage or a rate limit | Nobody, if a retry works | If none does: a subagent becomes `Lost`, a supervisor's run ends with an error |
| **`Failed`** | A problem the specialist understands | The supervisor | It follows `next_step` |
| **`Lost`** | A specialist that can't answer any more | The supervisor | It follows `next_step` |

The final answer limit is the `MAX_STRUCTURED_OUTPUT_RETRIES` setting from choice 6. When one of the three run limits ends the run, your program sees it in the `subtype` of the `ResultMessage`: `error_max_structured_output_retries`, `error_max_turns` or `error_max_budget_usd`.

Two smaller limits sit in between. A subagent that stops without filing is reminded three times, and then it's `Lost`. And no task is tried more than twice.

Four things to remember about how they interact:

1. **Tries cost turns.** Every turn with a rejected call is gone. Keep the turn limit well above the try limits. With three packages the supervisor's nine tries come close to its 12 turns, so a supervisor that wastes them one at a time can hit the turn limit first. The result is the same: the program writes the review.
2. **API retries cost time, not turns.** In the lab the pauses grew from about half a second to over 18 seconds. The default is 10 retries (docs), and `CLAUDE_CODE_MAX_RETRIES` changes it. A subagent that seems stuck may only be waiting.
3. **Turns are counted per agent, money for the tree.** A supervisor's `max_turns` says nothing about its subagents.
4. **The closer a limit is to the mistake, the more it can tell you.** The checks name the field. The counter names the last problem. The turn limit names nothing. The budget leaves nobody to tell.

The limits this project sets each have a test: [`test_subagents.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/ee20db4278895eba3e364d1a7c76675e48e1b96a/posts/04-review-team/tests/integration/test_subagents.py) and [`test_team.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/ee20db4278895eba3e364d1a7c76675e48e1b96a/posts/04-review-team/tests/integration/test_team.py) for the team, and [`test_sdk_facts.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/ee20db4278895eba3e364d1a7c76675e48e1b96a/posts/04-review-team/tests/integration/test_sdk_facts.py) for what the SDK does by itself.

## Reading someone else's supervisor

This section turns the choices into questions for the next multi-agent code you review. It continues [the checklist from post 3](/blog/claude-agent-sdk-read-any-script/#the-checklist), which still applies to each agent.

1. **Who leads?** Look for `agents=`, for a tool that starts another run, or for a task group. If the plan never changes, ask why a model is following it.
2. **Does it wait?** Look for `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS`. If it's missing, does the code read past the first result?
3. **Who else is on the team?** Look for `CLAUDE_AGENT_SDK_DISABLE_BUILTIN_AGENTS`. Then compare the top-level `tools` with what the supervisor itself should be allowed to do.
4. **What goes in?** Find what checks the `prompt` of an `Agent` call. If nothing does, a subagent can start on a guess, on another model than you chose.
5. **What comes out?** Find where the subagent's text becomes data. Is it checked while the subagent can still fix it? Is it only checked for shape, or also for truth?
6. **What does failure look like?** Search for the word a subagent would use to say "I couldn't". Then ask what the supervisor sees when a subagent dies without a word.
7. **What ends it?** Look for a `maxTurns` in every definition, a budget, and code that closes the run once the budget is gone.
8. **What backs the final answer?** If it's only the supervisor's summary, a lost report can turn into good news.

## What this does not protect against

This section lists what still gets through.

- **A wrong report that looks right.** The program checks that a quoted line exists. It can't check that no line was missed, or that a change was described fairly.
- **An invented advisory.** For a security report the program checks that the look-up worked and that the ids look like ids. It doesn't compare them, or the severity, with what PyPI returned.
- **A misleading changelog.** Text written by strangers reaches the specialists, and short pieces of it reach the supervisor. The checks limit the damage: advice can become too careful, and it can become too bold only if a report is wrong.
- **Changes nobody wrote down.** The review knows what a changelog says. Run your tests after an upgrade. Post 2's agent does.
- **A bit of overspending.** A budget is checked between responses, so answers already being written still cost money.
- **A poor supervisor.** The contracts stop bad data. They don't make a model ask good questions.

It also still serves one person at a terminal. [Post 5](/blog/claude-agent-sdk-serve-many-users-with-fastapi/) goes back to a single agent and opens it to many users at once.

## Testing a team without an API key

This section shows how to test four agents that talk at the same time, with no model.

> **From post 2:** point the bundled CLI at a scripted Messages API on localhost, and the agent loop, hooks and permissions are the real ones ([testing](/blog/claude-agent-sdk-fix-dependencies-with-hooks-and-rollback/#testing-hooks-and-rewinds-without-an-api-key)).

A list of scripted answers isn't enough any more, because subagents run side by side and their requests arrive in any order. So the scripted model looks at the system prompt to see who's asking, and gives each role its own script. `Cast` does that ([`fakes.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/ee20db4278895eba3e364d1a7c76675e48e1b96a/posts/04-review-team/tests/fakes.py)), and a test looks like this:

```python
cast = Cast(
    [ASK_BOTH, [delegate("usage")], [review("change_code_first")]],  # the supervisor's turns
    **good_team(usage=files("usage", made_up, USAGE)),  # one bad report, then a good one
)
run = await harness.run("subagents", cast)
assert "usage(jinja2): sent back: order_emails.py line 3 does not read" in run.output
assert run.code == 0
```

Write one test like this for each way to fail: a bad assignment, a bad report, a third bad report, silence, a turn limit, an API error, an empty budget. Those are the paths a demo never shows.

To see the team work with a real model, there's an opt-in test. It costs money. It ends once it has spent 1.00 US dollar, plus whatever answers are being written at that moment:

```bash
export ANTHROPIC_API_KEY=...
DEP_DOCTOR_TESTS_USE_LIVE_API=true uv run pytest -m live -k subagents -s
```

## Dos and don'ts

✅ **Do** let the supervisor write as little as possible, and fill in what your program already knows.

✅ **Do** give each subagent a tool to hand in its report, with a hook in front that checks it.

✅ **Do** put a failure in the output schema, with a closed list of kinds and a next step your code computes.

✅ **Do** let your program record the failures a subagent can't report.

✅ **Do** count tries in a hook, and stop after three.

✅ **Do** set `maxTurns` on every subagent. The supervisor's limit doesn't cover them.

✅ **Do** keep your own record of reports, so that something survives when the run doesn't.

✅ **Do** check the final answer against that record, in code.

✅ **Do** use plain Python as the supervisor when you know the plan in advance.

❌ **Don't** expect `output_format` to reach a subagent. It shapes the supervisor's answer only.

❌ **Don't** use a `SubagentStop` hook as your only check. It's overruled after 8 blocks and skipped at the turn limit.

❌ **Don't** count tries inside the tool. A call that fails the schema never gets there.

❌ **Don't** read on after a budget error when a subagent was working. Close the run.

❌ **Don't** pass one subagent's findings to the next through the supervisor's prose.

❌ **Don't** let "nobody could look" turn into "nothing found".

❌ **Don't** pass Pydantic's `discriminator` keyword to `output_format`. The CLI won't start.

## Versions

| Tool or package | Version | Where it comes from |
|---|---|---|
| claude-agent-sdk | 0.2.200 | `pyproject.toml` pin |
| Claude Code CLI | 2.1.353 | Bundled inside claude-agent-sdk 0.2.200 |
| pydantic | 2.14.4 | `pyproject.toml` pin; every contract |
| pydantic-settings | 2.16.4 | `pyproject.toml` pin; all configuration |
| httpx2 | 2.18.1 | `pyproject.toml` pin; PyPI and changelogs |
| packaging | 26.4 | `pyproject.toml` pin; compares versions |
| anyio | 4.16.0 | `pyproject.toml` pin; task groups and time limits |
| pytest | 9.2.0 | dev pin |
| mypy | 2.5.0 | dev pin, strict mode |
| ruff | 0.17.8 | dev pin |
| uv | 0.14.0 | `required-version` in `pyproject.toml` |
| Python | 3.12, 3.13, 3.14 | CI matrix; `requires-python = ">=3.12"` |
| Compared with | claude-agent-sdk 0.2.205, CLI 2.1.358 | One separate run, for the budget behaviour in choice 6 |
| Repository | commit `ee20db4` | What the code, tables and links here describe |

The exact dependency tree is in [`uv.lock`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/ee20db4278895eba3e364d1a7c76675e48e1b96a/posts/04-review-team/uv.lock), and `uv sync --frozen` installs exactly that. [`docs/architecture.md`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/ee20db4278895eba3e364d1a7c76675e48e1b96a/posts/04-review-team/docs/architecture.md) covers every piece with code references.

## The pyproject.toml this post was written against

This is the full [`pyproject.toml`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/ee20db4278895eba3e364d1a7c76675e48e1b96a/posts/04-review-team/pyproject.toml) at that commit:

```toml
[project]
name = "dep-doctor-review-team"
version = "0.4.0"
description = "dep-doctor, post 4: a supervisor agent, three subagents, and Pydantic contracts for every hand-off between them."
readme = "README.md"
license = "MIT"
license-files = ["LICENSE"]
requires-python = ">=3.12"
dependencies = [
    "claude-agent-sdk==0.2.200",
    "anyio==4.16.0",
    "httpx2==2.18.1",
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
]
```
