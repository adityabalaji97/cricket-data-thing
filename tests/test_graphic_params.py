"""The graphic, embed and note makers re-run the site's own query, so they must know every setting it can send."""
import inspect

from routers import snapshots as route
from routers.query_builder_v2 import query_deliveries
from services import snapshots
from services.notes import snapshot_request_from_url


def test_every_query_setting_is_known():
    sent = set(inspect.signature(query_deliveries).parameters) - {"db", "request", "response", "background_tasks"}
    unknown = sent - snapshots.QUERY_PARAMS - set(snapshots.NOT_CARRIED) - {"format"}
    assert not unknown, f"add these to services/snapshots.QUERY_PARAMS (or NOT_CARRIED): {sorted(unknown)}"


def test_a_ranked_result_keeps_its_ranking():
    p = snapshots.params_from_query_string("format=TEST&gender=male&group_by=batter&rank_by=sixes&rank_order=desc&finished=true&nl_ref=x")
    assert (p["rank_by"], p["rank_order"], p["finished"]) == ("sixes", "desc", True)
    assert snapshots._clean_query_params(p)["fmt"] == "TEST"


def test_a_graphic_by_another_measure_is_ranked_by_it():
    def after(metric):
        p = {"rank_by": "sixes", "rank_order": "desc"}
        route._rank_by_metric(p, metric)
        return p
    assert after("sixes") == {"rank_by": "sixes", "rank_order": "desc"}
    assert after("runs") == {"rank_by": "runs"}
    assert after("economy") == {"rank_by": "economy", "rank_order": "asc"}
    assert after("control_percentage_tagged") == {}


def test_a_pasted_link_carries_the_pages_ranking():
    got = snapshot_request_from_url("https://hindsightcricket.com/query?fmt=mens-test&group_by=batter&m=sixes&o=desc&sides=all&q=most+sixes")
    assert got["kind"] == "query"
    p = snapshots.params_from_query_string(got["query_string"])
    assert p["rank_by"] == "sixes" and "m" not in p and "sides" not in p and "q" not in p
