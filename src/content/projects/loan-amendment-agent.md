---
title: Loan Amendment Agent
summary: An agent that goes through changes to a loan agreement and proposes updates to the lender's records. Nothing is written until a second person approves it, and their name is kept. In progress; a script still plays the AI.
stack: [Python, Claude Agent SDK, MCP, PostgreSQL, FastAPI, Keycloak, Docker Compose]
repo: https://github.com/seanreed1111/durable-loan-agent-mcp-hitl
featured: true
order: 2
---

**In short:** this project is being built as an AI assistant for a team that looks after large business loans. It goes through the legal documents that change a loan, works out what each one changes, and suggests updates to the loan records. A second person then approves or rejects each suggestion on a web page, next to the sentence in the document that it came from.

**The problem it solves:** a loan to a company rarely stays the way it was signed. The repayment date moves, the interest changes, and someone has to read every amendment and update the system by hand. One missed change can mean charging the wrong interest. AI could do that reading, but a lender can't hand it over until three questions have good answers. What happens when a computer fails halfway through a long job? What stops the AI from doing something it shouldn't? And who is responsible for each number that gets written down? This project is about those three questions.

**Where it stands:** it's in progress. The whole path works today, from an amendment to an approved change, on two invented loans. **No AI makes the decisions yet.** A small stand-in program gives prepared answers in its place, and one of them is wrong on purpose, so that the approver has something to catch. So far, the project shows that the work survives a crash, that the agent stays within its limits and that a person decides. It doesn't show how well an AI reads a contract.

The rest of this page is the technical detail.

## The problem

An agent demo usually runs in one process, with one person watching. This one is built for a job that outlives both:

- **The job is long.** A worker can die in the middle, and the next one has to carry on without losing or repeating work.
- **The access is real.** The agent needs the filings and the loan book, and must not be able to approve its own proposals.
- **The answer matters.** Every value needs a quote from the filing and the name of the person who approved it.

## How it works

```mermaid
flowchart TB
  accTitle: How a change gets from a filing to the loan book
  accDescr: An analyst starts a job. A worker runs the agent, which reads filings and proposes changes with a quote. If a filing contradicts itself, the agent asks an analyst. An approver then approves a change, which writes it to the loan book, or rejects it, which sends it back to the agent.
  A(["Analyst starts a job"]) --> W["A worker runs the agent,<br/>one filing at a time"]
  W --> C{"Is the filing clear?"}
  C -- "no" --> Q["An analyst answers<br/>a question"]
  Q --> W
  C -- "yes" --> P["Agent proposes changes,<br/>each with a quote"]
  P --> D{"What does the<br/>approver say?"}
  D -- "reject, with a reason" --> W
  D -- "approve" --> L[("Loan book:<br/>value, quote, name")]
```

- **Progress is saved after each filing.** If a worker is killed, another one notices the silence, takes the job over and continues at the first filing that isn't done. Every run of a job has a number, and the loan book refuses writes from an older run, so a worker that was only paused can't write over its replacement.
- **The agent has sixteen tools and nothing else.** There's no shell, no file access and no web access. The tools for reading filings and proposing changes come from two servers that speak the Model Context Protocol (MCP), and each call needs a signed token that says who the person is and what they may do.
- **The agent can't approve.** Approving needs a person with the approver role, working through a different program. [The servers check the program too](https://github.com/seanreed1111/durable-loan-agent-mcp-hitl/blob/39041df719ade115cbf62c5a9028e5c9c85485b9/src/loan_desk/auth/scopes.py), so a mistake in the sign-in settings still can't let the agent approve. By default, nobody can approve a job that they started.
- **It asks instead of guessing.** If a filing gives two different dates, an analyst picks one. The answer is kept for later jobs on the same loan.
- **Every value can be traced.** One command goes from a loan term back to the quote, the proposal, the person whose job it was and the approver. Each row of the audit log holds a hash of the one before, so a check command finds an edited row, unless somebody rewrote the whole log.

It runs on Python 3.13 with Claude Agent SDK 0.2.205, MCP Python SDK 2.4.1, FastAPI 0.169.1, PostgreSQL 18.7 and Keycloak 26.8.4. The repo's [threat model](https://github.com/seanreed1111/durable-loan-agent-mcp-hitl/blob/39041df719ade115cbf62c5a9028e5c9c85485b9/docs/loan-desk-threat-model.md) lists the attacks it was built against, and the test for each.

## What's tested, and what isn't yet

On every change, tests kill a worker at four points of a job on the whole running system, and another worker has to finish it. Closer tests compare the proposals with those of a job that nobody disturbed. Others try to get round the sign-in, the permissions and the approval.

Still open:

- **No real model has read a filing.** All the loans are invented. The real one that the design is based on, a term loan to Quantum Corporation with 18 later filings, hasn't been loaded.
- **There's no measured result for crash recovery.** A benchmark of 800 jobs with random kills is written, with its rules fixed in advance. Only small trials have run.
- **A missed change can slip through.** If the agent says that a filing changes nothing, the page lists it, but nobody has to confirm it.
- **The web pages haven't been tested in a real browser,** only by a program that follows links and fills in forms.
- **It's for one computer and demo accounts,** and not for real loans.

The [README](https://github.com/seanreed1111/durable-loan-agent-mcp-hitl#readme) says which phase of the build plan it has reached.

## Try it locally

You need Docker and exactly uv 0.14.0 (the README has the install command). On Windows, run this in a WSL terminal. It needs no API key and calls no paid service.

```bash
git clone https://github.com/seanreed1111/durable-loan-agent-mcp-hitl.git
cd durable-loan-agent-mcp-hitl
uv sync
cp .env.example .env                           # made-up passwords, for this computer only
docker compose run --build --rm migrate        # creates the tables
uv run desk loan seed loans/tiny-loan.toml     # adds the invented loan
docker compose up --build --detach --wait
```

Then open `http://desk.localhost:8000` in Chrome, Edge or Firefox. The README's [walkthrough](https://github.com/seanreed1111/durable-loan-agent-mcp-hitl/blob/39041df719ade115cbf62c5a9028e5c9c85485b9/README.md#see-it-work) has the two demo accounts, and the mistake to look for.

## Read more

- [Claude Agent SDK in Python: an index of everything I've built, and why](/blog/claude-agent-sdk-index/) shows which parts of the SDK this project uses, next to the posts that explain them.
- [Long runs that forget](/blog/claude-agent-sdk-long-runs-that-forget/) explains a problem that this agent has to deal with too: a long conversation gets replaced by a summary, and a rule can get lost with it.
- [System architecture for production AI agents](/blog/production-ai-agent-architecture-tradeoffs/) compares three ways to run an agent inside a company, and what each one costs.
