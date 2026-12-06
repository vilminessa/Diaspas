package ru.diaspas.app

import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException
import java.net.InetSocketAddress
import java.net.Socket
import java.net.SocketTimeoutException
import java.net.URI
import java.security.cert.X509Certificate
import java.util.concurrent.Callable
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.TimeoutException
import javax.net.ssl.SSLContext
import javax.net.ssl.SSLSocket
import javax.net.ssl.SSLSocketFactory
import javax.net.ssl.TrustManager
import javax.net.ssl.X509TrustManager

/**
 * TLS-пробы целевых сервисов — порт core/probes.py (десктоп).
 *
 * Замер идентичен десктопному: рукопожатие БЕЗ проверки сертификата
 * (важен сам факт прохождения) плюс GET, успех = любой HTTP-ответ.
 * Коды отказа те же: conn / tls / timeout / http / empty - строки
 * совпадают с десктопом, чтобы калибровка «десктоп == телефон» проходила
 * построчно.
 *
 * Порядок ключей в JSONObject сохраняется (LinkedHashMap в AOSP) -
 * таблица проб рисуется в порядке целей, как и на десктопе.
 */
object Probes {
    const val DEFAULT_TIMEOUT = 6.0

    /** (имя группы, [(подпись цели, url), ...]) — как PROBE_GROUPS в probes.py. */
    val PROBE_GROUPS: LinkedHashMap<String, List<Pair<String, String>>> =
        linkedMapOf(
            "discord" to listOf(
                "web" to "https://discord.com/",
                "api" to "https://discord.com/api/gateway",
                "cdn" to "https://cdn.discordapp.com/",
                // медиа-цели: провайдер глушит их по IP, пока cdn отвечает
                "media" to "https://media.discordapp.net/",
                "imgext" to "https://images-ext-1.discordapp.net/",
            ),
            "youtube" to listOf(
                "web" to "https://www.youtube.com/",
                "media" to "https://redirector.googlevideo.com/videoplayback",
            ),
            "ea" to listOf(
                "accounts" to "https://accounts.ea.com/",
                "signin" to "https://signin.ea.com/p/ui/identity",
                "www" to "https://www.ea.com/",
            ),
            "ubisoft" to listOf(
                "account" to "https://account.ubisoft.com/",
                "connect" to "https://connect.ubisoft.com/",
                "services" to "https://public-ubiservices.ubi.com/",
            ),
            "telegram" to listOf(
                "api" to "https://api.telegram.org/",
                "web" to "https://web.telegram.org/",
                "img" to "https://telegra.ph/",
            ),
        )

    private val VERIFY_GROUPS = listOf("discord", "youtube")

    /** TrustManager без проверки сертификата — как CERT_NONE в probes.py. */
    private val trustAllFactory: SSLSocketFactory by lazy {
        val trust = arrayOf<TrustManager>(object : X509TrustManager {
            override fun checkClientTrusted(chain: Array<X509Certificate>, authType: String) {}
            override fun checkServerTrusted(chain: Array<X509Certificate>, authType: String) {}
            override fun getAcceptedIssuers(): Array<X509Certificate> = arrayOf()
        })
        val ctx = SSLContext.getInstance("TLS")
        ctx.init(null, trust, java.security.SecureRandom())
        ctx.socketFactory
    }

    // -- одна цель ----------------------------------------------------------

    /**
     * {ok, ms, why, url} по одной цели. why: conn - TCP не сошёлся;
     * tls - рукопожатие сброшено (DPI или сервер); timeout - тишина;
     * http - ответ не похож на HTTP; empty - закрыли без ответа.
     */
    fun probeUrl(url: String, timeout: Double = DEFAULT_TIMEOUT): JSONObject {
        val started = System.currentTimeMillis()

        fun out(ok: Boolean, why: String = ""): JSONObject = JSONObject().apply {
            put("ok", ok)
            put("ms", (System.currentTimeMillis() - started).toInt())
            put("why", why)
            put("url", url)
        }

        val host: String
        val path: String
        try {
            val uri = URI(url)
            host = uri.host ?: return out(false, "conn")
            val rawPath = (uri.rawPath ?: "/").ifEmpty { "/" }
            path = if (uri.rawQuery != null) "$rawPath?${uri.rawQuery}" else rawPath
        } catch (_: Exception) {
            return out(false, "conn")
        }

        val timeoutMs = (timeout * 1000).toInt()
        val raw = Socket()
        try {
            raw.connect(InetSocketAddress(host, 443), timeoutMs)
        } catch (_: SocketTimeoutException) {
            return out(false, "timeout")
        } catch (_: IOException) {
            return out(false, "conn")
        }

        var wrapped: SSLSocket? = null
        try {
            raw.soTimeout = timeoutMs
            wrapped = trustAllFactory.createSocket(raw, host, 443, true) as SSLSocket
            // handshake немедленно (в Python wrap_socket делает его сам)
            wrapped.startHandshake()
        } catch (_: SocketTimeoutException) {
            raw.close()
            return out(false, "timeout")
        } catch (_: javax.net.ssl.SSLException) {
            raw.close()
            return out(false, "tls")
        } catch (_: IOException) {
            raw.close()
            return out(false, "tls")
        }

        val sock = wrapped
        try {
            val request = "GET $path HTTP/1.1\r\nHost: $host\r\n" +
                "User-Agent: Diaspas\r\nAccept: */*\r\nConnection: close\r\n\r\n"
            sock.outputStream.write(request.toByteArray(Charsets.US_ASCII))
            sock.outputStream.flush()
            val buf = ByteArray(4096)
            val n = sock.inputStream.read(buf)
            if (n <= 0) return out(false, "empty")
            val head = String(buf, 0, n.coerceAtMost(5), Charsets.US_ASCII)
            if (!head.startsWith("HTTP/")) return out(false, "http")
            return out(true)
        } catch (_: SocketTimeoutException) {
            return out(false, "timeout")
        } catch (_: IOException) {
            return out(false, "conn")
        } finally {
            try {
                sock.close()
            } catch (_: IOException) {
            }
        }
    }

    // -- группы ------------------------------------------------------------

    /** Группы пользователя из settings.probe_groups — формат общий с десктопом. */
    fun userGroups(): LinkedHashMap<String, List<Pair<String, String>>> {
        val raw = Storage.readSettings().optJSONObject("probe_groups")
            ?: return linkedMapOf()
        val out = LinkedHashMap<String, List<Pair<String, String>>>()
        for (name in raw.keys()) {
            val items = raw.optJSONArray(name) ?: continue
            val targets = mutableListOf<Pair<String, String>>()
            for (i in 0 until items.length()) {
                val entry = items.get(i)
                val url: String
                val label: String
                when (entry) {
                    is JSONObject -> {
                        url = entry.optString("url")
                        label = entry.optString("name")
                    }
                    is JSONArray -> {
                        if (entry.length() != 2) continue
                        label = entry.optString(0)
                        url = entry.optString(1)
                    }
                    else -> continue
                }
                if (url.startsWith("http://") || url.startsWith("https://")) {
                    val fallback = url.substringAfter("://").substringBefore("/")
                    targets.add((label.ifEmpty { fallback }) to url)
                }
            }
            if (targets.isNotEmpty()) out[name] = targets
        }
        return out
    }

    /** Все проверяемые группы: встроенные плюс пользовательские. */
    fun allGroups(): LinkedHashMap<String, List<Pair<String, String>>> {
        val merged = LinkedHashMap(PROBE_GROUPS)
        merged.putAll(userGroups())
        return merged
    }

    private fun emptyReport(group: String, error: String? = null): JSONObject =
        JSONObject().apply {
            put("state", "none")
            put("ok", false)
            put("count", 0)
            put("total", 0)
            put("targets", JSONObject())
            put("group", group)
            if (error != null) put("error", error.take(60))
        }

    private fun probeMany(
        targetsDef: List<Pair<String, String>>,
        timeout: Double,
        group: String,
    ): JSONObject {
        val pool = Executors.newFixedThreadPool(targetsDef.size.coerceAtLeast(1))
        try {
            val futures = targetsDef.map { (name, url) ->
                name to pool.submit(Callable { probeUrl(url, timeout) })
            }
            // общий дедлайн, как as_completed(timeout + 2) в Python
            val deadline = System.nanoTime() +
                ((timeout + 2.0) * 1_000_000_000).toLong()
            val results = LinkedHashMap<String, JSONObject>()
            for ((name, fut) in futures) {
                val remain = deadline - System.nanoTime()
                try {
                    if (remain <= 0) throw TimeoutException()
                    results[name] = fut.get(remain, TimeUnit.NANOSECONDS)
                } catch (_: TimeoutException) {
                    results[name] = JSONObject().apply {
                        put("ok", false)
                        put("ms", (timeout * 1000).toInt())
                        put("why", "timeout")
                    }
                } catch (e: Exception) {
                    results[name] = JSONObject().apply {
                        put("ok", false)
                        put("ms", 0)
                        put("why", "error:$e".take(40))
                    }
                }
            }
            // порядок - как в цели: строка журнала меняла вид при каждом замере
            val ordered = LinkedHashMap<String, JSONObject>()
            for ((name, _) in targetsDef) {
                results[name]?.let { ordered[name] = it }
            }
            val count = ordered.values.count { it.optBoolean("ok") }
            val total = targetsDef.size
            val state = when {
                count == total -> "full"
                count == 0 -> "none"
                else -> "partial"
            }
            return JSONObject().apply {
                put("state", state)
                put("ok", state == "full")
                put("count", count)
                put("total", total)
                put("targets", JSONObject(ordered as Map<*, *>))
                put("group", group)
            }
        } finally {
            pool.shutdownNow()
        }
    }

    private fun probeGroup(group: String, timeout: Double): JSONObject {
        val targetsDef = allGroups()[group] ?: return emptyReport(group)
        return probeMany(targetsDef, timeout, group)
    }

    /** Все группы разом (встроенные плюс пользовательские). */
    fun probeAll(
        timeout: Double = DEFAULT_TIMEOUT,
        groups: List<String>? = null,
    ): JSONObject {
        val chosen = groups ?: allGroups().keys.toList()
        val pool = Executors.newFixedThreadPool(8)
        try {
            val futures = chosen.map { name ->
                name to pool.submit(Callable {
                    try {
                        probeGroup(name, timeout)
                    } catch (e: Exception) {
                        emptyReport(name, e.toString())
                    }
                })
            }
            val deadline = System.nanoTime() +
                ((timeout + 4.0) * 1_000_000_000).toLong()
            val merged = LinkedHashMap<String, JSONObject>()
            for ((name, fut) in futures) {
                val remain = deadline - System.nanoTime()
                try {
                    if (remain <= 0) throw TimeoutException()
                    merged[name] = fut.get(remain, TimeUnit.NANOSECONDS)
                } catch (_: TimeoutException) {
                    merged[name] = emptyReport(name, "timeout")
                } catch (e: Exception) {
                    merged[name] = emptyReport(name, e.toString())
                }
            }
            var total = 0
            var count = 0
            for (rep in merged.values) {
                total += rep.optInt("total")
                count += rep.optInt("count")
            }
            val state = when {
                total > 0 && count == total -> "full"
                count == 0 -> "none"
                else -> "partial"
            }
            return JSONObject().apply {
                put("state", state)
                put("ok", state == "full")
                put("count", count)
                put("total", total)
                put("groups", JSONObject(merged as Map<*, *>))
            }
        } finally {
            pool.shutdownNow()
        }
    }

    /** Быстрая проверка «обход вообще работает» — для verify. */
    fun probeQuick(timeout: Double = 3.0, groups: List<String>? = null): JSONObject =
        probeAll(timeout, groups ?: VERIFY_GROUPS)

    /** Строка журнала: маршрут одной строкой, без интерпретации. */
    fun probeLine(report: JSONObject): String {
        val parts = mutableListOf<String>()
        val groups = report.optJSONObject("groups") ?: return "probe state=none0/0"
        for (groupName in groups.keys()) {
            val rep = groups.optJSONObject(groupName) ?: continue
            val targets = rep.optJSONObject("targets") ?: continue
            for (name in targets.keys()) {
                val t = targets.optJSONObject(name) ?: continue
                val ms = t.optInt("ms")
                if (t.optBoolean("ok")) {
                    parts.add("$groupName.$name=ok(${ms}ms)")
                } else {
                    parts.add("$groupName.$name=${t.optString("why", "fail")}(${ms}ms)")
                }
            }
        }
        return ("probe state=${report.optString("state", "none")} " +
            "${report.optInt("count")}/${report.optInt("total")} " +
            parts.joinToString(" ")).trimEnd()
    }

    /** Список «группа.цель» для неответивших целей - для A/B-вывода. */
    fun failedTargets(report: JSONObject): List<String> {
        val failed = mutableListOf<String>()
        val groups = report.optJSONObject("groups") ?: return failed
        for (groupName in groups.keys()) {
            val rep = groups.optJSONObject(groupName) ?: continue
            val targets = rep.optJSONObject("targets") ?: continue
            for (name in targets.keys()) {
                val t = targets.optJSONObject(name) ?: continue
                if (!t.optBoolean("ok")) failed.add("$groupName.$name")
            }
        }
        return failed
    }
}
