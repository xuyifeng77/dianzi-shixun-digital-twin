#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""loopback_serial_check.py —— 没有 UNO 也能验串口链路：com0com 虚拟串口对 + 本地上报接收器

思路：PC 上用 com0com 建一对互通的虚拟串口（例：COM7<->COM8）。
  · 本脚本把 duo_bridge_v1_5.py 挂在 COM7 上，指向**本地**假的 /ingest；
  · 脚本自己拿 COM8 当"UNO"，往里写契约 1 的帧、读 bridge 回写的 @M/@L/@Q。
这样能验：串口打开/自动探测、8 字段 @E、alarm 去重、@C/@D/@R、rfid 拒绝模板、
       JSON 形状与 nan→null、HTTP 真的发出去。

用法（先装 com0com，设备管理器里能看到一对 COMx）：
    python tools\\loopback_serial_check.py --a COM7 --b COM8
    python tools\\loopback_serial_check.py --a COM7 --b COM8 --node milky-b --keep-log

退出码 0 = 全部断言通过；1 = 有断言失败（日志里 [FAIL]）。
"""
import argparse
import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
BRIDGE = os.path.join(os.path.dirname(HERE), "duo_bridge_v1_5.py")

RECEIVED = []


class Sink(BaseHTTPRequestHandler):
    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        try:
            RECEIVED.append(json.loads(self.rfile.read(n).decode()))
        except Exception as e:
            RECEIVED.append({"__parse_error__": str(e)})
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, *a):
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", default="COM7", help="bridge 用的那头")
    ap.add_argument("--b", default="COM8", help="假装 UNO 的那头")
    ap.add_argument("--node", default="milky-a")
    ap.add_argument("--keep-log", action="store_true")
    args = ap.parse_args()

    import serial  # pyserial

    srv = HTTPServer(("127.0.0.1", 0), Sink)
    url = "http://127.0.0.1:%d/ingest" % srv.server_port
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print("[sink] %s" % url)

    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    logf = open("loopback_bridge.log", "w", encoding="utf-8")
    proc = subprocess.Popen(
        [sys.executable, BRIDGE, "--port", args.a, "--node", args.node,
         "--url", url, "--cards", "A1B2C3D4"],
        stdout=logf, stderr=subprocess.STDOUT, env=env)
    print("[bridge] pid=%d on %s" % (proc.pid, args.a))

    time.sleep(3.0)                       # bridge 里 sleep(2) 等复位

    ser = serial.Serial(args.b, 115200, timeout=0.3)
    frames = [
        "@E,24.3,55.0,1,0,320,7,0",
        "@E,nan,nan,0,0,320,7,0",
        "@A,1,SMOKE",
        "@A,1,SMOKE",          # 同级，应被去重
        "@A,2,FLAME",
        "@C,7",
        "@D,1",
        "@R,a1b2c3d4",         # 卡在白名单 → 应回 @L,3000
        "@R,deadbeef",         # 不在白名单 → 应回 @L,0 + rfid ok=false
        "@X,whatever",         # 未知帧，只计数
    ]
    got_lines = []
    for f in frames:
        ser.write((f + "\n").encode())
        print("[uno->] %s" % f)
        time.sleep(0.25)
        while ser.in_waiting:
            got_lines.append(ser.readline().decode("utf-8", "ignore").strip())

    deadline = time.time() + 10
    while time.time() < deadline and len(RECEIVED) < 8:
        time.sleep(0.2)
    while ser.in_waiting:
        got_lines.append(ser.readline().decode("utf-8", "ignore").strip())

    proc.terminate()
    try:
        proc.wait(5)
    except subprocess.TimeoutExpired:
        proc.kill()
    ser.close()
    logf.close()

    print("\n[bridge->] " + " | ".join(x for x in got_lines if x))
    print("[sink] 收到 %d 条：" % len(RECEIVED))
    for o in RECEIVED:
        print("   " + json.dumps(o, ensure_ascii=False))

    # ------------------------------------------------------------ 断言
    fails = []

    def check(name, cond, detail=""):
        print(("  [ok]   " if cond else "  [FAIL] ") + name + ("  " + detail if detail and not cond else ""))
        if not cond:
            fails.append(name)

    print("\n断言：")
    types = [o.get("type") for o in RECEIVED]
    check("env 有 2 条", types.count("env") == 2, str(types))
    check("alarm 只 2 条（同级去重）", types.count("alarm") == 2, str(types))
    check("count/door/rfid 各 1", types.count("count") == 1 and
          types.count("door") == 1 and types.count("rfid") == 2, str(types))
    check("heartbeat 存在", "heartbeat" in types, str(types))

    envs = [o for o in RECEIVED if o.get("type") == "env"]
    if len(envs) == 2:
        check("env t=24.3", envs[0].get("t") == 24.3, str(envs[0]))
        check("nan→null", envs[1].get("t") is None and envs[1].get("h") is None, str(envs[1]))
        check("rst 透传", envs[0].get("rst") == 0, str(envs[0]))

    alarms = [o for o in RECEIVED if o.get("type") == "alarm"]
    check("alarm lv 1→2", [a["args"] for a in alarms] == [[1, "SMOKE"], [2, "FLAME"]],
          str([a.get("args") for a in alarms]))

    rfs = [o for o in RECEIVED if o.get("type") == "rfid"]
    if len(rfs) == 2:
        check("rfid 白名单 ok=true", rfs[0].get("ok") is True, str(rfs[0]))
        check("rfid 拒绝带 deny 模板", rfs[1].get("ok") is False and
              rfs[1].get("buzzer_level") == "deny" and
              rfs[1].get("pattern_ms") == "80x2/400", str(rfs[1]))
    check("node 全为 %s" % args.node,
          all(o.get("node") == args.node for o in RECEIVED if "node" in o), "")

    check("bridge 回了 @L", any(x.startswith("@L") for x in got_lines), str(got_lines))
    check("bridge 回了 @M/@Q", any(x.startswith(("@M", "@Q")) for x in got_lines), str(got_lines))

    if not args.keep_log:
        pass   # 保留 log 便于排查；想删自己删
    print("\n日志：loopback_bridge.log")
    print("结果：" + ("PASS" if not fails else "FAIL (%d)" % len(fails)))
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
