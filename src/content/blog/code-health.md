---
title: A code health checker for Python that runs on your own machine
description: An add-on for an AI coding assistant that grades each Python file, warns when a change makes code harder to maintain, and points to the messy files that get changed most. What it measures, how it works, and how to use it.
pubDate: 2026-12-17
topic: claude-code-tooling
tags: [claude-code, mcp, testing-and-code-quality]
---

**In short:** I built code-health, an add-on for Claude Code (an AI assistant that writes software). It grades every Python file in a project from 1 to 10, and before a change is saved for good, it says whether that change made the code harder to work with.

**The problem it solves:** code that's hard to read and change slows a team down, but the cost stays hidden until a simple fix takes a week. It builds up faster when an AI writes much of the code, because each change looks fine on its own. Commercial tools such as CodeScene measure this well, but they're hosted services built for whole organisations, and they were heavier than I needed for my own projects.

**What I built:** a small program that runs entirely on the developer's computer. It reads a project and its history and answers four questions: how healthy is each file, did this change make anything worse, which messy files get changed most often (where a cleanup pays back fastest), and which files always change together. The same check can run automatically on every proposed change on GitHub, the site where the code is stored and reviewed. There's no account and no hosted service, and no code leaves the machine.

**Where it stands:** a working first version, public on GitHub in [my collection of Claude Code add-ons](https://github.com/seanreed1111/claude-plugins-for-python-devs/tree/3f53d4f4399eb7c97a0bf7a19d6d4b38a355c77b/plugins/code-health), with its own automated tests that run every time new code is uploaded. It covers Python only, and a few planned features, listed near the end, aren't built yet.

The rest of this post is for developers: what it measures, how it decides, and how it's put together.

---

It's a sibling of [python-dev-toolkit](/blog/python-dev-toolkit/), my other Claude Code plugin. The toolkit asks whether the tests prove anything. code-health asks a different question: is the structure of the code getting worse? Both live in the same plugin marketplace (a GitHub repository that Claude Code can install plugins from), and they hand work to each other when both are installed.

## Three ideas, kept local

The ideas come from CodeScene: a health score per file, hotspots from git history, and a delta check that compares a change with its base. I added change coupling, because it's cheap once you're reading the history anyway. code-health doesn't copy CodeScene's thresholds or formulas. Its thresholds are my own defaults, set in [`config.py`](https://github.com/seanreed1111/claude-plugins-for-python-devs/blob/3f53d4f4399eb7c97a0bf7a19d6d4b38a355c77b/plugins/code-health/server/src/codehealth/config.py#L35-L47) and changeable per repo, and the scores make no claim to match CodeScene's.

A *smell* here means a pattern that makes code harder to change, such as a function with too many branches. *Churn* is the number of lines added and deleted in a file over time.

Everything is exposed four ways:

| Part | Name | What it does |
|---|---|---|
| MCP tool | `code_health_review` | Score (1 to 10, green, yellow or red) and smells per file: function, line, metric, value, threshold |
| MCP tool | `delta_review` | Changed files scored before and after; smells added, made worse and fixed; copied blocks; verdict `pass`, `warn` or `fail` |
| MCP tool | `list_hotspots` | Files ranked by how often they change and how unhealthy they are, with commits, churn and trend |
| MCP tool | `change_coupling` | File pairs that change together, and source files that changed without their tests |
| Skill | `/code-health:code-health-review` | Runs the delta and explains each decline with a concrete fix |
| Skill | `/code-health:hotspot-triage` | Top three refactoring targets, each with the reason and the payoff |
| Command | `/code-health:health`, `/code-health:hotspots` | Shortcuts for the two skills |
| CI action | `plugins/code-health/action` | The delta check on every pull request and push |

MCP is the Model Context Protocol, the standard way Claude Code talks to a tool server. The server here is a local program that Claude Code starts and talks to over standard input and output. All four tools only read: each one is marked read-only, non-destructive and idempotent.

## How a file gets its score

Here is the whole scoring model, from [`analyzer.py`](https://github.com/seanreed1111/claude-plugins-for-python-devs/blob/3f53d4f4399eb7c97a0bf7a19d6d4b38a355c77b/plugins/code-health/server/src/codehealth/analyzer.py#L22-L33):

```python
WEIGHTS: dict[SmellKind, float] = {
    SmellKind.COMPLEX_METHOD: 1.0,
    SmellKind.DEEP_NESTING: 1.0,
    SmellKind.BUMPY_ROAD: 0.75,
    SmellKind.COMPLEX_CONDITIONAL: 0.5,
    SmellKind.LARGE_METHOD: 0.75,
    SmellKind.MANY_ARGUMENTS: 0.5,
    SmellKind.BRAIN_METHOD: 2.0,
    SmellKind.LARGE_MODULE: 1.0,
    SmellKind.LARGE_ASSERTION_BLOCK: 0.5,
}
RED_FACTOR = 1.5
```

Each function is parsed with Python's standard `ast` module. A file starts at 10 and loses a fixed penalty for each smell it has. When a value reaches 1.5 times its threshold, the smell is red and its penalty is multiplied by 1.5. A brain method is always red, so it costs 3.0. The score never drops below 1. Green is 9 to 10, yellow 4 to 8.9, and red below 4.

| Smell | Measured as | Default threshold |
|---|---|---|
| Complex method | Cyclomatic complexity | over 9 |
| Deep nesting | Deepest `if`/`for`/`while`/`with`/`try`/`match` (an `elif` doesn't nest) | 4 or more |
| Bumpy road | Separate top-level blocks in one function that reach depth 2 | 2 or more |
| Complex conditional | `and`/`or` operators in one condition | 3 or more |
| Large method | Lines in one function | over 70 |
| Many arguments | Parameters, not counting `self` or `cls` | over 5 |
| Brain method | Complex, deeply nested and large at once; replaces those three | all three |
| Large module | Lines in the file | over 600 |
| Large assertion block | Consecutive asserts in one test function | over 8 |

The penalties are steps, not a slope, on purpose. A smell that gets a little worse doesn't move the score, so it can warn without failing. Crossing a threshold does move the score, and that fails. Every threshold can be changed per repo.

## Did this change make it worse?

The delta check is the part I use most. It scores each changed file at the base and at the target, then compares the smells. This is the decision, from [`compare_file`](https://github.com/seanreed1111/claude-plugins-for-python-devs/blob/3f53d4f4399eb7c97a0bf7a19d6d4b38a355c77b/plugins/code-health/server/src/codehealth/analysis.py#L497-L550):

```python
if status != "deleted":
    dropped = score_before is not None and score_after is not None and score_after < score_before
    if (
        dropped
        or new_red
        or (after is not None and after.error is not None and (before is None or before.error is None))
    ):
        verdict = "fail"
    elif worse or added or duplicates:
        verdict = "warn"
```

So a file **fails** when its score drops, a smell appears red or turns red, or the file stops parsing. It **warns** when a smell gets worse without moving the score, a new smell appears without the score dropping (a new file, or a fix elsewhere in the same file that kept the score up), or the change copies code that already exists. Anything else passes, and smells the change fixed are listed too. The overall verdict is the worst of the files.

By default the base is the merge-base of the current branch with `main`, and the target is the working tree, so uncommitted edits count. Before a commit you can point it at the staged changes instead.

The copy check looks for 6 or more statements in a row that match code elsewhere in the repo after variables are renamed, and it names the other copy so you can call it instead. Imports, docstrings, runs of plain constants and test files don't count, and moving code isn't reported. It only ever warns; it never changes a score.

## Hotspots and change coupling

A red file nobody touches costs little. A yellow file edited every week costs a lot. Hotspots rank files by both:

```text
rank = commits / max commits × (10 − health)
```

The history comes from one `git log --numstat -M` pass over the window (12 months by default). Renames are followed, and commits that touch more than 30 analysed Python files are skipped as bulk changes, so a mass reformat doesn't make every file look hot. Each hotspot also gets a trend: today's health compared with the last commit before the window.

Change coupling counts how often two files land in the same commit, divided by the average commit count of the two. Pairs show up at 5 or more shared commits and 30 percent. The same pass also lists source files that usually change without their tests, matching `x.py` to `test_x.py` or `x_test.py`. The triage skill uses that list to say when a file needs tests before anyone refactors it.

## How it's built

The core reaches the outside world through three `typing.Protocol` seams, defined in [`protocols.py`](https://github.com/seanreed1111/claude-plugins-for-python-devs/blob/3f53d4f4399eb7c97a0bf7a19d6d4b38a355c77b/plugins/code-health/server/src/codehealth/protocols.py#L34-L79): a `LanguageAnalyzer` that turns source into a score, a `HistorySource` for files, diffs and the log, and a `Cache`. One composition root, [`app.py`](https://github.com/seanreed1111/claude-plugins-for-python-devs/blob/3f53d4f4399eb7c97a0bf7a19d6d4b38a355c77b/plugins/code-health/server/src/codehealth/app.py), picks the real adapters: the `ast` analyzer, git called as a subprocess, and SQLite. The tests swap in in-memory fakes for all three. A second language would be one more analyzer behind the same seam, though only Python exists today.

A few choices that matter in practice:

- **The cache is keyed by git blob id**, plus the analyzer version and a fingerprint of the thresholds. The same content is never analysed twice, across branches, history and uncommitted files. It lives in one SQLite file per repo under `~/.cache/codehealth/`, and nothing is written into the repo.
- **The server runs with `uv run --frozen --project`** from the plugin's own folder, built from a committed `uv.lock`. `--project` rather than `--directory` leaves the working directory alone, so the server sees the repo Claude Code opened. The first start needs the network once to build the environment; after that it starts offline.
- **Configuration is pydantic-settings**: a `[tool.codehealth]` table in the analysed repo's `pyproject.toml`, overridden by `CODEHEALTH_*` environment variables. An unknown key fails with error `CH003`, so a typo doesn't pass silently.
- **The same core has a CLI**, so every analysis runs in a terminal with no Claude involved.

The plugin also has its own [architecture reference](https://github.com/seanreed1111/claude-plugins-for-python-devs/blob/3f53d4f4399eb7c97a0bf7a19d6d4b38a355c77b/plugins/code-health/docs/ARCHITECTURE.md), generated from a source file so its `path::line` links stay correct, with CI failing when it falls behind the code.

## Run it in CI

The delta check also ships as a GitHub Actions composite action, for repos and sessions where the plugin isn't installed. It writes a table to the job summary and puts each new or worse smell, and each copied block, on the changed line as an annotation. From the plugin's README:

```yaml
  code-health:
    runs-on: ubuntu-latest
    env:
      CODEHEALTH_GATE_IS_FAIL: "false" # "true": fail the job when a file's health drops
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          fetch-depth: 0 # the delta compares with an earlier commit
          persist-credentials: false
      - name: code-health delta
        uses: seanreed1111/claude-plugins-for-python-devs/plugins/code-health/action@5ea14b244230a7e666479d549eaa1e4d76030d7d
```

A pull request is compared with its base branch as merged, and a push with the commit it replaced. Warn mode never fails the job; fail mode fails it on a `fail` verdict. The action runs the server from its own commit, so one SHA pins both, and a later push to the plugin can't change another repo's CI. The SHA above is the one the plugin's README gives; pin whichever commit you've checked. python-dev-toolkit's `ci-checks` skill adds this job, in warn mode, to every repo it sets up.

## Install and use it

You need [uv](https://docs.astral.sh/uv/) and Python 3.12 or newer. In a Claude Code session:

```text
/plugin marketplace add seanreed1111/claude-plugins-for-python-devs
/plugin install code-health@seanreed1111
```

Run `/mcp` to check that `plugin:code-health:codehealth` is connected. Then ask in plain words, or use the commands:

```text
/code-health:hotspots     # where is my debt?
/code-health:health       # did this change make things worse?
Which files usually change with this one?
```

Or run it in a terminal without Claude:

```bash
CH="git+https://github.com/seanreed1111/claude-plugins-for-python-devs#subdirectory=plugins/code-health/server"
uvx --from "$CH" codehealth --help
uvx --from "$CH" codehealth delta --staged --gate-is-fail true   # exits 1 on a failed file
uvx --from "$CH" codehealth hotspots --since "6 months ago"
```

That runs the latest commit on `main`, like the plugin itself. Add `@<commit>` after the repository address to pin one.

On Windows with Smart App Control, the server can fail to start because uv's own downloaded Pythons are unsigned. The [README's troubleshooting section](https://github.com/seanreed1111/claude-plugins-for-python-devs/blob/3f53d4f4399eb7c97a0bf7a19d6d4b38a355c77b/plugins/code-health/README.md#troubleshooting) has the fix.

## What isn't built yet

This is v0. Still planned: a pre-commit hook, function-level and trend tools, the refactoring and gate-setup skills, an opt-in hook that checks each edit, a cache for git history, cohesion smells, duplication as a scored smell (copies only warn today) and languages other than Python.

## Dos and don'ts

✅ **Do** run the delta before every commit or pull request. Asking "did this get worse?" is easier than grading a whole file.

✅ **Do** set `fetch-depth: 0` on checkout in CI. The action stops with an error on a shallow clone.

✅ **Do** start CI in warn mode, and switch `CODEHEALTH_GATE_IS_FAIL` to `true` once the team trusts the numbers.

✅ **Do** pin the CI action by commit SHA, and update the pin on purpose.

❌ **Don't** chase a perfect 10 on a file nobody changes. Spend the effort on the top hotspots.

❌ **Don't** compare these scores with CodeScene's. The thresholds and penalties are different.

❌ **Don't** silence a duplicate warning without reading both copies. Sometimes they only look alike and will change for different reasons, and the review skill says so.

## Versions

From the plugin's README and the server's `uv.lock`, checked in December 2026:

| Tool or package | Version |
|---|---|
| Python | 3.12 or newer |
| uv | 0.11.32 (the CI action installs 0.13.15) |
| git | 2.43.0 (any recent git) |
| mcp (Python SDK) | 2.3.0 |
| pydantic | 2.14.4 |
| pydantic-settings | 2.16.4 |
| structlog | 26.1.0 |
| anyio | 4.16.0 |
| pytest | 9.2.0 |
| pytest-bdd | 9.0.1 |
| ruff | 0.17.7 |
| ty | 1.4.0 |
| Claude Code | 2.1.346 |

The code, the README and the architecture reference are all in [the repository](https://github.com/seanreed1111/claude-plugins-for-python-devs).
