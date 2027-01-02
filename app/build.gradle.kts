import groovy.json.JsonSlurper
import org.gradle.api.DefaultTask
import org.gradle.api.file.DirectoryProperty
import org.gradle.api.file.RegularFileProperty
import org.gradle.api.provider.Property
import org.gradle.api.tasks.Input
import org.gradle.api.tasks.InputFile
import org.gradle.api.tasks.Optional
import org.gradle.api.tasks.OutputDirectory
import org.gradle.api.tasks.PathSensitive
import org.gradle.api.tasks.PathSensitivity
import org.gradle.api.tasks.TaskAction
import java.net.URI
import java.security.MessageDigest

plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.compose)
    alias(libs.plugins.kotlin.serialization)
    alias(libs.plugins.ktlint)
    alias(libs.plugins.detekt)
}

abstract class GeneratePaceDatasetAsset : DefaultTask() {
    @get:InputFile
    @get:Optional
    @get:PathSensitive(PathSensitivity.RELATIVE)
    abstract val sourceFile: RegularFileProperty

    @get:Input
    abstract val snapshotDatasetUrl: Property<String>

    @get:Input
    abstract val snapshotManifestUrl: Property<String>

    @get:OutputDirectory
    abstract val outputDirectory: DirectoryProperty

    @TaskAction
    fun generate() {
        val destination = outputDirectory.get().file("pace_dataset.json").asFile
        val localSource = sourceFile.orNull?.asFile?.takeIf { it.isFile && it.length() > 0L }
        val payload =
            if (localSource != null) {
                localSource.readBytes()
            } else {
                downloadVerifiedSnapshot()
            }
        check(payload.isNotEmpty()) { "Canonical pace dataset source is missing or empty." }

        destination.parentFile.mkdirs()
        destination.writeBytes(payload)
    }

    private fun downloadVerifiedSnapshot(): ByteArray {
        fun readUrl(url: String): ByteArray {
            val connection =
                URI(url).toURL().openConnection().apply {
                    connectTimeout = 15_000
                    readTimeout = 30_000
                    useCaches = false
                }
            return connection.getInputStream().use { it.readBytes() }
        }

        val manifestBytes = readUrl(snapshotManifestUrl.get())
        val manifest =
            JsonSlurper()
                .parseText(manifestBytes.toString(Charsets.UTF_8)) as? Map<*, *>
                ?: error("Generated-data snapshot manifest is not a JSON object.")
        val files =
            manifest["files"] as? Map<*, *>
                ?: error("Generated-data snapshot manifest has no files map.")
        val record =
            files["data/latest.json"] as? Map<*, *>
                ?: error("Generated-data snapshot does not publish data/latest.json.")
        val expectedBytes =
            (record["bytes"] as? Number)?.toLong()
                ?: error("Generated-data snapshot has no valid dataset byte count.")
        val expectedHash =
            record["sha256"] as? String
                ?: error("Generated-data snapshot has no dataset SHA-256.")
        check(expectedBytes in 1..(64L * 1024 * 1024)) {
            "Generated-data snapshot dataset size is outside the supported range."
        }

        val payload = readUrl(snapshotDatasetUrl.get())
        check(payload.size.toLong() == expectedBytes) {
            "Generated-data snapshot dataset byte count does not match its manifest."
        }
        val actualHash =
            MessageDigest
                .getInstance("SHA-256")
                .digest(payload)
                .joinToString("") { (it.toInt() and 0xff).toString(16).padStart(2, '0') }
        check(actualHash.equals(expectedHash, ignoreCase = true)) {
            "Generated-data snapshot dataset SHA-256 does not match its manifest."
        }
        return payload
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

// Prefer the compatibility copy while it exists. After its retirement, fetch the
// canonical dataset from the checksum-verified generated-data snapshot branch.
val generatePaceDatasetAsset =
    tasks.register<GeneratePaceDatasetAsset>("generatePaceDatasetAsset") {
        sourceFile.set(rootProject.layout.projectDirectory.file("data/latest.json"))
        snapshotDatasetUrl.set(
            "https://raw.githubusercontent.com/KR1901/court-pace-index/generated-data-snapshot/data/latest.json",
        )
        snapshotManifestUrl.set(
            "https://raw.githubusercontent.com/KR1901/court-pace-index/generated-data-snapshot/manifest.json",
        )
        outputDirectory.set(layout.buildDirectory.dir("generated/paceDatasetAssets/main"))
        outputs.upToDateWhen { sourceFile.orNull?.asFile?.isFile == true }
    }

val generatedPaceDatasetAssetDirectory =
    layout.buildDirectory
        .dir("generated/paceDatasetAssets/main")
        .get()
        .asFile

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
        versionCode = 86
        versionName = "4.2.24"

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
        getByName("test").resources.directories.add(file("src/main/assets").absolutePath)
        getByName("test").resources.directories.add(generatedPaceDatasetAssetDirectory.absolutePath)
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

androidComponents {
    onVariants { variant ->
        variant.sources.assets?.addGeneratedSourceDirectory(
            generatePaceDatasetAsset,
            GeneratePaceDatasetAsset::outputDirectory,
        )
    }
}

tasks.configureEach {
    if (name == "compressDebugUnitTestJavaRes") {
        dependsOn(generatePaceDatasetAsset)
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
