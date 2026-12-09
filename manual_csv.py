"""Reads pick CSVs (columns = the standard pick fields) from inbox/ or any
picks*.csv file at the repo root.

This is the fallback intake and the template for site adapters: a site adapter
just needs to return the same dicts from live pages instead of CSV rows.
"""

import csv
import glob
import os

ROOT = os.path.dirname(os.path.abspath(__file__))


def _num(v):
    if v in (None, "", "null"):
        return None
    try:
        return float(v)
    except ValueError:
        return None


def fetch(config):
    picks = []
    paths = glob.glob(os.path.join(ROOT, "inbox", "*.csv")) + glob.glob(os.path.join(ROOT, "picks*.csv"))
    for path in sorted(paths):
        with open(path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                row = {k.strip(): (v or "").strip() for k, v in row.items() if k}
                if not row.get("expert_id") or not row.get("league"):
                    continue
                row["league"] = row["league"].upper()
                row["market"] = row.get("market", "").lower()
                row["side"] = row.get("side", "")
                row["line"] = _num(row.get("line"))
                row["odds"] = _num(row.get("odds")) or config["default_odds"]
                row["result"] = (row.get("result") or "").lower() or None
                row["source"] = row.get("source") or "manual"
                row["pick_id"] = row.get("pick_id") or "|".join(
                    str(row.get(k)) for k in ("source", "expert_id", "date", "event", "market", "subject", "side")
                )
                picks.append(row)
    return picks
