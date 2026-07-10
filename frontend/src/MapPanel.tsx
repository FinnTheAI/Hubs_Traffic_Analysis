import AMapLoader from "@amap/amap-jsapi-loader";
import { useEffect, useRef, useState } from "react";

import { api } from "./api";
import type { ConfigStatus, Hub } from "./types";

declare global {
  interface Window {
    _AMapSecurityConfig?: { serviceHost: string };
  }
}

type BoundsForm = { west: number; south: number; east: number; north: number };
type AspectRatio = "1:1" | "4:3" | "16:9";

const ratioValues: Record<AspectRatio, number> = { "1:1": 1, "4:3": 4 / 3, "16:9": 16 / 9 };
const ratioSizes: Record<AspectRatio, string> = {
  "1:1": "1024×1024",
  "4:3": "1024×768",
  "16:9": "1024×576"
};

const mercatorY = (latitude: number) => {
  const limited = Math.max(-85.05112878, Math.min(85.05112878, latitude));
  const radians = limited * Math.PI / 180;
  return (1 - Math.asinh(Math.tan(radians)) / Math.PI) / 2;
};

const latitudeFromMercator = (value: number) =>
  Math.atan(Math.sinh(Math.PI * (1 - 2 * value))) * 180 / Math.PI;

export function constrainBoundsToAspect(bounds: BoundsForm, aspectRatio: AspectRatio): BoundsForm {
  const westX = (bounds.west + 180) / 360;
  const eastX = (bounds.east + 180) / 360;
  const northY = mercatorY(bounds.north);
  const southY = mercatorY(bounds.south);
  const centerX = (westX + eastX) / 2;
  const centerY = (northY + southY) / 2;
  let spanX = eastX - westX;
  let spanY = southY - northY;
  const target = ratioValues[aspectRatio];
  if (spanX / spanY < target) spanX = spanY * target;
  else spanY = spanX / target;
  return {
    west: (centerX - spanX / 2) * 360 - 180,
    east: (centerX + spanX / 2) * 360 - 180,
    south: latitudeFromMercator(centerY + spanY / 2),
    north: latitudeFromMercator(centerY - spanY / 2)
  };
}

function initialBounds(hub: Hub): BoundsForm {
  if (hub.area) {
    return {
      west: hub.area.west,
      south: hub.area.south,
      east: hub.area.east,
      north: hub.area.north
    };
  }
  const latitudeDelta = 1 / 111;
  const longitudeDelta = 1 / (111 * Math.cos((hub.center_lat * Math.PI) / 180));
  return {
    west: hub.center_lng - longitudeDelta,
    south: hub.center_lat - latitudeDelta,
    east: hub.center_lng + longitudeDelta,
    north: hub.center_lat + latitudeDelta
  };
}

export default function MapPanel({
  hub,
  config,
  onHubUpdated
}: {
  hub: Hub;
  config: ConfigStatus;
  onHubUpdated: () => Promise<void>;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<any>(null);
  const mouseToolRef = useRef<any>(null);
  const amapApiRef = useRef<any>(null);
  const rectangleRef = useRef<any>(null);
  const aspectRatioRef = useRef<AspectRatio>(hub.area?.aspect_ratio ?? "1:1");
  const adjustingRef = useRef(false);
  const [bounds, setBounds] = useState<BoundsForm>(() => initialBounds(hub));
  const [aspectRatio, setAspectRatio] = useState<AspectRatio>(
    hub.area?.aspect_ratio ?? "1:1"
  );
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setBounds(initialBounds(hub));
    const nextRatio = hub.area?.aspect_ratio ?? "1:1";
    setAspectRatio(nextRatio);
    aspectRatioRef.current = nextRatio;
  }, [hub]);

  useEffect(() => {
    if (!config.ready_for_live_map || !containerRef.current) return;
    let cancelled = false;
    let map: any;
    api.mapConfig()
      .then(async (mapConfig) => {
        window._AMapSecurityConfig = { serviceHost: mapConfig.service_host };
        const AMap: any = await AMapLoader.load({
          key: mapConfig.key,
          version: mapConfig.version,
          plugins: ["AMap.MouseTool", "AMap.RectangleEditor", "AMap.Scale"]
        });
        if (cancelled || !containerRef.current) return;
        amapApiRef.current = AMap;
        map = new AMap.Map(containerRef.current, {
          viewMode: "2D",
          zoom: hub.area?.zoom ?? 15,
          center: [hub.center_lng, hub.center_lat]
        });
        map.add(new AMap.Scale());
        map.add(new AMap.TileLayer.Traffic({ autoRefresh: true, interval: 180 }));
        mapRef.current = map;
        mouseToolRef.current = new AMap.MouseTool(map);
        mouseToolRef.current.on("draw", (event: any) => {
          const selected = event.obj.getBounds();
          const southWest = selected.getSouthWest();
          const northEast = selected.getNorthEast();
          const corrected = constrainBoundsToAspect({
            west: southWest.getLng(),
            south: southWest.getLat(),
            east: northEast.getLng(),
            north: northEast.getLat()
          }, aspectRatioRef.current);
          event.obj.setBounds(new AMap.Bounds(
            [corrected.west, corrected.south],
            [corrected.east, corrected.north]
          ));
          rectangleRef.current = event.obj;
          setBounds(corrected);
          mouseToolRef.current.close(false);
          setMessage(`已自动校正为 ${aspectRatioRef.current} 比例`);
        });
        if (hub.area) {
          const rectangle = new AMap.Rectangle({
            bounds: new AMap.Bounds(
              [hub.area.west, hub.area.south],
              [hub.area.east, hub.area.north]
            ),
            strokeColor: "#0b6bcb",
            strokeWeight: 3,
            fillColor: "#6db7ff",
            fillOpacity: 0.12
          });
          map.add(rectangle);
          rectangleRef.current = rectangle;
          map.setFitView([rectangle], false, [64, 64, 64, 64]);
          const editor = new AMap.RectangleEditor(map, rectangle);
          editor.open();
          editor.on("adjust", () => {
            if (adjustingRef.current) return;
            const selected = rectangle.getBounds();
            const southWest = selected.getSouthWest();
            const northEast = selected.getNorthEast();
            const corrected = constrainBoundsToAspect({
              west: southWest.getLng(),
              south: southWest.getLat(),
              east: northEast.getLng(),
              north: northEast.getLat()
            }, aspectRatioRef.current);
            const changed =
              Math.abs(corrected.west - southWest.getLng()) > 1e-10
              || Math.abs(corrected.south - southWest.getLat()) > 1e-10
              || Math.abs(corrected.east - northEast.getLng()) > 1e-10
              || Math.abs(corrected.north - northEast.getLat()) > 1e-10;
            if (changed) {
              adjustingRef.current = true;
              rectangle.setBounds(new AMap.Bounds(
                [corrected.west, corrected.south],
                [corrected.east, corrected.north]
              ));
              window.setTimeout(() => { adjustingRef.current = false; }, 0);
            }
            setBounds(corrected);
          });
        }
      })
      .catch((error: Error) => setMessage(error.message));
    return () => {
      cancelled = true;
      mouseToolRef.current?.close(true);
      map?.destroy();
      mapRef.current = null;
      rectangleRef.current = null;
      amapApiRef.current = null;
    };
  }, [config.ready_for_live_map, hub]);

  const drawRectangle = () => {
    if (!mouseToolRef.current) return;
    mapRef.current?.clearMap();
    mouseToolRef.current.rectangle({
      strokeColor: "#0b6bcb",
      strokeWeight: 3,
      fillColor: "#6db7ff",
      fillOpacity: 0.12
    });
    setMessage("请在地图上按住鼠标拖出矩形范围");
  };

  const saveArea = async () => {
    setBusy(true);
    setMessage("");
    try {
      await api.saveArea(hub.id, { ...bounds, aspect_ratio: aspectRatio });
      await onHubUpdated();
      setMessage("默认范围已保存，需要重新校准路况图层");
    } catch (error) {
      setMessage((error as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const calibrate = async () => {
    setBusy(true);
    setMessage("正在请求无路况图和实时路况图…");
    try {
      await api.calibrate(hub.id);
      await onHubUpdated();
      setMessage("对照图已生成，请人工确认彩色实时路况线");
    } catch (error) {
      setMessage((error as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const confirm = async () => {
    setBusy(true);
    try {
      await api.confirmCalibration(hub.id);
      await onHubUpdated();
      setMessage("校准已确认，可以加入典型日任务");
    } catch (error) {
      setMessage((error as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="map-workspace">
      <header className="panel-heading">
        <div>
          <span className="eyebrow">实时路况 · 每180秒刷新</span>
          <h2>{hub.name}</h2>
          <p>{hub.city} · {hub.kind}</p>
        </div>
        <span className={`status-pill ${hub.area?.calibration_status ?? "pending"}`}>
          {hub.area?.calibration_status === "calibrated" ? "范围已校准" : "范围待校准"}
        </span>
      </header>

      {!config.ready_for_live_map ? (
        <div className="map-placeholder">
          <strong>尚未配置高德 API</strong>
          <span>请先创建 Web端（JS API）Key和安全密钥，然后重启后端。</span>
        </div>
      ) : (
        <div ref={containerRef} className="map-canvas" aria-label={`${hub.name}实时地图`} />
      )}

      <div className="range-card">
        <div className="ratio-selector">
          <strong>图幅比例</strong>
          {(["1:1", "4:3", "16:9"] as AspectRatio[]).map((ratio) => (
            <button
              key={ratio}
              className={aspectRatio === ratio ? "active" : "secondary"}
              onClick={() => {
                const corrected = constrainBoundsToAspect(bounds, ratio);
                setAspectRatio(ratio);
                aspectRatioRef.current = ratio;
                setBounds(corrected);
                const AMap = amapApiRef.current;
                if (AMap && rectangleRef.current) {
                  rectangleRef.current.setBounds(new AMap.Bounds(
                    [corrected.west, corrected.south],
                    [corrected.east, corrected.north]
                  ));
                }
                setMessage(`已切换为 ${ratio}，输出 ${ratioSizes[ratio]}`);
              }}
            >
              {ratio}<small>{ratioSizes[ratio]}</small>
            </button>
          ))}
          <span>拖动或框选松开后自动锁定所选比例</span>
        </div>
        <div className="range-actions">
          <button className="secondary" onClick={drawRectangle} disabled={!config.ready_for_live_map}>
            在地图上重新框选
          </button>
          <button onClick={saveArea} disabled={busy}>保存为默认范围</button>
          <button onClick={calibrate} disabled={busy || !hub.area || !config.ready_for_static_maps}>
            生成路况对照图
          </button>
        </div>
        <div className="bounds-grid">
          {(["west", "south", "east", "north"] as const).map((key) => (
            <label key={key}>
              {({ west: "西", south: "南", east: "东", north: "北" } as const)[key]}
              <input
                type="number"
                step="0.000001"
                value={bounds[key]}
                onChange={(event) => setBounds({ ...bounds, [key]: Number(event.target.value) })}
              />
            </label>
          ))}
        </div>
        {hub.area?.calibration_status === "review_required" && (
          <div className="calibration-review">
            <figure>
              <img src={`/api/hubs/${hub.id}/calibration/base`} alt="无路况对照图" />
              <figcaption>无路况图</figcaption>
            </figure>
            <figure>
              <img src={`/api/hubs/${hub.id}/calibration/traffic`} alt="彩色实时路况图" />
              <figcaption>traffic=1 实时路况图</figcaption>
            </figure>
            <button onClick={confirm} disabled={busy}>确认彩色路况有效</button>
          </div>
        )}
        {message && <p className="inline-message">{message}</p>}
      </div>
    </section>
  );
}
