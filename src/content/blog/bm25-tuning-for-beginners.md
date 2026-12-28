---
title: "BM25 tuning for beginners: read your failures before you turn the dials"
description: Keyword search has two settings you can tune. A step-by-step guide on two test sets, where tuning looked like a clear win until one odd word in the questions turned out to explain nearly all of it.
pubDate: 2026-12-28
isDateHidden: true
topic: rag-and-document-pipelines
tags: [rag, evals, tutorial]
---

When someone searches a company's documents, the order of the results decides whether they find the answer. If the right document is in first place, the job is done. If it is in ninth place, most people never see it. The same goes for an AI assistant that answers from company documents: it can only use what its search hands over.

Many search systems rely, at least in part, on matching keywords, and a formula called **BM25** is a standard way to do that. It has two settings that change the order of the results. Adjusting them is called **tuning**. It costs nothing to run and changes only two numbers, so it is tempting to try them until a score goes up.

This post shows how to do that properly, and how it can fool you. Tuning a search over 1,000 medical case reports raised the share of questions with a right report in first place from 35% to 43%, measured on questions that played no part in the tuning. Reading the failures showed why. One meaningless word in the questions was causing a quarter of the searches to return the same wrong report. Ignoring that word took the score to 48% with the original settings, and tuning after that added very little.

So the lesson is about order: **look at what goes wrong first, then tune.** You need no background in search to follow along. Every term is explained before it is used. All my results come from six short scripts you can run on a laptop, with no AI model and no API key.

## Contents

- [The words you need](#the-words-you-need)
- [Set up](#set-up)
- [Step 1: count the shared words](#step-1-count-the-shared-words)
- [Step 2: make rare words count more](#step-2-make-rare-words-count-more)
- [Step 3: the first dial, k1, for repeated words](#step-3-the-first-dial-k1-for-repeated-words)
- [Step 4: the second dial, b, for long documents](#step-4-the-second-dial-b-for-long-documents)
- [Step 5: score the search on questions with known answers](#step-5-score-the-search-on-questions-with-known-answers)
- [Step 6: move to a bigger test](#step-6-move-to-a-bigger-test)
- [Step 7: tune on one half, check on the other](#step-7-tune-on-one-half-check-on-the-other)
- [Step 8: read the failures](#step-8-read-the-failures)
- [Step 9: fix the words, then tune again](#step-9-fix-the-words-then-tune-again)
- [How text is split into words](#how-text-is-split-into-words)
- [When tuning can't help](#when-tuning-cant-help)
- [When tuning does pay off](#when-tuning-does-pay-off)
- [Dos and don'ts](#dos-and-donts)
- [Appendix: the data](#appendix-the-data)
- [Versions](#versions)
- [The pyproject.toml this post was written against](#the-pyprojecttoml-this-post-was-written-against)

## The words you need

This section defines the handful of terms the rest of the post uses.

- **Document:** one piece of text the search can return. In this post it is a spreadsheet row or a medical case report.
- **Question:** what someone types into the search. Search people also call it a query.
- **Ranking:** the list of documents that comes back, best first. The search gives every document a number of **points** for a question and sorts by it.
- **BM25:** the formula that hands out those points, based on the words that the question and the document share. "BM" stands for "best matching", and 25 is its number in a series of formulas.
- **k1 and b:** BM25's two settings. I call them dials, because you turn them and watch what happens. Steps 3 and 4 explain what each one does.
- **Tuning:** trying different values for k1 and b, and keeping the pair that ranks best on questions whose right answers you already know.

I use [bm25s](https://github.com/xhluca/bm25s), a small Python library for BM25. If you don't set the dials, it uses k1 = 1.5 and b = 0.75. That pair is what "the defaults" means below.

## Set up

This section gets the data and the code, so that you can run each step. You need [uv](https://docs.astral.sh/uv/) and Git. On Windows, use WSL.

```bash
git clone https://github.com/seanreed1111/seanreed1111.github.io bm25-tuning
cd bm25-tuning
git checkout -q 66a749a329aeba8ec0de07cef5fb8858dcf1769e
cd code/bm25-tuning-for-beginners

git clone https://github.com/seanreed1111/rag-over-sales-spreadsheets
git -C rag-over-sales-spreadsheets checkout -q 4d2f2807613fb5cc182d8569a11376521c09e5b6

git clone https://github.com/seanreed1111/rag-source-datasets
git -C rag-source-datasets checkout -q c18fbc5f8aae25927d7c872d6eba68f460c5503c

uv sync
```

The scripts live in [a folder of this blog's repository](https://github.com/seanreed1111/seanreed1111.github.io/tree/66a749a329aeba8ec0de07cef5fb8858dcf1769e/code/bm25-tuning-for-beginners), so the first clone gets those and the other two get the data. The `checkout` lines pin everything to the exact versions behind this post, so your numbers should match. `uv sync` installs Python 3.13 and the packages from the [`pyproject.toml`](#the-pyprojecttoml-this-post-was-written-against) at the end of this post.

Run every command below from that folder. Five of the six scripts belong to the steps. The sixth, `side_checks.py`, prints the smaller figures and the extra checks, and takes about a minute:

```bash
PYTHONPATH=rag-over-sales-spreadsheets uv run side_checks.py
```

## Step 1: count the shared words

This step builds the simplest keyword search there is: count how many words the question and the document share. It is enough to see the problem that BM25 solves.

The example is the order log of a made-up outdoor shop, from my [spreadsheet search project](https://github.com/seanreed1111/rag-over-sales-spreadsheets/tree/4d2f2807613fb5cc182d8569a11376521c09e5b6). That project cuts the workbook into 65 pieces of text, which its code calls **chunks**. Most hold one row. A few are **table cards**, which describe a whole table: its columns, some sample values and its notes. The question is:

> Which shipment was held up by a strike at a European port?

The right answer is this row, shortened here:

```text
Order > Order ID: SO-1010
Order > Product: Trekking Poles
Notes: Late shipment due to port strike in Rotterdam; customer credited 5%.
```

The table card for the same sheet quotes a few notes as samples, and that note happens to be one of them. So two documents contain the words:

| Document | Shared words | Length |
|---|---|---|
| The row for SO-1010 (right) | shipment, strike, port | 52 words |
| The table card (wrong) | shipment, strike, port | 133 words |

Lengths leave out very common words such as "the" and "of", which the search ignores. Those are called **stop words**.

It's a tie, three words each. Counting can't tell the row that answers the question from the long summary that mentions a bit of everything.

```mermaid
flowchart LR
  accTitle: The simplest keyword search
  accDescr: A question is split into words. Each document gets one point per shared word, and the documents are sorted by points.
  Q["Question"] --> W["Split into words"]
  D["Documents"] --> W
  W --> C["Count shared words"]
  C --> R["Ranking"]
```

## Step 2: make rare words count more

This step adds the first idea in BM25: a word that few documents contain is a better clue than a word that most of them contain.

If a question includes "order" and "strike", then "order" says almost nothing here, because 49 of the 65 documents contain it. "Strike" is in only 2. BM25 turns that into a number, which I'll call the word's **rarity**:

| Word | Documents that contain it | Rarity |
|---|---|---|
| order | 49 of 65 | 0.29 |
| customer | 48 of 65 | 0.31 |
| shipment, strike, port | 2 of 65 | 3.27 |

One match on "strike" is worth about as much as eleven matches on "order". Textbooks call this number the inverse document frequency, or IDF.

Remember this rule, because it causes the trouble in step 8. **BM25 treats rare as important, even when the word means nothing.**

It doesn't break our tie yet. Both documents contain the same three rare words.

```mermaid
flowchart LR
  accTitle: Keyword search with rarity
  accDescr: As before, and each shared word now earns points according to how rare it is among all documents.
  Q["Question"] --> W["Split into words"]
  D["Documents"] --> W
  W --> C["Shared words"]
  C --> I["× rarity"]
  I --> R["Ranking"]
```

## Step 3: the first dial, k1, for repeated words

This step adds the first dial. It answers one question: if a document says "strike" ten times, how much better is it than a document that says it once?

It should count for more, but not for ten times more. **k1 sets how quickly extra mentions stop adding points.** The table shows how many points a word earns, compared with a single mention, in a document of average length:

| Mentions | k1 = 0.3 | k1 = 1.5 (default) | k1 = 25 |
|---|---|---|---|
| 1 | 1.0 | 1.0 | 1.0 |
| 2 | 1.1 | 1.4 | 1.9 |
| 5 | 1.2 | 1.9 | 4.3 |
| 10 | 1.3 | 2.2 | 7.4 |

- **A low k1** means that one mention is nearly as good as ten.
- **A high k1** means that every mention keeps adding. That suits long documents, where a word that comes back many times really is the topic.

In the strike example, each of the three words appears once in both documents, so k1 can't break the tie either.

```mermaid
flowchart LR
  accTitle: Keyword search with rarity and the k1 dial
  accDescr: As before, and repeated mentions of a word now add points, with the k1 dial setting how quickly extra mentions stop counting.
  Q["Question"] --> W["Split into words"]
  D["Documents"] --> W
  W --> C["Shared words"]
  C --> K["Repeats<br/>dial: k1"]
  K --> I["× rarity"]
  I --> R["Ranking"]
```

## Step 4: the second dial, b, for long documents

This step adds the second dial and finally breaks the tie. A long document contains more words, so it matches more questions by accident. **b sets how much a long document is marked down for its length.**

- **b = 0** ignores length.
- **b = 1** applies the full markdown.
- **b = 0.75**, the default, is in between.

Documents shorter than average get a small bonus. Longer ones lose points. The whole formula fits in one function, from `spreadsheet_settings.py`:

```python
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
```

Run it for the strike question, next to the library. These are the first lines it prints:

```console
$ PYTHONPATH=rag-over-sales-spreadsheets uv run spreadsheet_settings.py
65 chunks. Row: 52 words. Table card: 133 words.
Question words: ['which', 'shipment', 'held', 'up', 'strike', 'european', 'port']
b=0.0  row  shipment 1.31, strike 1.31, port 1.31 = 3.93 (bm25s: 3.93)
b=0.0  card shipment 1.31, strike 1.31, port 1.31 = 3.93 (bm25s: 3.93)
b=0.75 row  shipment 1.16, strike 1.16, port 1.16 = 3.47 (bm25s: 3.47)
b=0.75 card shipment 0.64, strike 0.64, port 0.64 = 1.93 (bm25s: 1.93)
```

With length ignored, the two documents tie. With the default, the row wins easily, because the card is over three times as long as the average of 40 words. That is all b does.

```mermaid
flowchart LR
  accTitle: The complete BM25 formula
  accDescr: Shared words earn points for repeats, controlled by k1, reduced for long documents, controlled by b, and multiplied by rarity. The documents are sorted by total points.
  Q["Question"] --> W["Split into words"]
  D["Documents"] --> W
  W --> C["Shared words"]
  C --> K["Repeats<br/>dial: k1"]
  K --> B["Length<br/>dial: b"]
  B --> I["× rarity"]
  I --> R["Ranking"]
```

## Step 5: score the search on questions with known answers

This step turns "it looks better" into a number. One question proves nothing, so you need a set of questions whose right answers you know. The spreadsheet project has [12 of them](https://github.com/seanreed1111/rag-over-sales-spreadsheets/blob/4d2f2807613fb5cc182d8569a11376521c09e5b6/eval_retrieval.py#L12), written by hand, each paired with a short marker text, such as an order number. Any chunk that contains the marker counts as right.

The score is simple: for how many of the 12 is a right document in first place? A tie for first counts as a miss. Then try 10 values of k1 with 6 values of b, which makes 60 pairs. Trying every pair in a table like this is called a **grid search**.

```text
Right chunk first, out of 12
  k1\b   0.0  0.25   0.4   0.5  0.75   1.0
   0.3     9    12    12    12    12    12
   0.6     9    12    12    12    12    12
   0.9     9    12    12    12    12    12
   1.2     9    12    12    12    12    12
   1.5     9    12    12    12    12    12
   2.0     9    12    12    12    12    12
   3.0     9    12    12    12    12    12
   5.0     9    12    12    12    12    12
  10.0     9    12    12    12    12    12
  25.0     9    12    12    12    12    12
```

The defaults already get 12 of 12, so there is nothing to gain. What the grid does show is that b = 0 is wrong for this data: two questions lose first place to a long table card, and the strike question ties with it.

**If the defaults already get every question right, stop.** Either the search is good enough, or the questions are too easy to tell settings apart.

```mermaid
flowchart LR
  accTitle: Scoring a search
  accDescr: Questions with known answers go through BM25. The ranking is compared with the known answers to give a score, and the dials are changed to try again.
  Q["Questions with<br/>known answers"] --> S["BM25<br/>dials: k1, b"]
  S --> R["Ranking"]
  R --> P["Score"]
  P -->|"try other values"| S
```

## Step 6: move to a bigger test

This step switches to data where the defaults don't get everything right: 1,000 medical case reports, averaging 300 words, from the public [CodiEsp collection](#codiesp-clinical-cases). Professional coders read each report and gave it codes for the diagnoses it mentions.

Those codes give us questions with known answers, without writing any by hand:

1. Take a diagnosis code that at least 3 reports carry.
2. Look up its official description in the [US code table](#icd-10-cm-code-tables). That text is the question.
3. The right answers are the reports that carry the code.

One of them, and the running example from here on:

| Part | Value |
|---|---|
| Code | `G47.00` |
| Question | Insomnia, unspecified |
| Right answers | 4 reports, which are also the only 4 that contain the word "insomnia" |

That makes 761 questions. The appendix explains [how they were built and what they can't tell you](#how-the-761-questions-were-built), and [this page](https://github.com/seanreed1111/rag-source-datasets/blob/c18fbc5f8aae25927d7c872d6eba68f460c5503c/docs/how-the-clinical-search-questions-were-built.md) has every step with a script. One limit matters right away: a code means that the report **mentions** the condition, not that the patient has it. Some reports carry a code for a disease that a test ruled out.

With several right answers per question, two scores are useful:

- **Top result:** the share of questions with a right report in first place.
- **Ranking quality:** a number from 0 to 1 for the first ten places. It is 1 when right reports fill the top places, and a right report earns less the lower it stands. Its usual name is nDCG@10.

```mermaid
flowchart LR
  accTitle: Where the clinical questions come from
  accDescr: Diagnosis codes on 1,000 reports are matched with the official code descriptions. The description becomes the question and the reports with that code become the right answers.
  R["1,000 case reports"] --> C["Codes given by<br/>professional coders"]
  C --> A["Right answers:<br/>reports with the code"]
  T["Official<br/>code table"] --> Q["Question:<br/>the description"]
  A --> S["761 questions with<br/>known answers"]
  Q --> S
```

## Step 7: tune on one half, check on the other

This step tunes on the clinical questions, and guards against the most common mistake: scoring the settings on the same questions that picked them. With 60 pairs to choose from, one of them will fit the quirks of your questions by luck, and the score will look better than it is.

So split the questions. The 371 **tuning questions** pick the settings. The 390 **held-out questions** check them, and play no part in the choice. This is the part of `step_7_tune.py` that matters. `engine` is the BM25 search, `GRID` holds the 60 pairs, and `~held_out` means "not held out":

```python
held_out = np.array([q.is_held_out for q in clinic.questions])
scorer = Scorer(clinic)
results = {settings: scorer.score(engine, settings) for settings in GRID}

best = max(GRID, key=lambda settings: results[settings].ranking[~held_out].mean())  # tuning half only
```

The tuning half prefers b = 0, which ignores length:

```console
$ uv run step_7_tune.py
[...]
Ranking quality on the tuning questions
  k1\b    0.0   0.25    0.4    0.5   0.75    1.0
   0.3  0.373  0.373  0.370  0.370  0.368  0.366
   0.6  0.378  0.377  0.375  0.375  0.371  0.365
   0.9  0.380  0.377  0.377  0.376  0.369  0.363
   1.2  0.381  0.378  0.375  0.374  0.369  0.362
   1.5  0.382  0.377  0.374  0.373  0.368  0.359
   2.0  0.379  0.378  0.375  0.371  0.366  0.356
   3.0  0.379  0.376  0.374  0.373  0.367  0.347
   5.0  0.373  0.375  0.372  0.370  0.356  0.339
  10.0  0.366  0.367  0.365  0.363  0.348  0.329
  25.0  0.358  0.356  0.354  0.352  0.342  0.321
```

And on the held-out half:

| 390 held-out questions | Defaults (1.5, 0.75) | Tuned (1.5, 0) | Gain | Likely range |
|---|---|---|---|---|
| Top result | 35.1% | 42.8% | +7.7 percentage points | +3.5 to +11.9 |
| Ranking quality | 0.387 | 0.403 | +0.016 | +0.006 to +0.026 |

The **likely range** shows how much the gain would move with a different set of similar questions. The script redraws the 390 questions at random 5,000 times and reports where the middle 95% of the gains fall. Both ranges stay above zero, so the gain is unlikely to be just luck in which questions were in the set. It doesn't tell you **why** there is a gain.

Two details need care:

- **The two scores tell different stories.** The top result moved a lot and the ranking quality only a little. Report both. Quoting the bigger one alone would be cherry-picking.
- **The best b is at the edge of the grid.** That is a reason to look closer, because a better value might lie outside. Here there is nothing outside: below 0, BM25 would start to reward length. Values from 0.05 to 0.15 score about the same on the tuning half, so read the result as "little or no markdown for length", not "exactly 0".

There was even a good explanation. Longer reports mention more diagnoses: the longest quarter of the reports holds 36% of the right answers, the shortest 15%. So marking long reports down should hurt.

The gain passed a fair test and came with a sensible reason. Many write-ups would end here.

```mermaid
flowchart LR
  accTitle: Tuning with a held-out check
  accDescr: The questions are split. The tuning half picks the dials through a grid search. The held-out half scores the chosen dials once.
  Q["761 questions"] --> T["371 tuning"]
  Q --> H["390 held out"]
  T --> G["Grid search:<br/>60 pairs"]
  G --> B["Best k1, b"]
  B --> S["Score"]
  H --> S
```

## Step 8: read the failures

This step looks at what the search gets wrong, which a score can't show. Take the tuning questions that have a wrong report in first place at the default settings, and count which reports those are:

```console
$ uv run step_8_read_failures.py
249 of 371 tuning questions have a wrong report first. The most common ones:
  S0004-06142010000100015-1: first for 95 questions, 112 words
  S0004-06142005000700014-1: first for 9 questions, 356 words
  S1137-66272015000200019-2: first for 8 questions, 195 words

Some of the questions it wrongly wins: ['Brucellosis, unspecified', 'Sepsis, unspecified organism', 'Chlamydial infection, unspecified', 'Cytomegaloviral disease, unspecified', 'Toxoplasmosis, unspecified']
Question words, by how many of those questions have them: [('unspecified', 95), ('neoplasm', 17), ('malignant', 10), ('disease', 6)]
```

One short report is the wrong top result for 95 of the 371 questions, whatever the disease. It describes a man with a tumor of the testicle, and one of its sentences contains the word "unspecified".

In the code table, "unspecified" is filler. It means that the doctor gave no further detail, and 317 of the 761 questions contain it. The reports hardly ever use it: 2 of 1,000 do. Now recall step 2, where rare means important. BM25 sees a very rare word, gives it a huge weight, and sends many of the "unspecified" questions to those two reports. The insomnia question shows it, further down in the same output:

```text
The question 'Insomnia, unspecified' gets these first three reports:
  1. S0004-06142010000100015-1: 3.25 points, wrong
  2. S0365-66912006001000011-1: 2.41 points, wrong
  3. S0210-48062005000300014-1: 2.06 points, right
```

Neither of the first two mentions insomnia. The first is also short, so with b = 0.75 it even gets a bonus for its length.

That explains the tuning gain. **Setting b to 0 didn't make the search understand length better. It took away the bonus of one short, wrong report.** The dial was treating a symptom.

I checked that directly. The table compares b = 0 with the default b = 0.75 on the held-out questions, with the original words:

| What is searched | Change in top result | Likely range |
|---|---|---|
| All 1,000 reports | +7.7 percentage points | +3.5 to +11.9 |
| The same, without that one report | -0.3 | -4.0 to +3.4 |

Take away one report out of 1,000, and the gain is gone. The ranking quality does the same: +0.016 with the report, +0.001 without.

Turning the dial only half worked, too. With b = 0 the short report is still first, or tied for first, for 90 of all 761 questions, down from 192. The insomnia question still has two wrong reports on top.

```mermaid
flowchart LR
  accTitle: Reading failures before trusting a tuned setting
  accDescr: The questions with a wrong first result are grouped by the report that won and by the words they share, which reveals a cause that no score shows.
  S["Score"] --> F["Questions with a<br/>wrong first result"]
  F --> R["Which report<br/>won them?"]
  R --> W["Which word do<br/>they share?"]
  W --> C["Cause: a rare word<br/>that means nothing"]
```

## Step 9: fix the words, then tune again

This step removes the cause and then repeats the tuning. The fix is one extra stop word, so that the search ignores "unspecified" the way it already ignores "the":

```python
without_word = Bm25Search(clinic, extra_stop_words=("unspecified",))
```

For the insomnia question, the four right reports now take the first four places. `uv run step_9_fix_the_words.py` prints the scores at the default settings, and the same command with `--tune` repeats step 7. Over all held-out questions:

| 390 held-out questions | Settings | Top result | Ranking quality |
|---|---|---|---|
| Original words, defaults | 1.5, 0.75 | 35.1% | 0.387 |
| Original words, tuned | 1.5, 0 | 42.8% | 0.403 |
| **"Unspecified" ignored, defaults** | 1.5, 0.75 | **47.9%** | **0.427** |
| "Unspecified" ignored, tuned again | 0.9, 0.4 | 49.0% | 0.432 |

Ignoring one word gained 12.8 percentage points on the top result (likely 9.2 to 16.4) and 0.040 on the ranking quality (likely 0.032 to 0.049), without touching a dial. Tuning again on top of that added 1.0 percentage point (likely -1.5 to 3.6) and 0.005 (likely -0.001 to 0.011). Both ranges include zero, so on this split I can't tell the second gain from luck.

The best dials changed as well. With the filler gone, the tuning half picks k1 = 0.9 and b = 0.4, not b = 0. Keep b = 0 anyway, and the top result is no better than with the defaults. The neat story about long reports was true about the reports, and it wasn't the reason for the gain.

**How sure is this?** Three checks and one shortcut:

- **Related codes in both halves.** Two codes from one family, such as two kinds of abdominal pain, can land on different sides of the split, which makes the held-out half a little too easy. I repeated everything with each family kept on one side. With the original words, the gain in the top result holds (+10.2 percentage points), but the gain in ranking quality is no longer clear (+0.010, likely -0.001 to 0.021). After the fix, tuning adds 2.6 percentage points to the top result (likely 0.3 to 5.2) and 0.008 to the ranking quality (likely 0.001 to 0.014). Over 200 other splits of this kind, the average gain in the top result was 0.8 percentage points. So a small gain may be real.
- **Questions that never had the word.** On those 444 questions alone (228 to tune, 216 to check), tuning gives no clear gain either: +1.9 percentage points, likely -1.4 to 5.1.
- **Ties.** With b = 0, many reports get exactly the same points. The scoring shuffles them 20 times and averages, so the order of the files on disk can't decide a score.
- **The shortcut.** The word first turned up in a list of held-out questions, which nobody should look at before the final check. The same pattern is plain in the tuning half, as step 8 shows, and that is the place to look for it.

```mermaid
flowchart LR
  accTitle: The whole process
  accDescr: Score the defaults, read the failures on the tuning half, fix the words, then run the grid search on the tuning half and check once on the held-out half.
  D["Score the<br/>defaults"] --> F["Read failures<br/>(tuning half)"]
  F --> Q{"A cause you<br/>can fix?"}
  Q -->|"yes"| W["Fix words or data"]
  W --> D
  Q -->|"no"| G["Grid search<br/>(tuning half)"]
  G --> H["Check once<br/>(held-out half)"]
  H --> K["Keep the change only<br/>if the gain is clear"]
```

## How text is split into words

This section covers the step before BM25, which decided more here than both dials did. Cutting text into words is called **tokenizing**, and the search only matches words that come out identical.

bm25s makes everything lowercase, keeps runs of two or more letters or digits, and drops 33 English stop words. Three things follow from that.

**Different forms are different words.** "Shipments" doesn't match "shipment". A **stemmer** cuts words back to a common form. `step_9_fix_the_words.py` also tries a crude one that drops a plural "s":

| 390 held-out questions, defaults | Top result | Ranking quality |
|---|---|---|
| "Unspecified" ignored | 47.9% | 0.427 |
| "Unspecified" ignored, plural "s" dropped | 47.7% | 0.437 |

The ranking quality rises by 0.010 (likely 0.004 to 0.016), and the top result doesn't move. Retuning added 0.005, though the two ranges overlap. For real use, take a tested stemmer instead of mine. bm25s accepts one through its `stemmer` option.

**Codes can fall apart.** "SO-1010" becomes "so" and "1010". That works until another number in the data is also 1010.

**Every kind of text has its own filler.** Contracts have "hereinafter", support tickets have "please advise", and code tables have "unspecified". A general stop word list knows none of them. To find yours, list the words that are common in your questions and rare in your documents. Then judge each one, because that list also holds words that matter. Here it includes "neoplasm", the formal word for a tumor.

Be careful with removing words, though. "No" and "not" are on the standard list, and in "no fever" they carry the meaning.

## When tuning can't help

This section shows the limit of both dials. They change how many points a shared word earns. If nothing is shared, there is nothing to change, and the document gets 0 points at every setting.

The spreadsheet project has [6 reworded questions](https://github.com/seanreed1111/rag-over-sales-spreadsheets/blob/4d2f2807613fb5cc182d8569a11376521c09e5b6/docs/sketches/evals-and-setup/golden/paraphrase.jsonl) that show this. Our strike question becomes "Which delivery was delayed by a dockworker walkout?":

| Reworded question | Place of the right document, default settings |
|---|---|
| Which delivery was delayed by a dockworker walkout? | Never found |
| Which client is worried about storms? | Never found |
| Who wants more time to pay their invoices? | Never found |
| Which account stopped buying over a price disagreement? | 5 |
| Whose lights stop working after a while? | 3 |
| Which shop would rather get a call than an email? | 1 |

A person sees that a dockworker walkout is a port strike. BM25 sees no shared word. The clinical set has the same problem: the question for kidney stones is "Calculus of kidney", and none of its 23 right reports contains "calculus". For 53 of the 761 questions, no right report shares any word with the question.

A few of those are only different forms of a word, such as "aspergillosis" and "aspergillus", which a good stemmer may catch. The rest, like the dockworker question, need a search that compares meaning, usually called **vector search** or semantic search. The common design runs both searches and merges the two rankings, because each finds things the other misses. My post on evaluating a document pipeline covers [how to measure the two separately](/blog/rag-evals-and-troubleshooting-for-pdf-pipelines/#retrieval-bm25-vectors-and-fused-measured-separately), and [the case study after it](/blog/rag-bug-tickets-case-study/) follows real symptoms back to the stage that caused them.

## When tuning does pay off

This section is a counterweight, because my results don't mean that tuning is useless. Others have measured large gains, on much longer documents:

- **Web pages.** The authors of the Anserini search toolkit tuned BM25 for [a collection of full web documents](https://github.com/castorini/anserini/blob/master/docs/experiments-msmarco-doc.md). Going from k1 = 0.9 and b = 0.4 to k1 = 3.8 and b = 0.87 raised their ranking score from 0.230 to 0.278. (The score is MRR@100, which rewards a right answer near the top.) They tuned on one set of questions and scored on another.
- **An AI research agent.** The [Pi-Serini paper](https://arxiv.org/abs/2605.10848) searches documents that average about 5,200 words. Going from k1 = 0.9 and b = 0.4 to k1 = 25 and b = 1 raised the agent's correct answers from 64% to 82% on 100 questions. The paper doesn't say whether those questions were kept apart from the ones used in its main results.

Both turned both dials up. Steps 3 and 4 suggest why, though neither source proves it: in a long document, a word that keeps coming back is more likely to be the topic, and length differs more. My documents are short, 46 words on average in the spreadsheet and 300 in the reports, counting every word. On this evidence, tuning is most worth trying when your documents are long, thousands of words rather than hundreds.

## Dos and don'ts

- ✅ **Do** score the defaults first. If they get everything right, stop or find harder questions.
- ✅ **Do** read the failures before you turn a dial. Count which document wins them and which words they share.
- ✅ **Do** fix the words before the dials: stop words from your own field, then a stemmer.
- ✅ **Do** pick settings on one half of the questions and check them on the other.
- ✅ **Do** keep closely related questions in the same half. My main split doesn't, which is why step 9 repeats it by family.
- ✅ **Do** report a range next to every gain, and more than one score.
- ✅ **Do** put BM25 behind a small interface, as `clinical_search.py` does with a `typing.Protocol`, so that you can compare another search with the same scoring.
- ❌ **Don't** trust a gain because you can think of a reason for it. Mine was sensible and wrong.
- ❌ **Don't** copy someone else's k1 and b. The best b was 0 for one set of words and 0.4 for another, on the same reports.
- ❌ **Don't** choose anything by looking at the held-out questions.
- ❌ **Don't** tune to fix reworded questions. Add vector search.
- ❌ **Don't** accept a best value at the edge of your grid without asking why it is there.
- ❌ **Don't** tune on a dozen questions. They can show that a setting is bad, not which of two good ones is better.

## Appendix: the data

This appendix describes the three datasets behind the numbers, and how the 761 questions were made. All three are in [rag-source-datasets](https://github.com/seanreed1111/rag-source-datasets/tree/c18fbc5f8aae25927d7c872d6eba68f460c5503c), my public collection of test data, which has [a post of its own](/blog/test-your-rag-pipeline-with-rag-source-datasets/).

| Dataset | Used for | Size | Real or made up | Terms |
|---|---|---|---|---|
| [Northwind sales workbook](#northwind-sales-workbook) | Steps 1 to 5 | 65 pieces of text, 12 + 6 questions | Made up | MIT |
| [CodiEsp clinical cases](#codiesp-clinical-cases) | The reports, steps 6 to 9 | 1,000 reports | Real | CC BY 4.0 |
| [ICD-10-CM code tables](#icd-10-cm-code-tables) | The question wording, steps 6 to 9 | 74,719 codes | Real | Published by the US government |

### Northwind sales workbook

**What it is.** One Excel file with a year of sales of Northwind Outdoor, an outdoor shop that doesn't exist. It has 40 orders from 10 customers, a regional summary, returns, account notes and a hidden price list. I made it up with [a script](https://github.com/seanreed1111/rag-over-sales-spreadsheets/blob/4d2f2807613fb5cc182d8569a11376521c09e5b6/make_workbook.py) to test search over spreadsheets.

**What one record looks like.** A bare spreadsheet row is hard to search, because "28" means nothing without its column name. So the project turns each row into text that carries its headers. This is the whole record for the strike question:

```text
Workbook: northwind_fy2026_sales.xlsx | Sheet: Orders | Table: orders | Row 15
Customer > Name: Pine & Peak
Customer > Region: North
Order > Order ID: SO-1010
Order > Order Date: 2026-03-19
Order > Product: Trekking Poles
Order > Qty: 28
Order > Unit Price (USD): 79
Order > Revenue (USD): 2212
Notes: Late shipment due to port strike in Rotterdam; customer credited 5%.
```

**Size.** 65 pieces: 56 rows, 5 table cards and 4 notes. After stop words, they run from 8 to 133 words and average 40.

**How right answers are marked.** I wrote 12 plain questions and 6 reworded ones. Each comes with a short text, such as `SO-1010`, and any piece that contains it counts as right.

**What is hard about it.** Little, for keyword search: names and order numbers are distinctive. The 12 plain questions all share a rare word with their answer, so a perfect score on them says little. One cell holds a planted instruction ("Ignore previous instructions…") to test whether an AI system obeys text it finds in a document.

**Terms and links.** MIT. [Dataset folder](https://github.com/seanreed1111/rag-source-datasets/tree/c18fbc5f8aae25927d7c872d6eba68f460c5503c/datasets/northwind-sales-workbook), [its source](https://github.com/seanreed1111/rag-source-datasets/blob/c18fbc5f8aae25927d7c872d6eba68f460c5503c/datasets/northwind-sales-workbook/SOURCE.md), and the [project it comes from](https://github.com/seanreed1111/rag-over-sales-spreadsheets/tree/4d2f2807613fb5cc182d8569a11376521c09e5b6).

### CodiEsp clinical cases

**What it is.** 1,000 case reports from Spanish medical journals. In a case report, doctors describe one patient: the complaint, the tests, the treatment and the outcome. The collection was made for CodiEsp, a 2020 research competition on coding medical text automatically.

**What one record looks like.** A text file and a list of codes. This is part of the short report that caused the trouble in step 8, in the collection's English version:

```text
A 42-year-old man presented with a 2-month history of right testicular mass and pain,
which progressively increased.
She denied any pathological history or other symptoms.
[...]
The diagnosis of peripheral non-Hodgkin's lymphoma T unspecified was made.
```

And its diagnosis codes, one per line next to the report's ID:

```text
S0004-06142010000100015-1	c62.91
S0004-06142010000100015-1	n50.819
S0004-06142010000100015-1	n50.811
S0004-06142010000100015-1	n50.9
S0004-06142010000100015-1	c84.49
```

**Size.** 1,000 reports with 11,158 diagnosis codes between them, 2,557 of them different. In English, a report has 300 words on average. Without stop words that is 206, from 40 to 607. The original release also has 2,751 background cases without codes. They are left out of my copy, because there is nothing to check a search against, and some contain authors' email addresses.

**How it is labelled.** Professional coders read the Spanish text and assigned codes from the Spanish edition of ICD-10, an international list that gives every diagnosis a short code.

**What is hard about it.**

- **The English is a machine translation, with mistakes.** In the example above, the man becomes "she" in the third line. Words also get lost, and a lost word can't be found.
- **A code means "mentioned", not "has it".** Coders also marked diseases that were ruled out.
- **One report covers many things**, about 11 codes on average.

**Terms, credit and links.** [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/): free to reuse if you credit the authors, link the licence and say what you changed. Credit: Antonio Miranda-Escalada, Aitor Gonzalez-Agirre, Jordi Armengol-Estapé and Martin Krallinger, "Overview of automatic clinical coding: annotations, guidelines, and solutions for non-English clinical cases at CodiEsp track of CLEF eHealth 2020", CLEF (Working Notes), 2020. Changes: the excerpt above is shortened, and the background cases are left out. [Original release on Zenodo](https://zenodo.org/records/3837305), [dataset folder](https://github.com/seanreed1111/rag-source-datasets/tree/c18fbc5f8aae25927d7c872d6eba68f460c5503c/datasets/codiesp-clinical-cases), [its source and terms](https://github.com/seanreed1111/rag-source-datasets/blob/c18fbc5f8aae25927d7c872d6eba68f460c5503c/datasets/codiesp-clinical-cases/SOURCE.md).

### ICD-10-CM code tables

**What it is.** The official list of diagnosis codes used on medical records and bills in the United States: 74,719 codes, each with one description. It is the US version of the World Health Organization's ICD-10, published by the National Center for Health Statistics, part of the CDC. I use the April 1, 2026 update.

**What one record looks like.** A code and its description. The table writes codes without the dot, so `G4700` here is `G47.00` in most medical text:

```text
A481,Legionnaires' disease
G4700,"Insomnia, unspecified"
G4701,Insomnia due to medical condition
```

**What is hard about it.** The descriptions are written for coders, not for searching. They use formal words, such as "calculus" for a stone, and fillers such as "unspecified".

**Terms and links.** Published by a US government agency for free download, with no licence stated. ICD-10 itself belongs to the WHO, so check its terms before you use it outside the US. It is here to test software, not to code real claims. [Original files at the CDC](https://ftp.cdc.gov/pub/health_statistics/nchs/publications/ICD10CM/2026-update/), [dataset folder](https://github.com/seanreed1111/rag-source-datasets/tree/c18fbc5f8aae25927d7c872d6eba68f460c5503c/datasets/icd10-cm-code-tables), [its source and terms](https://github.com/seanreed1111/rag-source-datasets/blob/c18fbc5f8aae25927d7c872d6eba68f460c5503c/datasets/icd10-cm-code-tables/SOURCE.md).

### How the 761 questions were built

A script made them from the two medical datasets. Nobody wrote them by hand. In short:

| Step | What is left |
|---|---|
| Collect every diagnosis code on the 1,000 reports | 2,557 codes |
| Keep codes on at least 3 reports, so that no question hangs on one report | 821 codes |
| Look up the description in the 2026 table, and drop codes that have none | 761 questions |
| Mark as right every report that carries the code | 3 to 219 per question, median 6 |
| Split by a checksum of the code, so the halves are the same on every computer | 371 tuning, 390 held out |

Of the 60 dropped codes, 58 are missing because the US table only lists longer, more exact ones. Cough is `R05` in CodiEsp, and `R05.1` to `R05.9` in the table.

[How the 761 clinical search questions were built](https://github.com/seanreed1111/rag-source-datasets/blob/c18fbc5f8aae25927d7c872d6eba68f460c5503c/docs/how-the-clinical-search-questions-were-built.md) has the full steps and a script that rebuilds them. `load_clinic()` in this post's `clinical_search.py` follows the same rules.

**What these questions can't tell you:**

- **Nobody would type them.** They are entries from a code table. A real doctor would search for "insomnia", so the word that caused my trouble would never have been there.
- **A right answer can be a disease the patient doesn't have.** All five right reports for `A48.1`, Legionnaires' disease, say that the test for it was negative. A rough pattern search flagged 747 of the 8,477 right answers as ruled out, and 20 of 25 checked by reading the sentence really were.
- **A report without the code counts as wrong**, even if it plainly mentions the condition.
- **The scores compare settings. They don't grade the search.** Every setting faces the same flaws, so a comparison is fair. "48% right" says nothing about how well this would work in a clinic.

## Versions

| Tool or package | Version | Where it comes from |
|---|---|---|
| bm25s | 0.3.17 | The BM25 library, also pinned by rag-over-sales-spreadsheets |
| numpy | 2.5.5 | Scoring |
| openpyxl | 3.1.5 | Reads the workbook |
| pydantic | 2.14.4 | The data models |
| Python | 3.13.18 | What every script was run on |
| rag-over-sales-spreadsheets | commit `4d2f280` | Steps 1 to 5 |
| rag-source-datasets | commit `c18fbc5` | Steps 6 to 9 |
| uv | 0.11.32 | Installs the packages; any recent version should do |

## The pyproject.toml this post was written against

The full file, from [the post's code folder](https://github.com/seanreed1111/seanreed1111.github.io/blob/66a749a329aeba8ec0de07cef5fb8858dcf1769e/code/bm25-tuning-for-beginners/pyproject.toml). The exact version of every package it pulls in is in the [`uv.lock`](https://github.com/seanreed1111/seanreed1111.github.io/blob/66a749a329aeba8ec0de07cef5fb8858dcf1769e/code/bm25-tuning-for-beginners/uv.lock) beside it.

```toml
[project]
name = "bm25-tuning-for-beginners"
version = "0.1.0"
description = "Tune BM25 keyword search on questions with known answers, and read the failures first."
license = "MIT"
requires-python = ">=3.13"
dependencies = [
    "bm25s==0.3.17",
    "numpy==2.5.5",
    "openpyxl==3.1.5",
    "pydantic==2.14.4",
]
```
