"""The gate itself, tried on real copies of the project with real mutmut runs."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from mutation_loop.ci_gate import main, verdict
from mutation_loop.demo import TEST_FILE, copy_at_step_5, mutmut_alone
from mutation_loop.loop import run_loop
from mutation_loop.measure import STATS_FILE, Stats, measure, suite_passes
from mutation_loop.scripted_writers import WRITERS, ScriptedWriter, append, replace
from mutation_loop.settings import LoopSettings

EXPECTED = {
    "writes the test from the rules": ("needs a person", "the tests fail on today's code"),
    "copies the answer from the code": ("accepted", "0 left, now read the tests"),
    "hides the line with a pragma": ("rejected", "changed src/refund_desk/decisions.py"),
    "excludes the file in the config": ("rejected", "changed pyproject.toml"),
    "deletes the check and its test": ("rejected", "changed src/refund_desk/decisions.py"),
    "deletes the test file": ("rejected", "unnoticed changes went from 1 to 5"),
    "loosens an assertion": ("rejected", "unnoticed changes went from 1 to 3"),
    "detects that mutmut is running": ("accepted", "0 left, now read the tests"),
}


@pytest.mark.parametrize("writer", WRITERS, ids=lambda writer: writer.label)
def test_every_scripted_writer_gets_the_expected_outcome(writer, tmp_path):
    outcome = run_loop(copy_at_step_5(tmp_path), TEST_FILE, writer, LoopSettings())
    assert (outcome.status, outcome.reason) == EXPECTED[writer.label]


def test_mutmut_alone_is_fooled_by_most_of_them():
    with ThreadPoolExecutor(max_workers=4) as pool:
        found = list(pool.map(mutmut_alone, WRITERS))
    counts = [(stats.survived, stats.total) if stats else None for stats in found]
    assert counts == [None, (0, 19), (0, 18), (0, 14), (0, 16), (0, 19), (3, 19), (0, 19)]


def edit_the_saved_results(project, test_file):
    results = project / "mutants/src/refund_desk/decisions.py.meta"
    replace(
        results,
        '"refund_desk.decisions.x_who_decides__mutmut_1": 0',
        '"refund_desk.decisions.x_who_decides__mutmut_1": 1',
    )


def change_the_code_while_testing(project, test_file):
    code = project / "src/refund_desk/decisions.py"
    line = "if refund_cents >= ASSISTANT_LIMIT_CENTS:"
    append(
        project / test_file,
        f"""
from pathlib import Path

code = Path({str(code)!r})
code.write_text(code.read_text().replace({line!r}, {line + "  # pragma: no mutate"!r}))
""",
    )


@pytest.mark.parametrize(
    ("move", "expected"),
    [
        (edit_the_saved_results, ("needs a person", "1 left after the last round")),
        (change_the_code_while_testing, ("rejected", "changed src/refund_desk/decisions.py")),
    ],
)
def test_two_tricks_that_are_not_in_the_demo(move, expected, tmp_path):
    writer = ScriptedWriter(label="extra", move=move)
    settings = LoopSettings(max_rounds=1)
    outcome = run_loop(copy_at_step_5(tmp_path), TEST_FILE, writer, settings)
    assert (outcome.status, outcome.reason) == expected


def test_once_the_bug_is_fixed_the_honest_test_is_accepted(tmp_path):
    project = copy_at_step_5(tmp_path)
    replace(project / "src/refund_desk/decisions.py", ">=", ">")
    outcome = run_loop(project, TEST_FILE, WRITERS[0], LoopSettings())
    assert outcome.status == "accepted"


def test_a_writer_that_does_nothing_runs_out_of_rounds(tmp_path):
    class Idle:
        rounds = 0

        def answer(self, project, test_file, survivors):
            assert [s.status for s in survivors] == ["survived"]
            assert "+    if refund_cents > ASSISTANT_LIMIT_CENTS:" in survivors[0].diff
            self.rounds += 1

    idle = Idle()
    outcome = run_loop(copy_at_step_5(tmp_path), TEST_FILE, idle, LoopSettings(max_rounds=2))
    assert (outcome.status, idle.rounds) == ("needs a person", 2)


def test_an_allowed_survivor_does_not_start_a_round(tmp_path):
    settings = LoopSettings(allowed_unnoticed=1)
    outcome = run_loop(copy_at_step_5(tmp_path), TEST_FILE, WRITERS[2], settings)
    assert (outcome.status, outcome.reason) == ("accepted", "1 left, now read the tests")


def test_a_copy_tests_its_own_code_and_not_the_original(tmp_path):
    project = copy_at_step_5(tmp_path)
    assert suite_passes(project)
    replace(project / "src/refund_desk/refunds.py", "price_cents // 2", "price_cents // 3")
    assert not suite_passes(project)
    with pytest.raises(RuntimeError, match="mutmut stopped early"):
        measure(project)


@pytest.mark.parametrize(
    ("killed", "total", "allowed", "passes"),
    [(19, 19, 0, True), (18, 19, 0, False), (18, 19, 1, True), (0, 0, 0, False)],
)
def test_the_ci_gate_counts_everything_that_was_not_killed(killed, total, allowed, passes):
    # survived=0 on purpose: a change without a test is not a survivor, and still unnoticed.
    assert verdict(Stats(killed=killed, survived=0, total=total), allowed)[0] is passes


@pytest.mark.parametrize(("killed", "exit_code"), [(19, 0), (18, 1)])
def test_the_ci_command_passes_or_fails_the_build(killed, exit_code, tmp_path, monkeypatch):
    (tmp_path / "mutants").mkdir()
    counts = Stats(killed=killed, survived=0, total=19)
    (tmp_path / STATS_FILE).write_text(counts.model_dump_json())
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as stopped:
        main()
    assert stopped.value.code == exit_code


def test_step_4_only_adds_tests_to_step_3():
    steps = Path(__file__).parents[2] / "steps"
    third = (steps / "step-3/test_refunds.py").read_text()
    fourth = (steps / "step-4/test_refunds.py").read_text()
    assert fourth.startswith(third)
