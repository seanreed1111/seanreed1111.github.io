"""`uv run mutation-gate`: fail the build when too many changes go unnoticed."""

import sys
from pathlib import Path

from mutation_loop.measure import Stats
from mutation_loop.settings import LoopSettings


def verdict(stats: Stats, allowed: int) -> tuple[bool, str]:
    counts = f"{stats.unnoticed} of {stats.total} changes went unnoticed, {allowed} allowed"
    if stats.total == 0:
        return False, "mutmut made no changes at all, so nothing was checked"
    return stats.unnoticed <= allowed, counts


def main() -> None:
    passed, message = verdict(Stats.read(Path.cwd()), LoopSettings().allowed_unnoticed)
    print(message)
    sys.exit(0 if passed else 1)
