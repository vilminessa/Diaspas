"""Watchdog падающей службы: подтверждение падения, лимит, подсказка.

Фиктивные ServiceState-подобные объекты + подсчёт времени: без реальной
службы и без фоновых потоков.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import watchdog  # noqa: E402


class St:
    def __init__(self, running, exit_code=0):
        self.running = running
        self.exit_code = exit_code


def test_watchdog_ignores_never_running():
    """Службу не включали (пресет «Выкл», ручная остановка) - не наша инициатива."""
    wd = watchdog.Watchdog(now=lambda: 1000.0)
    assert wd.observe(St(False, 1067)) is None
    assert wd.observe(St(False, 1067)) is None
    assert wd.restarts == 0


def test_watchdog_confirms_fall_then_restarts():
    now = [1000.0]
    wd = watchdog.Watchdog(now=lambda: now[0])
    assert wd.observe(St(True)) is None
    # первый опрос остановки - пауза (пересоздание службы держит паузу
    # короче цикла опроса)
    assert wd.observe(St(False, 1067)) is None
    act = wd.observe(St(False, 1067))
    assert act == {"action": "restart", "reason": "1067", "attempt": 1}

    # служба поднялась - счётчик попыток остаётся, но эпизод закрыт
    assert wd.observe(St(True)) is None
    assert wd.restarts == 1


def test_watchdog_cooldown_second_attempt_then_limit():
    now = [1000.0]
    wd = watchdog.Watchdog(now=lambda: now[0], cooldown=600)
    wd.observe(St(True))
    wd.observe(St(False, 1067))
    assert wd.observe(St(False, 1067))["action"] == "restart"   # 1-й

    # не поднялась: сразу после попытки - cooldown -> одно предупреждение
    warn = wd.observe(St(False, 1067))
    assert warn["action"] == "warn" and warn["attempt"] == 1
    assert wd.observe(St(False, 1067)) is None, "предупреждение одно"

    # cooldown истёк - вторая попытка
    now[0] += 601
    act = wd.observe(St(False, 1067))
    assert act["action"] == "restart" and act["attempt"] == 2

    # лимит исчерпан - только предупреждение, без тринадцатой перезагрузки
    now[0] += 601
    assert wd.observe(St(False, 1067))["action"] == "warn"
    assert wd.observe(St(False, 1067)) is None
    assert wd.restarts == watchdog.MAX_RESTARTS == 2


def test_watchdog_reason_without_code():
    now = [1000.0]
    wd = watchdog.Watchdog(now=lambda: now[0])
    wd.observe(St(True))
    wd.observe(St(False, 0))
    act = wd.observe(St(False, 0))
    assert act["action"] == "restart" and act["reason"] == "остановлена"


def test_watchdog_limit_resets_after_stable_run():
    """Стабильная работа закрывает эпизод: лимит попыток снова свободен.

    Без сброса два ложных срабатывания съедали бы обе попытки на весь
    остаток сессии, а реальное падение получало бы только warn.
    """
    now = [1000.0]
    wd = watchdog.Watchdog(now=lambda: now[0], stable=300, cooldown=0)
    wd.observe(St(True))
    wd.observe(St(False, 1067))
    assert wd.observe(St(False, 1067))["action"] == "restart"   # 1-й
    wd.observe(St(True))
    wd.observe(St(False, 1067))
    assert wd.observe(St(False, 1067))["action"] == "restart"   # 2-й
    assert wd.restarts == watchdog.MAX_RESTARTS

    # лимит исчерпан - только предупреждение
    wd.observe(St(True))
    wd.observe(St(False, 1067))
    assert wd.observe(St(False, 1067))["action"] == "warn"

    # ...но служба снова поднялась и стабильно простояла >= stable:
    # эпизод закрыт, лимит попыток свободен
    wd.observe(St(True))            # таймер стабильности идёт с этого момента
    now[0] += 301
    wd.observe(St(True))            # непрерывный running 301с
    assert wd.restarts == 0
    wd.observe(St(False, 1067))
    assert wd.observe(St(False, 1067))["action"] == "restart"
    assert wd.restarts == 1


def test_watchdog_stable_timer_counts_continuous_running():
    """Таймер стабильности меряет только непрерывный running: падение
    обнуляет его, короткий отрезок не даёт сброса лимита."""
    now = [1000.0]
    wd = watchdog.Watchdog(now=lambda: now[0], stable=300, cooldown=0)
    wd.observe(St(True))                    # since=1000
    wd.observe(St(False, 1067))
    assert wd.observe(St(False, 1067))["action"] == "restart"   # restarts=1

    now[0] = 1300                           # служба снова поднялась
    wd.observe(St(True))                    # since=1300 (после останова)
    now[0] = 1400                           # 100с работы
    wd.observe(St(True))
    assert wd.restarts == 1, "100с < stable - лимит не сброшен"

    now[0] = 1601                           # 301с непрерывно с since=1300
    wd.observe(St(True))
    assert wd.restarts == 0, "301с stable - эпизод закрыт"
