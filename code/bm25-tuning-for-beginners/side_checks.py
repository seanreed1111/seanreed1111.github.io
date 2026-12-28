"""The smaller figures in the post: tables, and the checks on whether the result can be trusted.

    PYTHONPATH=rag-over-sales-spreadsheets uv run side_checks.py
"""

import zlib
from collections import Counter

import numpy as np
from clinical_search import DEFAULT, GRID, Bm25Search, Scorer, Settings, likely_range, load_clinic
from spreadsheet_settings import WORKBOOK, build_chunks, math, parse_workbook, words

ODD_REPORT = "S0004-06142010000100015-1"
NO_LENGTH: Settings = (1.5, 0.0)


class WithoutReport:
    """A search that never returns one given report. It fits the SearchEngine protocol."""

    def __init__(self, engine: Bm25Search, report: int) -> None:
        self._engine, self._report = engine, report

    def scores(self, settings: Settings) -> np.ndarray:
        points = self._engine.scores(settings)
        points[:, self._report] = 0
        return points


def show_gain(name: str, before, after, chosen: np.ndarray) -> None:
    parts = []
    for i, measure in enumerate(("top result", "ranking")):
        gain = (after[i] - before[i])[chosen]
        low, high = likely_range(gain)
        parts.append(f"{measure} {gain.mean():+.3f} ({low:+.3f} to {high:+.3f})")
    print(f"  {name} [{chosen.sum()} questions]: " + ", ".join(parts))


print("k1 table: points for 1, 2, 5 and 10 mentions, compared with one")
for k1 in (0.3, 1.5, 25):
    print(f"  k1={k1}:", [round(n * (1 + k1) / (n + k1), 1) for n in (1, 2, 5, 10)])

chunks = [c.text for c in build_chunks(parse_workbook(str(WORKBOOK)), WORKBOOK.name)[0]]
chunk_words = [set(words(c)) for c in chunks]
print("Rarity in the spreadsheet")
for word in ("order", "customer", "shipment", "strike", "port"):
    n = sum(word in w for w in chunk_words)
    print(f"  {word}: {n} of {len(chunk_words)}, {math.log(1 + (len(chunk_words) - n + 0.5) / (n + 0.5)):.2f}")

clinic = load_clinic()
questions = clinic.questions
scorer = Scorer(clinic)
original, fixed = Bm25Search(clinic), Bm25Search(clinic, ("unspecified",))
held_out = np.array([q.is_held_out for q in questions])
has_word = np.array(["unspecified" in q.text.lower() for q in questions])
odd = clinic.report_ids.index(ODD_REPORT)

print("What does b = 0 change on the held-out questions, compared with the defaults?")
original_default, original_no_length = scorer.score(original, DEFAULT), scorer.score(original, NO_LENGTH)
show_gain("all reports", original_default, original_no_length, held_out)
without = WithoutReport(original, odd)
show_gain("without the one short report", scorer.score(without, DEFAULT), scorer.score(without, NO_LENGTH), held_out)
show_gain("questions with the word", original_default, original_no_length, held_out & has_word)
show_gain("questions without it", original_default, original_no_length, held_out & ~has_word)
show_gain("word ignored", scorer.score(fixed, DEFAULT), scorer.score(fixed, NO_LENGTH), held_out)

insomnia = next(i for i, q in enumerate(questions) if q.code == "G4700")
print("How often is the short report first, and where are the right insomnia reports?")
searches = (("defaults", original, DEFAULT), ("b = 0", original, NO_LENGTH), ("word ignored", fixed, DEFAULT))
for name, engine, settings in searches:
    points = engine.scores(settings)
    best = points.max(axis=1)
    wins = ((points[:, odd] == best) & (best > 0)).sum()
    alone = ((points[:, odd] == best) & ((points == best[:, None]).sum(axis=1) == 1)).sum()
    right = [int((points[insomnia] > points[insomnia, r]).sum()) + 1 for r in questions[insomnia].right_reports]
    print(f"  {name}: first or tied for {wins} of {len(questions)} questions, alone for {alone};"
          f" insomnia places {sorted(right)}")

print("b close to 0, k1 = 1.5, ranking quality on the tuning questions")
near = {b: round(float(scorer.score(original, (1.5, b)).ranking[~held_out].mean()), 4) for b in (0.0, 0.05, 0.1, 0.15)}
print(" ", near)

lengths = np.array([len(r.split()) for r in clinic.reports])
answers = Counter(r for q in questions for r in q.right_reports)
print(f"Average length: {np.mean([len(t.split()) for t in chunks]):.0f} words per spreadsheet piece, "
      f"{lengths.mean():.0f} per report. {len(answers)} reports answer some question.")
quarters = np.array_split(lengths.argsort(kind="stable"), 4)
shares = [sum(answers[int(r)] for r in quarter) / answers.total() for quarter in quarters]
print("Share of the right answers, shortest quarter of the reports to longest:", np.round(shares, 2).tolist())

stone = next(q for q in questions if q.text == "Calculus of kidney")
print(f"'Calculus of kidney': {len(stone.right_reports)} right reports,",
      sum("calculus" in clinic.reports[r].lower() for r in stone.right_reports), "contain 'calculus'")

print("Tuning again, with other ways to choose and split the questions")
results = {
    "original": {s: scorer.score(original, s) for s in GRID},
    "word ignored": {s: scorer.score(fixed, s) for s in GRID},
}
family_held_out = np.array([zlib.crc32(q.code[:3].encode()) % 2 == 1 for q in questions])
everything = np.ones(len(questions), bool)
for name, table, away, keep in (
    ("related codes together, original words", "original", family_held_out, everything),
    ("related codes together, word ignored", "word ignored", family_held_out, everything),
    ("only questions that never had the word", "original", held_out, ~has_word),
):
    pick = max(GRID, key=lambda s: results[table][s].ranking[~away & keep].mean())
    label = f"{name}: tuned on {(~away & keep).sum()}, picked {pick}"
    show_gain(label, results[table][DEFAULT], results[table][pick], away & keep)

families, family = np.unique([q.code[:3] for q in questions], return_inverse=True)
rng = np.random.default_rng(0)
ranking = np.stack([r.ranking for r in results["word ignored"].values()])
top = np.stack([r.top_result for r in results["word ignored"].values()])
base = GRID.index(DEFAULT)
gains = []
for _ in range(200):
    tuning = (rng.random(len(families)) < 0.5)[family]
    pick = ranking[:, tuning].mean(axis=1).argmax()
    gains.append([(t[pick] - t[base])[~tuning].mean() for t in (top, ranking)])
gains = np.array(gains)
better, worse = (gains[:, 0] > 1e-9).sum(), (gains[:, 0] < -1e-9).sum()
print(f"  200 random splits by family, word ignored: average gain top result {gains[:, 0].mean():+.3f}"
      f" (better in {better}, worse in {worse}), ranking {gains[:, 1].mean():+.3f}")
