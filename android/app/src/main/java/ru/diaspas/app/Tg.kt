package ru.diaspas.app

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.net.Uri
import org.json.JSONObject
import java.io.File

/**
 * Подключение Telegram к MTProto-прокси — порт минимальной части tgproxy.
 *
 * На Android НЕТ локального TgWsProxy (это Windows exe): задача приложения -
 * построить tg://proxy-ссылку и отдать её Telegram (он зарегистрировал
 * схему tg сам) - системный диалог «Add proxy?». Секрет/порт/хост
 * хранятся в settings.json (ключи tg_*), ссылка собирается как на десктопе.
 *
 * Статус подключения читается из /proc/net/tcp (доступен без root):
 * строка с state=01 (ESTABLISHED) и портом прокси в local/remote.
 */
object Tg {
    const val DEFAULT_HOST = "127.0.0.1"
    const val DEFAULT_PORT = 1080

    private fun cfgHost(): String =
        Storage.readSettings().optString("tg_host").ifEmpty { DEFAULT_HOST }

    private fun cfgPort(): Int =
        Storage.readSettings().optInt("tg_port", DEFAULT_PORT)

    private fun cfgSecret(): String =
        Storage.readSettings().optString("tg_secret")

    /** tg://proxy-ссылка; null - секрета нет, ссылку показывать нечего. */
    fun buildLink(): String? {
        var secret = cfgSecret().trim().lowercase()
        if (secret.isEmpty()) return null
        // хэш-секрет 16 байт (32 hex) -> в ссылке нужен префикс 0xdd,
        // как в core/tgproxy.build_link («простой секрет»)
        if (secret.length == 32 && secret.all { it in "0123456789abcdef" }) {
            secret = "dd$secret"
        }
        return "tg://proxy?server=${cfgHost()}&port=${cfgPort()}&secret=$secret"
    }

    /**
     * Открыть диалог подключения в Telegram (ACTION_VIEW на tg://...).
     * Telegram Android зарегистрировал схему - покажет «Add proxy?».
     */
    fun connectDialog(ctx: Context): JSONObject {
        val link = buildLink()
            ?: return JSONObject().put("ok", false)
                .put("error", "нет секрета - задайте tg_secret в настройках")
        return try {
            ctx.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(link)))
            JSONObject().put("ok", true).put("link", link)
        } catch (_: ActivityNotFoundException) {
            JSONObject().put("ok", false)
                .put("error", "Telegram не установлен - ссылка: $link")
        }
    }

    /**
     * Клиенты на порту прокси: парсинг /proc/net/tcp.
     * Формат: "sl: local:port rem:port st ..." - адреса и порты в hex,
     * st=01 ESTABLISHED. Порт ищем и в local, и в remote: клиент к
     * прокси держит remote=порт.
     */
    fun localClients(): JSONObject {
        val port = cfgPort()
        val portHex = "%04X".format(port)
        var established = 0
        try {
            for (line in File("/proc/net/tcp").readLines()) {
                val cols = line.trim().split(Regex("\\s+"))
                // sl: local_address rem_address st ... (заголовок не проходит)
                if (cols.size < 4 || !cols[0].endsWith(":")) continue
                val state = cols[3]
                if (state != "01") continue   // ESTABLISHED
                val localPort = cols[1].substringAfterLast(":")
                val remotePort = cols[2].substringAfterLast(":")
                // PID в /proc/net/tcp нет (только uid/inode) - считаем
                // соединения: клиент к прокси держит remote=порт
                if (localPort.equals(portHex, true) ||
                    remotePort.equals(portHex, true)
                ) {
                    established++
                }
            }
        } catch (_: Exception) {
            return JSONObject().put("ok", false)
                .put("error", "нет доступа к /proc/net/tcp")
        }
        return JSONObject().put("ok", true)
            .put("connected", established > 0)
            .put("connections", established)
    }

    /** Настройки прокси (для kv-строки «Адрес»). */
    fun addr(): String = "${cfgHost()}:${cfgPort()}"

    fun hasSecret(): Boolean = cfgSecret().isNotEmpty()
}
