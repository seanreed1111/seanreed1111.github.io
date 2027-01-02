---
title: Document Ingestion Pipeline
summary: Gets a pile of loan documents ready to search, and is safe to run again. The same file is stored once however often it arrives, and a crash never leaves half a document in search.
stack: [Python, PostgreSQL, pgvector, FastAPI, Docker Compose, SeaweedFS]
repo: https://github.com/seanreed1111/idempotent-ingestion-pipeline
featured: true
order: 3
---

**In short:** this project takes in documents, splits them into passages and gets them ready to search, including by an AI assistant. It's built so that running it again is always safe. The same file sent three times is stored once, and a crash in the middle never leaves a half-finished document where people can find it.

**The problem it solves:** many companies have a job that loads documents into a search system every night. When something goes wrong, the same questions come up. Did last night's load run twice? Did the crash leave half a contract behind? If we run it again, will we get duplicates? Often the honest answer is "probably not", and nobody knows for sure until a search returns half a contract. This project is designed so that running twice, crashing and starting again are all harmless, and its tests crash it on purpose to check.

**Where it stands:** the pipeline, its crash tests and a demo are built. An optional version on a workflow engine called Temporal isn't. There's no search page either: this is the part that gets documents ready, and another program would do the searching.

The rest of this page is the technical detail.

## The problem

Jobs in a pipeline like this do run more than once. A killed worker's job is delivered again, people upload the same file under two names, and a new version of the code means processing everything again. Making sure that each step runs exactly once is hard. Making sure that a repeat changes nothing is easier, so that's what this pipeline does.

It keeps two promises:

1. **The same bytes are the same document,** whatever the file is called and however often it arrives.
2. **Search never shows part of a document.** It shows the last complete version until the new one is complete.

## How it works

```mermaid
flowchart TB
  accTitle: How a document becomes searchable
  accDescr: An uploaded file is identified by a hash of its bytes. A known file only gets its arrival recorded. A new file goes through parse, chunk, metadata and embed into a staging table that search can't see. If everything is complete, one update makes it live. If not, search keeps the previous version.
  U(["A file arrives"]) --> H{"Seen these<br/>bytes before?"}
  H -- "yes" --> R["Record the arrival,<br/>store nothing new"]
  H -- "no" --> S["Parse, chunk, metadata, embed:<br/>each step is safe to repeat"]
  S --> T[("Staging table,<br/>hidden from search")]
  T --> C{"Is every<br/>passage there?"}
  C -- "yes" --> L[("Live: one pointer<br/>moves")]
  C -- "no" --> K["Search keeps the<br/>previous version"]
```

- **A fingerprint is the identity.** A document is known by the SHA-256 hash of its bytes. The ids of its passages are [worked out from that hash](https://github.com/seanreed1111/idempotent-ingestion-pipeline/blob/69ec9a11e498be956173ec09cabaff0d572ff758/src/ingest/hashing.py#L46-L52), so a repeated step writes the same rows again instead of new ones.
- **Going live is one update.** New passages are written where search can't see them. The last step checks that all of them are there, and then [moves one pointer in one transaction](https://github.com/seanreed1111/idempotent-ingestion-pipeline/blob/69ec9a11e498be956173ec09cabaff0d572ff758/src/ingest/stages/publish.py).
- **Lost work is found again.** Every minute, a cleanup task looks for jobs that were lost or whose worker went silent, and puts them back in the queue. An interrupted embedding step picks up at the first passage that's missing.
- **The queue lives in the same database.** Postgres holds the documents, the progress of each step, the job queue (procrastinate 3.12.0) and the vectors, so there's one place to look when something is wrong.

It runs on Python 3.15.3 with FastAPI 0.168.3, PostgreSQL 18 with pgvector (image `pgvector/pgvector:1.0.0-pg18-trixie`) and SeaweedFS 4.58 for the files.

## What's tested, and what isn't

- **Killing workers.** One test kills the worker that's in the middle of embedding a document. It checks that search never sees part of that document, and that it goes live by itself with every passage and no duplicates.
- **Watching search during a rebuild.** Another test reads the search index every 50 milliseconds while a document is processed again, and only ever sees a complete version. [A second test breaks the rule on purpose](https://github.com/seanreed1111/idempotent-ingestion-pipeline/blob/69ec9a11e498be956173ec09cabaff0d572ff758/tests/integration/test_reader_never_sees_half.py), and the same reader has to catch it. That shows that the first test is able to fail.

Both run on every change. They use short filings written for this project and a stand-in for the embedding model, which makes repeatable numbers and not meaningful ones. Real embeddings, from a model that runs locally in Ollama, are a setting. The pipeline can also download the real filings it was designed around, a 2021 loan agreement of Quantum Corporation and 18 later documents, from the SEC's public site. The automated tests never do that.

## Try it locally

You need Docker with Compose v2, and uv 0.14.0 or newer. On Windows, run this in a WSL terminal, with the clone in your Linux home folder. It needs no API key.

```bash
git clone https://github.com/seanreed1111/idempotent-ingestion-pipeline
cd idempotent-ingestion-pipeline
cp .env.example .env    # fake development values only
make demo               # re-index everything, kill all three workers halfway, and watch it recover
```

`make down` stops everything and deletes the demo's data.

## Read more

[Re-run it without fear](/blog/idempotent-ingestion-pipeline/) goes through the two promises, the code that keeps them and the tests that try to break them.
