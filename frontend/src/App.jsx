import { useCallback, useEffect, useState } from "react";
import { analyze } from "./api";
import MapView from "./MapView";
import { LEVELS, LEVEL_COLORS } from "./constants";
import "./App.css";

const pad = (n) => String(n).padStart(2, "0");
function defaultDeparture() {
  const d = new Date(Date.now() + 3600e3);
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:00`;
}
const fmt = (iso) => new Date(iso).toLocaleString([], { weekday: "short", hour: "numeric", minute: "2-digit" });

const EXAMPLES = [
  ["Chicago, IL", "Dallas, TX"],
  ["Denver, CO", "Omaha, NE"],
  ["Minneapolis, MN", "Chicago, IL"],
];

export default function App() {
  const [form, setForm] = useState({
    origin: "", destination: "", departure: defaultDeparture(), load_lb: 42000, interval: 25,
  });
  const [result, setResult] = useState(null);
  const [selectedId, setSelectedId] = useState(0);
  const [showHeat, setShowHeat] = useState(true);
  const [hourIdx, setHourIdx] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const onSelect = useCallback((id) => setSelectedId(id), []);
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  useEffect(() => {
    if (!playing || !result) return;
    const t = setInterval(() => setHourIdx((h) => (h >= 48 ? 0 : h + 1)), 450);
    return () => clearInterval(t);
  }, [playing, result]);

  async function onSubmit(e) {
    e.preventDefault();
    setLoading(true);
    setError("");
    setPlaying(false);
    try {
      const data = await analyze({
        origin: form.origin,
        destination: form.destination,
        departure: new Date(form.departure).toISOString(),
        load_lb: Number(form.load_lb),
        interval_miles: Number(form.interval),
      });
      setResult(data);
      setSelectedId(data.recommended_index);
      setHourIdx(0);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  const selected = result?.routes.find((r) => r.id === selectedId);
  const rec = result?.routes[result.recommended_index];

  return (
    <div className="app">
      <MapView result={result} selectedId={selectedId} onSelect={onSelect} showHeat={showHeat} hourIdx={hourIdx} />

      <aside className="panel">
        <header className="brand">
          <span className="logo">🚚</span>
          <div>
            <h1>Weather-Aware Routing</h1>
            <p>Pick the safest route for your load</p>
          </div>
        </header>

        <form onSubmit={onSubmit} className="form">
          <div className="examples">
            {EXAMPLES.map(([o, d]) => (
              <button type="button" key={o} className="chip" onClick={() => setForm((f) => ({ ...f, origin: o, destination: d }))}>
                {o.split(",")[0]} → {d.split(",")[0]}
              </button>
            ))}
          </div>
          <label>From<input placeholder="e.g. Chicago, IL" value={form.origin} onChange={set("origin")} required /></label>
          <label>To<input placeholder="e.g. Dallas, TX" value={form.destination} onChange={set("destination")} required /></label>
          <div className="two">
            <label>Departure<input type="datetime-local" value={form.departure} onChange={set("departure")} required /></label>
            <label>Load (lb)<input type="number" min="1" value={form.load_lb} onChange={set("load_lb")} required /></label>
          </div>
          <label>Checkpoint every
            <select value={form.interval} onChange={set("interval")}>
              <option value={10}>10 miles</option>
              <option value={25}>25 miles</option>
              <option value={50}>50 miles</option>
            </select>
          </label>
          <button className="primary" disabled={loading}>{loading ? "Analyzing weather along routes…" : "Find safest route"}</button>
        </form>

        {error && <div className="error">⚠ {error}</div>}

        {loading && <div className="skeleton"><div /><div /><div /></div>}

        {result && !loading && (
          <>
            <div className="banner">
              ★ Route {rec.id + 1} recommended · {rec.distance_miles} mi · {rec.duration_hours} h ·
              {" "}{rec.summary.miles_by_level["Severe"]} mi Severe · {rec.summary.miles_by_level["High"]} mi High
            </div>
            <div className="why"><b>Why:</b> {result.explanation}</div>

{result.best_departure_offset_h > 0 && (() => {
  const base = result.departure_options[0];
  const best = result.departure_options.find((o) => o.offset_h === result.best_departure_offset_h);
  return (
    <div className="tip">
      ⏱ Leaving <b>+{best.offset_h} h</b> ({fmt(best.departure)}) is safer: Severe {base.severe_miles} → {best.severe_miles} mi, High {base.high_miles} → {best.high_miles} mi.
    </div>
  );
})()}

<h3>Departure scan</h3>
<div className="scan">
  {result.departure_options.map((o) => (
    <div key={o.offset_h} className="scan-row">
      <span>+{o.offset_h} h</span>
      <span>Severe {o.severe_miles}</span>
      <span>High {o.high_miles}</span>
      <span>Route {o.route + 1}</span>
    </div>
  ))}
</div>
            <h3>Routes</h3>
            {result.routes.map((r) => (
              <div key={r.id} className={`card ${r.id === selectedId ? "sel" : ""}`} onClick={() => setSelectedId(r.id)}>
                <div className="row">
                  <b>Route {r.id + 1}</b>
                  {r.recommended && <span className="badge">★ Recommended</span>}
                </div>
                <div className="meta">{r.distance_miles} mi · {r.duration_hours} h · avg risk {r.summary.avg_risk}</div>
                <div className="bar">
                  {LEVELS.map((l, i) => {
                    const m = r.summary.miles_by_level[l];
                    return m > 0 ? <span key={l} title={`${l}: ${m} mi`} style={{ width: `${(m / r.distance_miles) * 100}%`, background: LEVEL_COLORS[i] }} /> : null;
                  })}
                </div>
                <div className="chips">
                  {LEVELS.map((l, i) => r.summary.miles_by_level[l] > 0 && (
                    <span key={l} className="mini"><i style={{ background: LEVEL_COLORS[i] }} />{l} {r.summary.miles_by_level[l]} mi</span>
                  ))}
                </div>
              </div>
            ))}

            <h3>Checkpoints · Route {selected.id + 1}</h3>
            <div className="table-wrap">
              <table>
                <thead><tr><th>Mile</th><th>ETA</th><th>Wind</th><th>Rain</th><th>Snow</th><th>Risk</th></tr></thead>
                <tbody>
                  {selected.checkpoints.map((c) => (
                    <tr key={c.index}>
                      <td>{c.mile}</td><td>{fmt(c.eta)}</td><td>{c.wind_mph}</td><td>{c.rain_in_hr}</td><td>{c.snow_in_hr}</td>
                      <td><span className="pill" style={{ background: LEVEL_COLORS[c.level] }}>{c.label}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </aside>

      {result && (
        <div className="timeline">
          <label className="toggle">
            <input type="checkbox" checked={showHeat} onChange={(e) => setShowHeat(e.target.checked)} /> Heatmap
          </label>
          {showHeat && (
            <>
              <button className="play" onClick={() => setPlaying((p) => !p)}>{playing ? "❚❚" : "▶"}</button>
              <input type="range" min="0" max="48" value={hourIdx} onChange={(e) => { setPlaying(false); setHourIdx(Number(e.target.value)); }} />
              <div className="time"><b>+{hourIdx} h</b><span>{fmt(result.heat.hours[hourIdx])}</span></div>
              <div className="legend">
                {LEVELS.map((l, i) => <span key={l}><i style={{ background: LEVEL_COLORS[i] }} />{l}</span>)}
              </div>
            </>
          )}
        </div>
      )}
    </div>
  );
}