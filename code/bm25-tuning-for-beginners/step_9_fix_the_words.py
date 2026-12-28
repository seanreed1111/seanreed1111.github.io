"""Step 9: ignore the word that caused the failures, then tune again. Then try a rule for plurals."""

import sys

import numpy as np
from clinical_search import DEFAULT, Bm25Search, Scorer, likely_range, load_clinic
from step_7_tune import tune


def drop_plural_s(words: list[str]) -> list[str]:
    """A deliberately crude stemmer: 'kidneys' becomes 'kidney', 'abscess' stays."""
    return [w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith(("ss", "us", "is")) else w for w in words]


clinic = load_clinic()
without_word = Bm25Search(clinic, extra_stop_words=("unspecified",))
if "--tune" in sys.argv:
    tune(clinic, without_word)
    sys.exit()

held_out = np.array([q.is_held_out for q in clinic.questions])
scorer = Scorer(clinic)
results = {}
print("Default settings (k1 1.5, b 0.75)          tuning: top, ranking   held out: top, ranking")
for name, engine in (
    ("words as they are", Bm25Search(clinic)),
    ("'unspecified' ignored", without_word),
    ("and plural s dropped", Bm25Search(clinic, ("unspecified",), drop_plural_s)),
):
    results[name] = top, ranking = scorer.score(engine, DEFAULT)
    print(f"  {name:<40} {top[~held_out].mean():.3f}  {ranking[~held_out].mean():.3f}"
          f"            {top[held_out].mean():.3f}  {ranking[held_out].mean():.3f}")

names = list(results)
for before, after in zip(names, names[1:], strict=False):
    for i, measure in enumerate(("top result", "ranking")):
        gain = (results[after][i] - results[before][i])[held_out]
        low, high = likely_range(gain)
        print(f"  {after}, held-out {measure}: {gain.mean():+.3f} (likely {low:+.3f} to {high:+.3f})")

points = without_word.scores(DEFAULT)
hopeless = [q.text for q, row in zip(clinic.questions, points, strict=True) if row[list(q.right_reports)].max() == 0]
print(f"\n{len(hopeless)} questions share no word with any right report, so no setting can find one:", hopeless[:4])
