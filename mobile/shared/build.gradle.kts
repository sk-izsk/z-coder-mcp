plugins {
    id("org.jetbrains.kotlin.multiplatform")
    id("org.jetbrains.kotlin.plugin.serialization")
}
kotlin {
    jvm()
    // Opt in while assembling the Apple framework; Android builds need no Native download.
    if (providers.gradleProperty("withApple").orNull == "true") {
        iosArm64 { binaries.framework { baseName = "Shared"; isStatic = true } }
        iosSimulatorArm64 { binaries.framework { baseName = "Shared"; isStatic = true } }
    }
    sourceSets {
        commonMain.dependencies { implementation("org.jetbrains.kotlinx:kotlinx-serialization-json:1.11.0") }
        commonTest.dependencies { implementation(kotlin("test")) }
    }
}
