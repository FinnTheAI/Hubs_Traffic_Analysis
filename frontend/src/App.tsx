import { useCallback, useEffect, useState } from "react";

import { api } from "./api";
import BaiduMapPanel from "./BaiduMapPanel";
import LoginPage from "./LoginPage";
import MapPanel from "./MapPanel";
import SettingsPanel from "./SettingsPanel";
import TaskPanel from "./TaskPanel";
import type { CaptureTask, ConfigStatus, Hub, Provider } from "./types";
import "./styles.css";

const emptyConfig: ConfigStatus = {
  web_service_key_configured: false,
  js_key_configured: false,
  js_security_code_configured: false,
  js_service_host_configured: false,
  ready_for_static_maps: false,
  ready_for_live_map: false,
  baidu_browser_ak_configured: false,
  ready_for_baidu_live_map: false,
  ready_for_baidu_capture: false
};

export default function App() {
  const [hubs, setHubs] = useState<Hub[]>([]);
  const [tasks, setTasks] = useState<CaptureTask[]>([]);
  const [config, setConfig] = useState<ConfigStatus>(emptyConfig);
  const [selectedHubId, setSelectedHubId] = useState<number | null>(null);
  const [view, setView] = useState<"map" | "tasks" | "settings">("map");
  const [provider, setProvider] = useState<Provider>("amap");
  const [error, setError] = useState("");
  const [authenticated, setAuthenticated] = useState<boolean | null>(null);

  const refreshHubs = useCallback(async () => {
    const nextHubs = await api.hubs();
    setHubs(nextHubs);
    setSelectedHubId((current) => current ?? nextHubs[0]?.id ?? null);
  }, []);
  const refreshTasks = useCallback(async () => setTasks(await api.tasks()), []);

  useEffect(() => {
    api.authStatus()
      .then((status) => setAuthenticated(status.authenticated))
      .catch((reason: Error) => setError(reason.message));
  }, []);

  useEffect(() => {
    if (!authenticated) return;
    Promise.all([refreshHubs(), refreshTasks(), api.configStatus().then(setConfig)]).catch(
      (reason: Error) => setError(reason.message)
    );
  }, [authenticated, refreshHubs, refreshTasks]);

  const selectedHub = hubs.find((hub) => hub.id === selectedHubId) ?? hubs[0];

  if (authenticated === null) {
    return <div className="app-loading">正在检查内部访问权限…</div>;
  }
  if (!authenticated) {
    return <LoginPage onLoggedIn={() => setAuthenticated(true)} />;
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-mark">枢</span>
          <div><strong>枢纽路况研究台</strong><small>HUB TRAFFIC LAB</small></div>
        </div>
        <nav className="primary-nav" aria-label="主导航">
          <button className={view === "map" ? "active" : ""} onClick={() => setView("map")}>实时地图</button>
          <button className={view === "tasks" ? "active" : ""} onClick={() => setView("tasks")}>典型日任务</button>
          <button className={view === "settings" ? "active" : ""} onClick={() => setView("settings")}>API设置</button>
        </nav>
        <div className="hub-nav">
          <span className="nav-label">研究枢纽 · {hubs.length}</span>
          {hubs.map((hub) => (
            <button
              key={hub.id}
              className={hub.id === selectedHubId ? "selected" : ""}
              onClick={() => { setSelectedHubId(hub.id); setView("map"); }}
            >
              <span>{hub.name}</span>
              <i className={hub.area?.calibration_status === "calibrated" ? "ready" : ""} />
            </button>
          ))}
        </div>
        <div className="sidebar-footer">
          <span className={config.ready_for_static_maps && config.ready_for_live_map ? "online" : "warning"} />
          {config.ready_for_static_maps && config.ready_for_live_map ? "高德API已就绪" : "API配置待检查"}
        </div>
      </aside>
      <main>
        {error && <div className="global-error">{error}</div>}
        {view === "map" && <div className="provider-switch" role="group" aria-label="地图平台">
          <button className={provider === "amap" ? "active" : ""} onClick={() => setProvider("amap")}>高德地图</button>
          <button className={provider === "baidu" ? "active" : ""} onClick={() => setProvider("baidu")}>百度地图</button>
        </div>}
        {view === "map" && selectedHub && (
          provider === "amap"
            ? <MapPanel hub={selectedHub} config={config} onHubUpdated={refreshHubs} />
            : <BaiduMapPanel hub={selectedHub} config={config} onHubUpdated={refreshHubs} />
        )}
        {view === "tasks" && (
          <TaskPanel hubs={hubs} tasks={tasks} onTasksChanged={refreshTasks} />
        )}
        {view === "settings" && <SettingsPanel config={config} />}
      </main>
    </div>
  );
}
