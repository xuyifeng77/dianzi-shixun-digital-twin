# D · 数据与实验

> 角色：**看板 + CSV schema + 实验执行 + 数据清洗与图表**。
> 本文件夹：D 岗作业书、实验设计、契约 3（**v1.1f 冻结**）、签字页、现场记录表、看板（app.py 在 D 根）、数据与图。共享材料见 [`../共享/`](../共享/)。

## 一、我要交的东西

| # | 交付物 | 文件 | 截止 / 状态 |
|---|---|---|---|
| 1 | 实验记录表（现场纸笔） | [`实验记录表-v1.2.md`](实验记录表-v1.2.md)（**v1.2b**，配套契约 3 v1.1f） | ✅ 已完成（docx 打印版暂缓，v1.2 起只维护 md） |
| 2 | **契约 3 · CSV schema v1.1f（已冻结）** | [`契约3-实验数据CSV-schema-v1.1.md`](契约3-实验数据CSV-schema-v1.1.md) ＋ [`契约3-签字页.md`](契约3-签字页.md)（12 条 + 四岗签字 + 未冻住 5 件事） | **11-26 冻结、11-27 升 v1.1f**；A 11-29 重签、B 11-28、D 11-26；**只差 C 行** |
| 3 | PC 看板三页面（总览 / 节点 / 事件） | [`app.py`](app.py) + [`mock_feed.py`](mock_feed.py) + [`templates/`](templates/) + [`static/`](static/)，跑法见 [`README-看板.md`](README-看板.md) | D3 ✅ 跑通 mock；`/ingest` 已用 v1.5 八类真样本实测（11-26）；**真流待 UNO** |
| 4 | 实验一：α/β × N=1,2，"带宽 vs 节点数"曲线 | [`data/exp1/`](data/exp1/) + [`figs/`](figs/) | ✅ **11-29 四组数据转录入库、F1 出图**；F2/F3 待补 CPU/时延两列 |
| 5 | 实验二：12 组 × 10 人次 = 120 人次，含真值 | [`实验二排期表-120人次-2026-11-29.md`](实验二排期表-120人次-2026-11-29.md)、`data/exp2/` | 排期表 ✅ 11-29；数据未采（UNO 未到 + 人手） |
| 6 | 实验三：防尾随判定 | [`实验三-防尾随判定口径-2026-11-29.md`](实验三-防尾随判定口径-2026-11-29.md)、`data/exp3/` | 口径 ✅ 11-29（`tailgate`/`@R` 双路）；数据未采（需 UNO） |
| 7 | `clean.py` 数据校验与清洗 | [`tools/clean.py`](tools/clean.py)（14 条） | ✅ **12-01 复跑：FAIL 0 · PASS 7 · WARN 8**（纯数据集）；带 `--samples` 读 208 条旧样本时 **PASS 9 · WARN 7** |
| 8 | 报告 5 张图 + PPT 数据页 | [`figs/`](figs/) | F1 ✅ 11-29；F2/F3 待补测，F4/F5 待实验二三 |
| 9 | 报告第 6/7 章 + 附录 | 报告正文 | 12-02（依赖实验二/三数据；无 UNO 需降级） |

## 二、本文件夹文件

| 文件 | 用途 | 状态 |
|---|---|---|
| [`11-D岗-数据与实验.md`](11-D岗-数据与实验.md) | **我的作业书**：看板页面、CSV schema、三个实验口径、图表清单、数据完整性规矩 | 现行（§四 exp2 底稿以契约 3 为准） |
| [`04-实验设计.md`](04-实验设计.md) | 可扩展性实验（α/β × N）与视觉计数标定实验的方法、测量口径、记录表格 | 现行（11-26 同步 v1.1e；exp1 实际口径见 `data/exp1/README.md`） |
| [`契约3-实验数据CSV-schema-v1.1.md`](契约3-实验数据CSV-schema-v1.1.md) | **契约 3（现行，v1.1f 冻结）**：三套实验列定义、§6 报警事件表（`buzzer_level`+`pattern_ms`，禁 `freq_hz`/`tone`）、第 1–14 条校验 | **v1.1f 已冻结** |
| [`契约3-签字页.md`](契约3-签字页.md) | **12 条**冻结条款（第 12 条=节点命名 `milky-*`）、四岗签字、影响清单、A 的 7 条 → 收口对照、未冻住的 5 件事 | 11-27 更新（v1.1f）；**C 行空** |
| [`2026-11-26-口径修正与契约4答复.md`](2026-11-26-口径修正与契约4答复.md) | **对 A 的 7 条复核 + 契约 4 三问的正式答复**：6 条钉死项、8 类帧实测、v1.5 拒绝两处错误口径、β 带宽 55–75 B/s、节点 skew 现状；**§八 = 契约 5 命名更正与我判错的三处（v1.1f）** | 11-27 凌晨补 §八 |
| [`口径算例-带宽时延完整性.md`](口径算例-带宽时延完整性.md) | **A 的 D-4…D-7 算例**：带宽公式与 55–75 B/s 推导、时延误差代入（410 ± 88 ms）、完整性"99.9% 在 60 s 窗口算不出来"+`rst≠0` 分段重算、尾随误报/漏报定义 | 11-27 新建 |
| [`实验记录表-v1.2.md`](实验记录表-v1.2.md) | **现场记录表 v1.2b**：心跳 6 s 异常/30 s 离线、`frames_expected = duration_s/2`、33 ms 口径作废 | **现行** |
| [`实验二排期表-120人次-2026-11-29.md`](实验二排期表-120人次-2026-11-29.md) | **实验二排期（74 行）**：12 组 × 10 人次、谁记时谁按真值、每天可做组数、无 UNO 的降级顺序 | 11-29 新建 |
| [`实验三-防尾随判定口径-2026-11-29.md`](实验三-防尾随判定口径-2026-11-29.md) | **实验三口径（79 行）**：`tailgate` 帧 vs `@R` 拒绝样本、误报/漏报定义、判定阈值、无 UNO 时只能做主机仿真 | 11-29 新建 |
| [`README-看板.md`](README-看板.md) | **看板说明**：起法、三页面、`/ingest`、落盘目录、v1.5 收帧形状、11-26 结构修复 | 现行 |
| [`app.py`](app.py) / [`mock_feed.py`](mock_feed.py) | 看板本体（纯标准库）＋ 假数据发生器 | D3 完成；11-26 修数据根与节点表 |
| `templates/` `static/` | 单页骨架 + 深色主题 + 自绘 canvas 脚本（app.py 按此路径读取） | 11-26 归位 |
| [`data/exp1/README.md`](data/exp1/README.md) | **exp1 口径说明**：`node` 列按 A/24 §三 移出 canonical、`tx_bytes` 全 NA（`#bw_measured`）、未测列全 NA、归一规则 | 12-01 更新 |
| [`data/exp1/summary_exp1.csv`](data/exp1/summary_exp1.csv) | **canonical 27 列**（契约 §2，不含 `node`），18 个 run 逐行 | 12-01（A/24 §三 后） |
| [`data/exp1/summary_exp1_by_node.csv`](data/exp1/summary_exp1_by_node.csv) | **节点级明细**（`run_id,node,arch,n_nodes,run,ts_start,duration_s,tx_bytes,bw_Bps,note`），`node` 只在这张表出现 | 12-01 新建 |
| [`data/exp1/summary_exp1_by_group.csv`](data/exp1/summary_exp1_by_group.csv) | 4 行组级汇总：α N=1 **1,040,964** / N=2 **2,081,240**；β N=1 **431** / N=2 **856** B/s | 11-29 |
| [`data/clean/samples_normalized.jsonl`](data/clean/samples_normalized.jsonl) | 208 条归一化样本（给契约 3 / 看板的干净输入） | 11-29 |
| [`data/clean/summary_exp2_missing.csv`](data/clean/summary_exp2_missing.csv) | 实验二缺项表（13 行） | 11-29 |
| `data/raw/` `data/exp2/` `data/exp3/` | 原始数据（**只增不改**）、实验二/三数据位 | 目前空（仅 `.gitkeep`） |
| `data/mock/` | 11-27 看板演示数据（`milky-a/b` jsonl + csv） | 可整目录删 |
| [`tools/clean.py`](tools/clean.py) | 14 条校验 + 清洗（445 行） | 11-29；实跑 0 FAIL |
| [`tools/transcribe_exp1.py`](tools/transcribe_exp1.py) | exp1 四组转录（143 行） | 11-29 |
| [`tools/make_f1.py`](tools/make_f1.py) | F1 对数轴柱状图（80 行） | 11-29 |
| [`figs/F1-带宽.png`](figs/F1-带宽.png) | **F1 带宽 vs 节点数**：1,040,964 / 2,081,240 / 431 / 856 B/s，误差棒 n=3（max−min） | 12-01 重出：标题已按 A/24 §五 改"上行带宽（N=2 为两节点合计）" |
| `figs/.gitkeep` | 图目录占位（原 `figures/` 已并入，见下） | 12-01 合并 |
| [`../handoff/D.md`](../handoff/D.md) | 交接卡（做到哪 / 下一步 / 卡点 / 口径一句话） | 11-27 更新 |

> 已移除：`dashboard/`（拆平到 D 根）、`data/README.md`（目录口径并入契约 3 §1 与 `README-看板.md`）、契约 3 v1.0候选.docx、实验记录表.docx。

## 三、开工顺序

1. 先跑看板：`cd D && python app.py --mock`（等价于"起服务 + 内置假数据"，落盘切到 `D/data/mock/`），三页都看得懂再往下做（[`README-看板.md`](README-看板.md) §一）。
2. 跑数据校验：`python D/tools/clean.py`，当前基线 **0 FAIL / 7 PASS / 8 WARN**（纯数据集）；加 `--samples ../B/samples/ingest_2026-11-25.jsonl --write-normalized data/clean/samples_normalized.jsonl` 时 **9 PASS / 7 WARN**。WARN 不许掩盖，逐条对应"实验二未采/无 events/无 MANIFEST"。
3. 读 [`契约3-签字页.md`](契约3-签字页.md) §二 12 条 —— 这就是别人填表时会问的全部问题；再用 [`04-实验设计.md`](04-实验设计.md) 的表格把字段名逐字核一遍。
4. exp1 三个口径 **11-30 已由 A 裁**（[`../A/24 §三/§四`](../A/24-决策记录-tailgate与exp1口径-2026-11-30.md)）：`node` 列不进 canonical（已移入 `summary_exp1_by_node.csv`）、`tx_bytes=NA` 合法（等 B 补 18 个）、聚合只认组级 2,081,240/856。**不需要再问 A。**

## 四、数据纪律（违反一次，数据全部作废）

- 数据根只有一个：`D/data/`。`raw/` **只增不改**；清洗结果写 `data/clean/`，不覆盖原始文件。
- 缺失值统一 `NA`，不写 `0`、不写空。
- 每组实验开始前先写 `meta.json`（日期、架构 α/β、N、组别、操作人、固件与桥接版本号）。
- 名单与真值分开存放，报告里只出现编号。
- 真值**整组只用一种来源**：默认 U 型光电；光电不可用整组改人工并标 `#manual_truth`，**同组不得混用**（契约 3 §3.1）。
- 节点名、时间、`pattern_ms` 三列按契约 5 与契约 3 v1.1f 落，不按现场口头叫法落。
- 聚合口径：**canonical 只认组级 `summary_exp1_by_group.csv`**；逐 run、逐节点明细另存，不混进 canonical。

## 五、边界

- 帧格式以 C 的契约 1 为准（[`../C/10-C岗-硬件执行层.md`](../C/10-C岗-硬件执行层.md)）；桥接行为以 B 的 [`../B/duo_bridge_v1_5.py`](../B/duo_bridge_v1_5.py)（**v1.5.2，已入库**）为准，接口以 [`2026-11-26-口径修正与契约4答复.md`](2026-11-26-口径修正与契约4答复.md) §一 的钉死项为准。
- 节点名与 IP 以契约 5 v1.0a 为准（`milky-a` .9 / `milky-b` .10 / `milky-c` .11 / `milky-d` .12；PC `.20` 仍为计划值，11-30 复查本机无 `192.168.5.x`）。
- 不动 A/B/C 的文件；口径有疑问找 A 拍板。
- 交接卡：`handoff/D.md`（CSV 列义、实验二流程、看板跑法）。

> README 更新：2026-12-01（A/24 §三/§五 落地：exp1 canonical 去 `node` + 出 `by_node`、F1 标题改"N=2 为两节点合计"、删 `figs/F`、`figures/` 并入 `figs/`、`clean.py` 复跑基线）；11-30 补 exp1 四组数据/F1/clean.py/排期表/实验三口径。
