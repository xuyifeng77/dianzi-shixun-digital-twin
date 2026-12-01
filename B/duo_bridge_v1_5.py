#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
duo_bridge v1.5.2 —— 契约 1 v1.1 串口帧 → 契约 4 v1.0 JSON，Duo / PC 同一份脚本

=====================================================================
版本谱系（交付/答辩要引用，别删）
---------------------------------------------------------------------
  v1.1  项目早期原型（04-物联网项目/duo_bridge.py，69 行）
        有 06 报告的 P0-5 / P1-1 / P1-2 三个缺陷。
        ⚠️ A/06 按行号引用它，**不要覆盖**（契约 4 §5 禁止项 4）；本文件是另起文件名。
  v1.2  只存在于 09-B岗-视觉节点.md §五 的代码片段，未落成文件（修了上面三个缺陷）
  v1.4  v1.2 的三处修复 + B-通知 的四条要求
  v1.5  按 D 的《契约 4 三问答复 + 6 条》改 5 处：env 数值化、heartbeat 10 s、
        alarm 改 args:[lv,src]、@E 兼容 8 字段、node 白名单

  v1.5.1（2026-11-28）—— B-10 三处 + B-8 PC 宿主 + 契约 4 §1 补齐：
    ① node 白名单**主值改 milky-a…milky-d**；4 个旧别名 nodeA…nodeD 仍接受，
       归一后打 `[warn] alias`（A/19 §3.1：旧脚本不断，但落盘/上报只写 milky-*）
    ② DASH_URL 默认值 = http://192.168.5.20:8000/ingest（契约 4 §1、§5-1）
    ③ pattern_ms 只发 `80x2/400`（契约 3 §6.1 / D-01；改前是 80/120）
    ④ ① 路线（A/20）：同一脚本可在 **Windows PC** 上跑串口宿主（COM11 / 115200），
       平台判断 + `--port` / `--list-com` / `SERIAL_PORT`；鉴权白名单仍在本脚本
    ⑤ 契约 4 §1 补齐：队列上限 200（原 64）、POST 失败重试 3 次（0.2/0.5/1.0 s）、
       连续 3 帧失败置 link=dead 但继续按 10 s 心跳试探
    ⑥ alarm 只在 lv 变化时上报（契约 4 §3.2；原实现每帧都发）

  v1.5.2（2026-11-29，本版）—— 防尾随窗口判定（A/16 §D4-03、D/实验三口径）：
    ① 新增 TailGuard：开锁（@R ok=true 且下发 @L,ms）后 T=ms 内，@C 人次增量 ≥2 → 判尾随
    ② 边界：拒绝开锁不建窗；计数回退（节点重启）重置基线不判；一窗最多报一次
    ③ **tailgate 默认不上报**（TAILGATE_POST=False）：契约 4 v1.0 的 type 枚举 7 类已冻结、
       不含 tailgate，看板会 4xx → 重试 + failed 计数被污染。只打 `[TAILGATE]` 日志。
       待契约 4 升版或看板加分支后改 True。

=====================================================================
7 类帧谁发（契约 4 §3，别混）
---------------------------------------------------------------------
  env / alarm / count / door / rfid / heartbeat —— **本脚本**（UNO 串口投影）
  infer —— **capture_beta.py**（β 边缘推理，直接在板上 POST，不经串口）
  两类都打同一个 /ingest，`type` 合计 7 个值。

=====================================================================
用法
---------------------------------------------------------------------
  Duo（UNO 插板）：
      python3 duo_bridge_v1_5.py                       # 默认 milky-a
      NODE=milky-b python3 duo_bridge_v1_5.py

  PC（① 正式路线，UNO 插 PC）：
      powershell -NoProfile -ExecutionPolicy Bypass -File .\\bridge_host_pc.ps1 -Com COM11 -Node milky-a
      python duo_bridge_v1_5.py --port COM11 --node milky-a
      python duo_bridge_v1_5.py --list-com             # 先看端口

  覆盖接收端：
      --url http://192.168.5.20:8000/ingest            # 或 DASH_URL / SERVER

三项上机自测（需真 UNO）
  1) 拔 UNO → 35 s 内打印 [LINK] DEAD，脚本不退出
  2) DASH_URL 指向坏地址 → 串口照读，只有 [post] 报错（重试 3 次后计 failed）
  3) 插回 → 自动恢复
"""
import argparse
import glob
import json
import math
import os
import queue
import sys
import threading
import time
import urllib.request

BUILD = "v1.5.2"

# ---------------------------------------------------------------- 契约常量

DEFAULT_URL = "http://192.168.5.20:8000/ingest"      # 契约 4 §1 / 契约 5 §二
NODES = ("milky-a", "milky-b", "milky-c", "milky-d")  # 契约 5 §一：唯一 node_id 枚举
NODE_ALIASES = {"nodea": "milky-a", "nodeb": "milky-b",
                "nodec": "milky-c", "noded": "milky-d"}   # A/19 §3.1：只进不出

SRC_ENUM = ("NONE", "SMOKE", "FLAME", "TEMP")        # 契约 4 §3.2
PATTERN_DENY = "80x2/400"                            # 契约 3 §6.1 / D-01
LOCK_MS = 3000

# 防尾随窗口（A/16 §D4-03：窗口 T 取 @L 实参、初值 3000 ms；调参不改契约）
TAIL_WINDOW_MS  = 3000
TAIL_MIN_PASSES = 2      # 窗口内 @C 人次增量 ≥2 → TAILGATE

# 是否把 tailgate 上报给看板。
# 契约 4 v1.0（A/17）的 type 枚举 7 类已冻结到 12-04，且未包含 tailgate；
# 看板收到未知 type 会 4xx → 触发重试与 failed 计数，污染诊断数据。
# 因此默认 False：**只打日志、不上报**；待契约 4 升版（或看板加分支）后改 True。
TAILGATE_POST = False

HB_SERIAL = 10       # 往 UNO 发 @Q 的周期（链路存活探测，契约 1 §5）
HB_TIMEOUT = 35      # 这么久没回执 → 判串口链路死（契约 1 §5）
HB_JSON = 10         # 往看板发 heartbeat 的周期（契约 4 §3.7）
QUEUE_MAX = 200      # 契约 4 §1：队列上限 200 帧，满则丢最旧
RETRY_DELAYS = (0.2, 0.5, 1.0)   # 契约 4 §1：失败重试 3 次
DEAD_STREAK = 3      # 连续 3 帧失败 → link=dead


def log(msg):
    print(msg, flush=True)


def warn(msg):
    # A/19 §3.1 要求 WARN 落 stderr，便于和正常 [rx] 日志分开
    print("[warn] " + msg, file=sys.stderr, flush=True)


# ---------------------------------------------------------------- 节点名

def normalize_node(raw):
    """契约 5：主值只认 milky-a…milky-d；旧别名 nodeA…nodeD 归一 + WARN；其余退出。"""
    s = "" if raw is None else str(raw).strip()
    low = s.lower()
    if low in NODES:
        if s != low:
            warn("node=%r 非全小写，已归一为 %r（契约 5：全小写）" % (s, low))
        return low
    if low in NODE_ALIASES:
        tgt = NODE_ALIASES[low]
        warn("alias node=%r -> %r（契约 5 只认 milky-*；请改启动参数，别长期依赖别名）"
             % (s, tgt))
        return tgt
    raise SystemExit(
        "NODE=%r 不在白名单 %s（旧别名仅 nodeA…nodeD）。\n"
        "看板会丢弃未知 node 的帧（静默丢数据），所以这里直接退出。"
        % (s, " / ".join(NODES)))


# ---------------------------------------------------------------- 数值清洗

def to_num(x, kind):
    """把串口文本转成数字；缺测一律 None。

    kind: "f" → 保留 1 位小数的 float；"i" → int

    ⚠️ 固件的坑：DHT11 / DS18B20 读失败时 Arduino 打印的是 **字符串 "nan"**
       （Serial.print(NAN) 的结果），不是空、也不是 0。
       float("nan") 是合法浮点，会让整列均值变成 NaN，且 JSON 里 NaN 是非法字面量，
       所以必须在这里转成 None（契约 4 §3.1）。
    """
    if x is None:
        return None
    s = str(x).strip()
    if s == "" or s.lower() in ("nan", "na", "null", "-", "inf", "-inf", "+inf"):
        return None
    try:
        v = float(s)
    except (TypeError, ValueError):
        return None
    if math.isnan(v) or math.isinf(v):
        return None
    return round(v, 1) if kind == "f" else int(round(v))


# ---------------------------------------------------------------- 串口层

class TermiosSerial(object):
    """最小串口实现（只用标准库）。POSIX 上没有 pyserial 时用它；Windows 用不了。"""

    def __init__(self, path, baud=115200, timeout=0.2):
        import termios
        self.timeout = timeout
        self.buf = b""
        self.fd = os.open(path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        attrs = termios.tcgetattr(self.fd)
        speed = getattr(termios, "B%d" % baud)
        attrs[0] = 0
        attrs[1] = 0
        attrs[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
        attrs[3] = 0
        attrs[4] = speed
        attrs[5] = speed
        attrs[6][termios.VMIN] = 0
        attrs[6][termios.VTIME] = 0
        termios.tcsetattr(self.fd, termios.TCSANOW, attrs)
        termios.tcflush(self.fd, termios.TCIOFLUSH)

    def readline(self):
        import select
        deadline = time.time() + self.timeout
        while True:
            i = self.buf.find(b"\n")
            if i >= 0:
                line, self.buf = self.buf[:i + 1], self.buf[i + 1:]
                return line
            if time.time() > deadline:
                if self.buf:
                    line, self.buf = self.buf, b""
                    return line
                return b""
            r, _, _ = select.select([self.fd], [], [], 0.05)
            if r:
                chunk = os.read(self.fd, 512)
                if chunk:
                    self.buf += chunk

    def write(self, data):
        os.write(self.fd, data)

    def reset_input_buffer(self):
        import termios
        self.buf = b""
        termios.tcflush(self.fd, termios.TCIFLUSH)

    def close(self):
        try:
            os.close(self.fd)
        except Exception:
            pass


def list_serial_ports():
    """返回 [(device, description), ...]。Windows 靠 pyserial 枚举 COMx。"""
    out = []
    try:
        from serial.tools import list_ports
        for p in list_ports.comports():
            out.append((p.device, p.description or ""))
        return out
    except ImportError:
        pass
    if os.name == "nt":
        return out
    for pat in ("/dev/ttyACM*", "/dev/ttyUSB*"):
        out += [(p, "") for p in sorted(glob.glob(pat))]
    return out


def pick_port(preferred=None):
    """端口优先级：--port > SERIAL_PORT/COM 环境变量 > 自动探测。"""
    if preferred:
        return preferred
    envp = os.environ.get("SERIAL_PORT") or os.environ.get("COM")
    if envp:
        return envp

    if os.name == "nt":
        ports = list_serial_ports()
        if not ports:
            raise SystemExit(
                "Windows 上没枚举到串口。\n"
                "  1) 确认 UNO 用**数据线**插在 PC 上（不是充电线）\n"
                "  2) 设备管理器 → 端口(COM 和 LPT) 看有没有 CH340 (COMx)\n"
                "  3) 没装 pyserial：python -m pip install pyserial\n"
                "  4) 有端口但不想自动挑：--port COM11")
        # CH340 / Arduino / USB-SERIAL 优先，其余按名字排后面
        def score(item):
            d = (item[1] or "").lower()
            hit = ("ch340" in d or "arduino" in d or
                   "usb-serial" in d or "usb serial" in d)
            return 0 if hit else 1
        ports = sorted(ports, key=score)
        if len(ports) > 1:
            log("[com] 多个串口，取第一个：%s（其余：%s）"
                % (ports[0][0], ", ".join(p[0] for p in ports[1:])))
        log("[com] %s  %s" % ports[0])
        return ports[0][0]

    for pat in ("/dev/ttyACM*", "/dev/ttyUSB*"):   # ACM 优先：正品 UNO 是 16U2
        c = sorted(glob.glob(pat))
        if c:
            return c[0]
    raise SystemExit("未找到串口：确认是数据线、Duo 已切 host 模式\n"
                     "  lsusb\n  ls /dev/ttyACM* /dev/ttyUSB*")


def open_serial(path, baud=115200, timeout=0.2):
    try:
        import serial
    except ImportError:
        if os.name == "nt":
            raise SystemExit("Windows 上没有 pyserial（本机 POSIX 分支才用 termios）。\n"
                             "  python -m pip install pyserial")
        return TermiosSerial(path, baud, timeout), "termios(标准库)"
    return serial.Serial(path, baud, timeout=timeout), "pyserial"


# ---------------------------------------------------------------- 帧解析

class Parser(object):
    """串口行 → 契约 4 的 JSON 对象。只做投影与归一，不做网络。"""

    def __init__(self, node):
        self.node = node
        self.last_alarm_lv = None
        self.foreign = {}

    def ts(self):
        # ts = **节点本地时间**（UTC epoch）。PC 宿主模式下就是 PC 时间；
        # 契约 4 §2 说明：CSV 不用它，看板另记 ts_rx 并算 skew_s。
        return round(time.time(), 3)

    def feed(self, raw):
        """返回 dict 或 None（未知 tag / alarm 未变级 / 非 @ 行）。"""
        if not raw or not raw.startswith("@"):
            return None
        f = raw[1:].split(",")
        tag = f[0].strip()

        # ---- @E 环境帧：6 / 7 / 8 字段（8 字段时末尾多一个 rst）
        if tag == "E" and len(f) >= 6:
            ev = {"type": "env", "node": self.node, "ts": self.ts(),
                  "t":     to_num(f[1], "f"),
                  "h":     to_num(f[2], "f"),
                  "smoke": to_num(f[3], "i"),
                  "flame": to_num(f[4], "i"),
                  "light": to_num(f[5], "i")}
            if len(f) >= 7:
                ev["sound"] = to_num(f[6], "i")
            if len(f) >= 8:
                ev["rst"] = to_num(f[7], "i")
            return ev

        # ---- @A 报警帧：args:[lv, src]；只在上报等级变化时发（契约 4 §3.2）
        if tag == "A" and len(f) >= 3:
            try:
                lv = int(f[1].strip())
            except (ValueError, IndexError):
                lv = 0
            if lv not in (0, 1, 2):
                lv = 0
            src = (f[2].strip().upper() or "NONE")
            if src not in SRC_ENUM:
                src = "NONE"
            if lv == self.last_alarm_lv:
                return None
            self.last_alarm_lv = lv
            return {"type": "alarm", "node": self.node, "ts": self.ts(),
                    "args": [lv, src]}

        # ---- @C 人次：passes 是**累计值**（契约 4 §3.3，不是增量）
        if tag == "C" and len(f) >= 2:
            n = to_num(f[1], "i")
            if n is None:
                return None
            return {"type": "count", "node": self.node, "ts": self.ts(),
                    "passes": n}

        # ---- @D 门磁：只更新状态页，不进事件表（契约 4 §3.4）
        if tag == "D" and len(f) >= 2:
            v = to_num(f[1], "i")
            return {"type": "door", "node": self.node, "ts": self.ts(),
                    "open": v if v in (0, 1) else None}

        # ---- @R 刷卡：拒绝走 rfid + buzzer_level=deny（alarm 枚举里没有 RFID）
        if tag == "R" and len(f) >= 2:
            uid = f[1].strip().upper()
            return {"type": "rfid", "node": self.node, "ts": self.ts(),
                    "uid": uid, "ok": None}   # ok 由 main 拿 CARDS 判定后填

        # ---- 未知帧：只计数不报错（协议可能演进），便于现场发现不一致
        self.foreign[tag] = self.foreign.get(tag, 0) + 1
        if self.foreign[tag] == 1:
            warn("未知帧类型 %r：%s（后续同类只计数）" % (tag, raw[:60]))
        return None


# ---------------------------------------------------------------- 上报队列

class Poster(object):
    """HTTP POST + 有界队列。队列满丢最旧；失败重试 3 次；连续失败置 dead。"""

    def __init__(self, url, maxsize=QUEUE_MAX):
        self.url = url
        self.q = queue.Queue(maxsize=maxsize)
        self.lock = threading.Lock()
        self.stats = {"posted": 0, "failed": 0, "dropped": 0, "streak": 0}
        self.post_dead = False
        self.thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self.thread.start()
        return self

    def snapshot(self):
        with self.lock:
            s = dict(self.stats)
        s["link"] = "dead" if self.post_dead else "ok"
        return s

    def enqueue(self, obj):
        if self.q.full():                      # 队列满：丢最旧一帧并计数（数据完整性证据）
            try:
                self.q.get_nowait()
            except queue.Empty:
                pass
            with self.lock:
                self.stats["dropped"] += 1
        self.q.put(obj)

    def _run(self):
        while True:
            obj = self.q.get()
            try:
                self.post_with_retry(obj)
            finally:
                self.q.task_done()

    def post_with_retry(self, obj):
        body = json.dumps(obj, ensure_ascii=False).encode()
        err = None
        for attempt in range(1 + len(RETRY_DELAYS)):
            try:
                req = urllib.request.Request(
                    self.url, data=body,
                    headers={"Content-Type": "application/json"})
                urllib.request.urlopen(req, timeout=2).read()
                with self.lock:
                    self.stats["posted"] += 1
                    self.stats["streak"] = 0
                if self.post_dead:
                    self.post_dead = False
                    log("[post] 恢复（目标 %s）" % self.url)
                return True
            except Exception as e:          # 网络/HTTP 一律按失败处理
                err = e
                if attempt < len(RETRY_DELAYS):
                    time.sleep(RETRY_DELAYS[attempt])
        with self.lock:
            self.stats["failed"] += 1
            self.stats["streak"] += 1
            streak = self.stats["streak"]
            if streak >= DEAD_STREAK and not self.post_dead:
                self.post_dead = True
        log("[post] 失败（重试 %d 次后放弃）：%s" % (len(RETRY_DELAYS), err))
        if self.post_dead and streak == DEAD_STREAK:
            log("[LINK] POST DEAD 连续 %d 帧失败；不阻塞串口读，继续按 %d s 心跳试探"
                % (streak, HB_JSON))
        return False


# ---------------------------------------------------------------- 主循环

def parse_args(argv=None):
    p = argparse.ArgumentParser(
        description="duo_bridge %s —— UNO 串口 → 看板 /ingest（Duo 或 PC）" % BUILD)
    p.add_argument("--port", help="串口：COM11 / /dev/ttyACM0（缺省自动探测）")
    p.add_argument("--baud", type=int, help="波特率，缺省 115200")
    p.add_argument("--url", help="看板地址，缺省 %s" % DEFAULT_URL)
    p.add_argument("--node", help="milky-a…milky-d（旧别名 nodeA…nodeD 归一 + WARN）")
    p.add_argument("--cards", help="授权卡 UID，逗号分隔，缺省 A1B2C3D4")
    p.add_argument("--list-com", action="store_true", help="列出串口后退出")
    p.add_argument("--version", action="store_true", help="打印版本后退出")
    return p.parse_args(argv)


def parse_cards(s):
    return set(x.strip().upper() for x in (s or "").split(",") if x.strip())


class TailGuard(object):
    """防尾随窗口判定（A/16 §D4-03，规则钉在 bridge）。

    规则：一次开锁（@L,ms 且 ms>0）后 T 毫秒内，若 @C 人次增量 ≥2 → 判尾随。
    T 取 @L 的实参（不是常量），TAIL_WINDOW_MS 只是默认；≥2 是初值，实验三后调参。

    只做判定、不发蜂鸣：拒绝音由固件负责（契约 1），这里只产生一条事件。
    """

    def __init__(self, window_ms=TAIL_WINDOW_MS, min_passes=TAIL_MIN_PASSES):
        self.window_ms = window_ms
        self.min_passes = min_passes
        self.until = 0.0
        self.base = None      # 开锁瞬间的 @C 累计值
        self.uid = None
        self.fired = 0        # 累计触发次数（诊断用）

    def on_lock(self, now, uid, base_passes, lock_ms=None):
        """成功开锁时调用。base_passes 为当前已收到的最新 @C 值（未知则 None）。"""
        t = self.window_ms if lock_ms is None else int(lock_ms)
        if t <= 0:
            return
        self.until = now + t / 1000.0
        self.base = base_passes
        self.uid = uid

    def on_count(self, now, passes):
        """收到 @C 时调用；应触发则返回 delta（int），否则 None。触发后窗口关闭。"""
        if not self.until or now > self.until:
            return None
        if self.base is None:
            # 开锁时还没有 @C 基线：以本次为基线，窗口继续（避免误报）
            self.base = passes
            return None
        delta = passes - self.base
        if delta < 0:
            # 计数被清零（节点重启）：重置基线，不判
            self.base = passes
            return None
        if delta >= self.min_passes:
            self.until = 0.0      # 一个窗口只报一次
            self.base = None
            self.fired += 1
            return delta
        return None


def main(argv=None):
    args = parse_args(argv)

    if args.version:
        log("duo_bridge %s" % BUILD)
        return 0

    if args.list_com:
        ports = list_serial_ports()
        if not ports:
            log("[com] 没枚举到串口（Windows 需 python -m pip install pyserial；"
                "并确认是数据线）")
            return 2
        for dev, desc in ports:
            log("[com] %-10s %s" % (dev, desc))
        return 0

    node = normalize_node(args.node or os.environ.get("NODE") or "milky-a")
    url = (args.url or os.environ.get("DASH_URL") or
           os.environ.get("SERVER") or DEFAULT_URL)
    baud = int(args.baud or os.environ.get("BAUD") or 115200)
    cards = parse_cards(args.cards or os.environ.get("CARDS") or "A1B2C3D4")

    log("[cfg] build=%s  platform=%s" % (BUILD, sys.platform))
    log("[cfg] NODE=%s" % node)
    log("[cfg] DASH_URL=%s" % url)
    log("[cfg] BAUD=%d  HB_JSON=%ss  HB_SERIAL=%ss  queue=%d  retry=%s"
        % (baud, HB_JSON, HB_SERIAL, QUEUE_MAX, RETRY_DELAYS))
    if "192.168.5.5" in url:
        warn("DASH_URL 指向 .5（旧默认值），契约 4 §1 要求 .20")

    port = pick_port(args.port)
    log("[port] %s" % port)
    ser, backend = open_serial(port, baud)
    log("[serial] %s baud %d" % (backend, baud))

    time.sleep(2)                      # 等 UNO 复位（DTR 会拉一次复位）
    ser.reset_input_buffer()
    send(ser, "@M,0")
    send(ser, "@Q")

    poster = Poster(url).start()
    parser = Parser(node)

    # 心跳先行：启动立即发一条 boot
    poster.enqueue({"type": "heartbeat", "node": node, "ts": parser.ts(),
                    "link": "boot", "dropped": 0, "failed": 0})

    last_rx = time.time()
    guard = TailGuard()          # 防尾随窗口判定
    last_passes = None           # 最近一次 @C 累计值（开锁时作基线）
    last_hb_serial = 0.0
    last_hb_json = last_rx          # boot 已发过一条，别在下一轮立刻再发一条 ok
    serial_dead = False

    while True:
        now = time.time()

        # heartbeat：每 10 s 一条（契约 4 §3.7）
        if now - last_hb_json >= HB_JSON:
            last_hb_json = now
            st = poster.snapshot()
            link = "dead" if (serial_dead or poster.post_dead) else "ok"
            poster.enqueue({"type": "heartbeat", "node": node, "ts": parser.ts(),
                            "link": link, "dropped": st["dropped"],
                            "failed": st["failed"]})

        # 串口心跳必须早于任何 continue（v1.1 的 P1-1 就是这么错的）
        if now - last_hb_serial >= HB_SERIAL:
            last_hb_serial = now
            if now - last_rx > HB_TIMEOUT and not serial_dead:
                log("[LINK] DEAD  (%.0fs 无回执)" % (now - last_rx))
                serial_dead = True
            try:
                send(ser, "@Q")
            except Exception as e:
                log("[send] %s" % e)

        try:
            raw = ser.readline().decode("utf-8", "ignore").strip()
        except Exception as e:
            log("[serial] %s -> reconnect" % e)
            try:
                ser.close()
            except Exception:
                pass
            time.sleep(2)
            try:
                ser, backend = open_serial(port, baud)
                time.sleep(1)
                send(ser, "@M,0")
            except Exception as e2:
                log("[open] %s" % e2)
                time.sleep(3)
            continue

        if not raw:
            continue
        last_rx = now
        if serial_dead:
            serial_dead = False
            log("[LINK] OK 串口恢复")
        if not raw.startswith("@"):
            continue
        log("[rx] %s" % raw)

        ev = parser.feed(raw)
        if ev is None:
            continue

        if ev["type"] == "rfid":
            ev["ok"] = ev["uid"] in cards
            log("[RFID] %s %s" % (ev["uid"], "ALLOW" if ev["ok"] else "DENY"))
            lock_ms = LOCK_MS if ev["ok"] else 0
            send(ser, "@L,%d" % lock_ms)
            if not ev["ok"]:
                ev["buzzer_level"] = "deny"
                ev["pattern_ms"] = PATTERN_DENY
            else:
                # 开锁成功 → 开窗口；基线取最近一次 @C（未知时为 None，由 TailGuard 兜）
                guard.on_lock(now, ev["uid"], last_passes, lock_ms)

        elif ev["type"] == "count":
            last_passes = ev["passes"]

        poster.enqueue(ev)

        # 防尾随（A/16 §D4-03）：窗口内 @C 人次增量 ≥2 → 追加一条 tailgate 事件
        if ev["type"] == "count":
            delta = guard.on_count(now, ev["passes"])
            if delta is not None:
                log("[TAILGATE] 窗口 %.0f ms 内 +%d 人次（开锁卡 %s）"
                    % (guard.window_ms, delta, guard.uid))
                if TAILGATE_POST:
                    poster.enqueue({"type": "tailgate", "node": node, "ts": parser.ts(),
                                    "window_ms": guard.window_ms,
                                    "passes_delta": delta,
                                    "uid": guard.uid,
                                    "passes": ev["passes"]})
                else:
                    log("[TAILGATE] 未上报（TAILGATE_POST=False，契约 4 v1.0 未含此类）")


def send(ser, s):
    ser.write((s + "\n").encode())


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        log("\n[bye] 收到 Ctrl+C（队列/发送计数见上一条 heartbeat）")








