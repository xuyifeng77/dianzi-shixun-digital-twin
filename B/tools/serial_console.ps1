# serial_console.ps1 -- 极简串口终端（不用装 PuTTY）
#
# 用途：USB-TTL 接 Duo 的串口，登录板子看 IP / 改配置 / 救砖。
#
# 用法：
#   cd D:\DSHworkspace\01-电子实训B岗\team-repo
#   powershell -NoProfile -ExecutionPolicy Bypass -File .\B\tools\serial_console.ps1 -ListCom
#   powershell -NoProfile -ExecutionPolicy Bypass -File .\B\tools\serial_console.ps1 -Com COM5
#
# 退出：按 Ctrl + ]  （不要用 Ctrl+C）
#
# 接线（USB-TTL 四根杜邦线 -> Duo 底板四针 3V3/RX/TX/GND）：
#   黑(GND) -> GND
#   白(RXD) -> TX     ← 交叉
#   绿(TXD) -> RX     ← 交叉
#   红(VCC) -> 不接
#
# 登录：提示 "milkv-a login:" 输 root，回车；密码 milkv（不显示是正常的）

param(
    [string]$Com = "",
    [int]$Baud = 115200,
    [switch]$ListCom
)

$VIRTUAL = @("CNCA0","CNCB0","COM50","COM51")   # 本机 com0com 虚拟口，别选

if ($ListCom) {
    $ports = [System.IO.Ports.SerialPort]::GetPortNames() | Sort-Object
    foreach ($p in $ports) {
        $mark = if ($VIRTUAL -contains $p) { "   <- com0com 虚拟口，别选" } else { "" }
        Write-Host ("{0}{1}" -f $p, $mark)
    }
    exit 0
}

if (-not $Com) {
    $ports = [System.IO.Ports.SerialPort]::GetPortNames() | Sort-Object
    Write-Host "当前串口：" -ForegroundColor Yellow
    foreach ($p in $ports) {
        $mark = if ($VIRTUAL -contains $p) { "   <- com0com 虚拟口，别选" } else { "" }
        Write-Host ("  {0}{1}" -f $p, $mark)
    }
    Write-Host ""
    Write-Host "请用 -Com 指定（插上 USB-TTL 后新出现的那个口）" -ForegroundColor Yellow
    exit 1
}

$sp = New-Object System.IO.Ports.SerialPort $Com, $Baud, "None", 8, "One"
$sp.ReadTimeout = 50
$sp.WriteTimeout = 500
try {
    $sp.Open()
} catch {
    Write-Host ("[FAIL] 打不开 {0}：{1}" -f $Com, $_.Exception.Message) -ForegroundColor Red
    Write-Host "       常见原因：口被 PuTTY / Arduino 串口监视器占着" -ForegroundColor Yellow
    exit 1
}

Write-Host ("[OK] 已打开 {0} @ {1} 8N1" -f $Com, $Baud) -ForegroundColor Green
Write-Host "     登录：root / milkv（密码不显示是正常的）" -ForegroundColor Gray
Write-Host "     退出：Ctrl + ]" -ForegroundColor Gray
Write-Host "     按一下回车看板子有没有输出" -ForegroundColor Gray
Write-Host ""

$lastByte = Get-Date
try {
    while ($true) {
        # 1) 有数据就打印（不换行，保持原始流）
        $n = 0
        try { $n = $sp.BytesToRead } catch { break }
        if ($n -gt 0) {
            try {
                $s = $sp.ReadExisting()
                Write-Host -NoNewline $s
                $lastByte = Get-Date
            } catch { break }
        }

        # 2) 有按键就发出去
        if ([Console]::KeyAvailable) {
            $k = [Console]::ReadKey($true)
            if (($k.Key -eq [ConsoleKey]::OemCloseBrackets) -and
                (([Console]::Modifiers -band [ConsoleModifiers]::Control) -ne 0)) {
                break
            }
            try { $sp.Write($k.KeyChar.ToString()) } catch { break }
        }

        Start-Sleep -Milliseconds 10
    }
}
finally {
    try { $sp.Close() } catch { }
    Write-Host ""
    Write-Host "[bye] 串口已关闭" -ForegroundColor Gray
}
