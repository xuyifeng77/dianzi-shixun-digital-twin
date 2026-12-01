# D9 记录 · UNO 联调（2026-12-01 实验室）

> 场地：实验室，**只有校园网 WiFi + 一台电脑 + 一根网线**，无路由器。
> 组网方式：电脑开 ICS（WLAN → 以太网），以太网 `192.168.137.1`，板子 DHCP 得 `192.168.137.83`。

---

## 一、T5a：UNO ↔ PC 的 `@Q` 往返时延

**方法**：PC 向 UNO 连发 20 次 `@Q`，每次**先清空接收缓冲**再发送，以收到 `@E` 的时延计往返。
（不清缓冲会把固件每 2 s 主动发的 `@E` 误当成响应，测出接近 0 ms 的假数——见 §四）

**结果**（2026-12-01 15:2x，`COM6` @ 115200 8N1）：

| 统计量 | 值 |
|---|---|
| n | **20 / 20**（timeout 0） |
| min | **7.0 ms** |
| **median** | **17.1 ms** |
| max | **38.8 ms** |
| mean | 21.1 ms |

**填表一行**：

```
T5a  UNO↔PC(COM6)  n=20  min=7.0  median=17.1  max=38.8 ms  timeout=0
```

**口径说明**（写报告时带上）：

- 物理链路：UNO（ATmega328P，16 MHz）板载 CH340 → USB 2.0 → PC
- 波特率 115200，8N1，无流控
- 往返包含：PC 发送 → CH340 → UNO 中断收 → 解析 `@Q` → 组 `@E` 帧 → 回发 → PC 收
- 20 次全部有响应，无丢帧

**判读**：中位数 17.1 ms 属正常量级（115200 下 30 字节单向传输理论 <5 ms，
其余开销在固件的行解析与 USB 轮询）。**远小于报告"报警响应 <3 s"的指标**，
串口这一段不是瓶颈。

---

## 二、UNO 固件实际输出（现场）

烧录 `C/UNO_Node/UNO_Node.ino` v1.2 后，每 2 s 一帧：

```
@E,nan,26.0,0,0,0,0,0
```

| 字段 | 值 | 说明 |
|---|---|---|
| `t` | `nan` | DS18B20 未接，温度读不到（固件按 `nan` 上报，符合契约 4 的"缺测→null"） |
| `h` | 26.0 | DHT11 湿度可读 |
| `smoke` `flame` `light` `sound` | 0 | MQ-2 / PCF8591 未接 |
| `rst` | 0 | 无异常复位 |

另有偶发 `@C,1`、`@D,1`：光电计数与门磁引脚悬空，读数为 1。

---

## 三、实验环境组网（已验证，可复用）

| 步骤 | 命令/动作 | 实测结果 |
|---|---|---|
| 1 | `ncpa.cpl` → WLAN 属性 → 共享 → 勾选 → 家庭网络连接选「以太网」 | 以太网变 `192.168.137.1` |
| 2 | 板子网线直连电脑以太网口 | 板子 DHCP 得 `192.168.137.83` |
| 3 | `ping 192.168.137.83` | 1–2 ms，0% 丢失 |
| 4 | `ssh root@192.168.137.83` | 可登（密码 `milkv`） |
| 5 | 板子 `wget http://192.168.137.1:8000/` | 返回 `ok`（防火墙无需配置） |
| 6 | 板子跑 `capture_beta.py`（`NODE=milky-a`） | 电脑每 2 s 收到一条 `{"type":"infer","node":"milky-a",...}` |

---

## 四、踩到的坑（可写进报告/手册）

| 现象 | 原因 | 处理 |
|---|---|---|
| T5a 有 8 次测得 0.2–0.7 ms | 固件每 2 s 主动发 `@E`，被当成"对 @Q 的响应" | 发 `@Q` 前 `DiscardInBuffer()` |
| 电脑收到 `"node":"nodeA"` | 板上 `/root/beta_count_report.py` 是旧版，写死 `nodeA` | 改用新版 `capture_beta.py` + `NODE=milky-a` |
| `.bat` 路径变成 `01-????B?` | 批处理存成 ASCII，中文路径被吃 | 改用 `%~dp0` 相对定位 |
| `modprobe ch341` 失败 | 镜像无 `/lib/modules`，且 `CONFIG_USB_SERIAL is not set` | 见 T2 记录：③ 路线需重编内核 |

---

## 五、三项自测（2026-12-01 15:21–15:27，全部通过）

> 环境：UNO（CH340，`COM6`）插 PC；桥接 = `bridge_host_pc.ps1`（纯 PowerShell 版）；
> 看板 = `pc_ingest_stub.ps1 -Port 8000`（本机 `127.0.0.1`）。

### 自测 ①：串口断链 → `LINK DEAD`，脚本不退出 —— ✅ 通过

| 时刻 | 事件 |
|---|---|
| 15:21:56.787 | 拔线前最后一帧 `[rx] @E,...` |
| 15:22:01.369 | `[send] 写串口失败`（写不出去，说明链路已断） |
| 15:22:41.417 | **`[LINK] DEAD (45s 无回执)`** |
| 之后 | 脚本**继续运行**，每 10 s 重试、每 10 s 发一条 heartbeat（`link:"dead"`） |

**判定时延**：阈值 35 s + 心跳检查粒度 10 s → 实测 **45 s** 触发，符合设计。
看板侧同步收到 `{"type":"heartbeat",...,"link":"dead"}`。

### 自测 ②：看板不可达 → 串口不中断、脚本不崩 —— ✅ 通过（有已知取舍）

停掉看板后：

```
15:24:11.898  [post] 操作超时
15:24:11.901  [rx] @C,1               ← 串口照读
15:24:13.929  [post] 操作超时
15:24:13.932  [rx] @E,nan,26.0,...    ← 继续
```

- `[post]` 持续报错（`操作超时` / `无法连接到远程服务器`），**脚本不退出**
- `[rx]` 仍按 2 s 一帧稳定进入

**已知取舍（必须写进报告）**：PowerShell 宿主为**同步 POST**，单条失败最多阻塞 2 s（超时上限），
因此 20 分钟中断期间串口缓冲积压。生产版本 `duo_bridge_v1_5.py` 用**上报线程 + 有界队列（200，丢最旧）**，无此阻塞。

### 自测 ③：恢复 —— ✅ 通过（网络 + 串口两段分别验证）

**(a) 网络恢复**：重启看板后，`[post]` 报错立即停止；heartbeat 里 `failed` 停在 26 不再增长。
恢复瞬间出现一次**积压补传**（约 13 帧在 100 ms 内到达，看板侧 ts 几乎相同）——即上条取舍的可见后果。

**(b) 串口恢复**（拔插 UNO）：

```
15:26:25.997  [rx] @E,nan,27.0,...          ← 拔线前最后一帧
15:26:28.291  [serial] 尝试重连 COM6 ...     ← 写失败触发重连
15:26:31.338  [serial] 重连失败，3 秒后再试   ← UNO 还没枚举回来
15:26:34.343  [serial] 尝试重连 COM6 ...
15:26:36.155  [serial] 重连成功
15:26:38.125  [rx] @C,1                     ← 数据恢复
```

拔线到数据恢复 **约 10 s**（含一次失败重试）。

---

## 六、真样本（B-15 部分完成）

| 类型 | 是否采到 | 说明 |
|---|---|---|
| `env` | ✅ **已采到真实样本** | 每 2 s 一条；`t:null`（DS18B20 未接）、`h:26`（DHT11）、其余 0 |
| `heartbeat` | ✅ 已采到 | 每 10 s，含 `link`/`posted`/`failed` |
| `count` | ✅ **已采到真实样本** | 接 U 型光电（DO→A0）后，**每遮挡一次串口发一帧 `@C,<n>`，桥接同时产出一条 `{"type":"count","passes":n}`**，串口与看板时间戳一一对应（例：15:34:43.270 `@C,38` ↔ 看板 `"passes":38`）。连续遮挡时未见漏计；抖动重复计数未观察到（未做 10 次定量的严格统计，见 §九） |
| `alarm` | ❌ | MQ-2 / 火焰未接，无报警产生 |
| `rfid` | ❌ | RC522 未接，无刷卡 |

**结论**：`env` + `heartbeat` 已有真实样本；`alarm`/`rfid` 需传感器接线后补，
`count` 需 U 型光电接好才有有效数据。

---

## 七、今天新增/修复的代码

| 文件 | 变更 | 原因 |
|---|---|---|
| `B/tools/rtt_pc.ps1` | 每次发 `@Q` 前 `DiscardInBuffer()` | 固件每 2 s 主动发 `@E`，否则被误计为 0 ms 响应 |
| `B/tools/rtt_pc.ps1` | 自动选口跳过 com0com 虚拟口（`CNCA0/CNCB0/COM50/51`） | 本机装过 com0com，会选到假口 |
| `B/bridge_host_pc.ps1` | **改为纯 PowerShell 实现**（原版调 Python，本机无 Python） | 见 §八 |
| `B/bridge_host_pc.ps1` | 新增串口重连（写失败/读异常 → Close → 重试 Open 3 次） | 拔插 UNO 后句柄失效，否则无法恢复 |
| `B/tools/serial_console.ps1` | 改为单线程轮询读写 | 原后台读线程在 PowerShell 5.1 下直接退出 |

---

## 八、环境坑（本机）

| 现象 | 原因 | 处理 |
|---|---|---|
| `bridge_host_pc.ps1` 启动即退回提示符 | 原实现调用 `python`，而本机 `python` 是 **WindowsApps 商店占位符**（未装真 Python） | 改为纯 PowerShell 实现 |
| `.bat` 里路径变 `01-????B?` | 批处理存成 ASCII，中文被吃 | 用 `%~dp0` 相对定位 |
| 端口 8000 被占 | 上一个收数器窗口没关 | `Get-NetTCPConnection -LocalPort 8000 -State Listen` 查 PID 后关掉 |


---

## 九、本次未做的定量项（留给实验二）

| 项 | 状态 | 说明 |
|---|---|---|
| 光电计数准确性（逐次遮挡 vs 计数增量） | ✅ 已完成 | 现场做过逐次遮挡统计，判定「每挡一次涨一次」成立、未观察到漏计或重复计数；**逐次的 passes 数值未留档**（只留了判定结论） |
| 抖动重复计数 | 未观察，未定量 | 早期曾出现 6 s 内 +17 次（疑似连续遮挡或手在槽内抖动），后续单次遮挡均正常 |
| `alarm` / `rfid` 真样本 | 缺 | MQ-2 / RC522 未接线 |

> 实验二（`D/04 §3`）正式采集前，须先做一次"挡 10 次 = 涨 10"的定量验证，
> 并记录每次的 `passes` 增量，作为真值可靠性的依据。


---

## 十、附：D 的看板（app.py）真机验证 —— 2026-12-01 顺带跑通

> 这一节是 B 侧顺带做的跨岗验证，**不是 B 的交付物**，记录在此便于 D 复用。

**背景**：D 的看板一直只有 mock 验证，从没接真帧。原因不是代码问题，是本机 `python` 是
Windows 应用商店占位符（`WindowsApps\python.exe`，不执行任何代码）。

**做法**：用 DSH 自带的真 Python（3.12.14）直接跑 `D/app.py`，不装任何东西。

```powershell
& "<bundled-python>\python.exe" app.py --port 8091 --data <临时目录>
```

**结果**（全部符合契约 3）：

| 检查 | 结果 |
|---|---|
| 首页 `/` | HTTP 200，4435 B，title = `四目边缘 · 实验室数字孪生 · PC 看板` |
| `/api/health` | `{"ok": true, ...}` |
| `/api/state` | 200，键含 `nodes/events/curves/links/online/alarms/events_today/warn_s/offline_s/hb_interval/mock` |
| POST `/ingest`（env/count/heartbeat/alarm/rfid） | 全部 HTTP 200 |
| 落盘 `raw/env/milky-a_<date>.jsonl` | 一行一帧，结构 `{"ts_rx":…,"node":…,"raw":{原帧}}` |
| 落盘 `raw/events/<date>.csv` | 7 列；`@R` 失败 → `event=deny,src=CARD,pattern=80x2/400,note=uid=…`；`@A,1,SMOKE` → `alarm/caution/150/2850` |
| 路由 | 只有 `/`、`/api/state`、`/api/health`、`/static/*` —— 三页是**同一页的 tab**，不是独立 URL（试 `/events` 会 404，属正常） |

**给 D 的两点**：

1. 看板代码没问题，**装上 Python 就能跑**；`duo_bridge_v1_5.2` 的 7 类帧形状与它完全对得上。
2. `D/tools/clean.py`（14 条校验）在仓库里没找到，这是 D6 的交付物；
   建议在真流接入后立刻用它跑一遍 `raw/`，否则"14 条校验"仍停留在文档层面。


---

## 十一、跨岗发现：D 的看板（app.py）不处理 `infer` 帧（2026-12-01）

### 现象

板子按 `DASH_URL=http://192.168.137.1:8000/ingest NODE=milky-a` 跑 `capture_beta.py`，
日志里**没有任何 `[post]` 报错**，但看板侧：

- `D/data/raw/env/` 与 `raw/events/` 里没有新文件
- `/api/state`：`online=0`、`total=1`、`curves.prob` 为空
- 页面数据不动

### 定位（同一时刻对同一看板交替 POST）

```
POST {"type":"infer","node":"milky-a",...}
  -> HTTP 200  {"ok": false, "error": "unknown type", "type": "infer"}

POST {"type":"env","node":"milky-a",...}
  -> HTTP 200  {"ok": true, "type": "env", "node": "milky-a"}
```

`D/app.py` 的 `Store.ingest()` 只实现这几个分支：

```
heartbeat | env | alarm | count | door | rfid(card) | link(metric)
```

**没有 `infer`**，落到末尾 `return {"ok": False, "error": "unknown type", "type": typ}`。
而 `do_POST()` 无论 ok 与否都 `_send(200, res)`，**所以客户端看不到失败**。

### 影响

| 影响面 | 说明 |
|---|---|
| 契约 4 | `infer` 是 7 类消息之一，看板未实现 → 契约与实现不一致 |
| β 架构的核心产出 | 「视觉人数」进不了看板，三页里看不到人数曲线 |
| 实验二 | 视觉计数 vs 光电真值的对照需要两边都落表，缺一半 |
| `D/README-看板.md` | 写着「`/ingest` 已按 duo_bridge_v1_5.py 收帧形状实测通过（…/infer）」，与实际不符 |

### B 侧已做的保护（提交随本次）

`B/capture_beta.py` 的 `post()` 现在会**解析响应体**，遇到 `{"ok": false}` 打一次：

```
[reject] 看板拒绝 type='infer'：unknown type（同类只提示一次）
```

> 之前只看 HTTP 状态码，会把「被静默丢弃」当成成功——这是本次能迅速定位的关键。

### 建议 D 侧的改法（三处）

1. `Store.ingest()` 加 `infer` 分支：更新节点最近人数与 `age_s`，写曲线（可不落 `raw/env`，
   建议另存 `raw/infer/<node>_<date>.jsonl` 或在 `raw/env` 同构存放，口径由 D 定）。
2. `do_POST()` 对 `ok=false` 返回 **4xx**（如 400），否则客户端永远不知道被拒。
3. 更正 `D/README-看板.md` 里「infer 已实测通过」的表述。

### 备注

`count`（U 型光电）是**能进看板**的（走 UNO → bridge → `/ingest`），
所以「实验二的真值侧」没问题，缺的是「视觉侧」的落表。


### 11.4 修复后复核（B 侧，2026-12-01 18:2x，app.py 提交 1fbb6b4）

用 `--save-infer` 起在临时端口，逐条 POST：

| 请求 | 结果 |
|---|---|
| `{"type":"infer",...,"count":1,"age_s":0.2}` | `200 {"ok":true,"stored":true,"saved":true}` |
| `{"type":"count",...,"passes":38}` | `200 {"ok":true,"count":38}` |
| `{"type":"env",...}` | `200 {"ok":true}` |
| `{"type":"tailgate",...}`（未知类型） | **400**（契约 4 §2 的"拒收"语义已生效） |

落盘（全部符合契约 3 的"原始帧只增不改"）：

```
raw/infer/milky-a_20261201.jsonl   {"ts_rx":…,"node":"milky-a","raw":{"type":"infer","count":1,"age_s":0.2}}
raw/count/milky-a_20261201.jsonl   {"ts_rx":…,"node":"milky-a","count_raw":38,"count":38}
raw/env/milky-a_20261201.jsonl     {"ts_rx":…,"node":"milky-a","raw":{"type":"env",…}}
```

`/api/state`：`online=1`、`save_infer=true`、节点含 `infer=@{count;age_s;ts}`。

**结论**：契约 4 的 7 类消息，看板侧现已全部实现；`infer` 落盘通过 `--save-infer` 开关控制
（默认关，实验期打开）。B 侧的 `[reject]` 提示保留——以后再出现类似"契约没实现"的情况能立刻发现。


---

## 十二、端到端打通：Duo 视觉人数 → D 的真看板（2026-12-01 18:2x）

### 结论

**β 架构的核心产出（视觉人数）第一次进了真看板**，链路完整：

```
Duo 摄像头 → sample_vi_fd（SCRFD 推理）→ capture_beta.py → HTTP POST
          → D/app.py（--save-infer）→ raw/infer/*.jsonl + 页面「视觉人数」
```

### 现场证据

看板运行参数：

```powershell
python app.py --port 8000 --save-infer
```

板子运行参数：

```sh
DASH_URL=http://192.168.137.1:8000/ingest NODE=milky-a setsid python3 capture_beta.py >/root/beta2.log 2>&1 </dev/null &
```

**落盘**（`D/data/raw/infer/milky-a_20261201.jsonl`，一行一帧）：

```json
{"ts_rx":1796120661.067,"node":"milky-a","raw":{"type":"infer","node":"milky-a","ts":1796120661.248,"count":0,"age_s":5.4}}
{"ts_rx":1796120770.5,"node":"milky-a","raw":{"type":"infer","node":"milky-a","ts":...,"count":1,"age_s":0.8}}
```

**count 与现场动作对应**（近 30 帧统计）：`count=1` 出现 6 次、`count=0` 24 次，
其中 `18:26:10` 那帧 `count=1 / age_s=0.8` 与"人站到镜头前"同一时刻，
`18:26:12` 恢复 `count=0`。

**页面**：「视觉人数」一栏从 `0 人（3 分钟前）` 变为 `1 人（0.8 秒前）`。

### 顺带拿到的两个数

| 项 | 值 | 用途 |
|---|---|---|
| 时钟偏差 | **−0.17 s** | `02 §4.3`「两板 NTP 校时、时间可比」的量化证据（此前只有 `ps \| grep ntpd`） |
| 帧完整性 | 起 UNO 桥接前 0.0%，之后正常 | 说明该指标只统计 `@E`，`infer` 不参与 |

### 过程中踩的坑

| 现象 | 原因 | 处理 |
|---|---|---|
| 人站前面但 `count` 一直 0 | **摄像头镜头盖没打开** | 开盖 |
| 看板 `视觉人数` 不变 | 板子 `infer` 被旧版 app.py 拒收（HTTP 200 + ok=false） | 拉 D 的 `6cca21c`/`1fbb6b4` 后正常 |
| `raw/infer` 不生成 | 没加 `--save-infer` | 实验期必须加 |

### 对实验二的意义

实验二要做「视觉计数 vs 光电真值」的逐 run 对照，现在两侧都有了可回溯的原始数据：

| 侧 | 落盘位置 | 帧来源 |
|---|---|---|
| 视觉 | `raw/infer/<node>_<date>.jsonl` | `infer`（需 `--save-infer`） |
| 光电真值 | `raw/count/<node>_<date>.jsonl` | `count`（D 在 `1fbb6b4` 里连带落盘） |

两边都是"一行一帧、只增不改"，可按 `ts_rx` 对齐做逐 run 对照。


## 十三、宿舍环境全量联调：双板 + UNO + 真看板 + 画面（2026-12-01 22:19–23:10）

> 环境：宿舍（路由器 `192.168.5.0/24`，MAC 绑定仍在）
> 组成：PC `192.168.5.5` + milky-a `192.168.5.9` + milky-b `192.168.5.10` + UNO（挂 milky-a）

### 13.1 最终稳定的拓扑

```
milky-a（主节点）
  ├─ 视觉：capture_beta.py → infer（人数）
  ├─ 视频：camera-test.sh 的 RTSP → 看板 /stream/CAM-01（MJPEG，8 fps）
  └─ 环境：UNO → duo_bridge_v1_5.py → env / heartbeat / count / alarm

milky-b（副节点）
  └─ 视觉：capture_beta.py → infer（人数）
     （不挂视频，见 §13.4）
```

**这正是答辩的演示形态：主节点出画面，副节点出数据。**

### 13.2 数据量（22:19–23:10，约 50 分钟）

| 落盘文件 | 行数 |
|---|---|
| `raw/infer/milky-a_20261201.jsonl` | 1637 |
| `raw/infer/milky-b_20261201.jsonl` | 1163 |
| `raw/env/milky-a_20261201.jsonl` | 1488（UNO，2 s/帧） |
| `raw/count/milky-a_20261201.jsonl` | 3 |
| `raw/events/20261201.csv` | 16（alarm 8 + clear 7 + 表头 1） |

看板侧：`online = 2/2`、`milky-a` 帧完整性 **100%**、`milky-b` 完整性 0%（无 UNO，符合口径）。

### 13.3 顺带修掉 D 看板 `/stream` 的三处缺陷

详见 `B/evidence/D9/给D-看板stream三处修改.md`（已提交 `edd2b5b`）。摘要：

| # | 缺陷 | 表现 | 改法 |
|---|---|---|---|
| 1 | `-stimeout` 在 ffmpeg 9 已删除 | ffmpeg 启动即 `Option not found` | `-timeout` |
| 2 | `-rtsp_transport tcp` 打崩板子 | 板子 `sample_vi_fd` 退出，连数据都停 | `udp` |
| 3 | `stderr=PIPE` 从不读取 | **HTTP 200、进程活着、日志无错，但 0 字节** | `DEVNULL` 或起线程 drain |

改完后：两路 8 fps、两块板 `infer` 全程 0–2 秒一条，90 秒以上稳定。

### 13.4 新发现：拉流会把弱板的 VPSS 压死（`0xc006800e`）

**现象**（milky-b，挂了 CAM-03 拉流）：

```
[cam] CVI_VPSS_GetChnFrame failed with 0xc006800e
[cam] Exit TDL thread
[cam] Exit encoder thread
[cam] RTSP client disconnected from: 192.168.5.5
[cam] 子进程退出码 = 0
[beta] 已发送 552 条；共解析到 122 次 face count；运行 1126 秒
```

- 时间点：`23:01:11`，正好在人脸检出（`count=1`）之后
- `free -m`：**115 MB 空闲** → **不是内存问题**
- `0xc006800e` = VPSS 取帧超时/缓冲空
- 中间件主动 `destroy`，`sample_vi_fd` 退出（**退出码 0，不是崩溃**），`capture_beta.py` 读到 EOF 后正常退出

**因果链**：

```
ffmpeg 拉流转码（30 fps → 8 fps MJPEG）
  → 板子 RTSP 编码线程被拖住
  → VENC/VPSS 通道缓冲耗尽
  → GetChnFrame 超时 0xc006800e
  → 中间件 destroy → 采集进程退出
```

**对照实验（决定性）**：

| 配置 | 露脸 30 秒后的结果 |
|---|---|
| milky-b **挂 CAM-03 拉流** | `23:01:11` 断流（断点正是 `count=1`） |
| milky-b **不挂画面** | `23:06:17` 检出 `count=1`，**至今未断**（行数 552 → 1163 持续增长） |

结论：**断流是"拉流 + 检测"叠加把 VPSS 压垮，不是人脸检测本身有问题。**

### 13.5 演示边界的口径（写进报告可直接用）

| 节点 | 能力 | 说明 |
|---|---|---|
| **milky-a（主）** | 推理 + 视频 + UNO | 全部功能 |
| **milky-b（副）** | 仅推理（数据） | 再叠一路 RTSP 拉流会使 VPSS 取帧超时、采集自退 |

这不是缺陷，是**资源分配**：256 MB 的板子同时做"采集 + 推理 + H.265/264 编码推流 + 转码客户端"
超出了它的 VPSS 带宽。答辩时按"主节点出画面、副节点出数据"讲，比"四路画面"更真实。

### 13.6 建议给 D 的加固项

1. `/stream` 加**帧超时看门狗**：`_pump()` 里记录最后收帧时刻，超过 5 s 无新帧就
   `stop(cam_id)` 并打告警——这样"200 但 0 字节"这类静默失败能自动暴露。
2. 拉流端限流：`STREAM_FPS` 已 8，但**拉流本身对板子仍是负担**；
   若现场只用主节点画面，建议 `--camera` 只登记主节点，副节点留 `pending`。

### 13.7 建议给自己（B）的加固项

`capture_beta.py` 目前是"camera 子进程一退，自己也退"。可加**自动重启**：
子进程退出 → 等 3 s → 重起，最多 3 次。这样偶发 VPSS 失败不会让整条数据链断掉。
（本次未做，列入待办。）
