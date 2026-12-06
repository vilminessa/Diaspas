"""История замеров: чтобы видеть «было/стало», а не «последний экран».

Пробы раньше жили только в памяти окна: закрыл Diaspas - сравнить
результат с тем, что было до смены стратегии, нечем. Записи лежат в
JSONL (доли секунды на запись, файл читается вручную) с ограничением
по числу строк: журнал не должен расти бесконечно.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from . import paths

LIMIT = 300


def history_file() -> Path:
    return paths.app_dir() / "probes-history.jsonl"


def append(record: dict) -> dict:
    """Добавить замер; возвращает запись с проставленным ts.

    Файл перезаписывается целиком (последние LIMIT записей): это проще,
    чем ротация, и размер в сотни строк не весит ничего.
    """
    record.setdefault("ts", int(time.time()))
    path = history_file()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        lines = tail_raw(LIMIT - 1)
        lines.append(json.dumps(record, ensure_ascii=False))
        path.write_text("\n".join(lines) + "\n", encoding="utf-8",
                        newline="\n")
    except OSError:
        # история - вспомогательная: её потеря не должна ронять пробы
        pass
    return record


def tail_raw(n: int) -> list[str]:
    path = history_file()
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return []
    lines = [line for line in text.splitlines() if line.strip()]
    return lines[-n:] if n > 0 else []


def tail(n: int = 20) -> list[dict]:
    """Последние записи (старшие первыми); битые строки пропускаются."""
    out: list[dict] = []
    for line in tail_raw(n):
        try:
            data = json.loads(line)
        except ValueError:
            continue
        if isinstance(data, dict):
            out.append(data)
    return out


def last() -> dict | None:
    entries = tail(1)
    return entries[-1] if entries else None


def target_changes() -> list[dict]:
    """«Было/стало» по цели между двумя последними замерами.

    ``tail`` отдаёт старшими первыми: [предыдущий, текущий]. Записи без
    поцельных данных (старый формат) и первая запись дают пустой список -
    сравнение не должно ронять диагностику.
    """
    entries = tail(2)
    if len(entries) < 2:
        return []
    prev, cur = entries[0], entries[1]
    prev_t = prev.get("targets")
    cur_t = cur.get("targets")
    if not isinstance(prev_t, dict) or not isinstance(cur_t, dict):
        return []
    if not prev_t or not cur_t:
        return []
    out: list[dict] = []
    for gname, gmap in cur_t.items():
        if not isinstance(gmap, dict):
            continue
        pmap = prev_t.get(gname)
        if not isinstance(pmap, dict):
            continue
        for tname, now in gmap.items():
            was = pmap.get(tname)
            if was is None or bool(was) == bool(now):
                continue
            out.append({"group": str(gname), "name": str(tname),
                        "was": bool(was), "now": bool(now)})
    return out


def clear() -> None:
    try:
        history_file().unlink()
    except OSError:
        pass


def fmt_ts(value: int) -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(value or 0))
