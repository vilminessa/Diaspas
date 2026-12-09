"""Автоподбор рабочей стратегии: перебор стратегий одной повышенной сессией.

Стратегии берутся из установки как есть: ``general*.bat`` во Flowseal и
``preset*.cmd`` в win-bundle (см. presets.available_strategies) - перебор
для winws-layout иначе вообще не запускался.

Идея из service.bat (12. Run Tests) и Synfronia: каждая стратегия
запускается, прогоняется по целям, результат пишется по ходу - карточка
рисует «7/12» и точки стратегий прямо во время прогона, обрыв не теряет
уже измеренное.

Отличие от Run Tests: цели - наши (Discord, YouTube, EA, Ubisoft), а не
список в targets.txt, и прогресс доступен вызывающему коду.

Перебор идёт внутри service.run_action (одна повышенная сессия): построчный
UAC на каждую стратегию был бы невыносим.
"""

from __future__ import annotations

import json
import os
import subprocess
import threading
import time
from pathlib import Path

from . import paths, service

# Без CREATE_NO_WINDOW schtasks от GUI-сборки создавал бы
# мигающее окно консоли при каждом /Query, /End, /Run.
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
# -- помощник (PowerShell) -------------------------------------------------
# Тот же контракт, что у service_runner: request.json -> result-<token>.json,
# промежуточные итоги - progress-<token>.json.
_SELECT_SOURCE = r'''
param(
    [Parameter(Mandatory = $true)][string]$Work,
    [switch]$Register
)
$ErrorActionPreference = "SilentlyContinue"
function LG($m) {
    try { Add-Content -Path (Join-Path $Work "runner.log") -Value ("{0} {1}" -f (Get-Date -Format "HH:mm:ss"), $m) -Encoding ASCII } catch { }
}
LG "select boot register=$Register"

if ($Register) {
    try {
        $ps = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
        $ps1 = Join-Path $Work "selector.ps1"
        $action = New-ScheduledTaskAction -Execute $ps -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$ps1`" -Work `"$Work`""
        $trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).Date
        $principal = New-ScheduledTaskPrincipal -UserId ("{0}\{1}" -f $env:USERDOMAIN, $env:USERNAME) -RunLevel Highest
        $settings = New-ScheduledTaskSettingsSet -MultipleInstances Parallel -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
        Register-ScheduledTask -TaskName "DiaspasSelector" -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Force | Out-Null
        LG "select task registered"
    } catch { LG "select register failed: $($_.Exception.Message)"; exit 1 }
    exit 0
}

$token = "0"
$root = ""
$configs = @()
try {
    $req = Get-Content (Join-Path $Work "request.json") -Raw -Encoding UTF8 | ConvertFrom-Json
    $token = "$($req.token)"
    $root = "$($req.root)"
    $configs = @($req.configs)
    $stopOnFull = [bool]$req.stop_on_full
    LG "select req token=$token configs=$($configs.Count) stop_on_full=$stopOnFull"
} catch { LG "select request failed: $($_.Exception.Message)" }

$outPath = Join-Path $Work ("result-" + $token + ".json")
$ProgressPath = Join-Path $Work ("progress-" + $token + ".json")
$CancelPath = Join-Path $Work "cancel.flag"

function Finish($Payload) {
    try {
        $tmp = "$outPath.tmp"
        $Payload | ConvertTo-Json -Depth 8 | Set-Content -Path $tmp -Encoding UTF8
        Move-Item -Path $tmp -Destination $outPath -Force
        LG "select result written"
    } catch { LG "select result failed: $($_.Exception.Message)" }
}
function Write-Progress($Payload) {
    try {
        $tmp = "$ProgressPath.tmp"
        $Payload | ConvertTo-Json -Depth 8 | Set-Content -Path $tmp -Encoding UTF8
        Move-Item -Path $tmp -Destination $ProgressPath -Force
    } catch { }
}
function Test-Cancel { return (Test-Path $CancelPath) }

$env:NO_UPDATE_CHECK = "1"

function Stop-Winws {
    # оба бинаря: 1.x - winws.exe, zapret 2.0.0+ - winws2.exe
    Get-Process -Name "winws","winws2" -ErrorAction SilentlyContinue | Stop-Process -Force
    Start-Sleep -Milliseconds 500
}

function Test-Http {
    param([string]$Url, [int]$Timeout = 5)
    $Curl = "$env:SystemRoot\System32\curl.exe"
    if (-not (Test-Path $Curl)) { $Curl = "curl.exe" }
    $sw = [Diagnostics.Stopwatch]::StartNew()
    $code = & $Curl -sS -o NUL -m $Timeout --connect-timeout $Timeout --ssl-no-revoke -w "%{http_code}" $Url 2>$null
    $exit = $LASTEXITCODE
    $ms = [int]$sw.ElapsedMilliseconds
    $code = ("$code").Trim()
    if (($exit -eq 0) -and $code -and ($code -ne "000")) {
        return [PSCustomObject]@{ ok = $true; ms = $ms; why = "" }
    }
    $why = "timeout"
    if ($exit -eq 35 -or $exit -eq 56) { $why = "tls" }
    elseif ($exit -eq 7 -or $exit -eq 28) { $why = "conn" }
    return [PSCustomObject]@{ ok = $false; ms = $ms; why = $why }
}

# Цели - те же, что в core/probes.py: группы, а не отдельные URL, чтобы
# результат читался «Discord ok, EA fail» и совпадал с карточкой GUI.
# Медиа-цели Discord (media/images-ext) здесь НЕ входят намеренно:
# их глушит провайдер по IP и никакая стратегия это не лечит, а наличие
# в переборе сделало бы stop_on_full недостижимым - подбор никогда не
# нашёл бы «полную» стратегию. Медиа меряют обычные пробы (core/probes.py).
$Targets = @(
    @{ g = "discord"; n = "web";   u = "https://discord.com/" },
    @{ g = "discord"; n = "api";   u = "https://discord.com/api/gateway" },
    @{ g = "youtube"; n = "web";   u = "https://www.youtube.com/" },
    @{ g = "youtube"; n = "media"; u = "https://redirector.googlevideo.com/videoplayback" },
    @{ g = "ea";      n = "acc";   u = "https://accounts.ea.com/" },
    @{ g = "ea";      n = "id";    u = "https://signin.ea.com/p/ui/identity" },
    @{ g = "ubisoft"; n = "acct";  u = "https://account.ubisoft.com/" }
)

function Measure-All {
    $results = @()
    $good = 0
    foreach ($t in $Targets) {
        $r = Test-Http $t.u 5
        $results += [PSCustomObject]@{ group = $t.g; name = $t.n; ok = [bool]$r.ok; ms = [int]$r.ms; why = "$($r.why)" }
        if ($r.ok) { $good++ }
    }
    $state = "partial"
    if ($good -eq $Targets.Count) { $state = "full" } elseif ($good -eq 0) { $state = "none" }
    return [PSCustomObject]@{ state = $state; count = $good; total = $Targets.Count; targets = $results }
}

$results = @()
$done = 0
$total = $configs.Count
$best = $null
$early = $false
try {
    foreach ($cfg in $configs) {
        if (Test-Cancel) { LG "select cancelled at $done"; break }
        $name = "$cfg"
        $bat = Join-Path $Root $name
        Stop-Winws
        if (-not (Test-Path $bat)) {
            $results += [PSCustomObject]@{ name = $name; ok = $false; error = "missing"; state = "none"; count = 0; total = 0; targets = @() }
            $done++
            Write-Progress ([PSCustomObject]@{ done = $done; total = $total; best = $best; results = $results })
            continue
        }
        Start-Process -FilePath "cmd.exe" -ArgumentList "/c `"$bat`"" -WorkingDirectory $Root -WindowStyle Hidden | Out-Null
        $up = $false
        for ($i = 0; $i -lt 30 -and -not $up; $i++) {
            if (Get-Process -Name "winws","winws2" -ErrorAction SilentlyContinue) { $up = $true } else { Start-Sleep -Milliseconds 300 }
        }
        if ($up) {
            Get-Process -Name "winws","winws2" -ErrorAction SilentlyContinue | ForEach-Object {
                if ($_.MainWindowHandle -ne 0) {
                    Add-Type -Namespace Diasp -Name Win -MemberDefinition '[DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int n);' -ErrorAction SilentlyContinue
                    [Diasp.Win]::ShowWindow($_.MainWindowHandle, 0) | Out-Null
                }
            }
            Start-Sleep -Milliseconds 900
            $m = Measure-All
            if ($m.state -eq "none") { Start-Sleep -Milliseconds 600; $m = Measure-All }
        } else {
            $m = [PSCustomObject]@{ state = "none"; count = 0; total = $Targets.Count; targets = @() }
        }
        $row = [PSCustomObject]@{ name = $name; ok = ($m.state -eq "full"); state = $m.state; count = $m.count; total = $m.total; targets = $m.targets; error = "" }
        $results += $row
        if ($row.ok -and (-not $best)) { $best = $name }
        $done++
        Write-Progress ([PSCustomObject]@{ done = $done; total = $total; best = $best; results = $results })
        LG "select $name -> $($m.state) $($m.count)/$($m.total)"
        # Авто-режиму не нужен полный рейтинг: первая полностью рабочая
        # стратегия и есть ответ, остальные прогоны только тянут время.
        if ($row.ok -and $stopOnFull) {
            LG "select stop on first full"
            $early = $true
            break
        }
    }
} finally {
    Stop-Winws
}

Finish ([PSCustomObject]@{ ok = $true; action = "select"; best = $best; results = $results; done = $done; total = $total; early = $early })
'''


def _work_dir() -> Path:
    d = service.work_dir()
    return d


def _best_cache_path() -> Path:
    """{app}/strategy-cache.json: лучшая стратегия ПО УСТАНОВКЕ.

    Приём Synfronia: версии zapret живут по-своему (1.9.x и 1.10.x
    различаются набором стратегий), поэтому выбор, сделанный для 1.10.3,
    нельзя подмешивать 1.10.2. Ключ - стабильный id установки (см.
    installs.uid_of), а не путь: переименование папки раньше теряло подбор.
    """
    return paths.app_dir() / "strategy-cache.json"


def _cache_key(install: str) -> str:
    """Ключ кэша для установки: uid, а для чужих папок - путь."""
    from . import installs
    try:
        return installs.uid_of(str(install))
    except Exception:  # noqa: BLE001 - кэш не должен рвать перебор
        return str(install)


# Кэш читают и пишут разные нити (UI, перебор, миграция при старте):
# read-modify-write без замка терял бы параллельную запись.
_CACHE_LOCK = threading.Lock()


def _cache_tmp(path: Path) -> Path:
    """Временный файл записи кэша: свой на процесс.

    Нити внутри процесса сериализует _CACHE_LOCK, а два запущенных
    экземпляра Diaspas с общим tmp-именем затирали бы друг друга.
    """
    return path.with_name(path.name + f".{os.getpid()}.tmp")


def _read_cache() -> dict:
    """Сырые данные кэша; отсутствие или порча файла - пустой словарь.

    utf-8-sig: BOM от внешнего редактора - не повреждение (то же правило,
    что у settings.json в paths.read_settings).
    """
    try:
        data = json.loads(_best_cache_path().read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_cache(data: dict) -> bool:
    """Атомарная запись кэша; False - не удалось (вызывающего не рвём)."""
    path = _best_cache_path()
    tmp = _cache_tmp(path)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                       encoding="utf-8")
        tmp.replace(path)
        return True
    except OSError as exc:
        from . import log as dlog
        dlog.warning(f"strategy-cache.json не записан: {exc}")
        return False


def _checked(entry: dict) -> int:
    """Метка времени записи кэша (0 - поля нет или оно битое)."""
    try:
        return int(entry.get("checked") or 0)
    except (TypeError, ValueError):
        return 0


def _entry(install: str) -> dict | None:
    data = _read_cache()
    key = _cache_key(install)
    entry = data.get(key)
    if entry is None:
        entry = data.get(str(install))        # наследие: ключом был путь
    return entry if isinstance(entry, dict) else None


def load_best(install: str, max_age: float | None = None) -> str | None:
    """Лучшая стратегия, подобранная для этой установки ранее.

    max_age (секунды) - TTL: подбор был час назад, а с тех пор DPI мог
    измениться, сеть могла смениться. UI подсказывает stale-результат с
    пометкой «подобран давно», а не выдаёт его за свежий.
    """
    entry = _entry(install)
    if not entry:
        return None
    name = entry.get("strategy")
    if not name:
        return None
    if max_age is not None:
        checked = int(entry.get("checked") or 0)
        if checked and (time.time() - checked) > max_age:
            return None
    return str(name)


def best_age(install: str) -> float | None:
    """Сколько секунд назад был подбор; None - кэша нет."""
    entry = _entry(install)
    if not entry:
        return None
    checked = int(entry.get("checked") or 0)
    if not checked:
        return None
    return max(0.0, time.time() - checked)


def save_best(install: str, strategy: str) -> None:
    """Запомнить лучшую стратегию для установки (не для всех сразу)."""
    key = _cache_key(install)
    with _CACHE_LOCK:
        data = _read_cache()
        data[key] = {"strategy": str(strategy), "checked": int(time.time())}
        if key != str(install):
            # миграция: прежняя запись по пути больше не нужна
            data.pop(str(install), None)
        _write_cache(data)


def migrate_cache() -> list[str]:
    """Переписать ключи-пути кэша подбора на id установок.

    Наследие: до появления uid запись лежала под абсолютным путём. Пока
    папка на месте, чтение ещё находит её (_entry), но перенос или
    переименование меняет путь - и подбор терялся. Реестр установок знает
    прежний путь и id, поэтому запись переезжает под id (как настройки в
    paths.migrate_settings). Возвращает список выполненных миграций
    («путь → id») для журнала.
    """
    from . import installs
    changes: list[str] = []
    with _CACHE_LOCK:
        data = _read_cache()
        for key, entry in list(data.items()):
            if not isinstance(entry, dict):
                continue
            try:
                uid = installs.uid_of(key)
            except Exception:  # noqa: BLE001 - миграция не должна рвать запуск
                continue
            # key мог быть путём в другом написании (C:/x, хвостовой слэш):
            # это не миграция, а нормализация - не трогаем и не логируем
            if not uid or uid == str(Path(key)):
                continue
            merged = data.get(uid)
            if not isinstance(merged, dict):
                merged = {}
                data[uid] = merged
            # Недостающие поля - из старой записи по пути.
            for field, value in entry.items():
                merged.setdefault(field, value)
            # Конфликт strategy/checked решает свежесть, а не порядок
            # ключей: запись по пути могла быть обновлена позже uid-записи
            # (копия папки, ручная правка JSON).
            if _checked(entry) > _checked(merged):
                merged.update({k: entry[k] for k in ("strategy", "checked")
                               if k in entry})
            del data[key]
            changes.append(f"ключ-путь кэша подбора {key} → {uid}")
        if changes and not _write_cache(data):
            return []
    return changes


def _write_selector() -> Path:
    path = _work_dir() / "selector.ps1"
    try:
        path.write_text(_SELECT_SOURCE, encoding="utf-8", newline="\n")
    except OSError:
        pass
    return path


def _register() -> bool:
    import ctypes
    import os
    import subprocess

    runner = _write_selector()
    ps = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                      r"System32\WindowsPowerShell\v1.0\powershell.exe")
    params = (f'-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden '
              f'-File "{runner}" -Work "{runner.parent}" -Register')
    shell = ctypes.windll.shell32
    try:
        code = shell.ShellExecuteW(None, "runas", ps, params, None, 1) or 0
    except (OSError, ValueError):
        return False
    if code <= 32:
        return False
    schtasks = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                            "System32", "schtasks.exe")
    for _ in range(30):
        try:
            out = subprocess.run([schtasks, "/Query", "/TN", "DiaspasSelector"],
                                 capture_output=True, timeout=25,
                                 creationflags=_NO_WINDOW)
            if out.returncode == 0:
                return True
        except (OSError, subprocess.SubprocessError):
            break
        time.sleep(0.5)
    return False


# was_running последнего перебора: close_answer (закрытие окна) должен
# знать, возвращать ли службу, если потребитель не дошёл до своего
# finally (процесс окна умер или задачу добили).
_last_was_running: bool | None = None


def last_was_running() -> bool | None:
    """Была ли служба запущена до последнего перебора (None - перебора не было)."""
    return _last_was_running


def run(root, strategies: list[str] | None = None, log=None,
        on_progress=None, wait: float = 600.0,
        stop_on_full: bool = False) -> dict | None:
    """Перебрать стратегии, вернуть {ok, best, results} или None (нет прав).

    strategies - имена файлов; по умолчанию все general*.bat из root.
    on_progress(dict) получает промежуточные итоги: done/total/best/results.
    stop_on_full - остановиться на первой стратегии, закрышей все цели
    (авто-режиму рейтинг не нужен, а полный перебор стоит минуты).
    """
    import ctypes
    import os
    import subprocess

    global _last_was_running

    root = Path(root)
    from . import installs
    from . import presets as presets_mod

    info = installs.detect_layout(root)
    # стратегии win-bundle лежат рядом с winws.exe, а не в корне релиза:
    # помощник обязан запускать их из той папки, где они нашлись
    exec_root = (info["winws_dir"] or root
                 if info["layout"] == installs.LAYOUT_WINWS else root)
    names = (strategies if strategies is not None
             else presets_mod.available_strategies(root))
    if not names:
        return {"ok": False, "error": "в папке нет стратегий "
                                      "(general*.bat или preset*.cmd)"}

    work = _work_dir()
    runner = _write_selector()
    for stale in (list(work.glob("result-*.json*"))
                  + list(work.glob("progress-*.json*"))
                  + [work / "cancel.flag", work / "runner.log"]):
        try:
            stale.unlink()
        except OSError:
            pass

    token = str(int(time.time() * 1000))
    req = {"action": "select", "token": token, "root": str(exec_root),
           "configs": names, "stop_on_full": bool(stop_on_full)}
    try:
        (work / "request.json").write_text(
            json.dumps(req, ensure_ascii=False), encoding="utf-8")
    except OSError as exc:
        if log:
            log("error", str(exc))
        return {"ok": False, "error": str(exc)}

    schtasks = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                            "System32", "schtasks.exe")

    def task_ok() -> bool:
        try:
            out = subprocess.run([schtasks, "/Query", "/TN", "DiaspasSelector"],
                                 capture_output=True, timeout=25,
                                 creationflags=_NO_WINDOW)
            return out.returncode == 0
        except (OSError, subprocess.SubprocessError):
            return False

    have_task = task_ok()
    if not have_task:
        if log:
            log("info", "регистрация задачи перебора (запрос прав)...")
        have_task = _register()
    if not have_task:
        # запасной путь: одна повышенная сессия на весь перебор
        ps = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                          r"System32\WindowsPowerShell\v1.0\powershell.exe")
        params = (f'-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden '
                  f'-File "{runner}" -Work "{work}"')
        shell = ctypes.windll.shell32
        try:
            launched = (shell.ShellExecuteW(None, "runas", ps, params, None, 1)
                        or 0) > 32
        except (OSError, ValueError):
            launched = False
        if not launched:
            return None
    else:
        subprocess.run([schtasks, "/End", "/TN", "DiaspasSelector"],
                       capture_output=True, timeout=25,
                       creationflags=_NO_WINDOW)
        time.sleep(1.0)
        started = False
        for _ in range(3):
            out = subprocess.run([schtasks, "/Run", "/TN", "DiaspasSelector"],
                                 capture_output=True, timeout=30,
                                 creationflags=_NO_WINDOW)
            if out.returncode == 0:
                started = True
                break
            time.sleep(1.5)
        if not started:
            return {"ok": False, "error": "задача перебора не стартовала"}

    # Перебор гасит winws в конце (finally помощника) - служба уходит в
    # STOPPED. Запоминаем состояние, чтобы не оставить ПК без обхода.
    was_running = service.state().running
    _last_was_running = was_running

    data = _wait_result(work, token, wait, log=log,
                        on_progress=on_progress, restore=was_running)
    if data and data.get("ok"):
        # Помощник отдаёт «первая подошедшая»: порядок файлов в папке к
        # качеству не относится. Итог пересчитывается по замерам -
        # число ответивших целей, затем средний отклик.
        recomputed = pick_best(data)
        if recomputed and recomputed != data.get("best"):
            if log:
                log("info", f"перебор: лучшая пересчитана "
                            f"{data.get('best')!r} → {recomputed!r}")
            data["best"] = recomputed
        # лучшая стратегия запоминается для ЭТОЙ установки: при переключении
        # версии подбор не подмешает чужой результат
        if data.get("best"):
            save_best(str(root), str(data["best"]))
    return data


def cancel() -> None:
    """Попросить помощник остановиться между стратегиями."""
    flag = _work_dir() / "cancel.flag"
    try:
        flag.write_text("1", encoding="ascii")
    except OSError:
        pass


def stop_task() -> bool:
    """Остановить задачу перебора жёстко (прерывание закрытием окна).

    cancel.flag работает между стратегиями (~5 с), но если потребителя
    нет или он висит, закрытие окна не может ждать - задачу гасим.
    """
    schtasks = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                            "System32", "schtasks.exe")
    try:
        out = subprocess.run([schtasks, "/End", "/TN", "DiaspasSelector"],
                             capture_output=True, timeout=25,
                             creationflags=_NO_WINDOW)
        return out.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def is_active(timeout: float = 8.0) -> bool:
    """Идёт ли перебор прямо сейчас, даже если окна-потребителя нет.

    Два признака: задача DiaspasSelector в состоянии Running (имя
    состояния в Get-ScheduledTask всегда английское - байтовая сверка
    безопасна на любой локали) или свежий runner.log (fallback на
    ShellExecuteW-запуск, где задачи нет вовсе).
    """
    ps = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                      r"System32\WindowsPowerShell\v1.0\powershell.exe")
    try:
        out = subprocess.run(
            [ps, "-NoProfile", "-Command",
             "(Get-ScheduledTask -TaskName DiaspasSelector "
             "-ErrorAction SilentlyContinue).State"],
            capture_output=True, timeout=timeout,
            creationflags=_NO_WINDOW)
        if b"Running" in (out.stdout or b""):
            return True
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        mtime = (_work_dir() / "runner.log").stat().st_mtime
        return (time.time() - mtime) < 10
    except OSError:
        return False


def read_progress() -> dict | None:
    """Свежий progress-*.json последнего перебора.

    Нужен окну, открывшемуся ПОСЛЕ старта перебора: потребителя (который
    держал result и слал события select_progress) уже нет, но карточка
    «Перебор стратегий» должна показывать ход и давать «Отменить».
    """
    work = _work_dir()
    try:
        files = [p for p in work.glob("progress-*.json")
                 if p.is_file()]
        files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError:
        return None
    for path in files:
        data = _read(path)
        if data is not None:
            return data
    return None


def _wait_result(work: Path, token: str, wait: float, log=None,
                 on_progress=None, restore: bool = False) -> dict | None:
    path = work / f"result-{token}.json"
    progress_path = work / f"progress-{token}.json"
    deadline = time.time() + wait
    last = None
    try:
        while time.time() < deadline:
            data = _read(path)
            if data is not None:
                for stale in (path, progress_path):
                    try:
                        stale.unlink()
                    except OSError:
                        pass
                if log:
                    log("info", f"перебор завершён: лучшая {data.get('best')!r}")
                return data
            if on_progress is not None:
                cur = _read(progress_path)
                if cur is not None and cur != last:
                    last = cur
                    try:
                        on_progress(cur)
                    except Exception:  # noqa: BLE001
                        pass
            time.sleep(0.3)
        if log:
            log("error", "перебор не уложился в отведённое время")
        return None
    finally:
        # Всегда (успех, таймаут, исключение) возвращаем обход, если он был
        if restore and not service.state().running:
            if log:
                log("info", "восстановление службы после перебора")
            service.start(log=log)


def _read(path: Path):
    # utf-8-sig: PowerShell 5.1 пишет UTF-8 с BOM (см. core/service._read_json)
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None


def avg_ms(row: dict) -> float:
    """Средний отклик по целям строки (0, если замеров нет)."""
    values = [int(t.get("ms") or 0) for t in (row.get("targets") or [])
              if t.get("ok")]
    return round(sum(values) / len(values), 1) if values else 0.0


def pick_best(result: dict) -> str | None:
    """Лучшая стратегия по факту замеров, а не «первая подошедшая».

    Помощник перебора возвращает первую стратегию с full - порядок
    файлов в папке к качеству не относится. Здесь критерии: сначала
    число ответивших целей (partial лучше, чем ничего), затем средний
    отклик: две рабочие стратегии различаются тем, сколько секунд
    пользователь ждёт рукопожатие.
    """
    rows = [r for r in (result.get("results") or [])
            if isinstance(r, dict) and r.get("name")]
    if not rows:
        return result.get("best") or None
    def key(row):
        return (-int(row.get("count") or 0),
                avg_ms(row) if avg_ms(row) > 0 else 10 ** 9,
                str(row.get("name")))
    best = min(rows, key=key)
    if int(best.get("count") or 0) == 0:
        return None
    return str(best.get("name"))


def failed_names(result: dict) -> list[str]:
    """Стратегии, которые не дали полного обхода - для повторного перебора."""
    return [str(row.get("name")) for row in (result.get("results") or [])
            if isinstance(row, dict) and row.get("name")
            and row.get("state") != "full"]


def summarize(result: dict, root) -> list[dict]:
    """Строки для таблицы: имя, метка, состояние, счёт, цели группами."""
    from .paths import strategy_label as _lbl
    rows = []
    for row in result.get("results") or []:
        targets = row.get("targets") or []
        groups: dict[str, str] = {}
        for t in targets:
            g = str(t.get("group") or "?")
            if not t.get("ok"):
                groups[g] = "-"          # один сбой - вся группа сбой
            elif groups.get(g) != "-":
                groups[g] = "+"
        rows.append({
            "file": row.get("name"),
            "label": _lbl(str(row.get("name") or "")),
            "state": row.get("state"),
            "count": int(row.get("count") or 0),
            "total": int(row.get("total") or 0),
            "ms": avg_ms(row),
            "groups": groups,
            "best": row.get("name") == result.get("best"),
        })
    return rows
