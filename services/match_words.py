"""
What a T20's or an ODI's result line may say, from the balls themselves: rain targets, shortened games and the Hundred included.

The feed carries the chase's target and length on every ball, revisions and all. The rules (cricket review, 30 Dec 2026, on all 13,800 matches):
* A target is the one on the chase's last ball, never the first innings plus one.
* A side defending a revised target won by target - 1 - runs. If the chase simply stopped (rain) with no stored margin, it "won", no more.
* A stored margin always wins. Without one, chasers stopped by rain won by their runs past the par (par_not_target): the feed's last target
  is then the par of that moment. Behind it, they just "won".
* At full length with no D/L stored, a target that isn't the first innings plus one means missing runs, not rain.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

# A name's alias in the older balls (deliveries), where it has only one: "DJ Bravo" is both Darren and Dwayne, and a plain join counts his balls twice.
ONE_ALIAS = "(SELECT player_name, MIN(alias_name) AS alias_name FROM player_aliases GROUP BY player_name HAVING COUNT(DISTINCT alias_name) = 1)"

FULL = {"T20": 120, "ODI": 300}
HUNDRED = 100


def _n(v: Any) -> int:
    try:
        return int(float(v or 0))
    except (TypeError, ValueError):
        return 0


def _count(n: int, noun: str) -> str:
    return f"{n} {noun}{'' if n == 1 else 's'}"


def is_hundred(competition: Optional[str]) -> bool:
    return "hundred" in (competition or "").lower() or competition == "Men's 100"


def full_length(fmt: str, competition: Optional[str]) -> int:
    return HUNDRED if is_hundred(competition) else FULL.get(fmt, 120)


def in_overs(balls: int, hundred: bool) -> str:
    return f"{balls} balls" if hundred else _count(balls // 6, "over") if balls % 6 == 0 else f"{balls // 6}.{balls % 6} overs"


def one_name(team: Optional[str], sides: List[str], pair: List[str]) -> Optional[str]:
    """A side as its balls name it: the match may carry the name it has now (Royal Challengers Bengaluru, in 2008). None when it can't be
    told: shared words are no guide (Sri Lanka Army and Sri Lanka Navy), so words() asks the scores."""
    if not team or team in sides:
        return team
    if team in pair:
        other = next((t for t in pair if t != team), None)
        if other in sides:
            return next((t for t in sides if t != other), team)
    return None


def closest(team: str, sides: List[str]) -> str:
    """The side sharing most words with a name, or the name itself: for when neither one_name nor the scores can say."""
    alike = {t: len(set(t.split()) & set(team.split())) for t in sides}
    return max(alike, key=lambda t: alike[t]) if len(set(alike.values())) > 1 else team


def _dls(outcome: Dict[str, Any]) -> bool:
    return outcome.get("method") in ("D/L", "DLS")


def settle(match: Dict[str, Any], first: Dict[str, Any], chase: Optional[Dict[str, Any]]) -> None:
    """Sets the chase's target and length (0: not known), and puts back runs missing from single balls where the target proves it."""
    if not chase:
        return
    full = full_length(match.get("format") or "T20", match.get("competition"))
    outcome = match["outcome"] if isinstance(match.get("outcome"), dict) else {}
    t, given = _n(chase.get("target")), _n(chase.get("allowed"))
    chase["allowed"] = min(given, full) if given else 0
    if not t:  # older matches: the feed never said, and with D/L stored the plain target would be wrong
        chase["target"] = 0 if _dls(outcome) else first["runs"] + 1
        chase["allowed"] = chase["allowed"] or (0 if _dls(outcome) else full)
        return
    if t != first["runs"] + 1 and (_n(first.get("running")) == t - 1 or (chase["allowed"] in (0, full) and not _dls(outcome))):
        # No rain, so the target is one more than the first innings: the feed's own, unless it is under what our balls add up to.
        if t > first["runs"]:
            first["runs"] = t - 1
        else:
            t = first["runs"] + 1
    chase["target"], chase["allowed"] = t, chase["allowed"] or full
    ran = _n(chase.get("running"))
    if chase["runs"] < t <= ran and match.get("winner") == chase["team"] or outcome.get("result") == "tie" and chase["runs"] != t - 1 == ran:
        chase["runs"] = ran


def par_not_target(chase: Dict[str, Any], hundred: bool) -> bool:
    """Whether rain stopped a chase the chasers won: the feed's last "target" is then the par they had passed."""
    t, allowed = chase["target"], chase["allowed"]
    return bool(t) and (chase["runs"] - t > 5 or chase["balls"] > allowed or (not hundred and allowed % 6 != 0))


def words(match: Dict[str, Any], first: Dict[str, Any], chase: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """{result, target: {runs, balls, revised, short} or None, note, winner}, after settle(). first and chase: {team, runs, wickets, balls (fair ones)}."""
    winner = match.get("winner")
    outcome = match["outcome"] if isinstance(match.get("outcome"), dict) else {}
    out: Dict[str, Any] = {"result": "Result unavailable", "target": None, "note": None, "winner": winner}
    hundred, full = is_hundred(match.get("competition")), full_length(match.get("format") or "T20", match.get("competition"))
    by = outcome.get("by") if isinstance(outcome.get("by"), dict) else {}
    runs, wickets, result = _n(by.get("runs")), _n(by.get("wickets")), outcome.get("result")
    t, allowed = (_n(chase.get("target")), _n(chase.get("allowed"))) if chase else (0, 0)
    revised = bool(t and t != first["runs"] + 1)
    dls = " (DLS)" if revised or _dls(outcome) else ""
    done = bool(chase) and (chase["wickets"] >= 10 or (allowed and chase["balls"] >= allowed))
    if not winner and not result:  # nobody recorded a finished match's result, or not under a name its balls use
        if not chase or not t:
            pass
        elif chase["runs"] >= t:
            winner = chase["team"]
        elif done and chase["runs"] == t - 1:
            return {**out, "result": "Scores level", "target": {"runs": t, "balls": allowed, "revised": revised, "short": allowed < full}}
        elif done:
            winner = first["team"]
        if not winner and match.get("said"):
            winner = closest(match["said"], [i["team"] for i in (first, chase) if i])
        out["winner"] = winner
    elif winner and chase and t and not (runs or wickets or revised or outcome.get("method")) and (
            winner == chase["team"] and done and chase["runs"] < t or winner == first["team"] and chase["runs"] >= t):
        return {**out, "result": "Result unclear", "winner": None, "target": {"runs": t, "balls": allowed, "revised": False, "short": allowed < full}}
    if t and result != "no result" and (hundred or allowed % 6 == 0):  # a length in the middle of an over is rain's par, not a target
        out["target"] = {"runs": t, "balls": allowed, "revised": revised, "short": allowed < full}

    if not winner:
        if result == "tie":
            sides = [i["team"] for i in (first, chase) if i]
            through = outcome.get("eliminator")
            through = through and (one_name(through, sides, [match.get("team1"), match.get("team2")]) or closest(through, sides))
            how = "on boundary count" if outcome.get("method") == "boundary count" else "the Super Over"
            level = not chase or not t or chase["runs"] == t - 1
            out["result"] = f"Match tied, {through} won {how}" if through else f"Match tied{dls}"
            if not level:
                out["target"] = None
        elif result == "no result":
            out["result"] = "No result"
    elif chase and winner == chase["team"]:
        rain = bool(t) and (chase["runs"] < t or (revised and par_not_target(chase, hundred)))
        if runs or rain or not t:
            out["target"] = None
            ahead = chase["runs"] - (t - 1) if t else 0
            out["result"] = (f"{winner} won by {_count(runs, 'run')} (DLS)" if runs else f"{winner} won by {_count(wickets, 'wicket')}{dls}" if wickets
                             else f"{winner} won by {_count(ahead, 'run')} (DLS)" if ahead > 0 else f"{winner} won")
        else:
            left, down = allowed - chase["balls"], wickets or 10 - chase["wickets"]
            out["result"] = f"{winner} won by {_count(down, 'wicket')}{dls}" if down > 0 else f"{winner} won"
            out["note"] = f"with {_count(left, 'ball')} to spare" if left > 0 else "off the last ball" if left == 0 else None
    elif chase and winner == first["team"]:
        stopped = chase["wickets"] < 8 and not done
        if t and chase["runs"] >= t:  # settled by a method whose target nobody kept
            out["target"] = None
        margin = runs or (0 if stopped or not t or chase["runs"] >= t else t - 1 - chase["runs"])
        out["result"] = f"{winner} won by {_count(margin, 'run')}{dls}" if margin > 0 else f"{winner} won{dls}"
    else:
        margin = _count(runs, "run") if runs else _count(wickets, "wicket") if wickets else None
        out["result"] = f"{winner} won by {margin}{dls}" if margin else f"{winner} won"
    return out


def target_words(target: Optional[Dict[str, Any]], hundred: bool) -> Optional[str]:
    """"Target 131 from 16 overs (revised)"; the length only where it isn't the usual one."""
    if not target:
        return None
    return f"Target {target['runs']}{' from ' + in_overs(target['balls'], hundred) if target['short'] or target['revised'] else ''}{' (revised)' if target['revised'] else ''}"


LAST = """SELECT DISTINCT ON (p_match) p_match, target, max_balls, inns_runs FROM delivery_details WHERE p_match = ANY(:ids) AND inns = 2
          ORDER BY p_match, over DESC, ball DESC, id DESC"""


def last_balls(db, ids) -> Dict[str, Dict[str, Any]]:
    """Each chase's last target and length: {match: row}."""
    from sqlalchemy import text

    return {r["p_match"]: dict(r) for r in db.execute(text(LAST), {"ids": [str(i) for i in ids]}).mappings().all()} if ids else {}


def said(match: Dict[str, Any], scores, last: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """words() for two innings as the scorecard and the list keep them ({team, runs, wickets, balls}); sets any runs put back. None without the chase's last ball."""
    if not last or len(scores) != 2:
        return None
    first, chase = scores[0], {**scores[1], "target": last["target"], "allowed": last["max_balls"], "running": last["inns_runs"]}
    sides = [first["team"], chase["team"]]
    match = {**match, "winner": one_name(match.get("winner"), sides, [match.get("team1"), match.get("team2")]), "said": match.get("winner")}
    settle(match, first, chase)
    scores[1]["runs"] = chase["runs"]
    return {**words(match, first, chase), "hundred": is_hundred(match.get("competition"))}
