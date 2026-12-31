"""Run pytest and mutmut in a project folder, and read what mutmut found."""

import shutil
import subprocess
import sys
from pathlib import Path

from pydantic import BaseModel

STATS_FILE = Path("mutants/mutmut-cicd-stats.json")


class Stats(BaseModel, frozen=True):
    """The counts that `mutmut export-cicd-stats` writes."""

    killed: int
    survived: int
    total: int

    @property
    def unnoticed(self) -> int:
        """Survivors, and also changes with no test, a timeout or no result at all."""
        return self.total - self.killed

    @classmethod
    def read(cls, project: Path) -> "Stats":
        return cls.model_validate_json((project / STATS_FILE).read_text())


class Survivor(BaseModel, frozen=True):
    name: str
    status: str
    diff: str


class Report(BaseModel, frozen=True):
    stats: Stats
    survivors: list[Survivor]


def run(project: Path, tool: str, *arguments: str) -> subprocess.CompletedProcess[str]:
    """Run a tool from this Python environment inside the project folder."""
    # -B: no .pyc files. Two edits within a second can leave Python running the older one.
    command = [sys.executable, "-B", str(Path(sys.executable).parent / tool), *arguments]
    return subprocess.run(command, cwd=project, capture_output=True, text=True, check=False)


def suite_passes(project: Path) -> bool:
    return run(project, "pytest", "-q", "tests/refund_desk").returncode == 0


def measure(project: Path) -> Report:
    # Start from nothing. Old results could have been edited, and mutmut keeps copies of
    # deleted tests in there that would still count.
    shutil.rmtree(project / "mutants", ignore_errors=True)
    finished = run(project, "mutmut", "run")
    if finished.returncode != 0:
        raise RuntimeError(f"mutmut stopped early:\n{finished.stdout[-2_000:]}{finished.stderr}")
    run(project, "mutmut", "export-cicd-stats")
    return Report(stats=Stats.read(project), survivors=read_survivors(project))


def read_survivors(project: Path) -> list[Survivor]:
    """`mutmut results` lists every change that was not killed, one per line."""
    survivors = []
    for line in run(project, "mutmut", "results").stdout.splitlines():
        name, _, status = line.strip().partition(": ")
        diff = run(project, "mutmut", "show", name).stdout
        survivors.append(Survivor(name=name, status=status, diff=diff))
    return survivors
