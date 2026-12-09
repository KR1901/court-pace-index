import java.security.MessageDigest
import org.gradle.api.DefaultTask
import org.gradle.api.file.RegularFileProperty
import org.gradle.api.tasks.InputFile
import org.gradle.api.tasks.OutputFile
import org.gradle.api.tasks.PathSensitive
import org.gradle.api.tasks.PathSensitivity
import org.gradle.api.tasks.TaskAction

plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.compose)
    alias(libs.plugins.kotlin.serialization)
    alias(libs.plugins.ktlint)
    alias(libs.plugins.detekt)
}

abstract class GeneratePaceDatasetAsset : DefaultTask() {
    @get:InputFile
    @get:PathSensitive(PathSensitivity.RELATIVE)
    abstract val sourceFile: RegularFileProperty

    @get:OutputFile
    abstract val outputFile: RegularFileProperty

    @TaskAction
    fun generate() {
        val source = sourceFile.get().asFile
        val destination = outputFile.get().asFile
        check(source.isFile && source.length() > 0L) {
            "Canonical pace dataset source is missing or empty: $source"
        }

        fun sha256(file: java.io.File): String {
            val digest = MessageDigest.getInstance("SHA-256")
            file.inputStream().buffered().use { input ->
                val buffer = ByteArray(64 * 1024)
                while (true) {
                    val count = input.read(buffer)
                    if (count < 0) break
                    digest.update(buffer, 0, count)
                }
            }
            return digest.digest().joinToString("") { byte -> byte.toUByte().toString(16).padStart(2, '0') }
        }

        val alreadyCurrent =
            destination.isFile &&
                destination.length() == source.length() &&
                sha256(destination) == sha256(source)
        if (!alreadyCurrent) {
            destination.parentFile.mkdirs()
            source.copyTo(destination, overwrite = true)
        }
    }
}

ktlint {
    version.set(libs.versions.ktlintEngine.get())
    baseline.set(file("config/ktlint/baseline.xml"))
}

detekt {
    config.setFrom(files("$rootDir/config/detekt/detekt.yml"))
    buildUponDefaultConfig = true
    allRules = false
    baseline = file("$rootDir/detekt-baseline.xml")
}

// Read through providers so the configuration cache invalidates when these change.
val keystorePath: String? = providers.environmentVariable("COURT_PACE_KEYSTORE").orNull
val keystorePass: String? = providers.environmentVariable("COURT_PACE_KEYSTORE_PASSWORD").orNull
val keyAliasName: String? = providers.environmentVariable("COURT_PACE_KEY_ALIAS").orNull
val keyPass: String? = providers.environmentVariable("COURT_PACE_KEY_PASSWORD").orNull
val hasReleaseSigning =
    keystorePath != null && keystorePass != null &&
        keyAliasName != null && keyPass != null && file(keystorePath).exists()

// R8 is on by default. Small build machines can pass -Pcourtpace.minify=false to skip it;
// CI and normal developer machines should leave this alone.
val minifyRelease: Boolean =
    providers
        .gradleProperty("courtpace.minify")
        .orNull
        ?.toBooleanStrictOrNull() ?: true

// Generate the bundled pace asset from the single tracked data source.
val generatePaceDatasetAsset =
    tasks.register<GeneratePaceDatasetAsset>("generatePaceDatasetAsset") {
        sourceFile.set(rootProject.layout.projectDirectory.file("data/latest.json"))
        outputFile.set(layout.projectDirectory.file("src/main/assets/pace_dataset.json"))
    }

tasks.configureEach {
    if (
        name == "mergeDebugAssets" ||
        name == "mergeReleaseAssets" ||
        name == "compressDebugUnitTestJavaRes"
    ) {
        dependsOn(generatePaceDatasetAsset)
    }
}

android {
    namespace = "ink.courtpace.index"
    compileSdk {
        version =
            release(37) {
                minorApiLevel = 2
            }
    }

// Use the app's canonical package identity; distribution channel is not part of the package name.
    defaultConfig {
        applicationId = "ink.courtpace.index"
        minSdk = 26
        targetSdk = 37
        versionCode = 70
        versionName = "4.2.8"

        // Production and debug APKs contain native code only for modern 64-bit ARM devices.
        // armeabi-v7a, x86 and x86_64 are intentionally excluded.
        ndk {
            abiFilters += "arm64-v8a"
        }
    }

    signingConfigs {
        if (hasReleaseSigning) {
            create("release") {
                storeFile = file(keystorePath!!)
                storePassword = keystorePass
                keyAlias = keyAliasName
                keyPassword = keyPass
            }
        }
    }

    buildTypes {
        debug {
            applicationIdSuffix = ".debug"
            versionNameSuffix = "-debug"
        }
        release {
            isMinifyEnabled = minifyRelease
            isShrinkResources = minifyRelease
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro",
            )
            signingConfig =
                if (hasReleaseSigning) {
                    signingConfigs.getByName("release")
                } else {
                    signingConfigs.getByName("debug")
                }
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    buildFeatures {
        compose = true
        buildConfig = true
    }

    packaging {
        resources {
            excludes += setOf("/META-INF/{AL2.0,LGPL2.1}", "META-INF/*.kotlin_module")
        }
    }

    sourceSets {
        // The bundled dataset is read from the classpath by the JVM tests, so the tests
        // guard the same file the app ships.
        getByName("test").resources.srcDir("src/main/assets")
    }

    testOptions {
        unitTests.isReturnDefaultValues = true
        // Robolectric needs the merged resources to inflate the theme and render Compose.
        unitTests.isIncludeAndroidResources = true
        unitTests.all {
            it.systemProperty("robolectric.graphicsMode", "NATIVE")
            // Use the runner's normal temp directory and let Robolectric resolve the matching
            // android-all runtime from Maven. Machine-specific /scratch paths do not exist on
            // GitHub-hosted runners and make every native screenshot test fail before rendering.
            it.maxHeapSize = "1g"
        }
    }
}

dependencies {
    implementation(libs.androidx.core.ktx)
    implementation(libs.androidx.activity.compose)
    implementation(libs.androidx.lifecycle.runtime.compose)
    implementation(libs.androidx.lifecycle.runtime.ktx)
    implementation(libs.androidx.lifecycle.viewmodel.compose)
    implementation(libs.kotlinx.coroutines.android)
    implementation(libs.kotlinx.serialization.json)
    implementation(libs.okhttp)
    implementation(libs.androidx.work.runtime.ktx)

    implementation(platform(libs.compose.bom))
    implementation(libs.compose.ui)
    implementation(libs.compose.ui.graphics)
    implementation(libs.compose.foundation)
    implementation(libs.compose.material3)
    implementation(libs.compose.ui.tooling.preview)
    debugImplementation(libs.compose.ui.tooling)

    testImplementation(libs.junit)
    testImplementation(libs.robolectric)
    testImplementation(libs.androidx.test.core)
    testImplementation(libs.androidx.test.junit)
    testImplementation(platform(libs.compose.bom))
    testImplementation(libs.compose.ui.test.junit4)
    debugImplementation(libs.compose.ui.test.manifest)
}
