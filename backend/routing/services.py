import math
import time
from datetime import datetime, timezone

import requests
from django.core.cache import cache

UA = {"User-Agent": "weather-truck-router/1.0 (coding assessment)"}
M_PER_MILE = 1609.344
TRUCK_TIME_FACTOR = 1.15  # OSRM demo uses car speeds; trucks are slower
FORECAST_DAYS = 5


def geocode(query, field = "location"):
    key = "geo:" + query.strip().lower()
    hit = cache.get(key)
    if hit:
        return hit
    r = requests.get(
        "https://nominatim.openstreetmap.org/search",
        params={"q": query, "format": "json", "limit": 1},
        headers=UA, timeout=10,
    )
    r.raise_for_status()
    data = r.json()
    if not data:
        raise ValueError(f"Could not find {field}' {query}'.Check the spelling or add the state, e.g. Dallas, TX.")
    out = {"label": data[0]["display_name"], "lat": float(data[0]["lat"]), "lon": float(data[0]["lon"])}
    cache.set(key, out, 86400)
    return out

OSRM_HOSTS = [
    "https://router.project-osrm.org/route/v1/driving",
    "https://routing.openstreetmap.de/routed-car/route/v1/driving",  # [Guessing] public mirror, verify it loads
]


def _osrm(points, alternatives=False):
    path = ";".join(f"{lon},{lat}" for lat, lon in points)
    params = {"alternatives": "3" if alternatives else "false", "overview": "full",
              "geometries": "geojson", "steps": "false"}
    last = None
    for attempt in range(2):
        for base in OSRM_HOSTS:
            try:
                r = requests.get(f"{base}/{path}", params=params, headers=UA, timeout=30)
                r.raise_for_status()
                data = r.json()
            except (requests.RequestException, ValueError) as e:
                last = e
                continue
            if data.get("code") != "Ok":
                raise ValueError("Routing failed: " + data.get("message", data.get("code", "unknown")))
            return [{
                "coords": [(lat, lon) for lon, lat in rt["geometry"]["coordinates"]],
                "distance_miles": rt["distance"] / M_PER_MILE,
                "duration_s": rt["duration"] * TRUCK_TIME_FACTOR,
            } for rt in data["routes"]]
        time.sleep(2)
    raise requests.RequestException(f"Routing service unreachable: {str(last)[:150]}")

def _similar(a, b, tol_miles=4.0, share=0.9):
    """True if route a stays within tol_miles of route b for most of its length."""
    sa = a["coords"][::max(1, len(a["coords"]) // 40)]
    sb = b["coords"][::max(1, len(b["coords"]) // 400)]
    close = sum(1 for p in sa if min(haversine_miles(p, q) for q in sb) < tol_miles)
    return close / len(sa) >= share


def get_routes(o, d):
    key = f"routes2:{o['lat']:.4f},{o['lon']:.4f}:{d['lat']:.4f},{d['lon']:.4f}"
    hit = cache.get(key)
    if hit:
        return hit
    a, b = (o["lat"], o["lon"]), (d["lat"], d["lon"])
    routes = _osrm([a, b], alternatives=True)[:3]

    if len(routes) < 3:
        fastest = min(r["duration_s"] for r in routes)
        mid_lat, mid_lon = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        k = math.cos(math.radians(mid_lat))
        dx, dy = (b[1] - a[1]) * k, b[0] - a[0]
        n = math.hypot(dx, dy) or 1
        px, py = -dy / n, dx / n  # unit vector perpendicular to the straight line
        for frac in (0.12, -0.12, 0.25, -0.25):
            if len(routes) >= 3:
                break
            off = frac * n
            via = (mid_lat + py * off, mid_lon + px * off / k)
            try:
                cand = _osrm([a, via, b])[0]
            except (ValueError, requests.RequestException):
                continue
            if cand["duration_s"] > fastest * 1.6:
                continue
            if any(_similar(cand, r) for r in routes):
                continue
            routes.append(cand)

    routes.sort(key=lambda r: r["duration_s"])
    cache.set(key, routes, 3600)
    return routes


def haversine_miles(a, b):
    R = 3958.8
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * R * math.asin(math.sqrt(h))


def sample_along(coords, step_miles):
    """Points every step_miles along a polyline, including start and end.
    Returns ([(lat, lon, mile)], total_miles)."""
    cum = [0.0]
    for i in range(1, len(coords)):
        cum.append(cum[-1] + haversine_miles(coords[i - 1], coords[i]))
    total = cum[-1]
    pts, target, j = [], 0.0, 1
    while target < total:
        while j < len(cum) - 1 and cum[j] < target:
            j += 1
        seg = cum[j] - cum[j - 1]
        t = 0 if seg == 0 else (target - cum[j - 1]) / seg
        lat = coords[j - 1][0] + t * (coords[j][0] - coords[j - 1][0])
        lon = coords[j - 1][1] + t * (coords[j][1] - coords[j - 1][1])
        pts.append((lat, lon, target))
        target += step_miles
    pts.append((coords[-1][0], coords[-1][1], total))
    return pts, total

PREC = 1  # ~7 miles: nearby checkpoints and heat points share one weather lookup


def wx_key(lat, lon):
    return f"{round(lat, PREC):.{PREC}f},{round(lon, PREC):.{PREC}f}"


def _get_with_retry(url, params):
    last = None
    for attempt in range(4):
        try:
            r = requests.get(url, params=params, headers=UA, timeout=30)
        except requests.RequestException as e:
            last = e
            time.sleep(3 * (attempt + 1))
            continue
        if r.status_code == 429:
            reason = ""
            try:
                reason = r.json().get("reason", "")
            except ValueError:
                pass
            if "hourly" in reason.lower() or "daily" in reason.lower():
                raise ValueError(f"Weather API quota reached: {reason}. Wait and retry later.")
            last = f"429 {reason}"
        elif r.status_code >= 500:
            last = f"{r.status_code} server error"
        else:
            r.raise_for_status()
            return r.json()
        time.sleep(3 * (attempt + 1))
    raise ValueError(f"Weather service is temporarily unavailable ({last}). Wait a minute and try again.")


def fetch_weather(points):
    """points: iterable of (lat, lon). Returns {wx_key: hourly series}. Cached 1 hour per location."""
    out, missing = {}, {}
    for lat, lon in points:
        k = wx_key(lat, lon)
        if k in out or k in missing:
            continue
        hit = cache.get("wx:" + k)
        if hit:
            out[k] = hit
        else:
            missing[k] = tuple(float(x) for x in k.split(","))

    items = list(missing.items())
    for i in range(0, len(items), 10):
        batch = items[i:i + 10]
        data = _get_with_retry(
            "https://api.open-meteo.com/v1/forecast",
            {
                "latitude": ",".join(str(p[1][0]) for p in batch),
                "longitude": ",".join(str(p[1][1]) for p in batch),
                "hourly": "wind_speed_10m,rain,showers,snowfall",
                "wind_speed_unit": "mph",
                "precipitation_unit": "inch",
                "timezone": "UTC",
                "forecast_days": FORECAST_DAYS,
            },
        )
        if isinstance(data, dict):
            data = [data]
        for (k, _), loc in zip(batch, data):
            h = loc["hourly"]
            start = datetime.strptime(h["time"][0], "%Y-%m-%dT%H:%M").replace(tzinfo=timezone.utc)
            series = {
                "start_ts": start.timestamp(),
                "wind": [v or 0 for v in h["wind_speed_10m"]],
                "rain": [(a or 0) + (b or 0) for a, b in zip(h["rain"], h["showers"])],
                "snow": [v or 0 for v in h["snowfall"]],
            }
            cache.set("wx:" + k, series, 3600)
            out[k] = series
        time.sleep(0.5)
    return out

def weather_at(series, when):
    """Weather for the hour nearest `when` (aware datetime). Returns (wind, rain, snow, in_range)."""
    idx = round((when.timestamp() - series["start_ts"]) / 3600)
    in_range = 0 <= idx < len(series["wind"])
    idx = max(0, min(idx, len(series["wind"]) - 1))
    return series["wind"][idx], series["rain"][idx], series["snow"][idx], in_range