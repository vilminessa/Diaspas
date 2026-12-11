"""Этап H: диалог закрытия окна при живом авто/переборе + сироты winws.

Регрессия: окно - потребитель результата перебора. Закрытие посреди
автоцикла убивало процесс, селектор дорабатывал молча, служба оставалась
в STOPPED, а winws-сирота держал теперь уже свободный WinDivert.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import autoselect, paths, service  # noqa: E402
from core import tray as tray_mod  # noqa: E402
from core import win32  # noqa: E402
from ui.webapp import App  # noqa: E402


def make_app(tmp_path, monkeypatch, *, running=False, was_running=True):
    """App с изолированными настройками и подменённой службой.

    running=False - служба после перебора (штатно остановлена);
    was_running - состояние службы ДО перебора (last_was_running).
    """
    monkeypatch.setattr(paths, "app_dir", lambda: tmp_path)
    paths.write_settings({"active_preset": "ubisoft"})
    st = service.ServiceState(installed=True, running=running,
                              start_type="Automatic",
                              strategy="general (ALT11)",
                              pid=0 if running else 4242, binpath="")
    monkeypatch.setattr(service, "state", lambda log=None: st)
    monkeypatch.setattr(autoselect, "cancel", lambda: None)
    monkeypatch.setattr(autoselect, "stop_task", lambda: True)
    monkeypatch.setattr(autoselect, "is_active", lambda timeout=8.0: False)
    monkeypatch.setattr(autoselect, "last_was_running",
                        lambda: was_running)
    app = App()
    return app, st


# -- close_answer ------------------------------------------------------------

def test_close_answer_cancel_does_nothing(tmp_path, monkeypatch):
    app, _ = make_app(tmp_path, monkeypatch)
    started = []
    monkeypatch.setattr(service, "start",
                        lambda log=None: started.append(1) or {"ok": True})
    app._close_asked_at = 123.0           # диалог закрытия был показан
    res = app.close_answer("cancel")
    assert res == {"ok": True, "action": "cancel"}
    assert started == [], "отмена ничего не трогает"
    assert app._running is True, "опрос состояния живёт"
    assert app._close_asked_at is None, "отмена сбрасывает ожидание ответа"


def test_close_answer_tray_hides_window(tmp_path, monkeypatch):
    app, _ = make_app(tmp_path, monkeypatch)
    hidden = []
    monkeypatch.setattr(app, "hide_window",
                        lambda: hidden.append(1) or {"ok": True})
    res = app.close_answer("tray")
    assert res["ok"] and hidden == [1]
    assert app._running is True, "в трей автоцикл дорабатывает - окно живо"


def test_close_answer_close_restores_service(tmp_path, monkeypatch):
    """Прерывание: was_running=True, служба не встала сама - поднимаем."""
    app, _ = make_app(tmp_path, monkeypatch, was_running=True)
    started = []
    monkeypatch.setattr(service, "start",
                        lambda log=None: started.append(1) or {"ok": True})
    res = app.close_answer("close")
    assert res == {"ok": True, "action": "close"}
    assert started == [1], "служба должна вернуться после прерывания"
    assert app._close_confirmed is True
    assert app._running is False, "опрос погашен перед выходом"


def test_close_answer_close_skips_restore_when_was_stopped(tmp_path,
                                                           monkeypatch):
    """До перебора служба не работала - после прерывания не поднимаем."""
    app, _ = make_app(tmp_path, monkeypatch, was_running=False)
    started = []
    monkeypatch.setattr(service, "start",
                        lambda log=None: started.append(1) or {"ok": True})
    res = app.close_answer("close")
    assert res["ok"]
    assert started == [], "не наша инициатива - служба не возвращается"


def test_close_answer_close_keeps_service_if_already_up(tmp_path, monkeypatch):
    """Потребитель успел доработать сам (finally) - второй раз не трогаем."""
    app, st = make_app(tmp_path, monkeypatch, was_running=True,
                       running=True)
    started = []
    monkeypatch.setattr(service, "start",
                        lambda log=None: started.append(1) or {"ok": True})
    res = app.close_answer("close")
    assert res["ok"]
    assert started == []


def test_close_answer_force_stops_stuck_task(tmp_path, monkeypatch):
    """Перебор не остановился за отведённое время - задачу добиваем."""
    app, _ = make_app(tmp_path, monkeypatch, was_running=True)
    # is_active всегда True: while упирается в deadline, добивка обязательна
    monkeypatch.setattr(autoselect, "is_active", lambda timeout=8.0: True)
    stopped = []
    monkeypatch.setattr(autoselect, "stop_task", lambda: stopped.append(1))
    started = []
    monkeypatch.setattr(service, "start",
                        lambda log=None: started.append(1) or {"ok": True})
    # время: deadline считается от первого вызова, затем цикл выходит
    ticks = iter([1000.0, 1000.0, 1100.0])
    monkeypatch.setattr("ui.webapp.time.time", lambda: next(ticks))
    monkeypatch.setattr("ui.webapp.time.sleep", lambda _s: None)
    res = app.close_answer("close")
    assert res["ok"]
    assert stopped == [1], "зависшую задачу нужно остановить принудительно"
    assert started == [1], "после добивки службу возвращаем сами"


def test_close_answer_unknown_action(tmp_path, monkeypatch):
    app, _ = make_app(tmp_path, monkeypatch)
    res = app.close_answer("zap")
    assert res["ok"] is False


# -- orphan_cleanup ----------------------------------------------------------

def test_orphan_cleanup_kills_when_service_stopped(tmp_path, monkeypatch):
    app, st = make_app(tmp_path, monkeypatch, running=False)
    stopped = []
    monkeypatch.setattr(service, "stop",
                        lambda log=None: stopped.append(1) or {"ok": True})
    res = app.orphan_cleanup()
    assert res == {"ok": True, "cleaned": True}
    assert stopped == [1]


def test_orphan_cleanup_refuses_when_service_running(tmp_path, monkeypatch):
    app, st = make_app(tmp_path, monkeypatch, running=True)
    stopped = []
    monkeypatch.setattr(service, "stop",
                        lambda log=None: stopped.append(1) or {"ok": True})
    res = app.orphan_cleanup()
    assert res["ok"] is False
    assert stopped == [], "рабочий процесс - не сирота, не трогаем"


def test_orphan_cleanup_noop_without_process(tmp_path, monkeypatch):
    app, st = make_app(tmp_path, monkeypatch, running=False)
    # pid=0: висящего процесса нет
    st.pid = 0
    stopped = []
    monkeypatch.setattr(service, "stop",
                        lambda log=None: stopped.append(1) or {"ok": True})
    res = app.orphan_cleanup()
    assert res == {"ok": True, "cleaned": False}
    assert stopped == []


# -- is_active: перебор идёт, хотя окна-потребителя нет ----------------------

def test_is_active_true_on_running_task(monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "app_dir", lambda: tmp_path)

    class Out:
        stdout = b"Running\r\n"

    monkeypatch.setattr(autoselect.subprocess, "run",
                        lambda *a, **k: Out())
    assert autoselect.is_active() is True


def test_is_active_falls_back_to_fresh_runner_log(monkeypatch, tmp_path):
    """Задачи нет (ShellExecuteW-путь), но runner.log свежий - идёт."""
    monkeypatch.setattr(paths, "app_dir", lambda: tmp_path)

    class Out:
        stdout = b"Ready\r\n"

    monkeypatch.setattr(autoselect.subprocess, "run",
                        lambda *a, **k: Out())
    assert autoselect.is_active() is False, "нет ни задачи, ни лога"
    work = tmp_path / "service"
    work.mkdir(parents=True, exist_ok=True)
    (work / "runner.log").write_text("boot", encoding="ascii")
    assert autoselect.is_active() is True


# -- H2: прогресс перебора, идущего без окна --------------------------------

def test_read_progress_prefers_freshest(tmp_path, monkeypatch):
    import json
    import os
    import time

    monkeypatch.setattr(paths, "app_dir", lambda: tmp_path)
    work = tmp_path / "service"
    work.mkdir(parents=True, exist_ok=True)
    old = work / "progress-111.json"
    old.write_text(json.dumps({"done": 1, "total": 5}), encoding="utf-8")
    new = work / "progress-222.json"
    new.write_text(json.dumps({"done": 3, "total": 5}), encoding="utf-8")
    past = time.time() - 100
    os.utime(old, (past, past))
    data = autoselect.read_progress()
    assert data is not None and data["done"] == 3


def test_read_progress_none_without_files(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "app_dir", lambda: tmp_path)
    assert autoselect.read_progress() is None


def test_select_active_and_progress_api(tmp_path, monkeypatch):
    app, _ = make_app(tmp_path, monkeypatch)
    monkeypatch.setattr(autoselect, "is_active", lambda timeout=8.0: True)
    assert app.select_active() == {"ok": True, "active": True}
    monkeypatch.setattr(autoselect, "read_progress",
                        lambda: {"done": 2, "total": 5})
    assert app.select_progress_now() == {
        "ok": True, "active": True,
        "progress": {"done": 2, "total": 5}}


# -- on_closing: диалог закрытия и защита от мёртвого JS (баг R) ------------

def test_on_closing_plain_when_idle(tmp_path, monkeypatch):
    """Ничего не идёт - закрытие штатное, без диалога."""
    app, _ = make_app(tmp_path, monkeypatch)
    assert app.on_closing() is None
    assert app._running is False, "опрос погашен перед выходом"


def test_on_closing_asks_then_force_when_js_silent(tmp_path, monkeypatch):
    """Автоцикл жив: первый крестик - диалог, повторный через паузу -
    принудительный выход (JS мёртв и не отвечает на close_confirm)."""
    app, _ = make_app(tmp_path, monkeypatch)
    app._auto_running = True
    ticks = iter([100.0, 101.0, 104.0])
    monkeypatch.setattr("ui.webapp.time.monotonic", lambda: next(ticks))

    assert app.on_closing() is False, "первый клик: спрашиваем"
    assert app._close_asked_at == 100.0
    assert app.on_closing() is False, "второй через1с: ждём ответа JS"
    assert app.on_closing() is None, "третий через4с: принудительно"
    assert app._close_confirmed is True
    assert app._running is False


def test_on_closing_confirmed_skips_dialog(tmp_path, monkeypatch):
    app, _ = make_app(tmp_path, monkeypatch)
    app._auto_running = True
    app._close_confirmed = True
    assert app.on_closing() is None
    assert app._running is False


# -- on_closing: трей скрывает окно вместо выхода ---------------------------

class FakeTray:
    """Мини-трей: on_closing проверяет живость окна (hwnd + IsWindow)."""

    def __init__(self, hwnd=12345):
        self.hwnd = hwnd
        self.quit_called = False

    def update(self):
        pass

    def quit(self):
        self.quit_called = True


class FakeUser32:
    """user32 с управляемым IsWindow: hwnd сам по себе не значит «жив»."""

    def __init__(self, alive=True):
        self.alive = alive

    def IsWindow(self, hwnd):
        return self.alive


class FakeWindow:
    """Окно pywebview: destroy() повторно шлёт events.closing -> on_closing."""

    def __init__(self, app):
        self.app = app
        self.closing_results = []

    def destroy(self):
        self.closing_results.append(self.app.on_closing())


def test_on_closing_tray_hides_window(tmp_path, monkeypatch):
    """Трей активен: крестик прячет окно в трей, приложение остаётся жить.

    Busy не мешает: трей важнее диалога авто/перебора.
    """
    app, _ = make_app(tmp_path, monkeypatch)
    app.tray = FakeTray()
    app._auto_running = True
    monkeypatch.setattr(win32, "user32", FakeUser32(alive=True))
    hidden = []
    monkeypatch.setattr(app, "hide_window",
                        lambda: hidden.append(1) or {"ok": True})
    assert app.on_closing() is False, "закрытие отменяется"
    assert hidden == [1], "окно скрыто через hide_window"
    assert app._running is True, "скрытое окно живёт, память освобождает выход"


def test_on_closing_tray_hide_resets_pending_dialog(tmp_path, monkeypatch):
    """Скрытие сбрасывает ожидание ответа: после выключения трея первый X
    не закрывает принудительно по старой метке."""
    app, _ = make_app(tmp_path, monkeypatch)
    app.tray = FakeTray()
    app._auto_running = True
    app._close_asked_at = 100.0       # диалог показан, JS не ответил
    monkeypatch.setattr(win32, "user32", FakeUser32(alive=True))
    monkeypatch.setattr(app, "hide_window", lambda: {"ok": True})
    assert app.on_closing() is False
    assert app._close_asked_at is None, "метка не должна пережить скрытие"


def test_on_closing_tray_without_icon_closes(tmp_path, monkeypatch):
    """Трей есть, но иконка не поднята - прежнее штатное закрытие."""
    app, _ = make_app(tmp_path, monkeypatch)
    app.tray = FakeTray(hwnd=None)
    hidden = []
    monkeypatch.setattr(app, "hide_window",
                        lambda: hidden.append(1) or {"ok": True})
    assert app.on_closing() is None
    assert hidden == []
    assert app._running is False


def test_on_closing_confirmed_ignores_tray(tmp_path, monkeypatch):
    """Подтверждённый выход из трея важнее трей-скрытия."""
    app, _ = make_app(tmp_path, monkeypatch)
    app.tray = FakeTray()
    app._close_confirmed = True
    hidden = []
    monkeypatch.setattr(app, "hide_window",
                        lambda: hidden.append(1) or {"ok": True})
    assert app.on_closing() is None
    assert hidden == [], "подтверждённый выход не прячется обратно в трей"
    assert app._running is False


def test_on_closing_stale_tray_hwnd_closes(tmp_path, monkeypatch):
    """hwnd остался после quit(), но окна иконки нет - обычное закрытие."""
    app, _ = make_app(tmp_path, monkeypatch)
    app.tray = FakeTray()
    monkeypatch.setattr(win32, "user32", FakeUser32(alive=False))
    hidden = []
    monkeypatch.setattr(app, "hide_window",
                        lambda: hidden.append(1) or {"ok": True})
    assert app.on_closing() is None, "мёртвая иконка не отменяет закрытие"
    assert hidden == [], "hide_window не зовём"
    assert app._running is False


def test_on_closing_tray_hide_failure_continues_closing(tmp_path, monkeypatch):
    """Скрыть не удалось - warning и обычное закрытие, крестик работает."""
    app, _ = make_app(tmp_path, monkeypatch)
    app.tray = FakeTray()
    monkeypatch.setattr(win32, "user32", FakeUser32(alive=True))
    monkeypatch.setattr(app, "hide_window",
                        lambda: {"ok": False, "error": "нет окна"})
    logged = []
    monkeypatch.setattr(app, "log",
                        lambda level, text: logged.append((level, text)))
    assert app.on_closing() is None, "отказ скрытия не блокирует закрытие"
    assert app._running is False, "опрос погашен - приложение закрывается"
    assert logged and logged[0][0] == "warning", "отказ скрытия в журнале"


# -- destroy() повторно шлёт closing: выход не отменяется трей-скрытием ------

def test_exit_app_destroy_does_not_hide_in_tray(tmp_path, monkeypatch):
    """Выход из трея: destroy() -> on_closing не прячет окно обратно."""
    app, _ = make_app(tmp_path, monkeypatch)
    app.tray = FakeTray()
    monkeypatch.setattr(win32, "user32", FakeUser32(alive=True))
    hidden = []
    monkeypatch.setattr(app, "hide_window",
                        lambda: hidden.append(1) or {"ok": True})
    win = FakeWindow(app)
    app.window = win
    res = app.exit_app()
    assert res == {"ok": True}
    assert app.tray.quit_called is True
    assert win.closing_results == [None], "on_closing пропустил закрытие"
    assert hidden == [], "подтверждённый выход не прячется в трей"
    assert app._running is False


def test_exit_app_cancel_does_not_confirm(tmp_path, monkeypatch):
    """Отмена подтверждения: флаг не ставится, окно не уничтожается."""
    app, _ = make_app(tmp_path, monkeypatch, running=True)
    monkeypatch.setattr(tray_mod, "confirm", lambda *_a: False)
    app.tray = FakeTray()
    win = FakeWindow(app)
    app.window = win
    res = app.exit_app()
    assert res.get("cancelled") is True
    assert app._close_confirmed is False
    assert win.closing_results == [], "destroy не вызывался"
    assert app.tray.quit_called is False


def test_exit_app_interrupts_running_select(tmp_path, monkeypatch):
    """«Выход» из трея при живом переборе: отмена, добивка, возврат службы."""
    app, _ = make_app(tmp_path, monkeypatch, was_running=True)
    app.tray = FakeTray()
    app._select_running = True
    cancelled = []
    monkeypatch.setattr(autoselect, "cancel", lambda: cancelled.append(1))
    # is_active всегда True: while упирается в deadline, добивка обязательна
    monkeypatch.setattr(autoselect, "is_active", lambda timeout=8.0: True)
    stopped = []
    monkeypatch.setattr(autoselect, "stop_task", lambda: stopped.append(1))
    started = []
    monkeypatch.setattr(service, "start",
                        lambda log=None: started.append(1) or {"ok": True})
    ticks = iter([1000.0, 1000.0, 1100.0])
    monkeypatch.setattr("ui.webapp.time.time", lambda: next(ticks))
    monkeypatch.setattr("ui.webapp.time.sleep", lambda _s: None)
    win = FakeWindow(app)
    app.window = win
    res = app.exit_app()
    assert res == {"ok": True}
    assert cancelled == [1], "перебор отменён"
    assert stopped == [1], "зависшую задачу добили"
    assert started == [1], "служба возвращена после прерывания"
    assert app.tray.quit_called is True
    assert win.closing_results == [None], "окно закрыто"


def test_close_for_restart_destroy_does_not_hide_in_tray(tmp_path, monkeypatch):
    """Самообновление: destroy() закрывает окно, а не прячет в трей."""
    app, _ = make_app(tmp_path, monkeypatch)
    app.tray = FakeTray()
    monkeypatch.setattr(win32, "user32", FakeUser32(alive=True))
    hidden = []
    monkeypatch.setattr(app, "hide_window",
                        lambda: hidden.append(1) or {"ok": True})
    win = FakeWindow(app)
    app.window = win
    app._close_for_restart()
    assert win.closing_results == [None], "on_closing пропустил закрытие"
    assert hidden == [], "после обновления окно не прячется в трей"
    assert app._running is False
