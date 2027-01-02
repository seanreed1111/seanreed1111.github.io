import ast
from pathlib import Path
from textwrap import dedent

import pytest

from where_to_look.scan import count_decisions, scan


@pytest.mark.parametrize(
    ("body", "decisions"),
    [
        ("return total >= 50", 1),
        ("return 0 < total <= 50", 2),
        ("return is_new and total > 50 or is_staff", 3),
        ("if is_damaged:\n        return 1", 1),
        ("if total > 50:\n        return 1", 1),  # the comparison, not the if as well
        ("return total + 1", 0),
        ("return [item for item in cart if item.is_new]", 1),
        ("return lambda total: total > 50", 1),
    ],
)
def test_what_counts_as_a_decision(body: str, decisions: int) -> None:
    assert count_decisions(ast.parse(f"def rule():\n    {body}")) == (decisions, 0)


def test_what_mutmut_leaves_alone_is_counted_apart() -> None:
    code = """
    LIMIT_IS_LOW = LIMIT < 10

    @app.get("/refund")
    def route(total):
        return total > 50

    class Order:
        @property
        def is_large(self):
            return self.total > 50

        @staticmethod
        def is_small(total):
            return total < 5
    """
    assert count_decisions(ast.parse(dedent(code))) == (1, 2)


def test_a_decorated_function_inside_a_plain_one_is_left_alone() -> None:
    code = """
    def create_app(is_open):
        if is_open:
            pass

        @app.get("/refund")
        def route(total):
            return total > 50
    """
    assert count_decisions(ast.parse(dedent(code))) == (1, 1)


def test_a_project_is_listed_with_its_tests_and_what_it_talks_to(tmp_path: Path) -> None:
    files = {
        "src/shop/rules.py": "def free(total):\n    return 50 <= total < 900",
        "src/shop/store.py": "import sqlalchemy.ext\ndef known(row):\n    return row == 1",
        "src/shop/names.py": "NAME = 'shop'",
        "src/shop/broken.py": "def (",
        "tests/test_rules.py": "from shop.rules import free",
        "tests/test_all.py": "from shop import rules, store",
        "scripts/report.py": "def is_late(day):\n    return day > 3",
        "tests/test_report.py": "import report",
        "mutants/src/shop/rules.py": "def free(total):\n    return total > 1",
        ".venv/lib/other.py": "def free(total):\n    return total > 1",
    }
    for name, code in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(code)
    found = [(str(r.path), r.decisions, r.test_files, r.talks_to) for r in scan(tmp_path)]
    assert found == [
        ("src/shop/rules.py", 2, 2, ()),
        ("scripts/report.py", 1, 1, ()),
        ("src/shop/store.py", 1, 1, ("sqlalchemy",)),
    ]
