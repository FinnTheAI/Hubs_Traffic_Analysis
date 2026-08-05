import json
from hashlib import sha256
from io import BytesIO
from urllib.parse import quote

from PIL import Image, UnidentifiedImageError

from app.amap import StaticMapImage, StaticMapRequest
from app.calibration import changed_pixel_ratio


class BaiduMapCaptureError(RuntimeError):
    """A safe-to-display failure from the Baidu JS API capture renderer."""


class BaiduMapCaptureClient:
    def __init__(
        self,
        *,
        browser_ak: str,
        capture_origin: str,
        browser_channel: str = "msedge",
        timeout_seconds: int = 30,
    ) -> None:
        self._browser_ak = browser_ak
        self._capture_origin = capture_origin.rstrip("/")
        self._browser_channel = browser_channel.strip()
        self._timeout_ms = timeout_seconds * 1000

    def download(self, request: StaticMapRequest) -> StaticMapImage:
        if not self._browser_ak.strip():
            raise BaiduMapCaptureError("百度浏览器端AK尚未配置。")
        try:
            from playwright.sync_api import Error as PlaywrightError
            from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
            from playwright.sync_api import sync_playwright
        except ImportError as exc:
            raise BaiduMapCaptureError("百度截图引擎未安装，请重新安装后端依赖。") from exc

        capture_url = f"{self._capture_origin}/_baidu_capture"
        html = self._html(request)
        try:
            with sync_playwright() as playwright:
                launch_options: dict[str, object] = {"headless": True}
                if self._browser_channel:
                    launch_options["channel"] = self._browser_channel
                browser = playwright.chromium.launch(**launch_options)
                try:
                    page = browser.new_page(
                        viewport={"width": request.width, "height": request.height},
                        device_scale_factor=1,
                    )
                    page.route(
                        capture_url,
                        lambda route: route.fulfill(
                            status=200, content_type="text/html; charset=utf-8", body=html
                        ),
                    )
                    page.goto(capture_url, wait_until="domcontentloaded", timeout=self._timeout_ms)
                    page.wait_for_function(
                        "window.__baseReady === true || Boolean(window.__captureError)",
                        timeout=self._timeout_ms,
                    )
                    error = page.evaluate("window.__captureError || null")
                    if error:
                        raise BaiduMapCaptureError(f"百度地图渲染失败：{str(error)[:160]}")
                    metadata = page.evaluate("window.__captureMetadata()")
                    baseline = None
                    if request.traffic:
                        baseline = page.screenshot(type="png", animations="disabled")
                        page.evaluate("window.__enableTraffic()")
                        page.wait_for_function(
                            "window.__captureReady === true || Boolean(window.__captureError)",
                            timeout=self._timeout_ms,
                        )
                        error = page.evaluate("window.__captureError || null")
                        if error:
                            raise BaiduMapCaptureError(
                                f"百度实时路况图层加载失败：{str(error)[:160]}"
                            )
                    content = page.screenshot(type="png", animations="disabled")
                finally:
                    browser.close()
        except PlaywrightTimeoutError as exc:
            raise BaiduMapCaptureError("百度地图或实时路况图层加载超时，将自动重试。") from exc
        except PlaywrightError as exc:
            raise BaiduMapCaptureError("百度截图浏览器启动失败，请检查Edge或Chromium。") from exc

        try:
            with Image.open(BytesIO(content)) as image:
                width, height = image.size
                image.verify()
        except (UnidentifiedImageError, OSError) as exc:
            raise BaiduMapCaptureError("百度截图引擎未生成有效PNG图片。") from exc
        if (width, height) != (request.width, request.height):
            raise BaiduMapCaptureError(
                f"百度截图尺寸异常：期望{request.width}×{request.height}，实际{width}×{height}。"
            )
        if baseline is not None and changed_pixel_ratio(baseline, content) <= 0.0005:
            raise BaiduMapCaptureError(
                "百度实时路况图层未产生可见像素差异，将在采集窗口内重试。"
            )
        return StaticMapImage(
            content=content,
            content_type="image/png",
            width=width,
            height=height,
            sha256=sha256(content).hexdigest(),
            center_lng=float(metadata["center_lng"]),
            center_lat=float(metadata["center_lat"]),
            zoom=int(metadata["zoom"]),
            actual_west=float(metadata["actual_west"]),
            actual_south=float(metadata["actual_south"]),
            actual_east=float(metadata["actual_east"]),
            actual_north=float(metadata["actual_north"]),
        )

    def _html(self, request: StaticMapRequest) -> str:
        payload = {
            "center": [request.center_lng, request.center_lat],
            "zoom": request.zoom,
            "traffic": request.traffic,
            "bounds": (
                [request.west, request.south, request.east, request.north]
                if None not in (request.west, request.south, request.east, request.north)
                else None
            ),
        }
        api_url = "https://api.map.baidu.com/api?v=4.0&ak=" + quote(
            self._browser_ak, safe=""
        )
        return f"""<!doctype html>
<html><head><meta charset=\"utf-8\"><style>
html,body,#map{{width:100%;height:100%;margin:0;overflow:hidden}}
.anchorBL{{display:block!important}}
</style><script src=\"{api_url}\"></script></head>
<body><div id=\"map\"></div><script>
window.__baseReady=false; window.__captureReady=false; window.__captureError=null;
const config={json.dumps(payload, ensure_ascii=False)};
try {{
  BMap.coordType=BMAP_COORD_GCJ02;
  const map=new BMap.Map('map',{{enableMapClick:false}});
  map.centerAndZoom(new BMap.Point(...config.center),config.zoom);
  if(config.bounds){{
    map.setViewport([
      new BMap.Point(config.bounds[0],config.bounds[1]),
      new BMap.Point(config.bounds[2],config.bounds[3])
    ],{{margins:[0,0,0,0]}});
  }}
  let trafficStarted=false;
  window.__enableTraffic=function(){{
    if(trafficStarted){{return;}}
    trafficStarted=true;
    try {{
      map.addLayer(new BMap.TrafficLayer());
      setTimeout(function(){{window.__captureReady=true;}},5000);
    }} catch(error) {{window.__captureError=String(error);}}
  }};
  window.__captureMetadata=function(){{
    const center=map.getCenter(); const bounds=map.getBounds();
    const southWest=bounds.getSouthWest(); const northEast=bounds.getNorthEast();
    return {{
      center_lng:center.lng,center_lat:center.lat,zoom:map.getZoom(),
      actual_west:southWest.lng,actual_south:southWest.lat,
      actual_east:northEast.lng,actual_north:northEast.lat
    }};
  }};
  map.addEventListener('tilesloaded',function(){{
    if(!window.__baseReady){{
      setTimeout(function(){{
        window.__baseReady=true;
        if(!config.traffic){{window.__captureReady=true;}}
      }},500);
    }}
  }});
}} catch(error) {{ window.__captureError=String(error); }}
</script></body></html>"""

    def close(self) -> None:
        return None
