import type {
  AreaProfile,
  BaiduMapConfig,
  CaptureItem,
  CaptureTask,
  ConfigStatus,
  ExportArtifact,
  Hub,
  MapConfig,
  Provider,
  TaskDetail
} from "./types";

export async function apiFetch<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, {
    ...init,
    headers: {
      "content-type": "application/json",
      ...init?.headers
    }
  });
  if (!response.ok) {
    let message = `请求失败（${response.status}）`;
    try {
      const payload = (await response.json()) as { detail?: string };
      if (payload.detail) message = payload.detail;
    } catch {
      // Keep the status-based message when the body is not JSON.
    }
    throw new Error(message);
  }
  return (await response.json()) as T;
}

export const api = {
  authStatus: () =>
    apiFetch<{ authenticated: boolean; username: string | null; auth_required: boolean }>(
      "/api/auth/status"
    ),
  login: async (username: string, password: string) => {
    const response = await fetch("/api/auth/login", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ username, password })
    });
    if (!response.ok) {
      const payload = (await response.json()) as { detail?: string };
      throw new Error(payload.detail ?? "登录失败");
    }
  },
  logout: () => fetch("/api/auth/logout", { method: "POST" }),
  hubs: () => apiFetch<Hub[]>("/api/hubs"),
  configStatus: () => apiFetch<ConfigStatus>("/api/config/status"),
  mapConfig: () => apiFetch<MapConfig>("/api/config/map"),
  baiduMapConfig: () => apiFetch<BaiduMapConfig>("/api/config/baidu-map"),
  tasks: () => apiFetch<CaptureTask[]>("/api/tasks"),
  task: (taskId: number) => apiFetch<TaskDetail>(`/api/tasks/${taskId}`),
  taskItems: (taskId: number) => apiFetch<CaptureItem[]>(`/api/tasks/${taskId}/items?limit=2000`),
  cancelTask: (taskId: number) =>
    apiFetch<CaptureTask>(`/api/tasks/${taskId}/cancel`, { method: "POST" }),
  deleteTask: (taskId: number) =>
    apiFetch<{ deleted_task_id: number }>(`/api/tasks/${taskId}`, { method: "DELETE" }),
  confirmTaskRange: (taskId: number, hubId: number) =>
    apiFetch<{ task_status: string; confirmed_count: number; expected_count: number }>(
      `/api/tasks/${taskId}/snapshots/${hubId}/confirm`,
      { method: "POST" }
    ),
  saveArea: (
    hubId: number,
    area: Pick<AreaProfile, "west" | "south" | "east" | "north" | "aspect_ratio">
  ) =>
    apiFetch<AreaProfile>(`/api/hubs/${hubId}/area`, {
      method: "PUT",
      body: JSON.stringify(area)
    }),
  calibrate: (hubId: number) =>
    apiFetch<AreaProfile>(`/api/hubs/${hubId}/calibration`, { method: "POST" }),
  confirmCalibration: (hubId: number) =>
    apiFetch<AreaProfile>(`/api/hubs/${hubId}/calibration/confirm`, { method: "POST" }),
  calibrateBaidu: (hubId: number) =>
    apiFetch<unknown>(`/api/baidu/hubs/${hubId}/calibration`, { method: "POST" }),
  confirmBaiduCalibration: (hubId: number) =>
    apiFetch<unknown>(`/api/baidu/hubs/${hubId}/calibration/confirm`, { method: "POST" }),
  createTasks: (
    dates: string[], hubIds: number[], startTime: string, endTime: string,
    provider: Provider = "amap"
  ) =>
    apiFetch<CaptureTask[]>("/api/tasks", {
      method: "POST",
      body: JSON.stringify({ provider, dates, hub_ids: hubIds, start_time: startTime, end_time: endTime })
    }),
  createExport: (taskId: number) =>
    apiFetch<ExportArtifact>(`/api/tasks/${taskId}/exports`, { method: "POST" }),
  exportStatus: (statusUrl: string) => apiFetch<ExportArtifact>(statusUrl)
};
