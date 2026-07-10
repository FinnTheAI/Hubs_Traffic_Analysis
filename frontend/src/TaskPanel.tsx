import { useMemo, useState } from "react";

import { api } from "./api";
import type { CaptureTask, Hub } from "./types";

export default function TaskPanel({
  hubs,
  tasks,
  onTasksChanged
}: {
  hubs: Hub[];
  tasks: CaptureTask[];
  onTasksChanged: () => Promise<void>;
}) {
  const [candidateDate, setCandidateDate] = useState("");
  const [dates, setDates] = useState<string[]>([]);
  const calibratedIds = useMemo(
    () => hubs.filter((hub) => hub.area?.calibration_status === "calibrated").map((hub) => hub.id),
    [hubs]
  );
  const [selectedHubIds, setSelectedHubIds] = useState<number[]>([]);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  const addDate = () => {
    if (!candidateDate) return;
    setDates((current) => [...new Set([...current, candidateDate])].sort());
    setCandidateDate("");
  };

  const createTasks = async () => {
    setBusy(true);
    setMessage("");
    try {
      await api.createTasks(dates, selectedHubIds);
      setDates([]);
      await onTasksChanged();
      setMessage("典型日任务已创建，浏览器关闭后后端仍会继续采集");
    } catch (error) {
      setMessage((error as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="task-page">
      <header className="panel-heading">
        <div>
          <span className="eyebrow">15分钟颗粒度 · 00:00—23:45</span>
          <h2>典型日采集任务</h2>
          <p>每个日期独立生成日任务和ZIP归档。</p>
        </div>
      </header>
      <div className="planner-card">
        <div className="date-builder">
          <input
            type="date"
            min={new Date().toISOString().slice(0, 10)}
            value={candidateDate}
            onChange={(event) => setCandidateDate(event.target.value)}
          />
          <button className="secondary" onClick={addDate}>添加日期</button>
          <div className="date-chips">
            {dates.map((date) => (
              <button key={date} className="chip" onClick={() => setDates(dates.filter((item) => item !== date))}>
                {date} ×
              </button>
            ))}
          </div>
        </div>
        <div className="hub-checklist">
          <label className="select-all">
            <input
              type="checkbox"
              checked={calibratedIds.length > 0 && selectedHubIds.length === calibratedIds.length}
              onChange={(event) => setSelectedHubIds(event.target.checked ? calibratedIds : [])}
            />
            选择全部已校准枢纽
          </label>
          {hubs.map((hub) => {
            const calibrated = hub.area?.calibration_status === "calibrated";
            return (
              <label key={hub.id} className={!calibrated ? "disabled" : ""}>
                <input
                  type="checkbox"
                  disabled={!calibrated}
                  checked={selectedHubIds.includes(hub.id)}
                  onChange={(event) =>
                    setSelectedHubIds(
                      event.target.checked
                        ? [...selectedHubIds, hub.id]
                        : selectedHubIds.filter((id) => id !== hub.id)
                    )
                  }
                />
                {hub.name} {!calibrated && <small>待校准</small>}
              </label>
            );
          })}
        </div>
        <div className="estimate">
          预计生成 <strong>{dates.length * selectedHubIds.length * 96}</strong> 张图片
        </div>
        <button disabled={busy || dates.length === 0 || selectedHubIds.length === 0} onClick={createTasks}>
          创建典型日任务
        </button>
        {message && <p className="inline-message">{message}</p>}
      </div>
      <div className="task-list">
        {tasks.map((task) => (
          <article key={task.id}>
            <div>
              <strong>{task.capture_date}</strong>
              <span>{task.expected_count} 张 · {task.interval_minutes}分钟</span>
            </div>
            <span className={`status-pill ${task.status}`}>{task.status}</span>
            {task.status === "completed" && (
              <button
                className="secondary"
                onClick={async () => {
                  const artifact = await api.createExport(task.id);
                  setMessage(`导出正在生成：${artifact.status_url}`);
                }}
              >
                生成ZIP
              </button>
            )}
          </article>
        ))}
        {tasks.length === 0 && <div className="empty-state">还没有采集任务</div>}
      </div>
    </section>
  );
}

