# bridge_host_pc.ps1 -- ① 路线：PC 侧串口宿主（纯 PowerShell，不依赖 Python）
#
# 链路：UNO ──USB(COM6)──> 本脚本 ──HTTP──> 看板/N0 /ingest
#
# 用法：
#   powershell -NoProfile -ExecutionPolicy Bypass -File .\bridge_host_pc.ps1 -Com COM6 -Url http://127.0.0.1:8000/ingest -Node milky-a
#   powershell ... -File .\bridge_host_pc.ps1 -ListCom
#
# 帧协议（契约 1，ASCII 行帧）：
#   收 @E,t,h,smoke,flame,light[,sound[,rst]]  -> env
#   收 @A,<lv>,<src>                          -> alarm  (args:[lv,src])
#   收 @C,<passes>                            -> count
#   收 @D,<open>                              -> door
#   收 @R,<UID>                               -> rfid（白名单判定，回 @L,<ms>）
#   每 10 s 发 @Q；35 s 无任何回执 -> [LINK] DEAD（只打印，不退出）
#
# 契约 4 口径：env 数值化（nan/inf/空 -> null）；count:null 表示"上电以来从未检测到人"（本脚本不产生）

param(
    [string]$Com   = "COM6",
    [int]$Baud     = 115200,
    [string]$Url   = "http://127.0.0.1:8000/ingest",
    [string]$Node  = "milky-a",
    [string]$Cards = "A1B2C3D4",
    [int]$LockMs   = 3000,
    [int]$HbSec    = 10,
    [int]$DeadSec  = 35,
    [switch]$ListCom
)

if ($ListCom) {
    [System.IO.Ports.SerialPort]::GetPortNames() | Sort-Object
    exit 0
}

# ---- node 归一（与 v1.5 同规则）----
$canon = @("milky-a","milky-b","milky-c","milky-d")
$alias = @{ "nodea"="milky-a"; "nodeb"="milky-b"; "nodec"="milky-c"; "noded"="milky-d" }
$n = $Node.Trim().ToLower()
if ($canon -contains $n) { $Node = $n }
elseif ($alias.ContainsKey($n)) { Write-Host ("[WARN] NODE={0} 是旧别名，归一为 {1}" -f $Node, $alias[$n]) -ForegroundColor Yellow; $Node = $alias[$n] }
else { Write-Host ("NODE='{0}' 不在白名单 {1}，退出" -f $Node, ($canon -join "/")) -ForegroundColor Red; exit 2 }

$cardSet = @{}
foreach ($c in $Cards.Split(",")) { if ($c.Trim()) { $cardSet[$c.Trim().ToUpper()] = $true } }

$logFile = Join-Path (Split-Path -Parent $PSScriptRoot) ("bridge_pc_{0:yyyyMMdd_HHmmss}.log" -f (Get-Date))
function Log([string]$s) {
    $line = "{0}  {1}" -f (Get-Date -Format "HH:mm:ss.fff"), $s
    Write-Host $line
    try { Add-Content -Path $logFile -Value $line -Encoding UTF8 } catch { }
}

function ToNum($s, [switch]$Float) {
    if ($null -eq $s) { return $null }
    $t = "$s".Trim()
    if ($t -eq "" -or $t -match '^(?i)(nan|na|null|-|\+?inf|-inf)$') { return $null }
    $d = 0.0
    if (-not [double]::TryParse($t, [ref]$d)) { return $null }
    if ([double]::IsNaN($d) -or [double]::IsInfinity($d)) { return $null }
    if ($Float) { return [math]::Round($d, 1) }
    return [int][math]::Round($d)
}

function Ts { return [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds() / 1000.0 }

$stats = @{ posted = 0; failed = 0 }
function PostJson($obj) {
    $body = $obj | ConvertTo-Json -Compress -Depth 4
    try {
        Invoke-RestMethod -Uri $Url -Method Post -Body $body -ContentType "application/json" -TimeoutSec 2 | Out-Null
        $stats.posted++
        return $true
    } catch {
        $stats.failed++
        Log ("[post] " + $_.Exception.Message)
        return $false
    }
}

# ---- 打开串口 ----
Write-Host "== 环境 ==" -ForegroundColor Cyan
Write-Host ("  host : {0}" -f $env:COMPUTERNAME)
Write-Host ("  com  : {0} @ {1} 8N1" -f $Com, $Baud)
Write-Host ("  url  : {0}" -f $Url)
Write-Host ("  node : {0}" -f $Node)
Write-Host ("  log  : {0}" -f $logFile)
Write-Host ""

$sp = New-Object System.IO.Ports.SerialPort $Com, $Baud, "None", 8, "One"
$sp.ReadTimeout = 300
$sp.NewLine = "`n"
try { $sp.Open() } catch {
    Write-Host ("[FAIL] 打不开 {0}：{1}" -f $Com, $_.Exception.Message) -ForegroundColor Red
    exit 1
}
Write-Host "[OK] 串口已打开，Ctrl+C 退出" -ForegroundColor Green
Start-Sleep -Milliseconds 2000
try { $sp.DiscardInBuffer() } catch { }
try { $sp.WriteLine("@M,0") ; $sp.WriteLine("@Q") } catch { }

# ---- 主循环 ----
$lastRx = Get-Date
$lastHb = Get-Date
$dead = $false
$lastPasses = $null
$needReopen = $false

function Reopen-Serial {
    param($port)
    try { $port.Close() } catch { }
    Start-Sleep -Milliseconds 600
    for ($i = 1; $i -le 3; $i++) {
        try {
            $port.Open()
            try { $port.DiscardInBuffer() } catch { }
            Start-Sleep -Milliseconds 1200          # 等 UNO 复位
            try { $port.WriteLine("@M,0"); $port.WriteLine("@Q") } catch { }
            return $true
        } catch {
            Start-Sleep -Milliseconds 800
        }
    }
    return $false
}

try {
    while ($true) {
        $now = Get-Date

        # 串口掉过 -> 尝试重连（拔插 UNO 后必须重新 Open，句柄已失效）
        if ($needReopen) {
            Log "[serial] 尝试重连 $Com ..."
            if (Reopen-Serial $sp) {
                $needReopen = $false
                $lastRx = Get-Date
                Log "[serial] 重连成功"
            } else {
                Log "[serial] 重连失败，3 秒后再试"
                Start-Sleep -Seconds 3
                continue
            }
        }

        # 心跳（10 s）：先判死，再发 @Q
        if (($now - $lastHb).TotalSeconds -ge $HbSec) {
            $lastHb = $now
            if (($now - $lastRx).TotalSeconds -gt $DeadSec -and -not $dead) {
                Log ("[LINK] DEAD  ({0:N0}s 无回执)" -f ($now - $lastRx).TotalSeconds)
                $dead = $true
            }
            try { $sp.WriteLine("@Q") } catch { Log "[send] 写串口失败 -> 标记重连"; $needReopen = $true }
            PostJson ([ordered]@{ type="heartbeat"; node=$Node; ts=(Ts)
                                  link=$(if($dead){"dead"}else{"ok"})
                                  posted=$stats.posted; failed=$stats.failed }) | Out-Null
        }

        # 读一行
        $raw = $null
        try { $raw = $sp.ReadLine() } catch [System.TimeoutException] { }
        catch { $needReopen = $true; Start-Sleep -Milliseconds 300 }
        if (-not $raw) { continue }
        $raw = $raw.Trim()
        if (-not $raw -or -not $raw.StartsWith("@")) { continue }

        $lastRx = Get-Date
        if ($dead) { $dead = $false; Log "[LINK] OK 串口恢复" }
        Log "[rx] $raw"

        $f = $raw.Substring(1).Split(",")
        $tag = $f[0]

        switch ($tag) {
            "E" {
                if ($f.Count -ge 6) {
                    $ev = [ordered]@{ type="env"; node=$Node; ts=(Ts)
                        t=(ToNum $f[1] -Float); h=(ToNum $f[2] -Float)
                        smoke=(ToNum $f[3]); flame=(ToNum $f[4]); light=(ToNum $f[5]) }
                    if ($f.Count -ge 7) { $ev["sound"] = ToNum $f[6] }
                    if ($f.Count -ge 8) { $ev["rst"]   = ToNum $f[7] }
                    PostJson $ev | Out-Null
                }
            }
            "A" {
                $lv = 0; [int]::TryParse($f[1], [ref]$lv) | Out-Null
                if ($lv -lt 0 -or $lv -gt 2) { $lv = 0 }
                $src = "$($f[2])".Trim().ToUpper()
                if (@("NONE","SMOKE","FLAME","TEMP") -notcontains $src) { $src = "NONE" }
                PostJson ([ordered]@{ type="alarm"; node=$Node; ts=(Ts); args=@($lv,$src) }) | Out-Null
            }
            "C" {
                $v = ToNum $f[1]
                if ($null -ne $v) {
                    $lastPasses = $v
                    PostJson ([ordered]@{ type="count"; node=$Node; ts=(Ts); passes=$v }) | Out-Null
                }
            }
            "D" {
                $v = ToNum $f[1]
                PostJson ([ordered]@{ type="door"; node=$Node; ts=(Ts); open=$v }) | Out-Null
            }
            "R" {
                $uid = "$($f[1])".Trim().ToUpper()
                $ok  = $cardSet.ContainsKey($uid)
                Log ("[RFID] {0} {1}" -f $uid, $(if($ok){"ALLOW"}else{"DENY"}))
                try { $sp.WriteLine($(if($ok){"@L,$LockMs"}else{"@L,0"})) } catch { Log "[send] @L 失败" }
                $ev = [ordered]@{ type="rfid"; node=$Node; ts=(Ts); uid=$uid; ok=$ok }
                if (-not $ok) { $ev["buzzer_level"]="deny"; $ev["pattern_ms"]="80x2/400" }
                PostJson $ev | Out-Null
            }
            default { Log "[warn] 未知帧类型 '$tag'（忽略）" }
        }
    }
}
finally {
    try { $sp.Close() } catch { }
    Write-Host ""
    Write-Host ("[bye] posted={0} failed={1}" -f $stats.posted, $stats.failed) -ForegroundColor Gray
}
