# D · 交接卡（12-01 二更 · 补齐 D-8…D-15，D-14/D-16 先填可实测部分）

**在做什么**：按 `共享/17 §七`（D-8…D-16）与 `A/24` 六条裁定清缺口。12-01 已完成 D-8/D-9/D-10/D-11/D-12/D-13/D-15；D-14 已首次填写（软件侧部分）、D-16 已出第 6/7 章初稿。

**做到哪**（都可验证）：
- **三处签字**：`D/契约3-签字页.md` D 行 12-01（并把契约 3 文内 §10 表同一格补齐）、`A/17 §9` D 行 12-01、`A/15 §八` D 行 12-01（PC IP 按"未实测"落字 + 开发机 `10.27.220.115/18` 不在 `192.168.5.0/24`）。**契约 3 四岗齐**：A 11-29、B 11-28、C 12-01、D 12-01。
- **D-14 `共享/18` 首次填写（v1.1）**：§1 快照 14 项全填（固件 v1.2 / bridge v1.5.2 / 串口未接 / 门磁 RC522 舵机未接 / DHT11 未到货）；§2 七类帧标"未测（无 UNO）"、`@Q` 20 次留空并写明不许用 `ts_rx−ts_node` 顶；§3 八条用**构造帧**自检全过（`nodeA→milky-a` + stderr `[warn] alias`、未知节点按原名落盘 + `[warn] unknown node`、`80/120` 纠正为 `80x2/400` 且 `pattern_warn=1`、`ts_rx−ts_node=0.017 s`）；§4 前三项**停喂帧**实测（6 s 阈值落在 (5.80, 6.21] s、30 s 落在 (29.81, 30.22] s、补帧 0.5 s 内回 `ok`），第 4/5 项未测；§5 记 4 条异常；§6 D 落字 12-01。
- **`app.py` 补契约 4 第 7 类**：`infer` 原来落 `unknown type`，已加分支只存 `n.infer`、事件表不落行；复测 `{"ok":true,"stored":true}`、事件表不增行。
- **D-16 报告初稿**：`D/报告-第6-7章-初稿-2026-12-01.md`（v0.1）——§6 全章（三页/落盘三目录/事件映射/14 条校验）、§7.1 真数据 + 三条结论（β 少 **2415/2431** 倍、单节点带宽与 N 无关、β 实测 431 B/s 比估算 67.5 高 **6.4 倍**）、§7.2/§7.3 方法+表框架、§7.5 三图标"未取得"、附录 A 四条复算命令 + 附录 B 契约索引。
- **其余同上一版**：exp1 拆 canonical 27 列 + `by_node`（18 行）+ `by_group`（四组中位数 1,040,964 / 2,081,240 / 431 / 856）；F1 标题按 A/24 §五；`figs/F` 删除、`figures/` 并入 `figs/`；`D/04` L39 旧话改"已核"；`clean.py` 修 `EXP1_COLS` 含 `node` 的 bug → **FAIL 0 / PASS 7 / WARN 8**，带 `--samples` **PASS 9 / WARN 7**。

**下一步命令**：
```bash
cd D && python tools/clean.py                     # 期望 FAIL 0
python tools/clean.py --samples ../B/samples/ingest_2026-11-25.jsonl --write-normalized data/clean/samples_normalized.jsonl
python tools/transcribe_exp1.py && python tools/make_f1.py
python app.py --mock                              # 写 data/mock/，不碰 raw
```

**卡在哪**：
1. **B**：六类真样本（`B/samples` 208 条**全是 `infer`**，env/alarm/count/door/rfid/heartbeat 一条没有）→ 联调 §2 填不了；18 个 `tx_bytes` 原始增量（现全 `NA`）；`tailgate` 上报保持默认关。
2. **C**：UNO 到机 + 串口（`serial_rtt.py` 跑 20 次 `@Q`）→ 报告"链路时延"才能出数。
3. **A**：`A/15` PC IP 仍计划值，看板机接实验室网段当天实测后升 v0.2 同步六处；`figures/` 并入 `figs/` 我按"不升版"处理。

**没做的**：D-14 的真链路部分（§2 七类帧、§4 第 4/5 项）、F2/F3/F5 三张图（依赖 CPU/时延/断链时延补测）、实验二/三数据。
