import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.amap import StaticMapRequest
from app.baidu import BaiduMapCaptureClient, BaiduMapCaptureError
from app.database import Database
from app.models import Hub
from app.settings import Settings

CHECK_HUBS = ("广州南站", "北京首都T3航站楼")


def main() -> int:
    settings = Settings()
    if not Settings.configured(settings.baidu_browser_ak):
        print(json.dumps({"ok": False, "error": "百度浏览器端AK未配置"}, ensure_ascii=False))
        return 1

    database = Database(settings.database_url)
    database.create_schema()
    with database.session_factory() as session:
        hubs = session.scalars(
            select(Hub)
            .where(Hub.name.in_(CHECK_HUBS))
            .options(selectinload(Hub.area))
        ).all()
    hubs_by_name = {hub.name: hub for hub in hubs}
    output_dir = Path(settings.storage_root) / "real-check" / "baidu"
    output_dir.mkdir(parents=True, exist_ok=True)
    client = BaiduMapCaptureClient(
        browser_ak=settings.baidu_browser_ak,
        capture_origin=settings.baidu_capture_origin,
        browser_channel=settings.baidu_browser_channel,
        timeout_seconds=settings.baidu_capture_timeout_seconds,
    )
    results: list[dict[str, object]] = []
    try:
        for name in CHECK_HUBS:
            hub = hubs_by_name.get(name)
            if hub is None or hub.area is None:
                results.append({"hub": name, "ok": False, "error": "默认范围不存在"})
                continue
            area = hub.area
            request = {
                "center_lng": area.center_lng,
                "center_lat": area.center_lat,
                "zoom": area.zoom,
                "width": area.image_width,
                "height": area.image_height,
                "west": area.west,
                "south": area.south,
                "east": area.east,
                "north": area.north,
            }
            try:
                image = client.download(StaticMapRequest(**request, traffic=True))
                hub_dir = output_dir / name
                hub_dir.mkdir(parents=True, exist_ok=True)
                (hub_dir / "traffic.png").write_bytes(image.content)
                results.append(
                    {
                        "hub": name,
                        "ok": True,
                        "size": [image.width, image.height],
                        "zoom": image.zoom,
                        "actual_bounds": [
                            image.actual_west,
                            image.actual_south,
                            image.actual_east,
                            image.actual_north,
                        ],
                        "traffic_layer_same_session_verified": True,
                    }
                )
            except BaiduMapCaptureError as exc:
                results.append({"hub": name, "ok": False, "error": str(exc)})
    finally:
        client.close()

    report = {
        "ok": len(results) == len(CHECK_HUBS) and all(item["ok"] for item in results),
        "browser_ak_configured": True,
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
