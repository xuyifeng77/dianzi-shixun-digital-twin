# -*- coding: utf-8 -*-
"""把 B 的 exp1_summary.csv（milkv-* / tx_bytes 空 / bw_Bps 已实测）转录成契约 3 §2 的表。

- 节点名 milkv-a / milkv-b / nodeA / nodeB -> milky-a / milky-b（契约 5）
- 时间戳 ISO8601(+08:00) -> Unix 秒（3 位小数），契约 3 §0 要求浮点
- tx_bytes 空 -> NA（A 的指令：空着就标 NA），并写 note 标记 `#bw_measured`
- 缺测列一律 NA（未测不许估）
产出（三个文件，列集按 A/24 §三 裁定拆分）：
  D/data/exp1/summary_exp1.csv          canonical 27 列（契约 3 §2，**不含 node**）
  D/data/exp1/summary_exp1_by_node.csv  节点级：run_id/node/时间/tx_bytes/bw_Bps
  D/data/exp1/summary_exp1_by_group.csv 四组聚合（中位数 / max-min），F1 图用
"""
import csv
import os
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
D_ROOT = os.path.dirname(HERE)              # .../D
SRC = os.path.join(D_ROOT, "..", "B", "evidence", "D8", "exp1_summary.csv")
OUT_DIR = os.path.join(D_ROOT, "data", "exp1")

NODE_ALIAS = {
    "nodea": "milky-a", "nodeb": "milky-b", "nodec": "milky-c", "noded": "milky-d",
    "node_a": "milky-a", "node_b": "milky-b", "node_c": "milky-c", "node_d": "milky-d",
    "milkv-a": "milky-a", "milkv-b": "milky-b", "milkv-c": "milky-c", "milkv-d": "milky-d",
}
KNOWN_NODES = ("milky-a", "milky-b", "milky-c", "milky-d")


def norm_node(raw):
    if raw is None:
        return None
    s = str(raw).strip().lower()
    return NODE_ALIAS.get(s, s)


def iso_to_epoch(s):
    """2026-11-26T20:20:00+08:00 -> 1795614000.0"""
    return round(datetime.fromisoformat(s).timestamp(), 3)


COLS = [
    "run_id", "ts_start", "ts_end", "duration_s", "arch", "n_nodes", "run",
    "tx_bytes", "bw_Bps", "frame_count", "frames_rx", "frames_expected", "loss_pct",
    "fps", "node_fps", "rec_fps", "time_res_ms", "lat_e2e_ms", "lat_e2e_err_ms",
    "lat_pipe_ms", "infer_ms", "pc_cpu_pct", "cpu_scope", "duo_cpu_pct", "npu_pct",
    "dropped", "note",
]

BY_NODE_COLS = [
    "run_id", "node", "arch", "n_nodes", "run", "ts_start", "duration_s",
    "tx_bytes", "bw_Bps", "note",
]

NA = "NA"

# B 的源表把"没有原始字节增量"写成中文占位（`未记录` / `未留存` / `未测`）。
# 契约 3 §0 规定缺失只允许 `NA`，所以这里全部归一，并在 note 里留 `#bw_measured`。
TX_MISSING = {"", "未记录", "未留存", "未测", "-", "--", "NA", "na", "null", "None"}


def main():
    with open(SRC, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))

    out = []
    for r in rows:
        arch = r["arch"].strip()
        n_nodes = int(r["n"])
        run_no = int(r["run_id"].rsplit("r", 1)[1].split("_")[0])
        node = norm_node(r["node"])
        if node not in KNOWN_NODES:
            raise SystemExit("未知节点：%r -> %r" % (r["node"], node))
        ts_start = iso_to_epoch(r["ts_start"])
        ts_end = iso_to_epoch(r["ts_end"])
        dur = round(ts_end - ts_start, 3)
        bw = r["bw_Bps"].strip()
        tx = r["tx_bytes"].strip()

        notes = []
        if arch == "beta":
            notes.append("#bridge=v1.5")
        extra = (r.get("notes") or "").strip()
        if extra:
            # B 的中文占位标签不进 note（契约 3 §9 的标签表只收英文 # 标签）
            extra = extra.replace("#tx_bytes未记录", "").replace("#tx_bytes未留存", "").strip(" ;")
            # 首段若是场景说明（如 `VLC单路`），保留；纯标签段不重复加
            if extra:
                notes.append(extra)
        if tx in TX_MISSING:
            notes.append("#bw_measured")      # 只有实测 B/s，没有原始字节增量
        if "nodeA" in (r.get("notes") or "") or "nodeB" in (r.get("notes") or ""):
            notes.append("#alias_normalized")

        out.append({
            "run_id": r["run_id"].strip(),
            "ts_start": ts_start,
            "ts_end": ts_end,
            "duration_s": dur,
            "arch": arch,
            "n_nodes": n_nodes,
            "run": run_no,
            "node": node,
            "tx_bytes": NA if tx in TX_MISSING else tx,
            "bw_Bps": bw if bw else NA,
            # 以下全部未测 —— 按契约 3 规则 5 只写 NA，不估
            "frame_count": NA, "frames_rx": NA, "frames_expected": NA, "loss_pct": NA,
            "fps": NA, "node_fps": NA, "rec_fps": NA, "time_res_ms": NA,
            "lat_e2e_ms": NA, "lat_e2e_err_ms": NA, "lat_pipe_ms": NA, "infer_ms": NA,
            "pc_cpu_pct": NA, "cpu_scope": NA, "duo_cpu_pct": NA, "npu_pct": NA,
            "dropped": NA,
            "note": "; ".join(notes),
        })

    out.sort(key=lambda x: (x["arch"], x["n_nodes"], x["run"], x["node"]))
    os.makedirs(OUT_DIR, exist_ok=True)

    # 节点级（A/24 §三：node 不进 canonical，单独出表）
    by_node = [{k: r[k] for k in BY_NODE_COLS} for r in out]
    p3 = os.path.join(OUT_DIR, "summary_exp1_by_node.csv")
    with open(p3, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=BY_NODE_COLS)
        w.writeheader()
        w.writerows(by_node)
    print("wrote", p3, len(by_node), "rows")

    canon = [{k: r[k] for k in COLS} for r in out]
    p1 = os.path.join(OUT_DIR, "summary_exp1.csv")
    with open(p1, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        w.writeheader()
        w.writerows(canon)
    print("wrote", p1, len(canon), "rows,", len(COLS), "cols")

    # ---- 组级聚合（F1 图用）：N=2 先把同 run 的两块相加 ----
    groups = {}
    for r in out:
        key = (r["arch"], r["n_nodes"])
        groups.setdefault(key, {}).setdefault(r["run"], 0)
        groups[key][r["run"]] += float(r["bw_Bps"])

    agg_rows = []
    for (arch, n_nodes) in sorted(groups):
        vals = sorted(groups[(arch, n_nodes)].values())
        med = vals[len(vals) // 2] if len(vals) % 2 else (vals[len(vals) // 2 - 1] + vals[len(vals) // 2]) / 2
        agg_rows.append({
            "arch": arch, "n_nodes": n_nodes, "n_runs": len(vals),
            "bw_median_Bps": round(med, 1),
            "bw_min_Bps": round(vals[0], 1),
            "bw_max_Bps": round(vals[-1], 1),
            "bw_err_Bps": round(vals[-1] - vals[0], 1),   # 误差 = max − min（A 的口径）
            "runs_Bps": "|".join("%.0f" % v for v in vals),
            "tx_bytes": NA,
            "note": "#bridge=v1.5" if arch == "beta" else "#n_equals_node_count",
        })
    p2 = os.path.join(OUT_DIR, "summary_exp1_by_group.csv")
    with open(p2, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(agg_rows[0].keys()))
        w.writeheader()
        w.writerows(agg_rows)
    print("wrote", p2, len(agg_rows), "rows")
    for a in agg_rows:
        print("  %-5s N=%d  median=%.0f  err=%.0f  runs=%s" % (
            a["arch"], a["n_nodes"], a["bw_median_Bps"], a["bw_err_Bps"], a["runs_Bps"]))


if __name__ == "__main__":
    main()
