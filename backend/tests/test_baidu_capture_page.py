from app.amap import StaticMapRequest
from app.baidu import BaiduMapCaptureClient


def test_capture_page_uses_official_jsapi4_traffic_layer_and_gcj02_bounds():
    client = BaiduMapCaptureClient(
        browser_ak="browser-ak",
        capture_origin="http://127.0.0.1:8010",
    )
    html = client._html(
        StaticMapRequest(
            center_lng=113.32,
            center_lat=23.15,
            zoom=16,
            traffic=True,
            west=113.31,
            south=23.14,
            east=113.33,
            north=23.16,
        )
    )

    assert "api?v=4.0&amp;" not in html
    assert "api?v=4.0&ak=browser-ak" in html
    assert "BMap.coordType=BMAP_COORD_GCJ02" in html
    assert "new BMap.TrafficLayer()" in html
    assert "BMapGL" not in html
