"""Steps 1 to 5: one question about a strike, scored by hand and by bm25s, then 12 questions at 60 settings.

Run it from a folder that holds a clone of rag-over-sales-spreadsheets:
    PYTHONPATH=rag-over-sales-spreadsheets uv run spreadsheet_settings.py
"""

import json
import math
from collections import Counter
from pathlib import Path

import bm25s
from pydantic import BaseModel
from xlrag.chunks import build_chunks
from xlrag.parse import parse_workbook

REPO = Path("rag-over-sales-spreadsheets")
WORKBOOK = REPO / "data/northwind_fy2026_sales.xlsx"
GOLDEN = REPO / "docs/sketches/evals-and-setup/golden"
K1_VALUES = [0.3, 0.6, 0.9, 1.2, 1.5, 2.0, 3.0, 5.0, 10.0, 25.0]
B_VALUES = [0.0, 0.25, 0.4, 0.5, 0.75, 1.0]


class Case(BaseModel):
    question: str
    needle: str  # any chunk that contains this text counts as right


def words(text: str) -> list[str]:
    return bm25s.tokenize([text], stopwords="en", return_ids=False, show_progress=False)[0]


def points_by_hand(question: str, chunk: str, chunks: list[str], k1: float, b: float) -> dict[str, float]:
    """BM25 written out: the points each question word earns in one chunk."""
    word_lists = [words(c) for c in chunks]
    average_length = sum(map(len, word_lists)) / len(word_lists)
    mine = words(chunk)
    counts = Counter(mine)
    points = {}
    for word in words(question):
        if word not in counts:
            continue
        chunks_with_word = sum(word in w for w in word_lists)
        rarity = math.log(1 + (len(chunks) - chunks_with_word + 0.5) / (chunks_with_word + 0.5))
        length_factor = 1 - b + b * len(mine) / average_length
        points[word] = rarity * counts[word] / (counts[word] + k1 * length_factor)
    return points


def search_scores(question: str, chunks: list[str], k1: float, b: float) -> list[float]:
    index = bm25s.BM25(k1=k1, b=b)
    index.index(bm25s.tokenize(chunks, stopwords="en", show_progress=False), show_progress=False)
    return [round(float(s), 5) for s in index.get_scores(words(question))]


def rank_of_right_chunk(case: Case, chunks: list[str], k1: float, b: float) -> int | None:
    """1 is best. A tie counts against us. None means that no right chunk shares a word with the question."""
    scores = search_scores(case.question, chunks, k1, b)
    right = [case.needle in chunk for chunk in chunks]
    best = max(s for s, ok in zip(scores, right, strict=True) if ok)
    if best == 0:
        return None
    return 1 + sum(s >= best for s, ok in zip(scores, right, strict=True) if not ok)


def load_cases(name: str) -> list[Case]:
    return [Case.model_validate(json.loads(line)) for line in (GOLDEN / name).read_text("utf-8").splitlines()]


def main() -> None:
    built, _ = build_chunks(parse_workbook(str(WORKBOOK)), WORKBOOK.name)
    chunks = [c.text for c in built]
    ids = [c.id for c in built]
    plain, reworded = load_cases("retrieval.jsonl"), load_cases("paraphrase.jsonl")
    strike = next(c for c in plain if "strike" in c.question)
    row, card = ids.index("orders#r15"), ids.index("orders#card")

    print(f"{len(chunks)} chunks. Row: {len(words(chunks[row]))} words. Table card: {len(words(chunks[card]))} words.")
    print("Question words:", words(strike.question))
    for b in (0.0, 0.75):
        for name, i in (("row", row), ("card", card)):
            points = points_by_hand(strike.question, chunks[i], chunks, 1.5, b)
            library = search_scores(strike.question, chunks, 1.5, b)[i]
            shown = ", ".join(f"{w} {p:.2f}" for w, p in points.items())
            print(f"b={b:<4} {name:<4} {shown} = {sum(points.values()):.2f} (bm25s: {library:.2f})")

    print("\nRight chunk first, out of 12\n  k1\\b" + "".join(f"{b:>6}" for b in B_VALUES))
    for k1 in K1_VALUES:
        firsts = [sum(rank_of_right_chunk(c, chunks, k1, b) == 1 for c in plain) for b in B_VALUES]
        print(f"{k1:>6}" + "".join(f"{n:>6}" for n in firsts))

    print("\nReworded questions, rank of the right chunk at the default settings")
    for case in reworded:
        print(f"  {rank_of_right_chunk(case, chunks, 1.5, 0.75)}  {case.question}")


if __name__ == "__main__":
    main()
