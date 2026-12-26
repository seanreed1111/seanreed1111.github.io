---
title: "Writing Claude Code skills that a weak coding agent can follow"
description: How I rewrote a plugin's Claude Code skills so smaller, cheaper models follow them too, shown on one dependency-upgrade skill written first for a strong model and then for a weak one.
pubDate: 2026-12-22
isDateHidden: true
topic: claude-code-tooling
tags: [claude-code, agents]
---

A Claude Code skill is a written procedure that an AI coding assistant loads when a task calls for it, such as setting up a Python project. I keep a public plugin of these skills for Python developers, and I wanted them to work for smaller, cheaper models as well as the most capable ones.

Small models get written procedures wrong in predictable ways. They skip instructions once there are many, follow the top of a page better than the bottom, and guess wherever a step leaves a choice open. A skill that a top model reads correctly can lead a small one to install a version it half remembers, or to report that checks passed when it never ran them.

So I wrote guidelines for skills that hold up under those failures, reworked the plugin’s skills to follow them, and added an automated check that keeps them that way. The running example is one skill, a dependency upgrade, written first for a strong model, then for a weak one. Everything is in the [public repository](https://github.com/seanreed1111/claude-plugins-for-python-devs), including a harness for testing skills on a small model. Those tests haven’t been run yet, so I claim no results from them.

## Why small models get skills wrong

Two of those failures are measured, and so is one fix:

- **It drops instructions as their number grows.** In the IFScale benchmark, claude-3.5-haiku followed 98% of 10 instructions, 78% of 50 and 43.4% of 100, while the best frontier models stayed near 98% at 100 ([arXiv 2507.11538](https://arxiv.org/html/2507.11538v1)).
- **It follows the top of a file best.** The same study found that earlier instructions are followed more reliably than later ones, and that the main failure under load is omission: the instruction is simply skipped.
- **Structure helps a weak model most.** At 20 stacked instructions, GPT-5-mini complied 20.1% of the time. Rewriting the same rules as one grouped, numbered checklist raised its compliance by 11.0 points on average across 8 to 20 stacked instructions, and made no clear difference for a strong model ([arXiv 2608.02639](https://arxiv.org/pdf/2608.02639)).

Anthropic’s own skill-authoring advice points the same way: test a skill with Haiku as well as Sonnet and Opus, and ask whether it gives the weakest model enough guidance ([best practices](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices)). Every rule below answers one of the three failures: too many instructions, steps placed too far down, or a choice left open.

## The running example: a skill written for a strong model

The example skill upgrades one dependency in a project managed with uv, Astral’s Python package manager (uv 0.11.32, the version the repository’s CI pins). Here are the frontmatter, process and notes of the version I would hand a strong model:

```markdown
---
name: dependency-upgrade
description: Helps upgrade Python dependencies safely in uv projects.
---

## Process

Look at what the project pins and work out the target version. Check the changelog
for breaking changes and adjust the code as needed. Update the lock with uv, run the
tests and linters, and fix whatever breaks. If the upgrade turns out to be too big,
it's fine to back out and recommend a plan instead.

## Notes

- Keep the change focused.
- Python version constraints can block an upgrade.
- Use your judgment on whether a major version is worth it.
```

The full skill adds a title and a two-sentence opening, a Background section and a closing line, “When you’re done, summarize what changed.” It is in the [guidelines’ worked example](https://github.com/seanreed1111/claude-plugins-for-python-devs/blob/c063a3fa90db124b8ab0ad23d24d8b35d46a8962/docs/writing-skills-for-weak-agents.md#L537-L566). A strong model fills every gap correctly: it runs `uv lock --upgrade-package`, looks up the latest version, asks before a major jump and quotes its test run. A weak model fills the same gaps with guesses.

## Where a weak model goes wrong, section by section

Each section of that skill fails in its own way:

- **The description.** The user says “bump httpx2 to the latest” and the skill never loads. “Helps upgrade Python dependencies” has none of the user’s words (bump, update, latest) and no boundary, so it also loads for “add a dependency”.
- **The background.** The two rules that matter, “move the lock, not the range” and “one package at a time”, sit in prose above any step and say what to want, not what to run. That is the part a weak model skims, so it edits `pyproject.toml` by hand or upgrades several packages at once.
- **The process.** Six actions in two sentences, with no numbers, commands or limits. The model picks a version it remembers from training, runs `uv lock --upgrade` (which moves every package), “adjusts the code” across many files and turns a failing test green by editing the test.
- **The notes.** “Use your judgment” hands the riskiest decision, a major-version jump, to the model least able to make it. “Constraints can block an upgrade” names a problem with no action, so when the resolver fails the model loosens other packages’ ranges until something resolves.
- **The ending.** “Summarize what changed” asks for a story, not proof. The model reports “upgraded and tests pass” without having run them.

The rewrite fixes these one at a time.

## Fix 1: a description that matches the user’s words

The description is the only part of a skill the agent sees before the skill loads, so it has to carry the exact words of the situations the skill is for. A weak model doesn’t reason about whether a skill might help; it matches words.

```yaml
description: Use when the user asks to upgrade, update or bump one Python package in a uv project ("bump httpx2", "move pydantic-settings to the latest", "upgrade to 3.x"), or when `uv tree --outdated` shows `(latest: ...)` beside a package. Moves one package to a version taken from uv's own output, runs the project's checks, and stops for the user before a major-version jump. Not for adding a new dependency (`uv add`, as in python-project-setup) or upgrading every package at once.
```

It leads with “Use when”, names the user’s own words and the output an agent would see, says what the skill does in one sentence and ends with what it is not for, so two skills don’t both load. Anthropic caps a description at 1,024 characters, and Claude Code’s skill listing cuts `description` plus `when_to_use` at 1,536 ([Claude Code skills docs](https://code.claude.com/docs/en/skills)), so the main trigger goes in the first sentence.

## Fix 2: the whole procedure on the first screen

A weak model follows the top of a file best, so the skill opens with a Quick path: four to eight numbered steps, each pointing to the section with the detail, and a **Done when** line that names commands, not a feeling.

```markdown
## Quick path

1. Read the project (section 0).
2. Find the current and latest versions (section 1).
3. Ask the user and wait for a yes if it's a major-version jump (section 2).
4. Move the lock to the target version (section 3).
5. Run the checks; on a failure, fix once or undo and stop (section 4).
6. Report with each check's output (section 5).

**Done when:** `uv tree --depth 1` shows the new version, `uv lock --check` exits 0,
and the project's tests, `ruff check` and `ty check` pass.
```

The background facts didn’t disappear. Each one became the step that uses it: “move the lock, not the range” is now section 3’s two exact commands. A working rule drawn from the two studies above is to keep the Quick path and the steps it points to under about 20 instructions; history and options go further down or out to a reference file.

## Fix 3: every branch written down, every dead end a stop

A weak model that meets an unwritten branch guesses, and one that meets an unwritten dead end tries something else, often something worse. So each step is one action, each branch matches literal output and names where to go, and each dead end is a stop that says what to report. Here is section 1:

```bash
uv tree --outdated --depth 1
```

```markdown
- The package shows `(latest: ...)`: the target is that version, unless the user named one.
- It shows no `(latest: ...)`: it is current. Stop and report the line.
- It isn't listed: it isn't a direct dependency. Stop and ask the user which package they meant.

Never pick a version from memory. The target is the one the user named or the one this command printed.
```

The model now compares strings instead of interpreting. The major-version decision stops being judgment: if the first number changes (2.18.1 to 3.0.0), or the second number of a 0.x package, the skill asks the user and waits for a yes. The whole flow looks like this:

```mermaid
flowchart TB
    accTitle: The revised dependency-upgrade skill
    accDescr: Each decision matches uv's output or the user's answer; every way out other than the report is a stop that says what happened.
    s0["0. Read the project"] --> s1["1. Run uv tree --outdated"]
    s1 --> q1{"Newer version<br/>listed?"}
    q1 -->|no| stop["Stop and report<br/>what uv printed"]
    q1 -->|yes| q2{"Major-version<br/>jump?"}
    q2 -->|no| s3["3. Move the lock"]
    q2 -->|yes| ask{"Ask the user:<br/>upgrade?"}
    ask -->|yes| s3
    ask -->|no| stop
    s3 --> q3{"Resolves?"}
    q3 -->|no| stop
    q3 -->|yes| s4["4. Run tests,<br/>ruff and ty"]
    s4 --> q4{"All pass?"}
    q4 -->|yes| s5["5. Report with<br/>each check's output"]
    q4 -->|no| fix["One fix in the code<br/>that calls the package"]
    fix --> q5{"Passes now?"}
    q5 -->|yes| s5
    q5 -->|no| undo["Undo and stop:<br/>report the failure"]
```

The model never decides alone whether to take a major version, and every way out that isn’t the report is a stop. A resolver failure is one of those stops: the skill says to report the resolver’s message and “don’t change any other package’s specifier to make it fit”.

## Fix 4: a check after every step, and “couldn’t run” is not “passed”

After every step that changes something, the skill names a command whose output proves the step worked. A weak model’s most common false report is “done” with nothing behind it; a check turns “I think it worked” into output it can quote. Section 4 shows the pattern:

```markdown
- All pass: go to section 5.
- One fails: read the failure and the package's changelog entry for the target version.
  Make one fix, in the code that calls this package only, and rerun the failing command.
- It still fails: undo with `git restore pyproject.toml uv.lock <files you changed>`
  then `uv sync`, and stop. Report the command, its last 20 lines and the changelog
  line you followed.

Never make a check pass by editing or skipping a test, adding `noqa` or `type: ignore`,
or loosening the ruff, ty or pytest settings.
```

Three rules do the work. The fix loop is bounded: one retry, then undo and stop. A check can’t be passed by weakening it. And the report quotes each check’s last line, with a plain sentence that “a check you couldn’t run is not passed”, because a weak model fills a missing result with the one it hoped for. The [revised skill in full](https://github.com/seanreed1111/claude-plugins-for-python-devs/blob/c063a3fa90db124b8ab0ad23d24d8b35d46a8962/docs/writing-skills-for-weak-agents.md#L606-L713) has about five times as many words as the original, and the whole procedure is still on the first screen.

## Fix 5: move what must always happen out of prose

Prose is advice a model can drop. When a rule must hold every time, the guidelines move it down a ladder until something other than the model’s memory enforces it:

```mermaid
flowchart TB
    accTitle: Four places a rule can live
    accDescr: From advice to enforcement - a prose rule, an exact command with a check, a script, and a hook - each rung less dependent on the agent remembering.
    r1["Prose rule in SKILL.md:<br/>may be skipped under load"] -->|"pin the command"| r2["Exact command with a check:<br/>output matched to a string"]
    r2 -->|"wrap the sequence"| r3["Script the skill runs:<br/>one call, a fixed report"]
    r3 -->|"attach it to an event"| r4["Hook on a Claude Code event:<br/>runs whatever the agent does"]
```

Each rung down costs flexibility and buys certainty, so a rule goes on the highest rung that still makes it happen. The plugin uses all four. A hook runs ruff, ty and the module’s tests after every Python edit ([`hooks/gate.py`](https://github.com/seanreed1111/claude-plugins-for-python-devs/blob/c063a3fa90db124b8ab0ad23d24d8b35d46a8962/hooks/gate.py#L448)). Another blocks the agent from stopping, once, until a separate reviewer agent has looked at the changed Python; it reads Claude Code’s `stop_hook_active` flag so it can never trap the agent in a loop ([`hooks/gate.py`](https://github.com/seanreed1111/claude-plugins-for-python-devs/blob/c063a3fa90db124b8ab0ad23d24d8b35d46a8962/hooks/gate.py#L768)). The blog-post checker exits with code 2 from its hook, which sends the problem back to Claude in the same turn ([`check_post.py`](https://github.com/seanreed1111/claude-plugins-for-python-devs/blob/c063a3fa90db124b8ab0ad23d24d8b35d46a8962/plugins/dev-blog/scripts/check_post.py#L465)).

There is a budget, too. The plugin’s standing rules go into every session through a hook, and Claude Code caps text added that way at 10,000 characters. They use about 8,130, so a rule only one skill needs belongs in that skill, where it loads only when the skill does.

## Keeping the skills in shape

Guidelines drift unless something checks them, so the repository applies Fix 5 to itself. A standard-library test, [`tests/test_skill_shape.py`](https://github.com/seanreed1111/claude-plugins-for-python-devs/blob/c063a3fa90db124b8ab0ad23d24d8b35d46a8962/tests/test_skill_shape.py), runs in CI and checks what a script can decide: every description starts with “Use when” or “Use before” and stays under 1,024 characters, every skill over 135 lines has a Quick path in its first 40 lines and a **Done when** line, bodies stay under 500 lines, and every `references/` or `templates/` file a skill names exists. When it was added it failed five skills, and the same change brought all five into shape. One skill, copied from another repository, keeps its own layout and is named in the test as the only exemption. Judgment calls, such as whether a check really proves the effect, stay on a pre-ship checklist in the guidelines.

The real test is a run with a small model. The repository has an [eval harness](https://github.com/seanreed1111/claude-plugins-for-python-devs/blob/c063a3fa90db124b8ab0ad23d24d8b35d46a8962/evals/README.md): nine realistic requests for the three skills a weak agent is most likely to be handed, run on Claude Haiku through Claude Code’s `haiku` model alias (the runner was checked against Claude Code 2.1.355), once with the plugin and once without as a baseline. Each run works in a scratch copy of its fixture (a small uv project, or an empty folder for the new-project request), is capped at $0.50 by default, and writes a grading sheet listing the behaviours a good run shows. Nothing runs without an explicit `--confirm-paid-run` flag. The evals have not been run yet; when they are, the rule is to fix the skill, not the eval.

## Dos and don’ts

- ✅ Start from the smallest skill that works, test it with a weak model, and add only what the test run shows is missing.
- ✅ Put the user’s words and a literal error message in the description’s first sentence.
- ✅ Put a Quick path of four to eight numbered steps and a **Done when** line on the first screen.
- ✅ Write every branch with its literal output and its destination, and every dead end as a stop with a report.
- ✅ End every step that changes something with a check whose output proves the effect.
- ✅ Write “ask the user and wait for a yes” before anything that can’t be undone or changes what the user owns.
- ✅ Pin tool versions in a table, and take a target version from a command, never from memory.
- ✅ Move a must-always-happen rule into a hook, and a fragile sequence into a script with a fixed report.
- ❌ Don’t put background, history or alternatives above the first step.
- ❌ Don’t write “make sure”, “as needed” or “use your judgment” where one right answer exists; write the answer.
- ❌ Don’t let a check be passed by weakening it: no new skips, blanket `noqa` or loosened config.
- ❌ Don’t let “couldn’t run” become “passed”.
- ❌ Don’t leave a fact for the agent to fill in; write “never invent” and a fixed marker such as `[unknown: ask the user]`.
- ❌ Don’t write a hook that can block forever.

## Versions and sources

Tools named in this post: Claude Code 2.1.355, uv 0.11.32, ruff 0.17.7, ty 1.5.0 and pytest 9.2.0. The full guidelines, with a skill template and a pre-ship checklist, are in the repository as [`docs/writing-skills-for-weak-agents.md`](https://github.com/seanreed1111/claude-plugins-for-python-devs/blob/c063a3fa90db124b8ab0ad23d24d8b35d46a8962/docs/writing-skills-for-weak-agents.md).

- [Skill authoring best practices](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices), Anthropic.
- [Extend Claude with skills](https://code.claude.com/docs/en/skills) and [Automate actions with hooks](https://code.claude.com/docs/en/hooks-guide), Claude Code docs.
- [How Many Instructions Can LLMs Follow at Once? (IFScale)](https://arxiv.org/html/2507.11538v1), arXiv 2507.11538.
- [Instruction Stacking Collapse](https://arxiv.org/pdf/2608.02639), arXiv 2608.02639.
