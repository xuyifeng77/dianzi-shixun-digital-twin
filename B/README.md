# B · 视觉节点

> 角色：**两块 Duo 从插电没反应到连跑 1 h 不掉**；桥接脚本 `duo_bridge_v1_5.py`（v1.5.2）责任人。
> 本文件夹：B 岗作业书、桥接、采集脚本与证据。共享材料见 [`../共享/`](../共享/)。

## 一、我要交的东西

| # | 交付物 | 文件 | 截止 / 状态 |
|---|---|---|---|
| 1 | 两块板通电、SSH、`camera-test.sh` 出图、固定 IP/hostname/MAC | 节点操作手册（一页，见 [`09-B岗-视觉节点.md`](09-B岗-视觉节点.md)） | D2 ✅（**出图 11-23**；IP/hostname/MAC 11-24 绑定，**11-29 B-11 板侧三条实测**） |
| 2 | TDL 人脸检测跑通（`scrfd_768_432_int8_1x.cvimodel`，SG200X 版） | 推理脚本，连跑 1 h 不崩 | D3–D4 ✅ 模型与推流；1 h 稳定性见 [`evidence/D6`](evidence/D6) |
| 3 | 桥接 **v1.5.2**：TailGuard 窗口判定、队列 200、重试 3 次、PC 串口宿主 | [`duo_bridge_v1_5.py`](duo_bridge_v1_5.py) | ✅ 11-29（29 项单测全过；`tailgate` 帧 **11-30 已裁：不升版**，默认不上报，只打日志） |
| 4 | ① 路线 PC 串口宿主（Windows 侧起桥） | [`bridge_host_pc.ps1`](bridge_host_pc.ps1) | ✅ 11-28 |
| 5 | α/β 两种架构采集程序（α 传原始流、β 只传结论） | [`capture_alpha.py`](capture_alpha.py) / [`capture_beta.py`](capture_beta.py) | ✅ 11-25 |
| 6 | 与 D 联调 Duo→PC JSON（契约 4） | [`../D/11-D岗-数据与实验.md`](../D/11-D岗-数据与实验.md)、[`../A/17-契约4-Duo与PC-JSON-schema-v1.0.md`](../A/17-契约4-Duo与PC-JSON-schema-v1.0.md) | 契约 4 v1.0 **11-29 冻结**；真流联调待 UNO |
| 7 | 报告第 5 章初稿 | [`报告-第5章-初稿.md`](报告-第5章-初稿.md) | ✅ 11-29（284 行、8 张证据图、0 断链） |

## 二、本文件夹文件

| 文件 | 用途 | 状态 |
|---|---|---|
| [`09-B岗-视觉节点.md`](09-B岗-视觉节点.md) | **我的作业书**：Duo 点亮到推理全流程、整份代码、验收清单 | 现行 |
| [`摄像头出图验证-2026-11-23.md`](摄像头出图验证-2026-11-23.md) | **首个里程碑记录**：出图结论与证据、复现步骤、帧规格回填表、下一步（程序化取帧 → TDL） | 现行；**§四 帧规格回填表仍待补** |
| [`duo_bridge_v1_5.py`](duo_bridge_v1_5.py) | **现行桥接（643 行）**：`BUILD = "v1.5.2"`，TailGuard（`TAIL_WINDOW_MS=3000`、`TAIL_MIN_PASSES=2`）、队列 200、重试 3 次、Duo/PC 同一份脚本 | 现行；文件头说明仍写 v1.5.1，待统一 |
| [`duo_bridge.py`](duo_bridge.py) | 最早原型（v1.1，69 行）：ASCII `@` 行帧 → HTTP POST `/ingest` | **已被 v1.5.x 取代，勿再改** |
| [`duo_bridge_v1_4.py`](duo_bridge_v1_4.py) | v1.4 历史版（303 行），保留对照 | 归档 |
| [`bridge_host_pc.ps1`](bridge_host_pc.ps1) | ① 路线 PC 侧串口宿主：找口、起 `duo_bridge`、日志落盘（117 行） | 11-28 新增 |
| [`test_bridge_v1_5.py`](test_bridge_v1_5.py) | 离线单测 257 行 **29 项**（不需 UNO、不需看板） | 11-29 全过 |
| [`capture_alpha.py`](capture_alpha.py) / [`capture_beta.py`](capture_beta.py) | α 原始流 / β 仅结论的采集程序（99 / 176 行） | 11-25 |
| [`serial_rtt.py`](serial_rtt.py) | 串口时延打点（146 行） | 11-25 |
| [`tools/loopback_serial_check.py`](tools/loopback_serial_check.py) | com0com 回环 13 项检查（159 行） | 11-29 入库 |
| [`tools/rtt_pc.py`](tools/rtt_pc.py) | PC 侧 RTT 统计（130 行） | 11-29 |
| [`tools/clock_skew.ps1`](tools/clock_skew.ps1) | 板/PC 时钟偏差测量（72 行） | 11-27 |
| [`tools/find_boards.ps1`](tools/find_boards.ps1) | 扫网段找板、核对 MAC（93 行） | 11-29 |
| [`回执-2026-11-28-B.md`](回执-2026-11-28-B.md) | **对 A 的 4 条回执**（契约 4、节点名、pattern_ms、DASH_URL），150 行 | 11-28；A 已收讫（`A/22`） |
| [`契约4-Duo到PC-JSON-schema-v1.1-定稿待签.md`](契约4-Duo到PC-JSON-schema-v1.1-定稿待签.md) | **v1.1 提案稿**：在 v1.0 七类上增 §九 `tailgate`；标题"定稿待签"是旧名 | **未批**；现行仍是 `A/17` v1.0，`tailgate` **11-30 已裁：不升版** |
| [`报告-第5章-初稿.md`](报告-第5章-初稿.md) | 报告第 5 章：视觉节点实现、α/β、实测与图 | 11-29 交付 |
| [`evidence/`](evidence/) | 证据库 **48 个文件**：`D2`–`D8`（出图、模型、串口、1 h、α/β、D8 四组带宽）＋ [`README.md`](evidence/README.md) 索引 | 11-29 相对路径整改完成 |
| [`samples/ingest_2026-11-25.jsonl`](samples/ingest_2026-11-25.jsonl) | 给 D 的 `/ingest` 真样本（11-25 抓取） | 已交 D |
| [`loopback_bridge.log`](loopback_bridge.log) | com0com 回环联调日志 | 留档 |

## 三、节点与地址（契约 5）

| 节点 | hostname | 协议 `node` | 固定 IP | MAC | 说明 |
|---|---|---|---|---|---|
| A 板 | `milky-a` | `milky-a` | `192.168.5.9` | `02:01:0a:00:00:0a` | **已绑定**（路由器静态绑定，断电重启实测不变） |
| B 板 | `milky-b` | `milky-b` | `192.168.5.10` | `02:01:0b:00:00:0b` | **已绑定**，网关 `192.168.5.1` |
| PC（协调层） | — | — | `192.168.5.20` | — | `duo_bridge` 的 `SERVER`/`DASH_URL` 指向此处；**仍为计划值**（11-30 A 复查：本机只有 WLAN `10.27.251.245/18`，不在 `192.168.5.0/24`） |
| 扩展位 C / D | `milky-c` / `milky-d` | `milky-c` / `milky-d` | `.11` / `.12` | `02:01:0c:…` / `02:01:0d:…` | 未上机；**不要用 `.9`/`.10`**（已被 A/B 占用） |

> **hostname 与协议 `node` 同值**（均 `milky-a … milky-d`），不是两套命名，勿写成 `nodeA…nodeD`。依据 `09-B岗` L35/L50（11-27 已把两块板 hostname 从 `milkv-*` 改为 `milky-*`，11-29 板侧实测复核）；旧名 `nodeA…nodeD` 程序会自动归一 + WARN。

## 四、开工前必读

1. [`09-B岗-视觉节点.md`](09-B岗-视觉节点.md) §五：整份桥接代码可直接抄，先读完再改。
2. 契约 1（ASCII 帧）由 C 冻结（A 11-25 已签、B 11-28 确认，C 侧 v1.2 未出）；契约 4（Duo→PC JSON）已由 A 冻结 v1.0（[`../A/17`](../A/17-契约4-Duo与PC-JSON-schema-v1.0.md)），见 [`../共享/07-分工与文档责任.md`](../共享/07-分工与文档责任.md) §四。
3. IO 底板在位时 **USB-NCM 失效**，只能走网口；4×USB-A 需切 host 模式。

## 五、边界

- 不动 A/C/D 的文件；固件缺陷报给 C，数据口径报给 D。
- 板子改动前在群里报"我用 A/B 板，到 HH:MM"；配置改完立刻 `cp` 一份镜像到 PC（[`../共享/07-分工与文档责任.md`](../共享/07-分工与文档责任.md) §六）。
- 交接卡：`handoff/B.md`（**已交 11-29，路径已改相对路径**）。

> README 更新：2026-11-30（补 v1.5.2 桥接、PC 宿主、29 项单测、tools、回执、第 5 章与 evidence 48 件；旧原型 v1.1 降为归档）。

