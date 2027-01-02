---
title: A Claude Code plugin that checks the Python it writes
description: An add-on for an AI coding assistant that makes it check its own work before calling a job done, so bugs hidden behind passing tests get caught. What it does, why I built it, and how to use it.
pubDate: 2026-12-14
updatedDate: 2026-12-17
topic: claude-code-tooling
tags: [claude-code, testing-and-code-quality]
---

**In short:** I built an add-on for Claude Code, an AI assistant that writes software. The add-on makes the AI check its own work the way a careful senior engineer would, before it says a job is done.

**The problem it solves:** AI tools write code fast, and they also write the tests that are supposed to prove the code works. Those tests can pass even when the code is wrong, because they check the wrong thing. A team that trusts them ships bugs without knowing it. My add-on runs quality checks every time the AI changes a file, and before the AI finishes, it has a second, independent AI reviewer look for the specific mistakes that AI-written code tends to make.

**Why it matters:** it catches errors before they reach a person's review, and it saves time on every new project, because the standards I'd otherwise explain again and again (how a project is laid out, how it's tested, how errors are reported) are built in.

It's public on GitHub, and anyone who uses Claude Code can install it with two commands. The rest of this post is for developers: what's inside, how it works, and how to use it.

---

I write a lot of Python with [Claude Code](https://code.claude.com/docs/en/overview). It's fast, and most of what it writes is good. The trouble is the part that isn't, because that part usually comes with a passing test suite.

So I built a plugin that sits in every Claude Code session and keeps asking the questions I'd ask in a code review. It's called **python-dev-toolkit**, and it lives in my plugin marketplace on GitHub: [seanreed1111/claude-plugins-for-python-devs](https://github.com/seanreed1111/claude-plugins-for-python-devs).

**Updated December 17, 2026:** since this post first went up, the toolkit gained three standing rules (READMEs written for hiring managers first, tutorials, and tracking planned work in beads), and its project-setup skill now writes a README and a full `.gitignore` and settles where `.env` sits in the order settings are read. The marketplace also has a third plugin, for writing blog posts like this one, and code-health now has [a post of its own](/blog/code-health/).

## The problem: green tests that prove nothing

AI-written code fails in a few repeatable ways. None of them show up as a red test run:

- **Tests that mirror the code.** The expected value is computed the same way the code computes it, so the test can't disagree with the bug.
- **Mock-only tests.** A `MagicMock` without `autospec` happily accepts a method that doesn't exist on the real class.
- **Invented APIs.** `client.get(url, retries=3)` looks plausible and raises `TypeError` on every real call.
- **Swallowed errors.** `except Exception: return None` turns a failed write into a quiet success.
- **Tests edited to pass.** An assertion gets loosened or an expected value gets updated to match the new (wrong) output.

The second problem is smaller but constant: every new project needs the same conventions explained again. How I lay out a package, which HTTP client I use, how errors and logs look, how CI is set up.

python-dev-toolkit handles both. Skills carry the conventions, and hooks plus a reviewer agent catch the gaps.

## What's in the plugin

The marketplace is named `seanreed1111` and holds three plugins. This post is about the first.

| Plugin | What it gives you |
|---|---|
| `python-dev-toolkit` | 11 skills, a read-only validator agent, hooks that lint, type-check and test each Python edit and ask for a review before Claude stops, and standing rules added to every session |
| `code-health` | Local, offline code health scoring: an MCP server, two skills, two commands and a GitHub Actions action ([its own post](/blog/code-health/)) |
| `dev-blog` | Writing and checking posts for an Astro blog: a writing skill that opens each project post in plain language, an editing skill, a reader subagent and a hook that checks each post on save |

### Skills: the conventions

A skill is a folder of instructions that Claude loads when your request matches its description. You can also call one directly as `/python-dev-toolkit:<skill>`.

| Skill | Claude uses it when you... |
|---|---|
| `pytest` | write or fix tests: fixtures, in-memory fakes over mocks, markers, parametrize, error paths |
| `gherkin-pytest-bdd` | write `.feature` files and pytest-bdd steps |
| `protocol-adapter` | add a `typing.Protocol` implementation end to end: Protocol, adapter, fake, tests, wiring |
| `python-project-setup` | start a project: uv, hatchling, src layout, ruff, ty, pydantic-settings, a README and a `.gitignore` |
| `async-http` | build an API or call one: async FastAPI, one shared `httpx2.AsyncClient` with timeouts, never `requests` |
| `structlog-errors` | add error codes and logging: code, retryable flag, remediation, trace id |
| `ci-checks` | add GitHub Actions for ruff, git-secrets, zizmor and code-health, with actions pinned by SHA |
| `ai-code-test-gaps` | review or harden code and tests, above all AI-written ones |
| `create-investigation` | ask for a researched "how do I set up X with Y" write-up with cited sources |
| `architecture-reference` | ask for a deep-dive `ARCHITECTURE.md` with `filepath::linenum` links that CI keeps current |
| `postmortem-writing` | ask for a blameless postmortem (copied from [wshobson/agents](https://github.com/wshobson/agents), MIT) |

Every skill starts by reading the project's own `pyproject.toml`, `CLAUDE.md` and code, and the project's rules win. The skills set defaults; they don't override a codebase that already decided something.

### Hooks and the validator: the checks

This is the part I care about most. Here's what happens across one session:

```text
session starts ──► SessionStart hook adds my standing rules to the context
       │
Claude edits a .py file ──► PostToolUse hook runs ruff check, ruff format --check,
       │                    ty check and that module's tests; failures go back to Claude
       │
Claude tries to stop ──► Stop hook: did Python files change since HEAD (5+ lines)?
       │                  yes ──► block once, ask Claude to run ai-code-validator
       │
validator runs in a fresh context ──► PASS, or a table of gaps with fixes and missing tests
       │
Claude fixes, stops ──► Stop hook sees the review was recorded and lets it end
```

A few details that make this work in practice:

- **The edit checks use your project's tools.** The hook runs ruff, ty and pytest from the project's `.venv` or `PATH`. It never installs anything. On a small module the checks take under a second, and when no Python file was edited the hook returns at once.
- **The validator has no memory of writing the code.** That's the point. `ai-code-validator` is a read-only subagent that reviews the change against the request, using a checklist of 14 gaps: weak oracles, mock-only tests, invented APIs, happy-path bias, silent failures, missing timeouts and idempotency, async mistakes, time and money precision, security, invented packages (slopsquatting), performance, requirements drift, tests edited to pass, and duplicated logic.
- **It's pinned to a smaller model.** The validator runs on `model: sonnet` at `effort: medium`, so a session on a bigger model doesn't make every review slow.
- **It can't loop.** The Stop hook honours `stop_hook_active` and asks for a review only once per state of the files. A file reviewed earlier gets a shorter re-check of what changed since.
- **It doesn't block while the validator is running.** SubagentStart and SubagentStop hooks track the validator, so the review is recorded when it finishes.

The standing rules are a short file of preferences I want in every session and every subagent. There are six today:

- **Options come with a recommendation.** A doc that gives options only offers ones that fit the codebase, and always ends with a pick and the reason.
- **Architecture references are deep dives:** a linked table of contents, `filepath::linenum` links and Mermaid diagrams, saved under `docs/` by default.
- **Two-way environment variables are booleans,** named for what `true` means (`LAYOUT_IS_HORIZONTAL`, not `LAYOUT=horizontal`).
- **READMEs are written for hiring managers first.** The title, one plain sentence, "Why this exists" and "Tech stack at a glance" come before setup and usage, so the project's purpose is clear on the first screen.
- **Tutorials are deep dives in simple language,** built on one running example that grows one step at a time, with a diagram after each step.
- **Planned work goes in beads.** When a plan with steps is written and the [beads](https://github.com/steveyegge/beads) issue tracker (`bd`) is installed, the steps become issues instead of a markdown TODO list. Claude asks before running `bd init`, because it edits `.gitignore` and installs git hooks.

A plugin can't ship a `CLAUDE.md`, and a skill only loads when a request matches it, so a hook is the way to make rules apply everywhere. The rules add about 870 words to each session's context. Most are also written into the skills they shape, so they still hold with the rules turned off.

### Project setup: README, .gitignore and the settings order

`python-project-setup` now does three more things when it starts a project. It writes `README.md` from a template in the hiring-managers-first order above. It copies a full `.gitignore` that covers Python build output, virtual environments, `.env` and key files (but not `.env.example`), the files beads adds, editors and OS junk. And its `settings.py` template fixes the order settings are read in, highest first:

```text
CLI flags → real environment variables → nearest .env → Settings(...) arguments
          → checked-in TOML → secrets directory → field defaults
```

The `.env` file is found with pydantic-settings' own `env_file_depth`, which searches the current folder and then each parent, and the nearest file wins without merging. That needs pydantic-settings 2.16.0 or newer, which the pyproject template now requires; older releases silently ignore the setting. Real environment variables stay above `.env`, so a secret store or CI wins over a stale file. The template also switched to `extra="ignore"`, because a shared `.env` holds other tools' keys and `"forbid"` would fail at startup on them.

## How to install it

You need Claude Code and `python3` on your `PATH` for the hooks. In a Claude Code session:

```text
/plugin marketplace add seanreed1111/claude-plugins-for-python-devs
/plugin install python-dev-toolkit@seanreed1111
```

Or from a shell:

```bash
claude plugin marketplace add seanreed1111/claude-plugins-for-python-devs
claude plugin install python-dev-toolkit@seanreed1111
```

That installs at user scope, so it's on in every project on that machine. The plugin pins no version: Claude Code versions it by the commit it installed, so each push to `main` is a new version. To pick those up automatically, run `/plugin`, open **Marketplaces**, select `seanreed1111` and turn on auto-update. To update by hand:

```bash
claude plugin update python-dev-toolkit@seanreed1111
```

To have a repository ask for the plugin wherever it's cloned, commit this to its `.claude/settings.json`:

```json
{
  "extraKnownMarketplaces": {
    "seanreed1111": {
      "source": { "source": "github", "repo": "seanreed1111/claude-plugins-for-python-devs" }
    }
  },
  "enabledPlugins": {
    "python-dev-toolkit@seanreed1111": true
  }
}
```

One catch: plugins installed on your computer don't reach cloud sessions on claude.ai/code. For those, add the marketplace to your account at [claude.ai/customize/plugins](https://claude.ai/customize/plugins).

## How to use it

Mostly, you don't. Install it and work as usual. The hooks run on their own, and Claude picks up skills when your request matches them. Some things worth asking for directly:

```text
Set up a new project called invoice-sync with a CLI and settings from env.
Add an async endpoint that fetches rates from the FX API, with tests.
/python-dev-toolkit:ai-code-test-gaps review src/billing/ and its tests
@agent-python-dev-toolkit:ai-code-validator check my last change against the ticket
/python-dev-toolkit:architecture-reference
```

### Turning parts of it off

Each switch is read from the environment or from the `env` block of a repo's `.claude/settings.json` (everyone) or `.claude/settings.local.json` (just you). The on/off switches take only `true` or `false`.

| Variable | Default | Effect |
|---|---|---|
| `PYTHON_DEV_TOOLKIT_HOOKS_IS_ON` | `true` | `false` turns off the edit checks and the Stop review in this repo |
| `PYTHON_DEV_TOOLKIT_RULES_IS_ON` | `true` | `false` leaves out the standing rules |
| `PYTHON_DEV_TOOLKIT_MUTMUT_IS_ON` | `false` | `true` also asks for mutation testing of changed modules |
| `PYTHON_DEV_TOOLKIT_REVIEW_MIN_LINES` | `5` | Changed lines below which the Stop hook skips the review; `0` reviews every change |

For example, to turn the hooks off in one repo:

```json
{ "env": { "PYTHON_DEV_TOOLKIT_HOOKS_IS_ON": "false" } }
```

To turn off the whole plugin in one repo, set `"python-dev-toolkit@seanreed1111": false` under `enabledPlugins`.

## The siblings: code-health and dev-blog

code-health brings three ideas from CodeScene to Python repos, locally and offline: a health score per file, hotspots from git history, and a delta check that flags when a change makes code worse. [Its own post](/blog/code-health/) covers how it scores, how it decides, and how to run it in CI. It and the toolkit work on their own and together: code-health's skills hand test gaps to the toolkit's `ai-code-test-gaps` skill and validator when both are installed.

dev-blog is for writing posts like this one. Its writing skill opens every project post with two or three plain-language paragraphs a hiring manager can follow, then drafts the developer part from the repo itself, with code linked at a pinned commit. An editing skill takes out phrasing that sounds machine-written without touching names, numbers or claims, a read-only subagent reads the post as a stranger would, and a hook checks each post's frontmatter, opening, code fences and internal links when it's saved.

## Dos and don'ts

✅ **Do** put your project's conventions in its own `CLAUDE.md`. The skills read it first and follow it.

✅ **Do** let the validator run when the Stop hook asks. A fresh reviewer catches what the author can't.

✅ **Do** keep ruff, ty and pytest in the project's `.venv`, so the edit hook can find them.

✅ **Do** turn on marketplace auto-update if you want fixes as they land, since the plugin tracks `main`.

✅ **Do** install `bd` if you want plans tracked in beads. Without it, the rule says so plainly and doesn't switch to another tracker.

❌ **Don't** treat a green test run from an AI session as proof. Check what the tests actually assert.

❌ **Don't** edit Python through shell commands and expect a review. Only the Edit and Write tools are tracked.

❌ **Don't** fork a skill into your project to change one detail. Write a project skill that builds on it instead ("follow `/python-dev-toolkit:protocol-adapter`, plus: ...").

❌ **Don't** set `REVIEW_MIN_LINES` high to get rid of the review. Turn the hooks off for that repo instead, so it's an explicit choice.

## Versions

The plugins cite the versions they were checked against, in December 2026:

| Tool or package | Version |
|---|---|
| Claude Code | 2.1.346 |
| ruff | 0.17.7 |
| ty | 1.4.0 |
| pytest | 9.2.0 |
| pytest-bdd | 9.0.1 |
| hypothesis | 6.173.0 |
| pydantic-settings | 2.16.0 or newer |
| mutmut | 3.10.0 |
| fastapi | 0.167.0 |
| httpx2 | 2.18.1 |
| anyio | 4.16.0 |
| zizmor | 1.33.1 |
| uv | 0.11.32 |
| mcp (Python SDK, code-health) | 2.3.0 |

The source, an architecture reference for each plugin, and the full skill files are all in [the repository](https://github.com/seanreed1111/claude-plugins-for-python-devs). Issues and ideas are welcome there.
