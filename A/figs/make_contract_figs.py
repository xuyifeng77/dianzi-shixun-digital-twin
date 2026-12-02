# -*- coding: utf-8 -*-
"""生成 D6 报告的两张结构图：F0 五层架构与契约咬合、F6 契约签字状态。
出处：A/21 §3.1、A/02 §3、A/17、A/15、D/契约3-签字页、C/契约-签字页
用法：python make_contract_figs.py    （输出同目录 SVG；PNG 用 Edge --headless 截）
"""
import os

OUT = os.path.dirname(os.path.abspath(__file__))
FONT = "'Microsoft YaHei','Segoe UI','Noto Sans CJK SC',sans-serif"

C_COLOR = ("#e8f0fe", "#1a73e8")   # C 硬件执行层
B_COLOR = ("#fef7e0", "#f9ab00")   # B 视觉节点
D_COLOR = ("#e6f4ea", "#1e8e3e")   # D 数据与实验
A_COLOR = ("#f3e8fd", "#8430ce")   # A 架构与协议 / 契约


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def rect(x, y, w, h, fill="#fff", stroke="#dadce0", rx=10, sw=1.6, dash=None):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" ry="{rx}" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{d}/>')


def txt(x, y, s, size=20, fill="#202124", anchor="start", weight="normal"):
    return (f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" fill="{fill}" '
            f'text-anchor="{anchor}" font-weight="{weight}">{esc(s)}</text>')


def lines(x, y, arr, size=20, lh=30, fill="#3c4043"):
    return "".join(txt(x, y + i * lh, s, size, fill) for i, s in enumerate(arr))


def arrow(x1, y1, x2, y2, dash=None, sw=2.4, color="#5f6368"):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" '
            f'stroke-width="{sw}"{d} marker-end="url(#arw)"/>')


def svg_open(w, h):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
            f'viewBox="0 0 {w} {h}">\n'
            '<defs><marker id="arw" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
            'markerHeight="7" orient="auto-start-reverse">'
            '<path d="M 0 0 L 10 5 L 0 10 z" fill="#5f6368"/></marker></defs>\n'
            f'<rect width="{w}" height="{h}" fill="#ffffff"/>\n')


# ============================================================ F0
def fig_f0():
    W, H = 1700, 1250
    x0, x1 = 60, 1140
    bw = 190
    s = [svg_open(W, H)]
    s.append(txt(60, 58, "F0 · 五层架构与契约咬合（① 定案版）", 34, "#202124", weight="bold"))
    s.append(txt(60, 94, "电子实训 ·「四目边缘」实验室数字孪生 ｜ 2026-12-02 修订 ｜ 出方：A ｜ 出处：A/02 §3、A/15、A/17、A/21 §3.1",
                 18, "#5f6368"))

    rows = [
        (120, 160, "L1", "感知层", "C 岗", C_COLOR,
         "UNO（ATmega328P）· 传感器与执行机构",
         ["感知：MQ-2 / 火焰 / 光敏 / 声音(PCF8591) / DHT11 / DS18B20（均已到货；DHT11 可读、DS18B20 间歇）",
          "门禁：RC522 刷卡 / U 型光电计数 / 干簧管门磁 / 触摸开关",
          "执行：继电器(SIL-1 断电) / 风扇 / 有源蜂鸣器 / 7 色 LED / LCD1602"],
         "契约 2 管辖：17 GPIO 全表（引脚 → 模块 → 有效电平 → 冲突）"),
        (322, 160, "L2", "桥接层", "B 岗", B_COLOR,
         "串口帧 → JSON（契约 1 → 契约 4 的投影）",
         ["① 路线实件：PC 串口宿主 bridge_host_pc.ps1 → duo_bridge_v1_5.py v1.5.2",
          "出 6 类：env/alarm/count/door/rfid/heartbeat；队列 200、重试 3 次、连败 3 帧 dead",
          "边缘支线：Duo 256M A/B + CAM-GC2083 → capture_beta.py 出 infer（板上直发）"],
         "证据：29 项单测 + com0com 13 项 + 12-01 双板/UNO 50 min 真机"),
        (524, 160, "L3", "协调层", "D 岗", D_COLOR,
         "PC · app.py v3.2 :8000 /ingest（一帧一请求，2 s 超时）",
         ["入帧：未知 type 忽略、null 显示 —；节点归一 norm_node()（旧别名只进不出）",
          "落盘：data/raw/events/<date>.csv、data/raw/env/<node>_<date>.jsonl（只增不改）",
          "存活：6 s 无新 env 判链路异常、30 s 判离线；link=dead 可提前标"],
         "契约 3 管辖：写哪张表、哪几列，由 type 决定"),
        (726, 130, "L4", "决策层", "C 岗（同板）", C_COLOR,
         "judge() 判级 + 门禁状态机（与 L1 同一块 UNO）",
         ["三级判级：烟雾 120/200、火焰 150/250、温度 ≥45 ℃ 直接 hazard；门磁不参与判级",
          "门禁 5 s 开锁；防尾随判定归 bridge（@L 窗口内 @C≥2）；LINK LOST 时继电器不动作"],
         None),
        (898, 160, "L5", "展示层", "D 岗", D_COLOR,
         "看板 v3.2 + 报告图表（口径只减不改）",
         ["看板：四区一屏 / 画面墙 / 9 套主题 / 一键启动（12-01 双板真流 8 fps、50 min）",
          "事件表 7 列 + 14 条校验（clean.py：0 FAIL / 7 PASS / 8 WARN）；报告 F1–F5 从这里出",
          "答辩 12 min 分工见 A/21 §四：A 讲架构、契约、实验结论"],
         "所有对外数字都能追到一张表 / 一份记录"),
    ]

    for (y, h, lid, name, post, color, head, body, foot) in rows:
        fill, stroke = color
        s.append(rect(x0, y, bw, h, fill, stroke, rx=12))
        s.append(txt(x0 + 16, y + 42, lid, 26, stroke, weight="bold"))
        s.append(txt(x0 + 16, y + 76, name, 22, "#202124", weight="bold"))
        s.append(txt(x0 + 16, y + 106, post, 17, "#5f6368"))
        s.append(rect(x0 + bw + 14, y, x1 - x0 - bw - 14, h, "#fbfcfe", stroke, rx=12, sw=1.4))
        s.append(txt(x0 + bw + 34, y + 34, head, 21, stroke, weight="bold"))
        s.append(lines(x0 + bw + 34, y + 68, body, 17, 28, "#3c4043"))
        if foot:
            s.append(txt(x0 + bw + 34, y + h - 14, foot, 15, "#80868b"))

    # 上行主链
    ax = 560
    s.append(arrow(ax, 280, ax, 320))
    s.append(txt(ax + 14, 306, "@E/@A/@C/@D/@R/@Q 上行（2 s 一帧）", 16, "#1a73e8"))
    s.append(arrow(ax, 482, ax, 522))
    s.append(txt(ax + 14, 508, "POST /ingest  application/json（一帧一请求、重试 3 次）", 16, "#1a73e8"))
    s.append(arrow(ax, 684, ax, 724))
    s.append(txt(ax + 14, 710, "事件行（type 映射 §6.2）", 16, "#1a73e8"))
    s.append(arrow(ax, 856, ax, 896))
    s.append(txt(ax + 14, 882, "看板时间线 / 报告图表", 16, "#1a73e8"))
    # 下行控制（L3 → L2，虚线）
    s.append(arrow(980, 320, 980, 282, dash="7 5", color="#9aa0a6"))
    s.append(txt(994, 306, "@L / @B 下行", 15, "#80868b"))
    # 同板
    s.append(f'<line x1="40" y1="280" x2="40" y2="726" stroke="#1a73e8" '
             'stroke-width="1.6" stroke-dasharray="6 6"/>')

    # 右栏：五份契约
    cx, cw = 1176, 464
    cards = [
        ("契约 1 · 串口 ASCII 帧 v1.2",
         ["「@」起始、逗号分隔、「\\n」结尾、无 CRC",
          "7 类帧 + rst 第 8 位可缺；@L 开锁 500–10000 ms",
          "坏帧拒绝、不钳位、不开锁"],
         "管辖 L1 ↔ L2 ｜ A 12-01 复核 · B 11-28 · C 起草 ｜ 缺 D"),
        ("契约 2 · 接线表 v1.0",
         ["17 GPIO：引脚 → 模块 → 有效电平 → 冲突",
          "与固件宏双向可校验",
          "UNO 独立 5V 保守落地；③ 出局，T4 不再需要"],
         "管辖 L1 内部 ｜ A 11-25 · C 起草 11-23"),
        ("契约 4 · JSON v1.0  ✅ 已冻结",
         ["7 类 type；每帧必带 node / ts；缺测一律 null",
          "env 2 s / heartbeat 10 s",
          "队列 200、重试 3 次、连败 3 帧 dead"],
         "管辖 L2 → L3 ｜ 2026-11-29 冻结（B 11-28、A 11-29、D 12-01 补笔）"),
        ("契约 3 · CSV v1.1f  ✅ 已冻结",
         ["事件表 7 列；frames_expected = duration_s / 2",
          "缺失只许 NA；ts = 看板收帧 ts_rx",
          "raw/ 只增不改，mock 不进 raw/"],
         "管辖 L3 → L5 ｜ D 11-26 · B 11-28 · A 11-29 · C/D 12-01（四岗全签）"),
        ("契约 5 · 命名/IP/MAC v1.0a",
         ["milky-a…d = .9/.10/.11/.12；PC .20:8000",
          "网关 .1、/24；node_id 只四值",
          "旧名 nodeA…nodeD 只作输入别名"],
         "管辖全局 ｜ A 11-25 · B 11-28 · D 12-01（.20 未实测）"),
    ]
    cy, ch, gap = 120, 140, 16
    for i, (title, body, foot) in enumerate(cards):
        y = cy + i * (ch + gap)
        s.append(rect(cx, y, cw, ch, "#fdfaff", "#8430ce", rx=10, sw=1.4))
        s.append(rect(cx, y, 7, ch, "#8430ce", "#8430ce", rx=3, sw=0))
        s.append(txt(cx + 22, y + 28, title, 18, "#681da8", weight="bold"))
        s.append(lines(cx + 22, y + 55, body, 14, 22, "#3c4043"))
        s.append(txt(cx + 22, y + ch - 12, foot, 13, "#80868b"))

    # 契约管辖指针（虚线，指向层间边界）
    s.append(f'<line x1="{x1 + 6}" y1="196" x2="{cx - 6}" y2="196" stroke="#8430ce" stroke-width="1.3" stroke-dasharray="4 4"/>')
    s.append(f'<line x1="{x1 + 6}" y1="604" x2="{cx - 6}" y2="604" stroke="#8430ce" stroke-width="1.3" stroke-dasharray="4 4"/>')

    # 底部：① 定案 + 图例
    s.append(rect(60, 1090, 1580, 86, "#f8f9fa", "#dadce0", rx=10))
    s.append(txt(84, 1120, "链路 ① 定案（11-26 落判、11-27 12:00 翻案口关闭；12-01 T2 实测补证）", 18, "#202124", weight="bold"))
    s.append(txt(84, 1150, "UNO D0/D1 ──USB──> PC（UNO 不占 IP、不进 node_id）；③「UNO 插 Duo」12-01 实测：host/供电/枚举全通，卡在内核未编 CONFIG_USB_SERIAL → “已验证不可用”；T5b 取消、T4 不再需要。",
                 16, "#5f6368"))

    s.append(txt(60, 1214, "图例：", 16, "#202124", weight="bold"))
    s.append(f'<line x1="118" y1="1209" x2="158" y2="1209" stroke="#5f6368" stroke-width="2.4" marker-end="url(#arw)"/>')
    s.append(txt(166, 1214, "上行数据 / 判级结果", 15, "#5f6368"))
    s.append(f'<line x1="330" y1="1209" x2="370" y2="1209" stroke="#9aa0a6" stroke-width="2.4" stroke-dasharray="7 5" marker-end="url(#arw)"/>')
    s.append(txt(378, 1214, "下行控制", 15, "#5f6368"))
    s.append(rect(480, 1200, 18, 14, "#f3e8fd", "#8430ce", rx=3, sw=1.4))
    s.append(txt(506, 1214, "契约（只冻名字 / 量纲 / 边界，不冻实现）", 15, "#5f6368"))
    s.append(txt(960, 1214, "制图：A · 2026-12-02 修订 · 数字与状态可追到 A/17、A/15、D/契约3-签字页", 15, "#80868b"))

    s.append("</svg>")
    return "".join(s)


# ============================================================ F6
def fig_f6():
    W, H = 1560, 900
    s = [svg_open(W, H)]
    s.append(txt(60, 58, "F6 · 五份契约的签字状态（一页看全）", 34, "#202124", weight="bold"))
    s.append(txt(60, 94, "电子实训 ·「四目边缘」｜ 2026-12-02 修订 ｜ 出处：C/契约-签字页、D/契约3-签字页、A/17 §9、A/15 §八",
                 18, "#5f6368"))

    left, top = 60, 130
    col_w = [390, 250, 230, 230, 300]
    col_x = [left]
    for w in col_w[:-1]:
        col_x.append(col_x[-1] + w)
    head_h = 56
    head = ["契约（签字页）", "A 架构与协议", "B 视觉节点", "C 硬件执行层", "D 数据与实验"]

    s.append(rect(left, top, sum(col_w), head_h, "#f1f3f4", "#dadce0", rx=8, sw=1.2))
    for i, h in enumerate(head):
        s.append(txt(col_x[i] + 16, top + 36, h, 19, "#202124", weight="bold"))

    rows = [
        ("契约 1+2 · v1.2 / v1.0", "C/契约-签字页", [
            ("✅", "12-01 复核", "ok"),
            ("✅", "11-28", "ok"),
            ("✅", "起草 11-23", "ok"),
            ("⏳", "未签", "wait")]),
        ("契约 3 · CSV v1.1f", "D/契约3-签字页", [
            ("✅", "11-29 重签", "ok"),
            ("✅", "11-28", "ok"),
            ("✅", "12-01", "ok"),
            ("✅", "出方 12-01", "ok")]),
        ("契约 4 · JSON v1.0", "A/17 §9 ｜ 已冻结", [
            ("✅", "11-29 冻结", "ok"),
            ("✅", "11-28", "ok"),
            ("—", "无此岗", "na"),
            ("✅", "补笔 12-01", "ok")]),
        ("契约 5 · 命名 v1.0a", "A/15 §八", [
            ("✅", "11-25", "ok"),
            ("✅", "11-28", "ok"),
            ("—", "扩展位", "na"),
            ("✅", "12-01 签", "ok")]),
    ]

    rh, gap = 96, 14
    for r, (name, src, cells) in enumerate(rows):
        y = top + head_h + 16 + r * (rh + gap)
        s.append(rect(left, y, sum(col_w), rh, "#fbfcfe", "#dadce0", rx=8, sw=1.2))
        s.append(txt(col_x[0] + 16, y + 40, name, 20, "#202124", weight="bold"))
        s.append(txt(col_x[0] + 16, y + 68, src, 15, "#80868b"))
        for c, (mark, date, kind) in enumerate(cells):
            cx, cw = col_x[c + 1], col_w[c + 1]
            if kind == "ok":
                fill, stroke, fcol, wt = "#e6f4ea", "#1e8e3e", "#137333", "bold"
            elif kind == "wait":
                fill, stroke, fcol, wt = "#fef7e0", "#f9ab00", "#b06000", "bold"
            else:
                fill, stroke, fcol, wt = "#f1f3f4", "#dadce0", "#9aa0a6", "normal"
            s.append(rect(cx + 12, y + 20, cw - 24, 56, fill, stroke, rx=8, sw=1.2))
            s.append(txt(cx + 30, y + 58, mark, 24, fcol))
            s.append(txt(cx + 64, y + 56, date, 16, fcol, weight=wt))

    sy = top + head_h + 16 + 4 * (rh + gap) + 10
    s.append(rect(left, sy, sum(col_w), 168, "#ffffff", "#8430ce", rx=10, sw=1.6))
    s.append(txt(left + 24, sy + 36, "应签 14 格 · 已签 13 格 · 未落笔 1 格", 22, "#681da8", weight="bold"))
    s.append(txt(left + 24, sy + 68, "未落笔 1 格：契约 1+2 的 D 行（`C/契约-签字页` 摘要页仍写 v1.1，D 未签）",
                 16, "#3c4043"))
    s.append(txt(left + 24, sy + 96, "契约 3/4/5 的 D 行均 12-01 落字；契约 1 v1.2 已由 A 12-01 复核；契约 5 的 `.20` 按“未实测”落字，不影响签字。",
                 16, "#3c4043"))
    s.append(txt(left + 24, sy + 124, "“—”= 该岗在本契约无职责（契约 4 是 B↔D；契约 5 的 C/D 是扩展位 .11/.12）。",
                 16, "#80868b"))
    s.append(txt(left + 24, sy + 150, "签字规则：未签 = 仍可改；签了再改走五步（谁提 → 写清影响 → A 判 → 升版本重签 → 同步文件）。",
                 16, "#80868b"))

    s.append(txt(60, H - 22, "✅ 已签　⏳ 未签　— 无职责 ｜ 冻结只冻名字·量纲·边界，实现不冻（bridge 从 v1.5 到 v1.5.2 不需任何人签字）",
                 15, "#80868b"))
    s.append("</svg>")
    return "".join(s)


if __name__ == "__main__":
    for fn, content in (("F0-五层架构与契约咬合.svg", fig_f0()), ("F6-契约签字状态.svg", fig_f6())):
        p = os.path.join(OUT, fn)
        with open(p, "w", encoding="utf-8") as f:
            f.write(content)
        print("written", p, len(content))



