---
title: "Build a real agent with the Claude Agent SDK for Python, step by step"
description: One running example, a dependency audit agent, grown in five steps from a first query() call to custom tools, an external MCP server, a permission gate and a validated structured report, with every version pinned and every step tested.
pubDate: 2026-12-21
isDateHidden: true
topic: building-agents
tags: [agents, mcp, tutorial]
---

**In short:** this is a hands-on guide to building an AI agent with Anthropic's Claude Agent SDK for Python. The agent, `dep-doctor`, reads a Python project and reports which of its software dependencies are out of date and which have known security problems. It returns that report as checked, structured data a program can act on, not just as text.

**The problem it solves:** almost every Python project pins the versions of the libraries it uses, and then the pins go stale. Some of those old versions have published security advisories, but checking every pin by hand is slow, so it rarely happens. An agent can do the reading and the lookups, and it can do them safely: it only reads the project it was pointed at, it never opens files that hold secrets, and its answer is validated before anyone relies on it.

**What this post walks through:** the same agent, built in five steps. Each step adds one capability of the SDK and leaves a working program behind: a first agent, built-in file tools behind a permission gate, a custom tool, a separate tool server, and validated input and output.

**Where it stands:** the code is public on [GitHub](https://github.com/seanreed1111/claude-agent-sdk-walkthrough) under the MIT license, which lets anyone reuse it. Each step has its own branch, every branch passes automated checks on Python 3.12, 3.13 and 3.14 (the finished version has 163 tests that need no API key), and everything is pinned to exact versions so it runs the same whenever you read this.

The rest of this post is for developers.

Looking for one topic? [This index](/blog/claude-agent-sdk-index/) lists all my Claude Agent SDK work, and why each part matters.

This is post 1 of a series. [Post 2](/blog/claude-agent-sdk-fix-dependencies-with-hooks-and-rollback/) lets the same agent fix the pins, and undoes the change when the tests fail.

---

This post assumes you know what an agent is: a model in a loop, calling tools until it can answer. What it covers is how the Claude Agent SDK for Python does that, and the details that trip people up the first time. Which option removes a tool and which only pre-approves it. Why a `can_use_tool` callback never sees some calls. Why a Pydantic class passed to `@tool` quietly becomes an empty schema.

One example runs through the whole post. Every section says what it's about to add, shows the code that adds it, and updates the diagram. Each part lives on its own branch of [claude-agent-sdk-walkthrough](https://github.com/seanreed1111/claude-agent-sdk-walkthrough), so you can check out any step and run it:

| Part | Branch | Commit |
|---|---|---|
| 1. First agent | [`part-1-first-agent`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/tree/part-1-first-agent) | [`e66c12a`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/tree/e66c12a086e68589a384ddb1ba90fd52e73fd66e) |
| 2. Built-in tools and permissions | [`part-2-tools-and-permissions`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/tree/part-2-tools-and-permissions) | [`c3e555a`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/tree/c3e555a2f773b468c92ec8b49d15e1e48915e599) |
| 3. Custom tools | [`part-3-custom-tools`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/tree/part-3-custom-tools) | [`9a97a4b`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/tree/9a97a4b16c261737799fa374b7fe94c654356727) |
| 4. External MCP servers | [`part-4-external-mcp`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/tree/part-4-external-mcp) | [`4974985`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/tree/49749854416779f02d254672ae447627a8b33664) |
| 5. Validation | [`part-5-validation`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/tree/part-5-validation) | [`e6f3913`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/tree/e6f3913dac397cdd60e854ca29c167cf1b054f4f) |

The commit links show the code exactly as this post describes it; the branch links show the latest. On `main`, the final code is in the folder [`posts/01-audit-agent`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/tree/main/posts/01-audit-agent), and [`docs/architecture.md`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/e6f3913dac397cdd60e854ca29c167cf1b054f4f/docs/architecture.md) covers it file by file. Every version is pinned: claude-agent-sdk 0.2.200, which bundles Claude Code CLI 2.1.353, plus mcp 2.4.0, httpx2 2.18.1, pydantic 2.14.4 and pydantic-settings 2.16.4. The [Versions](#versions) table has the full list, and the post ends with the repository's `pyproject.toml`.

**What was checked:** ruff, mypy in strict mode and the offline tests pass on every branch, in CI on Python 3.12, 3.13 and 3.14; the finished version has 163 of them. The offline tests drive the real MCP servers through a real MCP client, in-process and over stdio and HTTP, and replace only the model and the two web APIs. The repository also has live tests that run the whole agent against the real API with your own key; they are opt-in, never run in CI, and were not run for this post.

## Contents

- [Setup: one settings object and your API key](#setup-one-settings-object-and-your-api-key)
- [Part 1: a first agent with query() and ClaudeSDKClient](#part-1-a-first-agent-with-query-and-claudesdkclient)
- [Part 2: built-in tools behind a permission gate](#part-2-built-in-tools-behind-a-permission-gate)
- [Part 3: a custom tool as an in-process MCP server](#part-3-a-custom-tool-as-an-in-process-mcp-server)
- [Part 4: an external MCP server over stdio or HTTP](#part-4-an-external-mcp-server-over-stdio-or-http)
- [Part 5: validated tool inputs and a structured report](#part-5-validated-tool-inputs-and-a-structured-report)
- [Testing an agent without an API key](#testing-an-agent-without-an-api-key)
- [Dos and don'ts](#dos-and-donts)
- [Versions](#versions)
- [The pyproject.toml this post was written against](#the-pyprojecttoml-this-post-was-written-against)

## Setup: one settings object and your API key

This section gets the repository running and shows how configuration and the API key get in, because every later part depends on both.

```bash
git clone https://github.com/seanreed1111/claude-agent-sdk-walkthrough
cd claude-agent-sdk-walkthrough
git switch part-1-first-agent
uv sync
```

The SDK's Python wheels include the Claude Code CLI as a native binary, so there is no Node install. The SDK starts that CLI as a subprocess, and the CLI runs the agent loop.

All configuration lives in one pydantic-settings class, built once at startup and passed down. Nothing else reads environment variables: a ruff `banned-api` rule forbids `os.environ` and `os.getenv`, and a test walks the syntax tree of every file under `src/` and `tests/` to catch aliases such as `from os import getenv`.

```python
class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="DEP_DOCTOR_", env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    anthropic_api_key: SecretStr | None = Field(default=None, validation_alias="ANTHROPIC_API_KEY")
    model: str = Field(default=DEFAULT_MODEL)
    max_turns: int = Field(default=12, ge=1)
    max_budget_usd: float = Field(default=0.50, gt=0)
    tests_use_live_api: bool = Field(default=False)
```

That's a shortened [`config.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/e6f3913dac397cdd60e854ca29c167cf1b054f4f/src/dep_doctor/config.py). The key never goes into the process environment. It comes from an `ApiKeyProvider`, a Protocol with one method, so you can plug in a keyring or a secret manager without touching the agent:

```python
class ApiKeyProvider(Protocol):
    def api_key(self) -> SecretStr | None: ...
```

`SettingsKeyProvider` returns the key from `Settings`, which reads it from `ANTHROPIC_API_KEY` or a gitignored `.env`. `StaticKeyProvider` wraps a key you already hold. The options builder hands the key to the CLI subprocess through the SDK:

```python
key = key_provider.api_key()
env = {"ANTHROPIC_API_KEY": key.get_secret_value()} if key is not None else {}
return ClaudeAgentOptions(..., env=env)
```

`ClaudeAgentOptions.env` is added to the CLI subprocess's environment, so your own process never changes. With no key at all, the bundled CLI falls back to its own `claude login`.

## Part 1: a first agent with query() and ClaudeSDKClient

This part builds the smallest agent that works: no tools at all, `pyproject.toml` pasted into the prompt, and every message of the agent loop printed as it streams. Then it does the same with `ClaudeSDKClient` to ask a follow-up question in the same session.

The whole agent definition is one `ClaudeAgentOptions`, built in [`options.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/e66c12a086e68589a384ddb1ba90fd52e73fd66e/src/dep_doctor/options.py):

```python
return ClaudeAgentOptions(
    system_prompt=SYSTEM_PROMPT,
    model=settings.model,
    max_turns=settings.max_turns,
    max_budget_usd=settings.max_budget_usd,
    # tools=[] removes every built-in tool. allowed_tools=[] would not: it only
    # pre-approves tools, it doesn't take any away.
    tools=[],
    # Send every prompt exactly as written. By default the CLI expands "@path" in a
    # prompt, so a pyproject.toml containing "@.env" would put your .env in the request.
    verbatim_prompts=True,
    # Ignore the reader's own ~/.claude settings, hooks, CLAUDE.md and MCP servers,
    # so everyone who runs this gets the same agent.
    setting_sources=[],
    strict_mcp_config=True,
    # The API key, and CLAUDE_CODE_DISABLE_AUTO_MEMORY=1, which setting_sources doesn't cover.
    env=env,
)
```

Four options here are easy to get wrong:

- **`tools` and `allowed_tools` are different things.** `tools` is the list of built-in tools that exist for this agent. `allowed_tools` is a list of tools that run without asking. An empty `allowed_tools` takes nothing away; an empty `tools` removes every built-in tool.
- **`verbatim_prompts=True`** sends the prompt exactly as written. It's off by default, and then Claude Code treats `@path` in a prompt as a mention and adds that file's contents to the request. That's handy when a person types it. Here the prompt holds a file somebody else wrote, so a comment such as `# see @.env` in the audited `pyproject.toml` would send your own `.env` to the model. No tool is involved, so `tools=[]` doesn't prevent it.
- **`setting_sources=[]` and `strict_mcp_config=True`** keep the user's own Claude Code configuration (settings, hooks, `CLAUDE.md`, MCP servers) out of your agent. Without them, the same code behaves differently on every machine. One thing gets past both: auto memory, the notes Claude Code keeps for each folder. `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1` in `env` turns it off.
- **`max_budget_usd`** ends a run once its estimated cost has passed the limit, with the `error_max_budget_usd` result. The check comes after a response, so the last one can take the run over. Leave some headroom.

`query()` runs one prompt through the loop and yields messages as they happen. The code puts it behind a small Protocol, so the rest of the program, and every test, works with an `AgentRunner` rather than the SDK function:

```python
class AgentRunner(Protocol):
    def run(self, prompt: str, options: ClaudeAgentOptions) -> AsyncIterator[Message]: ...


class SdkRunner:
    async def run(self, prompt: str, options: ClaudeAgentOptions) -> AsyncIterator[Message]:
        async for message in query(prompt=prompt, options=options):
            yield message
```

The stream is where the agent loop becomes visible. Five message types matter, and [`render.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/e66c12a086e68589a384ddb1ba90fd52e73fd66e/src/dep_doctor/render.py) prints each one with a `match`:

| Message | When | What the code reads |
|---|---|---|
| `SystemMessage(subtype="init")` | first | `data["model"]`, `data["tools"]`, `data["session_id"]` (later, MCP server statuses) |
| `AssistantMessage` | every model turn | `TextBlock.text`, and `ToolUseBlock.name` and `.input` for tool calls |
| `UserMessage` | after tools run | `ToolResultBlock.content` and `.is_error` |
| `ResultMessage` | last | `subtype`, `is_error`, `num_turns`, `total_cost_usd`, `session_id` |
| anything else | stream and rate-limit events | ignored here |

One failure path deserves code. When a run fails, for example on the turn or budget cap, `query()` first yields a `ResultMessage` with `is_error=True` and then raises `ResultError`, which carries the same `subtype` and `errors`. [`audit_once`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/e66c12a086e68589a384ddb1ba90fd52e73fd66e/src/dep_doctor/agent.py) turns both into one exception of its own:

```python
try:
    async for message in runner.run(prompt, options):
        render_message(message, out)
        if isinstance(message, ResultMessage):
            result = message
except ResultError as exc:
    # query() yields the error ResultMessage, then raises ResultError.
    raise AuditFailed(exc.subtype, exc.errors) from exc
```

`query()` is one prompt and one answer. `ClaudeSDKClient` keeps the session open, so a follow-up question sees everything before it. [`chat.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/e66c12a086e68589a384ddb1ba90fd52e73fd66e/src/dep_doctor/chat.py) sends the audit and then each follow-up through the same client:

```python
async with ClaudeSDKClient(options=options) as client:
    await chat(client, prompt, follow_ups, out)

# inside chat(), once per prompt:
await client.query(prompt)
async for message in client.receive_response():  # stops after the ResultMessage
    render_message(message, out)
```

Use `query()` for one-shot jobs and pipelines. Use `ClaudeSDKClient` when there is a conversation: follow-ups, interrupts, or the program reacting between turns.

```bash
uv run dep-doctor audit examples/sample-project --print-options   # no key needed
uv run dep-doctor audit examples/sample-project
uv run dep-doctor chat examples/sample-project --follow-up "Which upgrade should I do first?"
```

`--print-options` prints the built options and exits without starting Claude, so you can check what an agent would get without spending anything.

```mermaid
flowchart LR
  accTitle: Part 1, a first agent
  accDescr: The CLI reads settings once, builds options with the API key from a key provider, and runs query or ClaudeSDKClient, which starts the bundled Claude Code CLI; messages stream back and are printed.
  U["dep-doctor audit PATH"] --> S["Settings, read once"]
  S --> O["build_options"]
  K["ApiKeyProvider"] --> O
  O --> Q["query() or ClaudeSDKClient"]
  Q --> C["bundled Claude Code CLI"]
  C <--> M["Claude model"]
  C -- "messages" --> R["render_message"]
```

Code for this part: branch [`part-1-first-agent`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/tree/part-1-first-agent).

## Part 2: built-in tools behind a permission gate

This part stops pasting the file. The agent works inside the audited project and reads it with two built-in tools, Read and Glob. It must never read a `.env` file or anything outside the project. The interesting part is that this takes a hook and a callback, not just a callback.

The options gain four lines, and `tools` changes ([`options.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/c3e555a2f773b468c92ec8b49d15e1e48915e599/src/dep_doctor/options.py)):

```python
cwd=project_dir,
tools=list(ALLOWED_TOOLS),  # ("Read", "Glob"); Grep is left out on purpose
permission_mode="default",
hooks={"PreToolUse": [make_secret_file_hook(project_dir)]},
can_use_tool=make_can_use_tool(project_dir),
```

Grep is left out because one Grep call searches file contents across a folder, so it could print a secret without ever naming the file. Read and Glob get no `allowed_tools` entry, and that is deliberate.

**The order of checks decides everything.** For each tool call, the SDK asks, in order: hooks, deny rules, ask rules, the permission mode, allow rules, and only then `can_use_tool`. Allow rules include reads inside `cwd`, which Read approves on its own. So:

- A Read of `.env` inside the project is approved before `can_use_tool` is ever asked. A callback alone can't stop it.
- A bare `"Read"` in `allowed_tools` approves every Read the same way, and the callback never sees any of them. The SDK emits `CanUseToolShadowedWarning` when you do this.
- A `PreToolUse` hook runs first for every call, so it is the place for a rule that must always hold.

One way in goes around all of these checks. An `@.env` in a prompt is expanded without a tool call, so no hook runs. That's why `verbatim_prompts=True` from part 1 stays on now that the agent reads files itself: `chat --follow-up` sends text that someone typed. A file the agent reads with a tool is different. An `@.env` inside it stays plain text.

Both mechanisms call one pure function, [`path_policy`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/c3e555a2f773b468c92ec8b49d15e1e48915e599/src/dep_doctor/permissions.py), which returns a reason to deny or `None`:

```python
def path_policy(project_dir: Path, tool_name: str, tool_input: dict[str, Any]) -> str | None:
    if tool_name not in ALLOWED_TOOLS:
        return f"{tool_name} is not available to this agent"
    if tool_name == "Read":
        file_path = str(tool_input.get("file_path", ""))
        if not file_path:
            return "Read needs a file_path"
        if not _inside(project_dir, file_path):  # resolves symlinks and ..
            return f"{file_path} is outside the project"
        if _is_secret(project_dir, file_path):  # .env, .env.*, *.env
            return f"{Path(file_path).name} may hold secrets and is never read"
        return None
    # Glob: the search root must be inside the project, and the pattern can't climb out.
    ...
```

Two traps hide in those helpers, and an earlier version of this code fell into both. The first is a symlink with a harmless name. A `notes.txt` that points to `.env` is a file inside the project, and its name gives nothing away. So `_is_secret` also looks at the name of the file the link leads to.

The second is what happens to a path after the check. `_inside` refuses a path that starts with `~` or has spaces around it. The hook sees a path as the model wrote it, and for Glob, Claude Code trims it and expands `~` only afterwards. So `"~"` looks like a folder in the project, and the call would list the file names in your home folder.

The hook wraps the policy in the `PreToolUse` output shape. Returning `{}` means "no opinion", and the normal permission flow continues:

```python
async def deny_secret_files(input_data, tool_use_id, context) -> HookJSONOutput:
    if input_data["hook_event_name"] != "PreToolUse":
        return {}
    reason = path_policy(project_dir, input_data["tool_name"], input_data["tool_input"])
    if reason is None:
        return {}
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }

HookMatcher(matcher="Read|Glob", hooks=[deny_secret_files], on_failure="block")
```

`on_failure="block"` blocks the call if the hook itself raises, so a bug fails closed. The callback applies the same policy to whatever still needs approval, such as a read outside `cwd`:

```python
async def can_use_tool(tool_name, tool_input, context) -> PermissionResultAllow | PermissionResultDeny:
    reason = path_policy(project_dir, tool_name, tool_input)
    return PermissionResultAllow() if reason is None else PermissionResultDeny(message=reason)
```

A plain string prompt works with `can_use_tool` here: the SDK runs the CLI in streaming mode internally and answers permission requests over its control channel.

`permission_mode` has six values in this version: `default`, `acceptEdits`, `plan`, `bypassPermissions`, `dontAsk` and `auto`. This agent uses `default` so that calls needing approval reach the callback. `dontAsk` would also be safe, since it denies instead of asking. `acceptEdits` and `bypassPermissions` are the wrong choice for an agent that reads files it doesn't control.

The sample project ships a decoy `.env` whose value contains `FAKEFAKEFAKE`, so the gate has something real to block. The offline tests check the policy against `.env`, `.env.local`, `prod.env`, `../outside.txt`, a symlink that points out of the project, a symlink to `.env`, `/etc/passwd`, `~`, Bash and Write.

```mermaid
flowchart LR
  accTitle: Part 2, built-in tools behind a permission gate
  accDescr: A tool call from the model passes the PreToolUse hook, then rules and the permission mode, then the can_use_tool callback, before Read or Glob runs.
  O["build_options"] --> Q["query() or ClaudeSDKClient"]
  Q --> C["bundled Claude Code CLI"]
  C <--> M["Claude model"]
  M -- "tool call" --> H{"PreToolUse hook"}
  H -- ".env or outside: deny" --> M
  H -- "no opinion" --> P{"rules and mode"}
  P -- "read inside cwd" --> T["Read or Glob"]
  P -- "needs approval" --> CB{"can_use_tool"}
  CB -- "allow" --> T
  CB -- "deny" --> M
  T -- "result" --> M
```

Code for this part: branch [`part-2-tools-and-permissions`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/tree/part-2-tools-and-permissions).

## Part 3: a custom tool as an in-process MCP server

This part gives the agent its first custom tool. The model's sense of "latest version" is frozen at its training cutoff, so the agent gets `pypi_latest_version`, which asks PyPI. The tool is an ordinary async Python function that the SDK serves as an MCP server inside your own process.

PyPI sits behind a Protocol, so tests can pass a fake ([`pypi.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/9a97a4b16c261737799fa374b7fe94c654356727/src/dep_doctor/pypi.py)):

```python
class PackageIndex(Protocol):
    async def latest_version(self, name: str) -> str: ...


class PyPIIndex:
    def __init__(self, client: httpx2.AsyncClient) -> None:
        self._client = client

    async def latest_version(self, name: str) -> str:
        response = await self._client.get(f"https://pypi.org/pypi/{name}/json")
        ...  # 404 -> PackageNotFound, other failures -> PackageIndexError
        return str(response.json()["info"]["version"])
```

The CLI opens one `httpx2.AsyncClient` for the whole run and shares it. The tool itself closes over the index (shortened from [`tools.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/9a97a4b16c261737799fa374b7fe94c654356727/src/dep_doctor/tools.py)):

```python
def make_deps_server(index: PackageIndex) -> McpSdkServerConfig:
    @tool(
        "pypi_latest_version",
        "Return the latest released version of a Python package on PyPI.",
        PACKAGE_SCHEMA,
        annotations=ToolAnnotations(readOnlyHint=True),
    )
    async def pypi_latest_version(args: dict[str, Any]) -> dict[str, Any]:
        name = str(args["name"])
        try:
            version = await index.latest_version(name)
        except PackageNotFound:
            return {"content": [{"type": "text", "text": f"{name} was not found on PyPI."}], "is_error": True}
        ...
        return {"content": [{"type": "text", "text": f"{name} {version}"}]}

    return create_sdk_mcp_server(name="deps", version="1.0.0", tools=[pypi_latest_version])
```

A handler takes one dict of arguments and returns MCP content. Failures go back as a result with `is_error: True`, so the model can read the message and decide what to do. If a handler raises instead, the SDK also turns it into an error result, but the model only sees the raw exception text.

Wiring it in takes two options:

```python
mcp_servers={"deps": make_deps_server(index)},
allowed_tools=["mcp__deps__pypi_latest_version"],
```

The tool's full name is `mcp__<server key>__<tool name>`, and the middle part is the **dict key** in `mcp_servers`, not the `name=` you gave `create_sdk_mcp_server`. MCP tools need an allow entry (or the callback) to run; this one gets an exact-name entry because it only reads public data.

One new thing shows up in the message stream. Claude Code can defer MCP tool definitions behind tool search, so the agent may call `ToolSearch` before it first uses the tool. That is the agent loading the definition, not a step of the audit: `render.py` labels it, and `path_policy` lets it through because it reads no files.

```mermaid
flowchart LR
  accTitle: Part 3, a custom tool as an in-process MCP server
  accDescr: Besides Read and Glob behind the permission gate, the model can call mcp__deps__pypi_latest_version, served by an in-process MCP server that asks the PyPI JSON API over httpx2.
  Q["query() or ClaudeSDKClient"] --> C["bundled Claude Code CLI"]
  C <--> M["Claude model"]
  M -- "Read or Glob" --> G{"hook, rules, can_use_tool"}
  G --> T["Read or Glob"]
  M -- "mcp__deps__pypi_latest_version" --> D
  subgraph py["your Python process"]
    D["in-process MCP server: deps"] --> I["PackageIndex: PyPIIndex"]
  end
  I -- "httpx2" --> P[("pypi.org JSON API")]
```

Code for this part: branch [`part-3-custom-tools`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/tree/part-3-custom-tools).

## Part 4: an external MCP server over stdio or HTTP

This part moves vulnerability lookups into a separate program. `osv-mcp` is a small, standalone MCP server that wraps the free [OSV.dev](https://osv.dev) API. It knows nothing about the Claude Agent SDK, so any MCP client can use it, and the agent reaches it over stdio by default or over streamable HTTP.

The server uses the official `mcp` package. In mcp 2.x, FastMCP is called `MCPServer` ([`server.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/49749854416779f02d254672ae447627a8b33664/src/osv_mcp/server.py)):

```python
from mcp.server.mcpserver import MCPServer


def build_server(db: VulnerabilityDB | None = None) -> MCPServer:
    database: VulnerabilityDB = db if db is not None else OsvDB()
    server = MCPServer("osv", instructions="Look up published advisories for PyPI packages.")

    @server.tool(annotations=ToolAnnotations(readOnlyHint=True))
    async def query_vulnerabilities(package: str, version: str) -> list[Advisory]:
        """List published security advisories (OSV.dev) for one PyPI package version."""
        ...
        return await database.query(package, version)

    return server
```

`MCPServer` builds the tool's input schema from the signature, and because the return type is a list of Pydantic models, it sends the result as structured content as well as text. `OsvDB` POSTs `{"package": {"name": ..., "ecosystem": "PyPI"}, "version": ...}` to `https://api.osv.dev/v1/query` with httpx2, behind a `VulnerabilityDB` Protocol. The server runs as `uv run osv-mcp` (stdio) or `uv run osv-mcp --http`, which serves `http://127.0.0.1:8765/mcp`.

On the agent side, an external server is just configuration ([`tools.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/49749854416779f02d254672ae447627a8b33664/src/dep_doctor/tools.py)):

```python
def osv_server_config(settings: Settings) -> McpStdioServerConfig | McpHttpServerConfig:
    if settings.osv_uses_http:
        return {"type": "http", "url": settings.osv_http_url}
    return {"type": "stdio", "command": sys.executable, "args": ["-m", "osv_mcp"]}
```

With stdio, the Claude Code CLI starts the server as its own subprocess and talks to it over standard input and output. The command uses this Python interpreter, not `uv run osv-mcp`: the agent's working directory is the audited project, and `uv run` there would pick up that project's `pyproject.toml` instead of this one. With `DEP_DOCTOR_OSV_USES_HTTP=true`, the CLI connects to a server you started yourself:

```bash
uv run osv-mcp --http
DEP_DOCTOR_OSV_USES_HTTP=true uv run dep-doctor audit examples/sample-project
```

Two option changes wire it in:

```python
mcp_servers={"deps": make_deps_server(index), "osv": osv_server_config(settings)},
allowed_tools=["mcp__deps__pypi_latest_version", "mcp__osv__query_vulnerabilities"],
```

`allowed_tools` can also take `mcp__osv__*` to allow every tool on that server. This agent names tools one by one, so a new tool on the server doesn't become callable without a code change. `strict_mcp_config=True` from part 1 means these two are the only servers the agent sees.

An external server can fail to start, and the agent won't tell you on its own. The init message lists each server with a status, so `render.py` prints them and warns on `failed` or `needs-auth`:

```python
for server in data.get("mcp_servers", []):
    status = server.get("status")
    print(f"[mcp] {server.get('name')}: {status}", file=out)
    if status in ("failed", "needs-auth"):
        print(f"[warning] MCP server {server.get('name')} is {status}", file=out)
```

```mermaid
flowchart LR
  accTitle: Part 4, an external MCP server over stdio or HTTP
  accDescr: The model can now also call mcp__osv__query_vulnerabilities on a separate osv-mcp process, which the CLI starts over stdio or connects to over HTTP, and which queries the OSV.dev API.
  Q["query() or ClaudeSDKClient"] --> C["bundled Claude Code CLI"]
  C <--> M["Claude model"]
  M -- "Read or Glob" --> G{"hook, rules, can_use_tool"}
  G --> T["Read or Glob"]
  M -- "mcp__deps__pypi_latest_version" --> D["in-process server: deps"]
  D -- "httpx2" --> P[("pypi.org")]
  M -- "mcp__osv__query_vulnerabilities" --> X
  subgraph ext["separate process"]
    X["osv-mcp server"] --> V["VulnerabilityDB: OsvDB"]
  end
  C -. "stdio: starts it; http: connects" .-> X
  V -- "httpx2" --> OSV[("api.osv.dev")]
```

Code for this part: branch [`part-4-external-mcp`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/tree/part-4-external-mcp).

## Part 5: validated tool inputs and a structured report

This part puts Pydantic at both edges of the agent. Tool inputs are checked against rules before any handler runs, so a malformed package name never reaches PyPI or OSV. And the final answer stops being prose: it is an `AuditReport` that the SDK forces into a JSON schema and the program validates.

The models live in [`models.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/e6f3913dac397cdd60e854ca29c167cf1b054f4f/src/dep_doctor/models.py), shown here without their field descriptions:

```python
PACKAGE_NAME_PATTERN = r"^[A-Za-z0-9]([A-Za-z0-9._-]*[A-Za-z0-9])?$"


class PackageQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(pattern=PACKAGE_NAME_PATTERN, max_length=100)


class DependencyFinding(BaseModel):
    name: str
    pinned: str
    latest: str | None
    advisories: list[str]
    severity: Literal["none", "low", "medium", "high", "critical"]
    recommendation: str


class AuditReport(BaseModel):
    project: str
    summary: str
    findings: list[DependencyFinding]
```

**Tool inputs, in-process.** `@tool` takes a JSON schema, and the SDK validates the arguments against it before calling the handler. Give it the schema dict, not the class:

```python
# Pass the JSON schema dict, never the model class: in claude-agent-sdk 0.2.200 a
# Pydantic class given to @tool becomes an empty schema.
PACKAGE_SCHEMA: dict[str, Any] = PackageQuery.model_json_schema()
```

With the class, the tool still registers and still runs, but its schema has no properties, so nothing is checked. The handler validates again with `PackageQuery.model_validate(args)` for typed access, and turns a `ValidationError` into an error result. A test calls the tool with `""`, `"requests; rm -rf /"`, `"-leading-dash"` and a 101-character name, and checks that the index is never called.

**Tool inputs, external.** `MCPServer` builds its schema from the function signature, so the same rules go on the parameters with `Annotated` ([`server.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/e6f3913dac397cdd60e854ca29c167cf1b054f4f/src/osv_mcp/server.py)):

```python
async def query_vulnerabilities(
    package: Annotated[str, Field(pattern=PACKAGE_NAME_PATTERN, max_length=100)],
    version: Annotated[str, Field(pattern=r"^[A-Za-z0-9.+!_-]+$", max_length=64)],
) -> list[Advisory]:
```

**The final answer.** One option asks for structured output:

```python
output_format={"type": "json_schema", "schema": AuditReport.model_json_schema()},
```

The agent then ends by calling a `StructuredOutput` tool with the report. The SDK validates it against the schema (JSON Schema draft-07; Pydantic's `$defs` and `$ref` output passes, and a test checks it with `jsonschema`'s `Draft7Validator`), asks the model to fix it if it doesn't match, and puts the result on `ResultMessage.structured_output`. The program validates it once more with Pydantic ([`agent.py`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/e6f3913dac397cdd60e854ca29c167cf1b054f4f/src/dep_doctor/agent.py)):

```python
def parse_report(result: ResultMessage) -> AuditReport:
    if result.subtype == "error_max_structured_output_retries":
        raise AuditFailed(result.subtype, ["the agent could not produce a valid report"])
    if result.structured_output is None:
        raise AuditFailed("no_structured_output")
    try:
        return AuditReport.model_validate(result.structured_output)
    except ValidationError as exc:
        raise AuditFailed("invalid_report", [str(exc)]) from exc
```

`error_max_structured_output_retries` is the result subtype when the model can't produce a valid report within its retries. `StructuredOutput` is another of the agent's own calls, so `path_policy` lets it through and `render.py` labels it "final report" instead of printing the whole report twice. `dep-doctor chat` copies the options with `dataclasses.replace(options, output_format=None)`, because a conversation should answer in prose.

```bash
uv run dep-doctor audit examples/sample-project --json report.json
```

The CLI prints the report as a table and, with `--json`, writes it to a file for the next program in the chain.

```mermaid
flowchart LR
  accTitle: Part 5, validated tool inputs and a structured report
  accDescr: Tool calls carry validated arguments into both MCP servers, and the model's final StructuredOutput call becomes ResultMessage.structured_output, which the program validates as an AuditReport before printing a table or writing JSON.
  Q["query()"] --> C["bundled Claude Code CLI"]
  C <--> M["Claude model"]
  M -- "Read or Glob" --> G{"hook, rules, can_use_tool"}
  G --> T["Read or Glob"]
  M -- "pypi_latest_version, PackageQuery" --> D["in-process server: deps"]
  D --> P[("pypi.org")]
  M -- "query_vulnerabilities, Annotated rules" --> X["osv-mcp server"]
  X --> OSV[("api.osv.dev")]
  M -- "StructuredOutput" --> C
  C -- "ResultMessage.structured_output" --> V{"AuditReport.model_validate"}
  V --> OUT["table and --json file"]
```

Code for this part: branch [`part-5-validation`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/tree/part-5-validation), and the same code on `main`, in [`posts/01-audit-agent`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/tree/main/posts/01-audit-agent).

## Testing an agent without an API key

This section shows how 163 tests run in CI with no key and no model, and what they leave to the live tests.

The trick is to fake only what you don't own, at the narrowest seam:

| Seam | Real | In the offline tests |
|---|---|---|
| Agent loop | `SdkRunner` over `query()` | `FakeRunner`, which yields hand-built `SystemMessage`, `AssistantMessage` and `ResultMessage` objects, and can raise `ResultError` |
| Conversation | `ClaudeSDKClient` | `FakeChatClient` with `query()` and `receive_response()` |
| API key | `SettingsKeyProvider` | `StaticKeyProvider(SecretStr("sk-ant-api03-FAKEFAKEFAKE"))` |
| PyPI and OSV | httpx2 clients | `httpx2.MockTransport` with canned JSON, or a fake behind the Protocol |
| MCP servers | started by the CLI | a real `mcp.Client`: `Client(make_deps_server(index)["instance"])` in-process, and the real `osv-mcp` over stdio and over HTTP as subprocesses |

Faking the SDK's own `Transport` class looks tempting, but its docstring marks it internal and subject to change, so these tests don't. Every fake secret contains `FAKEFAKEFAKE`, which the gitleaks config allows, and the repository's CI runs gitleaks over the full history.

What the offline tests can't show is the model's behaviour: whether it calls the tools, whether the hook's denial reaches it, whether the report validates. The live tests in `tests/live/` run the whole agent against the real API and check exactly that: every pin in the report, advisories on `requests` 2.25.0, a Read call, both MCP tools called, the `osv` server connected, and the decoy `.env` value never in the transcript, even when the prompt asks for it. They cost money, so they only run when you opt in:

```bash
DEP_DOCTOR_TESTS_USE_LIVE_API=true uv run pytest -m live
```

Each run stops once it has passed `DEP_DOCTOR_MAX_BUDGET_USD`, 0.50 US dollars by default, so it can end slightly over.

## Dos and don'ts

✅ **Do** set `setting_sources=[]`, `strict_mcp_config=True` and `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1`, so the user's own Claude Code configuration can't change your agent.

✅ **Do** set `verbatim_prompts=True` when a prompt holds text the person running the agent didn't type, such as a file. Otherwise an `@path` in it adds that file's contents to the request.

✅ **Do** use `tools=` to decide which built-in tools exist, and `allowed_tools` only for what may run without asking.

✅ **Do** put a rule that must always hold in a `PreToolUse` hook. Hooks run before every call; `can_use_tool` only sees what is still undecided.

✅ **Do** set `max_turns` and `max_budget_usd` on every agent, and handle `ResultError` as well as error results.

✅ **Do** return tool failures as results with `is_error: True`, so the model can read them and recover.

✅ **Do** allow MCP tools by exact name, `mcp__<server key>__<tool>`.

✅ **Do** check the init message's MCP server statuses; a failed server is otherwise silent.

✅ **Do** put the model, the HTTP APIs and the key behind Protocols, and test the MCP servers through a real MCP client.

❌ **Don't** put `Read` in `allowed_tools` and expect `can_use_tool` to see Read calls. It won't, and the SDK warns with `CanUseToolShadowedWarning`.

❌ **Don't** count on `can_use_tool` to stop reads inside `cwd`. They're approved before the callback is asked.

❌ **Don't** give an agent that reads untrusted files `bypassPermissions` or `acceptEdits`.

❌ **Don't** pass a Pydantic class to `@tool`. Pass `Model.model_json_schema()`.

❌ **Don't** start a stdio MCP server with `uv run` when the agent's working directory is another project. Use `sys.executable -m your_server`.

❌ **Don't** write the API key into `os.environ`. Pass it through `ClaudeAgentOptions.env`.

❌ **Don't** fake the SDK's `Transport` in tests; it is internal. Fake at your own Protocol instead.

## Versions

| Tool or package | Version | Where it comes from |
|---|---|---|
| claude-agent-sdk | 0.2.200 | `pyproject.toml` pin |
| Claude Code CLI | 2.1.353 | Bundled inside claude-agent-sdk 0.2.200 |
| mcp | 2.4.0 | `pyproject.toml` pin; `MCPServer` for the OSV server |
| httpx2 | 2.18.1 | `pyproject.toml` pin |
| pydantic | 2.14.4 | `pyproject.toml` pin |
| pydantic-settings | 2.16.4 | `pyproject.toml` pin |
| anyio | 4.16.0 | `pyproject.toml` pin |
| pytest | 9.2.0 | dev pin; async tests use anyio's own pytest plugin |
| ruff | 0.17.8 | dev pin |
| mypy | 2.5.0 | dev pin, strict mode |
| jsonschema | 4.26.0 | dev pin, for the Draft-07 schema check |
| uv | 0.14.0 | `required-version` in `pyproject.toml`, and what CI installs |
| zizmor | 1.33.1 | CI workflow check |
| gitleaks | 8.30.1 | CI secret scan, checksum-verified |
| Python | 3.12, 3.13, 3.14 | CI matrix; `requires-python = ">=3.12"` |
| Repository | commit `e6f3913` | What every quoted file and the table above describe |

The exact dependency tree, transitive packages included, is in [`uv.lock`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/e6f3913dac397cdd60e854ca29c167cf1b054f4f/uv.lock), and `uv sync --frozen` installs exactly that.

## The pyproject.toml this post was written against

This is the repository's [`pyproject.toml`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/blob/e6f3913dac397cdd60e854ca29c167cf1b054f4f/pyproject.toml) exactly as it is at commit [`e6f3913`](https://github.com/seanreed1111/claude-agent-sdk-walkthrough/tree/e6f3913dac397cdd60e854ca29c167cf1b054f4f), on `part-5-validation`. Every dependency is pinned with `==`.

```toml
[project]
name = "claude-agent-sdk-walkthrough"
version = "0.1.0"
description = "A dependency audit agent built step by step with the Claude Agent SDK for Python."
readme = "README.md"
license = "MIT"
license-files = ["LICENSE"]
requires-python = ">=3.12"
dependencies = [
    "claude-agent-sdk==0.2.200",
    "anyio==4.16.0",
    "httpx2==2.18.1",
    "mcp==2.4.0",
    "pydantic==2.14.4",
    "pydantic-settings==2.16.4",
]

[project.scripts]
dep-doctor = "dep_doctor.cli:main"
osv-mcp = "osv_mcp.__main__:main"

[dependency-groups]
dev = [
    "jsonschema==4.26.0",
    "mypy==2.5.0",
    "pytest==9.2.0",
    "ruff==0.17.8",
]

[build-system]
requires = ["uv_build>=0.14.0,<0.15"]
build-backend = "uv_build"

[tool.uv]
required-version = "==0.14.0"

[tool.uv.build-backend]
module-name = ["dep_doctor", "osv_mcp"]

[tool.ruff]
line-length = 100
target-version = "py312"

[tool.ruff.lint]
select = ["E", "F", "W", "I", "UP", "B", "ASYNC", "SIM", "RUF", "TID"]

[tool.ruff.lint.flake8-tidy-imports.banned-api]
"os.environ".msg = "Read config through dep_doctor.config.Settings, built once in cli.main()."
"os.environb".msg = "Read config through dep_doctor.config.Settings, built once in cli.main()."
"os.getenv".msg = "Read config through dep_doctor.config.Settings, built once in cli.main()."
"os.getenvb".msg = "Read config through dep_doctor.config.Settings, built once in cli.main()."
"os.putenv".msg = "Never write the process environment; pass values through ClaudeAgentOptions."
"os.unsetenv".msg = "Never write the process environment; pass values through ClaudeAgentOptions."

[tool.mypy]
strict = true
python_version = "3.12"
files = ["src", "tests"]
plugins = ["pydantic.mypy"]

[[tool.mypy.overrides]]
module = "tests.*"
disallow_untyped_defs = false
disallow_incomplete_defs = false

[[tool.mypy.overrides]]
module = ["jsonschema", "jsonschema.*"]
ignore_missing_imports = true

[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = "-ra --strict-markers"
markers = ["live: calls the real Claude API (costs money); opt in with DEP_DOCTOR_TESTS_USE_LIVE_API=true"]
```
