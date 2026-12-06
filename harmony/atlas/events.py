"""
Live events — the incident layer.

This is what makes Atlas a news map rather than a picture of roads. Four
independent feeds feed one schema, so the frontend can plot anything the same
way:

    {id, title, category, lat, lon, time, severity, source, url, detail}

Sources:

    USGS      earthquakes, minute by minute, worldwide
    NASA EONET natural events — fires, storms, volcanoes, icebergs, dust
    GDACS     official disaster alerts with an alert level
    news      headlines geocoded against a place gazetteer

The news geocoder is deliberately simple and offline: it matches country and
city names already in the headline against a built-in gazetteer. That is fast,
needs no API quota, and never invents a location. When it cannot place a
headline, the item is left off the map rather than pinned somewhere wrong.
"""

from __future__ import annotations

import datetime as dt
import re
import xml.etree.ElementTree as ET
from typing import Any, Dict, Iterable, List, Optional

from . import cache

GEO_NS = "{http://www.georss.org/georss}"
GDACS_NS = "{http://www.gdacs.org}"

# ---------------------------------------------------------------------------
# Gazetteer — "name|lat|lon", matched case-insensitively against headlines
# ---------------------------------------------------------------------------

_GAZETTEER_RAW = """
pakistan|30.38|69.35
india|22.35|78.66
bangladesh|23.68|90.35
sri lanka|7.87|80.77
nepal|28.39|84.12
afghanistan|33.94|67.71
iran|32.43|53.69
iraq|33.22|43.68
syria|34.80|38.99
turkey|38.96|35.24
saudi arabia|23.89|45.08
yemen|15.55|48.52
oman|21.51|55.92
uae|23.42|53.85
qatar|25.35|51.18
kuwait|29.31|47.48
jordan|30.59|36.24
lebanon|33.85|35.86
israel|31.05|34.85
palestine|31.95|35.23
egypt|26.82|30.80
libya|26.34|17.23
tunisia|33.89|9.54
algeria|28.03|1.66
morocco|31.79|-7.09
sudan|12.86|30.22
ethiopia|9.15|40.49
somalia|5.15|46.20
kenya|-0.02|37.91
tanzania|-6.37|34.89
uganda|1.37|32.29
nigeria|9.08|8.68
ghana|7.95|-1.02
senegal|14.50|-14.45
mali|17.57|-4.00
niger|17.61|8.08
chad|15.45|18.73
cameroon|7.37|12.35
congo|4.04|21.76
south africa|-30.56|22.94
zimbabwe|-19.02|29.15
zambia|-13.13|27.85
mozambique|-18.67|35.53
angola|-11.20|17.87
madagascar|-18.77|46.87
rwanda|-1.94|29.87
burundi|-3.37|29.92
eritrea|15.18|39.78
djibouti|11.83|42.59
mauritania|21.01|-10.94
burkina faso|12.24|-1.56
ivory coast|7.54|-5.55
liberia|6.43|-9.43
sierra leone|8.46|-11.78
guinea|9.95|-9.70
gambia|13.44|-15.31
togo|8.62|0.82
benin|9.31|2.32
gabon|-0.80|11.61
namibia|-22.96|18.49
botswana|-22.33|24.68
malawi|-13.25|34.30
lesotho|-29.61|28.23
eswatini|-26.52|31.47
united kingdom|55.38|-3.44
ireland|53.41|-8.24
france|46.23|2.21
germany|51.17|10.45
spain|40.46|-3.75
portugal|39.40|-8.22
italy|41.87|12.57
netherlands|52.13|5.29
belgium|50.50|4.47
switzerland|46.82|8.23
austria|47.52|14.55
poland|51.92|19.15
czechia|49.82|15.47
slovakia|48.67|19.70
hungary|47.16|19.50
romania|45.94|24.97
bulgaria|42.73|25.49
greece|39.07|21.82
croatia|45.10|15.20
serbia|44.02|21.01
bosnia|43.92|17.68
albania|41.15|20.17
north macedonia|41.61|21.75
slovenia|46.15|14.99
denmark|56.26|9.50
norway|60.47|8.47
sweden|60.13|18.64
finland|61.92|25.75
iceland|64.96|-19.02
estonia|58.60|25.01
latvia|56.88|24.60
lithuania|55.17|23.88
belarus|53.71|27.95
ukraine|48.38|31.17
russia|61.52|105.32
moldova|47.41|28.37
georgia|42.32|43.36
armenia|40.07|45.04
azerbaijan|40.14|47.58
kazakhstan|48.02|66.92
uzbekistan|41.38|64.59
turkmenistan|38.97|59.56
kyrgyzstan|41.20|74.77
tajikistan|38.86|71.28
mongolia|46.86|103.85
china|35.86|104.20
japan|36.20|138.25
south korea|35.91|127.77
north korea|40.34|127.51
taiwan|23.70|120.96
hong kong|22.32|114.17
philippines|12.88|121.77
vietnam|14.06|108.28
thailand|15.87|100.99
malaysia|4.21|101.98
singapore|1.35|103.82
indonesia|-0.79|113.92
myanmar|21.91|95.96
cambodia|12.57|104.99
laos|19.86|102.50
brunei|4.54|114.73
timor-leste|-8.87|125.73
australia|-25.27|133.78
new zealand|-40.90|174.89
papua new guinea|-6.31|143.96
fiji|-17.71|178.07
united states|39.83|-98.58
canada|56.13|-106.35
mexico|23.63|-102.55
guatemala|15.78|-90.23
honduras|15.20|-86.24
el salvador|13.79|-88.90
nicaragua|12.87|-85.21
costa rica|9.75|-83.75
panama|8.54|-80.78
cuba|21.52|-77.78
haiti|18.97|-72.29
dominican republic|18.74|-70.16
jamaica|18.11|-77.30
puerto rico|18.22|-66.59
colombia|4.57|-74.30
venezuela|6.42|-66.59
ecuador|-1.83|-78.18
peru|-9.19|-75.02
bolivia|-16.29|-63.59
brazil|-14.24|-51.93
chile|-35.68|-71.54
argentina|-38.42|-63.62
uruguay|-32.52|-55.77
paraguay|-23.44|-58.44
guyana|4.86|-58.93
suriname|3.92|-56.03
greenland|71.71|-42.60
"""


def _parse_gazetteer(raw: str) -> Dict[str, tuple[float, float]]:
    out: Dict[str, tuple[float, float]] = {}
    for line in raw.strip().splitlines():
        parts = line.split("|")
        if len(parts) != 3:
            continue
        try:
            out[parts[0]] = (float(parts[1]), float(parts[2]))
        except ValueError:
            continue
    return out


GAZETTEER = _parse_gazetteer(_GAZETTEER_RAW)

# City names worth pinning precisely rather than to a country centroid.
CITIES: Dict[str, tuple[float, float]] = {
    "karachi": (24.86, 67.01),
    "lahore": (31.55, 74.34),
    "islamabad": (33.68, 73.05),
    "rawalpindi": (33.60, 73.04),
    "faisalabad": (31.42, 73.08),
    "multan": (30.20, 71.47),
    "peshawar": (34.01, 71.58),
    "quetta": (30.18, 66.99),
    "sargodha": (32.08, 72.67),
    "sialkot": (32.49, 74.53),
    "gujranwala": (32.19, 74.19),
    "hyderabad": (25.39, 68.37),
    "sukkur": (27.70, 68.86),
    "bahawalpur": (29.40, 71.68),
    "delhi": (28.61, 77.21),
    "mumbai": (19.08, 72.88),
    "kolkata": (22.57, 88.36),
    "chennai": (13.08, 80.27),
    "bengaluru": (12.97, 77.59),
    "hyderabad-in": (17.39, 78.49),
    "dhaka": (23.81, 90.41),
    "kabul": (34.56, 69.21),
    "tehran": (35.69, 51.39),
    "baghdad": (33.32, 44.36),
    "damascus": (33.51, 36.29),
    "beirut": (33.89, 35.50),
    "jerusalem": (31.77, 35.21),
    "gaza": (31.50, 34.47),
    "cairo": (30.04, 31.24),
    "istanbul": (41.01, 28.98),
    "ankara": (39.93, 32.86),
    "riyadh": (24.71, 46.68),
    "jeddah": (21.49, 39.19),
    "dubai": (25.20, 55.27),
    "abu dhabi": (24.45, 54.38),
    "doha": (25.29, 51.53),
    "muscat": (23.59, 58.41),
    "tel aviv": (32.09, 34.78),
    "london": (51.51, -0.13),
    "manchester": (53.48, -2.24),
    "birmingham": (52.49, -1.89),
    "glasgow": (55.86, -4.25),
    "dublin": (53.35, -6.26),
    "paris": (48.86, 2.35),
    "marseille": (43.30, 5.37),
    "lyon": (45.76, 4.84),
    "berlin": (52.52, 13.40),
    "munich": (48.14, 11.58),
    "hamburg": (53.55, 9.99),
    "frankfurt": (50.11, 8.68),
    "madrid": (40.42, -3.70),
    "barcelona": (41.39, 2.17),
    "lisbon": (38.72, -9.14),
    "rome": (41.90, 12.50),
    "milan": (45.46, 9.19),
    "naples": (40.85, 14.27),
    "amsterdam": (52.37, 4.90),
    "brussels": (50.85, 4.35),
    "zurich": (47.38, 8.54),
    "geneva": (46.20, 6.14),
    "vienna": (48.21, 16.37),
    "prague": (50.08, 14.44),
    "warsaw": (52.23, 21.01),
    "budapest": (47.50, 19.04),
    "bucharest": (44.43, 26.10),
    "athens": (37.98, 23.73),
    "kyiv": (50.45, 30.52),
    "kharkiv": (49.99, 36.23),
    "odesa": (46.48, 30.73),
    "moscow": (55.76, 37.62),
    "saint petersburg": (59.93, 30.34),
    "stockholm": (59.33, 18.07),
    "oslo": (59.91, 10.75),
    "copenhagen": (55.68, 12.57),
    "helsinki": (60.17, 24.94),
    "reykjavik": (64.15, -21.94),
    "new york": (40.71, -74.01),
    "los angeles": (34.05, -118.24),
    "chicago": (41.88, -87.63),
    "houston": (29.76, -95.37),
    "miami": (25.76, -80.19),
    "washington": (38.91, -77.04),
    "boston": (42.36, -71.06),
    "seattle": (47.61, -122.33),
    "san francisco": (37.77, -122.42),
    "denver": (39.74, -104.99),
    "atlanta": (33.75, -84.39),
    "toronto": (43.65, -79.38),
    "vancouver": (49.28, -123.12),
    "montreal": (45.50, -73.57),
    "calgary": (51.05, -114.07),
    "mexico city": (19.43, -99.13),
    "havana": (23.11, -82.37),
    "port-au-prince": (18.59, -72.31),
    "bogota": (4.71, -74.07),
    "caracas": (10.48, -66.90),
    "quito": (-0.18, -78.47),
    "lima": (-12.05, -77.04),
    "la paz": (-16.49, -68.12),
    "santiago": (-33.45, -70.67),
    "buenos aires": (-34.60, -58.38),
    "sao paulo": (-23.55, -46.63),
    "rio de janeiro": (-22.91, -43.17),
    "brasilia": (-15.79, -47.88),
    "montevideo": (-34.90, -56.16),
    "lagos": (6.52, 3.38),
    "abuja": (9.06, 7.49),
    "nairobi": (-1.29, 36.82),
    "addis ababa": (9.03, 38.74),
    "johannesburg": (-26.20, 28.05),
    "cape town": (-33.92, 18.42),
    "durban": (-29.86, 31.02),
    "accra": (5.60, -0.19),
    "dakar": (14.72, -17.47),
    "kinshasa": (-4.44, 15.27),
    "khartoum": (15.50, 32.56),
    "mogadishu": (2.05, 45.32),
    "casablanca": (33.57, -7.59),
    "algiers": (36.75, 3.06),
    "tunis": (36.81, 10.18),
    "tripoli": (32.89, 13.19),
    "alexandria": (31.20, 29.92),
    "tokyo": (35.68, 139.69),
    "osaka": (34.69, 135.50),
    "beijing": (39.90, 116.41),
    "shanghai": (31.23, 121.47),
    "shenzhen": (22.54, 114.06),
    "guangzhou": (23.13, 113.26),
    "hong kong city": (22.32, 114.17),
    "taipei": (25.03, 121.57),
    "seoul": (37.57, 126.98),
    "pyongyang": (39.04, 125.76),
    "manila": (14.60, 120.98),
    "jakarta": (-6.21, 106.85),
    "surabaya": (-7.25, 112.75),
    "bangkok": (13.76, 100.50),
    "hanoi": (21.03, 105.85),
    "ho chi minh": (10.82, 106.63),
    "kuala lumpur": (3.14, 101.69),
    "yangon": (16.87, 96.20),
    "phnom penh": (11.56, 104.92),
    "colombo": (6.93, 79.86),
    "kathmandu": (27.72, 85.32),
    "male": (4.18, 73.51),
    "sydney": (-33.87, 151.21),
    "melbourne": (-37.81, 144.96),
    "brisbane": (-27.47, 153.03),
    "perth": (-31.95, 115.86),
    "auckland": (-36.85, 174.76),
    "wellington": (-41.29, 174.78),
}


def _find_place(text: str) -> Optional[tuple[str, float, float]]:
    """
    Locate the first known place in a headline.

    Longer names win, so "south korea" beats "korea" and "new york" beats a
    stray "york". Cities are preferred over countries at equal length because
    they are more precise.
    """
    lowered = text.lower()
    best: Optional[tuple[str, float, float, int]] = None

    for name, (lat, lon) in CITIES.items():
        if len(name) > 3 and re.search(rf"\b{re.escape(name)}\b", lowered):
            if best is None or len(name) > best[3]:
                best = (name.title(), lat, lon, len(name))

    for name, (lat, lon) in GAZETTEER.items():
        if re.search(rf"\b{re.escape(name)}\b", lowered):
            if best is None or len(name) > best[3]:
                best = (name.title(), lat, lon, len(name))

    if not best:
        return None
    return best[0], best[1], best[2]


# ---------------------------------------------------------------------------
# Earthquakes
# ---------------------------------------------------------------------------

QUAKE_FEEDS = {
    "significant": "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/significant_month.geojson",
    "m4.5": "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/4.5_day.geojson",
    "m2.5": "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/2.5_day.geojson",
    "all": "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_day.geojson",
}


def earthquakes(level: str = "m4.5") -> List[Dict[str, Any]]:
    """Recent earthquakes, newest first."""
    url = QUAKE_FEEDS.get(level, QUAKE_FEEDS["m4.5"])
    data = cache.fetch_json(url, "quakes")

    out: List[Dict[str, Any]] = []
    for feature in data.get("features", []):
        props = feature.get("properties") or {}
        geometry = feature.get("geometry") or {}
        coords = geometry.get("coordinates") or []
        if len(coords) < 2:
            continue

        magnitude = props.get("mag")
        out.append(
            {
                "id": f"quake-{feature.get('id', props.get('code', ''))}",
                "title": props.get("place") or "Earthquake",
                "category": "earthquake",
                "lat": float(coords[1]),
                "lon": float(coords[0]),
                "depth_km": float(coords[2]) if len(coords) > 2 else None,
                "time": (props.get("time") or 0) / 1000.0,
                "severity": float(magnitude) if magnitude is not None else 0.0,
                "severity_label": f"M{magnitude}",
                "source": "USGS",
                "url": props.get("url") or "",
                "detail": props.get("type", ""),
            }
        )

    out.sort(key=lambda e: e["time"], reverse=True)
    return out


# ---------------------------------------------------------------------------
# NASA EONET — natural events
# ---------------------------------------------------------------------------

EONET_CATEGORIES = {
    "wildfires": "wildfire",
    "severeStorms": "storm",
    "volcanoes": "volcano",
    "floods": "flood",
    "drought": "drought",
    "dustHaze": "dust",
    "seaLakeIce": "ice",
    "icebergs": "iceberg",
    "landslides": "landslide",
    "temperatureExtremes": "heat",
    "manmade": "manmade",
    "snow": "snow",
    "waterColor": "water",
}


def eonet_events(categories: Optional[Iterable[str]] = None, days: int = 20) -> List[Dict[str, Any]]:
    """
    Natural events from NASA's Earth Observatory.

    EONET returns geometry as a list of points or polygons over time; Harmony
    plots the most recent point so the marker sits where the event is now.
    """
    wanted = list(categories) if categories else list(EONET_CATEGORIES.keys())
    out: List[Dict[str, Any]] = []

    for category in wanted:
        url = (
            f"https://eonet.gsfc.nasa.gov/api/v3/categories/{category}"
            f"?status=open&days={days}"
        )
        data = cache.optional(lambda u=url: cache.fetch_json(u, "eonet"), default={})
        if not isinstance(data, dict):
            continue

        for event in data.get("events", []):
            geometry = event.get("geometry") or []
            if not geometry:
                continue

            latest = geometry[-1]
            coords = latest.get("coordinates")
            lat = lon = None

            if latest.get("type") == "Point" and isinstance(coords, list) and len(coords) >= 2:
                lon, lat = float(coords[0]), float(coords[1])
            elif latest.get("type") == "Polygon" and coords:
                ring = coords[0]
                if ring:
                    lon = sum(p[0] for p in ring) / len(ring)
                    lat = sum(p[1] for p in ring) / len(ring)

            if lat is None or lon is None:
                continue

            sources = event.get("sources") or [{}]
            out.append(
                {
                    "id": f"eonet-{event.get('id', '')}",
                    "title": event.get("title", "Natural event"),
                    "category": EONET_CATEGORIES.get(category, "event"),
                    "lat": lat,
                    "lon": lon,
                    "time": _parse_iso(latest.get("date")),
                    "severity": 1.0,
                    "severity_label": category,
                    "source": "NASA EONET",
                    "url": sources[0].get("url", "") if sources else "",
                    "detail": ", ".join(
                        c.get("title", "") for c in event.get("categories", []) if c.get("title")
                    ),
                }
            )

    out.sort(key=lambda e: e["time"], reverse=True)
    return out


def _parse_iso(value: Any) -> float:
    if not isinstance(value, str) or not value:
        return 0.0
    try:
        cleaned = value.replace("Z", "+00:00")
        return dt.datetime.fromisoformat(cleaned).timestamp()
    except ValueError:
        return 0.0


# ---------------------------------------------------------------------------
# GDACS — official disaster alerts
# ---------------------------------------------------------------------------

GDACS_TYPES = {
    "EQ": "earthquake",
    "TC": "storm",
    "FL": "flood",
    "VO": "volcano",
    "DR": "drought",
    "WF": "wildfire",
    "TS": "tsunami",
}


def gdacs_alerts() -> List[Dict[str, Any]]:
    """Disaster alerts with the official green/orange/red level."""
    text = cache.fetch_text("https://www.gdacs.org/xml/rss.xml", "gdacs")
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        raise cache.AtlasError("GDACS sent something I could not read.") from None

    out: List[Dict[str, Any]] = []
    for item in root.iter("item"):
        point = item.find(f"{GEO_NS}point")
        if point is None or not point.text:
            continue

        try:
            lat_text, lon_text = point.text.split()
            lat, lon = float(lat_text), float(lon_text)
        except (ValueError, TypeError):
            continue

        event_type = item.findtext(f"{GDACS_NS}eventtype") or ""
        alert_level = item.findtext(f"{GDACS_NS}alertlevel") or "Green"
        country = item.findtext(f"{GDACS_NS}country") or ""

        out.append(
            {
                "id": f"gdacs-{item.findtext('guid') or id(item)}",
                "title": item.findtext("title") or "Disaster alert",
                "category": GDACS_TYPES.get(event_type, "disaster"),
                "lat": lat,
                "lon": lon,
                "time": _parse_rfc822(item.findtext("pubDate")),
                "severity": {"Red": 3.0, "Orange": 2.0, "Green": 1.0}.get(alert_level, 1.0),
                "severity_label": alert_level,
                "source": "GDACS",
                "url": item.findtext("link") or "",
                "detail": (item.findtext("description") or "")[:280],
                "country": country,
            }
        )

    out.sort(key=lambda e: e["time"], reverse=True)
    return out


def _parse_rfc822(value: Any) -> float:
    if not isinstance(value, str) or not value:
        return 0.0
    for fmt in ("%a, %d %b %Y %H:%M:%S %Z", "%a, %d %b %Y %H:%M:%S %z"):
        try:
            return dt.datetime.strptime(value.replace("GMT", "+0000"), fmt).timestamp()
        except ValueError:
            continue
    return 0.0


# ---------------------------------------------------------------------------
# News — geocoded headlines
# ---------------------------------------------------------------------------

NEWS_FEEDS: List[Dict[str, str]] = [
    {"id": "bbc-world", "name": "BBC World", "url": "https://feeds.bbci.co.uk/news/world/rss.xml"},
    {"id": "aljazeera", "name": "Al Jazeera", "url": "https://www.aljazeera.com/xml/rss/all.xml"},
    {"id": "geo", "name": "Geo News", "url": "https://www.geo.tv/rss/1/1"},
    {"id": "google-world", "name": "Google News", "url": "https://news.google.com/rss?hl=en-US&gl=US&ceid=US:en"},
]

# Words that turn a headline into an incident worth plotting.
INCIDENT_WORDS = {
    "earthquake": "earthquake", "quake": "earthquake", "tremor": "earthquake",
    "flood": "flood", "flooding": "flood", "deluge": "flood",
    "storm": "storm", "cyclone": "storm", "hurricane": "storm", "typhoon": "storm",
    "tornado": "storm", "monsoon": "storm",
    "fire": "wildfire", "wildfire": "wildfire", "blaze": "wildfire",
    "volcano": "volcano", "eruption": "volcano",
    "landslide": "landslide", "mudslide": "landslide",
    "tsunami": "tsunami",
    "drought": "drought", "famine": "drought",
    "explosion": "explosion", "blast": "explosion",
    "attack": "conflict", "strike": "conflict", "war": "conflict",
    "protest": "protest", "riot": "protest",
    "crash": "accident", "collision": "accident", "derail": "accident",
    "outbreak": "health", "epidemic": "health", "virus": "health",
    "heatwave": "heat", "heat": "heat",
    "evacuat": "evacuation", "rescue": "evacuation",
}


def _classify(text: str) -> str:
    lowered = text.lower()
    for word, category in INCIDENT_WORDS.items():
        if word in lowered:
            return category
    return "news"


def _rss_items(url: str, source_name: str, limit: int = 40) -> List[Dict[str, Any]]:
    text = cache.optional(lambda: cache.fetch_text(url, "news"), default="")
    if not text:
        return []

    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return []

    items: List[Dict[str, Any]] = []
    for entry in root.iter("item"):
        title = (entry.findtext("title") or "").strip()
        if not title:
            continue

        link = (entry.findtext("link") or "").strip()
        published = _parse_rfc822(entry.findtext("pubDate"))
        place = _find_place(title)

        if not place:
            continue

        name, lat, lon = place
        items.append(
            {
                "id": f"news-{abs(hash((source_name, title))) % 10**12}",
                "title": title,
                "category": _classify(title),
                "lat": lat,
                "lon": lon,
                "time": published,
                "severity": 1.0,
                "severity_label": name,
                "source": source_name,
                "url": link,
                "detail": "",
            }
        )

        if len(items) >= limit:
            break

    return items


def news_events(feeds: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    """
    Geocoded headlines from every configured feed.

    Headlines that mention no place we know are skipped. A wrong pin is worse
    than no pin.
    """
    selected = [f for f in NEWS_FEEDS if not feeds or f["id"] in feeds]
    out: List[Dict[str, Any]] = []

    for feed in selected:
        out.extend(_rss_items(feed["url"], feed["name"]))

    # A headline can appear in several feeds; keep one copy.
    seen: set[str] = set()
    unique: List[Dict[str, Any]] = []
    for item in out:
        fingerprint = re.sub(r"\W+", "", item["title"].lower())[:60]
        if fingerprint in seen:
            continue
        seen.add(fingerprint)
        unique.append(item)

    unique.sort(key=lambda e: e["time"], reverse=True)
    return unique


def gdelt_events(query: str = "disaster OR earthquake OR flood OR storm", hours: int = 24) -> List[Dict[str, Any]]:
    """
    GDELT's geocoded news index.

    GDELT rate-limits aggressively and blocks some networks outright, so this
    is wrapped as optional: when it is unavailable Harmony simply has fewer
    news pins, not an error.
    """
    url = (
        "https://api.gdeltproject.org/api/v2/geo/geo"
        f"?query={query}&format=GeoJSON&timespan={hours * 60}"
    )
    data = cache.optional(lambda: cache.fetch_json(url, "news"), default=None)
    if not isinstance(data, dict):
        return []

    out: List[Dict[str, Any]] = []
    for feature in data.get("features", []):
        props = feature.get("properties") or {}
        coords = (feature.get("geometry") or {}).get("coordinates") or []
        if len(coords) < 2:
            continue
        name = props.get("name") or "News event"
        out.append(
            {
                "id": f"gdelt-{abs(hash((name, props.get('url', '')))) % 10**12}",
                "title": name,
                "category": _classify(name),
                "lat": float(coords[1]),
                "lon": float(coords[0]),
                "time": _parse_iso(props.get("urlpubtimedate")),
                "severity": float(props.get("count") or 1),
                "severity_label": f"{props.get('count', 1)} reports",
                "source": "GDELT",
                "url": props.get("url", ""),
                "detail": "",
            }
        )
    return out


# ---------------------------------------------------------------------------
# Aggregation
# ---------------------------------------------------------------------------

def incidents(
    include: Optional[List[str]] = None,
    quake_level: str = "m4.5",
    hours: int = 72,
) -> Dict[str, Any]:
    """
    One call, every incident feed, one list.

    Each provider is optional: a blocked or slow source costs Harmony its own
    markers, never the whole map.
    """
    wanted = set(include or ["earthquakes", "eonet", "gdacs", "news"])
    cutoff = dt.datetime.now(dt.timezone.utc).timestamp() - hours * 3600

    events: List[Dict[str, Any]] = []
    sources: List[Dict[str, Any]] = []

    def collect(name: str, fn) -> None:
        try:
            found = fn()
        except cache.AtlasError as exc:
            sources.append({"source": name, "ok": False, "reason": str(exc), "count": 0})
            return
        events.extend(found)
        sources.append({"source": name, "ok": True, "reason": "", "count": len(found)})

    if "earthquakes" in wanted:
        collect("USGS earthquakes", lambda: earthquakes(quake_level))
    if "eonet" in wanted:
        collect("NASA EONET", lambda: eonet_events())
    if "gdacs" in wanted:
        collect("GDACS", gdacs_alerts)
    if "news" in wanted:
        collect("News", news_events)
    if "gdelt" in wanted:
        collect("GDELT", gdelt_events)

    # Old events crowd the map without telling the boss anything new.
    fresh = [e for e in events if e["time"] >= cutoff or e["time"] == 0]

    return {
        "events": fresh,
        "count": len(fresh),
        "sources": sources,
        "categories": _count_by(fresh, "category"),
        "window_hours": hours,
        "generated": dt.datetime.now(dt.timezone.utc).timestamp(),
    }


def _count_by(items: List[Dict[str, Any]], key: str) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for item in items:
        value = str(item.get(key, "other"))
        out[value] = out.get(value, 0) + 1
    return dict(sorted(out.items(), key=lambda kv: kv[1], reverse=True))
