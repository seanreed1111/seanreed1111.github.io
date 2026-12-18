---
title: "From vibes to metrics: scoring an AI drive-thru agent with Langfuse (part 1)"
description: How I replaced "I chatted with it and it seemed fine" with 25 test orders, one command and a score for an AI ordering assistant. What I built, what it measured, and the bug it couldn't see.
pubDate: 2026-12-18
tags: [llm, evals, langfuse, langgraph, python, testing]
---

**In short:** I built a chatbot that takes breakfast orders at a pretend McDonald's drive-thru, and then I built a way to test it properly. Instead of chatting with it a few times and deciding it seemed fine, I run one command that sends it 25 test orders and gives back a score.

**The problem it solves:** a chatbot built on a large language model (the kind of AI behind ChatGPT) can get worse after a small change to its instructions, and nothing warns you. A team that tests by chatting with it a handful of times finds out from customers. A score from the same 25 orders, every time, shows whether a change made the bot better or worse before anyone else sees it.

**What I built:** a set of 25 customer requests, each with the order it should produce, and a small program that runs the chatbot on all of them and grades each result. The grading is plain code, not another AI, so the same answer always gets the same grade. It gives partial credit, so "right item, wrong quantity" scores higher than "invented an item that isn't on the menu".

**Where it stands:** I built this in February 2026 and it's in [my drive-thru bot repository on GitHub](https://github.com/seanreed1111/mcdonalds-drive-thru-bot). This post describes that version as it was. Part 2 will rebuild the same tests with a different tool and compare the two.

The rest of this post is for developers.

---

The agent is a LangGraph app that talks to Mistral's `mistral-small-latest` model and is traced with Langfuse, an open-source platform for tracing and evaluating LLM apps. The evaluation pipeline uses three Langfuse features: datasets, experiments and prompt management. All code links below point at commit [`21fe0e7`](https://github.com/seanreed1111/mcdonalds-drive-thru-bot/tree/21fe0e7a23199e394138196e39c0787f22674e03), so they keep showing the code this post describes.

**A note on versions.** This was written against Langfuse 3.12.1, LangGraph 1.0.7 and langchain-mistralai 1.1.1 (the minimums in the repo's `pyproject.toml`; the repo has no lock file). Today's releases are Langfuse 5.3.0, LangGraph 1.3.4 and langchain-mistralai 1.2.1. Langfuse 5.3.0 still has every function used here (`run_experiment`, `Evaluation`, `run_evaluators`, and the LangChain `CallbackHandler`), but I haven't rerun this code on it.

## The agent under test

The agent is a three-node LangGraph state machine. An orchestrator node calls the LLM, which either answers the customer or asks for tools; a tool node runs them; an update node writes the result into the order; then it loops or ends ([graph wiring in `graph.py`](https://github.com/seanreed1111/mcdonalds-drive-thru-bot/blob/21fe0e7a23199e394138196e39c0787f22674e03/src/orchestrator/orchestrator/graph.py#L399-L421)). The state it carries is small ([`graph.py`](https://github.com/seanreed1111/mcdonalds-drive-thru-bot/blob/21fe0e7a23199e394138196e39c0787f22674e03/src/orchestrator/orchestrator/graph.py#L39-L48)):

```python
class DriveThruState(MessagesState):
    menu: Menu                                     # Loaded menu for this location
    current_order: Order                           # Customer's order in progress
    reasoning: Annotated[list[str], operator.add]  # LLM decision rationale log
```

It has four tools: `lookup_menu_item`, `add_item_to_order`, `get_current_order` and `finalize_order`. The system prompt tells it to always look an item up before adding it.

Before the evaluation pipeline, my workflow was: change the prompt, try three or four orders by hand, decide it seemed good, move on. That gives no baseline, so I couldn't tell whether a change helped. It hides regressions: if "gimme two hash browns" stops working after a rewrite, I find out much later. And it only tests what I remember to type.

The goal was one command, `make eval`, that gives a score I can compare with the last run.

## 25 test cases, chosen by how the agent can fail

I scoped the first version to one thing: **single-turn order correctness**. Given one sentence from a customer, does the order end up right? It has a clear right answer and it's what matters most at a drive-thru. Multi-turn conversations, tone and latency can wait.

Twenty-five cases split by failure mode catch more than hundreds of random ones. Each category targets one way the agent can go wrong ([`seed_eval_dataset.py`](https://github.com/seanreed1111/mcdonalds-drive-thru-bot/blob/21fe0e7a23199e394138196e39c0787f22674e03/scripts/seed_eval_dataset.py#L36-L389)):

| Category | Cases | Example | Expected result |
|---|---|---|---|
| Simple order | 5 | "I'll have an Egg McMuffin" | One item |
| Quantity | 2 | "Two hash browns please" | Right count |
| Multi-item | 3 | "I'll have an Egg McMuffin and a Hash Brown" | Every item |
| Modifier | 3 | "Sausage McMuffin with egg please" | Item plus modifier |
| Not on menu | 3 | "I'd like a Big Mac" | Empty order |
| Greeting or question | 3 | "Hi, good morning!" | Empty order |
| Informal | 2 | "Lemme get uhh two of those egg mcmuffins" | Right items |
| Ambiguous | 2 | "I'll have a McMuffin" | Ask which one (empty order); "Give me some bacon" expects bacon |
| Complex | 2 | "Two Sausage Biscuits with egg and a Sausage Burrito" | All of the above |

Seven of the 25 expect an **empty order**: the three off-menu requests, the greeting, two menu questions and the vague "a McMuffin". Many eval sets only check that the right items appear. These check that wrong ones don't, which is how you catch an agent that confidently adds a Big Mac to a breakfast order.

Each case becomes a Langfuse dataset item with a fixed ID, so seeding twice updates the items instead of duplicating them ([`seed_eval_dataset.py`](https://github.com/seanreed1111/mcdonalds-drive-thru-bot/blob/21fe0e7a23199e394138196e39c0787f22674e03/scripts/seed_eval_dataset.py#L423-L437)):

```python
for i, (utterance, expected_items, category, difficulty) in enumerate(TEST_CASES):
    langfuse.create_dataset_item(
        id=f"order-correctness-{i:03d}",
        dataset_name=DATASET_NAME,
        input={"customer_utterance": utterance},
        expected_output={"expected_items": expected_items},
        metadata={"category": category, "difficulty": difficulty, "index": i},
    )
```

`input` is what the agent receives and `expected_output` is what the graders compare against. The `category` and `difficulty` metadata let me filter results in the Langfuse UI, so "how do we do on informal phrasing?" needs no new code.

## The task function: one fresh agent per case

Langfuse's `run_experiment()` calls a task function once per dataset item. Mine is a thin adapter between the dataset and the graph (trimmed here; full version in [`run_eval.py`](https://github.com/seanreed1111/mcdonalds-drive-thru-bot/blob/21fe0e7a23199e394138196e39c0787f22674e03/scripts/run_eval.py#L66-L150)):

```python
def eval_task(*, item, **kwargs):
    customer_utterance = item.input["customer_utterance"]
    graph = _builder.compile(checkpointer=MemorySaver())  # fresh state per case
    config = {
        "configurable": {"thread_id": f"eval-{uuid.uuid4()}"},
        "callbacks": [CallbackHandler()],  # same tracing as the app itself
    }
    result = graph.invoke(
        {"messages": [HumanMessage(content=customer_utterance)],
         "menu": _get_menu(), "current_order": Order()},
        config=config,
    )
    ...  # reshape into order_items, tool_calls, response, item_count
```

Two choices matter here. Each case compiles a fresh graph with its own `MemorySaver` and thread ID, so an order from one case can't leak into the next. And the same Langfuse `CallbackHandler` that traces normal use traces the eval run, so every case has a full trace I can open to see why it scored 0.4 instead of 1.0.

## The graders

There are three item-level evaluators and one run-level evaluator. All of them are plain Python, with no LLM calls, so a run costs only the agent's own model calls and the same output always gets the same score.

**Order correctness** is the main metric. Empty-versus-empty scores 1.0 (correctly did nothing), items-when-none-expected scores 0.0 (hallucination), and nothing-when-items-expected scores 0.0. When both sides have items, it matches them by `item_id` and gives each match a weighted score ([`run_eval.py`](https://github.com/seanreed1111/mcdonalds-drive-thru-bot/blob/21fe0e7a23199e394138196e39c0787f22674e03/scripts/run_eval.py#L161-L266)):

| Part | Weight | How |
|---|---|---|
| Name | 0.4 | Case-insensitive match |
| Quantity | 0.3 | Times smaller over larger, so 2 against 3 earns 0.2 of the 0.3 |
| Modifiers | 0.2 | Jaccard similarity of the modifier ID sets (shared IDs over all IDs) |
| Size | 0.1 | Exact match |

Missing and unexpected items count as zero, and the total is divided by the number of distinct item IDs on either side. Partial credit is the point: "right item, wrong quantity" is a different failure from "invented an item", and a slide from 1.0 to 0.9 shows up where a pass/fail test would stay green.

**Tool call accuracy** checks the protocol, not the result. When items are expected, the first `lookup_menu_item` call must come before the first `add_item_to_order` call: 1.0 if it does, 0.5 if the order is wrong, 0.3 if only one tool was called, 0.0 if neither was. When no items are expected, it scores 1.0 only if `add_item_to_order` was never called ([`run_eval.py`](https://github.com/seanreed1111/mcdonalds-drive-thru-bot/blob/21fe0e7a23199e394138196e39c0787f22674e03/scripts/run_eval.py#L269-L343)). An agent that skips the lookup and guesses right today breaks when the menu changes.

**No hallucinated items** is binary: every `item_id` in the order must exist on the loaded menu ([`run_eval.py`](https://github.com/seanreed1111/mcdonalds-drive-thru-bot/blob/21fe0e7a23199e394138196e39c0787f22674e03/scripts/run_eval.py#L346-L380)).

**Average order correctness** runs once per experiment over all the item results and gives the one number to compare between runs ([`run_eval.py`](https://github.com/seanreed1111/mcdonalds-drive-thru-bot/blob/21fe0e7a23199e394138196e39c0787f22674e03/scripts/run_eval.py#L386-L405)).

Everything is wired together in one call (trimmed; full version in [`run_eval.py`](https://github.com/seanreed1111/mcdonalds-drive-thru-bot/blob/21fe0e7a23199e394138196e39c0787f22674e03/scripts/run_eval.py#L433-L449)):

```python
result = dataset.run_experiment(
    name=run_name,
    task=eval_task,
    evaluators=[
        order_correctness_evaluator,
        tool_call_accuracy_evaluator,
        no_hallucinated_items_evaluator,
    ],
    run_evaluators=[avg_order_correctness_evaluator],
    max_concurrency=1,
    metadata={"model": settings.mistral_model,
              "temperature": settings.mistral_temperature,
              "dataset": DATASET_NAME},
)
```

`max_concurrency=1` runs the cases one at a time, which keeps the order predictable and stays clear of rate limits. The `metadata` records the model and temperature with each run, so I can see later what was tested.

## Closing the loop with prompt management

The system prompt lives in Langfuse as `drive-thru/orchestrator`, labelled `production`. Each time the orchestrator node runs, the agent fetches the prompt with that label, and falls back to a copy in the code if Langfuse can't be reached or the keys aren't set ([`graph.py`](https://github.com/seanreed1111/mcdonalds-drive-thru-bot/blob/21fe0e7a23199e394138196e39c0787f22674e03/src/orchestrator/orchestrator/graph.py#L101-L134)).

That makes the loop short: edit the prompt in Langfuse, run `make eval ARGS='--run-name prompt-v2'`, and compare the new run with the last one in the dataset's Runs tab, by category. Then promote the prompt or roll it back.

## The bug it couldn't see

Looking back at this code in December, I found a gap. Every one of the 25 expected items uses size `regular`, and the order-correctness grader builds its lookup as a dict keyed by `item_id`:

```python
expected_by_id = {item["item_id"]: item for item in expected_items}
actual_by_id = {item["item_id"]: item for item in actual_items}
```

That assumes one order line per item. Meanwhile the order model had a bug: when it merged duplicate lines it ignored size, so a small and a large of the same item became one line with quantity 2. No test case ordered two sizes of one item, and the grader couldn't have scored two lines with the same ID anyway, so the pipeline could never catch it. The fix (size is now part of an item's identity) is on a branch with its own unit tests, not merged yet.

The lesson I'd add now: matching by ID is right, but the ID has to be everything that makes two lines different. And when a field has only one value across the whole dataset, the graders aren't really testing it.

## What I'd keep

**Plain-code graders first.** No LLM in the grading loop means repeatable scores and no extra cost. Save LLM-as-judge for things code can't check, like tone.

**Partial credit.** It turns "something changed" into "the quantities got worse".

**Test for absence.** Seven of 25 cases expect nothing, and they're the ones that catch invented items.

**Make everything rerunnable.** Fixed dataset IDs mean reseeding is safe, and every `make eval` creates a new run, so the baseline is never overwritten.

**Writing the dataset is writing requirements.** Deciding what "I'll have a McMuffin" should do (ask which one) was a product decision, and I'd rather make it before building the agent than after.

I don't have a saved run to quote here, so this post has no before-and-after scores. Part 2 will run the same 25 cases through [Pydantic Evals](https://pypi.org/project/pydantic-evals/) (2.82.0 today) and compare it with this Langfuse setup.

## Dos and don'ts

- ✅ Start with one capability that has a clear right answer, and write cases by failure mode.
- ✅ Include cases where the right answer is to do nothing.
- ✅ Grade with plain code first, with partial credit and order-independent matching.
- ✅ Make the match key everything that distinguishes two results (here, item, size and modifiers), and vary every field the grader checks somewhere in the dataset.
- ✅ Give each eval case a fresh agent and its own conversation state.
- ✅ Record the model, temperature and prompt version with every run. (This pipeline records the model and temperature; adding the prompt version is an easy next step.)
- ❌ Don't trust a score from a field that has the same value in every test case.
- ❌ Don't put an LLM judge where a deterministic check would do.
- ❌ Don't overwrite a baseline run; compare against it.
- ❌ Don't report eval scores you didn't record.

## Versions

| Package or tool | Used in this post (Feb 2026) | Current (checked on PyPI, Dec 18, 2026) |
|---|---|---|
| Python | 3.12 or newer | |
| langfuse | 3.12.1 | 5.3.0 |
| langgraph | 1.0.7 | 1.3.4 |
| langchain-core | 1.2.9 | 1.9.5 |
| langchain-mistralai | 1.1.1 | 1.2.1 |
| pydantic | 2.12.5 | 2.14.4 |
| pydantic-evals (part 2) | not used | 2.82.0 |
| Model | `mistral-small-latest`, temperature 0.0 | |

The February column lists the minimum versions in the repo's `pyproject.toml`, which has no lock file.
