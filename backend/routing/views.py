from datetime import datetime, timedelta, timezone

import requests
from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import analysis


@api_view(["GET"])
def health(request):
    return Response({"ok": True})


@api_view(["POST"])
def analyze_view(request):
    d = request.data
    origin = (d.get("origin") or "").strip()
    dest = (d.get("destination") or "").strip()
    if not origin or not dest:
        return Response({"error": "Origin and destination are required."}, status=400)
    try:
        load_lb = float(d.get("load_lb"))
        interval = int(d.get("interval_miles", 25))
        departure = datetime.fromisoformat(str(d.get("departure")).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return Response({"error": "Invalid load weight, interval or departure time."}, status=400)

    if departure.tzinfo is None:
        departure = departure.replace(tzinfo=timezone.utc)
    departure = departure.astimezone(timezone.utc)

    if load_lb <= 0:
        return Response({"error": "Load weight must be positive."}, status=400)
    if interval not in (10, 25, 50):
        return Response({"error": "Interval must be 10, 25 or 50 miles."}, status=400)
    now = datetime.now(timezone.utc)
    if departure < now - timedelta(hours=6) or departure > now + timedelta(days=2):
        return Response({"error": "Departure must be within the next 5 days (forecast window)."}, status=400)

    try:
        return Response(analysis.analyze(origin, dest, departure, load_lb, interval))
    except ValueError as e:
        return Response({"error": str(e)}, status=400)
    except requests.RequestException as e:
        import logging
        logging.getLogger(__name__).exception("Upstream API failure")
        return Response({"error": f"Upstream API failed: {str(e)[:250]}"}, status=502)