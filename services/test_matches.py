"""
What is different about a Test: four innings, draws, declarations, follow-ons, and a match that loads a day at a time.

The ball-by-ball feed has a winner or "-". It doesn't say whether "-" is a draw or a match still going on, and it has no
declarations. So:

* A draw is written to matches.outcome as {"result": "draw"}, the way ties and no-results already are
  (services/match_results.py). A Test with neither a winner nor a result there is unfinished.
* They live in tables of their own (migration 050, database.format_tables).
* Declarations come from Cricsheet, whose match ids are the feed's: outcome.declared is a list of innings numbers. A list
  (even an empty one) means Cricsheet was read. Without it an innings that closed at 8 down or fewer with another after
  it is taken as declared; at 9 down we can't tell (India's 36/9 at Adelaide in 2020 was all out, one man hurt), so
  nothing is claimed.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

#: A Test runs at most five days, plus a reserve or rest day. Past this many days a match with no winner has ended.
OVER_AFTER_DAYS = 8


def innings_declared(number: int, wickets: int, is_last: bool, declared: Optional[Sequence[int]]) -> bool:
    """Whether innings `number` (1-4) was declared. `declared` is Cricsheet's list, or None if we haven't read it."""
    if declared is not None:
        return number in declared
    return not is_last and wickets <= 8


def followed_on(teams: Sequence[str]) -> bool:
    """Whether the side batting second batted again straight away. `teams` is the batting side of each innings in order."""
    return len(teams) >= 3 and teams[1] == teams[2]


def _count(n: int, noun: str) -> str:
    return f"{n} {noun}{'' if n == 1 else 's'}"


def margin(winner: str, innings: Sequence[Dict[str, Any]]) -> Optional[str]:
    """"by an innings and 46 runs" / "by 7 wickets" / "by 295 runs", or None where the scores can't say.
    `innings` is [{team, runs, wickets}] in order."""
    if not winner or len(innings) < 2:
        return None
    theirs = [i for i in innings if i["team"] == winner]
    others = [i for i in innings if i["team"] != winner]
    if not theirs or not others:
        return None
    lead = sum(i["runs"] for i in theirs) - sum(i["runs"] for i in others)
    if lead <= 0:
        return None  # an award or a balls gap: the runs don't show a win
    if innings[-1]["team"] == winner:
        return f"by {_count(10 - innings[-1]['wickets'], 'wicket')}"
    if len(theirs) == 1 and len(others) == 2:
        return f"by an innings and {_count(lead, 'run')}"
    return f"by {_count(lead, 'run')}"


def result_text(winner: Optional[str], outcome: Optional[Dict[str, Any]], innings: Sequence[Dict[str, Any]]) -> str:
    if winner:
        by = margin(winner, innings)
        return f"{winner} won {by}" if by else f"{winner} won"
    result = (outcome or {}).get("result")
    if result == "draw":
        return "Match drawn"
    if result == "tie":
        return "Match tied"
    if result == "no result":
        return "No result"
    return "In progress"


def side_line(innings: Sequence[Dict[str, Any]]) -> str:
    """One side's innings as a card shows them: "395 & 231/4d". `innings` is [{runs, wickets, declared}]."""
    return " & ".join(f"{i['runs']}{'' if i['wickets'] >= 10 else '/' + str(i['wickets'])}{'d' if i.get('declared') else ''}"
                      for i in innings)


def fourth_innings_target(innings: Sequence[Dict[str, Any]]) -> Optional[int]:
    """The runs needed to win once the last innings has begun, from the first three; None before then."""
    if len(innings) < 4:
        return None
    chasing = innings[3]["team"]
    return (sum(i["runs"] for i in innings[:3] if i["team"] != chasing)
            - sum(i["runs"] for i in innings[:3] if i["team"] == chasing) + 1)


def card_summaries(db, rows: Sequence[Any]) -> Dict[str, Dict[str, Any]]:
    """Match cards for Tests (services/recent_matches.py): {match id: {innings_scores, result_text}}, with one entry a side
    in batting order, its innings together in `line`. `rows` are matches rows."""
    from sqlalchemy import text

    if not rows:
        return {}
    outcomes, balls = {}, {}
    ids = {"ids": [r.id for r in rows]}
    for r in db.execute(text("SELECT id, winner, outcome FROM tests.matches WHERE id = ANY(:ids)"), ids):
        outcomes[r.id] = (r.winner, r.outcome if isinstance(r.outcome, dict) else {})
    for r in db.execute(text("""
            SELECT p_match, inns, MIN(team_bat) AS team, MAX(COALESCE(inns_runs, 0)) AS runs,
                   MAX(COALESCE(inns_wkts, 0)) AS wickets, MAX(COALESCE(inns_balls, 0)) AS balls
            FROM tests.delivery_details WHERE p_match = ANY(:ids) GROUP BY 1, 2 ORDER BY 1, 2"""), ids):
        balls.setdefault(r.p_match, []).append({"innings": int(r.inns), "team": r.team, "runs": int(r.runs),
                                                "wickets": int(r.wickets), "balls": int(r.balls)})
    out = {}
    for match_id, innings in balls.items():
        winner, outcome = outcomes[match_id]
        over = bool(winner or outcome.get("result"))
        for n, i in enumerate(innings):
            i["declared"] = innings_declared(i["innings"], i["wickets"], n == len(innings) - 1,
                                             outcome.get("declared") if over else None)
        sides = []
        for team in dict.fromkeys(i["team"] for i in innings):
            theirs = [i for i in innings if i["team"] == team]
            sides.append({**theirs[-1], "overs": f"{theirs[-1]['balls'] // 6}.{theirs[-1]['balls'] % 6}",
                          "line": side_line(theirs)})
        out[match_id] = {"innings_scores": sides, "result_text": result_text(winner, outcome, innings)}
    return out


def declared_from_cricsheet(match: Dict[str, Any]) -> List[int]:
    """The declared innings in a Cricsheet match file. A forfeited innings has no balls, so it isn't in our numbering."""
    out, number = [], 0
    for inn in match.get("innings", []):
        if inn.get("super_over") or not inn.get("overs"):
            continue
        number += 1
        if inn.get("declared"):
            out.append(number)
    return out
