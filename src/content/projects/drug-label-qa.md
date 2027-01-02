---
title: Drug Label Q&A
summary: Answers questions about 50 prescription drugs using only their official FDA labels, and shows the exact words that each sentence is based on. When the labels don't have the answer, it's built to say so.
stack: [Python, Claude, Cohere, Chroma, FastAPI, Pydantic Evals]
repo: https://github.com/seanreed1111/rag-drug-prescribing-info
order: 5
---

**In short:** this project answers questions about 50 of the best-selling prescription drugs in the US. It uses only the official label of each drug, which is the document that the FDA approves. Every sentence of an answer comes with the exact words of the label behind it.

**The problem it solves:** a general AI chatbot answers questions about medicine from whatever it picked up in training. That can be out of date or wrong, and it rarely shows where an answer comes from. With drugs, three mistakes are especially bad: leaving out the most serious warning, mixing up two medicines with similar names, and making up an answer when the facts aren't there. This project is built around avoiding those three, and a developer of a health tool can see how each one is handled.

**Where it stands:** it's written, and it runs from a command line or as a web service on your own computer. Its tests run on every change without calling any paid service. **It has no quality scores yet.** The evaluations that would measure how good the answers are need paid AI services, and they haven't been run on the real labels.

**It isn't for medical use.** It's a portfolio project. It hasn't been checked by clinicians, and its answers aren't medical advice.

The rest of this page is the technical detail.

## The problem

This is retrieval-augmented generation (RAG): find the right passages first, then have a model answer from them. Drug labels make that harder than it sounds:

- **Labels look alike.** Ozempic and Mounjaro treat the same condition, and their labels use much the same words. A search by meaning alone can return the wrong drug.
- **Exact words matter.** "2.5 mg" and "eGFR" have to match as written, and a search by meaning can rank them below a passage that's only on the same topic.
- **A missing warning looks fine.** An answer that leaves out the boxed warning, which is the FDA's most serious one, still reads well.

## How it works

1. **Pin the labels.** Each drug is tied to one reviewed label on DailyMed, the official label site. The version and a checksum are written down.
2. **Split by section.** The labels are structured XML with the FDA's own section codes, so the boxed warning is found by its code and not by how the page looks.
3. **Search only the right drugs.** If a question names a drug, only that drug's labels are searched, by meaning (Cohere embeddings in Chroma 1.5.9) and by exact words (BM25 with bm25s 0.3.17). The two lists are merged, and a Cohere model puts the best passages first.
4. **Answer from those passages.** Claude gets the passages with citations switched on. The quotes are cut from the text that was sent, and never from what the model wrote, so a quote can't be made up.
5. **Check before showing it.** [Plain code checks every answer](https://github.com/seanreed1111/rag-drug-prescribing-info/blob/dbcab9c8b33bb889ef6b659adfbb7adca4920f65/src/drug_rag/answer/checks.py). Each sentence has to cite a passage, each number and drug name has to be in what it cites, and a boxed warning that was found has to be cited. If an answer fails, the model gets one more try. After that, the question is refused.

It's also told to refuse questions about somebody's own care, such as "should I double my dose?", and questions that the passages don't answer. If a question is too vague, such as "what's the dose of semaglutide?", which is sold under three brand names, it asks which one you mean.

The checks have limits. They can tell that a number is in the cited text, and not that the sentence means the same as the label. A separate evaluation, with a second model as the judge, is written for that.

It's Python 3.12 with the Anthropic SDK 2.21.0, the Cohere SDK 7.3.2 and FastAPI 0.168.1.

## What's tested, and what isn't yet

Fake models stand in for Claude and Cohere in the tests, so they're free and need no keys. The code that reads the labels is also tested on the real ones, which CI downloads from DailyMed.

There are evaluations for four things: whether the right section is found, whether the boxed warning comes first, whether the answers and refusals are right, and whether an answer says only what its passages say. None of them has been run on the real index. So this page can say how the system is built to avoid mistakes, and not how often it makes them.

## Try it locally

You need uv. On Windows, run this in a WSL terminal.

```bash
git clone https://github.com/seanreed1111/rag-drug-prescribing-info
cd rag-drug-prescribing-info
uv sync
uv run drug-rag download            # the 50 labels from DailyMed; free, no key
uv run drug-rag ingest --dry-run    # split them into passages and count them; free
```

Searching needs a Cohere key, and answers need an Anthropic key as well. Both go in a `.env` file, and both services charge for use:

```bash
uv run drug-rag ingest
uv run drug-rag ask "What is the boxed warning for Eliquis?"
```

## Read more

- [Six RAG bug tickets, traced to the stage that broke](/blog/rag-bug-tickets-case-study/) uses this project to show how to get from a complaint to its cause. The tickets are invented, and the code is real.
- [Evaluating a PDF RAG pipeline, and finding the stage that broke](/blog/rag-evals-and-troubleshooting-for-pdf-pipelines/) explains what to measure in a system like this, and why.
