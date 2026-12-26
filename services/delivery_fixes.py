"""
Corrections the ball-by-ball feed needs on every load, applied straight after the rows land (before stats are built
from them). Each returns the matches it touched, so a caller can rebuild their stats and Primer metrics.

    byes_on_noballs(conn) -> [p_match, ...]

A no-ball that also went for byes or leg-byes: the feed stores the ball's runs as the no-ball alone and the batter's
as the ball's runs minus every extra, so a no-ball + 4 byes reads score 1, batruns -4 (the batter loses the byes and
the ball loses them too). A batter scores nothing off byes or leg-byes: batruns 0, the ball's runs its extras.
Migration 035 fixed the 365 such balls already loaded (2016-2026).

    name_missing_players(conn) -> [p_match, ...]

Six Tests have a player the feed doesn't name: every ball he faced (or bowled) in the match is blank. Who it was: S
Ramesh opened in all three Tests against Australia in 2001 and his scores match; Mudzinganyama and Sarfaraz Khan are on
Cricsheet's balls; Arshad Khan is the only one of Pakistan's side in Lahore missing from both cards. ESPN's scorecards
agree on every score and over (26 Dec 2026), and say how they were out.
"""
from __future__ import annotations

from typing import List

from sqlalchemy import text

BYES_ON_NOBALLS = """
    UPDATE delivery_details
    SET batruns = 0,
        score = COALESCE(noball, 0) + COALESCE(wide, 0) + COALESCE(byes, 0) + COALESCE(legbyes, 0)
    WHERE batruns < 0
    RETURNING p_match
"""


#: match -> (id, name, hand). In 63900 he is missing as a bowler too.
UNNAMED = {
    "63919": (33066, "Sadagoppan Ramesh", "LHB"),
    "63920": (33066, "Sadagoppan Ramesh", "LHB"),
    "63921": (33066, "Sadagoppan Ramesh", "LHB"),
    "63900": (39005, "Arshad Khan", "RHB"),
    "1212541": (1147414, "Brian Mudzinganyama", "LHB"),
    "1389401": (642525, "Sarfaraz Khan", "RHB"),
}


def name_missing_players(conn) -> List[str]:
    touched = set()
    for match, (pid, name, hand) in UNNAMED.items():
        params = {"m": match, "pid": pid, "name": name, "hand": hand}
        # The wicket balls have no dismissal or p_out either: out, and it was him. All caught but these two.
        params["how"] = "leg before wicket" if match == "1212541" else "caught"
        bats = conn.execute(text("""
            UPDATE delivery_details SET bat = :name, p_bat = :pid, bat_hand = :hand, striker_batter_type = :hand,
                p_out = CASE WHEN LOWER(out) = 'true' THEN :pid ELSE p_out END,
                dismissal = CASE WHEN LOWER(out) <> 'true' OR dismissal IS NOT NULL THEN dismissal
                                 WHEN p_match = '63921' AND inns = 4 THEN 'run out' ELSE :how END,
                bat_out = CASE WHEN LOWER(out) = 'true' THEN 'true' ELSE bat_out END
            WHERE p_match = :m AND COALESCE(bat, '') = ''"""), params).rowcount
        bowls = 0
        if match == "63900":
            bowls = conn.execute(text("""
                UPDATE delivery_details SET bowl = :name, p_bowl = :pid, bowl_style = 'OB', bowl_kind = 'spin bowler'
                WHERE p_match = :m AND COALESCE(bowl, '') = ''"""), params).rowcount
        if bats or bowls:
            touched.add(match)
    return sorted(touched)


def byes_on_noballs(conn) -> List[str]:
    return sorted({r[0] for r in conn.execute(text(BYES_ON_NOBALLS))})
