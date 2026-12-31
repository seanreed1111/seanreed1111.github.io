# Mutation testing for beginners: the code

A small refund desk whose tests all pass, and the tools that show Python developers what those tests miss.

## Why this exists

A passing test suite tells you that the tests are happy. It doesn't tell you whether they would notice a mistake. That matters more when an AI agent writes both the code and its tests, because a person may only look at the green check mark.

This example makes small mistakes on purpose, one at a time, and counts how many the tests notice. It then hands the ones that slipped through to an agent, and checks that the agent improved the tests instead of hiding the problem.

The full explanation, step by step, is in [the blog post](https://seanreed1111.github.io/blog/mutmut-mutation-testing-for-beginners/).

## Tech stack at a glance

| Tool | Version | Why |
|---|---|---|
| Python | 3.13 | What everything was run on |
| mutmut | 3.10.0 | Makes the small mistakes and runs the tests against each one |
| pytest, pytest-cov | 9.2.0, 7.1.0 | Runs the tests, and measures which lines they reach |
| pydantic | 2.14.4 | Checked data models for orders and results |
| pydantic-settings | 2.16.4 | The two settings of the gate |
| Ruff, ty | 0.17.8, 1.5.0 | Lint, format and type checks |
| uv | 0.11.32 | Installs the exact versions in `uv.lock` |

No AI model runs, and you need no API key. The agents are scripts.

## How it works

| Path | What it is |
|---|---|
| `refund-rules.md` | The rules that the code and the tests have to follow |
| `src/refund_desk/`, `tests/refund_desk/` | The code and its tests, as they are at the start of step 1 |
| `steps/` | The finished files of steps 3, 4 and 5, to copy into place |
| `src/mutation_loop/` | The loop that hands survivors to an agent, the gate that checks its work, and eight scripted agents |
| `cost-cap-run/` | Step 6: the settings, the extra tests and the results of a run on [another project](https://github.com/seanreed1111/agentic-rag-step-by-step) |
| `ci/mutation-testing.yml` | Step 7: a GitHub Actions workflow to copy. Its commands were run by hand, not on GitHub |

`Writer` in `loop.py` is a `typing.Protocol`, so a real coding agent can take the place of a script.

## Set up and run

You need [uv](https://docs.astral.sh/uv/). On Windows, use WSL. From this folder:

```bash
uv sync
uv run pytest -q tests/refund_desk
uv run mutmut run
uv run mutmut results
uv run trick-the-gate
```

`trick-the-gate` takes under a minute. `uv run mutation-gate` reads the counts that `uv run mutmut export-cicd-stats` writes, and exits with 1 when too many changes went unnoticed.

| Setting | Default | What it does |
|---|---|---|
| `MUTATION_ALLOWED_UNNOTICED` | 0 | How many changes may go unnoticed |
| `MUTATION_MAX_ROUNDS` | 3 | How often the loop asks the agent again |

## Testing

`uv run pytest` runs 27 tests in about a minute and a half. Most of them run mutmut for real on a temporary copy of the project. The site's build doesn't run them.

## License

[MIT](LICENSE)
