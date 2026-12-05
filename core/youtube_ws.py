"""Режим YouTube WS - zapret 2.0.0+ (service.bat, блок :youtube_ws_status).

Режим хранится в ``utils\\youtube_ws.enabled`` строкой ``mode=<имя>`` и
определяет две переменные, которые service.bat подставляет в текст
стратегии перед установкой службы: ``%YoutubeWSOptions%`` (глобальные
аргументы запуска) и ``%YoutubeWSProfile%`` (профиль GooglevideoWS).
batparser обязан подставить те же значения, иначе BinaryPathName службы
отличается от того, что написал бы апстрим.

Поведение сверено с реальным запуском ``call service.bat load_youtube_ws``
(cmd.exe, релиз 2.0.0):

* файла нет            -> ws-disorder (по умолчанию включён);
* mode=disabled        -> обе переменные пустые;
* mode=ws-fake/-disorder/-disorder2 -> свои ClientHello-действия;
* неизвестный режим    -> как disabled (апстрим молча берёт первый
  совпавший кандидат, и им оказывается disabled).

Файл и режим появляются только в 2.0.0+; в 1.x модуль бесполезен, но
безвреден - режим отдаётся как ``disabled``, переменных в стратегиях там
всё равно нет.
"""

from __future__ import annotations

import re
from pathlib import Path

DEFAULT_MODE = "ws-disorder"
MODES = ("disabled", "ws-fake", "ws-disorder", "ws-disorder2")

# service.bat:901 - общий хвост для всех включённых режимов.
_BASE_OPTIONS = (
    '--wf-tcp-empty=1 --ipcache-hostname=1 '
    '--lua-init=@"..\\lua\\wssize-compensate.lua" '
    '--lua-init=@"..\\lua\\wssize-retry.lua"'
)

# service.bat:903 - шаблон профиля, %s заменяется на действия режима.
_PROFILE = (
    "--name=GooglevideoWS --filter-tcp=443 "
    "--hostlist-domains=googlevideo.com --payload=all --in-range=-s1 "
    "--lua-desync=wssize_first_retry --lua-desync=wssize_compensate "
    "--in-range=x --lua-desync=wssize:wsize=1:scale=1 "
    "--payload=tls_client_hello %s --new"
)

# service.bat:892-895 - «имя режима -> ClientHello-действия, глобальный аргумент».
_ACTIONS: dict[str, tuple[str, str]] = {
    "ws-fake": (
        "--lua-desync=fake:blob=gz:tcp_seq=-10000:tcp_ack=-66000:"
        "ip_id=zero:repeats=5 --lua-desync=multidisorder:pos=1,midsld:ip_id=zero",
        "--blob=gz:0x00000000",
    ),
    "ws-disorder": (
        "--lua-desync=multidisorder:pos=1,midsld-1:ip_id=zero",
        "",
    ),
    "ws-disorder2": (
        "--lua-desync=multidisorder:pos=1,sld+2,midsld+2,endhost-3:ip_id=zero",
        "",
    ),
}

_MODE_RE = re.compile(r"(?im)^\s*mode\s*=\s*([a-z][a-z0-9-]*)\s*$")


def settings_file(root: Path | str) -> Path:
    return Path(root) / "utils" / "youtube_ws.enabled"


def supported(root: Path | str) -> bool:
    """Есть ли режим в установке: стратегии зовут winws2.exe (2.0.0+).

    В 1.x файла режима и переменных %YoutubeWS*% нет - окно не должно
    показывать переключатель, который ничего не делает.
    """
    try:
        for bat in Path(root).glob("general*.bat"):
            if "winws2.exe" in bat.read_text(encoding="utf-8",
                                             errors="replace"):
                return True
    except OSError:
        return False
    return False


def mode(root: Path | str) -> str:
    """Текущий режим; файл отсутствует -> дефолт апстрима (ws-disorder)."""
    path = settings_file(root)
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return DEFAULT_MODE
    match = _MODE_RE.search(text)
    if not match:
        return "disabled"          # без mode= апстрим тоже берёт disabled
    name = match.group(1).lower()
    return name if name in MODES else "disabled"


def set_mode(root: Path | str, value: str) -> bool:
    """Записать режим; возвращает False для неизвестного имени.

    Формат записи повторяет :save_youtube_ws_settings из service.bat
    (одна строка ``mode=<имя>``), чтобы apstrim-меню видел выбор Diaspas.
    """
    if value not in MODES:
        return False
    path = settings_file(root)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"mode={value}\r\n", encoding="ascii")
    except OSError:
        return False
    return True


def enabled(root: Path | str) -> bool:
    return mode(root) != "disabled"


def options(root: Path | str) -> str:
    """Значение %YoutubeWSOptions% ("" при выключенном режиме)."""
    entry = _ACTIONS.get(mode(root))
    if entry is None:
        return ""
    _, extra = entry
    return _BASE_OPTIONS + (f" {extra}" if extra else "")


def profile(root: Path | str) -> str:
    """Значение %YoutubeWSProfile% ("" при выключенном режиме)."""
    entry = _ACTIONS.get(mode(root))
    if entry is None:
        return ""
    actions, _ = entry
    return _PROFILE % actions
