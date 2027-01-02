# Choose a repo for mutation testing

A small script that shows Python developers which files of a project make the most decisions, so that they can aim mutation testing where it pays off.

## Why this exists

Mutation testing checks the tests themselves. It breaks a program on purpose, in hundreds of small ways, and reports which mistakes the tests didn't notice. It is thorough, and that makes it slow and wordy. On the wrong code you wait a long time for a list that nobody acts on.

So the first step is choosing. This folder holds the script I used to narrow 17 of my own repositories down to three files, and the full results of the run that followed. The whole story is in [the blog post](https://seanreed1111.github.io/blog/choose-a-repo-for-mutation-testing/).

## Tech stack at a glance

| Tool | Version | Why |
|---|---|---|
| Python | 3.13 | Its own `ast` module reads the code. Nothing that is scanned ever runs |
| pydantic, pydantic-settings | 2.14.4, 2.16.4 | The result of a scan, and the command line |
| pytest | 9.2.0 | The script's own tests |
| Ruff, ty | 0.17.8, 1.5.0 | Lint, format and type checks |
| mutmut | 3.10.0 | The mutation testing itself. It is installed in the project under test, not here |
| uv | 0.11.32 | Installs the exact versions in `uv.lock` |

## How it works

`where-to-look` counts three things in every file: comparisons, every `and` and `or`, and conditions that are neither. It also shows how many of them sit in decorated functions, which mutmut leaves alone, how many test files import the file, and which databases, networks or models it imports.

- **A 0 under "test files" means: open the tests.** A test that loads the file by its path, or starts it as a program, doesn't show. A test file is one in a folder called `test` or `tests`, or one named `test_*.py`.
- **Only the file's own imports show in brackets.** If it reaches Docker through a helper, you won't see that.
- **Scan each project by itself** when a repository holds several with the same package names. Otherwise their test files are added up.

It can't tell what a mistake would cost, or how the tests work inside. Those questions are for you, and the post has a checklist for them.

| Path | What it is |
|---|---|
| `src/where_to_look/` | The script |
| `get-the-repos.sh`, `the-repos.txt` | Clone the 17 repositories at the commits that were scanned |
| `sample-output.txt` | What the script prints for them |
| `review-bot-run/` | The mutmut settings for the repo I chose, what the tests missed at each stage, and how I sorted it |

## Set up and run

You need [uv](https://docs.astral.sh/uv/) and Git. On Windows, use WSL. From this folder:

```bash
uv sync
uv run where-to-look ~/code/my-project            # your own
./get-the-repos.sh && uv run where-to-look repos/*  # the 17 from the post
```

`--top 10` shows more files for each project. The default is 5.

## Testing

`uv run pytest` takes less than a second. The site's build doesn't run it.

## License

[MIT](LICENSE)
