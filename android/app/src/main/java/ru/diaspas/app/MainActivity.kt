package ru.diaspas.app

import android.annotation.SuppressLint
import android.app.Activity
import android.os.Bundle
import android.webkit.WebView
import android.webkit.WebViewClient

/**
 * Единственная Activity: WebView грузит ОБЩИЙ с десктопом ui_src
 * (assets/ui/index.html копируется Gradle-задачей syncUi).
 *
 * Мост: window.AndroidApi (JavascriptInterface) -> AndroidApi.invoke ->
 * JS-обёртка в app.js создаёт window.pywebview.api - фронт не знает
 * об отличиях платформ и работает как на десктопе.
 */
class MainActivity : Activity() {

    private lateinit var webView: WebView

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        Storage.init(applicationContext)

        // Отладка WebView: chrome://inspect видит JS-консоль и ошибки.
        // Только debug-сборка (BuildConfig.DEBUG) — в release выключено.
        WebView.setWebContentsDebuggingEnabled(BuildConfig.DEBUG)

        webView = WebView(this)
        webView.settings.javaScriptEnabled = true
        webView.settings.domStorageEnabled = true
        // файлы assets грузятся по file://; разрешаем читать свой же бандл
        webView.settings.allowFileAccess = true
        webView.webViewClient = WebViewClient()
        // ДО загрузки страницы: AndroidApi должен существовать к моменту
        // выполнения app.js (там проверка typeof window.AndroidApi)
        webView.addJavascriptInterface(AndroidApi(this), "AndroidApi")
        setContentView(webView)
        webView.loadUrl("file:///android_asset/ui/index.html")
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() {
        // SPA без истории: назад = выход, а не «предыдущая вкладка»
        finish()
    }
}
