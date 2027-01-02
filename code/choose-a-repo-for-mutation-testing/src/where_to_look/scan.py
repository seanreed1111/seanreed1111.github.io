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
    test_files: (
        int  # how many test files import this one. A test that loads it by path doesn't show
    )
    talks_to: tuple[str, ...]  # only what it imports itself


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
    counts = [_count(function, is_left_alone=False) for function in _functions(tree.body)]
    return sum(reached for reached, _ in counts), sum(skipped for _, skipped in counts)


def _count(node: ast.AST, *, is_left_alone: bool) -> tuple[int, int]:
    """A function with a decorator is left alone, and so is everything inside it."""
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        is_left_alone = is_left_alone or _has_a_decorator(node)
    own = _decisions_at(node)
    reached, skipped = (0, own) if is_left_alone else (own, 0)
    for child in ast.iter_child_nodes(node):
        more_reached, more_skipped = _count(child, is_left_alone=is_left_alone)
        reached += more_reached
        skipped += more_skipped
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


def _decisions_at(node: ast.AST) -> int:
    match node:
        case ast.Compare(ops=ops):
            return len(ops)
        case ast.BoolOp(values=values):
            return len(values) - 1
        case ast.If() | ast.IfExp() | ast.While() | ast.Assert():
            conditions = [node.test]
        case ast.comprehension(ifs=conditions):
            pass
        case ast.match_case(guard=ast.expr() as guard):
            conditions = [guard]
        case _:
            return 0
    # A comparison or an "and" inside the condition is counted when its own turn comes.
    return sum(not isinstance(condition, ast.Compare | ast.BoolOp) for condition in conditions)


def _functions(body: list[ast.stmt]) -> Iterator[Function]:
    """Functions, and the methods of classes. mutmut skips a class inside a class."""
    for node in body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            yield node
        elif isinstance(node, ast.ClassDef):
            for each in node.body:
                if isinstance(each, ast.FunctionDef | ast.AsyncFunctionDef):
                    yield each


def _has_a_decorator(function: Function) -> bool:
    """A lone @staticmethod or @classmethod doesn't count, because mutmut changes those."""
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
