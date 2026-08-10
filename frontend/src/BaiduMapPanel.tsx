import { useEffect, useRef, useState } from "react";

import { api } from "./api";
import type { ConfigStatus, Hub } from "./types";

declare global {
  interface Window {
    BMap?: any;
    BMAP_COORD_GCJ02?: unknown;
  }
}

let loader: Promise<any> | null = null;

function loadBaiduMap(key: string): Promise<any> {
  if (window.BMap) return Promise.resolve(window.BMap);
  if (loader) return loader;
  loader = new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = `https://api.map.baidu.com/api?v=4.0&ak=${encodeURIComponent(key)}`;
    script.onload = () => {
      if (window.BMap) resolve(window.BMap);
      else { script.remove(); loader = null; reject(new Error("百度地图加载失败")); }
    };
    script.onerror = () => {
      script.remove(); loader = null;
      reject(new Error("百度地图脚本加载失败，请检查AK与Referer白名单"));
    };
    document.head.appendChild(script);
  });
  return loader;
}

export default function BaiduMapPanel({ hub, config, onHubUpdated }: {
  hub: Hub; config: ConfigStatus; onHubUpdated: () => Promise<void>;
}) {
  const container = useRef<HTMLDivElement>(null);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [refreshToken, setRefreshToken] = useState(0);
  const [trafficVisible, setTrafficVisible] = useState(true);
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null);
  const mapRef = useRef<any>(null);
  const trafficLayerRef = useRef<any>(null);
  const calibration = hub.provider_calibrations.baidu;

  useEffect(() => {
    if (!config.ready_for_baidu_live_map || !container.current || !hub.area) return;
    let disposed = false;
    api.baiduMapConfig().then(({ key }) => loadBaiduMap(key)).then((BMap) => {
      if (disposed || !container.current || !hub.area) return;
      BMap.coordType = window.BMAP_COORD_GCJ02;
      const map = new BMap.Map(container.current, { enableMapClick: false });
      map.centerAndZoom(new BMap.Point(hub.area.center_lng, hub.area.center_lat), hub.area.zoom);
      map.setViewport([
        new BMap.Point(hub.area.actual_west, hub.area.actual_south),
        new BMap.Point(hub.area.actual_east, hub.area.actual_north)
      ], { margins: [0, 0, 0, 0] });
      mapRef.current = map;
      trafficLayerRef.current = new BMap.TrafficLayer();
      map.addLayer(trafficLayerRef.current);
      setTrafficVisible(true);
      setUpdatedAt(new Date());
      const points = [
        [hub.area.west, hub.area.south], [hub.area.east, hub.area.south],
        [hub.area.east, hub.area.north], [hub.area.west, hub.area.north]
      ].map(([lng, lat]) => new BMap.Point(lng, lat));
      map.addOverlay(new BMap.Polygon(points, {
        strokeColor: "#1677ff", strokeWeight: 3, fillColor: "#1677ff", fillOpacity: 0.08
      }));
    }).catch((error: Error) => setMessage(error.message));
    return () => { disposed = true; };
  }, [config.ready_for_baidu_live_map, hub.id, hub.area?.version, refreshToken]);

  useEffect(() => {
    const timer = window.setInterval(() => setRefreshToken((value) => value + 1), 180_000);
    return () => window.clearInterval(timer);
  }, []);

  const toggleTraffic = () => {
    const map = mapRef.current;
    const layer = trafficLayerRef.current;
    if (!map || !layer) return;
    if (trafficVisible) map.removeLayer(layer); else map.addLayer(layer);
    setTrafficVisible(!trafficVisible);
  };

  const runCalibration = async () => {
    setBusy(true); setMessage("正在生成百度无路况/实时路况对照图…");
    try {
      await api.calibrateBaidu(hub.id); await onHubUpdated();
      setMessage("对照图已生成，请确认彩色实时路况和范围。 ");
    } catch (error) { setMessage((error as Error).message); }
    finally { setBusy(false); }
  };
  const confirm = async () => {
    setBusy(true);
    try { await api.confirmBaiduCalibration(hub.id); await onHubUpdated(); setMessage("百度采集范围已确认"); }
    catch (error) { setMessage((error as Error).message); }
    finally { setBusy(false); }
  };

  return <section className="map-page">
    <header className="panel-heading"><div><span className="eyebrow">百度 JS API 4.0 · 实时交通图层</span>
      <h2>{hub.name}</h2><p>与高德共用已保存的矩形范围；如需修改范围，请切换到高德地图。{updatedAt && ` 最近刷新 ${updatedAt.toLocaleTimeString("zh-CN")}`}</p></div>
      <div className="range-actions"><button className="secondary" onClick={toggleTraffic}>{trafficVisible ? "隐藏路况" : "显示路况"}</button><button onClick={() => setRefreshToken((value) => value + 1)}>刷新路况</button></div>
    </header>
    {!config.ready_for_baidu_live_map
      ? <div className="empty-state">请先在 .env 填写 BAIDU_BROWSER_AK，再重新启动服务。</div>
      : <div ref={container} className="map-container" aria-label="百度实时路况地图" />}
    <div className="calibration-card">
      <div><strong>百度截图校准</strong><span>状态：{calibration?.status ?? "待校准"}</span></div>
      <button disabled={busy || !config.ready_for_baidu_capture} onClick={() => void runCalibration()}>生成百度对照图</button>
      {calibration?.status === "review_required" && <button disabled={busy} onClick={() => void confirm()}>确认百度范围</button>}
      {calibration && <div className="calibration-images">
        <figure><img src={`/api/baidu/hubs/${hub.id}/calibration/base?v=${hub.area?.version}`} alt="百度无路况底图" /><figcaption>无路况底图</figcaption></figure>
        <figure><img src={`/api/baidu/hubs/${hub.id}/calibration/traffic?v=${hub.area?.version}`} alt="百度实时路况图" /><figcaption>实时路况图</figcaption></figure>
      </div>}
      {message && <p className="inline-message">{message}</p>}
    </div>
  </section>;
}
