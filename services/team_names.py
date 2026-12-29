"""
Sides that have changed their name: one side, one history, one rating. Old name -> the name it is filed under. A side that went back to
an old name (the Barbados Tridents, in 2026) is still one side, so which of the two it is filed under doesn't matter.
"""
from __future__ import annotations

from typing import Dict, List

RENAMED: Dict[str, str] = {
    "Royal Challengers Bangalore": "Royal Challengers Bengaluru", "Kings XI Punjab": "Punjab Kings",
    "Delhi Daredevils": "Delhi Capitals", "Rising Pune Supergiant": "Rising Pune Supergiants",
    "Barbados Tridents": "Barbados Royals", "St Lucia Zouks": "St Lucia Kings", "St Lucia Stars": "St Lucia Kings",
    "Trinidad & Tobago Red Steel": "Trinbago Knight Riders", "Birmingham Bears": "Warwickshire",
    "Sharjah Warriors": "Sharjah Warriorz",
    # One side under two spellings or names. The Dhaka franchises of other years are other owners' sides, and stay apart.
    # Swaziland, six T20Is in 2021, is left apart from Eswatini: joining them would move 440 T20I ratings to correct one small side.
    "Kerala": "Keralam", "Himachal": "Himachal Pradesh", "Dhaka Capital": "Dhaka Capitals",
    "Negambo Cricket Club": "Negombo Cricket Club",
    # The Hundred's new owners, 2026
    "Oval Invincibles (Men)": "MI London (Men)", "Manchester Originals (Men)": "Manchester Super Giants (Men)",
    "Northern Superchargers (Men)": "Sunrisers Leeds (Men)",
}


def one_name(team: str) -> str:
    return RENAMED.get(team, team)


def other_names(team: str) -> List[str]:
    """Every name the side has played under, this one first."""
    now = one_name(team)
    return [team, *(n for n in (now, *(old for old, new in RENAMED.items() if new == now)) if n != team)]
