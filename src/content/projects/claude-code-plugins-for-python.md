---
title: Claude Code Plugins for Python
summary: Three free add-ons for Claude Code, an AI assistant that writes software. They check its work, show when a change makes code harder to maintain, and help write posts like the ones on this blog.
stack: [Claude Code, Python, MCP, GitHub Actions, Ruff, gitleaks]
repo: https://github.com/seanreed1111/claude-plugins-for-python-devs
order: 4
---

**In short:** these are three add-ons for Claude Code, an AI assistant that writes software. One checks the AI's work as it goes, and asks for a second review before it says that a job is done. One grades how easy the code is to maintain, and can tell whether a change made it worse. One helps to write and check blog posts about software.

**The problem it solves:** AI writes code quickly, and it also writes the automatic checks (called tests) that are meant to prove that the code works. Those tests can pass while the code is wrong. Code that's hard to change also builds up faster when a machine writes it, because each change looks fine on its own. And a team's standards have to be explained again in every project. Two of the add-ons build the standards and the checks into the assistant, so a person has less to remember each time. The third is for a different problem: explaining software in words that a non-developer can follow.

**Where it stands:** all three are public and free, and anyone who uses Claude Code can install them. Their own automated tests run on every change. What's missing is a measurement: the project doesn't have numbers yet on how much better the AI's code gets with them. The blog add-on is the newest and the least tried.

The rest of this page is the technical detail.

## What's in each one

| Plugin | What it does |
|---|---|
| **python-dev-toolkit** | 17 skills (written instructions that Claude loads when a task calls for them) for testing, project setup, web APIs, security checks in CI and more. Hooks run checks after each edit, and a separate reviewer looks for gaps in the code and its tests |
| **code-health** | Scores each Python file from 1 to 10, compares a change with the code before it, and finds the messy files that change most often. It runs on your computer and uploads no code itself. Claude sees the scores and the names of files and functions |
| **dev-blog** | Two writing skills, a reviewer that reads a draft as a hiring manager and as a developer, and a check each time a post is saved |

## How it works

A Claude Code plugin is a folder of files in a Git repository. This repo is also a *marketplace*, which is a list of plugins that Claude Code can install from.

- **Instructions aren't enough, so there are hooks.** A skill is text, and a model can skip text. [A hook](https://github.com/seanreed1111/claude-plugins-for-python-devs/blob/965290ae001a1cd16196c4bb73cf76fef973b8df/hooks/gate.py) is a program that Claude Code runs at a fixed moment. After each Python edit, the toolkit runs Ruff, ty and the tests named after that file, if they're installed, and gives any failure back to Claude.
- **Claude can't just stop.** When Claude has changed five or more lines of Python with its edit tools, the toolkit blocks the first attempt to finish and asks for a review. The reviewer starts with no memory of how the code was written, and looks for [14 gaps that a passing test run can hide](https://github.com/seanreed1111/claude-plugins-for-python-devs/blob/965290ae001a1cd16196c4bb73cf76fef973b8df/skills/ai-code-test-gaps/SKILL.md), such as a test that only checks a stand-in. Claude Code can still finish after that one block, so it's a strong reminder and not a wall.
- **Secrets are stopped before a commit.** When Claude runs `git commit`, gitleaks scans what would go in. If it finds a password or a key, the commit is refused. Without gitleaks installed, you're asked first.
- **Code health is a small local server.** It gives Claude four read-only tools through the Model Context Protocol (MCP), and the same analysis works from a terminal and in GitHub Actions. The idea of scoring files and finding hotspots comes from CodeScene, a commercial product. The thresholds are my own, and the scores aren't meant to match theirs.
- **It changes more than the checks.** The toolkit adds my own standing rules to every session, and it lets Claude use the Claude Docs, artifacts and code-health tools without asking, except to delete. Both can be switched off.

## What's tested, and what isn't yet

The hooks, the scanners and the code-health server have automated tests, and CI runs them on every change. The hook tests feed in sample input and mostly use stand-in tools, and no test starts a real Claude Code session. Three things aren't shown yet:

- **Whether the skills help a small model.** The repo has nine test requests for that, covering three of the 17 skills, to be run by hand with and without the plugin. They haven't been run.
- **The dev-blog plugin in real use.** Its checking script is tested. Its README says that its skills and its reviewer haven't been tried in a live Claude Code session.
- **Other languages.** The code checks cover Python. The toolkit also scans shell and PowerShell scripts for dangerous commands, and checks diagrams in Markdown files.

## Try it

In Claude Code, add the marketplace once, and then install the ones you want:

```text
/plugin marketplace add seanreed1111/claude-plugins-for-python-devs
/plugin install python-dev-toolkit@seanreed1111
/plugin install code-health@seanreed1111
/plugin install dev-blog@seanreed1111
```

The hooks in python-dev-toolkit and dev-blog need `python3`, version 3.11 or newer. code-health needs uv and Python 3.12 or newer. On Windows, run Claude Code inside WSL. The plugins carry no version number: you get the newest commit when you install or update.

## Read more

- [A Claude Code plugin that checks the Python it writes](/blog/python-dev-toolkit/)
- [A code health checker for Python that runs on your own machine](/blog/code-health/)
- [Build a Claude Code plugin with an MCP server, publish it, install it](/blog/claude-code-plugin-with-mcp-server-and-marketplace/)
- [Writing Claude Code skills that a weak coding agent can follow](/blog/writing-claude-code-skills-for-weak-coding-agents/)
