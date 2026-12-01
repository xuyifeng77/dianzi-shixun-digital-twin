#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""PC 看板服务（D 岗 · D3 验收物）

收 Duo 桥接的 POST /ingest，提供三个页面：节点状态 / 实时曲线 / 报警时间线。

零依赖：只用 Python 标准库（3.8+），不需要 pip install，也不连 CDN。
监听必须 0.0.0.0:8000 —— 板子从网段推过来，写 127.0.0.1 本地 curl 通、板子收不到。

用法（两个窗口，A 的复核意见第 5 条）：
    窗口1  python app.py --port 8000        # 数据根默认 D/data（app.py 就在 D 根，无 dashboard/ 子目录）
    窗口2  python mock_feed.py              # 独立造数，POST 到 127.0.0.1:8000
    或一步  python app.py --mock            # 内置假数据，落盘到 data/mock/（不污染 raw/）

落盘：
    data/raw/events/<YYYYMMDD>.csv          事件表（7 列，按 ts 升序）
    data/raw/env/<node>_<YYYYMMDD>.jsonl    环境帧原始 JSON，一行一帧，只增不改
    data/mock/...                           假数据（--mock 或 mock_feed.py 默认都写这里）

接口：
    GET  /                  看板（四区：节点 / 画面 / 告警 / 指标；?zoom= / ?pane= 可深链）
    GET  /api/state         当前快照 JSON（页面每 1 s 拉一次）
    GET  /api/cameras       画面墙登记与连通状态（页面每 2 s 拉一次）
    GET  /api/health        {"ok": true, "version": …}
    POST /ingest            收帧：JSON（bridge 格式）或裸 ASCII 帧（@E,...）
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
from collections import deque
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

try:  # Windows 控制台默认 cp936，避免中文/符号打印时崩
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = HERE                                      # D/（app.py 就在 D 根；旧 dashboard/ 子目录已废）
DEFAULT_DATA = os.path.join(ROOT, "data")
DASH_VERSION = "v3.1-2026-12-01"                 # v3.1：B 复测三处修复（udp/stderr 排空/看门狗）

# ---- 契约 3 v1.1f §1.1：节奏与超时（唯一权威，别改成分数）----
HB_INTERVAL = 2.0        # @E 2 s / 帧
WARN_S = 6.0             # 6 s 无新 @E = 链路异常（3 帧）
OFFLINE_S = 30.0         # 30 s = 离线
WINDOW_S = 300.0         # 曲线保留 5 min
MOCK_MODE = False        # --mock 时置 True，仅用于页面标注“假数据”
SAVE_INFER = False       # --save-infer 时才把 infer 帧落盘（契约 4 §2 默认只暂存内存）

# ---- 契约 3 §6.1 三级语义（D3 默认口径，见契约 3 §6.2 注）----
LEVELS = {
    2: ("hazard", "危险", "1000/500"),
    1: ("caution", "注意", "150/2850"),
    0: ("", "正常", ""),
}
DENY_LEVEL = ("deny", "拒绝", "80x2/400")

# ---- 节点命名（契约 5，A 11-24 网络决策）----
# hostname 是 milky-a … milky-d（m-i-l-k-y）；milkv 是 ssh 密码，板子型号叫 Milk-V。
NODE_IPS = {
    "milky-a": "192.168.5.9",
    "milky-b": "192.168.5.10",
    "milky-c": "192.168.5.11",   # 扩展位
    "milky-d": "192.168.5.12",   # 扩展位
}
IP_NODES = {v: k for k, v in NODE_IPS.items()}

# ---- 摄像头登记（看板画面墙用；与 /ingest 解耦）----
# 视频走独立通道（RTSP/HLS），后端只负责告诉前端“有哪几路、属于谁、通道地址”。
# state 语义：live=已连通（3 s 内有帧）；pending=已配源但还没拿到帧；offline=未配源/节点未上报。
# ⚠ 地址口径（B 12-01 夜实测）：下面只是“登记展示”，不会自动拉流；真正生效的是
#    --camera / D/cameras.json / CAM_01_URL。宿舍设计稿是 8554/cam1；实际板子是
#    554 端口、路径 /h264，一板只有一路（B 验证：192.168.5.9 / 192.168.5.10）。
#    其余两路地址待实测，先留空，避免页面把“设计稿地址”当成真源。
CAMERAS = [
    {"id": "CAM-01", "node": "milky-a", "label": "门口", "rtsp": "rtsp://192.168.5.9/h264"},
    {"id": "CAM-02", "node": "milky-a", "label": "走廊", "rtsp": ""},
    {"id": "CAM-03", "node": "milky-b", "label": "工位", "rtsp": "rtsp://192.168.5.10/h264"},
    {"id": "CAM-04", "node": "milky-b", "label": "门口", "rtsp": ""},
]
CAMERA_LIVE_FPS = {}          # 由 MjpegHub 回写 {"CAM-01": 8.0}，页面只读

# ---- 画面通道：把“板子上的流”翻成浏览器能直接显示的东西 ----
# 浏览器不会播 RTSP，所以这里做一层极薄的转封装：ffmpeg 把 rtsp/http/摄像头
# 转成 MJPEG，由本进程按 multipart/x-mixed-replace 直接推给 <img>，前端不用任何播放器。
# 配置优先级：--camera CAM-01=<url>  >  D/cameras.json  >  CAM_01_URL 环境变量。
# （CAMERAS[*].rtsp 只用于页面展示，不参与拉流——否则没接流的环境会挂死一个 <img>。）
CAMERA_URLS = {}              # {"CAM-01": "rtsp://…"}，运行时填
STREAM_MAX_CLIENTS = 4        # 每路最多同时几个 <img>（超了复用同一路 ffmpeg，不会多拉流）
STREAM_FPS = 8                # 转 MJPEG 的帧率（看板用途，8 帧够，省板子 CPU）
STREAM_WIDTH = 960            # 转码宽度；板子 640×480 时保持原样更省
CONNECT_GRACE_S = 3.0         # 3 s 内收到过帧才算“连通”（8 fps 下约 24 帧，容忍一次抖动）
STREAM_TIMEOUT_US = 5000000   # RTSP socket I/O 超时 5 s（微秒），B 12-01 实测口径
RTSP_TRANSPORT = "udp"        # B 12-01：tcp 会打崩 Duo 的 sample_vi_fd（甚至停数据上报），默认 udp
STREAM_STALL_S = 8.0          # 已有首帧后 8 s 没新帧 → 看门狗重拉（起流最初 10–15 s 缓冲不算）
STREAM_ERR_TAIL = 20          # stderr 只保留最后 20 行，供 /api/cameras 与日志

FFMPEG_CANDIDATES = [
    os.environ.get("FFMPEG_BIN") or "",
    os.path.join(ROOT, "tools", "ffmpeg.exe"),
    r"C:\Users\rkqtt\Documents\deepseek-harness\default-workspace\work\ffmpeg\imageio_ffmpeg\binaries\ffmpeg-win-x86_64-v9.0.2.exe",
]


def find_ffmpeg():
    for p in FFMPEG_CANDIDATES:
        if p and os.path.isfile(p):
            return p
    from shutil import which
    return which("ffmpeg") or ""


def ffmpeg_major(ffmpeg):
    """探测 ffmpeg 主版本；失败返回 0（按 ≥6 处理，即用新选项名）。

    B 12-01：ffmpeg 6.0 起 RTSP 的 -stimeout 废弃，7.x/9.x 直接删掉，
    会报 `Unrecognized option 'stimeout'`。新名字是 -timeout（单位微秒），
    只有 ≤5.x 的老机器才需要退回 -stimeout。
    """
    try:
        out = subprocess.run([ffmpeg, "-version"], stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, timeout=8).stdout
    except Exception:
        return 0
    m = re.search(r"ffmpeg version\s+n?(\d+)", out.decode("utf-8", "replace"))
    return int(m.group(1)) if m else 0


def load_camera_urls():
    """读 D/cameras.json（可选）与环境变量，决定每路画面的源地址。"""
    cfg = {}
    path = os.path.join(ROOT, "cameras.json")
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                for k, v in data.items():
                    if isinstance(v, str):
                        cfg[k] = v
                    elif isinstance(v, dict) and v.get("url"):
                        cfg[k] = v["url"]
        except Exception as e:
            print("[warn] cameras.json 解析失败：%s" % e, file=sys.stderr)
    for c in CAMERAS:
        env = os.environ.get(c["id"].replace("-", "_") + "_URL")
        if env:
            cfg[c["id"]] = env
        # 注意：CAMERAS 里的 rtsp 只是“登记的默认地址”，不自动启用——
        # 板子没开流时若自动当 live，页面会挂一个永远加载不出来的 <img>。
    return cfg

# 旧名只作“输入别名”，落盘/展示一律用 milky-*（契约 3 §6 注）
NODE_ALIAS = {
    "nodea": "milky-a", "nodeb": "milky-b", "nodec": "milky-c", "noded": "milky-d",
    "node_a": "milky-a", "node_b": "milky-b", "node_c": "milky-c", "node_d": "milky-d",
}


def norm_node(raw):
    """把输入里的节点名归一成 milky-*；不认识的原样返回（不静默丢）。"""
    s = str(raw or "").strip()
    if not s:
        return ""
    return NODE_ALIAS.get(s.lower(), s)

SRC_TEXT = {
    "SMOKE": "烟雾", "FLAME": "火焰", "TEMP": "温度",
    "HUM": "湿度", "DOOR": "门磁", "CARD": "刷卡", "HEARTBEAT": "心跳",
}
EVENT_TEXT = {"alarm": "报警", "clear": "解除", "deny": "拒绝", "heartbeat": "心跳"}

EVENT_COLS = ["ts", "node_id", "src", "event", "buzzer_level", "pattern_ms", "note"]


def num(v):
    """契约 3 §0：缺失只允许 NA。

    除空串 / None / NA / - 之外，**"nan" / "inf" 也必须当缺失**：
    固件 DHT11/DS18B20 读失败时 Arduino 打印的是字符串 "nan"，float("nan") 是合法浮点，
    会污染整列均值，且 JSON 里 NaN 是非法字面量。bridge v1.5 已转 null，这里再兜一层。
    """
    if v is None:
        return None
    if isinstance(v, (int, float)):
        if v != v or v in (float("inf"), float("-inf")):
            return None
        return float(v)
    s = str(v).strip()
    if s == "" or s.upper() in ("NA", "NULL", "NAN", "NONE", "-", "INF", "-INF"):
        return None
    try:
        x = float(s)
    except ValueError:
        return None
    if x != x or x in (float("inf"), float("-inf")):
        return None
    return x


def fmt_ts(ts):
    return datetime.fromtimestamp(ts).strftime("%H:%M:%S")


class Node:
    def __init__(self, name):
        self.name = name
        self.ip = NODE_IPS.get(name, "")
        self.last_seen = 0.0
        self.first_seen = None
        self.lv = 0
        self.src = "NONE"
        self.last_alarm_src = "NONE"
        self.door = None
        self.door_ts = 0.0
        self.count_prev = 0
        self.count = 0
        self.count_seen = False              # 从未收到 @C 时，页面显示 "—"，不是 0
        self.reboots = 0
        self.rst = 0
        self.frames_rx = 0
        self.series = deque(maxlen=400)      # (ts, t, h, smoke, flame, light, sound)
        self.link = deque(maxlen=400)        # (ts, lat_ms, bw_Bps, cpu_pct)
        # bridge v1.5 新字段：节点时间、自报链路状态、队列丢弃/失败计数
        self.ts_node = None                  # bridge 的 ts（节点 ntpd UTC epoch），仅诊断
        self.skew = None                     # ts（PC 收到）− ts_node，秒
        self.link_state = None               # boot / ok / dead（bridge 自报）
        self.hb_dropped = 0                  # bridge 上报队列丢弃帧数
        self.hb_failed = 0                   # bridge POST 失败次数
        self.pattern_warn = 0                # 上报 pattern_ms 与契约不一致的次数
        self.infer = None                    # 契约 4 §2 第 7 类 infer：只暂存，不落事件表
        self.infer_series = deque(maxlen=300)  # (ts, count) 内存序列，给页面画人数曲线

    def seen(self, ts):
        if self.first_seen is None:
            self.first_seen = ts
        self.last_seen = max(self.last_seen, ts)

    def status(self, now):
        if not self.last_seen:
            return "off", None
        age = max(0.0, now - self.last_seen)
        # bridge 自报链路死（串口断）时，即使心跳还在也标"异常"，别让页面显示绿的
        if self.link_state == "dead" and age <= OFFLINE_S:
            return "warn", age
        if age <= WARN_S:
            return "ok", age
        if age <= OFFLINE_S:
            return "warn", age
        return "off", age

    def integrity(self, now):
        """数据完整性 = 收到帧数 / 期望帧数（expected 按 2 s 一帧推算）。"""
        if not self.first_seen:
            return None
        span = max(0.0, min(now, self.last_seen) - self.first_seen)
        expected = span / HB_INTERVAL + 1
        if expected <= 0:
            return None
        return max(0.0, min(1.0, self.frames_rx / expected))


class MjpegHub:
    """每路画面一个 ffmpeg 子进程，把输出（multipart JPEG）广播给所有 <img>。

    - 只在有人看的时候才拉流（没人看就退出，板子不白跑）；
    - 同一路多个客户端共享一个 ffmpeg，不会把单板的 RTSP 会话打满；
    - ffmpeg 输出本身就是 `--frame` 分隔的 multipart，这里原样透传，
      所以不需要解码 JPEG、也不占 CPU。
    """

    BOUNDARY = b"frame"

    def __init__(self, ffmpeg, transport="udp"):
        self.ffmpeg = ffmpeg
        self.major = ffmpeg_major(ffmpeg)
        self.transport = transport if transport in ("udp", "tcp") else "udp"
        self.lock = threading.Lock()
        self.procs = {}        # cam_id -> {"proc":Popen, "clients":[queue], "fps":.., "last_frame":..}
        self.seq = {}          # cam_id -> 最近一帧的序号（用于 /api/cameras 的 fps/ts）
        self.recent = {}       # cam_id -> 最近一次被看门狗/异常停掉的原因

    # ---- 供 /api/cameras 读 ----
    def info(self, cam_id):
        """connected 的判定：进程还活着 **且** CONNECT_GRACE_S 内真的收到过帧。

        以前只看“配了 URL 就算 live”，ffmpeg 已因参数/网络报错退出，页面仍显示
        在线并挂着一个永远转圈的黑框；现在“配了源但没帧”一律 pending。
        """
        now = time.time()
        with self.lock:
            st = self.procs.get(cam_id)
            if not st:
                return {"streaming": False, "connected": False, "fps": 0.0,
                        "clients": 0, "frame_age": None,
                        "error": self.recent.get(cam_id, "")}
            streaming = st["proc"].poll() is None
            last = st.get("last_frame") or 0.0
            age = (now - last) if last else None
            return {"streaming": streaming,
                    "connected": bool(streaming and age is not None and age <= CONNECT_GRACE_S),
                    "fps": round(st.get("fps", 0.0), 1),
                    "clients": len(st["clients"]),
                    "frame_age": None if age is None else round(age, 1),
                    "error": st.get("error", "")}

    def stop(self, cam_id):
        with self.lock:
            st = self.procs.pop(cam_id, None)
            if st:
                st["closing"] = True
                if st.get("error"):
                    self.recent[cam_id] = st["error"]
        if st:
            try:
                st["proc"].kill()
            except Exception:
                pass

    def stop_all(self):
        for cid in list(self.procs):
            self.stop(cid)

    def _cmd(self, url):
        ff = [self.ffmpeg, "-hide_banner", "-loglevel", "error"]
        if url.lower().startswith("rtsp://"):
            # B 12-01：ffmpeg 9.1 上 -stimeout 已删除（6.0 起废弃），报
            #   Unrecognized option 'stimeout' / Error splitting the argument list
            # 新名 -timeout 是 RTSP demuxer 的 socket I/O 选项，单位微秒，语义与旧 -stimeout 相同。
            # ≥6 或版本探测失败用 -timeout；≤5.x 的老机器不认识 -timeout，才退回 -stimeout。
            # B 12-01 夜复测：tcp 会把 Duo 的 sample_vi_fd 打崩（WSAECONNRESET，
            # 板子摄像头进程退出，连数据上报都停），所以默认 udp；必要时 --rtsp-transport tcp。
            ff += ["-rtsp_transport", self.transport,
                   "-timeout" if self.major >= 6 else "-stimeout", str(STREAM_TIMEOUT_US)]
        ff += ["-i", url,
               "-an", "-vf", "fps=%d,scale=min(%d\\,iw):-2" % (STREAM_FPS, STREAM_WIDTH),
               "-q:v", "6", "-f", "mpjpeg", "-boundary_tag", self.BOUNDARY.decode(), "pipe:1"]
        return ff

    def open_stream(self, cam_id, url):
        """返回 (generator_header_done,) 由 do_GET 直接写 socket；这里只负责挂客户端。"""
        with self.lock:
            st = self.procs.get(cam_id)
            if st is None or st["proc"].poll() is not None:
                if st:
                    self.procs.pop(cam_id, None)
                cmd = self._cmd(url)
                try:
                    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE,
                                            stderr=subprocess.PIPE, bufsize=0)
                except Exception as e:
                    return None, "启动 ffmpeg 失败：%s" % e
                st = {"proc": proc, "clients": [], "fps": 0.0, "url": url, "last": 0.0,
                      "last_frame": 0.0, "frames": 0, "error": "",
                      "err_tail": [], "started": time.time(), "closing": False}
                self.recent.pop(cam_id, None)
                self.procs[cam_id] = st
                # B 12-01：stderr 必须有人持续读，否则 Duo 的 H.264 告警刷满
                # 64 KB 管道后 ffmpeg 会阻塞在写 stderr 上，stdout 一帧都不出。
                threading.Thread(target=self._drain_stderr, args=(cam_id, st), daemon=True).start()
                threading.Thread(target=self._watchdog, args=(cam_id, st), daemon=True).start()
                threading.Thread(target=self._pump, args=(cam_id,), daemon=True).start()
            q = queue.Queue(maxsize=8)
            st["clients"].append(q)
            if len(st["clients"]) > STREAM_MAX_CLIENTS:
                try:
                    st["clients"].remove(q)
                except ValueError:
                    pass
                return None, "该路观看人数已满（%d）" % STREAM_MAX_CLIENTS
        return q, None

    def close_client(self, cam_id, q):
        with self.lock:
            st = self.procs.get(cam_id)
            if not st:
                return
            try:
                st["clients"].remove(q)
            except ValueError:
                pass
            idle = not st["clients"]
        if idle:
            self.stop(cam_id)      # 没人看了就关掉，省板子

    def _drain_stderr(self, cam_id, st):
        """持续读 ffmpeg 的 stderr，只留最后 STREAM_ERR_TAIL 行。

        B 12-01 复测：`stderr=subprocess.PIPE` 却没人读时，Duo 的 H.264 一开就刷
        `non-existing PPS 0 referenced`，写满约 64 KB 管道后 ffmpeg 阻塞在写 stderr，
        stdout 一帧都不出。页面表现为 HTTP 200、state=live、fps=0、进程还活着、日志全无，
        极难排查。这里用独立线程边读边丢，既不死锁，又能把结束原因留下来。

        注意 bufsize=0 时 proc.stderr 是 io.FileIO，没有 readline()，只能 read() 分块再切行。
        """
        proc = st.get("proc")
        stream = getattr(proc, "stderr", None) if proc else None
        tail = deque(maxlen=STREAM_ERR_TAIL)
        buf = b""
        try:
            while stream:
                chunk = stream.read(4096)
                if not chunk:
                    break
                buf += chunk
                if len(buf) > 65536:          # 异常长行只留尾巴，别让内存涨
                    buf = buf[-65536:]
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    line = line.decode("utf-8", "replace").strip()
                    if line:
                        tail.append(line)
            rest = buf.decode("utf-8", "replace").strip()
            if rest:
                tail.append(rest)
        except Exception:
            pass
        st["err_tail"] = list(tail)

    def _watchdog(self, cam_id, st):
        """停滞看门狗：已有首帧后 STREAM_STALL_S 内没有新帧，就停掉让下次请求重拉。

        RTSP over UDP 偶发丢包可容忍；但 ffmpeg 卡死（例如 stderr 管道被堵）时
        进程还活着、页面一直转圈，不主动重启会永远等下去。
        起流最初 10–15 s 的缓冲阶段还没有首帧，不归看门狗管。
        """
        while True:
            time.sleep(1.0)
            stalled = False
            with self.lock:
                if self.procs.get(cam_id) is not st:
                    return
                proc = st.get("proc")
                if not proc or proc.poll() is not None:
                    return
                frames = st.get("frames", 0)
                last = st.get("last_frame") or st.get("started") or 0.0
                if frames and last and (time.time() - last) > STREAM_STALL_S:
                    st["error"] = "连续 %.0f s 未收到新帧，看门狗已停止该路" % STREAM_STALL_S
                    stalled = True
            if stalled:
                print("[warn] %s 取流停滞 %.0f s（看门狗重启）"
                      % (cam_id, STREAM_STALL_S), file=sys.stderr)
                self.stop(cam_id)
                return

    def _pump(self, cam_id):
        with self.lock:
            st = self.procs.get(cam_id)
        if not st:
            return
        proc = st["proc"]
        buf = b""
        last = time.time()
        frames = 0
        while True:
            chunk = proc.stdout.read(4096) if proc.stdout else b""
            if not chunk:
                break
            buf += chunk
            # 按 "--frame" 切帧：每帧原样广播，客户端拿到就是合法 multipart 段
            while True:
                i = buf.find(b"--" + self.BOUNDARY)
                if i < 0:
                    break
                j = buf.find(b"--" + self.BOUNDARY, i + 4)
                if j < 0:
                    buf = buf[i:]
                    break
                seg = buf[i:j]
                buf = buf[j:]
                now = time.time()
                frames += 1
                if now - last >= 2.0:
                    st["fps"] = frames / (now - last)
                    frames = 0
                    last = now
                with self.lock:
                    st["last_frame"] = now
                    st["frames"] = st.get("frames", 0) + 1
                    clients = list(st["clients"])
                for q in clients:
                    try:
                        q.put_nowait(seg)
                    except queue.Full:
                        pass
        # 等 stderr 排空线程把最后几行收完（进程刚退出时可能还差一次 read）
        deadline = time.time() + 2.0
        while time.time() < deadline and not st.get("err_tail"):
            time.sleep(0.05)
        tail = st.get("err_tail") or []
        detail = " | ".join(tail[-2:]) if tail else ""
        with self.lock:
            closing = st.get("closing", False)
            if not closing and self.procs.get(cam_id) is st:
                st["error"] = detail or "ffmpeg 已退出（无 stderr 输出）"
        if detail and not closing:
            print("[warn] %s 取流结束：%s" % (cam_id, detail), file=sys.stderr)
        # 给所有客户端一个结束哨兵：/stream 立刻收尾，前端 <img> 触发 error 后重试，
        # 不必干等到 q.get 的 30 s 超时。
        with self.lock:
            clients = list(st["clients"])
        for q in clients:
            try:
                q.put_nowait(None)
            except queue.Full:
                pass


class Store:
    def __init__(self, data_dir):
        self.lock = threading.Lock()
        self.nodes = {}
        self.events = []          # dict，按 ts 升序落盘
        self.data_dir = data_dir
        self.raw_dir = os.path.join(data_dir, "raw")
        for sub in ("raw", "raw/events", "raw/env", "clean", "exp1", "exp2"):
            os.makedirs(os.path.join(data_dir, sub), exist_ok=True)
        self.csv_path = None
        self._csv_day = None
        self.env_files = {}

    # ---------- 节点 ----------
    def node(self, name, ip=""):
        n = self.nodes.get(name)
        if n is None:
            n = Node(name)
            if ip and not n.ip:
                n.ip = ip
            self.nodes[name] = n
        return n

    def node_from(self, body, remote_ip):
        raw = str(body.get("node") or "").strip()
        name = norm_node(raw)
        if raw and name != raw:
            # 契约 5 §三：出现 nodeA…nodeD 是口径错误，但旧脚本不能断——归一 + 明确告警
            print("[warn] alias %s -> %s（落盘用 milky-*，桥接侧 NODE 应改 %s）"
                  % (raw, name, name), file=sys.stderr)
        if name in NODE_IPS:
            return self.node(name, remote_ip)
        if remote_ip in IP_NODES:
            return self.node(IP_NODES[remote_ip], remote_ip)
        if name:
            print("[warn] unknown node %r（不静默丢，按原名落盘）" % name, file=sys.stderr)
            return self.node(name, remote_ip)
        return self.node("unknown", remote_ip)

    # ---------- 落盘 ----------
    # 目录口径（A 11-26 复核第 5、7 条）：
    #   事件  data/raw/events/<YYYYMMDD>.csv
    #   环境  data/raw/env/<node>_<YYYYMMDD>.jsonl（一行一帧原始 JSON，只增不改）
    #   mock  data/mock/...（不污染 raw/）
    def _events_dir(self):
        d = os.path.join(self.raw_dir, "events")
        os.makedirs(d, exist_ok=True)
        return d

    def _env_dir(self):
        d = os.path.join(self.raw_dir, "env")
        os.makedirs(d, exist_ok=True)
        return d

    def _csv_file(self, day):
        return os.path.join(self._events_dir(), "%s.csv" % day)

    def _infer_dir(self):
        d = os.path.join(self.raw_dir, "infer")
        os.makedirs(d, exist_ok=True)
        return d

    def save_infer(self, ts, node, body):
        """infer 帧落盘（**默认关闭**，`--save-infer` 才开）。

        契约 4 §2 写的是"只暂存内存"，所以默认不落盘；要落盘需先由 A 改契约。
        打开后与 env 同构：一行一帧，含 `ts_rx`，原样保留 body。
        """
        day = datetime.fromtimestamp(ts).strftime("%Y%m%d")
        path = os.path.join(self._infer_dir(), "%s_%s.jsonl" % (node.name, day))
        try:
            with open(path, "a", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps({"ts_rx": round(ts, 3), "node": node.name,
                                    "raw": {k: v for k, v in body.items()
                                            if k not in ("sim", "ts_pc")}},
                                   ensure_ascii=False, separators=(",", ":")) + "\n")
        except OSError as e:
            print("[warn] infer 落盘失败：%s" % e)

    def save_count(self, ts, node, raw_v, cum):
        """`@C` 人次落盘（**默认关闭**，`--save-infer` 同开）。

        B 的复核：光电侧 count 原来只在内存，实验二"视觉 vs 光电"逐 run 对照
        没有可回溯的原始记录，只剩曲线截图，不可复算——所以和 infer 一起开关。
        一行一帧：原始累计值 `count_raw`（板上 uint16，上电清零）+ 看板差分后的 `count`。
        """
        d = os.path.join(self.raw_dir, "count")
        os.makedirs(d, exist_ok=True)
        day = datetime.fromtimestamp(ts).strftime("%Y%m%d")
        path = os.path.join(d, "%s_%s.jsonl" % (node.name, day))
        try:
            with open(path, "a", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps({"ts_rx": round(ts, 3), "node": node.name,
                                    "count_raw": raw_v, "count": cum},
                                   ensure_ascii=False, separators=(",", ":")) + "\n")
        except OSError as e:
            print("[warn] count 落盘失败：%s" % e)

    def append_env(self, ts, node, body):
        """环境帧原样追加一行 JSONL：原始证据，只增不改（契约 3 §1）。"""
        day = datetime.fromtimestamp(ts).strftime("%Y%m%d")
        path = os.path.join(self._env_dir(), "%s_%s.jsonl" % (node, day))
        try:
            with open(path, "a", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps({"ts_rx": round(ts, 3), "node": node,
                                    "raw": {k: v for k, v in body.items()
                                            if k not in ("sim", "ts_pc")}},
                                   ensure_ascii=False, separators=(",", ":")) + "\n")
        except OSError as e:
            print("[warn] env 落盘失败：%s" % e)

    def write_events(self):
        """每次改动整表按 ts 升序重写：契约 3 §8 第 14 条，事件表必须按 ts 单调递增。"""
        if not self.events:
            return
        day = datetime.fromtimestamp(self.events[-1]["ts"]).strftime("%Y%m%d")
        path = self._csv_file(day)
        rows = sorted(self.events, key=lambda e: (e["ts"], e["node_id"]))
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=EVENT_COLS, extrasaction="ignore")
            w.writeheader()
            for e in rows:
                w.writerow({k: e[k] for k in EVENT_COLS})
        os.replace(tmp, path)
        self.csv_path = path

    def emit(self, ts, node, src, event, level, pattern, note=""):
        self.events.append({
            "ts": round(float(ts), 3),
            "node_id": node.name,
            "src": src,
            "event": event,
            "buzzer_level": level,
            "pattern_ms": pattern,
            "note": note,
        })
        if len(self.events) > 5000:
            self.events = self.events[-5000:]
        self.write_events()

    # ---------- 收帧 ----------
    def ingest(self, body, remote_ip="127.0.0.1"):
        typ = str(body.get("type", "")).strip().lower()
        with self.lock:
            now = time.time()
            # mock 回填历史时才认 ts_pc；真流一律用 PC 当前时钟（契约 3 §0）
            ts = now
            if body.get("sim") and body.get("ts_pc") is not None:
                ts = float(body["ts_pc"])
            n = self.node_from(body, remote_ip)

            # bridge v1.5 的 ts 是节点时间（ntpd UTC epoch）：只存作诊断，不参与 CSV 时间
            # （契约 3 §0 要求 ts 用 PC 侧 time.time()，这里 ts 就是看板收到帧的时刻）
            ts_node = num(body.get("ts"))
            if ts_node is not None and ts_node > 1e9:
                n.ts_node = round(ts_node, 3)
                n.skew = round(ts - ts_node, 3)

            if typ in ("heartbeat", "hb"):
                n.seen(ts)
                ls = str(body.get("link") or "").strip().lower()
                if ls in ("boot", "ok", "dead"):
                    n.link_state = ls
                d = num(body.get("dropped"))
                f2 = num(body.get("failed"))
                if d is not None:
                    n.hb_dropped = int(d)
                if f2 is not None:
                    n.hb_failed = int(f2)
                return {"ok": True, "type": "heartbeat", "node": n.name}

            if typ in ("env", "e"):
                n.seen(ts)
                n.frames_rx += 1
                rst = num(body.get("rst"))
                if rst is not None:
                    rst = int(rst)
                    if rst != n.rst:
                        n.rst = rst
                        if rst != 0:
                            n.reboots += 1
                            n.note_reboot = True
                n.series.append((ts, num(body.get("t")), num(body.get("h")),
                                 num(body.get("smoke")), num(body.get("flame")),
                                 num(body.get("light")), num(body.get("sound"))))
                self.append_env(ts, n.name, body)
                return {"ok": True, "type": "env", "node": n.name}

            if typ in ("alarm", "a"):
                args = body.get("args") or []
                lv = int(num(args[0]) or 0) if args else 0
                src = str(args[1]).strip().upper() if len(args) > 1 else "NONE"
                n.seen(ts)
                if lv != n.lv:
                    old = n.lv
                    n.lv = lv
                    n.src = src
                    if lv == 0:
                        # 契约 3 §6 的 src 枚举没有 NONE：clear 继承上一状态来源
                        prev = n.last_alarm_src
                        self.emit(ts, n, prev, "clear", "NA", "NA", "#clear")
                    else:
                        level, _zh, pattern = LEVELS[lv]
                        n.last_alarm_src = src
                        self.emit(ts, n, src, "alarm", level, pattern)
                return {"ok": True, "type": "alarm", "node": n.name, "lv": lv}

            if typ in ("count", "c"):
                args = body.get("args") or []
                # v1.5 用 passes，早期 mock/bridge 用 args[0]，两种都认
                v = num(args[0]) if args else num(body.get("passes"))
                n.seen(ts)
                if v is not None:
                    v = int(v)
                    n.count_seen = True
                    if v < n.count_prev:            # 累计人次回退 = 节点重启，本组重开
                        n.count = v
                        self.emit(ts, n, "CARD", "heartbeat", "NA", "NA", "#count_reset")
                    else:
                        n.count += v - n.count_prev
                    n.count_prev = v
                    if SAVE_INFER:
                        self.save_count(ts, n, v, n.count)
                return {"ok": True, "type": "count", "node": n.name, "count": n.count}

            if typ in ("door", "d"):
                args = body.get("args") or []
                # v1.5 用 open，早期用 args[0]
                v = num(args[0]) if args else num(body.get("open"))
                n.seen(ts)
                if v is not None:
                    n.door = 1 if int(v) else 0
                    n.door_ts = ts
                return {"ok": True, "type": "door", "node": n.name, "door": n.door}

            if typ in ("card", "rfid", "r"):
                n.seen(ts)
                ok = body.get("ok")
                if ok is None and body.get("args"):
                    ok = str(body["args"][0]).strip().lower() in ("1", "true")
                uid = str(body.get("uid") or "")
                # 契约 3 §6.1 的 deny 节奏是 80x2/400（A 的 D-01 决定）。
                # bridge v1.5 发的是 80/120，与契约不符：以契约为准，记一次告警。
                given = str(body.get("pattern_ms") or "").strip()
                if given and given != DENY_LEVEL[2]:
                    n.pattern_warn += 1
                if not ok:
                    self.emit(ts, n, "CARD", "deny", DENY_LEVEL[0], DENY_LEVEL[2],
                              "uid=%s" % uid)
                return {"ok": True, "type": "rfid", "node": n.name, "card_ok": bool(ok)}

            if typ == "infer":
                # 契约 4 §2 第 7 类：β 边缘推理结果，**只暂存内存、不落事件表**
                # （capture_beta.py 在板上直接 POST，不经 bridge）。
                # 12-01 按 B 的 D9 反馈：另存一条内存序列给页面画人数曲线；
                # 落盘（raw/infer/*.jsonl）默认关闭，因为契约 4 §2 写的是"只暂存内存"，
                # 要落盘得先由 A 改契约（见 共享/18 §5 第 5 条）。
                n.seen(ts)
                cnt = num(body.get("count"))
                n.infer = {"count": cnt, "age_s": num(body.get("age_s")), "ts": ts}
                if cnt is not None:
                    n.infer_series.append((ts, int(cnt)))
                if SAVE_INFER:
                    self.save_infer(ts, n, body)
                return {"ok": True, "type": "infer", "node": n.name, "stored": True,
                        "saved": bool(SAVE_INFER)}

            if typ in ("link", "metric"):
                n.seen(ts)
                n.link.append((ts, num(body.get("lat_ms")), num(body.get("bw_Bps")),
                               num(body.get("cpu_pct"))))
                return {"ok": True, "type": "link", "node": n.name}

            return {"ok": False, "error": "unknown type", "type": typ}

    # ---------- 快照 ----------
    def cameras(self):
        """画面墙的登记与连通状态。

        只回答“有哪几路、属于哪个节点、源地址、是否真的在出帧”，不做任何解码：
        真正的流由 MjpegHub（ffmpeg → MJPEG）转发，前端只挂 <img>。
        state 三态：live=3 s 内有帧；pending=已配源但还没拿到帧；offline=未配源。
        前端按 connected 的数量决定显示几个窗口，所以这里不能“配了 URL 就算 live”。
        """
        with self.lock:
            out = []
            for c in CAMERAS:
                url = CAMERA_URLS.get(c["id"], "")
                hub = HUB.info(c["id"]) if HUB else {}
                fps = hub.get("fps") or CAMERA_LIVE_FPS.get(c["id"], 0.0)
                connected = bool(url) and bool(hub.get("connected"))
                if not url:
                    state = "offline"
                elif connected:
                    state = "live"
                else:
                    state = "pending"
                out.append({
                    "id": c["id"],
                    "node": c["node"],
                    "label": c.get("label", ""),
                    "rtsp": c.get("rtsp", ""),
                    "url": url,
                    "stream": ("/stream/" + c["id"]) if url else "",
                    "state": state,
                    "connected": connected,
                    "fps": round(float(fps or 0), 1),
                    "clients": hub.get("clients", 0),
                    "frame_age": hub.get("frame_age"),
                    "error": hub.get("error", ""),
                    "ts": None,          # 有真流时由采集端回填“帧时间戳”
                })
            return {"ok": True, "version": DASH_VERSION, "cameras": out, "window_s": WINDOW_S,
                    "ffmpeg": bool(FFMPEG_BIN),
                    "ffmpeg_major": getattr(HUB, "major", 0) if HUB else 0,
                    "rtsp_transport": getattr(HUB, "transport", "") if HUB else ""}

    def snapshot(self):
        with self.lock:
            now = time.time()
            nodes = []
            for name in sorted(self.nodes):
                n = self.nodes[name]
                st, age = n.status(now)
                level, level_zh, pattern = LEVELS.get(n.lv, ("", "正常", ""))
                integ = n.integrity(now)
                nodes.append({
                    "name": n.name,
                    "ip": n.ip or "—",
                    "status": st,
                    "age_s": None if age is None else round(age, 1),
                    "lv": n.lv,
                    "level": level,
                    "level_zh": level_zh,
                    "pattern": pattern,
                    "src": n.src,
                    "src_zh": "—" if (n.lv == 0 or n.src in ("", "NONE")) else SRC_TEXT.get(n.src, n.src),
                    "door": n.door,
                    "door_zh": "—" if n.door is None else ("开" if n.door else "关"),
                    "door_ago": None if not n.door_ts else round(max(0.0, now - n.door_ts), 1),
                    "count": n.count if n.count_seen else None,
                    "reboots": n.reboots,
                    "rst": n.rst,
                    "frames_rx": n.frames_rx,
                    "integrity": None if integ is None else round(integ * 100, 1),
                    "uptime_s": 0 if n.first_seen is None else round(n.last_seen - n.first_seen, 1),
                    "link_state": n.link_state,
                    "ts_node": n.ts_node,
                    "skew_s": n.skew,
                    "dropped": n.hb_dropped,
                    "post_failed": n.hb_failed,
                    "pattern_warn": n.pattern_warn,
                    # 契约 4 §2 第 7 类：视觉人数（内存，不落表）
                    "infer": n.infer,
                })
            evs = sorted(self.events, key=lambda e: e["ts"], reverse=True)[:200]
            events = [{
                "ts": e["ts"],
                "t": fmt_ts(e["ts"]),
                "node": e["node_id"],
                "src": e["src"],
                "src_zh": SRC_TEXT.get(e["src"], e["src"]),
                "event": e["event"],
                "event_zh": EVENT_TEXT.get(e["event"], e["event"]),
                "level": e["buzzer_level"],
                "level_zh": {"hazard": "危险", "caution": "注意", "deny": "拒绝"}.get(e["buzzer_level"], "—"),
                "pattern": e["pattern_ms"],
                "note": e["note"],
            } for e in evs]
            curves, links, infer_series = {}, {}, {}
            lo = now - WINDOW_S
            for name, n in self.nodes.items():
                pts = [p for p in n.series if p[0] >= lo]
                curves[name] = {
                    "ts": [round(p[0], 3) for p in pts],
                    "t": [p[1] for p in pts],
                    "smoke": [p[3] for p in pts],
                    "flame": [p[4] for p in pts],
                    "light": [p[5] for p in pts],
                }
                lp = [p for p in n.link if p[0] >= lo]
                links[name] = {
                    "ts": [round(p[0], 3) for p in lp],
                    "lat": [p[1] for p in lp],
                    "bw": [p[2] for p in lp],
                    "cpu": [p[3] for p in lp],
                }
                ip = [p for p in n.infer_series if p[0] >= lo]
                infer_series[name] = {
                    "ts": [round(p[0], 3) for p in ip],
                    "count": [p[1] for p in ip],
                }
            online = sum(1 for x in nodes if x["status"] == "ok")
            alarm = sum(1 for x in nodes if x["lv"] >= 1)
            return {
                "server_ts": round(now, 3),
                "now_text": fmt_ts(now),
                "online": online,
                "total": len(nodes),
                "alarms": alarm,
                "events_today": len(self.events),
                "warn_s": WARN_S,
                "offline_s": OFFLINE_S,
                "hb_interval": HB_INTERVAL,
                "mock": MOCK_MODE,
                "nodes": nodes,
                "events": events,
                "curves": curves,
                "links": links,
                "infer_series": infer_series,
                "save_infer": SAVE_INFER,
            }


STORE = Store(DEFAULT_DATA)
FFMPEG_BIN = ""            # main() 里探测；空表示没有 ffmpeg，画面只能是占位
HUB = None                 # MjpegHub 实例


def frame_to_body(line, node=None):
    """裸 ASCII 帧 -> bridge 同形 body（便于 curl 自测，不经过 Duo）。"""
    line = line.strip()
    if not line.startswith("@"):
        return None
    f = line[1:].split(",")
    tag = f[0].strip().upper()
    body = {"type": tag.lower(), "node": node}
    if tag == "E":
        keys = ["t", "h", "smoke", "flame", "light", "sound", "rst"]
        for i, k in enumerate(keys):
            body[k] = f[i + 1] if len(f) > i + 1 else None
        body["type"] = "env"
    elif tag == "A":
        body["type"] = "alarm"
        body["args"] = f[1:]
    elif tag in ("C", "D"):
        body["type"] = "count" if tag == "C" else "door"
        body["args"] = f[1:]
    elif tag == "R":
        body["type"] = "card"
        body["uid"] = f[1] if len(f) > 1 else ""
        body["ok"] = False          # 裸 @R 只代表读到卡，鉴权在 bridge 侧
    else:
        return None
    return body


class Handler(BaseHTTPRequestHandler):
    server_version = "dsh-dashboard/3.1"

    def log_message(self, fmt, *args):   # 静音：每帧一条日志会淹掉控制台
        pass

    def _send(self, code, payload, ctype="application/json; charset=utf-8"):
        raw = payload if isinstance(payload, bytes) else json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        try:
            self.wfile.write(raw)
        except Exception:
            pass

    def _file(self, path, ctype):
        try:
            with open(path, "rb") as f:
                self._send(200, f.read(), ctype)
        except FileNotFoundError:
            self._send(404, {"ok": False, "error": "not found"})

    def do_GET(self):
        u = urlparse(self.path)
        p = u.path
        if p in ("/", "/index.html"):
            return self._file(os.path.join(HERE, "templates", "index.html"), "text/html; charset=utf-8")
        if p == "/api/state":
            return self._send(200, STORE.snapshot())
        if p == "/api/cameras":
            return self._send(200, STORE.cameras())
        if p.startswith("/stream/"):
            return self._stream(os.path.basename(p))
        if p == "/api/health":
            return self._send(200, {"ok": True, "version": DASH_VERSION,
                                    "ffmpeg": bool(FFMPEG_BIN), "ts": round(time.time(), 3)})
        if p.startswith("/static/"):
            name = os.path.basename(p)
            ext = os.path.splitext(name)[1].lower()
            ctype = {".css": "text/css; charset=utf-8", ".js": "application/javascript; charset=utf-8"}.get(
                ext, "application/octet-stream")
            return self._file(os.path.join(HERE, "static", name), ctype)
        return self._send(404, {"ok": False, "error": "not found"})

    def _stream(self, cam_id):
        """把一路画面按 multipart/x-mixed-replace 推给浏览器（<img> 直接当图片流显示）。"""
        url = CAMERA_URLS.get(cam_id)
        if not url:
            return self._send(404, {"ok": False, "error": "该路未配置画面地址（用 --camera %s=<url>）" % cam_id})
        if not HUB or not FFMPEG_BIN:
            return self._send(503, {"ok": False, "error": "本机没有 ffmpeg，无法转 MJPEG；装一个或 --ffmpeg 指定"})
        q, err = HUB.open_stream(cam_id, url)
        if err:
            return self._send(503, {"ok": False, "error": err})
        try:
            self.send_response(200)
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=%s" % MjpegHub.BOUNDARY.decode())
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
            self.send_header("Pragma", "no-cache")
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(b"--" + MjpegHub.BOUNDARY + b"\r\n")
            self.wfile.flush()
            while True:
                try:
                    # 30 s：Duo 的 H.264 起流最初要缓冲 10–15 s，15 s 超时会刚好把第一帧前
                    # 的连接掐断，前端就会反复“连接中—重连”。有帧后每 125 ms 一帧，根本等不满。
                    seg = q.get(timeout=30)
                except queue.Empty:
                    break
                if seg is None:          # ffmpeg 结束/被看门狗停掉，立即收尾让前端重试
                    break
                self.wfile.write(seg)
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            pass
        finally:
            HUB.close_client(cam_id, q)

    def do_POST(self):
        if urlparse(self.path).path != "/ingest":
            return self._send(404, {"ok": False, "error": "not found"})
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b""
        text = raw.decode("utf-8", "replace").strip()
        ip = self.client_address[0]
        body = None
        if text.startswith("{"):
            try:
                body = json.loads(text)
            except Exception as e:
                return self._send(400, {"ok": False, "error": "bad json: %s" % e})
        elif text.startswith("@"):
            body = frame_to_body(text, parse_qs(urlparse(self.path).query).get("node", [None])[0])
            if body is None:
                return self._send(400, {"ok": False, "error": "bad frame"})
        else:
            return self._send(400, {"ok": False, "error": "expect json or @frame"})
        try:
            res = STORE.ingest(body, ip)
        except Exception as e:
            return self._send(500, {"ok": False, "error": "%s: %s" % (type(e).__name__, e)})
        # B（12-01）指出：以前无论 ok 与否都回 200，客户端永远看不到被拒。
        # 现在按契约 4 §2 的"受理/拒收"语义分开：ok=false → 400，body 仍是同一份 JSON。
        code = 200 if res.get("ok") else 400
        return self._send(code, res)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--data", default=DEFAULT_DATA,
                    help="数据根，默认 D/data；--mock 时自动改到 <data>/mock，不污染 raw/")
    ap.add_argument("--mock", action="store_true", help="同时启动内置假数据（写 data/mock/）")
    ap.add_argument("--save-infer", action="store_true",
                    help="实验期开：infer 落 raw/infer/、@C 人次落 raw/count/（默认关，"
                         "契约 4 §2 写的是只暂存内存；日常跑不用开）")
    ap.add_argument("--camera", action="append", default=[], metavar="ID=URL",
                    help="登记一路画面源，可重复：--camera CAM-01=rtsp://192.168.5.9/h264 "
                         "（板子 554 端口 /h264，一板一路；也支持 http://…mjpg 或 http://…snapshot.jpg）")
    ap.add_argument("--rtsp-transport", choices=("udp", "tcp"), default=RTSP_TRANSPORT,
                    help="RTSP 传输方式，默认 udp。B 12-01 实测 tcp 会打崩 Duo 的 sample_vi_fd，"
                         "连数据上报都会停；只有排障时才切 tcp")
    ap.add_argument("--ffmpeg", default="", help="ffmpeg 可执行文件路径；默认自动找")
    args = ap.parse_args()

    global STORE, SAVE_INFER, FFMPEG_BIN, HUB, CAMERA_URLS
    if args.mock:
        # A 的复核意见第 5 条：mock 不能污染 raw/
        args.data = os.path.join(args.data, "mock")
    STORE = Store(args.data)
    SAVE_INFER = bool(args.save_infer)

    # ---- 画面通道 ----
    CAMERA_URLS = load_camera_urls()
    for item in args.camera:
        if "=" not in item:
            print("[warn] --camera 需要 ID=URL，忽略：%s" % item, file=sys.stderr)
            continue
        cid, url = item.split("=", 1)
        CAMERA_URLS[cid.strip()] = url.strip()
    FFMPEG_BIN = args.ffmpeg or find_ffmpeg()
    if FFMPEG_BIN:
        HUB = MjpegHub(FFMPEG_BIN, transport=args.rtsp_transport)

    if args.mock:
        import mock_feed
        global MOCK_MODE
        MOCK_MODE = True
        threading.Thread(target=mock_feed.run, kwargs={"port": args.port}, daemon=True).start()
        print("[mock] 内置假数据已启动（5 min 回填 + 每 2 s 一帧）")

    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    srv.daemon_threads = True
    print("[dash] %s listening http://%s:%d  (0.0.0.0 = 板子可推)" % (DASH_VERSION, args.host, args.port))
    print("[dash] 页面 http://127.0.0.1:%d/?tab=nodes" % args.port)
    print("[dash] 自检 curl -X POST http://127.0.0.1:%d/ingest -d \"{\\\"type\\\":\\\"heartbeat\\\"}\"" % args.port)
    print("[dash] 数据根 %s" % args.data)
    print("[dash] 事件表 %s" % os.path.join(args.data, "raw", "events"))
    print("[dash] 环境原始 %s" % os.path.join(args.data, "raw", "env"))
    print("[dash] 实验期落盘 %s" % ("开 → " + os.path.join(args.data, "raw") + r"\{infer,count}"
                                     if SAVE_INFER else "关（契约 4 §2 只暂存内存；实验期加 --save-infer）"))
    srcs = ", ".join("%s=%s" % (k, v) for k, v in CAMERA_URLS.items()) or "无（画面墙不显示窗口）"
    print("[dash] 画面源 %s" % srcs)
    if not CAMERA_URLS:
        print("[dash] 提示：单路示例 --camera CAM-01=rtsp://192.168.5.9/h264"
              "（板子 554 端口 /h264，一板一路；不是宿舍设计稿的 8554/cam1）")
    print("[dash] ffmpeg %s" % (FFMPEG_BIN or "未找到 → /stream 不可用，画面墙不显示窗口"))
    if HUB:
        print("[dash] ffmpeg 主版本 %d（RTSP 超时用 %s）"
              % (HUB.major, "-timeout" if HUB.major >= 6 else "-stimeout"))
        print("[dash] RTSP 传输 %s（B 实测 tcp 会打崩板子采集进程，默认 udp）" % HUB.transport)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n[dash] bye")
    finally:
        if HUB:
            HUB.stop_all()


if __name__ == "__main__":
    main()


