import java.util.Properties
import org.jetbrains.kotlin.gradle.dsl.JvmTarget

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
}
// Made once by scripts/android-key.sh and never committed. Updates must be signed with the same key.
val signing = Properties().apply { rootProject.file("keystore.properties").takeIf { it.isFile }?.inputStream()?.use(::load) }
val appVersion = Properties().apply { rootProject.file("version.properties").inputStream().use(::load) }
android {
    namespace = "com.izsk.zcoder"
    compileSdkVersion("android-37.2")
    defaultConfig {
        applicationId = "com.izsk.zcoder"
        minSdk = 26
        targetSdk = 36
        versionCode = appVersion.getProperty("versionCode").toInt()
        versionName = appVersion.getProperty("versionName")
    }
    if (signing.isNotEmpty()) signingConfigs.create("release") {
        storeFile = rootProject.file("zcoder.keystore"); storePassword = signing.getProperty("password"); keyAlias = "zcoder"; keyPassword = signing.getProperty("password")
    }
    buildTypes.getByName("release") { signingConfig = signingConfigs.findByName("release") }
    buildFeatures { compose = true }
    compileOptions { sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }
}
kotlin { compilerOptions { jvmTarget.set(JvmTarget.JVM_17) } }
dependencies {
    implementation(project(":shared"))
    implementation(platform("com.google.firebase:firebase-bom:35.3.0"))
    implementation("com.google.firebase:firebase-messaging")
    implementation("androidx.work:work-runtime-ktx:2.11.2")
    implementation(platform("androidx.compose:compose-bom:2026.12.00"))
    implementation("androidx.compose.material3:material3")
    implementation("androidx.activity:activity-compose:1.13.0")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.11.1")
    implementation("androidx.lifecycle:lifecycle-runtime-compose:2.11.1")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.11.0")
    implementation("com.google.android.gms:play-services-code-scanner:16.1.0")
    // The scanner asks for a Fragment version too old for permission requests, which stops release builds.
    constraints { implementation("androidx.fragment:fragment:1.8.9") }
}
