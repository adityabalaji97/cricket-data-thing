# venue_standardization.py
from database import get_database_connection
from sqlalchemy import text

from ground_names import BY_CITY, MERGED

# Consolidated and simplified venue mappings
VENUE_STANDARDIZATION = {
    # Delhi
    'Arun Jaitley Stadium': 'Feroz Shah Kotla',
    'Arun Jaitley Stadium, Delhi': 'Feroz Shah Kotla',
    
    # Mumbai
    'Brabourne Stadium, Mumbai': 'Brabourne Stadium',
    'Dr DY Patil Sports Academy, Mumbai': 'Dr DY Patil Sports Academy',
    'Wankhede Stadium, Mumbai': 'Wankhede Stadium',
    
    # Bengaluru
    'M Chinnaswamy Stadium, Bengaluru': 'M Chinnaswamy Stadium',
    'M.Chinnaswamy Stadium': 'M Chinnaswamy Stadium',
    
    # Chennai
    'MA Chidambaram Stadium, Chepauk, Chennai': 'MA Chidambaram Stadium',
    'MA Chidambaram Stadium, Chepauk': 'MA Chidambaram Stadium',
    'MA Chidambaram Stadium, Chennai': 'MA Chidambaram Stadium',
    
    # Pune
    'Maharashtra Cricket Association Stadium, Pune': 'Maharashtra Cricket Association Stadium',
    'Subrata Roy Sahara Stadium': 'Maharashtra Cricket Association Stadium',
    
    # Punjab
    'Punjab Cricket Association IS Bindra Stadium, Mohali': 'Punjab Cricket Association IS Bindra Stadium',
    'Punjab Cricket Association IS Bindra Stadium, Mohali, Chandigarh': 'Punjab Cricket Association IS Bindra Stadium',
    'Punjab Cricket Association Stadium, Mohali': 'Punjab Cricket Association IS Bindra Stadium',
    'Punjab Cricket Association IS Bindra Stadium, Chandigarh': 'Punjab Cricket Association IS Bindra Stadium',
    'Punjab Cricket Association Stadium, Chandigarh': 'Punjab Cricket Association IS Bindra Stadium',
    
    # Hyderabad
    'Rajiv Gandhi International Stadium, Uppal, Hyderabad': 'Rajiv Gandhi International Stadium',
    'Rajiv Gandhi International Stadium, Uppal': 'Rajiv Gandhi International Stadium',
    'Rajiv Gandhi International Stadium, Hyderabad': 'Rajiv Gandhi International Stadium',
    
    # Ahmedabad
    'Narendra Modi Stadium, Ahmedabad': 'Narendra Modi Stadium',
    'Sardar Patel Stadium, Motera': 'Narendra Modi Stadium',
    
    # Kolkata
    'Eden Gardens, Kolkata': 'Eden Gardens',
    
    # Dharamsala
    'Himachal Pradesh Cricket Association Stadium, Dharamsala': 'Himachal Pradesh Cricket Association Stadium',
    
    # Jaipur
    'Sawai Mansingh Stadium, Jaipur': 'Sawai Mansingh Stadium',
    
    # Lucknow
    'Bharat Ratna Shri Atal Bihari Vajpayee Ekana Cricket Stadium, Lucknow': 'Ekana Cricket Stadium',
    'Bharat Ratna Shri Atal Bihari Vajpayee Ekana Cricket Stadium': 'Ekana Cricket Stadium',
    
    # Visakhapatnam
    'Dr. Y.S. Rajasekhara Reddy ACA-VDCA Cricket Stadium, Visakhapatnam': 'Dr. Y.S. Rajasekhara Reddy ACA-VDCA Cricket Stadium',
    
    # Mullanpur / New Chandigarh (same stadium)
    'Maharaja Yadavindra Singh International Cricket Stadium, New Chandigarh': 'Maharaja Yadavindra Singh International Cricket Stadium, Mullanpur',

    # UAE Venues
    'Sheikh Zayed Stadium': 'Zayed Cricket Stadium',
    'Sheikh Zayed Stadium, Abu Dhabi': 'Zayed Cricket Stadium',
    'Zayed Cricket Stadium, Abu Dhabi': 'Zayed Cricket Stadium',
}

CITY_TO_VENUE = {
    "Ahmedabad": "Narendra Modi Stadium",
    "Ahmadabad": "Narendra Modi Stadium",
    "Motera": "Narendra Modi Stadium",
    "Kolkata": "Eden Gardens",
    "Calcutta": "Eden Gardens",
    "Chennai": "MA Chidambaram Stadium",
    "Chepauk": "MA Chidambaram Stadium",
    "Bangalore": "M Chinnaswamy Stadium",
    "Bengaluru": "M Chinnaswamy Stadium",
    "Hyderabad": "Rajiv Gandhi International Stadium",
    "Delhi": "Feroz Shah Kotla",
    "Jaipur": "Sawai Mansingh Stadium",
    "Lucknow": "Ekana Cricket Stadium",
    "Mohali": "Punjab Cricket Association IS Bindra Stadium",
    "Chandigarh": "Punjab Cricket Association IS Bindra Stadium",
    "Mullanpur": "Maharaja Yadavindra Singh International Cricket Stadium, Mullanpur",
    "Guwahati": "Barsapara Cricket Stadium, Guwahati",
    "Dharamsala": "Himachal Pradesh Cricket Association Stadium",
    "Dharamshala": "Himachal Pradesh Cricket Association Stadium",
    "Ranchi": "JSCA International Stadium Complex, Ranchi",
    "Indore": "Holkar Cricket Stadium, Indore",
    "Pune": "Maharashtra Cricket Association Stadium",
    "Rajkot": "Saurashtra Cricket Association Stadium, Rajkot",
    "Visakhapatnam": "Dr. Y.S. Rajasekhara Reddy ACA-VDCA Cricket Stadium",
    "Vizag": "Dr. Y.S. Rajasekhara Reddy ACA-VDCA Cricket Stadium",
    "Mumbai": "Wankhede Stadium",
    "Wankhede": "Wankhede Stadium",
    "Chinnaswamy": "M Chinnaswamy Stadium",
    "Kotla": "Feroz Shah Kotla",
    "Raipur": "Shaheed Veer Narayan Singh International Stadium, Raipur",
    "Cuttack": "Barabati Stadium, Cuttack",
    "Nagpur": "Vidarbha Cricket Association Stadium, Jamtha, Nagpur",
    "Thiruvananthapuram": "Greenfield International Stadium, Thiruvananthapuram",
}

from database import get_database_connection
from sqlalchemy import text

# Parse the provided list into a dictionary
NEW_VENUES = {
    'Amini Park': 'Amini Park, Port Moresby',
    'Arnos Vale Ground, Kingstown': 'Arnos Vale Ground, Kingstown, St Vincent',
    'Barabati Stadium': 'Barabati Stadium, Cuttack',
    'Barsapara Cricket Stadium': 'Barsapara Cricket Stadium, Guwahati',
    'Bay Oval': 'Bay Oval, Mount Maunganui',
    'Bellerive Oval': 'Bellerive Oval, Hobart',
    'Brabourne Stadium': 'Brabourne Stadium, Mumbai',
    'Bready': 'Bready Cricket Club, Magheramason, Bready',
    'Bready Cricket Club, Magheramason': 'Bready Cricket Club, Magheramason, Bready',
    'Brisbane Cricket Ground, Woolloongabba': 'Brisbane Cricket Ground, Woolloongabba, Brisbane',
    'Central Broward Regional Park Stadium Turf Ground': 'Central Broward Regional Park Stadium Turf Ground, Lauderhill',
    'Civil Service Cricket Club, Stormont': 'Civil Service Cricket Club, Stormont, Belfast',
    'College Field': 'College Field, St Peter Port',
    'County Ground': 'County Ground, Bristol',
    'Darren Sammy National Cricket Stadium, St Lucia': 'Daren Sammy National Cricket Stadium, Gros Islet, St Lucia',
    'Desert Springs Cricket Ground': 'Desert Springs Cricket Ground, Almeria',
    'Eden Park': 'Eden Park, Auckland',
    'Edgbaston': 'Edgbaston, Birmingham',
    'Gaddafi Stadium': 'Gaddafi Stadium, Lahore',
    'Gahanga International Cricket Stadium. Rwanda': 'Gahanga International Cricket Stadium, Rwanda',
    'Grange Cricket Club Ground, Raeburn Place': 'Grange Cricket Club Ground, Raeburn Place, Edinburgh',
    'Grange Cricket Club, Raeburn Place': 'Grange Cricket Club Ground, Raeburn Place, Edinburgh',
    'Greenfield International Stadium': 'Greenfield International Stadium, Thiruvananthapuram',
    'Hagley Oval': 'Hagley Oval, Christchurch',
    'Holkar Cricket Stadium': 'Holkar Cricket Stadium, Indore',
    'Indian Association Ground': 'Indian Association Ground, Singapore',
    'JSCA International Stadium Complex': 'JSCA International Stadium Complex, Ranchi',
    'Kennington Oval': 'Kennington Oval, London',
    'Kensington Oval, Bridgetown': 'Kensington Oval, Bridgetown, Barbados',
    'King George V Sports Ground': 'King George V Sports Ground, Castel',
    'Kingsmead': 'Kingsmead, Durban',
    'M Chinnaswamy Stadium': 'M Chinnaswamy Stadium, Bangalore',
    'MA Chidambaram Stadium': 'MA Chidambaram Stadium, Chennai',
    'Manuka Oval': 'Manuka Oval, Canberra',
    'Maple Leaf North-West Ground': 'Maple Leaf North-West Ground, King City',
    'McLean Park': 'McLean Park, Napier',
    'Mission Road Ground, Mong Kok': 'Mission Road Ground, Mong Kok, Hong Kong',
    'Moara Vlasiei Cricket Ground': 'Moara Vlasiei Cricket Ground, Ilfov County',
    'National Cricket Stadium, Grenada': 'National Cricket Stadium, St George\'s, Grenada',
    'Newlands': 'Newlands, Cape Town',
    'Old Trafford': 'Old Trafford, Manchester',
    'Providence Stadium': 'Providence Stadium, Guyana',
    'Queens Sports Club': 'Queens Sports Club, Bulawayo',
    'R Premadasa Stadium': 'R.Premadasa Stadium, Khettarama, Colombo',
    'R Premadasa Stadium, Colombo': 'R.Premadasa Stadium, Khettarama, Colombo',
    'R.Premadasa Stadium, Khettarama': 'R.Premadasa Stadium, Khettarama, Colombo',
    'Riverside Ground': 'Riverside Ground, Chester-le-Street',
    'Sabina Park, Kingston': 'Sabina Park, Kingston, Jamaica',
    'Saurashtra Cricket Association Stadium': 'Saurashtra Cricket Association Stadium, Rajkot',
    'Seddon Park': 'Seddon Park, Hamilton',
    # Seddon Park under its sponsors' names (one ODI each, 2001 and 2003). National Stadium, Hamilton is in Bermuda.
    'Westpac Park, Hamilton': 'Seddon Park, Hamilton',
    'WestpacTrust Park, Hamilton': 'Seddon Park, Hamilton',
    'Shaheed Veer Narayan Singh International Stadium': 'Shaheed Veer Narayan Singh International Stadium, Raipur',
    'Shere Bangla National Stadium': 'Shere Bangla National Stadium, Mirpur',
    'Sir Vivian Richards Stadium, North Sound': 'Sir Vivian Richards Stadium, North Sound, Antigua',
    'Sky Stadium': 'Sky Stadium, Wellington',
    # One ground, four names (WestpacTrust, Westpac, Sky, then Hnry from 2026): Sky Stadium, as the data mostly says.
    'Hnry Stadium': 'Sky Stadium, Wellington',
    'Hnry Stadium, Wellington': 'Sky Stadium, Wellington',
    'Westpac Stadium': 'Sky Stadium, Wellington',
    'Westpac Stadium, Wellington': 'Sky Stadium, Wellington',
    'WestpacTrust Stadium, Wellington': 'Sky Stadium, Wellington',
    'Sophia Gardens': 'Sophia Gardens, Cardiff',
    'Sportpark Het Schootsveld': 'Sportpark Het Schootsveld, Deventer',
    'Sportpark Maarschalkerweerd': 'Sportpark Maarschalkerweerd, Utrecht',
    'Sportpark Westvliet': 'Sportpark Westvliet, The Hague',
    'St George\'s Park': 'St George\'s Park, Gqeberha',
    'SuperSport Park': 'SuperSport Park, Centurion',
    'Sylhet Stadium': 'Sylhet International Cricket Stadium',
    'Terdthai Cricket Ground': 'Terdthai Cricket Ground, Bangkok',
    'The Rose Bowl': 'The Rose Bowl, Southampton',
    'The Village, Malahide': 'The Village, Malahide, Dublin',
    'The Wanderers Stadium': 'The Wanderers Stadium, Johannesburg',
    'Trent Bridge': 'Trent Bridge, Nottingham',
    'Tribhuvan University International Cricket Ground': 'Tribhuvan University International Cricket Ground, Kirtipur',
    'United Cricket Club Ground': 'United Cricket Club Ground, Windhoek',
    'University Oval': 'University Oval, Dunedin',
    'Vidarbha Cricket Association Stadium, Jamtha': 'Vidarbha Cricket Association Stadium, Jamtha, Nagpur',
    'Wanderers': 'Wanderers Cricket Ground, Windhoek',
    'Wanderers Cricket Ground': 'Wanderers Cricket Ground, Windhoek',
    'Wankhede Stadium': 'Wankhede Stadium, Mumbai',
    'Warner Park, Basseterre': 'Warner Park, Basseterre, St Kitts',
    'Warner Park, St Kitts': 'Warner Park, Basseterre, St Kitts',
    'Windsor Park, Roseau': 'Windsor Park, Roseau, Dominica',
    'Zahur Ahmed Chowdhury Stadium': 'Zahur Ahmed Chowdhury Stadium, Chattogram'
}

ADDITIONAL_VENUES = {
    'Aurora Stadium': 'Aurora Stadium, Launceston',
    'Basin Reserve': 'Basin Reserve, Wellington',
    'Boland Park': 'Boland Park, Paarl',
    'Brian Lara Stadium, Tarouba': 'Brian Lara Stadium, Tarouba, Trinidad',
    'Brisbane Cricket Ground': 'Brisbane Cricket Ground, Woolloongabba, Brisbane',
    'Daren Sammy National Cricket Stadium, Gros Islet': 'Daren Sammy National Cricket Stadium, Gros Islet, St Lucia',
    'Docklands Stadium': 'Docklands Stadium, Melbourne',
    'Eden Park Outer Oval': 'Eden Park Outer Oval, Auckland',
    'Grace Road': 'Grace Road, Leicester',
    'Headingley': 'Headingley, Leeds',
    'International Sports Stadium': 'International Sports Stadium, Coffs Harbour',
    'Lord\'s': 'Lord\'s, London',
    'Mahinda Rajapaksa International Cricket Stadium, Sooriyawewa': 'Mahinda Rajapaksa International Cricket Stadium, Sooriyawewa, Hambantota',
    'Merchant Taylors\' School Ground': 'Merchant Taylors\' School Ground, Northwood',
    'Molyneux Park': 'Molyneux Park, Alexandra',
    'National Cricket Stadium, St George\'s': 'National Cricket Stadium, St George\'s, Grenada',
    'Pukekura Park': 'Pukekura Park, New Plymouth',
    'Queen\'s Park': 'Queen\'s Park Oval, Port of Spain, Trinidad',
    'Queen\'s Park Oval, Port of Spain': 'Queen\'s Park Oval, Port of Spain, Trinidad',
    'Radlett Cricket Club': 'Radlett Cricket Club, Radlett',
    'Saxton Oval': 'Saxton Oval, Nelson',
    'Sheikh Abu Naser Stadium': 'Sheikh Abu Naser Stadium, Khulna',
    'Simonds Stadium, South Geelong': 'Simonds Stadium, South Geelong, Victoria',
    'St Lawrence Ground': 'St Lawrence Ground, Canterbury',
    'The Cooper Associates County Ground': 'The Cooper Associates County Ground, Taunton',
    'Kent County Cricket Ground' : 'The Kent County Cricket Ground',
    'Zahur Ahmed Chowdhury Stadium, Chittagong' : 'Zahur Ahmed Chowdhury Stadium, Chattogram',
    'UKM-YSD Cricket Oval, Bangi' : 'YSD-UKM Cricket Oval, Bangi'
}

# Snapshot the curated original mapping before merging in the auto-imported
# venue lists; original canonicals are the source of truth for direction
# (e.g. 'M Chinnaswamy Stadium' is the canonical, not 'M Chinnaswamy Stadium,
# Bangalore'). NEW_VENUES later sometimes extends these canonicals into
# city-suffixed long forms — that's the chain bug we fix below.
_ORIGINAL_VENUE_STANDARDIZATION = dict(VENUE_STANDARDIZATION)
_ORIGINAL_CANONICALS = {v for v in _ORIGINAL_VENUE_STANDARDIZATION.values() if v}


def _filter_and_invert_extensions(secondary, original_canonicals):
    """Drop entries that extend an original canonical (key is canonical,
    value is a longer city-suffixed form) and invert them so that any rows
    previously normalized to the long form get migrated back to the short
    canonical."""
    result = {}
    for k, v in secondary.items():
        if not k or not v:
            continue
        if k in original_canonicals and v not in original_canonicals:
            result.setdefault(v, k)
        else:
            result[k] = v
    return result


_FIXED_NEW_VENUES = _filter_and_invert_extensions(NEW_VENUES, _ORIGINAL_CANONICALS)
_FIXED_ADDITIONAL_VENUES = _filter_and_invert_extensions(ADDITIONAL_VENUES, _ORIGINAL_CANONICALS)

VENUE_STANDARDIZATION = {
    **_ORIGINAL_VENUE_STANDARDIZATION,
    **_FIXED_NEW_VENUES,
    **_FIXED_ADDITIONAL_VENUES,
}


def _build_resolved_canonical(mapping):
    """Forward-chain each key to its terminal, with cycle protection. Also
    folds in destination-only nodes as identity so the resolved map can
    serve as the alias index (every known variant -> canonical)."""
    resolved = {}
    for start in mapping:
        if start in resolved:
            continue
        chain = []
        cur = start
        while cur in mapping and cur not in chain:
            chain.append(cur)
            nxt = mapping[cur]
            if nxt == cur or len(chain) > 12:
                break
            cur = nxt
        for node in chain:
            resolved[node] = cur
        resolved.setdefault(cur, cur)
    for v in mapping.values():
        if v:
            resolved.setdefault(v, v)
    return resolved


# One name for each ground (ground_names.py) has the last word; a name that hides several grounds is left to the city.
VENUE_STANDARDIZATION.update(MERGED)
for _name in {*MERGED.values(), *BY_CITY}:
    VENUE_STANDARDIZATION.pop(_name, None)
RESOLVED_VENUE_CANONICAL = _build_resolved_canonical(VENUE_STANDARDIZATION)
VENUE_STANDARDIZATION = {raw: name for raw, name in RESOLVED_VENUE_CANONICAL.items() if raw != name}
CITY_TO_VENUE = {city: RESOLVED_VENUE_CANONICAL.get(name, name) for city, name in CITY_TO_VENUE.items()}


def standardize_venues():
    """Batched UPDATE that normalizes both matches.venue and
    delivery_details.ground using RESOLVED_VENUE_CANONICAL. Skips identity
    mappings, so it is idempotent on re-run."""
    engine, SessionLocal = get_database_connection()
    session = SessionLocal()

    pairs = [(raw, canonical) for raw, canonical in RESOLVED_VENUE_CANONICAL.items() if raw != canonical]
    if not pairs:
        print("No non-identity venue mappings; nothing to do.")
        session.close()
        return

    values_sql = ", ".join(f"(:r{i}, :c{i})" for i in range(len(pairs)))
    params = {}
    for i, (raw, canonical) in enumerate(pairs):
        params[f"r{i}"] = raw
        params[f"c{i}"] = canonical

    try:
        # Tests have tables of their own (migration 050).
        tests = [("tests.matches", "venue"), ("tests.delivery_details", "ground")]
        if not session.execute(text("SELECT to_regclass('tests.matches')")).scalar():
            tests = []
        for table, column in [("matches", "venue"), ("delivery_details", "ground"), *tests]:
            before = session.execute(
                text(f"SELECT COUNT(DISTINCT {column}) FROM {table} WHERE {column} IS NOT NULL")
            ).scalar()
            update_sql = text(f"""
                UPDATE {table} AS t
                SET {column} = mp.canonical
                FROM (VALUES {values_sql}) AS mp(raw, canonical)
                WHERE t.{column} = mp.raw AND t.{column} IS DISTINCT FROM mp.canonical
            """)
            result = session.execute(update_sql, params)
            session.commit()
            after = session.execute(
                text(f"SELECT COUNT(DISTINCT {column}) FROM {table} WHERE {column} IS NOT NULL")
            ).scalar()
            print(f"[{table}.{column}] rows updated: {result.rowcount}; distinct values {before} -> {after}")

        for raw, cities in BY_CITY.items():  # by the match's city, in both tables
            for city, name in cities.items():
                if name == raw:
                    continue
                session.execute(text("""UPDATE delivery_details d SET ground = :n FROM matches m
                    WHERE m.id = d.p_match AND d.ground = :r AND m.city = :c"""), {"n": name, "r": raw, "c": city})
                session.execute(text("UPDATE matches SET venue = :n WHERE venue = :r AND city = :c"),
                                {"n": name, "r": raw, "c": city})
        session.commit()

        result = session.execute(text("SELECT DISTINCT venue FROM matches WHERE venue IS NOT NULL ORDER BY venue"))
        standardized_venues = [row[0] for row in result]
        print(f"\nFound {len(standardized_venues)} distinct venues after standardization")
        print("\nStandardized venues:")
        for venue in standardized_venues:
            print(f"- {venue}")

    except Exception as e:
        print(f"Error: {e}")
        session.rollback()
        raise
    finally:
        session.close()

def find_similar_venues():
    engine, SessionLocal = get_database_connection()
    session = SessionLocal()
    
    try:
        result = session.execute(text("SELECT DISTINCT venue FROM matches WHERE venue IS NOT NULL"))
        venues = [row[0] for row in result]
        
        from difflib import SequenceMatcher
        similar_venues = []
        for i, venue1 in enumerate(venues):
            for venue2 in venues[i+1:]:
                ratio = SequenceMatcher(None, venue1, venue2).ratio()
                if ratio > 0.8:
                    similar_venues.append((venue1, venue2, ratio))
        
        if similar_venues:
            print("\nPotentially similar venues that might need standardization:")
            for v1, v2, ratio in sorted(similar_venues, key=lambda x: x[2], reverse=True):
                print(f"{ratio:.2f}: '{v1}' <-> '{v2}'")
        
    finally:
        session.close()

if __name__ == "__main__":
    standardize_venues()
    find_similar_venues()
    