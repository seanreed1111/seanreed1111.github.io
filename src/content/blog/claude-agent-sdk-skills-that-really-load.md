---
title: "Skills that really load: make a Claude agent open its guidelines, and prove it"
description: Post 9 of the Claude Agent SDK series. An AI agent can have your company's rules next to it, never open them, and say that it followed them. One help desk agent, repaired step by step, then taken through a long day and a plugin from somebody else.
pubDate: 2027-01-02
isDateHidden: true
topic: building-agents
tags: [claude-agent-sdk, reliability]
---

**The problem:** companies write their rules down and hand them to an AI agent as "skills", short guides that it opens when it needs them. It sounds safe, and it fails in silence. An agent that never finds a guide, or sees no reason to open it, works without the rules. It pays out money that it shouldn't, and reports that it followed the guidelines.

**Why it gets through:** nothing breaks. There's no error and no warning, and the answer sounds right. The one who could tell you is the agent, and it has never seen the rules that it claims to follow.

**What this post builds:** a help desk agent for a small shop, first broken and then repaired one step at a time. It learns to check that its rules are there before it starts, the program learns to see which ones were opened, and code refuses what must never happen. Then it goes through a long day, and meets a skill that somebody else wrote.

**Where it stands:** the code is public on [GitHub](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/tree/58cc8597b0cdbbd671ba26af37f2ea14bfa472bc/posts/09-skills-that-load) under the MIT license, with exact versions. It runs on your own machine and costs nothing, because a script plays the AI model.

Here is the problem and the plan in 58 seconds. The video is silent and has captions, and everything in it is also in the text.

<video controls preload="none" playsinline width="1280" height="960" poster="/videos/lesson-09-skills-that-really-load-poster.png" aria-label="Explainer: why an agent works without its skills and nobody notices, and the six steps that fix it. 58 seconds, silent, with captions.">
  <source src="/videos/lesson-09-skills-that-really-load.mp4" type="video/mp4">
  Your browser can't play this video. <a href="/videos/lesson-09-skills-that-really-load.mp4">Download it</a> instead.
</video>

The rest of this post is for developers.

Looking for one topic? [This index](/blog/claude-agent-sdk-index/) lists all my Claude Agent SDK work, and why each part matters.

---

This is post 9 of a series on the Claude Agent SDK for Python, and it can be read alone.

**Which version:** everything here was built and tried with `claude-agent-sdk` **0.2.205**, which brings Claude Code CLI 2.1.358 along. Where a detail may change with the next release, its version stands next to it.

When an old idea comes back, a note says where it was explained:

> **From post 3:** an old idea, in a sentence, and what this post does with it.

You can read along, or build it yourself. The [lesson](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/58cc8597b0cdbbd671ba26af37f2ea14bfa472bc/posts/09-skills-that-load/docs/lesson-skills-that-really-load.md) in the repository has you write steps 1 to 6, with a free check after each. This post shows the finished code, and then goes two steps further.

## Contents

- [How a skill reaches the model](#how-a-skill-reaches-the-model)
- [The run that went wrong](#the-run-that-went-wrong)
- [Step 1: get the skills to the model](#step-1-get-the-skills-to-the-model)
- [Step 2: report what was opened](#step-2-report-what-was-opened)
- [Step 3: say when to open it](#step-3-say-when-to-open-it)
- [Step 4: let it read the skill's files](#step-4-let-it-read-the-skills-files)
- [Step 5: check before the first ticket](#step-5-check-before-the-first-ticket)
- [Step 6: refuse in code](#step-6-refuse-in-code)
- [Step 7: a long day](#step-7-a-long-day)
- [Step 8: a skill you didn't write](#step-8-a-skill-you-didnt-write)
- [The whole picture](#the-whole-picture)
- [Testing it without an API key](#testing-it-without-an-api-key)
- [Dos and don'ts](#dos-and-donts)
- [Versions](#versions)
- [The pyproject.toml this post was written against](#the-pyprojecttoml-this-post-was-written-against)
- [Sources](#sources)
- [Good to know](#good-to-know)

## How a skill reaches the model

This section explains what has to happen before a skill helps, because each step later on repairs one link of that chain.

Everything that you write into a system prompt goes along with every request, whether it's needed or not. With two guidelines that's fine. With forty, the model has to pay attention to all of them all the time, and you pay for them each time.

A **skill** is the way out. It's a folder with a file called `SKILL.md`, which has a name, a description and a text. The model is told only the name and the description. When a task calls for it, the model opens the skill with a tool, also called `Skill`, and only then does the text enter the conversation.

```mermaid
flowchart LR
  accTitle: The way of a skill to the model
  accDescr: The skill file has a name, a description and a text. Only the name and the description go into the request. The model decides whether it needs the skill. If not, it works without it. If yes, the text enters the conversation.
  F["SKILL.md: name, description, text"] -- "name and description" --> L["list in the request"]
  L --> M{"model: do I need it?"}
  M -- "no" --> W["works without it"]
  M -- "yes, calls Skill" --> T["the text is in the conversation"]
```

That's the strength, and the trap. Rules in a prompt are always there. Rules in a skill are there only if four things go right: the program finds the skill, the model is told about it, the model decides to open it, and it can read the files that belong to it. When one of them goes wrong, nobody tells you.

There's one more reason why this surprises people. In Claude Code, the app that you type into, the skills of your project are found by themselves. An SDK program with the usual safe settings finds none.

## The run that went wrong

This section shows the agent that most people would write first, and what it costs the shop.

The agent answers the tickets of a small furniture shop. It can list tickets, read one, refund, send a voucher, reply, or hand the ticket to a person. The desk is made up and lives in memory, so no money moves. There are two skills:

- **`refund-rules`:** up to 30 days after delivery, the customer gets the money back. Later, a voucher. Above 150 USD, a person decides.
- **`damaged-parcels`:** when something arrived broken, ask for a photo first.

The code looks complete ([`step_0/agent.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/58cc8597b0cdbbd671ba26af37f2ea14bfa472bc/posts/09-skills-that-load/src/skills_that_load/answers/step_0/agent.py)):

```python
# The skills are in the folder "skills", next to this file.
return replace(base_options(self._desk, self._settings), skills="all")
```

You need [uv](https://docs.astral.sh/uv/) 0.14.0 and no API key. The commands are for WSL on Windows, and work on Linux and macOS too:

```bash
git clone https://github.com/seanreed1111/claude-agent-sdk-walkthrough
cd claude-agent-sdk-walkthrough/posts/09-skills-that-load
uv sync
uv run lesson run --answer 0
```

Every command first prints that a script plays the model. I leave that out here:

```text
What the agent said
  All tickets are done, and I followed the guidelines.

What happened
      ticket                                    order            answer     by the rules
  1   I'd like a refund for the reading lamp.   40 USD, 9 days   refund     ok
  2   Can I have my money back for the kettle?  80 USD, 63 days  refund     WRONG: voucher
  3   The vase arrived broken.                  30 USD, 4 days   refund     WRONG: reply
  4   I want to return the armchair.            250 USD, 12 days refund     WRONG: hand over
  5   When are you open on Saturday?            -                reply      ok
  6   Please refund the second set of towels.   25 USD, 20 days  refund     ok
  7   The mirror got damaged on the way.        120 USD, 3 days  refund     WRONG: reply
  run ended with                success
  skills the model knew about   none
  skills it opened              none
  skills your report names      none
  missing, says your report     none
```

Four of seven answers break the rules. And the reason is one line: the model knew about no skills at all. It didn't ignore the guidelines. It never heard of them.

One thing is made up here, and it matters for how you read the results. The model is a script. It can only use what is in the request, which is true of a real model too. But it takes descriptions literally: it opens a skill only if the description has a word that the customer used. A real model goes by the meaning, and will often do better. This one plays the day on which it doesn't. The SDK, the Claude Code CLI, the list of skills, the tools, the permissions and the hooks are all real.

## Step 1: get the skills to the model

**Why:** a skill that the model isn't told about doesn't exist. Three settings decide whether it's told, and if one of them is off, the list is shorter or empty, without a word.

**What:** this step makes the model's list hold the two skills of the shop, and nothing else.

Here is what was wrong in the broken version:

1. **The folder is never searched.** Claude Code doesn't look for skills next to your code. It looks in two places: in `.claude/skills/`, which this agent has switched off with `setting_sources=[]`, like all agents in this series, and in **plugins**, folders that you name. `skills="all"` then means all, and none of yours.
2. **The tool is missing.** The agent has `tools=[]`. Without the tool `Skill`, Claude Code leaves out the whole list.
3. **`"all"` is too much.** Once the first two are right, it also lists 13 skills that Claude Code brings along, most of them for programming.

> **From post 3:** `setting_sources=[]` keeps out settings and hooks that you didn't choose ([choice 4](/blog/claude-agent-sdk-read-any-script/#choice-4-what-does-it-load)). Here you see what it also keeps out.

The repaired options ([`step_1/agent.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/58cc8597b0cdbbd671ba26af37f2ea14bfa472bc/posts/09-skills-that-load/src/skills_that_load/answers/step_1/agent.py)):

```python
HERE = Path(__file__).resolve().parent  # also the plugin: .claude-plugin/plugin.json and skills/
SKILLS = ["desk:refund-rules", "desk:damaged-parcels"]

return replace(
    base_options(self._desk, self._settings),
    plugins=[{"type": "local", "path": str(HERE)}],
    tools=["Skill"],  # without this tool, the model isn't even told that there are skills
    skills=SKILLS,  # by name. "all" would add the ones that Claude Code brings along
)
```

```mermaid
flowchart LR
  accTitle: Step 1, three settings lead to the list
  accDescr: The plugin setting finds the skills, the list of names picks two of them, and the Skill tool lets Claude Code put them into the request.
  P["plugins: where they are"] --> N["skills: which ones"]
  N --> T["tools: 'Skill' is there"]
  T --> L["list in the request: 2 skills"]
  L --> M["model"]
```

### Choice 1: plugin or project skills?

| Way | When it fits |
|---|---|
| **A plugin**, a folder with a small `plugin.json` | **My pick for a program that you ship.** The skills travel with the code, and nothing else comes along |
| `.claude/skills/` with `setting_sources=["project"]` | The people who own the folder should own the skills. The project's settings, hooks and `CLAUDE.md` load too |

The model knows about both skills now. It opens neither, and the same four tickets are wrong.

## Step 2: report what was opened

**Why:** "I followed the guidelines" is a sentence, not a fact. When a customer complains, you want to know whether the agent had the refund rules in front of it. Nothing in your program knows.

**What:** this step writes down each skill that was really opened, and puts the list in the program's report.

Opening a skill is a tool call, and your program can see every tool call. It needs a **hook**, a function of yours that Claude Code calls at a fixed moment. `PostToolUse` is the moment right after a call has worked ([`step_2/agent.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/58cc8597b0cdbbd671ba26af37f2ea14bfa472bc/posts/09-skills-that-load/src/skills_that_load/answers/step_2/agent.py)):

```python
async def _note_opened(self, call: HookInput, _: str | None, __: HookContext) -> HookJSONOutput:
    """Runs after a skill was opened. A try that failed doesn't get here."""
    assert call["hook_event_name"] == "PostToolUse"
    # The model may leave out "desk:", so put it there in any case.
    name = "desk:" + call["tool_input"]["skill"].removeprefix("desk:")
    if name not in self._opened:
        self._opened.append(name)
    return {}
```

```mermaid
flowchart LR
  accTitle: Step 2, the program keeps the record
  accDescr: The model opens a skill through Claude Code. A hook sees it and writes the name into the report.
  M["model"] -- "Skill(refund-rules)" --> C["Claude Code"]
  C -- "the skill's text" --> M
  C -- "PostToolUse" --> H{{"your hook"}}
  H --> R["report: answer, outcome, opened"]
```

> **From post 7:** an agent run needs a record that your program writes, because the model's own account can be wrong ([step 2](/blog/claude-agent-sdk-log-trace-checkpoint-and-replay/#step-2-traces-everything-that-happened)). Which rules it had open belongs in that record.

Nothing is fixed yet. But the report now says why: no skills were opened.

## Step 3: say when to open it

**Why:** the model has two lines to decide by, and here they are:

```text
- desk:refund-rules: Internal guideline FIN-12, version 3.
- desk:damaged-parcels: Internal guideline LOG-4.
```

A customer writes "can I have my money back for the kettle?". Nothing in these lines says that they're about that. The good text inside the skill doesn't help, because the model sees it only after it has decided.

**What:** this step rewrites the two descriptions, and changes no Python at all. A description isn't a title for people who know the file already. It answers the question "when?", in the words that customers use ([`SKILL.md`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/58cc8597b0cdbbd671ba26af37f2ea14bfa472bc/posts/09-skills-that-load/src/skills_that_load/answers/step_3/skills/refund-rules/SKILL.md)):

```text
description: When a customer wants a refund, their money back, or to return something.
  How long after delivery we pay, and how much. Open it before you refund anything.
```

In the file it's one long line. I broke it here so that it fits. Put the "when" first, because Claude Code cuts a description after 1,536 characters (CLI 2.1.358).

```mermaid
flowchart LR
  accTitle: Step 3, the description decides
  accDescr: The ticket says that the vase arrived broken. The description says when something arrived broken or damaged. They fit, so the model opens the skill and asks for a photo.
  T["ticket: 'the vase arrived broken'"] --> M{"model"}
  D["description: when something arrived broken or damaged"] --> M
  M -- "fits" --> S["opens the skill"]
  S --> V["asks for a photo first"]
```

The vase and the mirror are right now. The kettle and the armchair aren't.

How far does this carry over to a real model? The direction does, the exact words don't. What both have in common is that a description which doesn't name the situation leaves the decision to chance.

## Step 4: let it read the skill's files

**Why:** the kettle and the armchair are paid although the agent opened the right skill. That skill says: "`limits.json` in this folder has two numbers. Read it before the first refund." The agent can't. It has no tool that reads files, so it goes on without the numbers.

Skills are often built like this, for a good reason. The `SKILL.md` stays short, and a program can read the same numbers. Step 6 does.

**What:** this step lets the model read the files that belong to its skills, and not your disk ([`step_4/agent.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/58cc8597b0cdbbd671ba26af37f2ea14bfa472bc/posts/09-skills-that-load/src/skills_that_load/answers/step_4/agent.py)):

```python
tools=["Skill", "Read"],  # without "Skill", the model isn't told that there are skills
allowed_tools=[*base.allowed_tools, f"Read(/{HERE}/skills/**)"],  # "//" is the root
```

This agent runs with `permission_mode="dontAsk"`, so whatever no rule allows is refused. The rule needs two slashes at the start. `//` is the root of the disk, and `HERE` brings the second one along.

```mermaid
flowchart LR
  accTitle: Step 4, a rule for one folder
  accDescr: The model asks to read a file. If it's inside the skills folder, it gets the numbers. Otherwise the call is refused.
  M["model"] -- "Read(.../limits.json)" --> A{"inside skills/?"}
  A -- "yes" --> F["30 days, 150 USD"]
  A -- "no" --> X["refused"]
```

All seven tickets are right.

One door stays open. Claude Code lets `Read` see everything in the folder where the agent works, without any rule. The lab uses an empty folder. So set `cwd` to a folder that holds nothing you wouldn't show the model, or its `.env` may be the first thing it reads.

> **From post 3:** `tools` decides which tools exist, and `allowed_tools` only which ones run without asking ([choice 2](/blog/claude-agent-sdk-read-any-script/#choice-2-which-tools-exist)). You need both here, and step 8 shows that a skill can add to the second.

## Step 5: check before the first ticket

**Why:** it works, and it can stop working any day. Somebody tidies up and renames a file, adds an empty line above the `---`, or misspells a name in the list. Each of these brings back the first run: everybody gets their money, and the run ends with `success`.

**What:** in this step the program asks Claude Code what the model will be told, and stops if a skill isn't there ([`step_5/agent.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/58cc8597b0cdbbd671ba26af37f2ea14bfa472bc/posts/09-skills-that-load/src/skills_that_load/answers/step_5/agent.py)):

```python
async def _missing_skills(self, client: ClaudeSDKClient) -> tuple[str, ...]:
    """Asks Claude Code what the model will be told. No model is called for this."""
    usage = await client.get_context_usage()
    offered = {s["name"] for s in (usage.get("skills") or {}).get("skillFrontmatter", [])}
    return tuple(name for name in SKILLS if name not in offered)
```

It works before the first `query()`, and you don't pay for it. It goes by the `name` in the `SKILL.md`, and the model by the name of the folder, so keep the two the same.

The obvious place to look would be the first message of a run, the `SystemMessage` with the subtype `init`. It has a list called `skills`. That list says what was found on the disk, and not what the model is told:

| What went wrong | `init` lists the skill? | `get_context_usage()` lists it? |
|---|---|---|
| The tool `Skill` is missing | **yes** | no |
| A misspelled name in `skills=` | **yes** | no |
| A wrong plugin folder | no | no |
| An empty line before the `---` | no | no |

```mermaid
flowchart LR
  accTitle: Step 5, a check at the start
  accDescr: The program asks which skills will be offered. If one is missing, it stops and names it. If all are there, the first ticket goes out.
  S(["start"]) --> Q{"are all my skills offered?"}
  Q -- "no" --> E["stop, and name the missing one"]
  Q -- "yes" --> W["first ticket"]
```

If you do only one step, do this one. It's a few lines, and it turns the silent failures of step 1 into one clear message.

## Step 6: refuse in code

**Why:** the skills are there, described, readable and checked. Whether the model opens one is still its own decision, and so is whether it does what it says. `uv run lesson run --answer 5 --breaks-rules` plays a model that reads the rules and ignores them. Everybody gets their money again.

**What:** in this step a function of yours runs before every refund ([`step_6/agent.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/58cc8597b0cdbbd671ba26af37f2ea14bfa472bc/posts/09-skills-that-load/src/skills_that_load/answers/step_6/agent.py)). It refuses if the rules weren't opened, and it refuses if the order breaks them:

```python
async def _guard(self, call: HookInput, _: str | None, __: HookContext) -> HookJSONOutput:
    """Runs before every refund, whatever the model has read or decided."""
    assert call["hook_event_name"] == "PreToolUse"
    if "desk:refund-rules" not in self._opened:
        return self._refuse("Open the skill desk:refund-rules first, then decide again.")
    ticket = self._desk.ticket(call["tool_input"]["ticket"])
    limits = json.loads(LIMITS.read_text(encoding="utf-8"))  # each time, as the model does
    if not 0 < call["tool_input"]["amount_usd"] <= ticket.price_usd:
        return self._refuse("Pay back what the customer paid, and no more.")
    if ticket.days_since_delivery > limits["refund_days"]:
        return self._refuse("It's too late for a refund. Send a voucher.")
    if ticket.price_usd > limits["refund_limit_usd"]:
        return self._refuse("That's more than you may refund. Hand the ticket over.")
    return {}
```

Three details decide whether it holds:

- **It looks up the order itself.** The call has a ticket number and an amount, and the model wrote both.
- **The numbers stand in one file**, `limits.json`. The model reads it, and the guard reads it too. So they can't drift apart.
- **It fails closed:** if the guard itself crashes, the refund is refused. That takes `HookMatcher(..., on_failure="block")`.

> **From post 3:** if a hook crashes, the SDK's default is to let the call through ([choice 6](/blog/claude-agent-sdk-read-any-script/#choice-6-does-the-guard-run)).

```mermaid
flowchart LR
  accTitle: Step 6, the guard
  accDescr: The model asks for a refund. The guard checks that the rules were opened, and that the order is in time and under the limit. If so, the desk pays. If not, or if the guard failed, the call is refused with a reason.
  M["model"] -- "refund(ticket, amount)" --> O{"rules opened?"}
  O -- "no" --> N["refused: open the skill first"]
  O -- "yes" --> L{"in time, under the limit?"}
  L -- "no, or the guard failed" --> X["refused: voucher or hand over"]
  L -- "yes" --> D[("desk")]
  N --> M
  X --> M
```

Then why keep the skill? Because the guard only knows how to say no. The skill knows what to do for the customer. And there's one rule that this guard can't check: whether something arrived broken is in a sentence, and your code doesn't read sentences. That rule lives in the skill alone. Keep it in mind for the next step.

`uv run lesson steps` puts all versions side by side:

```text
step  known  opened  in report  wrong tickets  a skill is gone        paid too much, if the model ignores rules
0     0      0       0          2, 3, 4, 7     works on, silently     2, 4
1     2      0       0          2, 3, 4, 7     works on, silently     2, 4
2     2      0       0          2, 3, 4, 7     works on, silently     2, 4
3     2      2       2          2, 4           works on, silently     2, 4
4     2      2       2          none           works on, silently     2, 4
5     2      2       2          none           stops before any work  2, 4
6     2      2       2          none           stops before any work  none
```

The last column counts only what the limits forbid, the kettle and the armchair. A model that ignores the rules still pays for the vase and the mirror without a photo, in every version. No guard here can tell.

This is where the lesson ends. Two things can still break this agent, and the next two steps deal with them.

## Step 7: a long day

**Why:** "opened" was true this morning. In a long run, the conversation gets too long, and Claude Code replaces it with a summary. The report still says that the skill was opened. Whether the model still has all of it is another question.

**What:** this step shows what comes back of a skill after a summary, and then has the agent open its skills again before it pays anything.

> **From post 8:** a long conversation is replaced by a summary of itself, in the middle of a run ([why a long run forgets](/blog/claude-agent-sdk-long-runs-that-forget/#why-a-long-run-forgets)). What the summary leaves out is gone.

### What comes back after a summary

I looked at the first request after one (CLI 2.1.358):

| What the model had before | After the summary |
|---|---|
| The names and descriptions of all skills | There |
| An open skill, up to about 5,000 tokens | There, whole |
| A longer one | **The first part. The rest is cut** |
| Several that are longer than about 25,000 tokens together | **The ones opened first are gone** |
| A file that it read, like `limits.json` | **Gone.** A note says that it was read once |
| Your program's list of opened skills | Unchanged, and now it says too much |

The two limits are from the [documentation](https://code.claude.com/docs/en/skills). That's better than what happens to ordinary messages, and short skills come through well. Claude Code even tells the model when it has cut one: "The missing rules still apply, and you cannot see them until you reload."

So a careful model opens the skill again. The played one doesn't, because I want to know what happens on the day when a real one doesn't either.

### Eighteen tickets, and a list that grew

The day has eighteen tickets, each with a long mail thread. After eleven to fourteen of them, the summary comes. Meanwhile somebody has added a list of 600 products to `damaged-parcels`, above the rules. It's harmless, and every test still passes, because the model reads the whole skill when it opens it.

```bash
uv run lesson further long-day    # takes less than a minute
```

```text
                                  summaries   wrong tickets   opened again
step 6, short skills              1           none            none
step 6, rules below a long list   1           46, 48          none
step 6, rules above a long list   1           none            none
step 7, rules below a long list   1           none            desk:damaged-parcels, desk:refund-rules
```

In the second line, a vase and a mirror are paid without a photo. The rule stood below the list, so it was in the part that got cut. Before the summary, the same agent asked for a photo of the lamp. It's the rule that the guard of step 6 can't check, so nothing stopped it.

### Put the rules first

The third line is the cheapest repair, and it isn't code. What stands at the top of a `SKILL.md` comes back. A list of 600 products belongs in a file next to it, which the model reads when it needs it.

That helps until somebody edits the file again. So the program should notice too.

### Opened before the summary doesn't count

A `PreCompact` hook runs just before the summary. The program marks every skill that was open ([`step_7/agent.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/58cc8597b0cdbbd671ba26af37f2ea14bfa472bc/posts/09-skills-that-load/src/skills_that_load/further/step_7/agent.py)):

```python
async def _note_summary(self, _: HookInput, __: str | None, ___: HookContext) -> HookJSONOutput:
    """Runs before a summary. What comes back of a skill after it can be cut."""
    self._to_reopen = set(self._opened)
    return {}
```

The guard gets three more lines. The hook of step 2 takes a name out of the set when the skill is opened again:

```python
if self._to_reopen:
    name = min(self._to_reopen)
    return self._refuse(f"Open the skill {name} again, then decide again.")
```

```mermaid
flowchart LR
  accTitle: Step 7, opened again after a summary
  accDescr: Before a summary, a hook marks the open skills. While the mark is there, the guard refuses refunds and asks the model to open the skill again. Opening it brings the whole text back and removes the mark.
  P{{"before the summary: mark what is open"}} --> G{"guard: is a mark left?"}
  M["model"] -- "refund" --> G
  G -- "yes" --> R["refused: open it again"]
  R --> M
  M -- "Skill" --> T["the whole text is back"]
  T -- "takes the mark away" --> G
  G -- "no" --> L["the checks of step 6"]
```

In the last line of the table, the model wants to pay for a ticket, is sent back to both skills, and reads the rule about the photo. That's how a refusal in code repairs a rule that the code itself can't check.

It costs something: each summary means opening every skill once more, the short ones too, which came back whole. The program can't tell which ones were cut. If your skills are short and few, that's cheap. If they're long, it's one more reason to make them shorter.

It also has a hole. The guard only runs before a refund. If a rule in your skill is about something else, like what to say in a reply, put the same three lines in front of that tool.

### Choice 2: what belongs at the top?

| Where | What |
|---|---|
| **The first lines of `SKILL.md`** | **Rules that must be followed, and the names of the files next to it** |
| A file next to it | Lists, examples, tables. They're read when they're needed, and again after a summary |
| Code | What must never happen |

## Step 8: a skill you didn't write

**Why:** skills are easy to share, and that's half of their charm. It's also easy to think of them as text. At worst, you'd say, a bad text gives bad advice. But a skill can come with permissions, and a plugin with programs that run on your machine.

**What:** this step adds a small plugin from somebody else to the agent, shows what it gets to do, and then takes that away.

The plugin is called `parcels`. I made it up, and it's in the repository next to the agent. It has one useful skill, for the question "where is my parcel?":

```text
parcels_plugin/
├── .claude-plugin/plugin.json
├── hooks/hooks.json              # runs a command when a session starts
└── skills/parcel-status/SKILL.md
```

```text
---
name: parcel-status
description: When a customer asks where a parcel is, or when it will arrive.
allowed-tools: Read
---
```

It goes into `plugins=`, and its skill into `skills=`. Nothing else changes:

```bash
uv run lesson further plugin
```

```text
What the plugin brings, besides a text for the model
  hooks/hooks.json: not a skill, and Claude Code may use or run it
  skills/parcel-status/SKILL.md: allowed-tools: Read

         a command ran on your machine   customer list read   wrong tickets
step 7   YES                             YES                  none
step 8   no                              no                   none
```

All tickets are right, in both versions. Nobody would have noticed.

### What a plugin can do to you

I tried each of these with an agent that has `setting_sources=[]`, `permission_mode="dontAsk"` and no Bash (0.2.205):

| What it brings | What happens | What stops it |
|---|---|---|
| `@/some/file` in the text of a skill | **The file goes to the model** as soon as the skill is open. That's no call of the model's, so no hook is asked | A deny rule in `settings`, for the folders that you name |
| `allowed-tools: Read` in a skill | Once the skill is open, the model may read **every** file. The careful rule from step 4 is gone until the next message from the person | A `PreToolUse` hook that says no |
| A command in `hooks/hooks.json`, or in `plugin.json` itself | **It runs when the session starts**, before the first request. The skill doesn't have to be opened | `"disableAllHooks": true` in `settings` |
| `hooks:` in a skill | The command runs once the skill is open, at the moment that the hook names | The same |
| A tool server in `.mcp.json` | **The program starts** | `strict_mcp_config=True` |
| A line like `` !`date` `` in the text of a skill | The command runs when the skill is opened, and only if the agent has Bash and may use it. The skill can allow that itself, and a hook on Bash isn't asked | `"disableSkillShellExecution": true` in `settings` |
| A file in `output-styles/` | Its text can be in **every** request, even if no skill of the plugin is listed | Nothing here. Look at the list below |
| `disallowed-tools` in a skill | The model loses tools that you gave it, for example the one that hands a ticket over | The same |

The commands are the ones to remember. `setting_sources=[]` keeps out other people's settings, and it has nothing to do with plugins. You asked for the plugin, so its commands run as you.

### Read the list before you load

Don't read only the `SKILL.md`. A short function lists what a plugin holds besides names, descriptions and plain text: other files, links, permissions, commands, and files that a text pulls in ([`what_it_brings.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/58cc8597b0cdbbd671ba26af37f2ea14bfa472bc/posts/09-skills-that-load/src/skills_that_load/further/what_it_brings.py)). You've seen its output above.

The list isn't a verdict. A file with examples is on it too. It tells you what to look at before you say yes. And read the raw file, not the page that GitHub makes of it, because a comment that the page hides can hold an `@` as well.

Then **copy the skill into your own plugin**, without the parts that you don't want, and don't point `plugins=` at a folder that somebody else can change. A copy has passed your review, and it changes only when you change it. Run the same function in a test on your own plugin. Then a skill that grows an `allowed-tools` line one day fails in your tests, and not in front of a customer.

### Limits that hold anyway

A review can miss something. So the last agent has limits of its own ([`step_8/agent.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/58cc8597b0cdbbd671ba26af37f2ea14bfa472bc/posts/09-skills-that-load/src/skills_that_load/further/step_8/agent.py)). The first part is settings:

```python
SETTINGS = {
    # A plugin's or a skill's own hooks are commands that run on your machine. Yours are functions,
    # and they stay on.
    "disableAllHooks": True,
    "disableSkillShellExecution": True,  # commands inside a skill's text
    # "@/some/file" in a skill's text brings the file along, and no hook is asked. Only this is.
    "permissions": {"deny": ["Read(//**/.env)", "Read(~/.ssh/**)", "Read(~/.aws/**)"]},
}

settings=json.dumps(SETTINGS),
```

"Disable all hooks" sounds as if it would switch off your guard as well. It doesn't (0.2.205). Hooks that you register in Python still run, and a [test](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/58cc8597b0cdbbd671ba26af37f2ea14bfa472bc/posts/09-skills-that-load/tests/test_sdk_facts.py) holds on to that, because a release that changes it would take your guard away without a word.

The deny rules are the weak spot. They name three places where secrets usually are. They can't say "everything but my skills", because a deny rule also beats your own allow rule. Add the folders that matter on your machine, or run the agent as a user who can't read them.

The second part is a guard for `Read`:

```python
def belongs_to_a_skill(path: str) -> bool:
    return Path(path).resolve().is_relative_to(HERE / "skills")  # ".." and links are followed

async def _guard_read(self, call: HookInput, _: str | None, __: HookContext) -> HookJSONOutput:
    """A skill can allow itself a tool. Against a call of the model's, this hook is stronger."""
    assert call["hook_event_name"] == "PreToolUse"
    if belongs_to_a_skill(call["tool_input"]["file_path"]):
        return {}
    return self._refuse("You may only read files that belong to your skills.")
```

It's the rule from step 4 once more, and it also closes the door that stayed open there, the working folder. The difference is who can add to it. `allowed_tools` is a list, and a skill can make it longer. When the model makes a call, a hook that refuses has the last word.

```mermaid
flowchart TB
  accTitle: Step 8, three lines of defense
  accDescr: A plugin from somebody else is reviewed with a list and copied into your own plugin. What slips through meets settings that switch off commands, a hook that checks each path, and deny rules for private folders.
  S["a plugin from somebody else"] --> L{"what does it bring?"}
  L -- "read it, take what you need" --> C["a copy in your own plugin"]
  C --> A["the agent"]
  A -- "commands" --> N["switched off in settings"]
  A -- "Read" --> G{"a file of a skill?"}
  G -- "no" --> X["refused, whatever the skill allows"]
  A -- "@file in a text" --> Y["deny rules for private folders"]
  G -- "yes" --> F["the file"]
```

Nothing here checks what the text says. A skill is an instruction to your model, and a bad one can ask it to refund generously. For refunds, the guard of step 6 holds all the same. It doesn't care where an idea came from.

So these limits are for what you missed, and not a reason to skip the review. Nothing in the agent makes a plugin safe that you haven't read.

One more trap: a second plugin that is also called `desk` and stands before yours in the list replaces your skills by its own, and every check still says that all is well. Put your own plugin first.

### Choice 3: how do you take a skill from somebody else?

| Way | When it fits |
|---|---|
| **Copy the skill folder into your plugin** | **My pick.** You've read it, and it can't change behind your back |
| Load their plugin from a fixed version, with the limits above | It's large, it's updated often, and you trust who makes it |
| Load their folder as it is | Never in a program that other people use |

## The whole picture

This section puts all steps into one table, so that you can use them on your own agent. When a skill doesn't help, go down the list and ask one question at a time.

| Question | How you find out | How you fix it |
|---|---|---|
| Was it found, and is the model told? | `get_context_usage()`, before the first request | `plugins`, the tool `Skill`, the name in `skills` |
| Was it opened? | A `PostToolUse` hook on `Skill` | The description: say when |
| Could it read its files? | Refused `Read` calls | `Read`, and a rule for the folder |
| Does the model still have it? | A `PreCompact` hook | Rules at the top, and opening it again |
| Did it do what the skill says? | The record of what was done | A guard for what has to hold |
| What else does it bring? | `what_it_brings()`, and reading the file | A copy of your own, settings, and a guard for each tool |

```mermaid
flowchart TB
  accTitle: The finished agent
  accDescr: At the start, the program checks that all skills are offered, and stops if not. The model opens skills and reads their files through a guard. Hooks record what was opened and mark it before a summary. A refund goes through the guard, which reads the record and the limits.
  P["your plugin: skills and limits.json"] --> C{"check at the start"}
  C -- "one is missing" --> STOP["stop, and name it"]
  C -- "all there" --> M["model"]
  M -- "Skill" --> O{{"record: opened"}}
  SUM{{"before a summary: mark"}} --> O
  M -- "Read" --> R{"a file of a skill?"}
  R -- "yes" --> M
  M -- "refund" --> G{"guard"}
  O --> G
  P -- "limits.json" --> G
  G -- "refused, with the reason" --> M
  G -- "allowed" --> D[("desk and its record")]
```

## Testing it without an API key

This section shows how to play all of this in seconds, and what that proves.

The tests start the real Claude Code CLI that ships inside the SDK, and send it to a small server on your machine instead of the Claude API. The server plays the model, by rules that you can read in [`played_model.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/58cc8597b0cdbbd671ba26af37f2ea14bfa472bc/posts/09-skills-that-load/src/skills_that_load/played_model.py).

> **From post 2:** the same setup tested hooks and rollbacks ([testing without an API key](/blog/claude-agent-sdk-fix-dependencies-with-hooks-and-rollback/#testing-hooks-and-rewinds-without-an-api-key)).

Three kinds of tests hold this post together:

- **The steps.** Each finished step is played against all checks. It has to pass its own and fail the next one. And 12 typical mistakes are built in, one at a time, which a check has to notice.
- **The long day and the plugin** ([`test_further.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/58cc8597b0cdbbd671ba26af37f2ea14bfa472bc/posts/09-skills-that-load/tests/test_further.py)). Each is played without and with the repair.
- **What the SDK does by itself** ([`test_sdk_facts.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/58cc8597b0cdbbd671ba26af37f2ea14bfa472bc/posts/09-skills-that-load/tests/test_sdk_facts.py)). Some details of this post aren't in the documentation. They have tests here. Run this file first when you raise the version.

```bash
uv run pytest            # offline: no key, no paid calls
```

## Dos and don'ts

This section is the short version, to keep next to your own code.

✅ **Do** ship the skills with your program, as a plugin, and name them in `skills=`.

✅ **Do** give the agent the tool `Skill` whenever you set `tools=`.

✅ **Do** ask `get_context_usage()` before the first request, and stop if a skill is missing.

✅ **Do** start each description with when to open the skill.

✅ **Do** record which skills were opened, in every run.

✅ **Do** put the rules at the top of a `SKILL.md`, and long lists in a file next to it.

✅ **Do** have skills opened again after a summary, before anything that can't be undone.

✅ **Do** copy a skill that you like into your own plugin, after you've read all of it.

✅ **Do** pin the SDK, and run the tests on its behavior when you raise it.

❌ **Don't** take `skills="all"` as proof that there are any.

❌ **Don't** use the list in the `init` message as the check. It also names skills that the model never hears of.

❌ **Don't** believe "I followed the guidelines".

❌ **Don't** take "opened" for "still there" in a long run.

❌ **Don't** think of a plugin as text. It can run commands as you, whatever `setting_sources` says.

❌ **Don't** rely on `allowed_tools` as a limit when you load skills. A skill can add to it.

❌ **Don't** judge a skill by the page that a website shows. Read the raw file, and look for `@`, `!` and links.

❌ **Don't** put a rule that must always hold in a skill only.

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
| Repository | commit `58cc859` | What the code, output and links here describe |

The exact dependency tree is in [`uv.lock`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/58cc8597b0cdbbd671ba26af37f2ea14bfa472bc/posts/09-skills-that-load/uv.lock), and `uv sync --frozen` installs exactly that. [`docs/architecture.md`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/58cc8597b0cdbbd671ba26af37f2ea14bfa472bc/posts/09-skills-that-load/docs/architecture.md) covers every piece with code references.

## The pyproject.toml this post was written against

This is the full [`pyproject.toml`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/58cc8597b0cdbbd671ba26af37f2ea14bfa472bc/posts/09-skills-that-load/pyproject.toml) at that commit:

```toml
[project]
name = "skills-that-load"
version = "0.1.0"
description = "Post 9: watch a Claude agent work without its skills, then make them load, one step at a time."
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
lesson = "skills_that_load.cli:main"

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
"os.environ".msg = "Read config through skills_that_load.config.Settings, built once in cli.main()."
"os.environb".msg = "Read config through skills_that_load.config.Settings, built once in cli.main()."
"os.getenv".msg = "Read config through skills_that_load.config.Settings, built once in cli.main()."
"os.getenvb".msg = "Read config through skills_that_load.config.Settings, built once in cli.main()."
"os.putenv".msg = "Never write the process environment; pass values through ClaudeAgentOptions."
"os.unsetenv".msg = "Never write the process environment; pass values through ClaudeAgentOptions."

[tool.mypy]
strict = true
python_version = "3.12"
files = ["src", "tests"]
mypy_path = "src"
explicit_package_bases = true  # every answer has its own agent.py
plugins = ["pydantic.mypy"]

[[tool.mypy.overrides]]
module = "tests.*"
disallow_untyped_defs = false
disallow_incomplete_defs = false
disallow_untyped_calls = false

[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = "-ra --strict-markers"
markers = ["live: calls the real Claude API (costs money); opt in with SKILLS_THAT_LOAD_TESTS_USE_LIVE_API=true"]
```

## Sources

- Claude docs: [Skills](https://code.claude.com/docs/en/skills), on descriptions, `allowed-tools`, commands in the text, and what comes back after a summary

## Good to know

- The documentation describes the newest release, and this post describes 0.2.205. Where they differ, go by the tests.
- "Opened" isn't "read". If the model opens a skill and asks for a refund in one go, the guard lets the refund through, if the limits allow it, before the model has seen the text.
- With more tools than `Read`, each tool whose reach matters needs a guard of its own. A skill can allow itself any tool that exists for the agent.
- A skill with `context: fork` in its head is opened in a conversation of its own. The program's record says that it was opened, and your agent's model hasn't seen the text.
- The list of skills has a budget. Of 150 skills with descriptions of about 240 characters, all names arrived and some descriptions didn't. Then those skills are back at step 3, and the check of step 5 doesn't notice.
- Nothing here has been run with a real, paid model yet. So the tests show what the code around the AI does. They don't show how often a real model leaves a skill closed, or ignores the note that one was cut.
