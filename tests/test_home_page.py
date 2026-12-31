"""What the home page leads with, and what its rows may say (services/home_page.py)."""
from datetime import date, datetime, timezone

from services import home_page as H

TODAY = date(2026, 12, 15)


def _game(mid, day, low=0.5, share=0.2, stature=40, **kw):
    return {"match_id": mid, "date": day, "ended": day, "format": "T20", "low": low, "share": share, "stature": stature, "result_text": "Sixers won by 4 wickets", **kw}


def _fixture(mid, start, t1="Sydney Sixers", t2="Perth Scorchers", series="BIG BASH LEAGUE", fmt="T20", **kw):
    return {"match_id": mid, "start_utc": start, "team1": t1, "team2": t2, "series": series, "format": fmt, "is_live": False, "venue": "A Ground", **kw}


def test_a_story_is_a_comeback_or_one_players_win():
    assert H.story_points(_game("a", "2026-12-14"), TODAY) is None
    assert H.story_points(_game("a", "2026-12-14", low=0.03), TODAY) > H.story_points(_game("a", "2026-12-14", low=0.2), TODAY)
    assert H.story_points(_game("a", "2026-12-14", share=0.6), TODAY)
    assert H.story_points(_game("a", "2026-12-11", low=0.03), TODAY) is None               # four days old
    assert H.story_points(_game("a", "2026-12-14", low=0.03, stature=25), TODAY) is None    # too small a competition
    assert H.story_points(_game("a", "2026-12-14", low=None, share=None), TODAY) is None    # no win chances: an ODI, a rain game


def test_a_story_leads_for_one_day_only():
    best, next_best = _game("best", "2026-12-14", low=0.03), _game("next", "2026-12-14", low=0.2)
    assert H.pick_story([best, next_best], TODAY, {})["match_id"] == "best"
    assert H.pick_story([best, next_best], TODAY, {"best": "2026-12-15"})["match_id"] == "best"   # all of the day it first led
    assert H.pick_story([best, next_best], TODAY, {"best": "2026-12-14"})["match_id"] == "next"
    assert H.pick_story([], TODAY, {}) is None


def test_the_biggest_match_of_the_first_day_that_has_one():
    now = datetime(2027, 1, 3, 4, tzinfo=timezone.utc)
    bbl = _fixture("bbl", "2027-01-03T08:15:00+00:00")
    india = _fixture("ind", "2027-01-03T08:30:00+00:00", "India", "Zimbabwe", "Zimbabwe tour of India", "ODI")
    later = _fixture("big", "2027-01-04T08:30:00+00:00", "India", "Australia", "Australia tour of India", "TEST")
    assert H.pick_match([bbl, india, later], now)["match_id"] == "ind"
    assert H.pick_match([bbl, india, later], datetime(2027, 1, 3, 9, tzinfo=timezone.utc))["match_id"] == "big"   # today's have started
    assert H.pick_match([later], datetime(2026, 12, 30, 4, tzinfo=timezone.utc)) is None   # five days off
    # 20:00 UTC is the next day in India
    assert H.day_of("2027-01-03T20:00:00+00:00") == date(2027, 1, 4)


def test_rows_leave_out_the_lead_and_keep_a_test_being_played():
    now = datetime(2027, 1, 3, 4, tzinfo=timezone.utc)
    test = _fixture("t", "2027-01-02T08:30:00+00:00", "South Africa", "England", "x", "TEST", is_live=True)
    t20 = _fixture("live", "2027-01-03T03:00:00+00:00", is_live=True)
    a, b = _fixture("a", "2027-01-03T08:15:00+00:00"), _fixture("b", "2027-01-03T09:15:00+00:00")
    assert [f["match_id"] for f in H.next_rows([b, a, t20, test], now, "a")] == ["t", "live", "b"]
    begun = _fixture("begun", "2027-01-03T03:00:00+00:00")   # the scoreboard's list is an hour old: the clock says it has begun
    assert [(f["match_id"], f["is_live"]) for f in H.next_rows([begun], now, None)] == [("begun", True)]
    assert H.next_rows([begun], datetime(2027, 1, 3, 8, tzinfo=timezone.utc), None) == []


def test_recent_games_are_fresh_and_never_fewer_than_three():
    old = [_game(str(i), "2026-11-20") for i in range(5)]
    fresh = [_game(f"f{i}", "2026-12-14") for i in range(7)]
    washed = _game("rain", "2026-12-14", result_text="No result")
    assert [g["match_id"] for g in H.recent_rows([fresh[0], washed, *old], TODAY, None)] == ["f0", "0", "1"]
    assert len(H.recent_rows([*fresh, *old], TODAY, "f0")) == 5
    # In June a day of the T20 Blast is more games than there are rows: the internationals stay, newest first.
    blast = [_game(f"b{i}", "2026-12-15", stature=22) for i in range(9)]
    wi, test, small = _game("wi", "2026-12-13", stature=60), _game("test", "2026-12-08", stature=65, ended="2026-12-12"), _game("nam", "2026-12-15", stature=0)
    rows = [g["match_id"] for g in H.recent_rows([*blast, wi, test, small], TODAY, None)]
    assert rows[-2:] == ["wi", "test"] and len(rows) == 5 and "nam" not in rows


def test_a_big_match_today_goes_before_a_small_story_and_nobody_leads_from_nowhere():
    now = datetime(2027, 1, 3, 4, tzinfo=timezone.utc)
    india = _fixture("ind", "2027-01-03T08:30:00+00:00", "India", "Pakistan", "World Cup")
    assert H.goes_first(india, _game("s", "2027-01-02", stature=35), now)
    assert not H.goes_first(india, _game("s", "2027-01-02", stature=80), now)            # the IPL final, last night
    assert not H.goes_first(_fixture("bbl", "2027-01-03T08:30:00+00:00"), _game("s", "2027-01-02", stature=35), now)
    assert not H.goes_first({**india, "start_utc": "2027-01-04T08:30:00+00:00"}, _game("s", "2027-01-02", stature=35), now)
    assert not H.goes_first(None, _game("s", "2027-01-02"), now)
    nepal = _fixture("nep", "2027-01-03T08:15:00+00:00", "Nepal", "Oman", "Tri-series")
    assert H.pick_match([nepal], now) is None


def test_results_to_come_leave_out_draws_and_what_we_hold():
    def g(mid, t1, t2, ended, winner=None, said="", fmt="T20"):
        return {"match_id": mid, "format": fmt, "league": None, "ended": ended, "team1": t1, "team2": t2, "winner": winner, "result_text": said}
    board = [g("held", "India", "Sri Lanka", "2026-12-14", "India", "India won by 30 runs"), g("draw", "Australia", "New Zealand", "2026-12-14", None, "Match drawn", "TEST"),
             g("ind", "India", "Sri Lanka", "2026-12-12", "India", "India won by 17 runs"), g("rsa", "South Africa", "England", "2026-12-14", "South Africa", "South Africa won by 191 runs", "TEST"),
             g("small", "Kuwait", "Uganda", "2026-12-14", "Uganda", "Uganda won by 2 runs")]
    assert [x["match_id"] for x in H.results_to_come(board, TODAY, {"held"})] == ["rsa", "ind"]


def test_a_favourite_is_named_only_between_full_members_far_apart():
    ground = {"where": "here", "country": "India", "totals": {"lo": 243, "mid": 290, "hi": 353, "p10": 1, "n": 9}}
    f = _fixture("x", "2027-01-03T08:30:00+00:00", "India", "Zimbabwe", "x", "ODI")
    row = H.row_of(f, {"ground": ground, "stronger": -2, "league": None})
    assert row["ahead"] == "India" and row["range"] == {"lo": 243, "mid": 290, "hi": 353}
    assert H.row_of(f, {"ground": ground, "stronger": -1, "league": None})["ahead"] is None
    assert H.row_of({**f, "team2": "Oman"}, {"ground": ground, "stronger": -2, "league": None})["ahead"] is None
    league = H.row_of(_fixture("y", "2027-01-03T08:30:00+00:00"), {"ground": ground, "stronger": 2, "league": "BBL"})
    assert league["ahead"] is None and league["league"] == "BBL"
    assert H.row_of(f, None)["range"] is None
    assert H.picture_page({"ground": {"points": [1]}, "league": "BBL", "stronger": 1})["stronger"] is None


def _page(monkeypatch, ours, fixtures, preview, led=None):
    said = {}
    monkeypatch.setattr(H, "games", lambda db, today, wait=False: ours)
    monkeypatch.setattr(H, "_upcoming", lambda: fixtures)
    monkeypatch.setattr(H, "_results", lambda: [])
    monkeypatch.setattr(H, "_preview", lambda db, f, wait: preview)
    monkeypatch.setattr(H, "led_before", lambda db: led or {})
    monkeypatch.setattr(H, "remember", lambda led, mid, today: said.update({mid: today}))
    monkeypatch.setattr("services.match_page.get_page", lambda db, mid: {"id": mid})
    return H.build(object(), datetime(2026, 12, 15, 4, tzinfo=timezone.utc)), said


def test_the_page_story_then_match_then_game(monkeypatch):
    story = _game("s", "2026-12-14", low=0.03, competition_display="ILT20")
    dull = _game("d", "2026-12-14", competition_display="BBL")
    f = _fixture("f", "2026-12-15T08:15:00+00:00")
    preview = {"ground": {"where": "here", "totals": {"lo": 1, "mid": 2, "hi": 3}}, "league": "BBL", "stronger": 0}
    page, said = _page(monkeypatch, [story, dull], [f], preview)
    assert (page["lead"]["kind"], page["building"], list(said)) == ("story", False, ["s"]) and [r["match_id"] for r in page["next"]] == ["f"]
    page, said = _page(monkeypatch, [dull], [f], preview)
    assert page["lead"]["kind"] == "match" and page["next"] == [] and not said and [g["match_id"] for g in page["recent"]] == ["d"]
    page, _ = _page(monkeypatch, [dull], [f], None)
    assert page["building"] and page["lead"]["page"] is None
    page, _ = _page(monkeypatch, [dull], [], None)
    assert page["lead"]["kind"] == "game" and page["recent"] == []
    page, _ = _page(monkeypatch, [_game("t", "2026-12-14", stature=90, format="TEST"), dull], [], None)
    assert page["lead"]["match_id"] == "d"             # a Test has no picture for the top of this page
    big = _fixture("big", "2026-12-15T08:15:00+00:00", "India", "Pakistan", "World Cup")
    page, said = _page(monkeypatch, [story], [big], {**preview, "league": None})
    assert page["lead"]["match_id"] == "big" and not said   # the story keeps its day
    page, _ = _page(monkeypatch, None, [f], preview)   # the games are still being read: a story may lead yet
    assert page["building"] and page["lead"] is None


def test_the_years_of_a_grounds_tests_are_the_previews_own():
    f = _fixture("x", "2027-01-03T08:30:00+00:00", "South Africa", "England", "x", "TEST")
    row = H.row_of(f, {"ground": {"where": "here", "games": 10, "drawn": 1}, "window": {"start_date": "2017-01-01"}, "stronger": None, "league": None})
    assert row["tests"] == [10, 1, 2017]
