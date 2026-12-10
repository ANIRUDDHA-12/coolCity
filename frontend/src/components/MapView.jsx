import { useEffect, useRef, useState } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import "leaflet-draw/dist/leaflet.draw.css";
import "leaflet-draw";
import * as turf from "@turf/turf";

const API_BASE = "http://localhost:8000/api";

export default function MapView({ interventionType, onSimulationResult }) {
  const mapRef = useRef(null);
  const [drawnAreaSqm, setDrawnAreaSqm] = useState(null);

  useEffect(() => {
    const map = L.map(mapRef.current).setView([19.076, 72.877], 11); // Mumbai

    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
    }).addTo(map);

    // TODO: fetch and render the ward choropleth from /api/wards/mumbai/heatmap
    // fetch(`${API_BASE}/wards/mumbai/heatmap`).then(r => r.json()).then(geojson => {
    //   L.geoJSON(geojson, { style: featureStyleByHVI }).addTo(map);
    // });

    const drawnItems = new L.FeatureGroup();
    map.addLayer(drawnItems);

    const drawControl = new L.Control.Draw({
      draw: { polygon: true, rectangle: true, polyline: false, marker: false, circle: false, circlemarker: false },
      edit: { featureGroup: drawnItems },
    });
    map.addControl(drawControl);

    map.on(L.Draw.Event.CREATED, async (e) => {
      drawnItems.clearLayers();
      drawnItems.addLayer(e.layer);

      const geojson = e.layer.toGeoJSON();
      const area = turf.area(geojson);
      setDrawnAreaSqm(area);

      try {
        const response = await fetch(`${API_BASE}/simulate`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            geometry: geojson.geometry,
            intervention_type: interventionType,
          }),
        });
        const result = await response.json();
        onSimulationResult?.(result);
      } catch (err) {
        console.error("Simulate request failed:", err);
      }
    });

    return () => map.remove();
  }, [interventionType, onSimulationResult]);

  return (
    <div className="w-full h-full">
      <div ref={mapRef} className="w-full h-[600px] rounded-lg" />
      {drawnAreaSqm && (
        <p className="text-sm text-gray-600 mt-2">
          Selected zone: {Math.round(drawnAreaSqm).toLocaleString()} m²
        </p>
      )}
    </div>
  );
}
