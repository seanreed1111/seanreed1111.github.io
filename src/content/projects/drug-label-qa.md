---
title: Drug Label Q&A
summary: Answers questions about 50 prescription drugs using only their official FDA labels, and shows the exact words that each sentence is based on. When the labels don't have the answer, it's built to say so.
stack: [Python, Claude, Cohere, Chroma, FastAPI, Pydantic Evals]
repo: https://github.com/seanreed1111/rag-drug-prescribing-info
order: 5
---

**In short:** this project answers questions about 50 of the best-selling prescription drugs. It uses only the official US label of each drug. That isn't the sticker on the bottle, but the long document for doctors that the FDA approves. Every sentence of an answer comes with the exact words of the label behind it.

**The problem it solves:** a general AI chatbot answers questions about medicine from whatever it picked up in training. That can be out of date or wrong, and it rarely shows where an answer comes from. With drugs, three mistakes are especially bad: leaving out the most serious warning, mixing up two medicines with similar names, and making up an answer when the facts aren't there. This project is built around those three, and shows what a developer of a health tool can do about each.

**Where it stands:** the program is written and has automated tests, but **nobody has measured yet how good its answers are.** That takes a set of scored test questions, which are written, and paid AI services to run them. They haven't been run, so there are no scores.

**It isn't for medical use.** It's a portfolio project. It hasn't been checked by clinicians, and its answers aren't medical advice.

The rest of this page is the technical detail.

## The problem

This is retrieval-augmented generation (RAG): find the right passages first, then have a model answer from them. Drug labels make that harder than it sounds:

- **Labels look alike.** Ozempic and Mounjaro treat the same condition, and their labels use much the same words. A search by meaning alone can return the wrong drug.
- **Exact words matter.** "2.5 mg" and "eGFR" have to match as written, and a search by meaning can rank them below a passage that's only on the same topic.
- **A missing warning looks fine.** An answer that leaves out the boxed warning, which is the FDA's most serious one, still reads well.

## How it works

1. **Pin the labels.** Each drug is tied to one label ID on DailyMed, the official label site. A download takes the newest version under that ID, and writes down its version and a checksum.
2. **Split by section.** The labels are structured XML with the standard section codes that the FDA uses, so the boxed warning is found by its code and not by how the page looks.
3. **Search only the right drugs.** If a question names a drug, only that drug's labels are searched, by meaning (Cohere embeddings in Chroma 1.5.9) and by exact words (BM25 with bm25s 0.3.17). The two lists are merged, and a Cohere model puts the best passages first.
4. **Answer from those passages.** Claude gets the passages with citations switched on. The quotes are cut from the text that was sent, and never from what the model wrote, so a quote can't be made up.
5. **Check before showing it.** [Plain code checks every answer](https://github.com/seanreed1111/rag-drug-prescribing-info/blob/dbcab9c8b33bb889ef6b659adfbb7adca4920f65/src/drug_rag/answer/checks.py). Each sentence has to cite a passage, each number and each of the 50 drugs that it names has to be in what it cites, and if a boxed warning was found for a drug in the answer, it has to be cited. If an answer fails, the model gets one more try. After that, the question is refused.

It's also told to refuse questions about somebody's own care, such as "should I double my dose?", and questions that the passages don't answer. If a question is too vague, such as "what's the dose of semaglutide?", which is sold under three brand names, it asks which one you mean.

The checks have limits. If the search doesn't bring back a boxed warning, they can't notice that it's missing. They only know the names of these 50 drugs. And they can tell that a number is in the cited text, but not that the sentence means the same as the label. A separate evaluation, with a second model as the judge, is written for that.

It's Python 3.12 with the Anthropic SDK 2.21.0, the Cohere SDK 7.3.2 and FastAPI 0.168.1.

## What's tested, and what isn't yet

Fake models stand in for Claude and Cohere in the tests, so they're free and need no keys. CI also downloads the real labels from DailyMed and tests that they're read correctly. Search and answers are only tested on a made-up label.

There are evaluations for four things: whether the right section is found, whether the boxed warning comes first, whether the answers and refusals are right, and whether an answer says only what its passages say. None of them has been run on the real labels. The second model that judges the last one also has to be compared with answers that a person has marked, and that hasn't been done. So this page can say how the system is built to avoid mistakes, and not how often it makes them.

## Try it locally

You need uv. On Windows, run this in a WSL terminal.

```bash
git clone https://github.com/seanreed1111/rag-drug-prescribing-info
cd rag-drug-prescribing-info
uv sync
uv run drug-rag download            # the 50 labels from DailyMed; free, no key
uv run drug-rag ingest --dry-run    # split them into passages and count them; free
```

Building the index and searching need a Cohere key, and answers need an Anthropic key as well. Both services charge for use. Copy the example settings file, and fill in `DRUG_RAG_COHERE_API_KEY` and `DRUG_RAG_ANTHROPIC_API_KEY`:

```bash
cp .env.example .env                # then add your two keys
uv run drug-rag ingest
uv run drug-rag ask "What is the boxed warning for Eliquis?"
```

## Read more

- [Six RAG bug tickets, traced to the stage that broke](/blog/rag-bug-tickets-case-study/) uses this project to show how to get from a complaint to its cause. The tickets are invented, and the code is real.
- [Evaluating a PDF RAG pipeline, and finding the stage that broke](/blog/rag-evals-and-troubleshooting-for-pdf-pipelines/) explains what to measure in a system like this, with PDFs as the example.
