/* 四目边缘 · 看板主题（v3.2）
 * 配色参考本机 dsh-cool-theme 0.11.1 的预设色板（Tokyo Night / Nord / Gruvbox /
 * Dracula / Catppuccin / Everforest / GitHub / SynthWave '84），每个主题都有深/浅两套外观。
 * 载入即把 CSS 变量写到 <html>，避免首屏闪白；选择存 localStorage["dash-theme"]。
 * 对外 API：window.DashTheme = { presets, order, get(), set(id, mode), reset(), appearance() }
 */
(function () {
  "use strict";

  var PRESETS = {
    deep: {
      label: "深海", hint: "默认 · 深蓝监控室",
      dark: { bg: "#080b11", panel: "#0f1622", panel2: "#131c2b", line: "#1d2939",
        txt: "#e8eef7", txt2: "#93a4bb", txt3: "#61718a",
        ok: "#22c55e", warn: "#f59e0b", danger: "#f04a4a", info: "#38bdf8", violet: "#a78bfa" }
    },
    tokyonight: {
      label: "东京夜", hint: "Tokyo Night",
      dark: { bg: "#1a1b26", panel: "#1f2335", panel2: "#24283b", line: "#2f3549",
        txt: "#c0caf5", txt2: "#a9b1d6", txt3: "#565f89",
        ok: "#9ece6a", warn: "#e0af68", danger: "#f7768e", info: "#7aa2f7", violet: "#bb9af7" }
    },
    nord: {
      label: "北境", hint: "Nord · 冷灰蓝",
      dark: { bg: "#2e3440", panel: "#3b4252", panel2: "#434c5e", line: "#4c566a",
        txt: "#eceff4", txt2: "#d8dee9", txt3: "#7b88a1",
        ok: "#a3be8c", warn: "#ebcb8b", danger: "#bf616a", info: "#88c0d0", violet: "#b48ead" }
    },
    gruvbox: {
      label: "复古", hint: "Gruvbox · 暖褐",
      dark: { bg: "#1d2021", panel: "#282828", panel2: "#32302f", line: "#3c3836",
        txt: "#ebdbb2", txt2: "#d5c4a1", txt3: "#928374",
        ok: "#b8bb26", warn: "#fabd2f", danger: "#fb4934", info: "#83a598", violet: "#d3869b" }
    },
    dracula: {
      label: "德古拉", hint: "Dracula · 紫黑",
      dark: { bg: "#21222c", panel: "#282a36", panel2: "#44475a", line: "#44475a",
        txt: "#f8f8f2", txt2: "#bfc7d5", txt3: "#6272a4",
        ok: "#50fa7b", warn: "#f1fa8c", danger: "#ff5555", info: "#8be9fd", violet: "#bd93f9" }
    },
    catppuccin: {
      label: "摩卡", hint: "Catppuccin Mocha",
      dark: { bg: "#11111b", panel: "#1e1e2e", panel2: "#313244", line: "#45475a",
        txt: "#cdd6f4", txt2: "#bac2de", txt3: "#7f849c",
        ok: "#a6e3a1", warn: "#f9e2af", danger: "#f38ba8", info: "#89b4fa", violet: "#cba6f7" }
    },
    everforest: {
      label: "森野", hint: "Everforest · 护眼绿",
      dark: { bg: "#232a2e", panel: "#2d353b", panel2: "#343f44", line: "#475258",
        txt: "#d3c6aa", txt2: "#bdae93", txt3: "#859289",
        ok: "#a7c080", warn: "#dbbc7f", danger: "#e67e80", info: "#7fbbb3", violet: "#d699b6" }
    },
    github: {
      label: "极简", hint: "GitHub Dark",
      dark: { bg: "#0d1117", panel: "#161b22", panel2: "#21262d", line: "#30363d",
        txt: "#c9d1d9", txt2: "#8b949e", txt3: "#6e7681",
        ok: "#3fb950", warn: "#d29922", danger: "#f85149", info: "#58a6ff", violet: "#bc8cff" }
    },
    synthwave: {
      label: "赛博", hint: "SynthWave '84",
      dark: { bg: "#241b2f", panel: "#262335", panel2: "#34294f", line: "#463465",
        txt: "#f0eff1", txt2: "#b6b0c8", txt3: "#848bbd",
        ok: "#72f1b8", warn: "#fede5d", danger: "#fe4450", info: "#36f9f6", violet: "#ff7edb" }
    }
  };

  var ORDER = ["deep", "tokyonight", "nord", "gruvbox", "dracula",
    "catppuccin", "everforest", "github", "synthwave"];
  var KEY = "dash-theme";
  var root = document.documentElement;
  var mq = window.matchMedia ? window.matchMedia("(prefers-color-scheme: light)") : null;

  function clamp(n) { return Math.max(0, Math.min(255, Math.round(n))); }
  function rgb(c) {
    c = String(c).replace("#", "");
    if (c.length === 3) c = c[0] + c[0] + c[1] + c[1] + c[2] + c[2];
    var n = parseInt(c, 16);
    return { r: (n >> 16) & 255, g: (n >> 8) & 255, b: n & 255 };
  }
  function hex(o) {
    function h(n) { var s = clamp(n).toString(16); return s.length < 2 ? "0" + s : s; }
    return "#" + h(o.r) + h(o.g) + h(o.b);
  }
  function mix(a, b, t) {
    var A = typeof a === "string" ? rgb(a) : a, B = typeof b === "string" ? rgb(b) : b;
    return hex({ r: A.r + (B.r - A.r) * t, g: A.g + (B.g - A.g) * t, b: A.b + (B.b - A.b) * t });
  }
  function shade(c, t) { return mix(c, "#0b1220", t); }
  function tint(c, t) { return mix(c, "#ffffff", t); }
  function rgba(c, a) {
    var o = rgb(c);
    return "rgba(" + o.r + "," + o.g + "," + o.b + "," + a + ")";
  }

  function buildVars(p, light) {
    var bg, panel, panel2, line, txt, txt2, txt3, ok, warn, danger, info, violet;
    if (light) {
      bg = "#eef2f7"; panel = "#ffffff"; panel2 = "#f6f8fb"; line = "#d6dee9";
      txt = "#17202b"; txt2 = "#4b5b70"; txt3 = "#77879c";
      ok = shade(p.ok, 0.42); warn = shade(p.warn, 0.52); danger = shade(p.danger, 0.32);
      info = shade(p.info, 0.38); violet = shade(p.violet, 0.30);
    } else {
      bg = p.bg; panel = p.panel; panel2 = p.panel2; line = p.line;
      txt = p.txt; txt2 = p.txt2; txt3 = p.txt3;
      ok = p.ok; warn = p.warn; danger = p.danger; info = p.info; violet = p.violet;
    }

    return {
      "--bg": bg, "--panel": panel, "--panel2": panel2, "--line": line,
      "--txt": txt, "--txt2": txt2, "--txt3": txt3,
      "--ok": ok, "--warn": warn, "--danger": danger, "--info": info, "--violet": violet,

      "--bg-glow": light ? tint(info, 0.92) : mix(bg, info, 0.10),
      "--panel-a": light ? panel : mix(panel, txt, 0.035),
      "--panel-b": panel,
      "--surface": light ? "#f2f5f9" : mix(bg, panel2, 0.55),
      "--surface2": light ? "#e8edf4" : mix(panel2, bg, 0.25),
      "--surface3": light ? "rgba(15,23,42,.025)" : "rgba(255,255,255,.015)",
      "--line2": light ? shade(line, 0.10) : mix(line, txt3, 0.35),
      "--line-soft": light ? "rgba(15,23,42,.055)" : "rgba(255,255,255,.045)",
      "--text-strong": light ? shade(info, 0.50) : tint(info, 0.72),
      "--accent": info,
      "--accent-dim": light ? tint(info, 0.55) : mix(line, info, 0.35),
      "--accent-soft": rgba(info, light ? 0.06 : 0.07),

      "--ok-fg": light ? shade(ok, 0.05) : tint(ok, 0.55),
      "--warn-fg": light ? shade(warn, 0.08) : tint(warn, 0.45),
      "--danger-fg": light ? danger : tint(danger, 0.45),
      "--ok-bg": light ? tint(ok, 0.85) : mix(panel, ok, 0.12),
      "--ok-bd": light ? tint(ok, 0.55) : mix(line, ok, 0.50),
      "--warn-bg": light ? tint(warn, 0.85) : mix(panel, warn, 0.12),
      "--warn-bd": light ? tint(warn, 0.55) : mix(line, warn, 0.50),
      "--danger-bg": light ? tint(danger, 0.88) : mix(panel, danger, 0.14),
      "--danger-bd": light ? tint(danger, 0.60) : mix(line, danger, 0.50),
      "--violet-bg": light ? tint(violet, 0.88) : mix(panel, violet, 0.14),
      "--violet-bd": light ? tint(violet, 0.60) : mix(line, violet, 0.50),

      "--hazard-fg": light ? shade(danger, 0.05) : tint(danger, 0.45),
      "--hazard-bg": light ? tint(danger, 0.88) : mix(panel, danger, 0.16),
      "--hazard-bd": light ? tint(danger, 0.58) : mix(line, danger, 0.55),
      "--caution-fg": light ? shade(warn, 0.08) : tint(warn, 0.45),
      "--caution-bg": light ? tint(warn, 0.86) : mix(panel, warn, 0.14),
      "--caution-bd": light ? tint(warn, 0.55) : mix(line, warn, 0.55),
      "--deny-fg": light ? shade(violet, 0.05) : tint(violet, 0.45),
      "--deny-bg": light ? tint(violet, 0.90) : mix(panel, violet, 0.16),
      "--deny-bd": light ? tint(violet, 0.62) : mix(line, violet, 0.55),
      "--clear-fg": light ? txt2 : "#9db0c8",
      "--clear-bg": light ? "rgba(15,23,42,.04)" : "#1a2434",
      "--clear-bd": light ? line : "#2a3a52",

      "--video-bg": light ? "#0b0f14" : mix(bg, "#000000", 0.40),
      "--ov": light ? "rgba(255,255,255,.88)" : "rgba(3,7,12,.86)",
      "--mask": light ? "rgba(20,30,45,.45)" : "rgba(4,8,14,.86)",
      "--shadow": light ? "0 10px 30px -18px rgba(20,30,45,.35)" : "0 8px 24px -18px #000",
      "--chart-grid": light ? "rgba(20,30,45,.10)" : "rgba(255,255,255,.055)",
      "--chart-axis": txt3,
      "--thumb": light ? "#c2cddb" : "#26374d"
    };
  }

  var state = { id: "deep", mode: "dark" };   // mode: dark | light | auto

  function save() {
    try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) {}
  }
  function appearance() {
    if (state.mode === "auto") return mq && mq.matches ? "light" : "dark";
    return state.mode;
  }
  function apply(silent) {
    var p = PRESETS[state.id] || PRESETS.deep;
    var vars = buildVars(p.dark, appearance() === "light");
    for (var k in vars) root.style.setProperty(k, vars[k]);
    root.setAttribute("data-theme", state.id);
    root.setAttribute("data-appearance", appearance());
    if (!silent) {
      document.dispatchEvent(new CustomEvent("dashthemechange", {
        detail: { id: state.id, mode: state.mode, appearance: appearance() }
      }));
    }
  }
  function set(id, mode) {
    if (!PRESETS[id]) id = "deep";
    if (["dark", "light", "auto"].indexOf(mode) < 0) mode = "dark";
    state.id = id; state.mode = mode;
    save(); apply();
  }
  function init() {
    try {
      var saved = JSON.parse(localStorage.getItem(KEY) || "null");
      if (saved && saved.id) {
        state.id = PRESETS[saved.id] ? saved.id : "deep";
        state.mode = ["dark", "light", "auto"].indexOf(saved.mode) >= 0 ? saved.mode : "dark";
      }
    } catch (e) {}
    // 深链：/?theme=tokyonight&appearance=light 便于演示与截图（不写 localStorage）
    var tm = /[?&]theme=([\w-]+)/.exec(location.search);
    if (tm && PRESETS[tm[1]]) state.id = tm[1];
    var am = /[?&]appearance=(dark|light|auto)/.exec(location.search);
    if (am) state.mode = am[1];
    apply(true);
  }
  init();
  if (mq && mq.addEventListener) {
    mq.addEventListener("change", function () { if (state.mode === "auto") apply(); });
  }

  window.DashTheme = {
    presets: PRESETS,
    order: ORDER,
    get: function () { return { id: state.id, mode: state.mode, appearance: appearance() }; },
    set: set,
    reset: function () { set("deep", "dark"); },
    appearance: appearance
  };
})();
