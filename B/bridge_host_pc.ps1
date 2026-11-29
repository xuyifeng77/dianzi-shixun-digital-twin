# bridge_host_pc.ps1 —— ① 路线（UNO 插 PC）串口宿主启动器
#
# 契约 5 §二 / A-20 ① 定案：UNO 插 PC 的 USB 口，PC 侧跑 duo_bridge_v1_5.py，
# 由 PC 把契约 1 的串口帧投影成契约 4 的 JSON POST 到看板 .20:8000/ingest。
#
# 本文件只是个启动器：参数校验 + 找 python + 转发给 duo_bridge_v1_5.py。
# 协议实现、node 白名单、队列/重试全在 py 里（一处实现，Duo 和 PC 共用）。
#
# 用法（在 B\ 目录下，或任意目录用 -File 指全路径）：
#   powershell -NoProfile -ExecutionPolicy Bypass -File .\bridge_host_pc.ps1 -Com COM11 -Node milky-a
#   powershell -NoProfile -ExecutionPolicy Bypass -File .\bridge_host_pc.ps1 -ListCom
#   .\bridge_host_pc.ps1 -Com COM11 -Node milky-b -Url http://192.168.5.20:8000/ingest
#
# 注意：本机若没装 pyserial，py 会提示 `python -m pip install pyserial`。

[CmdletBinding()]
param(
    [string]$Com   = "",                                # 例 COM11；留空交给 py 自动探测
    [int]   $Baud  = 115200,
    [string]$Url   = "http://192.168.5.20:8000/ingest",
    [string]$Node  = "milky-a",
    [string]$Cards = "A1B2C3D4",
    [switch]$ListCom,
    [string]$Python = ""                                # 指定解释器；留空自动找
)

$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$py   = Join-Path $here "duo_bridge_v1_5.py"

function Write-Head($s) { Write-Host ""; Write-Host "== $s" -ForegroundColor Cyan }

# ---------------------------------------------------------------- 列串口

if ($ListCom) {
    Write-Head "串口列表"
    $names = [System.IO.Ports.SerialPort]::GetPortNames() | Sort-Object
    if (-not $names) {
        Write-Host "  没枚举到任何 COM 口。" -ForegroundColor Yellow
        Write-Host "  → UNO 是否用**数据线**(非充电线)插在 PC 上？"
        Write-Host "  → 设备管理器 → 端口(COM 和 LPT) 里有没有 CH340？没驱动先装 CH341SER。"
        exit 2
    }
    foreach ($n in $names) {
        $desc = ""
        try {
            $d = Get-CimInstance Win32_PnPEntity |
                 Where-Object { $_.Name -match [regex]::Escape($n) } |
                 Select-Object -First 1
            if ($d) { $desc = $d.Name }
        } catch { }
        Write-Host ("  {0,-8} {1}" -f $n, $desc)
    }
    Write-Host ""
    Write-Host "挑 CH340/Arduino 那一行，然后：" -ForegroundColor Gray
    Write-Host "  .\bridge_host_pc.ps1 -Com COM11 -Node milky-a" -ForegroundColor Gray
    exit 0
}

# ---------------------------------------------------------------- 前置检查

Write-Head "环境"
Write-Host "  script : $here"
Write-Host "  host   : $env:COMPUTERNAME  ($([System.Environment]::OSVersion.VersionString))"

if (-not (Test-Path $py)) {
    Write-Host "  找不到 duo_bridge_v1_5.py（应和本脚本同目录）：$py" -ForegroundColor Red
    exit 3
}

# 找 python：先 -Python，再 PATH 里的 python/py -3
if (-not $Python) {
    foreach ($cand in @("python", "py")) {
        $cmd = Get-Command $cand -ErrorAction SilentlyContinue
        if ($cmd) { $Python = $cmd.Source; break }
    }
}
if (-not $Python) {
    Write-Host "  没找到 python。装 3.x 后重试，或用 -Python C:\...\python.exe 指定。" -ForegroundColor Red
    exit 3
}
Write-Host "  python : $Python"

# COM 口存在性先验（省得 py 里报一长串）
if ($Com) {
    $have = [System.IO.Ports.SerialPort]::GetPortNames()
    if ($have -notcontains $Com.ToUpper()) {
        Write-Host "  $Com 当前不存在。现有哪些：" -ForegroundColor Yellow
        if ($have) { $have | ForEach-Object { Write-Host "    $_" } }
        else { Write-Host "    （一个都没有 —— 先 -ListCom 排查）" }
        Write-Host "  仍然要试就加 -Com $Com 但需端口出现；否则换口。" -ForegroundColor Gray
        exit 4
    }
    Write-Host "  com    : $Com @ $Baud"
} else {
    Write-Host "  com    : 自动探测（py 侧优先 CH340/Arduino）"
}

# 防止两个宿主抢同一个口（Windows 上第二个会 open 失败，日志很难看）
$running = Get-CimInstance Win32_Process -Filter "Name like '%python%'" -ErrorAction SilentlyContinue |
           Where-Object { $_.CommandLine -and $_.CommandLine -match "duo_bridge_v1_5" }
if ($running) {
    Write-Host "  已有一个 duo_bridge_v1_5 在跑（PID $($running.ProcessId -join ',')）。" -ForegroundColor Yellow
    Write-Host "  串口是独占的，先停掉它再启动（或换一个口）。" -ForegroundColor Yellow
    exit 5
}

Write-Head "启动"
$argv = @($py, "--baud", "$Baud", "--url", $Url, "--node", $Node, "--cards", $Cards)
if ($Com) { $argv += @("--port", $Com.ToUpper()) }

Write-Host ("  " + $Python + " " + ($argv -join " ")) -ForegroundColor Gray
Write-Host "  Ctrl+C 退出。" -ForegroundColor Gray
Write-Host ""

& $Python @argv
exit $LASTEXITCODE
