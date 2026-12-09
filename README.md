# Expert Consensus Card

Ranks sports betting experts by their graded track records, keeps the top 100,
and posts only the bets where the ranked experts strongly agree.

Leagues: NFL, CFB, NBA, CBB, NHL, Soccer. Markets: spreads, moneylines, totals, player props.

## How it decides

1. **Rank experts** (`rank_experts`): every graded pick from the last 365 days is scored in units
   at the odds the expert got. Score = units ÷ (picks + 150), so a 40-pick hot streak can't
   outrank a 900-pick grinder. Needs 100+ graded picks and a positive score. Top 100 = the pool.
2. **Weight** (`weight`): an expert's vote counts 0.5x–3x, based on their record *in that league*
   (falls back to half their overall score if they have under 30 picks in the league).
3. **Consensus** (`build_card`): for each bet, pool experts' votes are tallied per side.
   A bet makes the card only if **5+ ranked experts** back the side (4 for props) **and**
   **70%+ of the weighted vote** agrees. The card shows the median line as your
   "bet at this or better" number.
4. **Grade** (`grade_history`): each card bet takes the majority graded result of the
   experts who backed it, so the page keeps an honest running record of the card itself.

All thresholds live in `config.json`.

## Running it

```
python scripts/run.py                         # today
python scripts/run.py 2026-12-01 2026-12-09   # backfill a range
python scripts/demo.py                        # write fake demo picks to inbox/demo.csv
```

GitHub Actions (`.github/workflows/daily.yml`) runs it 4x a day and commits the results.
GitHub Pages serves `docs/` (Settings → Pages → branch `main`, folder `/docs`).

## Getting picks in

Each file in `scripts/sources/` returns picks in the standard shape documented in
`scripts/sources/__init__.py`, and is listed in `SOURCES`.

- `manual_csv.py` reads any CSV in `inbox/`. Works today.
- Site adapters (one per expert-pick site) go next to it. Check each site's terms of use
  before automating it; some prohibit scraping, and paywalled picks shouldn't be pulled.

**Before going live:** delete `inbox/demo.csv`, `data/picks.json.gz` and `data/history.json`
so demo data doesn't count toward real rankings.
