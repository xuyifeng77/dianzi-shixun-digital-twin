# `data/exp1/` · 实验一转录说明（2026-12-01 更新，含 A/24 §三 裁定）

## 一、文件

| 文件 | 行数 | 是什么 |
|---|---|---|
| `summary_exp1.csv` | 18 | **canonical 27 列**（契约 3 §2，**不含 `node`**）：四组 × 3 run；αN=2 / βN=2 各两块板 → 每 run 两行 |
| `summary_exp1_by_node.csv` | 18 | **节点级明细**：`run_id,node,arch,n_nodes,run,ts_start,duration_s,tx_bytes,bw_Bps,note` —— `node` 只在这里出现（A/24 §三） |
| `summary_exp1_by_group.csv` | 4 | 组级聚合：中位数、min、max、**`bw_err_Bps` = max − min**（A 的误差口径） |

生成脚本：[`../../tools/transcribe_exp1.py`](../../tools/transcribe_exp1.py)；数据源 `B/evidence/D8/exp1_summary.csv`（B 11-29 版，节点名已是 `milky-*`）。

## 二、三处必须说明的口径

1. **`node` 列已按 A/24 §三 移出 canonical**。契约 3 §2 是"一次 run 一行、`tx_bytes` 为各节点增量之和"的列集，不含 `node`；需要看是哪块板时读 `summary_exp1_by_node.csv`（`run_id` 关联）。11-29 初版曾把 `node` 加进 `summary_exp1.csv`，11-30 A 裁定"退回 `by_node.csv`"，12-01 已改。
2. **`tx_bytes` 全为 `NA`**。B 只给了实测 `bw_Bps`，没有给"60 s 内网卡发出字节增量"的原始值（B 源表写"未记录"）；按契约 3 §0"缺失只允许 `NA`"归一为 `NA`，并在 `note` 加 `#bw_measured`。**注意与契约 §2 的 `bw_Bps = tx_bytes / duration_s` 的关系**：现在的 `bw_Bps` 是实测值、不是由 `tx_bytes` 算出来的；A/24 §四 已裁定 `tx_bytes=NA` 合法，等 B 补 18 个原始增量后可回填并复算。
3. **未测列全部 `NA`**：`frame_count/frames_rx/frames_expected/loss_pct/fps/node_fps/rec_fps/time_res_ms/lat_e2e_ms/lat_e2e_err_ms/lat_pipe_ms/infer_ms/pc_cpu_pct/cpu_scope/duo_cpu_pct/npu_pct/dropped`。D8 记录 §四 已如实写了四项偏离（未测端到端、未测 PC CPU、未测丢包、β 载荷与设计不同），这里不估算。

## 三、转录时做过的归一

| 原始 | 现在 | 依据 |
|---|---|---|
| `node = milkv-a / milkv-b / nodeA / nodeB` | `milky-a / milky-b` | 契约 5 §一（`milkv` 是 ssh 密码，不是 hostname） |
| `run_id = exp1_alpha_n2_r01_a` | 原样保留 | 与契约 §2 的 `run_id` 示例兼容（`_a`/`_b` 区分两块板） |
| `ts_start/ts_end = ISO8601(+08:00)` | Unix 秒（3 位小数） | 契约 3 §0：时间一律浮点 Unix 秒 |
| `notes` 列 | 并入 `note` | 契约 §2 只有 `note`；β 组自动加 `#bridge=v1.5`；B 的中文占位标签 `#tx_bytes未记录` 剥掉、改英文 `#bw_measured` |
| `tx_bytes = 未记录 / 未留存` | `NA` | 契约 3 §0 与 §8 第 5 条：缺失只允许 `NA` |

## 四、交给别人用的时候

- **画图/报告**：用 `summary_exp1_by_group.csv`（含误差），不要自己再从 18 行里取中位数（口径会飘）。
- **报告里的 4 个数字**：1,040,964 / 2,081,240 / 431 / 856 B/s（N=2 为两节点合计），与本目录一致；F1 图注已按 A/24 §五 标明"（N=2 为两节点合计）"。
- **复算**：`clean.py` 第 12 条会核"组级汇总 = 明细复算"，回填 `tx_bytes` 后跑一遍即可。
