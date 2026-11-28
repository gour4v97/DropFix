import math
import sqlite3


def haversine(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Distance in meters between two lat/lng points."""
    R = 6_371_000
    rlat1, rlat2 = math.radians(lat1), math.radians(lat2)
    dlat = math.radians(lat2 - lat1)
    dlng = math.radians(lng2 - lng1)
    a = math.sin(dlat / 2) ** 2 + math.cos(rlat1) * math.cos(rlat2) * math.sin(dlng / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1 - a)))


def find_duplicate(category: str, lat: float, lng: float, conn: sqlite3.Connection) -> sqlite3.Row | None:
    """Return nearest unresolved complaint with same category within 100m, or None."""
    rows = conn.execute(
        "SELECT * FROM complaints WHERE category = ? AND status != 'resolved'",
        (category,),
    ).fetchall()
    matches = [
        (dist, row)
        for row in rows
        if (dist := haversine(lat, lng, row["lat"], row["lng"])) <= 100.0
    ]
    return min(matches, key=lambda item: item[0])[1] if matches else None
