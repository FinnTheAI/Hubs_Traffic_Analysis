import json
import time
from pathlib import Path

from app.amap import AmapStaticMapClient, AmapStaticMapError, StaticMapRequest
from app.calibration import changed_pixel_ratio
from app.geo import Bounds, map_view_for_bounds
from app.hubs import SEED_HUBS
from app.settings import Settings


def default_view(longitude: float, latitude: float):
    # About 2 km × 2 km at China's latitudes; the Web UI remains the authority
    # for each final user-adjusted rectangle.
    return map_view_for_bounds(
        Bounds(
            west=longitude - 0.011,
            south=latitude - 0.009,
            east=longitude + 0.011,
            north=latitude + 0.009,
        )
    )


def main() -> int:
    settings = Settings()
    configured = {
        "web_service_key_configured": Settings.configured(settings.amap_web_service_key),
        "js_key_configured": Settings.configured(settings.amap_js_key),
        "js_security_code_configured": Settings.configured(settings.amap_js_security_code),
    }
    if not configured["web_service_key_configured"]:
        print(
            json.dumps(
                {**configured, "ok": False, "error": "缺少Web服务Key"},
                ensure_ascii=False,
            )
        )
        return 1

    output_dir = Path(settings.storage_root) / "real-check"
    output_dir.mkdir(parents=True, exist_ok=True)
    results = []
    client = AmapStaticMapClient(key=settings.amap_web_service_key)
    try:
        for name, _city, _kind, longitude, latitude in SEED_HUBS:
            view = default_view(longitude, latitude)
            request = {
                "center_lng": view.center_lng,
                "center_lat": view.center_lat,
                "zoom": view.zoom,
            }
            try:
                base = client.download(StaticMapRequest(**request, traffic=False))
                time.sleep(0.36)
                traffic = client.download(StaticMapRequest(**request, traffic=True))
                time.sleep(0.36)
                hub_dir = output_dir / name
                hub_dir.mkdir(parents=True, exist_ok=True)
                (hub_dir / "base.png").write_bytes(base.content)
                (hub_dir / "traffic.png").write_bytes(traffic.content)
                ratio = changed_pixel_ratio(base.content, traffic.content)
                results.append({
                    "hub": name,
                    "ok": True,
                    "size": [traffic.width, traffic.height],
                    "content_type": traffic.content_type,
                    "zoom": view.zoom,
                    "changed_pixel_ratio": round(ratio, 8),
                    "traffic_layer_detected": ratio > 0.00001,
                })
            except AmapStaticMapError as exc:
                results.append({"hub": name, "ok": False, "error": str(exc)})
    finally:
        client.close()

    report = {
        **configured,
        "ok": all(item["ok"] and item.get("traffic_layer_detected") for item in results),
        "hubs_checked": len(results),
        "results": results,
        "output_directory": str(output_dir.resolve()),
    }
    (output_dir / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
