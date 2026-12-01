# rtt_pc.ps1 -- T5a：@Q 往返时延（Windows 版，不依赖 Python）
#
# 口径（共享/17 待交清单 B-5）：UNO 插 PC 的 COM 口，连发 20 次 @Q，报 min / median / max。
#
# 用法：
#   powershell -NoProfile -ExecutionPolicy Bypass -File .\rtt_pc.ps1
#   powershell ... -File .\rtt_pc.ps1 -Com COM11
#   powershell ... -File .\rtt_pc.ps1 -Com COM11 -Count 20 -Raw
#   powershell ... -File .\rtt_pc.ps1 -ListCom          # 先看有哪些串口
#
# 判读：
#   · 中位数 <= 50 ms  -> 串口链路正常（115200 下 30 B 理论 <5 ms，开销主要在固件）
#   · 中位数 ~2000 ms  -> 固件是"每 2 s 才回一次"，量化到了 @E 周期，
#                          这不是链路慢，报告里要写清楚（看多次采样的最小值）
#   · 出现 timeout     -> 数一下丢包率，>10% 说明线/驱动/波特率有问题
#
# 退出码：0 正常；1 串口打不开；2 全部超时。

param(
    [string]$Com = "",
    [int]$Baud = 115200,
    [int]$Count = 20,
    [int]$TimeoutMs = 2500,
    [switch]$Raw,
    [switch]$ListCom
)

if ($ListCom) {
    [System.IO.Ports.SerialPort]::GetPortNames() | Sort-Object
    exit 0
}

# ---- 选口：优先 CH340/Arduino 常见口，否则第一个 ----
# 这台机器装过 com0com 虚拟串口（CNCA0/CNCB0、COM50/51），它们永远"打得开"但永远没有数据。
# 所以不自动挑"第一个口"，只认 COM11；其余情况必须显式 -Com，避免白等。
$VIRTUAL = @("CNCA0","CNCB0","COM50","COM51")
if (-not $Com) {
    $ports = [System.IO.Ports.SerialPort]::GetPortNames() | Sort-Object
    $real  = $ports | Where-Object { $VIRTUAL -notcontains $_ }
    if (-not $ports) {
        Write-Host "[FAIL] 没找到任何串口，检查 UNO 是否插上、驱动是否装" -ForegroundColor Red
        exit 1
    }
    if ($real -contains "COM11") {
        $Com = "COM11"
        Write-Host "[info] 自动选口：COM11" -ForegroundColor Yellow
    } else {
        Write-Host "[STOP] 没找到 COM11，请显式指定 -Com。" -ForegroundColor Red
        Write-Host ""
        Write-Host "  当前串口：" -ForegroundColor Yellow
        foreach ($p in $ports) {
            $mark = if ($VIRTUAL -contains $p) { "  <- com0com 虚拟口，别选" } else { "" }
            Write-Host ("    {0}{1}" -f $p, $mark)
        }
        Write-Host ""
        Write-Host "  插上 UNO 后重跑 -ListCom，出现的新口就是它，然后：" -ForegroundColor Yellow
        Write-Host "    powershell -NoProfile -ExecutionPolicy Bypass -File .\rtt_pc.ps1 -Com COMx -Count 20 -Raw"
        exit 1
    }
}

Write-Host ("[cfg] COM={0}  BAUD={1}  COUNT={2}  TIMEOUT={3}ms" -f $Com, $Baud, $Count, $TimeoutMs) -ForegroundColor Cyan

# ---- 打开串口 ----
$sp = New-Object System.IO.Ports.SerialPort $Com, $Baud, "None", 8, "One"
$sp.ReadTimeout = 300
$sp.NewLine = "`n"
try { $sp.Open() } catch {
    Write-Host ("[FAIL] 打不开 {0}：{1}" -f $Com, $_.Exception.Message) -ForegroundColor Red
    Write-Host "       常见原因：串口被 Arduino 串口监视器/别的程序占着；或驱动没装" -ForegroundColor Yellow
    exit 1
}
Start-Sleep -Milliseconds 2000          # UNO 复位（DTR 会重启板子）
$sp.DiscardInBuffer()
Start-Sleep -Milliseconds 300
$sp.DiscardInBuffer()
Write-Host "[info] 串口已打开，开始测..." -ForegroundColor Green
Write-Host ""

$rtts = New-Object System.Collections.ArrayList
$timeouts = 0

for ($i = 1; $i -le $Count; $i++) {
    # 关键：先清空接收缓冲，否则固件每 2 s 主动发的 @E 会被误当成"对 @Q 的响应"，
    # 测出接近 0 ms 的假数（2026-12-01 实测踩过：20 次里有 8 次是这种）。
    try { $sp.DiscardInBuffer() } catch { }
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    try { $sp.WriteLine("@Q") } catch { Write-Host "  写串口失败" -ForegroundColor Red; break }

    $got = $false
    $line = ""
    while ($sw.ElapsedMilliseconds -lt $TimeoutMs) {
        try {
            $line = $sp.ReadLine()
            if ($line -and $line.Trim().StartsWith("@")) { $got = $true; break }
        } catch [System.TimeoutException] { }
        catch { break }
    }
    $sw.Stop()

    if ($got) {
        $ms = $sw.Elapsed.TotalMilliseconds
        [void]$rtts.Add($ms)
        if ($Raw) { Write-Host ("  #{0,2}  {1,7:N1} ms   <- {2}" -f $i, $ms, $line.Trim()) }
        else { Write-Host ("  #{0,2}  {1,7:N1} ms" -f $i, $ms) }
    } else {
        $timeouts++
        Write-Host ("  #{0,2}  TIMEOUT" -f $i) -ForegroundColor Yellow
    }
    Start-Sleep -Milliseconds 120
}

try { $sp.Close() } catch { }

Write-Host ""
Write-Host "=== 结果 ===" -ForegroundColor Green
if ($rtts.Count -eq 0) {
    Write-Host "  全部超时：检查 UNO 固件是否在跑、波特率是否 115200、TX/RX 是否接反" -ForegroundColor Red
    exit 2
}

$sorted = $rtts | Sort-Object
$n = $sorted.Count
$min = $sorted[0]
$max = $sorted[$n-1]
$median = if ($n % 2 -eq 1) { $sorted[($n-1)/2] } else { ($sorted[$n/2 - 1] + $sorted[$n/2]) / 2 }
$mean = ($rtts | Measure-Object -Average).Average

Write-Host ("  n        = {0} / {1}（timeout {2}）" -f $n, $Count, $timeouts)
Write-Host ("  min      = {0:N1} ms" -f $min)
Write-Host ("  median   = {0:N1} ms   <- T5a 报这个" -f $median) -ForegroundColor Cyan
Write-Host ("  max      = {0:N1} ms" -f $max)
Write-Host ("  mean     = {0:N1} ms" -f $mean)
Write-Host ""
if ($median -gt 1000) {
    Write-Host "  判读：中位数 >1000 ms，说明固件按 @E 的 2 s 周期回帧（量化误差），" -ForegroundColor Yellow
    Write-Host "        不是串口慢。报告里写「固件节拍限制」，并报最小值作链路下限。" -ForegroundColor Yellow
}
Write-Host ""
Write-Host "  填表一行：" -ForegroundColor Cyan
Write-Host ("  T5a   UNO↔PC({0})   n={1}   min={2:N1}  median={3:N1}  max={4:N1} ms   timeout={5}" -f $Com, $n, $min, $median, $max, $timeouts)
exit 0
