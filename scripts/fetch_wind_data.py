"""
Fetch tonight's wind conditions per ballpark from covers.com and classify
each as blowing OUT (helping fly balls carry -- any direction) or blowing IN,
using each park's rough outfield orientation (ballpark_orientations.py).

Deliberately simplified to blowing-out-vs-in rather than claiming a specific
"blowing out to left/right" direction: we don't have precise enough per-park
orientation data to safely make that finer claim (see the caveat in
ballpark_orientations.py). This coarser call is still genuinely useful and
much less likely to be wrong.
"""
import math
import re
import sys

import pandas as pd
import requests
from bs4 import BeautifulSoup

from ballpark_orientations import BALLPARK_ORIENTATION

WEATHER_URL = "https://www.covers.com/sport/mlb/weather"

PARK_NAME_TO_TEAM = {
    "Chase Field": "Arizona Diamondbacks",
    "Truist Park": "Atlanta Braves",
    "Oriole Park at Camden Yards": "Baltimore Orioles",
    "Fenway Park": "Boston Red Sox",
    "Wrigley Field": "Chicago Cubs",
    "Rate Field": "Chicago White Sox",
    "Great American Ball Park": "Cincinnati Reds",
    "Progressive Field": "Cleveland Guardians",
    "Coors Field": "Colorado Rockies",
    "Comerica Park": "Detroit Tigers",
    "Daikin Park": "Houston Astros",
    "Kauffman Stadium": "Kansas City Royals",
    "Angel Stadium": "Los Angeles Angels",
    "UNIQLO Field at Dodger Stadium": "Los Angeles Dodgers",
    "loanDepot park": "Miami Marlins",
    "American Family Field": "Milwaukee Brewers",
    "Target Field": "Minnesota Twins",
    "Citi Field": "New York Mets",
    "Yankee Stadium": "New York Yankees",
    "Citizens Bank Park": "Philadelphia Phillies",
    "PNC Park": "Pittsburgh Pirates",
    "Petco Park": "San Diego Padres",
    "Oracle Park": "San Francisco Giants",
    "T-Mobile Park": "Seattle Mariners",
    "Busch Stadium": "St. Louis Cardinals",
    "Tropicana Field": "Tampa Bay Rays",
    "Globe Life Field": "Texas Rangers",
    "Rogers Centre": "Toronto Blue Jays",
    "Nationals Park": "Washington Nationals",
    "Sutter Health Park": "Athletics",  # orientation unknown, excluded below
}

COMPASS_TO_DEGREES = {
    "N": 0, "NNE": 22.5, "NE": 45, "ENE": 67.5, "E": 90, "ESE": 112.5,
    "SE": 135, "SSE": 157.5, "S": 180, "SSW": 202.5, "SW": 225, "WSW": 247.5,
    "W": 270, "WNW": 292.5, "NW": 315, "NNW": 337.5,
}


def fetch_page() -> str:
    resp = requests.get(WEATHER_URL, headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
    resp.raise_for_status()
    return resp.text


def parse_wind(html: str) -> pd.DataFrame:
    soup = BeautifulSoup(html, "lxml")
    rows = []
    for brick in soup.select(".covers-coversweatherPage-fieldBrickDetails"):
        name_el = brick.select_one(".covers-coversweatherPage-fieldName")
        if not name_el:
            continue
        park_name = name_el.get_text(strip=True)

        speed_match = re.search(r"Wind:\s*([\d.]+)\s*mph", brick.get_text(" ", strip=True))
        wind_speed = float(speed_match.group(1)) if speed_match else None

        container = brick.find_previous_sibling(
            "div", class_="covers-coversweather-fieldContainer"
        )
        direction = None
        if container:
            icon = container.select_one(".covers-coversweather-windDirectionIcon")
            if icon and icon.get("src"):
                direction = icon["src"].rsplit("/", 1)[-1].replace(".png", "").upper()

        rows.append({"park_name": park_name, "wind_speed_mph": wind_speed, "wind_from": direction})

    return pd.DataFrame(rows)


def classify(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["team"] = df["park_name"].map(PARK_NAME_TO_TEAM)
    df["park_orientation_deg"] = df["team"].map(BALLPARK_ORIENTATION)
    df = df.dropna(subset=["park_orientation_deg", "wind_from", "wind_speed_mph"]).copy()

    df["wind_from_deg"] = df["wind_from"].map(COMPASS_TO_DEGREES)
    df = df.dropna(subset=["wind_from_deg"])

    blow_toward_deg = (df["wind_from_deg"] + 180) % 360
    angle_diff = (blow_toward_deg - df["park_orientation_deg"]).abs() % 360
    angle_diff = angle_diff.where(angle_diff <= 180, 360 - angle_diff)

    df["out_component_mph"] = df["wind_speed_mph"] * angle_diff.apply(lambda a: math.cos(math.radians(a)))

    # covers.com lists multiple forecast readings per park (different times of
    # day) with no reliable way to pick the one nearest first pitch, so we
    # average them into one representative reading per team/park tonight.
    agg = df.groupby(["team", "park_name"], as_index=False).agg(
        wind_speed_mph=("wind_speed_mph", "mean"),
        wind_from=("wind_from", lambda s: s.mode().iat[0]),
        out_component_mph=("out_component_mph", "mean"),
    )
    agg["classification"] = agg["out_component_mph"].apply(lambda x: "Blowing out" if x > 0 else "Blowing in")
    return agg.sort_values("out_component_mph", ascending=False).reset_index(drop=True)


def main():
    print("Fetching wind data from covers.com...", file=sys.stderr)
    html = fetch_page()
    parsed = parse_wind(html)
    print(f"Parsed {len(parsed)} ballpark entries", file=sys.stderr)

    classified = classify(parsed)
    excluded = parsed[~parsed["park_name"].map(PARK_NAME_TO_TEAM).isin(BALLPARK_ORIENTATION)]

    print(f"\nTop 5 blowing OUT (best for home runs):")
    print(classified.head(5)[["team", "park_name", "wind_speed_mph", "wind_from", "out_component_mph"]].to_string(index=False))
    print(f"\nTop 5 blowing IN (worst for home runs):")
    print(classified.tail(5)[["team", "park_name", "wind_speed_mph", "wind_from", "out_component_mph"]].to_string(index=False))

    classified.to_csv("data/wind_conditions_tonight.csv", index=False)
    print(f"\nWrote {len(classified)} rows to data/wind_conditions_tonight.csv "
          f"({len(excluded)} parks excluded: unknown orientation or missing data)")


if __name__ == "__main__":
    main()
