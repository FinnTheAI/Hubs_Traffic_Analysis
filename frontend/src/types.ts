export type AreaProfile = {
  id: number;
  west: number;
  south: number;
  east: number;
  north: number;
  center_lng: number;
  center_lat: number;
  zoom: number;
  actual_west: number;
  actual_south: number;
  actual_east: number;
  actual_north: number;
  aspect_ratio: "1:1" | "4:3" | "16:9";
  image_width: number;
  image_height: number;
  calibration_status: "pending" | "review_required" | "calibrated";
  calibrated_at: string | null;
  changed_pixel_ratio: number | null;
  version: number;
};

export type Hub = {
  id: number;
  name: string;
  city: string;
  kind: string;
  center_lng: number;
  center_lat: number;
  active: boolean;
  area: AreaProfile | null;
  provider_calibrations: Record<string, ProviderCalibration>;
};

export type Provider = "amap" | "baidu";

export type ProviderCalibration = {
  provider: Provider;
  area_version: number;
  status: "pending" | "review_required" | "calibrated";
  calibrated_at: string | null;
  changed_pixel_ratio: number | null;
};

export type ConfigStatus = {
  web_service_key_configured: boolean;
  js_key_configured: boolean;
  js_security_code_configured: boolean;
  js_service_host_configured: boolean;
  ready_for_static_maps: boolean;
  ready_for_live_map: boolean;
  baidu_browser_ak_configured: boolean;
  ready_for_baidu_live_map: boolean;
  ready_for_baidu_capture: boolean;
};

export type CaptureTask = {
  id: number;
  provider: Provider;
  capture_date: string;
  timezone: string;
  interval_minutes: number;
  start_time: string;
  end_time: string;
  status: string;
  expected_count: number;
  created_at: string;
};

export type TaskDetail = CaptureTask & {
  item_counts: Record<string, number>;
  snapshots: Array<{
    hub_id: number;
    hub_name: string;
    west: number;
    south: number;
    east: number;
    north: number;
    aspect_ratio: "1:1" | "4:3" | "16:9";
    image_width: number;
    image_height: number;
    confirmed_at: string | null;
  }>;
};

export type CaptureItem = {
  id: number;
  task_id: number;
  hub_id: number;
  scheduled_at: string;
  captured_at: string | null;
  status: string;
  attempt_count: number;
  storage_key: string | null;
  validation_status: string | null;
  error_summary?: string | null;
};

export type ExportArtifact = {
  id: number;
  status: "pending" | "ready" | "failed";
  status_url: string;
  download_url?: string | null;
  error_summary?: string | null;
};

export type MapConfig = {
  key: string;
  version: "2.0";
  service_host: string;
};

export type BaiduMapConfig = {
  key: string;
  version: "4.0";
};
