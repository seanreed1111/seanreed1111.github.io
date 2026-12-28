"""Step 7: pick the settings on the tuning questions, then check them on the held-out questions."""

import numpy as np
from clinical_search import (
    B_VALUES,
    DEFAULT,
    GRID,
    K1_VALUES,
    Bm25Search,
    Clinic,
    Scorer,
    SearchEngine,
    likely_range,
    load_clinic,
)


def tune(clinic: Clinic, engine: SearchEngine) -> None:
    held_out = np.array([q.is_held_out for q in clinic.questions])
    scorer = Scorer(clinic)
    results = {settings: scorer.score(engine, settings) for settings in GRID}

    print("Ranking quality on the tuning questions\n  k1\\b" + "".join(f"{b:>7}" for b in B_VALUES))
    for k1 in K1_VALUES:
        print(f"{k1:>6}" + "".join(f"{results[k1, b].ranking[~held_out].mean():7.3f}" for b in B_VALUES))
    best = max(GRID, key=lambda settings: results[settings].ranking[~held_out].mean())  # tuning half only

    print(f"\nPicked k1={best[0]}, b={best[1]}. On the {held_out.sum()} held-out questions:")
    for name in ("top_result", "ranking"):
        before = getattr(results[DEFAULT], name)[held_out]
        after = getattr(results[best], name)[held_out]
        low, high = likely_range(after - before)
        print(f"  {name:<10} default {before.mean():.3f}, tuned {after.mean():.3f}, "
              f"gain {(after - before).mean():+.3f} (likely {low:+.3f} to {high:+.3f})")


if __name__ == "__main__":
    clinic = load_clinic()
    print(f"{len(clinic.reports)} reports, {len(clinic.questions)} questions\n")
    tune(clinic, Bm25Search(clinic))
