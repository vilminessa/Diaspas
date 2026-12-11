"""Watchdog падающей службы: подтверждение, уведомление, автоперезапуск.

Служба умирает молча (типично 1067 - процесс падает сразу: WinDivert,
антивирус, битый аргумент), и пользователь видел только «служба
остановлена» в Обзоре. Watchdog живёт в фоновом опросе состояния:

* падение подтверждается двумя опросами подряд - пересоздание службы
  (применение пресета, перебор) держит паузу короче цикла опроса;
* бегущей службы не видели - не наша инициатива (выключили руками,
  пресет «Выкл») - не трогаем;
* один автоперезапуск с лимитом попыток и cooldown; исчерпано - явная
  подсказка про WinDivert/антивирус вместо тишины.
"""

from __future__ import annotations

import time

# Лимит автоперезапусков за сессию и пауза между ними: бесконечное
# перезапускание убитого WinDivert выглядело бы как вечная перезагрузка.
MAX_RESTARTS = 2
COOLDOWN_SECONDS = 10 * 60
CONFIRM_TICKS = 2
# Стабильная работа службы дольше этого срока закрывает эпизод: лимит
# попыток свободен снова (иначе два ложных срабатывания съедали бы
# обе попытки на весь остаток сессии, а реальное падение получало
# бы только предупреждение).
STABLE_SECONDS = 5 * 60


def _reason(st) -> str:
    try:
        if int(getattr(st, "exit_code", 0) or 0) == 1067:
            return "1067"
    except (TypeError, ValueError):
        pass
    return "остановлена"


class Watchdog:
    """Решает, что делать с состоянием службы (см. observe)."""

    def __init__(self, now=None, max_restarts: int = MAX_RESTARTS,
                 cooldown: float = COOLDOWN_SECONDS,
                 confirm: int = CONFIRM_TICKS,
                 stable: float = STABLE_SECONDS) -> None:
        self._now = now or time.time
        self.max_restarts = max_restarts
        self.cooldown = cooldown
        self.confirm = confirm
        self.stable = stable
        self.restarts = 0
        self._was_running = False
        self._stopped_ticks = 0
        self._last_restart = 0.0
        self._warned = False
        self._running_since: float | None = None

    def observe(self, st) -> dict | None:
        """Один опрос состояния -> действие или None.

        ``st`` - ServiceState-подобный: ``running`` и ``exit_code``.
        Возвращает ``{"action": "restart"|"warn", "reason", "attempt"}``.
        """
        if getattr(st, "running", False):
            now = self._now()
            if self._running_since is None:
                self._running_since = now
            elif self.restarts and now - self._running_since >= self.stable:
                # служба стабильна - прошлый эпизод закрыт, лимит свободен
                self.restarts = 0
            self._was_running = True
            self._stopped_ticks = 0
            self._warned = False
            return None
        self._running_since = None
        if not self._was_running:
            return None                      # службу не включали - не наша
        self._stopped_ticks += 1
        if self._stopped_ticks < self.confirm:
            return None                      # пауза на пересоздание службы

        reason = _reason(st)
        now = self._now()
        cooling = (self._last_restart
                   and now - self._last_restart < self.cooldown)
        if self.restarts >= self.max_restarts or cooling:
            if not self._warned:
                self._warned = True          # одно предупреждение на эпизод
                return {"action": "warn", "reason": reason,
                        "attempt": self.restarts}
            return None

        self.restarts += 1
        self._last_restart = now
        # новая попытка открывает свежий эпизод: предупреждение о лимите
        # должно прозвучать после очередной неудачи, а не сгореть
        self._warned = False
        return {"action": "restart", "reason": reason,
                "attempt": self.restarts}
