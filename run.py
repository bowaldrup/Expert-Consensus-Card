"""Daily run: collect picks -> rank experts -> build consensus card -> grade history.

Usage: python run.py [YYYY-MM-DD]   (defaults to today, US Central time)
"""

import gzip
import json
import math
import os
import statistics
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

try:
    from zoneinfo import ZoneInfo
    TZ = ZoneInfo("America/Chicago")
except Exception:  # pragma: no cover
    TZ = timezone(timedelta(hours=-6))

ROOT = os.path.dirname(os.path.abspath(__file__))  # all files live at the repo root
sys.path.insert(0, ROOT)
import manual_csv  # noqa: E402  (add more pick sources to this list)

SOURCES = [manual_csv]

DATA = os.path.join(ROOT, "store")  # private working store
PUBLIC = os.path.join(ROOT, "data")  # what index.html reads


def load(name, default):
    p = os.path.join(DATA, name)
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    return default


def save(name, obj, public=False):
    folder = PUBLIC if public else DATA
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1, default=str)


def units(result, odds):
    if result == "win":
        return odds / 100 if odds > 0 else 100 / abs(odds)
    if result == "loss":
        return -1.0
    return 0.0


def expert_key(p):
    return f"{p['source']}:{p['expert_id']}"


# ---------------------------------------------------------------- collect
def collect(config):
    gz = os.path.join(DATA, "picks.json.gz")
    old = json.load(gzip.open(gz, "rt", encoding="utf-8")) if os.path.exists(gz) else []
    store = {p["pick_id"]: p for p in old}
    for src in SOURCES:
        try:
            new = src.fetch(config)
        except Exception as e:  # one broken site must not kill the run
            print(f"[warn] source {src.__name__} failed: {e}")
            continue
        for p in new:
            old = store.get(p["pick_id"])
            if old and old.get("result") and not p.get("result"):
                p["result"] = old["result"]
            store[p["pick_id"]] = p
        print(f"[ok] {src.__name__}: {len(new)} picks")
    return store


# ---------------------------------------------------------------- rank
def rank_experts(picks, config, today):
    since = (today - timedelta(days=config["lookback_days"])).isoformat()
    k = config["shrinkage_picks"]
    by = defaultdict(lambda: {"n": 0, "w": 0, "l": 0, "p": 0, "u": 0.0})
    names = {}
    for p in picks:
        if not p.get("result") or p["date"] < since or p["date"] >= today.isoformat():
            continue
        ek = expert_key(p)
        names[ek] = p.get("expert_name") or p["expert_id"]
        for bucket in (by[(ek, p["league"])], by[(ek, "ALL")]):
            bucket["n"] += 1
            bucket[{"win": "w", "loss": "l"}.get(p["result"], "p")] += 1
            bucket["u"] += units(p["result"], float(p["odds"]))

    experts = []
    for (ek, lg), s in by.items():
        if lg != "ALL" or s["n"] < config["min_graded_picks"]:
            continue
        decided = s["w"] + s["l"]
        score = s["u"] / (s["n"] + k)  # ROI shrunk toward 0 for small samples
        leagues = {}
        for (ek2, lg2), s2 in by.items():
            if ek2 == ek and lg2 != "ALL":
                leagues[lg2] = {
                    "n": s2["n"], "record": f"{s2['w']}-{s2['l']}-{s2['p']}",
                    "units": round(s2["u"], 2),
                    "score": s2["u"] / (s2["n"] + k),
                }
        experts.append({
            "key": ek, "name": names[ek], "source": ek.split(":")[0],
            "n": s["n"], "record": f"{s['w']}-{s['l']}-{s['p']}",
            "win_pct": round(s["w"] / decided, 3) if decided else None,
            "units": round(s["u"], 2),
            "roi": round(s["u"] / s["n"], 4),
            "score": score, "leagues": leagues,
        })
    experts.sort(key=lambda e: e["score"], reverse=True)
    pool = [e for e in experts if e["score"] > 0][: config["pool_size"]]
    for i, e in enumerate(pool, 1):
        e["rank"] = i
    return pool


def weight(expert, league):
    lg = expert["leagues"].get(league)
    s = lg["score"] if lg and lg["n"] >= 30 else expert["score"] * 0.5
    return max(0.5, min(3.0, 1 + 20 * s))


# ---------------------------------------------------------------- consensus
def group_key(p):
    if p["market"] in ("spread", "moneyline"):
        return (p["league"], p["event"], p["market"], p["event"])
    if p["market"] == "total":
        return (p["league"], p["event"], "total", p["event"])
    return (p["league"], p["event"], "prop", p.get("subject", ""))


def better_line(market, side, lines):
    """Most favourable number available to experts on this side."""
    if not lines:
        return None
    if market == "spread":
        return max(lines)
    return min(lines) if side.lower() == "over" else max(lines)


def build_card(picks, pool, config, today):
    poolmap = {e["key"]: e for e in pool}
    groups = defaultdict(dict)
    for p in picks:
        if p["date"] != today.isoformat() or p["market"] not in config["markets"]:
            continue
        if p["league"] not in config["leagues"]:
            continue
        ek = expert_key(p)
        if ek in poolmap:
            groups[group_key(p)][ek] = p  # one vote per expert per bet

    card = []
    for (league, event, market, subject), votes in groups.items():
        sides = defaultdict(list)
        for ek, p in votes.items():
            sides[p["side"]].append((poolmap[ek], p))
        total_w = sum(weight(e, league) for e, _ in sum(sides.values(), []))
        side, backers = max(sides.items(), key=lambda kv: sum(weight(e, league) for e, _ in kv[1]))
        share = sum(weight(e, league) for e, _ in backers) / total_w
        need = config["consensus"]["min_experts"].get(market, 5)
        if len(backers) < need or share < config["consensus"]["min_weighted_share"]:
            continue
        lines = [p["line"] for _, p in backers if p.get("line") is not None]
        odds = [float(p["odds"]) for _, p in backers]
        med = statistics.median(lines) if lines else None
        card.append({
            "id": f"{today.isoformat()}|{league}|{event}|{market}|{subject}|{side}",
            "date": today.isoformat(), "league": league, "event": event,
            "market": market, "subject": subject, "side": side,
            "line_median": med, "line_best": better_line(market, side, lines),
            "odds_median": statistics.median(odds),
            "experts_for": len(backers),
            "experts_against": len(votes) - len(backers),
            "weighted_share": round(share, 3),
            "strength": round(share * math.log(1 + len(backers)), 3),
            "backers": sorted(
                [{"name": e["name"], "rank": e["rank"], "line": p.get("line"), "odds": p["odds"]}
                 for e, p in backers], key=lambda b: b["rank"]),
            "result": None,
        })
    card.sort(key=lambda c: c["strength"], reverse=True)
    return card


# ---------------------------------------------------------------- grade
def grade_history(history, picks):
    """A consensus pick takes the majority graded result of the experts who backed it."""
    by_group = defaultdict(list)
    for p in picks:
        if p.get("result"):
            by_group[(p["date"],) + group_key(p) + (p["side"],)].append(p["result"])
    for h in history:
        if h.get("result"):
            continue
        res = by_group.get((h["date"], h["league"], h["event"], h["market"], h["subject"], h["side"]))
        if res:
            h["result"] = max(set(res), key=res.count)
            h["units"] = round(units(h["result"], h["odds_median"]), 3)
    return history


def summarize(history):
    out = defaultdict(lambda: {"w": 0, "l": 0, "p": 0, "u": 0.0})
    for h in history:
        if not h.get("result"):
            continue
        for k in ("ALL", h["league"], "mkt:" + h["market"]):
            s = out[k]
            s[{"win": "w", "loss": "l"}.get(h["result"], "p")] += 1
            s["u"] += h.get("units", 0)
    return {k: {**v, "u": round(v["u"], 2)} for k, v in out.items()}


# ---------------------------------------------------------------- main
def run_day(picks, config, today, history):
    pool = rank_experts(picks, config, today)
    card = build_card(picks, pool, config, today)
    history = [h for h in history if h["date"] != today.isoformat()]
    return pool, card, grade_history(history + card, picks)


def main():
    """python scripts/run.py [DAY] [LAST_DAY] -- a second date backfills every day in between."""
    config = json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))
    args = [date.fromisoformat(a) for a in sys.argv[1:3]]
    first = args[0] if args else datetime.now(TZ).date()
    last = args[1] if len(args) > 1 else first

    store = collect(config)
    keep_since = (first - timedelta(days=config["lookback_days"] + 30)).isoformat()
    picks = [p for p in store.values() if p["date"] >= keep_since]

    history = load("history.json", [])
    day = first
    while day <= last:
        pool, card, history = run_day(picks, config, day, history)
        print(f"[done] {day}: {len(pool)} experts in pool, {len(card)} consensus picks")
        day += timedelta(days=1)
    history = grade_history(history, picks)

    demo = any(p.get("source") == "demo" for p in picks)
    os.makedirs(DATA, exist_ok=True)
    with gzip.open(os.path.join(DATA, "picks.json.gz"), "wt", encoding="utf-8") as f:
        json.dump(picks, f, separators=(",", ":"))
    save("history.json", history)
    save("history.json", [{k: v for k, v in h.items() if k != "backers"} for h in history], public=True)
    save("experts.json", {"date": last.isoformat(), "demo": demo, "experts": pool}, public=True)
    save("card.json", {
        "date": last.isoformat(), "demo": demo,
        "generated": datetime.now(timezone.utc).isoformat(timespec="minutes"),
        "pool_size": len(pool), "picks": card, "record": summarize(history),
    }, public=True)


if __name__ == "__main__":
    main()
