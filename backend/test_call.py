import requests

body = {
    "origin": "Chicago, IL",
    "destination": "Dallas, TX",
    "departure": "2026-12-17T14:00:00Z",
    "load_lb": 42000,
    "interval_miles": 25,
}
r = requests.post("http://127.0.0.1:8000/api/analyze/", json=body, timeout=120)
print("Status:", r.status_code, r.headers.get("Content-Type"))
if "json" not in (r.headers.get("Content-Type") or ""):
    print(r.text[:300])
    raise SystemExit
data = r.json()