import org.jetbrains.kotlin.gradle.tasks.KotlinCompile

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "ru.diaspas.app"
    // SDK 34 = дефолт AGP 8.7 (build-tools 34.0.0): меньше шагов установки
    compileSdk = 34

    defaultConfig {
        applicationId = "ru.diaspas.app"
        minSdk = 26
        targetSdk = 34
        versionCode = 1
        versionName = "0.1.0-a0"
    }

    buildTypes {
        release {
            isMinifyEnabled = false
        }
    }
    buildFeatures {
        buildConfig = true   // BuildConfig.VERSION_NAME для version/hello
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

// UI общий с десктопом: ui_src копируется в assets ПЕРЕД сборкой
// (build_apk.ps1) - единый источник правды, правки не дублируются в git.
// Прямой sourceSets.assets.srcDir в Kotlin DSL не резолвился (Gradle 8.9),
// поэтому простое копирование надёжнее.

tasks.withType<KotlinCompile>().configureEach {
    kotlinOptions.jvmTarget = "17"
}
