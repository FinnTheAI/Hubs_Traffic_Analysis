import json
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from app import models  # noqa: F401
from app.amap import AmapStaticMapClient
from app.baidu import BaiduMapCaptureClient
from app.database import Database
from app.hubs import seed_hubs
from app.settings import Settings
from app.worker import CaptureWorker


def main() -> int:
    settings = Settings()
    database = Database(settings.database_url)
    database.create_schema()
    seed_hubs(database)
    client = AmapStaticMapClient(key=settings.amap_web_service_key)
    baidu_client = BaiduMapCaptureClient(
        browser_ak=settings.baidu_browser_ak,
        capture_origin=settings.baidu_capture_origin,
        browser_channel=settings.baidu_browser_channel,
        timeout_seconds=settings.baidu_capture_timeout_seconds,
    )
    worker = CaptureWorker(
        database=database,
        amap_client=client,
        baidu_client=baidu_client,
        storage_root=settings.storage_root,
        timezone=settings.timezone,
        max_qps=settings.amap_max_qps,
        baidu_max_qps=settings.baidu_max_qps,
    )
    heartbeat = Path(settings.storage_root) / "worker-heartbeat.json"
    heartbeat.parent.mkdir(parents=True, exist_ok=True)
    print("采集Worker已启动；按 Ctrl+C 停止。")
    try:
        while True:
            error_type = None
            try:
                processed = worker.run_once(limit=50)
            except Exception as exc:
                processed = 0
                error_type = type(exc).__name__
            heartbeat.write_text(
                json.dumps(
                    {
                        "updated_at": datetime.now(ZoneInfo(settings.timezone)).isoformat(),
                        "processed_in_last_cycle": processed,
                        "last_cycle_error_type": error_type,
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            time.sleep(1 if processed else 5)
    except KeyboardInterrupt:
        print("采集Worker已停止。")
    finally:
        client.close()
        baidu_client.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
