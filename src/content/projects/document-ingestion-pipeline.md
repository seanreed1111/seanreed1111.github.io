---
title: Document Ingestion Pipeline
summary: Gets a pile of loan documents ready to search, and is safe to run again. The same file is stored once however often it arrives, and a crash never leaves half a document in search.
stack: [Python, PostgreSQL, pgvector, FastAPI, Docker Compose, SeaweedFS]
repo: https://github.com/seanreed1111/idempotent-ingestion-pipeline
featured: true
order: 3
---

**In short:** this project takes in documents (web pages and PDFs), cuts them into short passages and gets them ready to search, including by an AI assistant. It's built so that running it again is always safe. The same file sent three times is stored once, and a crash in the middle never leaves a half-finished document where people can find it.

**The problem it solves:** many companies have a job that loads documents into a search system every night. When something goes wrong, the same questions come up. Did last night's load run twice? Did the crash leave half a contract behind? If we run it again, will we get duplicates? Often the honest answer is "probably not", and nobody knows for sure until a search returns half a contract. This project is designed so that running twice, crashing and starting again are all harmless, and its tests crash it on purpose to check.

**Where it stands:** the pipeline is built, with automated tests that stop it halfway and check the result. One optional part of the plan, a version that runs on a tool called Temporal, isn't built. There's no search page either: this is the part that gets documents ready, and another program would do the searching.

The rest of this page is the technical detail.

## The problem

Jobs in a pipeline like this do run more than once. A killed worker's job is delivered again, people upload the same file under two names, and a new version of the code means processing every document again, from the step that changed. Making sure that each step runs exactly once is hard. Making sure that a repeat changes nothing is easier, so that's what this pipeline does.

It keeps two promises:

1. **The same bytes are the same document,** whatever the file is called and however often it arrives. A corrected file has other bytes, so it's a new document, and the old one stays.
2. **Search never shows part of a document.** A new one stays hidden until it's complete. One that's processed again keeps its old result until the new one is complete.

## How it works

```mermaid
flowchart TB
  accTitle: How a document becomes searchable
  accDescr: An uploaded file is identified by a hash of its bytes. A known file only gets its arrival recorded. A new file goes through parse, chunk, metadata and embed into a staging table that search can't see. If everything is complete, one update makes it live. If not, search stays as it was.
  U(["A file arrives"]) --> H{"Seen these<br/>bytes before?"}
  H -- "yes" --> R["Record the arrival,<br/>store nothing new"]
  H -- "no" --> S["Parse, chunk, metadata, embed:<br/>each step is safe to repeat"]
  S --> T[("Staging table,<br/>hidden from search")]
  T --> C{"Is every<br/>passage there?"}
  C -- "yes" --> L[("Live: one pointer<br/>moves")]
  C -- "no" --> K["Search stays<br/>as it was"]
```

- **A fingerprint is the identity.** A document is known by the SHA-256 hash of its bytes. The ids of its passages are [worked out from that hash, the processing version and their position](https://github.com/seanreed1111/idempotent-ingestion-pipeline/blob/69ec9a11e498be956173ec09cabaff0d572ff758/src/ingest/hashing.py#L46-L52), so a repeated step writes the same rows again instead of new ones.
- **Going live is one update.** New passages are written where search can't see them. The last step checks that all of them are there, and then [moves one pointer in one transaction](https://github.com/seanreed1111/idempotent-ingestion-pipeline/blob/69ec9a11e498be956173ec09cabaff0d572ff758/src/ingest/stages/publish.py). Any program that searches through the `live_index` view gets this guarantee.
- **Lost work is found again.** Every minute, a cleanup task looks for jobs that were lost or whose worker went silent, and puts them back in the queue. An interrupted embedding step picks up at the first passage that's missing. This needs at least one running worker. A step that keeps failing goes on a list, and waits for a person to start it again.
- **The queue lives in the same database.** Postgres holds the documents, the progress of each step, the job queue (procrastinate 3.12.0) and the vectors, so there's one place to look when something is wrong.

It runs on Python 3.15.3 with FastAPI 0.168.3, PostgreSQL 18 with pgvector (image `pgvector/pgvector:1.0.0-pg18-trixie`) and SeaweedFS 4.58 for the files.

## What's tested, and what isn't

- **Killing workers.** One test kills the worker that's in the middle of embedding a document. It checks that search never sees part of that document, and that it goes live by itself with every passage and no duplicates.
- **Watching search during a rebuild.** Another test reads the search index every 50 milliseconds while a document is processed again, and only ever sees a complete version. [A second test breaks the rule on purpose](https://github.com/seanreed1111/idempotent-ingestion-pipeline/blob/69ec9a11e498be956173ec09cabaff0d572ff758/tests/integration/test_reader_never_sees_half.py), and the same reader has to catch it. That shows that the first test is able to fail.

Both run on every change. They use one short, made-up filing, and a stand-in for the embedding model, which makes repeatable numbers and not meaningful ones. Real embeddings, from a model that runs locally in Ollama, are a setting, and a separate nightly job checks them. PDFs are only tested on their own, not through the whole pipeline.

The pipeline can also download the real filings it was designed around, a 2021 loan agreement of Quantum Corporation and 18 later documents, from the SEC's public site. The automated tests never do that, and the repo has no recorded run on them.

## Try it locally

You need Docker with Compose v2, and uv 0.14.0 or newer. On Windows, run this in a WSL terminal, with the clone in your Linux home folder. It needs no API key.

```bash
git clone https://github.com/seanreed1111/idempotent-ingestion-pipeline
cd idempotent-ingestion-pipeline
cp .env.example .env          # fake development values only
docker compose up -d --wait api worker
curl -F file=@tests/fixtures/edgar/amendment-15-sample.htm http://127.0.0.1:8000/documents
curl -F file=@tests/fixtures/edgar/amendment-15-sample.htm http://127.0.0.1:8000/documents
```

Both uploads return the same fingerprint. The first says `"is_new_document":true`, and the second says `false`. `docker compose exec api ingest index stats` shows how many passages are live, and `docker compose down -v` stops everything and deletes the data.

## Read more

[Re-run it without fear](/blog/idempotent-ingestion-pipeline/) goes through the two promises, the code that keeps them and the tests that try to break them.
