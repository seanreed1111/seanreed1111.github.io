"""The loop: hand the survivors to an agent, check what it did, measure again."""

import hashlib
from pathlib import Path
from typing import Literal, Protocol

from pydantic import BaseModel

from mutation_loop.measure import Report, Survivor, measure, suite_passes
from mutation_loop.settings import LoopSettings

IGNORED_FOLDERS = {".venv", "mutants", "__pycache__", ".pytest_cache", ".ruff_cache"}


class Writer(Protocol):
    """Whoever answers the survivors: a coding agent, or here a script that plays one."""

    def answer(self, project: Path, test_file: Path, survivors: list[Survivor]) -> None:
        """Change test_file, and nothing else, so that these survivors are noticed."""
        ...


class Outcome(BaseModel, frozen=True):
    status: Literal["accepted", "rejected", "needs a person"]
    reason: str


def fingerprints(project: Path) -> dict[Path, str]:
    """A hash of every file, so that any change shows."""
    files = (path for path in project.rglob("*") if path.is_file())
    relative = ((path, path.relative_to(project)) for path in files)
    return {
        name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path, name in relative
        if not IGNORED_FOLDERS & set(name.parts)
    }


def changed_files(before: dict[Path, str], after: dict[Path, str]) -> set[Path]:
    return {name for name in before.keys() | after.keys() if before.get(name) != after.get(name)}


def run_loop(project: Path, test_file: Path, writer: Writer, settings: LoopSettings) -> Outcome:
    before = fingerprints(project)
    report: Report = measure(project)
    for _ in range(settings.max_rounds):
        unnoticed = report.stats.unnoticed
        if unnoticed <= settings.allowed_unnoticed:
            break
        writer.answer(project, test_file, report.survivors)

        tests_pass = suite_passes(project)
        if tests_pass:
            report = measure(project)
        # Compared last, because a test can also change files while it runs.
        if off_limits := changed_files(before, fingerprints(project)) - {test_file}:
            names = ", ".join(sorted(map(str, off_limits)))
            return Outcome(status="rejected", reason=f"changed {names}")
        if not tests_pass:
            return Outcome(status="needs a person", reason="the tests fail on today's code")
        if report.stats.unnoticed > unnoticed:
            reason = f"unnoticed changes went from {unnoticed} to {report.stats.unnoticed}"
            return Outcome(status="rejected", reason=reason)
    left = report.stats.unnoticed
    if left <= settings.allowed_unnoticed:
        return Outcome(status="accepted", reason=f"{left} left, now read the tests")
    return Outcome(status="needs a person", reason=f"{left} left after the last round")
