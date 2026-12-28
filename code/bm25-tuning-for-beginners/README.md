# BM25 tuning for beginners: the code

Six short scripts that tune a keyword search on questions with known answers, for developers who have never tuned one.

## Why this exists

The order of search results decides whether people find what they need. BM25, a standard formula for keyword search, has two settings that change that order, and it is tempting to try values until a score goes up.

These scripts show how to do that fairly, and how a better score can still mislead. On 1,000 medical case reports, tuning raised the share of questions with a right report in first place from 35% to 43%. Nearly all of that came from one meaningless word in the questions. Ignoring the word gave 48% without any tuning.

The full explanation, step by step, is in [the blog post](https://seanreed1111.github.io/blog/bm25-tuning-for-beginners/).

## Tech stack at a glance

| Tool | Version | Why |
|---|---|---|
| Python | 3.13 | What the scripts were run on |
| bm25s | 0.3.17 | A small BM25 library that needs no server |
| numpy | 2.5.5 | Scores 761 questions at 60 settings in seconds |
| pydantic | 2.14.4 | Checked data models for the questions |
| openpyxl | 3.1.5 | Reads the example workbook |
| uv | any recent version | Installs the exact versions in `uv.lock` |

There is no AI model, API key or configuration.

## How it works

| File | What it does |
|---|---|
| `spreadsheet_settings.py` | Steps 1 to 5: BM25 written out by hand, next to the library, then 12 questions at 60 settings |
| `clinical_search.py` | Shared code: loads the reports, builds the 761 questions, searches and scores |
| `step_7_tune.py` | Picks the settings on one half of the questions and checks them on the other |
| `step_8_read_failures.py` | Shows which report wrongly comes first, and which word put it there |
| `step_9_fix_the_words.py` | Ignores that word and scores again. With `--tune` it also tunes again |
| `side_checks.py` | The smaller figures in the post, and the checks on whether the result can be trusted |

`SearchEngine` in `clinical_search.py` is a `typing.Protocol`, so you can score another search the same way.

## Set up and run

You need [uv](https://docs.astral.sh/uv/) and Git. On Windows, use WSL. From this folder:

```bash
git clone https://github.com/seanreed1111/rag-over-sales-spreadsheets
git -C rag-over-sales-spreadsheets checkout -q 4d2f2807613fb5cc182d8569a11376521c09e5b6
git clone https://github.com/seanreed1111/rag-source-datasets
git -C rag-source-datasets checkout -q c18fbc5f8aae25927d7c872d6eba68f460c5503c
uv sync

PYTHONPATH=rag-over-sales-spreadsheets uv run spreadsheet_settings.py
uv run step_7_tune.py
uv run step_8_read_failures.py
uv run step_9_fix_the_words.py
uv run step_9_fix_the_words.py --tune
PYTHONPATH=rag-over-sales-spreadsheets uv run side_checks.py
```

Each takes up to about a minute.

## Checking the output

There are no automated tests. The scripts use fixed random seeds, so their output should match [`sample-output.txt`](sample-output.txt). The site's build doesn't run them.

## License

The code is [MIT](LICENSE). The data isn't stored here and keeps its own terms: see `SOURCE.md` in each [dataset folder](https://github.com/seanreed1111/rag-source-datasets/tree/c18fbc5f8aae25927d7c872d6eba68f460c5503c/datasets). The clinical cases are CC BY 4.0 and need their authors' credit.
