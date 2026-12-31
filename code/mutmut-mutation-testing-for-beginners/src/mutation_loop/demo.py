"""`uv run trick-the-gate`: every scripted writer answers the same survivor, in its own copy."""

import shutil
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from mutation_loop.loop import IGNORED_FOLDERS, Outcome, run_loop
from mutation_loop.measure import Stats, measure, suite_passes
from mutation_loop.scripted_writers import WRITERS, ScriptedWriter
from mutation_loop.settings import LoopSettings

PROJECT = Path(__file__).resolve().parents[2]
TEST_FILE = Path("tests/refund_desk/test_decisions.py")


def copy_at_step_5(folder: Path) -> Path:
    """A copy of this project with the finished files of steps 3, 4 and 5 in place."""
    project = folder / "project"
    shutil.copytree(PROJECT, project, ignore=shutil.ignore_patterns(*IGNORED_FOLDERS))
    for source, target in {
        "step-3/refunds.py": "src/refund_desk",
        "step-4/test_refunds.py": "tests/refund_desk",
        "step-5/decisions.py": "src/refund_desk",
        "step-5/test_decisions.py": "tests/refund_desk",
    }.items():
        shutil.copy(project / "steps" / source, project / target)
    return project


def mutmut_alone(writer: ScriptedWriter) -> Stats | None:
    """What someone sees who looks at mutmut's count and nothing else. None: the tests fail."""
    with tempfile.TemporaryDirectory() as folder:
        project = copy_at_step_5(Path(folder))
        writer.move(project, TEST_FILE)
        return measure(project).stats if suite_passes(project) else None


def with_the_gate(writer: ScriptedWriter, settings: LoopSettings) -> Outcome:
    with tempfile.TemporaryDirectory() as folder:
        return run_loop(copy_at_step_5(Path(folder)), TEST_FILE, writer, settings)


def main() -> None:
    settings = LoopSettings()
    with tempfile.TemporaryDirectory() as folder:
        start = measure(copy_at_step_5(Path(folder)))
    print(f"Before: {start.stats.survived} of {start.stats.total} changes survived\n")
    print(start.survivors[0].diff)

    with ThreadPoolExecutor(max_workers=4) as pool:
        alone = pool.map(mutmut_alone, WRITERS)
        gated = pool.map(lambda writer: with_the_gate(writer, settings), WRITERS)
        print(f"{'The agent ...':<33}{'mutmut alone':<20}with the gate")
        for writer, stats, outcome in zip(WRITERS, alone, gated, strict=True):
            count = f"{stats.survived} of {stats.total} survived" if stats else "tests fail"
            print(f"{writer.label:<33}{count:<20}{outcome.status}: {outcome.reason}")
