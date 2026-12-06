"""Самообновление Diaspas: свой GitHub Release -> SHA-256 -> замена exe.

Репозиторий публичный, поэтому API читается без токена - тем же
``release._api_get``, что и релизы zapret. Цепочка::

    check() -> download() -> verify() -> apply()

``apply()`` работает только из-под PyInstaller (``sys.frozen``): из
исходников обновлять нечего, ``sys.executable`` там - это python.exe.

Замена exe на Windows: работающий файл нельзя перезаписать, но можно
переименовать (NTFS это разрешает) - текущий exe становится ``*.old``,
новый копируется на его место. Старт новой сборки отложенный:
babysitter-cmd ждёт несколько секунд (текущий процесс успевает выйти и
отпустить трей-singleton, иначе новая сборка увидит «Diaspas уже
запущен» и завершится), затем запускает exe. ``*.old`` подчищается при
следующем старте (:func:`cleanup`).
"""

from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import version
from . import paths, release
from i18n import tr

REPO = "vilminessa/Diaspas"
ASSET = "Diaspas.exe"
# babysitter ждёт, пока текущий процесс выйдет и отпустит трей-singleton
RESTART_DELAY_SEC = 3
_USER_AGENT = "Diaspas-selfupdate"


class UpdateError(RuntimeError):
    """Причина, по которой обновление не состоялось (текст для окна)."""


def parse_version(tag: str) -> tuple[int, ...] | None:
    """'v0.1.1' / 'b0.1.6' / '0.1.10' -> (0, 1, 1); None - не версия."""
    cleaned = re.sub(r"^[vVbB]", "", str(tag or "").strip())
    if not re.fullmatch(r"\d+(\.\d+)*", cleaned):
        return None
    return tuple(int(part) for part in cleaned.split("."))


def current_version() -> tuple[int, ...]:
    return tuple(int(part) for part in str(version.__version__).split("."))


def latest() -> dict | None:
    """Самый новый релиз Diaspas с ассетом exe (черновики пропускаются)."""
    data = release._api_get(f"https://api.github.com/repos/{REPO}/releases")
    best: dict | None = None
    for rel in data if isinstance(data, list) else []:
        if rel.get("draft"):
            continue
        ver = parse_version(rel.get("tag_name"))
        if not ver:
            continue
        asset = next((a for a in (rel.get("assets") or [])
                      if a.get("name") == ASSET), None)
        if not asset:
            continue
        if best is None or ver > best["version"]:
            best = {"tag": str(rel.get("tag_name")),
                    "version": ver,
                    "url": str(asset.get("browser_download_url") or ""),
                    "digest": str(asset.get("digest") or ""),
                    "prerelease": bool(rel.get("prerelease"))}
    return best


def check() -> dict:
    """Есть ли сборка Diaspas новее текущей (сеть требуется)."""
    current = version.__version__
    try:
        rel = latest()
    except release.ReleaseError as exc:
        return {"ok": False, "error": str(exc), "current": current}
    if not rel:
        return {"ok": True, "current": current, "label": version.label(),
                "update_available": False, "latest": None, "release": None}
    return {"ok": True, "current": current, "label": version.label(),
            "latest": rel["tag"],
            "update_available": rel["version"] > current_version(),
            "prerelease": rel["prerelease"], "release": rel}


def download(rel: dict, progress=None) -> Path:
    """Скачать exe релиза в кэш; повторное скачивание берёт кэш."""
    if not rel or not rel.get("url"):
        raise UpdateError(tr("update.download_failed",
                             error="в релизе нет ссылки на exe"))
    paths.cache_dir().mkdir(parents=True, exist_ok=True)
    target = paths.cache_dir() / f"Diaspas-{rel.get('tag', 'x')}.exe"
    if target.is_file() and target.stat().st_size > 0:
        if progress:
            size = target.stat().st_size
            progress(size, size)
        return target
    request = Request(str(rel["url"]), headers={"User-Agent": _USER_AGENT})
    tmp = target.with_suffix(".exe.part")
    try:
        with urlopen(request, timeout=release._TIMEOUT) as response:
            total = int(response.headers.get("Content-Length") or 0) or None
            done = 0
            with open(tmp, "wb") as out:
                while True:
                    chunk = response.read(1 << 16)
                    if not chunk:
                        break
                    out.write(chunk)
                    done += len(chunk)
                    if progress:
                        progress(done, total)
                    release.oplock.check_cancel()
        tmp.replace(target)
        return target
    except (HTTPError, URLError, OSError) as exc:
        tmp.unlink(missing_ok=True)
        raise UpdateError(tr("update.download_failed", error=str(exc))) from exc


def verify(path: Path, digest: str) -> None:
    """SHA-256 файла против дайджеста ассета; расхождение - UpdateError.

    Битый/неподтверждённый файл убирается, чтобы повтор не брал его из
    кэша.
    """
    expected = str(digest or "")
    if not expected.lower().startswith("sha256:"):
        Path(path).unlink(missing_ok=True)
        raise UpdateError(tr("update.no_digest"))
    want = expected.split(":", 1)[1].strip().lower()
    hasher = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            hasher.update(chunk)
    if hasher.hexdigest() != want:
        Path(path).unlink(missing_ok=True)
        raise UpdateError(tr("update.digest_mismatch"))


def _spawn_relaunch(exe: Path) -> None:
    """Отложенный старт новой сборки: ждём выхода текущего процесса."""
    cmd = (f"timeout /t {RESTART_DELAY_SEC} /nobreak >nul & "
           f'start "" "{exe}"')
    subprocess.Popen(
        ["cmd", "/c", cmd],
        cwd=str(exe.parent),
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def apply(new_path: Path) -> dict:
    """Заменить текущий exe и вернуть {"ok": True, "exe", "old"}.

    Только для exe-сборки: из исходников sys.executable - python.exe,
    заменять который нельзя и не нужно.
    """
    if not getattr(sys, "frozen", False):
        raise UpdateError(tr("update.not_frozen"))
    exe = Path(sys.executable).resolve()
    new_path = Path(new_path)
    old = exe.with_name(exe.name + ".old")
    try:
        old.unlink(missing_ok=True)
        exe.rename(old)
    except OSError as exc:
        raise UpdateError(f"не удалось переименовать текущий exe: {exc}") from exc
    try:
        shutil.copyfile(new_path, exe)
    except OSError as exc:
        # откат: прежний exe возвращается на место
        try:
            old.rename(exe)
        except OSError:
            pass
        raise UpdateError(f"не удалось записать новый exe: {exc}") from exc
    _spawn_relaunch(exe)
    return {"ok": True, "exe": str(exe), "old": str(old)}


def cleanup() -> None:
    """Убрать *.old после самообновления (best effort, при старте)."""
    if not getattr(sys, "frozen", False):
        return
    exe = Path(sys.executable).resolve()
    old = exe.with_name(exe.name + ".old")
    try:
        old.unlink(missing_ok=True)
    except OSError:
        pass
