"""
Cricsheet balls in the shape the T20 Primer scorer reads from delivery_details, and the comparison
between provisional (Cricsheet-scored) metrics and the feed's.

Used by scripts/compute_primer_metrics.py `cricsheet` and `verify` (migration 041).

Conventions copied from the feed (checked against delivery_details, Dec 2026):
  * `score` is the ball's runs to the total without penalty runs (scripts/load_cricsheet.py);
  * every dismissal sets `out`, retirements included, but a retirement not out ('retired hurt', 'retired
    not out') does not add to the innings' wickets: the feed's inns_wkts stays put for one (checked Dec 2026);
  * `max_balls` 0 means a full 120-ball innings.
Rain: `deliveries` cannot carry a revised target or allotment, so they come from cricsheet_innings_targets (the
chase as Cricsheet's file sets it) and, without one, from a first innings cut short without being bowled out. The
feed revises them at the ball the rain came; Cricsheet keeps only the final chase, so `verify` marks such games 'rain'.
"""

from __future__ import annotations

from typing import Dict, Iterable, Optional

import numpy as np
import pandas as pd

# A ball whose provisional Impact is this close to the feed's (runs), and WPA this close (fraction of a match),
# agrees; a match agrees when every ball does.
BALL_IMPACT_TOLERANCE = 0.05
BALL_WPA_TOLERANCE = 0.0005
# Retirements the feed does not count as a wicket (Cricsheet's wicket kinds).
NOT_A_WICKET = ("retired hurt", "retired not out")

CRICSHEET_SQL = """
    SELECT d.id, d.match_id AS p_match, d.innings AS inns, d.over, d.ball,
           d.batter AS bat, d.bowler AS bowl, d.batting_team AS team_bat,
           COALESCE(d.runs_off_bat, 0) + COALESCE(d.extras, 0) - COALESCE(d.penalty, 0) AS score,
           (COALESCE(d.wicket_type, '') <> '') AS out,
           (COALESCE(d.wicket_type, '') NOT IN ('', {not_a_wicket})) AS wkt,
           COALESCE(d.wides, 0) AS wide, COALESCE(d.noballs, 0) AS noball,
           m.date, m.venue, m.competition AS cs_competition, m.winner
    FROM deliveries d
    JOIN matches m ON m.id = d.match_id
    WHERE d.match_id = ANY(:ids)
""".format(not_a_wicket=", ".join(f"'{k}'" for k in NOT_A_WICKET))


def cricsheet_frame(raw: pd.DataFrame, keys: Dict[str, tuple], targets: Optional[pd.DataFrame] = None) -> pd.DataFrame:
    """
    raw: rows of CRICSHEET_SQL. keys: match_keys() output, p_match -> (ground, country, competition).
    targets: cricsheet_innings_targets rows (match_id, innings, target_runs, target_balls) -- the chase as
    Cricsheet's file sets it, revised in a rain-hit game. Returns the feed-shaped frame
    (id, p_match, inns, over, ball, score, out, wide, noball, inns_runs, inns_wkts, inns_balls, target,
    max_balls, year, ground, country, competition, team_bat, bat, bowl, win_prob, winner) plus `seq`.
    """
    if raw.empty:
        return raw.assign(seq=[], inns_runs=[], inns_wkts=[], inns_balls=[], target=[], max_balls=[],
                          year=[], ground=[], country=[], competition=[], win_prob=[])
    df = raw.copy()
    df["p_match"] = df["p_match"].astype(str)
    df["out"] = df["out"].astype(bool)
    df = df.sort_values(["p_match", "inns", "over", "ball", "id"], kind="mergesort").reset_index(drop=True)
    grouped = df.groupby(["p_match", "inns"], sort=False)
    legal = ((df["wide"] == 0) & (df["noball"] == 0)).astype(int)
    df["seq"] = grouped.cumcount() + 1
    df["inns_runs"] = grouped["score"].cumsum()
    wkt = df["wkt"].astype(bool) if "wkt" in df else df["out"]
    df["inns_wkts"] = wkt.astype(int).groupby([df["p_match"], df["inns"]]).cumsum()
    df["inns_balls"] = legal.groupby([df["p_match"], df["inns"]]).cumsum()
    df["target"] = np.nan          # first-innings total + 1 (prepare_states)
    df["max_balls"] = 0            # 120
    has_chase = set(df.loc[df["inns"] == 2, "p_match"])
    t = pd.DataFrame(columns=["p_match", "inns", "target_runs", "target_balls"])
    if targets is not None and len(targets):
        t = (targets.assign(p_match=targets["match_id"].astype(str), inns=targets["innings"].astype(int))
             .drop_duplicates(["p_match", "inns"], keep="last"))
    chase = t[t["inns"] == 2].set_index("p_match")

    # The chase as Cricsheet's file sets it -- a revised (DLS) target and the overs it is set over -- decides
    # the allotment where the file has it: 20 overs means the game was not cut, whatever innings 1 looks like.
    in_chase = (df["inns"] == 2) & df["p_match"].isin(chase.index)
    df.loc[in_chase, "target"] = df.loc[in_chase, "p_match"].map(chase["target_runs"]).astype(float)
    chase_balls = df.loc[in_chase, "p_match"].map(chase["target_balls"]).astype(int)
    df.loc[in_chase, "max_balls"] = chase_balls.where(chase_balls != 120, 0)

    # Without it: a first innings that stopped short of 120 legal balls without being bowled out was cut by
    # the weather, and its length is the allotment for both sides (the game was shortened before it began).
    # With it, only when the chase was shortened too: innings 1 takes its own length. A first innings that was
    # bowled out keeps 120: Cricsheet cannot tell a game shortened before play from a chase cut later, and the
    # feed's allotment differs between the two -- such games come out of `verify` as 'rain'.
    first = df[df["inns"] == 1].groupby("p_match").agg(legal=("inns_balls", "max"), wkts=("inns_wkts", "max"))
    # Whole overs only: an innings that ends mid-over short of 120 without ten wickets is more likely a side nine
    # down with a batter absent hurt, or a file missing balls, than a weather cut.
    cut = first[(first["legal"] < 120) & (first["wkts"] < 10) & (first["legal"] % 6 == 0)]["legal"]
    cut = cut[cut.index.isin(has_chase)]
    short_chase = set(chase.index[chase["target_balls"] < 120])
    cut = cut[~cut.index.isin(chase.index) | cut.index.isin(short_chase)]
    in_first = (df["inns"] == 1) & df["p_match"].isin(cut.index)
    df.loc[in_first, "max_balls"] = df.loc[in_first, "p_match"].map(cut).astype(int)
    no_target = (df["inns"] == 2) & df["p_match"].isin(cut.index) & ~df["p_match"].isin(chase.index)
    df.loc[no_target, "max_balls"] = df.loc[no_target, "p_match"].map(cut).astype(int)
    df["win_prob"] = np.nan
    df["year"] = pd.to_datetime(df["date"]).dt.year

    fallback = df.drop_duplicates("p_match").set_index("p_match")
    key = {m: keys.get(m, (r.venue, None, r.cs_competition)) for m, r in fallback.iterrows()}
    df["ground"] = df["p_match"].map(lambda m: key[m][0])
    df["country"] = df["p_match"].map(lambda m: key[m][1])
    df["competition"] = df["p_match"].map(lambda m: key[m][2])
    return df.drop(columns=["date", "venue", "cs_competition"])


def match_keys(history: pd.DataFrame, matches: pd.DataFrame, targets: pd.DataFrame,
               window_days: int = 120) -> Dict[str, tuple]:
    """
    The par-bucket keys each Cricsheet match would carry in the feed: p_match -> (ground, country, competition).

    Learned from matches both sources have (the same id), taking the feed's names from the nearest match
    by date with the same Cricsheet venue / competition. Nearest, not most common: the feed names some
    seasons on their own ("BBL 2023", "CPL 2024" beside "BBL", "CPL"), and par is bucketed on that name.
    Beyond `window_days` the most common name is used (a pre-2015 IPL match reads "IPL"); a venue the feed
    has never seen keeps its Cricsheet name and gets no country.
    history: the feed export (p_match, ground, country, competition). matches: id, date, venue, competition.
    targets: the matches to key (id, date, venue, competition); they are left out of what is learned.
    """
    feed = history.drop_duplicates("p_match")[["p_match", "ground", "country", "competition"]]
    known = matches.rename(columns={"id": "p_match", "competition": "cs_competition"})
    known = known[~known["p_match"].isin(set(targets["id"]))]
    both = feed.merge(known, on="p_match")
    both["date"] = pd.to_datetime(both["date"])
    by_venue = {v: g.sort_values("date") for v, g in both.groupby("venue")}
    by_comp = {c: g.sort_values("date") for c, g in both.groupby("cs_competition")}

    def nearest(group: Optional[pd.DataFrame], when, cols):
        if group is None or group.empty:
            return None
        gap = (group["date"] - when).abs()
        if gap.min() <= pd.Timedelta(days=window_days):
            return tuple(group.loc[gap.idxmin(), cols])
        common = group.groupby(cols, dropna=False).size().idxmax()
        return common if isinstance(common, tuple) else (common,)

    out = {}
    for t in targets.itertuples(index=False):
        when = pd.Timestamp(t.date)
        ground = nearest(by_venue.get(t.venue), when, ["ground", "country"]) or (t.venue, None)
        comp = nearest(by_comp.get(t.competition), when, ["competition"])
        out[str(t.id)] = (ground[0], ground[1], comp[0] if comp else t.competition)
    return out


def _player_sums(df: pd.DataFrame, who: str) -> pd.DataFrame:
    """Impact and WPA per (innings, player), wides excluded as on the scorecard."""
    no_wide = df[df["wide"].fillna(0) == 0]
    return no_wide.groupby(["inns", who])[["impact", "wpa"]].sum()


def compare_match(prov: pd.DataFrame, feed: pd.DataFrame, par_prov: Optional[float] = None,
                  par_feed: Optional[float] = None, rain: bool = False) -> Dict:
    """
    One match: provisional rows against the feed's (both with inns, seq, bat, bowl, wide, impact, wpa).
    Players are matched by name -- the Cricsheet loader writes the feed's names.

    rain: the overs or the target were cut. The feed revises them at the ball the rain came; Cricsheet
    records only the final chase, so such a match cannot agree ball by ball and is marked 'rain', not
    'differs' (backtest, Dec 2026: 4 of 26 rain games agreed; the chases that were set before play agreed).
    """
    prov = prov[prov["inns"].isin([1, 2])]
    feed = feed[feed["inns"].isin([1, 2])]
    out: Dict = {
        "balls_cricsheet": int(len(prov)),
        "balls_feed": int(len(feed)),
        "par_cricsheet": None if par_prov is None or pd.isna(par_prov) else round(float(par_prov), 2),
        "par_feed": None if par_feed is None or pd.isna(par_feed) else round(float(par_feed), 2),
    }
    detail: Dict = {"innings": {}, "unmatched": {}}
    for inns in (1, 2):
        p, f = prov[prov["inns"] == inns].sort_values("seq"), feed[feed["inns"] == inns].sort_values("seq")
        entry = {
            "balls": [int(len(p)), int(len(f))],
            "impact": [round(float(p["impact"].sum()), 2), round(float(f["impact"].sum()), 2)],
            "wpa": [round(float(p["wpa"].sum()), 4), round(float(f["wpa"].sum()), 4)],
        }
        if len(p) == len(f) and len(p):
            # Same deliveries in the same order: compare ball by ball, independent of name spellings.
            entry["max_ball_impact_diff"] = round(float(np.abs(p["impact"].values - f["impact"].values).max()), 4)
            entry["max_ball_wpa_diff"] = round(float(np.abs(p["wpa"].values - f["wpa"].values).max()), 4)
        detail["innings"][str(inns)] = entry

    worst = {}
    for role, col in (("batter", "bat"), ("bowler", "bowl")):
        joined = _player_sums(prov, col).join(_player_sums(feed, col), lsuffix="_cs", rsuffix="_feed", how="outer")
        missing = joined[joined.isna().any(axis=1)]
        if len(missing):
            detail["unmatched"][role] = sorted({str(i[1]) for i in missing.index})
        joined = joined.dropna()
        for metric in ("impact", "wpa"):
            diff = (joined[f"{metric}_cs"] - joined[f"{metric}_feed"]).abs()
            worst[(role, metric)] = round(float(diff.max()), 4) if len(diff) else None
            if len(diff):
                top = diff.idxmax()
                detail.setdefault("largest", {})[f"{role}_{metric}"] = {
                    "inns": int(top[0]), "player": str(top[1]),
                    "cricsheet": round(float(joined.loc[top, f"{metric}_cs"]), 4),
                    "feed": round(float(joined.loc[top, f"{metric}_feed"]), 4),
                }
    out.update({
        "max_batter_impact_diff": worst[("batter", "impact")],
        "max_bowler_impact_diff": worst[("bowler", "impact")],
        "max_batter_wpa_diff": worst[("batter", "wpa")],
        "max_bowler_wpa_diff": worst[("bowler", "wpa")],
    })

    if any(i["balls"][0] != i["balls"][1] for i in detail["innings"].values()):   # per innings, not only in all
        status = "balls_differ"
    elif rain:
        status = "rain"
    else:
        # Same balls in the same order: judge ball by ball, which name spellings cannot upset. Player
        # totals stay in `detail` -- within the tolerance on every ball, a player's total can only move
        # by as much as his balls add up to, and a real difference shows on some ball first.
        innings = [i for i in detail["innings"].values() if max(i["balls"])]   # an innings not played
        ball_impact = [i.get("max_ball_impact_diff") for i in innings]
        ball_wpa = [i.get("max_ball_wpa_diff") for i in innings]
        aligned = bool(ball_impact) and all(v is not None for v in ball_impact + ball_wpa)
        status = "match" if aligned and max(ball_impact) <= BALL_IMPACT_TOLERANCE \
            and max(ball_wpa) <= BALL_WPA_TOLERANCE else "differs"
    out["status"] = status
    out["detail"] = detail
    return out


def compare_all(prov: pd.DataFrame, feed: pd.DataFrame, par_prov: Dict, par_feed: Dict,
                matches: Iterable[str], rain: Iterable[str] = ()) -> pd.DataFrame:
    rows, rain = [], set(rain)
    by_prov, by_feed = dict(tuple(prov.groupby("p_match"))), dict(tuple(feed.groupby("p_match")))
    empty_p, empty_f = prov.iloc[0:0], feed.iloc[0:0]
    for m in matches:
        r = compare_match(by_prov.get(m, empty_p), by_feed.get(m, empty_f), par_prov.get(m), par_feed.get(m),
                          rain=m in rain)
        rows.append({"p_match": m, **r})
    return pd.DataFrame(rows)
