#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B/tests —— duo_bridge v1.5.2 / capture_beta 的离线自测（不需要 UNO、不需要看板）

跑：
    python -m unittest -v test_bridge_v1_5.py

覆盖的是「契约能否被代码满足」的硬点：
  · 契约 5 node 白名单与旧别名归一（B-10 第①处）
  · 契约 4 §3.1 nan→null、float 1 位、int 取整
  · 契约 4 §3.2 alarm 只在 lv 变化上报、lv/src 越界归一
  · 契约 4 §3.3/§3.4/§3.5 count/door/rfid 形状
  · 契约 4 §1 队列上限 200 取最旧丢弃、重试 3 次、连续 3 次失败 link=dead
"""
import json
import os
import sys
import threading
import time
import unittest
import unittest.mock
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import duo_bridge_v1_5 as db          # noqa: E402
import capture_beta as cb             # noqa: E402


class TestNode(unittest.TestCase):
    def test_primary_values(self):
        for n in ("milky-a", "milky-b", "milky-c", "milky-d"):
            self.assertEqual(db.normalize_node(n), n)

    def test_case_fold(self):
        self.assertEqual(db.normalize_node(" MILKY-B "), "milky-b")

    def test_alias(self):
        self.assertEqual(db.normalize_node("nodeA"), "milky-a")
        self.assertEqual(db.normalize_node("nodeD"), "milky-d")

    def test_unknown_exits(self):
        for bad in ("nodeX", "milky-e", "", "milky_a"):
            with self.assertRaises(SystemExit):
                db.normalize_node(bad)

    def test_capture_beta_same_table(self):
        self.assertEqual(cb._norm_node("nodeB"), "milky-b")
        self.assertEqual(cb._norm_node("milky-b"), "milky-b")
        with self.assertRaises(SystemExit):
            cb._norm_node("nodeZ")


class TestNum(unittest.TestCase):
    def test_nan_and_garbage(self):
        for x in ("nan", "NaN", "", "  ", "na", "null", "-", "inf", "-inf"):
            self.assertIsNone(db.to_num(x, "f"), x)
            self.assertIsNone(db.to_num(x, "i"), x)

    def test_float_one_decimal(self):
        self.assertEqual(db.to_num("23.47", "f"), 23.5)
        self.assertEqual(db.to_num("23.44", "f"), 23.4)
        self.assertEqual(db.to_num("23", "f"), 23.0)
        self.assertIsInstance(db.to_num("23", "f"), float)

    def test_int_round(self):
        self.assertEqual(db.to_num("12", "i"), 12)
        self.assertEqual(db.to_num("12.6", "i"), 13)
        self.assertIsInstance(db.to_num("12", "i"), int)


class TestParser(unittest.TestCase):
    def setUp(self):
        self.p = db.Parser("milky-a")

    def test_env_8_fields(self):
        ev = self.p.feed("@E,24.3,55.0,1,0,320,7,0")
        self.assertEqual(ev["type"], "env")
        self.assertEqual(ev["node"], "milky-a")
        self.assertEqual((ev["t"], ev["h"]), (24.3, 55.0))
        self.assertEqual((ev["smoke"], ev["flame"], ev["light"]), (1, 0, 320))
        self.assertEqual((ev["sound"], ev["rst"]), (7, 0))
        self.assertAlmostEqual(ev["ts"], time.time(), delta=2)

    def test_env_6_fields(self):
        ev = self.p.feed("@E,24.3,55.0,1,0,320")
        self.assertNotIn("sound", ev)
        self.assertNotIn("rst", ev)

    def test_env_nan_becomes_null(self):
        ev = self.p.feed("@E,nan,55.0,1,0,320,7,0")
        self.assertIsNone(ev["t"])
        self.assertEqual(json.loads(json.dumps(ev))["t"], None)   # JSON 合法

    def test_alarm_only_on_change(self):
        a = self.p.feed("@A,1,SMOKE")
        self.assertEqual(a["args"], [1, "SMOKE"])
        self.assertIsNone(self.p.feed("@A,1,SMOKE"))     # 同级重发 → 不上报
        b = self.p.feed("@A,2,FLAME")
        self.assertEqual(b["args"], [2, "FLAME"])
        c = self.p.feed("@A,0,NONE")                     # 解除也上报一次
        self.assertEqual(c["args"], [0, "NONE"])
        self.assertIsNone(self.p.feed("@A,0,NONE"))

    def test_alarm_bounds(self):
        p = db.Parser("milky-a")
        self.assertEqual(p.feed("@A,9,SMOKE")["args"], [0, "SMOKE"])   # lv 越界归 0
        self.assertEqual(p.feed("@A,1,XX")["args"], [1, "NONE"])       # src 越界归 NONE
        self.assertEqual(p.feed("@A,2,flame")["args"], [2, "FLAME"])   # 小写归一
        self.assertIsNone(p.feed("@A,2,flame"))                        # 同级不重发

    def test_count_cumulative(self):
        self.assertEqual(self.p.feed("@C,7")["passes"], 7)
        self.assertEqual(self.p.feed("@C,8")["passes"], 8)   # 原样透传，不做增量

    def test_door(self):
        self.assertEqual(self.p.feed("@D,1")["open"], 1)
        self.assertIsNone(self.p.feed("@D,7")["open"])

    def test_rfid(self):
        ev = self.p.feed("@R,a1b2c3d4")
        self.assertEqual(ev["uid"], "A1B2C3D4")
        self.assertIsNone(ev["ok"])            # 由 main 用 CARDS 判定
        self.assertNotEqual(ev["type"], "alarm")   # 拒绝必须是 rfid+buzzer_level

    def test_unknown_and_foreign(self):
        self.assertIsNone(self.p.feed("@X,1"))
        self.assertIsNone(self.p.feed("@X,2"))
        self.assertEqual(self.p.foreign.get("X"), 2)
        self.assertIsNone(self.p.feed("hello"))   # 非 @ 行直接忽略


class TestQueue(unittest.TestCase):
    def test_drop_oldest_at_200(self):
        p = db.Poster("http://127.0.0.1:9/x", maxsize=3)
        for i in range(5):
            p.enqueue({"i": i})
        self.assertEqual(p.snapshot()["dropped"], 2)
        got = [p.q.get_nowait()["i"] for _ in range(3)]
        self.assertEqual(got, [2, 3, 4])        # 留最新的三帧

    def test_default_queue_is_200(self):
        p = db.Poster("http://127.0.0.1:9/x")
        self.assertEqual(p.q.maxsize, 200)

    def test_retry_count_and_dead(self):
        """坏地址：每帧 1+3 次尝试，连续 3 帧失败 → post_dead。

        用 mock 顶掉 urlopen（本机 loopback 关端口是 2 s 超时而非立刻 RST，
        真等下去这组测试要 24 s；这里要验的是重试次数与 dead 判定，不是网络）。
        """
        old = db.RETRY_DELAYS
        db.RETRY_DELAYS = (0, 0, 0)
        calls = []

        def boom(*a, **kw):
            calls.append(1)
            raise OSError("connection refused (mock)")

        try:
            with unittest.mock.patch.object(db.urllib.request, "urlopen", boom):
                p = db.Poster("http://127.0.0.1:9/ingest")
                for _ in range(db.DEAD_STREAK):
                    self.assertFalse(p.post_with_retry({"type": "heartbeat"}))
                self.assertTrue(p.post_dead)
                s = p.snapshot()
                self.assertEqual(s["failed"], 3)
                self.assertEqual(s["link"], "dead")
                self.assertEqual(len(calls), db.DEAD_STREAK * (1 + len(db.RETRY_DELAYS)))
        finally:
            db.RETRY_DELAYS = old


class _Sink(BaseHTTPRequestHandler):
    bodies = []

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        _Sink.bodies.append(json.loads(self.rfile.read(n).decode()))
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, *a):
        pass


class TestHttp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = HTTPServer(("127.0.0.1", 0), _Sink)
        cls.url = "http://127.0.0.1:%d/ingest" % cls.srv.server_port
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def test_posts_json_roundtrip(self):
        _Sink.bodies[:] = []
        p = db.Poster(self.url)
        p.start()
        ev = db.Parser("milky-b").feed("@E,26.5,60.0,0,0,410,3,1")
        p.enqueue(ev)
        for _ in range(50):
            if _Sink.bodies:
                break
            time.sleep(0.05)
        self.assertEqual(len(_Sink.bodies), 1)
        got = _Sink.bodies[0]
        self.assertEqual(got["node"], "milky-b")
        self.assertEqual(got["t"], 26.5)
        self.assertEqual(p.snapshot()["link"], "ok")


class TestTailGuard(unittest.TestCase):
    """防尾随窗口（A/16 §D4-03）：开锁后 T ms 内 @C 增量 >=2 -> TAILGATE。"""

    def test_fires_on_two_passes(self):
        g = db.TailGuard(); g.on_lock(0.0, "A1B2C3D4", 5)
        self.assertEqual(g.on_count(1.0, 7), 2)

    def test_single_pass_no_fire(self):
        g = db.TailGuard(); g.on_lock(0.0, "A1B2C3D4", 5)
        self.assertIsNone(g.on_count(0.5, 6))

    def test_window_expired(self):
        g = db.TailGuard(); g.on_lock(0.0, "A1B2C3D4", 5)
        self.assertIsNone(g.on_count(10.0, 9))

    def test_fire_once_per_window(self):
        g = db.TailGuard(); g.on_lock(0.0, "A1B2C3D4", 5)
        self.assertEqual(g.on_count(0.5, 7), 2)
        self.assertIsNone(g.on_count(1.0, 9))

    def test_counter_reset_no_fire(self):
        g = db.TailGuard(); g.on_lock(0.0, "A1B2C3D4", 50)
        self.assertIsNone(g.on_count(0.5, 1))

    def test_no_baseline(self):
        g = db.TailGuard(); g.on_lock(0.0, "A1B2C3D4", None)
        self.assertIsNone(g.on_count(0.5, 3))      # 首帧当基线
        self.assertEqual(g.on_count(0.8, 5), 2)

    def test_window_from_lock_arg(self):
        g = db.TailGuard(); g.on_lock(0.0, "A1B2C3D4", 5, lock_ms=5000)
        self.assertEqual(g.on_count(4.0, 7), 2)

    def test_denied_lock_opens_no_window(self):
        g = db.TailGuard(); g.on_lock(0.0, "A1B2C3D4", 5, lock_ms=0)
        self.assertIsNone(g.on_count(0.5, 9))


if __name__ == "__main__":
    unittest.main(verbosity=2)


