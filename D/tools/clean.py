# -*- coding: utf-8 -*-
"""clean.py —— 契约 3 §8 的 14 条数据质量校验，一条命令重跑。

用法（在 D/ 目录下，或任何地方用 --data 指过去）：

    python tools/clean.py --data data
    python tools/clean.py --data data --samples ../B/samples/ingest_2026-11-25.jsonl
    python tools/clean.py --data data --write-normalized data/clean/samples_normalized.jsonl

- 退出码 0 = 全部 PASS/WARN；1 = 至少一条 FAIL（契约 3 §8 标题："失败即报错"）。
- `--samples` 读 B 的 208 条 11-25 实测（nodeA 136 / nodeB 72），用同一张 `NODE_ALIAS`
  归一成 `milky-*`，**输出侧不出现 nodeA/nodeB**（契约 5 + 契约 3 §0）。
- 只读数据，不改原始文件；唯一会写的是 `--write-normalized` 指定的文件。

校验项与契约 3 §8 表格一一对应（编号 1–14）。
"""
from __future__ import annotations

import argparse
import csv
import glob
import hashlib
import json
import os
import sys

# ---------------------------------------------------------------- 口径常量
HB_INTERVAL_S = 2.0          # 契约 3 §2：@E 2 s 一帧，写死，不许用实测间隔反推
ARCHES = ("alpha", "beta")
N_NODES = (1, 2)
BUZZER = {"hazard": "1000/500", "caution": "150/2850", "deny": "80x2/400", "NA": "NA"}
EVENT_SRC = {"SMOKE", "FLAME", "TEMP", "HUM", "DOOR", "CARD", "HEARTBEAT"}
EVENT_KIND = {"alarm", "clear", "deny", "heartbeat"}
FORBIDDEN_COLS = ("freq_hz", "tone")            # 契约 3 §6：有源蜂鸣器没有频率量
# canonical 列集 = 契约 3 §2（27 列，**不含 `node`**；A/24 §三 裁定 node 只进
# summary_exp1_by_node.csv）。这里若把 `node` 列进来，逐行空值校验会因为"CSV 没这列"
# 把 18 行全判 FAIL —— 11-29 初版就踩过这个坑。
EXP1_COLS = [
    "run_id", "ts_start", "ts_end", "duration_s", "arch", "n_nodes", "run",
    "tx_bytes", "bw_Bps", "frame_count", "frames_rx", "frames_expected", "loss_pct",
    "fps", "node_fps", "rec_fps", "time_res_ms", "lat_e2e_ms", "lat_e2e_err_ms",
    "lat_pipe_ms", "infer_ms", "pc_cpu_pct", "cpu_scope", "duo_cpu_pct", "npu_pct",
    "dropped", "note",
]

# 明细里允许出现、但不进 canonical 的列（有则校验、无则不要求）
EXP1_OPTIONAL_COLS = ["node", "reboot_gap_s", "hardware"]

# ---------------------------------------------------------------- 节点命名（契约 5）
NODE_ALIAS = {
    "nodea": "milky-a", "nodeb": "milky-b", "nodec": "milky-c", "noded": "milky-d",
    "node_a": "milky-a", "node_b": "milky-b", "node_c": "milky-c", "node_d": "milky-d",
    "milkv-a": "milky-a", "milkv-b": "milky-b", "milkv-c": "milky-c", "milkv-d": "milky-d",
    "milkva": "milky-a", "milkvb": "milky-b", "milkvc": "milky-c", "milkvd": "milky-d",
}
KNOWN_NODES = ("milky-a", "milky-b", "milky-c", "milky-d")


def norm_node(raw):
    """旧名/错名 -> milky-*；不认识的原样返回（由调用方判 FAIL）。"""
    if raw is None:
        return None
    s = str(raw).strip().lower()
    return NODE_ALIAS.get(s, s)


# ---------------------------------------------------------------- 报告器
class Report:
    def __init__(self):
        self.rows = []      # (check_id, level, msg)

    def ok(self, cid, msg):
        self.rows.append((cid, "PASS", msg))

    def warn(self, cid, msg):
        self.rows.append((cid, "WARN", msg))

    def fail(self, cid, msg):
        self.rows.append((cid, "FAIL", msg))

    def dump(self):
        print("")
        print("=" * 78)
        print("契约 3 §8 · 14 条校验")
        print("=" * 78)
        fails = [r for r in self.rows if r[1] == "FAIL"]
        warns = [r for r in self.rows if r[1] == "WARN"]
        for cid, level, msg in self.rows:
            print("[%s] %2d · %s" % (level, cid, msg))
        print("-" * 78)
        print("FAIL %d · WARN %d · PASS %d" % (
            len(fails), len(warns), len(self.rows) - len(fails) - len(warns)))
        return 1 if fails else 0


def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def is_na(v):
    return v is None or str(v).strip() == "NA"


def as_float(v, default=None):
    try:
        return float(str(v).strip())
    except (TypeError, ValueError):
        return default


# ---------------------------------------------------------------- 1–5 行级校验
def check_rows(rep, exp1):
    if not exp1:
        rep.warn(1, "没有 summary_exp1.csv，跳过行级校验")
        return
    bad_ts = bad_dur = bad_n = bad_arch = bad_na = 0
    no_note_dur = []
    for r in exp1:
        ts0, ts1 = as_float(r.get("ts_start")), as_float(r.get("ts_end"))
        if ts0 is None or ts1 is None or ts1 < ts0:
            bad_ts += 1
        dur = as_float(r.get("duration_s"))
        if dur is None or abs(dur - 60.0) > 6.0:           # 10% of 60
            bad_dur += 1
            if not (r.get("note") or "").strip():
                no_note_dur.append(r.get("run_id"))
        if str(r.get("n_nodes", "")).strip() not in ("1", "2"):
            bad_n += 1
        if (r.get("arch") or "").strip() not in ARCHES:
            bad_arch += 1
        for c in EXP1_COLS:
            v = r.get(c)
            if v is None or str(v).strip() in ("", "-"):
                bad_na += 1
                break

    rep.ok(1, "ts_end ≥ ts_start：%d 行" % len(exp1)) if not bad_ts else \
        rep.fail(1, "%d 行时间戳倒置/缺失" % bad_ts)
    if bad_dur:
        rep.warn(2, "%d 行 duration_s 偏离 60 s 超 10%%（需 note 说明），其中无说明 %d 行：%s"
                 % (bad_dur, len(no_note_dur), ", ".join(map(str, no_note_dur[:5]))))
    else:
        rep.ok(2, "duration_s 均在 60 s ±10% 内")
    rep.ok(3, "n_nodes ∈ {1,2}：%d 行" % len(exp1)) if not bad_n else \
        rep.fail(3, "%d 行 n_nodes 不在 {1,2}" % bad_n)
    rep.ok(4, "arch ∈ {alpha,beta}：%d 行" % len(exp1)) if not bad_arch else \
        rep.fail(4, "%d 行 arch 非法" % bad_arch)
    rep.ok(5, "缺失值只用 NA（无空单元格/`-`）") if not bad_na else \
        rep.fail(5, "%d 行出现空值或 `-`（应写 NA）" % bad_na)


# ---------------------------------------------------------------- 6–10
def check_conf_bool(rep, passes):
    if not passes:
        rep.warn(6, "无 passages/passes.csv（实验二未采集），置信度范围未校验")
        rep.warn(7, "无 passes.csv，布尔字段未校验")
        return
    bad_conf = [r for r in passes if not is_na(r.get("conf")) and not (0.0 <= (as_float(r.get("conf"), -1) or -1) <= 1.0)]
    bad_bool = [r for r in passes
                if str(r.get("detected", "")).strip() not in ("0", "1", "NA")
                or str(r.get("truth_pass", "")).strip() not in ("0", "1", "NA")
                or str(r.get("merge_flag", "")).strip() not in ("0", "1", "NA")]
    rep.ok(6, "conf ∈ [0,1]：%d 行" % len(passes)) if not bad_conf else \
        rep.fail(6, "%d 行 conf 越界" % len(bad_conf))
    rep.ok(7, "detected/truth_pass/merge_flag ∈ {0,1}") if not bad_bool else \
        rep.fail(7, "%d 行布尔字段非法" % len(bad_bool))


def check_dup_run(rep, exp1):
    """run_id 唯一性。canonical 表没有 `node` 列（A/24 §三）——此时只按 run_id 判重；
    若某行带了 `node`（明细表形态），按 run_id + node 判重。"""
    seen = {}
    dup = []
    has_node = any("node" in (r or {}) and str(r.get("node") or "").strip() for r in exp1)
    for r in exp1:
        key = (r.get("run_id"), norm_node(r.get("node"))) if has_node else (r.get("run_id"),)
        if key in seen:
            dup.append(key)
        seen[key] = True
    label = "run_id + node" if has_node else "run_id"
    rep.ok(8, "%s 无重复（%d 行）" % (label, len(exp1))) if not dup else \
        rep.fail(8, "重复行 %d 组：%s" % (len(dup), dup[:3]))


def check_exp2_groups(rep, data_dir):
    """实验二必须有 1–12 全部组；缺组在汇总表标 MISSING。"""
    files = glob.glob(os.path.join(data_dir, "raw", "exp2", "**", "*.csv"), recursive=True)
    files += glob.glob(os.path.join(data_dir, "exp2", "*.csv"))
    groups = set()
    for p in files:
        rows = read_csv(p)
        for r in rows:
            g = (r.get("group_id") or "").strip()
            if g.isdigit():
                groups.add(int(g))
    missing = [g for g in range(1, 13) if g not in groups]
    if not files:
        rep.warn(9, "实验二尚未采集（无 exp2 CSV），12 组全部记 MISSING")
        _write_exp2_placeholder(data_dir, missing)
        return
    if missing:
        rep.warn(9, "实验二缺组 %s（汇总表标 MISSING）" % missing)
        _write_exp2_placeholder(data_dir, missing)
    else:
        rep.ok(9, "实验二 12 组齐全")


def _write_exp2_placeholder(data_dir, missing):
    out_dir = os.path.join(data_dir, "clean")
    os.makedirs(out_dir, exist_ok=True)
    p = os.path.join(out_dir, "summary_exp2_missing.csv")
    with open(p, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["group_id", "status"])
        for g in missing:
            w.writerow(["g%02d" % g, "MISSING"])


def check_count_consistency(rep, exp2_rows):
    if not exp2_rows:
        rep.warn(10, "无实验二组级表，计数自洽未校验")
        return
    bad = []
    for r in exp2_rows:
        tt, tp, fn = as_float(r.get("truth_total")), as_float(r.get("tp")), as_float(r.get("fn"))
        at, fp = as_float(r.get("auto_total")), as_float(r.get("fp"))
        if None in (tt, tp, fn):
            continue
        if round(tt) != round(tp + fn):
            bad.append(r.get("group_id"))
        if None not in (at, fp) and round(at) != round(tp + fp):
            bad.append(r.get("group_id"))
    rep.ok(10, "truth_total = tp+fn 且 auto_total = tp+fp") if not bad else \
        rep.warn(10, "计数不自洽的组：%s（保留原值）" % sorted(set(map(str, bad))))


# ---------------------------------------------------------------- 11 原始数据完整性
def check_raw_hash(rep, data_dir):
    manifest = os.path.join(data_dir, "raw", "MANIFEST.sha256")
    if not os.path.exists(manifest):
        rep.warn(11, "缺 raw/MANIFEST.sha256（原始数据哈希清单），本次跳过比对；"
                     "收工时由 `python tools/clean.py --manifest` 生成")
        return
    bad = []
    n = 0
    with open(manifest, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            digest, _, rel = line.partition("  ")
            p = os.path.join(data_dir, "raw", rel.strip())
            n += 1
            if not os.path.exists(p):
                bad.append(rel.strip() + "(缺失)")
                continue
            h = hashlib.sha256()
            with open(p, "rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 20), b""):
                    h.update(chunk)
            if h.hexdigest() != digest:
                bad.append(rel.strip() + "(被改写)")
    rep.ok(11, "raw/ 哈希与清单一致（%d 个文件）" % n) if not bad else \
        rep.fail(11, "raw/ 与清单不符：%s" % bad[:5])


def write_manifest(data_dir):
    raw = os.path.join(data_dir, "raw")
    lines = []
    for root, _dirs, files in os.walk(raw):
        for fn in sorted(files):
            p = os.path.join(root, fn)
            rel = os.path.relpath(p, raw).replace(os.sep, "/")
            if rel == "MANIFEST.sha256":
                continue
            h = hashlib.sha256()
            with open(p, "rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 20), b""):
                    h.update(chunk)
            lines.append("%s  %s" % (h.hexdigest(), rel))
    p = os.path.join(raw, "MANIFEST.sha256")
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + ("\n" if lines else ""))
    print("wrote %s (%d files)" % (p, len(lines)))


# ---------------------------------------------------------------- 12 汇总可复算
def check_recompute(rep, exp1, group_rows):
    if not group_rows:
        rep.warn(12, "无 summary_exp1_by_group.csv，汇总复算跳过")
        return
    by = {}
    for r in exp1:
        arch, n = (r.get("arch") or "").strip(), str(r.get("n_nodes", "")).strip()
        bw = as_float(r.get("bw_Bps"))
        if bw is None:
            continue
        by.setdefault((arch, n), {}).setdefault(str(r.get("run")), 0.0)
        by[(arch, n)][str(r.get("run"))] += bw
    bad = []
    for g in group_rows:
        key = ((g.get("arch") or "").strip(), str(g.get("n_nodes", "")).strip())
        vals = sorted(by.get(key, {}).values())
        if not vals:
            bad.append("%s/N=%s 无明细" % key)
            continue
        med = vals[len(vals) // 2] if len(vals) % 2 else (vals[len(vals) // 2 - 1] + vals[len(vals) // 2]) / 2
        got = as_float(g.get("bw_median_Bps"))
        if got is None or abs(med - got) > max(1.0, 1e-6 * med):
            bad.append("%s/N=%s 明细中位数 %.1f ≠ 汇总 %.1f" % (key[0], key[1], med, got or -1))
    rep.ok(12, "group 汇总可由明细复算") if not bad else \
        rep.fail(12, "汇总不可复算：%s" % bad)


# ---------------------------------------------------------------- 13–14 事件表
def check_events(rep, data_dir):
    files = sorted(glob.glob(os.path.join(data_dir, "raw", "events", "*.csv")))
    if not files:
        rep.warn(13, "无 raw/events/*.csv，报警字段规则未校验")
        rep.warn(14, "无事件表，事件序未校验")
        return
    bad_cols, bad_level, bad_pat, unordered = [], [], [], []
    for p in files:
        rows = read_csv(p)
        if not rows:
            continue
        cols = set(rows[0].keys())
        if cols & set(FORBIDDEN_COLS):
            bad_cols.append(os.path.basename(p))
        prev = None
        for r in rows:
            lv = (r.get("buzzer_level") or "").strip()
            pm = (r.get("pattern_ms") or "").strip()
            if lv not in BUZZER:
                bad_level.append((os.path.basename(p), lv))
            elif pm != BUZZER[lv]:
                bad_pat.append((os.path.basename(p), lv, pm))
            src = (r.get("src") or "").strip()
            if src and src not in EVENT_SRC:
                bad_level.append((os.path.basename(p), "src=" + src))
            ev = (r.get("event") or "").strip()
            if ev and ev not in EVENT_KIND:
                bad_level.append((os.path.basename(p), "event=" + ev))
            node_raw = (r.get("node_id") or "").strip()
            if node_raw and norm_node(node_raw) not in KNOWN_NODES:
                bad_level.append((os.path.basename(p), "node_id=" + node_raw))
            ts = as_float(r.get("ts"))
            if ts is not None and prev is not None and ts < prev:
                unordered.append(os.path.basename(p))
            if ts is not None:
                prev = ts
    rep.ok(13, "事件表无 freq_hz/tone；buzzer_level 与 pattern_ms 一一对应") \
        if not (bad_cols or bad_level or bad_pat) else \
        rep.fail(13, "字段非法：列=%s 等级=%s 节奏=%s" % (bad_cols[:3], bad_level[:3], bad_pat[:3]))
    rep.ok(14, "事件表 ts 单调递增") if not unordered else \
        rep.warn(14, "事件表乱序（需按 ts 重排）：%s" % sorted(set(unordered)))


# ---------------------------------------------------------------- 样本归一（契约 5）
def normalize_samples(rep, path, out_path=None):
    if not path or not os.path.exists(path):
        rep.warn(0, "未提供 --samples，跳过 208 条旧样本归一检查")
        return
    alias_hits = {}
    bad = []
    out_lines = []
    total = 0
    with open(path, encoding="utf-8") as f:
        for ln, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            total += 1
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                bad.append("L%d 不是 JSON" % ln)
                continue
            raw = obj.get("node")
            node = norm_node(raw)
            if node not in KNOWN_NODES:
                bad.append("L%d node=%r 不在四值枚举" % (ln, raw))
            if raw != node:
                alias_hits[raw] = alias_hits.get(raw, 0) + 1
            obj["node"] = node
            out_lines.append(json.dumps(obj, ensure_ascii=False))
    rep.ok(0, "样本 %d 条全部解析，node 归一后均在 %s（别名命中 %s）"
           % (total, list(KNOWN_NODES), alias_hits)) if not bad else \
        rep.fail(0, "样本异常：%s" % bad[:5])
    if out_path:
        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
        with open(out_path, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(out_lines) + "\n")
        leaked = [l for l in out_lines if "nodeA" in l or "nodeB" in l
                  or "milkv-" in l or "nodeC" in l or "nodeD" in l]
        rep.ok(0, "归一输出 %d 行，无 nodeA/nodeB/milkv-* 残留 → %s"
               % (len(out_lines), out_path)) if not leaked else \
            rep.fail(0, "归一输出仍含旧名 %d 行" % len(leaked))


# ---------------------------------------------------------------- main
def main(argv=None):
    try:                                     # Windows 控制台默认 GBK，中文会花
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="契约 3 §8 · 14 条数据质量校验")
    ap.add_argument("--data", default=os.path.join(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))), "data"), help="数据根，默认 D/data")
    ap.add_argument("--samples", default=None, help="B 的 208 条旧样本 jsonl（可选）")
    ap.add_argument("--write-normalized", default=None, help="把归一后的样本写到这个路径")
    ap.add_argument("--manifest", action="store_true", help="生成 raw/MANIFEST.sha256 后退出")
    args = ap.parse_args(argv)

    data_dir = os.path.abspath(args.data)
    if args.manifest:
        write_manifest(data_dir)
        return 0

    print("data root: %s" % data_dir)
    rep = Report()

    p_exp1 = os.path.join(data_dir, "exp1", "summary_exp1.csv")
    p_group = os.path.join(data_dir, "exp1", "summary_exp1_by_group.csv")
    exp1 = read_csv(p_exp1) if os.path.exists(p_exp1) else []
    group_rows = read_csv(p_group) if os.path.exists(p_group) else []

    if not exp1:
        rep.warn(1, "缺 %s（实验一未转录）" % p_exp1)

    check_rows(rep, exp1)
    check_dup_run(rep, exp1)

    passes = []
    for p in glob.glob(os.path.join(data_dir, "raw", "exp2", "**", "passes.csv"), recursive=True):
        passes += read_csv(p)
    check_conf_bool(rep, passes)

    check_exp2_groups(rep, data_dir)

    exp2_rows = []
    for p in glob.glob(os.path.join(data_dir, "raw", "exp2", "**", "exp2_*.csv"), recursive=True):
        exp2_rows += read_csv(p)
    check_count_consistency(rep, exp2_rows)
    check_raw_hash(rep, data_dir)
    check_recompute(rep, exp1, group_rows)
    check_events(rep, data_dir)
    normalize_samples(rep, args.samples, args.write_normalized)

    return rep.dump()


if __name__ == "__main__":
    sys.exit(main())
