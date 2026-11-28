import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import L from "leaflet";
import { MapContainer, Marker, Popup, TileLayer, useMap } from "react-leaflet";
import { t } from "../i18n";
import type { LangCode } from "../i18n/langs";
import { getComplaints, type Complaint } from "../lib/api";

/* Fix default marker icon (leaflet + bundler issue) */
import iconUrl from "leaflet/dist/images/marker-icon.png";
import iconRetinaUrl from "leaflet/dist/images/marker-icon-2x.png";
import shadowUrl from "leaflet/dist/images/marker-shadow.png";

L.Icon.Default.mergeOptions({ iconUrl, iconRetinaUrl, shadowUrl });

const STATUS_COLORS: Record<string, string> = {
  submitted: "#f59e0b",
  verified: "#3b82f6",
  forwarded_simulated: "#8b5cf6",
  acknowledged: "#06b6d4",
  resolved: "#22c55e",
};

function statusIcon(status: string) {
  const color = STATUS_COLORS[status] ?? "#6b7280";
  return L.divIcon({
    className: "",
    iconSize: [14, 14],
    iconAnchor: [7, 7],
    html: `<div style="width:14px;height:14px;border-radius:50%;background:${color};border:2px solid #fff;box-shadow:0 1px 3px rgba(0,0,0,.3)"></div>`,
  });
}

const STATUSES = ["submitted", "verified", "forwarded_simulated", "acknowledged", "resolved"] as const;
const CATEGORIES = ["leaking_pipe", "overflowing_tank", "broken_tap", "other_water"] as const;

function FitBounds({ complaints }: { complaints: Complaint[] }) {
  const map = useMap();
  useEffect(() => {
    if (complaints.length === 0) return;
    const bounds = L.latLngBounds(complaints.map((c) => [c.lat, c.lng]));
    map.fitBounds(bounds, { padding: [30, 30], maxZoom: 15, animate: false });
  }, [complaints, map]);
  return null;
}

interface Props { lang: LangCode; }

export default function MapPage({ lang }: Props) {
  const [complaints, setComplaints] = useState<Complaint[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [filterCat, setFilterCat] = useState("");
  const [filterStatus, setFilterStatus] = useState("");

  useEffect(() => {
    setLoading(true);
    setError(null);
    getComplaints()
      .then(setComplaints)
      .catch((err) => setError(err instanceof Error ? err.message : String(err)))
      .finally(() => setLoading(false));
  }, []);

  const filtered = useMemo(
    () => complaints.filter(
      (c) => (!filterCat || c.category === filterCat) && (!filterStatus || c.status === filterStatus),
    ),
    [complaints, filterCat, filterStatus],
  );

  return (
    <section className="space-y-4">
      <h1 className="text-2xl font-bold text-slate-900">{t(lang, "mapTitle")}</h1>

      <div className="flex flex-wrap gap-3">
        <select value={filterCat} onChange={(e) => setFilterCat(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700">
          <option value="">{t(lang, "mapFilterCategory")}: {t(lang, "mapFilterAll")}</option>
          {CATEGORIES.map((c) => <option key={c} value={c}>{t(lang, `category_${c}`)}</option>)}
        </select>
        <select value={filterStatus} onChange={(e) => setFilterStatus(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700">
          <option value="">{t(lang, "mapFilterStatus")}: {t(lang, "mapFilterAll")}</option>
          {STATUSES.map((s) => <option key={s} value={s}>{t(lang, `status_${s}`)}</option>)}
        </select>
      </div>

      {loading && <p className="text-sm text-slate-500">{t(lang, "mapLoading")}</p>}
      {error && <p className="text-sm text-red-700">{error}</p>}

      <div className="overflow-hidden rounded-xl border border-slate-200 shadow-sm" style={{ height: 500 }}>
        <MapContainer center={[13.08, 80.27]} zoom={12} style={{ height: "100%", width: "100%" }}>
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OSM</a>'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />
          <FitBounds complaints={filtered} />
          {filtered.map((c) => (
            <Marker key={c.id} position={[c.lat, c.lng]} icon={statusIcon(c.status)}>
              <Popup>
                <div className="space-y-1 text-xs">
                  <p className="font-semibold">{t(lang, `category_${c.category}`)}</p>
                  <p>{c.description.length > 80 ? `${c.description.slice(0, 80)}…` : c.description}</p>
                  <p className="text-slate-500">{c.landmark || c.landmark_en}</p>
                  <p><span className="font-medium">{t(lang, `status_${c.status}`)}</span></p>
                  <Link to={`/complaint/${c.id}`} className="text-teal-700 underline">{t(lang, "mapViewDetail")}</Link>
                </div>
              </Popup>
            </Marker>
          ))}
        </MapContainer>
      </div>

      {!loading && filtered.length === 0 && (
        <p className="text-sm text-slate-500">{t(lang, "mapEmpty")}</p>
      )}
    </section>
  );
}
