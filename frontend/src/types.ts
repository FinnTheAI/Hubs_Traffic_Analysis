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
};

export type ConfigStatus = {
  web_service_key_configured: boolean;
  js_key_configured: boolean;
  js_security_code_configured: boolean;
  js_service_host_configured: boolean;
  ready_for_static_maps: boolean;
  ready_for_live_map: boolean;
};

export type CaptureTask = {
  id: number;
  capture_date: string;
  timezone: string;
  interval_minutes: number;
  status: string;
  expected_count: number;
  created_at: string;
};

export type MapConfig = {
  key: string;
  version: "2.0";
  service_host: string;
};

