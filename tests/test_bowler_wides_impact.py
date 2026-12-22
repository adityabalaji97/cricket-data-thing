"""A bowler's Impact includes his wides; a batter's doesn't (services/metrics/sql_defs.impact_ball). Every place that
shows a bowler's Impact must agree, so the query builder, scorecard, match list and previews are checked against the
stored per-ball values."""
import os
from datetime import date

import pytest
from sqlalchemy import text

from services.metrics.sql_defs import BATTER, BOWLER, TEAM, impact_ball
from services.query_builder_v2 import _primer_metric_fields

LOCAL_DB = "localhost" in os.environ.get("DATABASE_URL", "")
needs_db = pytest.mark.skipif(not LOCAL_DB, reason="needs the local database with ball_metrics")


def test_rule_by_perspective():
    assert impact_ball(BOWLER, "dd") == "TRUE"
    assert impact_ball(BATTER, "dd") == impact_ball(TEAM, "dd") == "COALESCE(dd.wide, 0) = 0"


def test_a_group_of_only_wides_keeps_its_impact_but_has_no_rate():
    row = _primer_metric_fields((0, -2.5, None, None, None, None), 1, "bowling")
    assert row["impact"] == -2.5 and row["impact_per_innings"] == -2.5 and row["impact_per_100"] is None
    assert _primer_metric_fields((0, None, None, None, None, None), 1, "batting")["impact"] is None


@pytest.fixture(scope="module")
def db():
    from database import SessionLocal

    session = SessionLocal()
    yield session
    session.close()


@pytest.fixture(scope="module")
def match(db):
    """The recent T20 with the most wides that has metrics."""
    return db.execute(text("""
        SELECT dd.p_match FROM delivery_details dd JOIN ball_metrics bm ON bm.delivery_id = dd.id
        WHERE dd.competition = 'IPL' AND dd.match_date >= '2025-01-01'
        GROUP BY 1 ORDER BY COUNT(*) FILTER (WHERE dd.wide > 0) DESC, 1 LIMIT 1""")).scalar()


def _stored(db, match, col, sign, wides):
    keep = "TRUE" if wides else "COALESCE(dd.wide, 0) = 0"
    return {r[0]: float(r[1]) for r in db.execute(text(f"""
        SELECT dd.{col}, {sign} * SUM(bm.impact::double precision) FROM delivery_details dd
        JOIN ball_metrics bm ON bm.delivery_id = dd.id WHERE dd.p_match = :m AND {keep} GROUP BY 1"""), {"m": match})}


def _query(db, match, **kw):
    from services.squad_review import _q

    return _q(db, start_date=date(2025, 1, 1), end_date=date(2026, 12, 31), match_ids=[match], **kw)


@needs_db
def test_query_builder(db, match):
    bowl, bat = _stored(db, match, "p_bowl", -1, True), _stored(db, match, "p_bat", 1, False)
    rows = _query(db, match, group_by=["bowler"])
    assert sorted(round(v, 2) for v in bowl.values()) == pytest.approx(sorted(r["impact"] for r in rows), abs=0.011)
    rows = _query(db, match, group_by=["batter"])
    assert sorted(round(v, 2) for v in bat.values()) == pytest.approx(sorted(r["impact"] for r in rows), abs=0.011)
    # Not grouped by bowler but asked for as bowling: the same total.
    rows = _query(db, match, group_by=["phase"], metrics_perspective="bowling")
    assert sum(r["impact"] for r in rows) == pytest.approx(sum(bowl.values()), abs=0.05)


@needs_db
def test_threshold_uses_the_reported_number(db, match):
    rows = _query(db, match, group_by=["bowler"])
    cut = sorted(r["impact"] for r in rows)[len(rows) // 2] - 0.005
    kept = _query(db, match, group_by=["bowler"], having=[f"impact:gte:{cut}"])
    assert {r["bowler"] for r in kept} == {r["bowler"] for r in rows if r["impact"] >= cut}


@needs_db
def test_scorecard_and_match_list(db, match):
    from services.match_browse import top_impact
    from services.match_scorecard import _details_bowling_rows

    bowl = _stored(db, match, "p_bowl", -1, True)
    card = [r["impact"] for side in _details_bowling_rows(match, db).values() for r in side]
    assert sorted(round(v, 1) for v in bowl.values()) == pytest.approx(sorted(card), abs=0.051)
    best = max(max(bowl.values()), max(_stored(db, match, "p_bat", 1, False).values()))
    assert top_impact(db, [match])[match]["impact"] == pytest.approx(best, abs=0.06)
