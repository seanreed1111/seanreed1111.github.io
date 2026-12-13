---
title: Credit Desk Simulator
summary: A simulated corporate credit desk where an LLM analyst decides whether each news item is good, bad or neutral for a lender's loan book, and explains why.
stack: [Python, LangGraph, Streamlit, Pydantic, uv]
repo: https://github.com/seanreed1111/credit-risk-simulator
featured: true
order: 1
---

<!-- Add `demo: <Streamlit Community Cloud URL>` to the front matter once the app is deployed, and a GIF under public/images/. -->

## The problem

Equity and credit read the same news differently. A debt-funded acquisition or a big buyback can cheer shareholders while leaving lenders worse off. This project simulates a corporate lender with a loan book against real global companies and countries, feeds it a stream of news, and has an analyst call each item **positive, negative or neutral for the lender**, with a reason.

Everything is simulated: the news comes from a seeded generator, every headline is tagged `[SIMULATED]`, and the facilities, amounts and ratings are invented.

## How it works

- **Seeded news generator.** The same seed gives the same news, and each item carries a hidden ground-truth label, so every analyst can be scored.
- **Three analysts behind one interface.** A keyword baseline that reads only the headline's mood words, a fake model with fixed rules of thumb (no API key, no cost), and an LLM analyst.
- **The LLM analyst is a three-node LangGraph:** find the exposed borrowers, assess each one, then aggregate by exposure.
- **A Streamlit dashboard** with a scored simulated run, a box to paste any news story, and the portfolio view.

The keyword baseline is wrong exactly where the equity view and the lender's view differ, which is the point of the exercise.

## Try it locally

```bash
uv sync
uv run credsim run --analyst keyword --n 6 --seed 42   # no API key needed
uv run credsim ui                                       # Streamlit dashboard
```
