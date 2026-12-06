"""Каталог переводов: полнота EN, плейсхолдеры, язык из настроек, by_text."""

import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import i18n  # noqa: E402
from core import paths  # noqa: E402

_PLACE = re.compile(r"\{(\w+)\}")


def test_en_covers_ru_completely():
    """Каждый ключ есть на обоих языках, пустых переводов нет."""
    assert set(i18n.EN) == set(i18n.RU)
    assert all(str(v).strip() for v in i18n.RU.values())
    assert all(str(v).strip() for v in i18n.EN.values())


def test_placeholders_match_per_key():
    """EN обязан повторять {поля} RU - иначе format упадёт на языке."""
    for key in i18n.RU:
        assert (_PLACE.findall(i18n.RU[key])
                == _PLACE.findall(i18n.EN[key])), key


@pytest.fixture()
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "app_dir", lambda: tmp_path)
    return tmp_path


def test_lang_defaults_to_ru_and_switches(isolated):
    assert i18n.lang() == "ru"
    assert i18n.tr("status.title") == "Состояние"

    assert i18n.set_lang("en") is True
    assert i18n.lang() == "en"
    assert i18n.tr("status.title") == "State"

    assert i18n.set_lang("xx") is False, "неизвестный язык не записывается"
    assert i18n.lang() == "en"
    assert i18n.set_lang("ru") is True
    assert i18n.tr("status.title") == "Состояние"


def test_tr_formats_and_falls_back_to_key(isolated):
    assert i18n.tr("select.progress", done=2, total=3) == "2/3"
    i18n.set_lang("en")
    assert i18n.tr("select.progress", done=2, total=3) == "2/3"
    # отсутствующий ключ возвращает себя - падение перевода видно
    assert i18n.tr("no.such.key") == "no.such.key"


def test_catalog_by_text_covers_static_ui():
    """by_text - то, что применяет статический прогон окна (normI18n в паре)."""
    cat = i18n.catalog()
    assert cat["ru"] is i18n.RU and cat["en"] is i18n.EN
    assert cat["by_text"][i18n._norm("Обзор")] == "Overview"
    assert cat["by_text"][i18n._norm("Перебрать проваленные")] == "Retry failed"
    # «…» в HTML и «...» в словаре - один и тот же ключ нормализации
    assert i18n._norm("Указать папку…") == i18n._norm("Указать папку...")
    assert cat["by_text"][i18n._norm("Указать папку…")] == "Choose folder..."
    assert i18n._norm("  проверяю\u00a0… ") == "проверяю..."


def test_catalog_is_json_serializable():
    import json
    blob = json.dumps(i18n.catalog(), ensure_ascii=False)
    assert '"Overview"' in blob and "Обзор" in blob
