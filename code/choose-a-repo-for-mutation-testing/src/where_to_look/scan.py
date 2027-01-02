"""Count the decisions in each file of a project, without running any of its code.

A decision is a comparison, an ``and`` or ``or``, or a condition that is neither, as in
``if is_damaged``. That is where mutmut finds the changes that matter most: ``<`` for ``<=``,
``or`` for ``and``. The count says where to look. It can't say what a mistake would cost.
"""

import ast
import sys
import warnings
from collections.abc import Iterator
from pathlib import Path

from pydantic import BaseModel

type Function = ast.FunctionDef | ast.AsyncFunctionDef

# Imports that suggest that a test needs more than Python: a database, a network, a model.
OUTSIDE = frozenset(
    {
        "aiohttp",
        "anthropic",
        "asyncpg",
        "boto3",
        "chromadb",
        "claude_agent_sdk",
        "docker",
        "duckdb",
        "fastapi",
        "fastembed",
        "httpx",
        "httpx2",
        "langchain",
        "langfuse",
        "langgraph",
        "mcp",
        "openai",
        "psycopg",
        "psycopg_pool",
        "qdrant_client",
        "redis",
        "requests",
        "socket",
        "sqlalchemy",
        "sqlite3",
        "streamlit",
        "subprocess",
    }
)
SKIPPED_FOLDERS = frozenset({"build", "dist", "mutants", "node_modules", "site-packages", "venv"})
PLAIN_DECORATORS = frozenset({"staticmethod", "classmethod"})  # mutmut still changes these


class FileReport(BaseModel, frozen=True):
    path: Path
    decisions: int  # in functions that mutmut changes
    out_of_reach: int  # in functions with a decorator, which mutmut leaves alone
    test_files: int  # how many test files import this one
    talks_to: tuple[str, ...]


def scan(project: Path) -> list[FileReport]:
    """Every file with at least one decision, the most decisions first."""
    code: dict[Path, ast.Module] = {}
    tests: list[set[str]] = []
    for path in _python_files(project):
        tree = _parse(project / path)
        if tree is None:
            continue
        if _is_test(path):
            tests.append(imported_names(tree))
        else:
            code[path] = tree
    reports = []
    for path, tree in code.items():
        reached, skipped = count_decisions(tree)
        if reached + skipped == 0:
            continue
        names = _names_of(path)
        reports.append(
            FileReport(
                path=path,
                decisions=reached,
                out_of_reach=skipped,
                test_files=sum(not names.isdisjoint(imports) for imports in tests),
                talks_to=_talks_to(tree),
            )
        )
    return sorted(reports, key=lambda report: (-report.decisions, str(report.path)))


def count_decisions(tree: ast.Module) -> tuple[int, int]:
    """Those in functions that mutmut changes, and those in functions that it leaves alone."""
    reached = skipped = 0
    for function in _functions(tree.body):
        if _is_left_alone(function):
            skipped += _decisions_in(function)
        else:
            reached += _decisions_in(function)
    return reached, skipped


def imported_names(tree: ast.Module) -> set[str]:
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module)
            names.update(f"{node.module}.{alias.name}" for alias in node.names)
    return names


def _talks_to(tree: ast.Module) -> tuple[str, ...]:
    packages = {name.partition(".")[0] for name in imported_names(tree)}
    return tuple(sorted(packages & OUTSIDE))


def _decisions_in(function: Function) -> int:
    total = 0
    for node in ast.walk(function):
        if isinstance(node, ast.Compare):
            total += len(node.ops)
        elif isinstance(node, ast.BoolOp):
            total += len(node.values) - 1
        elif isinstance(node, ast.If | ast.IfExp | ast.While):
            total += not isinstance(node.test, ast.Compare | ast.BoolOp)
    return total


def _functions(body: list[ast.stmt]) -> Iterator[Function]:
    """Functions and methods. One inside another counts as part of the outer one."""
    for node in body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            yield node
        elif isinstance(node, ast.ClassDef):
            yield from _functions(node.body)


def _is_left_alone(function: Function) -> bool:
    match function.decorator_list:
        case []:
            return False
        case [ast.Name(id=name)]:
            return name not in PLAIN_DECORATORS
        case _:
            return True


def _python_files(project: Path) -> Iterator[Path]:
    """Relative to the project, so that the folder it lives in doesn't count."""
    for path in sorted(project.rglob("*.py")):
        inside = path.relative_to(project)
        if not any(part in SKIPPED_FOLDERS or part.startswith(".") for part in inside.parts):
            yield inside


def _is_test(path: Path) -> bool:
    return bool({"test", "tests"} & set(path.parts)) or path.name.startswith(("test_", "conftest"))


def _names_of(path: Path) -> set[str]:
    """Every name that a test could import this file by.

    Which one works depends on the project's settings, so ``src/shop/rules.py`` counts as
    ``src.shop.rules``, ``shop.rules`` and ``rules``.
    """
    parts = path.with_suffix("").parts
    if parts[-1] == "__init__":
        parts = parts[:-1]
    names = {".".join(parts[start:]) for start in range(len(parts))}
    return names - sys.stdlib_module_names


def _parse(path: Path) -> ast.Module | None:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            return ast.parse(path.read_bytes())
        except (SyntaxError, ValueError):
            return None
