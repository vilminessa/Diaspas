"""Экспорт журнала (вкладка «Журнал»): фильтр по типу + снимок состояния.

Регрессия из плана: кнопки «Копировать»/«Открыть файл» были, а
структурированного экспорта для разбора не было. Проверяем:
* фильтр применяется к ЗАПИСЯМ - traceback не теряет тело под error и не
  показывается под info;
* секреты (tg://proxy-ссылка, token=, password=) не попадают в файл;
* снимок состояния не имеет побочных эффектов и не трогает watchdog;
* имя файла резервируется, запись атомарна, ошибки возвращаются словарём.
"""

import json
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import log as dlog, paths, service, tgproxy  # noqa: E402
from ui.webapp import (App, _log_matches, _public_settings,  # noqa: E402
                       _redact_line, _reserve_path)


def make_app(tmp_path, monkeypatch):
    """App с изолированными настройками и подменённой службой.

    Папка установки - tmp-путь, а не C:/zapret/...: тесты не должны
    зависеть от реальной машины (как в conftest).
    """
    monkeypatch.setattr(paths, "app_dir", lambda: tmp_path)
    paths.write_settings({"active_preset": "ubisoft"})
    st = service.ServiceState(installed=True, running=True,
                              start_type="Automatic",
                              strategy="general (ALT11)", pid=1234,
                              binpath="")
    monkeypatch.setattr(service, "state", lambda log=None: st)
    app = App()
    app.zapret_root = tmp_path / "zapret"
    return app, st


class FakeWindow:
    """Окно pywebview с подменённым диалогом сохранения."""

    def __init__(self, chosen=None, fail=False):
        self.chosen = chosen
        self.fail = fail
        self.calls = []

    def create_file_dialog(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        if self.fail:
            raise RuntimeError("диалог сломан")
        return self.chosen


def exported(app, level="all") -> dict:
    """Экспорт и разобранный JSON (файл пишется рядом с журналом)."""
    res = app.export_log(level)
    assert res["ok"] is True, res
    return json.loads(Path(res["path"]).read_text(encoding="utf-8"))


# -- базовый состав ---------------------------------------------------------

def test_export_log_writes_default_file(tmp_path, monkeypatch):
    """Без окна файл пишется рядом с журналом - и его можно читать глазами."""
    import version as app_version

    app, _ = make_app(tmp_path, monkeypatch)
    res = app.export_log()
    assert res["ok"] is True
    path = Path(res["path"])
    assert path.parent == tmp_path
    assert path.name.startswith("diaspas-report-") and path.suffix == ".json"

    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["app"]["name"] == "Diaspas"
    assert data["app"]["version"] == app_version.__version__
    assert data["app"]["label"] == app_version.label()
    assert data["app"]["generated_at"]
    # состояние: служба и установка на месте
    assert data["state"]["installed"] is True
    assert data["state"]["running"] is True
    assert data["state"]["strategy"] == "general (ALT11)"
    assert data["state"]["zapret_dir"] == str(tmp_path / "zapret")
    # настройки и журнал
    assert data["settings"]["active_preset"] == "ubisoft"
    assert data["log"]["filter"] == "all"
    assert isinstance(data["log"]["lines"], list)


def test_export_log_unknown_filter_is_all(tmp_path, monkeypatch):
    app, _ = make_app(tmp_path, monkeypatch)
    res = app.export_log("bogus")
    assert res["ok"] is True and res["filter"] == "all"


# -- MAJOR 1: фильтр по записям, а не по физическим строкам -------------------

def test_export_log_groups_traceback(tmp_path, monkeypatch):
    """Тело реального traceback'а наследует уровень: error видит, info - нет."""
    app, _ = make_app(tmp_path, monkeypatch)
    dlog.log_path().unlink(missing_ok=True)
    dlog.write("info", "маркер-до")
    try:
        raise ValueError("бум-маркер")
    except ValueError:
        app.log("exception", f"контекст: {traceback.format_exc()}")
    dlog.write("info", "маркер-после")

    errs = exported(app, "error")["log"]["lines"]
    text = "\n".join(errs)
    assert "Traceback" in text and "бум-маркер" in text
    assert any(line.strip().startswith("File ") for line in errs), \
        "строки File... - продолжение записи, а не отдельные info"
    assert "маркер-до" not in text and "маркер-после" not in text

    infos = exported(app, "info")["log"]["lines"]
    assert any("маркер-до" in line for line in infos)
    assert not any("бум-маркер" in line or "Traceback" in line
                   or line.strip().startswith("File ") for line in infos), \
        "тело трейсбека не должно выглядеть info-строками"


def test_read_includes_rotated_part(tmp_path, monkeypatch):
    """Экспорт берёт и diaspas.log.old - более ранние записи идут первыми."""
    monkeypatch.setattr(paths, "app_dir", lambda: tmp_path)
    (tmp_path / "diaspas.log.old").write_text(
        "2026-01-01 00:00:00 [warning] из старого\n", encoding="utf-8")
    (tmp_path / "diaspas.log").write_text(
        "2026-01-02 00:00:00 [info] из текущего\n", encoding="utf-8")
    lines = dlog.read(include_old=True)
    assert lines[0].endswith("из старого")
    assert lines[-1].endswith("из текущего")


# -- MAJOR 2: секреты не покидают машину --------------------------------------

def test_export_log_redacts_secrets(tmp_path, monkeypatch):
    """Строка журнала со ссылкой/токеном не попадает в файл как есть."""
    app, _ = make_app(tmp_path, monkeypatch)
    dlog.log_path().unlink(missing_ok=True)
    dlog.write("error", "tg://proxy?server=1.2.3.4&port=443&secret=DEADBEEF")
    dlog.write("error", "token=ABC123 password: hunter2")
    dlog.write("error", "Authorization: Bearer aaa.bbb.ccc")

    res = app.export_log()
    text = Path(res["path"]).read_text(encoding="utf-8")
    for secret in ("DEADBEEF", "ABC123", "hunter2", "aaa.bbb.ccc"):
        assert secret not in text, f"секрет {secret!r} утёк в экспорт"
    # контекст ошибки остаётся читаемым
    assert "tg://proxy?***" in text
    assert "password: ***" in text


def test_redact_line_masks_common_forms():
    out = _redact_line("secret=abc token: def Bearer xyz")
    assert "abc" not in out and "def" not in out and "xyz" not in out
    assert out.count("***") == 3
    # обычный текст не портится
    assert _redact_line("служба запущена (pid=42)") == "служба запущена (pid=42)"


# -- MINOR 3: снимок без побочных эффектов ------------------------------------

def test_export_state_has_no_side_effects(tmp_path, monkeypatch):
    """Экспорт не пишет last_known_preset, не съедает warnings и не трогает
    _last_st watchdog'а."""
    app, _ = make_app(tmp_path, monkeypatch)
    before = paths.read_settings()
    app._last_st = "sentinel"
    data = app._export_state()
    assert data["installed"] is True
    assert app._last_st == "sentinel", "watchdog не должен видеть чужое"
    assert app._warned_drift is False
    assert app._warned_missing_service is False
    assert paths.read_settings() == before, "settings.json не переписан"
    # обычный снимок по-прежнему предупреждает и запоминает дрейф
    app.state()
    assert paths.read_settings().get("last_known_preset") == "ubisoft"
    assert app._warned_drift is True


# -- MINOR 4/5: запись, ошибки, резервация имён -------------------------------

def test_export_log_save_dialog_chooses_path(tmp_path, monkeypatch):
    """Окно есть - путь выбирает диалог сохранения, а не дефолт."""
    import webview

    app, _ = make_app(tmp_path, monkeypatch)
    target = tmp_path / "chosen" / "report.json"
    app.window = FakeWindow((str(target),))
    res = app.export_log()
    assert res["ok"] is True and Path(res["path"]) == target
    assert target.is_file()
    args, kwargs = app.window.calls[0]
    assert args[0] == webview.SAVE_DIALOG
    assert kwargs["save_filename"].startswith("diaspas-report-")


def test_export_log_cancel_writes_nothing(tmp_path, monkeypatch):
    app, _ = make_app(tmp_path, monkeypatch)
    app.window = FakeWindow(None)
    res = app.export_log()
    assert res["ok"] is False and res["cancelled"] is True
    assert not list(tmp_path.glob("diaspas-report-*.json"))


def test_export_log_dialog_failure_falls_back(tmp_path, monkeypatch):
    """Сбой диалога не отменяет экспорт: пишем рядом с журналом."""
    app, _ = make_app(tmp_path, monkeypatch)
    app.window = FakeWindow(fail=True)
    res = app.export_log()
    assert res["ok"] is True
    assert Path(res["path"]).parent == tmp_path
    assert Path(res["path"]).is_file()


def test_export_log_write_error_returns_dict(tmp_path, monkeypatch):
    """Ошибка записи - {"ok": false, "error": ...}, без сырого трейсбека и
    мусора от резервации/tmp."""
    app, _ = make_app(tmp_path, monkeypatch)

    def boom(src, dst):
        raise OSError("диск переполнен")

    monkeypatch.setattr("ui.webapp.os.replace", boom)
    res = app.export_log()
    assert res["ok"] is False and "диск переполнен" in res["error"]
    assert not list(tmp_path.glob("diaspas-report-*"))
    assert not list(tmp_path.glob("*.tmp"))


def test_reserve_path_is_atomic_and_unique(tmp_path):
    """exists()+запись гонятся; резервация через 'x' - нет."""
    base = tmp_path / "report.json"
    first = _reserve_path(base)
    second = _reserve_path(base)
    assert first == base and second.name == "report-1.json"
    assert first.is_file() and second.is_file()
    third = _reserve_path(base)
    assert third.name == "report-2.json"


# -- юнит-семантика (та же, что в app.js) -------------------------------------

def test_level_of_parses_actual_format():
    assert dlog.level_of(dlog.format_line("warning", "текст")) == "warning"
    assert dlog.level_of(dlog.format_line("exception", "boom")) == "exception"
    assert dlog.level_of('  File "x.py", line 1') == ""
    assert dlog.level_of("") == ""


def test_split_records_and_record_level():
    lines = [
        "2026-01-01 00:00:00 [error] контекст: Traceback",
        '  File "x.py", line 1, in f',
        "ValueError: бум",
        "2026-01-01 00:00:01 [info] дальше",
    ]
    records = dlog.split_records(lines)
    assert len(records) == 2
    assert dlog.record_level(records[0]) == "error"
    assert records[0][1:] == lines[1:3]
    assert dlog.record_level(records[1]) == "info"


def test_log_matches_semantics():
    err = ["2026-01-01 00:00:00 [error] boom", "ValueError: x"]
    exc = ["2026-01-01 00:00:00 [exception] boom", "Traceback"]
    bare = ["  File x"]
    assert _log_matches(err, "all") is True
    assert _log_matches(err, "error") is True
    assert _log_matches(exc, "error") is True, "exception - это ошибка"
    assert _log_matches(err, "warning") is False
    assert _log_matches(bare, "info") is True, "без метки - как в окне: info"
    assert _log_matches(bare, "error") is False


def test_public_settings_strips_secrets_nonrecursive():
    settings = {"lang": "ru", "tray": True, "tray_hwnd": 1, "tray_pid": 2,
                "tg_token": "x", "proxy_secret": "y", "session_id": "z",
                "cookie_jar": "c", "auth_mode": "m",
                "presets": [{"token": "вложенное остаётся"}]}
    out = _public_settings(settings)
    assert out["lang"] == "ru" and out["tray"] is True
    for key in ("tray_hwnd", "tray_pid", "tg_token", "proxy_secret",
                "session_id", "cookie_jar", "auth_mode"):
        assert key not in out
    # рекурсии нет - известное ограничение, зафиксированное в докстринге
    assert out["presets"][0]["token"] == "вложенное остаётся"


# -- бандл и переводы --------------------------------------------------------

def test_journal_tab_has_export_button():
    """Бандл: кнопка экспорта, общий фильтр и склейка записей встроены."""
    from ui.bundle import INDEX_HTML
    assert 'id="btn-log-export"' in INDEX_HTML
    assert "api().export_log(S.logFilter)" in INDEX_HTML
    assert "logMatches" in INDEX_HTML, "фильтр и экспорт делят одну семантику"
    assert "prev.raw" in INDEX_HTML, "окно склеивает продолжения записей"
    assert "btn.disabled = true" in INDEX_HTML, "повторный клик не плодит файлы"


def test_export_keys_translated():
    import i18n
    for key in ("ui.log.export", "ui.log.export_hint", "msg.log.exported",
                "msg.log.export_cancelled"):
        assert key in i18n.RU and key in i18n.EN
    # статический title переводится прогоном по by_text - текст должен
    # совпадать с ключом каталога (та же нормализация, что в окне)
    cat = i18n.catalog()["by_text"]
    assert cat[i18n._norm(i18n.RU["ui.log.export_hint"])] == \
        i18n.EN["ui.log.export_hint"]
    html = (Path(__file__).resolve().parents[1]
            / "ui_src" / "index.html").read_text(encoding="utf-8")
    assert i18n.RU["ui.log.export_hint"] in html
