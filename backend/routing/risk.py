"""Weather risk classification.

Boundary decisions (document these in the README):
- A value equal to a band's lower bound belongs to the HIGHER band
  (wind 25 mph = Moderate, because Low is "<25").
- Wind "No Travel" is >= 55 (inclusive). Rain and snow "No Travel" are strictly > 1.00 / > 3.0,
  so rain of exactly 1.00 is Severe.
- The overall level at a checkpoint is the worst of wind / rain / snow, then load rules apply.
"""

LEVELS = ["Low", "Moderate", "High", "Severe", "No Travel"]
LOW, MODERATE, HIGH, SEVERE, NO_TRAVEL = range(5)

# (moderate_at, high_at, severe_at, no_travel_at, no_travel_is_inclusive)
WIND = (25, 35, 45, 55, True)
RAIN = (0.10, 0.25, 0.50, 1.00, False)
SNOW = (0.5, 1.0, 2.0, 3.0, False)


def _band(value, rule):
    mod, high, sev, nt, nt_inclusive = rule
    if value > nt or (nt_inclusive and value == nt):
        return NO_TRAVEL
    if value >= sev:
        return SEVERE
    if value >= high:
        return HIGH
    if value >= mod:
        return MODERATE
    return LOW


def assess(wind_mph, rain_in_hr, snow_in_hr, load_lb):
    wind_mph = wind_mph or 0
    rain_in_hr = rain_in_hr or 0
    snow_in_hr = snow_in_hr or 0

    wind_l = _band(wind_mph, WIND)
    rain_l = _band(rain_in_hr, RAIN)
    snow_l = _band(snow_in_hr, SNOW)
    level = max(wind_l, rain_l, snow_l)

    reasons = []
    if wind_l >= MODERATE:
        reasons.append(f"Wind {wind_mph:.0f} mph → {LEVELS[wind_l]}")
    if rain_l >= MODERATE:
        reasons.append(f"Rain {rain_in_hr:.2f} in/hr → {LEVELS[rain_l]}")
    if snow_l >= MODERATE:
        reasons.append(f"Snow {snow_in_hr:.2f} in/hr → {LEVELS[snow_l]}")

    # Load rules
    if 45 <= wind_mph < 55 and load_lb > 30000:
        level = NO_TRAVEL
        reasons.append("Wind 45–54 mph with load > 30,000 lb → No Travel")
    elif 35 <= wind_mph < 45 and load_lb > 40000:
        level = max(level, SEVERE)
        reasons.append("Wind 35–44 mph with load > 40,000 lb → Severe")

    return {"level": level, "label": LEVELS[level], "reasons": reasons}