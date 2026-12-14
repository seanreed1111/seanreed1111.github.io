---
title: Credit News Agent
summary: A practice lending desk where an AI analyst reads news about borrowers and decides whether each story makes the lender's loans safer, riskier or neither, and explains why.
stack: [Python, LangGraph, Streamlit, Pydantic, uv]
repo: https://github.com/seanreed1111/credit-news-agent
demo: https://credit-news-agent-demo.streamlit.app
featured: true
order: 1
---

<!-- Add a GIF under public/images/ and set `image` in the front matter. -->

**In short:** this project is a simulated version of the team at a bank that lends money to large companies. It reads a stream of news, and an AI analyst decides whether each story makes the bank's loans safer, riskier or neither, and explains its reasoning.

**The problem it solves:** news that's good for a company's shareholders can be bad for the people who lent it money. A company that borrows heavily to buy a competitor may see its stock rise while its debt becomes riskier. Lenders need someone to read the news from their side, not the stock market's. This project shows how an AI can do that first read, and it scores the AI against known right answers so you can see how often it gets the call right.

Everything in it is made up: the companies' loans, the amounts and the news. The rest of this page is the technical detail.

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
uv run credsim run --analyst-is-keyword true --n 6 --seed 42   # no API key needed
uv run credsim ui                                               # Streamlit dashboard
```
