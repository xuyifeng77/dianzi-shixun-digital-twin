# -*- coding: utf-8 -*-
"""图 1 · 上行带宽 vs 节点数（α / β 两条线）—— 报告 5 张图里的 ★核心图。

数据源：D/data/exp1/summary_exp1_by_group.csv（由 transcribe_exp1.py 从 B 的 D8 实测生成）
口径：带宽 = 60 s 窗口内节点网卡发出字节 ÷ 60（04 §2.1）；每组 n=3 取中位数；
      误差棒 = max − min（A 的口径）；β 组 #bridge=v1.5。
输出：D/figs/F1-带宽.png
"""
import csv
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC"]
plt.rcParams["axes.unicode_minus"] = False

HERE = os.path.dirname(os.path.abspath(__file__))
D_ROOT = os.path.dirname(HERE)
SRC = os.path.join(D_ROOT, "data", "exp1", "summary_exp1_by_group.csv")
OUT = os.path.join(D_ROOT, "figs", "F1-带宽.png")


def load():
    with open(SRC, encoding="utf-8") as f:
        return {(r["arch"], int(r["n_nodes"])): r for r in csv.DictReader(f)}


def main():
    g = load()
    labels = ["α N=1", "α N=2", "β N=1", "β N=2"]
    keys = [("alpha", 1), ("alpha", 2), ("beta", 1), ("beta", 2)]
    vals = [float(g[k]["bw_median_Bps"]) for k in keys]
    errs = [float(g[k]["bw_err_Bps"]) for k in keys]
    colors = ["#2f6fdf" if k[0] == "alpha" else "#d9822b" for k in keys]

    fig, ax = plt.subplots(figsize=(9.2, 5.6), dpi=200)
    x = range(len(labels))
    bars = ax.bar(x, vals, width=0.56, color=colors, alpha=0.92,
                  yerr=errs, capsize=7, ecolor="#333333", error_kw={"lw": 1.2})

    ax.set_yscale("log")
    ax.set_ylim(90, 9e6)
    ax.set_xticks(list(x))
    ax.set_xticklabels(labels, fontsize=12)
    ax.set_ylabel("上行带宽（B/s，对数轴）", fontsize=12)
    ax.set_xlabel("架构 × 节点数", fontsize=12)
    ax.set_title("图 1 · 上行带宽（N=2 为两节点合计）：α（视频出节点） vs β（只发人数结论）",
                 fontsize=13, pad=30)
    ax.grid(axis="y", which="both", ls=":", lw=0.7, color="#bbbbbb", alpha=0.8)
    ax.set_axisbelow(True)

    for b, v, e in zip(bars, vals, errs):
        txt = format(round(v), ",")
        ax.annotate("%s B/s\n±%d" % (txt, round(e)),
                    xy=(b.get_x() + b.get_width() / 2, v),
                    xytext=(0, 10), textcoords="offset points",
                    ha="center", va="bottom", fontsize=10.5, fontweight="bold")

    # 倍率标注（不画箭头，避免压在柱子上）
    ratio1 = vals[0] / vals[2]
    ratio2 = vals[1] / vals[3]
    ax.text(0.5, 1.012,
            "同任务下 β 比 α 少 3 个数量级：N=1 差 %.0f 倍 · N=2 差 %.0f 倍" % (ratio1, ratio2),
            transform=ax.transAxes, ha="center", va="bottom", fontsize=10.8, color="#3a4a63")

    fig.tight_layout(rect=(0, 0.075, 1, 1))
    fig.text(0.5, 0.018,
             "采集：2026-11-26 20:20–21:01（每组 3 次 × 60 s，n=3，取中位数）｜误差棒 = max − min｜β 组 #bridge=v1.5\n"
             "口径：上行带宽 = 60 s 窗口内节点网卡发出字节 ÷ 60（04 §2.1）；α = 视频出节点（VLC 拉流），β = 只发人数结论",
             fontsize=9.0, color="#555555", ha="center", va="bottom")
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    fig.savefig(OUT, bbox_inches="tight")
    print("wrote", OUT)
    for lab, v, e in zip(labels, vals, errs):
        print("  %-6s %10.0f B/s  err=%d" % (lab, v, round(e)))


if __name__ == "__main__":
    main()
