import java.io.FileInputStream
import java.util.Properties
import org.jetbrains.kotlin.gradle.dsl.JvmTarget

plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.compose)
    alias(libs.plugins.ksp)
    alias(libs.plugins.hilt)
}

val externalSigningProps = Properties().apply {
    val signingPath = providers.gradleProperty("photostudio.signing.file").orNull
        ?: System.getenv("PHOTOSTUDIO_SIGNING_FILE")
    if (!signingPath.isNullOrBlank()) {
        val signingFile = file(signingPath)
        if (signingFile.exists()) {
            FileInputStream(signingFile).use { load(it) }
        }
    }
}

val hasExternalSigning =
    !externalSigningProps.getProperty("storeFile").isNullOrBlank() &&
        !externalSigningProps.getProperty("storePassword").isNullOrBlank() &&
        !externalSigningProps.getProperty("keyAlias").isNullOrBlank() &&
        !externalSigningProps.getProperty("keyPassword").isNullOrBlank() &&
        file(externalSigningProps.getProperty("storeFile")).exists()

android {
    namespace = "com.photostudio.gallery"
    compileSdk {
        version = release(37)
    }

    defaultConfig {
        applicationId = "com.photostudio.gallery"
        providers.gradleProperty("photostudio.appIdSuffix").orNull?.takeIf { it.isNotBlank() }?.let {
            applicationIdSuffix = it
        }
        minSdk = 28
        targetSdk = 37
        versionCode = 4
        versionName = "0.2.0-rc3"

        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }

    signingConfigs {
        create("debugConfig") {
            val localDebugKs = file("${rootDir}/debug.keystore")
            storeFile = if (localDebugKs.exists()) {
                localDebugKs
            } else {
                file("${System.getProperty("user.home")}/.android/debug.keystore")
            }
            storePassword = "android"
            keyAlias = "androiddebugkey"
            keyPassword = "android"
        }
        if (hasExternalSigning) {
            create("photostudioRelease") {
                storeFile = file(externalSigningProps.getProperty("storeFile"))
                storePassword = externalSigningProps.getProperty("storePassword")
                keyAlias = externalSigningProps.getProperty("keyAlias")
                keyPassword = externalSigningProps.getProperty("keyPassword")
                enableV1Signing = true
                enableV2Signing = true
                enableV3Signing = true
            }
        }
    }

    buildTypes {
        debug {
            signingConfig = signingConfigs.getByName("debugConfig")
        }
        create("internal") {
            initWith(getByName("debug"))
            versionNameSuffix = "-internal"
            matchingFallbacks += listOf("debug")
            signingConfig = if (hasExternalSigning) {
                signingConfigs.getByName("photostudioRelease")
            } else {
                signingConfigs.getByName("debugConfig")
            }
        }
        release {
            if (hasExternalSigning) {
                signingConfig = signingConfigs.getByName("photostudioRelease")
            }
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro",
            )
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_11
        targetCompatibility = JavaVersion.VERSION_11
    }

    buildFeatures {
        compose = true
        buildConfig = true
    }

    if (providers.gradleProperty("photostudio.abiSplits").orNull == "true") {
        splits {
            abi {
                isEnable = true
                reset()
                include("arm64-v8a", "armeabi-v7a", "x86_64")
                isUniversalApk = true
            }
        }
    }
}

kotlin {
    compilerOptions {
        jvmTarget.set(JvmTarget.JVM_11)
    }
}

dependencies {
    implementation(project(":core:model"))
    implementation(project(":core:security"))
    implementation(project(":core:media"))
    implementation(project(":core:network"))

    implementation(platform(libs.androidx.compose.bom))
    implementation(libs.androidx.activity.compose)
    implementation(libs.androidx.compose.material3)
    implementation(libs.androidx.compose.material.icons.extended)
    implementation(libs.androidx.compose.ui)
    implementation(libs.androidx.compose.ui.graphics)
    implementation(libs.androidx.compose.ui.tooling.preview)
    implementation(libs.androidx.core.ktx)
    implementation(libs.androidx.lifecycle.runtime.ktx)
    implementation(libs.androidx.lifecycle.runtime.compose)
    implementation(libs.androidx.lifecycle.viewmodel.compose)
    implementation(libs.androidx.navigation.compose)

    implementation(libs.hilt.android)
    ksp(libs.hilt.compiler)
    implementation(libs.androidx.hilt.navigation.compose)

    implementation(libs.androidx.work.runtime.ktx)
    implementation(libs.androidx.paging.compose)
    implementation(libs.coil.compose)
    implementation(libs.coil.gif)
    implementation(libs.coil.video)
    implementation(libs.coil.network.okhttp)
    implementation(libs.telephoto.zoomable.coil3)
    implementation(libs.androidx.media3.exoplayer)
    implementation(libs.androidx.media3.ui.compose)
    implementation(libs.androidx.media3.datasource.okhttp)
    implementation(libs.androidx.media3.transformer)
    implementation(libs.androidx.media3.effect)
    implementation(libs.androidx.media3.cast)

    implementation(libs.androidx.camera.core)
    implementation(libs.androidx.camera.camera2)
    implementation(libs.androidx.camera.lifecycle)
    implementation(libs.androidx.camera.view)
    implementation(libs.zxing.core)

    implementation(libs.androidx.glance.appwidget)
    implementation(libs.androidx.glance.material3)
    implementation(libs.androidx.biometric)
    implementation(libs.canhub.image.cropper)
    implementation(libs.photo.editor)
    implementation(libs.maplibre.android)
    implementation(libs.kotlinx.serialization.json)

    testImplementation(libs.junit)
    testImplementation(libs.kotlinx.coroutines.test)
    androidTestImplementation(libs.androidx.room.runtime)
    androidTestImplementation(platform(libs.androidx.compose.bom))
    androidTestImplementation(libs.androidx.compose.ui.test.junit4)
    androidTestImplementation(libs.androidx.espresso.core)
    androidTestImplementation(libs.androidx.junit)
    debugImplementation(libs.androidx.compose.ui.test.manifest)
    debugImplementation(libs.androidx.compose.ui.tooling)
}
