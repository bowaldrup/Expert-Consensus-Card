"""Pick sources.

Every source module exposes `fetch(config) -> list[dict]`, returning picks in the
standard shape below. run.py calls every module listed in SOURCES.

Standard pick shape (one dict per pick):
  pick_id      unique string (source + its own id), used to de-duplicate
  date         YYYY-MM-DD the game is played
  source       site name, e.g. "actionnetwork"
  expert_id    stable id on that site
  expert_name  display name
  league       NFL | CFB | NBA | CBB | NHL | SOCCER
  market       spread | moneyline | total | prop
  event        "Away @ Home"
  subject      what the bet is on: team name (spread/ML), event (total),
               "Player - stat" (prop)
  side         team name for spread/ML; "over"/"under" for total and prop
  line         number or null (spread -3.5, total 221.5, prop 25.5)
  odds         American odds, e.g. -110
  result       null until graded, then "win" | "loss" | "push"
"""

from . import manual_csv

SOURCES = [manual_csv]
