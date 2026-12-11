"""Вердикт диагностики: фиктивные пробы/служба/журнал -> один вывод.

Этап B: пользователь с одним кликом должен получить, что сломано и что
делать - вердикты проверяются здесь на фиктивных отчётах, без сети и без
реальной службы.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import diagnose, history, probes, service  # noqa: E402


class St:
    """ServiceState-подобный для verdict()."""

    def __init__(self, installed=True, running=True, pid=1, exit_code=0,
                 strategy="general (ALT11)"):
        self.installed = installed
        self.running = running
        self.pid = pid
        self.exit_code = exit_code
        self.strategy = strategy
        self.start_type = "Automatic"
        self.binpath = ""


def rep(state="partial", count=1, total=2, failed=("web",)):
    """Отчёт проб: группа discord с целями web/api."""
    targets = {
        "web": {"ok": "web" not in failed, "ms": 10, "why": ""},
        "api": {"ok": "api" not in failed, "ms": 12, "why": ""},
    }
    return {"state": state, "count": count, "total": total,
            "groups": {"discord": {"state": state, "count": count,
                                   "total": total, "targets": targets}}}


# -- вердикты ----------------------------------------------------------------

def test_verdict_no_service():
    v = diagnose.verdict(rep(), St(installed=False, running=False))
    assert v["kind"] == "no_service"
    assert "пресет" in v["recommendation"]


def test_verdict_crash_1067():
    v = diagnose.verdict(rep(state="none", count=0),
                         St(running=False, pid=0, exit_code=1067))
    assert v["kind"] == "crash"
    assert "1067" in v["title"]
    assert "WinDivert" in v["recommendation"]


def test_verdict_crash_from_journal():
    """Код уже забыт, но хвост журнала помнит падение."""
    v = diagnose.verdict(rep(state="none", count=0),
                         St(running=False, pid=0),
                         journal=["x", "[error] служба:1067 завершилась"])
    assert v["kind"] == "crash"


def test_verdict_stopped():
    v = diagnose.verdict(rep(state="none", count=0),
                         St(running=False, pid=0, exit_code=0))
    assert v["kind"] == "stopped"
    assert "пресет" in v["recommendation"]


def test_verdict_orphan_process():
    """Служба остановлена, а winws жив - сирота важнее «просто stopped»."""
    v = diagnose.verdict(rep(state="none", count=0),
                         St(running=False, pid=76956, exit_code=0))
    assert v["kind"] == "orphan"
    assert "76956" in v["title"]
    assert "WinDivert" in v["recommendation"]


def test_verdict_running_without_process():
    v = diagnose.verdict(rep(), St(running=True, pid=0))
    assert v["kind"] == "no_process"
    assert "WinDivert" in v["recommendation"]


def test_verdict_ok_when_full():
    v = diagnose.verdict(rep(state="full", count=2, failed=()), St())
    assert v["kind"] == "ok"
    assert "2/2" in v["title"]


def test_verdict_excluded_domains_win_over_strategy():
    v = diagnose.verdict(rep(), St(), excluded=["discord/web"])
    assert v["kind"] == "excluded"
    assert "discord/web" in v["title"]
    assert "исключени" in v["recommendation"]


def test_verdict_strategy_recommends_reselect():
    v = diagnose.verdict(rep(), St())
    assert v["kind"] == "strategy"
    assert "Перебрать стратегии" in v["recommendation"]
    # детали для окна: провалившиеся цели и изменения по цели
    assert v["failed"] == ["discord/web"]
    assert v["changes"] == []
    assert v["probes"] == {"state": "partial", "count": 1, "total": 2}


# -- App.diagnose ------------------------------------------------------------

@pytest.fixture()
def app(tmp_path, monkeypatch):
    from core import paths
    from ui.webapp import App
    monkeypatch.setattr(paths, "app_dir", lambda: tmp_path)
    monkeypatch.setattr(paths, "zapret_dir_info", lambda: (None, ""))
    monkeypatch.setattr(service, "state", lambda log=None: St())
    instance = App()
    instance.emitted = []
    instance.emitter.emit = lambda kind, payload=None: instance.emitted.append(
        (kind, payload))
    instance.zapret_root = tmp_path / "zap"
    return instance


def test_app_diagnose_records_history_and_emits(app, monkeypatch):
    report = rep()
    monkeypatch.setattr(probes, "probe_all", lambda timeout=6.0: report)

    res = app.diagnose()

    assert res["ok"] is True and res["kind"] == "strategy"
    kinds = [k for k, _ in app.emitted]
    assert "probes" in kinds, "таблица проб должна обновиться"
    assert "diagnose" in kinds, "вердикт уходит событием"
    # замер лег в историю с поцельными ok - по ним считается «было/стало»
    record = history.last()
    assert record is not None
    assert record["targets"]["discord"]["web"] is False
    assert record["targets"]["discord"]["api"] is True


def test_app_diagnose_without_dir_is_honest(app):
    app.zapret_root = None
    res = app.diagnose()
    assert res["ok"] is False and res["error"]
