import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";

import App from "./App";

const hubs = [
  {
    id: 1,
    name: "广州南站",
    city: "广州",
    kind: "铁路站",
    center_lng: 113.269,
    center_lat: 22.988,
    active: true,
    area: null
  },
  {
    id: 2,
    name: "武汉站",
    city: "武汉",
    kind: "铁路站",
    center_lng: 114.4244,
    center_lat: 30.6062,
    active: true,
    area: null
  }
];

vi.stubGlobal(
  "fetch",
  vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    if (url === "/api/auth/status") {
      return new Response(
        JSON.stringify({ authenticated: true, username: "admin", auth_required: true }),
        { status: 200, headers: { "content-type": "application/json" } }
      );
    }
    if (url === "/api/hubs") {
      return new Response(JSON.stringify(hubs), {
        status: 200,
        headers: { "content-type": "application/json" }
      });
    }
    if (url === "/api/config/status") {
      return new Response(
        JSON.stringify({
          web_service_key_configured: false,
          js_key_configured: false,
          js_security_code_configured: false,
          js_service_host_configured: false,
          ready_for_static_maps: false,
          ready_for_live_map: false
        }),
        { status: 200, headers: { "content-type": "application/json" } }
      );
    }
    if (url === "/api/tasks") {
      return new Response("[]", {
        status: 200,
        headers: { "content-type": "application/json" }
      });
    }
    throw new Error(`Unexpected request: ${url}`);
  })
);

test("researcher can switch hubs and see that API setup is required", async () => {
  const user = userEvent.setup();
  render(<App />);

  await screen.findByRole("button", { name: /广州南站/ });
  await user.click(screen.getByRole("button", { name: /武汉站/ }));

  await waitFor(() => expect(screen.getByRole("heading", { name: "武汉站" })).toBeVisible());
  expect(screen.getByText("尚未配置高德 API")).toBeVisible();
  await user.click(screen.getByRole("button", { name: "典型日任务" }));
  expect(screen.getByRole("button", { name: "创建典型日任务" })).toBeVisible();
});
