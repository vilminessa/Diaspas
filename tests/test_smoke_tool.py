"""tools/smoke_exe.py: вывод PowerShell не роняет smoke на не-UTF-8 байтах.

PowerShell на русской Windows пишет OEM-кодовку (cp866). С PYTHONUTF8=1
(debug.bat, CI) text=True декодировал её как UTF-8: UnicodeDecodeError в
потоке читателя, stdout=None и AttributeError на .strip(). Теперь запуск
идёт с encoding="utf-8", errors="replace", а пустой вывод подменяется
строкой - отчёт всегда есть.
"""

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools import smoke_exe  # noqa: E402

NON_UTF8 = "окон с Diaspas нет".encode("cp866")


def _fake_run(raw: bytes, stderr: str = ""):
    """Как настоящий subprocess.run с encoding/errors: декодирует вывод."""
    def run(cmd, **kwargs):
        assert kwargs.get("capture_output") is True
        encoding = kwargs.get("encoding") or "utf-8"
        errors = kwargs.get("errors") or "strict"
        return subprocess.CompletedProcess(
            cmd, 0, stdout=raw.decode(encoding, errors), stderr=stderr)
    return run


def test_non_utf8_bytes_do_not_raise(monkeypatch):
    """cp866-байты: без encoding/errors был бы UnicodeDecodeError."""
    monkeypatch.setattr(smoke_exe.subprocess, "run", _fake_run(NON_UTF8))
    report = smoke_exe._window_report()
    assert report


def test_none_stdout_falls_back_to_stderr(monkeypatch):
    """Поток читателя упал - stdout=None, но stderr ещё печатается."""
    def run(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 0, stdout=None,
                                          stderr="ошибка PowerShell")
    monkeypatch.setattr(smoke_exe.subprocess, "run", run)
    assert smoke_exe._window_report() == "ошибка PowerShell"


def test_empty_output_is_not_empty_string(monkeypatch):
    monkeypatch.setattr(smoke_exe.subprocess, "run",
                        _fake_run(b"", stderr=""))
    assert smoke_exe._window_report() == "нет вывода"


def test_powershell_forces_utf8_output():
    """Скрипт сам переключает вывод на UTF-8 - источник байтов, а не догадка."""
    assert "[Console]::OutputEncoding" in smoke_exe.FIND_WINDOW
