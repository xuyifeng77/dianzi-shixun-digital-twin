# pc_ingest_stub.ps1 -- minimal HTTP sink for board JSON (no Python needed)
#
# Usage (Windows PowerShell):
#   powershell -ExecutionPolicy Bypass -File .\pc_ingest_stub.ps1 -Port 8000
#
# Then on the board:
#   SERVER=http://<PC-IP>:8000/ingest python3 duo_bridge_v1_2.py
#
# Windows Firewall will ask once -> Allow.
# Raw TcpListener is used on purpose: no admin rights, no netsh urlacl needed.
# All console text is ASCII so it works in any code page.

param(
    [int]$Port = 8000,
    [string]$LogFile = ""
)
if (-not $LogFile) { $LogFile = Join-Path $PSScriptRoot "ingest_log.jsonl" }

try {
    $listener = New-Object System.Net.Sockets.TcpListener([System.Net.IPAddress]::Any, $Port)
    $listener.Start()
} catch {
    Write-Host "cannot listen on port $Port : $_"
    exit 1
}

Write-Host "listening on 0.0.0.0:$Port"
Write-Host "log file : $LogFile"
Write-Host "Ctrl+C to stop"

while ($true) {
    $client = $listener.AcceptTcpClient()
    try {
        $stream = $client.GetStream()
        $stream.ReadTimeout = 5000

        $ms = New-Object System.IO.MemoryStream
        $buf = New-Object byte[] 4096
        $headerEnd = -1
        $contentLen = 0

        while ($true) {
            $n = $stream.Read($buf, 0, $buf.Length)
            if ($n -le 0) { break }
            $ms.Write($buf, 0, $n)

            $arr = $ms.ToArray()
            $txt = [System.Text.Encoding]::ASCII.GetString($arr)
            $headerEnd = $txt.IndexOf("`r`n`r`n")
            if ($headerEnd -ge 0) {
                if ($txt -match "(?im)^Content-Length:\s*(\d+)") { $contentLen = [int]$Matches[1] }
                if ($arr.Length -ge ($headerEnd + 4 + $contentLen)) { break }
            }
        }

        $arr = $ms.ToArray()
        $txt = [System.Text.Encoding]::ASCII.GetString($arr)
        $sep = $txt.IndexOf("`r`n`r`n")
        $body = ""
        if ($sep -ge 0) {
            $start = $sep + 4
            if ($arr.Length -gt $start) {
                $body = [System.Text.Encoding]::UTF8.GetString($arr, $start, $arr.Length - $start)
            }
        }

        if ($body.Trim().Length -gt 0) {
            $stamp = Get-Date -Format "HH:mm:ss"
            Write-Host "$stamp  $body"
            Add-Content -Path $LogFile -Value $body -Encoding UTF8
        }

        $resp = [System.Text.Encoding]::ASCII.GetBytes("ok")
        $head = "HTTP/1.1 200 OK`r`nContent-Type: text/plain`r`nContent-Length: $($resp.Length)`r`nConnection: close`r`n`r`n"
        $hb = [System.Text.Encoding]::ASCII.GetBytes($head)
        $stream.Write($hb, 0, $hb.Length)
        $stream.Write($resp, 0, $resp.Length)
        $stream.Flush()
    } catch {
        Write-Host "err: $_"
    } finally {
        $client.Close()
    }
}
