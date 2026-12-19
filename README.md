# Weather-Aware Truck Routing

React + Django app that compares up to 3 driving routes for a truck and recommends the safest one, based on weather at the truck's estimated arrival time at each checkpoint, load weight and travel time.

- **Live app:** https://weather-truck-routing-thabu.vercel.app/
- **Loom walkthrough:** https://www.loom.com/share/539955c20e0f4d6ca3fee77709412208
- **Backend API:**  https://weather-truck-routing-jdhy.onrender.com/api/health/

## What it does

1. The user enters origin, destination, departure time, load weight (lb) and checkpoint interval (10 / 25 / 50 miles).
2. The backend geocodes both places and fetches up to 3 route options.
3. Each route is sampled at the chosen interval. The ETA at each checkpoint is departure time plus the share of route duration already covered.
4. Weather (wind, rain, snow) is read for the forecast hour nearest each ETA, never "current" weather.
5. Each checkpoint is classified Low / Moderate / High / Severe / No Travel using the provided thresholds and load rules.
6. Routes are ranked and the best one is recommended, with a one-line explanation of which rule decided it.
7. The map shows all routes, colored checkpoints (ETA, wind, rain, snow, reasons), and a risk heatmap over a corridor around the routes with a 0–48 hour slider.

Extra: a "departure scan" re-scores every route for departures +0 to +24 h (3 h steps) and says whether leaving later is safer. It reuses cached forecasts, so it makes no extra API calls.

## Architecture

| Layer | Tech |
|---|---|
| Frontend | React (Vite), Leaflet |
| Backend | Django, Django REST Framework |
| Routing | OSRM public server (fallback mirror) |
| Geocoding | Nominatim (OpenStreetMap) |
| Weather | Open-Meteo hourly forecast |

```
backend/routing/
  risk.py        # threshold + load-rule classification (unit tested)
  services.py    # geocoding, routing, weather, checkpoint sampling
  analysis.py    # ETAs, per-route scoring, ranking, heat grid, departure scan
  views.py       # POST /api/analyze/, GET /api/health/
frontend/src/
  App.jsx, MapView.jsx, api.js, constants.js
```

## Risk rules and boundary decisions

- The level at a checkpoint is the worst of wind, rain and snow, then load rules apply.
- A value equal to a band's lower bound belongs to the higher band. Example: 25 mph is Moderate, because Low is "<25".
- Wind No Travel is >= 55 mph. Rain No Travel is > 1.00 in/hr and snow > 3.0 in/hr, so exactly 1.00 in/hr rain is Severe.
- Load rules: 45–54 mph with load > 30,000 lb is No Travel. 35–44 mph with load > 40,000 lb is at least Severe.
- Wind uses the 10 m wind speed, not gusts.
- Boundaries are covered by unit tests: `python manage.py test`.

## Recommendation logic

Each checkpoint owns the stretch of road halfway to its neighbours. Miles are summed per risk level, then routes are compared by this tuple, lowest wins:

1. No Travel miles (my assumption: the spec does not mention it, so I treat it as worse than Severe)
2. Severe miles
3. High miles
4. Average risk (Low = 0 to No Travel = 4, weighted by miles)
5. Travel time

## Assumptions and limitations

- The public OSRM server uses a car profile. Durations are multiplied by 1.15 to approximate truck speeds. Production should use an HGV routing API (Mapbox, OpenRouteService, HERE).
- OSRM often returns fewer than 3 alternatives. When it does, extra candidates are generated through offset waypoints, and near-duplicates and large detours are dropped. Some corridors genuinely have fewer than 3 reasonable routes.
- Weather is looked up on a 0.1° grid (about 7 miles), so nearby points share a forecast. Forecasts are cached for 1 hour on disk.
- The heatmap is a grid of points along each route plus lateral offsets (±20 and ±40 miles). Weather for all 49 hours is sent once, and the slider only restyles the cells in the browser, so it makes no network calls.
- Departure time is limited to the forecast window. Checkpoints beyond the forecast are flagged.
- All three APIs are free public servers with rate limits. The app retries and shows a clear message when one is down.

## Run locally

**Backend**
```bash
cd backend
python -m venv venv
venv\Scripts\activate        # macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
python manage.py test
python manage.py runserver
```

**Frontend**
```bash
cd frontend
npm install
copy .env.example .env       # macOS/Linux: cp .env.example .env
npm run dev
```
Open http://localhost:5173.

### Development-only demo weather
Setting `WEATHER_MODE=demo` makes the backend generate synthetic weather, for working on the UI when the weather API is rate limited. The UI shows a "DEMO DATA" banner. Leave it unset for real forecasts.

## API

`POST /api/analyze/`
```json
{"origin":"Chicago, IL","destination":"Dallas, TX","departure":"2026-12-17T14:00:00Z","load_lb":42000,"interval_miles":25}
```
Returns routes with checkpoints and risk summaries, `recommended_index`, `explanation`, `departure_options` and the heatmap grid (`heat`).

## Deployment

- Backend: Render web service, root directory `backend`, start command `gunicorn config.wsgi`. Env vars: `DJANGO_SECRET_KEY`, `DEBUG=0`, `ALLOWED_HOSTS`.
- Frontend: Vercel, root directory `frontend`, env var `VITE_API_URL` set to the backend URL.
