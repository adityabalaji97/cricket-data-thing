"""The Instagram planner reads a window (four weeks back, ahead, the bench), so old packs can't push today's off the
page (5 Dec 2026: 200 older packs filled the limit and today's round-up never showed)."""
from routers import content


class _Rows:
    def mappings(self):
        return []


class _DB:
    def __init__(self):
        self.sql = []

    def execute(self, stmt, params=None):
        self.sql.append(str(stmt))
        return _Rows()


def test_instagram_all_reads_a_window(monkeypatch):
    import services.content_packs as cp
    monkeypatch.setattr(cp, "expire", lambda db: None)
    db = _DB()
    content.list_packs(status="all", channel="instagram", limit=200, db=db)
    sql = db.sql[-1]
    assert f"CURRENT_DATE - {content.PLANNER_DAYS_BACK}" in sql
    assert "p.planned_for IS NULL AND p.status = 'ready'" in sql


def test_reddit_and_single_status_unchanged(monkeypatch):
    db = _DB()
    content.list_packs(status="ready", channel="reddit", limit=60, db=db)
    assert "CURRENT_DATE" not in db.sql[-1]
