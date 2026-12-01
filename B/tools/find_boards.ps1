# find_boards.ps1 -- 一条命令查出两块 Duo 现在的 IP（换网段也能用）
#
# 用法（在电脑上，任意目录）：
#   powershell -NoProfile -ExecutionPolicy Bypass -File .\find_boards.ps1
#   powershell ... -File .\find_boards.ps1 -Prefix 192.168.1.      # 手动指定网段
#   powershell ... -File .\find_boards.ps1 -NoSweep                # 只查 ARP 表，不扫网段（快）
#   powershell ... -File .\find_boards.ps1 -Full                   # 扫全段 1-254（仅私有网段用）
#
# ⚠️ 默认只扫 .1-.64 与 .200-.254（常见 DHCP 区间）。
#    校园网是 10.x 大网段，全段扫会扫到别人网段，答辩现场请用 -NoSweep。
#
# 原理：两块 Duo 的 MAC 是我们自己改的、固定不变：
#       02:01:0a:00:00:0a = milky-a ；02:01:0b:00:00:0b = milky-b
#       所以不管路由器和网段怎么变，按 MAC 反查 IP 就不会认错板子。
#
# 换到新场地时：
#   1) 板子和电脑接到**同一个路由器**（或同一交换机）
#   2) 直接跑本脚本（不传参数），它会自动取本机网段
#   3) 若显示"未找到"：先看网线/上电，再用 USB-TTL 串口进去看 IP（见 README 排障）

param(
    [string]$Prefix = "",
    [int]$TimeoutMs = 150,
    [switch]$NoSweep,
    [switch]$Full
)

$known = [ordered]@{
    "02-01-0a" = "milky-a"
    "02-01-0b" = "milky-b"
}

# ---------------------------------------------------------------- 本机网段
function Get-PcIpv4 {
    foreach ($line in (ipconfig)) {
        if ($line -match '(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})') {
            $ip = $Matches[1]
            if ($ip -notlike '127.*' -and $ip -notlike '169.254.*' -and $ip -notlike '0.*') {
                return $ip
            }
        }
    }
    return $null
}

$pcIp = Get-PcIpv4
if (-not $Prefix) {
    if ($pcIp) {
        $parts = $pcIp.Split('.')
        $Prefix = "$($parts[0]).$($parts[1]).$($parts[2])."
    } else {
        Write-Host "找不到本机 IPv4，请用 -Prefix 手工指定网段（如 -Prefix 192.168.1.）" -ForegroundColor Red
        exit 1
    }
}

Write-Host ""
Write-Host "=== 本机 ===" -ForegroundColor Cyan
Write-Host ("  PC_IP  = {0}" -f $(if ($pcIp) { $pcIp } else { "未知" }))
Write-Host ("  网段   = {0}0/24" -f $Prefix)

# ---------------------------------------------------------------- 扫 ARP
function Get-Boards {
    $found = [ordered]@{}
    foreach ($line in (arp -a)) {
        if ($line -match '(\d{1,3}(?:\.\d{1,3}){3})\s+([0-9a-fA-F]{2}(?:-[0-9a-fA-F]{2}){5})') {
            $ip  = $Matches[1]
            $mac = $Matches[2].ToLower()
            foreach ($k in $known.Keys) {
                if ($mac.StartsWith($k)) { $found[$known[$k]] = [pscustomobject]@{ IP = $ip; MAC = $mac } }
            }
        }
    }
    return $found
}

# 先 ping 网关，逼路由器回包刷新 ARP
$null = ping -n 1 -w 400 ("{0}1" -f $Prefix) 2>&1

$found = Get-Boards

# 没找全就扫一遍 /24（约 10-40 s）
if ($found.Count -lt 2 -and -not $NoSweep) {
    Write-Host ""
    Write-Host ("  未找全，开始扫 {0}1-254 （约 10-40 秒）..." -f $Prefix) -ForegroundColor Yellow
    # 默认只扫常见 DHCP 区间（.1-.64 / .200-.254），避免在校园网/别人网段上全段扫
    $targets = if ($Full) { 1..254 } else { (@(1..64) + @(200..254)) }
    Write-Host ("    扫 {0} 个地址（-Full 可扫全段；答辩现场建议用 -NoSweep）" -f $targets.Count) -ForegroundColor DarkGray
    $n = 0
    foreach ($i in $targets) {
        $null = ping -n 1 -w $TimeoutMs ("{0}{1}" -f $Prefix, $i) 2>&1
        $n++
        if ($n % 40 -eq 0) { Write-Host ("    ...{0}/{1}" -f $n, $targets.Count) -ForegroundColor DarkGray }
    }
    $found = Get-Boards
}

Write-Host ""
Write-Host "=== 找到的 Duo ===" -ForegroundColor Green
if ($found.Count -eq 0) {
    Write-Host "  一台都没找到。" -ForegroundColor Red
    Write-Host ""
    Write-Host "  依次检查：" -ForegroundColor Yellow
    Write-Host "   1) 板子是否上电（绿灯闪）"
    Write-Host "   2) 网线是否插在路由器的 LAN 口（不是 WAN）"
    Write-Host "   3) 电脑和板子是否连的同一个路由器"
    Write-Host "   4) 还不行就用 USB-TTL 串口进去看：ip -4 addr show eth0"
} else {
    foreach ($k in $found.Keys) {
        Write-Host ("  {0,-9} {1,-16} {2}" -f $k, $found[$k].IP, $found[$k].MAC)
    }
}

# ---------------------------------------------------------------- 现成命令
if ($found.Count -gt 0) {
    Write-Host ""
    Write-Host "=== 可直接复制的命令 ===" -ForegroundColor Cyan
    foreach ($k in $found.Keys) {
        Write-Host ("  ssh root@{0}" -f $found[$k].IP)
    }
    if ($pcIp) {
        Write-Host ""
        Write-Host "  看板地址（DASH_URL）：" -ForegroundColor Cyan
        Write-Host ("    DASH_URL=http://{0}:8000/ingest python3 duo_bridge_v1_5.py" -f $pcIp)
        Write-Host ("    DASH_URL=http://{0}:8000/ingest NODE=milky-b python3 duo_bridge_v1_5.py" -f $pcIp)
    }
    Write-Host ""
    Write-Host "  注意：换网段后板子 IP 会变，Windows 防火墙那条 8000 端口规则若按 IP 放行会失效，" -ForegroundColor Yellow
    Write-Host "        需改成按「本地子网」放行（见 README 排障）。" -ForegroundColor Yellow
}

Write-Host ""
