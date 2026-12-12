plugins { id("org.jetbrains.kotlin.multiplatform") }
kotlin {
    jvm()
    // Opt in while assembling the Apple framework; Android builds need no Native download.
    if (providers.gradleProperty("withApple").orNull == "true") {
        iosArm64 { binaries.framework { baseName = "Shared"; isStatic = true } }
        iosSimulatorArm64 { binaries.framework { baseName = "Shared"; isStatic = true } }
    }
    sourceSets { commonTest.dependencies { implementation(kotlin("test")) } }
}
