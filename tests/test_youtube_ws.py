"""Значения YouTube WS (zapret 2.0.0+): повторяют service.bat байт в байт.

Ожидания сняты с реального релиза: ``cmd /c call service.bat load_youtube_ws``
печатал эти строки для каждого режима (см. tests/manual/run_youtube_ws_check.py
для сверки с конкретной установкой).
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import youtube_ws  # noqa: E402

BASE = ('--wf-tcp-empty=1 --ipcache-hostname=1 '
        '--lua-init=@"..\\lua\\wssize-compensate.lua" '
        '--lua-init=@"..\\lua\\wssize-retry.lua"')

PROFILE_HEAD = ('--name=GooglevideoWS --filter-tcp=443 '
                 '--hostlist-domains=googlevideo.com --payload=all --in-range=-s1 '
                 '--lua-desync=wssize_first_retry --lua-desync=wssize_compensate '
                 '--in-range=x --lua-desync=wssize:wsize=1:scale=1 '
                 '--payload=tls_client_hello ')
PROFILE_TAIL = ' --new'


def test_missing_file_is_default(tmp_path):
    """Файла нет -> дефолт апстрима ws-disorder (режим включён)."""
    assert youtube_ws.mode(tmp_path) == "ws-disorder"
    assert youtube_ws.enabled(tmp_path)
    assert youtube_ws.options(tmp_path) == BASE
    assert youtube_ws.profile(tmp_path).endswith(
        "--lua-desync=multidisorder:pos=1,midsld-1:ip_id=zero" + PROFILE_TAIL)


def test_disabled(tmp_path):
    assert youtube_ws.set_mode(tmp_path, "disabled")
    assert youtube_ws.mode(tmp_path) == "disabled"
    assert not youtube_ws.enabled(tmp_path)
    assert youtube_ws.options(tmp_path) == ""
    assert youtube_ws.profile(tmp_path) == ""


def test_ws_disorder(tmp_path):
    youtube_ws.set_mode(tmp_path, "ws-disorder")
    assert youtube_ws.options(tmp_path) == BASE
    assert youtube_ws.profile(tmp_path) == (
        PROFILE_HEAD + "--lua-desync=multidisorder:pos=1,midsld-1:ip_id=zero"
        + PROFILE_TAIL)


def test_ws_disorder2(tmp_path):
    youtube_ws.set_mode(tmp_path, "ws-disorder2")
    assert youtube_ws.profile(tmp_path) == (
        PROFILE_HEAD + "--lua-desync=multidisorder:pos=1,sld+2,midsld+2,"
        "endhost-3:ip_id=zero" + PROFILE_TAIL)


def test_ws_fake_has_extra_blob(tmp_path):
    """ws-fake - единственный режим с глобальным --blob (service.bat:893)."""
    youtube_ws.set_mode(tmp_path, "ws-fake")
    assert youtube_ws.options(tmp_path) == BASE + " --blob=gz:0x00000000"
    assert youtube_ws.profile(tmp_path) == (
        PROFILE_HEAD + "--lua-desync=fake:blob=gz:tcp_seq=-10000:tcp_ack=-66000:"
        "ip_id=zero:repeats=5 --lua-desync=multidisorder:pos=1,midsld:ip_id=zero"
        + PROFILE_TAIL)


def test_unknown_mode_is_disabled(tmp_path):
    """Неизвестный режим апстрим молча переводит в disabled."""
    (tmp_path / "utils").mkdir()
    (tmp_path / "utils" / "youtube_ws.enabled").write_text(
        "mode=ws-foo\r\n", encoding="ascii")
    assert youtube_ws.mode(tmp_path) == "disabled"
    assert youtube_ws.options(tmp_path) == ""


def test_garbage_file_is_disabled(tmp_path):
    (tmp_path / "utils").mkdir()
    (tmp_path / "utils" / "youtube_ws.enabled").write_text(
        "что попало\n", encoding="utf-8")
    assert youtube_ws.mode(tmp_path) == "disabled"


def test_set_mode_rejects_unknown(tmp_path):
    assert not youtube_ws.set_mode(tmp_path, "ws-foo")
    assert youtube_ws.mode(tmp_path) == "ws-disorder"   # файл не создан


def test_set_mode_writes_service_bat_format(tmp_path):
    youtube_ws.set_mode(tmp_path, "ws-disorder2")
    text = (tmp_path / "utils" / "youtube_ws.enabled").read_text("ascii")
    assert text.splitlines()[0] == "mode=ws-disorder2"


# -- сверка с настоящим service.bat (только если релиз 2.0.0 распакован) ------

LIVE_SERVICE = Path(__import__("os").environ.get("TEMP", "")) / \
    "zd-y-test" / "service.bat"


@pytest.mark.skipif(not LIVE_SERVICE.is_file(),
                    reason="нет распакованного service.bat 2.0.0")
@pytest.mark.parametrize("value", ["disabled", "ws-fake", "ws-disorder",
                                   "ws-disorder2"])
def test_matches_real_service_bat(tmp_path, value):
    """Нашы значения равны тому, что подставит настоящий service.bat."""
    import subprocess

    utils = tmp_path / "utils"
    utils.mkdir()
    (utils / "youtube_ws.enabled").write_text(f"mode={value}\r\n",
                                              encoding="ascii")
    root = tmp_path
    (root / "service.bat").write_bytes(LIVE_SERVICE.read_bytes())
    wrap = root / "wrap.bat"
    wrap.write_bytes(
        b'@echo off\r\ncd /d "%~dp0"\r\ncall service.bat load_youtube_ws\r\n'
        b"echo OPTIONS=[%YoutubeWSOptions%]\r\n"
        b"echo PROFILE=[%YoutubeWSProfile%]\r\n")
    out = subprocess.run(["cmd", "/c", str(wrap)], capture_output=True,
                         timeout=60).stdout.decode("utf-8", "replace")
    want = {}
    for line in out.splitlines():
        if line.startswith(("OPTIONS=[", "PROFILE=[")):
            key, _, val = line.partition("=[")
            want[key.rstrip("=")] = val.rstrip("]")
    assert want.get("OPTIONS") == youtube_ws.options(root)
    assert want.get("PROFILE") == youtube_ws.profile(root)
