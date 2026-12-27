"""One name for each ground (27 Dec 2026). MERGED: a ground the feeds spell several ways, or renamed since. BY_CITY: one
stored name that is several grounds; the match's city says which. venue_standardization applies both on every load and
scripts/fix_ground_names.py corrected what was stored before."""

MERGED = {
    # England
    "County Ground, Taunton": "The Cooper Associates County Ground, Taunton",
    "The Royal & Sun Alliance County Ground, Bristol": "County Ground, Bristol",
    "County Ground, New Road": "County Ground, New Road, Worcester",
    "College Ground": "College Ground, Cheltenham",
    "Old Deer Park": "Old Deer Park, Richmond",
    "The Kent County Cricket Ground": "Kent County Cricket Ground, Beckenham",
    # India
    "Feroz Shah Kotla, Delhi": "Feroz Shah Kotla",
    "Sardar Patel Stadium, Motera, Ahmedabad": "Narendra Modi Stadium",
    "I.S. Bindra Punjab Cricket Association Stadium, Mohali": "Punjab Cricket Association IS Bindra Stadium",
    "Punjab Cricket Association Stadium, Mohali, Chandigarh": "Punjab Cricket Association IS Bindra Stadium",
    "Andhra Cricket Association-Visakhapatnam District Cricket Association Stadium, Visakhapatnam": "Dr. Y.S. Rajasekhara Reddy ACA-VDCA Cricket Stadium",
    "Ekana International Cricket Stadium, Lucknow": "Ekana Cricket Stadium",
    "Green Park": "Green Park, Kanpur",
    "Nehru Stadium": "Nehru Stadium, Kochi",
    "Nehru Stadium, Poona": "Nehru Stadium, Pune",
    "Niranjan Shah Stadium, Rajkot": "Saurashtra Cricket Association Stadium, Rajkot",
    # Australia, New Zealand
    "Western Australia Cricket Association Ground": "Western Australia Cricket Association Ground, Perth",
    "W.A.C.A. Ground": "Western Australia Cricket Association Ground, Perth",
    "Bundaberg Rum Stadium, Cairns": "Cazaly's Stadium, Cairns",
    "University of Tasmania Stadium, Launceston": "Aurora Stadium, Launceston",
    "Simonds Stadium, South Geelong, Victoria": "GMHBA Stadium, South Geelong, Victoria",
    "Geelong Cricket Ground": "GMHBA Stadium, South Geelong, Victoria",
    "Tony Ireland Stadium": "Tony Ireland Stadium, Townsville",
    "Riverway Stadium, Townsville": "Tony Ireland Stadium, Townsville",
    "Marrara Stadium, Darwin": "Marrara Cricket Ground, Darwin",
    "AMI Stadium": "AMI Stadium, Christchurch",
    "Jade Stadium": "AMI Stadium, Christchurch",
    "Jade Stadium, Christchurch": "AMI Stadium, Christchurch",
    "Queenstown Events Centre": "John Davies Oval, Queenstown",
    # South Africa
    "New Wanderers Stadium": "The Wanderers Stadium, Johannesburg",
    "New Wanderers Stadium, Johannesburg": "The Wanderers Stadium, Johannesburg",
    "St George's Park, Port Elizabeth": "St George's Park, Gqeberha",
    "Crusaders Ground, St George's Park, Port Elizabeth": "St George's Park, Gqeberha",
    "Buffalo Park": "Buffalo Park, East London",
    "Buffalo Park, KuGumpo City": "Buffalo Park, East London",
    "Goodyear Park, Bloemfontein": "Mangaung Oval, Bloemfontein",
    "Chevrolet Park, Bloemfontein": "Mangaung Oval, Bloemfontein",
    "OUTsurance Oval": "Mangaung Oval, Bloemfontein",
    "OUTsurance Oval, Bloemfontein": "Mangaung Oval, Bloemfontein",
    "Mangaung Oval": "Mangaung Oval, Bloemfontein",
    "Boland Bank Park, Paarl": "Boland Park, Paarl",
    "De Beers Diamond Oval": "Diamond Oval, Kimberley",
    "De Beers Diamond Oval, Kimberley": "Diamond Oval, Kimberley",
    "North West Cricket Stadium, Potchefstroom": "Senwes Park, Potchefstroom",
    "Sedgars Park, Potchefstroom": "Senwes Park, Potchefstroom",
    "Senwes Park": "Senwes Park, Potchefstroom",
    # Sri Lanka, Bangladesh, Afghanistan
    "P Sara Oval": "P Sara Oval, Colombo",
    "P Saravanamuttu Stadium, Colombo": "P Sara Oval, Colombo",
    "Chittagong Stadium": "MA Aziz Stadium, Chittagong",
    "Chittagong Divisional Stadium": "Zahur Ahmed Chowdhury Stadium, Chattogram",
    "Bir Shrestha Shahid Ruhul Amin Stadium, Chittagong": "Zahur Ahmed Chowdhury Stadium, Chattogram",
    "Bir Sreshtho Flight Lieutenant Matiur Rahman Stadium, Chattogram": "Zahur Ahmed Chowdhury Stadium, Chattogram",
    "Khan Shaheb Osman Ali Stadium": "Khan Shaheb Osman Ali Stadium, Fatullah",
    "Narayanganj Osmani Stadium, Fatullah": "Khan Shaheb Osman Ali Stadium, Fatullah",
    "Alokozay Kabul International Cricket Ground": "Kabul International Cricket Stadium",
    # West Indies
    "Beausejour Stadium, Gros Islet": "Daren Sammy National Cricket Stadium, Gros Islet, St Lucia",
    "Beausejour Stadium, Gros Islet, St Lucia": "Daren Sammy National Cricket Stadium, Gros Islet, St Lucia",
    "Darren Sammy National Cricket Stadium, Gros Islet": "Daren Sammy National Cricket Stadium, Gros Islet, St Lucia",
    "Darren Sammy National Cricket Stadium, Gros Islet, St Lucia": "Daren Sammy National Cricket Stadium, Gros Islet, St Lucia",
    "Queen's Park (New), St George's, Grenada": "National Cricket Stadium, St George's, Grenada",
    # UAE
    "Sharjah Cricket Association Stadium": "Sharjah Cricket Stadium",
    "Tolerance Oval": "Tolerance Oval, Abu Dhabi",
    "Sheikh Zayed Stadium Nursery 1, Abu Dhabi": "Tolerance Oval, Abu Dhabi",
    "ICC Academy": "ICC Academy, Dubai",
    "ICC Global Cricket Academy": "ICC Academy, Dubai",
    "ICC Global Cricket Academy, Dubai": "ICC Academy, Dubai",
    # Elsewhere
    "Malahide, Dublin": "The Village, Malahide, Dublin",
    "Clontarf Cricket Club Ground, Dublin": "Castle Avenue, Dublin",
    "Grand Prairie Stadium": "Grand Prairie Stadium, Dallas",
    "Maple Leaf North-West Ground, Toronto": "Maple Leaf North-West Ground, King City",
    "Gymkhana Club Ground": "Gymkhana Club Ground, Nairobi",
    "Hazelaarweg": "Hazelaarweg, Rotterdam",
    "Sportpark Westvliet, Voorburg": "Sportpark Westvliet, The Hague",
    "VRA Ground": "VRA Ground, Amstelveen",
    "Kinrara Academy Oval": "Kinrara Academy Oval, Kuala Lumpur",
    "Kyambogo Cricket Oval": "Kyambogo Cricket Oval, Kampala",
    "Bermuda National Stadium": "National Stadium, Hamilton",
    "Independence Park, Port Vila": "Vanuatu Cricket Ground",
    "Vassil Levski National Sports Academy, Sofia": "National Sports Academy, Sofia",
}

_COUNTY = {"Chelmsford": "County Ground, Chelmsford", "Derby": "County Ground, Derby", "Hove": "County Ground, Hove",
           "Brighton": "County Ground, Hove", "Northampton": "County Ground, Northampton",
           "Taunton": "The Cooper Associates County Ground, Taunton", "Bristol": "County Ground, Bristol"}
BY_CITY = {
    "County Ground": _COUNTY,
    "County Ground, Bristol": _COUNTY,
    "National Stadium": {"Karachi": "National Stadium, Karachi", "Hamilton": "National Stadium, Hamilton"},
    "Queen's Park": {"Chesterfield": "Queen's Park, Chesterfield", "Invercargill": "Queen's Park, Invercargill"},
    "Queen's Park Oval, Port of Spain, Trinidad": {"Chesterfield": "Queen's Park, Chesterfield",
                                                   "Invercargill": "Queen's Park, Invercargill"},
}


def ground_name(venue, city=None):
    """The ground's one name."""
    return BY_CITY.get(venue, {}).get(city) or MERGED.get(venue, venue)


def same_ground(name, other, city=None):
    """Whether `other` is a spelling of the ground `name` (its one name), or a stored name that hides several grounds."""
    return ground_name(other, city) == name or other in BY_CITY or other.startswith(name) or name.startswith(other)
