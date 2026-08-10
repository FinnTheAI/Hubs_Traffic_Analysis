# 百度地图 API 接入研究

> 调研日期：2026-08-05
> 范围：只依据百度地图开放平台官方文档。本文用于确定百度版采集平台的实现边界，不包含业务代码修改。

## 结论摘要

1. **百度静态图 API 没有公开的实时路况叠加参数。** 静态图 V2 的完整公开参数支持底图、中心点/视野、缩放、标注、标签、折线和面，但没有类似高德 `traffic=1` 的参数。因此不能按现有高德方案，仅发送一次静态图请求就获得“底图 + 彩色实时路况”。这是根据官方公开参数表作出的结论；若百度另有商业接口，应以工单或合同答复为准。[静态图高清地图与参数表](https://lbsyun.baidu.com/docs/webapi?title=static%2FheightStatic)、[静态图服务概览](https://lbsyun.baidu.com/docs/webapi?title=static%2Findex)
2. **百度官方 JavaScript 地图提供彩色实时交通图层。** 最新 JSAPI 4.0 使用 `new BMap.TrafficLayer()` 和 `map.addLayer(trafficLayer)` 添加实时路况。因此当前需求最稳妥的图片采集路线是：内部渲染页加载百度 JS 地图、打开交通图层，等待地图稳定后由受控无头浏览器截取 1024×1024 PNG。[JSAPI 4.0 实时路况](https://lbs.baidu.com/docs/jsapi?title=jsapi4%2Fguide%2Fmaplayer%2Ftraffic)
3. **实时路况 Web API 可以返回区域评价和拥堵明细，但基础权限不足以重建完整彩色路网。** 可绘图的 `traffic_detail.path` 属于官方文档标明的高级权限；普通返回主要是整体评价、道路名称、拥堵路段描述、速度、拥堵距离和趋势。若后续取得高级权限，可将 link 级路径按状态自行着色，作为第二种渲染方案。[矩形区域实时路况查询](https://lbsyun.baidu.com/docs/webapi?title=traffic%2Ftraffic-rectangleseek)
4. **15 分钟、10 枢纽的调用规模在当前个人默认 Web API 配额内。** 全天为 `96 × 10 = 960` 个采集时刻；10:30–22:30（含首尾）为 `49 × 10 = 490` 个。官方当前默认配额表列出的个人开发者额度为：静态图 5,000 次/日、3 QPS；实时路况 2,000 次/日、3 QPS。批量请求必须限速到不超过 3 QPS。[默认配额表](https://lbsyun.baidu.com/cashier/quota)
5. **建议百度版与高德版并存，不改动现有高德采集链路。** 共用任务、枢纽、范围确认、调度、审计、ZIP 导出与监控；把地图渲染和 API 调用封装成不同 provider。百度版使用独立 AK、JSAPI 4.0 的 GCJ-02 模式、截图器和存储目录。

## 1. 静态图 API

### 1.1 能否直接叠加实时路况

截至调研日期，答案是：**官方公开接口不支持直接叠加。**

官方静态图 V2 服务地址为：

```text
https://api.map.baidu.com/staticimage/v2
```

公开参数包含 `ak`、`width`、`height`、`center`、`zoom`、`copyright`、`coordtype`、`scale`/`scaler`、`bbox`、`paths`、`pathStyles` 等，功能说明只列出高清底图、点/标签、折线/面；没有实时路况开关。[静态图参数说明](https://lbsyun.baidu.com/docs/webapi?title=static%2FheightStatic)、[添加折线/面](https://lbsyun.baidu.com/docs/webapi?title=static%2FpolyineStatic)

因此：

- 不能期待 `staticimage/v2` 单请求直接返回官方彩色实时路况图。
- `paths` 只能绘制调用者提交的折线，不会自动查询路况。
- 若取得实时路况高级权限，可把 `traffic_detail.path` 转成若干 `paths` 并按状态着色；但静态图 URL 长度上限为 2048，复杂路网很容易超过限制，且 link 级数据是高级权限，故不适合作为当前 MVP 主路线。[静态图限制](https://lbsyun.baidu.com/docs/webapi?title=static%2FheightStatic)、[矩形路况返回字段](https://lbsyun.baidu.com/docs/webapi?title=traffic%2Ftraffic-rectangleseek)

### 1.2 尺寸、格式和坐标

官方静态图输出 PNG：

- 普通图 `width`、`height` 分别为 `(0, 1024]`，所以 1024×1024 合法。
- `scale=2` 时输入宽高分别最多 512，输出像素为输入的 2 倍；若直接要求 1024×1024，可使用 `width=1024&height=1024&scale=1`。
- 若用静态底图生成现有三种图幅，也可分别使用 512×512、512×384、512×288 并设 `scaler=2`，得到 1024×1024、1024×768、1024×576。
- 普通图缩放级别范围 `[3, 19]`，高清图范围 `[3, 18]`。
- `coordtype` 支持 `wgs84ll`、`gcj02ll`、`bd09ll`、`bd09mc`，默认 `bd09ll`。
- `center` 坐标顺序为 **经度,纬度**。

来源：[静态图高清地图与参数表](https://lbsyun.baidu.com/docs/webapi?title=static%2FheightStatic)

注意：推荐的 JS 地图截图方案不是静态图 API，因此不受静态图 `width`/`height` 参数约束；截图程序可直接把地图 DOM 和浏览器设备像素比固定为 1024×1024、DPR=1，确保最终 PNG 为 1024×1024。

## 2. 实时路况 Web API

百度称该服务为 Traffic API，官方说明更新频率为 **1 分钟**，支持道路、矩形、多边形和周边范围查询；15 分钟采样只是在每个 15 分钟边界读取一次最新状态，能力上完全满足。[实时路况服务概览](https://lbsyun.baidu.com/docs/webapi?title=traffic%2Ftraffic)

### 2.1 矩形区域查询

接口：

```text
GET https://api.map.baidu.com/traffic/v1/bound
```

关键请求参数：

| 参数 | 必填 | 说明 |
|---|---:|---|
| `ak` | 是 | 服务端 AK |
| `bounds` | 是 | `左下;右上`；每个点为 **纬度,经度**，例如 `39.912078,116.464303;39.918276,116.475442` |
| `road_grade` | 否 | `0` 全部驾车道路；`1` 高速；`2` 环路/快速路；`3` 主干路；`4` 次干路；`5` 支干路；可用逗号多选 |
| `coord_type_input` | 否 | `bd09ll`（默认）、`gcj02`、`wgs84` |
| `coord_type_output` | 否 | `bd09ll`（默认）或 `gcj02` |
| `sn` | 条件必填 | AK 采用 SN 校验时必须 |

硬限制：矩形左下与右上两点的**对角线距离不超过 2 公里**。现有默认框若接近“2 km × 2 km”，其对角线约 2.83 km，会被拒绝；必须缩小、切成多个小矩形，或只用 JS 交通图层截图而不调用 bound API。[矩形区域实时路况查询](https://lbsyun.baidu.com/docs/webapi?title=traffic%2Ftraffic-rectangleseek)

主要返回字段：

- `status`：成功为 0；`message`：状态描述。
- `description`：区域整体及拥堵路段的语义化描述。
- `evaluation.status`：0 未知、1 畅通、2 缓行、3 拥堵、4 严重拥堵。
- `evaluation.status_desc`：更细的语义评价。
- `road_traffic[]`：道路路况详情。
- `congestion_sections[]`：`road_type`、`section_desc`、`status`、`speed`（km/h）、`congestion_distance`（m）、`congestion_trend`（持平/缓解/加重）。
- `traffic_detail[]`：高级权限字段；含 `status`、`link_id`、`path`、`speed`。其中 `path` 才是可直接用于绘图的路段坐标串。

来源：[矩形区域实时路况查询](https://lbsyun.baidu.com/docs/webapi?title=traffic%2Ftraffic-rectangleseek)

### 2.2 道路查询

接口：

```text
GET https://api.map.baidu.com/traffic/v1/road
```

关键请求参数为 `road_name`、`city`、`ak`；`city` 可用城市名称或城市级 adcode；可通过 `coord_type_output` 指定 `gcj02` 或 `bd09ll`，默认 `bd09ll`；SN 校验时须传 `sn`。返回结构与区域查询基本相同。它适合精确查询已知道路，不适合一次覆盖枢纽周边的全部道路，且官方说明不支持多方向立交桥和多方向道路的精细查询。[道路实时路况查询](https://lbs.baidu.com/docs/webapi?title=traffic%2Ftraffic-roadseek)

### 2.3 坐标系与顺序陷阱

项目接入必须显式处理以下差异：

- 当前高德范围通常按 GCJ-02 保存。
- 百度地图默认使用 BD-09；静态图默认 `bd09ll`。
- 最新 JSAPI 4.0 可以在创建地图前设置 `BMap.coordType = BMAP_COORD_GCJ02`，之后直接使用现有高德 GCJ-02 范围，无需把每个坐标预转换为 BD-09。[JSAPI 4.0 使用 GCJ-02](https://lbs.baidu.com/docs/jsapi?title=jsapi4%2Fguide%2Fmap%2Fgcj02)
- 路况矩形 API 也可以直接声明 `coord_type_input=gcj02`，所以无需把已有框永久改写为 BD-09。
- **静态图/JS `Point` 常用顺序是经度,纬度；Traffic API 的 `bounds`/`vertexes` 文档规定为纬度,经度。** 必须在 provider 适配器中集中转换，禁止在业务层散落字符串拼接。

若旧版接口确实需要 BD-09，应使用百度官方坐标转换 API：`/geoconv/v2/` 的 `model=1` 表示高德/腾讯 GCJ-02 转 BD-09，`model=5` 表示 BD-09 转高德/腾讯；官方旧版坐标说明明确要求不要采用非官方转换方法。[坐标转换 API](https://lbsyun.baidu.com/docs/webapi?title=geoconv%2Fguide%2Fchangeposition-base)、[百度坐标系说明](https://lbsyun.baidu.com/docs/jsapi?title=jspopularGL%2Fguide%2Fcoorinfo)

来源：[静态图参数说明](https://lbsyun.baidu.com/docs/webapi?title=static%2FheightStatic)、[矩形路况参数说明](https://lbsyun.baidu.com/docs/webapi?title=traffic%2Ftraffic-rectangleseek)、[JSAPI 4.0 使用 GCJ-02](https://lbs.baidu.com/docs/jsapi?title=jsapi4%2Fguide%2Fmap%2Fgcj02)

## 3. JavaScript API 实时交通图层

官方最新 JSAPI 4.0 用法：

```javascript
BMap.coordType = BMAP_COORD_GCJ02; // 必须在创建 Map 前设置
const map = new BMap.Map('map');
map.centerAndZoom(new BMap.Point(lng, lat), zoom);
const trafficLayer = new BMap.TrafficLayer();
map.addLayer(trafficLayer);
```

`TrafficLayer.setColors()` 还可以自定义畅通、缓行、拥堵和严重拥堵的颜色；本项目为保持百度官方视觉语义，建议先使用默认颜色，不自行设色。[JSAPI 4.0 实时路况](https://lbs.baidu.com/docs/jsapi?title=jsapi4%2Fguide%2Fmaplayer%2Ftraffic)

百度官方当前将 4.0 标为最新版本，并把 GL/3.0 列为历史版本；新代码应直接使用 4.0。[JSAPI 4.0 概述](https://lbs.baidu.com/docs/jsapi?title=jsapi4%2Findex)

## 4. AK、SN 与配额

### 4.1 建议申请两类 AK

1. **浏览器端 AK**：供百度 JS 地图渲染页使用，并配置 Referer 白名单。官方说明 JS API 只支持浏览器类型 AK；开发阶段可临时使用 `*`，正式使用应改为实际域名/来源。[JSAPI 4.0 开发前准备](https://lbs.baidu.com/docs/jsapi?title=jsapi4%2Fquickstart%2Fprepare)、[鉴权状态码](https://lbsyun.baidu.com/faq/api?title=lbscloud%2Fapi%2Fappendix)
2. **服务端 AK**：供静态图和 Traffic Web API 使用。实时路况官方使用准备页明确要求服务端 AK；可选择 IP 白名单或 SN 校验。[实时路况使用准备](https://lbsyun.baidu.com/docs/webapi?title=traffic%2Ftraffic%2Fprepare)

采用 SN 校验时，服务端用 AK 对应的 SK 对“请求路径 + 已编码查询串”计算签名，SK 不出现在 URL，也不能发送到浏览器。官方给出了计算规则和示例代码。[SN 计算规则](https://lbsyun.baidu.com/faq/api?title=lbscloud%2Fapi%2Fappendix)

项目环境变量建议分开设置（名称可在实现阶段确定）：

```text
BAIDU_BROWSER_AK=
BAIDU_SERVER_AK=
BAIDU_SERVER_SK=        # 仅使用 SN 校验时填写
BAIDU_AK_AUTH_MODE=ip   # 或 sn
```

不得把真实 AK/SK 提交到 Git；前端只能接触 Browser AK，Server AK/SK 只能由后端读取。

### 4.2 默认配额与规模核算

百度当前官方默认配额表：

| 服务 | 个人开发者 | 企业试用版 | 企业授权版 |
|---|---:|---:|---:|
| 静态图 | 5,000 次/日，3 QPS | 100,000 次/日，30 QPS | 6,000,000 次/日，1,000 QPS |
| 实时路况查询 | 2,000 次/日，3 QPS | 5,000 次/日，20 QPS | 5,000 次/日，20 QPS |

来源：[百度地图默认配额](https://lbsyun.baidu.com/cashier/quota)

项目规模：

| 场景 | 时间点/枢纽 | 10 枢纽图片数 | 若每张附带 1 次 Traffic API |
|---|---:|---:|---:|
| 15 分钟全天 | 96 | 960 | 960 次/日，低于个人 2,000 |
| 15 分钟 10:30–22:30（含首尾） | 49 | 490 | 490 次/日 |
| 5 分钟全天（远期） | 288 | 2,880 | **超过个人 2,000** |
| 5 分钟 10:30–22:30（含首尾） | 145 | 1,450 | 低于个人 2,000 |

所有批次应设全局限速器，个人账户按不高于 3 QPS 调用，并对 302（天配额超限）和 401/402（并发超限）做明确告警与退避。静态图和实时路况是两项独立服务配额，但同一账号同类 HTTP/HTTPS 请求共享配额。[静态图状态码](https://lbsyun.baidu.com/docs/webapi?title=static%2FheightStatic)、[默认配额及购买说明](https://lbsyun.baidu.com/cashier/quota)

JS 地图交通图层的瓦片加载是否折算为上述“实时路况 Web API”调用，公开文档没有给出等价计数规则；不可自行假定。接入真实 AK 后应同时观察控制台用量，必要时向百度提交工单确认。

## 5. 推荐的可行架构

### 5.1 主路线：JS 交通图层 + 受控浏览器截图

```text
现有任务与范围确认
        │
        ▼
Provider = Baidu
        │
        ├─ GCJ-02 默认范围 → JSAPI 4.0 全局 GCJ-02 模式/百度级别
        │
        ├─ 打开内部百度渲染页（Browser AK）
        │      ├─ 创建 1024×1024 地图容器
        │      ├─ 设置中心、缩放、俯仰=0、旋转=0
        │      └─ new TrafficLayer() + addLayer()
        │
        ├─ 等待地图加载完成 + 固定稳定窗口
        ├─ 截取地图元素为 1024×1024 PNG
        ├─ 校验尺寸、格式、路况色像素/图层状态并失败重试
        └─ 写入百度独立目录、清单、哈希与任务状态
```

建议实现要点：

- 使用 Playwright/Chromium 的独立页面或持久浏览器进程，不登录百度地图网页，不操作验证码。
- 浏览器 viewport 与地图元素均为 1024×1024，`deviceScaleFactor=1`，只截取地图元素。
- 每次只渲染一个枢纽，等待地图加载事件后再等待短暂稳定时间；截图前检查 canvas/瓦片不为空。
- 采集器应检测明显的路况色像素，并在没有可见交通图层时重载/重试；但“全绿/无拥堵”不能判为失败，因此应结合图层开启状态和 traffic-on/off 对照校准。
- 创建任务后仍沿用现有“10 个范围逐站确认”门禁；百度范围快照必须独立于高德校准，因为底图投影、标注和可见范围不同。
- 保存 `provider=baidu`、Browser/Server AK 配置指纹（不保存密钥）、坐标系、中心、zoom、截图时间、重试次数、PNG SHA-256。
- 浏览器崩溃或页面失联时由现有 supervisor 重启；每个 15 分钟批次完成 10 张后写心跳和成功数。

优点：不需要 link 级高级数据权限，能直接获得百度官方颜色样式，最接近现有高德采集成果。
缺点：比静态图 HTTP 请求更重，必须严谨处理页面加载完成、字体/瓦片延迟、WebGL、浏览器进程和 Referer 白名单。

### 5.2 可选增强：同时保存 Traffic API JSON

若个人 AK 已启用“实时路况查询 API”，可在每个枢纽每个时刻附带调用一次 `/traffic/v1/bound`，保存整体评价、拥堵道路、速度和趋势，作为截图审计元数据。范围对角线超过 2 公里时应切片查询后合并，或跳过 JSON，不能改变用户已确认的截图范围。

在 15 分钟、10 枢纽场景中，全天 960 次低于个人 2,000 次/日；按 3 QPS 限速即可。该 JSON 不是生成彩色图片的前置条件。

### 5.3 不建议的当前路线：静态底图 + 自行绘制路况

只有取得 `traffic_detail` 高级权限后，才能拿到 link 级 `path` 和状态，自行绘制完整彩色道路。即便取得权限，静态图 `paths` 还受 URL 2048 字符限制，更适合在本地或 JS LineLayer 中渲染，而不是塞进单个静态图 URL。该路线适合作为远期矢量数据阶段，不适合当前“先完成图片采集”的目标。

## 6. 实施前必须验证的事项

1. 在百度控制台确认 Browser AK 可加载 JS 地图及实时交通图层，Referer 白名单包含 `http://127.0.0.1:*`/实际部署域名允许的精确形式。
2. 创建或确认 Server AK 已启用“实时路况查询 API”；若只做 JS 截图，Server AK 可在后续 JSON 增强时再接入。
3. 用广州东站及至少一个机场做真实 1024×1024 PoC，核对路况颜色、缩放等级和范围边界。
4. 观察百度控制台实际配额消耗，确认 JS 交通图层与 Web Traffic API 的计量关系。
5. 向百度确认“自动定时截图并长期保存，限课题组内部研究”的授权/使用条款；高德已有许可不能自动延伸为百度许可。
6. 对 10 个默认 GCJ-02 范围逐一生成百度校准图并让用户确认，不能直接把高德 zoom 数值照搬到百度。

## 7. 最终判断

**项目可实现，但百度版的图片采集技术路径必须与高德版不同。** 高德版继续使用官方静态图 `traffic=1`，保持不动；百度版使用官方 JS 实时交通图层渲染后截图。15 分钟、10 枢纽、1024×1024 图片在技术规模上可行。实时路况 Web API 适合作为可选 JSON 元数据来源，个人 2,000 次/日额度足够 15 分钟全天采集，但不应被误认为能在基础权限下直接生成完整彩色路况图。
