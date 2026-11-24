# Diaspas для Android (Фаза 0)

Мобильная версия Diaspas: **диагностика (пробы) + подключение
Telegram-прокси**. Обход DPI на Android — отдельная Фаза 2 (см. ниже).

## Архитектура

Фронтенд **общий с десктопом** (`../ui_src`) — без изменений:

```
ui_src (HTML/CSS/JS)  --каждая сборка копируется-->  assets/ui/
        |
        |  window.pywebview.api.<method>()
        v
JS-обёртка (Proxy в app.js, включается при наличии window.AndroidApi)
        |
        |  AndroidApi.invoke(method, argsJson)
        v
AndroidApi.kt  -->  Probes / History / Storage / Tg
```

Десктопный фронт не знает о различиях платформ: на Android он видит
тот же `window.pywebview.api` и те же методы.

### Нативный слой

| Файл | Роль | Десктоп-аналог |
|---|---|---|
| `Probes.kt` | TLS-пробы целей, коды `conn/tls/timeout/http/empty` **строка в строку** как на десктопе | `core/probes.py` |
| `Storage.kt` | `settings.json` в filesDir, общий формат | `core/paths.py` |
| `History.kt` | `probes-history.jsonl`, LIMIT 300 | `core/history.py` |
| `Tg.kt` | `tg://proxy`-ссылка (префикс `dd` как на десктопе), статус из `/proc/net/tcp` | `core/tgproxy.py` (частично) |
| `Api.kt` | JS-мост + заглушки Windows-методов | `ui/webapp.py` |

Windows-методы (служба zapret, версии, стратегии, трей) возвращают
`{ok:false, "не поддерживается на Android"}` — фронт покажет тост.
Вкладки «Стратегии» и «Установка» на Android скрыты (`app.js`, `isAndroid`).

## Сборка

Требуется: JDK 17–21, Android SDK (cmdline-tools + platforms;android-34 +
build-tools;34.0.0). `local.properties` указывает путь к SDK (в git не входит).

```bat
cd android
set JAVA_HOME=<путь к JDK 21>
gradlew.bat --no-daemon assembleDebug
:: результат: app\build\outputs\apk\debug\app-debug.apk
```

`gradle/wrapper/gradle-wrapper.jar` — стандартный wrapper Gradle 8.9.

## Проверка (калибровка)

Главный критерий качества порта проб: **прогоны на десктопе и телефоне
в одной сети дают одинаковые строки** (`discord.cdn=tls(120ms)` и т.д.):

1. На десктопе: вкладка «Диагностика» → «Проверить всё» → копировать
   строку из журнала.
2. На телефоне: то же (вкладка «Диагностика»).
3. Сравнить state и причины отказов — должны совпасть (мс естественно
   отличаются, коды — нет).

## Подключение Telegram

Вкладка Telegram → «Подключить Telegram» → системный диалог Telegram
«Add proxy?». Секрет/порт/хост — в `settings.json` (ключи `tg_host`,
`tg_port`, `tg_secret`); ссылка собирается как на десктопе
(`tg://proxy?server=...&secret=dd...`).

Проверка подключения — из `/proc/net/tcp` (доступен без root):
 ESTABLISHED-соединения с портом прокси.

> Внимание: локального TgWsProxy на Android нет (это Windows exe).
> Указывайте адрес прокси там, где он реально запущен (например, IP
> компьютера в той же сети: `tg_host=192.168.x.x`).

## Фаза 2 — обход DPI (после спайка)

На Android `winws.exe` не существует. Реальные пути:

1. **root + nfqws** (zapret есть Linux-версии): собрать nfqws под arm64
   через NDK, foreground Service + `su`, стратегии как списки аргументов
   nfqws. *Спайк до кода:* собрать nfqws, проверить NFQUEUE в ядре
   конкретного телефона.
2. **Без root**: только VPNService — packet-splitting winws недоступен,
   максимум DNS/SNI-фильтрация (не полный обход).

Если спайк (1) проваливается — Фаза 3 ограничивается прокси/диагностикой.
