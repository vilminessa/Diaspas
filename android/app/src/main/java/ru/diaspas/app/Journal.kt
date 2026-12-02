package ru.diaspas.app

import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/**
 * Единая точка записи в diaspas.log: Api (ручные вызовы), ProbeJobService
 * и DiaspasApp (фон) пишут через один лок — строки не перемешиваются.
 * Формат строки совпадает с десктопным журналом: ts [info] text.
 */
object Journal {
    private val lock = Any()

    fun log(line: String) {
        val ts = SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.US)
            .format(Date())
        synchronized(lock) {
            try {
                java.io.File(Storage.filesDir(), "diaspas.log")
                    .appendText("$ts [info] $line\n", Charsets.UTF_8)
            } catch (_: Exception) {
                // журнал - вспомогательный, его потеря не должна ронять работу
            }
        }
    }
}
