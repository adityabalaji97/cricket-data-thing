"""Who is in a fantasy league, and who runs it: shared by leagues, the draft and the weekly game."""
from __future__ import annotations

from typing import Any, Dict

from sqlalchemy import text

from services.fantasy_teams import TeamError


def member_of(db, league: int, user_id: int) -> Dict[str, Any]:
    """This person's membership, with whether they run the league; a league they aren't in doesn't exist to them."""
    row = db.execute(text("""SELECT * FROM (SELECT id, user_id, team_name, ROW_NUMBER() OVER (ORDER BY joined_at, id) = 1 AS runs
        FROM fantasy_members WHERE league_id = :l) m WHERE user_id = :u"""), {"l": league, "u": user_id}).mappings().first()
    if not row:
        raise TeamError("You aren't in that league.", 404)
    return dict(row)


def runner_of(db, league: int, user_id: int) -> Dict[str, Any]:
    me = member_of(db, league, user_id)
    if not me["runs"]:
        raise TeamError("Only the person who runs this league can do that.", 403)
    return me
