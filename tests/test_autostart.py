"""Автозапуск Diaspas: HKCU RunKey на поддельном реестре.

Реальный HKCU не трогается: ``winreg`` подменяется мини-реестром в памяти
(так же изолирует реестр test_diagnostics_core для службы). Проверяются
чтение значения, запись/удаление команды, состав команды для сборки и
исходников и честный ответ при отказе доступа к реестру.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import autostart  # noqa: E402


class FakeRegKey:
    def __init__(self, values: dict):
        self.values = values

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeWinreg:
    """Мини-реестр в памяти: только RunKey и нужные константы."""

    HKEY_CURRENT_USER = 1
    KEY_SET_VALUE = 2
    REG_SZ = 1

    def __init__(self, values: dict | None = None, deny_write: bool = False):
        self.values = dict(values or {})
        self.deny_write = deny_write

    def OpenKey(self, root, path, reserved=0, access=0):
        assert root == self.HKEY_CURRENT_USER
        assert path == autostart.RUN_KEY
        # чтение разрешено, запись можно запретить - как отказ доступа
        if access == self.KEY_SET_VALUE and self.deny_write:
            raise PermissionError("доступ запрещён")
        return FakeRegKey(self.values)

    def QueryValueEx(self, key, name):
        if name not in key.values:
            raise FileNotFoundError(name)
        return key.values[name], self.REG_SZ

    def SetValueEx(self, key, name, reserved, kind, value):
        key.values[name] = value

    def DeleteValue(self, key, name):
        if name not in key.values:
            raise FileNotFoundError(name)
        del key.values[name]


@pytest.fixture
def fake_reg(monkeypatch):
    fake = FakeWinreg()
    monkeypatch.setitem(sys.modules, "winreg", fake)
    # helpers сверяются с sys.platform: тест реестра не зависит от ОС хоста
    monkeypatch.setattr(sys, "platform", "win32")
    return fake


# -- чтение состояния --------------------------------------------------------

def test_enabled_reads_run_value(fake_reg, monkeypatch):
    """Включено только совпадение с текущей командой, а не любое значение."""
    from core import paths

    assert autostart.VALUE_NAME == paths.APP_NAME
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", r"C:\Apps\Diaspas.exe")
    assert autostart.enabled() is False
    fake_reg.values[autostart.VALUE_NAME] = autostart.command()
    assert autostart.enabled() is True


def test_enabled_false_for_stale_command(fake_reg, monkeypatch):
    """Устаревший путь в RunKey рабочим автозапуском не считается."""
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", r"C:\Apps\Diaspas.exe")
    fake_reg.values[autostart.VALUE_NAME] = '"C:\\Old\\Diaspas.exe"'
    assert autostart.enabled() is False


def test_enabled_false_when_key_unreadable(monkeypatch):
    class Broken:
        HKEY_CURRENT_USER = 1

        def OpenKey(self, *args):
            raise OSError("нет ключа")

    monkeypatch.setitem(sys.modules, "winreg", Broken())
    monkeypatch.setattr(sys, "platform", "win32")
    assert autostart.enabled() is False


# -- запись/удаление ---------------------------------------------------------

def test_set_enabled_writes_and_removes(fake_reg, monkeypatch):
    """Включение пишет команду, выключение удаляет её (идемпотентно)."""
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", r"C:\Apps\Diaspas.exe")

    assert autostart.set_enabled(True) == {"ok": True, "enabled": True}
    assert fake_reg.values[autostart.VALUE_NAME] == '"C:\\Apps\\Diaspas.exe"'
    assert autostart.enabled() is True

    assert autostart.set_enabled(False) == {"ok": True, "enabled": False}
    assert autostart.VALUE_NAME not in fake_reg.values
    assert autostart.enabled() is False
    # выключение уже выключенного - не ошибка (значения просто нет)
    assert autostart.set_enabled(False) == {"ok": True, "enabled": False}


def test_set_enabled_registry_error_reports_actual(monkeypatch):
    """Отказ записи: ok False и фактическое (старое) состояние, не нажатое."""
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", r"C:\Apps\Diaspas.exe")
    fake = FakeWinreg({autostart.VALUE_NAME: autostart.command()},
                      deny_write=True)
    monkeypatch.setitem(sys.modules, "winreg", fake)
    monkeypatch.setattr(sys, "platform", "win32")

    res = autostart.set_enabled(True)
    assert res["ok"] is False
    assert res["enabled"] is True, "значение в реестре осталось - UI не должен врать"
    assert "реестр" in res["error"]


# -- команда RunKey ---------------------------------------------------------

def test_command_frozen_is_quoted_exe(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable",
                        r"C:\Program Files\Diaspas\Diaspas.exe")
    assert autostart.command() == '"C:\\Program Files\\Diaspas\\Diaspas.exe"'


def test_command_from_sources_uses_pythonw(tmp_path, monkeypatch):
    """Из исходников - pythonw.exe (без консоли) и main.py, оба в кавычках."""
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    py = tmp_path / "python.exe"
    py.write_bytes(b"")
    pythonw = tmp_path / "pythonw.exe"
    pythonw.write_bytes(b"")
    monkeypatch.setattr(sys, "executable", str(py))

    main_py = Path(autostart.__file__).resolve().parents[1] / "main.py"
    assert autostart.command() == f'"{pythonw}" "{main_py}"'


def test_command_falls_back_to_python_without_pythonw(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    py = tmp_path / "python.exe"
    py.write_bytes(b"")
    monkeypatch.setattr(sys, "executable", str(py))

    main_py = Path(autostart.__file__).resolve().parents[1] / "main.py"
    assert autostart.command() == f'"{py}" "{main_py}"'


# -- API окна ---------------------------------------------------------------

def test_app_api_delegates(tmp_path, monkeypatch):
    """api.autostart_get/set - тонкая обёртка над core.autostart."""
    from core import paths
    from ui.webapp import App

    monkeypatch.setattr(paths, "app_dir", lambda: tmp_path)
    monkeypatch.setattr(autostart, "enabled", lambda: True)
    app = App()
    assert app.autostart_get() == {"ok": True, "enabled": True}

    seen: dict = {}

    def fake_set(enable: bool) -> dict:
        seen["enable"] = enable
        return {"ok": True, "enabled": enable}

    monkeypatch.setattr(autostart, "set_enabled", fake_set)
    logs: list = []
    app.log = lambda level, text: logs.append((level, text))  # type: ignore
    events: list = []
    monkeypatch.setattr(app.emitter, "emit",
                        lambda kind, payload=None: events.append(kind))

    assert app.autostart_set(True) == {"ok": True, "enabled": True}
    assert seen["enable"] is True
    assert logs and logs[0][0] == "info"
    # автозапуска нет в state(): событие лишь зря перерисовывало бы карточку
    assert events == []


def test_app_api_rejects_non_bool(tmp_path, monkeypatch):
    """Строка "false" из JS не должна включать автозапуск как истина."""
    from core import paths
    from ui.webapp import App

    monkeypatch.setattr(paths, "app_dir", lambda: tmp_path)
    monkeypatch.setattr(autostart, "enabled", lambda: False)
    calls: list = []
    monkeypatch.setattr(autostart, "set_enabled",
                        lambda enable: calls.append(enable) or {"ok": True})
    app = App()

    assert app.autostart_set("false") == {  # type: ignore[arg-type]
        "ok": False, "enabled": False, "error": "ожидался bool"}
    assert calls == []
