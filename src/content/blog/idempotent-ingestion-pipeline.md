---
title: "Re-run it without fear: a document pipeline that never indexes half a file"
description: An ingestion pipeline for loan filings where uploading the same file twice stores it once, and a crash halfway through never leaves half a document in search. How it works, and the tests that prove it.
pubDate: 2026-12-21
topic: rag-and-document-pipelines
tags: [rag, reliability, system-architecture]
---

**In short:** I built a pipeline that takes in documents, in this case a company's loan agreement and its amendments, and prepares them to be searched, including by an AI assistant. Its whole job is to be safe to run again: the same file sent three times is stored once, and a crash in the middle never leaves a half-processed document where people can find it.

**The problem it solves:** most data teams have a nightly job that loads documents or records into a search system, and the questions after something goes wrong are always the same. Did last night's load run twice? Did the crash leave half a document behind? If we run it again, will we get duplicates? Usually the honest answer is "probably not", and nobody finds out until a search returns the same contract twice, or half of one.

**What I built:** a set of small services that run together on one laptop. Each document is identified by a fingerprint of its exact contents, so a repeat is recognised no matter what the file is called. Processing happens in steps that can each be repeated safely. A document only becomes searchable in one final all-or-nothing switch, after every step has worked, so until then searches keep showing the last complete version. A one-command demo shuts down all the background programs that do the processing while every document is being reprocessed, starts them again, and the results come out right with no manual cleanup.

**Where it stands:** the code is [public on GitHub](https://github.com/seanreed1111/idempotent-ingestion-pipeline), with automated tests. Ten of its eleven planned build phases are finished; the last, an optional move to a workflow engine called Temporal, isn't built. There's no search screen or query API yet: this project is the part that gets documents ready to search.

The rest of this post is for developers: the two guarantees, the code that keeps them, and the tests that try to break them.

---

The target documents are the Quantum Corporation term loan agreement from 2021, its sixteen amendments, a waiver and an agency agreement, pulled from SEC EDGAR. They're a good test: many documents that look alike, each one different, and amended often enough that re-processing is normal, not rare. Everything runs in Docker Compose v2 (I run it on WSL): Postgres 18 with pgvector (image `pgvector/pgvector:1.0.0-pg18-trixie`), SeaweedFS 4.58 for file storage, a FastAPI 0.168.3 upload service and three worker containers, all on Python 3.15.3. All code links point at commit [`69ec9a1`](https://github.com/seanreed1111/idempotent-ingestion-pipeline/tree/69ec9a11e498be956173ec09cabaff0d572ff758), so they keep showing the code this post describes.

## Two rules, and no orchestrator

The design exists to keep two promises:

1. **The same bytes are the same document**, however many times and under whatever names they arrive.
2. **The index never changes on a partial failure.** A document's new chunks become searchable in one transaction, and only after every stage for that document succeeded.

Two terms come up throughout. A *generation* is one complete attempt to index a document; search shows at most one generation per document. A *lineage* is a string of the processing versions a result was built with, such as `parse:1>chunk:2`; it's part of the key of every processing result, so results from different versions never collide.

There's no orchestration framework. Coordination is a Postgres table (`stage_runs`), a job queue that lives in the same Postgres (procrastinate 3.12.0), and a reconciler that runs every minute. The rest of this post is how those three pieces keep the two rules.

A word on "exactly once". Jobs can and do run more than once here: a killed worker's job is delivered again, and the reconciler re-queues anything that looks lost. What happens exactly once is the *effect*. Every write is keyed so that a repeat lands on the same row.

## The same bytes are the same document

Identity is the SHA-256 of the raw bytes, computed while the upload is read in 1 MiB blocks. Every id that names content (chunks and stored files) is derived from it, never random. Here's the chunk id, from [`hashing.py`](https://github.com/seanreed1111/idempotent-ingestion-pipeline/blob/69ec9a11e498be956173ec09cabaff0d572ff758/src/ingest/hashing.py#L46-L52):

```python
def chunk_id(doc_sha256: str, chunk_lineage: str, chunk_no: int) -> str:
    """Deterministic chunk id: re-running the chunk stage produces the same ids.

    The fields are joined with "|", which cannot appear in a hex digest, a lineage
    string or an integer, so two different inputs never produce the same string.
    """
    return sha256_bytes(f"{doc_sha256}|{chunk_lineage}|{chunk_no}".encode())
```

Because the id comes from its inputs, re-running the chunk stage writes the same ids, and an `ON CONFLICT DO UPDATE` overwrites rows instead of adding new ones. File storage works the same way: the raw file goes to `raw/<sha256>`, so writing it twice is harmless.

Taking a document in is one function, [`record_arrival`](https://github.com/seanreed1111/idempotent-ingestion-pipeline/blob/69ec9a11e498be956173ec09cabaff0d572ff758/src/ingest/documents.py#L65-L186). It stores the bytes (skipped if an object of the same size is already there), then opens one Postgres transaction that inserts the document with `ON CONFLICT (sha256) DO NOTHING`, records the arrival, and, for a new document, writes a `pending` row for its first stage. Upload one file three times under three names and you get one document, three arrivals and one stored object.

Two details matter more than they look:

- **The job is queued after the commit, not inside it.** The pending row is an outbox: it's the promise that work is owed. If the process dies between the commit and the queue call, the reconciler finds a pending row with no job and queues it. A comment in [`reconciler.py`](https://github.com/seanreed1111/idempotent-ingestion-pipeline/blob/69ec9a11e498be956173ec09cabaff0d572ff758/src/ingest/reconciler.py#L11) puts it as "the row is the promise; the job is the delivery".
- **Retried HTTP requests are safe too.** An optional `Idempotency-Key` header stores the first response. The same key with the same file returns that response byte for byte; the same key with a different file gets HTTP 409. Concurrent requests with one key wait in turn on a Postgres advisory lock (a lock on an arbitrary number rather than a row), held until the transaction ends.

The file type comes from the first bytes (`%PDF-` or not), never from the name, and the parse stage re-hashes the stored file and fails loudly if it doesn't match.

## Every stage is safe to repeat

A document goes through five stages, each a procrastinate task:

```text
parse -> chunk -> metadata -> embed -> publish
```

Parse turns HTML (selectolax 1.0.2) or PDF (pypdf 7.4.2) into text blocks with sections and pages. Chunk groups them. Metadata pulls out facts like the amendment number and filing date with fixed rules. Embed turns each chunk into a vector. Publish makes the result searchable.

Every stage runs inside the same wrapper, [`stage_guard`](https://github.com/seanreed1111/idempotent-ingestion-pipeline/blob/69ec9a11e498be956173ec09cabaff0d572ff758/src/ingest/stages/base.py#L156-L182). It claims the stage's row in `stage_runs` (insert if missing, then `SELECT ... FOR UPDATE`), skips the work if the row is already `done`, and otherwise marks it `running`. The stage writes with upserts only and marks itself done, usually in the same transaction as its writes. A stage that keeps failing is retried with backoff and then marked `dead`, which fails its generation and puts it on a dead-letter list at `GET /dead`.

Two procrastinate locks, set in [`dispatchers.py`](https://github.com/seanreed1111/idempotent-ingestion-pipeline/blob/69ec9a11e498be956173ec09cabaff0d572ff758/src/ingest/dispatchers.py#L29-L30), make repeated delivery cheap:

- `queueing_lock="<stage>:<generation_id>"` allows one waiting job per stage and generation. A second defer raises `AlreadyEnqueued`, which the code counts as success, so anything can safely queue anything.
- `lock="doc:<sha256>"` stops two stages of one document running at the same time, while different documents run in parallel across the three workers.

## Search sees all of a document or none of it

This is the part I care about most. A naive pipeline writes new chunks over the old ones, or points search at the new data and then fills it in. Either way, there's a window where search sees a mix, and a crash in that window makes it permanent.

Here, the embed stage writes a generation's vectors into a staging table, `index_entries`, tagged with the generation. Nothing there is visible. Search reads only one view, from [migration 0004](https://github.com/seanreed1111/idempotent-ingestion-pipeline/blob/69ec9a11e498be956173ec09cabaff0d572ff758/src/ingest/migrations/versions/0004_index_entries_live_index.py#L33-L40):

```sql
CREATE VIEW live_index AS
SELECT d.sha256, e.generation_id, e.chunk_id, e.embedding, e.metadata,
       c.text, c.page_start, c.page_end
  FROM documents d
  JOIN index_entries e ON e.generation_id = d.active_generation_id
  JOIN chunks c        ON c.chunk_id = e.chunk_id
```

So going live is one `UPDATE` of one pointer, `documents.active_generation_id`. The [publish stage](https://github.com/seanreed1111/idempotent-ingestion-pipeline/blob/69ec9a11e498be956173ec09cabaff0d572ff758/src/ingest/stages/publish.py#L20-L156) does it in a single transaction:

1. Lock the document row and the generation row, so two publishers can't race. If a newer generation is already live, mark this one superseded and stop: an older generation that finishes late never replaces a newer one.
2. Check that all four earlier stages are done and that the number of staged entries equals the number of chunks equals the count the embed stage expected. Any mismatch raises, and the transaction rolls back.
3. Mark the old generation superseded, mark this one active, move the pointer and record publish as done, in the same commit.

Postgres does the rest. Under its default READ COMMITTED isolation, each search query sees one snapshot, from entirely before the commit or entirely after it. The new entries were complete before the commit, so no query can see part of them.

The embed stage also resumes rather than restarts. On each pass it selects only chunks with no entry for this generation, in batches of 32:

```sql
SELECT c.chunk_id, c.chunk_no, c.text, ...
  FROM chunks c
 WHERE c.sha256 = :sha256 AND c.lineage = :chunk_l
   AND NOT EXISTS (
     SELECT 1 FROM index_entries e
      WHERE e.generation_id = :gen AND e.chunk_id = c.chunk_id)
 ORDER BY c.chunk_no
 LIMIT :batch
```

A worker killed after batch 5 of 10 resumes at batch 6, and the stage only counts as done when there's exactly one entry per chunk ([`embed.py`](https://github.com/seanreed1111/idempotent-ingestion-pipeline/blob/69ec9a11e498be956173ec09cabaff0d572ff758/src/ingest/stages/embed.py#L76-L152)).

## A test that has to be able to fail

The claim "search never sees half a document" is easy to write and easy to fake with a test that never looks at the right moment. The test I trust most is [`test_reader_never_sees_half.py`](https://github.com/seanreed1111/idempotent-ingestion-pipeline/blob/69ec9a11e498be956173ec09cabaff0d572ff758/tests/integration/test_reader_never_sees_half.py). It slows the embed stage down, re-indexes a document with a different chunker version, and has a background task read `live_index` every 50 ms the whole time. Every read must show exactly one generation with its full chunk count:

```python
assert len(seen) > 10  # the reader really was watching during the rebuild
assert all(len(poll) == 1 for poll in seen)  # one generation at a time, never zero
for poll in seen:
    ((gen, count),) = poll.items()
    assert count == full[gen]  # never half of one
assert {next(iter(p)) for p in seen} == {gen1, gen2}  # it saw the switch happen
```

Then a second test, the negative control, does what a naive pipeline does: it moves the pointer to the new generation *before* embedding. The same reader must catch the half-built state, or the test fails. That second test is what proves the first one can see a problem when there is one.

The other guarantees each have a test like it. A fake embedder that always rejects chunk 7 leaves search showing the previous generation exactly. A simulated crash after 5 embed batches leaves nothing visible, and the retry embeds only what's left. Twenty concurrent uploads of one file create one document. The [architecture doc](https://github.com/seanreed1111/idempotent-ingestion-pipeline/blob/69ec9a11e498be956173ec09cabaff0d572ff758/docs/architecture.md#13-how-the-guarantees-are-tested) maps each guarantee to its test.

## When workers die: the reconciler

Jobs get lost. A worker can be killed mid-job, or a process can die between a commit and a queue call. Rather than try to prevent every case, a periodic task, [`reconcile`](https://github.com/seanreed1111/idempotent-ingestion-pipeline/blob/69ec9a11e498be956173ec09cabaff0d572ff758/src/ingest/reconciler.py#L193), runs every minute and makes the tables true again:

1. **Generations:** any document without a generation for today's processing versions gets one.
2. **Lost jobs:** any pending or failed stage row with no waiting or running job is queued again.
3. **Stalled workers:** jobs whose worker missed its heartbeats for 30 seconds are re-queued. This is how a killed worker's job gets finished.
4. **Garbage:** after a grace period (24 hours by default), superseded generations and unused chunks are deleted. Failed generations are emptied but kept as tombstones, so a poisoned document isn't retried every day. `ingest replay` retries one on purpose after a fix.

Because every stage is safe to repeat, the reconciler can be blunt. It never has to work out whether a job half-ran; it just queues it again.

The [kill-a-worker demo](https://github.com/seanreed1111/idempotent-ingestion-pipeline/blob/69ec9a11e498be956173ec09cabaff0d572ff758/docs/kill-a-worker-demo.md) shows the whole thing. `make demo` loads some documents (by default two synthetic, EDGAR-shaped samples; `--corpus true` fetches the real filings), then redeploys with a new chunker version and a slowed-down embed step, so every document starts re-indexing. It runs `docker compose kill worker`, which sends SIGKILL to all three workers mid-build, and search still shows the old, complete versions. Then `docker compose up -d worker` starts them again. Once the stale heartbeats are noticed (30 seconds) and the next reconciler run comes round (up to a minute), the killed jobs are re-queued, embedding resumes where it stopped, and each document switches to its new version in one step, with no duplicates and no manual step.

## Changing one stage without re-running all of them

A full lineage looks like `parse:1>chunk:2>metadata:1>embed:1@hash-embedder-v1`. Stage versions live in one dictionary in [`pipeline.py`](https://github.com/seanreed1111/idempotent-ingestion-pipeline/blob/69ec9a11e498be956173ec09cabaff0d572ff758/src/ingest/pipeline.py#L16):

```python
STAGE_VERSIONS: Final = {"parse": 1, "chunk": 1, "metadata": 1, "embed": 1, "publish": 1}
```

Raise chunk to 2 and the lineage changes from chunk onward. The reconciler creates a new generation for every document; parse finds its row for `parse:1` already done and skips; chunk, metadata, embed and publish run for the new lineage while search keeps serving the old generation. The embedding model's name is part of the lineage too, so switching models re-indexes cleanly. Versions only move forward: undoing a change means raising the version again.

## How it's put together

Every swappable part sits behind a `typing.Protocol` in [`ports.py`](https://github.com/seanreed1111/idempotent-ingestion-pipeline/blob/69ec9a11e498be956173ec09cabaff0d572ff758/src/ingest/ports.py): file storage, the EDGAR fetcher, the parsers, the metadata extractor, the embedder and the job dispatcher. The three file stores (SeaweedFS over S3, local disk and memory) all pass one shared contract test suite.

A few choices worth explaining:

- **There's deliberately no Protocol over the vector index.** The all-or-nothing switch needs the index and the `documents` table in one Postgres transaction. A swappable vector store would need a two-phase publish, and that's a different, harder project.
- **The default embedder is a fake.** `HashEmbedder` makes deterministic vectors with no model download, so the stack starts in seconds and CI stays fast. Real embeddings come from `qwen3-embedding:0.6b` in Ollama (`ollama/ollama:0.40.24`), switched on with one extra Compose file. No API keys either way.
- **Metadata rules always win.** An optional step asks a local model (`qwen3.5:4b`) for facts the rules couldn't find, with a JSON schema and temperature 0. It only fills gaps, and its name joins the lineage, so turning it on re-runs from metadata onward and reuses parse and chunk.
- **Models never gate a pull request.** Anything that depends on a model runs in a separate nightly workflow, scored with pydantic-evals 2.82.0 against hand-labelled answers. CI on every pull request runs lint, unit, integration and an end-to-end job that starts the Compose stack.
- **SEC EDGAR is treated politely.** The fetcher sends the User-Agent SEC asks for and refuses to start without one, keeps to 8 requests a second (SEC allows 10) with one fetch at a time across all workers, and backs off on HTTP 429 and 5xx only. If sec.gov can't be reached, files dropped into `inbox/` become the same documents, because identity is the bytes.

File storage is SeaweedFS rather than MinIO, because MinIO stopped publishing free images. PDF text comes from pypdf, which is pure Python and BSD-licensed.

## What isn't built

- **Temporal orchestration** (phase 10, an optional stretch) isn't built. The design works without it.
- **There's no search API or query screen.** "Search" in this post means anything that reads the `live_index` view, which is what the tests and the demo do.

## Run it

You need Docker with Compose v2, `make`, and [uv](https://docs.astral.sh/uv/) 0.14.0 or newer (the demo and the tests run on your machine through uv). On WSL, clone into the Linux file system (for example `~/code/`), not under `/mnt/c`.

```bash
git clone https://github.com/seanreed1111/idempotent-ingestion-pipeline
cd idempotent-ingestion-pipeline
cp .env.example .env          # fake development values only
docker compose up -d --wait api worker
curl -F file=@tests/fixtures/edgar/amendment-15-sample.htm http://127.0.0.1:8000/documents
curl -F file=@tests/fixtures/edgar/amendment-15-sample.htm http://127.0.0.1:8000/documents
```

Both uploads return the same `sha256`. The first says `"is_new_document":true` and the second `false`. Then try the demo:

```bash
make demo
```

The README has the commands for the real EDGAR filings, real embeddings and the test suites.

## Dos and don'ts

✅ **Do** derive ids from content and inputs (a hash of the bytes, the lineage, the position), so a retry writes the same rows.

✅ **Do** queue the job after the commit, and keep a pending row as the record that work is owed.

✅ **Do** stage new results out of sight and make them live with one pointer move in one transaction.

✅ **Do** write a negative control for any test that claims something "never" happens. If the broken version passes too, the test proves nothing.

✅ **Do** put processing versions in the row keys, so a change to one stage re-runs that stage and the ones after it, and nothing else.

❌ **Don't** overwrite live index rows in place during a re-index. A crash halfway leaves a mix of old and new.

❌ **Don't** try to stop jobs from ever running twice. Make running twice harmless, and let a reconciler re-queue anything that looks lost.

❌ **Don't** identify documents by file name or upload time. The same file arrives under many names.

❌ **Don't** let model quality fail a pull request. Score models in a separate, non-blocking job.

## Versions

From the repo's `pyproject.toml`, `compose.yaml`, `Dockerfile` and README, at commit `69ec9a1`:

| Tool or package | Version |
|---|---|
| Python | 3.15.3 |
| uv | 0.14.0 or newer |
| Postgres + pgvector | `pgvector/pgvector:1.0.0-pg18-trixie` |
| procrastinate | 3.12.0 |
| SeaweedFS | 4.58 |
| FastAPI | 0.168.3 |
| uvicorn | 0.58.0 |
| SQLAlchemy | 2.1.10 |
| psycopg | 3.3.10 |
| Alembic | 1.20.1 |
| aioboto3 | 15.5.0 |
| selectolax | 1.0.2 |
| pypdf | 7.4.2 |
| pydantic | 2.14.4 |
| pydantic-settings | 2.16.4 |
| structlog | 26.1.0 |
| httpx2 | 2.18.1 |
| tenacity | 9.2.1 |
| Ollama | `ollama/ollama:0.40.24` |
| pydantic-evals | 2.82.0 |
| pytest | 9.2.0 |
| Hypothesis | 6.177.1 |
| testcontainers | 4.15.0 |
| ruff | 0.17.8 |
| ty | 1.5.0 |

The code, the architecture doc and the demo are all in [the repository](https://github.com/seanreed1111/idempotent-ingestion-pipeline).
