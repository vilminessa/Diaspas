# Interactive service.bat driver (runs elevated inside the Z2 worker queue).
# Reads stdout char-by-char, answers every prompt:
#   main menu "(0-13):"        -> "1"  (Reinstall Service)
#   strategy picker "(0-N...)" -> "11" (general (ALT11).bat)
#   "Press any key" pause      -> Enter
#   main menu again            -> "0"  (Exit)
# Everything is appended to z2_servicebat.log. Hard timeout70s.
$ErrorActionPreference = 'SilentlyContinue'
$dir = 'C:\Users\VilmiPcc\AppData\Local\Temp\opencode'
$sbLog = Join-Path $dir 'z2_servicebat.log'
$SB = Join-Path $env:LOCALAPPDATA 'Diaspas\zapret\zapret-discord-youtube-2.0.0\service.bat'

Add-Content -Path $sbLog -Value '=== interactive driver start ==='

$job = Start-Job -ScriptBlock {
    param($sbPath, $blog)
    $ErrorActionPreference = 'SilentlyContinue'
    function Out([string]$m) { Add-Content -Path $blog -Value $m }

    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = 'cmd.exe'
    $psi.Arguments = '/c "' + $sbPath + '" admin'
    $psi.UseShellExecute = $false
    $psi.RedirectStandardInput = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $false
    $psi.CreateNoWindow = $true
    $p = [System.Diagnostics.Process]::Start($psi)

    $state = 0   #0 menu->1,1 picker->11,2 (pause handled globally),3 menu->0
    $buf = ''
    $deadline = (Get-Date).AddSeconds(55)
    while ((Get-Date) -lt $deadline) {
        $ch = $p.StandardOutput.Read()
        if ($ch -lt 0) { break }
        $buf += [char]$ch
        if ($buf -match 'Press any key to continue') {
            Out $buf
            Out '[driver] pause -> Enter'
            $p.StandardInput.WriteLine('')
            $buf = ''
            continue
        }
        if ($state -eq 0 -and $buf -match 'Select option \(0-13\):') {
            Out $buf
            Out '[driver] menu -> send 1 (Install)'
            $p.StandardInput.WriteLine('1')
            $state = 1; $buf = ''
            continue
        }
        if ($state -eq 1 -and $buf -match 'Select option \(0-\d+, default: 0\):') {
            Out $buf
            Out '[driver] picker -> send 11 (ALT11)'
            $p.StandardInput.WriteLine('11')
            $state = 2; $buf = ''
            continue
        }
        if ($state -ge 2 -and $buf -match 'Select option \(0-13\):') {
            Out $buf
            Out '[driver] menu after install -> send 0 (Exit)'
            $p.StandardInput.WriteLine('0')
            $state = 4; $buf = ''
            continue
        }
        if ($buf.Length -gt 8000) { Out $buf; $buf = '' }
    }
    if ($buf) { Out $buf }
    try { $p.StandardInput.Close() } catch { }
    if (-not $p.WaitForExit(15000)) {
        Out '[driver] child did not exit - taskkill'
        & taskkill /F /T /PID $p.Id | Out-Null
    }
    Out ('[driver] child rc=' + $p.ExitCode + ' state=' + $state)
} -ArgumentList $SB, $sbLog

if (Wait-Job -Job $job -Timeout 70) {
    Receive-Job -Job $job | Out-Null
    Remove-Job -Job $job
} else {
    Add-Content -Path $sbLog -Value '[driver] JOB TIMEOUT - killing'
    Stop-Job -Job $job
    Remove-Job -Job $job -Force
    Get-CimInstance Win32_Process -Filter "Name='cmd.exe'" | ForEach-Object {
        $cl = $_.CommandLine
        if ($cl -and $cl -match 'zapret-discord-youtube-2[.]0[.]0[\\]service[.]bat') {
            taskkill /F /T /PID $_.ProcessId | Out-Null
        }
    }
}

$found = [bool](Select-String -Path $sbLog -Pattern 'Final args' -SimpleMatch -Quiet)
Add-Content -Path $sbLog -Value ('=== interactive driver end; Final args found: ' + $found + ' ===')
if ($found) { exit 0 } else { exit 1 }
