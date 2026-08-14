# 百度地图接入与使用指南

## 1. 本版本采用的官方能力

百度静态地图 API 没有公开的实时路况叠加参数，因此系统没有把它伪装成“静态路况图”。百度采集链路使用官方 JavaScript API 4.0 的 `TrafficLayer` 渲染彩色实时交通图层，再由受控的 Playwright 浏览器输出 1024×1024、1024×768 或 1024×576 PNG。高德链路保持不变。

官方依据：

- [JS API 4.0 实时路况图层](https://lbs.baidu.com/docs/jsapi?title=jsapi4/guide/maplayer/traffic)
- [JS API 4.0 使用 GCJ-02 坐标](https://lbs.baidu.com/docs/jsapi?title=jsapi4/guide/map/gcj02)
- [静态地图 API](https://lbsyun.baidu.com/docs/webapi?title=static/heightStatic)

## 2. 在百度控制台创建 AK

1. 登录百度地图开放平台，在“应用管理/我的应用”中新建或打开应用。
2. 新建一个类型为“浏览器端”的 AK，并启用 JavaScript API。
3. 开发阶段按百度控制台支持的格式放行本系统来源。默认一键启动后的网页与截图来源均为 `http://127.0.0.1:8010`；手动启动常用 `http://127.0.0.1:8000`，前端开发服务器常用 `http://localhost:5173`。请按实际使用地址加入 Referer 白名单；如改用其他端口或域名，也要同步加入。
4. 不需要把 AK 发给开发人员或贴到聊天中。

项目当前图片采集只需要 Browser AK。Traffic Web API 的 Server AK/SK 属于未来 JSON/矢量数据增强，本版本不要求填写。

## 3. 填写配置

编辑项目根目录 `.env`，增加：

```dotenv
BAIDU_BROWSER_AK=在这里填写浏览器端AK
BAIDU_CAPTURE_ORIGIN=http://127.0.0.1:8010
BAIDU_BROWSER_CHANNEL=msedge
BAIDU_CAPTURE_TIMEOUT_SECONDS=30
APP_BAIDU_MAX_QPS=1
```

Windows 使用已安装的 Microsoft Edge，无需另装浏览器。Docker 会安装项目固定版本的 Chromium，并自动忽略 `msedge` 配置。

## 4. 首次校准与采集

1. 重启系统并登录。
2. 在“实时地图”顶部切换到“百度地图”。
3. 逐个枢纽检查彩色实时路况与蓝色矩形范围。
4. 点击“生成百度对照图”，检查无路况图与实时路况图的差异，再点击“确认百度范围”。
5. 11 个枢纽全部确认后，进入“典型日任务”，采集平台选“百度”，选择日期、时间和枢纽。
6. 创建任务后仍需逐站确认冻结范围。全部确认后 Worker 才会自动采集。

百度和高德可在同一天分别创建任务；任务、图片目录、校准记录及 ZIP 均按平台隔离。

## 5. 采集前检查

首次填写 AK 后，可执行铁路站与机场的真实截图验证（不会回显 AK）：

```powershell
cd backend
.\.venv\Scripts\python.exe scripts\verify_baidu.py
```

验证图保存在 `backend/storage/real-check/baidu/`，该目录不会提交到 Git。

```powershell
cd backend
.\.venv\Scripts\python.exe scripts\preflight.py --date 2026-08-15 --provider baidu --expected-items 1056
```

上例对应 11 个枢纽、00:00–23:45 的完整日任务；短时任务应把 `--expected-items` 改为页面显示的实际待采数量。报告中 `ok` 为 `true` 后再离开电脑。监督器会保持 Worker、API 和防休眠进程运行；关闭浏览器不影响采集。

## 6. 验收边界

程序已经通过模拟百度图片的自动化测试。填写真实 AK 后，必须再对至少一个铁路站和一个机场做真实校准，确认 AK 白名单、实时交通图层、字体/瓦片加载和图片尺寸。JS 交通图层的实际计量口径应以百度控制台为准。
