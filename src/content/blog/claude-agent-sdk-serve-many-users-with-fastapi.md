---
title: "Serve a Claude agent to many users with FastAPI, without mixing them up"
description: Post 5 of the Claude Agent SDK series. An agent moves from one laptop to a web service where every user has private, saved conversations. With the traps on the way, from histories that swap owners to budgets that start again with every message, and a test for each.
pubDate: 2026-12-27
isDateHidden: true
topic: building-agents
tags: [agents, code-quality, testing, tutorial]
---

**In short:** this post takes an AI agent that works for one person on one laptop and turns it into a small web service that many people can use at the same time. Each of them has their own private conversations with it.

**The problem it solves:** an agent that works in a demo can fail badly as soon as it has more than one user. One customer's conversation can turn up in another's. Two quick messages can overwrite each other. A restart can wipe out everything people were working on. And one eager user can spend the budget meant for everybody.

**The answer this post builds:** a service that keeps every conversation private, in order and saved. It answers one message at a time per conversation, shows the answer while it's being written, stops when the person watching it leaves, and gives each user a spending limit. Ordinary code makes sure of all that, and the AI has no say in it.

**Where it stands:** the code is public on [GitHub](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/tree/609099b24c09d6aa9f0d415e1a22d4f5c8155af9/posts/05-serve-many-users) under the MIT license, with every version pinned. Automated tests start the real service with several users and a scripted stand-in for the AI model, and try to break each promise. The login is a simple stand-in, so it isn't ready for real customers as it is. No paid run was made for this post.

The rest of this post is for developers.

Looking for one topic? [This index](/blog/claude-agent-sdk-index/) lists all my Claude Agent SDK work, and why each part matters.

---

This is post 5 of a series on the Claude Agent SDK for Python. [Post 1](/blog/claude-agent-sdk-walkthrough/) built `dep-doctor`, an agent that reads a project's dependencies and looks up new versions and known security problems. [Post 2](/blog/claude-agent-sdk-fix-dependencies-with-hooks-and-rollback/) let it fix them, [post 3](/blog/claude-agent-sdk-read-any-script/) was about reviewing agent code, and [post 4](/blog/claude-agent-sdk-supervisor-subagents-and-pydantic-contracts/) put a team of agents to work. All of them ran for one person at a terminal.

Here we go back to the simple agent from post 1, the one that only reads. This time the hard part is around the agent and not inside it.

You can read this post without the others. Two kinds of notes help you along:

> **From post 1:** an old idea, in a sentence, and what this post does with it.

> **How it fits together:** how one protection relies on another.

As in posts 3 and 4, each step ends in a **choice**: a place in the code where somebody has to decide something, what it looks like when nobody did, and how to pick. All data that crosses a line is a Pydantic model: requests, replies, events in a stream and refusals.

**What was checked:** the code comes with 174 tests that need no key. 57 of them are integration tests, and nearly all of those run the Claude Code CLI bundled with the SDK (2.1.353, in claude-agent-sdk 0.2.200), with a small scripted server in place of the Claude API. Most go through real HTTP requests to a real uvicorn. "In the lab" means that setup, or a separate experiment with the same parts. Claims that come only from the documentation are marked "docs". The one test that uses the real model is opt-in and wasn't run.

## Contents

- [The job](#the-job)
- [Step 1: one question, one answer](#step-1-one-question-one-answer)
- [Step 2: remembering](#step-2-remembering)
- [Step 3: whose conversation is it?](#step-3-whose-conversation-is-it)
- [Step 4: two messages at once](#step-4-two-messages-at-once)
- [Step 5: surviving a restart](#step-5-surviving-a-restart)
- [Step 6: live progress, and readers who leave](#step-6-live-progress-and-readers-who-leave)
- [Step 7: limits per user](#step-7-limits-per-user)
- [How it all works together](#how-it-all-works-together)
- [Reading someone else's agent service](#reading-someone-elses-agent-service)
- [What this does not protect against](#what-this-does-not-protect-against)
- [Testing a service without an API key](#testing-a-service-without-an-api-key)
- [Dos and don'ts](#dos-and-donts)
- [Versions](#versions)
- [The pyproject.toml this post was written against](#the-pyprojecttoml-this-post-was-written-against)

## The job

This section shows the finished service from the outside, so you know where we're going.

Alice has a project called `shop`, and Bob has one called `blog`. On WSL or Linux, with `git`, `jq` and [uv](https://docs.astral.sh/uv/) 0.14.0 installed:

```bash
git clone https://github.com/seanreed1111/claude-agent-sdk-walkthrough
cd claude-agent-sdk-walkthrough/posts/05-serve-many-users
uv sync
export ANTHROPIC_API_KEY=...
export DEP_DOCTOR_DEMO_TOKENS='{"alice": "choose-a-token", "bob": "choose-another"}'
uv run dep-doctor-server
```

In a second terminal, Alice starts a conversation about her project and asks something:

```bash
TOKEN=choose-a-token
ID=$(curl -s localhost:8000/conversations -H "authorization: Bearer $TOKEN" \
  -H 'content-type: application/json' -d '{"project": "shop"}' | jq -r .id)
curl -sN localhost:8000/conversations/$ID/messages/stream -H "authorization: Bearer $TOKEN" \
  -H 'content-type: application/json' -d '{"text": "Which pin is the riskiest?"}'
```

The answer arrives piece by piece. This is from the lab, so the words and the cost are scripted:

```text
data: {"kind":"step","tool":"Read"}

data: {"kind":"text","text":"requests 2.25.0 "}

data: {"kind":"text","text":"is the riskiest pin."}

data: {"kind":"answered","text":"requests 2.25.0 is the riskiest pin.","cost_usd":0.006,"is_saved":true}
```

If Bob sends a message to Alice's conversation, he hears that it doesn't exist:

```text
{"kind":"not_found","detail":"you have no such conversation"} 404
```

## Step 1: one question, one answer

This section puts the agent behind a web address in the simplest way, and looks at what the caller gets back.

The last message of every run is a `ResultMessage`. It has the answer, the cost, and whether the run failed. FastAPI turns a Pydantic model in a function's signature into a checked request, and one in the return type into a documented reply ([`starting_point.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/609099b24c09d6aa9f0d415e1a22d4f5c8155af9/posts/05-serve-many-users/src/dep_doctor/starting_point.py), shortened):

```python
class Question(Contract):  # Contract: no unknown fields, no changes afterwards
    text: str = Field(min_length=1, max_length=4000)


class Answered(Contract):
    kind: Literal["answered"] = "answered"
    text: str
    cost_usd: float
    is_saved: bool


async def _run(text: str, options: ClaudeAgentOptions) -> Answered:
    async for message in query(prompt=text, options=options):
        if isinstance(message, ResultMessage) and not message.is_error:
            return Answered(text=message.result or "", cost_usd=..., is_saved=True)
    raise HTTPException(502, "no answer")


@app.post("/ask")
async def ask(question: Question) -> Answered:
    return await _run(question.text, options)
```

```mermaid
flowchart TB
  accTitle: Step 1, one request and one run
  accDescr: A question goes to FastAPI, which starts one agent run. The run answers and ends.
  U["user"] -- "Question" --> F["FastAPI"]
  F -- "query()" --> R["one agent run"]
  R -- "result" --> F
  F -- "Answered" --> U
```

> **From post 1:** `query()` starts the Claude Code program, runs the agent loop and streams messages back ([part 1](/blog/claude-agent-sdk-walkthrough/#part-1-a-first-agent-with-query-and-claudesdkclient)). So every request to `/ask` starts a program. In the lab that took a fraction of a second.

It works, with two flaws. The first is what happens when a run fails. After a failed run `query()` raises a `ResultError` ([post 3, choice 1](/blog/claude-agent-sdk-read-any-script/#choice-1-did-it-work)), so the 502 in the last line of `_run` is never reached, and the caller gets a bare 500. Choice 1 below deals with that.

The second is that it forgets. "I am Alice" followed by "Who am I?" gets an agent that has never heard of Alice, because each `query()` starts from nothing.

### Choice 1: what does a failed run look like from outside?

**Where the choice is made:** in the code that turns a `ResultMessage` into a reply.

A run can end without an answer: out of turns (steps of the agent loop), out of money, or the API said no. The last one is easy to miss. In the lab a refused API call came back with `subtype="success"`, `is_error=True` and the raw error text in `result`. Code that only looks at `subtype` sends that text to the user as the answer.

| In the code you're reading | What the user gets |
|---|---|
| `return message.result` with no check | An error message dressed up as an answer, with status 200 |
| A check of `subtype` only | The same, for API errors |
| **A check of `is_error`, a status code and a reason from a closed list** | Something a client can act on |

The finished service answers 502 with an `Ended` model. Its `reason` is one of `turn_limit`, `budget`, `timed_out`, `api_error`, `stopped` and `crashed`. The raw error goes to the server's log and nowhere else.

## Step 2: remembering

This section gives the agent a memory, and shows why the shortest way to do it is the wrong one for a server.

The SDK writes every conversation, which it calls a **session**, to a file. There are three ways to go on with one:

```python
# 1. The latest one in this folder
ClaudeAgentOptions(continue_conversation=True)

# 2. A particular one
ClaudeAgentOptions(resume=session_id)

# 3. Keep the program running and send the next message to it
async with ClaudeSDKClient(options) as client:
    await client.query("first")
    ...
    await client.query("second")
```

The first looks like the easy answer, and `/chat` in the starting point uses it. It takes whichever conversation ran last in the folder. On your laptop that's yours. On a server it's anybody's:

```python
await say("/chat", "I am Alice")
await say("/chat", "I am Bob")
assert "I am Alice | I am Bob" in await say("/chat", "Who am I?")
```

(The scripted model answers with every user message it was sent, so a test can see exactly what the model saw.)

The third has the same problem if two users share one client: both end up in one history. With a client per conversation it works, and it's quick. The price is a running program for every open conversation, whether anybody is typing or not, and all of them are gone when the server restarts.

So the service uses the second. Each message is a run of its own that resumes the conversation by its id and ends afterwards. Nothing stays in memory in between.

```mermaid
flowchart TB
  accTitle: Step 2, every message resumes its conversation
  accDescr: A message with a conversation id starts a run. The run loads that conversation's transcript, answers, and saves the longer transcript.
  U["user"] -- "message + conversation id" --> F["FastAPI"]
  F -- "resume=id" --> R["one agent run"]
  T[("transcript of that id")] -- "what was said" --> R
  R -- "what was added" --> T
  R -- "Answered" --> U
```

You can choose the id yourself. The first message passes `session_id=` with a fresh UUID, and later ones pass the same value as `resume=`. Then the id exists before the first run does, and there is no moment when a conversation is going on and nobody has written down its name.

One more thing is remembered: **the instructions.** A resumed session keeps the system prompt it started with. If you fix a mistake in the prompt, old conversations go on with the old one. You can switch that off:

```python
system_prompt={"type": "custom", "prompt": SYSTEM_PROMPT, "snapshot": False},
```

### Choice 2: how does a message find its conversation?

**Where the choice is made:** `continue_conversation`, `resume`, or a `ClaudeSDKClient` that outlives a request.

| You see | Right for | On a server |
|---|---|---|
| Neither `resume` nor `continue_conversation` | Independent questions | Fine, if forgetting is intended |
| `continue_conversation=True` | A script that only you run | Mixes people up |
| One client in a global variable | Nothing with two users | Mixes people up |
| A dictionary of open clients, one per conversation | Quick back and forth, few users | One program per open conversation. Needs a rule for closing them, and forgets everything on a restart |
| **`resume` with an id you control** | Many users who come and go | Each message starts a program. Nothing to keep alive |

## Step 3: whose conversation is it?

This section makes sure that nobody can read on in somebody else's conversation, and that nobody's agent reads somebody else's files.

An id says *which* conversation. It says nothing about who's asking. Ids end up in logs, screenshots and browser histories, so knowing one must not be enough.

**The user comes from the login, and only from there.** A dependency turns the request's token into a user. The request body has no field for it, and since the models forbid unknown fields, `{"text": "...", "user": "bob"}` is refused with a 422:

```python
class Login(Protocol):
    """Turns the token of a request into a user, or ``None``."""

    async def user(self, token: str) -> UserId | None: ...
```

`DemoLogin` implements it with fixed tokens from the settings. **It's a stand-in.** Put your real login behind the same Protocol before anybody else uses the service.

**Every look-up asks for the owner too** ([`register.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/609099b24c09d6aa9f0d415e1a22d4f5c8155af9/posts/05-serve-many-users/src/dep_doctor/register.py)):

```python
row = connection.execute(
    "SELECT id, project FROM conversations WHERE id = ? AND owner = ?",
    (str(conversation_id), user),
).fetchone()
if row is None:  # the same words whether it's somebody else's or nobody's
    raise Refused("not_found", "you have no such conversation")
```

Bob gets the same 404 for Alice's conversation as for one that never existed. A 403 would tell him that he guessed a real id.

### The files

Each user has a folder of projects, and a run gets one of them as its `cwd`. The project's name comes from a request, so it's untrusted. It's a Pydantic type that allows lower-case letters, digits, `-` and `_`. Without dots and slashes there's no way to write `../bob/blog`. The code then checks that the folder exists and isn't a link.

> **From post 1:** a `PreToolUse` hook checks every path before a tool runs ([part 2](/blog/claude-agent-sdk-walkthrough/#part-2-built-in-tools-behind-a-permission-gate)). There it kept the agent away from your `.env`. Here the same few lines are the wall between customers, so I tried harder to get through.

Three things need care. Post 1 already had switches for the first and the third. With several users, they become walls between customers:

- **A message can pull in a file by itself.** By default Claude Code replaces `@/path/to/file` in a prompt with that file. No tool runs, so no hook is asked. In the lab, a user who wrote `what is in @/.../bob.txt ?` sent Bob's file to the model. `verbatim_prompts=True` turns this off. It also makes `/clear` plain text instead of a command.
- **`Glob` reads `~` as the home folder.** The hook sees the raw text `"~"`, which looks like a folder inside the project. Claude Code then expands it. Spaces are trimmed the same way, so `" /etc"` becomes `/etc`. The check now refuses both.
- **A project can bring its own settings.** `CLAUDE.md`, `.claude/settings.json` and `.mcp.json` in a user's folder could give the agent new instructions, or start programs on your server. `setting_sources=[]` and `strict_mcp_config=True` keep them out.

> **From post 3:** what the agent loads and whose words end up in the prompt were choices [4](/blog/claude-agent-sdk-read-any-script/#choice-4-what-does-it-load) and [5](/blog/claude-agent-sdk-read-any-script/#choice-5-whose-words-are-these) there. In a service, "somebody else's words" are every user's words.

```mermaid
flowchart TB
  accTitle: Step 3, the owner is part of every look-up
  accDescr: The login turns a token into a user. The conversation is found only if it belongs to that user, and the run gets that user's project folder and nothing else.
  U["request: token, id, text"] --> L{"token known?"}
  L -- "no" --> E1["401"]
  L -- "yes: the user" --> O{"this user's conversation?"}
  O -- "no" --> E2["404"]
  O -- "yes" --> R["one agent run"]
  P[("this user's project")] -- "read only, through the hook" --> R
  R --> A["Answered"]
```

### Choice 3: what proves that a request may touch this?

**Where the choice is made:** in the query that loads the conversation, and in the line that builds `cwd`.

| You see | What it means |
|---|---|
| A session id from the request goes straight into `resume=` | Whoever has the id has the conversation |
| `user_id` in the body or the URL, and no login behind it | Whoever can type a name is that user |
| `Path(root) / name` with a name from the request | `..` or an absolute path leaves the folder |
| **Owner from the login, in the `WHERE` of every query, and names checked against a pattern** | Knowing or guessing something isn't enough |

## Step 4: two messages at once

This section deals with people who press Enter twice.

Nothing stops two runs from resuming the same conversation at the same moment. In the lab both answered, and both looked fine. Then the next message was sent, and the model knew about only one of them. The other had disappeared from the conversation, and no error was reported anywhere.

The reason is how a transcript works. Each entry points to the one before it. Two runs that start from the same point make two branches, and a resume follows one branch.

So a conversation has to answer one message at a time. The usual tool is a lock:

```python
locks: dict[UUID, asyncio.Lock] = {}  # not enough
```

This holds for one process. Start uvicorn with two workers, and each has its own dictionary. Therefore the service claims a conversation in the database. A `turns` table has one row per message, and a row without an outcome means "in progress". (A "turn" in this table is one whole message with its answer, and not one of the steps that `max_turns` counts.)

```python
connection.execute("BEGIN IMMEDIATE")
...
if active_turns_of(conversation):
    raise Refused("busy", "this conversation is still working on your last message")
connection.execute("INSERT INTO turns (...) VALUES (...)")
connection.execute("COMMIT")
```

(That's the idea. The real one is `claim()` in [`register.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/609099b24c09d6aa9f0d415e1a22d4f5c8155af9/posts/05-serve-many-users/src/dep_doctor/register.py), and it checks a few more things that come in step 7.)

`BEGIN IMMEDIATE` matters. It takes SQLite's write lock *before* looking, so nobody can slip in between the check and the insert. A test sends twenty claims at once through two registers, like two server processes on one file. One wins and nineteen are told `busy`. I also started the real server with two workers and sent six messages at once: one 200, five times 409.

**What if the server dies while a conversation is claimed?** Nobody would ever free it. So a claim is a **lease**: it has an end time, a little later than the longest a run can take. After that the conversation is free again by itself.

```mermaid
flowchart TB
  accTitle: Step 4, claim before you run
  accDescr: A message first claims its conversation in one database transaction. If it is already claimed the user gets a 409. Otherwise one run starts, and the conversation is freed when it has ended.
  U["message"] --> C{"claim: is it free?"}
  C -- "no" --> E["409 busy"]
  C -- "yes" --> R["one agent run"]
  R --> S["settle: conversation is free"]
  S --> A["Answered"]
  C <-.-> D[("turns table")]
  S -.-> D
```

> **How it fits together:** the order at the end is deliberate. The run saves the transcript, its program closes, the claim is settled, and *then* the answer goes out. The other way round, a quick client could get a 409 for a message it sent after reading the answer, or resume a conversation before the last turn was saved.

### Choice 4: what happens to the second message?

**Where the choice is made:** look for whatever stands between a request and `resume=`. If you find nothing, the answer is "it depends who's faster".

| Answer | Good for | Watch out for |
|---|---|---|
| **Refuse it with a 409** | Most APIs. The client can wait and try again | The client has to handle it |
| Let it wait in line | Chat windows where people send three short lines | Needs a limit on how many wait, and on how long |
| Interrupt the first | "Stop, I meant something else" | The first answer is lost, and it was paid for |

And ask where the lock lives. A lock in memory is right for one process and silently wrong for two.

## Step 5: surviving a restart

This section moves the conversations from the server's disk into a database, and meets the most dangerous trap of this post.

By default a session is a file under `~/.claude` on the machine that ran it. Deploy a new version in a fresh container, and it's gone. The SDK has a plug for this, a `Protocol` named `SessionStore`. Two methods are enough ([`transcripts.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/609099b24c09d6aa9f0d415e1a22d4f5c8155af9/posts/05-serve-many-users/src/dep_doctor/transcripts.py), shortened):

```python
class SqliteSessionStore:
    """One user's transcripts. It can't see anybody else's, whatever id it is asked for."""

    async def append(self, key: SessionKey, entries: list[SessionStoreEntry]) -> None:
        ...  # INSERT ... ON CONFLICT DO NOTHING

    async def load(self, key: SessionKey) -> list[SessionStoreEntry] | None:
        ...  # SELECT entry ... WHERE owner = ? AND session_id = ? ... ORDER BY seq
```

The SDK calls `append` with new entries and `load` before a resume. An entry is a piece of JSON whose format belongs to the SDK, so the store keeps it as it is. (There's one exception, in step 7.) When a write fails, the SDK sends the same entries again, so `append` drops repeats by their `uuid`. You don't have to guess whether you got all this right: the SDK ships a set of checks, `run_session_store_conformance`, and a test runs them.

It works. A test asks something, shuts the service down, starts a new one on the same file, and the conversation goes on.

> **From post 1:** the API key sat behind a `Protocol`, so you could swap where it comes from. `SessionStore` is the same idea, defined by the SDK. The next time you see `session_store=` in unfamiliar code, you know that somebody chose where conversations live.

### The store isn't the last word

I expected that a store which returns nothing means "no such conversation". It doesn't. **When the store has nothing for an id, the SDK looks on the local disk** ([docs](https://code.claude.com/docs/en/agent-sdk/session-storage)). And a first message always leaves a copy there, even with a store.

In the lab that was enough for a leak. Alice's first message left her transcript in the shared config folder. Bob's store correctly said "nothing here" for her id. The SDK then found her file, and Bob's agent knew everything she had said.

The fix is one line in `env`: every run gets a config folder that's new and empty, and that is deleted afterwards.

```python
env={
    "ANTHROPIC_API_KEY": key.get_secret_value(),
    "CLAUDE_CONFIG_DIR": str(config_dir),  # a fresh TemporaryDirectory for each message
    ...
}
```

> **How it fits together:** there are now three walls between Bob and Alice's conversation. The register finds no conversation of his with that id. If that check had a bug, the store would only search his rows. If the code then resumed her id anyway, the disk would have nothing to find. Tests break the first check, then also make the code resume her id anyway, and Bob still learns nothing. Others test the store and the empty folder by themselves.

An empty config folder also means that the server can't use your own Claude login by accident. It needs an API key, and it refuses to start without one.

### When saving fails

A full disk doesn't stop the answer. The SDK tries `append` three times, then gives up, sends a `MirrorErrorMessage` and carries on. The user reads a perfectly good answer that the next message knows nothing about. So the service watches for that message and says so: `is_saved` in the reply is `false`.

```mermaid
flowchart TB
  accTitle: Step 5, transcripts live in the database
  accDescr: Before a run the SDK loads the transcript from the user's rows in the database into an empty folder. After the run the new entries go back to the database and the folder is deleted.
  D[("database: this user's rows")] -- "load" --> F["empty config folder"]
  F --> R["one agent run"]
  R -- "append" --> D
  R --> X["folder deleted"]
  R -- "is_saved" --> A["Answered"]
```

### Choice 5: where do conversations live, and when are they saved?

**Where the choice is made:** `session_store=`, `CLAUDE_CONFIG_DIR` in `env`, and `session_store_flush=`.

| You see | What it means |
|---|---|
| No `session_store` | Conversations live on one machine's disk, and end with it |
| A store, and no `CLAUDE_CONFIG_DIR` | The disk is still searched. Dangerous with several users |
| **A store per user and an empty config folder per run** | What the store says is final |
| `session_store_flush="batched"` (the default) | A turn is saved when it's over. After a crash in the middle, it's normally as if the message was never sent |
| `session_store_flush="eager"` | Entries are saved as they come. After a crash the agent knows it was interrupted |

I kept the default. A user whose message failed will send it again, and then it's better if the first try left nothing behind.

One thing to know before you move things around: the store's key contains the project's folder. Rename that folder, and the SDK doesn't find the old conversations any more.

## Step 6: live progress, and readers who leave

This section shows the answer while it's being written, and stops the work when nobody is there to read it.

An audit can take a while. FastAPI can send **server-sent events**, a simple format for a reply that arrives in pieces: a function that `yield`s, with `response_class=EventSourceResponse`. The events are models too:

```python
type Event = Annotated[Text | Step | Answered | Ended, Field(discriminator="kind")]


@app.post("/conversations/{conversation_id}/messages/stream", response_class=EventSourceResponse)
# shortened: the refusals it documents are left out
async def ask_and_watch(events: Annotated[Events, Depends(answering)]) -> AsyncIterable[Event]:
    async for event in events:
        yield event
```

`include_partial_messages=True` makes the SDK pass on text as the model writes it. A `Step` only names the tool. Its input stays on the server, because it contains the server's paths.

Two things change once a reply is a stream:

- **The status code is sent first.** If the agent fails halfway, the client has already seen a 200. So the last event says how it ended, `answered` or `ended`, and a client has to wait for it.
- **Refusals have to come before the stream.** The claim from step 4 is made in a dependency, `answering`. FastAPI runs that before it sends anything, so a busy conversation is still a real 409.

The dependency hides a detail that costs money when you get it wrong. The question is a parameter of the *dependency*, not of the endpoint. FastAPI starts a dependency even if the endpoint's own body turns out to be invalid. With the question in the endpoint, a request that ends in a 422 has already started a paid run.

### Who owns the run?

What should happen when the reader closes the tab? The first idea is a `finally` in the function that yields. It isn't dependable. If the client stops reading without hanging up, the function waits at a `yield`. When the connection then ends, nothing happens in the function until Python gets round to cleaning it up. The run goes on, and the conversation stays claimed.

So the request doesn't own the run. **One task per message owns it from the first step to the bill** ([`turns.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/609099b24c09d6aa9f0d415e1a22d4f5c8155af9/posts/05-serve-many-users/src/dep_doctor/turns.py), shortened):

```python
@asynccontextmanager
async def open(self, user, conversation_id, question) -> AsyncIterator[Events]:
    ...  # find, claim: may raise Refused
    send, receive = anyio.create_memory_object_stream[Event](math.inf)
    async with anyio.create_task_group() as group:
        group.start_soon(self._work, turn, send)
        with receive:
            yield receive
        # The response is over, or its reader is gone. If the agent still works, stop it.
        group.cancel_scope.cancel()
```

The task puts events into a stream without a size limit, so a slow reader never slows the agent down. The dependency holds the task, and FastAPI leaves the dependency of a streamed reply properly in every case: at the end, when the reader hangs up, and when a reader stopped reading long ago.

### Stopping politely

There are two ways to stop a run. In the lab they behaved very differently:

| | Cancel the `query()` | `client.interrupt()` |
|---|---|---|
| How fast | Claude Code may finish the reply it's writing first, for up to 5 seconds | A hundredth of a second |
| What it cost | You never find out. There's no result | A result with the cost so far |
| The conversation | Can go on | Can go on |

So the task uses `ClaudeSDKClient` and interrupts. This has a trap of its own (shortened: the real one also catches and logs errors):

```python
async def _stop(agent: Agent, turn: Turn) -> None:
    with anyio.move_on_after(STOP_SECONDS, shield=True):
        async with anyio.create_task_group() as group:
            # Read while interrupting. The answer to the interrupt sits behind whatever
            # is still in the SDK's buffer, so waiting for it alone can hang.
            group.start_soon(agent.interrupt)
            async for message in agent.receive_response():
                turn.note(message)
```

`shield=True` is there because this code runs while its own task is being cancelled. Without it, the first `await` would be cancelled as well.

> **From post 4:** there the client was closed at the first result, because a subagent could go on spending after the budget was gone ([choice 6](/blog/claude-agent-sdk-supervisor-subagents-and-pydantic-contracts/#choice-6-what-ends-each-part)). The habit is the same here: whoever starts a run also has to end it, and wait until it has ended.

```mermaid
flowchart TB
  accTitle: Step 6, one task owns the run
  accDescr: The request claims the conversation and starts a task. The task runs the agent and puts events in a stream that the request passes on. When the reader leaves, the task interrupts the agent, notes the cost and frees the conversation.
  Q["request: claim"] --> T["task: owns the run"]
  T -- "events" --> B["stream without a limit"]
  B --> U["reader"]
  U -. "leaves" .-> T
  T <--> R["one agent run"]
  T -- "interrupt, read to the result" --> R
  T --> S["settle: cost, conversation free"]
```

Stopping the *server* is the same problem again. uvicorn cancels open requests when it shuts down, and doesn't wait for them to clean up. The app's shutdown code does wait, until the last run is settled. And give uvicorn a `timeout_graceful_shutdown`. Without one, it waits for an open stream for ever.

### Choice 6: what happens when the reader leaves?

**Where the choice is made:** find the code that runs when a client disconnects. If there's none, somebody pays for answers that nobody reads.

| You see | What happens |
|---|---|
| A normal JSON endpoint | Nothing. In the lab the run went on to its end, and its answer was saved for the next message |
| A stream over `query()`, with no extra care | The run is cancelled, slowly, and its cost is unknown |
| Cleanup in the `finally` of the function that yields | Works for readers who hang up, and comes late for those who stopped reading |
| **A task that owns the run, held by a dependency with `yield`** | The run stops, and the cost is known |

Letting the run finish can be the better choice, for example when the work is expensive and the user will come back for it. Then do it on purpose: save the result where they can find it.

## Step 7: limits per user

This section makes sure that one user can't spend everybody's money, and finds out what "cost" really covers.

> **From post 4:** small limits give a reason, big ones only give an end ([choice 6](/blog/claude-agent-sdk-supervisor-subagents-and-pydantic-contracts/#choice-6-what-ends-each-part)). A service has three sizes: one message, one user, and the whole server.

**One message** has `max_turns=12`, `max_budget_usd=0.25` and a time limit of 120 seconds. The time limit is ours, because the SDK has none for a whole run (docs).

Here is the first surprise. **These limits start again with every message.** I wasn't sure whether a resumed conversation counts what it spent before. It doesn't. A conversation that had already cost more than its budget got a full new budget for the next message. So `max_budget_usd` says nothing about a conversation, and even less about a user. A hundred messages can cost a hundred budgets.

**One user** gets 1.00 US dollar per 24 hours by default. That needs a ledger, and we already have one: the `turns` table. The claim adds up the last 24 hours. The part that's easy to forget is the messages that are still running. Their cost isn't known yet, and three at once could each see an empty ledger. So a claim **reserves** the full budget of a message, and settling replaces the reservation with the real cost:

```python
spent = _one(
    connection,
    "SELECT COALESCE(SUM(COALESCE(cost_usd, reserved_usd)), 0) FROM turns "
    "WHERE owner = :owner AND started_at > :since",
    values,
)
if spent + limits.max_budget_usd > limits.daily_budget_usd + 1e-9:
    raise Refused("daily_limit", "you have reached your limit for 24 hours")
```

If the server dies in the middle, nobody settles. The reservation stays, and the user has paid the most it could have cost, not nothing.

**The whole server** has a limit on runs at once, because every run is a program with its own memory. In the lab one Claude Code process that was waiting for the model took 122 MB, and sixteen took 454 MB together. That counts shared memory once. `ps` counts it for every process, and shows about 2 GB. Real conversations need more. The docs suggest [1 GiB per agent](https://code.claude.com/docs/en/agent-sdk/hosting) as a starting point. The limits here are 4 in total and 2 per user, and they count over all server processes, because they're in the same transaction.

> **From post 1:** the advisory look-up ran as a separate MCP server over stdio ([part 4](/blog/claude-agent-sdk-walkthrough/#part-4-an-external-mcp-server-over-stdio-or-http)). Claude Code starts such a server for every run, so here it would be one more process per message. In this post both look-ups are in-process tools.

### What does `total_cost_usd` cover?

The second surprise. The result of a run has a field `total_cost_usd`, and I assumed it was the cost of the run. For a resumed conversation, it depends:

| How the run ended | What `total_cost_usd` covers |
|---|---|
| `query()`, read to the end | The whole conversation so far |
| `ClaudeSDKClient` with a store, closed at its first result | This message only |

The reason is one entry in the transcript with the running total, of type `cost-state`. Claude Code writes it when it exits. If you've closed the connection by then, it never reaches your store. The next run finds no old total, and starts from zero.

That suits a ledger, but it hung by a thread. An independent review of this code stopped the server with Ctrl-C while an answer was running. That signal reached Claude Code as well, which saved the total on its way out. From then on, every message in that conversation was charged for the old ones again. So this is the one entry that the store leaves out:

```python
if entry["type"] != "cost-state"
```

It's a small break with the rule that a store keeps everything. It's there on purpose, with a test, and it goes on the list of things to check when the SDK is updated.

```mermaid
flowchart TB
  accTitle: Step 7, the claim checks every limit
  accDescr: In one transaction the claim checks the owner, whether the conversation is free, the user's messages in progress, the user's money and the server's capacity. Then it reserves the budget of one message. Settling replaces the reservation with the real cost.
  M["message"] --> A{"yours and free?"}
  A -- "no" --> E1["404 or 409"]
  A -- "yes" --> B{"your limits ok?"}
  B -- "no" --> E2["429"]
  B -- "yes" --> C{"room on the server?"}
  C -- "no" --> E3["503"]
  C -- "yes: reserve $0.25" --> R["one agent run"]
  R --> S["settle: real cost"]
  S --> L[("ledger")]
  L -.-> B
```

### Choice 7: what is counted, and against whom?

**Where the choice is made:** next to each limit, ask three questions. What does it count, since when, and for whom?

| Limit | Counts | Starts again |
|---|---|---|
| `max_turns`, `max_budget_usd` | One run | With every message |
| A sum of `total_cost_usd` | Depends on how runs end, see above | Whenever your own code says so |
| A limit in memory | One server process | With every restart |
| **A ledger in the database, with reservations** | One user, over all conversations and processes | After 24 hours |

Budgets are checked between replies, so a message can end a little above its limit. The ledger records the real figure.

## How it all works together

This section follows one message through everything, because the order is half of the design.

```mermaid
flowchart TB
  accTitle: One message from start to finish
  accDescr: A request passes the login, the body check and the claim, each with its own refusal. Then one task runs the agent in an empty folder with the user's transcript and project. However the run ends, the program closes, the turn is settled and the last event is sent.
  Q["request"] --> L{"login ok? body ok?"}
  L -- "no" --> E1["401 or 422"]
  L -- "yes" --> C{"claim ok?"}
  C -- "no" --> E2["404, 409, 429 or 503"]
  C -- "yes" --> R["run: user's transcript, user's project, empty config folder"]
  R -- "answered, a limit, an error" --> X["close the program"]
  R -- "reader left, time is up, shutdown" --> I["interrupt"]
  I --> X
  X --> S["settle: cost, conversation free"]
  S --> F["last event"]
```

| Protection | What it stops | If it isn't there |
|---|---|---|
| Owner in every query | Reading on in someone's conversation | The id is the password |
| Store per user, empty config folder | The same, when the first check has a bug | The disk hands out old conversations |
| `verbatim_prompts`, hook on every path | Reading other people's files | One `@` in a message is enough |
| Claim in the database | Two answers at once | Turns vanish without an error |
| Lease with an end | A conversation that stays blocked after a crash | It's stuck for ever |
| One task per run | Runs without an owner | You pay for answers nobody reads |
| Reservation | Several messages sharing the last cent | The daily limit is only a suggestion |

Four things to remember about how they depend on each other:

1. **The lease has to outlast the run.** Its length is the time limit plus 90 seconds for stopping, closing and saving. If it ended while a run was still going, two runs could share a conversation again. So a time limit is also what makes the claim safe.
2. **Settle after closing, answer after settling.** Any other order lets the next message in too early.
3. **The daily limit needs the message limit.** A reservation is only worth something if a run can't spend much more than was reserved.
4. **A stop has to find out what it cost.** Otherwise hanging up early would be a way to get work done for free.

## Reading someone else's agent service

This section turns the choices into questions for the next agent service you review. It continues the checklists from [post 3](/blog/claude-agent-sdk-read-any-script/#the-checklist) and [post 4](/blog/claude-agent-sdk-supervisor-subagents-and-pydantic-contracts/#reading-someone-elses-supervisor).

1. **How does a message find its conversation?** Search for `continue_conversation`, `resume` and `ClaudeSDKClient`. A client in a global variable is a finding.
2. **Who says it's theirs?** Follow the id from the request to `resume=`. Is there an owner check on the way, and does the owner come from the login?
3. **What happens to two at once?** Look for a lock. Then ask how many processes there are.
4. **Where are the transcripts?** Look for `session_store` and `CLAUDE_CONFIG_DIR`. A store without the second still searches the disk.
5. **What can a message do besides being read?** Look for `verbatim_prompts=True`.
6. **Who stops a run that nobody waits for?** Look for `interrupt()`, for a time limit, and for the code that runs at shutdown.
7. **What does each limit count?** `max_budget_usd` is per message. If there's a sum of `total_cost_usd` somewhere, check what it adds up.
8. **What does a client see when it fails?** Look for `is_error`, and for raw error texts in replies.

## What this does not protect against

This section lists what still gets through.

- **A stolen token.** The login is a stand-in without expiry or a way to revoke a token, and there's no encryption. Use a real one, behind HTTPS.
- **A hole in the path check or in Claude Code.** All runs belong to one system user, so the hook is the only wall between their files. For users you don't trust, give every run its own sandbox or container.
- **A project that lies.** Text in a user's files can talk the agent into a wrong answer. It can only do that in its owner's conversation and with its owner's budget.
- **Someone who leaves the plain route.** The service also has `/messages` without a stream. There, a run goes on to its end and is paid for, even if the client hangs up. Its answer is saved for the next message.
- **A message sent twice.** If a client gives up waiting and sends its question again, it asks twice and pays twice.
- **Long conversations.** The whole history goes to the model with every message, so later messages cost more.
- **More than one machine.** SQLite is a file on one disk. For several servers, put Postgres or something like it behind the same Protocols.
- **Old data.** Nothing is ever deleted. Decide how long you keep conversations, and write the job that removes them.
- **`kill -9`.** The lease and the reservation handle the database. A temporary copy of the transcript stays in `/tmp`, though. The Claude Code process normally ends within a few seconds by itself, but in the lab I found one that hadn't.

And the agent itself can still be wrong. [Post 6](/blog/why-ai-agents-fail-and-how-to-stop-it-in-code/) looks at how agents fail, and at which of those failures code can stop.

## Testing a service without an API key

This section shows how to test two users, a crash and a reader who walks away, with no model.

> **From post 4:** a scripted server on localhost plays the model, and decides its answer from the request it gets ([testing](/blog/claude-agent-sdk-supervisor-subagents-and-pydantic-contracts/#testing-a-team-without-an-api-key)). Everything else is real.

For a service, one scripted answer is worth more than any other: *repeat every user message you were sent*. It turns "does it remember?" and "can Bob see it?" into a comparison of two strings ([`test_conversations.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/609099b24c09d6aa9f0d415e1a22d4f5c8155af9/posts/05-serve-many-users/tests/integration/test_conversations.py), shortened):

```python
async def test_a_conversation_survives_a_restart(start: Start) -> None:
    async with start() as service:
        shop = await service.alice.start("shop")
        await service.alice.answer(shop, "before")
    async with start() as service:  # a new server on the same database
        assert await service.alice.answer(shop, "after") == "before | after"
```

`start()` runs the app in a real uvicorn on a free port. That matters here. A test client that calls the app directly never hangs up, never reads slowly and never gets a SIGTERM.

Then break your own code and see whether a test notices. I removed the path hook, `verbatim_prompts`, the empty config folder, the owner in the store and the wait at shutdown, one at a time. A few tests passed at first and had to be made stricter. One "slow reader" was so fast that everything it didn't read fitted into the network buffers.

[`test_sdk_facts.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/609099b24c09d6aa9f0d415e1a22d4f5c8155af9/posts/05-serve-many-users/tests/integration/test_sdk_facts.py) tests the SDK and not the service: that a store is searched before the disk, that budgets start again, what the cost covers. When you raise a version, run it first.

One opt-in test talks to the real model. It sends three messages and costs up to about 0.75 US dollars, plus whatever answer is being written when a limit is reached:

```bash
export ANTHROPIC_API_KEY=...
DEP_DOCTOR_TESTS_USE_LIVE_API=true uv run pytest -m live -s
```

## Dos and don'ts

✅ **Do** resume by an id you control, and store its owner next to it.

✅ **Do** take the user from the login, never from the body or the URL.

✅ **Do** give every run an empty `CLAUDE_CONFIG_DIR`, even with a session store.

✅ **Do** set `verbatim_prompts=True` when the prompt is something a user typed.

✅ **Do** claim a conversation in the database before you answer, with an end time.

✅ **Do** let one task own each run, and settle the bill in that task.

✅ **Do** interrupt and read at the same time.

✅ **Do** reserve money before a run and settle it afterwards.

✅ **Do** test with a real server, two users and a client that misbehaves.

❌ **Don't** use `continue_conversation=True` or a shared client on a server.

❌ **Don't** treat a session id as proof of anything.

❌ **Don't** rely on a lock in memory if there could ever be a second process.

❌ **Don't** believe that a store which returns nothing ends the search.

❌ **Don't** take `max_budget_usd` for a limit per conversation or per user.

❌ **Don't** add up `total_cost_usd` before you know what it covers.

❌ **Don't** put the request body in the endpoint when a dependency starts the paid work.

❌ **Don't** ship the demo login.

## Versions

| Tool or package | Version | Where it comes from |
|---|---|---|
| claude-agent-sdk | 0.2.200 | `pyproject.toml` pin |
| Claude Code CLI | 2.1.353 | Bundled inside claude-agent-sdk 0.2.200 |
| fastapi | 0.168.5 | `pyproject.toml` pin; the API and its event streams |
| uvicorn | 0.58.0 | `pyproject.toml` pin; the server |
| pydantic | 2.14.4 | `pyproject.toml` pin; every request, reply and event |
| pydantic-settings | 2.16.4 | `pyproject.toml` pin; all configuration |
| httpx2 | 2.18.1 | `pyproject.toml` pin; PyPI and OSV.dev |
| anyio | 4.16.0 | `pyproject.toml` pin; tasks, streams and time limits |
| SQLite | the one in Python's `sqlite3` | Needs 3.38 or newer for `->>` |
| pytest | 9.2.0 | dev pin |
| mypy | 2.5.0 | dev pin, strict mode |
| ruff | 0.17.8 | dev pin |
| uv | 0.14.0 | `required-version` in `pyproject.toml` |
| Python | 3.12, 3.13, 3.14 | CI matrix; `requires-python = ">=3.12"` |
| Compared with | claude-agent-sdk 0.2.205, CLI 2.1.358 | The same offline tests, run once |
| Repository | commit `609099b` | What the code, tables and links here describe |

The exact dependency tree is in [`uv.lock`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/609099b24c09d6aa9f0d415e1a22d4f5c8155af9/posts/05-serve-many-users/uv.lock), and `uv sync --frozen` installs exactly that. [`docs/architecture.md`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/609099b24c09d6aa9f0d415e1a22d4f5c8155af9/posts/05-serve-many-users/docs/architecture.md) covers every piece with code references.

## The pyproject.toml this post was written against

This is the full [`pyproject.toml`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/609099b24c09d6aa9f0d415e1a22d4f5c8155af9/posts/05-serve-many-users/pyproject.toml) at that commit:

```toml
[project]
name = "dep-doctor-serve-many-users"
version = "0.5.0"
description = "dep-doctor, post 5: the audit agent as a FastAPI service where every user has private, ordered, saved conversations."
readme = "README.md"
license = "MIT"
license-files = ["LICENSE"]
requires-python = ">=3.12"
dependencies = [
    "claude-agent-sdk==0.2.200",
    "anyio==4.16.0",
    "fastapi==0.168.5",
    "httpx2==2.18.1",
    "pydantic==2.14.4",
    "pydantic-settings==2.16.4",
    "uvicorn==0.58.0",
]

[project.scripts]
dep-doctor-server = "dep_doctor.server:main"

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
"os.environ".msg = "Read config through dep_doctor.config.Settings, built once in server.main()."
"os.environb".msg = "Read config through dep_doctor.config.Settings, built once in server.main()."
"os.getenv".msg = "Read config through dep_doctor.config.Settings, built once in server.main()."
"os.getenvb".msg = "Read config through dep_doctor.config.Settings, built once in server.main()."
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
