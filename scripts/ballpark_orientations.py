"""
Rough home-plate-to-center-field compass orientation for MLB ballparks, used
to classify tonight's wind as blowing OUT (helping fly balls carry, any
direction) vs blowing IN (any direction), given a park's outfield direction.

IMPORTANT CAVEAT: no single authoritative source with precise per-park
compass degrees could be found (checked Baseball Almanac, Clem's Baseball,
a couple of academic/hobbyist stadium-orientation pages, and The Hardball
Times -- all either show diagrams with no numbers, or only discuss a
handful of parks by name). These values are a best-effort compilation from
general, widely-documented stadium knowledge (most MLB parks cluster
N-through-NE per MLB Rule 1.04's non-binding recommendation, with a few
well-known outliers called out below). They're precise enough for a coarse
"blowing out vs blowing in" call, which is why that's the only classification
this project makes -- NOT precise enough to safely claim "blowing out to
left" vs "blowing out to right", which was deliberately descoped for that
reason. Treat as approximate; correct if you find better sourcing.

Azimuth convention: degrees clockwise from North (0=N, 90=E, 180=S, 270=W),
direction from home plate toward center field.
"""

# team name matches the "team" field used elsewhere in this project (from
# MLB Stats API team names)
BALLPARK_ORIENTATION = {
    "Arizona Diamondbacks": 5,
    "Atlanta Braves": 35,
    "Baltimore Orioles": 30,
    "Boston Red Sox": 45,
    "Chicago Cubs": 30,
    "Chicago White Sox": 155,  # known outlier -- faces roughly SSE
    "Cincinnati Reds": 5,
    "Cleveland Guardians": 10,
    "Colorado Rockies": 20,
    "Detroit Tigers": 25,
    "Houston Astros": 35,
    "Kansas City Royals": 20,
    "Los Angeles Angels": 25,
    "Los Angeles Dodgers": 15,
    "Miami Marlins": 0,
    "Milwaukee Brewers": 40,
    "Minnesota Twins": 25,
    "New York Mets": 30,
    "New York Yankees": 10,
    "Philadelphia Phillies": 15,
    "Pittsburgh Pirates": 325,  # known outlier -- faces roughly NW, toward the skyline
    "San Diego Padres": 340,
    "San Francisco Giants": 90,  # confirmed "faces due east" in multiple sources
    "Seattle Mariners": 25,
    "St. Louis Cardinals": 35,
    "Tampa Bay Rays": 90,
    "Texas Rangers": 35,
    "Toronto Blue Jays": 10,
    "Washington Nationals": 40,
    # Athletics' interim home (Sacramento) omitted -- orientation not
    # confidently known; games there are simply excluded from wind ranking.
}
