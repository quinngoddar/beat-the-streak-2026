# Beat the Streak 2026

An analytics project exploring how MLB's [Beat the Streak](https://www.mlb.com/apps/beat-the-streak) contest has gone in the 2026 season, built on [Deephaven](https://deephaven.io/).

Includes a "backfit" model — one that's fit to known 2026 results to see what streak it *would have* picked in hindsight. This is explicitly a fun retroactive exercise, not a real forward-looking prediction: fitting history is not the same as predicting the future.

## Background

This project follows Deephaven's own 2022 "Beat the Streak" blog series:
- [The setup](https://deephaven.io/blog/2022/06/21/deephaven-mlb-bts/)
- [Can a Village Beat DiMaggio's Streak?](https://deephaven.io/blog/2022/06/23/mlb-analytics/)
- [Analyzing MLB hits 101](https://deephaven.io/blog/2022/07/02/bts-basic-analysis/)
- [MLB, Real-time Data, and At-Bats](https://deephaven.io/blog/2022/10/07/bts-prototype/)

And borrows its backtesting approach from [ryan112358/beat-the-streak](https://github.com/ryan112358/beat-the-streak).

## Setup

```
python3.11 -m venv .venv
./.venv/bin/pip install -r requirements.txt
```

Requires a running Deephaven Community Core server (see [deephaven.io](https://deephaven.io/) for Docker instructions).
