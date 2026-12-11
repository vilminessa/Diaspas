"""Диагноз одной кнопкой: пробы + служба + журнал -> что сломано и что делать.

Отдельные сигналы уже есть (пробы всех групп, код выхода службы, хвост
журнала, исключения активного пресета, «было/стало» по цели) - здесь они
складываются в один вердикт с одной рекомендацией, чтобы пользователь не
собирал вывод сам по четырём вкладкам.

A/B остаётся отдельной кнопкой: он качает службу и длится десятки секунд,
а «Диагностика» обязана отвечать за секунды; при живой службе и падающих
целях вердикт прямо рекомендует перебор/A/B.
"""

from __future__ import annotations


def _failed(report: dict) -> list[tuple[str, str]]:
    """(группа, цель) для всех неответивших целей."""
    out: list[tuple[str, str]] = []
    for gname, grep in (report.get("groups") or {}).items():
        if not isinstance(grep, dict):
            continue
        for tname, t in (grep.get("targets") or {}).items():
            if isinstance(t, dict) and not t.get("ok"):
                out.append((str(gname), str(tname)))
    return out


def _crashed(st, journal: list[str]) -> bool:
    """1067 - «процесс упал сразу»; журнал подхватывает и старые падения."""
    try:
        if int(getattr(st, "exit_code", 0) or 0) == 1067:
            return True
    except (TypeError, ValueError):
        pass
    return any("1067" in line for line in journal)


def verdict(report: dict, st, *, journal: list[str] | None = None,
            excluded: list[str] | None = None,
            changes: list[str] | None = None) -> dict:
    """Один вердикт: kind + title + recommendation + детали.

    ``st`` - ServiceState-подобный (installed/running/pid/exit_code).
    Приоритет: службы нет -> падает -> процесса нет -> всё ок ->
    цели в исключениях пресета -> виновата стратегия/DPI.
    """
    failed = _failed(report)
    base = {
        "failed": [f"{g}/{n}" for g, n in failed],
        "excluded": list(excluded or ()),
        "changes": list(changes or ()),
        "probes": {"state": report.get("state"),
                   "count": report.get("count"),
                   "total": report.get("total")},
    }
    journal = [str(line) for line in (journal or ())]

    if not getattr(st, "installed", False):
        return {**base, "kind": "no_service",
                "title": "Служба zapret не установлена",
                "recommendation": "Примените пресет - он создаст службу "
                                  "(понадобятся права администратора)."}

    if not getattr(st, "running", False):
        pid = int(getattr(st, "pid", 0) or 0)
        if pid:
            # процесс жив при остановленной службе: сирота после падения
            # или прерванного перебора - держит WinDivert и мешает старту
            return {**base, "kind": "orphan",
                    "title": f"Служба остановлена, но процесс обхода жив "
                             f"(PID {pid})",
                    "recommendation": "Сирота после падения/прерванного "
                                      "перебора: он держит WinDivert и "
                                      "мешает запуску. Завершите его "
                                      "кнопкой ниже и запустите службу."}
        if _crashed(st, journal):
            return {**base, "kind": "crash",
                    "title": "Служба падает сразу после старта (код 1067)",
                    "recommendation": "Чаще всего виноват WinDivert: "
                                       "WinDivert64.sys блокирует антивирус "
                                       "или драйвер «завис» после серии "
                                       "ручных остановок (лечится "
                                       "перезагрузкой). Проверьте журнал "
                                       "и антивирус."}
        return {**base, "kind": "stopped",
                "title": "Служба остановлена",
                "recommendation": "Запустите её: примените пресет на "
                                   "вкладке «Обзор»."}

    if not getattr(st, "pid", 0):
        return {**base, "kind": "no_process",
                "title": "Служба RUNNING, но процесса обхода нет",
                "recommendation": "WinDivert не загрузился: перезапустите "
                                   "службу; если повторяется - проверьте "
                                   "антивирус (WinDivert64.sys)."}

    if report.get("state") == "full":
        return {**base, "kind": "ok",
                "title": f"Всё работает: {report.get('count')}/"
                         f"{report.get('total')} целей отвечают",
                "recommendation": "Ничего не требуется."}

    if base["excluded"]:
        return {**base, "kind": "excluded",
                "title": "Не проходят цели, попавшие в исключения "
                         "пресета: " + ", ".join(base["excluded"]),
                "recommendation": "Уберите эти домены из исключений "
                                   "пресета или смените пресет."}

    return {**base, "kind": "strategy",
            "title": f"Обход запущен, но проходит "
                     f"{report.get('count')}/{report.get('total')} целей",
            "recommendation": "Похоже на стратегию/DPI: нажмите «Перебрать "
                               "стратегии». Если цель блокируется провайдером "
                               "на уровне IP, смена стратегии не поможет - "
                               "это видно по A/B."}
