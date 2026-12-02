package ru.diaspas.app

import android.app.Application
import android.content.Context
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.net.NetworkRequest

/**
 * Процесс приложения живёт вне Activity: Storage.init здесь (а не в
 * MainActivity), чтобы фоновые JobService и приёмники не падали на
 * «Storage.init() не вызван».
 *
 * Event-driven автономность (без уведомлений, как решили):
 *  - периодика: JobScheduler 15 мин, сеть обязательна, setPersisted
 *    переживает перезагрузку (право RECEIVE_BOOT_COMPLETED);
 *  - смена сети: registerDefaultNetworkCallback -> одноразовая проба
 *    (дебаунс 60 с, гейт autonomy_net_probe).
 */
class DiaspasApp : Application() {

    private var netCallback: ConnectivityManager.NetworkCallback? = null
    private var lastTriggerAt = 0L

    override fun onCreate() {
        super.onCreate()
        Storage.init(this)
        if (Storage.readSettings().optBoolean("autonomy_net_probe", true)) {
            ProbeJobService.schedulePeriodic(this)
            watchNetwork()
        }
    }

    /** Смена WiFi/мобильной -> одноразовая проба (см. ProbeJobService). */
    private fun watchNetwork() {
        if (netCallback != null) return
        val cm = getSystemService(Context.CONNECTIVITY_SERVICE)
            as ConnectivityManager
        // Два слушателя: default-колбэк (штатный путь) и пассивный
        // registerNetworkCallback - на HyperOS default-события после
        // регистрации НЕ доставляются (проверено: сеть 140->141->142
        // при молчании колбэка), пассивный - запасной путь.
        val cb = object : ConnectivityManager.NetworkCallback() {
            override fun onAvailable(network: Network) {
                Journal.log("фон: сеть доступна $network")
                onNetChange()
            }
            override fun onLost(network: Network) {
                Journal.log("фон: сеть потеряна $network")
                onNetChange()
            }
        }
        val req = NetworkRequest.Builder()
            .addCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
            .build()
        var registered = false
        try {
            cm.registerNetworkCallback(req, cb)
            Journal.log("фон: пассивный колбэк зарегистрирован")
            registered = true
        } catch (e: Exception) {
            Journal.log("фон: пассивный колбэк не удался: $e")
        }
        try {
            cm.registerDefaultNetworkCallback(cb)
            Journal.log("фон: default-колбэк зарегистрирован")
            registered = true
        } catch (e: Exception) {
            Journal.log("фон: default-колбэк не удался: $e")
        }
        if (registered) netCallback = cb
    }

    private fun onNetChange() {
        if (!Storage.readSettings().optBoolean("autonomy_net_probe", true)) {
            Journal.log("фон: событие сети - пробы выключены в настройках")
            return
        }
        val now = System.currentTimeMillis()
        // смена сети - серия событий (lost/available/available): одно проба
        if (now - lastTriggerAt < 60_000) {
            Journal.log("фон: событие сети - дебаунс, пропуск")
            return
        }
        lastTriggerAt = now
        Journal.log("фон: событие сети - триггер одноразовой пробы")
        ProbeJobService.triggerOneshot(this, "net")
    }
}
