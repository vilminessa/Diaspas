"""Стабильный id установки, миграции настроек и битый settings.json.

Регрессии:
* переопределения стратегий и кэш подбора были привязаны к абсолютному
  пути: переименование или перенос папки теряли выбор пользователя;
* битый settings.json читался как «настроек нет» - активная папка и выбор
  стратегий исчезали молча;
* реестр версий терял поля layout/uid, поэтому UI пересчитывал layout
  на каждый вызов и не знал id установки;
* смена активной папки присваивалась в четырёх местах, и фоновый опрос
  мог читать состояние старой папки после переключения версии.
"""

import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import autoselect, installs, paths, presets as pm  # noqa: E402
from core import log as dlog  # noqa: E402


def make_install(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "service.bat").write_text("@echo off\r\n", encoding="utf-8")
    (root / "bin").mkdir(exist_ok=True)
    (root / "bin" / "winws.exe").write_bytes(b"MZ")
    (root / "lists").mkdir(exist_ok=True)
    (root / "utils").mkdir(exist_ok=True)
    (root / "general (ALT11).bat").write_text("x")
    (root / "general (ALT7).bat").write_text("x")
    return root


@pytest.fixture()
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "app_dir", lambda: tmp_path)
    monkeypatch.setattr(paths, "zapret_dir_info", lambda: (None, ""))
    monkeypatch.setattr(dlog, "log_path", lambda: tmp_path / "diaspas.log")
    monkeypatch.setattr(dlog, "_ensure_dir", lambda: tmp_path)
    return tmp_path


# -- id установки -----------------------------------------------------------

def test_uid_survives_rename(isolated, tmp_path):
    root = make_install(tmp_path / "zapret-discord-youtube-1.10.3")
    installs.register(root, source="download")
    uid = installs.uid_of(root)
    assert uid and uid == installs.read_marker(root)

    pm.set_strategy("apex_ea", "general (ALT7).bat", root)

    moved = tmp_path / "renamed-zapret"
    root.rename(moved)
    assert installs.uid_of(moved) == uid
    # выбор пользователя остался: ключ - id, а не путь
    assert pm.strategy_override("apex_ea", moved) == "general (ALT7).bat"
    found = next(p for p in pm.load_presets(moved) if p.key == "apex_ea")
    assert found.strategy == "general (ALT7).bat"


def test_uid_restored_from_registry_when_marker_lost(isolated, tmp_path):
    root = make_install(tmp_path / "zapret-discord-youtube-1.10.2")
    entry = installs.register(root, source="download")
    (root / installs.UID_FILE).unlink()
    assert installs.uid_of(root) == entry.uid
    assert installs.read_marker(root) == entry.uid, "маркер восстановлен"


def test_uid_of_unknown_path_is_path_itself(isolated, tmp_path):
    root = make_install(tmp_path / "manual-dir")
    assert installs.uid_of(root) == str(root)


def test_path_for_uid_and_items_keep_layout_and_uid(isolated, tmp_path):
    win = tmp_path / "zapret-win-bundle-master"
    win.mkdir(parents=True)
    (win / "winws.exe").write_bytes(b"MZ")
    (win / "preset1.cmd").write_text('start "zapret" winws.exe --new\r\n')
    entry = installs.register(win, source="download")
    got = next(i for i in installs.items() if i.path == str(win))
    assert got.layout == installs.LAYOUT_WINWS, "layout терялся в items()"
    assert got.uid == entry.uid
    assert installs.path_for_uid(entry.uid) == win
    assert installs.path_for_uid("нет-такого") is None


def test_register_is_idempotent_on_uid(isolated, tmp_path):
    root = make_install(tmp_path / "zapret-discord-youtube-1.10.3")
    first = installs.register(root)
    second = installs.register(root)
    assert first.uid == second.uid
    assert len([i for i in installs.items() if i.path == str(root)]) == 1


# -- миграции настроек -------------------------------------------------------

def test_migrate_flat_overrides_to_wildcard(isolated, tmp_path):
    paths.write_settings({"preset_strategies": {"apex_ea": "general (ALT7).bat"}})
    changes = paths.migrate_settings()
    assert changes
    stored = paths.read_settings()["preset_strategies"]
    assert stored == {"*": {"apex_ea": "general (ALT7).bat"}}


def test_migrate_path_key_to_uid(isolated, tmp_path):
    root = make_install(tmp_path / "zapret-discord-youtube-1.10.3")
    entry = installs.register(root)
    paths.write_settings({"preset_strategies":
                          {str(root): {"apex_ea": "general (ALT7).bat"}}})

    changes = paths.migrate_settings()
    assert any("id" in c for c in changes)
    stored = paths.read_settings()["preset_strategies"]
    assert list(stored) == [entry.uid]
    assert pm.strategy_override("apex_ea", root) == "general (ALT7).bat"


def test_migrate_merges_when_uid_bucket_exists(isolated, tmp_path):
    root = make_install(tmp_path / "zapret-discord-youtube-1.10.3")
    entry = installs.register(root)
    paths.write_settings({"preset_strategies": {
        entry.uid: {"apex_ea": "general (ALT7).bat"},
        str(root): {"discord_youtube": "general (ALT11).bat"},
    }})
    paths.migrate_settings()
    stored = paths.read_settings()["preset_strategies"]
    assert set(stored[entry.uid]) == {"apex_ea", "discord_youtube"}


def test_migrate_is_noop_on_clean_settings(isolated, tmp_path):
    paths.write_settings({"zapret_dir": "C:\\x", "preset_strategies": {}})
    assert paths.migrate_settings() == []
    assert paths.read_settings()["preset_strategies"] == {}


def test_migrate_path_key_to_uid_after_move(isolated, tmp_path):
    """Старый ключ-путь переезжает под uid и после переноса папки."""
    root = make_install(tmp_path / "zapret-discord-youtube-1.10.3")
    entry = installs.register(root)
    paths.write_settings({"preset_strategies":
                          {str(root): {"apex_ea": "general (ALT7).bat"}}})
    moved = tmp_path / "renamed-zapret"
    root.rename(moved)

    changes = paths.migrate_settings()
    assert changes
    stored = paths.read_settings()["preset_strategies"]
    assert list(stored) == [entry.uid]
    assert pm.strategy_override("apex_ea", moved) == "general (ALT7).bat"


def test_migrate_keeps_unmatched_path_key(isolated, tmp_path):
    """Чужой ключ (папки нет, в реестре её нет) не трогается и не теряется."""
    ghost = str(tmp_path / "ghost-install")
    paths.write_settings({"preset_strategies":
                          {ghost: {"apex_ea": "general (ALT7).bat"}}})
    assert paths.migrate_settings() == []
    stored = paths.read_settings()["preset_strategies"]
    assert stored[ghost] == {"apex_ea": "general (ALT7).bat"}


# -- битый settings.json -----------------------------------------------------

def test_corrupt_settings_is_quarantined_not_forgotten(isolated, tmp_path):
    settings = tmp_path / "settings.json"
    settings.write_text("{ not json ,,,", encoding="utf-8")

    assert paths.read_settings() == {}
    broken = tmp_path / "settings.broken"
    assert broken.is_file(), "битый файл должен остаться для восстановления"
    assert "not json" in broken.read_text(encoding="utf-8")
    assert not settings.is_file()


def test_settings_list_instead_of_dict_is_quarantined(isolated, tmp_path):
    (tmp_path / "settings.json").write_text("[]", encoding="utf-8")
    assert paths.read_settings() == {}
    assert (tmp_path / "settings.broken").is_file()


def test_settings_with_bom_are_read_not_quarantined(isolated, tmp_path):
    """BOM (PowerShell/внешний редактор) - не повреждение: настройки живы.

    Регрессия 07-08.12: settings.json, перезаписанный с UTF-8 BOM, был
    принят за битый и сброшен целиком - пропали режим стратегии, язык и
    папка установки.
    """
    data = {"strategy_mode": "manual", "lang": "ru", "zapret_dir": "C:\\x"}
    (tmp_path / "settings.json").write_text(
        "\ufeff" + json.dumps(data), encoding="utf-8")
    assert paths.read_settings() == data
    assert not (tmp_path / "settings.broken").exists()


def test_missing_settings_is_not_an_error(isolated):
    assert paths.read_settings() == {}
    assert not (isolated / "settings.broken").exists()


# -- кэш подбора стратегий ---------------------------------------------------

def test_strategy_cache_follows_uid_after_rename(isolated, tmp_path):
    root = make_install(tmp_path / "zapret-discord-youtube-1.10.3")
    installs.register(root)
    autoselect.save_best(str(root), "general (ALT7).bat")

    moved = tmp_path / "zapret-renamed"
    root.rename(moved)
    assert autoselect.load_best(str(moved)) == "general (ALT7).bat"


def test_strategy_cache_reads_legacy_path_key(isolated, tmp_path):
    """Кэш старый (ключ - путь), а установка уже имеет id: чтение должно сработать."""
    root = make_install(tmp_path / "zapret-discord-youtube-1.10.3")
    cache = isolated / "strategy-cache.json"
    cache.write_text(json.dumps({str(root): {"strategy": "general (ALT7).bat",
                                             "checked": 1}}), encoding="utf-8")
    installs.register(root)
    assert autoselect.load_best(str(root)) == "general (ALT7).bat"

    autoselect.save_best(str(root), "general (ALT9).bat")
    stored = json.loads(cache.read_text(encoding="utf-8"))
    assert str(root) not in stored, "старый ключ по пути должен быть убран"


def test_strategy_cache_path_key_follows_install_after_move(isolated, tmp_path):
    """Старый ключ-путь кэша после переноса папки переезжает под uid."""
    root = make_install(tmp_path / "zapret-discord-youtube-1.10.3")
    entry = installs.register(root)
    cache = isolated / "strategy-cache.json"
    cache.write_text(json.dumps({str(root): {"strategy": "general (ALT7).bat",
                                             "checked": 1}}), encoding="utf-8")

    moved = tmp_path / "zapret-moved"
    root.rename(moved)
    changes = autoselect.migrate_cache()
    assert changes
    stored = json.loads(cache.read_text(encoding="utf-8"))
    assert str(root) not in stored
    assert stored[entry.uid]["strategy"] == "general (ALT7).bat"
    assert autoselect.load_best(str(moved)) == "general (ALT7).bat"


def test_strategy_cache_migration_keeps_other_installs(isolated, tmp_path):
    """Миграция одного пути не путает и не теряет записи других установок."""
    a = make_install(tmp_path / "zapret-discord-youtube-1.10.3")
    b = make_install(tmp_path / "zapret-discord-youtube-1.10.2")
    ea = installs.register(a)
    eb = installs.register(b)
    foreign = str(tmp_path / "not-an-install")
    cache = isolated / "strategy-cache.json"
    cache.write_text(json.dumps({
        str(a): {"strategy": "general (ALT7).bat", "checked": 1},
        eb.uid: {"strategy": "general (ALT11).bat", "checked": 2},
        foreign: {"strategy": "general.bat", "checked": 3},
    }), encoding="utf-8")

    moved = tmp_path / "a-moved"
    a.rename(moved)
    autoselect.migrate_cache()
    stored = json.loads(cache.read_text(encoding="utf-8"))
    assert stored[ea.uid]["strategy"] == "general (ALT7).bat"
    assert stored[eb.uid]["strategy"] == "general (ALT11).bat"
    assert stored[foreign]["strategy"] == "general.bat", "чужая запись потеряна"
    assert autoselect.load_best(str(moved)) == "general (ALT7).bat"
    assert autoselect.load_best(str(b)) == "general (ALT11).bat"


def test_strategy_cache_migration_merges_into_uid_entry(isolated, tmp_path):
    """Существующая uid-запись не перетирается, недостающие поля - из старой."""
    root = make_install(tmp_path / "zapret-discord-youtube-1.10.3")
    entry = installs.register(root)
    cache = isolated / "strategy-cache.json"
    cache.write_text(json.dumps({
        entry.uid: {"strategy": "general (ALT9).bat", "checked": 9},
        str(root): {"strategy": "general (ALT7).bat", "checked": 1,
                    "note": "старая"},
    }), encoding="utf-8")

    autoselect.migrate_cache()
    stored = json.loads(cache.read_text(encoding="utf-8"))
    assert set(stored) == {entry.uid}
    assert stored[entry.uid]["strategy"] == "general (ALT9).bat"
    assert stored[entry.uid]["checked"] == 9
    assert stored[entry.uid]["note"] == "старая"


def test_strategy_cache_migration_prefers_fresher_entry(isolated, tmp_path):
    """При конфликте strategy/checked побеждает более свежая запись."""
    root = make_install(tmp_path / "zapret-discord-youtube-1.10.3")
    entry = installs.register(root)
    cache = isolated / "strategy-cache.json"
    cache.write_text(json.dumps({
        entry.uid: {"strategy": "general (ALT9).bat", "checked": 1},
        str(root): {"strategy": "general (ALT7).bat", "checked": 9},
    }), encoding="utf-8")

    autoselect.migrate_cache()
    stored = json.loads(cache.read_text(encoding="utf-8"))
    assert stored[entry.uid]["strategy"] == "general (ALT7).bat"
    assert stored[entry.uid]["checked"] == 9


def test_strategy_cache_migration_is_idempotent(isolated, tmp_path):
    root = make_install(tmp_path / "zapret-discord-youtube-1.10.3")
    installs.register(root)
    cache = isolated / "strategy-cache.json"
    cache.write_text(json.dumps({str(root): {"strategy": "general (ALT7).bat",
                                             "checked": 1}}), encoding="utf-8")

    assert autoselect.migrate_cache()
    after_first = cache.read_bytes()
    assert autoselect.migrate_cache() == []
    assert cache.read_bytes() == after_first, "без миграций файл не переписывается"


def test_strategy_cache_without_migrations_is_not_rewritten(isolated):
    cache = isolated / "strategy-cache.json"
    original = json.dumps({"a1b2c3d4e5f6": {"strategy": "general.bat",
                                          "checked": 1}})
    cache.write_text(original, encoding="utf-8")
    assert autoselect.migrate_cache() == []
    assert cache.read_text(encoding="utf-8") == original


def test_strategy_cache_corrupt_is_left_alone(isolated):
    cache = isolated / "strategy-cache.json"
    cache.write_text("{ not json ,,,", encoding="utf-8")
    assert autoselect.migrate_cache() == []
    assert cache.read_text(encoding="utf-8") == "{ not json ,,,"
    assert autoselect.load_best("C:\\z\\x") is None


def test_strategy_cache_with_bom_is_read(isolated, tmp_path):
    """BOM (внешний редактор) - не порча: кэш читается и мигрирует."""
    root = make_install(tmp_path / "zapret-discord-youtube-1.10.3")
    entry = installs.register(root)
    cache = isolated / "strategy-cache.json"
    cache.write_text("\ufeff" + json.dumps(
        {str(root): {"strategy": "general (ALT7).bat", "checked": 1}}),
        encoding="utf-8")

    assert autoselect.migrate_cache()
    stored = json.loads(cache.read_text(encoding="utf-8-sig"))
    assert stored[entry.uid]["strategy"] == "general (ALT7).bat"


def test_strategy_cache_non_dict_entry_stays(isolated, tmp_path):
    """Запись-не-словарь под ключом-путём не теряется при миграции соседей."""
    root = make_install(tmp_path / "zapret-discord-youtube-1.10.3")
    other = make_install(tmp_path / "zapret-discord-youtube-1.10.2")
    installs.register(root)
    entry = installs.register(other)
    cache = isolated / "strategy-cache.json"
    cache.write_text(json.dumps({
        str(root): "не словарь",
        str(other): {"strategy": "general (ALT2).bat", "checked": 1},
    }), encoding="utf-8")

    autoselect.migrate_cache()
    stored = json.loads(cache.read_text(encoding="utf-8"))
    assert stored[str(root)] == "не словарь"
    assert stored[entry.uid]["strategy"] == "general (ALT2).bat"


def test_strategy_cache_trailing_separator_is_not_a_migration(isolated, tmp_path):
    """Нормализация пути - не миграция: ключ не переписывается и не логируется."""
    ghost = str(tmp_path / "ghost-install") + os.sep
    cache = isolated / "strategy-cache.json"
    cache.write_text(json.dumps({ghost: {"strategy": "general.bat",
                                        "checked": 1}}), encoding="utf-8")
    assert autoselect.migrate_cache() == []
    stored = json.loads(cache.read_text(encoding="utf-8"))
    assert ghost in stored


# -- единая точка смены установки --------------------------------------------

def test_set_install_updates_root_and_pushes_state(isolated, monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "zapret_dir_info", lambda: (None, ""))
    from ui.webapp import App

    app = App()
    sent: list[tuple[str, object]] = []
    app.emitter.emit = lambda kind, payload=None: sent.append((kind, payload))
    app._collect_state = lambda: {"zapret_dir": str(tmp_path / "z")}

    app.set_install(tmp_path / "z", "manual")
    assert app.zapret_root == tmp_path / "z"
    assert app.zapret_source == "manual"
    assert ("state", {"zapret_dir": str(tmp_path / "z")}) in sent

    app.set_install(None, "")
    assert app.zapret_root is None
    assert app.zapret_source == "settings"
