import json
from pathlib import Path

from app.amap import AmapStaticMapClient, AmapStaticMapError, StaticMapRequest
from app.calibration import changed_pixel_ratio
from app.settings import Settings


def main() -> int:
    settings = Settings()
    status = {
        "web_service_key_configured": Settings.configured(settings.amap_web_service_key),
        "js_key_configured": Settings.configured(settings.amap_js_key),
        "js_security_code_configured": Settings.configured(settings.amap_js_security_code),
    }
    if not status["web_service_key_configured"]:
        print(json.dumps({**status, "ok": False, "error": "缺少Web服务Key"}, ensure_ascii=False))
        return 1

    client = AmapStaticMapClient(key=settings.amap_web_service_key)
    request = {
        "center_lng": 114.4244,
        "center_lat": 30.6062,
        "zoom": 15,
    }
    try:
        base = client.download(StaticMapRequest(**request, traffic=False))
        traffic = client.download(StaticMapRequest(**request, traffic=True))
    except AmapStaticMapError as exc:
        print(json.dumps({**status, "ok": False, "error": str(exc)}, ensure_ascii=False))
        return 2
    finally:
        client.close()

    output_dir = Path(settings.storage_root) / "real-check"
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "wuhan-base.png").write_bytes(base.content)
    (output_dir / "wuhan-traffic.png").write_bytes(traffic.content)
    ratio = changed_pixel_ratio(base.content, traffic.content)
    print(
        json.dumps(
            {
                **status,
                "ok": True,
                "size": [traffic.width, traffic.height],
                "content_type": traffic.content_type,
                "changed_pixel_ratio": round(ratio, 8),
                "traffic_layer_detected": ratio > 0.00001,
                "output_directory": str(output_dir.resolve()),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

