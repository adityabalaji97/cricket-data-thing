"""
Which part of the field a wagon zone is, for the batter who hit it.

The feed numbers the zones by where they are on the plot, clockwise from straight behind the bat, whoever is batting:
1 is just right of straight, 8 just left. Seen that way a right-hander's 1 is fine leg and 8 third man; for a
left-hander it is the other way round, so his zone z is a right-hander's 9 - z. Checked on every shot type since 2023
(28 Dec 2026): with 9 - z a left-hander's cuts, drives, pulls and sweeps go where a right-hander's do.
The website's copy is src/utils/wagonZones.js.
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List

NAMES = {1: "Fine leg", 2: "Square leg", 3: "Midwicket", 4: "Long on", 5: "Long off", 6: "Cover", 7: "Point", 8: "Third man"}


def batter_zone(zone: Any, hand: Any) -> int:
    """The zone as a right-hander would number it: 1 is fine leg and 8 third man for either hand."""
    z = int(zone)
    return 9 - z if hand == "LHB" and 1 <= z <= 8 else z


def as_batter_zones(rows: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Rows grouped by wagon_zone and bat_hand, with each zone put from the batter's side."""
    return [r if r.get("wagon_zone") is None else {**r, "wagon_zone": batter_zone(r["wagon_zone"], r.get("bat_hand"))} for r in rows]


def boundaries_by_zone(rows: Iterable[Dict[str, Any]]) -> Dict[int, int]:
    out: Dict[int, int] = {}
    for r in as_batter_zones(rows):
        z = r.get("wagon_zone")
        if z in NAMES:
            out[z] = out.get(z, 0) + (r.get("fours") or 0) + (r.get("sixes") or 0)
    return out
