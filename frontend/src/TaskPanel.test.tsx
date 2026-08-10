import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";

import TaskPanel from "./TaskPanel";

afterEach(() => vi.restoreAllMocks());

test("completed task exposes progress, captured images, and export download", async () => {
  const user = userEvent.setup();
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url === "/api/tasks/7") {
        return Response.json({
          id: 7,
          provider: "amap",
          capture_date: "2099-03-01",
          timezone: "Asia/Hong_Kong",
          interval_minutes: 15,
          start_time: "00:00",
          end_time: "23:45",
          status: "completed",
          expected_count: 96,
          created_at: "2099-02-01T00:00:00+08:00",
          item_counts: { success: 95, missing: 1 },
          snapshots: [{
            hub_id: 1,
            hub_name: "广州南站",
            west: 113.25,
            south: 22.98,
            east: 113.27,
            north: 23.0,
            aspect_ratio: "1:1",
            image_width: 1024,
            image_height: 1024,
            confirmed_at: "2099-02-01T01:00:00+08:00"
          }]
        });
      }
      if (url === "/api/tasks/7/items?limit=2000") {
        return Response.json([
          {
            id: 11,
            task_id: 7,
            hub_id: 1,
            scheduled_at: "2099-03-01T00:00:00+08:00",
            captured_at: "2099-03-01T00:00:04+08:00",
            status: "success",
            attempt_count: 1,
            storage_key: "capture.png",
            validation_status: "verified"
          }
        ]);
      }
      if (url === "/api/tasks/7/exports" && init?.method === "POST") {
        return Response.json({ id: 4, status: "pending", status_url: "/api/exports/4" });
      }
      if (url === "/api/exports/4") {
        return Response.json({
          id: 4,
          status: "ready",
          status_url: "/api/exports/4",
          download_url: "/api/exports/4/download"
        });
      }
      throw new Error(`Unexpected request: ${url}`);
    })
  );

  render(
    <TaskPanel
      hubs={[]}
      tasks={[{
        id: 7,
        provider: "amap",
        capture_date: "2099-03-01",
        timezone: "Asia/Hong_Kong",
        interval_minutes: 15,
        start_time: "00:00",
        end_time: "23:45",
        status: "completed",
        expected_count: 96,
        created_at: "2099-02-01T00:00:00+08:00"
      }]}
      onTasksChanged={vi.fn(async () => undefined)}
    />
  );

  await user.click(screen.getByRole("button", { name: "查看详情" }));
  expect(await screen.findByText("成功 95")).toBeVisible();
  expect(screen.getByAltText("广州南站 00:00")).toHaveAttribute(
    "src",
    "/api/tasks/7/items/11/image"
  );
  await user.click(screen.getByRole("button", { name: "生成 ZIP" }));
  expect(await screen.findByRole("link", { name: "下载 ZIP" })).toHaveAttribute(
    "href",
    "/api/exports/4/download"
  );
});

test("cancelled task can be permanently deleted after confirmation", async () => {
  const user = userEvent.setup();
  const onTasksChanged = vi.fn(async () => undefined);
  vi.spyOn(window, "confirm").mockReturnValue(true);
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    expect(String(input)).toBe("/api/tasks/9");
    expect(init?.method).toBe("DELETE");
    return Response.json({ deleted_task_id: 9 });
  });
  vi.stubGlobal("fetch", fetchMock);

  render(
    <TaskPanel
      hubs={[]}
      tasks={[{
        id: 9,
        provider: "amap",
        capture_date: "2099-03-02",
        timezone: "Asia/Hong_Kong",
        interval_minutes: 15,
        start_time: "10:30",
        end_time: "22:30",
        status: "cancelled",
        expected_count: 490,
        created_at: "2099-02-01T00:00:00+08:00"
      }]}
      onTasksChanged={onTasksChanged}
    />
  );

  await user.click(screen.getByRole("button", { name: "删除任务" }));
  expect(window.confirm).toHaveBeenCalled();
  expect(fetchMock).toHaveBeenCalledOnce();
  expect(onTasksChanged).toHaveBeenCalledOnce();
  expect(await screen.findByText("已取消任务已删除")).toBeVisible();
});
