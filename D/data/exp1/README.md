# `data/exp1/` · 实验一转录说明（2026-11-29）

## 一、文件

| 文件 | 行数 | 是什么 |
|---|---|---|
| `summary_exp1.csv` | 18 | 四组 × 每组 3 run × 每节点一行（αN=2 / βN=2 各两块板 → 各 6 行） |
| `summary_exp1_by_group.csv` | 4 | 组级聚合：中位数、min、max、**`bw_err_Bps` = max − min**（A 的误差口径） |

生成脚本：[`../../tools/transcribe_exp1.py`](../../tools/transcribe_exp1.py)；数据源 `B/evidence/D8/exp1_summary.csv`。

## 二、三处必须说明的口径

1. **`node` 列是追加的**。契约 3 §2 定义的是"一次 run 一行、`tx_bytes` 为各节点增量之和"，**没有 `node` 列**；A 11-29 的派单表要求"`node` 必须改成 `milky-a/milky-b`"，B 的原始表也是每节点一行。本表按**每节点一行 + 追加 `node` 列**落地，列序在 `run` 之后，其余 27 列与契约 §2 逐字一致。
   → **请 A 裁决**：把 `node` 正式写进契约 3 §2（升 v1.1g，四岗重签），还是保留"每 run 一行"、`node` 只在明细层。当前按前者交付，改名只需删一列 / 合并行。
2. **`tx_bytes` 全为 `NA`**。B 只给了实测 `bw_Bps`，没有给"60 s 内网卡发出字节增量"的原始值；按 A 的指令"空着就标 NA"，并加 `note=#bw_measured` 标记。**注意与契约 §2 的 `bw_Bps = tx_bytes / duration_s` 冲突**——现在的 `bw_Bps` 是实测值、不是由 `tx_bytes` 算出来的。要么 B 补 `tx_bytes`（推荐，可复算），要么契约 §2 增加一条"`bw_Bps` 允许直接实测，此时 `tx_bytes` 写 `NA`"。
3. **未测列全部 `NA`**：`frame_count/frames_rx/frames_expected/loss_pct/fps/node_fps/rec_fps/time_res_ms/lat_e2e_ms/lat_e2e_err_ms/lat_pipe_ms/infer_ms/pc_cpu_pct/cpu_scope/duo_cpu_pct/npu_pct/dropped`。D8 记录 §四 已如实写了四项偏离（未测端到端、未测 PC CPU、未测丢包、β 载荷与设计不同），这里不估算。

## 三、转录时做过的归一

| 原始 | 现在 | 依据 |
|---|---|---|
| `node = milkv-a / milkv-b` | `milky-a / milky-b` | 契约 5 §一（`milkv` 是 ssh 密码，不是 hostname） |
| `run_id = exp1_alpha_n2_r01_a` | 原样保留 | 与契约 §2 的 `run_id` 示例兼容（`_a`/`_b` 区分两块板） |
| `ts_start/ts_end = ISO8601(+08:00)` | Unix 秒（3 位小数） | 契约 3 §0：时间一律浮点 Unix 秒 |
| `notes` 列 | 并入 `note` | 契约 §2 只有 `note`；β 组自动加 `#bridge=v1.5` |

## 四、交给别人用的时候

- 画图请用 `summary_exp1_by_group.csv`（含误差），不要自己再从 18 行里取中位数（口径会飘）。
- 报告里的 4 个数字（1,040,964 / 2,081,240 / 431 / 856 B/s）与本目录一致；`clean.py` 第 12 条会复算"汇总 = 明细"。
