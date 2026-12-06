"""CRUD пользовательских пресетов (Этап C): ядро + мост API.

Правила этапа: встроенные не изменяются и не удаляются, активный пресет
не удаляется, всё валидируется ДО записи в настройки, связка
«пресет + стратегия + домены» создаётся из окна и переживает перезапуск
(хранение - settings["presets"], тот же формат, что импорт связки).
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import paths, presets as pm, service  # noqa: E402
from ui.webapp import App  # noqa: E402


@pytest.fixture()
def root(tmp_path) -> Path:
    """Мини-установка flowseal: две стратегии есть - валидация их видит."""
    r = tmp_path / "zap"
    (r / "bin").mkdir(parents=True)
    (r / "bin" / "winws.exe").write_bytes(b"MZ")
    (r / "service.bat").write_text("@echo off\r\n", encoding="utf-8")
    (r / "general (ALT11).bat").write_text("x", encoding="utf-8")
    (r / "general (ALT7).bat").write_text("x", encoding="utf-8")
    return r


@pytest.fixture()
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "app_dir", lambda: tmp_path)
    monkeypatch.setattr(paths, "zapret_dir_info", lambda: (None, ""))
    return tmp_path


def data(**kw) -> dict:
    base = {"title": "Мой пресет", "strategy": "general (ALT11).bat",
            "game_filter": "", "ipset": "",
            "exclude_domains": ["ea.com"], "exclude_ips": ["10.0.0.0/8"],
            "general_domains": ["example.org"], "description": "описание"}
    base.update(kw)
    return base


# -- ядро --------------------------------------------------------------------

def test_save_creates_then_updates_custom(isolated, root):
    key = pm.save_preset(data(), root)
    assert key and not pm.is_builtin(key)
    saved = next(p for p in pm.load_presets(root) if p.key == key)
    assert saved.title == "Мой пресет"
    assert saved.exclude_domains == ("ea.com",)
    assert saved.exclude_ips == ("10.0.0.0/8",)
    assert saved.general_domains == ("example.org",)

    # обновление: ключ остаётся, поля заменяются, дублей нет
    assert pm.save_preset(data(key=key, title="Переименован"), root) == key
    rows = [p for p in pm.load_presets(root) if p.key == key]
    assert len(rows) == 1 and rows[0].title == "Переименован"


def test_save_builtin_creates_copy_builtins_untouched(isolated, root):
    key = pm.save_preset(data(key="discord_youtube"), root)
    assert key != "discord_youtube" and not pm.is_builtin(key)
    src = next(p for p in pm.DEFAULT_PRESETS if p.key == "discord_youtube")
    assert src.title == "Discord / YouTube", "встроенный не переписан"


def test_validation_rejects_junk_before_write(isolated, root):
    with pytest.raises(ValueError, match="название"):
        pm.save_preset(data(title="   "), root)
    with pytest.raises(ValueError, match="нет стратегии"):
        pm.save_preset(data(strategy="general (NOPE).bat"), root)
    with pytest.raises(ValueError, match="Game Filter"):
        pm.save_preset(data(game_filter="udp2"), root)
    with pytest.raises(ValueError, match="IPSet"):
        pm.save_preset(data(ipset="всё"), root)
    with pytest.raises(ValueError, match="домен"):
        pm.save_preset(data(exclude_domains=["http://ea.com"]), root)
    with pytest.raises(ValueError, match="домен"):
        pm.save_preset(data(general_domains=["example.com/путь"]), root)
    with pytest.raises(ValueError, match="CIDR"):
        pm.save_preset(data(exclude_ips=["not-an-ip"]), root)
    # ни одна попытка не дошла до записи
    assert not (paths.read_settings().get("presets") or [])


def test_delete_rules(isolated, root):
    with pytest.raises(ValueError, match="встроенный"):
        pm.delete_preset("discord_youtube")

    key = pm.save_preset(data(), root)
    settings = paths.read_settings()
    settings["active_preset"] = key
    paths.write_settings(settings)
    with pytest.raises(ValueError, match="активный"):
        pm.delete_preset(key)

    settings = paths.read_settings()
    settings["active_preset"] = None
    paths.write_settings(settings)
    assert pm.delete_preset(key) == key
    assert not [p for p in pm.load_presets(root) if p.key == key]
    with pytest.raises(ValueError, match="нет"):
        pm.delete_preset(key)


def test_duplicate_copies_fields(isolated, root):
    key = pm.duplicate_preset("apex_ea", root)
    assert key.startswith("apex_ea_copy")
    copy = next(p for p in pm.load_presets(root) if p.key == key)
    src = next(p for p in pm.DEFAULT_PRESETS if p.key == "apex_ea")
    assert copy.title.endswith("(копия)")
    assert copy.game_filter == src.game_filter == "all"
    assert copy.ipset == src.ipset == "any"
    assert copy.exclude_domains == src.exclude_domains
    # вторая копия получает другой ключ
    assert pm.duplicate_preset("apex_ea", root) != key
    with pytest.raises(ValueError, match="не найден"):
        pm.duplicate_preset("нет_такого", root)


# -- API ---------------------------------------------------------------------

@pytest.fixture()
def app(isolated, root, monkeypatch):
    class St:
        installed = True
        running = True
        start_type = "Automatic"
        strategy = "general (ALT11)"
        pid = 123
        exit_code = 0
        binpath = ""

    monkeypatch.setattr(service, "state", lambda log=None: St())
    instance = App()
    instance.emitter.emit = lambda *a, **k: None
    instance.zapret_root = root
    return instance


def test_api_presets_rows_carry_editor_fields(app):
    rows = app.presets()
    assert rows, "встроенные пресеты должны отдаваться"
    assert all("custom" in r and "general_domains" in r for r in rows)
    assert all(not r["custom"] for r in rows), "builtin: custom=False"


def test_api_crud_roundtrip(app):
    res = app.preset_save(data())
    assert res["ok"] is True, res
    key = res["key"]

    row = next(r for r in app.presets() if r["key"] == key)
    assert row["custom"] is True
    assert row["general_domains"] == ["example.org"]
    assert row["exclude_ips"] == ["10.0.0.0/8"]

    # ошибка валидации - ответ, а не исключение
    bad = app.preset_save(data(title=""))
    assert bad["ok"] is False and bad["error"]

    dup = app.preset_duplicate(key)
    assert dup["ok"] is True and dup["key"] != key

    dele = app.preset_delete(key)
    assert dele["ok"] is True
    assert key not in [r["key"] for r in app.presets()]

    # builtin удалить нельзя - ядро отвечает понятной ошибкой
    gone = app.preset_delete("discord_youtube")
    assert gone["ok"] is False and "встроенный" in gone["error"]


def test_api_save_without_dir_is_honest(app):
    app.zapret_root = None
    res = app.preset_save(data())
    assert res["ok"] is False and res["error"]
    assert app.preset_delete("x")["ok"] is False
    assert app.preset_duplicate("x")["ok"] is False
