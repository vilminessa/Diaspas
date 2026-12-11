"""Самообновление Diaspas (Этап F3): версии, кэш, SHA-256, замена exe."""

import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import version  # noqa: E402
from core import paths, release, selfupdate  # noqa: E402


# -- версии ----------------------------------------------------------------

def test_parse_version():
    assert selfupdate.parse_version("v0.1.1") == (0, 1, 1)
    assert selfupdate.parse_version("b0.1.6") == (0, 1, 6)
    assert selfupdate.parse_version("0.1.10") == (0, 1, 10)
    # сравнение кортежем, а не строкой:0.1.10 новее0.1.6
    assert (selfupdate.parse_version("0.1.10")
            > selfupdate.parse_version("0.1.6"))
    assert selfupdate.parse_version("некая версия") is None
    assert selfupdate.parse_version("") is None


def test_current_version_matches_version_module():
    assert selfupdate.current_version() == tuple(
        int(p) for p in version.__version__.split("."))


# -- check -----------------------------------------------------------------

def test_check_available_and_uptodate(monkeypatch):
    monkeypatch.setattr(version, "__version__", "0.1.1")
    rel = {"tag": "b0.1.6", "version": (0, 1, 6),
           "url": "https://a/Diaspas.exe", "digest": "sha256:aa",
           "prerelease": True}
    monkeypatch.setattr(selfupdate, "latest", lambda: rel)
    res = selfupdate.check()
    assert res["ok"] is True and res["update_available"] is True
    assert res["latest"] == "b0.1.6" and res["release"] is rel

    monkeypatch.setattr(selfupdate, "latest",
                        lambda: {**rel, "version": (0, 1, 1)})
    assert selfupdate.check()["update_available"] is False


def test_check_network_error_is_answer(monkeypatch):
    def boom():
        raise release.ReleaseError("нет связи")
    monkeypatch.setattr(selfupdate, "latest", boom)
    res = selfupdate.check()
    assert res["ok"] is False and "нет связи" in res["error"]


def test_latest_picks_newest_with_asset(monkeypatch):
    def asset(url, digest):
        return {"name": "Diaspas.exe", "browser_download_url": url,
                "digest": digest}
    payload = [
        {"tag_name": "v0.1.1", "draft": False, "prerelease": False,
         "assets": [asset("https://a/v011", "sha256:11")]},
        {"tag_name": "b0.1.6", "draft": False, "prerelease": True,
         "assets": [asset("https://a/b016", "sha256:22")]},
        # черновик и релиз без exe пропускаются
        {"tag_name": "b0.1.7", "draft": True,
         "assets": [asset("https://a/draft", "sha256:33")]},
        {"tag_name": "v0.2.0", "draft": False, "assets": []},
    ]
    monkeypatch.setattr(release, "_api_get", lambda url: payload)
    best = selfupdate.latest()
    assert best["tag"] == "b0.1.6"
    assert best["digest"] == "sha256:22"
    assert best["url"] == "https://a/b016"
    assert best["prerelease"] is True


# -- download / verify ------------------------------------------------------

class _Resp:
    def __init__(self, data: bytes = b"EXE-DATA") -> None:
        self._rest = data
        self.headers = {"Content-Length": str(len(data))}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, n: int) -> bytes:
        chunk, self._rest = self._rest[:n], self._rest[n:]
        return chunk


@pytest.fixture()
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "app_dir", lambda: tmp_path)
    return tmp_path


def test_download_caches_and_reuses(isolated, monkeypatch):
    calls = []

    def fake_urlopen(req, timeout=None):
        calls.append(req.full_url)
        return _Resp()

    monkeypatch.setattr(selfupdate, "urlopen", fake_urlopen)
    rel = {"tag": "v0.2.0", "url": "https://a/Diaspas.exe"}
    first = selfupdate.download(rel)
    assert first.is_file() and first.read_bytes() == b"EXE-DATA"
    assert calls == ["https://a/Diaspas.exe"]

    second = selfupdate.download(rel)      # повторно - из кэша, без сети
    assert second == first and len(calls) == 1


def test_verify_digest(isolated):
    good = isolated / "good.exe"
    good.write_bytes(b"hello")
    digest = "sha256:" + hashlib.sha256(b"hello").hexdigest()
    assert selfupdate.verify(good, digest) is None
    assert good.exists()

    bad = isolated / "bad.exe"
    bad.write_bytes(b"hello")
    with pytest.raises(Exception, match="Контрольная сумма"):
        selfupdate.verify(bad, "sha256:" + "0" * 64)
    assert not bad.exists(), "неподтверждённый файл убран из кэша"

    no_digest = isolated / "nod.exe"
    no_digest.write_bytes(b"hello")
    with pytest.raises(Exception, match="sha256"):
        selfupdate.verify(no_digest, "")
    assert not no_digest.exists()


# -- apply / cleanup --------------------------------------------------------

def test_apply_requires_frozen():
    assert not getattr(sys, "frozen", False), "pytest - не exe-сборка"
    with pytest.raises(selfupdate.UpdateError, match="exe-сборке"):
        selfupdate.apply(Path("whatever.exe"))


def test_apply_replaces_and_spawns(isolated, monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    exe = isolated / "Diaspas.exe"
    exe.write_bytes(b"OLD")
    new = isolated / "downloaded.exe"
    new.write_bytes(b"NEW")
    monkeypatch.setattr(sys, "executable", str(exe))
    spawned = []
    monkeypatch.setattr(selfupdate, "_spawn_relaunch",
                        lambda p: spawned.append(str(p)))

    res = selfupdate.apply(new)

    assert res["ok"] is True
    assert exe.read_bytes() == b"NEW"
    old = isolated / "Diaspas.exe.old"
    assert old.read_bytes() == b"OLD", "прежний exe переименован, не удалён"
    assert spawned == [str(exe)]


def test_cleanup_removes_old(isolated, monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    exe = isolated / "Diaspas.exe"
    exe.write_bytes(b"NEW")
    (isolated / "Diaspas.exe.old").write_bytes(b"OLD")
    monkeypatch.setattr(sys, "executable", str(exe))

    selfupdate.cleanup()

    assert not (isolated / "Diaspas.exe.old").exists()
    assert exe.exists()


def test_cleanup_ignores_source_run():
    # из исходников не frozen - чистить рядом с python.exe нельзя и не нужно
    assert not getattr(sys, "frozen", False)
    selfupdate.cleanup()   # не должно падать


# -- API -------------------------------------------------------------------

def test_app_update_check_passthrough(monkeypatch):
    from ui.webapp import App
    instance = App()
    fake = {"ok": True, "update_available": True, "latest": "b0.1.6"}
    monkeypatch.setattr(selfupdate, "check", lambda: fake)
    assert instance.app_update_check() is fake


def test_app_update_run_up_to_date(monkeypatch):
    from ui.webapp import App
    instance = App()
    monkeypatch.setattr(selfupdate, "check",
                        lambda: {"ok": True, "update_available": False,
                                "current": "0.1.1", "label": "v0.1.1"})

    def no_download(*a, **k):
        raise AssertionError("up-to-date не должен скачивать")

    monkeypatch.setattr(selfupdate, "download", no_download)
    res = instance.app_update_run()
    assert res["ok"] is True and res["up_to_date"] is True
