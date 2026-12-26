"""Test preview cards (services/preview_cards/red_ball.py) and Test fixtures, without a database."""
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

from services import fixture_scraper as fx
from services.preview_cards import REGISTRY, red_ball


def match(year, scores, winner=None, outcome=None, city="India"):
    inns = [{"innings": i, "team": t, "runs": r, "wickets": w} for i, (t, r, w) in enumerate(scores, 1)]
    teams = list(dict.fromkeys(t for t, _, _ in scores))
    return {"id": str(year), "date": date(year, 2, 1), "venue": "Ground, City", "city": city, "team1": teams[0], "team2": teams[1],
            "winner": winner, "outcome": outcome or ({} if winner else {"result": "draw"}), "innings": inns}


CHASED = match(2020, [("A", 300, 10), ("B", 250, 10), ("A", 200, 10), ("B", 251, 6)], "B")
LOST = match(2018, [("A", 400, 10), ("B", 200, 10), ("A", 150, 5), ("B", 180, 10)], "A")
DRAWN = match(2016, [("A", 500, 6), ("B", 450, 10)])


def ctx(tests):
    return SimpleNamespace(_red_ball={"ground": tests}, venue="Ground, City", start=date(2015, 1, 1), end=date(2026, 12, 26),
                           t1="A", t2="B", query_url=lambda **k: "/query")


def test_results_count_first_second_and_draws():
    card = red_ball.results(ctx([CHASED, LOST, DRAWN]))
    assert card.title == "2 of 3 Tests here have had a winner"
    assert [r["value"] for r in card.payload["rows"]] == [1, 1, 1] and not any(r["highlight"] for r in card.payload["rows"])
    assert red_ball.results(ctx([])) is None


def test_a_chase_claim_says_what_it_covers():
    assert red_ball.chases(ctx([CHASED, LOST])).title == "The most chased to win here since 2015 is 251, by B in 2020"
    assert red_ball.chases(ctx([LOST, LOST])).title == "Nobody has chased a target to win here since 2015: 0 of 2"
    assert red_ball.chases(ctx([DRAWN])) is None


def test_test_cards_and_the_others_never_mix():
    ids = [s.id for s in REGISTRY if "TEST" in s.formats]
    assert len(ids) == len(red_ball.RED_BALL) and all(s.formats == ("TEST",) for s in red_ball.RED_BALL)


def test_a_test_stays_in_the_fixtures_until_it_ends():
    now = datetime(2026, 12, 26, 12, tzinfo=timezone.utc)
    event = {"class": {"internationalClassId": "1"}, "eventType": "Test", "date": "2026-12-25T23:30:00Z", "endDate": "2026-12-30T23:59:00Z",
             "fullStatus": {"type": {"state": "in"}}}
    assert fx._event_format(event) == "TEST" and fx._event_is_upcoming_or_live(event, now + timedelta(days=2))
    assert not fx._event_is_upcoming_or_live(event, now + timedelta(days=6))
    t20 = {**event, "class": {"internationalClassId": "3"}, "eventType": "T20"}
    assert not fx._event_is_upcoming_or_live(t20, now)


def test_tests_reach_only_those_who_ask():
    fixtures = [{"format": "TEST"}, {"format": "T20"}, {"format": "ODI"}]
    assert [f["format"] for f in fx._pick(fixtures, 5, False)] == ["T20", "ODI"]
    assert len(fx._pick(fixtures, 5, True)) == 3
    first_class = {"class": {"internationalClassId": "0"}, "eventType": "Test"}
    assert not fx._is_test_event(first_class, [])
