# PC 看板（v2 运维视图）

<<<<<<< Updated upstream
> 验收物：节点状态 / 实时曲线 / 报警时间线 三页 + 4 张截图 + 交接卡。
> 现状：**D3 用 mock 数据跑通；`/ingest` 已按 B 的 `duo_bridge_v1_5.py` 收帧形状实测通过（heartbeat / env / alarm / count / door / rfid / infer）**。D6 接真流不需要改页面，只把喂数方从 `mock_feed.py` 换成 `duo_bridge_v1_5.py`。
=======
> **12-01 晚 v2 改版**：首页从"三页签"改为**一屏四区**（左上节点 / 右上四路画面 / 左下告警 / 右下指标），
> 原来三页签保留为右下面板的切换（节点状态 / 实时曲线 / 报警时间线）。
> 新增三件：**每个窗口可拖动分隔线改变大小**、**每个窗口可单窗放大（⤢ / Esc 还原）**、**`/api/cameras` 四路画面登记**。
> 数据契约没动：仍是 `GET /api/state` + `POST /ingest`，字段名、阈值（6 s / 30 s）、落盘目录全部照旧。

## 零、v2 界面怎么用

| 操作 | 做法 | 说明 |
|---|---|---|
| 改分栏比例 | 拖中间竖线/横线 | 双击分隔线复位；比例存 `localStorage`，刷新还在 |
| 放大某个窗口 | 卡片右上角 `⤢` | 再点一次或按 **Esc** 还原；`?zoom=card-cams` 可深链 |
| 切右下面板 | 节点状态 / 实时曲线 / 报警时间线 | 与旧三页等价；`?pane=pane-timeline` 可深链 |
| 只看一个节点 | 顶栏下拉 | 同时过滤节点卡、画面、指标曲线 |
| 筛选告警 | 告警卡上的等级胶囊 | 全部 / 危险 / 注意 / 拒绝 / 解除，胶囊上带条数 |
| 字段含义 | 指标名悬停 | 全部说明收在右侧 `?` 抽屉里，不常驻占地方 |
| 点告警定位 | 点告警行 | 自动切到"报警时间线"并高亮对应行 |

**四路画面是占位**：`app.py` 的 `CAMERAS` 里登记 4 路（`milky-a` 门口/走廊、`milky-b` 工位/门口），
`/api/cameras` 只回答"有哪几路、属于谁、什么状态、多少 fps"，**不解码不转发**。
没接流时状态是 `pending`（等待视频流）或 `offline`（节点未接入），占位不影响告警与曲线——视频通道与 `/ingest` 完全解耦。
接上真流时：采集端（RTSP→HLS/WebRTC）负责出流，把 fps 写进 `CAMERA_LIVE_FPS`，前端把占位换成 `<video>` 即可。

## 一、怎么起（两个窗口 · A 复核第 5 条）

> 验收物：四区一屏（节点 / 画面 / 告警 / 指标）+ 三页签切换 + 窗口可拖动可放大 + 4 张截图 + 交接卡。
> 现状：**D3 用 mock 数据跑通；`/ingest` 按 B 的 `duo_bridge_v1_5.py` 收帧形状实测通过（heartbeat / env / alarm / count / door / rfid / infer 七类）**。D6 接真流不需要改页面，只把喂数方从 `mock_feed.py` 换成 `duo_bridge_v1_5.py`。
>
> ⚠️ **12-01 更正（B 反馈 D9 后改的）**：11-30 及更早的 `app.py` **确实没有 `infer` 分支**——那时的实现在 `Store.ingest()` 末尾统一回 `{"ok": false, "error": "unknown type"}`，而 `do_POST()` 无论成败都回 HTTP 200，所以板子侧看不到拒收、β 的视觉人数进不了看板。现在两点都改了：①`infer` 真被接收（`store.infer` + 内存序列 `infer_series`，节点卡出"视觉人数"、曲线页出"视觉人数（β 推理）"图）；②**被拒的帧一律回 HTTP 400**（`ok=false` → 400），客户端能立刻发现。B 的 `capture_beta.py` 已按响应体打 `[reject]`。
>>>>>>> Stashed changes

## 一、怎么起（两个窗口 · A 复核第 5 条）

只用标准库，不用 `pip install`。**推荐两个窗口**，这样假数据和真流不会混：

```bash
cd D            # app.py 就在 D 根（旧 dashboard/ 子目录已取消）
# 窗口 1：看板本体（0.0.0.0:8000 收帧 + 三页面）
# 默认数据根就是 D/data，不用再传 --data；换目录才传
python app.py --port 8000

# 窗口 2：假数据（POST 到 127.0.0.1:8000，可单独跑、可 Ctrl-C 停）
python mock_feed.py
```

只想一条命令演示时：`python app.py --mock`（等价于窗口 1 + 内置假数据），
**但它会把落盘切到 `data/mock/`，不污染 `raw/`**。

- `--host 0.0.0.0`（默认）：**板子才推得进来**，别改成 127.0.0.1。
- `--port 8000`：与契约 3 §1.1 一致；换端口要同步改 `DASH_URL`。
- `--data`：数据根，默认 `D/data`（app.py 就在 D 根，别再传 `../data`）；`--mock` 时自动变成 `D/data/mock`。
- 不加 `--mock`：只起服务不造假数据，页面显示"真实节点"，等真帧。
- `mock_feed.py --host/--port/--span/--no-backfill`：可指到别的板子/端口、只发实时帧不回填。
- Windows 首次运行要放行防火墙 TCP 8000，否则双板 POST 不进来。

### 落盘目录（v1.1f）

| 内容 | 路径 |
|---|---|
| 事件表（7 列，按 `ts` 升序） | `data/raw/events/<YYYYMMDD>.csv` |
| 环境帧原始 JSON（一行一帧，只增不改） | `data/raw/env/<node>_<YYYYMMDD>.jsonl` |
| 假数据（可整目录删） | `data/mock/raw/{events,env}/…` |

> 实验采集期间 `raw/` 里出现 mock 痕迹即作废该段数据；`--mock` 已强制写到 `data/mock/`。

## 二、三个页面

| 页面 | URL | 内容 |
|---|---|---|
| 节点状态 | `/?tab=nodes` | 每节点一卡：在线点、等级（正常/注意/危险）、节奏 `pattern_ms`、最后心跳、报警来源、门磁、本组人次、帧完整性、`rst`/重启次数、**时钟偏差 / 丢帧**（v1.5 新增） |
| 实时曲线 | `/?tab=curves&sub=env` | 环境三路：温度 ℃ / 烟雾 0–255 / 火焰 0–255，带 L1/L2 阈值虚线 |
|  | `/?tab=curves&sub=link` | 链路三路：端到端延迟 ms / 上行带宽 B/s / PC CPU %（β 口径，模拟"只传结论"） |
| 报警时间线 | `/?tab=events` | 事件表 7 列，按 `ts` 倒序展示、落盘按 `ts` 升序；hazard/caution/deny 左侧色条 |

顶部总览条固定显示：在线 x/y、当前报警数、今日事件数、**超时口径 6 s / 30 s**、数据来源。

## 三、接口（`/ingest` 收的是 bridge 的 JSON，不是 `@` 帧也能收）

| 方法 | 路径 | 用途 |
|---|---|---|
| POST | `/ingest` | 收 Duo→PC JSON（v1.5 六类：`heartbeat` / `env` / `alarm` / `count` / `door` / `rfid`；契约 4 还有 `infer`），也收裸 ASCII 帧 `@E,...`（自测用） |
| GET | `/api/state` | 页面每秒拉一次的完整快照（节点、事件、曲线、链路） |
| GET | `/api/health` | 存活性自检，返回 `{"ok":true,...}` |

自测（异机也行，把 127.0.0.1 换成 PC 实际 IP）：

```bash
curl -X POST http://127.0.0.1:8000/ingest -d "{\"type\":\"heartbeat\",\"node\":\"milky-a\"}"
curl -X POST http://127.0.0.1:8000/ingest -d "{\"type\":\"alarm\",\"node\":\"milky-a\",\"args\":[\"2\",\"SMOKE\"]}"
curl http://127.0.0.1:8000/api/health
```

> 节点名按契约 5 v1.0a 用 `milky-a`…`milky-d`。旧写法 `nodeA`…`nodeD`（含 D3 mock 与 v1.5 早期样本）由服务端 `norm_node()` 归一成 `milky-a`…，事件表、环境 JSONL、页面不会再出现两套名字。

## 四、等级 → 节奏（契约 3 §6.1，写死）

| lv | `buzzer_level` | 页面字样 | `pattern_ms` |
|---|---|---|---|
| 2 | `hazard` | 危险 | `1000/500` |
| 1 | `caution` | 注意 | `150/2850` |
| 0 | `NA` + `event=clear` | 正常 | `NA` |
| — | `deny`（刷卡失败） | 拒绝 | `80x2/400` |

**不显示频率**（`freq_hz`/`tone`）：有源蜂鸣器只有节奏，没有频率量。

## 五、落表规则（详见契约 3 §6.2）

- 事件写 `data/raw/events/<YYYYMMDD>.csv`，7 列，整表按 `ts` 升序重排（第 14 条）。环境帧另写 `data/raw/env/<node>_<YYYYMMDD>.jsonl`（原始证据，只增不改）。
- `@A,0,NONE` 解除 → `event=clear`，`src` 继承上一条 alarm 的来源（事件表枚举没有 `NONE`）。
- 门磁只进"节点状态"页，不进事件表；`deny` 不计人次。
- `@C` 累计值回退 → 判节点重启，本组人次重计，标 `#count_reset`。
- **心跳不落行**：2 s 帧龄在内存判 6 s 异常 / 30 s 离线，落表只落变化，避免一天几千行。v1.5 的 `heartbeat` 帧带 `link=dead` 时直接把节点标"链路异常"（即使 30 s 内还有心跳）。`dropped`/`failed` 只作诊断，**不算进 `loss_pct`**。

## 六、文件

| 文件 | 作用 |
|---|---|
| `app.py` | 纯标准库 `ThreadingHTTPServer`：`/`、`/api/state`、`/api/health`、`/static/*`、`/ingest`；事件落盘 |
| `mock_feed.py` | 假数据：先回填 5 min 剧本（危险→解除→注意→解除→拒绝→门磁→人次→重启），再每 2 s 一帧；env 值故意用**字符串**（复现 v1.4 行为，正好验证新旧两种都能收） |
| `templates/index.html` | 单页骨架：总览条 + 三页签 + 6 个 canvas + 事件表 |
| `static/style.css` | 深色主题 |
| `static/dash.js` | 无框架、无 CDN、断网可用；每秒 fetch `/api/state`；canvas 自绘 |
<<<<<<< Updated upstream
| `screenshots` | 4 张截图放在 **D 根**（`01-节点状态.png`、`02-实时曲线-环境.png`、`03-实时曲线-链路.png`、`04-报警时间线.png`）。⚠ 现有 4 张是 11-26 早版（页面显示 `nodeA .7`/`nodeB .8`），**节点名统一为 `milky-a…d` 后需重拍**（D 待办 D-6） |
=======
| 截图 | 4 张放在 **D 根**：`01-总览.png`（四区一屏）、`02-实时曲线.png`（放大右下面板）、`03-报警时间线.png`（时间线表）、`04-单窗放大.png`（放大四路画面）。均为 **12-01 v2 界面**、`milky-a .9` / `milky-b .10`、`--mock` 数据 |
>>>>>>> Stashed changes

## 七、D6 接真流只改三处

1. 板子侧：`duo_bridge_v1_5.py` 的 `DASH_URL` **必须显式传**——它默认是 `http://192.168.5.5:8000/ingest`（`.5`，与契约 `.20` 不符）：`DASH_URL=http://<PC实测IP>:8000/ingest NODE=milky-a python3 duo_bridge_v1_5.py`。
2. 页面侧：不加 `--mock` 启动，确认"数据来源"变成"真实节点"。
3. 字段侧：**v1.5 已按 D 的答复落地**——`node` 用契约 5 的 `milky-a`/`milky-b`（旧 `nodeA`/`nodeB` 由 `norm_node()` 归一）；`env` 数值由 bridge 转数字（`num()` 仍兼容字符串）；缺测用 `null`（`count:null` 表示"从未检测到人"，页面显示 `—`），`num()` 已把 `""`/`null`/`NA`/`-`/`nan`/`inf` 都当缺失。

## 七之二、2026-11-26 结构修复（A 复核时做的，D 需知）

远端上传把 `dashboard/` 拆平到 D 根，代码里有三处旧址残留，已修并实测：

1. `ROOT = os.path.dirname(HERE)` 是 `dashboard/` 时代的写法，拆平后数据根错算成**项目根 `data/`**，`--mock` 会直接污染 `raw/`。已改 `ROOT = HERE`（= `D/`），默认数据根 `D/data`。
2. `templates/index.html`、`static/style.css`、`static/dash.js` 已按 app.py 的读取路径归位；截图留在 D 根。
3. 节点表由作废的 `192.168.5.7/.8/.9/.10` 改为契约 5 的 `.9/.10/.11/.12`，`node` 值统一为 `milky-a`…`milky-d`，旧名走 `NODE_ALIAS` 兼容。

验证：`python app.py --mock` 起 5 s → `/api/state` 返回 `nodes=milky-a,milky-b`、5 条事件、`deny 80x2/400`、`caution 150/2850`、`clear NA/NA`，落盘只在 `D/data/mock/raw/`，`D/data/raw/` 为空。

落盘实测（可直接对契约 3 核）：

```text
events CSV 头：ts,node_id,src,event,buzzer_level,pattern_ms,note
             1795699312.128,milky-a,SMOKE,alarm,hazard,1000/500,
             1795699402.128,milky-a,CARD,deny,deny,80x2/400,uid=DEADBEEF
env JSONL：  {"ts_rx":1795699262.128,"node":"milky-a","raw":{"type":"env","node":"nodeA",...}}
```

> env 的外层 `node` 已归一（`milky-a`），`raw` 里保留**原样帧**（`"node":"nodeA"`）——原始证据只增不改，分析用外层字段即可。

## 七之三、2026-11-27 合并：代码以远端 v1.1f 前沿版为准

远端网页上传把看板放成了 `D/databoard/`（子目录版），本地是拆平到 D 根的版本。11-27 合并时逐文件比对，**远端 databoard 里的代码才是 v1.1f 前沿版**，本地那份落后：

| 文件 | 远端 v1.1f（采用） | 本地旧版（丢弃） |
|---|---|---|
| `app.py` | `norm_node()` 带 `[warn] alias` 告警、`node_from()` 未知节点告警不静默丢、`NODE_ALIAS` 含 `node_a…node_d`、注释 v1.1f | 无告警、别名表少一半、注释 v1.1c |
| `mock_feed.py` | 造数用 `milky-a`/`milky-b` | 用旧名 `nodeA`/`nodeB` |
| `templates/index.html` | 底注"契约 3 v1.1f §1.1" | v1.1c |
| `static/dash.js` | `NODE_COLORS` 用 `nodeX` 兜底（与服务端 fallback 一致） | 用 `unknown`，与服务端不一致 |

采用方式：5 个文件从 `origin/main:D/databoard/*` 取前沿版落位到 D 根，**只把 `ROOT = os.path.dirname(HERE)` 改回 `ROOT = HERE`**（拆平后 `dirname(HERE)` 会算成项目根，`--mock` 污染 `raw/`）；`templates`/`static` 本来就用 `HERE` 定位，无需改。`D/databoard/` 已删，只保留 D 根这一份。

实测（`python app.py --port 8013 --data <临时目录>`，POST `{"node":"nodeA","type":"env",...}`）：

```text
resp:  {"ok":true,"type":"env","node":"milky-a"}
stderr:[warn] alias nodeA -> milky-a（落盘用 milky-*，桥接侧 NODE 应改 milky-a）
落盘:  raw/env/milky-a_20261127.jsonl   raw/events/20261127.csv
```

再跑 `--mock`：`/api/state` → `online 2/2`、`milky-a .9` / `milky-b .10`、落盘只在 `D/data/mock/raw/`，`D/data/raw/` 仅 `.gitkeep`（未污染）。4 张截图同时换成 v1.1f 重拍版（节点表 milky-a .9 / milky-b .10）。

## 八、v1.5 收帧形状（`duo_bridge_v1_5.py`，实测通过）

| `type` | 字段 | 看板怎么用 |
|---|---|---|
| `heartbeat` | `node` `ts` `link`(`boot`/`ok`/`dead`) `dropped` `failed` | 判链路；`link=dead` 标"链路异常"；**不落事件表** |
| `env` | `t` `h` `smoke` `flame` `light` `sound` `rst`，数字或 `null` | 曲线三路 + `rst` 判重启 + 帧完整性 |
| `alarm` | `args: [lv, src]`（`lv` 0/1/2，`src` 由 bridge 归一到 `SMOKE`/`FLAME`/`TEMP`/`NONE`） | 等级变化才落事件；`lv=0` 落 `clear` |
| `count` | `passes`（累计人次，uint16 上电清零） | 差分成本组人次；回退判重启 |
| `door` | `open` 0/1 | 只更新状态页，不落事件表 |
| `rfid` | `uid` `ok`；失败时附 `buzzer_level:"deny"` `pattern_ms:"80/120"` | `ok=false` 落 `deny`；**`pattern_ms` 一律按契约 `80x2/400` 落表**，与上报不符时计 `pattern_warn` |
| `infer` | 契约 4 新增（B 已出 208 条真样本，只有这一类） | 暂存内存，D5 接契约 4 时再定落表 |

> `ts` 用**看板收到时刻** `ts_rx`；节点 `ts` 只存 `ts_node`/`skew_s` 作诊断（契约 3 §0 v1.1d）。

## 九、接一路真实画面（12-01 晚加，milkv-a 单路）

看板不自己播 RTSP。链路是：**板子出流 → PC 上的 ffmpeg 转封装 → 本进程按 MJPEG 推给 `<img>`**。
浏览器端零依赖（不需要 hls.js / WebRTC），代价是约 0.3–0.5 s 延迟，对监控看板够用。

### 9.1 怎么开

```powershell
# 方式一：命令行登记（推荐，改完即生效）
python app.py --data data --port 8000 --camera CAM-01=http://192.168.137.83:8080/cam1

# 方式二：写进 D/cameras.json（可重复启动）
{ "CAM-01": "http://192.168.137.83:8080/cam1" }

# 方式三：环境变量
$env:CAM_01_URL = "rtsp://192.168.137.83:8554/cam1"
```

支持三种源，ffmpeg 都能吃：`rtsp://`、`http://…`（MJPEG 流）、`http://…jpg`（单图，会按帧率重取）。
**没配源的通道保持占位**，不会挂一个永远转圈的黑框。

### 9.2 前端表现

- 有源的通道：`state=live`，瓦片直接显示 `<img src="/stream/CAM-01">`，右上角 `REC` 呼吸点；
- 取流失败：瓦片自动退回"取流失败"占位，不阻塞其它三路；
- 点瓦片放大：弹窗里同一路再挂一份流（浏览器会复用同一条 HTTP 连接）；
- `/api/cameras` 会多返回 `url` / `stream` / `clients` / `ffmpeg` 四个字段，`ffmpeg=false` 说明本机没找到 ffmpeg。

### 9.3 资源与并发

> 地址以**实验室实际链路**为准：ICS 时 PC 是 `192.168.137.1`、板子是 `192.168.137.x`（DHCP 分配），
> 不是契约 5 的 `192.168.5.9`——`.9` 只在“板子+PC 都接 192.168.5.0/24 交换机”时才成立。

- **同一个通道只有一个 ffmpeg 进程**，多个浏览器窗口共享，不会把板子的会话打满；
- 没人看时自动退出（省板子 CPU）；`STREAM_FPS=8`、`STREAM_WIDTH=960`，要清楚点改 `app.py` 顶部这两个常量；
- 每路最多 4 个并发 `<img>`（`STREAM_MAX_CLIENTS`），超了返回 503。

### 9.4 板子那边要出什么

只要能做到"**一个 URL 能持续吐 MJPEG**"就行，两种常见做法：

```sh
# A. 板子有 /dev/video0 且带 ffmpeg：直接当单连接 HTTP 服务器
ffmpeg -f v4l2 -i /dev/video0 -vf fps=8,scale=640:-2 -q:v 6 \
       -f mpjpeg -listen 1 http://0.0.0.0:8080/cam1

# B. 板子已经有 RTSP（如 rtsp-simple-server / 厂商 SDK）
#    不用改，直接 --camera CAM-01=rtsp://192.168.137.83:8554/cam1
```

> 板子只在**有人看的时候**才被拉流：先开看板，再开 ffmpeg 那条命令即可（`-listen 1` 是阻塞等待连接）。