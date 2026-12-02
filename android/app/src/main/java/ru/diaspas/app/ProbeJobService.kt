package ru.diaspas.app

import android.app.job.JobInfo
import android.app.job.JobParameters
import android.app.job.JobScheduler
import android.app.job.JobService
import android.content.ComponentName
import android.content.Context
import android.os.PersistableBundle
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.concurrent.Executors

/**
 * Фоновые пробы молча (event-driven, без уведомлений).
 *
 * JobScheduler вместо foreground service: Android не требует уведомление,
 * сеть и периодика - на стороне системы. Компромисс (решено так): фон
 * живёт пока система даёт процессу время; на HyperOS нужен «Автозапуск»
 * (кнопка в UI). Итог работы: история (History), строка bg_last в
 * настройках (блок «Доступ и автономность») и запись в журнале.
 *
 * Этап 3 (VPN): если пробы показали блокировку YT/DS - здесь же будет
 * подниматься обход с лучшей стратегией (заготовка: runProbes).
 */
class ProbeJobService : JobService() {

    private val pool = Executors.newSingleThreadExecutor()

    override fun onStartJob(params: JobParameters): Boolean {
        val trigger = params.extras?.getString(EXTRA_TRIGGER) ?: "periodic"
        Journal.log("фон: job старт ($trigger)")
        pool.execute {
            runProbes(trigger)
            jobFinished(params, false)
        }
        return true   // работа идёт в pool
    }

    override fun onStopJob(params: JobParameters): Boolean = true

    private fun runProbes(trigger: String) {
        // гейт: пользователь мог выключить фоновые пробы в UI
        if (!Storage.readSettings().optBoolean("autonomy_net_probe", true)) {
            Journal.log("фон($trigger): пробы выключены в настройках")
            return
        }
        val report = Probes.probeAll(6.0)
        // запись в историю - та же форма, что у ручных проб (Api.probesRun)
        History.append(JSONObject().apply {
            put("ts", System.currentTimeMillis() / 1000)
            put("state", report.optString("state"))
            put("count", report.optInt("count"))
            put("total", report.optInt("total"))
            put("strategy", "—")
            put("preset", "—")
        })
        val hhmm = SimpleDateFormat("HH:mm", Locale.US).format(Date())
        Storage.edit { s ->
            s.put("bg_last", "пробы ${report.optInt("count")}/" +
                "${report.optInt("total")} · $hhmm")
        }
        Journal.log("фон($trigger): " + Probes.probeLine(report))
    }

    companion object {
        const val JOB_PERIODIC = 1001
        const val JOB_ONESHOT = 1002
        private const val PERIODIC_MIN = 15 * 60 * 1000L   // минимум системы
        private const val EXTRA_TRIGGER = "trigger"

        /**
         * Периодика15 мин: сеть обязательна, setPersisted переживает
         * перезагрузку ( RECEIVE_BOOT_COMPLETED в манифесте).
         * boot=false -> без persist (включится заново при следующем открытии).
         */
        fun schedulePeriodic(ctx: Context, persisted: Boolean = true) {
            val js = ctx.getSystemService(JobScheduler::class.java) ?: return
            // не сбрасываем окно периодики на каждом onCreate процесса
            if (js.getPendingJob(JOB_PERIODIC) != null) return
            val job = JobInfo.Builder(
                JOB_PERIODIC, ComponentName(ctx, ProbeJobService::class.java))
                .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
                .setPeriodic(PERIODIC_MIN)
                .setPersisted(persisted)
                .build()
            val res = js.schedule(job)
            Journal.log("фон: периодика 15м запланирована " +
                "(persisted=$persisted, res=$res)")
        }

        fun cancelPeriodic(ctx: Context) {
            ctx.getSystemService(JobScheduler::class.java)
                ?.cancel(JOB_PERIODIC)
        }

        /**
         * Одноразовая проба по событию (смена сети): тот же id - новое
         * планирование заменяет старое (дебаунс), сеть обязательна.
         * Задержка 2-30 с: дать сети устояться после переключения.
         */
        fun triggerOneshot(ctx: Context, trigger: String) {
            val js = ctx.getSystemService(JobScheduler::class.java) ?: return
            val extras = PersistableBundle().apply {
                putString(EXTRA_TRIGGER, trigger)
            }
            val job = JobInfo.Builder(
                JOB_ONESHOT, ComponentName(ctx, ProbeJobService::class.java))
                .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
                .setMinimumLatency(2_000)
                .setOverrideDeadline(30_000)
                .setExtras(extras)
                .build()
            val res = js.schedule(job)
            Journal.log("фон: одноразовая ($trigger) запланирована res=$res")
        }
    }
}
