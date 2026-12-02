/* 四目边缘 · 监控看板 v3.2 前端（RTSP 默认 udp、stderr 排空与停滞看门狗由后端处理）
 * 主题：◐ 面板由 theme.js 提供 9 套配色 + 深/浅，canvas 颜色读 CSS 变量。
 * 数据全部来自 GET /api/state 与 GET /api/cameras；本文件不产生任何写入。
 * 布局：左右/上下分隔可拖动（localStorage 记忆）；每个卡片可单窗放大（⤢ / Esc 还原）。
 * 画面：窗口数量 = 实际连通路数；点窗口在卡内铺满（再点/Esc 还原）；⛶ 进浏览器全屏。
 * 深链：?zoom=card-cams 放大某窗口；?pane=pane-timeline 切到某页签。
 */
(function () {
  "use strict";

  var $ = function (id) { return document.getElementById(id); };
  var FALLBACK_LINES = ["#38bdf8", "#a78bfa", "#34d399", "#f59e0b"];
  function cssVar(name, fb) {
    var v = getComputedStyle(document.documentElement).getPropertyValue(name);
    return (v && v.trim()) || fb;
  }
  function chartColors() {
    return {
      grid: cssVar("--chart-grid", "rgba(255,255,255,.055)"),
      axis: cssVar("--chart-axis", "#5c6f8a"),
      lines: [cssVar("--info", FALLBACK_LINES[0]), cssVar("--violet", FALLBACK_LINES[1]),
        cssVar("--ok", FALLBACK_LINES[2]), cssVar("--warn", FALLBACK_LINES[3])],
      danger: cssVar("--danger", "#f04a4a"),
      warn: cssVar("--warn", "#f59e0b")
    };
  }
  var LV_ZH = { hazard: "危险", caution: "注意", deny: "拒绝", clear: "解除" };
  var MAXPTS = 300;              // 前端自采样：1 s 一次 ≈ 5 min
  var hist = {};                 // {node: {skew: [...], integ: [...]}}
  var lastState = null;
  var camList = [];
  var camState = {};            // id -> { img, retryAt }
  var camTiles = {};            // id -> .vt 元素（复用，不随轮询重建）
  var camFocus = null;          // 卡内铺满的 cam id
  var filter = "all";
  var evFilter = "all";

  /* ---------- 时钟 ---------- */
  function pad(n) { return n < 10 ? "0" + n : "" + n; }
  function tickClock() {
    var d = new Date();
    $("clock").textContent = pad(d.getHours()) + ":" + pad(d.getMinutes()) + ":" + pad(d.getSeconds());
    var wd = "日一二三四五六"[d.getDay()];
    $("date").textContent = d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate()) + " 周" + wd;
  }
  setInterval(tickClock, 1000); tickClock();

  /* ---------- 布局：拖动分隔 ---------- */
  (function initSplit() {
    var main = $("main"), v = $("splitV"), hl = $("splitHL"), hr = $("splitHR"), x = $("splitX");
    var saved = null;
    try { saved = JSON.parse(localStorage.getItem("dash-layout") || "null"); } catch (e) {}
    if (saved) {
      if (saved.lw) main.style.setProperty("--lw", saved.lw);
      if (saved.th) main.style.setProperty("--th", saved.th);
    }
    function save() {
      try {
        localStorage.setItem("dash-layout", JSON.stringify({
          lw: main.style.getPropertyValue("--lw"),
          th: main.style.getPropertyValue("--th")
        }));
      } catch (e) {}
    }
    function drag(el, axis) {
      if (!el) return;
      el.addEventListener("mousedown", function (ev) {
        ev.preventDefault();
        var r = main.getBoundingClientRect(), row = (axis === "row");
        document.body.classList.add("resizing");
        if (row) document.body.classList.add("row");
        function move(e) {
          var pct = row ? ((e.clientY - r.top) / r.height) * 100
                        : ((e.clientX - r.left) / r.width) * 100;
          pct = Math.max(26, Math.min(74, pct));
          main.style.setProperty(row ? "--th" : "--lw", pct.toFixed(2) + "%");
          drawAll();
        }
        function up() {
          document.body.classList.remove("resizing", "row");
          document.removeEventListener("mousemove", move);
          document.removeEventListener("mouseup", up);
          save();
        }
        document.addEventListener("mousemove", move);
        document.addEventListener("mouseup", up);
      });
      el.addEventListener("dblclick", function () {
        main.style.removeProperty(axis === "row" ? "--th" : "--lw");
        save(); drawAll();
      });
    }
    drag(v, "col"); drag(hl, "row"); drag(hr, "row");
    if (x) x.addEventListener("dblclick", function () {
      main.style.removeProperty("--lw"); main.style.removeProperty("--th");
      save(); drawAll();
    });
  })();

  /* ---------- 单窗放大 ---------- */
  document.querySelectorAll(".zoombtn").forEach(function (b) {
    b.addEventListener("click", function (e) {
      e.stopPropagation();
      var card = $(b.dataset.card);
      var on = card.classList.toggle("zoom");
      document.body.classList.toggle("zoom-on", on);
      b.textContent = on ? "⤡" : "⤢";
      b.title = on ? "还原（Esc）" : "放大本窗口（Esc 还原）";
      setTimeout(drawAll, 60);
    });
  });
  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape") return;
    // 浏览器全屏由浏览器自己退出（Esc），这里不要抢
    if (document.fullscreenElement || document.webkitFullscreenElement) return;
    if ($("themePop").classList.contains("open")) { closeTheme(); return; }
    if (camFocus) { setFocus(null); return; }
    var z = document.querySelector(".card.zoom");
    if (z) {
      z.classList.remove("zoom");
      document.body.classList.remove("zoom-on");
      var b = z.querySelector(".zoombtn");
      if (b) { b.textContent = "⤢"; b.title = "放大本窗口（Esc 还原）"; }
      setTimeout(drawAll, 60);
      return;
    }
    closeModal(); closeDrawer();
  });

  /* ---------- 抽屉 / 日志弹窗 ---------- */
  function closeDrawer() { $("drawer").classList.remove("open"); }
  function closeModal() { $("modal").classList.remove("open"); }
  $("btnHelp").addEventListener("click", function () { $("drawer").classList.add("open"); });
  $("btnDrawerClose").addEventListener("click", closeDrawer);
  $("btnModalClose").addEventListener("click", closeModal);
  $("modal").addEventListener("click", function (e) { if (e.target === $("modal")) closeModal(); });

  /* ---------- 小工具 ---------- */
  function n1(v, u) { return v === null || v === undefined ? "—" : (Math.round(v * 10) / 10) + (u || ""); }
  function ago(s) {
    if (s === null || s === undefined) return "—";
    if (s < 1) return "<1 s";
    if (s < 60) return Math.round(s) + " s";
    if (s < 3600) return Math.round(s / 60) + " min";
    return Math.round(s / 3600) + " h";
  }
  function esc(s) {
    return String(s === null || s === undefined ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }
  function bar(pct, thrPct) {
    pct = Math.max(0, Math.min(100, pct || 0));
    var t = thrPct ? '<span class="thr" style="left:' + thrPct + '%"></span>' : "";
    return '<div class="pbar"><i style="width:' + pct.toFixed(1) + '%"></i>' + t + "</div>";
  }
  function metric(label, val, unit, pct, cls, thrPct, tip) {
    return '<div class="metric ' + (cls || "") + '">' +
      '<div class="r1"><span class="k tip" data-tip="' + esc(tip || label) + '">' + label + "</span>" +
      '<span class="vv">' + val + (unit ? "<small>" + unit + "</small>" : "") + "</span></div>" +
      bar(pct, thrPct) + "</div>";
  }

  /* ---------- 节点卡 ---------- */
  function nodeCard(n, cfg) {
    var cls = n.lv >= 2 ? "danger" : (n.lv === 1 ? "warn" : "");
    if (n.status === "off") cls = "off";
    var badge = n.status === "ok" ? '<span class="badge ok"><span class="dot"></span>在线</span>'
      : n.status === "warn" ? '<span class="badge warn"><span class="dot"></span>链路异常</span>'
        : '<span class="badge off"><span class="dot"></span>离线</span>';
    var lvTxt = n.lv >= 2 ? "危险" : (n.lv === 1 ? "注意" : "正常");
    var lvCls = n.lv >= 2 ? "danger" : (n.lv === 1 ? "warn" : "ok");
    var srcTxt = n.src_zh && n.src_zh !== "—" ? n.src_zh : "—";
    var hbPct = n.age_s === null ? 0 : Math.min(100, (n.age_s / cfg.warn_s) * 100);
    var hbCls = n.age_s === null ? "danger" : (n.age_s > cfg.warn_s ? "danger" : (n.age_s > cfg.warn_s * 0.5 ? "warn" : "ok"));
    var inf = (n.infer && n.infer.count !== null && n.infer.count !== undefined) ? Math.round(n.infer.count) + " 人" : "—";
    var infTip = (n.infer && n.infer.age_s !== null && n.infer.age_s !== undefined) ? "（" + ago(n.infer.age_s) + "前）" : "";
    var hasSkew = !(n.skew_s === null || n.skew_s === undefined);

    return '<div class="node ' + cls + '">' +
      '<div class="nhead"><span class="nm">' + esc(n.name) + '</span><span class="ip">' + esc(n.ip) + "</span>" +
      badge + '<div class="lvl"><span class="lvlbig ' + lvCls + '">' + lvTxt + '</span>' +
      '<span class="pat">' + (n.pattern || "—") + "</span></div></div>" +

      '<div class="groups">' +
      '<div class="grp"><div class="gl">通信指标</div>' +
      metric("最后心跳", n1(n.age_s), "s", hbPct, hbCls, 100,
        "最后一帧到达至今秒数；超过 " + cfg.warn_s + " s 判链路异常") +
      metric("帧完整性", n1(n.integrity), "%", n.integrity || 0,
        (n.integrity !== null && n.integrity < 95) ? "warn" : "ok", null,
        "收到帧数 ÷ 期望帧数（@E 每 2 s 一帧）") +
      metric("时钟偏差", hasSkew ? (n.skew_s > 0 ? "+" : "") + n.skew_s.toFixed(2) : "—",
        hasSkew ? "s" : "", Math.min(100, Math.abs(n.skew_s || 0) * 100), "", null,
        "节点时间 − 看板收到时刻，仅诊断用，不写 CSV") +
      "</div>" +

      '<div class="grp"><div class="gl">设备状态</div>' +
      metric("门磁", n.door_zh || "—", (n.door_ago !== null && n.door_ago !== undefined) ? ago(n.door_ago) + "前" : "",
        (n.door === null || n.door === undefined) ? 0 : (n.door ? 100 : 6), n.door ? "warn" : "", null,
        "@D,0|1 门磁状态，只展示不参与判决") +
      metric("复位 / 重启", n.reboots || 0, "次", Math.min(100, (n.reboots || 0) * 20), (n.reboots || 0) ? "warn" : "ok", null,
        "MCU 复位次数；rst≠0 表示本次是重启后首帧") +
      metric("视觉人数", inf, infTip, Math.min(100, (n.infer && n.infer.count ? n.infer.count : 0) * 10), "", null,
        "β 本地推理输出的人次（infer.count），仅内存不落表") +
      "</div>" +

      '<div class="grp"><div class="gl">业务感知</div>' +
      metric("本组人次", (n.count === null || n.count === undefined) ? "—" : n.count, "",
        Math.min(100, (n.count || 0) * 8), "", null, "@C 累计人次差分；回退视为重启") +
      metric("当前等级", "H" + (n.lv || 0), srcTxt, n.lv >= 2 ? 100 : (n.lv === 1 ? 55 : 8),
        n.lv >= 2 ? "danger" : (n.lv === 1 ? "warn" : "ok"), null, "@A 等级：2=hazard / 1=caution / 0=clear") +
      metric("丢帧 / 失败", (n.dropped || 0) + " / " + (n.post_failed || 0), "帧",
        Math.min(100, (n.dropped || 0) * 5), (n.dropped || 0) ? "warn" : "ok", null,
        "bridge 心跳统计：dropped=串口丢帧，failed=POST 失败") +
      "</div></div>" +

      '<div class="acts">' +
      '<button class="btn" data-act="refresh" data-node="' + esc(n.name) + '">⟳ 刷新</button>' +
      '<button class="btn" data-act="log" data-node="' + esc(n.name) + '">▤ 查看日志</button>' +
      '<button class="btn" disabled title="后端未提供远程复位接口">⏻ 远程复位 <span class="perm">需授权</span></button>' +
      "</div></div>";
  }

  function renderNodes(st) {
    var box = $("nodes");
    var nodes = st.nodes.filter(function (n) { return filter === "all" || n.name === filter; });
    if (!nodes.length) {
      box.innerHTML = '<div class="empty-node"><span class="big">◇</span>暂无节点数据<br>' +
        '<span style="font-size:11px">等待 bridge 上报 POST /ingest</span></div>';
    } else {
      box.innerHTML = nodes.map(function (n) { return nodeCard(n, st); }).join("");
    }
    var all = st.nodes.length, on = st.nodes.filter(function (n) { return n.status === "ok"; }).length;
    $("nodes-sub").textContent = "在线 " + on + " · 离线 " + (all - on);
    var known = st.nodes.map(function (n) { return n.name; });
    var ext = ["milky-c", "milky-d"].filter(function (x) { return known.indexOf(x) < 0; });
    if (ext.length && filter === "all") {
      box.insertAdjacentHTML("beforeend",
        '<div class="nodes-foot"><span class="badge off">扩展位 · 未接入</span>' +
        ext.map(function (x) { return '<span class="ip">' + x + "</span>"; }).join("") +
        '<span style="margin-left:auto" class="fnewnote">无心跳 · 不参与统计</span></div>');
    }
  }

  /* ---------- 视频：窗口数 = 连通数 ---------- */
  // 窗口节点按 cam id 复用（camTiles），不随 2 s 轮询重建——重建 <img> 会断开 MJPEG。
  // 每路先挂一个隐藏 <img src="/stream/ID"> 把 ffmpeg 拉起来；connected 后才搬进窗口。
  function camById(id) {
    for (var i = 0; i < camList.length; i++) if (camList[i].id === id) return camList[i];
    return null;
  }
  function camVisible(c) { return filter === "all" || c.node === filter; }

  function ensureProbe(c) {
    if (!c.url || !c.stream) return null;
    var rec = camState[c.id] || (camState[c.id] = { img: null, retryAt: 0 });
    if (rec.img) return rec.img;
    if (rec.retryAt && Date.now() < rec.retryAt) return null;
    var im = document.createElement("img");
    im.className = "stream probe";
    im.alt = c.id;
    im.addEventListener("error", function () {
      // 源不通 / ffmpeg 参数错：摘掉 <img>，20 s 后再试；不要每 2 s 重拉刷日志
      if (rec.img === im) { rec.img = null; rec.retryAt = Date.now() + 20000; }
      if (im.parentNode) im.parentNode.removeChild(im);
      renderCams();
    });
    rec.img = im;
    $("probes").appendChild(im);
    im.src = c.stream;
    return im;
  }

  function camGrid(n) {
    if (n <= 1) return { cols: 1, rows: 1 };
    if (n === 2) return { cols: 2, rows: 1 };
    if (n === 3) return { cols: 2, rows: 2, span2: true };
    if (n === 4) return { cols: 2, rows: 2 };
    if (n <= 6) return { cols: 3, rows: 2 };
    return { cols: 3, rows: Math.ceil(n / 3) };
  }

  function makeTile(c) {
    var el = document.createElement("div");
    el.className = "vt live";
    el.id = "tile-" + c.id;
    el.dataset.cam = c.id;
    el.innerHTML =
      '<div class="ov tl"><span class="cam"></span><span class="meta"></span>' +
      '<span class="rec"><span class="dot"></span>REC</span></div>' +
      '<div class="ov br"><span class="ts">—</span><span class="fps zero">0.0 fps</span></div>' +
      '<button class="fsbtn" type="button" title="全屏（Esc 退出）">⛶</button>' +
      '<div class="hint">点击铺满</div>';
    el.addEventListener("click", function (ev) {
      if (ev.target && ev.target.closest && ev.target.closest(".fsbtn")) return;
      // 全屏时点击画面不做任何事：退出全屏交给 Esc 或右上角 ✕，避免“全屏里还原”的状态错位
      if (document.fullscreenElement || document.webkitFullscreenElement) return;
      setFocus(camFocus === c.id ? null : c.id);
    });
    el.querySelector(".fsbtn").addEventListener("click", function (ev) {
      ev.stopPropagation();
      toggleFullscreen(el);
    });
    return el;
  }

  function updateTile(c) {
    var el = camTiles[c.id] || (camTiles[c.id] = makeTile(c));
    var im = ensureProbe(c);
    if (im && im.parentNode !== el) el.insertBefore(im, el.firstChild);
    el.querySelector(".cam").textContent = c.id;
    el.querySelector(".meta").textContent = c.node + (c.label ? " · " + c.label : "");
    var fps = el.querySelector(".fps");
    fps.textContent = (c.fps ? c.fps.toFixed(1) : "0.0") + " fps";
    fps.className = "fps" + (c.fps ? "" : " zero");
    el.querySelector(".ts").textContent = (c.frame_age === null || c.frame_age === undefined)
      ? "—" : "帧龄 " + c.frame_age.toFixed(1) + " s";
    el.title = c.id + " · " + c.node + (c.url ? "\n源 " + c.url : "") + (c.error ? "\n" + c.error : "");
    return el;
  }

  function subtitle() {
    var list = camList.filter(camVisible);
    var on = list.filter(function (c) { return c.connected; }).length;
    if (!list.length) return "0 路 · 无画面源";
    return on + " / " + list.length + " 路连通" + (camFocus ? " · 单窗铺满" : " · 点窗口铺满");
  }

  function setFocus(id) {
    camFocus = id;
    $("vgrid").classList.toggle("has-focus", !!id);
    Object.keys(camTiles).forEach(function (k) {
      var el = camTiles[k], on = id === k;
      el.classList.toggle("focus", on);
      var h = el.querySelector(".hint");
      if (h) h.textContent = on ? "点击还原 · Esc" : "点击铺满";
    });
    $("cams-sub").textContent = subtitle();
  }

  function toggleFullscreen(el) {
    var d = document;
    if (d.fullscreenElement || d.webkitFullscreenElement) {
      var exit = d.exitFullscreen || d.webkitExitFullscreen;
      if (exit) exit.call(d);
      return;
    }
    var fn = el.requestFullscreen || el.webkitRequestFullscreen;
    if (!fn) return;
    try {
      var p = fn.call(el);
      if (p && p.catch) p.catch(function () {});
    } catch (e) {}
  }
  function syncFs() {
    var el = document.fullscreenElement || document.webkitFullscreenElement;
    document.querySelectorAll(".vt .fsbtn").forEach(function (b) {
      var on = !!(el && b.closest(".vt") === el);
      b.textContent = on ? "✕" : "⛶";
      b.title = on ? "退出全屏（Esc）" : "全屏（Esc 退出）";
    });
  }
  document.addEventListener("fullscreenchange", syncFs);
  document.addEventListener("webkitfullscreenchange", syncFs);

  function renderCamFoot(list) {
    var box = $("camFoot");
    var off = list.filter(function (c) { return !c.connected; });
    box.innerHTML = off.map(function (c) {
      var reason = !c.url ? "未配源" : (c.error ? "连接失败" : "连接中");
      return '<button class="offchip" data-cam="' + esc(c.id) + '">' +
        esc(c.id) + " · " + esc(c.node) + (c.label ? "·" + esc(c.label) : "") +
        ' <b>' + reason + "</b></button>";
    }).join("");
    box.style.display = off.length ? "" : "none";
    box.querySelectorAll(".offchip").forEach(function (b) {
      var c = camById(b.dataset.cam);
      b.title = c ? (c.url || "未配置画面源") + (c.error ? "\n" + c.error : "") : "";
      b.addEventListener("click", function () {
        var rec = camState[b.dataset.cam];
        if (!rec) return;
        rec.retryAt = 0;
        if (rec.img) {                  // 手动重试：先摘掉旧流，再立即重挂
          rec.img.removeAttribute("src");
          rec.img.remove();
          rec.img = null;
        }
        renderCams();
      });
    });
  }

  function renderCams() {
    var box = $("vgrid");
    if (!box) return;
    var list = camList.filter(camVisible);
    list.forEach(ensureProbe);          // 先起流，连通后下一轮 poll 再进窗

    // 1) 撤掉不在当前筛选 / 已断开的窗口；<img> 搬回隐藏区，不断流
    Object.keys(camTiles).forEach(function (id) {
      var c = camById(id);
      if (c && c.connected && camVisible(c)) return;
      var el = camTiles[id], rec = camState[id];
      if (rec && rec.img && rec.img.parentNode === el) $("probes").appendChild(rec.img);
      if (el.parentNode) el.parentNode.removeChild(el);
      delete camTiles[id];
      if (camFocus === id) camFocus = null;
    });

    // 2) 建/更新连通窗口
    var live = list.filter(function (c) { return c.connected; });
    live.forEach(function (c) {
      var el = updateTile(c);
      if (el.parentNode !== box) box.appendChild(el);
    });

    // 3) 按连通数排栅格
    var g = camGrid(live.length);
    box.style.gridTemplateColumns = "repeat(" + g.cols + ",minmax(0,1fr))";
    box.style.gridTemplateRows = "repeat(" + g.rows + ",minmax(0,1fr))";
    var tiles = live.map(function (c) { return camTiles[c.id]; });
    tiles.forEach(function (el, i) {
      el.classList.toggle("span2", !!g.span2 && i === tiles.length - 1);
    });
    box.classList.toggle("has-focus", !!camFocus);

    // 4) 空态 + 未连通清单
    var empty = $("camEmpty");
    var configured = list.filter(function (c) { return c.url; }).length;
    if (!live.length) {
      empty.style.display = "";
      empty.innerHTML = !list.length
        ? '<span class="ic">▣</span>该节点未登记画面'
        : (configured
          ? '<span class="ic">▣</span>已登记 ' + configured + ' 路源，正在连接…' +
            '<span class="sub2">连上后自动出现窗口；失败原因见下方</span>'
          : '<span class="ic">▣</span>未配置画面源' +
            '<span class="sub2">用 --camera CAM-01=rtsp://192.168.5.9/h264 启动</span>');
    } else {
      empty.style.display = "none";
    }
    renderCamFoot(list);
    $("cams-sub").textContent = subtitle();
  }

  /* ---------- 告警 ---------- */
  function renderEvents(st) {
    var box = $("events");
    var evs = st.events.filter(function (e) { return evFilter === "all" || e.level === evFilter; });
    var all = st.events.length;
    if (!evs.length) {
      box.innerHTML = '<div class="empty-list"><span class="big">✓</span>' +
        (all ? "当前筛选下没有事件" : "近期无告警 · 一切正常") +
        '<span style="font-size:11px">事件按 ts 排序，落盘 data/raw/events/</span></div>';
    } else {
      box.innerHTML = evs.slice(0, 80).map(function (e, i) {
        var hot = (e.level === "hazard" || e.level === "caution") && i < 3;
        var srcTxt = (e.src_zh && e.src_zh !== "—") ? esc(e.src_zh) + " · " : "";
        var desc = "<b>" + esc(e.node) + "</b> " + srcTxt + esc(e.event_zh || e.event) +
          (e.pattern && e.pattern !== "NA" ? " · 节奏 " + esc(e.pattern) : "") +
          (e.note ? ' · <span style="color:#8fa4bd">' + esc(e.note) + "</span>" : "");
        return '<div class="ev' + (hot ? " hot" : "") + '" data-ts="' + e.ts + '">' +
          '<span class="t">' + esc(e.t) + '</span>' +
          '<span class="lvl ' + esc(e.level || "clear") + '">' + esc(LV_ZH[e.level] || "—") + "</span>" +
          '<span class="desc">' + desc + "</span>" +
          '<span class="go">定位 →</span></div>';
      }).join("");
      box.querySelectorAll(".ev").forEach(function (el) {
        el.addEventListener("click", function () { gotoEvent(parseFloat(el.dataset.ts)); });
      });
    }
    var cnt = { hazard: 0, caution: 0, deny: 0, clear: 0 };
    st.events.forEach(function (e) { if (cnt[e.level] !== undefined) cnt[e.level]++; });
    var label = { all: "全部", hazard: "危险", caution: "注意", deny: "拒绝", clear: "解除" };
    $("chips").querySelectorAll(".chip").forEach(function (c) {
      var k = c.dataset.lv;
      c.textContent = label[k] + " " + (k === "all" ? st.events.length : (cnt[k] || 0));
    });
  }

  function gotoEvent(ts) {
    var tab = document.querySelector('.tab[data-pane="pane-timeline"]');
    if (tab) tab.click();
    document.querySelectorAll("#tbl-events tr[data-ts]").forEach(function (r) {
      if (Math.abs(parseFloat(r.dataset.ts) - ts) < 0.001) {
        r.scrollIntoView({ block: "center" });
        r.classList.add("flash");
        setTimeout(function () { r.classList.remove("flash"); }, 2600);
      }
    });
  }

  /* ---------- 表格 ---------- */
  function renderTables(st) {
    var head = "<tr><th>节点</th><th>IP</th><th>状态</th><th class='num'>心跳 s</th><th class='num'>完整性 %</th>" +
      "<th class='num'>偏差 s</th><th>门磁</th><th class='num'>复位</th><th class='num'>视觉人数</th>" +
      "<th class='num'>本组人次</th><th>等级</th><th>来源</th></tr>";
    var rows = st.nodes.filter(function (n) { return filter === "all" || n.name === filter; }).map(function (n) {
      return "<tr><td><b>" + esc(n.name) + "</b></td><td class='muted'>" + esc(n.ip) + "</td>" +
        "<td>" + (n.status === "ok" ? "在线" : n.status === "warn" ? "链路异常" : "离线") + "</td>" +
        "<td class='num'>" + n1(n.age_s) + "</td><td class='num'>" + n1(n.integrity) + "</td>" +
        "<td class='num'>" + (n.skew_s === null || n.skew_s === undefined ? "—" : n.skew_s.toFixed(2)) + "</td>" +
        "<td>" + (n.door_zh || "—") + "</td><td class='num'>" + (n.reboots || 0) + "</td>" +
        "<td class='num'>" + ((n.infer && n.infer.count != null) ? Math.round(n.infer.count) : "—") + "</td>" +
        "<td class='num'>" + (n.count == null ? "—" : n.count) + "</td>" +
        "<td>H" + (n.lv || 0) + "</td><td class='muted'>" + esc(n.src_zh || "—") + "</td></tr>";
    }).join("");
    $("tbl-nodes").innerHTML = head + (rows || "<tr><td colspan='12' class='muted'>暂无节点</td></tr>");

    var h2 = "<tr><th>时间</th><th>节点</th><th>来源</th><th>事件</th><th>等级</th><th>节奏 ms</th><th>备注</th></tr>";
    var r2 = st.events.map(function (e) {
      return "<tr data-ts='" + e.ts + "'><td class='muted'>" + esc(e.t) + "</td><td>" + esc(e.node) + "</td>" +
        "<td>" + esc(e.src_zh) + "</td><td>" + esc(e.event_zh) + "</td>" +
        "<td><span class='lvl " + esc(e.level || "clear") + "'>" + esc(LV_ZH[e.level] || "—") + "</span></td>" +
        "<td class='muted'>" + esc(e.pattern || "—") + "</td><td class='muted'>" + esc(e.note || "") + "</td></tr>";
    }).join("");
    $("tbl-events").innerHTML = h2 + (r2 || "<tr><td colspan='7' class='muted'>暂无事件</td></tr>");
  }

  /* ---------- 图表 ---------- */
  function chart(cv, series, opt) {
    if (!cv) return;
    var dpr = window.devicePixelRatio || 1;
    var w = cv.clientWidth, h = cv.clientHeight;
    if (!w || !h) return;
    cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr);
    var g = cv.getContext("2d");
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, w, h);
    var C = chartColors();
    var pad = { l: 6, r: 6, t: 14, b: 8 }, W = w - pad.l - pad.r, H = h - pad.t - pad.b;
    var mn = opt.min, mx = opt.max;
    g.strokeStyle = C.grid; g.lineWidth = 1;
    for (var i = 0; i <= 3; i++) {
      var y = pad.t + H * i / 3;
      g.beginPath(); g.moveTo(pad.l, y); g.lineTo(pad.l + W, y); g.stroke();
    }
    g.font = "9px Consolas,monospace"; g.fillStyle = C.axis; g.textAlign = "left";
    g.fillText(mx.toFixed(opt.fix || 0), pad.l + 1, pad.t + 7);
    g.fillText(mn.toFixed(opt.fix || 0), pad.l + 1, pad.t + H - 1);
    if (opt.thr != null) {
      var ty = pad.t + H * (1 - (opt.thr - mn) / (mx - mn));
      g.strokeStyle = opt.thrKind === "warn" ? C.warn : C.danger;
      g.globalAlpha = 0.6;
      g.setLineDash([4, 4]);
      g.beginPath(); g.moveTo(pad.l, ty); g.lineTo(pad.l + W, ty); g.stroke();
      g.setLineDash([]);
      g.globalAlpha = 1;
    }
    series.forEach(function (s, k) {
      var arr = s.v;
      if (!arr || arr.length < 2) return;
      g.beginPath(); g.lineWidth = 1.6; g.strokeStyle = C.lines[k % C.lines.length];
      for (var i = 0; i < arr.length; i++) {
        var x = pad.l + W * i / (arr.length - 1);
        var v = Math.max(mn, Math.min(mx, arr[i]));
        var yy = pad.t + H * (1 - (v - mn) / (mx - mn));
        i ? g.lineTo(x, yy) : g.moveTo(x, yy);
      }
      g.stroke();
      var lv = Math.max(mn, Math.min(mx, arr[arr.length - 1]));
      var ly = pad.t + H * (1 - (lv - mn) / (mx - mn));
      g.fillStyle = C.lines[k % C.lines.length];
      g.beginPath(); g.arc(pad.l + W, ly, 2.4, 0, 7); g.fill();
    });
  }

  function collect() {
    var st = lastState;
    if (!st) return;
    var names = st.nodes.map(function (n) { return n.name; })
      .filter(function (n) { return filter === "all" || n === filter; });
    var hb = [], skew = [], integ = [];
    names.forEach(function (name) {
      var c = st.curves[name], g = [];
      if (c && c.ts && c.ts.length > 2) {
        for (var i = 1; i < c.ts.length; i++) g.push(Math.min(30, c.ts[i] - c.ts[i - 1]));
      }
      hb.push({ v: g });
      var n = st.nodes.filter(function (x) { return x.name === name; })[0];
      if (!hist[name]) hist[name] = { skew: [], integ: [] };
      if (n.skew_s != null) {
        hist[name].skew.push(n.skew_s);
        if (hist[name].skew.length > MAXPTS) hist[name].skew.shift();
      }
      if (n.integrity != null) {
        hist[name].integ.push(n.integrity);
        if (hist[name].integ.length > MAXPTS) hist[name].integ.shift();
      }
      skew.push({ v: hist[name].skew });
      integ.push({ v: hist[name].integ });
    });
    var warn = st.warn_s || 6;
    chart($("c-hb"), hb, { min: 0, max: Math.max(8, warn * 2), thr: warn, thrKind: "danger", fix: 0 });
    chart($("c-skew"), skew, { min: -1, max: 1, fix: 1 });
    chart($("c-integ"), integ, { min: 90, max: 100, thr: 95, thrKind: "warn", fix: 0 });

    $("f-hb").textContent = (hb.length && hb[0].v.length) ? "最近 " + hb[0].v[hb[0].v.length - 1].toFixed(1) : "—";
    $("f-skew").textContent = (names.length && hist[names[0]] && hist[names[0]].skew.length)
      ? "最近 " + hist[names[0]].skew[hist[names[0]].skew.length - 1].toFixed(2) : "—";
    $("f-integ").textContent = (names.length && hist[names[0]] && hist[names[0]].integ.length)
      ? "最近 " + hist[names[0]].integ[hist[names[0]].integ.length - 1].toFixed(1) : "—";
    $("f-warn").textContent = warn;
    document.querySelectorAll(".warnS").forEach(function (e) { e.textContent = warn; });
  }
  function drawAll() { collect(); }
  window.addEventListener("resize", drawAll);
  if (window.ResizeObserver) {
    var ro = new ResizeObserver(function () { drawAll(); });
    ["card-nodes", "card-cams", "card-alarms", "card-metrics"].forEach(function (id) {
      var el = $(id); if (el) ro.observe(el);
    });
  }

  /* ---------- 渲染主函数 ---------- */
  function render(st) {
    lastState = st;
    $("v-online").textContent = st.online;
    $("v-total").textContent = st.total;
    $("v-alarm").textContent = st.alarms;
    $("v-events").textContent = st.events_today;
    var ok = st.nodes.filter(function (n) { return n.integrity != null; });
    var avg = ok.length ? ok.reduce(function (a, n) { return a + n.integrity; }, 0) / ok.length : null;
    $("v-integ").textContent = avg == null ? "—" : (Math.round(avg * 10) / 10);
    $("kpi-online").className = "kpi " + ((st.online === st.total && st.total) ? "ok" : (st.online ? "warn" : "danger"));
    $("kpi-alarm").className = "kpi " + (st.alarms ? "danger" : "ok");
    $("kpi-events").className = "kpi " + (st.events_today ? "warn" : "ok");
    $("src-tag").textContent = "POST /ingest" + (st.mock ? " · mock 数据" : "");
    $("lg-a").textContent = st.nodes[0] ? st.nodes[0].name : "—";
    $("lg-b").textContent = st.nodes[1] ? st.nodes[1].name : "—";

    var sel = $("nodeFilter");
    if (sel.options.length - 1 !== st.nodes.length) {
      sel.innerHTML = '<option value="all">全部节点（' + st.nodes.length + '）</option>' +
        st.nodes.map(function (n) { return '<option value="' + esc(n.name) + '">' + esc(n.name) + "</option>"; }).join("");
      sel.value = filter;
    }
    renderNodes(st); renderEvents(st); renderTables(st); drawAll();
  }

  function poll() {
    fetch("/api/state", { cache: "no-store" })
      .then(function (r) { return r.json(); })
      .then(render)
      .catch(function () { $("src-tag").textContent = "连接中断 · 重试中"; });
  }
  function pollCams() {
    fetch("/api/cameras", { cache: "no-store" })
      .then(function (r) { return r.json(); })
      .then(function (j) { camList = j.cameras || []; renderCams(); })
      .catch(function () {});
  }
  /* ---------- 交互绑定 ---------- */
  $("nodeFilter").addEventListener("change", function () {
    filter = this.value; hist = {};
    if (lastState) { renderNodes(lastState); renderTables(lastState); }
    renderCams(); drawAll();
  });
  document.querySelectorAll(".chip").forEach(function (c) {
    c.addEventListener("click", function () {
      document.querySelectorAll(".chip").forEach(function (x) { x.classList.remove("on"); });
      c.classList.add("on"); evFilter = c.dataset.lv;
      if (lastState) renderEvents(lastState);
    });
  });
  document.querySelectorAll(".tab").forEach(function (t) {
    t.addEventListener("click", function () {
      document.querySelectorAll(".tab").forEach(function (x) { x.classList.remove("on"); });
      t.classList.add("on");
      document.querySelectorAll(".pane").forEach(function (p) { p.classList.remove("on"); });
      var p = $(t.dataset.pane); if (p) p.classList.add("on");
      setTimeout(drawAll, 40);
    });
  });
  document.addEventListener("click", function (e) {
    var b = e.target.closest ? e.target.closest("[data-act]") : null;
    if (!b) return;
    var n = b.dataset.node;
    if (b.dataset.act === "refresh") {
      poll(); pollCams();
      b.textContent = "✓ 已刷新";
      setTimeout(function () { b.textContent = "⟳ 刷新"; }, 1200);
    }
    if (b.dataset.act === "log") {
      var st = lastState;
      var rows = st ? st.events.filter(function (x) { return x.node === n; }) : [];
      $("modalBody").innerHTML = '<div style="font-size:13px;color:#cfe4ff;font-weight:700">' + esc(n) +
        " · 最近事件</div>" +
        '<div style="margin-top:6px;font-size:11.5px;line-height:1.9;text-align:left">' +
        (rows.length ? rows.slice(0, 12).map(function (r) {
          return esc(r.t) + " &nbsp;" + esc(LV_ZH[r.level] || "—") + " &nbsp;" + esc(r.src_zh) + esc(r.event_zh) +
            (r.note ? " &nbsp;<span style='opacity:.6'>" + esc(r.note) + "</span>" : "");
        }).join("<br>") : "该节点暂无事件") + "</div>";
      $("modal").classList.add("open");
    }
  });

  /* 深链：/?pane=pane-timeline 切页签；/?zoom=card-cams 放大某窗口 */
  (function deepLink() {
    var q = location.search;
    var m = /[?&]pane=([\w-]+)/.exec(q);
    if (m) {
      var tab = document.querySelector('.tab[data-pane="' + m[1] + '"]');
      if (tab) tab.click();
    }
    var z = /[?&]zoom=([\w-]+)/.exec(q);
    if (z) {
      var card = $(z[1]);
      if (card) {
        card.classList.add("zoom");
        document.body.classList.add("zoom-on");
        var btn = card.querySelector(".zoombtn");
        if (btn) { btn.textContent = "⤡"; btn.title = "还原（Esc）"; }
      }
    }
  })();

  /* ---------- 主题（深/浅 · 9 套配色，参考 dsh-cool-theme 预设） ---------- */
  function modeText(mode, appearance) {
    if (mode === "auto") return "跟随系统 · " + (appearance === "light" ? "浅色" : "深色");
    return mode === "light" ? "浅色" : "深色";
  }
  function closeTheme() {
    $("themePop").classList.remove("open");
    $("btnTheme").classList.remove("on");
    $("btnTheme").setAttribute("aria-expanded", "false");
  }
  function openTheme() {
    syncThemeUI();
    $("themePop").classList.add("open");
    $("btnTheme").classList.add("on");
    $("btnTheme").setAttribute("aria-expanded", "true");
  }
  function syncThemeUI() {
    if (!window.DashTheme) return;
    var t = DashTheme.get();
    var p = DashTheme.presets[t.id] || DashTheme.presets.deep;
    $("tpSub").textContent = p.label + " · " + modeText(t.mode, t.appearance);
    $("tpMode").querySelectorAll("button").forEach(function (b) {
      b.classList.toggle("on", b.dataset.mode === t.mode);
    });
    $("tpGrid").querySelectorAll(".tp-card").forEach(function (b) {
      b.classList.toggle("on", b.dataset.theme === t.id);
    });
  }
  function buildThemeGrid() {
    $("tpGrid").innerHTML = DashTheme.order.map(function (id) {
      var p = DashTheme.presets[id], d = p.dark;
      return '<button type="button" class="tp-card" data-theme="' + id + '" title="' + esc(p.hint) + '">' +
        '<span class="tp-dots"><i style="background:' + d.bg + '"></i><i style="background:' + d.panel2 + '"></i>' +
        '<i style="background:' + d.info + '"></i><i style="background:' + d.ok + '"></i></span>' +
        '<span class="tp-name">' + esc(p.label) + '</span>' +
        '<span class="tp-hint">' + esc(p.hint) + '</span></button>';
    }).join("");
    $("tpGrid").querySelectorAll(".tp-card").forEach(function (b) {
      b.addEventListener("click", function () {
        DashTheme.set(b.dataset.theme, DashTheme.get().mode);
      });
    });
  }
  (function initThemeUI() {
    if (!window.DashTheme) return;
    buildThemeGrid();
    syncThemeUI();
    $("btnTheme").addEventListener("click", function (e) {
      e.stopPropagation();
      if ($("themePop").classList.contains("open")) closeTheme(); else openTheme();
    });
    $("tpClose").addEventListener("click", closeTheme);
    $("tpReset").addEventListener("click", function () { DashTheme.reset(); });
    $("tpMode").querySelectorAll("button").forEach(function (b) {
      b.addEventListener("click", function () { DashTheme.set(DashTheme.get().id, b.dataset.mode); });
    });
    $("themePop").addEventListener("click", function (e) { e.stopPropagation(); });
    document.addEventListener("click", function (e) {
      if (!$("themePop").classList.contains("open")) return;
      if ($("themePop").contains(e.target) || e.target === $("btnTheme")) return;
      closeTheme();
    });
    document.addEventListener("dashthemechange", function () {
      syncThemeUI();
      setTimeout(drawAll, 30);
    });
  })();

  poll(); pollCams();
  setInterval(poll, 1000);
  setInterval(pollCams, 2000);
})();
