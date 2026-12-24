---
title: "Build a Claude Code plugin with an MCP server, publish it, install it"
description: A step-by-step guide to packaging your own tools for Claude Code as a plugin, giving it real tools through a small local server, publishing it from GitHub and installing it, built on my python-dev-toolkit and code-health plugins.
pubDate: 2026-12-21
isDateHidden: true
topic: claude-code-tooling
tags: [claude-code, mcp, tutorial]
---

**In short:** this is a hands-on guide to building a plugin for Claude Code, Anthropic's AI coding assistant, publishing it from GitHub and installing it. A plugin is an add-on that bundles instructions, checks and tools into one package that anyone can install with two commands. The worked example is my own pair of plugins: python-dev-toolkit, which holds Claude's Python work to one consistent set of standards, and code-health, which grades code and warns when a change makes it harder to maintain.

**The problem it solves:** teams that use an AI assistant soon collect useful instructions, scripts and helper tools, but they live on one person's laptop or in old chats. Each developer rebuilds them, the copies drift apart, and a fix reaches nobody. A plugin turns that setup into one shared package with a single source of truth, so everyone installs the same thing and gets each improvement.

**What this post walks through:** building a plugin from the smallest version that works, then adding a small program, called an MCP server, that gives Claude real tools to call instead of guesses. Then publishing it in a catalog on GitHub and installing it as a user would.

**Where it stands:** both plugins are public on [GitHub](https://github.com/seanreed1111/claude-plugins-for-python-devs) under the MIT license, which lets anyone reuse the code, with automated checks on every change. For this post I re-ran the checking and install steps and started code-health's tool program by hand; what I did and didn't run is listed below.

The rest of this post is for developers.

---

I've already written about what each plugin does: [python-dev-toolkit](/blog/python-dev-toolkit/) (skills, hooks and a review agent for Python work) and [code-health](/blog/code-health/) (an offline, CodeScene-style health checker). This post is the how: the files that make them plugins, and the steps that get them onto someone else's machine. One plugin, code-health, is the running example. It starts as a manifest and one skill, then grows an MCP server, tests, the other component types and a marketplace entry, until a user installs it.

All code links point at commit [`7415044`](https://github.com/seanreed1111/claude-plugins-for-python-devs/tree/74150449676d7f937ebd1ae842ff475962aabdc6) of the plugin repository, so they keep showing the code this post describes. Claude Code details come from the [official plugin docs](https://code.claude.com/docs/en/plugins/create) and match Claude Code 2.1.353, the version I ran. Every package version in this post is pinned, so the steps should work the same whenever you read it; the [Versions](#versions) table lists them all.

**What I actually ran for this post** (Claude Code 2.1.353, uv 0.11.32 and Python 3.13.18 on Linux, in a throwaway home folder):

- `claude plugin validate` on the repository and on the code-health folder, `claude plugin marketplace add` from GitHub, `claude plugin install` for code-health and python-dev-toolkit, and `claude plugin details` for both. The outputs quoted below are from those runs.
- The code-health server, started with the exact command from its `.mcp.json`, driven by hand over standard input with MCP messages: it answered the handshake, listed its four tools and returned real scores.
- Not run: a chat session in Claude Code with the plugins loaded, so I don't show Claude calling the tools or the `/mcp` panel. Where a step describes what you see inside a session, that comes from the docs.

## Contents

- [The pieces in one picture](#the-pieces-in-one-picture)
- [Step 1: the smallest plugin that loads](#step-1-the-smallest-plugin-that-loads)
- [Step 2: give Claude real tools with an MCP server](#step-2-give-claude-real-tools-with-an-mcp-server)
- [Step 3: test the server without Claude](#step-3-test-the-server-without-claude)
- [Step 4: hooks, agents and commands, from python-dev-toolkit](#step-4-hooks-agents-and-commands-from-python-dev-toolkit)
- [Step 5: list the plugins in a marketplace](#step-5-list-the-plugins-in-a-marketplace)
- [Step 6: install and turn it on as a user](#step-6-install-and-turn-it-on-as-a-user)
- [Dos and don'ts](#dos-and-donts)
- [Versions](#versions)

## The pieces in one picture

This section names the parts before any of them gets built, so the later steps have somewhere to land.

A **plugin** is a folder that Claude Code loads as one unit. Its manifest, `.claude-plugin/plugin.json`, names it. Beside the manifest sit its components: skills (instructions Claude loads when a request matches them), agents (helpers with their own instructions and context), hooks (commands that run on events such as "Claude just edited a file") and MCP servers (programs that give Claude tools to call). A **marketplace** is a git repository with a `.claude-plugin/marketplace.json` that lists plugins and where to fetch each one. A **user** adds the marketplace once, then installs plugins from it by name.

```mermaid
flowchart LR
  accTitle: How a plugin reaches a user
  accDescr: The author writes a plugin folder, lists it in a marketplace repository, and the user adds the marketplace and installs the plugin into Claude Code.
  subgraph author["Author: one GitHub repository"]
    P["Plugin folder<br/>manifest, skills, hooks,<br/>agents, MCP server"]
    M["marketplace.json<br/>lists the plugins"]
    M --> P
  end
  subgraph user["User: Claude Code"]
    A["/plugin marketplace add"]
    I["/plugin install name@marketplace"]
    S["Session: skills, hooks,<br/>agents and MCP tools load"]
    A --> I --> S
  end
  M -. "cloned from GitHub" .-> A
```

## Step 1: the smallest plugin that loads

This step builds the smallest code-health that Claude Code will load: a manifest and one skill, with no server yet. Then it checks the plugin and loads it for one session.

A plugin needs exactly one file to have a name, the manifest. This is code-health's, unchanged ([`plugin.json`](https://github.com/seanreed1111/claude-plugins-for-python-devs/blob/74150449676d7f937ebd1ae842ff475962aabdc6/plugins/code-health/.claude-plugin/plugin.json)):

```json
{
  "$schema": "https://json.schemastore.org/claude-code-plugin-manifest.json",
  "name": "code-health",
  "displayName": "Code Health",
  "description": "Local, CodeScene-style code health for Python repos: a stdio MCP server (codehealth) that scores files 1 to 10, checks whether a change made code worse, ranks hotspots from git history and finds change coupling, plus skills that turn the numbers into reviews and refactoring targets. Offline, no account.",
  "author": {
    "name": "seanreed1111",
    "url": "https://github.com/seanreed1111"
  },
  "homepage": "https://github.com/seanreed1111/claude-plugins-for-python-devs/tree/main/plugins/code-health",
  "repository": "https://github.com/seanreed1111/claude-plugins-for-python-devs",
  "keywords": ["python", "code-health", "codescene", "hotspots", "change-coupling", "refactoring", "mcp", "code-review"]
}
```

Only `name` is required. It becomes the prefix on every skill and agent the plugin ships, so a skill called `code-health-review` runs as `/code-health:code-health-review` and can't collide with another plugin's skill of the same name. There's no `version` field, on purpose; [Step 5](#step-5-list-the-plugins-in-a-marketplace) explains why.

The one rule people trip on: only `plugin.json` goes inside `.claude-plugin/`. Everything else sits at the plugin root, next to that folder. A skill is a folder under `skills/` with a `SKILL.md` in it, and its frontmatter `description` is what Claude reads to decide when to use it. Here is the top of code-health's review skill ([`SKILL.md`](https://github.com/seanreed1111/claude-plugins-for-python-devs/blob/74150449676d7f937ebd1ae842ff475962aabdc6/plugins/code-health/skills/code-health-review/SKILL.md#L1-L9)), shortened, with its `allowed-tools` line left out until the server exists:

```markdown
---
name: code-health-review
description: Use before a commit or pull request, after Claude or anyone changed Python code, or when asked "is this change OK", "did I make it worse", "check code health" or "review the health of this file". ...
---

# Code health review of a change

The question is "did this change make the code worse?", judged against the base branch, not as an absolute grade.
```

The description leads with the trigger ("Use before a commit or pull request..."), because Claude picks a skill from that text alone. Check the plugin, then load it for one session without installing anything:

```bash
claude plugin validate ./plugins/code-health
claude --plugin-dir ./plugins/code-health
```

`validate` checks the manifest and every skill's frontmatter. `--plugin-dir` loads the folder for that session only; after an edit, `/reload-plugins` picks up the change without a restart. On the real code-health folder, validate ends with `√ Validation passed with warnings`; the warnings are covered in Step 5.

```mermaid
flowchart TB
  accTitle: Step 1, the smallest plugin
  accDescr: A plugin folder holding only the manifest and one skill.
  root["plugins/code-health/"] --> cp[".claude-plugin/plugin.json<br/>name: code-health"]
  root --> sk["skills/code-health-review/SKILL.md<br/>/code-health:code-health-review"]
```

## Step 2: give Claude real tools with an MCP server

This step adds the part that makes code-health more than instructions: a local server that measures code and hands Claude the numbers. It covers the config file, the server code, and how the skill gets permission to call the tools.

A skill can only tell Claude what to do. It can't compute a health score. The [Model Context Protocol](https://modelcontextprotocol.io) (MCP) is the standard way to give a model tools: a server program lists its tools with typed inputs and outputs, and the client, here Claude Code, calls them. code-health's server, `codehealth`, is a Python program that talks MCP over standard input and output.

A plugin declares its servers in `.mcp.json` at the plugin root. code-health's is eight lines ([`.mcp.json`](https://github.com/seanreed1111/claude-plugins-for-python-devs/blob/74150449676d7f937ebd1ae842ff475962aabdc6/plugins/code-health/.mcp.json#L1-L8)):

```json
{
  "mcpServers": {
    "codehealth": {
      "command": "uv",
      "args": ["run", "--quiet", "--frozen", "--project", "${CLAUDE_PLUGIN_ROOT}/server", "codehealth", "mcp"]
    }
  }
}
```

Three details carry the weight:

- **`${CLAUDE_PLUGIN_ROOT}`** is where the plugin ended up on the user's disk. You can't know that path in advance, and it changes with each version, so Claude Code substitutes it into `command`, `args` and `env`.
- **`uv run --frozen`** builds the server's environment from the committed `uv.lock` the first time it starts, and installs exactly what the lock file says without resolving again. Every user gets the same dependency versions I tested. The cost: the user needs [uv](https://docs.astral.sh/uv/) installed, and the first start needs the network once.
- **The server's name, `codehealth`**, decides every name Claude Code shows. In `/mcp` it appears as `plugin:code-health:codehealth`, and each tool is named `mcp__plugin_<plugin>_<server>__<tool>`, so `delta_review` becomes `mcp__plugin_code-health_codehealth__delta_review`.

The server itself is small. It uses the official MCP Python SDK, `mcp` 2.3.0 in the lock file, and its `MCPServer` class ([`server.py`](https://github.com/seanreed1111/claude-plugins-for-python-devs/blob/74150449676d7f937ebd1ae842ff475962aabdc6/plugins/code-health/server/src/codehealth/server.py#L30-L41), imports from lines 16 and 18):

```python
from mcp.server import MCPServer
from mcp.types import ToolAnnotations

mcp = MCPServer(
    "codehealth",
    version=__version__,
    instructions=(
        "Code health for a local Python git repo: per-file health scores (1-10, green/yellow/red), "
        "a delta check of a change against its base, hotspots (often-changed unhealthy files) and "
        "change coupling. All tools only read. Call delta_review before a commit or PR to see if a "
        "change made code worse; call list_hotspots to find where debt costs the most."
    ),
)

READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)
```

Each tool is a typed async function. The type hints and `Field` descriptions become the tool's input schema, the docstring becomes the description Claude reads, and the return type, a pydantic model, becomes a structured output schema ([`server.py`](https://github.com/seanreed1111/claude-plugins-for-python-devs/blob/74150449676d7f937ebd1ae842ff475962aabdc6/plugins/code-health/server/src/codehealth/server.py#L87-L104), docstring shortened):

```python
@mcp.tool(annotations=READ_ONLY)
async def delta_review(
    base: Annotated[
        str | None, Field(description="Commit or branch to compare against; default merge-base of HEAD with main")
    ] = None,
    target: Annotated[
        str, Field(description="'worktree' (uncommitted and committed changes), 'staged', or a git ref")
    ] = "worktree",
    detail: Detail = False,
    repo: RepoArg = None,
) -> DeltaResult:
    """Did this change make the code worse? Scores each changed Python file at the base and the
    target, lists smells added, made worse and fixed, and functions that got worse. ..."""
    return await _call(repo, lambda s: s.delta(base=base, target=target, detail=detail))
```

Two choices in the server are worth copying:

- **The analysis runs off the event loop.** It reads git history and parses files, which blocks, so `_call` runs it with `anyio.to_thread.run_sync` and turns the project's known errors into MCP `ToolError`s that Claude can read ([`server.py`](https://github.com/seanreed1111/claude-plugins-for-python-devs/blob/74150449676d7f937ebd1ae842ff475962aabdc6/plugins/code-health/server/src/codehealth/server.py#L61-L67)).
- **Nothing but protocol goes to stdout.** In a stdio server, standard output carries the protocol messages, so one stray `print` breaks the connection. Logging goes to stderr only ([`logging_setup.py`](https://github.com/seanreed1111/claude-plugins-for-python-devs/blob/74150449676d7f937ebd1ae842ff475962aabdc6/plugins/code-health/server/src/codehealth/logging_setup.py#L1)).

The server also needs to know which repository to read. It takes, in order, the tool's `repo` argument, a `--repo` flag, the `CLAUDE_PROJECT_DIR` environment variable, then its working directory ([`server.py`](https://github.com/seanreed1111/claude-plugins-for-python-devs/blob/74150449676d7f937ebd1ae842ff475962aabdc6/plugins/code-health/server/src/codehealth/server.py#L52-L54)).

Last, the skill gets the full tool names in its frontmatter, so it can call them ([`SKILL.md`](https://github.com/seanreed1111/claude-plugins-for-python-devs/blob/74150449676d7f937ebd1ae842ff475962aabdc6/plugins/code-health/skills/code-health-review/SKILL.md#L4)):

```yaml
allowed-tools: mcp__plugin_code-health_codehealth__delta_review, mcp__plugin_code-health_codehealth__code_health_review, mcp__plugin_code-health_codehealth__change_coupling, Read, Grep, Glob
```

Running `claude plugin validate ./plugins/code-health` again is a quick check that the server entry parses. It lists what it found:

```text
  > mcpServers: codehealth stdio uv ["run","--quiet","--frozen","--project","${CLAUDE_PLUGIN_ROOT}/server","codehealth","mcp"]
  > skills: code-health:code-health-review
  > skills: code-health:hotspot-triage
  > commands: code-health:health
  > commands: code-health:hotspots
```

This is where the split pays off. The server only measures: four read-only tools that return numbers and line references. The skill turns those numbers into a review, with a verdict first and one concrete fix per decline. Measurement stays testable code, and judgement stays editable text.

```mermaid
sequenceDiagram
  accTitle: Step 2, how Claude reaches the server
  accDescr: Claude Code starts the codehealth server with uv, lists its tools, and calls delta_review while following the review skill.
  participant U as You
  participant C as Claude Code
  participant S as codehealth server (uv run)
  C->>S: start: uv run --frozen --project ${CLAUDE_PLUGIN_ROOT}/server codehealth mcp
  C->>S: initialize, tools/list
  S-->>C: 4 read-only tools with input and output schemas
  U->>C: "Did my change make this worse?"
  Note over C: code-health-review skill matches and loads
  C->>S: tools/call delta_review {target: "worktree"}
  S-->>C: verdict per file, smells added, made worse and fixed
  C-->>U: verdict first, then one fix per decline
```

## Step 3: test the server without Claude

This step shows two ways to prove the server works before any model touches it: tests that call it in memory, and a hand-run of the exact command Claude Code would start.

The repository's tests open an MCP client against the server object in the same process, so they exercise the real protocol layer with no subprocess ([`test_server.py`](https://github.com/seanreed1111/claude-plugins-for-python-devs/blob/74150449676d7f937ebd1ae842ff475962aabdc6/plugins/code-health/server/tests/test_server.py#L11-L16)):

```python
async def test_lists_four_read_only_tools():
    async with Client(mcp, raise_exceptions=True) as client:
        tools = (await client.list_tools()).tools
    assert {t.name for t in tools} == {"code_health_review", "delta_review", "list_hotspots", "change_coupling"}
    assert all(t.annotations and t.annotations.read_only_hint for t in tools)
    assert all(t.output_schema for t in tools)
```

The next test in that file commits a file, makes it worse in the working tree and asserts that `delta_review` over MCP returns `fail` and names the function. These run in CI on every push.

In-memory tests don't cover the launch command, so for this post I ran it the way Claude Code does. After `claude plugin install`, the plugin sits in Claude Code's cache, here `~/.claude/plugins/cache/seanreed1111/code-health/74150449676d/`. I ran `.mcp.json`'s command with `${CLAUDE_PLUGIN_ROOT}` set to that folder and piped in three MCP messages: `initialize`, `tools/list` and a `tools/call`. The server answered the handshake as `codehealth` 0.1.0 and listed the four tools. A `code_health_review` call on its own source returned this, trimmed to the first file:

```json
{
  "files_analysed": 15,
  "average_score": 8.9,
  "bands": { "green": 12, "yellow": 2, "red": 1 },
  "files": [
    {
      "path": "plugins/code-health/server/src/codehealth/analysis.py",
      "score": 1.0,
      "band": "red",
      "smells": [
        { "kind": "complex_method", "function": "CodeHealth.delta", "line": 160,
          "metric": "cyclomatic", "value": 16, "threshold": 9, "severity": "red" }
      ]
    }
  ]
}
```

That's an honest result. The tool rates its own main analysis module red, where `CodeHealth.delta` has a cyclomatic complexity of 16 against a threshold of 9; it's the obvious next refactoring target.

```mermaid
flowchart LR
  accTitle: Step 3, two layers of tests
  accDescr: Unit tests call the server object in memory through an MCP client; a manual run starts the real launch command and talks to it over stdio.
  T["pytest + MCP Client<br/>(in memory, in CI)"] --> O["server object<br/>4 tools"]
  H["Hand-run over stdio<br/>initialize, tools/list, tools/call"] --> L["uv run --frozen ... codehealth mcp<br/>(the .mcp.json command)"] --> O
```

## Step 4: hooks, agents and commands, from python-dev-toolkit

This step adds the component types code-health doesn't need, using python-dev-toolkit, my other plugin, as the example. It shows what each one is for and what each costs a user.

**Hooks** run on events whether or not any skill is in use, which makes them the place for rules that must always hold. python-dev-toolkit's `hooks/hooks.json` uses seven events. The one that checks each Python edit looks like this ([`hooks.json`](https://github.com/seanreed1111/claude-plugins-for-python-devs/blob/74150449676d7f937ebd1ae842ff475962aabdc6/hooks/hooks.json#L90-L102)):

```json
"PostToolUse": [
  {
    "matcher": "Edit|Write",
    "hooks": [
      {
        "type": "command",
        "command": "python3",
        "args": ["${CLAUDE_PLUGIN_ROOT}/hooks/gate.py", "edit"],
        "timeout": 300
      }
    ]
  }
]
```

With `args`, each element is passed as one argument and no shell is involved, so a path with spaces needs no quoting. After each `.py` edit, `gate.py edit` runs ruff, ty and that module's tests with the project's own tools and hands failures back to Claude. Other entries add the toolkit's standing rules at session start, run a gitleaks scan before `git commit`, ask for a review before Claude stops, and skip the permission prompt for the Claude Docs and claude.ai artifacts tools, which the repository's [SECURITY.md](https://github.com/seanreed1111/claude-plugins-for-python-devs/blob/74150449676d7f937ebd1ae842ff475962aabdc6/SECURITY.md) explains. That last one changes what Claude may do without asking, so it's worth reading before you install.

**Agents** are Markdown files under `agents/`. The toolkit's `ai-code-validator` is a read-only reviewer pinned to a smaller model, so a long session on a large model doesn't slow it down ([`ai-code-validator.md`](https://github.com/seanreed1111/claude-plugins-for-python-devs/blob/74150449676d7f937ebd1ae842ff475962aabdc6/agents/ai-code-validator.md#L1-L9)):

```yaml
---
name: ai-code-validator
description: Fresh-context reviewer for Python changes, above all AI-written ones. ...
tools: Read, Grep, Glob, Bash
model: sonnet
effort: medium
disallowedTools: Edit, Write, NotebookEdit
color: orange
---
```

**Commands** are single Markdown files under `commands/`. The docs now call them the older format and recommend skills for new work. code-health keeps two as short aliases for its skills, `/code-health:health` and `/code-health:hotspots`.

The two plugins also hand work to each other. code-health's review skill passes test gaps to the toolkit's `ai-code-test-gaps` skill and `ai-code-validator` agent when both are installed, and falls back to listing the functions that need tests when they aren't.

Every component costs context. `claude plugin details` shows what each plugin adds to every session. From my run:

| Plugin | What Claude Code found | Added to every session |
|---|---|---|
| code-health | 4 skills (its 2 commands count as skills), 1 MCP server, no hooks | ~287 tokens |
| python-dev-toolkit | 13 skills (its 1 command counts as a skill), 1 agent, hooks on 7 events | ~1,702 tokens |

That figure is mostly skill and agent descriptions, which is a reason to keep each description about when to use the skill, not everything it does. The toolkit's standing rules come on top: its session-start hook adds about 1,170 words of them, by its README's count.

```mermaid
flowchart TB
  accTitle: Step 4, a full plugin
  accDescr: A plugin root with the manifest, skills, commands, agents, hooks and an MCP server, each with the name Claude Code gives it.
  root["plugin root"] --> cp[".claude-plugin/plugin.json"]
  root --> sk["skills/*/SKILL.md<br/>/plugin:skill"]
  root --> cm["commands/*.md<br/>older form of skills"]
  root --> ag["agents/*.md<br/>plugin:agent"]
  root --> hk["hooks/hooks.json<br/>run on events"]
  root --> mc[".mcp.json<br/>/mcp shows plugin:code-health:codehealth"]
  mc --> srv["server/ (uv project)<br/>tools: mcp__plugin_code-health_codehealth__delta_review, ..."]
```

## Step 5: list the plugins in a marketplace

This step publishes the plugins: one `marketplace.json` that lists all three, how names and paths must line up, and how updates reach users without version numbers.

The marketplace file lives at `.claude-plugin/marketplace.json` in the repository root. Mine lists three plugins: the two in this post and dev-blog, which helps write posts like this one. Trimmed to two, with descriptions shortened ([`marketplace.json`](https://github.com/seanreed1111/claude-plugins-for-python-devs/blob/74150449676d7f937ebd1ae842ff475962aabdc6/.claude-plugin/marketplace.json)):

```json
{
  "name": "seanreed1111",
  "description": "Claude Code plugins by seanreed1111: Python dev skills, local code health and writing a developer blog.",
  "owner": { "name": "seanreed1111", "url": "https://github.com/seanreed1111" },
  "plugins": [
    {
      "name": "python-dev-toolkit",
      "source": "./",
      "description": "Reusable Python skills: pytest, Gherkin/pytest-bdd, Protocol adapters, project setup, ...",
      "category": "development",
      "tags": ["python", "testing", "ci", "fastapi", "httpx2", "code-review"]
    },
    {
      "name": "code-health",
      "source": "./plugins/code-health",
      "description": "Local, CodeScene-style code health for Python repos: an offline MCP server ... Needs uv.",
      "category": "development",
      "tags": ["python", "code-health", "hotspots", "refactoring", "mcp", "code-review"]
    }
  ]
}
```

The rules that matter:

- **`name` is the marketplace's name**, not the repository's. Users install with `<plugin>@seanreed1111`, so pick a name nobody else is likely to use; a user can't add two marketplaces with the same name.
- **Each entry's `name` must match the `name` in that plugin's `plugin.json`.** The entry name is the install ID; the manifest name is the skill prefix. If they differ, installs by the manifest name fail.
- **Relative `source` paths start at the repository root**, the folder that holds `.claude-plugin/`, and can't contain `..`. python-dev-toolkit's source is `./` because the repository root is itself that plugin, so `.claude-plugin/` holds both `marketplace.json` and the toolkit's `plugin.json`. code-health lives in a subfolder.

`claude plugin validate .` checks the marketplace and the root plugin. On this repository it passes with warnings:

```text
Validating marketplace manifest: .../.claude-plugin/marketplace.json

‼ Found 3 warnings:

  > plugins[0] plugin.json → version: No version specified. Consider adding a version following semver (e.g., "1.0.0")
  > plugins[1] plugin.json → version: No version specified. ...
  > plugins[2] plugin.json → version: No version specified. ...

Validating plugin: .../.claude-plugin/plugin.json

‼ Found 1 plugin directory warning:

  > .claude-plugin/plugin.json icon: No icon (ICON_MISSING). ...

√ Validation passed with warnings
```

The icon warning only matters for Anthropic's plugin directory. The missing versions are deliberate. With no `version`, Claude Code versions each install by the commit it came from (the install below shows `Version: 74150449676d`), so every push to `main` is a new version and nobody has to remember to bump a number. Set a `version` and users stay on it until you change it. A CI job, `version-follows-commit`, fails the build if any manifest gains one ([`checks.yml`](https://github.com/seanreed1111/claude-plugins-for-python-devs/blob/74150449676d7f937ebd1ae842ff475962aabdc6/.github/workflows/checks.yml#L152-L162)):

```bash
jq -e 'has("version") | not' .claude-plugin/plugin.json plugins/*/.claude-plugin/plugin.json
jq -e '[.plugins[] | has("version")] | any | not' .claude-plugin/marketplace.json
```

Publishing is then `git push`. There's no registry and no upload: the marketplace is the repository.

```mermaid
flowchart TB
  accTitle: Step 5, one repository as a marketplace
  accDescr: The repository root holds marketplace.json and the toolkit's plugin.json; code-health and dev-blog live under plugins.
  repo["github.com/seanreed1111/claude-plugins-for-python-devs"] --> mf[".claude-plugin/<br/>marketplace.json (name: seanreed1111)<br/>plugin.json (python-dev-toolkit)"]
  repo --> tk["skills/, agents/, hooks/, commands/<br/>python-dev-toolkit, source ./"]
  repo --> ch["plugins/code-health/<br/>source ./plugins/code-health"]
  repo --> db["plugins/dev-blog/<br/>source ./plugins/dev-blog"]
  mf -.-> tk
  mf -.-> ch
  mf -.-> db
```

## Step 6: install and turn it on as a user

This step is the user's side: adding the marketplace, installing a plugin, choosing who gets it, and keeping it current.

In a Claude Code session, add the marketplace once by its GitHub `owner/repo`, then install by `plugin@marketplace`:

```text
/plugin marketplace add seanreed1111/claude-plugins-for-python-devs
/plugin install code-health@seanreed1111
/plugin install python-dev-toolkit@seanreed1111
```

These commands install whatever is on `main` when you run them, which may be newer than commit `7415044` that this post quotes. `marketplace add` can pin a branch or tag with `#ref`, but the plugin repository has no tag for that commit, so the links in this post are the fixed reference.

The same works from a shell, which is handy in setup scripts. This is what my run printed:

```text
$ claude plugin marketplace add seanreed1111/claude-plugins-for-python-devs
Clone complete, validating marketplace…
√ Successfully added marketplace: seanreed1111 (declared in user settings)

$ claude plugin install code-health@seanreed1111
√ Successfully installed plugin: code-health@seanreed1111 (scope: user)

$ claude plugin list
  > code-health@seanreed1111
    Version: 74150449676d
    Scope: user
    Status: √ enabled
```

Installing writes two things to `~/.claude/settings.json`: the marketplace under `extraKnownMarketplaces`, and `"code-health@seanreed1111": true` under `enabledPlugins`. A new session, or `/reload-plugins` in an open one, loads it. Inside a session, the docs say to confirm with `/mcp`, which should list `plugin:code-health:codehealth` as connected (I didn't open a session for this post), and by typing `/code-health:` to see its skills. code-health also needs uv on your `PATH`, and its first start needs the network once to build the server's environment.

**Who gets the plugin depends on the scope you pick.** User scope, the default, turns it on in every project on that machine. Project scope writes to the repository's `.claude/settings.json`, which you commit. Local scope is you, in this repository only. To have a repository offer the plugins to everyone who clones it, commit this, adapted from the plugin repository's README:

```json
{
  "extraKnownMarketplaces": {
    "seanreed1111": {
      "source": { "source": "github", "repo": "seanreed1111/claude-plugins-for-python-devs" }
    }
  },
  "enabledPlugins": {
    "python-dev-toolkit@seanreed1111": true,
    "code-health@seanreed1111": true
  }
}
```

Committing that turns the plugins on but doesn't download them: each collaborator still runs `claude plugin install code-health@seanreed1111 --scope project` once per clone.

**Turning a plugin off** doesn't need an uninstall. Use the **Installed** tab in `/plugin`, or `claude plugin disable code-health@seanreed1111` and `claude plugin enable code-health@seanreed1111` from a shell.

**Updates:** auto-update is off by default for marketplaces outside Anthropic's own. Turn it on once in `/plugin` under **Marketplaces**, or update by hand with `claude plugin update code-health@seanreed1111`. Because these plugins version by commit, each push to `main` counts as an update.

**Cloud sessions** on claude.ai/code don't see plugins installed on your computer. Add the marketplace to your claude.ai account at [claude.ai/customize/plugins](https://claude.ai/customize/plugins) instead. A local stdio server like code-health's runs in Claude Code, but not in claude.ai chat.

```mermaid
flowchart LR
  accTitle: Step 6, the user's path
  accDescr: Add the marketplace, install the plugin at a scope, reload, then check the server and skills; updates come from new commits on main.
  A["/plugin marketplace add<br/>seanreed1111/claude-plugins-for-python-devs"] --> B["/plugin install<br/>code-health@seanreed1111"]
  B --> C{"scope"}
  C -->|user| D["~/.claude/settings.json"]
  C -->|project| E[".claude/settings.json<br/>(committed)"]
  C -->|local| F[".claude/settings.local.json"]
  D --> G["new session or /reload-plugins"]
  E --> G
  F --> G
  G --> H["/mcp: plugin:code-health:codehealth<br/>/code-health:code-health-review"]
  I["push to main"] -. "auto-update or<br/>claude plugin update" .-> B
```

## Dos and don'ts

✅ **Do** start with a manifest and one skill, and run `claude plugin validate` and `claude --plugin-dir` before adding anything else.

✅ **Do** put computation in an MCP server and judgement in a skill. The server stays testable code; the skill stays editable text.

✅ **Do** mark tools that only read as read-only (`read_only_hint=True`), and return pydantic models so each tool has an output schema.

✅ **Do** reference every file inside the plugin through `${CLAUDE_PLUGIN_ROOT}`; the install path changes with every version.

✅ **Do** commit a lock file and start the server with `uv run --frozen`, so every user runs the dependency versions you tested.

✅ **Do** test the server with an in-memory MCP client in CI, and run the real launch command by hand at least once.

✅ **Do** keep each marketplace entry's `name` equal to the plugin's `plugin.json` `name`.

✅ **Do** pick versioning on purpose: no `version` means every commit is a release, and a fixed `version` holds users on it until you change it.

❌ **Don't** put skills, hooks or `.mcp.json` inside `.claude-plugin/`. Only `plugin.json` goes there, and components saved there don't load.

❌ **Don't** print to stdout from a stdio MCP server. Log to stderr.

❌ **Don't** match a plugin's MCP tools by the server name alone in hooks or permissions. Use the full `mcp__plugin_<plugin>_<server>__<tool>` name.

❌ **Don't** write a skill description that lists everything the skill does. Claude picks skills by when to use them, and every description costs context in every session.

❌ **Don't** keep state that should survive updates in `${CLAUDE_PLUGIN_ROOT}`. The docs point to `${CLAUDE_PLUGIN_DATA}` for virtual environments and caches. At commit `7415044`, code-health's environment lives under its plugin root, so uv rebuilds it after each update, which takes a few seconds.

❌ **Don't** point `--plugin-dir` at a marketplace root and expect the plugins under `plugins/` to load. It loads one plugin's folder.

## Versions

| Tool or package | Version | Where it comes from |
|---|---|---|
| Claude Code | 2.1.353 | What I ran `validate`, `marketplace add`, `install` and `details` with. Some commands need at least a given version, such as `/plugin install` at user scope without a confirmation step (2.1.339) |
| MCP Python SDK (`mcp`) | 2.3.0 | code-health's `uv.lock` |
| MCP protocol | 2025-06-18 | What the server agreed to in my handshake |
| Python | 3.13.18 | What uv picked for the server in my run; code-health's `pyproject.toml` accepts 3.12 or later |
| uv | 0.11.32 | What I ran, and what the plugin repository's checks workflow installs |
| pydantic | 2.14.4 | code-health's `uv.lock` |
| pydantic-settings | 2.16.4 | code-health's `uv.lock` |
| anyio | 4.16.0 | code-health's `uv.lock` |
| structlog | 26.1.0 | code-health's `uv.lock` |
| Plugin repository | commit `7415044` | What every link and quoted file here points at |

To see what the plugins do day to day, read the posts on [python-dev-toolkit](/blog/python-dev-toolkit/) and [code-health](/blog/code-health/). The code is [on GitHub](https://github.com/seanreed1111/claude-plugins-for-python-devs).

## The pyproject.toml this post was written against

This is code-health's [`pyproject.toml`](https://github.com/seanreed1111/claude-plugins-for-python-devs/blob/74150449676d7f937ebd1ae842ff475962aabdc6/plugins/code-health/server/pyproject.toml) exactly as it is at commit [`7415044`](https://github.com/seanreed1111/claude-plugins-for-python-devs/tree/74150449676d7f937ebd1ae842ff475962aabdc6). Its dependencies are lower bounds; the [`uv.lock`](https://github.com/seanreed1111/claude-plugins-for-python-devs/blob/74150449676d7f937ebd1ae842ff475962aabdc6/plugins/code-health/server/uv.lock) next to it pins the exact versions in the table above, and `uv run --frozen` installs those. python-dev-toolkit has no `pyproject.toml`: its hooks are standalone `python3` scripts with no third-party dependencies.

```toml
[project]
name = "codehealth"
dynamic = ["version"]
description = "Local code health for Python repos: CodeScene-style health scores, delta checks, hotspots and change coupling, as a CLI and a stdio MCP server."
readme = "README.md"
authors = [{ name = "seanreed1111" }]
requires-python = ">=3.12"
dependencies = [
    "anyio>=4.16.0",
    "mcp>=2.3.0",
    "pydantic>=2.14.4",
    "pydantic-settings>=2.16.4",
    "structlog>=26.1.0",
]

[project.scripts]
codehealth = "codehealth.cli:main"

[dependency-groups]
dev = [
    "pytest>=9.2.0",
    "pytest-bdd>=9.0.1",
    "ruff>=0.17.7",
    "ty>=1.4.0",
]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.version]
path = "src/codehealth/__about__.py"

[tool.ruff]
target-version = "py312"
line-length = 120
extend-exclude = ["*.md"]

[tool.ruff.lint]
extend-select = ["I", "B", "UP", "TID251"]

[tool.ruff.lint.isort]
known-first-party = ["codehealth", "tests"]

# pydantic-settings is the only way to read configuration.
[tool.ruff.lint.flake8-tidy-imports.banned-api]
"os.environ".msg = "Read config through codehealth.config (pydantic-settings)."
"os.getenv".msg = "Read config through codehealth.config (pydantic-settings)."

[tool.ruff.lint.per-file-ignores]
"tests/conftest.py" = ["TID251"]  # builds a git env for the test repos

[tool.ty.src]
include = ["src", "tests"]

[tool.ty.rules]
all = "error"

[tool.ty.analysis]
respect-type-ignore-comments = false

[tool.ty.terminal]
error-on-warning = true

[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = ["--strict-markers"]
bdd_features_base_dir = "tests/"
```
