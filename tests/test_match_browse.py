from datetime import date

from services.match_browse import _where


def test_on_this_day_and_year_filters():
    where, params = _where("all", None, None, 2016, "10-16", None, None)
    assert "to_char(m.date, 'MM-DD') = :month_day" in where and params["month_day"] == "10-16"
    assert params["year_start"] == date(2016, 1, 1) and params["year_end"] == date(2017, 1, 1)


def test_a_bad_month_day_is_ignored():
    where, params = _where("all", None, None, None, "13-40", None, None)
    assert "month_day" not in params and "MM-DD" not in where


def test_head_to_head_needs_both_sides():
    where, params = _where("T20I", "India", "West Indies", None, None, None, None)
    assert params["intl_format"] == "T20"
    assert "india" in params["team_candidates"] and "west indies" in params["opponent_candidates"]
    assert where.count("LOWER(m.team1)") == 2


def test_a_league_filters_by_its_names():
    where, params = _where("IPL", None, None, None, None, None, None)
    assert "m.competition = ANY(:competition_values)" in where and params["competition_values"]


def test_the_winners_chance_and_its_lowest_point():
    from types import SimpleNamespace as N

    from services.match_browse import chances

    def ball(inns, over, bat, wp, cut=False):
        return N(p_match="1", inns=inns, over=over, team_bat=bat, wp=wp, cut=cut)

    class DB:
        def __init__(self, balls):
            self.balls = balls

        def execute(self, *_):
            return N(all=lambda: self.balls)

    balls = [ball(1, 0, "A", 0.5), ball(1, 1, "A", 0.9), ball(2, 0, "B", 0.4), ball(2, 18, "B", 0.99), ball(2, 19, "B", 0.0)]
    c = chances(DB(balls), {"1": "A"})["1"]
    assert (c["low"], c["over"], c["points"][-1][1]) == (0.01, 19, 1.0)  # B were 99% to win it
    assert chances(DB(balls[:-1] + [ball(2, 6, "B", 0.0, True)]), {"1": "A"}) == {}  # a shortened chase
    # The winning ball missing from the feed: no line at all, rather than a win from nothing.
    assert chances(DB(balls[:-1]), {"1": "A"}) == {}
