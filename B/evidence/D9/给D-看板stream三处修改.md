# 给 D：看板 `/stream` 在真板子上的三处修改（B 侧本地验证）

> 日期：2026-12-01 夜
> 环境：Windows 11 + Python 3.12.10 + ffmpeg 9.1（Gyan full build）+ Duo 256M × 2
> 结论：**改这三处后，双板双路 8 fps 画面 + 两块板的 infer 数据同时稳定运行**。
> 下面是 B 侧为验证而做的**本地临时改动**，没提交；请 D 按"建议修法"合入。

---

## 一、改动总览（`D/app.py`，共 2 行）

```diff
@@ -289,7 +289,7 @@ class MjpegHub:
     def _cmd(self, url):
         ff = [self.ffmpeg, "-hide_banner", "-loglevel", "error"]
         if url.lower().startswith("rtsp://"):
-            ff += ["-rtsp_transport", "tcp", "-stimeout", "5000000"]
+            ff += ["-rtsp_transport", "udp", "-timeout", "5000000"]
         ff += ["-i", url,
@@ -305,7 +305,7 @@ class MjpegHub:
                 cmd = self._cmd(url)
                 try:
                     proc = subprocess.Popen(cmd, stdout=subprocess.PIPE,
-                                            stderr=subprocess.PIPE, bufsize=0)
+                                            stderr=subprocess.DEVNULL, bufsize=0)
```

---

## 二、逐条说明

### 1️⃣ `-stimeout` → `-timeout`（**必改，否则 ffmpeg 9 直接起不来**）

**现象**：看板日志刷

```
[warn] CAM-01 取流结束：Error splitting the argument list: Option not found
```

手动跑同样的命令：

```
$ ffmpeg -rtsp_transport tcp -stimeout 5000000 -i rtsp://...
Unrecognized option 'stimeout'.
Error splitting the argument list: Option not found
```

**原因**：`-stimeout` 是旧版 RTSP 专用选项，ffmpeg 6.0 起废弃、9.x 已删除。
现在用 demuxer 的 `-timeout`（**单位仍是微秒**）。

**建议修法**：直接改成 `-timeout`。若要兼容老版本，可先探测 ffmpeg 版本再选参。

---

### 2️⃣ `-rtsp_transport tcp` → `udp`（**板子侧会崩**）

**现象**：TCP 拉流时，板子把连接 reset：

```
[in#0/rtsp @ ...] Error during demuxing: Error number -10054 occurred
```

紧接着板子上 `sample_vi_fd` 退出、`capture_beta.py` 读到 EOF 也退，
`raw/infer` 里只剩一条 `count=null` 的帧 —— **画面没出来，连数据都被带停**。

换成 `udp` 后：

| 项 | TCP | UDP |
|---|---|---|
| 画面 | 拉不到（-10054） | ✅ 1280×720 30fps 正常解码 |
| 板子 `sample_vi_fd` | **退出** | ✅ 存活 |
| 板子 `infer` 数据 | **停** | ✅ 持续 |

**建议修法**：
- 默认改 `udp`；或加一个 `--rtsp-transport {tcp,udp}` 参数，默认 udp。
- UDP 需要容忍丢包，MJPEG 里偶发花屏属正常，`fps=8` 下不影响看板用途。

---

### 3️⃣ `stderr=subprocess.PIPE` → `DEVNULL`（**最隐蔽，表现为"200 但没画面"**）

**现象**（最坑的一条）：

| 检查项 | 结果 |
|---|---|
| `GET /stream/CAM-01` | **HTTP 200** |
| 8 秒收到的字节数 | **9 字节**（只有 multipart 头） |
| `/api/cameras` 的 `state` | `live` |
| `/api/cameras` 的 `fps` | **0.0** |
| ffmpeg 进程 | **还活着**（`poll()` 为 None） |

日志里**没有任何错误**，看起来像"网络慢/板子没推流"，实际是 ffmpeg **被自己的 stderr 堵死**。

**原因**：

```python
proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, ...)
# _pump() 里只读 stdout：
chunk = proc.stdout.read(4096)
```

`stderr` 从来没有被读。板子的 H.264 流一开始就狂刷：

```
[h264 @ ...] non-existing PPS 0 referenced
[h264 @ ...] no frame!
```

Windows 管道缓冲约 64 KB，写满后 **ffmpeg 阻塞在写 stderr 上，不再产出帧**。
（只在真板子上复现；用 `testsrc` 合成源测不出来，因为合成源不报这些错。）

**建议修法**（二选一）：

```python
# A. 简单：不要管道
stderr=subprocess.DEVNULL

# B. 更好：起线程 drain stderr，保留最后 N 行用于报错
def _drain(proc, cam_id):
    tail = collections.deque(maxlen=20)
    for line in iter(proc.stderr.readline, b""):
        tail.append(line.decode("utf-8", "replace").rstrip())
    st["err_tail"] = list(tail)
threading.Thread(target=_drain, args=(proc, cam_id), daemon=True).start()
```

> 采用 B 的话，进程结束时的 `[warn] ... 取流结束：<原因>` 还能保留，比 DEVNULL 好。

---

## 三、验证结果（2026-12-01 22:44–22:45，两板同跑 90 秒）

```
[1] 22:44:05 | a: 1s 前 | b: 0s 前 | CAM-01: 8.0fps  CAM-03: (未拉)
[3] 22:44:35 | a: 2s 前 | b: 2s 前 | CAM-01: 0.4fps  CAM-03: 2.4fps   ← 刚连上缓冲
[4] 22:44:50 | a: 0s 前 | b: 1s 前 | CAM-01: 8.0fps  CAM-03: 8.0fps
[5] 22:45:05 | a: 1s 前 | b: 2s 前 | CAM-01: 8.1fps  CAM-03: 8.1fps
[6] 22:45:20 | a: 2s 前 | b: 0s 前 | CAM-01: 8.0fps  CAM-03: 8.0fps
```

- 两块板 `infer` 全程 0–2 秒一条，未中断
- 两路画面稳定 8 fps
- 起流瞬间有 10–15 秒缓冲期（`0.4→2.4→8.0 fps`），属正常

**注意**：若板子之前被反复重启采集、VPSS 处于半死状态（`Grp(0) is occupied`），
拉流会再次把它拖崩。**先重启板子、干净起一次采集**，再开画面就稳。

---

## 四、另外一条（不是 bug，是配置对不上）

`CAMERAS` 里的默认地址是宿舍环境的设计稿：

```python
{"id": "CAM-01", "node": "milky-a", "rtsp": "rtsp://192.168.5.9:8554/cam1"},
{"id": "CAM-03", "node": "milky-b", "rtsp": "rtsp://192.168.5.10:8554/cam1"},
```

**实际板子是 `rtsp://<ip>/h264`（端口 554，不是 8554，也没有 `/cam1` 这种多路）。**

B 侧是用命令行覆盖的：

```powershell
python app.py --port 8000 --save-infer `
  --camera CAM-01=rtsp://192.168.5.9/h264 `
  --camera CAM-03=rtsp://192.168.5.10/h264
```

建议把 `CAMERAS` 的默认值改对（或默认留空、只认 `--camera` / `cameras.json`），
免得别人一上来就以为是板子坏了。

---

## 五、B 侧还原方式

D 合入后，B 侧执行：

```powershell
cd D:\DSHworkspace\01-电子实训B岗\team-repo
git checkout -- D/app.py
git pull --rebase
```
