package ru.diaspas.app

import android.content.Context
import android.webkit.JavascriptInterface
import org.json.JSONArray
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/**
 * JS-мост: фронт зовёт window.pywebview.api.<method>() (см. ui_src/app.js).
 *
 * Один @JavascriptInterface invoke(method, argsJson) вместо метода на
 * метод: JS-обёртка (Proxy) в app.js маппит вызовы сюда. AndroidApi
 * выполняется в отдельном потоке WebView (не в UI), поэтому долгие
 * пробы не блокируют интерфейс.
 *
 * Методы, которых нет на Android (служба zapret, версии, трей, стратегии),
 * возвращают типизированную заглушку {ok:false, error:...} - фронт покажет
 * тост, а не упадёт. init() зовёт только реализованные методы.
 */
class AndroidApi(private val ctx: Context) {

    @JavascriptInterface
    fun invoke(method: String, argsJson: String): String {
        val args = try {
            JSONArray(if (argsJson.isBlank()) "[]" else argsJson)
        } catch (_: Exception) {
            JSONArray()
        }
        return try {
            dispatch(method, args).toString()
        } catch (e: Exception) {
            JSONObject().put("ok", false)
                .put("error", (e.toString()).take(200)).toString()
        }
    }

    private fun notSupported(method: String): JSONObject =
        JSONObject().put("ok", false)
            .put("error", "$method не поддерживается на Android")

    /** Возвращает JSONObject или JSONArray - фронт парсит что придёт. */
    private fun dispatch(method: String, args: JSONArray): Any =
        when (method) {
            // -- база: init() не должен падать ----------------------------
            "hello" -> JSONObject().put("ok", true).put("label", buildLabel())
            "version" -> JSONObject()
                .put("label", buildLabel())
                .put("version", BuildConfig.VERSION_NAME)
                .put("beta", true)
                .put("built_from_tag", false)
            "state" -> state()
            "log_tail" -> logTail(args.optInt(0, 400))
            "open_log" -> JSONObject().put("ok", false)
                .put("error", "журнал: filesDir/diaspas.log на этом устройстве")
            "cancel_operation" -> JSONObject().put("ok", true)
            // UAC-диалога на Android нет: «задача уже есть» = не спрашивать
            "prepare_privileges" -> JSONObject().put("ok", true)
                .put("have_task", true)
            "register_task_now" -> JSONObject().put("ok", true)
                .put("already", true)

            // -- пробы и история -------------------------------------------
            "probes_run" -> probesRun(args.optDouble(0, 6.0))
            "probe_history" -> JSONObject().put("ok", true)
                .put("items", JSONArray(History.tail(args.optInt(0, 20))))
            "probe_groups" -> probeGroups()
            "probe_groups_add" -> probeGroupsAdd(
                args.optString(0), args.optString(1))
            "probe_groups_remove" -> probeGroupsRemove(args.optString(0))

            // -- Telegram ----------------------------------------------------
            "tg_state" -> JSONObject().put("ok", true).put("tg", tgState())
            "tg_connect" -> Tg.connectDialog(ctx)
            "tg_check_conn" -> Tg.localClients()
            "tg_link" -> {
                val link = Tg.buildLink()
                if (link == null) JSONObject().put("ok", false)
                    .put("error", "нет секрета - задайте tg_secret")
                else JSONObject().put("ok", true).put("link", link)
            }
            "tg_open_dir" -> JSONObject().put("ok", false)
                .put("error", "папка TgWsProxy есть только на Windows")

            // -- пресеты: на Android обхода нет - пустой список ---------------
            "presets" -> JSONArray()

            // -- Windows-only: честная заглушка -----------------------------
            else -> notSupported(method)
        }

    private fun buildLabel(): String =
        "android-${BuildConfig.VERSION_NAME}"

    // -- журнал -------------------------------------------------------------

    private fun logFile() = java.io.File(Storage.filesDir(), "diaspas.log")

    private fun log(line: String) {
        val ts = SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.US)
            .format(Date())
        synchronized(this) {
            try {
                logFile().appendText("$ts [info] $line\n", Charsets.UTF_8)
            } catch (_: Exception) {
            }
        }
    }

    private fun logTail(n: Int): JSONArray {
        val out = JSONArray()
        synchronized(this) {
            val lines = try {
                logFile().readLines(Charsets.UTF_8).filter { it.isNotBlank() }
            } catch (_: Exception) {
                emptyList()
            }
            for (line in lines.takeLast(n)) out.put(line)
        }
        return out
    }

    // -- пробы --------------------------------------------------------------

    private fun probesRun(timeout: Double): JSONObject {
        val report = Probes.probeAll(timeout)
        // запись в историю: ts/state/count/total - как на десктопе
        History.append(JSONObject().apply {
            put("ts", System.currentTimeMillis() / 1000)
            put("state", report.optString("state"))
            put("count", report.optInt("count"))
            put("total", report.optInt("total"))
            put("strategy", "—")
            put("preset", "—")
        })
        log("пробы: " + Probes.probeLine(report))
        return report
    }

    private fun probeGroups(): JSONObject {
        val user = JSONObject()
        for ((name, targets) in Probes.userGroups()) {
            val arr = JSONArray()
            for ((label, url) in targets) arr.put(JSONArray().put(label).put(url))
            user.put(name, arr)
        }
        val builtin = JSONArray()
        for (name in Probes.PROBE_GROUPS.keys) builtin.put(name)
        return JSONObject().put("ok", true)
            .put("user", user)
            .put("builtin", builtin)
    }

    /** Формат общий с десктопом: settings.probe_groups[name] = [[label,url],...]. */
    private fun probeGroupsAdd(name: String, url: String): JSONObject {
        if (name.isBlank() || url.isBlank()) {
            return JSONObject().put("ok", false).put("error", "нужны имя и адрес")
        }
        if (!url.startsWith("http://") && !url.startsWith("https://")) {
            return JSONObject().put("ok", false).put("error", "адрес должен начинаться с http(s)://")
        }
        val label = url.substringAfter("://").substringBefore("/")
        Storage.edit { s ->
            val groups = s.optJSONObject("probe_groups") ?: JSONObject()
            val items = groups.optJSONArray(name) ?: JSONArray()
            items.put(JSONArray().put(label).put(url))
            groups.put(name, items)
            s.put("probe_groups", groups)
        }
        return JSONObject().put("ok", true)
    }

    private fun probeGroupsRemove(name: String): JSONObject {
        Storage.edit { s ->
            val groups = s.optJSONObject("probe_groups") ?: return@edit
            groups.remove(name)
            s.put("probe_groups", groups)
        }
        return JSONObject().put("ok", true)
    }

    // -- состояние (упрощённое: обхода на Android нет) -----------------------

    private fun state(): JSONObject {
        val tg = tgState()
        return JSONObject().apply {
            put("platform", "android")
            put("installed", false)          // службы zapret нет
            put("running", false)
            put("dir_ok", false)
            put("dir_source", "")
            put("strategy", "")
            put("strategy_label", "")
            put("strategy_mode", "manual")
            put("strategies", JSONArray())
            put("auto_last_at", 0)
            put("auto_last_strategy", "")
            put("auto_cooldown_left", 0)
            put("preset_key", JSONObject.NULL)
            put("preset_title", JSONObject.NULL)
            put("suggested_preset", "")
            put("needs_restore", false)
            put("release_note", "Android")
            put("tray", false)
            put("tray_running", false)
            put("window_hidden", false)
            put("pid", 0)
            put("zapret_dir", "")
            put("tg", tg)
        }
    }

    private fun tgState(): JSONObject {
        val connected = Tg.localClients()
        return JSONObject().apply {
            put("installed", Tg.hasSecret())   // «настроен» = секрет задан
            put("path", null as String?)
            put("tag", "android")
            put("running", connected.optBoolean("connected"))
            put("pids", JSONArray())
            put("host", Tg.DEFAULT_HOST)
            put("port", Tg.DEFAULT_PORT)
            put("link", Tg.buildLink() ?: JSONObject.NULL)
            put("autostart", false)
            put("zapret_list", false)
            put("config_found", Tg.hasSecret())
            put("connected", connected.optBoolean("connected"))
            put("clients", connected.optInt("connections"))
            put("listening", connected.optBoolean("connected"))
            put("foreign", JSONArray())
        }
    }
}
