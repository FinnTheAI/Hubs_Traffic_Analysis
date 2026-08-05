import { useEffect, useMemo, useState } from "react";

import { api } from "./api";
import type { CaptureItem, CaptureTask, ExportArtifact, Hub, Provider, TaskDetail } from "./types";

const statusLabels: Record<string, string> = {
  awaiting_confirmation: "待确认范围", scheduled: "待采集", running: "采集中", completed: "已完成", cancelled: "已取消",
  success: "成功", missing: "缺失", pending: "待采集", retrying: "重试中"
};

export default function TaskPanel({ hubs, tasks, onTasksChanged }: {
  hubs: Hub[]; tasks: CaptureTask[]; onTasksChanged: () => Promise<void>;
}) {
  const [candidateDate, setCandidateDate] = useState("");
  const [dates, setDates] = useState<string[]>([]);
  const [startTime, setStartTime] = useState("00:00");
  const [endTime, setEndTime] = useState("23:45");
  const [provider, setProvider] = useState<Provider>("amap");
  const calibratedIds = useMemo(
    () => hubs.filter((hub) => provider === "amap"
      ? hub.area?.calibration_status === "calibrated"
      : hub.provider_calibrations.baidu?.status === "calibrated"
        && hub.provider_calibrations.baidu.area_version === hub.area?.version
    ).map((hub) => hub.id),
    [hubs, provider]
  );
  const [selectedHubIds, setSelectedHubIds] = useState<number[]>([]);
  const [selectedTask, setSelectedTask] = useState<TaskDetail | null>(null);
  const [items, setItems] = useState<CaptureItem[]>([]);
  const [artifact, setArtifact] = useState<ExportArtifact | null>(null);
  const [hubFilter, setHubFilter] = useState("all");
  const [statusFilter, setStatusFilter] = useState("all");
  const [visibleCount, setVisibleCount] = useState(48);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const timer = window.setInterval(() => void onTasksChanged(), 15_000);
    return () => window.clearInterval(timer);
  }, [onTasksChanged]);

  useEffect(() => {
    if (!selectedTask) return;
    const taskId = selectedTask.id;
    const timer = window.setInterval(async () => {
      try {
        const [detail, nextItems] = await Promise.all([api.task(taskId), api.taskItems(taskId)]);
        setSelectedTask(detail);
        setItems(nextItems);
      } catch (error) {
        setMessage((error as Error).message);
      }
    }, 15_000);
    return () => window.clearInterval(timer);
  }, [selectedTask?.id]);

  useEffect(() => {
    if (!artifact || artifact.status !== "pending") return;
    const timer = window.setInterval(async () => {
      try { setArtifact(await api.exportStatus(artifact.status_url)); }
      catch (error) { setMessage((error as Error).message); }
    }, 2_000);
    return () => window.clearInterval(timer);
  }, [artifact]);

  const createTasks = async () => {
    setBusy(true); setMessage("");
    try {
      await api.createTasks(dates, selectedHubIds, startTime, endTime, provider);
      setDates([]); await onTasksChanged();
      setMessage("典型日任务已创建；关闭浏览器后，后台采集仍会继续。");
    } catch (error) { setMessage((error as Error).message); }
    finally { setBusy(false); }
  };

  const openTask = async (taskId: number) => {
    setMessage("");
    try {
      const [detail, nextItems] = await Promise.all([api.task(taskId), api.taskItems(taskId)]);
      setSelectedTask(detail); setItems(nextItems); setArtifact(null);
      setHubFilter("all"); setStatusFilter("all"); setVisibleCount(48);
    } catch (error) { setMessage((error as Error).message); }
  };

  const createExport = async () => {
    if (!selectedTask) return;
    setBusy(true);
    try {
      const pending = await api.createExport(selectedTask.id);
      setArtifact(await api.exportStatus(pending.status_url));
    } catch (error) { setMessage((error as Error).message); }
    finally { setBusy(false); }
  };

  const confirmRange = async (hubId: number) => {
    if (!selectedTask) return;
    setBusy(true);
    try {
      await api.confirmTaskRange(selectedTask.id, hubId);
      await openTask(selectedTask.id);
      await onTasksChanged();
      setMessage("该枢纽任务范围已确认");
    } catch (error) { setMessage((error as Error).message); }
    finally { setBusy(false); }
  };

  const deleteTask = async (task: CaptureTask) => {
    if (!window.confirm(`确定永久删除 ${task.capture_date} 的已取消任务吗？`)) return;
    setBusy(true); setMessage("");
    try {
      await api.deleteTask(task.id);
      if (selectedTask?.id === task.id) {
        setSelectedTask(null); setItems([]); setArtifact(null);
      }
      await onTasksChanged();
      setMessage("已取消任务已删除");
    } catch (error) { setMessage((error as Error).message); }
    finally { setBusy(false); }
  };

  const hubNames = new Map(selectedTask?.snapshots.map((hub) => [hub.hub_id, hub.hub_name]));
  const filteredItems = items.filter((item) =>
    (hubFilter === "all" || item.hub_id === Number(hubFilter))
    && (statusFilter === "all" || item.status === statusFilter)
  );
  const minutes = (value: string) => Number(value.slice(0, 2)) * 60 + Number(value.slice(3));
  const slotCount = Math.max(0, Math.floor((minutes(endTime) - minutes(startTime)) / 15) + 1);

  return (
    <section className="task-page">
      <header className="panel-heading"><div>
        <span className="eyebrow">15分钟颗粒度 · 自定义采集时段</span>
        <h2>典型日采集任务</h2><p>每个日期独立生成日任务和 ZIP 归档，页面每 15 秒自动刷新。</p>
      </div></header>
      <div className="planner-card">
        <div className="provider-selector"><strong>采集平台</strong>
          <label><input type="radio" name="provider" checked={provider === "amap"} onChange={() => { setProvider("amap"); setSelectedHubIds([]); }} />高德</label>
          <label><input type="radio" name="provider" checked={provider === "baidu"} onChange={() => { setProvider("baidu"); setSelectedHubIds([]); }} />百度</label>
        </div>
        <div className="date-builder">
          <input aria-label="采集日期" type="date" min={new Date().toISOString().slice(0, 10)} value={candidateDate} onChange={(event) => setCandidateDate(event.target.value)} />
          <button className="secondary" onClick={() => {
            if (candidateDate) setDates((current) => [...new Set([...current, candidateDate])].sort());
            setCandidateDate("");
          }}>添加日期</button>
          <div className="date-chips">{dates.map((date) => (
            <button key={date} className="chip" onClick={() => setDates(dates.filter((item) => item !== date))}>{date} ×</button>
          ))}</div>
        </div>
        <div className="time-window">
          <label>开始时间 <input type="time" step="900" value={startTime} onChange={(event) => setStartTime(event.target.value)} /></label>
          <label>结束时间 <input type="time" step="900" value={endTime} onChange={(event) => setEndTime(event.target.value)} /></label>
          <span>含首尾，共 {slotCount} 个时刻/枢纽</span>
        </div>
        <div className="hub-checklist">
          <label className="select-all"><input type="checkbox" checked={calibratedIds.length > 0 && selectedHubIds.length === calibratedIds.length} onChange={(event) => setSelectedHubIds(event.target.checked ? calibratedIds : [])} />选择全部已校准枢纽</label>
          {hubs.map((hub) => {
            const calibrated = calibratedIds.includes(hub.id);
            return <label key={hub.id} className={!calibrated ? "disabled" : ""}>
              <input type="checkbox" disabled={!calibrated} checked={selectedHubIds.includes(hub.id)} onChange={(event) => setSelectedHubIds(event.target.checked ? [...selectedHubIds, hub.id] : selectedHubIds.filter((id) => id !== hub.id))} />
              {hub.name} {!calibrated && <small>待校准</small>}
            </label>;
          })}
        </div>
        <div className="estimate">预计生成 <strong>{dates.length * selectedHubIds.length * slotCount}</strong> 张图片</div>
        <button disabled={busy || dates.length === 0 || selectedHubIds.length === 0 || slotCount === 0} onClick={createTasks}>创建典型日任务</button>
        {message && <p className="inline-message">{message}</p>}
      </div>
      <div className="task-list">
        {tasks.map((task) => <article key={task.id}>
          <div><strong>{task.capture_date} · {task.provider === "baidu" ? "百度" : "高德"}</strong><span>{task.start_time}–{task.end_time} · {task.expected_count} 张 · {task.interval_minutes}分钟</span></div>
          <span className={`status-pill ${task.status}`}>{statusLabels[task.status] ?? task.status}</span>
          <button className="secondary" onClick={() => void openTask(task.id)}>查看详情</button>
          {(["awaiting_confirmation", "scheduled"].includes(task.status)) && <button className="danger" onClick={async () => { await api.cancelTask(task.id); await onTasksChanged(); }}>取消任务</button>}
          {task.status === "cancelled" && <button className="danger" disabled={busy} onClick={() => void deleteTask(task)}>删除任务</button>}
        </article>)}
        {tasks.length === 0 && <div className="empty-state">还没有采集任务</div>}
      </div>
      {selectedTask && <section className="task-detail">
        <div className="detail-heading"><div><span className="eyebrow">任务 #{selectedTask.id} · {selectedTask.provider === "baidu" ? "百度" : "高德"}</span><h3>{selectedTask.capture_date} 采集结果</h3></div>
          {(["running", "completed"].includes(selectedTask.status)) && <button disabled={busy} onClick={createExport}>{selectedTask.status === "running" ? "导出当前结果" : "生成 ZIP"}</button>}
        </div>
        <section className="range-confirmation">
          <div className="range-confirmation-heading">
            <div><h4>采集前范围确认</h4><p>请逐一检查任务快照；全部确认前 Worker 不会采集。</p></div>
            <strong>{selectedTask.snapshots.filter((snapshot) => snapshot.confirmed_at).length} / {selectedTask.snapshots.length} 已确认</strong>
          </div>
          <div className="range-review-grid">
            {selectedTask.snapshots.map((snapshot) => (
              <article key={snapshot.hub_id} className={snapshot.confirmed_at ? "confirmed" : ""}>
                <img
                  src={`/api/tasks/${selectedTask.id}/snapshots/${snapshot.hub_id}/calibration-traffic`}
                  alt={`${snapshot.hub_name}任务范围路况图`}
                />
                <div><strong>{snapshot.hub_name}</strong><span>{snapshot.aspect_ratio} · {snapshot.image_width}×{snapshot.image_height}</span></div>
                <small>西 {snapshot.west.toFixed(6)} · 南 {snapshot.south.toFixed(6)}<br />东 {snapshot.east.toFixed(6)} · 北 {snapshot.north.toFixed(6)}</small>
                <button disabled={busy || Boolean(snapshot.confirmed_at)} onClick={() => void confirmRange(snapshot.hub_id)}>
                  {snapshot.confirmed_at ? "已确认" : "确认此范围"}
                </button>
              </article>
            ))}
          </div>
        </section>
        <div className="count-grid">{Object.entries(selectedTask.item_counts).map(([status, count]) => <span key={status}><strong>{statusLabels[status] ?? status} {count}</strong></span>)}</div>
        {artifact?.status === "pending" && <p className="inline-message">ZIP 正在生成…</p>}
        {artifact?.status === "failed" && <p className="global-error">ZIP 生成失败：{artifact.error_summary}</p>}
        {artifact?.status === "ready" && artifact.download_url && <a className="download-link" href={artifact.download_url}>下载 ZIP</a>}
        <div className="result-filters">
          <label>枢纽 <select value={hubFilter} onChange={(event) => { setHubFilter(event.target.value); setVisibleCount(48); }}><option value="all">全部</option>{selectedTask.snapshots.map((hub) => <option key={hub.hub_id} value={hub.hub_id}>{hub.hub_name}</option>)}</select></label>
          <label>状态 <select value={statusFilter} onChange={(event) => { setStatusFilter(event.target.value); setVisibleCount(48); }}><option value="all">全部</option><option value="success">成功</option><option value="missing">缺失</option><option value="retrying">重试中</option><option value="pending">待采集</option></select></label>
          <span>显示 {Math.min(visibleCount, filteredItems.length)} / {filteredItems.length}</span>
        </div>
        <div className="image-grid">{filteredItems.slice(0, visibleCount).map((item) => {
          const time = new Date(item.scheduled_at).toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit", hour12: false });
          const name = hubNames.get(item.hub_id) ?? `枢纽 ${item.hub_id}`;
          const imageUrl = `/api/tasks/${selectedTask.id}/items/${item.id}/image`;
          return <figure key={item.id}>{item.status === "success"
            ? <a href={imageUrl} target="_blank" rel="noreferrer"><img loading="lazy" src={imageUrl} alt={`${name} ${time}`} /></a>
            : <div className="missing-image">{statusLabels[item.status] ?? item.status}</div>}
            <figcaption>{name} · {time} · {item.status === "success" ? (item.validation_status === "verified" ? "已校验" : "待检查") : (item.error_summary ?? "尚无图片")}</figcaption></figure>;
        })}</div>
        {visibleCount < filteredItems.length && <button className="secondary load-more" onClick={() => setVisibleCount((count) => count + 48)}>加载更多</button>}
      </section>}
    </section>
  );
}
