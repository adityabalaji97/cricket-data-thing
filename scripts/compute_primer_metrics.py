#!/usr/bin/env python3
"""
Compute the T20 Primer metrics (par, Impact, RAA/WAA, win probability, WPA, leverage) for men's
T20 and load them into metric_models / match_par / ball_metrics (migration 003).

    # Refit everything from scratch and print the validation summary (no writes):
    python scripts/compute_primer_metrics.py full
    # ...and replace the stored metrics with the result:
    python scripts/compute_primer_metrics.py full --write
    # Nightly: score matches that have no ball_metrics yet with the stored models:
    python scripts/compute_primer_metrics.py incremental --write
    # Rescore given matches (their ball_metrics are replaced), e.g. after a fix or a feed backfill:
    python scripts/compute_primer_metrics.py incremental --matches 1546665 --write
    # Provisional metrics from Cricsheet balls for matches the feed lacks (migration 041), and the check
    # against the feed's numbers once it has them:
    python scripts/compute_primer_metrics.py cricsheet --write
    python scripts/compute_primer_metrics.py verify --write
    # The 2005-2014 matches, which only Cricsheet has (kept for good):
    python scripts/compute_primer_metrics.py cricsheet --pre2015 --write
    # Backtest: score matches both sources have from Cricsheet and compare with the feed (no writes):
    python scripts/compute_primer_metrics.py cricsheet --matches 1473445,1473446 --compare

Innings with balls missing from the feed are listed as "feed gaps" (each ball after a gap is scored from its own
state, services/metrics/ball_metrics.prepare_states, so the gap's runs don't land on it).

`full` fits the DL curve, par shrinkage and the RAA/WAA models, writes the models to
ml/models/primer/ (commit them: incremental runs need them) and, with --write, truncates and
reloads the three tables. `incremental` never refits; it uses the stored version, so historical
numbers do not drift as new matches arrive. Refitting is a deliberate `full` run with a bumped
--version.

Reads use one READ ONLY COPY; writes go through COPY FROM STDIN, never row-by-row UPDATEs of
delivery_details. DATABASE_URL comes from the environment / .env like every other script.
"""

from __future__ import annotations

import argparse
import io
import json
import logging
import sys
import time
from pathlib import Path

from typing import Optional

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services.metrics.ball_metrics import (  # noqa: E402
    WP_EXPONENT,
    calibration,
    impact,
    prepare_states,
    win_prob_and_leverage,
)
from services.metrics.dl_curve import DLParams, fit_dl_standard, r_std, solve_lambda  # noqa: E402
from services.metrics.par_scores import compute_par_scores  # noqa: E402
from services.metrics.raa_waa import apply_models, fit_models, load_models, save_models  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
log = logging.getLogger("primer")

FORMAT, GENDER = "T20", "male"
# The Hundred is 100 balls a side: a different game for these curves.
EXCLUDED_COMPETITIONS = ("Men's Hundred",)
MODELS_DIR = ROOT / "ml" / "models" / "primer"
EXPORT_COLUMNS = (
    "id,p_match,inns,over,ball,score,out,wide,noball,inns_runs,inns_wkts,inns_balls,target,"
    "max_balls,year,ground,country,competition,team_bat,bat,bowl,win_prob,winner"
)
BALL_COLUMNS = ["delivery_id", "p_match", "inns", "exp_runs", "exp_wkts", "raa", "waa", "impact",
                "wp_before", "wp_after", "wpa", "leverage", "version"]


def _engine():
    from database import engine

    return engine


def export_deliveries(match_ids=None) -> pd.DataFrame:
    """Men's T20 deliveries (optionally only some matches) via one READ ONLY COPY."""
    where = f"format = '{FORMAT}' AND gender = '{GENDER}'"
    excluded = ", ".join("'" + c.replace("'", "''") + "'" for c in EXCLUDED_COMPETITIONS)
    where += f" AND competition NOT IN ({excluded})"
    if match_ids is not None:
        if not len(match_ids):
            return pd.DataFrame(columns=EXPORT_COLUMNS.split(","))
        ids = ", ".join("'" + str(m).replace("'", "''") + "'" for m in match_ids)
        where += f" AND p_match IN ({ids})"
    raw = _engine().raw_connection()
    try:
        cur = raw.cursor()
        cur.execute("SET TRANSACTION READ ONLY")
        buf = io.StringIO()
        cur.copy_expert(f"COPY (SELECT {EXPORT_COLUMNS} FROM delivery_details WHERE {where}) TO STDOUT WITH CSV HEADER", buf)
        raw.rollback()
    finally:
        raw.close()
    buf.seek(0)
    df = pd.read_csv(buf, low_memory=False, dtype={"p_match": str})
    df["out"] = df["out"].astype(str).str.lower().isin(["true", "t", "1"])
    return df


def first_innings_table(df: pd.DataFrame) -> pd.DataFrame:
    """One row per match: bucket keys and the first-innings total if it was a complete innings."""
    allot = np.where(df["max_balls"].fillna(0) > 0, df["max_balls"], 120)
    first = df.assign(allot=allot)[df["inns"] == 1]
    inn = first.groupby("p_match").agg(
        total=("inns_runs", "max"), wk=("inns_wkts", "max"), balls=("inns_balls", "max"), allot=("allot", "max"),
        competition=("competition", "first"), year=("year", "first"), ground=("ground", "first"),
        country=("country", "first"),
    ).reset_index()
    complete = (inn["allot"] == 120) & ((inn["balls"] >= 120) | (inn["wk"] >= 10))
    inn["first_total"] = np.where(complete, inn["total"], np.nan)
    # Matches with no first innings in the data still need a bucket for their par.
    missing = df[~df["p_match"].isin(inn["p_match"])].groupby("p_match").agg(
        competition=("competition", "first"), year=("year", "first"), ground=("ground", "first"),
        country=("country", "first"),
    ).reset_index()
    return pd.concat([inn, missing], ignore_index=True)


def fit_dl(df: pd.DataFrame) -> tuple:
    """Fit the standard curve on runs-to-come cell means from complete full-length first innings."""
    inn = first_innings_table(df)
    complete = inn.dropna(subset=["first_total"])[["p_match", "first_total"]].rename(columns={"first_total": "complete_total"})
    states = prepare_states(df[df["inns"] == 1], pd.DataFrame({"p_match": [], "par": []}), pd.DataFrame({"p_match": [], "lam": []}))
    states = states.merge(complete, on="p_match")
    states["to_come"] = states["complete_total"] - states["runs_before"]
    cells = states.groupby(["balls_before", "wkts_before"]).agg(y=("to_come", "mean"), n=("to_come", "size")).reset_index()
    cells = cells[(cells.balls_before > 0) & (cells.balls_before <= 120) & (cells.wkts_before < 10) & (cells.n >= 20)]
    result = fit_dl_standard(cells.balls_before, cells.wkts_before, cells.y, cells.n)
    return result.params, {"rmse": round(result.rmse, 3), "cells": result.cells, "innings": int(len(complete)),
                           "r_std_120_0": round(float(r_std(120, 0, result.params)), 2)}


def compute(df: pd.DataFrame, params: DLParams, par: pd.DataFrame, runs_model, wkts_model, version: int) -> pd.DataFrame:
    states = prepare_states(df, par, par)
    states["impact"] = impact(states, params)
    states = states.join(win_prob_and_leverage(states, params))
    states = states.join(apply_models(states, runs_model, wkts_model))
    out = states.rename(columns={"id": "delivery_id"})
    out["version"] = version
    return out


def validation_summary(states: pd.DataFrame) -> dict:
    won = (states["winner"] == states["team_bat"]).astype(float)
    decided = states["winner"].notna()
    feed = decided & states["win_prob"].notna() & (states["win_prob"] >= 0)
    no_wide = states["wide"].fillna(0) == 0
    return {
        "balls": int(len(states)),
        "matches": int(states["p_match"].nunique()),
        "wp_model": calibration(states.loc[decided, "wp_before"], won[decided]),
        "wp_model_on_feed_rows": calibration(states.loc[feed, "wp_after"], won[feed]),
        "wp_feed": calibration(states.loc[feed, "win_prob"] / 100.0, won[feed]),
        "mean_raa": round(float(states.loc[no_wide, "raa"].mean()), 5),
        "mean_waa": round(float(states.loc[no_wide, "waa"].mean()), 5),
    }


def _copy_into(table: str, frame: pd.DataFrame, columns: list, cursor) -> None:
    buf = io.StringIO()
    frame[columns].to_csv(buf, index=False, header=False, na_rep="\\N", float_format="%.5g")
    buf.seek(0)
    cursor.copy_expert(f"COPY {table} ({', '.join(columns)}) FROM STDIN WITH (FORMAT csv, NULL '\\N')", buf)


def write_full(params: DLParams, par: pd.DataFrame, balls: pd.DataFrame, validation: dict, version: int) -> None:
    migration = (ROOT / "scripts" / "migrations" / "003_primer_metrics.sql").read_text()
    raw = _engine().raw_connection()
    try:
        cur = raw.cursor()
        cur.execute(migration)
        cur.execute("DELETE FROM metric_models WHERE version = %s AND format = %s AND gender = %s", (version, FORMAT, GENDER))
        cur.execute(
            "INSERT INTO metric_models (version, format, gender, params, validation) VALUES (%s, %s, %s, %s, %s)",
            (version, FORMAT, GENDER, json.dumps({"dl": params.to_dict(), "wp_exponent": WP_EXPONENT,
                                                   "excluded_competitions": list(EXCLUDED_COMPETITIONS)}),
             json.dumps(validation)),
        )
        cur.execute("DELETE FROM match_par WHERE format = %s AND gender = %s", (FORMAT, GENDER))
        par_rows = par.assign(format=FORMAT, gender=GENDER, version=version)
        _copy_into("match_par", par_rows, ["p_match", "format", "gender", "par", "lam", "par_source", "version"], cur)
        # TRUNCATE rather than DELETE: no dead tuples for 2.4M rows, and this table is men's T20
        # only for now. (Add a format column and a per-format delete when ODI metrics arrive.)
        cur.execute("TRUNCATE ball_metrics")
        _copy_into("ball_metrics", balls, BALL_COLUMNS, cur)
        raw.commit()
    except Exception:
        raw.rollback()
        raise
    finally:
        raw.close()


def run_full(args) -> None:
    t0 = time.time()
    df = _cached_history(args.cache, max_age_hours=None)  # a refit's export is reused between runs, by design
    log.info("deliveries: %s (%.0fs)", len(df), time.time() - t0)

    params, dl_summary = fit_dl(df)
    log.info("DL fit: %s", dl_summary)
    par = compute_par_scores(first_innings_table(df))
    par["lam"] = solve_lambda(par["par"].values, params)

    states = prepare_states(df, par, par)
    runs_model, wkts_model = fit_models(states)
    save_models(runs_model, wkts_model, MODELS_DIR)
    (MODELS_DIR / f"dl_params_v{args.version}.json").write_text(json.dumps(params.to_dict(), indent=2))

    balls = compute(df, params, par, runs_model, wkts_model, args.version)
    validation = {"dl": dl_summary, **validation_summary(balls)}
    log.info("validation: %s", json.dumps(validation))
    if args.write:
        write_full(params, par, balls, validation, args.version)
        log.info("wrote %s balls, %s match pars (%.0fs)", len(balls), len(par), time.time() - t0)


def run_incremental(args) -> None:
    engine = _engine()
    params, version = _stored_model()
    with engine.connect() as conn:
        from sqlalchemy import text

        todo = [r[0] for r in conn.execute(text("""
            SELECT DISTINCT dd.p_match FROM delivery_details dd
            WHERE dd.format = :f AND dd.gender = :g
              AND dd.competition <> ALL(:excluded)
              AND (CAST(:m AS text[]) IS NULL AND NOT EXISTS (SELECT 1 FROM ball_metrics bm WHERE bm.p_match = dd.p_match)
                   OR dd.p_match = ANY(CAST(:m AS text[])))
        """), {"f": FORMAT, "g": GENDER, "excluded": list(EXCLUDED_COMPETITIONS),
               "m": args.matches.split(",") if args.matches else None})]
    log.info("matches without metrics: %s", len(todo))
    if not todo:
        return

    # Par needs the whole bucket history, so recompute it over everything; only the new matches'
    # pars are written -- stored pars for older matches stay fixed for this model version.
    # --cache shares this export with the `cricsheet` step that follows in the nightly run.
    # A rescore (--matches) follows a fix to those matches' balls: always from a fresh export.
    # Always a fresh export (the balls may have changed since any saved one); --cache only saves it for the
    # `cricsheet` step that follows in the nightly run.
    history = _cached_history(None if args.matches else args.cache, read=False)
    par = compute_par_scores(first_innings_table(history))
    par["lam"] = solve_lambda(par["par"].values, params)
    new_par = par[par["p_match"].isin(todo)]

    df = history[history["p_match"].isin(todo)]
    runs_model, wkts_model = load_models(MODELS_DIR)
    balls = compute(df, params, new_par, runs_model, wkts_model, version)
    log.info("scored %s balls in %s matches", len(balls), balls["p_match"].nunique())
    gaps = balls[balls["feed_gap"]].groupby(["p_match", "inns"]).size()
    for (m, inns), n in gaps.items():
        log.warning("feed gap: match %s innings %s has %s ball(s) after missing balls; scored from their own state", m, inns, n)
    if not args.write:
        return
    raw = engine.raw_connection()
    try:
        cur = raw.cursor()
        ids = tuple(new_par["p_match"].astype(str))
        if args.matches:  # a rescore replaces what's stored
            cur.execute("DELETE FROM ball_metrics WHERE p_match IN %s", (ids,))
        cur.execute("DELETE FROM match_par WHERE p_match IN %s", (ids,))
        _copy_into("match_par", new_par.assign(format=FORMAT, gender=GENDER, version=version),
                   ["p_match", "format", "gender", "par", "lam", "par_source", "version"], cur)
        _copy_into("ball_metrics", balls, BALL_COLUMNS, cur)
        raw.commit()
    except Exception:
        raw.rollback()
        raise
    finally:
        raw.close()


CRICSHEET_COLUMNS = ["delivery_id", "p_match", "provisional", "inns", "seq", "over", "ball", "bat", "bowl", "team_bat", "wide",
                       "noball", "out", "exp_runs", "exp_wkts", "raa", "waa", "impact", "wp_before", "wp_after",
                       "wpa", "leverage", "par", "version"]
CHECK_COLUMNS = ["p_match", "status", "balls_cricsheet", "balls_feed", "par_cricsheet", "par_feed",
                 "max_batter_impact_diff", "max_bowler_impact_diff", "max_batter_wpa_diff", "max_bowler_wpa_diff",
                 "detail"]
# Matches whose overs or target were cut, as the feed recorded them (any innings with a set allotment
# under 120 balls, or a chase target other than the first-innings total + 1).
RAIN_SQL = """
    WITH first AS (
        SELECT p_match, MAX(inns_runs) AS total FROM delivery_details
        WHERE p_match = ANY(:ids) AND inns = 1 GROUP BY p_match
    )
    SELECT DISTINCT dd.p_match FROM delivery_details dd
    LEFT JOIN first ON first.p_match = dd.p_match
    WHERE dd.p_match = ANY(:ids)
      AND ((dd.max_balls > 0 AND dd.max_balls < 120)
           OR (dd.inns = 2 AND NULLIF(dd.target, '')::numeric > 0 AND NULLIF(dd.target, '')::numeric <> first.total + 1))
"""
FEED_ROWS_SQL = """
    SELECT dd.p_match, dd.inns, dd.bat, dd.bowl, COALESCE(dd.wide, 0) AS wide, bm.impact, bm.wpa,
           ROW_NUMBER() OVER (PARTITION BY dd.p_match, dd.inns ORDER BY dd.over, dd.ball, dd.id) AS seq
    FROM delivery_details dd JOIN ball_metrics bm ON bm.delivery_id = dd.id
    WHERE dd.p_match = ANY(:ids)
"""


def _read(sql: str, params: dict) -> pd.DataFrame:
    """A READ ONLY query into a frame."""
    from sqlalchemy import text

    with _engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        df = pd.read_sql(text(sql), conn, params=params)
        conn.rollback()
    return df


def _stored_model():
    from sqlalchemy import text

    with _engine().connect() as conn:
        row = conn.execute(text(
            "SELECT params, version FROM metric_models WHERE format = :f AND gender = :g ORDER BY version DESC LIMIT 1"
        ), {"f": FORMAT, "g": GENDER}).fetchone()
    if row is None:
        raise SystemExit("No stored metric model: run `full --write` first.")
    stored = row[0] if isinstance(row[0], dict) else json.loads(row[0])
    return DLParams.from_dict(stored["dl"]), row[1]


CACHE_MAX_AGE_HOURS = 6


def _cached_history(path, need=(), max_age_hours=CACHE_MAX_AGE_HOURS, read=True) -> pd.DataFrame:
    """
    The full feed export, read from / saved to `path` when given (.pkl, or parquet if pyarrow is installed). A saved
    export is reused only within CACHE_MAX_AGE_HOURS (one nightly run's steps) and only if it has every match in
    `need`; otherwise it is exported afresh. Keep `path` somewhere only this job writes: a pickle runs code on load.
    """
    if not path:
        return export_deliveries()
    pickled = str(path).endswith(".pkl")
    fresh = read and Path(path).exists() and (max_age_hours is None or
                                     time.time() - Path(path).stat().st_mtime < max_age_hours * 3600)
    if fresh:
        history = pd.read_pickle(path) if pickled else pd.read_parquet(path)
        if set(map(str, need)) <= set(history["p_match"]):
            return history
        log.info("cached export lacks matches to score: exporting again")
    history = export_deliveries()
    try:
        history.to_pickle(path) if pickled else history.to_parquet(path, index=False)
    except Exception as exc:  # a cache only: never fail the step that needed the export
        log.warning("could not save the export to %s: %r", path, exc)
    return history


def score_cricsheet(ids: list, history: pd.DataFrame, chase_targets: Optional[pd.DataFrame] = None) -> tuple:
    """Score Cricsheet's balls for these matches with the stored models: (balls, par rows)."""
    from services.metrics.cricsheet_balls import CRICSHEET_SQL, cricsheet_frame, match_keys

    params, version = _stored_model()
    raw = _read(CRICSHEET_SQL, {"ids": ids})
    matches = _read("SELECT id, date, venue, competition FROM matches WHERE format = :f AND gender = :g",
                    {"f": FORMAT, "g": GENDER})
    matches["id"] = matches["id"].astype(str)
    targets = matches[matches["id"].isin(set(map(str, ids)))]
    if chase_targets is None:
        chase_targets = _read("SELECT * FROM cricsheet_innings_targets WHERE match_id = ANY(:ids)", {"ids": ids})
    cs = cricsheet_frame(raw, match_keys(history, matches, targets), chase_targets)
    if cs.empty:
        return cs, pd.DataFrame(columns=["p_match", "par", "lam"])
    # The par buckets as the feed will see them: its history, plus these matches' own first innings.
    inn = first_innings_table(history)
    pool = pd.concat([inn[~inn["p_match"].isin(set(ids))], first_innings_table(cs)], ignore_index=True)
    par = compute_par_scores(pool)
    par["lam"] = solve_lambda(par["par"].values, params)
    par = par[par["p_match"].isin(ids)]
    runs_model, wkts_model = load_models(MODELS_DIR)
    balls = compute(cs, params, par, runs_model, wkts_model, version)
    return balls, par


def run_cricsheet(args) -> None:
    """
    Metrics from Cricsheet balls for men's T20s the feed does not cover (migration 041):
      * default: recent matches Cricsheet has and the feed has not delivered (matches.data_source =
        'cricsheet'), stored as provisional until `verify` checks them against the feed's;
      * --pre2015: the 2005-2014 matches, which only Cricsheet has; stored for good.
    --matches scores given ids instead; with --compare (any match the feed has too) it compares the result
    with the feed's stored metrics and writes nothing -- the backtest for this mode. Every run logs how well
    the win probabilities are calibrated against the actual results.
    """
    from services.metrics.cricsheet_balls import compare_all

    if args.matches:
        ids = args.matches.split(",")
    else:
        scope = "m.date < '2015-01-01'" if args.pre2015 else "m.data_source = 'cricsheet'"
        ids = list(_read(f"""
            SELECT m.id FROM matches m
            WHERE m.format = :f AND m.gender = :g AND {scope}
              AND m.competition <> ALL(:excluded)
              AND EXISTS (SELECT 1 FROM deliveries d WHERE d.match_id = m.id)
              AND NOT EXISTS (SELECT 1 FROM ball_metrics bm WHERE bm.p_match = m.id)
              -- Unscored, or scored before its chase target arrived (backfill_cricsheet_targets.py / the loader).
              AND (NOT EXISTS (SELECT 1 FROM cricsheet_ball_metrics p WHERE p.p_match = m.id)
                   OR EXISTS (SELECT 1 FROM cricsheet_innings_targets t WHERE t.match_id = m.id
                              AND t.added_at > (SELECT MAX(p.scored_at) FROM cricsheet_ball_metrics p
                                                WHERE p.p_match = m.id)))
        """, {"f": FORMAT, "g": GENDER, "excluded": list(EXCLUDED_COMPETITIONS)})["id"].astype(str))
    log.info("Cricsheet matches to score: %s", len(ids))
    if not ids:
        return
    history = _cached_history(args.cache, need=())
    chase_targets = pd.read_csv(args.targets_csv, dtype={"match_id": str}) if args.targets_csv else None
    balls, par = score_cricsheet(ids, history, chase_targets)
    log.info("scored %s balls in %s matches", len(balls), balls["p_match"].nunique() if len(balls) else 0)
    if balls.empty:
        return
    # matches.winner carries today's franchise names ("Delhi Capitals"), the balls the names of the day
    # ("Delhi Daredevils"): compare them standardised, or 2008's winners all read as losers.
    from team_standardization import canonical_team

    decided = balls["winner"].notna() & (balls["winner"] != "")
    won = (balls["winner"].map(canonical_team) == balls["team_bat"].map(canonical_team)).astype(float)
    log.info("win probability calibration against results: %s", calibration(balls.loc[decided, "wp_before"], won[decided]))

    if args.compare:
        feed = _read(FEED_ROWS_SQL, {"ids": ids})
        feed["p_match"] = feed["p_match"].astype(str)
        par_feed = _read("SELECT p_match, par FROM match_par WHERE p_match = ANY(:ids)", {"ids": ids})
        rain = _read(RAIN_SQL, {"ids": ids})["p_match"].astype(str)
        result = compare_all(balls, feed, dict(zip(par["p_match"], par["par"])),
                             dict(zip(par_feed["p_match"].astype(str), par_feed["par"])), ids, rain)
        _report(result)
        if args.out:
            result.to_json(args.out, orient="records", indent=1)
            log.info("comparison written to %s", args.out)
        return
    if not args.write:
        return
    # The feed covers 2015 on: a match from then is provisional until the feed has it.
    balls["provisional"] = balls["year"] >= 2015
    balls["out"] = balls["out"].astype(bool)
    raw = _engine().raw_connection()
    try:
        cur = raw.cursor()
        cur.execute("DELETE FROM cricsheet_ball_metrics WHERE p_match IN %s", (tuple(ids),))
        _copy_into("cricsheet_ball_metrics", balls, CRICSHEET_COLUMNS, cur)
        raw.commit()
    except Exception:
        raw.rollback()
        raise
    finally:
        raw.close()
    log.info("wrote Cricsheet metrics for %s matches (%s provisional)", balls["p_match"].nunique(),
             balls.loc[balls["provisional"], "p_match"].nunique())


RECHECK_DAYS = 7
SETTLE_DAYS = 21


def _settle_unmatched(args) -> None:
    """
    Provisional rows the feed has not delivered SETTLE_DAYS after the match (an associate T20I it does not cover)
    become final: provisional = FALSE, so the label goes and saved/posted content may use them.
    """
    if not args.write:
        return
    with _engine().begin() as conn:
        from sqlalchemy import text

        n = conn.execute(text("""
            UPDATE cricsheet_ball_metrics p SET provisional = FALSE
            WHERE p.provisional
              AND NOT EXISTS (SELECT 1 FROM ball_metrics bm WHERE bm.p_match = p.p_match)
              AND EXISTS (SELECT 1 FROM matches m WHERE m.id = p.p_match AND m.date < CURRENT_DATE - :d)
        """), {"d": SETTLE_DAYS}).rowcount
    if n:
        log.info("settled %s provisional balls the feed never delivered (older than %s days)", n, SETTLE_DAYS)


def run_verify(args) -> None:
    """
    Matches with provisional metrics that the feed now has scored: compare, record the check, and drop the
    provisional rows of the ones that agree (rows of matches that differ stay for inspection).
    """
    from services.metrics.cricsheet_balls import compare_all

    prov = _read("""
        SELECT p.* FROM cricsheet_ball_metrics p
        WHERE p.provisional AND EXISTS (SELECT 1 FROM ball_metrics bm WHERE bm.p_match = p.p_match)
          -- Checked once when it agrees; one that differed is checked again nightly until RECHECK_DAYS after it was scored, since the feed
          -- may still complete or rebuild the match (repair_grown_matches); after that its rows stay for inspection.
          AND NOT EXISTS (SELECT 1 FROM cricsheet_metric_checks c
                          WHERE c.p_match = p.p_match AND c.checked_at >= p.scored_at
                            AND (c.status = 'match' OR p.scored_at < now() - make_interval(days => :recheck)))
    """, {"recheck": RECHECK_DAYS})
    _settle_unmatched(args)
    ids = sorted(prov["p_match"].astype(str).unique())
    log.info("provisional matches the feed has now scored: %s", len(ids))
    if not ids:
        return
    prov["p_match"] = prov["p_match"].astype(str)
    feed = _read(FEED_ROWS_SQL, {"ids": ids})
    feed["p_match"] = feed["p_match"].astype(str)
    par_feed = _read("SELECT p_match, par FROM match_par WHERE p_match = ANY(:ids)", {"ids": ids})
    par_prov = prov.groupby("p_match")["par"].first().to_dict()
    rain = _read(RAIN_SQL, {"ids": ids})["p_match"].astype(str)
    result = compare_all(prov, feed, par_prov, dict(zip(par_feed["p_match"].astype(str), par_feed["par"])), ids, rain)
    _report(result)
    if not args.write:
        return
    rows = result.assign(detail=result["detail"].map(lambda d: json.dumps(_finite(d), allow_nan=False)))
    # Rain games are recorded but not kept: they cannot agree ball by ball, and the feed's version replaces them.
    agreed = tuple(result.loc[result["status"].isin(["match", "rain"]), "p_match"])
    raw = _engine().raw_connection()
    try:
        cur = raw.cursor()
        cur.execute("DELETE FROM cricsheet_metric_checks WHERE p_match IN %s", (tuple(ids),))
        _copy_into("cricsheet_metric_checks", rows, CHECK_COLUMNS, cur)
        if agreed:
            cur.execute("DELETE FROM cricsheet_ball_metrics WHERE p_match IN %s", (agreed,))
        raw.commit()
    except Exception:
        raw.rollback()
        raise
    finally:
        raw.close()
    log.info("recorded %s checks; dropped provisional rows of %s matching matches", len(rows), len(agreed))


def _finite(value):
    """NaN/inf -> None, recursively: Postgres JSONB has no NaN, and one would fail the whole check."""
    if isinstance(value, dict):
        return {k: _finite(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_finite(v) for v in value]
    if isinstance(value, float) and not np.isfinite(value):
        return None
    return value


def _report(result: pd.DataFrame) -> None:
    if result.empty:
        return
    log.info("status: %s", result["status"].value_counts().to_dict())
    for col in ("max_batter_impact_diff", "max_bowler_impact_diff", "max_batter_wpa_diff", "max_bowler_wpa_diff"):
        s = result[col].dropna()
        if len(s):
            log.info("%s: median %.3f, 95th pct %.3f, max %.3f", col, s.median(), s.quantile(0.95), s.max())
    for r in result[result["status"] != "match"].head(15).itertuples(index=False):
        log.warning("%s %s: balls %s/%s, par %s/%s, batter impact %s, bowler impact %s",
                    r.p_match, r.status, r.balls_cricsheet, r.balls_feed, r.par_cricsheet, r.par_feed,
                    r.max_batter_impact_diff, r.max_bowler_impact_diff)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mode", choices=["full", "incremental", "cricsheet", "verify"])
    parser.add_argument("--compare", action="store_true",
                        help="cricsheet: compare with the feed's stored metrics for these matches; no writes")
    parser.add_argument("--pre2015", action="store_true",
                        help="cricsheet: score the 2005-2014 men's T20s (only Cricsheet has them) instead of recent ones")
    parser.add_argument("--targets-csv", help="cricsheet: chase targets from this CSV (backfill_cricsheet_targets.py "
                                              "--csv) instead of cricsheet_innings_targets")
    parser.add_argument("--out", help="cricsheet --compare: write the comparison to this JSON file")
    parser.add_argument("--write", action="store_true", help="write to the database (default: compute and report only)")
    parser.add_argument("--version", type=int, default=1, help="model version for a full run")
    parser.add_argument("--cache", help="path (.pkl, or parquet) to keep the full feed export between runs and steps; one lacking a match to score is exported afresh")
    parser.add_argument("--matches", help="incremental: rescore these match ids (comma-separated), replacing their metrics")
    args = parser.parse_args()
    {"full": run_full, "incremental": run_incremental, "cricsheet": run_cricsheet, "verify": run_verify}[args.mode](args)


if __name__ == "__main__":
    main()
