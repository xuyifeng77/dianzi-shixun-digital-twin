#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rtt_pc.py —— T5a：@Q 往返延迟，Windows / pyserial 版（原 serial_rtt.py 是 termios 版，PC 上跑不了）

T5a 口径（共享/17 待交清单 B-5）：UNO 插 PC 的 COM11，**连发 20 次 @Q**，报 min / median / max。

用法：
    python tools\\rtt_pc.py                 # 自动挑口（优先 CH340/Arduino）
    python tools\\rtt_pc.py COM11           # 指定口
    python tools\\rtt_pc.py COM11 20        # 指定次数
    python tools\\rtt_pc.py COM11 20 --raw  # 逐次打印每笔往返
    python tools\\rtt_pc.py COM11 20 --json # 机读输出（贴到报告表格里）

判读：
    · 中位数 ≤ 50 ms → 串口链路正常（115200 下一行 30 B 理论上 <5 ms，主要开销在固件 2 s 循环）
      ⚠️ 若固件是"每 2 s 才回一次 @Q"，单次往返会被量化到 ~2 s，此时应看**多次采样后的最小间隔**
         并说明这是固件节奏而非链路延迟（B-4/B-5 的实测结论要写清这一点，别当成串口慢）
    · 出现 timeout → 数一下丢包率，>10% 说明线/驱动/波特率有问题

退出码：0 正常；2 串口打不开；3 全部超时。
"""
import argparse
import os
import statistics
import sys
import time


def pick_port(explicit):
    if explicit:
        return explicit
    envp = os.environ.get("SERIAL_PORT") or os.environ.get("COM")
    if envp:
        return envp
    from serial.tools import list_ports
    ports = list(list_ports.comports())
    if not ports:
        print("没枚举到串口。装 pyserial：python -m pip install pyserial", file=sys.stderr)
        sys.exit(2)

    def score(p):
        d = (p.description or "").lower()
        return 0 if any(k in d for k in ("ch340", "arduino", "usb-serial")) else 1
    ports.sort(key=score)
    if len(ports) > 1:
        print("[com] 多个串口，取 %s（其余 %s）"
              % (ports[0].device, ", ".join(p.device for p in ports[1:])))
    return ports[0].device


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("port", nargs="?", help="COM11 / /dev/ttyACM0；缺省自动探测")
    ap.add_argument("n", nargs="?", type=int, default=20, help="次数，缺省 20")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--timeout", type=float, default=3.0, help="单次等待秒数，缺省 3")
    ap.add_argument("--raw", action="store_true", help="逐次打印")
    ap.add_argument("--json", action="store_true", help="机读输出")
    args = ap.parse_args()

    try:
        import serial
    except ImportError:
        print("缺 pyserial：python -m pip install pyserial", file=sys.stderr)
        return 2

    port = pick_port(args.port)
    try:
        ser = serial.Serial(port, args.baud, timeout=args.timeout)
    except Exception as e:
        print("打开 %s 失败：%s" % (port, e), file=sys.stderr)
        return 2

    ser.reset_input_buffer()
    time.sleep(0.3)          # 别把上次的残留当回执
    ser.reset_input_buffer()

    rtts, timeouts = [], 0
    try:
        for i in range(1, args.n + 1):
            ser.reset_input_buffer()
            t0 = time.perf_counter()
            ser.write(b"@Q\n")
            line = ser.readline()
            dt = (time.perf_counter() - t0) * 1000.0
            if not line:
                timeouts += 1
                if args.raw:
                    print("  #%02d  timeout" % i)
                continue
            rtts.append(dt)
            if args.raw:
                print("  #%02d  %7.1f ms   <- %s"
                      % (i, dt, line.decode("utf-8", "ignore").strip()[:40]))
    finally:
        ser.close()

    if not rtts:
        print("全部超时（%d 次）。查：线是数据线？波特率 115200？固件在跑？" % timeouts, file=sys.stderr)
        return 3

    lo, med, hi = min(rtts), statistics.median(rtts), max(rtts)
    mean = statistics.fmean(rtts)
    loss = 100.0 * timeouts / (len(rtts) + timeouts)

    if args.json:
        import json
        print(json.dumps({"port": port, "baud": args.baud, "n": args.n,
                          "ok": len(rtts), "timeout": timeouts,
                          "loss_pct": round(loss, 1),
                          "min_ms": round(lo, 1), "median_ms": round(med, 1),
                          "max_ms": round(hi, 1), "mean_ms": round(mean, 1)},
                         ensure_ascii=False))
        return 0

    print("")
    print("T5a @Q 往返（%s @ %d，%d 次，成功 %d / 超时 %d，丢 %.1f%%）"
          % (port, args.baud, args.n, len(rtts), timeouts, loss))
    print("  min    %.1f ms" % lo)
    print("  median %.1f ms" % med)
    print("  max    %.1f ms" % hi)
    print("  mean   %.1f ms" % mean)
    if med > 1500:
        print("  提示：中位数接近 2 s → 固件是 2 s 周期才回 @Q，这是**固件节奏**，不是串口慢；"
              "报告里按'最小间隔'说明。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
