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


def selected_hubs_match_items(task: CaptureTask | None) -> bool:
    if task is None or not task.snapshots:
        return False
    snapshot_hub_ids = {snapshot.hub_id for snapshot in task.snapshots}
    item_hub_ids = {item.hub_id for item in task.items}
    return snapshot_hub_ids == item_hub_ids


def main() -> int:
    parser = argparse.ArgumentParser(description="Safe capture-day readiness check")
    parser.add_argument("--date", required=True, type=date.fromisoformat)
    parser.add_argument("--expected-items", type=int)
    parser.add_argument("--provider", choices=("amap", "baidu"), default="amap")
    args = parser.parse_args()

    settings = Settings()
    database = Database(settings.database_url)
    with database.session_factory() as session:
        tasks = session.scalars(
            select(CaptureTask)
            .where(
                CaptureTask.capture_date == args.date,
                CaptureTask.provider == args.provider,
            )
            .options(selectinload(CaptureTask.items), selectinload(CaptureTask.snapshots))
        ).all()
        active_tasks = [
            task
            for task in tasks
            if task.status in {"awaiting_confirmation", "scheduled", "running"}
        ]
        task = active_tasks[0] if len(active_tasks) == 1 else None

    heartbeat_path = Path(settings.storage_root) / "worker-heartbeat.json"
    worker_age = None
    worker_error = None
    if heartbeat_path.is_file():
        heartbeat = json.loads(heartbeat_path.read_text(encoding="utf-8"))
        updated_at = datetime.fromisoformat(heartbeat["updated_at"])
        worker_error = heartbeat.get("last_cycle_error_type")
        worker_age = (
            datetime.now(ZoneInfo(settings.timezone)) - updated_at
        ).total_seconds()

    counts = Counter(item.status for item in task.items) if task else Counter()
    free_bytes = shutil.disk_usage(settings.storage_root).free
    checks = {
        "task_exists": task is not None,
        "exactly_one_active_task": len(active_tasks) == 1,
        "task_status_valid": bool(
            task and task.status in {"awaiting_confirmation", "scheduled", "running"}
        ),
        "all_ranges_confirmed": bool(
            task and all(snapshot.confirmed_at is not None for snapshot in task.snapshots)
        ),
        "expected_count_matches_items": bool(task and task.expected_count == len(task.items)),
        "requested_item_count_matches": bool(
            task
            and (args.expected_items is None or len(task.items) == args.expected_items)
        ),
        "selected_hubs_match_items": selected_hubs_match_items(task),
        "worker_online": worker_age is not None and worker_age <= 15,
        "worker_last_cycle_healthy": worker_error is None,
        "map_provider_configured": Settings.configured(
            settings.baidu_browser_ak
            if args.provider == "baidu"
            else settings.amap_web_service_key
        ),
        "disk_free_over_5gb": free_bytes >= 5 * 1024**3,
    }
    report = {
        "ok": all(checks.values()),
        "capture_date": args.date.isoformat(),
        "provider": args.provider,
        "task_id": task.id if task else None,
        "task_status": task.status if task else None,
        "item_counts": dict(counts),
        "worker_heartbeat_age_seconds": round(worker_age, 1) if worker_age is not None else None,
        "disk_free_gb": round(free_bytes / 1024**3, 1),
        "checks": checks,
        "security_warnings": [
            label
            for label, unsafe in {
                "APP_ADMIN_PASSWORD仍为示例值（仅允许本机访问）": (
                    settings.admin_password == "change-this-before-production"
                ),
                "APP_SESSION_SECRET仍为示例值（仅允许本机访问）": (
                    settings.session_secret == "change-this-to-a-long-random-value"
                ),
            }.items()
            if unsafe
        ],
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
