---
# When new Agent SDK work goes live, add it here: README.md, "Keep the Agent SDK index current".
title: "Claude Agent SDK in Python: an index of everything I've built, and why"
description: An AI agent can report success and be wrong, or read what it shouldn't. This index lists every post and project in which I use the Claude Agent SDK to deal with that, sorted by problem and by topic.
pubDate: 2027-01-02
isDateHidden: true
isPinned: true
topic: building-agents
tags: [claude-agent-sdk, mcp]
---

**Why this page exists:** an AI agent is a program in which an AI model decides what to do next, and uses tools to do it. That makes it useful, and hard to trust. An agent can report success when nothing got done. It can open a file full of passwords, mix up two customers, or go round in circles until the money is gone. Good instructions make that less likely. They can't rule it out. For that you need ordinary code around the AI that checks what it does.

**What it is:** the index to my work on that problem. Everything here is built in Python with the Claude Agent SDK, Anthropic's toolkit for building agents. Each entry starts with why it matters and then says what I built. You can look things up by the problem you have, by post or by topic.

**Where it stands:** all the code is public under the MIT license, with exact versions. Automated tests use a scripted stand-in for the AI model, a small program that plays the AI's part. Projects that aren't finished are marked **in progress**.

**Which version:** the SDK changes from release to release, so each post and project shows the one that it was built with. What an option does is described for that version.

The rest of this post is for developers.

---

## Contents

- [Start with your problem](#start-with-your-problem)
- [How the pieces build on each other](#how-the-pieces-build-on-each-other)
- [The posts, in order](#the-posts-in-order)
  - [Post 1: a first agent that only reads](#post-1-a-first-agent-that-only-reads)
  - [Post 2: changes you can trust, or undo](#post-2-changes-you-can-trust-or-undo)
  - [Post 3: review an agent script you didn't write](#post-3-review-an-agent-script-you-didnt-write)
  - [Post 4: several agents, and results you can check](#post-4-several-agents-and-results-you-can-check)
  - [Post 5: one agent, many users](#post-5-one-agent-many-users)
  - [Post 6: why agents fail, and what code can stop](#post-6-why-agents-fail-and-what-code-can-stop)
  - [Post 7: find out what went wrong, and see it again](#post-7-find-out-what-went-wrong-and-see-it-again)
  - [Post 8: long runs that forget their rules](#post-8-long-runs-that-forget-their-rules)
  - [Post 9: skills that really load](#post-9-skills-that-really-load)
- [The projects](#the-projects)
  - [Credit agreement agent (in progress)](#credit-agreement-agent-in-progress)
  - [Loan amendment agent (in progress)](#loan-amendment-agent-in-progress)
  - [Related: the same loop, written by hand](#related-the-same-loop-written-by-hand)
- [The index by topic](#the-index-by-topic)
  - [Did the run work?](#did-the-run-work)
  - [Which tools exist?](#which-tools-exist)
  - [Giving the agent your own tools](#giving-the-agent-your-own-tools)
  - [Giving the agent your guidelines](#giving-the-agent-your-guidelines)
  - [Who says yes?](#who-says-yes)
  - [Hooks: rules the agent can't skip](#hooks-rules-the-agent-cant-skip)
  - [What a run loads, and whose words it reads](#what-a-run-loads-and-whose-words-it-reads)
  - [Answers a program can use](#answers-a-program-can-use)
  - [Several agents](#several-agents)
  - [Conversations and users](#conversations-and-users)
  - [Limits on turns and money](#limits-on-turns-and-money)
  - [Undoing work, and surviving a crash](#undoing-work-and-surviving-a-crash)
  - [Conversations longer than the model's memory](#conversations-longer-than-the-models-memory)
  - [People who decide](#people-who-decide)
  - [Seeing what happened, and playing it again](#seeing-what-happened-and-playing-it-again)
  - [Testing without a model](#testing-without-a-model)
- [Coming next](#coming-next)
- [Dos and don'ts](#dos-and-donts)
- [Versions](#versions)
- [Good to know](#good-to-know)

## Start with your problem

Most people arrive with something that went wrong, and not with the name of an SDK option. Find the line that sounds like yours.

| What you're facing | Read this first |
|---|---|
| I've never built an agent with this SDK | [Post 1](/blog/claude-agent-sdk-walkthrough/) |
| My agent says it's done, and nothing was written | [Post 3, choice 1](/blog/claude-agent-sdk-read-any-script/#choice-1-did-it-work) |
| I have to review somebody else's agent code | [Post 3](/blog/claude-agent-sdk-read-any-script/), and its [checklist](/blog/claude-agent-sdk-read-any-script/#the-checklist) |
| The agent still has a tool that I thought I'd taken away | [Post 3, choice 2](/blog/claude-agent-sdk-read-any-script/#choice-2-which-tools-exist) |
| My `.env` file reached the model | [Post 3, choice 5](/blog/claude-agent-sdk-read-any-script/#choice-5-whose-words-are-these) and [choice 6](/blog/claude-agent-sdk-read-any-script/#choice-6-does-the-guard-run) |
| My hook never runs | [Post 3, choice 6](/blog/claude-agent-sdk-read-any-script/#choice-6-does-the-guard-run) |
| The agent should change files, and I want to be able to undo it | [Post 2, step 4](/blog/claude-agent-sdk-fix-dependencies-with-hooks-and-rollback/#step-4-the-program-decides-and-can-undo-everything) |
| The agent claims the tests pass, and they don't | [Post 6, step 3](/blog/why-ai-agents-fail-and-how-to-stop-it-in-code/#step-3-a-record-instead-of-a-claim) |
| It repeats the same step until the limit | [Post 6, step 4](/blog/why-ai-agents-fail-and-how-to-stop-it-in-code/#step-4-loops-and-endings) |
| It guesses when it should ask | [Post 6, step 5](/blog/why-ai-agents-fail-and-how-to-stop-it-in-code/#step-5-asking-instead-of-guessing) |
| A subagent fails, and the lead agent carries on as if nothing had happened | [Post 4, step 3](/blog/claude-agent-sdk-supervisor-subagents-and-pydantic-contracts/#step-3-failures-are-data-too) |
| One user sees another user's conversation | Post 5, [step 2](/blog/claude-agent-sdk-serve-many-users-with-fastapi/#step-2-remembering), [step 3](/blog/claude-agent-sdk-serve-many-users-with-fastapi/#step-3-whose-conversation-is-it) and [the trap in step 5](/blog/claude-agent-sdk-serve-many-users-with-fastapi/#the-store-isnt-the-last-word) |
| I need a spending limit for each user | [Post 5, step 7](/blog/claude-agent-sdk-serve-many-users-with-fastapi/#step-7-limits-per-user) |
| My runs go wrong in ways that I can't make happen again | Post 7, [step 4](/blog/claude-agent-sdk-log-trace-checkpoint-and-replay/#step-4-recordings-the-models-answers) and [step 5](/blog/claude-agent-sdk-log-trace-checkpoint-and-replay/#step-5-replay-the-same-run-again) |
| In a long run, my agent forgot a rule that I gave it | [Post 8](/blog/claude-agent-sdk-long-runs-that-forget/), which opens with a one-minute video |
| My process restarted, and the agent lost what the user had said | [Post 8, step 7](/blog/claude-agent-sdk-long-runs-that-forget/#step-7-survive-a-restart) |
| My agent has guidelines, and it doesn't follow them | [Post 9](/blog/claude-agent-sdk-skills-that-really-load/), which opens with a one-minute video |
| Somebody offers me a skill or a plugin, and I don't know what it can do | [Post 9, step 8](/blog/claude-agent-sdk-skills-that-really-load/#step-8-a-skill-you-didnt-write) |
| I want to test my agent without paying for a model | [Post 2, testing](/blog/claude-agent-sdk-fix-dependencies-with-hooks-and-rollback/#testing-hooks-and-rewinds-without-an-api-key) |

## How the pieces build on each other

You don't have to read everything in order, and it helps to know what leans on what. An arrow goes from a post to a later post or project that builds on its ideas or its code. Only the strongest links are drawn.

```mermaid
flowchart TB
  accTitle: How the posts and projects build on each other
  accDescr: Post 1 leads to posts 2, 3, 4 and 5. Posts 2 and 4 lead to post 6, post 4 also leads to post 5, and posts 2 and 6 lead to post 7. Posts 5 and 6 lead to post 8. Posts 3, 6 and 8 lead to post 9. The loan agent reuses code from posts 5 and 7. The credit agreement agent stands on its own.
  P1["Post 1: a first agent that only reads"]
  P2["Post 2: edits, checked and undone"]
  P3["Post 3: review any agent script"]
  P4["Post 4: a team of agents"]
  P5["Post 5: many users"]
  P6["Post 6: why agents fail, and what stops it"]
  P7["Post 7: record and replay a run"]
  P8["Post 8: long runs that forget"]
  P9["Post 9: skills that really load"]
  L["Loan agent (in progress)"]
  C["Credit agreement agent (in progress)"]
  P1 --> P2
  P1 --> P3
  P1 --> P4
  P1 --> P5
  P4 --> P5
  P2 --> P6
  P4 --> P6
  P2 --> P7
  P6 --> P7
  P5 --> P8
  P6 --> P8
  P3 --> P9
  P6 --> P9
  P8 --> P9
  P5 --> L
  P7 --> L
```

If you're new to the SDK, read post 1 and then post 3. Post 1 shows an agent built with the right choices, and post 3 shows what the wrong ones look like.

## The posts, in order

One example runs through the first seven posts, because a new idea is easier to see in a program you already know. It's `dep-doctor`, an agent that looks after the outdated libraries of a Python project. Posts 8 and 9 each start a new one, because `dep-doctor` can't show their problems: its jobs are short, and it has no guidelines to follow. Each post starts from a problem the last ones left open. The code is in [claude-agent-sdk-walkthrough](https://github.com/seanreed1111/claude-agent-sdk-walkthrough), one folder per post.

### Post 1: a first agent that only reads

*SDK: `claude-agent-sdk` 0.2.200*

**Why:** projects go on using old libraries with known security problems, because checking each one by hand is slow. An agent can do the checking, as long as it can't read your secrets on the way and its answer is more than a nice paragraph.

**What:** [Build a real agent with the Claude Agent SDK for Python, step by step](/blog/claude-agent-sdk-walkthrough/) grows one agent in five parts: a first run, file tools behind a permission check, a tool of its own, a separate tool server, and a report that a program can check.

### Post 2: changes you can trust, or undo

*SDK: `claude-agent-sdk` 0.2.200*

**Why:** a report doesn't fix anything. But once an agent can edit files, a wrong edit does damage, and its own word that everything works isn't proof.

**What:** [Let a Claude agent fix your dependencies, and undo it when the tests fail](/blog/claude-agent-sdk-fix-dependencies-with-hooks-and-rollback/) checks each edit against a plan before it happens and runs the project's tests when the agent wants to finish. The program then keeps the result or puts everything back.

### Post 3: review an agent script you didn't write

*SDK: `claude-agent-sdk` 0.2.200*

**Why:** one harmless-looking line of setup can leave an agent with a shell it shouldn't have, or send a password file to the model. Nothing raises an error, so it gets through review.

**What:** [Read any Claude Agent SDK script: the choices that decide what your agent really does](/blog/claude-agent-sdk-read-any-script/) takes a flawed script and repairs it with seven questions you can ask about any agent.

### Post 4: several agents, and results you can check

*SDK: `claude-agent-sdk` 0.2.200*

**Why:** splitting a job between agents is easy. But by default they pass each other plain text, nothing checks it, and a made-up finding looks just like a real one.

**What:** [Lead a team of Claude subagents with contracts they can't ignore](/blog/claude-agent-sdk-supervisor-subagents-and-pydantic-contracts/) has one agent lead three specialists. Every hand-off is a typed form that code checks, and a specialist that fails has to say why.

### Post 5: one agent, many users

*SDK: `claude-agent-sdk` 0.2.200*

**Why:** an agent that works on your laptop has one user. Behind a web address, conversations can swap owners, two quick messages can wipe each other out, and one person can spend everybody's budget.

**What:** [Serve a Claude agent to many users with FastAPI, without mixing them up](/blog/claude-agent-sdk-serve-many-users-with-fastapi/) builds a web service with private, saved conversations, one answer at a time in each, and a spending limit per user. Its login is a stand-in that you'd replace with your own.

### Post 6: why agents fail, and what code can stop

*SDK: `claude-agent-sdk` 0.2.200*

**Why:** many failures never show up as errors. The agent says that the work is finished, and somebody finds out later that it isn't.

**What:** [Why AI agents fail, and the failures you can stop in code](/blog/why-ai-agents-fail-and-how-to-stop-it-in-code/) goes through the research, then makes one agent fail in ten typical ways and stops each with code that keeps its own record of the job.

### Post 7: find out what went wrong, and see it again

*SDK: `claude-agent-sdk` 0.2.200*

**Why:** you can't fix what you can't see twice. Run an agent again and it may do something else, so the mistake is gone when you go looking for it.

**What:** [Log, trace, checkpoint and replay a Claude agent run in Python](/blog/claude-agent-sdk-log-trace-checkpoint-and-replay/) records a run, plays it again without calling a model, and keeps the recording as a test.

### Post 8: long runs that forget their rules

*SDK: `claude-agent-sdk` 0.2.205*

**Why:** in a long job, the conversation is replaced by a summary of itself. If the summary leaves out your most important rule, the agent breaks it and reports success. A short demo never shows this.

**What:** [Long runs that forget: keep a Claude agent's rules where no summary can lose them](/blog/claude-agent-sdk-long-runs-that-forget/) lets an agent delete folders under legal hold, and then finds a safe place for each thing that it has to know: the rules, what the person said, and what is done. It also survives a restart, and more notes than a hook can put back. It opens with a short video, and steps 1 to 6 are a [lesson that you can work through](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/8ff5d38935a80f83896e64693d1eecaa43fb9df2/posts/08-long-runs/docs/lesson-long-runs-that-forget.md), with a free check after each step.

### Post 9: skills that really load

*SDK: `claude-agent-sdk` 0.2.205*

**Why:** a skill is a guideline that an agent opens when it needs it. If it's never found, or never opened, nothing fails. The agent decides without your rules, and says that it followed them.

**What:** [Skills that really load: make a Claude agent open its guidelines, and prove it](/blog/claude-agent-sdk-skills-that-really-load/) repairs a help desk agent that pays back money against the shop's rules. It checks that the skills are there before the first ticket, records which ones were opened, and refuses a refund that breaks a limit. Then it has the agent open them again after a summary, and shows what a plugin from somebody else can do on your machine. It opens with a short video, and steps 1 to 6 are a [lesson that you can work through](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/58cc8597b0cdbbd671ba26af37f2ea14bfa472bc/posts/09-skills-that-load/docs/lesson-skills-that-really-load.md), with a free check after each step.

## The projects

A teaching example stays small on purpose. These projects take the same ideas to harder jobs, where the documents are long, a crash in the middle mustn't lose the work, or a person has to answer for the result.

### Credit agreement agent (in progress)

*SDK: `claude-agent-sdk` 0.2.204*

**Why:** a loan agreement can be amended many times, and the answer to "what is the maturity date?" depends on which filing you open. A search that looks once can find an old version, and has no way to notice.

**What:** [agentic-credit-rag](https://github.com/seanreed1111/agentic-credit-rag) lets an agent search the filings again and again, within a limit on turns and money. It has one tool and nothing else. A citation to a passage that it never read is dropped. So far it has been tested against a scripted stand-in for Claude, and there are no scores yet.

### Loan amendment agent (in progress)

*SDK: `claude-agent-sdk` 0.2.205*

**Why:** reading loan amendments takes long enough that a machine will fail in the middle of it, and a wrong change means charging the wrong interest. So the job has to survive a crash, and a named person has to approve every change.

**What:** [durable-loan-agent-mcp-hitl](https://github.com/seanreed1111/durable-loan-agent-mcp-hitl) has an agent read filings and propose changes, which a second person approves or rejects on a web page. A killed worker's job is picked up by another one. A script plays the model and the loans are invented, so it shows the plumbing and the controls, and not how well a model reads.

### Related: the same loop, written by hand

*SDK: none. It uses the plain `anthropic` package, 2.25.0*

**Why:** the SDK gives you a finished agent loop. If you've never seen inside one, it's hard to tell what the SDK does for you.

**What:** [Build agentic RAG one tool at a time](/blog/agentic-rag-step-by-step/) writes the loop out in Python and adds eight tools, each of which fixes a failure you can see. **It doesn't use the Agent SDK.** Its code is in [agentic-rag-step-by-step](https://github.com/seanreed1111/agentic-rag-step-by-step).

## The index by topic

This part is for looking things up. Each topic says why you'd care, and then which piece of the SDK does what and where I use it. "Credit agent" and "loan agent" link to the code of the two projects above.

A row describes the SDK version of what it links to. For posts 1 to 7 that's 0.2.200. Links to posts 8 and 9 and to the projects show theirs, because they use later ones.

### Did the run work?

**Why:** in this SDK, `success` means that the loop ended, and not that the job got done. A rejected API key is reported with the same word. If you read the ending wrong, nothing else you check can help.

| Piece | What it's for | Where |
|---|---|---|
| `query()` | One prompt, one run | [Post 1, part 1](/blog/claude-agent-sdk-walkthrough/#part-1-a-first-agent-with-query-and-claudesdkclient) |
| `ClaudeSDKClient` | A conversation, or a program that has to step in during the run | [Post 1, part 1](/blog/claude-agent-sdk-walkthrough/#part-1-a-first-agent-with-query-and-claudesdkclient), [post 2, step 4](/blog/claude-agent-sdk-fix-dependencies-with-hooks-and-rollback/#step-4-the-program-decides-and-can-undo-everything) |
| Message stream | Seeing each step as it happens | [Post 1, part 1](/blog/claude-agent-sdk-walkthrough/#part-1-a-first-agent-with-query-and-claudesdkclient) |
| `is_error`, `permission_denials` | Telling a finished run from a finished job | [Post 3, choice 1](/blog/claude-agent-sdk-read-any-script/#choice-1-did-it-work) |
| `ResultError` | The exception that `query()` raises after a failed run. `ClaudeSDKClient` doesn't raise it, except when `resume` finds no session ([post 8, step 7](/blog/claude-agent-sdk-long-runs-that-forget/#if-the-session-isnt-there), 0.2.205) | [Post 1, part 1](/blog/claude-agent-sdk-walkthrough/#part-1-a-first-agent-with-query-and-claudesdkclient), [post 2, step 4](/blog/claude-agent-sdk-fix-dependencies-with-hooks-and-rollback/#step-4-the-program-decides-and-can-undo-everything) |
| A closed list of endings | Telling the caller why there's no answer | [Post 5, choice 1](/blog/claude-agent-sdk-serve-many-users-with-fastapi/#choice-1-what-does-a-failed-run-look-like-from-outside), [credit agent](https://github.com/seanreed1111/agentic-credit-rag/blob/a4a55cdfd37f6e7936367f56fcdc15c5db39122d/src/agentic_credit_rag/agent.py) (0.2.204) |

### Which tools exist?

**Why:** an agent can't misuse a tool that it doesn't have. The trap is that the option which looks like a limit, `allowed_tools`, takes nothing away.

| Piece | What it's for | Where |
|---|---|---|
| `tools` | The built-in tools that exist for this agent | [Post 3, choice 2](/blog/claude-agent-sdk-read-any-script/#choice-2-which-tools-exist) |
| `tools=[]` | No built-in tools at all, only your own | [Post 1, part 1](/blog/claude-agent-sdk-walkthrough/#part-1-a-first-agent-with-query-and-claudesdkclient), [credit agent](https://github.com/seanreed1111/agentic-credit-rag/blob/a4a55cdfd37f6e7936367f56fcdc15c5db39122d/src/agentic_credit_rag/options.py) (0.2.204) |
| `allowed_tools` | What may run without asking | [Post 1, part 1](/blog/claude-agent-sdk-walkthrough/#part-1-a-first-agent-with-query-and-claudesdkclient), [post 3, choice 2](/blog/claude-agent-sdk-read-any-script/#choice-2-which-tools-exist) |
| `disallowed_tools` | Taking a tool away, also one of an MCP server's | [Post 3, choice 2](/blog/claude-agent-sdk-read-any-script/#choice-2-which-tools-exist), [loan agent](https://github.com/seanreed1111/durable-loan-agent-mcp-hitl/blob/39041df719ade115cbf62c5a9028e5c9c85485b9/src/loan_desk/agent/options.py) (0.2.205) |
| The `init` message | Checking which tools the agent really got | [Post 3, choice 2](/blog/claude-agent-sdk-read-any-script/#choice-2-which-tools-exist) |

### Giving the agent your own tools

**Why:** a model's knowledge ends at its training cutoff, and it knows nothing about your systems. A tool gives it facts. It's also the place where you decide what it may ask for.

| Piece | What it's for | Where |
|---|---|---|
| `@tool`, `create_sdk_mcp_server` | A Python function as a tool, inside your own process | [Post 1, part 3](/blog/claude-agent-sdk-walkthrough/#part-3-a-custom-tool-as-an-in-process-mcp-server), [credit agent](https://github.com/seanreed1111/agentic-credit-rag/blob/a4a55cdfd37f6e7936367f56fcdc15c5db39122d/src/agentic_credit_rag/tools.py) (0.2.204) |
| `McpStdioServerConfig`, `McpHttpServerConfig` | Tools from a separate program | [Post 1, part 4](/blog/claude-agent-sdk-walkthrough/#part-4-an-external-mcp-server-over-stdio-or-http), [loan agent](https://github.com/seanreed1111/durable-loan-agent-mcp-hitl/blob/39041df719ade115cbf62c5a9028e5c9c85485b9/src/loan_desk/agent/options.py) (0.2.205) |
| `model_json_schema()` | Rules for a tool's input. A Pydantic class in its place becomes an empty schema | [Post 1, part 5](/blog/claude-agent-sdk-walkthrough/#part-5-validated-tool-inputs-and-a-structured-report) |
| `"is_error": True` | A failure that the model can read and react to | [Post 1, part 3](/blog/claude-agent-sdk-walkthrough/#part-3-a-custom-tool-as-an-in-process-mcp-server) |
| `readOnlyHint` | Letting calls that only read run side by side | [Post 4, step 5](/blog/claude-agent-sdk-supervisor-subagents-and-pydantic-contracts/#step-5-does-a-model-have-to-lead) |
| `maxResultSizeChars` | Keeping a large result in the conversation instead of in a file | [Credit agent](https://github.com/seanreed1111/agentic-credit-rag/blob/a4a55cdfd37f6e7936367f56fcdc15c5db39122d/src/agentic_credit_rag/tools.py) (0.2.204) |
| Server status in the `init` message | Noticing that a tool server didn't start, which is silent otherwise | [Post 1, part 4](/blog/claude-agent-sdk-walkthrough/#part-4-an-external-mcp-server-over-stdio-or-http) |
| Tool search | Loading tool definitions only when they're needed. The loan agent switches it off | [Post 1, part 3](/blog/claude-agent-sdk-walkthrough/#part-3-a-custom-tool-as-an-in-process-mcp-server), [loan agent](https://github.com/seanreed1111/durable-loan-agent-mcp-hitl/blob/39041df719ade115cbf62c5a9028e5c9c85485b9/src/loan_desk/agent/options.py) (0.2.205) |
| A tool for raw output | Handing text from outside to the model as data, and not as guidance | [Post 2, step 2](/blog/claude-agent-sdk-fix-dependencies-with-hooks-and-rollback/#step-2-quick-feedback-after-each-edit) |

### Giving the agent your guidelines

**Why:** rules that are always in the prompt cost money and attention in every request. Skills are only opened when they're needed, and each of the things that can go wrong on the way goes wrong in silence.

| Piece | What it's for | Where |
|---|---|---|
| `plugins`, `skills`, the tool `Skill` | Getting a skill to the model. All three have to be right, and a mistake raises no error | [Post 9, step 1](/blog/claude-agent-sdk-skills-that-really-load/#step-1-get-the-skills-to-the-model) (0.2.205) |
| `PostToolUse` on `Skill` | A record of which skills were really opened | [Post 9, step 2](/blog/claude-agent-sdk-skills-that-really-load/#step-2-report-what-was-opened) (0.2.205) |
| The `description` in `SKILL.md` | Telling the model when to open it | [Post 9, step 3](/blog/claude-agent-sdk-skills-that-really-load/#step-3-say-when-to-open-it) (0.2.205) |
| `Read(//folder/**)` in `allowed_tools` | Letting the model read the files of a skill. The folder where the agent works is readable without a rule | [Post 9, step 4](/blog/claude-agent-sdk-skills-that-really-load/#step-4-let-it-read-the-skills-files) (0.2.205) |
| `get_context_usage()` | Checking before the first request, without a model, that the skills are on offer | [Post 9, step 5](/blog/claude-agent-sdk-skills-that-really-load/#step-5-check-before-the-first-ticket) (0.2.205) |
| `skills=[]` | Keeping out skills that you didn't choose | [What a run loads](#what-a-run-loads-and-whose-words-it-reads), below |

### Who says yes?

**Why:** something has to approve what an agent does, and at night nobody is there. If neither the code nor a settings file answers, a call that needs approval is refused, and the run still ends as if all went well.

| Piece | What it's for | Where |
|---|---|---|
| The order of the checks | Knowing which one decides | [Post 1, part 2](/blog/claude-agent-sdk-walkthrough/#part-2-built-in-tools-behind-a-permission-gate) |
| `permission_mode` | The general rule for the whole run | [Post 3, choice 3](/blog/claude-agent-sdk-read-any-script/#choice-3-who-says-yes) |
| `"dontAsk"` with `allowed_tools` | A job that runs without anybody there | [Post 3, choice 3](/blog/claude-agent-sdk-read-any-script/#choice-3-who-says-yes), [credit agent](https://github.com/seanreed1111/agentic-credit-rag/blob/a4a55cdfd37f6e7936367f56fcdc15c5db39122d/src/agentic_credit_rag/options.py) (0.2.204) |
| `can_use_tool` | Your own code approves a call | [Post 1, part 2](/blog/claude-agent-sdk-walkthrough/#part-2-built-in-tools-behind-a-permission-gate), [post 2, step 1](/blog/claude-agent-sdk-fix-dependencies-with-hooks-and-rollback/#step-1-let-it-edit-one-checked-edit-at-a-time) |
| Deny rules, such as `Read(.env*)` | A second lock that has no code to crash | [Post 3, choice 6](/blog/claude-agent-sdk-read-any-script/#choice-6-does-the-guard-run) |

### Hooks: rules the agent can't skip

**Why:** a rule in the instructions is a request. A hook is your own code, called at a fixed moment, and it can refuse. But most mistakes in a hook are silent, and then the call goes through.

| Piece | What it's for | Where |
|---|---|---|
| `PreToolUse` | Refusing a call before it happens | [Post 1, part 2](/blog/claude-agent-sdk-walkthrough/#part-2-built-in-tools-behind-a-permission-gate), [post 3, choice 6](/blog/claude-agent-sdk-read-any-script/#choice-6-does-the-guard-run), [post 8, step 6](/blog/claude-agent-sdk-long-runs-that-forget/#step-6-refuse-in-code) and [post 9, step 6](/blog/claude-agent-sdk-skills-that-really-load/#step-6-refuse-in-code) (both 0.2.205) |
| `updatedInput` | Letting a call through with a different input | [Post 4, what goes in](/blog/claude-agent-sdk-supervisor-subagents-and-pydantic-contracts/#what-goes-in) |
| `PostToolUse` | Telling the model something after a call. It can't undo the call | [Post 2, step 2](/blog/claude-agent-sdk-fix-dependencies-with-hooks-and-rollback/#step-2-quick-feedback-after-each-edit) |
| `updatedToolOutput` | Replacing what the model reads after a call, such as a subagent's closing words with its checked report | [Post 4, what comes out](/blog/claude-agent-sdk-supervisor-subagents-and-pydantic-contracts/#what-comes-out) |
| `PostToolUseFailure` | Noticing a call that failed | [Post 4, the failure nobody reports](/blog/claude-agent-sdk-supervisor-subagents-and-pydantic-contracts/#the-failure-nobody-reports), [credit agent](https://github.com/seanreed1111/agentic-credit-rag/blob/a4a55cdfd37f6e7936367f56fcdc15c5db39122d/src/agentic_credit_rag/options.py) (0.2.204) |
| `Stop`, `SubagentStop` | Sending an agent back when it stops too early. Neither is a guarantee | [Post 2, step 3](/blog/claude-agent-sdk-fix-dependencies-with-hooks-and-rollback/#step-3-no-finishing-while-the-tests-fail), [post 4, choice 4](/blog/claude-agent-sdk-supervisor-subagents-and-pydantic-contracts/#choice-4-where-is-the-report-checked) |
| `continue_: False` | Ending a run that goes in circles. Refuse the call as well, or it still goes ahead | [Post 6, the same step](/blog/why-ai-agents-fail-and-how-to-stop-it-in-code/#the-same-step-in-the-same-situation) |
| `on_failure="block"` | Making a crashed `PreToolUse` hook stop the call | [Post 3, choice 6](/blog/claude-agent-sdk-read-any-script/#choice-6-does-the-guard-run) |

### What a run loads, and whose words it reads

**Why:** by default the same code behaves differently on every machine, and a folder that you point it at can run its own commands as you. Text that somebody else wrote can also pull a file into your prompt, without any tool call that a guard could see.

| Piece | What it's for | Where |
|---|---|---|
| `setting_sources=[]`, `strict_mcp_config=True` | Keeping out settings and tool servers that you didn't choose. What an organization manages centrally still loads | [Post 3, choice 4](/blog/claude-agent-sdk-read-any-script/#choice-4-what-does-it-load) |
| `verbatim_prompts=True` | Keeping `@file` in somebody's message from being replaced by that file. It doesn't help against `@file` in the text of a skill ([post 9, step 8](/blog/claude-agent-sdk-skills-that-really-load/#what-a-plugin-can-do-to-you), 0.2.205) | [Post 3, choice 5](/blog/claude-agent-sdk-read-any-script/#choice-5-whose-words-are-these), [post 5, the files](/blog/claude-agent-sdk-serve-many-users-with-fastapi/#the-files) |
| `CLAUDE_CODE_DISABLE_AUTO_MEMORY` | Switching off the notes that Claude Code keeps about a folder | [Post 1, part 1](/blog/claude-agent-sdk-walkthrough/#part-1-a-first-agent-with-query-and-claudesdkclient) |
| `system_prompt` | Your own instructions, or those of Claude Code. A resumed conversation keeps its old ones unless you say otherwise | [Post 3, choice 4](/blog/claude-agent-sdk-read-any-script/#choice-4-what-does-it-load), [post 5, step 2](/blog/claude-agent-sdk-serve-many-users-with-fastapi/#step-2-remembering) |
| `skills=[]` | Keeping out skills that you didn't choose | [Credit agent](https://github.com/seanreed1111/agentic-credit-rag/blob/a4a55cdfd37f6e7936367f56fcdc15c5db39122d/src/agentic_credit_rag/options.py) (0.2.204), [loan agent](https://github.com/seanreed1111/durable-loan-agent-mcp-hitl/blob/39041df719ade115cbf62c5a9028e5c9c85485b9/src/loan_desk/agent/options.py) (0.2.205) |
| `disableAllHooks`, in `settings` | Keeping a plugin's or a skill's own hooks from running commands on your machine. Hooks that you register in Python stay on | [Post 9, step 8](/blog/claude-agent-sdk-skills-that-really-load/#what-a-plugin-can-do-to-you) (0.2.205) |
| A `PreToolUse` guard for each tool | Holding a limit that a skill could widen with its `allowed-tools`. It sees only calls that the model makes | [Post 9, step 8](/blog/claude-agent-sdk-skills-that-really-load/#limits-that-hold-anyway) (0.2.205) |
| `env` | Passing the API key to the run. It adds to your shell's environment and doesn't replace it | [Post 1, setup](/blog/claude-agent-sdk-walkthrough/#setup-one-settings-object-and-your-api-key), [post 3, choice 4](/blog/claude-agent-sdk-read-any-script/#choice-4-what-does-it-load) |
| `cli_path` | Starting Claude Code through a script that drops everything else from the shell | [Loan agent](https://github.com/seanreed1111/durable-loan-agent-mcp-hitl/blob/39041df719ade115cbf62c5a9028e5c9c85485b9/src/loan_desk/agent/launcher.py) (0.2.205) |

### Answers a program can use

**Why:** a program needs fields, and not a paragraph. And an answer can have the right shape and still be wrong, so the facts need a check of their own.

| Piece | What it's for | Where |
|---|---|---|
| `output_format` | A final answer that fits a schema | [Post 1, part 5](/blog/claude-agent-sdk-walkthrough/#part-5-validated-tool-inputs-and-a-structured-report) |
| A hook on `StructuredOutput` | Holding the answer against what your program knows | [Post 4, the final answer](/blog/claude-agent-sdk-supervisor-subagents-and-pydantic-contracts/#the-final-answer), [post 6, the report has to match](/blog/why-ai-agents-fail-and-how-to-stop-it-in-code/#the-report-has-to-match) |
| `MAX_STRUCTURED_OUTPUT_RETRIES` | A limit on tries at the final answer | [Post 4, choice 6](/blog/claude-agent-sdk-supervisor-subagents-and-pydantic-contracts/#choice-6-what-ends-each-part) |
| A log of what was read | Dropping citations to passages that the agent never saw | [Credit agent](https://github.com/seanreed1111/agentic-credit-rag/blob/a4a55cdfd37f6e7936367f56fcdc15c5db39122d/src/agentic_credit_rag/agent.py) (0.2.204) |

### Several agents

**Why:** a second agent keeps long reading out of the first one's way, or gives a second opinion. It also adds a place where a mistake can pass from one agent to the next without anybody noticing.

| Piece | What it's for | Where |
|---|---|---|
| `agents`, `AgentDefinition` | Subagents that the main agent can call | [Post 4, step 1](/blog/claude-agent-sdk-supervisor-subagents-and-pydantic-contracts/#step-1-one-subagent-plain-text) |
| `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS` | Waiting for a subagent's report | [Post 4, choice 1](/blog/claude-agent-sdk-supervisor-subagents-and-pydantic-contracts/#choice-1-wait-for-the-subagent-or-let-it-work-in-the-background) |
| `CLAUDE_AGENT_SDK_DISABLE_BUILTIN_AGENTS` | Taking away agents that you didn't define. One of them, `fork`, stays and needs a hook | [Post 4, choice 2](/blog/claude-agent-sdk-supervisor-subagents-and-pydantic-contracts/#choice-2-which-agents-and-tools-exist) |
| A tool for handing in the report | Checked reports, since `output_format` doesn't reach a subagent | [Post 4, what comes out](/blog/claude-agent-sdk-supervisor-subagents-and-pydantic-contracts/#what-comes-out) |
| Failures as data | Knowing whether to try again | [Post 4, step 3](/blog/claude-agent-sdk-supervisor-subagents-and-pydantic-contracts/#step-3-failures-are-data-too) |
| A reviewer | A second opinion that only counts for this exact version | [Post 6, step 6](/blog/why-ai-agents-fail-and-how-to-stop-it-in-code/#step-6-a-second-opinion-that-counts) |
| Plain Python in charge | Jobs whose steps you know in advance | [Post 4, step 5](/blog/claude-agent-sdk-supervisor-subagents-and-pydantic-contracts/#step-5-does-a-model-have-to-lead) |

### Conversations and users

**Why:** the shortest way to continue a conversation takes whichever one ran last in the folder. On your laptop that's yours. On a server it can be anybody's.

| Piece | What it's for | Where |
|---|---|---|
| `session_id`, `resume` | Going on with one particular conversation | [Post 5, step 2](/blog/claude-agent-sdk-serve-many-users-with-fastapi/#step-2-remembering) |
| A record next to `resume` | Keeping what the person said and ticked. `resume` brings back the conversation, and not your program's variables | [Post 8, step 7](/blog/claude-agent-sdk-long-runs-that-forget/#step-7-survive-a-restart) (0.2.205) |
| `SessionStore` | Keeping conversations in your own database | [Post 5, step 5](/blog/claude-agent-sdk-serve-many-users-with-fastapi/#step-5-surviving-a-restart), [loan agent](https://github.com/seanreed1111/durable-loan-agent-mcp-hitl/blob/39041df719ade115cbf62c5a9028e5c9c85485b9/src/loan_desk/agent/session_store.py) (0.2.205) |
| `CLAUDE_CONFIG_DIR` | An empty folder for each run, so that the disk holds no old conversation | [Post 5, the store isn't the last word](/blog/claude-agent-sdk-serve-many-users-with-fastapi/#the-store-isnt-the-last-word) |
| `MirrorErrorMessage` | Noticing that an answer arrived and the conversation wasn't saved | [Post 5, when saving fails](/blog/claude-agent-sdk-serve-many-users-with-fastapi/#when-saving-fails), [loan agent](https://github.com/seanreed1111/durable-loan-agent-mcp-hitl/blob/39041df719ade115cbf62c5a9028e5c9c85485b9/src/loan_desk/agent/runner.py) (0.2.205) |
| A claim in the database | One answer at a time in each conversation | [Post 5, step 4](/blog/claude-agent-sdk-serve-many-users-with-fastapi/#step-4-two-messages-at-once) |
| `include_partial_messages` | Showing the answer while it's being written | [Post 5, step 6](/blog/claude-agent-sdk-serve-many-users-with-fastapi/#step-6-live-progress-and-readers-who-leave) |
| `interrupt()` | Stopping a run when its reader has left, and still learning what it cost | [Post 5, stopping politely](/blog/claude-agent-sdk-serve-many-users-with-fastapi/#stopping-politely) |

### Limits on turns and money

**Why:** nothing in the SDK stops a loop until it hits a limit that you set. And the limits don't all count what you'd expect.

| Piece | What it's for | Where |
|---|---|---|
| `max_turns` | Ending a run that goes in circles. 0 means no limit | [Post 3, choice 7](/blog/claude-agent-sdk-read-any-script/#choice-7-what-stops-it-and-which-model-is-it) |
| `max_budget_usd` | A cost limit, checked after each response. It starts again with every message | [Post 3, choice 7](/blog/claude-agent-sdk-read-any-script/#choice-7-what-stops-it-and-which-model-is-it), [post 5, step 7](/blog/claude-agent-sdk-serve-many-users-with-fastapi/#step-7-limits-per-user) |
| `maxTurns` | A turn limit for each subagent, since `max_turns` only counts the main one | [Post 4, choice 6](/blog/claude-agent-sdk-supervisor-subagents-and-pydantic-contracts/#choice-6-what-ends-each-part) |
| `total_cost_usd` | What was spent. What it covers depends on how the run ended | [Post 5, step 7](/blog/claude-agent-sdk-serve-many-users-with-fastapi/#what-does-total_cost_usd-cover) |
| A ledger with reservations | A limit per user, over all conversations | [Post 5, step 7](/blog/claude-agent-sdk-serve-many-users-with-fastapi/#step-7-limits-per-user) |
| `model`, with the full name | The same model after an SDK update | [Post 3, choice 7](/blog/claude-agent-sdk-read-any-script/#choice-7-what-stops-it-and-which-model-is-it) |
| `effort` | How hard the model works on each answer | [Credit agent](https://github.com/seanreed1111/agentic-credit-rag/blob/a4a55cdfd37f6e7936367f56fcdc15c5db39122d/src/agentic_credit_rag/options.py) (0.2.204), [loan agent](https://github.com/seanreed1111/durable-loan-agent-mcp-hitl/blob/39041df719ade115cbf62c5a9028e5c9c85485b9/src/loan_desk/agent/options.py) (0.2.205) |

### Undoing work, and surviving a crash

**Why:** sooner or later an agent changes the wrong thing, or its process dies halfway. You need a way back, and a way on.

| Piece | What it's for | Where |
|---|---|---|
| `enable_file_checkpointing`, `rewind_files()` | Undoing what the main agent changed with its edit tools. What Bash or a subagent changed stays | [Post 2, step 4](/blog/claude-agent-sdk-fix-dependencies-with-hooks-and-rollback/#step-4-the-program-decides-and-can-undo-everything) |
| A copy of the project | Having nothing to undo | [Post 6, step 1](/blog/why-ai-agents-fail-and-how-to-stop-it-in-code/#step-1-a-prompt-and-trust) |
| `resume_session_at`, `fork_session` | Going back to an earlier point in a conversation. The files don't go back with it | [Post 7, step 3](/blog/claude-agent-sdk-log-trace-checkpoint-and-replay/#step-3-checkpoints-the-state-at-one-step) |
| `session_store_flush="eager"` | Saving a conversation line by line, so that another worker can go on with it | [Post 5, choice 5](/blog/claude-agent-sdk-serve-many-users-with-fastapi/#choice-5-where-do-conversations-live-and-when-are-they-saved), [loan agent](https://github.com/seanreed1111/durable-loan-agent-mcp-hitl/blob/39041df719ade115cbf62c5a9028e5c9c85485b9/src/loan_desk/agent/options.py) (0.2.205) |

### Conversations longer than the model's memory

**Why:** a model can only take in so much text. When a conversation gets too long, Claude Code replaces the older part with a summary that the model writes. What a person decided an hour ago can get lost there, or come out wrong.

Two details go beyond what the SDK documents: that a message from `PreCompact` steers the summary, and `SessionStart` itself, which isn't on the Python SDK's list of hook events. Tests in [post 8](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/8ff5d38935a80f83896e64693d1eecaa43fb9df2/posts/08-long-runs/tests/test_sdk_facts.py) and the [loan agent](https://github.com/seanreed1111/durable-loan-agent-mcp-hitl/blob/39041df719ade115cbf62c5a9028e5c9c85485b9/tests/integration/test_sdk_facts.py) (both 0.2.205) check that they work in the pinned version.

| Piece | What it's for | Where |
|---|---|---|
| `compact_boundary` message | Noticing that the conversation was summed up | [Post 8, step 1](/blog/claude-agent-sdk-long-runs-that-forget/#step-1-notice-the-summary) (0.2.205) |
| `CLAUDE_CODE_AUTO_COMPACT_WINDOW` | Setting how long a conversation may get, or making it short for a test | [Post 8, the run that went wrong](/blog/claude-agent-sdk-long-runs-that-forget/#the-run-that-went-wrong), [loan agent, options](https://github.com/seanreed1111/durable-loan-agent-mcp-hitl/blob/39041df719ade115cbf62c5a9028e5c9c85485b9/src/loan_desk/agent/options.py) (both 0.2.205) |
| `system_prompt` | Rules that are in every request, before and after a summary | [Post 8, step 2](/blog/claude-agent-sdk-long-runs-that-forget/#step-2-house-rules-go-in-the-system-prompt) (0.2.205) |
| `SessionStart` hook, for `compact` | Putting back what was said and what is done, right after it | [Post 8, steps 3](/blog/claude-agent-sdk-long-runs-that-forget/#step-3-put-back-what-the-person-said) and [4](/blog/claude-agent-sdk-long-runs-that-forget/#step-4-put-back-what-is-done), [loan agent, compaction](https://github.com/seanreed1111/durable-loan-agent-mcp-hitl/blob/39041df719ade115cbf62c5a9028e5c9c85485b9/src/loan_desk/agent/compaction.py) (both 0.2.205) |
| `PreCompact` hook | Asking for certain things to be kept in the summary | [Post 8, step 5](/blog/claude-agent-sdk-long-runs-that-forget/#step-5-ask-the-summary-for-the-rest), [loan agent, compaction](https://github.com/seanreed1111/durable-loan-agent-mcp-hitl/blob/39041df719ade115cbf62c5a9028e5c9c85485b9/src/loan_desk/agent/compaction.py) (both 0.2.205) |
| The limit of 10,000 characters per hook | Knowing how much can be put back, and what to do with more | [Post 8, step 8](/blog/claude-agent-sdk-long-runs-that-forget/#step-8-when-there-is-too-much-to-put-back) (0.2.205) |
| A tool that lists what is left | Progress that no summary can lose, on a job of any length | [Post 8, step 8](/blog/claude-agent-sdk-long-runs-that-forget/#progress-doesnt-have-to-be-put-back) (0.2.205) |
| `PreCompact` hook, and a mark | Having skills opened again after a summary, because a long one comes back without its end | [Post 9, step 7](/blog/claude-agent-sdk-skills-that-really-load/#step-7-a-long-day) (0.2.205) |
| A tool for notes | Letting the agent write down what it has read | [Loan agent, job tools](https://github.com/seanreed1111/durable-loan-agent-mcp-hitl/blob/39041df719ade115cbf62c5a9028e5c9c85485b9/src/loan_desk/mcp_servers/job.py) (0.2.205) |

### People who decide

**Why:** some answers aren't the agent's to give. A guess that looks reasonable is hard to spot afterwards, and "the AI did it" is no answer when somebody asks who approved a change.

| Piece | What it's for | Where |
|---|---|---|
| A tool that asks the owner | A yes that always means the same thing, because the program words the question | [Post 6, step 5](/blog/why-ai-agents-fail-and-how-to-stop-it-in-code/#step-5-asking-instead-of-guessing), [loan agent](https://github.com/seanreed1111/durable-loan-agent-mcp-hitl/blob/39041df719ade115cbf62c5a9028e5c9c85485b9/src/loan_desk/mcp_servers/job.py) (0.2.205) |
| `AskUserQuestion` | Questions that you can't foresee. It only exists if you set `can_use_tool`, and none of the agents here uses it | [Post 6, choice 4](/blog/why-ai-agents-fail-and-how-to-stop-it-in-code/#choice-4-a-free-question-or-a-fixed-decision) |
| A hook that refuses until there's an answer | Keeping the agent from proposing a change on a guess while the question is open | [Loan agent](https://github.com/seanreed1111/durable-loan-agent-mcp-hitl/blob/39041df719ade115cbf62c5a9028e5c9c85485b9/src/loan_desk/agent/options.py) (0.2.205) |
| Approval outside the agent | A change that only a named person can make, on a web page | [Loan agent, threat model](https://github.com/seanreed1111/durable-loan-agent-mcp-hitl/blob/39041df719ade115cbf62c5a9028e5c9c85485b9/docs/loan-desk-threat-model.md) (0.2.205) |

### Seeing what happened, and playing it again

**Why:** when an ordinary program breaks, you run it again and watch. With an agent the second run may go differently, so the evidence has to come from the first one.

| Piece | What it's for | Where |
|---|---|---|
| Hooks and the message stream together | A fuller record than either alone, because each misses something | [Post 7, where can you listen?](/blog/claude-agent-sdk-log-trace-checkpoint-and-replay/#where-can-you-listen) |
| `forward_subagent_text` | Hearing all that a subagent says | [Post 7, where can you listen?](/blog/claude-agent-sdk-log-trace-checkpoint-and-replay/#where-can-you-listen) |
| Facts from your own program | Something to compare the agent's claims with. Without them, post 7's rules find four of its ten failures | [Post 7, facts, not only calls](/blog/claude-agent-sdk-log-trace-checkpoint-and-replay/#facts-not-only-calls) |
| Rules over the record | Finding failures that raise no error | [Post 7, rules that catch it](/blog/claude-agent-sdk-log-trace-checkpoint-and-replay/#rules-that-catch-it) |
| OpenTelemetry | The same run in a tracing tool | [Post 7, choice 2](/blog/claude-agent-sdk-log-trace-checkpoint-and-replay/#choice-2-where-does-the-trace-live) |
| `OTEL_LOG_RAW_API_BODIES` | Recording the model's answers | [Post 7, step 4](/blog/claude-agent-sdk-log-trace-checkpoint-and-replay/#step-4-recordings-the-models-answers) |
| `ANTHROPIC_BASE_URL` | Sending Claude Code to a server of your own, which plays those answers again | [Post 7, step 5](/blog/claude-agent-sdk-log-trace-checkpoint-and-replay/#step-5-replay-the-same-run-again), [post 2, testing](/blog/claude-agent-sdk-fix-dependencies-with-hooks-and-rollback/#testing-hooks-and-rewinds-without-an-api-key) |
| A recording in the repository | A test that fails if the mistake comes back | [Post 7, step 6](/blog/claude-agent-sdk-log-trace-checkpoint-and-replay/#step-6-from-a-failure-to-a-test) |

### Testing without a model

**Why:** a real model costs money and doesn't answer the same way twice. If your guards are only tested with one, you find out that they don't work on the day you need them.

| Piece | What it's for | Where |
|---|---|---|
| A fake runner | Testing your own code, without the SDK's loop | [Post 1, testing](/blog/claude-agent-sdk-walkthrough/#testing-an-agent-without-an-api-key) |
| The real Claude Code with a scripted API | Testing hooks, permissions and limits for real | [Post 2, testing](/blog/claude-agent-sdk-fix-dependencies-with-hooks-and-rollback/#testing-hooks-and-rewinds-without-an-api-key), [post 4, testing](/blog/claude-agent-sdk-supervisor-subagents-and-pydantic-contracts/#testing-a-team-without-an-api-key), [credit agent](https://github.com/seanreed1111/agentic-credit-rag/blob/a4a55cdfd37f6e7936367f56fcdc15c5db39122d/tests/integration/test_bundled_cli.py) (0.2.204) |
| `run_session_store_conformance` | The SDK's own checks for your `SessionStore` | [Post 5, step 5](/blog/claude-agent-sdk-serve-many-users-with-fastapi/#step-5-surviving-a-restart) |
| A scripted API that counts tokens | Testing what happens when a conversation is full | [Post 8, testing](/blog/claude-agent-sdk-long-runs-that-forget/#testing-it-without-an-api-key) (0.2.205) |
| Tests of the SDK's own behavior | Noticing what changed when you update it | [Post 8, testing](/blog/claude-agent-sdk-long-runs-that-forget/#testing-it-without-an-api-key) (0.2.205), [loan agent](https://github.com/seanreed1111/durable-loan-agent-mcp-hitl/blob/39041df719ade115cbf62c5a9028e5c9c85485b9/tests/integration/test_sdk_facts.py) (0.2.205) |

## Coming next

The index shows gaps as well as work. These three are the ones I want to fill next, in this order. **None of them is written yet.**

1. **Tools the model uses well.** *Why:* an agent with many tools can pick the wrong one, or get stuck on an error it can't read. *What:* a badly designed set of tools, made better one change at a time.
2. **Approvals that can wait for days.** *Why:* the person who has to say yes may be away until Monday, and no program should have to keep running until then. *What:* an agent that stops, waits and goes on after the answer. The loan agent already works this way, with its own database and job queue, but no post shows how to build it.
3. **A real sandbox.** *Why:* a list of forbidden commands is never complete. *What:* an agent that can run commands where they can't do harm.

## Dos and don'ts

These come back in nearly every entry. Each links to the place where you can see what happens without it.

✅ **Do** decide in your own code whether the job is done, from files and test results ([post 6](/blog/why-ai-agents-fail-and-how-to-stop-it-in-code/#one-definition-of-done)).

✅ **Do** list the tools that an agent has with `tools`, and start from none ([post 3](/blog/claude-agent-sdk-read-any-script/#choice-2-which-tools-exist)).

✅ **Do** put a rule that must hold into a `PreToolUse` hook with `on_failure="block"`, and test it with the real Claude Code program ([post 3](/blog/claude-agent-sdk-read-any-script/#choice-6-does-the-guard-run)).

✅ **Do** set `max_turns` and `max_budget_usd` on every agent, and name the model in full ([post 3](/blog/claude-agent-sdk-read-any-script/#choice-7-what-stops-it-and-which-model-is-it)).

✅ **Do** keep what the person says in your own program, and put it back after every summary and every restart ([post 8](/blog/claude-agent-sdk-long-runs-that-forget/#step-3-put-back-what-the-person-said)).

✅ **Do** check before the first request that the model is offered every skill that it needs ([post 9](/blog/claude-agent-sdk-skills-that-really-load/#step-5-check-before-the-first-ticket)).

❌ **Don't** take `subtype="success"` for a finished job ([post 3](/blog/claude-agent-sdk-read-any-script/#choice-1-did-it-work)).

❌ **Don't** use `allowed_tools` as a limit. It only says what runs without asking ([post 3](/blog/claude-agent-sdk-read-any-script/#choice-2-which-tools-exist)).

❌ **Don't** put somebody else's text into a prompt without `verbatim_prompts=True` ([post 3](/blog/claude-agent-sdk-read-any-script/#choice-5-whose-words-are-these)).

❌ **Don't** let a session id be the only thing between two users ([post 5](/blog/claude-agent-sdk-serve-many-users-with-fastapi/#step-3-whose-conversation-is-it)).

## Versions

**Why:** the SDK moves fast, and what an option does can change between releases. In post 3, a later release changed which model the default picks. So each entry names the exact version that it was written and tested with, and links to the `pyproject.toml` that pins it.

| Entry | `claude-agent-sdk` | Bundled Claude Code | Pinned in |
|---|---|---|---|
| Post 1 | 0.2.200 | 2.1.353 | [`pyproject.toml`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/e6f3913dac397cdd60e854ca29c167cf1b054f4f/pyproject.toml) |
| Post 2 | 0.2.200 | 2.1.353 | [`pyproject.toml`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/82356676fefeeb431722b5ca6ed03e310ced9bcd/posts/02-fix-pins/pyproject.toml) |
| Post 3 | 0.2.200 | 2.1.353 | [`pyproject.toml`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/551b376079ebf8f7484baf13680cf3ccde9605eb/posts/03-read-a-run/pyproject.toml) |
| Post 4 | 0.2.200 | 2.1.353 | [`pyproject.toml`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/ee20db4278895eba3e364d1a7c76675e48e1b96a/posts/04-review-team/pyproject.toml) |
| Post 5 | 0.2.200 | 2.1.353 | [`pyproject.toml`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/609099b24c09d6aa9f0d415e1a22d4f5c8155af9/posts/05-serve-many-users/pyproject.toml) |
| Post 6 | 0.2.200 | 2.1.353 | [`pyproject.toml`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/6fe350ade98847be97e271166896e2b894c143a2/posts/06-failure-modes/pyproject.toml) |
| Post 7 | 0.2.200 | 2.1.353 | [`pyproject.toml`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/7e410ca8dc85f888b5c327fc40e6ab4afd6afa69/posts/07-record-and-replay/pyproject.toml) |
| Post 8 | 0.2.205 | 2.1.358 | [`pyproject.toml`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/8ff5d38935a80f83896e64693d1eecaa43fb9df2/posts/08-long-runs/pyproject.toml) |
| Post 9 | 0.2.205 | 2.1.358 | [`pyproject.toml`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/58cc8597b0cdbbd671ba26af37f2ea14bfa472bc/posts/09-skills-that-load/pyproject.toml) |
| Credit agreement agent, in progress | 0.2.204 | 2.1.357 | [`pyproject.toml`](https://github.com/seanreed1111/agentic-credit-rag/blob/a4a55cdfd37f6e7936367f56fcdc15c5db39122d/pyproject.toml) |
| Loan amendment agent, in progress | 0.2.205 | 2.1.358 | [`pyproject.toml`](https://github.com/seanreed1111/durable-loan-agent-mcp-hitl/blob/39041df719ade115cbf62c5a9028e5c9c85485b9/pyproject.toml) |
| Related: agentic RAG by hand | none, `anthropic` 2.25.0 | none | [`pyproject.toml`](https://github.com/seanreed1111/agentic-rag-step-by-step/blob/61e3a10157b0217940c31f264bf80feb397e879f/pyproject.toml) |

## Good to know

- Links to code go to one commit, so that they still show what this page describes after the code has moved on.
- No post or project here has been run with a real, paid model yet. So the tests show what the code around the AI does, and not how well a real AI does the job.
