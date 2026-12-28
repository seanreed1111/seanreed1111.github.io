"""Shared by steps 7 to 9: the reports, the questions, the search and the scoring."""

import csv
import zlib
from collections import defaultdict
from collections.abc import Callable
from functools import cached_property
from pathlib import Path
from typing import NamedTuple, Protocol

import bm25s
import numpy as np
from bm25s.stopwords import STOPWORDS_EN
from pydantic import BaseModel, ConfigDict

DATASETS = Path("rag-source-datasets/datasets")
CASES = DATASETS / "codiesp-clinical-cases/raw/final_dataset_v4_to_publish"
CODE_TABLE = DATASETS / "icd10-cm-code-tables/derived/icd10cm-codes-April-1-2026.csv"

DEFAULT = (1.5, 0.75)  # what bm25s.BM25() uses
K1_VALUES = [0.3, 0.6, 0.9, 1.2, 1.5, 2.0, 3.0, 5.0, 10.0, 25.0]
B_VALUES = [0.0, 0.25, 0.4, 0.5, 0.75, 1.0]
GRID = [(k1, b) for k1 in K1_VALUES for b in B_VALUES]
WORTH = 1 / np.log2(np.arange(2, 12))  # what a right report is worth at places 1 to 10

type Settings = tuple[float, float]


class Question(BaseModel):
    model_config = ConfigDict(frozen=True)

    code: str
    text: str
    right_reports: frozenset[int]  # positions in the list of reports
    is_held_out: bool


class Clinic(NamedTuple):
    report_ids: list[str]
    reports: list[str]
    questions: list[Question]


class SearchEngine(Protocol):
    """Anything that gives every report a score for every question can be tuned and compared."""

    def scores(self, settings: Settings) -> np.ndarray: ...  # one row per question, one column per report


class Bm25Search:
    def __init__(
        self,
        clinic: Clinic,
        extra_stop_words: tuple[str, ...] = (),
        stemmer: Callable[[list[str]], list[str]] | None = None,
    ) -> None:
        options = {"stopwords": [*STOPWORDS_EN, *extra_stop_words], "stemmer": stemmer, "show_progress": False}
        self._reports = bm25s.tokenize(clinic.reports, **options)
        self.question_words = bm25s.tokenize([q.text for q in clinic.questions], return_ids=False, **options)

    def scores(self, settings: Settings) -> np.ndarray:
        k1, b = settings
        index = bm25s.BM25(k1=k1, b=b)
        index.index(self._reports, show_progress=False)
        return np.stack([index.get_scores(words) for words in self.question_words]).round(5)


class Result(NamedTuple):
    top_result: np.ndarray  # per question: is the first report right?
    ranking: np.ndarray  # per question: nDCG@10, from 0 to 1


class Scorer:
    """Scores a search. Reports with equal points are shuffled 20 times, so file order can't decide."""

    def __init__(self, clinic: Clinic) -> None:
        self._clinic = clinic
        rng = np.random.default_rng(0)
        self._orders = [rng.permutation(len(clinic.reports)) for _ in range(20)]

    @cached_property
    def _right(self) -> np.ndarray:
        right = np.zeros((len(self._clinic.questions), len(self._clinic.reports)), bool)
        for row, question in zip(right, self._clinic.questions, strict=True):
            row[list(question.right_reports)] = True
        return right

    def score(self, engine: SearchEngine, settings: Settings) -> Result:
        points = engine.scores(settings)
        best_possible = np.array([WORTH[: min(10, n)].sum() for n in self._right.sum(axis=1)])
        top_result, ranking = np.zeros(len(points)), np.zeros(len(points))
        for order in self._orders:
            first_ten = order[np.argsort(-points[:, order], axis=1, kind="stable")[:, :10]]
            found = np.take_along_axis(points, first_ten, axis=1) > 0
            hits = np.take_along_axis(self._right, first_ten, axis=1) & found
            top_result += hits[:, 0] / len(self._orders)
            ranking += (hits * WORTH).sum(axis=1) / best_possible / len(self._orders)
        return Result(top_result, ranking)


def load_clinic() -> Clinic:
    ids, reports = [], []
    reports_with = defaultdict(set)
    for split in ("train", "dev", "test"):
        for path in sorted((CASES / split / "text_files_en").glob("*.txt")):
            ids.append(path.stem)
            reports.append(path.read_text("utf-8"))
    position = {report_id: i for i, report_id in enumerate(ids)}
    for split in ("train", "dev", "test"):
        for line in (CASES / split / f"{split}D.tsv").read_text("utf-8").splitlines():
            report_id, code = line.split("\t")
            reports_with[code.upper().replace(".", "")].add(position[report_id])
    with CODE_TABLE.open(encoding="utf-8", newline="") as file:
        descriptions = {row["ICD10-CM-CODE"]: row["description"] for row in csv.DictReader(file)}
    questions = [
        Question(
            code=code,
            text=descriptions[code],
            right_reports=frozenset(right),
            is_held_out=zlib.crc32(code.encode()) % 2 == 1,
        )
        for code, right in sorted(reports_with.items())
        if len(right) >= 3 and code in descriptions
    ]
    return Clinic(ids, reports, questions)


def likely_range(gains: np.ndarray) -> tuple[float, float]:
    """95% bootstrap range of an average gain: redraw the questions 5,000 times and see how far it moves."""
    rng = np.random.default_rng(0)
    averages = [rng.choice(gains, len(gains)).mean() for _ in range(5000)]
    low, high = np.percentile(averages, [2.5, 97.5])
    return float(low), float(high)
