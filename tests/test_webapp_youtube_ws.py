"""Мост API режима YouTube WS (zapret 2.0.0+): контракт для окна.

Режим - первая настройка, которая одновременно правит файл установки и
пересоздаёт службу: тесты фиксируют обе половины (запись файла, вызов
применения) и оба отказа (1.x без режима, неизвестный режим).
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import paths, presets as pm, service, strategies as sm, youtube_ws  # noqa: E402
from ui.webapp import App  # noqa: E402

V2_BAT = ('@echo off\r\nstart "zapret: x" /min "%BIN%winws2.exe" '
          '--wf-tcp-out=443,%GameFilterTCP% ^\r\n'
          '--name="Domain Quic" ^\r\n'
          '--lua-desync=fake:blob=zero4\r\n')

ALT11 = service.ServiceState(installed=True, running=True, start_type="Automatic",
                             strategy="general (ALT11)", pid=1, binpath="")


def make_install(root: Path, v2: bool = True) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "service.bat").write_text("@echo off\r\n", encoding="utf-8")
    (root / "bin").mkdir(exist_ok=True)
    (root / "lists").mkdir(exist_ok=True)
    (root / "utils").mkdir(exist_ok=True)
    exe = "winws2.exe" if v2 else "winws.exe"
    (root / "bin" / exe).write_bytes(b"MZ")
    body = (V2_BAT if v2 else
            'start /min "%BIN%winws.exe" --wf-tcp=80,443\r\n')
    (root / "general (ALT11).bat").write_text(body, encoding="utf-8")
    return root


@pytest.fixture()
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "app_dir", lambda: tmp_path)
    monkeypatch.setattr(paths, "zapret_dir_info", lambda: (None, ""))
    monkeypatch.setattr(service, "state", lambda log=None: ALT11)
    instance = App()
    instance.emitter.emit = lambda kind, payload=None: None
    return instance


def test_strategies_hide_ws_on_v1(app, tmp_path):
    root = make_install(tmp_path / "zap", v2=False)
    app.set_install(root, "settings")
    res = app.strategies()
    assert res["ok"] is True
    assert res["youtube_ws"] is None, "1.x режима нет - окно должно его спрятать"


def test_strategies_expose_ws_on_v2(app, tmp_path):
    root = make_install(tmp_path / "zap", v2=True)
    app.set_install(root, "settings")
    res = app.strategies()
    ws = res["youtube_ws"]
    assert ws["mode"] == "ws-disorder", "дефолт апстрима - включённый disorder"
    assert ws["modes"] == list(youtube_ws.MODES)


def test_strategies_marks_foreign_release(app, tmp_path):
    """Bat из 1.x в установке 2.0.0 попадает в mismatched для подписи.

    Окно подписывает пункт «не для этой версии» в селекторе; список
    items при этом не меняется - файл в установке есть.
    """
    root = make_install(tmp_path / "zap", v2=True)
    (root / "general (OLD).bat").write_text(
        'start "s" /min "%BIN%winws.exe" --wf-tcp=80\r\n', encoding="utf-8")
    app.set_install(root, "settings")
    res = app.strategies()
    assert res["ok"] is True
    assert "general (ALT11).bat" in res["items"]
    assert res["mismatched"] == ["general (OLD).bat"]


def test_state_marks_foreign_release(app, tmp_path):
    """state-событие несёт тот же mismatched, что и strategies().

    renderStrategy пересобирает #strategy-select из state.strategies:
    без этого списка подпись «не для этой версии» пропадала после первого
    же state-события до следующего refreshStrategies().
    """
    root = make_install(tmp_path / "zap", v2=True)
    (root / "general (OLD).bat").write_text(
        'start "s" /min "%BIN%winws.exe" --wf-tcp=80\r\n', encoding="utf-8")
    app.set_install(root, "settings")
    st = app.state()
    assert st["strategies_mismatched"] == ["general (OLD).bat"]
    assert st["strategies_mismatched"] == app.strategies()["mismatched"], \
        "подпись не должна зависеть от того, чем отрисован селектор"


def test_state_does_not_mark_missing_active_strategy(app, tmp_path, monkeypatch):
    """Синтетический пункт активной метки не подписывается как чужой.

    list_strategies добавляет стратегию службы, даже если файла нет в
    папке: это не «не для этой версии», подпись нужна только реальным
    файлам селектора.
    """
    root = make_install(tmp_path / "zap", v2=True)
    ghost = service.ServiceState(installed=True, running=True,
                                 start_type="Automatic",
                                 strategy="general (GHOST)", pid=1,
                                 binpath="")
    monkeypatch.setattr(service, "state", lambda log=None: ghost)
    app.set_install(root, "settings")
    st = app.state()
    assert "general (GHOST).bat" in [s["file"] for s in st["strategies"]]
    assert "general (GHOST).bat" not in st["strategies_mismatched"]


def test_set_ws_writes_file_and_reapplies(app, tmp_path, monkeypatch):
    root = make_install(tmp_path / "zap")
    app.set_install(root, "settings")
    applied = []
    monkeypatch.setattr(sm, "apply",
                        lambda r, name, log=None: applied.append(name) or {"ok": True})

    res = app.set_youtube_ws("ws-fake")
    assert res["ok"] is True and res["mode"] == "ws-fake"
    assert youtube_ws.mode(root) == "ws-fake"
    # режим без пересоздания службы не применяется - применение обязано быть
    assert applied == ["general (ALT11).bat"]


def test_set_ws_reapply_failure_is_reported(app, tmp_path, monkeypatch):
    root = make_install(tmp_path / "zap")
    app.set_install(root, "settings")
    monkeypatch.setattr(sm, "apply",
                        lambda r, name, log=None: {"ok": False,
                                                  "error": "нет прав"})
    res = app.set_youtube_ws("ws-disorder2")
    assert res["ok"] is False and "служба не пересоздана" in res["error"]
    assert youtube_ws.mode(root) == "ws-disorder2", "файл записан до отказа"


def test_set_ws_unknown_mode(app, tmp_path):
    root = make_install(tmp_path / "zap")
    app.set_install(root, "settings")
    res = app.set_youtube_ws("ws-nope")
    assert res["ok"] is False and "неизвестный" in res["error"]
    assert youtube_ws.mode(root) == "ws-disorder"


def test_set_ws_rejected_on_v1(app, tmp_path):
    root = make_install(tmp_path / "zap", v2=False)
    app.set_install(root, "settings")
    res = app.set_youtube_ws("ws-disorder")
    assert res["ok"] is False and "2.0.0" in res["error"]


def test_set_ws_without_dir(app):
    res = app.set_youtube_ws("ws-disorder")
    assert res["ok"] is False and res["error"]
