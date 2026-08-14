# 全新 Windows 电脑部署指南

本指南适用于在另一台 Windows 10/11 电脑上运行本项目。新安装会自动带入 2026-07-11 正式采集时确认的十个枢纽默认范围，以及盘锦站约 2km×2km 的建议范围，但不会携带旧电脑的账号密码、Key、任务、图片或校准结果。

## 一、准备软件

安装以下 64 位软件，并在安装时允许加入 `PATH`：

- Git
- Python 3.11 或 3.12
- Node.js 22 LTS（至少 20.19）

在 PowerShell 中检查：

```powershell
git --version
python --version
node --version
npm --version
```

## 二、取得项目

项目上传 GitHub 后，在计划存放项目的父目录执行：

```powershell
git clone <你的GitHub仓库地址> Hubs_Traffic_Analysis
cd Hubs_Traffic_Analysis
```

如果不能访问 GitHub，也可以复制整个项目目录，但不要复制 `.venv`、`frontend/node_modules`、`.run`；历史任务需要迁移时，另行复制 `backend/data` 和 `backend/storage`。

## 三、安装依赖

在项目根目录执行：

```powershell
python -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install --upgrade pip
backend\.venv\Scripts\python.exe -m pip install -e "backend[dev]"
cd frontend
npm ci
cd ..
```

## 四、配置 `.env`

```powershell
Copy-Item .env.example .env
notepad .env
```

填写自己的高德 Web 服务 Key、JS API Key、安全密钥；如需百度平台，再填写百度浏览器端 AK。还要设置新的管理密码和会话密钥。`.env` 绝对不要上传 GitHub 或通过公开聊天发送。

新电脑或访问地址变化后，还要在高德控制台检查 Key 的服务平台、IP/域名白名单和安全密钥设置，具体见 [高德 Key 设置指南](AMAP_SETUP_GUIDE.md)。

百度端请按 [百度地图接入与使用指南](BAIDU_SETUP_GUIDE.md) 创建浏览器端 AK 并配置 Referer 白名单。Windows 默认使用系统自带 Microsoft Edge 做定时截图；上述后端安装命令会同时安装 Playwright 驱动。

## 五、首次启动与校准

1. 双击项目根目录的 `启动系统.cmd`，保持监督程序窗口开启。
2. 浏览器打开 <http://127.0.0.1:8010> 并登录。
3. 在“实时地图与范围”中依次查看十一个默认范围。
4. 每个枢纽都重新生成 `traffic=0/1` 校准图，确认彩色路况图层可见后点击确认。
5. 在正式日期前创建一个短时测试任务，逐一确认十一个任务快照，验证能产生图片。

新安装的默认范围状态为“待校准”，因此未完成第 4 步之前不能创建正式采集任务。这是防止 Key、地图服务或路况图层异常时误采集。

## 六、正式采集

1. 创建日期和时间窗口；如需全量采集，选择十一个枢纽。
2. 打开任务详情，逐一确认范围，直到显示 `11/11 已确认` 和“待采集”。
3. 双击 `检查系统状态.cmd`，确认 `ok: true`、Worker 在线、范围全部确认且待采数量正确。
4. 电脑接通电源并保持联网；不要关机、重启、注销、手动睡眠或关闭监督程序窗口。浏览器可以关闭。
5. 采集完成后在网页生成 ZIP，再双击 `停止系统.cmd`。

## 七、历史数据迁移（可选）

先在两台电脑上停止系统，再从旧电脑复制以下目录到新电脑相同位置：

- `backend/data/`：SQLite 数据库和任务记录
- `backend/storage/`：校准图、采集图片、导出文件

迁移前分别备份新旧目录。不要在服务运行时覆盖数据库，也不要把这两个目录提交 GitHub。

## 八、常见检查

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe scripts\verify_amap.py
cd ..\frontend
npm test -- --run
npm run build
```

若启动失败，查看项目根目录 `.run` 中的 `api.err.log`、`worker.err.log` 和 `supervisor.log`。
