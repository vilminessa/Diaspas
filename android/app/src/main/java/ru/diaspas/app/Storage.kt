package ru.diaspas.app

import org.json.JSONObject
import java.io.File

/**
 * Настройки в filesDir/settings.json — аналог core/paths.read_settings.
 *
 * Формат общий с десктопом (settings.json): probe_groups, active_preset
 * и т.д. Файл создаётся по требованию, отсутствие = пустые настройки.
 */
object Storage {
    private val lock = Any()

    fun settingsFile(): File = File(filesDir(), "settings.json")

    /** filesDir приложения — общий корень для настроек/журнала/истории. */
    fun filesDir(): java.io.File = appContext().filesDir

    fun readSettings(): JSONObject {
        synchronized(lock) {
            val f = settingsFile()
            if (!f.isFile) return JSONObject()
            return try {
                JSONObject(f.readText(Charsets.UTF_8))
            } catch (_: Exception) {
                JSONObject()
            }
        }
    }

    fun writeSettings(obj: JSONObject) {
        synchronized(lock) {
            settingsFile().writeText(obj.toString(), Charsets.UTF_8)
        }
    }

    /** Правка одной записи: edit { it.put("k", v) }. */
    fun edit(transform: (JSONObject) -> Unit) {
        synchronized(lock) {
            val s = readSettings()
            transform(s)
            writeSettings(s)
        }
    }

    private lateinit var appCtx: android.content.Context

    fun init(ctx: android.content.Context) {
        appCtx = ctx.applicationContext
    }

    private fun appContext(): android.content.Context {
        check(::appCtx.isInitialized) { "Storage.init() не вызван" }
        return appCtx
    }
}
