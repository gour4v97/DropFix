import { useEffect } from "react";
import { MapContainer, Marker, TileLayer, useMap, useMapEvents } from "react-leaflet";
import L from "leaflet";
import iconUrl from "leaflet/dist/images/marker-icon.png";
import iconRetinaUrl from "leaflet/dist/images/marker-icon-2x.png";
import shadowUrl from "leaflet/dist/images/marker-shadow.png";

L.Icon.Default.mergeOptions({ iconUrl, iconRetinaUrl, shadowUrl });

export const CHENNAI_CENTER: [number, number] = [13.0827, 80.2707];

function MapClickHandler({ onPick }: { onPick: (lat: number, lng: number) => void }) {
  useMapEvents({ click(e) { onPick(e.latlng.lat, e.latlng.lng); } });
  return null;
}

function RecenterOnGps({ lat, lng, recenterKey }: { lat: number | null; lng: number | null; recenterKey: number }) {
  const map = useMap();
  useEffect(() => {
    if (recenterKey > 0 && lat !== null && lng !== null) {
      map.setView([lat, lng], Math.max(map.getZoom(), 15), { animate: false });
    }
  }, [map, lat, lng, recenterKey]);
  return null;
}

interface LocationMapProps {
  lat: number | null;
  lng: number | null;
  recenterKey: number;
  ariaLabel: string;
  onPick: (lat: number, lng: number) => void;
}

export default function LocationMap({ lat, lng, recenterKey, ariaLabel, onPick }: LocationMapProps) {
  return (
    <div role="region" aria-label={ariaLabel} className="overflow-hidden rounded-xl border border-slate-200" style={{ height: 300 }}>
      <MapContainer center={CHENNAI_CENTER} zoom={12} style={{ height: "100%", width: "100%" }}>
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OSM</a>'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        <MapClickHandler onPick={onPick} />
        <RecenterOnGps lat={lat} lng={lng} recenterKey={recenterKey} />
        {lat !== null && lng !== null && <Marker position={[lat, lng]} />}
      </MapContainer>
    </div>
  );
}
