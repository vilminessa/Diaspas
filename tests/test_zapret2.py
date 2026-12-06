"""Установка zapret 2.0.0+ (ядро zapret2): winws2.exe и своя сборка строки.

Проверяет, что раскладка релиза 2.0.0 (bin\\winws2.exe, относительные пути,
--chdir, переменные %YoutubeWS*%) распознаётся, разбирается и даёт строку
службы, отличимую от 1.x и при этом собранную как service.bat 2.0.0.
"""

import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import batparser, installs, strategies, youtube_ws  # noqa: E402
from core.batparser import BatParseError  # noqa: E402

# Раскладка релиза 2.0.0: пустые строки внутри аргументов (их пропускает
# for /f) и хвостовой код после ^-цепочки (его service.bat не читает).
V2_BAT = (
    '@echo off\r\n'
    'set "BIN=%~dp0bin\\"\r\n'
    'cd /d %BIN%\r\n'
    'start "zapret: x" /min "%BIN%winws2.exe" '
    '--wf-tcp-out=443,%GameFilterTCP% %YoutubeWSOptions% ^\r\n'
    '\r\n'
    '--blob=zero4:0x00000000 ^\r\n'
    '\r\n'
    '--template=i ^\r\n'
    '--ipset-exclude="%LISTS%ipset-exclude.txt" ^\r\n'
    '--new ^\r\n'
    '\r\n'
    '%YoutubeWSProfile% ^\r\n'
    '--name="Domain Quic" ^\r\n'
    '--hostlist="%LISTS%list-general.txt" ^\r\n'
    '--lua-init=@"%LUA%blobs.lua" ^\r\n'
    '--lua-desync=fake:blob=quic_google:repeats=4\r\n'
    '\r\n'
    'echo после цепочки быть не должно\r\n'
)


def make_v2(tmp_path: Path) -> Path:
    """Мини-установка 2.0.0: бинарь, списки и lua, на которые ссылаются."""
    for name in ("bin", "lists", "lua"):
        (tmp_path / name).mkdir(exist_ok=True)
    (tmp_path / "bin" / "winws2.exe").write_bytes(b"MZ")
    for rel in ("lists\\ipset-exclude.txt", "lists\\list-general.txt",
                "lua\\blobs.lua", "lua\\wssize-compensate.lua",
                "lua\\wssize-retry.lua"):
        (tmp_path / rel).write_text("", encoding="ascii")
    bat = tmp_path / "general (X).bat"
    bat.write_text(V2_BAT, encoding="utf-8")
    return bat


def test_winws2_prefix_cut_and_chdir(tmp_path):
    bat = make_v2(tmp_path)
    args = batparser.parse_strategy(bat)
    assert args.startswith(" --chdir --wf-tcp-out=443,1024-65535 ")
    # 2.0.0 не токенизирует: знак = остаётся (mergeargs в 1.x делал пробел)
    assert "--wf-tcp-out=443" in args
    assert "winws2" not in args            # префикс отрезан


def test_v2_relative_paths(tmp_path):
    """service.bat 2.0.0 подставляет .\\ и ..\\lists\\ (пути от bin)."""
    args = batparser.parse_strategy(make_v2(tmp_path))
    assert '..\\lists\\ipset-exclude.txt' in args
    assert '..\\lists\\list-general.txt' in args
    assert '..\\lua\\blobs.lua' in args
    # кавычки экранированы один раз в конце, как в ARGS:"=\\"
    assert '\\"..\\lists\\list-general.txt\\"' in args


def test_v2_chain_ends_on_line_without_caret(tmp_path):
    """Хвостовой код после ^-цепочки в аргументы не попадает."""
    args = batparser.parse_strategy(make_v2(tmp_path))
    assert "не должно" not in args
    assert "quic_google:repeats=4" in args  # последняя строка цепочки взята


def test_v2_youtube_ws_variables(tmp_path):
    """%YoutubeWS*% подставляются; дефолт - включённый ws-disorder."""
    args = batparser.parse_strategy(make_v2(tmp_path))
    assert "GooglevideoWS" in args
    assert "wssize-compensate.lua" in args
    assert "YoutubeWS" not in args

    youtube_ws.set_mode(tmp_path, "disabled")
    args = batparser.parse_strategy(make_v2(tmp_path))
    assert "GooglevideoWS" not in args
    assert "wssize-compensate.lua" not in args
    assert "YoutubeWS" not in args


def test_v2_leftover_variable_rejected(tmp_path):
    bat = make_v2(tmp_path)
    bat.write_text(V2_BAT.replace('%YoutubeWSOptions%', '%NEVERDEFINED%'),
                   encoding="utf-8")
    with pytest.raises(BatParseError):
        batparser.parse_strategy(bat)


def test_winws_command_points_to_winws2(tmp_path):
    make_v2(tmp_path)
    cmd = batparser.winws_command(tmp_path, "general (X).bat")
    assert cmd.startswith('"' + str(tmp_path / "bin" / "winws2.exe") + '"')
    assert '" --chdir ' in cmd


def test_winws_command_keeps_v1_name(tmp_path):
    """1.x: путь к bin\\winws.exe, без --chdir."""
    (tmp_path / "bin").mkdir()
    bat = tmp_path / "general (X).bat"
    bat.write_text('start "s" /min "%BIN%winws.exe" --wf-tcp=80\r\n',
                   encoding="utf-8")
    cmd = batparser.winws_command(tmp_path, "general (X).bat")
    assert cmd.startswith('"' + str(tmp_path / "bin" / "winws.exe") + '"')
    assert "--chdir" not in cmd


# -- раскладка установки -----------------------------------------------------

def test_detect_layout_winws2(tmp_path):
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "winws2.exe").write_bytes(b"MZ")
    (tmp_path / "general (ALT11).bat").write_text(V2_BAT, encoding="utf-8")
    info = installs.detect_layout(tmp_path)
    assert info["layout"] == installs.LAYOUT_FLOWSEAL
    assert Path(info["winws"]) == tmp_path / "bin" / "winws2.exe"


def test_integrity_names_missing_winws2(tmp_path):
    """Съеденный winws2.exe помечается как BIN/winws2.exe (ремонт из архива)."""
    make_v2(tmp_path)
    assert installs.integrity(tmp_path) == []

    (tmp_path / "bin" / "winws2.exe").unlink()
    missing = installs.integrity(tmp_path)
    assert "BIN/winws2.exe" in missing


def test_integrity_keeps_v1_name(tmp_path):
    """Старые установки по-прежнему ждут BIN/winws.exe."""
    (tmp_path / "bin").mkdir()
    bat = tmp_path / "general (X).bat"
    bat.write_text('start /min "%BIN%winws.exe" --hostlist="%LISTS%list.txt" '
                   '\r\n', encoding="utf-8")
    missing = installs.integrity(tmp_path)
    assert "BIN/winws.exe" in missing
    assert "BIN/winws2.exe" not in missing


# -- применимость к версии бинаря --------------------------------------------

def test_describe_marks_foreign_release_strategy(tmp_path):
    """Bat из 1.x в установке 2.0.0 разбирается, но applies=False.

    Имя бинаря в тексте есть, поэтому парсер молча выдаёт строку - вот
    только запускать её не на том бинаре нельзя. Окно подписывает такой
    пункт в селекторе, а не узнаёт об ошибке при применении.
    """
    make_v2(tmp_path)                       # bin\\winws2.exe + general (X).bat
    foreign = tmp_path / "general (OLD).bat"
    foreign.write_text('start "s" /min "%BIN%winws.exe" --wf-tcp=80\r\n',
                       encoding="utf-8")

    native = strategies.describe(tmp_path, "general (X).bat")
    assert native["ok"] and native["applies"] is True
    assert native["exe"] == "winws2.exe"

    old = strategies.describe(tmp_path, "general (OLD).bat")
    assert old["ok"], "чужой bat разбирается - применимость отдельно"
    assert old["applies"] is False
    assert old["exe"] == "winws.exe"


def test_applies_true_without_binary_to_compare(tmp_path):
    """Бинарь съел антивирус: не из чего считать - не запрещаем."""
    make_v2(tmp_path)
    (tmp_path / "bin" / "winws2.exe").unlink()
    assert strategies.applies(tmp_path, "general (X).bat") is True


def test_embedded_ps_sees_both_process_names():
    """Встроенные PS-скрипты ждут/гасят и winws (1.x), и winws2 (2.0.0+).

    Регрессия: на 2.0.0 перебор не видел поднявшийся процесс, а
    остановка службы не убивала winws2 - обход оставался висеть.
    """
    core_dir = Path(__file__).resolve().parents[1] / "core"
    call = re.compile(r'Get-Process\s+-Name\s+((?:"[^"]*"\s*,?\s*)+)')
    found: dict[str, list[list[str]]] = {}
    for path in sorted(core_dir.glob("*.py")):
        for m in call.finditer(path.read_text(encoding="utf-8")):
            names = re.findall(r'"([^"]*)"', m.group(1))
            if "winws" in names:
                found.setdefault(path.name, []).append(names)
    assert set(found) >= {"service.py", "autoselect.py"}, found
    for fname, calls in found.items():
        for names in calls:
            assert "winws2" in names, f"{fname}: {names} - winws2 не виден"
