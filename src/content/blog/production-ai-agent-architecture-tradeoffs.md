---
title: "System architecture for production AI agents: three designs and what each one costs you"
description: For internal software with a few hundred users a day. One example, a purchase request agent, drawn as C4 diagrams and built up from one process to workers and a managed platform, with the tradeoffs of every part, the load arithmetic, access, and what happens when things break.
pubDate: 2027-01-02
isDateHidden: true
topic: building-agents
tags: [system-architecture]
---

**In short:** companies want to give their employees AI agents, programs in which an AI model works through a task step by step and uses other software to do it. Getting one to work in a demo is quick. This post is about the decisions that come next: how to arrange the parts around it so that a whole company can rely on it.

**The problem it solves:** an agent that helps employees buy things can order the same laptop twice, spend money nobody approved, or show one department's budget to another. It can also be buried under so much infrastructure that a small team can't run it. Both mistakes are made early, when somebody picks a design because it's popular, or because a much larger company uses it.

**The answer this post gives:** not one correct design, because there isn't one. It compares three good ones on the same example, says what each gives you and what you pay for it, and names the conditions under which each one wins. It's for software used inside a company by a few hundred people a day. That size changes the answer more than most advice admits.

**What it's based on:** the official documentation, specifications and studies linked in the text. Where I give my own opinion, I say so. The example company is made up, and so are the numbers about its load. The arithmetic is shown, so you can put in your own.

The rest of this post is for developers.

---

You know how to build a Python service, and you're new to running agents. You won't need a repository for this post. The few snippets are there to make an idea exact.

Three habits hold all the way through:

- **Every new part starts with a box** that says why it's needed, what you have to choose, and where it bites. What it is and how it works come after that.
- **Every step adds one thing** to the design before it. Parts with an orange border are new in that step.
- **Every design gets its price.** If I can't name what a choice costs, I haven't understood it.

## Contents

- [How to read the diagrams](#how-to-read-the-diagrams)
- [The example: Purchase Desk](#the-example-purchase-desk)
- [Do you need an agent at all?](#do-you-need-an-agent-at-all)
- [How much load is a few hundred users?](#how-much-load-is-a-few-hundred-users)
- [Design 1: one service and Postgres](#design-1-one-service-and-postgres)
  - [Step 1: the agent runs inside the request](#step-1-the-agent-runs-inside-the-request)
  - [Step 2: the request becomes a row](#step-2-the-request-becomes-a-row)
  - [Step 3: a person approves, and code places the order](#step-3-a-person-approves-and-code-places-the-order)
  - [Inside the service](#inside-the-service)
  - [What design 1 costs you](#what-design-1-costs-you)
- [Design 2: workers that save their progress](#design-2-workers-that-save-their-progress)
  - [Step 4: the agent moves out of the web service](#step-4-the-agent-moves-out-of-the-web-service)
  - [Step 5: every step is saved](#step-5-every-step-is-saved)
  - [What design 2 costs you](#what-design-2-costs-you)
- [Design 3: a managed agent platform](#design-3-a-managed-agent-platform)
  - [Step 6: somebody else runs the agent](#step-6-somebody-else-runs-the-agent)
  - [What design 3 costs you](#what-design-3-costs-you)
- [The three designs side by side](#the-three-designs-side-by-side)
- [Whose permissions does the agent use?](#whose-permissions-does-the-agent-use)
- [When things break](#when-things-break)
  - [The process dies in the middle](#the-process-dies-in-the-middle)
  - [The model provider is down](#the-model-provider-is-down)
  - [A step runs twice](#a-step-runs-twice)
- [How I would choose](#how-i-would-choose)
- [Dos and don'ts](#dos-and-donts)
- [Appendix: decision records](#appendix-decision-records)
- [Versions](#versions)
- [The pyproject.toml the snippets were checked with](#the-pyprojecttoml-the-snippets-were-checked-with)
- [What I couldn't check](#what-i-couldnt-check)

## How to read the diagrams

This section explains the notation once, so the diagrams can do their job later.

**Why bother with a notation?** Most architecture arguments I've seen are two people looking at the same boxes and meaning different things: a Python module, a process, a product. The [C4 model](https://c4model.com/diagrams) fixes that by drawing a system at separate levels of zoom. This post uses three of its four, plus a picture of one scenario over time:

| Level | Question it answers | Here |
|---|---|---|
| **1. System context** | Who uses it, and what does it talk to? | Purchase Desk as one box |
| **2. Container** | What runs, and what stores data? | One per design, so you can compare them |
| **3. Component** | What's inside one of those? | The one service of design 1 |
| **Dynamic** | What happens, in which order? | Access and failures |

One trap: a **container** in C4 is "an application or a data store". The site adds ["Not Docker!"](https://c4model.com/abstractions/container) for good reason. The fourth level, code, is left out. C4 itself says that context and container diagrams are enough for most teams.

The colours are the same in every C4 diagram:

| Key | Meaning |
|---|---|
| Dark blue, round ends | A person |
| Mid blue | Something that runs, and that you run |
| Cylinder | Data that you store |
| Light blue | A component, inside something that runs |
| Green | Something that a vendor runs for you |
| Grey | Another system, outside this one |
| Orange border | New in this step |

## The example: Purchase Desk

This section introduces the system that all three designs have to serve.

An employee types: *"We need a 27 inch monitor for Priya, who starts on the 12th. Under $400."* Today somebody searches the catalogue, asks vendors for quotes, reads the PDFs, checks the budget, fills in a form, waits for a manager, and types it all into the ERP, the system that holds the company's orders and budgets. Purchase Desk does the searching, reading and typing. The manager still decides.

```mermaid
---
config:
  flowchart:
    wrappingWidth: 260
---
flowchart TB
  accTitle: System context diagram for Purchase Desk
  accDescr: An employee asks for something and a manager approves it. Purchase Desk reads the catalogue, budgets and vendor quotes, calls a language model, and places orders in the ERP.
  emp(["Employee<br/>[Person]<br/>Asks for something"]):::person
  mgr(["Manager<br/>[Person]<br/>Approves or refuses"]):::person
  desk["Purchase Desk<br/>[Software system]<br/>Finds options, drafts the<br/>order, gets it approved"]:::system
  sso["Company login<br/>[External system]<br/>Knows who is who"]:::external
  erp["ERP<br/>[External system]<br/>Budgets and orders"]:::external
  quotes["Vendor quotes<br/>[External system]<br/>PDFs and web pages"]:::external
  llm["Model provider<br/>[External system]<br/>Runs the language model"]:::external
  emp -->|"Describes a need, HTTPS"| desk
  mgr -->|"Decides, HTTPS"| desk
  desk -->|"Checks logins, OIDC"| sso
  desk -->|"Reads budgets, places orders, REST"| erp
  desk -->|"Reads quotes, HTTPS"| quotes
  desk -->|"Asks what to do next, HTTPS"| llm
  classDef person fill:#08427b,stroke:#052e56,color:#ffffff
  classDef system fill:#1168bd,stroke:#0b4884,color:#ffffff
  classDef external fill:#6b6b6b,stroke:#4a4a4a,color:#ffffff
```

Nothing in that picture says "agent". That's the point of starting here: whatever you build inside the box, these four facts stay true, and they drive every tradeoff below.

1. **One step can't be undone.** An order that's placed is placed.
2. **The system waits for people.** A run of the agent takes minutes. A manager takes a day.
3. **It reads text that strangers wrote.** A vendor's PDF can contain anything, including instructions aimed at the model.
4. **It depends on a provider it doesn't control.** The model will sometimes be slow, overloaded or gone.

## Do you need an agent at all?

This section looks for the least clever thing that works, because every step up costs something you'll pay on every run.

Anthropic's [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents) draws the useful line. In a **workflow**, models and tools are "orchestrated through predefined code paths". In an **agent**, the model "dynamically" directs its own process. The same article recommends "finding the simplest solution possible", and warns that autonomy means higher costs and "the potential for compounding errors".

I think of it as a ladder with four rungs:

| Rung | What it gives you | What it costs you | Wins when |
|---|---|---|---|
| **Plain code:** a form and rules | The same answer every time. Cheap, fast, easy to test | People have to fit their request into your form | The input is already structured |
| **One model call** | Turns messy language into fields | Sometimes wrong, so each answer needs a check | The mess is only at the entrance |
| **Workflow:** fixed steps, some of them model calls | You know the steps, the cost and where it failed | Every new case needs a developer | You can draw the flowchart in advance |
| **Agent:** the model picks the next step | Handles cases nobody foresaw | Cost and time vary from run to run, and it's harder to test and to explain | You can't draw the flowchart, *and* a mistake is cheap to catch |

Four questions settle most cases:

1. **Is the input really messy language?** If a dropdown would do, use a dropdown.
2. **Did you try the boring version?** Without its score you can't say what the agent adds.
3. **How many mistakes are tolerable?** "None" is an answer, and it means that a person or a rule has the last word.
4. **Is there a cheap check?** Agents fit best where checking an answer is much easier than finding it.

**For Purchase Desk the answer is a mix.** Finding a good option in catalogues and quotes is open-ended, and a person can check the result in a minute. That part earns an agent. It proposes one order and lists what it rejected. Whether $389 is under the budget is subtraction. Who approves is a rule. Placing the order is one API call that has to be exactly right.

```mermaid
---
config:
  flowchart:
    wrappingWidth: 260
---
flowchart TB
  accTitle: Which steps of a purchase need an agent
  accDescr: Only finding and comparing options is done by an agent. Reading the request is one model call. Checking the budget, approval and placing the order are code and people.
  A["Read the request<br/>one model call"]:::model
  B["Find and compare options<br/>agent"]:::agent
  C["Check budget and policy<br/>code"]:::code
  D["Approve<br/>a person"]:::person
  E["Place the order<br/>code"]:::code
  A --> B --> C --> D --> E
  classDef model fill:#fff3bf,stroke:#b08900,color:#000000
  classDef agent fill:#ffd8a8,stroke:#d9480f,color:#000000
  classDef code fill:#d0ebff,stroke:#1971c2,color:#000000
  classDef person fill:#08427b,stroke:#052e56,color:#ffffff
```

The model proposes, and code decides. In all three designs the model has no way to place an order.

This is also what teams do in practice. [Measuring Agents in Production](https://arxiv.org/html/2512.04123v3) interviewed 20 teams and surveyed practitioners. 80% of its case studies use structured workflows and not open-ended planning, and 68% of the deployed systems in the survey run at most ten steps before a person steps in. The authors' summary is that organizations "deliberately trade capability for controllability". (Their respondents lean towards the authors' own networks, so read it as a picture of practice, not as proof that it's right.)

**What you give up** by keeping the agent small: it can't rescue a case your fixed steps didn't foresee, such as a purchase that needs two approvals from two countries. Somebody will handle those by hand. I'd accept that until you've counted them.

## How much load is a few hundred users?

This section does the arithmetic, because it decides which infrastructure you can leave out.

Assume 300 people a day, two requests each. That's 600 runs. One hour is busier than the rest and gets 20% of them. A run makes 12 model calls and takes 150 seconds from start to draft. An average call sends 15,000 tokens (pieces of words) and gets 500 back. Approval takes a day on average. These are my assumptions, not measurements. Replace them with yours.

[Little's law](https://en.wikipedia.org/wiki/Little%27s_law) turns that into the number that matters: how many things are in the system at once is how fast they arrive, times how long each one stays.

```python
class Load(BaseModel):
    runs_per_day: int = 600
    peak_hour_share: float = 0.20
    run_seconds: float = 150
    calls_per_run: int = 12
    tokens_in_per_call: int = 15_000
    approval_days: float = 1.0

    def running_at_peak(self) -> float:
        return self.runs_per_day * self.peak_hour_share / 3600 * self.run_seconds

    def waiting_for_a_person(self) -> float:
        return self.runs_per_day * self.approval_days

    def tokens_in_per_minute(self) -> float:
        runs_per_minute = self.runs_per_day * self.peak_hour_share / 60
        return runs_per_minute * self.calls_per_run * self.tokens_in_per_call
```

| Question | Arithmetic | Answer |
|---|---|---|
| Agents running at once, in the busy hour | 120 ÷ 3,600 × 150 | **5** |
| The same, in a burst four times as dense | 5 × 4 | **20** |
| Requests waiting for a manager | 600 per day × 1 day | **600** |
| Database writes, at 30 rows per run | 120 × 30 ÷ 3,600 | **1 per second** |
| Input tokens, in the busy hour | 2 runs a minute × 12 × 15,000 | **360,000 per minute** |

**Look at the first and the third line.** Five are running and six hundred are waiting. Your scaling problem isn't computing power. It's remembering six hundred unfinished things for days, across every deployment and crash. That one comparison shapes all three designs.

The load is also light in a way ordinary services aren't. A running agent spends nearly all its time waiting for the model, so one async Python process can hold twenty of them. That's true as long as the rest doesn't block. Reading a large PDF does, and it freezes your web pages too, so give that to a separate process.

**Money is the other surprise.** Take Claude Sonnet 5.6 at its [list price](https://platform.claude.com/docs/en/about-claude/pricing) per million tokens: $2 in, $10 out, $2.50 to write to the prompt cache and $0.10 to read from it. An agent sends its whole history again with each call. The **prompt cache** lets the provider keep the part that hasn't changed and charge a fraction for it. I assume 80% comes from there. It only works from the start of the prompt up to the first difference, so a timestamp in the first line makes everything after it full price.

| Per run | Without cache | With 80% read from cache |
|---|---|---|
| Input, 180,000 tokens | $0.36 | 36,000 written: $0.09, and 144,000 read: $0.014 |
| Output, 6,000 tokens | $0.06 | $0.06 |
| **One run** | **$0.42** | **$0.16** |
| **A month:** 21 days, 12,600 runs | **about $5,300** | **about $2,070** |

Two things follow. Getting the cache right saves about $3,200 a month here, which I'd expect to be more than any infrastructure choice in this post. And the limit you meet first is none of your servers: a Claude API account in the lowest regular tier allows [2,000,000 uncached input tokens a minute but only $500 a month](https://platform.claude.com/docs/en/api/rate-limits). At $0.16 a run, that's about 3,000 runs, or five working days. The next tier's $1,000 isn't enough either. Sort out the account before the cluster.

**What this size lets you leave out**, in my judgment:

| You can skip | Because | You give up | Come back to it when |
|---|---|---|---|
| A message broker such as Kafka or RabbitMQ | One write a second fits in a Postgres table | Fan-out to many consumers, very high rates | Other systems need your events |
| A Kubernetes cluster of its own | Two or three processes run anywhere | Automatic scaling, and a standard your platform team may insist on | The company already runs one. Then use it |
| A separate vector database | Postgres can search a catalogue of this size | Specialised ranking at large scale | You search millions of documents |
| One service per agent | One team, one release | Separate releases for separate teams | A second team owns an agent |
| Running in two regions at once | Ten minutes of downtime is annoying here, not expensive | Surviving the loss of a region | Somebody puts a price on that hour |

**What it doesn't let you leave out:** logins, backups, a record of who approved what, time limits, and protection against doing something twice. None of those depends on how many users you have. One double order needs only one user.

## Design 1: one service and Postgres

This section builds the smallest design that I'd put in front of a whole company, in three steps.

### Step 1: the agent runs inside the request

We start with one process that does everything while the employee waits.

> **New part: the agent loop.**
>
> **Why:** someone has to call the model, run the tool it asks for, hand back the result and repeat until there's an answer.
>
> **Choices:** write the loop yourself, or use an SDK. Your own is short, and you understand every line, but you maintain it. An SDK gives you permissions, sessions and context handling, and ties you to its releases. In the study above, 17 of the 20 teams interviewed had built their own, while 61% of the people surveyed used a framework.
>
> **Gotchas:** a loop has no natural end. Without a limit on steps, seconds *and* money it can run until somebody notices. Set all three in configuration, outside the prompt.

> **New part: tools.**
>
> **Why:** the model can only produce text. Tools are the functions through which it sees the catalogue, the budget and the quotes.
>
> **Choices:** plain Python functions in the same process, or separate servers that speak MCP, the Model Context Protocol, a standard way to offer tools to agents. Functions are simpler to test and deploy. An MCP server pays off when a second agent, or another team, needs the same tool. Until then it's one more thing to secure and run.
>
> **Gotchas:** a broad tool is a broad permission. `run_sql(query)` can read every budget in the company. `budget_left()` can read one number, as long as your code fills in *whose*. If the model fills it in, it can ask for everybody's. OWASP's advice is the same: [avoid open-ended extensions](https://genai.owasp.org/llmrisk/llm062025-excessive-agency/).

```mermaid
---
config:
  flowchart:
    wrappingWidth: 260
---
flowchart TB
  accTitle: Container diagram, step 1, the agent runs inside the request
  accDescr: One FastAPI process takes the request, runs the agent and answers, calling the model provider, the vendor quotes and the ERP.
  emp(["Employee<br/>[Person]"]):::person
  subgraph desk["System: Purchase Desk"]
    app["Purchase service<br/>[Container: FastAPI]<br/>Screens, login, agent loop, tools"]:::container
  end
  llm["Model provider<br/>[External system]"]:::external
  quotes["Vendor quotes<br/>[External system]"]:::external
  erp["ERP<br/>[External system]"]:::external
  emp -->|"Asks and waits, HTTPS"| app
  app -->|"Next step? HTTPS"| llm
  app -->|"Reads quotes, HTTPS"| quotes
  app -->|"Reads budget, REST"| erp
  class app new
  classDef person fill:#08427b,stroke:#052e56,color:#ffffff
  classDef container fill:#1f6fb5,stroke:#174f80,color:#ffffff
  classDef external fill:#6b6b6b,stroke:#4a4a4a,color:#ffffff
  classDef new stroke:#f76707,stroke-width:5px
```

The employee asks, waits two and a half minutes and reads the options. For a pilot with ten colleagues that's the right design. It keeps nothing, so there's nothing to back up. (If your agent holds a conversation, even this small version can mix people up. [Serving an agent to many users](/blog/claude-agent-sdk-serve-many-users-with-fastapi/) covers that.)

It breaks on fact 2. Nobody keeps a browser tab open for a day until the manager answers. Proxies cut long requests off. And when the process restarts, every run in it is gone without a trace.

### Step 2: the request becomes a row

Now the request gets a life of its own, outside the browser and outside the process.

> **New part: a Postgres database.**
>
> **Why:** six hundred unfinished purchases have to survive crashes and deployments, and people want to see where theirs is.
>
> **Choices:** what to save. Saving the *business state* (who asked, what was proposed, who approved) gives you something people can query and auditors can read. Saving the *conversation* with the model lets you continue it, but it's large, its format belongs to a library, and it's a poor answer to "what did we approve?". I'd save the first as proper columns, always, and the second as a blob you could lose.
>
> **Gotchas:** quotes and requests contain personal and commercial data, so decide how long each column lives before the first row is written. And a status that only code can change is worth more than one the model reports.

The service saves the request, answers at once with a link, and runs the agent in the background. The page asks for the status every few seconds.

> **New part: a runner with a lease.**
>
> **Why:** a background task dies with its process, and nobody hears about it. Something has to notice and start the work again.
>
> **Choices:** a job library, or one SQL statement. FastAPI's own docs suggest ["other bigger tools"](https://fastapi.tiangolo.com/tutorial/background-tasks/) for heavy work that doesn't have to share the process. At one write a second, a statement does it. A runner **claims** a row for a limited time, called a lease. If the lease runs out, the next free runner takes the row. A long lease is simple, and a crash goes unnoticed for as long as it lasts. A short one that the runner keeps renewing notices sooner, and is one more thing to get right.
>
> **Gotchas:** the lease has to be longer than the agent's own time limit, or two runners work on one request. And a request that crashes its runner will do it again, so count the tries.

```sql
UPDATE requests
SET status = 'running', attempt = attempt + 1, lease_until = now() + interval '5 minutes'
WHERE id = (
    SELECT id FROM requests
    WHERE attempt - excused < 3
      AND (status = 'queued' OR (status = 'running' AND lease_until < now()))
      AND (not_before IS NULL OR not_before < now())
    ORDER BY created_at
    LIMIT 1
    FOR UPDATE SKIP LOCKED
)
RETURNING id, attempt
```

`SKIP LOCKED` is what makes this safe with several runners. Each skips rows that another has locked. The [Postgres docs](https://www.postgresql.org/docs/current/sql-select.html) call the result "an inconsistent view of the data", unsuitable for general work, and name the one thing it's good for: "multiple consumers accessing a queue-like table".

The claim is the easy half. Three more statements belong to it:

- **Save the result with `WHERE id = $1 AND attempt = $2 AND status = 'running'`.** A slow runner can come back after someone else took over. Its update then matches no row, and its answer is dropped.
- **Give up out loud.** After the third try, nothing claims the row any more. A second statement has to turn such rows into `failed` and show them to a person. Without it they say "running" forever.
- **Don't count what isn't the request's fault.** If the model provider is down, put the row back, add one to `excused` and set `not_before` to a few minutes from now. Otherwise a short outage uses up every request's three tries.

```mermaid
---
config:
  flowchart:
    wrappingWidth: 260
---
flowchart TB
  accTitle: Container diagram, step 2, the request becomes a row
  accDescr: The service saves each request in Postgres, runs the agent in the background and lets the employee look at the status.
  emp(["Employee<br/>[Person]"]):::person
  subgraph desk["System: Purchase Desk"]
    app["Purchase service<br/>[Container: FastAPI]<br/>Screens, login, agent loop, tools"]:::container
    db[("Requests<br/>[Container: PostgreSQL]<br/>Status, proposal, attempts")]:::container
  end
  llm["Model provider<br/>[External system]"]:::external
  quotes["Vendor quotes<br/>[External system]"]:::external
  erp["ERP<br/>[External system]"]:::external
  emp -->|"Asks, looks again later, HTTPS"| app
  app -->|"Claims and saves, SQL"| db
  app -->|"Next step? HTTPS"| llm
  app -->|"Reads quotes, HTTPS"| quotes
  app -->|"Reads budget, REST"| erp
  class db new
  classDef person fill:#08427b,stroke:#052e56,color:#ffffff
  classDef container fill:#1f6fb5,stroke:#174f80,color:#ffffff
  classDef external fill:#6b6b6b,stroke:#4a4a4a,color:#ffffff
  classDef new stroke:#f76707,stroke-width:5px
```

Notice what this design does after a crash: **it starts the run again from the beginning.** That sounds crude. Look at the price, though. Each lost run costs up to $0.16, and its owner waits up to five minutes for the lease to run out, and then for the new run. A crash in the busy hour takes about five runs with it, so call it 80 cents. Design 2 will spend real effort to avoid exactly that loss. Whether the effort is worth it is a question of arithmetic, not of taste.

### Step 3: a person approves, and code places the order

The proposal is ready. This step turns it into an order without giving the agent the power to buy.

> **New part: the approval gate.**
>
> **Why:** the order can't be undone, and the agent has been reading strangers' text. Somebody accountable has to decide, on exactly what will happen.
>
> **Choices:** what needs a person. Ask for everything, and you're safest until people stop reading. Microsoft's red team, which attacks such systems to test them, found that getting round human approval was ["the most consistently exploited failure mode"](https://microsoft.com/en-us/security/blog/2026/06/04/updating-taxonomy-failure-modes-agentic-ai-systems-year-red-teaming-taught-us), among other ways by wearing people down. It recommends approval in tiers, by how reversible a step is and how much damage it can do. So: a $30 cable by rule, a $400 monitor by the manager, a $20,000 server by the manager and finance. A rule needs a ceiling per person and per day as well. Otherwise fifty cables pass where one server wouldn't.
>
> **Gotchas:** an approval has to be tied to one exact order. If anything changes afterwards, it no longer counts. Other things change while it waits, too: the budget may have gone to somebody else, and a quote runs out. So check both again when the click arrives. All of it has to be code, because a model can be talked into "the manager already agreed".

```python
class ProposedOrder(Contract):  # Contract: frozen, unknown fields forbidden
    request_id: UUID
    vendor_id: str
    item: str
    quantity: PositiveInt
    unit_price_cents: PositiveInt
    currency: str
    cost_centre: str
    deliver_to: str

    def fingerprint(self) -> str:
        return sha256(self.model_dump_json().encode()).hexdigest()


class Approval(Contract):
    fingerprint: str  # of the exact order that the manager saw
    approver: str
    expires_at: datetime


def refusal(
    order: ProposedOrder, approval: Approval, approvers: frozenset[str], now: datetime
) -> Refusal | None:
    if approval.fingerprint != order.fingerprint():
        return "changed_since_approval"
    if approval.approver not in approvers:
        return "may_not_approve"
    if now >= approval.expires_at:
        return "expired"
    return None
```

`approvers` comes from the policy: who may approve this amount for this department, without the person who asked.

The manager's page shows the order that the fingerprint was made from, taken from the database and not from the model's summary of it. One trap is hidden in the fingerprint: add a field to `ProposedOrder`, and six hundred waiting approvals no longer match after the next release. Save the exact JSON that was approved, with a version number, and compare that.

> **New part: the order sender.**
>
> **Why:** "approved" and "ordered" are two systems. If the process dies between them, the order is either missing or, after a careless retry, placed twice.
>
> **Choices:** call the ERP directly from the approval click, or write "this order is owed" in the same transaction as the approval and let a small loop send it. The direct call is simpler and tells the manager at once whether it worked. The second, known as an **outbox**, survives a crash at any point. Its price is that bad news comes late: the manager has closed the page when the ERP says no.
>
> **Gotchas:** the loop *will* send some orders twice, because it can't tell a lost order from a lost reply. Each order therefore needs a key that stays the same on every try ([more on that later](#a-step-runs-twice)). And it has to tell "try again" from "refused", or it will repeat a refused order forever. A refusal goes to a person.

My [document ingestion pipeline](/blog/idempotent-ingestion-pipeline/#when-workers-die-the-reconciler) uses the same trick for files: the row is the promise, and a loop keeps it.

```mermaid
---
config:
  flowchart:
    wrappingWidth: 260
---
flowchart TB
  accTitle: Container diagram for design 1, one service and Postgres
  accDescr: One FastAPI service holds screens, the agent, the approval gate and the order sender. Postgres holds requests, approvals and orders owed. Only the order sender places orders in the ERP.
  emp(["Employee<br/>[Person]"]):::person
  mgr(["Manager<br/>[Person]"]):::person
  subgraph desk["System: Purchase Desk, design 1"]
    app["Purchase service<br/>[Container: FastAPI]<br/>Screens, agent, approval gate,<br/>order sender"]:::container
    db[("Requests<br/>[Container: PostgreSQL]<br/>Status, proposals, approvals,<br/>orders owed, audit record")]:::container
  end
  llm["Model provider<br/>[External system]"]:::external
  quotes["Vendor quotes<br/>[External system]"]:::external
  erp["ERP<br/>[External system]"]:::external
  emp -->|"Asks, HTTPS"| app
  mgr -->|"Approves one exact order, HTTPS"| app
  app -->|"Claims and saves, SQL"| db
  app -->|"Next step? HTTPS"| llm
  app -->|"Reads quotes, HTTPS"| quotes
  app -->|"Reads budgets, places orders, REST"| erp
  class app,db new
  classDef person fill:#08427b,stroke:#052e56,color:#ffffff
  classDef container fill:#1f6fb5,stroke:#174f80,color:#ffffff
  classDef external fill:#6b6b6b,stroke:#4a4a4a,color:#ffffff
  classDef new stroke:#f76707,stroke-width:5px
```

**This is design 1, complete.** One thing to deploy, one thing to back up. The six hundred waiting requests are six hundred rows, and they use no computing power at all.

### Inside the service

This section zooms in to where the walls inside that one process belong.

**Why draw this level at all?** Because these walls decide how hard it will be to move to design 2 or 3. If they're in the right place, moving means replacing one component. Five of the six boxes you've met. This is the sixth:

> **New part: the policy.**
>
> **Why:** budgets, limits and the question of who may approve come up in three places. If each place has its own version, they'll disagree.
>
> **Choices:** plain Python functions, or a table of rules that finance can edit. Functions are tested and released like all your code. A table changes without a release, and also without your tests. I'd start with functions and move the limits, not the logic, into a table once finance asks.
>
> **Gotchas:** rules change while requests wait. Save which version of them was used, or nobody can explain an old decision.

```mermaid
---
config:
  flowchart:
    wrappingWidth: 260
---
flowchart TB
  accTitle: Component diagram for the Purchase service
  accDescr: The runner claims requests, asks the agent for a proposal and has policy check it. The gate asks policy whether the approval counts. Only the order sender places orders in the ERP.
  subgraph svc["Container: Purchase service"]
    routes["Routes<br/>[Component: FastAPI]<br/>Login, forms, status"]:::component
    runner["Runner<br/>[Component: asyncio task]<br/>Claims a request, sets limits"]:::component
    gate["Approval gate<br/>[Component: Python]<br/>Checks the fingerprint"]:::component
    agent["Agent<br/>[Component: AgentRunner]<br/>Finds, compares options"]:::component
    policy["Policy<br/>[Component: Python]<br/>Budget, who approves"]:::component
    sender["Order sender<br/>[Component: OrderSystem]<br/>Sends orders owed"]:::component
  end
  llm["Model provider<br/>[External system]"]:::external
  db[("Requests<br/>[Container: PostgreSQL]")]:::container
  erp["ERP<br/>[External system]"]:::external
  routes -->|"Passes a decision"| gate
  runner -->|"Asks for a proposal"| agent
  runner -->|"Has it checked"| policy
  gate -->|"Allowed? In budget?"| policy
  routes -->|"Which budget?"| policy
  agent -->|"Next step? HTTPS"| llm
  routes -->|"Saves request, SQL"| db
  runner -->|"Claims, saves, SQL"| db
  gate -->|"Saves order, SQL"| db
  sender -->|"Reads orders, SQL"| db
  policy -->|"Reads budgets, REST"| erp
  sender -->|"Places the order, REST"| erp
  classDef component fill:#a5d0f7,stroke:#5d82a8,color:#000000
  classDef container fill:#1f6fb5,stroke:#174f80,color:#ffffff
  classDef external fill:#6b6b6b,stroke:#4a4a4a,color:#ffffff
```

Two arrows are missing on purpose. None goes from the agent to the order sender, and none from the agent to the gate. The agent returns a `ProposedOrder`, and that's all it can do. (Its read-only tools are left out of the picture.)

Be honest about how strong that wall is. The model can't cross it. A hijacked library could, because the key for the ERP is in the same process. If that worries you, run the sender as a process of its own, with its own credentials. Design 3 gives you that separation by itself.

Two of the boxes are Python `Protocol`s, so that what's behind them can change:

```python
class AgentRunner(Protocol):
    async def propose(self, request_id: UUID, text: str) -> ProposedOrder: ...


class OrderSystem(Protocol):
    async def place(self, order: ProposedOrder, key: UUID) -> PlacedOrder: ...
```

The first is what you swap when the agent moves to another machine or another company. It can also hide [a team of agents](/blog/claude-agent-sdk-supervisor-subagents-and-pydantic-contracts/), and nothing around it would notice. The second is what a test replaces. **The cost** is an extra layer that looks silly while there's one implementation. I'd pay it for these two and for nothing else.

### What design 1 costs you

| You get | You pay |
|---|---|
| One process and one database. One person can understand and run it | A release cuts off runs that outlast the shutdown limit, which is [30 seconds by default in Kubernetes](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/). Raise it to five minutes, and runs of 150 seconds finish. With runs of an hour, that stops working |
| A crash costs under a dollar | Starting over is only cheap while runs are short and only *read* |
| The approval is a row, so waiting is free | A question halfway through a run means saving the conversation by hand, or splitting the run in two |
| Tests need a database and a fake model, nothing more | A tool that eats memory takes the web pages down with it |
| You could move any part later | No protection against a dangerous tool, such as running code the model wrote |

**It wins when** runs take a few minutes, they only read until a person approves, and one team owns it all.

**It loses when** runs get long, when they change things along the way, or when the agent needs a machine of its own to play on. The next two designs answer those, in that order.

## Design 2: workers that save their progress

This section changes what happens when something stops halfway: from "start again" to "carry on".

Imagine that Purchase Desk grows. It now negotiates: it mails three vendors for a better price, waits two days, compares the replies, books a delivery slot and then writes the proposal. A run takes days. It has sent mail that can't be unsent. Starting again would mail the vendors twice. You could still cut the work into short runs with a row between them, and for one waiting point I would. With three or four, you're writing design 2 by hand.

### Step 4: the agent moves out of the web service

First we separate the part that answers people from the part that does the work.

> **New part: a worker process.**
>
> **Why:** web requests and agent runs want opposite things. One has to answer in milliseconds and restarts whenever you release. The other runs for a long time and hates restarts.
>
> **Choices:** how work gets from one to the other. A table in the Postgres you already have keeps the request and its job in one transaction, so neither can exist without the other. A broker handles far higher rates and many kinds of consumer, and you have to deal with the moment when the row is saved and the message isn't. At one write a second I'd take the table. The same code that claimed rows in step 2 now runs in its own process.
>
> **Gotchas:** you now have two things to release, and for a while an old worker will read rows that a new web service wrote. Only add columns, and remove them a release later.

```mermaid
---
config:
  flowchart:
    wrappingWidth: 260
---
flowchart TB
  accTitle: Container diagram, step 4, the agent moves to a worker
  accDescr: The web service saves requests and decisions in Postgres. A separate worker claims them, runs the agent and sends orders.
  emp(["Employee<br/>[Person]"]):::person
  mgr(["Manager<br/>[Person]"]):::person
  subgraph desk["System: Purchase Desk"]
    web["Web service<br/>[Container: FastAPI]<br/>Screens, approval gate"]:::container
    db[("Requests and jobs<br/>[Container: PostgreSQL]")]:::container
    worker["Agent worker<br/>[Container: Python]<br/>Agent loop, tools, order sender"]:::container
  end
  llm["Model provider<br/>[External system]"]:::external
  erp["ERP<br/>[External system]"]:::external
  emp -->|"Asks, HTTPS"| web
  mgr -->|"Approves, HTTPS"| web
  web -->|"Saves work to do, SQL"| db
  web -->|"Reads budgets, REST"| erp
  worker -->|"Claims work, SQL"| db
  worker -->|"Next step? HTTPS"| llm
  worker -->|"Places orders, REST"| erp
  class worker new
  classDef person fill:#08427b,stroke:#052e56,color:#ffffff
  classDef container fill:#1f6fb5,stroke:#174f80,color:#ffffff
  classDef external fill:#6b6b6b,stroke:#4a4a4a,color:#ffffff
  classDef new stroke:#f76707,stroke-width:5px
```

(Vendor quotes and the company login are left out from here on, to keep the diagrams small. Both are still there.)

This step helps with one problem of design 1: you can release the web pages ten times a day without touching a run. It doesn't help a run survive its own worker. That's the next step.

### Step 5: every step is saved

Now a run can stop anywhere and carry on somewhere else.

> **New part: durable execution.**
>
> **Why:** when a run has sent mail and waited for two days, "start again" isn't an option any more.
>
> **Choices:** three ways to do it.
> 1. **By hand:** a `steps` table, one row per finished step. Nothing new to learn, and right for three or four steps. By the tenth you've written a poor version of the next two.
> 2. **A library** in your process, such as [DBOS](https://docs.dbos.dev/architecture), which saves each step in Postgres, with "no infrastructure required besides Postgres". It's the smallest change, and your database carries everything.
> 3. **A separate service**, such as [Temporal](https://docs.temporal.io/self-hosted-guide/small-deployment). It brings a server, its own databases and a web page where you can watch every run. It serves many teams and languages. You run it, or pay for the hosted version.
>
> **Gotchas:** a step can still run twice. The code between the steps must always take the same path. And old runs wake up in new code. Each of them gets a paragraph below.

```mermaid
---
config:
  flowchart:
    wrappingWidth: 260
---
flowchart TB
  accTitle: Container diagram for design 2, workers that save their progress
  accDescr: The web service saves requests in Postgres. Workers run the agent as a workflow and save the result of each step, so that another worker can carry on after a crash.
  emp(["Employee<br/>[Person]"]):::person
  mgr(["Manager<br/>[Person]"]):::person
  subgraph desk["System: Purchase Desk, design 2"]
    web["Web service<br/>[Container: FastAPI]<br/>Screens, approval gate"]:::container
    db[("Requests<br/>[Container: PostgreSQL]<br/>Business state, audit record")]:::container
    worker["Agent workers, two or more<br/>[Container: Python + workflow library]<br/>Each step runs, then is saved"]:::container
    steps[("Progress<br/>[Container: PostgreSQL]<br/>Inputs and results of every step")]:::container
  end
  llm["Model provider<br/>[External system]"]:::external
  erp["ERP<br/>[External system]"]:::external
  emp -->|"Asks, HTTPS"| web
  mgr -->|"Approves, HTTPS"| web
  web -->|"Saves, SQL"| db
  web -->|"Starts a run, wakes it up, SQL"| steps
  web -->|"Reads budgets, REST"| erp
  worker -->|"Saves and reads steps, SQL"| steps
  worker -->|"Saves proposals, SQL"| db
  worker -->|"Next step? HTTPS"| llm
  worker -->|"Places orders, REST"| erp
  class worker,steps new
  classDef person fill:#08427b,stroke:#052e56,color:#ffffff
  classDef container fill:#1f6fb5,stroke:#174f80,color:#ffffff
  classDef external fill:#6b6b6b,stroke:#4a4a4a,color:#ffffff
  classDef new stroke:#f76707,stroke-width:5px
```

This is the version with a library. With a separate service, a server of its own stands between your processes and the right cylinder. The order sender has become a step of the workflow.

The two cylinders can be one Postgres server. They're drawn apart because the left one is yours to design, and the right one belongs to the library. Drawn apart, they also show a gap. The web service saves the approval on the left and wakes the run on the right. If it dies in between, the order is approved and nobody sends it. With DBOS you can keep both in one database and [send the wake-up in the same transaction](https://docs.dbos.dev/python/reference/client). With a separate service you can't, so keep the loop from step 3: it wakes the run for every approval that nothing has happened to.

How it works is the same everywhere. Your function is a list of steps. The result of each one is saved. After a crash the function runs again from the top, but finished steps hand back their saved results and don't run. The first unfinished step is where real work starts again.

**Gotcha 1: a step can run twice.** A worker can finish a step and die before saving that it did. DBOS says that steps ["are tried at least once"](https://docs.dbos.dev/python/tutorials/workflow-tutorial) and never again once they're saved. Temporal says its activities ["follow an at-least-once execution model"](https://docs.temporal.io/develop/python/best-practices/error-handling). For writes to your own Postgres the window can be closed, by saving the step and your data in one transaction. For a call to somebody else's system it only gets smaller.

For our mails that means "rarely twice" and not "never". Most mail systems take no key. So save "about to send" first, and after a crash let a person look at the unclear ones. And notice what this agent has become: it reads strangers' text, knows the budget and sends mail. That's the combination the section on [permissions](#whose-permissions-does-the-agent-use) warns about. Let code choose the address, and keep the budget out of what the agent sees while it writes.

**Gotcha 2: the function between the steps must always take the same path.** Replaying only works if the second run asks for the same steps in the same order. A model call, the time or a random number belongs *inside* a step. An agent is fine with this, which surprises people: the model's choices are unpredictable, but once they're saved, they're just data.

**Gotcha 3: old runs meet new code.** A run that started on Monday wakes up on Wednesday, in code you changed on Tuesday. For DBOS, ["any change in what steps run or the order in which steps run"](https://docs.dbos.dev/python/tutorials/upgrading-workflows) breaks it. Both products have answers, such as keeping old workers alive until their runs end, or marking changes in the code. Both answers are work that design 1 never asks for. The longer your runs, the more of it you have.

Two smaller ones to know before you choose:

- **Histories have a size limit.** Temporal stops a workflow at [51,200 events or 50 MB](https://docs.temporal.io/workflow-execution/limits), and warns at 10 MB. Save a 15,000-token conversation (about 60 KB) at each of 200 steps, and you're at 12 MB. Save a reference to large things, not the things.
- **"Only a library" has small print.** With several DBOS machines, somebody has to notice that one died and hand its runs to another. Its Conductor service does that, and hosting Conductor yourself [needs a license for production](https://docs.dbos.dev/conductor/self-hosting/hosting-conductor). Without it you arrange the recovery yourself.

### What design 2 costs you

| You get | You pay |
|---|---|
| A crash costs one step, not one run | Rules about what may stand between the steps, and people who know them |
| A run can wait for days in the middle and still know everything | Old runs in new code, with every release |
| Every step is on record, which helps when you look for a mistake | That record holds quotes, prompts and names. It needs the same care as your main tables |
| Releases no longer kill runs | Three things to run, counting the database, and five with a separate service and its own |
| Retries and time limits come with it | Retries you didn't write, which can multiply with the ones you did |

**It wins when** runs are long, or change things in the outside world along the way, or stop in the middle to ask.

**It loses when** a run is short and only reads. Then you've bought insurance that costs more than the thing it insures. At 600 runs a day, if one in a hundred crashes, design 1 wastes about a dollar a day.

## Design 3: a managed agent platform

This section gives the running of the agent to somebody else, and looks at what stays with you.

Now imagine a different growth. Vendors send spreadsheets with hundreds of lines, and the agent is best at them when it can write and run a little Python. Code that a model wrote, after reading a stranger's file, must not run next to your database password. You need a sealed place for it.

> **New part: a sandbox.**
>
> **Why:** the agent's code may be wrong, or may have been suggested by a vendor's file. It has to be able to fail, or misbehave, without reaching anything of yours.
>
> **Choices:** a container that you lock down is quick to start and shares the host's kernel, so a flaw there is a way out. A small virtual machine per run is a stronger wall, and harder to operate. A managed one is somebody else's work and somebody else's rules.
>
> **Gotchas:** the network is the hole people forget. Code that can reach any address can send your file there. Allow the addresses it needs and no others. And its files vanish with it, so copy out what you want to keep.

You could build that. I wouldn't ask a team of three to.

### Step 6: somebody else runs the agent

> **New part: a managed agent runtime.**
>
> **Why:** you want sandboxes, long sessions and a working agent loop, and you don't want to become the team that operates them.
>
> **Choices:** how much you hand over.
> - **They run your container.** [Amazon Bedrock AgentCore Runtime](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/agents-tools-runtime.html) and [hosted agents in Microsoft Foundry](https://learn.microsoft.com/en-us/azure/foundry/agents/concepts/hosted-agents) take your code, with your framework, and give each session its own virtual machine. You keep the agent loop, and with it the work on it.
> - **They run the loop too.** [Claude Managed Agents](https://platform.claude.com/docs/en/managed-agents/overview) gives you a "pre-built, configurable agent harness". You send a task and receive events. There's the least to build, and the most to take as it comes: it runs Claude models only.
>
> **Gotchas:** the platform keeps the *session*. It doesn't know what a purchase is. Your requests, approvals and orders still need a database of your own, and the two have to agree.

```mermaid
---
config:
  flowchart:
    wrappingWidth: 260
---
flowchart TB
  accTitle: Container diagram for design 3, a managed agent platform
  accDescr: Your web service and Postgres keep requests, approvals and orders. The vendor runs the agent session with an isolated machine for its code. Your service runs the tools that touch company systems.
  emp(["Employee<br/>[Person]"]):::person
  mgr(["Manager<br/>[Person]"]):::person
  subgraph desk["System: Purchase Desk, design 3"]
    web["Purchase service<br/>[Container: FastAPI]<br/>Screens, approval gate, order<br/>sender, company tools"]:::container
    db[("Requests<br/>[Container: PostgreSQL]<br/>Business state, session ids,<br/>audit record")]:::container
  end
  subgraph cloud["Vendor's platform"]
    session["Agent session<br/>[Managed service]<br/>Agent loop, conversation"]:::managed
    box["Sandbox<br/>[Managed service]<br/>Sealed machine for one session"]:::managed
  end
  erp["ERP<br/>[External system]"]:::external
  emp -->|"Asks, HTTPS"| web
  mgr -->|"Approves, HTTPS"| web
  web -->|"Saves, SQL"| db
  web -->|"Starts a session, sends tool results, HTTPS"| session
  session -->|"Asks for company tools, events"| web
  session -->|"Runs code"| box
  web -->|"Reads budgets, places orders, REST"| erp
  class session,box new
  classDef person fill:#08427b,stroke:#052e56,color:#ffffff
  classDef container fill:#1f6fb5,stroke:#174f80,color:#ffffff
  classDef external fill:#6b6b6b,stroke:#4a4a4a,color:#ffffff
  classDef managed fill:#2b8a3e,stroke:#1b5e2a,color:#ffffff
  classDef new stroke:#f76707,stroke-width:5px
```

Follow the arrow from the session back to your service. When the agent wants a budget, it asks, and *your* code looks it up. The vendor never holds a key to the ERP. It's slower than a direct connection and more to write, and I'd do it anyway for anything that can change something.

**What the small print says**, because it differs from product to product and decides more than the feature lists do:

| Ask | AgentCore Runtime | Foundry hosted agents | Claude Managed Agents |
|---|---|---|---|
| **What's sealed off?** | A small virtual machine per session. With the Instances option, a server in your own account per session | A sandbox per session, isolated as a virtual machine | A sandbox in Anthropic's cloud, or on your own infrastructure |
| **How long does it live?** | [Up to 8 hours, or 14 days](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-sessions.html) with its Instances option. Stops after 15 idle minutes by default | Idle limit of 2 to 240 minutes. State is saved, and deleted after 30 days of inactivity | The conversation stays until you delete it. The [sandbox's files go after 30 days](https://platform.claude.com/docs/en/managed-agents/events-and-streaming), used or not |
| **Which models?** | Any | Documented for those in Microsoft's Foundry catalogue | Claude |
| **Something to check first** | By default, files vanish with the machine | Supports Python and C# | In beta. [Not eligible](https://platform.claude.com/docs/en/managed-agents/overview) for HIPAA agreements. Zero data retention only if you [run the whole service yourself](https://platform.claude.com/docs/en/managed-agents/self-hosted-data-and-access), which you have to ask for. Hosting only the sandbox isn't enough |

**Is it expensive?** Not at this size. Claude Managed Agents charges $0.08 for an hour in which a session is running, on top of the tokens. 12,600 runs of 150 seconds are 525 hours, so about **$42 a month**, next to about $2,070 for tokens. Waiting for a manager costs nothing, because an idle session isn't billed. AgentCore charges by processor and memory and [doesn't bill the processor while it waits](https://aws.amazon.com/bedrock/agentcore/pricing/) for the model, while memory still counts. Foundry does [bill idle time](https://learn.microsoft.com/en-us/azure/foundry/agents/concepts/hosted-agents), until the session is suspended. So don't compare these platforms on price. Compare them on control, on where your data goes, and on the hours your team gets back.

### What design 3 costs you

| You get | You pay |
|---|---|
| Sealed machines for dangerous tools, on the first day. The agent and the key for orders live in separate systems | Your quotes and prompts live in one more company's system, under its rules for keeping data |
| A working loop, with sessions that survive your releases | When the loop does something odd, you can read its events and not its code |
| The vendor's people get up at night | And you wait for them. Your outage ends when theirs does |
| Improvements arrive by themselves | So do changes in behaviour. You need tests that notice, such as the ones in [my post on evals](/blog/from-vibes-to-metrics-langfuse-evals/) |
| Less to build | Moving away means rebuilding what the platform did. The more of it you use, the more there is to rebuild |

**It wins when** the agent needs a sandbox, sessions are long, the team is small, and the company already trusts that vendor with this data.

**It loses when** your quotes and budgets may not be kept by another company, when you need a feature or a model the platform doesn't have, or when your runs are so simple that the platform is the most complicated part of the system.

## The three designs side by side

This section puts the designs next to each other, first by who runs what, then by what you care about.

```mermaid
---
config:
  flowchart:
    wrappingWidth: 260
---
flowchart TB
  accTitle: Who runs what in each design
  accDescr: In all three designs you run the screens, approvals and orders. The agent loop, saved progress and sandbox move from your own code to a library and then to a vendor.
  subgraph d1["System: design 1"]
    direction TB
    a1["Screens, approval,<br/>orders<br/>[you]"]:::container
    b1["Agent loop<br/>[you, same process]"]:::container
    c1["Progress<br/>[none, starts over]"]:::none
    e1["Sandbox<br/>[none]"]:::none
    a1 ~~~ b1 ~~~ c1 ~~~ e1
  end
  subgraph d2["System: design 2"]
    direction TB
    a2["Screens, approval,<br/>orders<br/>[you]"]:::container
    b2["Agent loop<br/>[you, own process]"]:::container
    c2["Progress<br/>[library or service]"]:::library
    e2["Sandbox<br/>[none]"]:::none
    a2 ~~~ b2 ~~~ c2 ~~~ e2
  end
  subgraph d3["System: design 3"]
    direction TB
    a3["Screens, approval,<br/>orders<br/>[you]"]:::container
    b3["Agent loop<br/>[vendor, or you in<br/>the vendor's cloud]"]:::managed
    c3["Progress<br/>[vendor]"]:::managed
    e3["Sandbox<br/>[vendor]"]:::managed
    a3 ~~~ b3 ~~~ c3 ~~~ e3
  end
  classDef container fill:#1f6fb5,stroke:#174f80,color:#ffffff
  classDef library fill:#fff3bf,stroke:#b08900,color:#000000
  classDef managed fill:#2b8a3e,stroke:#1b5e2a,color:#ffffff
  classDef none fill:#f1f3f5,stroke:#868e96,color:#000000,stroke-dasharray:5 4
```

Blue is yours, yellow comes from a library or service that you operate, green is the vendor's, and dashed means the design does without it.

The top row is the same in all three. **No design takes the screens, the approval and the order off your hands**, and for Purchase Desk that's where the money is. The designs differ in everything below it.

These ratings are my judgment, for this example at this size:

| What you care about | Design 1: one service | Design 2: workers | Design 3: managed |
|---|---|---|---|
| **Time to a first version** | Shortest | Longer | Short, plus the vendor's security review |
| **Things you operate** | 2 | 3 to 5 | 2, and a vendor |
| **After a crash** | Starts the run again | Carries on at the last saved step | The session is the vendor's to recover |
| **Waiting for people between runs** | Free, it's a row | Free | Free |
| **Waiting for people in the middle of a run** | By hand, or split the run | Its strength | Possible, while the session lives |
| **Running code the model wrote** | Needs a sandbox added | Needs a sandbox added | Its strength |
| **Changing the code while runs are open** | Easy | The hard part | Easy for your part. Theirs isn't up to you |
| **Seeing why it did something** | Your logs, if you wrote them | Every step is saved | The vendor's events |
| **Changing the model provider** | Yours to decide | Yours to decide | Depends on the platform |
| **Where the data goes** | Your database and the model provider | The same | Also the platform |
| **New hires need to know** | Python and SQL | Also the rules of replay | Also the vendor's product |

No column wins every row. If one did, the other two wouldn't exist.

**You can mix them.** Design 1 can send only the spreadsheets to a managed sandbox. Design 2 can wrap only the order step and leave the agent to start over. The designs are corners of a map, and most real systems sit somewhere between them.

## Whose permissions does the agent use?

This section decides what the agent is allowed to see and do, a question that no choice of design answers for you.

> **New part: an identity for the agent.**
>
> **Why:** the ERP wants to know who's asking. Whatever you answer decides who can see whose budget, and whose name stands in the log when something goes wrong.
>
> **Choices:** act as the employee, act as the agent's own account, or split the two. The table below has the price of each.
>
> **Gotchas:** the token that proves who somebody is lasts about an hour. An approval takes a day, and even a run that starts over after a crash has lost it. Any design that acts "as the employee" later has to say where that permission comes from.

| | As the employee | As its own account | Split: read as one, write as the other |
|---|---|---|---|
| **How** | The employee's token is exchanged for one that's valid for the ERP | The agent has its own credentials | Employee's rights to read, a narrow account to order |
| **You get** | It can't see more than the person in front of it. The ERP enforces that, not you | Works at night and after days of waiting. One thing to switch off | Each half where it's strongest |
| **You pay** | Nothing works once their token has run out. Every system behind it has to support it | It can see everything that *anyone* may ask about, so your code has to filter. One mistake shows Bob's budget to Alice | Two mechanisms to set up, and a rule for which is used when |
| **Wins when** | A person is there, and the data differs from person to person | Scheduled work, or data that everyone may see | People start it, and something happens later |

The guidance points the same way as the table. OWASP's list of agent risks says to [run actions in the user's context](https://genai.owasp.org/llmrisk/llm062025-excessive-agency/), with the fewest rights needed, and to have the systems behind the agent check permissions instead of leaving it to the model. Its newer list for agents adds [short-lived, narrow credentials for each task](https://genai.owasp.org/agentic-applications-2026/asi03-identity-and-privilege-abuse/). Microsoft's Entra documentation says when to use which: the on-behalf-of flow when a signed-in user started the work, and ["app-only access for autonomous work"](https://learn.microsoft.com/en-us/entra/agent-id/agent-oauth-protocols).

**For Purchase Desk I'd split, and read early.** The service reads the budget with the employee's rights *while the employee is there*, and saves that one number with the request. The agent works from the saved number, so a run can start over without anybody's token. When the manager clicks, the service reads the budget again, this time with the manager's rights, because a day has passed. The order itself is placed by a narrow account that can create orders and nothing else, and only the order sender has its key.

What it costs: for a day, the number on file can be out of date. The other way would be to store the employee's token, encrypted, until the run is done. That keeps everything fresh and gives you a table of secrets to protect.

```mermaid
sequenceDiagram
  accTitle: Dynamic diagram, reading as the person and ordering as the service
  accDescr: The employee's token is exchanged for an ERP token to read the budget, which is saved with the request. A day later the manager approves, the budget is read again with the manager's rights, and the order sender uses its own account to place the order.
  actor P as Employee, Manager
  participant S as Purchase service
  participant L as Company login
  participant R as ERP
  P->>S: Employee asks, token
  S->>L: Exchange that token
  L-->>S: ERP token, employee
  S->>R: Read budget as employee
  Note over S: Budget saved, token dropped
  Note over P,S: Agent runs, a day passes
  P->>S: Manager approves, token
  S->>L: Exchange that token
  L-->>S: ERP token, manager
  S->>R: Read budget as manager
  Note over S: Order owed, token dropped
  S->>L: Order sender's own login
  L-->>S: Token, create orders only
  S->>R: Place order as sender
  Note over R: Order names both people
```

Three traps on the way:

- **Don't pass the employee's token along.** If your tools are MCP servers, the specification forbids it outright: a server must accept only tokens issued for itself, and ["MUST NOT pass through the token it received"](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization/security-considerations). Exchange it for a new one. [RFC 8693](https://datatracker.ietf.org/doc/html/rfc8693) describes how, with a token that can name both the person and whoever acts for them.
- **Don't save a token so that it lasts until the approval.** Microsoft's access tokens live [60 to 90 minutes by default](https://learn.microsoft.com/en-us/entra/identity-platform/configurable-token-lifetimes). A table full of long-lived ones is a prize for a thief.
- **Don't let the three dangerous powers meet in one session.** Meta calls its version the [Agents Rule of Two](https://ai.meta.com/blog/practical-ai-agent-security/): an agent that works unsupervised should have at most two of these: it reads untrusted text, it can reach private data, it can change things or send them out. Ours reads vendors' PDFs and sees a budget. So it gets no way to order, and none to send anything to an address of its own choosing. That last one is easily forgotten. A tool that fetches any web page can carry a budget out in the address.

> **New part: the audit record.**
>
> **Why:** half a year later somebody asks why the company bought this, and who said yes.
>
> **Choices:** rows in your own database, written in the same transaction as the change they describe, or a separate log system. Rows can't go missing on their own. A separate system is harder for an insider to tamper with. Start with rows that the service may add and never change, and copy them out daily if somebody needs that second promise.
>
> **Gotchas:** a log file written separately will lack exactly the line you need. And the record holds names and prices, so it needs a date on which it's deleted.

For every order, keep:

| Field | Why |
|---|---|
| Who asked, and in which words | The start of the chain |
| The exact order, and its fingerprint | What was approved, not what was discussed |
| Who approved, when, and under which rule | Accountability |
| Which account placed it, and the ERP's order number | Joins your record to theirs |
| The model, the prompt's version and the id of the run | Lets you find out *why* |

For the last row, [my post on logs, traces and replay](/blog/claude-agent-sdk-log-trace-checkpoint-and-replay/) goes further.

## When things break

This section takes the three designs through the same accidents.

| What happens | Design 1 | Design 2 | Design 3 |
|---|---|---|---|
| **The process dies in the middle of a run** | The lease runs out, and its runs start over | Another worker carries on at the first unsaved step | Your side: read the session's events again. Their side: theirs to fix |
| **You release a new version** | Runs finish if the shutdown limit allows, or start over | Runs pause and go on, if old and new code fit together | Sessions go on without you |
| **The model provider is down** | Requests go back into the table, and don't lose a try | Runs wait in the middle | The platform may be down with it |
| **A step runs twice** | Reading twice is harmless. Orders need a key | Orders need a key, and mails can't have one | Orders need a key |
| **The manager never answers** | The request expires, by a date in its row | A timer in the workflow fires | The date in your row. The session may be gone |
| **The platform itself is down** | There's none | The workflow service, if you run one | Everything new stops |

The last row is the one people forget: whatever you add to be more reliable is one more thing that can fail. Three of these accidents need more than a table cell.

### The process dies in the middle

**The choice is between starting over and carrying on,** and now there are numbers for it. Starting over costs the work done so far. Carrying on costs the discipline of design 2, every day, whether anything crashes or not.

- **Start over** while a run is short, cheap and only reads.
- **Carry on** once a run does something that can't be repeated, or has waited for a person, or costs real money. A run of an hour and $20 is a different conversation.

Carrying on has a cost that's easy to miss: it also preserves mistakes. An agent that got lost on step 6 resumes, faithfully, at step 7, still lost. A fresh start sometimes does better.

### The model provider is down

> **New part: a plan for a missing model.**
>
> **Why:** it will happen during working hours. If a service is available 99.5% of the time, it's away for 3.6 hours in a month of 30 days.
>
> **Choices:** four, from cheap to expensive.
> 1. **Wait and try again.** Right for most internal tools. People accept "we'll mail you when it's done".
> 2. **The same model by another route.** Claude, for example, is offered by Anthropic and through the large cloud providers. You need a second contract and a second setup, and it only counts if you test it.
> 3. **Another model.** It survives the loss of a whole provider. But your prompts were tuned for the first one, so without a score for both you don't know what you're falling back to.
> 4. **No model.** Show the plain form. It's ugly, and it always works. I'd build this one first.
>
> **Gotchas:** retries multiply. Anthropic's Python SDK already [tries up to three times](https://platform.claude.com/docs/en/api/errors). Put a workflow step with three tries around it, and a queue with three tries around that, and one request becomes 27 calls to a service that's asking you to slow down. Pick one layer to do the retrying, and turn the others off.

Not every error is worth repeating. An overloaded server will recover. A used-up monthly budget answers with the same 429 as a rate limit, and it will go on doing so [until the month ends](https://platform.claude.com/docs/en/api/rate-limits).

### A step runs twice

This is the accident that buys two monitors, and no design prevents it. The sender places an order, the ERP accepts it, and the reply gets lost. From the sender's side that looks exactly like an order that never arrived.

```mermaid
sequenceDiagram
  accTitle: Dynamic diagram, a lost reply and an order that is placed once
  accDescr: The order sender places an order with a key. The ERP creates it but the reply is lost. The sender tries again with the same key and gets the same order number.
  participant D as Requests, Postgres
  participant S as Order sender
  participant R as ERP
  S->>D: Which orders are owed?
  D-->>S: Order, key K
  S->>R: Place order, key K
  Note over R: Creates PO-1, remembers K
  R--xS: Reply is lost
  Note over S: Crash, or timeout
  S->>D: Which orders are owed?
  D-->>S: The same order, key K
  S->>R: Place order, key K
  Note over R: Knows K, creates nothing
  R-->>S: PO-1
  S->>D: Done: PO-1
```

The key is made once, when the order is approved, and saved in the same row. So it's the same on every try, whoever tries:

```python
class ErpOrders:
    def __init__(self, client: httpx2.AsyncClient) -> None:
        self._client = client

    async def place(self, order: ProposedOrder, key: UUID) -> PlacedOrder:
        reply = await self._client.post(
            "/orders",
            json=order.model_dump(mode="json"),
            headers={"Idempotency-Key": str(key)},
        )
        reply.raise_for_status()
        return PlacedOrder.model_validate(reply.json())
```

- **Never let the model make the key.** It would invent a new one on the second try.
- **A corrected order is a new order.** It needs a new approval and a new key. With the old key you'd get the old answer, or an error.
- **Ask how long the other side remembers.** Stripe's v1 API removes keys once they're [at least 24 hours old](https://docs.stripe.com/api/idempotent_requests). An order that's retried after a long weekend could go through twice.
- **If the ERP doesn't know such keys,** write your request's id into a field of the order, and search for it before you try again. That leaves a gap. Two senders can search at the same moment, so let only one send at a time. And even one can search too early, while its first order is still on its way, so wait longer than the ERP's own time limit. Then compare the two lists once a day, because this is less safe than a key.

Agents fail in other ways too, such as reporting success without doing the work. Those look the same in all three designs. I've written about [what code can do against them](/blog/why-ai-agents-fail-and-how-to-stop-it-in-code/).

## How I would choose

This section turns the tradeoffs into questions. The answers are yours, and the recommendation at the end is mine.

```mermaid
---
config:
  flowchart:
    wrappingWidth: 260
---
flowchart TB
  accTitle: Which design to start with
  accDescr: If you can draw the steps in advance, write a workflow. If runs change things or wait several times halfway, choose workers, otherwise one service. Then, if the model must run its own code, add a managed sandbox or platform when a vendor may keep the data, and otherwise a sandbox that you run.
  Q1{"Can you draw the<br/>steps in advance?"}
  Q2{"Does a run change things<br/>or wait, several times?"}
  Q3{"Must it run code<br/>the model wrote?"}
  Q4{"May a vendor keep<br/>the data?"}
  W["A workflow, no agent<br/>Any design, usually 1"]:::plain
  D1["Design 1<br/>One service and Postgres"]:::container
  D2["Design 2<br/>Workers, saved progress"]:::container
  OK["Done"]:::plain
  D3["Design 3, or a managed<br/>sandbox for that one tool"]:::managed
  S["Add a sandbox<br/>that you run"]:::library
  Q1 -- "yes" --> W
  Q1 -- "no" --> Q2
  Q2 -- "no" --> D1
  Q2 -- "yes" --> D2
  D1 --> Q3
  D2 --> Q3
  Q3 -- "no" --> OK
  Q3 -- "yes" --> Q4
  Q4 -- "yes" --> D3
  Q4 -- "no" --> S
  classDef plain fill:#f1f3f5,stroke:#868e96,color:#000000
  classDef container fill:#1f6fb5,stroke:#174f80,color:#ffffff
  classDef library fill:#fff3bf,stroke:#b08900,color:#000000
  classDef managed fill:#2b8a3e,stroke:#1b5e2a,color:#ffffff
```

The second question picks between restarting and resuming, and the third asks for a sandbox, whichever you picked. Design 3 is worth it in full when you also want somebody else to run the loop. For one tool that calculates, a managed sandbox beside design 1 is enough.

A flowchart can't hold everything. Three things overrule it:

- **What your company already runs.** If there's a Temporal service with a team behind it, design 2 costs you a fraction of what I described. If the security review of a new vendor takes four months, design 3 isn't the fast one.
- **Who gets the call at night.** A design that only one person understands is a risk, however elegant it is.
- **How hard it is to change your mind.** Spend your time on decisions that are hard to take back. The choice between these designs isn't the hardest, if the seams from [Inside the service](#inside-the-service) are there. Where the data lives, and whose permissions are used, are harder.

**For Purchase Desk as described, I'd build design 1.** Its runs take minutes and only read. The day of waiting happens *between* the agent and the order, where a row is enough. A crash costs less than a dollar. I'd give up resuming in the middle, and I'd give up code written by the model.

**I'd be wrong if** one of these came true, so I'd watch for them:

| Signal | Then |
|---|---|
| The agent has to mail vendors, or book anything, before the approval | Design 2, for that part |
| Runs take longer than the time between two releases | Design 2 |
| People want the agent to ask them something halfway | Split the run in two. At the third such point, design 2 |
| Spreadsheets need real calculation | A managed sandbox for that one tool, before all of design 3 |
| A second team wants to build an agent | Talk about a shared platform, and not before |

The mistake I'd fear more than picking the wrong one is starting with all of them at once.

## Dos and don'ts

✅ **Do** start with plain code or a fixed workflow, and let the agent earn its place.

✅ **Do** work out how many runs are active and how many are waiting before you choose infrastructure.

✅ **Do** check your model account's monthly limit before launch day.

✅ **Do** keep requests, approvals and orders in your own database, whatever runs the agent.

✅ **Do** tie every approval to one exact order, and let it expire.

✅ **Do** give every step that changes something a key that stays the same on every try.

✅ **Do** read with the user's rights, and write with a narrow account of its own.

✅ **Do** put a `Protocol` where you expect to change your mind, and only there.

✅ **Do** write down what you gave up, and what would change your mind.

❌ **Don't** copy the architecture of a company with a million users.

❌ **Don't** give the agent a tool that places the order, not even "only after approval".

❌ **Don't** believe that durable execution means "exactly once".

❌ **Don't** retry at three layers.

❌ **Don't** pass a user's token on to another system, or store it until it's needed.

❌ **Don't** ask people to approve everything. They'll stop reading.

❌ **Don't** run code that a model wrote next to your secrets.

❌ **Don't** choose a managed platform by its price alone, or reject it for that.

## Appendix: decision records

This appendix gives you a form for writing a decision down, and one that's filled in.

**Why write them?** In a year somebody will look at design 1 and ask why there's no queue. If the answer is gone, they'll either add one for no reason or be afraid to touch anything. Michael Nygard's [original article](https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions) proposed a page or two per decision, kept with the code, with a title, a context, the decision, a status and its consequences. He insists on all the consequences, "not just the 'positive' ones".

**What to choose:** how many to write. Every record costs an hour and goes stale if nobody reads it. I'd write one only when the decision is hard to reverse, or when a sensible colleague would have decided differently.

**Gotcha:** records turn into advertising. Two headings prevent that, and I've added them to Nygard's form: *What we gave up* and *What would change our mind*.

```markdown
# ADR-NNN: <the decision, as a short phrase>

Status: proposed | accepted | replaced by ADR-NNN

## Context
What's true that forces a decision? Facts and numbers, no solutions.

## Options
Two or three real ones, each with its best argument.

## Decision
We will ...

## What we gave up
The best thing about the options we didn't take.

## Consequences
What gets easier, what gets harder, what we have to do now.

## What would change our mind
A signal that we can observe, and who watches for it.
```

Filled in for Purchase Desk:

```markdown
# ADR-003: A crashed run starts over

Status: accepted

## Context
About 600 runs a day, 150 seconds and $0.16 each. Until a manager
approves, a run only reads. Orders are sent by separate code, with a key.
The team is three people, and nobody has run a workflow engine.

## Options
1. Start over. Nothing new to learn or to operate.
2. Save every step with a library. No work is lost, and a run could
   pause to ask a question.
3. A workflow service. The best view of what's running, shared with
   other teams.

## Decision
We will give each request three tries, and then show it to a person.
A provider outage doesn't count as a try.

## What we gave up
Runs that pause in the middle. A history of every step for free.

## Consequences
- Easier: releases, tests, onboarding.
- Harder: anything that changes the outside world during a run.
  That now needs a new decision, not just a new tool.
- To do: alert when more than 2% of runs need a second attempt.

## What would change our mind
A tool that writes, runs over 15 minutes, or more than 2% second
attempts for a week. The on-call developer checks on Mondays.
```

For a system like this I'd expect about five: whether to use an agent, which design, whose permissions, what needs approval, and which model provider with which fallback.

## Versions

| Product, package or specification | Version | Used for |
|---|---|---|
| Python | 3.13 | The snippets |
| pydantic | 2.14.4 | Every model in the snippets |
| httpx2 | 2.18.4 | The call to the ERP |
| asyncpg | 0.32.0 | Checking the SQL |
| fastapi | 0.170.9 | The stand-in ERP in the check, and the service in the designs |
| PostgreSQL | 16.16 | Where the SQL was run. The documentation quoted is for 19 |
| DBOS for Python | 3.9.0 | Read about, not run |
| Temporal Python SDK | 1.38.0 | Read about, not run |
| Model Context Protocol | specification 2026-07-28 | Authorization rules |
| Claude Managed Agents | beta `managed-agents-2026-04-01` | Read about, not run |
| Claude Sonnet | 5.6 | Prices and limits in the load estimate |
| OWASP lists | LLM Top 10 2025, Agentic Top 10 2026 | Permissions |
| Mermaid | 13.0.0 | The diagrams |

Amazon Bedrock AgentCore and Microsoft Foundry are services without a version number in their documentation.

**What was checked:** the load arithmetic, the approval gate, the order key and the SQL. The checks include a lost reply that ends in one order, two runners that claim different requests, a runner that comes back too late and changes nothing, an outage that uses up no tries, and a request that fails for good after three crashes. They ran against a real Postgres and a small stand-in for the ERP. The designs as a whole weren't built.

## The pyproject.toml the snippets were checked with

```toml
[project]
name = "purchase-desk-snippets"
version = "0.1.0"
description = "The snippets from a post on architecture for production AI agents, and their checks."
license = "MIT"
requires-python = ">=3.13"
dependencies = [
    "asyncpg==0.32.0",
    "httpx2==2.18.4",
    "pydantic==2.14.4",
]

[dependency-groups]
dev = [
    "fastapi==0.170.9",
    "pytest==9.2.0",
]
```

## What I couldn't check

Every source is linked where it's used. Keep four things in mind:

- **Vendors describe their own products.** What DBOS, Temporal, Amazon, Microsoft and Anthropic say here comes from their documentation. I didn't run any of the platforms for this post.
- **The load numbers are assumptions.** The arithmetic holds for yours too, but the conclusions may not.
- **Prices, limits and betas change.** Look them up again before you decide.
- **The ratings in the comparison tables are my judgment,** and somebody with another team and another history could fairly rate them differently.
