import argparse
import json
import shutil
from collections import Counter
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.database import Database
from app.models import CaptureTask
from app.settings import Settings


def main() -> int:
    parser = argparse.ArgumentParser(description="Safe capture-day readiness check")
    parser.add_argument("--date", required=True, type=date.fromisoformat)
    args = parser.parse_args()

    settings = Settings()
    database = Database(settings.database_url)
    with database.session_factory() as session:
        task = session.scalar(
            select(CaptureTask)
            .where(CaptureTask.capture_date == args.date)
            .options(selectinload(CaptureTask.items), selectinload(CaptureTask.snapshots))
        )

    heartbeat_path = Path(settings.storage_root) / "worker-heartbeat.json"
    worker_age = None
    if heartbeat_path.is_file():
        heartbeat = json.loads(heartbeat_path.read_text(encoding="utf-8"))
        updated_at = datetime.fromisoformat(heartbeat["updated_at"])
        worker_age = (
            datetime.now(ZoneInfo(settings.timezone)) - updated_at
        ).total_seconds()

    counts = Counter(item.status for item in task.items) if task else Counter()
    free_bytes = shutil.disk_usage(settings.storage_root).free
    checks = {
        "task_exists": task is not None,
        "task_status_valid": bool(task and task.status in {"scheduled", "running"}),
        "expected_count_960": bool(task and task.expected_count == 960),
        "capture_items_960": bool(task and len(task.items) == 960),
        "hub_snapshots_10": bool(task and len(task.snapshots) == 10),
        "worker_online": worker_age is not None and worker_age <= 15,
        "static_map_key_configured": Settings.configured(settings.amap_web_service_key),
        "disk_free_over_5gb": free_bytes >= 5 * 1024**3,
    }
    report = {
        "ok": all(checks.values()),
        "capture_date": args.date.isoformat(),
        "task_id": task.id if task else None,
        "task_status": task.status if task else None,
        "item_counts": dict(counts),
        "worker_heartbeat_age_seconds": round(worker_age, 1) if worker_age is not None else None,
        "disk_free_gb": round(free_bytes / 1024**3, 1),
        "checks": checks,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
