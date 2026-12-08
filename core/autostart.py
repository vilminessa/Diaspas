"""Автозапуск Diaspas вместе с Windows через HKCU\\...\\Run.

Ветка Run пользователя пишется без прав администратора (в отличие от
задачи планировщика, под которую нужен UAC) - переключатель работает из
обычного окна. Windows читает значение при входе в систему и запускает
команду; само приложение к реестру при старте не обращается.

Для запуска из исходников пишется pythonw.exe: python.exe открывал бы
консольное окно рядом с GUI. Сборка запускает свой exe напрямую.

Механика RunKey (чтение/запись/удаление значения) общая для автозапуска
Diaspas и автозапуска TgWsProxy (core/tgproxy.py) - оба пишут в одну
ветку, различаются только именами значений.
"""

from __future__ import annotations

import sys
from pathlib import Path

from . import paths

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = paths.APP_NAME


def command() -> str:
    """Команда для RunKey: exe сборки или pythonw + main.py из исходников.

    Кавычки обязательны: путь может содержать пробелы («Program Files»,
    «Мои проекты»). Нет pythonw.exe - берём python.exe, лучше с консолью,
    чем никак.
    """
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    runner = Path(sys.executable)
    pythonw = runner.with_name("pythonw.exe")
    if pythonw.is_file():
        runner = pythonw
    main_py = Path(__file__).resolve().parents[1] / "main.py"
    return f'"{runner}" "{main_py}"'


# -- общая механика RunKey (её же использует core/tgproxy.py) ----------------

def read_value(name: str) -> str | None:
    """Значение name из RunKey; None - нет значения, нет доступа или не Windows."""
    if sys.platform != "win32":
        return None
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            value, _kind = winreg.QueryValueEx(key, name)
    except OSError:
        return None
    return str(value)


def write_value(name: str, command: str) -> bool:
    """Записать команду в RunKey; False - реестр недоступен (не Windows/отказ)."""
    if sys.platform != "win32":
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0,
                            winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, command)
    except OSError:
        return False
    return True


def clear_value(name: str) -> bool:
    """Удалить значение name; True - значения нет (удалено или не было).

    False - реестр отказал: запись могла остаться, вызывающий должен
    показать ошибку, а не «выключено».
    """
    if sys.platform != "win32":
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0,
                            winreg.KEY_SET_VALUE) as key:
            try:
                winreg.DeleteValue(key, name)
            except FileNotFoundError:
                pass
    except OSError:
        return False
    return True


def enabled() -> bool:
    """Включён ли автозапуск: в RunKey лежит именно наша текущая команда.

    Устаревшее значение (путь прошлой сборки/установки) включённым не
    считается - Windows запустил бы несуществующий exe.
    """
    return read_value(VALUE_NAME) == command()


def set_enabled(enable: bool) -> dict:
    """Включить/выключить автозапуск: {"ok", "enabled"}.

    При сбое реестра возвращается ФАКТИЧЕСКОЕ состояние: переключатель в
    окне должен показывать правду, а не нажатую кнопку.
    """
    enable = bool(enable)
    if sys.platform != "win32":
        return {"ok": False, "enabled": False,
                "error": "автозапуск поддерживается только на Windows"}
    ok = (write_value(VALUE_NAME, command()) if enable
          else clear_value(VALUE_NAME))
    if not ok:
        return {"ok": False, "enabled": enabled(),
                "error": "не удалось изменить ключ реестра Run"}
    return {"ok": True, "enabled": enable}
