# find_boards.ps1 -- 一条命令查出两块 Duo 现在的 IP
#
# 用法（在电脑上）：
#   powershell -NoProfile -ExecutionPolicy Bypass -File .\find_boards.ps1
#
# 原理：Duo 的 MAC 是固定的（我们自己改的），所以按 MAC 反查 IP，
#       即使 IP 变了也不会认错板子。
# 依赖：Windows 自带 arp 命令，不用装任何东西。
#
# 如果显示"未找到"：
#   1) 板子是否上电、网线是否插在路由器 LAN 口
#   2) 先 ping 一下已知的旧地址刷新 ARP 表：ping 192.168.5.7
#   3) 本机是否和板子同网段（ipconfig 看 IPv4 前三段）

param(
    [string]$Prefix = "192.168.5."
)

$known = [ordered]@{
    "02-01-0a" = "milkv-a"
    "02-01-0b" = "milkv-b"
}

$rows = New-Object System.Collections.ArrayList

# 先把网关 ping 一下，逼路由器回包，刷新 ARP 表
$gw = "$Prefix" + "1"
$null = ping -n 1 -w 300 $gw

$arp = arp -a
foreach ($line in $arp) {
    if ($line -match '(\d{1,3}(?:\.\d{1,3}){3})\s+([0-9a-fA-F]{2}(?:-[0-9a-fA-F]{2}){5})') {
        $ip  = $Matches[1]
        $mac = $Matches[2].ToLower()
        foreach ($k in $known.Keys) {
            if ($mac.StartsWith($k)) {
                [void]$rows.Add([pscustomobject]@{
                    Board = $known[$k]
                    IP    = $ip
                    MAC   = $mac
                    SSH   = "ssh root@$ip"
                })
            }
        }
    }
}

if ($rows.Count -eq 0) {
    Write-Host "未找到两块 Duo。" -ForegroundColor Yellow
    Write-Host "排查顺序："
    Write-Host "  1) 板子通电了吗？蓝灯不闪 = 没起来"
    Write-Host "  2) 网线插在路由器 LAN 口吗（不是 WAN）"
    Write-Host "  3) 先 ping 一次旧地址刷新 ARP 表，例如： ping 192.168.5.7"
    Write-Host "  4) 本机 IP 是否同网段： ipconfig"
    exit 1
}

Write-Host ""
Write-Host "=== 当前 Duo 节点 ===" -ForegroundColor Green
$rows | Format-Table -AutoSize

Write-Host "提示："
foreach ($r in $rows) {
    Write-Host ("  连 {0}： ssh root@{1}" -f $r.Board, $r.IP)
}
Write-Host "  登录后先敲 hostname 确认是哪块板，别敲错"

# ---- 本机（看板）IP：每次实验前必须核对，它会随 DHCP 变 ----
Write-Host ""
Write-Host "=== 本机（看板）地址 ===" -ForegroundColor Green
$pcIp = $null
$pat = ([regex]::Escape($Prefix)) + '\d{1,3}'
foreach ($line in (ipconfig)) {
    if ($line -match "($pat)") {
        $pcIp = $Matches[1]
        break
    }
}
if (-not $pcIp) {
    Write-Host ("  未找到 {0}x 段的本机地址，用 ipconfig 手工确认" -f $Prefix) -ForegroundColor Yellow
} else {
    Write-Host ("  PC_IP = {0}" -f $pcIp) -ForegroundColor Cyan
    Write-Host ""
    Write-Host "  板子上跑采集脚本时用这条（可直接复制）：" -ForegroundColor Cyan
    Write-Host ("    DASH_URL=http://{0}:8000/ingest python3 beta_count_report.py" -f $pcIp)
    Write-Host ("    DASH_URL=http://{0}:8000/ingest NODE=nodeB python3 beta_count_report.py" -f $pcIp)
    Write-Host ""
    Write-Host "  测完务必验证没有发送失败： grep -c \"post\" <日志文件>   （必须为 0）" -ForegroundColor Yellow
}




