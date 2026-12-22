"""A bowler's Impact and WPA include his wides; a batter's don't (services/metrics/sql_defs.impact_wpa_ball). Every place that
shows a bowler's Impact must agree, so the query builder, scorecard, match list and previews are checked against the
stored per-ball values."""
import os
from datetime import date

import pytest
from sqlalchemy import text

from services.metrics.sql_defs import BATTER, BOWLER, TEAM, impact_wpa_ball
from services.query_builder_v2 import _primer_metric_fields

LOCAL_DB = "localhost" in os.environ.get("DATABASE_URL", "")
needs_db = pytest.mark.skipif(not LOCAL_DB, reason="needs the local database with ball_metrics")


def test_rule_by_perspective():
    assert impact_wpa_ball(BOWLER, "dd") == "TRUE"
    assert impact_wpa_ball(BATTER, "dd") == impact_wpa_ball(TEAM, "dd") == "COALESCE(dd.wide, 0) = 0"


def test_a_group_of_only_wides_keeps_its_impact_but_has_no_rate():
    row = _primer_metric_fields((0, -2.5, None, None, -0.02, None), 1, "bowling")
    assert row["impact"] == -2.5 and row["impact_per_innings"] == -2.5 and row["impact_per_100"] is None and row["wpa"] == -0.02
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


def _stored(db, match, col, sign, wides, metric="impact"):
    keep = "TRUE" if wides else "COALESCE(dd.wide, 0) = 0"
    return {r[0]: float(r[1]) for r in db.execute(text(f"""
        SELECT dd.{col}, {sign} * SUM(bm.{metric}::double precision) FROM delivery_details dd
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


@needs_db
def test_wpa_follows_the_same_rule_everywhere(db, match):
    from services.match_scorecard import _details_bowling_rows
    from services.on_this_day import top_wpa

    bowl, bat = _stored(db, match, "p_bowl", -1, True, "wpa"), _stored(db, match, "p_bat", 1, False, "wpa")
    assert sorted(bowl.values()) != sorted(_stored(db, match, "p_bowl", -1, False, "wpa").values())  # the match has wides
    for group, want in (("bowler", bowl), ("batter", bat)):
        got = sorted(r["wpa"] for r in _query(db, match, group_by=[group]))
        assert got == pytest.approx(sorted(want.values()), abs=0.00051)
    card = sorted(r["wpa"] for side in _details_bowling_rows(match, db).values() for r in side)
    assert card == pytest.approx(sorted(bowl.values()), abs=0.00051)
    assert top_wpa(db, [match])[match]["wpa"] == pytest.approx(max(*bowl.values(), *bat.values()), abs=0.00051)
