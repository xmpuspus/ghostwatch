"use client";

import { useEffect, useState } from "react";
import { CircleMarker, GeoJSON, MapContainer, Polyline, ScaleControl, TileLayer } from "react-leaflet";
import type { FeatureCollection } from "geojson";
import { TILE_LAYERS } from "@/lib/constants";
import { useTimelineText } from "@/lib/timeline-text";
import { DATA_PATH } from "@/lib/contract-timeline";

let carina: Promise<FeatureCollection> | undefined;

function loadCarina() {
  if (!carina) {
    carina = fetch(`${DATA_PATH}/carina.geojson`)
      .then((res) => {
        if (!res.ok) throw new Error("Radar data unavailable");
        return res.json() as Promise<FeatureCollection>;
      })
      .catch((err) => {
        carina = undefined;
        throw err;
      });
  }
  return carina;
}

export default function RadarMap({
  date,
  position,
  nearest,
}: {
  date: string;
  position: [number, number];
  nearest: [number, number, number, boolean];
}) {
  const { t } = useTimelineText();
  const [data, setData] = useState<FeatureCollection>();
  const [failed, setFailed] = useState(false);
  const [basemapReady, setBasemapReady] = useState(false);
  const [basemapFailed, setBasemapFailed] = useState(false);
  const contract: [number, number] = [position[1], position[0]];
  const water: [number, number] = [nearest[2], nearest[1]];

  useEffect(() => {
    let active = true;
    loadCarina().then(
      (collection) => { if (active) setData(collection); },
      () => { if (active) setFailed(true); },
    );
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (basemapReady) return;
    const timer = window.setTimeout(() => setBasemapFailed(true), 3000);
    return () => window.clearTimeout(timer);
  }, [basemapReady]);

  const features = data?.features.filter((feature) => feature.properties?.date === date);
  const frame: FeatureCollection | undefined = features
    ? { type: "FeatureCollection", features }
    : undefined;

  return (
    <div className="ct-radar" role="region" aria-label={t("Map of the contract point and detected water")}>
      <MapContainer
        key={date}
        bounds={[contract, water]}
        boundsOptions={{ maxZoom: 14, padding: [35, 35] }}
        scrollWheelZoom={false}
        preferCanvas
        className="h-full w-full"
        style={{ background: "#182229" }}
      >
        <TileLayer
          url={TILE_LAYERS.satellite.url}
          attribution={TILE_LAYERS.satellite.attribution}
          eventHandlers={{ tileload: () => setBasemapReady(true) }}
        />
        <ScaleControl imperial={false} />
        {frame && (
          <GeoJSON
            data={frame}
            style={{ color: "#80e9fa", fillOpacity: 0.46, weight: 1 }}
            interactive={false}
          />
        )}
        {!nearest[3] && (
          <Polyline positions={[contract, water]} pathOptions={{ color: "#fff6cb", dashArray: "5 5", weight: 2 }} interactive={false} />
        )}
        <CircleMarker
          center={contract}
          radius={6}
          pathOptions={{ color: "#fff6cb", weight: 2, fillColor: "#161c1d", fillOpacity: 1 }}
          interactive={false}
        />
      </MapContainer>
      {failed && <div className="ct-map-status" role="status">{t("Flood shapes could not load. The measured distance below is still available.")}</div>}
      {!failed && !features && <div className="ct-map-status" role="status">{t("Loading dated flood shapes…")}</div>}
      {features && !basemapReady && (
        <div className="ct-map-status" role="status">
          {basemapFailed
            ? t("Satellite basemap unavailable. Radar polygons and the contract point are visible.")
            : t("Loading satellite basemap…")}
        </div>
      )}
    </div>
  );
}
