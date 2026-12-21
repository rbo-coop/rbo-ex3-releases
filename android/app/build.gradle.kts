import java.io.File

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("com.chaquo.python")
}

val repoRoot: File = rootProject.projectDir.parentFile
val versionText: String = File(repoRoot, "VERSION").readText().trim()
val versionParts = versionText.split(".").map { it.toIntOrNull() ?: 0 }
val computedVersionCode = (versionParts.getOrElse(0) { 1 } * 10000) +
    (versionParts.getOrElse(1) { 0 } * 100) +
    versionParts.getOrElse(2) { 0 }

val releaseKeystoreFile = File(rootProject.projectDir, "release.jks")
val releaseStorePass = System.getenv("RBO_ANDROID_STORE_PASS") ?: "rboex3release"
val releaseKeyAlias = System.getenv("RBO_ANDROID_KEY_ALIAS") ?: "rboex3"
val releaseKeyPass = System.getenv("RBO_ANDROID_KEY_PASS") ?: "rboex3release"

android {
    namespace = "com.rbocoop.ex3"
    compileSdk = 34

    defaultConfig {
        applicationId = "com.rbocoop.ex3"
        minSdk = 26
        targetSdk = 34
        versionCode = computedVersionCode
        versionName = versionText

        ndk {
            abiFilters += "arm64-v8a"
        }
    }

    signingConfigs {
        create("release") {
            if (releaseKeystoreFile.isFile) {
                storeFile = releaseKeystoreFile
                storePassword = releaseStorePass
                keyAlias = releaseKeyAlias
                keyPassword = releaseKeyPass
            }
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            signingConfig = if (releaseKeystoreFile.isFile) {
                signingConfigs.getByName("release")
            } else {
                signingConfigs.getByName("debug")
            }
        }
        debug {
            isMinifyEnabled = false
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }
    packaging {
        jniLibs {
            useLegacyPackaging = true
        }
    }
}

chaquopy {
    defaultConfig {
        version = "3.11"
        val py311 = listOf(
            System.getenv("CHAQUOPY_BUILD_PYTHON") ?: "",
            "/opt/homebrew/bin/python3.11",
            "/usr/local/bin/python3.11",
            "/usr/bin/python3.11"
        ).firstOrNull { it.isNotEmpty() && File(it).isFile }
        if (py311 != null) {
            buildPython(py311)
        }
        pip {
            install("pefile")
        }
    }
}

dependencies {
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.appcompat:appcompat:1.7.0")
    implementation("androidx.documentfile:documentfile:1.0.1")
    implementation("org.apache.commons:commons-compress:1.26.2")
    implementation("org.tukaani:xz:1.9")
    implementation("com.github.junrar:junrar:7.5.5")
}

// Stage prebuilt ARM64 native .so libs, Python runtime tree, and English work patches into APK.
val syncGameRuntime by tasks.registering {
    doLast {
        val jniDst = file("src/main/jniLibs/arm64-v8a")
        jniDst.mkdirs()
        val nativeSrc = File(repoRoot, "work/android_arm64")
        listOf("libex3_native.so", "libraster.so", "libex3window.so").forEach { name ->
            val src = File(nativeSrc, name)
            if (!src.isFile) {
                throw GradleException("Missing Android ARM64 native library: ${src.absolutePath}")
            }
            src.copyTo(File(jniDst, name), overwrite = true)
        }

        val runtimeDst = file("src/main/assets/rbo_runtime")
        runtimeDst.deleteRecursively()
        runtimeDst.mkdirs()

        File(repoRoot, "VERSION").copyTo(File(runtimeDst, "VERSION"), overwrite = true)
        listOf("outputs/RBO_Ex3.exe.imports.json", "outputs/RBO_Ex3J.exe.imports.json").forEach { rel ->
            val f = File(repoRoot, rel)
            if (f.isFile) {
                val out = File(runtimeDst, rel)
                out.parentFile.mkdirs()
                val text = f.readText().replace(Regex("\"path\"\\s*:\\s*\"[^\"]*/([^\"]+)\""), "\"path\": \"$1\"")
                out.writeText(text)
            }
        }
        File(repoRoot, "recomp/native_cpu.py").copyTo(File(runtimeDst, "recomp/native_cpu.py"), overwrite = true)
        File(runtimeDst, "recomp/__init__.py").writeText("")

        fun copyPyTree(srcDir: File, dstDir: File) {
            if (!srcDir.isDirectory) return
            val excludedNames = setOf(
                "__pycache__", ".DS_Store", "Ex3.pseudo.c", "Handlers.pseudo.c",
                "turn.json", "ice.json", "lobby.json", "tests"
            )
            srcDir.walkTopDown().onEnter { dir ->
                dir.name !in excludedNames
            }.forEach { f ->
                if (!f.isFile) return@forEach
                if (f.name in excludedNames) return@forEach
                val ext = f.extension.lowercase()
                if (ext in setOf("pyc", "dylib", "dll", "o", "exe", "c", "m", "h", "sh", "bat", "command")) return@forEach
                val rel = f.relativeTo(srcDir).path
                val out = File(dstDir, rel)
                out.parentFile.mkdirs()
                f.copyTo(out, overwrite = true)
            }
        }
        copyPyTree(File(repoRoot, "outputs/Native Source"), File(runtimeDst, "outputs/Native Source"))
        copyPyTree(File(repoRoot, "online"), File(runtimeDst, "online"))

        val workDst = file("src/main/assets/rbo_work")
        workDst.deleteRecursively()
        workDst.mkdirs()
        val workSrc = File(repoRoot, "work")
        workSrc.listFiles()?.forEach { f ->
            if (f.isFile && (f.name.endsWith(".EN.bgra") || f.name.endsWith(".EN.fob"))) {
                f.copyTo(File(workDst, f.name), overwrite = true)
            }
        }
        val portraitsSrc = File(workSrc, "lan60/portraits")
        if (portraitsSrc.isDirectory) {
            portraitsSrc.walkTopDown().filter { it.isFile && it.name != ".DS_Store" }.forEach { f ->
                val rel = f.relativeTo(portraitsSrc).path
                val out = File(workDst, "lan60/portraits/$rel")
                out.parentFile.mkdirs()
                f.copyTo(out, overwrite = true)
            }
        }
    }
}

tasks.named("preBuild") {
    dependsOn(syncGameRuntime)
}
