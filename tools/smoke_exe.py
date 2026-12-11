"""Smoke-тест exe: запустить, дождаться окна, закрыть.

Путь к exe - аргумент, DIASPAS_EXE или dist/Diaspas.exe от корня проекта:
скрипт не привязан к одному компьютеру и работает в CI.
"""
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_raw = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("DIASPAS_EXE")
EXE = str(Path(_raw)) if _raw else str(ROOT / "dist" / "Diaspas.exe")

FIND_WINDOW = r'''
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type @"
using System;
using System.Text;
using System.Runtime.InteropServices;
public class W {
    [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc cb, IntPtr p);
    [DllImport("user32.dll")] public static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
    [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
    public delegate bool EnumProc(IntPtr h, IntPtr p);
}
"@
$found = @()
$cb = [W+EnumProc]{ param($h, $p)
    $sb = New-Object System.Text.StringBuilder 256
    [W]::GetWindowText($h, $sb, 256) | Out-Null
    $t = $sb.ToString()
    if ($t -match "Diaspas") {
        $script:found += ("handle={0} visible={1} title='{2}'" -f $h, [W]::IsWindowVisible($h), $t)
    }
    return $true
}
[W]::EnumWindows($cb, [IntPtr]::Zero) | Out-Null
if ($found) { $found } else { "окон с Diaspas нет" }
'''


def _window_report() -> str:
    """Отчёт PowerShell об окнах Diaspas; пустой вывод не роняет печать.

    encoding/errors вместо text=True: PowerShell на русской Windows пишет
    OEM-кодовку консоли (cp866), а PYTHONUTF8=1 из debug.bat заставил бы
    text-режим декодировать её как UTF-8 - UnicodeDecodeError в потоке
    читателя оставляет stdout=None. Скрипт переключает вывод на UTF-8,
    а errors="replace" страхует остальные источники.
    """
    out = subprocess.run(["powershell", "-NoProfile", "-Command", FIND_WINDOW],
                         capture_output=True, encoding="utf-8",
                         errors="replace", timeout=30)
    return ((out.stdout or "").strip() or (out.stderr or "").strip()
            or "нет вывода")


if __name__ == "__main__":
    proc = subprocess.Popen([EXE])
    print(f"запущен PID {proc.pid}")
    time.sleep(8)
    if proc.poll() is not None:
        print(f"УПАЛ, код {proc.returncode}")
        sys.exit(1)
    print("процесс жив")
    print(_window_report())
    # PyInstaller onefile = два процесса (bootstrap + приложение): убиваем
    # дерево, иначе дочерний сиротеет с висящим окном
    subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                   capture_output=True, timeout=20)
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        pass
    print(f"закрыт, poll={proc.poll()}")
    if proc.poll() is None:
        print("ОШИБКА: процесс не завершился")
        sys.exit(1)
