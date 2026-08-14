# 枢纽区实时路况图片采集系统

本项目面向个人及课题组内部研究，用于查看重点交通枢纽周边的高德或百度实时路况，并在预先指定的“典型日”按 15 分钟间隔采集带彩色实时路况的地图图片。高德与百度为彼此隔离、可并行使用的采集平台。

当前系统覆盖 11 个枢纽：

1. 广州南站
2. 上海虹桥站
3. 南京南站
4. 郑州东站
5. 北京南站
6. 武汉站
7. 北京首都 T3 航站楼
8. 武汉天河 T3 航站楼
9. 北京西站
10. 广州东站
11. 盘锦站

当前版本只采集图片，不采集或导出矢量交通数据。完整需求、设计决策和验收标准见 [项目说明](docs/PROJECT_SPEC.md)，分阶段工作安排见 [实施计划](docs/IMPLEMENTATION_PLAN.md)，面向管理层的简版说明见 [项目技术路径与开发路线](docs/LEADERSHIP_BRIEF.md)。第一次使用请跟随 [高德 Key 设置指南](docs/AMAP_SETUP_GUIDE.md)或[百度地图接入指南](docs/BAIDU_SETUP_GUIDE.md)，不要把真实 Key 发到聊天、截图或提交到 Git。

在另一台全新 Windows 电脑部署时，请直接跟随 [全新电脑部署指南](docs/NEW_COMPUTER_SETUP.md)。

2026-07-11 的正式采集请直接查看 [十枢纽采集运行单](docs/RUNBOOK_2026-07-11.md)。

## 当前状态

- 需求与总体方案：已确认
- 核心 MVP：前后端、采集 Worker、任务监控、图片库、任务取消、审计与 ZIP 下载链路已完成
- 双平台：高德原有链路保持不变；百度使用官方 JS API 4.0 实时交通图层与受控浏览器截图，任务、校准、图片和 ZIP 按平台隔离
- 真实 API：原有 10 个枢纽均已验证；新增盘锦站已用高德静态图和百度实时交通图层生成 1024×1024 彩色路况图，待用户在页面确认最终范围
- 默认范围：新数据库会自动带入原有 10 个已确认范围和盘锦站约 2km×2km 建议范围；每台新电脑仍需用自己的 Key 逐站重新校准
- 图幅比例：每个枢纽可选 1:1、4:3、16:9；框选或拖动松开后自动锁定比例，对应输出 1024×1024、1024×768、1024×576
- 采集确认：任务创建后必须逐一确认全部枢纽的范围快照，未全部确认时 Worker 不会采集
- 自动化验证：后端测试、前端界面测试、类型检查、生产构建与浏览器端到端检查均已通过
- 当前阶段：MVP 可交付验收；11 个枢纽全部纳入完整日任务时共有 1,056 张，正式采集前仍应完成短时试采

## Windows 本机启动

最简单的方式是在项目根目录双击 `启动系统.cmd`，并保持监督器窗口开启。它会启动 API、Worker、
防休眠程序，并每 10 秒检查一次；任一进程退出或健康检查失败时自动重启。双击 `检查系统状态.cmd`
可查看 API、Worker、防休眠、监督器和高德/百度配置状态，结束采集后双击 `停止系统.cmd`。
启动前会自动检查百度截图所需的 Playwright/Edge；检查失败时不会带病启动采集。

首次安装：

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
cd ..\frontend
npm install
```

百度截图使用 Playwright。Windows 默认复用 Microsoft Edge；如需独立 Chromium，可运行 `backend\.venv\Scripts\python.exe -m playwright install chromium`。

确认根目录 `.env` 已配置后，在项目根目录执行：

```powershell
.\scripts\start-local.ps1
```

浏览器打开 <http://127.0.0.1:8000>。根目录 `启动系统.cmd` 固定使用 8010；手动运行脚本时若 8000 端口被占用，可执行
`.\scripts\start-local.ps1 -Port 8010`。停止服务：

```powershell
.\scripts\stop-local.ps1
```

脚本会构建前端，并把 API、独立采集 Worker 和临时防休眠进程隐藏运行；关闭浏览器不影响采集。
监督器运行期间会阻止系统自动睡眠并保持显示器唤醒，停止后自动恢复。锁屏本身不会停止后台采集；
程序不会绕过手动锁屏或单位强制安全策略。正式采集期间仍请保持电脑接通电源，不要关机、注销
Windows 或手动休眠，并确保网络稳定。

任务开始后即可在“查看详情”中浏览已采图片并选择“导出当前结果”；该阶段性 ZIP 会把尚未到时刻的
项目标记为待采集。完整日最终 ZIP 请在 23:45 批次结束后重新生成。

## Docker 部署

安装 Docker 后，在根目录执行：

```powershell
docker compose up -d --build
docker compose ps
```

`api` 与 `worker` 共享 `backend/data` 和 `backend/storage`。正式部署前请设置 HTTPS、
`APP_SESSION_HTTPS_ONLY=true`、NTP 校时、磁盘监控和定期备份。

## 验证命令

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check app tests scripts
.\.venv\Scripts\python.exe scripts\verify_amap.py

cd ..\frontend
npm test -- --run
npm run typecheck
npm run build
```

真实 API 检查结果写入被 Git 忽略的 `backend/storage/real-check/`，不会包含 Key。

采集前可执行安全检查（不会回显 Key）：

```powershell
cd backend
.\.venv\Scripts\python.exe scripts\preflight.py --date 2026-07-11 --expected-items 490
```

## 核心原则

- 实时浏览使用高德地图 JavaScript API 2.0 和实时交通图层。
- 定时采集使用高德官方静态地图 API，并强制传入 `traffic=1`。
- 百度实时浏览及采集使用官方 JavaScript API 4.0 `TrafficLayer`；百度静态地图 API 不支持直接叠加路况，因此由受控浏览器输出 PNG。
- 不登录或自动操作高德地图网页，不规避滑块或其他人机验证。
- 高德 Key 由后端或安全代理保管，不提交到 Git。
- 只支持提前安排的实时采集，不补抓过去时刻。
- 原始图片不裁剪、不加字；时间、范围和采集状态记录在文件名及清单中。
