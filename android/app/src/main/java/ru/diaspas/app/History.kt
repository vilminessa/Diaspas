package ru.diaspas.app

import org.json.JSONObject
import java.io.File

/**
 * История замеров: JSONL в filesDir/probes-history.jsonl — порт core/history.py.
 *
 * «Было/стало» переживает закрытие окна. Файл перезаписывается целиком
 * (последние LIMIT записей): проще ротации, размер в сотни строк ничего
 * не весит. Битые строки пропускаются.
 */
object History {
    const val LIMIT = 300

    private fun file(): File = File(Storage.filesDir(), "probes-history.jsonl")

    /** Хвост строк (без парсинга) — для перезаписи. */
    private fun tailRaw(n: Int): List<String> {
        val f = file()
        if (!f.isFile) return emptyList()
        val lines = try {
            f.readLines(Charsets.UTF_8).filter { it.isNotBlank() }
        } catch (_: Exception) {
            return emptyList()
        }
        return if (n > 0) lines.takeLast(n) else lines
    }

    /** Добавить замер; возвращает запись с проставленным ts. */
    fun append(record: JSONObject): JSONObject {
        if (!record.has("ts")) record.put("ts", System.currentTimeMillis() / 1000)
        try {
            val lines = tailRaw(LIMIT - 1).toMutableList()
            lines.add(record.toString())
            file().writeText(lines.joinToString("\n") + "\n", Charsets.UTF_8)
        } catch (_: Exception) {
            // история - вспомогательная: её потеря не должна ронять пробы
        }
        return record
    }

    /** Последние записи (старшие первыми); битые строки пропускаются. */
    fun tail(n: Int = 20): List<JSONObject> {
        val out = mutableListOf<JSONObject>()
        for (line in tailRaw(n)) {
            try {
                out.add(JSONObject(line))
            } catch (_: Exception) {
                continue
            }
        }
        return out
    }

    fun clear() {
        file().delete()
    }
}
