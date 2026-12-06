"""Переводы Diaspas: два языка (ru по умолчанию, en), один каталог.

Ключи точечные (sheet.*.что), как в Synfronia: текст лежит в словарях
``RU``/``EN``, вызов - ``tr("key")``. Отсутствующий ключ возвращает сам
ключ (и в RU, и в EN), чтобы падение перевода было видено, а не молчало.

Окно получает каталог целиком через ``catalog()`` (его вшивает
``tools/build_ui.py`` в ``window.__I18N``): статический текст переводится
прогоном «русский текст -> en» (текст сам себе ключ, как gettext msgid),
динамические строки идут через ``t()`` в JS - волна 2 (см. docs/DEV_PLAN).
"""

from __future__ import annotations

RU: dict[str, str] = {
    "app.title": "Diaspas (διάσπασις) — менеджер обхода",
    "app.disclaimer": "Не аффилирован с Flowseal/zapret. "
                      "Компоненты обхода — их лицензии (см. THIRD_PARTY_NOTICES).",

    "status.title": "Состояние",
    "status.service": "Служба",
    "status.strategy": "Стратегия",
    "status.preset": "Пресет",
    "status.zapret": "Папка zapret",
    "status.not_installed": "не установлена",
    "status.running": "работает",
    "status.stopped": "остановлена",
    "status.unknown": "—",
    "status.no_dir": "папка не найдена",
    "status.check": "Проверить",
    "status.checking": "проверяю...",

    "presets.title": "Пресеты",
    "presets.apply": "Применить",
    "presets.applying": "применяю...",
    "presets.none": "не определён",

    "probe.title": "Пробы",
    "probe.run": "Проверить всё",
    "probe.running": "проверяю...",
    "probe.ab": "A/B-тест (служба вкл → выкл → вкл)",
    "probe.ab_running": "A/B идёт...",
    "probe.verdict": "Вывод",
    "probe.group_off": "группа выключена",

    "select.title": "Перебор стратегий",
    "select.run": "Перебрать стратегии",
    "select.running": "перебор идёт...",
    "select.cancel": "Прервать",
    "select.best": "Рекомендуемая",
    "select.none": "не подобрана",
    "select.progress": "{done}/{total}",
    "select.use": "Взять эту",

    "strategies.apply": "Применить стратегию",
    "strategies.auto": "Авто",
    "strategies.manual": "выбор вручную: стратегия сохраняется при смене пресета",
    "strategies.auto_on": "авто: подбор при запуске и после проб с сбоями",
    "strategies.auto_cooldown": "следующий подбор через {minutes} мин",
    "strategies.auto_last": "авто применяло {label}",
    "strategies.auto_confirm": (
        "Diaspas будет проверять доступность сервисов при запуске и после проб\n"
        "с сбоями, перебирать стратегии и сам применит лучшую. Служба будет\n"
        "пересоздаваться. Подбор — не чаще одного раза в 30 минут.\n\nВключить?"),
    "strategies.mode_set": "режим смены стратегии: {mode}",
    "strategies.apply_confirm": (
        "Служба zapret будет пересоздана со стратегией «{label}».\n"
        "Game Filter, IPSet и списки доменов останутся как сейчас.\n\nПродолжить?"),
    "strategies.already_active": "Эта стратегия уже активна.",
    "strategies.pick": "Выберите стратегию из списка.",
    "strategies.applied": "стратегия {label} применена",
    "strategies.auto_applied": "авто: применена {label}",
    "strategies.best_confirm": (
        "Лучшая стратегия: {label}.\nПрименить её? Текущие режимы сохранятся."),
    "strategies.auto_full": "всё отвечает — менять нечего",
    "strategies.auto_none": "полной стратегии не найдено — оставляю текущую",
    "strategies.auto_already": "лучшая стратегия уже активна",
    "strategies.auto_preset_off": "пресет «Выкл»: обход выключен намеренно",
    "strategies.auto_off": "режим выключен",

    "release.title": "Установка zapret",
    "release.install": "Скачать последний релиз",
    "release.installing": "скачиваю...",
    "release.browse": "Указать папку...",
    "release.version": "Релиз: {tag}",

    "log.title": "Журнал",
    "log.copy": "Копировать",

    "tray.title": "Трей",
    "tray.enabled": "Скрывать в трей",
    "tray.hide": "Скрыть окно",
    "tray.note": "иконка в трее: меню меняет пресет и стратегию, обход не выключается",
    "tray.exit_confirm": (
        "Обход работает: winws запущен как служба.\n"
        "Закрыть Diaspas? Служба zapret останется включённой."),
    "tray.unavailable": "трей не поднялся: {reason}",
    "tray.hidden": "окно скрыто (трей)",
    "tray.shown": "окно открыто",
    "tray.second_instance": "Diaspas уже запущен - показываю существующее окно",
    "tray.on": "трей включён",
    "tray.off": "трей выключен",

    "err.no_uac": "Не удалось получить права администратора. Повторите "
                  "операцию и подтвердите окно Windows — оно может быть "
                  "скрыто за окном Diaspas.",
    "err.no_dir": "Папка zapret не найдена. Укажите её вручную "
                  "или скачайте релиз.",
    "err.cancelled": "Отменено.",
    "err.timeout": "Операция не уложилась в отведённое время.",
    # UAC-warm-up: Diaspas работает через служебную задачу планировщика,
    # её регистрация - единственный запрос прав за весь срок
    "uac.incoming": "Windows сейчас спросит права администратора — "
                    "подтвердите окно (оно может быть за окном Diaspas)",
    "uac.title": "Права администратора",
    "uac.body": "Diaspas управляет службой zapret через служебную задачу "
                "Windows.\n\nНужно один раз подтвердить права "
                "администратора — дальше все операции пройдут без "
                "диалогов Windows.\n\nПодтвердить?",
    "uac.done": "Готово: дальше операции без запросов прав",
    "uac.declined": "Отклонено: каждая операция будет спрашивать права заново",

    # -- статический текст окна (Etап D, волна1: переводится прогоном по
    #    тексту, см. catalog()["by_text"]) --------------------------------
    "ui.tab.overview": "Обзор",
    "ui.tab.strategies": "Стратегии",
    "ui.tab.install": "Установка",
    "ui.tab.diagnostics": "Диагностика",
    "ui.tab.journal": "Журнал",
    "ui.state.winws": "Процесс winws",
    "ui.state.zapret_version": "Версия zapret",
    "ui.btn.refresh": "Обновить",
    "ui.goto.strategies": "Стратегии →",
    "ui.goto.diagnostics": "Диагностика →",
    "ui.presets.hint": "Наведите на пресет — появится описание.",
    "ui.probes.recent": "Последние пробы",
    "ui.strategies.pick_title": "Выбор стратегии",
    "ui.strategies.hint": (
        "Стратегия — набор аргументов winws (обход конкретных узлов). "
        "«Применить» меняет работу службы сейчас, «Запомнить» привязывает "
        "выбор к пресету (применится при следующем применении пресета), "
        "«Попробовать» проверяет стратегию пробами без сохранения."),
    "ui.field.strategy": "стратегия",
    "ui.field.for_preset": "для пресета",
    "ui.btn.remember": "Запомнить",
    "ui.btn.try": "Попробовать без применения",
    "ui.strategies.auto_mode": "авто-режим",
    "ui.youtube_ws.hint": (
        "Профиль GooglevideoWS для загрузки видео (googlevideo): грузит "
        "стабильнее ценой скорости. Переключение пересоздаёт службу."),
    "ui.select.hint": (
        "Служба пересоздаётся для каждой стратегии: перебор проверяет все "
        "цели и предлагает лучшую."),
    "ui.select.retry_failed": "Перебрать проваленные",
    "ui.select.take_best": "★ Взять лучшую",
    "ui.table.score": "Счёт",
    "ui.table.ms": "мс",
    "ui.table.no_data": "нет данных",
    "ui.ab.title": "A/B-тест",
    "ui.ab.hint": (
        "Служба будет остановлена и запущена заново: сравнение «с обходом» "
        "и «без обхода» отделяет поломку zapret от блокировки DPI."),
    "ui.field.group": "группа",
    "ui.ab.run": "Запустить A/B",
    "ui.versions.title": "Версии zapret",
    "ui.field.version": "версия",
    "ui.btn.switch": "Переключить",
    "ui.btn.rollback": "Откатиться",
    "ui.btn.remove_selected": "Удалить выбранную",
    "ui.btn.check_update": "Проверить обновление",
    "ui.btn.check_files": "Проверить файлы",
    "ui.download.title": "Скачивание версий",
    "ui.field.source": "источник",
    "ui.btn.list_versions": "Обновить список",
    "ui.table.version": "Версия",
    "ui.table.date": "Дата",
    "ui.table.size": "Размер",
    "ui.download.hint": "загружаю список версий…",
    "ui.bundle.title": "Перенос связки",
    "ui.bundle.hint": (
        "Экспорт сохраняет пресет + стратегию + списки исключений одним "
        "файлом — перенос на другую машину."),
    "ui.bundle.export": "Экспорт…",
    "ui.bundle.import": "Импорт связки…",
    "ui.bundle.import_file": "Импорт из файла…",
    "ui.interface.title": "Интерфейс",
    "ui.field.tray": "трей",
    "ui.probes.title": "Пробы целевых сервисов",
    "ui.table.group": "Группа",
    "ui.table.target": "Цель",
    "ui.table.result": "Результат",
    "ui.table.reason": "Причина",
    "ui.probes.empty": "нет данных — нажмите «Проверить всё»",
    "ui.history.title": "История проб",
    "ui.table.when": "Когда",
    "ui.table.delta": "Δ к предыдущему",
    "ui.history.empty": "нет замеров",
    "ui.user_targets.title": "Свои цели пробы",
    "ui.user_targets.hint": (
        "Стандартный список покрывает Discord, YouTube, EA и Ubisoft. Здесь "
        "можно добавить то, что ломается у вас: свой сервис, прокси, игру."),
    "ui.field.address": "адрес",
    "ui.btn.add_target": "Добавить цель",
    "ui.btn.remove_group": "Удалить группу",
    "ui.field.level": "уровень",
    "ui.log.all": "все",
    "ui.btn.open_file": "Открыть файл",
    "ui.tg.title": "TgWsProxy — локальный прокси Telegram",
    "ui.tg.address": "Адрес",
    "ui.tg.connection": "Подключение",
    "ui.tg.autostart": "Автозапуск",
    "ui.tg.domains": "Домены zapret",
    "ui.tg.install": "Установить/Обновить",
    "ui.tg.start": "Запустить",
    "ui.tg.stop": "Остановить",
    "ui.tg.connect": "Подключить Telegram",
    "ui.tg.check_conn": "Проверить подключение",
    "ui.tg.copy_link": "Скопировать tg://ссылку",
    "ui.folder.title": "Папка и логи",
    "ui.tg.integration": "Интеграция",
    "ui.tg.integration_hint": (
        "MTProto-прокси из официальных релизов Flowseal/tg-ws-proxy: "
        "трафик Telegram уходит в DC по WebSocket/TLS, сторонние серверы не "
        "нужны. «Telegram-домены» добавляет telegram-домены в user-лист "
        "zapret (прямой TCP, пока прокси не поднят); «Фикс dc_ip» применяет "
        "рецепт README — оставить только DC 4, чтобы грузились фото/видео "
        "у аккаунтов без Premium."),
    "ui.tg.domains_toggle": "Telegram-домены: …",
    "ui.tg.fix_dc": "Фикс dc_ip",
    "ui.tg.autostart_toggle": "Автозапуск: …",
    "ui.btn.cancel_op": "Отменить",
    "ui.status.ready": "готов",
    "ui.btn.cancel": "Отмена",
    "ui.btn.ok": "ОК",
    "ui.btn.add": "Добавить",
    "ui.editor.title": "Редактор пресета",
    "ui.field.name": "название",
    "ui.field.keep": "не трогать",
    "ui.field.exclusions": "исключения (домены)",
    "ui.field.extra_domains": "дописи доменов",
    "ui.field.ip_exclusions": "IP-исключения (CIDR)",
    "ui.field.description": "описание",
    "ui.btn.save": "Сохранить",
    "ui.update.app": "Проверить обновление Diaspas…",
    "update.confirm": (
        "Доступна версия {latest} (у вас {current}).\n"
        "Скачать, проверить SHA-256 и перезапустить окно?\n\n"
        "Текущий exe будет заменён."),
    "update.none": "Diaspas {current} — последняя версия",
    "update.restart": "Обновлено до {latest} — перезапуск…",
    "update.not_frozen": "Обновление доступно только в exe-сборке.",
    "update.no_digest": "У релиза нет sha256-дайджеста — файл не скачивается.",
    "update.digest_mismatch": "Контрольная сумма не совпала — файл не установлен.",
    "update.download_failed": "Не удалось скачать обновление: {error}",
    # короткие строки вместо абзацев (полные тексты живут в title-тултипах)
    "ui.strategies.hint_short": "Применить — сейчас, Запомнить — к пресету, Проба — без сохранения.",
    "ui.select.hint_short": "Служба пересоздаётся для каждой стратегии.",
    "ui.ab.hint_short": "с обходом против без: отличает поломку zapret от блокировки DPI",
    "ui.user_targets.hint_short": "добавьте то, что ломается у вас: сервис, прокси, игру",
    "ui.youtube_ws.hint_short": "стабильнее ценой скорости",
    "ui.tg.integration_hint_short": "MTProto-прокси из официальных релизов: трафик в DC по WebSocket/TLS",
    "ui.version.title": "Тег сборки; unreleased — собрано не из тега",
    "ui.strategies.auto_title": "Подбор при запуске и после проб с сбоями",
    # -- динамические строки окна (D2, партия1: пресеты/CRUD/импорт) --------
    "err.error_prefix": "Ошибка: ",
    "err.copy_prefix": "Копия: ",
    "err.copy_error": "Ошибка копии: ",
    "err.delete_prefix": "Удаление: ",
    "err.delete_error": "Ошибка удаления: ",
    "err.import_error": "Ошибка импорта: ",
    "err.import_short": "Импорт: ",
    "err.import_file": "Ошибка чтения файла: ",
    "msg.cant": "не удалось",
    "msg.unknown": "неизвестно",
    "ui.act.edit": "изменить",
    "ui.act.dup": "копия",
    "ui.act.del": "удалить",
    "ui.preset.changed_mark": " · изменена",
    "msg.preset.off_confirm": "Служба zapret будет удалена, winws остановлен.",
    "msg.preset.confirm_title": "Пресет «{title}»",
    "msg.preset.confirm_go": "\n\nПродолжить?",
    "msg.preset.strat_line": "Стратегия: {strategy}",
    "msg.preset.exclusions": ", исключения: {list}",
    "msg.preset.ip_exclusions": ", IP-исключения: {list}",
    "msg.preset.applying": "применяю пресет «{title}»…",
    "msg.preset.applied": "Пресет «{title}» применён",
    "msg.preset.duping": "дублирую пресет…",
    "msg.preset.duplicated": "Копия «{title}» создана",
    "msg.preset.delete_title": "Удалить пресет",
    "msg.preset.delete_confirm": "«{title}» будет удалён из списка.\n\nУдалить?",
    "msg.preset.deleting": "удаляю пресет…",
    "msg.preset.deleted": "Пресет удалён",
    "msg.preset.saving": "сохраняю пресет…",
    "msg.preset.save_failed": "не удалось сохранить",
    "msg.preset.created_copy": "Создан пользовательский пресет «{title}»",
    "msg.preset.saved": "Пресет «{title}» сохранён",
    "ui.editor.title_edit": "Изменить «{title}»",
    "ui.editor.title_new": "Новый пресет из «{title}»",
    "ui.bundle.import_title": "Импорт связки",
    "ui.bundle.import_body": "Вставьте json связки (title обязателен). Стратегия проверяется по этой установке: чужой файл не запишется.",
    "msg.preset.imported": "Пресет добавлен: {key}",
    # -- динамические строки окна (D2, партия2: стратегии/перебор) -----------
    "msg.ready": "готов",
    "msg.no_strategies": "нет стратегий",
    "msg.no_zapret_dir": "папка zapret не найдена",
    "msg.no_answer": "нет ответа",
    "msg.error_word": "ошибка",
    "msg.need_preset": "Выберите пресет — стратегия привязывается к нему",
    "msg.just_now": "только что",
    "msg.N_min_ago": "{m} мин назад",
    "msg.N_hours_ago": "{h} ч назад",
    "msg.N_days_ago": "{d} дн назад",
    "msg.not_for_version": "не для этой версии",
    "fmt.seconds": "{s} с",
    "fmt.minutes": "{m} мин",
    "fmt.hours": "{h} ч",
    "fmt.days": "{d} дн",
    # перебор (runSelect/прогресс)
    "ui.select.repeat": "Повтор перебора",
    "ui.select.title": "Перебор стратегий",
    "msg.select.failed_confirm": "Будут перебраны только стратегии без полного обхода; служба снова будет пересоздаваться для каждой. Продолжить?",
    "msg.select.confirm": "Служба zapret будет пересоздаваться для каждой стратегии; Discord и YouTube могут кратковременно прерываться. Продолжить?",
    "msg.select.running": "перебор стратегий…",
    "err.select_prefix": "Перебор: ",
    "err.select_error": "Ошибка перебора: ",
    "msg.cant_start": "не удалось запустить",
    "msg.select.none": "не подобрана",
    "msg.select.recommended": "★ Рекомендуемая стратегия: {best}",
    "msg.select.tried": " (перебрано {done}/{total})",
    "msg.select.take_best": "★ Взять {best}",
    "msg.select.best": "Лучшая стратегия: {best}",
    "ui.select.kind_auto": "авто",
    "ui.select.kind_manual": "перебор",
    "msg.select.best_short": " · лучшая {label}",
    # смена/выбор стратегии
    "msg.strat_not_selected": "Стратегия не выбрана",
    "msg.change_strat.title": "Сменить стратегию",
    "msg.change_strat.confirm": "Служба zapret будет пересоздана со стратегией «{label}».\nGame Filter, IPSet и списки доменов останутся как сейчас.\nDiscord и YouTube могут кратковременно прерываться.\n\nПродолжить?",
    "msg.change_strat.running": "ставлю стратегию {label}…",
    "msg.strategy.auto_note": "авто: подбор при запуске и после проб с сбоями",
    "msg.strategy.next_pick": "следующий подбор через {when}",
    "msg.strategy.manual_note": "выбор вручную: стратегия сохраняется при смене пресета",
    "msg.strategy.auto_applied": "авто применяло {label}",
    "msg.strategy.current": "сейчас: {label}",
    "msg.strategy.best": "последний подбор: {label} · {ago} назад",
    "msg.strategy.best_stale": "последний подбор: {label} · {ago} назад — устарел, стоит перебрать",
    # разбор стратегии
    "err.detail_prefix": "разбор стратегии: ",
    "err.detail_error": "разбор стратегии не получился: ",
    "msg.detail.unparsable": "не разбирается: ",
    "msg.detail.not_for_version": "не для этой версии: файл зовёт {exe}",
    "msg.detail.no_baseline": "служба не отвечает — сравнить не с чем",
    "msg.detail.no_diff": "отличий от текущей нет",
    "msg.detail.best_stale": "последний подбор устарел ({ago} назад): {label} — стоит перебрать",
    "msg.detail.best": "подобранная перебором: {label} ({ago} назад)",
    "msg.detail.size": "{size} байт, {flags} флагов",
    # проба стратегии
    "msg.try.title": "Проба стратегии",
    "msg.try.confirm": "Служба будет переустановлена на «{label}», пробы сравнят обход, затем вернётся прежнее состояние.\n\nПробовать?",
    "msg.try.running": "пробую {label}…",
    "err.probe_prefix": "Проба: ",
    "err.probe_error": "Ошибка пробы: ",
    "msg.try.not_restored": "Прежнее состояние НЕ восстановлено — нажмите «Обновить» и примените пресет",
    "msg.try.score": "{label}: {b1}/{b2} → {a1}/{a2}",
    "msg.try.better": " — лучше",
    "msg.try.not_better": " — не лучше",
    "msg.try.detail": "проба: было {b1}/{b2} ({bs}), стало {a1}/{a2} ({as}); прежнее восстановлено",
    "msg.try.restored_yes": "да",
    "msg.try.restored_no": "НЕТ — примените пресет вручную",
    # применение/запоминание/рекомендация
    "msg.apply_strat.title": "Применение стратегии",
    "msg.apply_strat.confirm": "Пресет «{title}» будет применён со стратегией «{label}».\nСтратегия запомнится для этого пресета в этой установке.\nПосле применения обход проверится пробами; если он пропадёт — автоматически вернётся прежнее состояние.\n\nПродолжить?",
    "msg.apply_strat.running": "применяю {label}…",
    "msg.apply_strat.verdict": "обход: {count}/{total}",
    "msg.apply_strat.applied": "Пресет «{title}» со стратегией {label} применён",
    "msg.apply_strat.rolled_back": "Обход пропал ({b1}/{b2} → 0/{a2}) — возвращено прежнее состояние",
    "msg.apply_strat.restore_failed": ", возврат НЕ удался",
    "msg.save_strat.running": "запоминаю стратегию…",
    "msg.save_strat.saved": "Для пресета запомнена стратегия {label} — применится при следующем применении пресета",
    "msg.take_best.title": "Применение рекомендации",
    "msg.take_best.confirm": "Применить к пресету «{title}» стратегию «{label}» из перебора?",
    "msg.take_best.applied": "Стратегия {label} применена",
    "msg.take_best.rolled_back": "Обход пропал после применения рекомендации — возвращено прежнее состояние",
    # автоподбор
    "msg.auto.title": "Автоподбор стратегий",
    "msg.auto.confirm": "Diaspas будет проверять доступность сервисов при запуске и после проб\nс сбоями, перебирать стратегии и сам применит лучшую. Служба будет\nпересоздаваться. Подбор — не чаще одного раза в 30 минут.\n\nВключить?",
    "msg.auto.running": "автоподбор стратегии…",
    "err.auto_prefix": "Авто: ",
    "msg.auto.applied": "Авто: применена {label}",
    "msg.auto.no_changes": "без изменений",
    "err.auto_error": "Ошибка автоподбора: ",
    "auto.reason.off": "режим выключен",
    "auto.reason.full": "всё отвечает — менять нечего",
    "auto.reason.cooldown": "подбор был недавно — пауза",
    "auto.reason.preset_off": "пресет «Выкл»: обход выключен намеренно",
    "auto.reason.none": "полной стратегии не найдено — оставляю текущую",
    "auto.reason.already": "лучшая стратегия уже активна",
    # YouTube WS
    "ui.ws.disabled": "выключен",
    "ui.ws.fake": "fake — фейк + disorder",
    "ui.ws.disorder": "disorder (по умолчанию)",
    "ui.ws.disorder2": "disorder2",
    # -- Этап H: закрытие окна при живом авто/переборе, сироты winws -----
    "ui.close.title": "Идёт автоподбор или перебор",
    "ui.close.body": "Перебор сейчас управляет службой zapret. Закрыть — перебор прервётся и служба будет восстановлена; свёрнутое в трей окно дождётся завершения сам.",
    "ui.close.btn_close": "Закрыть (прервать)",
    "ui.close.btn_tray": "Свернуть в трей",
    "ui.orphan.kill": "Завершить висящий процесс",
    "ui.orphan.kill_confirm": "Завершить висящий процесс обхода?",
    "ui.orphan.kill_body": "Служба остановлена, а процесс только держит WinDivert и мешает запуску. После завершения службу можно запустить.",
    "ui.orphan.killing": "завершаю процесс…",
    "ui.orphan.killed": "Процесс завершён",
    # -- Этап H2: индикатор фона в статус-баре -----------------------------
    "ui.bg.title": "Фоновые процессы Diaspas",
    "ui.bg.tg": "TgWsProxy работает",
    "ui.bg.select_outside": "перебор {done}/{total} — идёт без окна",
    "msg.select.finished_outside": "Перебор завершён: лучшая {best}",
    # -- Этап R: смена языка без reload ------------------------------------
    "err.lang_prefix": "Язык: ",
    "msg.lang_switched": "Язык интерфейса переключён",
}

EN: dict[str, str] = {
    "app.title": "Diaspas (διάσπασις) — bypass manager",
    "app.disclaimer": "Not affiliated with Flowseal/zapret. Bypass components "
                      "— their licenses (see THIRD_PARTY_NOTICES).",

    "status.title": "State",
    "status.service": "Service",
    "status.strategy": "Strategy",
    "status.preset": "Preset",
    "status.zapret": "zapret folder",
    "status.not_installed": "not installed",
    "status.running": "running",
    "status.stopped": "stopped",
    "status.unknown": "—",
    "status.no_dir": "folder not found",
    "status.check": "Check",
    "status.checking": "checking...",

    "presets.title": "Presets",
    "presets.apply": "Apply",
    "presets.applying": "applying...",
    "presets.none": "not set",

    "probe.title": "Probes",
    "probe.run": "Check everything",
    "probe.running": "checking...",
    "probe.ab": "A/B test (service on → off → on)",
    "probe.ab_running": "A/B running...",
    "probe.verdict": "Verdict",
    "probe.group_off": "group disabled",

    "select.title": "Strategy selection",
    "select.run": "Select strategies",
    "select.running": "selection running...",
    "select.cancel": "Abort",
    "select.best": "Recommended",
    "select.none": "not selected",
    "select.progress": "{done}/{total}",
    "select.use": "Take this one",

    "strategies.apply": "Apply strategy",
    "strategies.auto": "Auto",
    "strategies.manual": "manual: the strategy is kept when the preset changes",
    "strategies.auto_on": "auto: select at startup and after failed probes",
    "strategies.auto_cooldown": "next selection in {minutes} min",
    "strategies.auto_last": "auto applied {label}",
    "strategies.auto_confirm": (
        "Diaspas will check service availability at startup and after failed\n"
        "probes, sweep strategies and apply the best one itself. The service\n"
        "will be recreated. Selection runs at most once every 30 minutes.\n\n"
        "Enable?"),
    "strategies.mode_set": "strategy change mode: {mode}",
    "strategies.apply_confirm": (
        "The zapret service will be recreated with strategy «{label}».\n"
        "Game Filter, IPSet and domain lists stay as they are.\n\nContinue?"),
    "strategies.already_active": "This strategy is already active.",
    "strategies.pick": "Pick a strategy from the list.",
    "strategies.applied": "strategy {label} applied",
    "strategies.auto_applied": "auto: applied {label}",
    "strategies.best_confirm": (
        "Best strategy: {label}.\nApply it? Current modes will be kept."),
    "strategies.auto_full": "everything responds — nothing to change",
    "strategies.auto_none": "no full strategy found — keeping the current one",
    "strategies.auto_already": "the best strategy is already active",
    "strategies.auto_preset_off": "preset «Off»: the bypass is deliberately off",
    "strategies.auto_off": "mode disabled",

    "release.title": "zapret installation",
    "release.install": "Download latest release",
    "release.installing": "downloading...",
    "release.browse": "Choose folder...",
    "release.version": "Release: {tag}",

    "log.title": "Journal",
    "log.copy": "Copy",

    "tray.title": "Tray",
    "tray.enabled": "Hide to tray",
    "tray.hide": "Hide window",
    "tray.note": "tray icon: the menu changes preset and strategy, the bypass stays on",
    "tray.exit_confirm": (
        "The bypass is running: winws runs as a service.\n"
        "Close Diaspas? The zapret service will stay enabled."),
    "tray.unavailable": "tray failed to start: {reason}",
    "tray.hidden": "window hidden (tray)",
    "tray.shown": "window shown",
    "tray.second_instance": "Diaspas is already running — showing the existing window",
    "tray.on": "tray enabled",
    "tray.off": "tray disabled",

    "err.no_uac": "Could not obtain administrator rights. Repeat the operation "
                  "and confirm the Windows prompt — it may be hidden behind "
                  "the Diaspas window.",
    "err.no_dir": "zapret folder not found. Set it manually or download "
                  "a release.",
    "err.cancelled": "Cancelled.",
    "err.timeout": "The operation exceeded the allotted time.",
    "uac.incoming": "Windows will now ask for administrator rights — confirm "
                    "the prompt (it may be behind the Diaspas window)",
    "uac.title": "Administrator rights",
    "uac.body": "Diaspas manages the zapret service through a Windows "
                "scheduled task.\n\nYou only need to confirm administrator "
                "rights once — after that every operation runs without "
                "Windows dialogs.\n\nConfirm?",
    "uac.done": "Done: further operations run without permission prompts",
    "uac.declined": "Declined: every operation will ask for rights again",

    # -- static UI text (stage D, wave 1) --------------------------------
    "ui.tab.overview": "Overview",
    "ui.tab.strategies": "Strategies",
    "ui.tab.install": "Install",
    "ui.tab.diagnostics": "Diagnostics",
    "ui.tab.journal": "Journal",
    "ui.state.winws": "winws process",
    "ui.state.zapret_version": "zapret version",
    "ui.btn.refresh": "Refresh",
    "ui.goto.strategies": "Strategies →",
    "ui.goto.diagnostics": "Diagnostics →",
    "ui.presets.hint": "Hover a preset — its description appears.",
    "ui.probes.recent": "Recent probes",
    "ui.strategies.pick_title": "Strategy selection",
    "ui.strategies.hint": (
        "A strategy is a set of winws arguments (bypassing specific hosts). "
        "«Apply» changes how the service runs now, «Remember» binds the "
        "choice to the preset (applied on the next preset apply), «Try» "
        "probes the strategy without saving."),
    "ui.field.strategy": "strategy",
    "ui.field.for_preset": "for preset",
    "ui.btn.remember": "Remember",
    "ui.btn.try": "Try without applying",
    "ui.strategies.auto_mode": "auto mode",
    "ui.youtube_ws.hint": (
        "GooglevideoWS profile for video downloads (googlevideo): steadier "
        "at the cost of speed. Switching recreates the service."),
    "ui.select.hint": (
        "The service is recreated for each strategy: the sweep checks every "
        "target and offers the best one."),
    "ui.select.retry_failed": "Retry failed",
    "ui.select.take_best": "★ Take best",
    "ui.table.score": "Score",
    "ui.table.ms": "ms",
    "ui.table.no_data": "no data",
    "ui.ab.title": "A/B test",
    "ui.ab.hint": (
        "The service will be stopped and started again: comparing «bypass "
        "on» with «bypass off» separates a zapret fault from a DPI block."),
    "ui.field.group": "group",
    "ui.ab.run": "Run A/B",
    "ui.versions.title": "zapret versions",
    "ui.field.version": "version",
    "ui.btn.switch": "Switch",
    "ui.btn.rollback": "Roll back",
    "ui.btn.remove_selected": "Remove selected",
    "ui.btn.check_update": "Check for update",
    "ui.btn.check_files": "Check files",
    "ui.download.title": "Version download",
    "ui.field.source": "source",
    "ui.btn.list_versions": "Refresh list",
    "ui.table.version": "Version",
    "ui.table.date": "Date",
    "ui.table.size": "Size",
    "ui.download.hint": "loading version list…",
    "ui.bundle.title": "Bundle transfer",
    "ui.bundle.hint": (
        "Export saves preset + strategy + exclusion lists into one file — "
        "transfer to another machine."),
    "ui.bundle.export": "Export…",
    "ui.bundle.import": "Import bundle…",
    "ui.bundle.import_file": "Import from file…",
    "ui.interface.title": "Interface",
    "ui.field.tray": "tray",
    "ui.probes.title": "Target service probes",
    "ui.table.group": "Group",
    "ui.table.target": "Target",
    "ui.table.result": "Result",
    "ui.table.reason": "Reason",
    "ui.probes.empty": "no data — press «Check everything»",
    "ui.history.title": "Probe history",
    "ui.table.when": "When",
    "ui.table.delta": "Δ vs previous",
    "ui.history.empty": "no measurements",
    "ui.user_targets.title": "Custom probe targets",
    "ui.user_targets.hint": (
        "The default list covers Discord, YouTube, EA and Ubisoft. Add what "
        "breaks for you: your own service, a proxy, a game."),
    "ui.field.address": "address",
    "ui.btn.add_target": "Add target",
    "ui.btn.remove_group": "Remove group",
    "ui.field.level": "level",
    "ui.log.all": "all",
    "ui.btn.open_file": "Open file",
    "ui.tg.title": "TgWsProxy — local Telegram proxy",
    "ui.tg.address": "Address",
    "ui.tg.connection": "Connection",
    "ui.tg.autostart": "Autostart",
    "ui.tg.domains": "zapret domains",
    "ui.tg.install": "Install/Update",
    "ui.tg.start": "Start",
    "ui.tg.stop": "Stop",
    "ui.tg.connect": "Connect Telegram",
    "ui.tg.check_conn": "Check connection",
    "ui.tg.copy_link": "Copy tg:// link",
    "ui.folder.title": "Folder and logs",
    "ui.tg.integration": "Integration",
    "ui.tg.integration_hint": (
        "MTProto proxy from the official Flowseal/tg-ws-proxy releases: "
        "Telegram traffic goes to the DC over WebSocket/TLS, no third-party "
        "servers needed. «Telegram domains» adds telegram domains to the "
        "zapret user list (direct TCP while the proxy is down); «Fix dc_ip» "
        "applies the README recipe — keep only DC 4 so photos/videos load "
        "for non-Premium accounts."),
    "ui.tg.domains_toggle": "Telegram domains: …",
    "ui.tg.fix_dc": "Fix dc_ip",
    "ui.tg.autostart_toggle": "Autostart: …",
    "ui.btn.cancel_op": "Cancel",
    "ui.status.ready": "ready",
    "ui.btn.cancel": "Cancel",
    "ui.btn.ok": "OK",
    "ui.btn.add": "Add",
    "ui.editor.title": "Preset editor",
    "ui.field.name": "name",
    "ui.field.keep": "leave as is",
    "ui.field.exclusions": "exclusions (domains)",
    "ui.field.extra_domains": "extra domains",
    "ui.field.ip_exclusions": "IP exclusions (CIDR)",
    "ui.field.description": "description",
    "ui.btn.save": "Save",
    "ui.update.app": "Check for Diaspas update…",
    "update.confirm": (
        "Version {latest} is available (you have {current}).\n"
        "Download, verify SHA-256 and restart the window?\n\n"
        "The current exe will be replaced."),
    "update.none": "Diaspas {current} is the latest version",
    "update.restart": "Updated to {latest} — restarting…",
    "update.not_frozen": "Updates are only available in the exe build.",
    "update.no_digest": "The release has no sha256 digest — the file won't be downloaded.",
    "update.digest_mismatch": "Checksum mismatch — the file was not installed.",
    "update.download_failed": "Failed to download the update: {error}",
    # short lines instead of paragraphs (full texts live in title tooltips)
    "ui.strategies.hint_short": "Apply — now, Remember — to the preset, Try — without saving.",
    "ui.select.hint_short": "The service is recreated for each strategy.",
    "ui.ab.hint_short": "bypass on vs off: separates a zapret fault from a DPI block",
    "ui.user_targets.hint_short": "add what breaks for you: a service, a proxy, a game",
    "ui.youtube_ws.hint_short": "steadier at the cost of speed",
    "ui.tg.integration_hint_short": "MTProto proxy from the official releases: traffic to the DC over WebSocket/TLS",
    "ui.version.title": "Build tag; unreleased — built outside a tag",
    "ui.strategies.auto_title": "Selection at startup and after failed probes",
    # -- dynamic UI strings (D2, batch 1: presets/CRUD/import) --------------
    "err.error_prefix": "Error: ",
    "err.copy_prefix": "Copy: ",
    "err.copy_error": "Copy error: ",
    "err.delete_prefix": "Deletion: ",
    "err.delete_error": "Delete error: ",
    "err.import_error": "Import error: ",
    "err.import_short": "Import: ",
    "err.import_file": "File read error: ",
    "msg.cant": "couldn't",
    "msg.unknown": "unknown",
    "ui.act.edit": "edit",
    "ui.act.dup": "copy",
    "ui.act.del": "delete",
    "ui.preset.changed_mark": " · modified",
    "msg.preset.off_confirm": "The zapret service will be removed, winws will stop.",
    "msg.preset.confirm_title": "Preset «{title}»",
    "msg.preset.confirm_go": "\n\nProceed?",
    "msg.preset.strat_line": "Strategy: {strategy}",
    "msg.preset.exclusions": ", exclusions: {list}",
    "msg.preset.ip_exclusions": ", IP exclusions: {list}",
    "msg.preset.applying": "applying preset «{title}»…",
    "msg.preset.applied": "Preset «{title}» applied",
    "msg.preset.duping": "copying preset…",
    "msg.preset.duplicated": "Copy «{title}» created",
    "msg.preset.delete_title": "Delete preset",
    "msg.preset.delete_confirm": "«{title}» will be removed from the list.\n\nDelete?",
    "msg.preset.deleting": "deleting preset…",
    "msg.preset.deleted": "Preset deleted",
    "msg.preset.saving": "saving preset…",
    "msg.preset.save_failed": "couldn't save",
    "msg.preset.created_copy": "Created user preset «{title}»",
    "msg.preset.saved": "Preset «{title}» saved",
    "ui.editor.title_edit": "Edit «{title}»",
    "ui.editor.title_new": "New preset from «{title}»",
    "ui.bundle.import_title": "Import bundle",
    "ui.bundle.import_body": "Paste the bundle JSON (title is required). The strategy is validated against this install: a foreign file won't be saved.",
    "msg.preset.imported": "Preset added: {key}",
    # -- dynamic UI strings (D2, batch 2: strategies/selection) --------------
    "msg.ready": "done",
    "msg.no_strategies": "no strategies",
    "msg.no_zapret_dir": "zapret folder not found",
    "msg.no_answer": "no response",
    "msg.error_word": "error",
    "msg.need_preset": "Choose a preset — the strategy binds to it",
    "msg.just_now": "just now",
    "msg.N_min_ago": "{m} min ago",
    "msg.N_hours_ago": "{h} h ago",
    "msg.N_days_ago": "{d} d ago",
    "msg.not_for_version": "not for this version",
    "fmt.seconds": "{s} s",
    "fmt.minutes": "{m} min",
    "fmt.hours": "{h} h",
    "fmt.days": "{d} d",
    # selection run (runSelect/progress)
    "ui.select.repeat": "Repeat selection",
    "ui.select.title": "Strategy selection",
    "msg.select.failed_confirm": "Only strategies without a full bypass will be re-run; the service will be recreated for each. Proceed?",
    "msg.select.confirm": "The zapret service will be recreated for each strategy; Discord and YouTube may be briefly interrupted. Proceed?",
    "msg.select.running": "selecting strategies…",
    "err.select_prefix": "Selection: ",
    "err.select_error": "Selection error: ",
    "msg.cant_start": "couldn't start",
    "msg.select.none": "not selected",
    "msg.select.recommended": "★ Recommended strategy: {best}",
    "msg.select.tried": " (tried {done}/{total})",
    "msg.select.take_best": "★ Take {best}",
    "msg.select.best": "Best strategy: {best}",
    "ui.select.kind_auto": "auto",
    "ui.select.kind_manual": "selection",
    "msg.select.best_short": " · best {label}",
    # strategy change/choice
    "msg.strat_not_selected": "No strategy selected",
    "msg.change_strat.title": "Change strategy",
    "msg.change_strat.confirm": "The zapret service will be recreated with strategy «{label}».\nGame Filter, IPSet and domain lists stay as they are.\nDiscord and YouTube may be briefly interrupted.\n\nProceed?",
    "msg.change_strat.running": "setting strategy {label}…",
    "msg.strategy.auto_note": "auto: selection at startup and after failed probes",
    "msg.strategy.next_pick": "next selection in {when}",
    "msg.strategy.manual_note": "manual choice: strategy is kept when switching presets",
    "msg.strategy.auto_applied": "auto applied {label}",
    "msg.strategy.current": "current: {label}",
    "msg.strategy.best": "last selection: {label} · {ago} ago",
    "msg.strategy.best_stale": "last selection: {label} · {ago} ago — stale, worth re-running",
    # strategy parse
    "err.detail_prefix": "strategy parse: ",
    "err.detail_error": "strategy parse failed: ",
    "msg.detail.unparsable": "can't parse: ",
    "msg.detail.not_for_version": "not for this version: file calls {exe}",
    "msg.detail.no_baseline": "service not responding — nothing to compare",
    "msg.detail.no_diff": "no differences from current",
    "msg.detail.best_stale": "last selection is stale ({ago} ago): {label} — worth re-running",
    "msg.detail.best": "selected by run: {label} ({ago} ago)",
    "msg.detail.size": "{size} bytes, {flags} flags",
    # strategy probe
    "msg.try.title": "Strategy probe",
    "msg.try.confirm": "The service will be reinstalled to «{label}», probes will compare the bypass, then the previous state will be restored.\n\nProbe?",
    "msg.try.running": "probing {label}…",
    "err.probe_prefix": "Probe: ",
    "err.probe_error": "Probe error: ",
    "msg.try.not_restored": "Previous state NOT restored — press «Refresh» and apply the preset",
    "msg.try.score": "{label}: {b1}/{b2} → {a1}/{a2}",
    "msg.try.better": " — better",
    "msg.try.not_better": " — not better",
    "msg.try.detail": "probe: was {b1}/{b2} ({bs}), now {a1}/{a2} ({as}); previous restored",
    "msg.try.restored_yes": "yes",
    "msg.try.restored_no": "NO — apply the preset manually",
    # apply/remember/recommendation
    "msg.apply_strat.title": "Apply strategy",
    "msg.apply_strat.confirm": "Preset «{title}» will be applied with strategy «{label}».\nThe strategy is remembered for this preset in this install.\nAfter applying, the bypass is verified by probes; if it disappears — the previous state is restored automatically.\n\nProceed?",
    "msg.apply_strat.running": "applying {label}…",
    "msg.apply_strat.verdict": "bypass: {count}/{total}",
    "msg.apply_strat.applied": "Preset «{title}» applied with strategy {label}",
    "msg.apply_strat.rolled_back": "Bypass lost ({b1}/{b2} → 0/{a2}) — previous state restored",
    "msg.apply_strat.restore_failed": ", restore FAILED",
    "msg.save_strat.running": "remembering strategy…",
    "msg.save_strat.saved": "Strategy {label} remembered for the preset — will apply on next preset use",
    "msg.take_best.title": "Apply recommendation",
    "msg.take_best.confirm": "Apply to preset «{title}» the strategy «{label}» from the run?",
    "msg.take_best.applied": "Strategy {label} applied",
    "msg.take_best.rolled_back": "Bypass lost after applying the recommendation — previous state restored",
    # auto selection
    "msg.auto.title": "Auto strategy selection",
    "msg.auto.confirm": "Diaspas will check service availability at startup and after failed\nprobes, run strategies and apply the best one itself. The service will\nbe recreated. Selection runs no more than once every 30 minutes.\n\nEnable?",
    "msg.auto.running": "auto strategy selection…",
    "err.auto_prefix": "Auto: ",
    "msg.auto.applied": "Auto: applied {label}",
    "msg.auto.no_changes": "no changes",
    "err.auto_error": "Auto selection error: ",
    "auto.reason.off": "mode disabled",
    "auto.reason.full": "everything responds — nothing to change",
    "auto.reason.cooldown": "selection ran recently — pause",
    "auto.reason.preset_off": "preset «Off»: bypass disabled on purpose",
    "auto.reason.none": "no full strategy found — keeping current",
    "auto.reason.already": "best strategy already active",
    # YouTube WS
    "ui.ws.disabled": "off",
    "ui.ws.fake": "fake — fake + disorder",
    "ui.ws.disorder": "disorder (default)",
    "ui.ws.disorder2": "disorder2",
    # -- Stage H: window close during auto/run, winws orphans -------------
    "ui.close.title": "Auto selection or strategy run in progress",
    "ui.close.body": "The run currently controls the zapret service. Closing will interrupt it and the service will be restored; a minimized window waits for completion on its own.",
    "ui.close.btn_close": "Close (interrupt)",
    "ui.close.btn_tray": "Minimize to tray",
    "ui.orphan.kill": "Terminate lingering process",
    "ui.orphan.kill_confirm": "Terminate the lingering bypass process?",
    "ui.orphan.kill_body": "The service is stopped while the process only holds WinDivert and blocks startup. Once terminated, the service can be started.",
    "ui.orphan.killing": "terminating process…",
    "ui.orphan.killed": "Process terminated",
    # -- Stage H2: background indicator in the status bar ------------------
    "ui.bg.title": "Diaspas background processes",
    "ui.bg.tg": "TgWsProxy running",
    "ui.bg.select_outside": "run {done}/{total} — in background",
    "msg.select.finished_outside": "Run finished: best {best}",
    # -- Stage R: language switch without reload ---------------------------
    "err.lang_prefix": "Language: ",
    "msg.lang_switched": "Interface language switched",
}

LANGS: tuple[str, ...] = ("ru", "en")
DEFAULT_LANG = "ru"


def _norm(value: str) -> str:
    """Нормализация для поиска по тексту (должна совпадать с normI18n в JS)."""
    text = str(value).replace("\u00a0", " ").replace("…", "...")
    text = " ".join(text.split())
    # «слово ...» и «слово...» - один и тот же ключ (nbsp/пробел перед
    # многоточием не должен оставлять строку русской)
    return text.replace(" ...", "...")


def lang() -> str:
    """Код текущего языка из настроек; неизвестный код - язык по умолчанию."""
    try:
        from core import paths
        code = str(paths.read_settings().get("lang") or DEFAULT_LANG)
    except Exception:  # noqa: BLE001 - язык не должен ронять приложение
        return DEFAULT_LANG
    return code if code in LANGS else DEFAULT_LANG


def set_lang(code: str) -> bool:
    """Сохранить язык в настройки; False - неизвестный код."""
    if code not in LANGS:
        return False
    from core import paths
    settings = paths.read_settings()
    settings["lang"] = code
    paths.write_settings(settings)
    return True


def tr(key: str, **kwargs) -> str:
    """Перевод по ключу на текущем языке; kwargs форматируются, если есть поля."""
    table = EN if lang() == "en" else RU
    text = table.get(key) or RU.get(key, key)
    if kwargs:
        try:
            return text.format(**kwargs)
        except (KeyError, IndexError):
            return text
    return text


def catalog() -> dict:
    """Каталог для окна: словари обоих языков + перевод по тексту.

    ``by_text`` - «нормализованный русский текст -> en»: статический HTML
    переводится прогоном без data-атрибутов (текст сам себе ключ).
    """
    by_text: dict[str, str] = {}
    for key, ru in RU.items():
        en = EN.get(key) or ru
        by_text[_norm(ru)] = en
    return {"ru": RU, "en": EN, "by_text": by_text}
