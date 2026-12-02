package ru.diaspas.app

import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.net.Uri
import android.net.VpnService
import android.provider.Settings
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

            // -- автономность: сеть, фон, VPN --------------------------------
            "net_state" -> netState()
            "autonomy_get" -> autonomyGet()
            "autonomy_set" -> autonomySet(
                args.optString(0), args.opt(1))
            "vpn_prepare" -> vpnPrepare()
            "autostart_open" -> autostartOpen()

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

    private fun log(line: String) = Journal.log(line)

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

    // -- автономность -------------------------------------------------------

    /** Тип текущей сети: {ok, online, type}. Требует ACCESS_NETWORK_STATE. */
    private fun netState(): JSONObject {
        val cm = ctx.getSystemService(Context.CONNECTIVITY_SERVICE)
            as ConnectivityManager
        val caps = cm.getNetworkCapabilities(cm.activeNetwork)
        val online = caps != null &&
            caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
        val type = when {
            !online -> "нет"
            caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) -> "WiFi"
            caps.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR) ->
                "мобильная"
            caps.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET) ->
                "Ethernet"
            else -> "другая"
        }
        return JSONObject().put("ok", true)
            .put("online", online).put("type", type)
    }

    /** Настройки автономности + последнее событие фона (bg_last). */
    private fun autonomyGet(): JSONObject {
        val s = Storage.readSettings()
        return JSONObject().put("ok", true)
            .put("net_probe", s.optBoolean("autonomy_net_probe", true))
            .put("tg", s.optBoolean("autonomy_tg", true))
            .put("boot", s.optBoolean("autonomy_boot", true))
            .put("bg_last", s.optString("bg_last"))
            .put("tg_auto_last", s.optLong("autonomy_tg_auto_last", 0L))
    }

    private fun autonomySet(key: String, value: Any?): JSONObject {
        val field = when (key) {
            "net_probe", "tg", "boot", "tg_auto_last" -> "autonomy_$key"
            else -> return JSONObject().put("ok", false)
                .put("error", "неизвестная настройка: $key")
        }
        Storage.edit { s -> s.put(field, value ?: JSONObject.NULL) }
        // переключатель фоновых проб меняет расписание JobScheduler
        if (key == "net_probe" || key == "boot") {
            val s = Storage.readSettings()
            val probesOn = s.optBoolean("autonomy_net_probe", true)
            val bootOn = s.optBoolean("autonomy_boot", true)
            if (probesOn) {
                ProbeJobService.cancelPeriodic(ctx)   // пересобрать с persist
                ProbeJobService.schedulePeriodic(ctx, persisted = bootOn)
            } else {
                ProbeJobService.cancelPeriodic(ctx)
            }
        }
        return JSONObject().put("ok", true)
    }

    /**
     * Разрешение на VPN: prepare() возвращает null (уже разрешено) или
     * системный диалог согласия (один раз на установку).
     */
    private fun vpnPrepare(): JSONObject {
        val intent = VpnService.prepare(ctx)
            ?: return JSONObject().put("ok", true).put("needed", false)
        return try {
            ctx.startActivity(intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            JSONObject().put("ok", true).put("needed", true)
        } catch (e: Exception) {
            JSONObject().put("ok", false)
                .put("error", e.toString().take(120))
        }
    }

    /**
     * «Автозапуск»: на HyperOS/MIUI - экран автозапуска приложений,
     * иначе - исключение оптимизации батареи, иначе - карточка приложения.
     */
    private fun autostartOpen(): JSONObject {
        val pkg = "package:${ctx.packageName}"
        val candidates = listOf(
            Intent().setComponent(ComponentName(
                "com.miui.securitycenter",
                "com.miui.permcenter.autostart.AutoStartManagementActivity")),
            Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS,
                Uri.parse(pkg)),
            Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                Uri.parse(pkg)),
        )
        for (base in candidates) {
            try {
                ctx.startActivity(base.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                return JSONObject().put("ok", true)
            } catch (_: Exception) {
                // следующий кандидат
            }
        }
        return JSONObject().put("ok", false)
            .put("error", "не удалось открыть настройки")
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
            put("host", Tg.host())
            put("port", Tg.port())
            put("link", Tg.buildLink() ?: JSONObject.NULL)
            put("autostart", false)
            put("zapret_list", false)
            put("config_found", Tg.hasSecret())
            put("connected", connected.optBoolean("connected"))
            put("clients", connected.optInt("connections"))
            put("how", connected.optString("how"))   // proc | probe
            put("listening", connected.optBoolean("connected"))
            put("foreign", JSONArray())
        }
    }
}
