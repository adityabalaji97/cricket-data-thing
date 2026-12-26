"""Linking Cricsheet's short names by player id (scripts/link_short_names.py)."""
from scripts.link_short_names import plan, read_register

CSV = "identifier,name,unique_name,key_cricinfo,key_cricinfo_2,key_cricinfo_3\n" + "\n".join([
    "a,SK Warne,SK Warne,8166,,", "b,S Ramesh,S Ramesh,33066,,", "c,S Ramesh,S Ramesh (2),99,,",
    "d,V Kohli,V Kohli,253802,,", "e,I Khan,I Khan,7,,", "f,V Suryavanshi,V Suryavanshi,1408688,,", "g,A Dawson,A Dawson,5,,"])


def test_links_by_id_and_leaves_what_is_unclear():
    register, shared = read_register(CSV)
    names = {8166: "Shane Warne", 33066: "Sadagoppan Ramesh", 253802: "Virat Kohli", 7: "Imraan Khan",
             1408688: "Vaibhav Suryavanshi", 5: "Alan Dawson", 6: "Alan Dawson", 1: "Not Registered"}
    aliases = [("V Kohli", "Virat Kohli"), ("I Khan", "Imran Khan"), ("Vaibhav Suryavanshi", "Vaibhav Sooryavanshi")]
    add, left = plan(names, register, shared, aliases)
    assert add == [("SK Warne", "Shane Warne"), ("V Suryavanshi", "Vaibhav Sooryavanshi")]
    assert {short: why for short, _, why in left} == {
        "S Ramesh": "short name shared", "I Khan": "already Imran Khan", "A Dawson": "full name shared"}
    assert plan(names, register, shared, aliases, only={253802}) == ([], [])
