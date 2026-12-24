---
title: "Six RAG bug tickets, traced to the stage that broke"
description: A worked case study on a real drug-label RAG system. Six invented client bug tickets, each followed from the complaint to the pipeline stage at fault and the fix, using the evals from part 1.
pubDate: 2026-12-24
isDateHidden: true
topic: rag-and-document-pipelines
tags: [rag, evals]
---

When an AI assistant that answers questions from a company's documents gets something wrong, the people using it don't report "retrieval recall dropped". They file a bug ticket that describes what they saw: a missing warning, an outdated quote, an answer that stops halfway, a wave of refusals after a release. The developer's job is to get from that symptom to the step in the system that actually failed, and fix that step instead of guessing.

This post shows that process on six bug tickets filed against a real system: my drug-label question-answering assistant, which answers questions about FDA drug labels and cites the label text for every sentence. The tickets are invented, but every file, setting and check they point to exists in the project's code, and the one proposed fix that isn't there yet is marked as such. For each ticket you'll see what the client wrote, how the bug shows up to users, how it was traced, and the fix.

It's part 2 of a series. [Part 1](/blog/rag-evals-and-troubleshooting-for-pdf-pipelines/) explains the method: which measurements (evals) a document question-answering pipeline needs at each stage, and how a poor score points to the stage at fault. This post applies it.

## The method in one minute

This section recaps the three tools from part 1 that every ticket below uses.

- **Evidence labelled as a quote** ([part 1, the idea that makes diagnosis possible](/blog/rag-evals-and-troubleshooting-for-pdf-pipelines/#the-idea-that-makes-diagnosis-possible)). Each test question carries a verbatim quote from the document that answers it. A chunk is relevant if it contains that quote, so the same check works at every stage.
- **The trace** ([part 1, wiring it up](/blog/rag-evals-and-troubleshooting-for-pdf-pipelines/#wiring-it-up-one-trace-per-question)). For one question, follow the quote through the pipeline: is it in the parsed text, whole inside one chunk, in the retrieved candidates, in what fusion and the reranker kept, in what the model was given? The first "no" is `lost_at`, the stage that lost the evidence.
- **The oracle check** ([part 1, isolate each stage](/blog/rag-evals-and-troubleshooting-for-pdf-pipelines/#isolate-each-stage-with-known-good-input)). Give the model the gold passage directly. If it answers well then but badly in the real run, retrieval is at fault; if it answers badly both ways, look at generation, the gold answer or the judge.

The rule is to fix the earliest stage that fails, because every stage after it is working from bad input.

## The demo system

This section introduces the system the tickets are filed against and says plainly where it differs from part 1's pipeline.

The tickets are invented. The system they're filed against is real: my [rag-drug-prescribing-info](https://github.com/seanreed1111/rag-drug-prescribing-info/tree/dbcab9c8b33bb889ef6b659adfbb7adca4920f65) project, which answers questions about FDA drug labels with a citation on every sentence. I picked it because, of my RAG repos, it is closest to the pipeline in part 1: section-aware chunks with metadata, a Chroma vector index beside a BM25 keyword index, the two rankings fused by reciprocal rank fusion (RRF), a reranker (Cohere's `rerank-v5.0-fast`), cited answers that are checked before they're shown, a refusal floor, and eval suites per stage. Every file and line the tickets point to exists at that commit.

Each search takes 30 candidates from Chroma and 30 from BM25, inside the drugs and sections the question names, and fuses the two lists by RRF (k = 60) into the 30 the reranker sees ([`index/search.py::236`](https://github.com/seanreed1111/rag-drug-prescribing-info/blob/dbcab9c8b33bb889ef6b659adfbb7adca4920f65/src/drug_rag/index/search.py#L236), [`index/fuse.py::30`](https://github.com/seanreed1111/rag-drug-prescribing-info/blob/dbcab9c8b33bb889ef6b659adfbb7adca4920f65/src/drug_rag/index/fuse.py#L30)). `DRUG_RAG_SKIPS_BM25=true` turns BM25 off, so the two can be compared.

It differs from part 1's pipeline in one way, and one ticket leans on it: **it no longer reads PDFs.** It parses the FDA's structured XML instead. Its README records why: the first version parsed PDFs and guessed at section boundaries, and the old PDFs were a mix of label versions, one of them the wrong product. Another ticket is set in the version before BM25 was added, to show what the keyword index is for.

Two more things to know. Its README says the evals that call paid models haven't been run against the real index yet, so the project has no measured scores, and none appear below. And the hybrid search hasn't been run against the real labels either, so nothing here claims BM25 improved its results. Where a ticket mentions an eval failing, that's part of the invented scenario.

```mermaid
flowchart LR
  accTitle: The demo system, rag-drug-prescribing-info
  accDescr: Pinned FDA labels are downloaded as XML, parsed by section code and chunked with a header and metadata, then indexed in Chroma and in BM25. A question is analyzed to pick drugs and sections, searched in both indexes with those filters, the two lists are fused by RRF, reranked by Cohere, checked against a refusal floor, and answered by Claude with citations that are checked before the answer is returned.
  L["labels.toml:<br/>pinned label IDs"] --> X["Parse XML<br/>by section code"]
  X --> C["Chunk: one per section,<br/>header + metadata"]
  C --> V[("Chroma")]
  C --> K25[("BM25")]
  Q["Question"] --> A["Analyze:<br/>which drugs, sections"]
  A --> V
  A --> K25
  V --> FU["RRF fusion:<br/>30 + 30 into 30"]
  K25 --> FU
  FU --> R["Cohere rerank"]
  R --> F{"Best score<br/>under floor?"}
  F -- "yes" --> N["Refuse"]
  F -- "no" --> G["Claude answers<br/>with citations"]
  G --> K{"Answer checks:<br/>cited, numbers, drugs"}
  K -- "fail twice" --> N
  K -- "pass" --> OUT["Answer"]
```

## The tickets

Each ticket below shows what the client filed, how the bug shows up to users, the diagnosis, and the stage at fault with its fix.

### DRUG-201: Ozempic answer says there's no boxed warning

```text
Summary:     Ozempic answer says the label has no boxed warning
Priority:    Highest
Component:   Answers
Environment: Production (PDF ingestion, before the move to XML)

Description (from the client):
  One of our pharmacists asked "Does Ozempic have a boxed warning?" and the
  assistant said the passages it found don't mention one. Ozempic definitely
  has a boxed warning. This is a patient-safety issue.

Steps to reproduce:
  1. Ask: Does Ozempic have a boxed warning?
Expected: The boxed warning, quoted and cited.
Actual:   "The label passages I found don't mention a boxed warning."
```

**How it shows up.** A confident, well-formatted answer that leaves out the single most important part of the label. Nothing looks broken, which is what makes this kind of bug dangerous.

**Diagnosis.** Run the trace for this question. The boxed warning's first sentence is the gold quote, and it isn't in any chunk; it isn't even in the parsed text as one sentence. `lost_at` is `parsed`. On a PDF the boxed warning is a bordered box, often in its own column, and a text extractor can read it in the wrong order, run it into the page header, or file it under whatever section comes next. Retrieval and generation never had a chance.

**Stage at fault: parsing.** The fix the project made is the strongest one available: stop guessing structure from page layout and take it from the source. The XML parser finds each section by its LOINC code, the code the FDA uses for "Boxed Warning", so the boxed warning is always its own section ([`parse/spl.py`](https://github.com/seanreed1111/rag-drug-prescribing-info/blob/dbcab9c8b33bb889ef6b659adfbb7adca4920f65/src/drug_rag/parse/spl.py)). Then guard it with an eval: `BoxedWarningFirst` checks that rank 1 is the expected drug's boxed warning ([`evals/evaluators.py::76`](https://github.com/seanreed1111/rag-drug-prescribing-info/blob/dbcab9c8b33bb889ef6b659adfbb7adca4920f65/src/drug_rag/evals/evaluators.py#L76)), it's a hard gate at 1.0 ([`evals/thresholds.toml::19`](https://github.com/seanreed1111/rag-drug-prescribing-info/blob/dbcab9c8b33bb889ef6b659adfbb7adca4920f65/evals/thresholds.toml#L19)), and the generated dataset has one boxed-warning case per label that has one. When a structured source doesn't exist, the PDF version of this fix is a layout-aware parser plus a quote-findability eval with one case per boxed warning.

### DRUG-202: the answer quotes dosing text that changed

```text
Summary:     Cited answer uses dosing text from an older label
Priority:    High
Component:   Labels / ingest

Description (from the client):
  Our clinical team says the dosing paragraph the assistant quoted for one
  drug was revised in the label update last month. The answer and the
  citation match each other, but they match the old label.

Steps to reproduce:
  1. Ask the dosing question in the attached screenshot.
  2. Open the citation's DailyMed link.
Expected: Text from the current label.
Actual:   Text from the previous version.
```

**How it shows up.** Everything checks out internally: the citation exists, the quote is in the cited chunk, the faithfulness judge passes it. The answer is faithful to the wrong document.

**Diagnosis.** The trace says the evidence reached the model, so retrieval and generation aren't the problem; the oracle check would pass too. That points upstream of every eval, to the corpus. Each chunk carries the label's `version` and `effective_date` in its metadata ([`parse/chunk.py::25`](https://github.com/seanreed1111/rag-drug-prescribing-info/blob/dbcab9c8b33bb889ef6b659adfbb7adca4920f65/src/drug_rag/parse/chunk.py#L25)), so you can see which version each cited chunk came from, and `drug-rag refresh` lists labels that have a newer version than the one indexed.

**Stage at fault: the corpus.** Run `drug-rag refresh --apply` to download and re-index the newer labels. Then fix the eval set, because it shares the blind spot: the evals README asks for a `source_quote` and `label_version` on each hand-checked case, and a case whose quote no longer appears in the current label should fail loudly instead of passing on old text. Finally, schedule the refresh check so a revised label is caught before a client catches it.

### DRUG-203: a renal dosing answer stops halfway

```text
Summary:     Dose-adjustment answer cites the intro sentence but not the doses
Priority:    High
Component:   Answers

Description (from the client):
  Asked what dose to use in severe renal impairment. The answer quoted the
  sentence that introduces the adjustments, then said the label doesn't give
  the specific doses. The doses are in the label, right under that sentence.

Expected: The adjusted doses, cited.
Actual:   The intro sentence, then "the label doesn't specify".
```

**How it shows up.** A half answer with a real citation. The model did the right thing with what it was given: it said what the passage supports and no more.

**Diagnosis.** Label the gold evidence as two quotes, the lead-in sentence and the dose line. The trace says both are in the parsed text, but no single chunk holds both: `lost_at` is `chunked`. The chunker makes one chunk per section and splits only sections over 1,500 estimated tokens ([`parse/chunk.py::21`](https://github.com/seanreed1111/rag-drug-prescribing-info/blob/dbcab9c8b33bb889ef6b659adfbb7adca4920f65/src/drug_rag/parse/chunk.py#L21)). When it does split, it cuts at blank-line block boundaries with no overlap ([`parse/chunk.py::62`](https://github.com/seanreed1111/rag-drug-prescribing-info/blob/dbcab9c8b33bb889ef6b659adfbb7adca4920f65/src/drug_rag/parse/chunk.py#L62)). Every part gets the same drug-and-section header, so retrieval finds the first part well, but a lead-in paragraph and the list it introduces can land in different parts, and only the first part reaches the top of the ranking.

**Stage at fault: chunking.** Keep a paragraph that ends in a colon with the block that follows it, or carry the last block of each part into the next one as overlap. Add part 1's [evidence split rate](/blog/rag-evals-and-troubleshooting-for-pdf-pipelines/#chunking-and-metadata) to the eval run, with this question as a golden case holding both quotes, so the next change to chunk size shows up as a number. The project's tables are never split, so this is a paragraph-and-list problem, not a table problem.

### DRUG-204: pasting a product code returns nothing useful

```text
Summary:     Questions that give an NDC code instead of a drug name fail
Priority:    Medium
Component:   Search
Environment: Production, before hybrid search was added

Description (from the client):
  Our pharmacy techs work from the package, so they often paste the NDC code
  and ask "what strength is this?" The assistant either asks which drug we
  mean or says it can't find a match, even though the code is printed in the
  label's How Supplied section.

Steps to reproduce:
  1. Ask: What strength is NDC <code from the carton>?
Expected: The strength, cited from How Supplied.
Actual:   A clarifying question, or a refusal.
```

**How it shows up.** The system works for anyone who types a drug name and fails for anyone who types an identifier, which is exactly the split between semantic and keyword search.

**Diagnosis.** The gold quote is intact in the How Supplied chunk, so parsing and chunking pass. The question names no drug, so the analyzer can't apply a drug filter ([`plan/analyze.py`](https://github.com/seanreed1111/rag-drug-prescribing-info/blob/dbcab9c8b33bb889ef6b659adfbb7adca4920f65/src/drug_rag/plan/analyze.py)), and in the version this ticket was filed against, vector search was the only retriever, so it had to find a string of digits by meaning across every label. In the trace, `retrieved` is false. This is the "vector recall low, BM25 fine" row of part 1's [symptom table](/blog/rag-evals-and-troubleshooting-for-pdf-pipelines/#symptom-by-symptom), at a time when the system had no BM25 to be fine.

**Stage at fault: retrieval, and specifically the missing keyword index.** Two fixes, in order. First, the deterministic one: an NDC is an exact key, so look it up. A table from NDC to label, built when the labels are parsed, turns the question into a named-drug question before search starts. That table isn't in the repository. Second, give exact terms a keyword path, which the repository now has: a BM25 index built at ingest from the same chunks as Chroma, with a tokenizer that keeps doses like "2.5" and section numbers like "5.1" whole ([`index/keyword.py::55`](https://github.com/seanreed1111/rag-drug-prescribing-info/blob/dbcab9c8b33bb889ef6b659adfbb7adca4920f65/src/drug_rag/index/keyword.py#L55)), fused with the vector list by RRF before the rerank. The same tokenizer splits an NDC at its hyphens into its number segments, which BM25 can still match, because rare segments carry high weight. Then measure it: the repository added 10 `exact_term` eval cases (doses, section numbers, lab terms, a rare word, a misspelled brand with a dose), scored by `section_hit_at_3`, to run with `DRUG_RAG_SKIPS_BM25` set to true and then false. None of them is an NDC question, so add one with this ticket's code; if BM25 finds it and the lookup table never gets built, the ticket still closes.

### DRUG-205: one in eight questions refused since Tuesday

```text
Summary:     Large rise in "don't match closely enough" refusals
Priority:    Highest
Component:   Search
Environment: Production, after Tuesday's config release

Description (from the client):
  Since Tuesday, ordinary questions that used to work get "The label passages
  I found don't match this question closely enough to answer it." We counted
  roughly one in eight questions refused yesterday.

Expected: Answers for questions the labels cover.
Actual:   Frequent refusals.
```

**How it shows up.** A sudden, broad drop with a precise trigger: a release. No single question is special.

**Diagnosis.** Run the answers suite. `no_false_abstain`, which gates the refusal floor at refusing no more than 2% of answerable questions ([`evals/thresholds.toml::32`](https://github.com/seanreed1111/rag-drug-prescribing-info/blob/dbcab9c8b33bb889ef6b659adfbb7adca4920f65/evals/thresholds.toml#L32)), falls far below 0.98. The trace for a refused question shows the gold chunk inside the 30 candidates handed to the reranker, then nothing after it: the whole search was dropped because its best rerank score, even after one wider retry, was under `DRUG_RAG_MIN_RERANK_SCORE` ([`settings.py::83`](https://github.com/seanreed1111/rag-drug-prescribing-info/blob/dbcab9c8b33bb889ef6b659adfbb7adca4920f65/src/drug_rag/settings.py#L83)). The diff of Tuesday's release shows the floor was raised by hand.

**Stage at fault: the reranker gate.** The reranker ranked correctly; the threshold applied to its scores was wrong. Set the floor from data: `drug-rag evals floor` suggests one from each question's best search score ([`evals/floor.py::70`](https://github.com/seanreed1111/rag-drug-prescribing-info/blob/dbcab9c8b33bb889ef6b659adfbb7adca4920f65/src/drug_rag/evals/floor.py#L70)), and the project's default of 0 never refuses until that's done. The repository's changelog makes the same point for its own hybrid search: each search's best rerank score now comes from a different set of candidates, so the floor has to be recalibrated after BM25 was added. Then make the answers suite part of any release that touches retrieval settings, so the 0.98 gate catches the next hand-edited threshold before clients do.

### DRUG-206: a number in the answer isn't in the cited passage

```text
Summary:     Answer includes a time limit the cited paragraph doesn't contain
Priority:    High
Component:   Answers
Environment: Staging

Description (from the client):
  In staging, an answer about a missed dose said to take it within a specific
  number of hours. We opened the citation and that number isn't in the quoted
  paragraph. Production gives a different, correct answer.

Expected: Every number in the answer appears in its cited passage.
Actual:   A number with no support in the citation.
```

**How it shows up.** A plausible, specific claim with a citation attached, which is worse than no citation, because the citation makes it look checked.

**Diagnosis.** The trace says the right passage reached the model, and the oracle check (gold passage only) reproduces the extra number some of the time, so this is generation, not retrieval. But the repo is built to stop exactly this: every number in a sentence must appear in the passages that sentence cites ([`answer/checks.py::52`](https://github.com/seanreed1111/rag-drug-prescribing-info/blob/dbcab9c8b33bb889ef6b659adfbb7adca4920f65/src/drug_rag/answer/checks.py#L52)), and an answer that fails the checks is retried once with the problems spelled out, then refused ([`answer/checks.py::1-8`](https://github.com/seanreed1111/rag-drug-prescribing-info/blob/dbcab9c8b33bb889ef6b659adfbb7adca4920f65/src/drug_rag/answer/checks.py#L1-L8)). A failing answer reaching a user means the checks didn't run. Staging's environment has `DRUG_RAG_SKIPS_ANSWER_CHECKS=true`, a setting described as for debugging only ([`settings.py::117`](https://github.com/seanreed1111/rag-drug-prescribing-info/blob/dbcab9c8b33bb889ef6b659adfbb7adca4920f65/src/drug_rag/settings.py#L117)), left on after a debugging session; production doesn't have it, which is why production is fine.

**Stage at fault: generation, with the guard switched off.** Remove the flag from staging, and make the app log a loud warning at startup whenever it's on, so it can't hide. The deeper lesson is the one from part 1's [section on faithfulness](/blog/rag-evals-and-troubleshooting-for-pdf-pipelines/#generation-and-citations): the model will sometimes add a fact the passage doesn't hold, so the defence is a deterministic check after generation, plus the `numbers_supported` gate at 1.0 ([`evals/thresholds.toml::27`](https://github.com/seanreed1111/rag-drug-prescribing-info/blob/dbcab9c8b33bb889ef6b659adfbb7adca4920f65/evals/thresholds.toml#L27)) in the answers suite, not a better prompt alone.

## The six tickets at a glance

| Ticket | What users saw | Eval that points at it | `lost_at` | Stage | Fix |
|---|---|---|---|---|---|
| DRUG-201 | Boxed warning missing | Quote findability; `boxed_warning_first` | parsed | Parsing | Structured source by section code; hard gate |
| DRUG-202 | Old dosing text, cited | None until the golden set checks label versions | none | Corpus | Refresh and re-index; version-aware golden cases |
| DRUG-203 | Half answer | Evidence split rate | chunked | Chunking | Keep lead-ins with their lists; overlap |
| DRUG-204 | Product codes fail | Recall by query type; unique contribution | retrieved | Retrieval | Exact lookup; BM25 with RRF, now in the repo |
| DRUG-205 | Sudden refusals | `no_false_abstain` | final | Reranker gate | Calibrate the floor from data |
| DRUG-206 | Unsupported number | `numbers_supported`; faithfulness | none | Generation | Re-enable answer checks; warn when off |

Two of the six (DRUG-202 and DRUG-206) never lost the evidence at all, which is the point of tracing it: when the evidence reached the model and the answer is still wrong, stop tuning retrieval and look at the corpus, the model, or the guards around it.

## Versions and sources

The demo system resolves its dependencies through its `uv.lock` to anthropic 2.21.0, bm25s 0.3.17, chromadb 1.5.9, cohere 7.3.2, fastapi 0.168.1, httpx2 2.18.1, pydantic 2.14.4, pydantic-ai-slim 2.81.0, pydantic-evals 2.81.0 and pydantic-settings 2.16.4. The NDC lookup table proposed in DRUG-204 isn't in the repository at the commit linked here.

- [rag-drug-prescribing-info](https://github.com/seanreed1111/rag-drug-prescribing-info/tree/dbcab9c8b33bb889ef6b659adfbb7adca4920f65): the demo system.
- [Part 1: Evaluating a PDF RAG pipeline, and finding the stage that broke](/blog/rag-evals-and-troubleshooting-for-pdf-pipelines/).

The demo system's [`pyproject.toml`](https://github.com/seanreed1111/rag-drug-prescribing-info/blob/dbcab9c8b33bb889ef6b659adfbb7adca4920f65/pyproject.toml) at commit `dbcab9c`, as it stands for this post:

```toml
[project]
name = "drug-rag"
version = "0.2.0"
description = "RAG dataset and search index over FDA prescribing information for the top 50 US drugs"
readme = "README.md"
requires-python = ">=3.12"
license = "MIT"
dependencies = [
    "anthropic>=2.21.0",
    "bm25s>=0.3.17",
    "chromadb>=1.5.9",
    "cohere>=7.3.2",
    "fastapi>=0.168.1",
    "httpx2>=2.18.1",
    "logfire[httpx]>=6.2.0",
    "pydantic>=2.14.4",
    "pydantic-ai-slim[anthropic]>=2.81.0",
    "pydantic-evals>=2.81.0",
    "pydantic-settings>=2.16.4",
    "structlog>=26.1.0",
    "tenacity>=9.2.1",
    "uvicorn>=0.56.0",
]

[project.scripts]
drug-rag = "drug_rag.cli:main"

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/drug_rag"]

[dependency-groups]
dev = [
    "ruff>=0.17.7",
    "ty>=1.4.0",
    "pytest>=9.2.0",
    "pre-commit>=4.7.0",
    "pytest-asyncio>=1.5.0",
]

[tool.ruff]
line-length = 88
indent-width = 4
target-version = "py312"
# Markdown under these folders holds example code from agent tooling, not project code.
extend-exclude = [".claude", "plan", "thoughts"]

[tool.ruff.lint]
select = ["E4", "E7", "E9", "F"]
ignore = ["E402"]
fixable = ["ALL"]
unfixable = []

[tool.ruff.format]
quote-style = "double"
indent-style = "space"
skip-magic-trailing-comma = false
line-ending = "auto"

[tool.ty.src]
include = ["src", "tests"]
exclude = [".venv", "dist", "build", "*.egg-info"]

[tool.ty.environment]
python-version = "3.12"

[tool.ty.rules]
all = "warn"

[tool.pytest.ini_options]
testpaths = ["tests"]
asyncio_mode = "auto"
asyncio_default_fixture_loop_scope = "function"
addopts = "-m 'not labels'"
markers = [
    "labels: golden tests on the real DailyMed labels in data/spl (run `drug-rag download` first)",
]

[tool.logfire]
ignore_no_config = true  # library code makes spans; only the CLI configures Logfire
```
