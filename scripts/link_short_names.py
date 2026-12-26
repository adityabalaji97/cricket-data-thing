"""
Links the short names Cricsheet uses ("SK Warne") to the feed's full ones ("Shane Warne") in player_aliases, by player
id: Cricsheet's register gives each short name its ESPNcricinfo id, the ball-by-ball feed carries the same id. No name
is guessed. Skipped and listed: a short name two players share, one already linked to someone else, and a full name two
players share.

Linking also joins a player's pre-2015 T20s (kept under the short name) to the rest of his record.

    python scripts/link_short_names.py --tests                  # Test players; a dry run
    python scripts/link_short_names.py --tests --write
    python scripts/link_short_names.py --write                  # everyone in the feed
    --register people.csv                                       # a copy already on disk
"""
from __future__ import annotations

import argparse
import csv
import io
import os
import sys
from collections import Counter, defaultdict
from typing import Dict, Iterable, List, Set, Tuple
from urllib.request import Request, urlopen

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

REGISTER = "https://cricsheet.org/register/people.csv"
SOURCE = "cricsheet_register"


def read_register(text_: str) -> Tuple[Dict[int, str], Counter]:
    """{cricinfo id: short name}, and how many people have each short name (lower case)."""
    ids, count = {}, Counter()
    for row in csv.DictReader(io.StringIO(text_)):
        count[row["name"].lower()] += 1
        for key in ("key_cricinfo", "key_cricinfo_2", "key_cricinfo_3"):
            if (row.get(key) or "").isdigit():
                ids[int(row[key])] = row["name"]
    return ids, count


def plan(names: Dict[int, str], register: Dict[int, str], shared: Counter, aliases: Iterable[Tuple[str, str]],
         only: Set[int] = None) -> Tuple[List[Tuple[str, str]], List[Tuple[str, str, str]]]:
    """([(short, full)] to add, [(short, full, why)] left alone). `names` is every id's main name in the feed."""
    linked = defaultdict(set)
    for short, full in aliases:
        linked[(short or "").lower()].add(full)
    canonical = {f.lower() for fulls in linked.values() for f in fulls if f}
    ids_of = defaultdict(set)
    for pid, name in names.items():
        ids_of[name.lower()].add(pid)
    add, left = [], []
    for pid, name in sorted(names.items()):
        short = register.get(pid)
        if short is None or (only is not None and pid not in only):
            continue
        full = name
        if name.lower() not in canonical and len(linked.get(name.lower(), ())) == 1:
            full = next(iter(linked[name.lower()]))  # the feed's name is itself a variant: link to the one in use
        have = {f.lower() for f in linked.get(short.lower(), ()) if f}
        if short.lower() == full.lower() or full.lower() in have:
            continue
        why = (f"already {', '.join(sorted(linked[short.lower()]))}" if have
               else "short name shared" if shared[short.lower()] > 1
               else "full name shared" if len(ids_of[name.lower()]) > 1
               else "is another player's full name" if ids_of.get(short.lower()) else None)
        (left.append((short, full, why)) if why else add.append((short, full)))
    return add, left


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--tests", action="store_true", help="only players who have played a Test we hold")
    parser.add_argument("--register", help="people.csv already on disk")
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()

    from sqlalchemy import text

    from database import engine, get_session
    from services.player_aliases import refresh_alias_views
    from services.player_identity import strip

    if args.register:
        with open(args.register, encoding="utf-8") as f:
            source = f.read()
    else:
        with urlopen(Request(REGISTER, headers={"User-Agent": "Mozilla/5.0"}), timeout=120) as resp:
            source = resp.read().decode("utf-8")
    register, shared = read_register(source)

    def balls(table: str):
        return f"""SELECT p_bat AS pid, bat AS name FROM {table} WHERE p_bat IS NOT NULL AND COALESCE(bat, '') <> ''
                   UNION ALL SELECT p_bowl, bowl FROM {table} WHERE p_bowl IS NOT NULL AND COALESCE(bowl, '') <> ''"""
    with engine.connect() as conn:
        names: Dict[int, Tuple[int, str]] = {}
        for pid, name, n in conn.execute(text(f"""SELECT pid, {strip('name')} AS name, COUNT(*) FROM (
                {balls('public.delivery_details')} UNION ALL {balls('tests.delivery_details')}) b GROUP BY 1, 2""")):
            if n > names.get(pid, (0, ""))[0]:
                names[pid] = (n, name)
        only = set(conn.execute(text(f"SELECT DISTINCT pid FROM ({balls('tests.delivery_details')}) t")).scalars()) if args.tests else None
        aliases = conn.execute(text("SELECT player_name, alias_name FROM public.player_aliases")).all()
    add, left = plan({p: n for p, (_, n) in names.items()}, register, shared, aliases, only)
    print(f"{len(add)} short names to link; {len(left)} left alone")
    for short, full, why in left:
        print(f"  left: {short} / {full}: {why}")
    if not args.write:
        for short, full in add[:20]:
            print(f"  {short} -> {full}")
        print("dry run: nothing changed")
        return 0
    with engine.begin() as conn:
        for short, full in add:
            conn.execute(text("""INSERT INTO public.player_aliases (player_name, alias_name, source)
                                 VALUES (:s, :f, :src) ON CONFLICT DO NOTHING"""), {"s": short, "f": full, "src": SOURCE})
    refresh_alias_views(next(get_session()))
    print(f"linked {len(add)}. Undo: DELETE FROM player_aliases WHERE source = '{SOURCE}', then refresh the alias views")
    return 0


if __name__ == "__main__":
    sys.exit(main())
