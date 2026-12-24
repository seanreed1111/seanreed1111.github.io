---
title: "Evaluating a PDF RAG pipeline, and finding the stage that broke"
description: What to measure from day one in a RAG pipeline over PDFs with BM25, vector search and a reranker, and how a poor score at each stage tells you where in the pipeline to look and what to change.
pubDate: 2026-12-23
isDateHidden: true
topic: rag-and-document-pipelines
tags: [rag, evals]
---

Many companies now build AI assistants that answer questions from their own documents: contracts, manuals, policies, filings. The usual design is called retrieval-augmented generation, or RAG. The system first searches the documents for the passages most likely to hold the answer, then asks a large language model to write an answer from those passages alone, citing which ones it used.

When such a system gives a wrong answer, the wrong answer is only the symptom. The cause can sit in any of half a dozen steps: the PDF was read badly, a key sentence was cut in half, the search ranked the right passage eleventh, or the model misread a passage it was given. Teams that measure only "was the final answer right?" end up changing things at random, because one number can't say which step failed.

This post is about measuring each step separately. It answers two questions: what belongs in the first set of measurements (the baseline evals) for a RAG pipeline over PDFs, and, when one of those numbers comes back poor, how to tell which step is at fault and what to try. The examples come from three RAG projects of mine, linked at the end, and every number quoted is one those projects recorded.

## The pipeline this post evaluates

This section fixes the pipeline so every eval below has a place to attach. It is a common shape for document question answering:

```mermaid
flowchart LR
  accTitle: The RAG pipeline under test
  accDescr: PDFs are parsed to text, cut into chunks with metadata, and indexed twice, in BM25 and in Chroma. A question searches both, the rankings are fused, a reranker orders the candidates, and the top chunks go to the LLM, which answers with citations.
  P["PDFs"] --> X["Parse:<br/>text, tables, OCR"]
  X --> C["Chunk + metadata:<br/>doc, page, section"]
  C --> B[("BM25 index")]
  C --> V[("Chroma<br/>vector index")]
  Q["Question"] --> B
  Q --> V
  B --> F["Fuse rankings<br/>(e.g. RRF)"]
  V --> F
  F --> R["Rerank<br/>top N"]
  R --> G["LLM answers<br/>with citations"]
```

Five things can go wrong, one per box: the parser loses text, the chunker splits the evidence, the indexes don't rank it high enough, the reranker throws it away, or the model misuses it. A baseline eval suite has one measurement at each of those boundaries, plus a few for the whole system.

## The idea that makes diagnosis possible

This section explains the one design choice that the rest of the post depends on: label evidence as text, not as chunk ids.

Every question in the test set (the golden set) carries a verbatim quote from the PDF that answers it. A chunk is relevant to a question if it contains that quote, after normalizing case, quote marks and whitespace. That single rule lets you ask the same question at every stage: is the quote in the parsed text? Is it intact inside one chunk? Is it in BM25's top 50? In Chroma's? In the fused list? In what the reranker kept? The first stage where the answer turns to "no" is where the evidence was lost.

Labeling by chunk id doesn't survive change. The moment you try a new chunk size, every id moves and the labels are worthless. A quote survives any parser, chunker or index you swap in.

My [credit-agreement-rag](https://github.com/seanreed1111/credit-agreement-rag/tree/0df65b905477fabc803207b38eea8bbde0b7d0e0) project works this way. Each of its 36 questions has a `verbatim_quote`, and its eval scores a retrieval hit when any retrieved chunk contains the quote and a citation hit when any cited chunk does ([`evaluation.py`](https://github.com/seanreed1111/credit-agreement-rag/blob/0df65b905477fabc803207b38eea8bbde0b7d0e0/src/credit_agreement_rag/evaluation.py#L76)). Its report also says plainly that substring checks are a lower bound: a correct answer drawn from a paraphrased passage scores as a miss, and a very short quote can match an unrelated chunk.

## Building the golden set

This section covers what each test question needs and where the questions come from. Without a golden set there are no evals, only impressions.

Each case holds:

- **The question**, phrased the way a user would ask it, not the way the document words it.
- **The gold answer**, short and checkable.
- **The evidence quotes**, copied verbatim from the PDF, plus the document and page they come from. A multi-part answer gets one quote per part.
- **A kind**, so scores can be broken down: a plain fact, a table lookup, a question needing two passages (multi-hop), a fact that changed between document versions, and questions the documents can't answer at all.
- **Which documents a correct citation may come from**, when the same fact appears in several.

The unanswerable questions matter as much as the rest. Without them you can't measure whether the system says "the documents don't say" instead of guessing.

Where questions come from, in order of value: real user questions from logs, questions written by someone who knows the documents, and questions an LLM drafts from sampled pages, which a person then checks and edits. LLM-drafted questions tend to reuse the document's own words, which flatters keyword search, so rewrite some of them into everyday phrasing.

Start with 30 to 50 cases and grow the set from real failures. credit-agreement-rag has 36: 13 easy, 8 medium and 15 hard; 20 whose answer never changed, 13 whose answer changed across amendments, and 3 the documents can't answer. That breakdown is what lets its report say "accuracy on changed answers" instead of one blended number.

Here is the case and the relevance rule in code. The snippets in this post were written for it, not taken from a repository; I ran them with fake retrievers and a fake judge in four pytest tests, and they haven't been run against a real PDF corpus.

```python
import math
import re
from dataclasses import dataclass, field

_SPACE = re.compile(r"\s+")
_QUOTES = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u00a0": " "})


def match_key(text: str) -> str:
    """Lowercase, straight quotes, one space between words: PDF text is rarely tidier."""
    return _SPACE.sub(" ", text.translate(_QUOTES)).strip().lower()


def contains(haystack: str, needle: str) -> bool:
    key = match_key(needle)
    return bool(key) and key in match_key(haystack)


@dataclass(frozen=True)
class GoldenCase:
    id: str
    question: str
    gold_answer: str
    evidence: tuple[str, ...]  # verbatim quotes from the PDF; empty when unanswerable
    doc_ids: tuple[str, ...] = ()  # documents a correct citation may come from
    page: int | None = None
    kind: str = "fact"  # fact | table | multi_hop | changed | unanswerable
    tags: tuple[str, ...] = field(default=())

    @property
    def answerable(self) -> bool:
        return bool(self.evidence)


def is_relevant(chunk_text: str, case: GoldenCase) -> bool:
    """A chunk counts as relevant when it holds a gold quote, whatever the chunker did."""
    return any(contains(chunk_text, quote) for quote in case.evidence)
```

## Question 1: what belongs in the baseline evals

This section walks the pipeline from left to right and names what to measure at each stage, how to compute it, and whether it needs an LLM. Deterministic checks come first because they are free, fast and never drift.

### Parsing and extraction

PDFs are a page-layout format, not a text format, so extraction is where PDF pipelines lose the most without anyone noticing. Measure:

- **Quote findability:** the share of gold quotes that appear in the parsed text of their document. It costs nothing and catches most parsing damage, because a quote that isn't in the parsed text can never be retrieved.
- **Empty or near-empty pages:** pages whose extracted text is shorter than a few dozen characters. On a scanned PDF these are pages with no text layer, which need OCR.
- **Table fidelity:** for a handful of tables, compare extracted cells with a hand-made copy. A table flattened into a stream of numbers loses which number belongs to which row and column.
- **Reading order and repeated junk:** on a sample of pages, check that two-column layouts read column by column, and count how often running headers, footers and page numbers land inside body text.

PDFs can also be the wrong input entirely. My [rag-drug-prescribing-info](https://github.com/seanreed1111/rag-drug-prescribing-info/tree/f5f3ade4ce5f56c6d334484a38a6e9a7afcf2c3d) project started out parsing drug-label PDFs and guessing at section boundaries. It moved to the FDA's structured XML, which carries official section codes, and the README records that the old PDFs were a mix of label versions and that one was the wrong product. No retrieval tuning fixes a corpus like that, so check the corpus as well as the parser: right documents, right versions, no duplicates.

### Chunking and metadata

- **Evidence split rate:** the share of gold quotes that don't sit whole inside any single chunk. A quote cut across two chunks is half-findable by every retriever.
- **Chunk size distribution:** minimum, median and maximum length in tokens. A long tail of tiny chunks usually means headers and page furniture became chunks of their own.
- **Metadata completeness and correctness:** every chunk should carry its document id, page number and section; spot-check 20 against the PDF. Citations and filters are only as good as this metadata.
- **Duplicate rate:** near-identical chunks (repeated boilerplate, the same clause in several versions) crowd the top of every ranking.

### Retrieval: BM25, vectors, and fused, measured separately

Measure each index on its own before measuring the fusion, so you can see what each one contributes.

- **Recall@k** at the two depths that matter: the candidate depth each retriever hands to fusion (say 50), and the final number of chunks the model sees (say 8). Recall at the candidate depth is the ceiling for everything after it.
- **MRR (mean reciprocal rank):** the average of 1 divided by the rank of the first relevant chunk, so a hit at rank 1 scores 1 and a hit at rank 4 scores 0.25. It rewards putting the evidence near the top.
- **nDCG@10:** when you grade relevance in levels (answers it, helps, doesn't), nDCG rewards rankings that put the better chunks first. It needs graded labels, so add it once the binary metrics are in place.
- **Unique contribution:** for each retriever, the share of questions whose evidence only it found. If BM25 never finds anything the vector index misses, it is costing latency for nothing, and the reverse also holds.
- **Filter correctness:** when queries filter on metadata (one document, one date range), check that the filter doesn't remove the gold chunk.

```python
def first_relevant_rank(ranked: list[str], case: GoldenCase) -> int | None:
    return next((i for i, text in enumerate(ranked, start=1) if is_relevant(text, case)), None)


def recall_at_k(ranked: list[str], case: GoldenCase, k: int) -> float:
    """Share of the gold quotes found in the top k (1.0 or 0.0 for a single quote)."""
    top = ranked[:k]
    found = sum(any(contains(t, q) for t in top) for q in case.evidence)
    return found / len(case.evidence)


def reciprocal_rank(ranked: list[str], case: GoldenCase, k: int = 10) -> float:
    rank = first_relevant_rank(ranked[:k], case)
    return 1.0 / rank if rank else 0.0


def ndcg_at_k(ranked: list[str], grades: dict[str, int], k: int = 10) -> float:
    """grades maps a chunk's text to a graded label (2 answers it, 1 helps, 0 doesn't)."""
    gains = [grades.get(text, 0) for text in ranked[:k]]
    dcg = sum(g / math.log2(i + 2) for i, g in enumerate(gains))
    ideal = sorted(grades.values(), reverse=True)[:k]
    idcg = sum(g / math.log2(i + 2) for i, g in enumerate(ideal))
    return dcg / idcg if idcg else 0.0
```

Here is what measuring separately showed in my [rag-over-sales-spreadsheets](https://github.com/seanreed1111/rag-over-sales-spreadsheets/tree/4d2f2807613fb5cc182d8569a11376521c09e5b6) project (spreadsheets rather than PDFs, but the retrieval stage is the same: BM25 plus vectors fused with reciprocal rank fusion). Its eval doc records these runs ([section 10](https://github.com/seanreed1111/rag-over-sales-spreadsheets/blob/4d2f2807613fb5cc182d8569a11376521c09e5b6/docs/rag-over-excel-evals-first-build-algorithm.md#10-slice-4-search)):

| Ranker | Golden 12: hit@1 / hit@3 / MRR@10 | Paraphrased 6: hit@1 / hit@3 / MRR@10 |
|---|---|---|
| Vectors only | 0.92 / 0.92 / 0.93 | 0.33 / 0.50 / 0.43 |
| BM25 only | 1.00 / 1.00 / 1.00 | 0.17 / 0.50 / 0.31 |
| Hybrid (RRF) | 0.92 / 1.00 / 0.96 | 0.17 / 0.50 / 0.38 |

BM25 won the golden set outright because every golden question shared a distinctive word with its answer, such as an order number. That is a property of the golden set, not proof that vectors are useless, and the paraphrased set, where those words are gone, shows every ranker struggling. (That project's embedder is an offline hash of character n-grams, so it behaves like fuzzy keyword matching; the doc names the paraphrase set as the test of what a real embedding model adds.) The lesson for the baseline: include questions worded unlike the document, or your eval will tell you keyword search is all you need.

### Reranker

- **Recall@final_k before and after reranking:** the lift is the reranker's whole reason to exist. If recall@8 is the same with and without it, it is spending latency and money for nothing.
- **Reranker loss:** the share of questions whose evidence was in the candidates handed to the reranker but not in what it kept. This is the reranker's own error, separate from retrieval's.
- **MRR before and after:** a reranker that keeps the evidence but moves it from rank 2 to rank 7 can still hurt the answer, because models attend unevenly to long contexts.

### Generation and citations

These need the model, and most need an LLM judge.

- **Answer correctness:** a judge compares the answer with the gold answer. credit-agreement-rag grades CORRECT as 1, PARTIAL as 0.5 and WRONG as 0 ([`evaluation.py`](https://github.com/seanreed1111/credit-agreement-rag/blob/0df65b905477fabc803207b38eea8bbde0b7d0e0/src/credit_agreement_rag/evaluation.py#L62)). Three grades are easier for a judge to apply consistently than a 1 to 10 scale.
- **Faithfulness (groundedness):** every claim in the answer is supported by the chunks it was given. An answer can be correct and unfaithful (the model knew the fact from training) or faithful and wrong (the passage it relied on was outdated). Both matter, and they point to different fixes.
- **Citation validity:** cited chunk ids exist among the chunks that were sent. credit-agreement-rag drops citations that point outside the retrieved set and counts them ([`answering.py`](https://github.com/seanreed1111/credit-agreement-rag/blob/0df65b905477fabc803207b38eea8bbde0b7d0e0/src/credit_agreement_rag/answering.py#L49)), which turns "the model invents sources" into a number.
- **Citation correctness:** a cited chunk contains the gold quote, or at least comes from one of the documents a correct citation may come from. This is deterministic once citations are valid.
- **Correct abstention:** on unanswerable questions, the share where the system says the documents don't contain the answer.
- **False abstention:** on answerable questions, the share where it wrongly says that. Tune for the first and you can quietly ruin the second, so always report the pair.

### Operations

- **Latency per stage**, as p50 and p95, not only end to end. The reranker and the LLM usually dominate.
- **Tokens and cost per question**, including the judge's tokens.
- **Judge agreement:** grade 20 to 30 answers by hand and check how often the judge agrees. A judge you haven't checked is one more unmeasured stage.

### The baseline at a glance

| Stage | Metric | How it's computed | Needs an LLM |
|---|---|---|---|
| Parse | Quote findability, empty pages, table cell accuracy | Substring match; character counts; hand-made table copies | No |
| Chunk | Evidence split rate, size distribution, metadata spot checks | Quote inside one chunk; token counts; sample against the PDF | No |
| BM25, vectors | Recall@50, recall@8, MRR, unique contribution | Gold quote in ranked chunks | No |
| Fusion | Recall@50 and MRR versus the best single retriever | Same | No |
| Rerank | Lift in recall@8 and MRR, reranker loss | Before versus after | No |
| Generate | Correctness, faithfulness | Judge against gold answer; judge against given chunks | Yes |
| Cite | Validity, correctness | Ids in sent set; quote in cited chunk | No |
| Abstain | Correct and false abstention | Flag on unanswerable versus answerable cases | No, if the answer is structured |
| Operate | Latency p50/p95 per stage, cost per question, judge agreement | Timers, token counts, hand grades | Partly |

## Wiring it up: one trace per question

This section turns the stage-by-stage idea into code: for each golden case, follow the evidence through the pipeline and record the first stage it didn't survive. Each stage sits behind a `typing.Protocol`, so you can swap BM25, Chroma or the reranker and rerun the same trace.

```python
import asyncio
from typing import Protocol

from pydantic_settings import BaseSettings, SettingsConfigDict


class EvalSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="RAG_", env_file=".env")

    candidates_per_retriever: int = 50  # top-N each index hands to fusion
    final_k: int = 8  # chunks the generator sees
    rrf_k: int = 60
    uses_reranker: bool = False  # RAG_USES_RERANKER=true turns it on


class Retriever(Protocol):
    name: str

    async def search(self, query: str, k: int) -> list[str]: ...


class Reranker(Protocol):
    async def rerank(self, query: str, texts: list[str], top_n: int) -> list[str]: ...


def rrf(rankings: list[list[str]], k: int, depth: int) -> list[str]:
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, text in enumerate(ranking[:depth], start=1):
            scores[text] = scores.get(text, 0.0) + 1.0 / (k + rank)
    return sorted(scores, key=scores.__getitem__, reverse=True)


STAGES = ("parsed", "chunked", "retrieved", "fused", "final")


@dataclass
class EvidenceTrace:
    case_id: str
    reached: dict[str, bool]

    @property
    def lost_at(self) -> str | None:
        """The first stage the gold evidence did not survive, or None if it reached the LLM."""
        return next((stage for stage in STAGES if not self.reached[stage]), None)


async def trace(
    case: GoldenCase,
    parsed_text: str,
    chunks: list[str],
    retrievers: list[Retriever],
    reranker: Reranker | None,
    settings: EvalSettings,
) -> EvidenceTrace:
    n = settings.candidates_per_retriever
    rankings = await asyncio.gather(*(r.search(case.question, n) for r in retrievers))
    fused = rrf(list(rankings), settings.rrf_k, depth=n)
    pool = fused[:n]
    final = (
        await reranker.rerank(case.question, pool, settings.final_k)
        if reranker and settings.uses_reranker
        else pool[: settings.final_k]
    )
    in_any = lambda texts: any(is_relevant(t, case) for t in texts)  # noqa: E731
    return EvidenceTrace(
        case_id=case.id,
        reached={
            "parsed": all(contains(parsed_text, q) for q in case.evidence),
            "chunked": all(any(contains(c, q) for c in chunks) for q in case.evidence),
            "retrieved": any(in_any(r) for r in rankings),
            "fused": in_any(pool),
            "final": in_any(final),
        },
    )
```

Run `trace` over the answerable cases and count `lost_at`. A table like "parsed 2, chunked 5, retrieved 1, fused 0, final 3, reached the model 25" is a diagnosis in one line: chunking is the biggest leak, then the reranker. The constant 60 in RRF is the value from the paper that introduced the method (Cormack, Clarke and Büttcher, 2009); keep it unless an eval says otherwise.

## Question 2: when a number is poor, where to look

This section is the troubleshooting guide. The rule underneath it is simple: work from left to right, and fix the first stage that fails, because every stage after it is being judged on bad input.

```mermaid
flowchart TD
  accTitle: Diagnosing a poor answer score
  accDescr: Start from low answer correctness. If the gold evidence reached the model, the fault is in generation or the judge. If not, walk back through reranker, fusion, retrievers, chunking and parsing to find the first stage that lost it.
  A["Answer correctness is low"] --> O{"Oracle context:<br/>correct when given<br/>the gold chunks?"}
  O -- "No" --> GEN["Generation or judge:<br/>prompt, model, context format,<br/>check the judge by hand"]
  O -- "Yes" --> FIN{"Evidence in the<br/>final chunks?"}
  FIN -- "Yes" --> USE["Model had it but misused it:<br/>ordering, too many chunks,<br/>conflicting versions"]
  FIN -- "No" --> POOL{"In the reranker's<br/>candidates?"}
  POOL -- "Yes" --> RR["Reranker dropped it:<br/>truncation, input format,<br/>domain fit"]
  POOL -- "No" --> RET{"In BM25's or<br/>Chroma's top N?"}
  RET -- "Yes" --> FUS["Fusion pushed it out:<br/>depth, weights"]
  RET -- "No" --> CH{"Quote whole<br/>in one chunk?"}
  CH -- "Yes" --> QRY["Retrieval misses:<br/>tokenizer, embedding model,<br/>query wording, filters"]
  CH -- "No" --> PA{"Quote in the<br/>parsed text?"}
  PA -- "Yes" --> CHK["Chunking split it:<br/>boundaries, size, tables"]
  PA -- "No" --> PRS["Parsing lost it:<br/>OCR, tables, layout,<br/>or the wrong PDF"]
```

### Isolate each stage with known-good input

The fastest way to blame a stage is to hand it perfect input and see if it still fails. The first branch above is the most useful one: give the generator the gold quotes directly, as if retrieval were perfect, and compare its score with the real run. If the oracle score is high and the real score is low, stop tuning prompts and go fix retrieval. If both are low, retrieval isn't the problem yet.

```python
from typing import Literal


@dataclass(frozen=True)
class Answer:
    text: str
    citations: tuple[int, ...]  # positions of the chunks the answer relies on
    not_in_documents: bool = False


class Generator(Protocol):
    async def answer(self, question: str, chunks: list[str]) -> Answer: ...


class Judge(Protocol):
    async def grade(
        self, question: str, gold: str, answer: str
    ) -> Literal["CORRECT", "PARTIAL", "WRONG"]: ...


GRADE = {"CORRECT": 1.0, "PARTIAL": 0.5, "WRONG": 0.0}


async def correctness(
    cases: list[GoldenCase], contexts: list[list[str]], gen: Generator, judge: Judge
) -> float:
    """Mean judge grade over answerable cases, given the context each case gets."""
    scores = []
    for case, chunks in zip(cases, contexts, strict=True):
        if not case.answerable:
            continue
        answer = await gen.answer(case.question, chunks)
        scores.append(GRADE[await judge.grade(case.question, case.gold_answer, answer.text)])
    return sum(scores) / len(scores) if scores else 0.0


# real = await correctness(cases, retrieved_contexts, gen, judge)
# oracle = await correctness(cases, [list(c.evidence) for c in cases], gen, judge)
```

The same trick works at every stage. Feed the reranker the gold chunk mixed with 49 retrieved distractors to test it alone; feed the chunker the hand-checked text of one page to test it without the parser.

### Symptom by symptom

| Poor number | Likely causes | Where to look | What to try |
|---|---|---|---|
| Quote findability | Scanned pages with no text layer; tables flattened; two-column pages read across; ligatures and hyphenation at line ends; wrong or outdated PDF | Parser output for the failing pages, side by side with the PDF | OCR for empty pages; a layout-aware parser for tables and columns; join hyphenated line breaks; check the corpus manifest |
| Evidence split rate | Fixed-size chunks cutting mid-sentence or mid-table; chunks too small | Chunk boundaries around each failing quote | Split on headings and paragraphs first, size second; keep each table whole; add overlap; retrieve small chunks but send their parent section |
| BM25 recall low, vectors fine | Query words differ from document words; tokenizer splits identifiers like `7.02(b)` or order numbers badly; stopword list removes meaningful words | Tokens produced for the query and for the gold chunk | Expected on paraphrased questions; fix the tokenizer for identifiers; make sure index and query use the same analyzer |
| Vector recall low, BM25 fine | Exact identifiers, numbers and defined terms, which embeddings blur; embedding model unsuited to the domain; missing task prefixes; index built with a different model than the query; chunks so long the key sentence is diluted | Similarity of the gold chunk to the query; the index's recorded model and settings | Keep BM25 for exact terms; try a stronger or domain-tuned embedder; add the prefixes the model expects; shorter chunks |
| Both retrievers low | Evidence split or lost upstream; question needs two passages; metadata filter excludes the gold chunk | The trace's `lost_at`; the filter applied | Fix upstream first; query rewriting or decomposition for multi-part questions; test filters on gold cases |
| Fused worse than the best single retriever | Candidate depth too shallow; one retriever adding mostly noise | Recall@50 for each retriever and for the fused list | Fuse deeper lists; weight the stronger retriever; drop a retriever with no unique contribution |
| Reranker loss high | Reranker reads only the first part of long chunks; chunk sent without its title or section; reranker weak on the domain | Length of dropped gold chunks against the reranker's input limit | Shorter chunks or put the key text first; prepend document title and section; try another reranker; rerank more candidates |
| Correctness low, oracle high | Retrieval, not generation | Everything above | Stop changing the prompt |
| Correctness low, oracle low | Prompt; model; answer format; a wrong gold answer; a strict judge | The failing answers next to the gold answers, read by hand | Fix the gold set first; tighten the prompt; try a stronger model; recheck the judge |
| Correct context, wrong answer | Conflicting versions of the same clause; tables presented as flat text; evidence buried among many chunks | The chunks sent, in order | Add version or date metadata and show it to the model; send tables as Markdown; send fewer chunks |
| Faithfulness low | Model answers from memory; prompt doesn't require grounding | Unsupported sentences flagged by the judge | Require a citation per claim; structured output with citation ids; refuse when nothing supports the answer |
| Citation validity low | Ids the model can't see or copy exactly | Raw model output against the sent ids | Show short stable ids next to each chunk; validate and drop invalid ones, and count them |
| Unanswerable questions answered | No instruction to abstain; a score threshold that can't separate weak from strong matches | Top scores for off-topic and answerable questions side by side | Give the model an explicit "not in documents" field; gate on a reranker score calibrated on the golden set, not on a fusion score |
| False abstentions high | Abstain instruction too strict; evidence really missing | The trace for those cases | If evidence reached the model, loosen the instruction; if not, it's retrieval |
| Latency or cost high | Reranking too many candidates; too many chunks to the model; long chunks; judge on every run | Per-stage timers and token counts | Rerank fewer candidates; lower final k where recall allows; cache embeddings; run the judge on a schedule |

Three rows deserve the real examples behind them.

**Missing task prefixes.** Some embedding models are trained with a prefix on every input. credit-agreement-rag uses nomic-embed-text-v1.5, and its embedder adds `search_document: ` to chunks and `search_query: ` to questions, with a comment that leaving them off silently lowers recall ([`embedding.py`](https://github.com/seanreed1111/credit-agreement-rag/blob/0df65b905477fabc803207b38eea8bbde0b7d0e0/src/credit_agreement_rag/embedding.py#L14-L16)). The same project records the embedding model and chunk settings next to the index and refuses to load an index built with different ones ([`store.py`](https://github.com/seanreed1111/credit-agreement-rag/blob/0df65b905477fabc803207b38eea8bbde0b7d0e0/src/credit_agreement_rag/store.py#L62-L77)), which rules out the "indexed with one model, queried with another" failure. With Chroma, the equivalent trap is adding your own embeddings and then querying with `query_texts`, which embeds the question with the collection's own embedding function; query with `query_embeddings` from the same model instead, and check that the collection's distance setting is the one your model expects.

**Fusion scores can't gate abstention.** In rag-over-sales-spreadsheets, six off-topic questions got top fused scores of 0.0302 to 0.0325, and the lowest top score of an answerable question was 0.0325, so a threshold of 0.025 never abstained ([section 10](https://github.com/seanreed1111/rag-over-sales-spreadsheets/blob/4d2f2807613fb5cc182d8569a11376521c09e5b6/docs/rag-over-excel-evals-first-build-algorithm.md#10-slice-4-search)). A reciprocal-rank score only says where a chunk ranked, not how well it matched. rag-drug-prescribing-info gates on the reranker's score instead, with a floor that has its own calibration command ([architecture doc](https://github.com/seanreed1111/rag-drug-prescribing-info/blob/f5f3ade4ce5f56c6d334484a38a6e9a7afcf2c3d/docs/architecture.md#5-answer)); its default floor of 0 never refuses until it's calibrated.

**Conflicting versions.** credit-agreement-rag's corpus is a loan agreement amended sixteen times, where the current copy shows deleted words struck through next to the new ones. Its first version keeps the struck text on purpose ([`parsing.py`](https://github.com/seanreed1111/credit-agreement-rag/blob/0df65b905477fabc803207b38eea8bbde0b7d0e0/src/credit_agreement_rag/parsing.py#L3)), and its golden set marks 13 questions as "changed across amendments" so the eval can measure what that costs. Its first full baseline run hasn't been committed yet, so I have no scores to report from it; the point here is the design, which makes "right passage, wrong version" show up as its own number instead of hiding inside overall accuracy.

### When the eval is what's wrong

Before you change the pipeline, rule out the eval:

- **The golden set has a bias.** The BM25 result above came from questions that all shared a rare word with their answer.
- **The gold answer is wrong or out of date.** Read failing cases by hand before trusting the failure.
- **Substring matching misses a real hit.** A quote with a page break, footnote marker or different hyphenation in the middle fails a substring check. Normalize harder, or shorten the quote to its distinctive part.
- **The judge drifted.** Re-grade a sample by hand whenever you change the judge's model or prompt.

## Dos and don'ts

- ✅ Label every golden case with verbatim evidence quotes, so labels survive any change to the parser or chunker.
- ✅ Include paraphrased and unanswerable questions from the start.
- ✅ Measure BM25, vectors and the fused list separately, at candidate depth and at final depth.
- ✅ Record where the evidence was lost for every failing case, and fix the earliest stage first.
- ✅ Run the oracle-context check before touching the prompt.
- ✅ Report correct abstention and false abstention together.
- ✅ Check the LLM judge against your own grades on a sample.
- ✅ Store each run's settings, commit and per-question results, so two runs can be compared line by line.
- ❌ Don't label relevance with chunk ids.
- ❌ Don't trust one blended accuracy number; break it down by question kind.
- ❌ Don't gate abstention on a rank-fusion score; it encodes rank, not match quality.
- ❌ Don't add a reranker, a bigger model or query rewriting until an eval shows the stage it fixes is the one failing.
- ❌ Don't build a golden set only from questions an LLM drafted from the document's own wording.
- ❌ Don't assume the PDFs themselves are right: check versions, duplicates and that each file is the document you think it is.


## Next in this series

[Part 2: Six RAG bug tickets, traced to the stage that broke](/blog/rag-bug-tickets-case-study/) puts this method to work on a real system: six invented client bug tickets against my drug-label RAG assistant, each traced from the complaint to the stage at fault and the fix.

## Versions and sources

The snippets in this post were written for it, not taken from a repository. I ran them with Python 3.13.18, pydantic 2.14.4, pydantic-settings 2.16.4 and pytest 9.2.0, against fake retrievers, a fake reranker and a fake judge.

Other libraries and models named in the post, at the versions I'd pin today for a pipeline like this: chromadb 1.5.9, bm25s 0.3.17, Docling 2.159.1 and pdfplumber 0.11.11 for PDF parsing, sentence-transformers 6.3.0 for local cross-encoder reranking, and fastembed 0.10.0 with nomic-embed-text-v1.5 (the version credit-agreement-rag pins). rag-drug-prescribing-info, which part 2 will use as its demo system, resolves its dependencies through its `uv.lock` to anthropic 2.21.0, chromadb 1.5.9, cohere 7.3.2, fastapi 0.168.1, httpx2 2.18.1, pydantic 2.14.4, pydantic-ai-slim 2.81.0, pydantic-evals 2.81.0 and pydantic-settings 2.16.4.

- [rag-drug-prescribing-info](https://github.com/seanreed1111/rag-drug-prescribing-info/tree/f5f3ade4ce5f56c6d334484a38a6e9a7afcf2c3d): drug-label RAG that moved from PDFs to structured XML and gates refusals on a reranker floor; the demo system for part 2.
- [credit-agreement-rag](https://github.com/seanreed1111/credit-agreement-rag/tree/0df65b905477fabc803207b38eea8bbde0b7d0e0): baseline RAG over an amended credit agreement, 36 graded questions, retrieval and citation scores beside answer accuracy.
- [rag-over-sales-spreadsheets](https://github.com/seanreed1111/rag-over-sales-spreadsheets/tree/4d2f2807613fb5cc182d8569a11376521c09e5b6): hybrid BM25 and vector search with RRF, and the BM25-versus-hybrid and abstention findings quoted above.
- Cormack, Clarke and Büttcher, "Reciprocal Rank Fusion outperforms Condorcet and individual Rank Learning Methods", SIGIR 2009.

rag-drug-prescribing-info's [`pyproject.toml`](https://github.com/seanreed1111/rag-drug-prescribing-info/blob/f5f3ade4ce5f56c6d334484a38a6e9a7afcf2c3d/pyproject.toml) at commit `f5f3ade`, as it stands for this post:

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
