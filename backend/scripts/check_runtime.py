import argparse
import json

from app.settings import Settings


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Check local capture runtime without exposing keys"
    )
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    settings = Settings()
    baidu_ready = Settings.configured(settings.baidu_browser_ak)
    errors: list[str] = []
    report: dict[str, object] = {
        "amap_static_configured": Settings.configured(settings.amap_web_service_key),
        "amap_live_configured": Settings.configured(settings.amap_js_key)
        and Settings.configured(settings.amap_js_security_code),
        "baidu_browser_ak_configured": baidu_ready,
        "baidu_browser_channel": settings.baidu_browser_channel or "bundled-chromium",
        "baidu_browser_launch_ok": None,
        "errors": errors,
    }
    if baidu_ready and not args.no_browser:
        try:
            from playwright.sync_api import sync_playwright

            with sync_playwright() as playwright:
                options: dict[str, object] = {"headless": True}
                if settings.baidu_browser_channel:
                    options["channel"] = settings.baidu_browser_channel
                browser = playwright.chromium.launch(**options)
                browser.close()
            report["baidu_browser_launch_ok"] = True
        except Exception as exc:  # The safe report contains only the exception type.
            report["baidu_browser_launch_ok"] = False
            errors.append(f"百度截图浏览器启动失败：{type(exc).__name__}")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not errors else 2


if __name__ == "__main__":
    raise SystemExit(main())
