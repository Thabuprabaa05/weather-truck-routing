import { useEffect, useRef } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { LEVEL_COLORS } from "./constants";

const HEAT_OPACITY = [0.28, 0.45, 0.55, 0.65, 0.78];
const fmt = (iso) => new Date(iso).toLocaleString([], { weekday: "short", hour: "numeric", minute: "2-digit" });
const pin = (t) => L.divIcon({ className: "pin", html: t, iconSize: [28, 28] });

export default function MapView({ result, selectedId, onSelect, showHeat, hourIdx }) {
  const mapEl = useRef(null);
  const map = useRef(null);
  const layer = useRef(null);
  const heatRenderer = useRef(null);
  const heatGroup = useRef(null);
  const heatCircles = useRef([]);
  const hourRef = useRef(hourIdx);
  hourRef.current = hourIdx;

  useEffect(() => {
    map.current = L.map(mapEl.current, { zoomControl: false }).setView([39.5, -98.35], 4);
    L.control.zoom({ position: "topright" }).addTo(map.current);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    attribution: "© OpenStreetMap contributors",
    maxZoom: 19,
    }).addTo(map.current);

    // heat pane sits under the routes and is softened with a CSS blur
    const heatPane = map.current.createPane("heat");
    heatPane.style.zIndex = 350;
    heatPane.style.filter = "blur(14px)";
    heatPane.style.pointerEvents = "none";
    heatRenderer.current = L.canvas({ pane: "heat", padding: 0.5 });

    layer.current = L.layerGroup().addTo(map.current);
    return () => map.current.remove();
  }, []);

  useEffect(() => {
    if (!result) return;
    const b = L.latLngBounds([]);
    result.routes.forEach((r) => r.geometry.forEach((p) => b.extend(p)));
    map.current.fitBounds(b, { paddingTopLeft: [440, 40], paddingBottomRight: [40, 110] });
  }, [result]);

  useEffect(() => {
    const group = layer.current;
    group.clearLayers();
    if (!result) return;

    [...result.routes]
      .sort((a, b) => (a.id === selectedId) - (b.id === selectedId))
      .forEach((r) => {
        const sel = r.id === selectedId;
        const line = L.polyline(r.geometry, {
          color: sel ? "#1565c0" : "#90a4ae",
          weight: sel ? 7 : 5,
          opacity: sel ? 0.95 : 0.7,
          dashArray: sel ? null : "8 10",
        }).addTo(group);
        line.on("click", () => onSelect(r.id));
        line.bindTooltip(
          `Route ${r.id + 1}${r.recommended ? " ★ recommended" : ""} · ${r.distance_miles} mi · ${r.duration_hours} h`,
          { sticky: true }
        );
      });

    const sel = result.routes.find((r) => r.id === selectedId);
    sel.checkpoints.forEach((c) => {
      L.circleMarker([c.lat, c.lon], {
        radius: 7, color: "#fff", weight: 2, fillColor: LEVEL_COLORS[c.level], fillOpacity: 1,
      })
        .bindPopup(
          `<b>${c.label}</b> · mile ${c.mile}<br/>ETA ${fmt(c.eta)}<br/>` +
            `Wind ${c.wind_mph} mph · Rain ${c.rain_in_hr} in/hr · Snow ${c.snow_in_hr} in/hr` +
            (c.reasons.length ? `<br/><small>${c.reasons.join("<br/>")}</small>` : "") +
            (c.forecast_in_range ? "" : "<br/><small>⚠ beyond forecast range</small>")
        )
        .addTo(group);
    });

    L.marker([result.origin.lat, result.origin.lon], { icon: pin("A") }).bindTooltip("Origin").addTo(group);
    L.marker([result.destination.lat, result.destination.lon], { icon: pin("B") }).bindTooltip("Destination").addTo(group);
  }, [result, selectedId, onSelect]);

  // build the heat cells once per result / toggle
  useEffect(() => {
    if (heatGroup.current) {
      map.current.removeLayer(heatGroup.current);
      heatGroup.current = null;
      heatCircles.current = [];
    }
    if (!result || !showHeat) return;
    const { points, values, cell_miles } = result.heat;
    const radius = cell_miles * 1609.344 * 0.6;
    const row = values[hourRef.current] || [];
    const group = L.layerGroup();
    heatCircles.current = points.map((p, i) => {
      const lvl = row[i] ?? 0;
      const c = L.circle(p, {
        renderer: heatRenderer.current, radius, stroke: false, interactive: false,
        fillColor: LEVEL_COLORS[lvl], fillOpacity: HEAT_OPACITY[lvl],
      });
      group.addLayer(c);
      return c;
    });
    group.addTo(map.current);
    heatGroup.current = group;
  }, [result, showHeat]);

  // slider: restyle existing cells only, no network and no rebuild
  useEffect(() => {
    if (!result) return;
    const row = result.heat.values[hourIdx] || [];
    heatCircles.current.forEach((c, i) => {
      const lvl = row[i] ?? 0;
      c.setStyle({ fillColor: LEVEL_COLORS[lvl], fillOpacity: HEAT_OPACITY[lvl] });
    });
  }, [result, hourIdx]);

  return <div ref={mapEl} style={{ position: "absolute", inset: 0 }} />;
}