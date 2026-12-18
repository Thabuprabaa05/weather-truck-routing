from datetime import timedelta, timezone
import math

from . import services as sv
from .risk import assess, LEVELS

HEAT_HOURS = 48
MAX_HEAT_POINTS = 90
LATERAL_MILES = (-40, -20, 0, 20, 40)


def iso(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _segment_miles(miles, total):
    """Each checkpoint owns the stretch halfway to its neighbours."""
    n, out = len(miles), []
    for i in range(n):
        start = 0 if i == 0 else (miles[i - 1] + miles[i]) / 2
        end = total if i == n - 1 else (miles[i] + miles[i + 1]) / 2
        out.append(max(end - start, 0))
    return out


def _thin(coords, max_pts=1500):
    step = max(1, len(coords) // max_pts)
    out = coords[::step]
    if out[-1] != coords[-1]:
        out.append(coords[-1])
    return [[round(a, 5), round(b, 5)] for a, b in out]


def _corridor_points(routes, cell_deg):
    """Grid of points along every route plus lateral offsets, one point per grid cell."""
    seen, pts = set(), []
    for r in routes:
        sampled, _ = sv.sample_along(r["coords"], 15)
        for i, (lat, lon, _) in enumerate(sampled):
            if i + 1 < len(sampled):
                nxt, sign = sampled[i + 1], 1
            else:
                nxt, sign = sampled[i - 1], -1
            k = math.cos(math.radians(lat))
            dx, dy = (nxt[1] - lon) * k * sign, (nxt[0] - lat) * sign
            n = math.hypot(dx, dy) or 1
            px, py = -dy / n, dx / n
            for off in LATERAL_MILES:
                plat = lat + py * off / 69.0
                plon = lon + px * off / (69.0 * k)
                cell = (round(plat / cell_deg), round(plon / cell_deg))
                if cell not in seen:
                    seen.add(cell)
                    pts.append((plat, plon))
    return pts


def build_heat(routes, departure, load_lb):
    cell_deg = 0.25
    pts = _corridor_points(routes, cell_deg)
    while len(pts) > MAX_HEAT_POINTS:
        cell_deg *= 1.25
        pts = _corridor_points(routes, cell_deg)
    series = sv.fetch_weather(pts)
    start = departure.replace(minute=0, second=0, microsecond=0)
    hours, values = [], []
    for h in range(HEAT_HOURS + 1):
        t = start + timedelta(hours=h)
        hours.append(iso(t))
        row = []
        for lat, lon in pts:
            w, rn, sn, _ = sv.weather_at(series[sv.wx_key(lat, lon)], t)
            row.append(assess(w, rn, sn, load_lb)["level"])
        values.append(row)
    return {
        "hours": hours,
        "points": [[round(a, 4), round(b, 4)] for a, b in pts],
        "values": values,
        "cell_miles": round(cell_deg * 69, 1),
    }

FIELDS = ["No Travel miles", "Severe miles", "High miles", "average risk", "travel time"]


def _score(r, pts, scale, series, departure, load_lb):
    total = r["distance_miles"]
    miles = [p[2] * scale for p in pts]
    seg = _segment_miles(miles, total)
    by_level, weighted = [0.0] * 5, 0.0
    for i, (lat, lon, _) in enumerate(pts):
        frac = miles[i] / total if total else 0
        eta = departure + timedelta(seconds=frac * r["duration_s"])
        w, rn, sn, _ = sv.weather_at(series[sv.wx_key(lat, lon)], eta)
        lvl = assess(w, rn, sn, load_lb)["level"]
        by_level[lvl] += seg[i]
        weighted += lvl * seg[i]
    return by_level, (weighted / total if total else 0)


def _departure_scan(prepared, series, departure, load_lb):
    options = []
    for off in range(0, 25, 3):
        dep = departure + timedelta(hours=off)
        best = None
        for idx, (r, pts, scale) in enumerate(prepared):
            lv, avg = _score(r, pts, scale, series, dep, load_lb)
            key = (round(lv[4], 1), round(lv[3], 1), round(lv[2], 1), round(avg, 3), r["duration_s"])
            if best is None or key < best[0]:
                best = (key, idx, lv, avg)
        _, idx, lv, avg = best
        options.append({
            "offset_h": off, "departure": iso(dep), "route": idx,
            "no_travel_miles": round(lv[4], 1), "severe_miles": round(lv[3], 1),
            "high_miles": round(lv[2], 1), "avg_risk": round(avg, 3),
        })
    k = lambda o: (o["no_travel_miles"], o["severe_miles"], o["high_miles"], o["avg_risk"], o["offset_h"])
    return options, min(options, key=k)["offset_h"]


def _explain(keys, best):
    others = [i for i in range(len(keys)) if i != best]
    if not others:
        return "Only one route was available, so nothing to compare."
    runner = min(others, key=lambda i: keys[i])
    for f, (a, b) in enumerate(zip(keys[best], keys[runner])):
        if a != b:
            if f == 4:
                a, b = f"{a / 3600:.1f} h", f"{b / 3600:.1f} h"
            return f"Route {best + 1} beats Route {runner + 1} on {FIELDS[f]} ({a} vs {b}). Earlier rules tied."
    return f"Route {best + 1} and Route {runner + 1} tie on every rule."

def analyze(origin_q, dest_q, departure, load_lb, interval):
    o, d = sv.geocode(origin_q, "origin"), sv.geocode(dest_q, "destination")
    routes = sv.get_routes(o, d)

    prepared = []
    for r in routes:
        pts, hav_total = sv.sample_along(r["coords"], interval)
        scale = r["distance_miles"] / hav_total if hav_total else 1
        prepared.append((r, pts, scale))

    series = sv.fetch_weather([(p[0], p[1]) for _, pts, _ in prepared for p in pts])

    out_routes, keys = [], []
    for idx, (r, pts, scale) in enumerate(prepared):
        total = r["distance_miles"]
        miles = [p[2] * scale for p in pts]
        seg = _segment_miles(miles, total)
        by_level, weighted = [0.0] * 5, 0.0
        checkpoints = []
        for i, (lat, lon, _) in enumerate(pts):
            frac = miles[i] / total if total else 0
            eta = departure + timedelta(seconds=frac * r["duration_s"])
            wind, rain, snow, ok = sv.weather_at(series[sv.wx_key(lat, lon)], eta)
            a = assess(wind, rain, snow, load_lb)
            by_level[a["level"]] += seg[i]
            weighted += a["level"] * seg[i]
            checkpoints.append({
                "index": i, "lat": round(lat, 4), "lon": round(lon, 4),
                "mile": round(miles[i], 1), "segment_miles": round(seg[i], 1),
                "eta": iso(eta),
                "wind_mph": round(wind, 1), "rain_in_hr": round(rain, 3), "snow_in_hr": round(snow, 3),
                "level": a["level"], "label": a["label"], "reasons": a["reasons"],
                "forecast_in_range": ok,
            })
        avg = weighted / total if total else 0
        keys.append((round(by_level[4], 1), round(by_level[3], 1), round(by_level[2], 1), round(avg, 3), r["duration_s"]))
        out_routes.append({
            "id": idx,
            "distance_miles": round(total, 1),
            "duration_hours": round(r["duration_s"] / 3600, 2),
            "geometry": _thin(r["coords"]),
            "checkpoints": checkpoints,
            "summary": {
                "miles_by_level": {LEVELS[i]: round(m, 1) for i, m in enumerate(by_level)},
                "avg_risk": round(avg, 3),
                "max_level": max(c["level"] for c in checkpoints),
            },
            "recommended": False,
        })

    # Ranking: No Travel miles (assumption), Severe, High, avg risk, duration
    best = min(range(len(keys)), key=lambda i: keys[i])
    out_routes[best]["recommended"] = True
    options, best_off = _departure_scan(prepared, series, departure, load_lb)
    return {
        "origin": o, "destination": d,
        "departure": iso(departure), "load_lb": load_lb, "interval_miles": interval,
        "recommended_index": best,
        "explanation": _explain(keys, best),
        "departure_options": options,
        "best_departure_offset_h": best_off,
        "routes": out_routes,
        "heat": build_heat(routes, departure, load_lb),
    }