package com.rbocoop.ex3

import android.app.AlertDialog
import android.content.Intent
import android.graphics.Color
import android.graphics.Typeface
import android.net.Uri
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.text.InputFilter
import android.text.InputType
import android.view.Gravity
import android.view.InputDevice
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.SurfaceHolder
import android.view.SurfaceView
import android.view.View
import android.view.WindowManager
import android.view.inputmethod.EditorInfo
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.RadioButton
import android.widget.RadioGroup
import android.widget.ScrollView
import android.widget.SeekBar
import android.widget.TextView
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import androidx.documentfile.provider.DocumentFile
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import com.github.junrar.Archive
import org.apache.commons.compress.archivers.sevenz.SevenZFile
import org.json.JSONObject
import java.io.File
import java.io.FileInputStream
import java.io.FileOutputStream
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.atomic.AtomicBoolean
import java.util.zip.ZipInputStream
import kotlin.concurrent.thread
import kotlin.math.abs

class MainActivity : AppCompatActivity(), SurfaceHolder.Callback, VirtualPadView.Listener {

    private lateinit var rootContainer: FrameLayout
    private var surfaceView: SurfaceView? = null
    private var virtualPad: VirtualPadView? = null
    private var setupStatusText: TextView? = null
    private var setupProgress: ProgressBar? = null
    private var setupCancelBtn: Button? = null
    private val importCancel = AtomicBoolean(false)

    private val mainHandler = Handler(Looper.getMainLooper())
    private var gameStarted = false
    private var nameDialogShowing = false
    private var wasTypingName = false
    private var updatePromptShown = false
    private var hwKeyMask = 0
    private var hwAxisMask = 0

    private val pickFolderLauncher = registerForActivityResult(
        ActivityResultContracts.OpenDocumentTree()
    ) { uri: Uri? ->
        if (uri != null) {
            importGameFolder(uri)
        }
    }

    private val pickArchiveLauncher = registerForActivityResult(
        ActivityResultContracts.OpenDocument()
    ) { uri: Uri? ->
        if (uri != null) {
            importGameArchiveUri(uri)
        }
    }

    private val uiPollRunnable = object : Runnable {
        override fun run() {
            if (!gameStarted) return
            val pad = virtualPad
            if (pad != null) {
                val fps = NativeBridge.nativeGetFps()
                pad.fpsText = if (fps > 0) "$fps FPS" else ""
                pad.toastText = NativeBridge.nativeGetToast()
            }
            val isTyping = NativeBridge.nativeIsTypingName()
            if (isTyping && !wasTypingName && !nameDialogShowing) {
                showNameEntryDialog()
            }
            wasTypingName = isTyping
            mainHandler.postDelayed(this, 180L)
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        hideSystemBars()

        rootContainer = FrameLayout(this).apply {
            setBackgroundColor(Color.rgb(14, 10, 12))
        }
        setContentView(rootContainer)

        val gameDir = findExistingGameDir()
        if (gameDir != null) {
            startGameExperience(gameDir)
        } else {
            showSetupScreen()
        }
        checkForAppUpdateAsync()
    }

    override fun onResume() {
        super.onResume()
        hideSystemBars()
        NativeBridge.nativeSetAudioMuted(0)
    }

    override fun onPause() {
        super.onPause()
        NativeBridge.nativeSetAudioMuted(1)
    }

    override fun onDestroy() {
        super.onDestroy()
        importCancel.set(true)
        mainHandler.removeCallbacks(uiPollRunnable)
        NativeBridge.nativeRequestClose()
    }

    private fun hideSystemBars() {
        WindowCompat.setDecorFitsSystemWindows(window, false)
        WindowInsetsControllerCompat(window, window.decorView).apply {
            hide(WindowInsetsCompat.Type.systemBars())
            systemBarsBehavior = WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
        }
    }

    private fun hasGameFiles(dir: File): Boolean {
        if (!dir.isDirectory) return false
        val hasExe = File(dir, "RBO_Ex3.exe").isFile || File(dir, "RBO_Ex3J.exe").isFile
        val dataDir = File(dir, "DATA")
        return hasExe && dataDir.isDirectory && (dataDir.listFiles()?.isNotEmpty() == true)
    }

    private fun findExistingGameDir(): File? {
        val candidates = listOfNotNull(
            File(filesDir, "Game"),
            getExternalFilesDir(null)?.let { File(it, "Game") }
        )
        return candidates.firstOrNull { hasGameFiles(it) }
    }

    private fun showSetupScreen(errorMsg: String? = null) {
        rootContainer.removeAllViews()
        val panel = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            setPadding(48, 28, 48, 28)
        }

        val title = TextView(this).apply {
            text = "Ragnarok Battle Offline EX3"
            textSize = 25f
            setTypeface(Typeface.SERIF, Typeface.BOLD)
            setTextColor(Color.rgb(255, 214, 128))
            gravity = Gravity.CENTER
        }
        val subtitle = TextView(this).apply {
            text = "Import your original RBO_Ex3.exe + DATA/ folder from a direct .zip / .7z URL, local archive, or folder."
            textSize = 14f
            setTextColor(Color.rgb(232, 220, 198))
            gravity = Gravity.CENTER
            setPadding(0, 10, 0, 22)
        }

        val btnRow = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER
        }
        val urlBtn = Button(this).apply {
            text = "Download from URL"
            setBackgroundColor(Color.rgb(236, 184, 88))
            setTextColor(Color.rgb(24, 16, 10))
            setTypeface(null, Typeface.BOLD)
            setPadding(28, 20, 28, 20)
            setOnClickListener { showUrlDownloadDialog() }
        }
        val sp1 = View(this).apply { layoutParams = LinearLayout.LayoutParams(18, 1) }
        val archBtn = Button(this).apply {
            text = "Import .zip / .7z"
            setBackgroundColor(Color.rgb(66, 48, 44))
            setTextColor(Color.rgb(255, 228, 172))
            setPadding(28, 20, 28, 20)
            setOnClickListener { pickArchiveLauncher.launch(arrayOf("*/*")) }
        }
        val sp2 = View(this).apply { layoutParams = LinearLayout.LayoutParams(18, 1) }
        val folderBtn = Button(this).apply {
            text = "Select RBO Folder"
            setBackgroundColor(Color.rgb(66, 48, 44))
            setTextColor(Color.rgb(255, 228, 172))
            setPadding(28, 20, 28, 20)
            setOnClickListener { pickFolderLauncher.launch(null) }
        }
        btnRow.addView(urlBtn)
        btnRow.addView(sp1)
        btnRow.addView(archBtn)
        btnRow.addView(sp2)
        btnRow.addView(folderBtn)

        val progress = ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal).apply {
            max = 100
            isIndeterminate = true
            visibility = View.GONE
            layoutParams = LinearLayout.LayoutParams(560, 26).apply { topMargin = 20 }
        }
        val cancelBtn = Button(this).apply {
            text = "Cancel"
            visibility = View.GONE
            setBackgroundColor(Color.rgb(90, 36, 36))
            setTextColor(Color.WHITE)
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT
            ).apply { topMargin = 10 }
            setOnClickListener {
                importCancel.set(true)
                setupStatusText?.text = "Cancelling..."
            }
        }
        val status = TextView(this).apply {
            text = errorMsg ?: "Tip: You can also copy RBO_Ex3.exe + DATA/ to Android/data/com.rbocoop.ex3/files/Game/ via USB."
            textSize = 13f
            setTextColor(if (errorMsg != null) Color.rgb(255, 132, 118) else Color.rgb(178, 168, 152))
            gravity = Gravity.CENTER
            setPadding(0, 14, 0, 0)
        }
        setupProgress = progress
        setupCancelBtn = cancelBtn
        setupStatusText = status

        panel.addView(title)
        panel.addView(subtitle)
        panel.addView(btnRow)
        panel.addView(progress)
        panel.addView(status)
        panel.addView(cancelBtn)
        rootContainer.addView(panel, FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT
        ))
    }

    private fun showUrlDownloadDialog() {
        val input = EditText(this).apply {
            hint = "https://.../your-rbo-backup.7z or .zip"
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI
            isSingleLine = true
        }
        AlertDialog.Builder(this)
            .setTitle("Download Game Archive from URL")
            .setMessage("Paste a direct link to your .zip or .7z game backup (RBO_Ex3.exe + DATA/).")
            .setView(input)
            .setPositiveButton("Download") { _, _ ->
                val url = input.text.toString().trim()
                hideSystemBars()
                if (url.isNotEmpty()) downloadAndInstallUrl(url)
            }
            .setNegativeButton("Cancel") { _, _ -> hideSystemBars() }
            .show()
    }

    private fun setBusyProgress(msg: String, pct: Int?) {
        mainHandler.post {
            setupStatusText?.setTextColor(Color.rgb(232, 220, 198))
            setupStatusText?.text = msg
            setupProgress?.visibility = View.VISIBLE
            setupCancelBtn?.visibility = View.VISIBLE
            if (pct == null) {
                setupProgress?.isIndeterminate = true
            } else {
                setupProgress?.isIndeterminate = false
                setupProgress?.progress = pct.coerceIn(0, 100)
            }
        }
    }

    private fun setImportError(msg: String) {
        mainHandler.post {
            setupProgress?.visibility = View.GONE
            setupCancelBtn?.visibility = View.GONE
            setupStatusText?.setTextColor(Color.rgb(255, 132, 118))
            setupStatusText?.text = msg
        }
    }

    private fun currentAppVersion(): String {
        return try {
            assets.open("rbo_runtime/VERSION").bufferedReader().use { it.readText().trim() }
        } catch (_: Exception) {
            try {
                @Suppress("DEPRECATION")
                packageManager.getPackageInfo(packageName, 0).versionName ?: "0.0.0"
            } catch (_: Exception) {
                "0.0.0"
            }
        }
    }

    private fun isNewerVersion(remote: String, local: String): Boolean {
        val r = remote.trim().removePrefix("v").split(".").map { it.toIntOrNull() ?: 0 }
        val l = local.trim().removePrefix("v").split(".").map { it.toIntOrNull() ?: 0 }
        val n = maxOf(r.size, l.size)
        for (i in 0 until n) {
            val rv = r.getOrElse(i) { 0 }
            val lv = l.getOrElse(i) { 0 }
            if (rv != lv) return rv > lv
        }
        return false
    }

    private fun checkForAppUpdateAsync() {
        val manifestUrl = "https://github.com/rbo-coop/rbo-ex3-releases/releases/latest/download/manifest.json"
        thread(name = "RBOUpdateCheck", isDaemon = true) {
            try {
                val localVer = currentAppVersion()
                val conn = openConnectionFollowingRedirects(manifestUrl, timeoutMs = 8000)
                val body = try {
                    conn.inputStream.bufferedReader().use { it.readText() }
                } finally {
                    conn.disconnect()
                }
                val root = JSONObject(body)
                val remoteVer = root.optString("version", "").trim()
                val androidObj = root.optJSONObject("platforms")?.optJSONObject("android") ?: return@thread
                val apkUrl = androidObj.optString("url", "").trim()
                if (remoteVer.isEmpty() || apkUrl.isEmpty() || !isNewerVersion(remoteVer, localVer)) {
                    File(cacheDir, "updates").deleteRecursively()
                    return@thread
                }
                val notes = root.optString("notes", "").trim()
                mainHandler.post {
                    if (isFinishing || isDestroyed || updatePromptShown) return@post
                    updatePromptShown = true
                    showUpdateAvailableDialog(localVer, remoteVer, notes, apkUrl)
                }
            } catch (_: Exception) {
                // Offline or network error — fail silently without interrupting gameplay
            }
        }
    }

    private fun showUpdateAvailableDialog(
        localVer: String,
        remoteVer: String,
        notes: String,
        apkUrl: String
    ) {
        val sb = StringBuilder()
        sb.append("A new version of RBO EX3 is available.\n\n")
        sb.append("Current: v$localVer\nLatest: v$remoteVer\n\n")
        sb.append("Download the update in your browser and install it over the app — your game files and saves will be preserved.")
        if (notes.isNotEmpty()) {
            sb.append("\n\n").append(notes.take(400))
        }
        AlertDialog.Builder(this)
            .setTitle("Update Available (v$remoteVer)")
            .setMessage(sb.toString())
            .setPositiveButton("Download Update") { _, _ ->
                try {
                    startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(apkUrl)))
                } catch (_: Exception) {
                }
            }
            .setNegativeButton("Later", null)
            .show()
    }

    private fun openConnectionFollowingRedirects(rawUrl: String, timeoutMs: Int = 30000): HttpURLConnection {
        var cur = rawUrl
        repeat(8) {
            val conn = (URL(cur).openConnection() as HttpURLConnection).apply {
                instanceFollowRedirects = false
                connectTimeout = timeoutMs
                readTimeout = maxOf(timeoutMs, 45000)
                setRequestProperty("User-Agent", "RBO-EX3-Android/1.0")
            }
            val code = conn.responseCode
            if (code in 300..399) {
                val loc = conn.getHeaderField("Location") ?: throw IllegalStateException("Redirect missing Location header")
                conn.disconnect()
                cur = URL(URL(cur), loc).toString()
            } else if (code in 200..299) {
                return conn
            } else {
                conn.disconnect()
                throw IllegalStateException("HTTP $code downloading archive")
            }
        }
        throw IllegalStateException("Too many redirects")
    }

    private fun downloadAndInstallUrl(url: String) {
        if (!url.startsWith("http://") && !url.startsWith("https://")) {
            setImportError("Please enter a valid http:// or https:// URL.")
            return
        }
        importCancel.set(false)
        setBusyProgress("Connecting...", null)
        thread(name = "RBOUrlDownload") {
            val dlFile = File(filesDir, "game_download.tmp")
            try {
                dlFile.delete()
                val conn = openConnectionFollowingRedirects(url)
                try {
                    val total = conn.contentLengthLong
                    var done = 0L
                    val buf = ByteArray(131072)
                    var lastUi = 0L
                    conn.inputStream.use { input ->
                        FileOutputStream(dlFile).use { fos ->
                            while (true) {
                                if (importCancel.get()) throw IllegalStateException("Download cancelled.")
                                val n = input.read(buf)
                                if (n <= 0) break
                                fos.write(buf, 0, n)
                                done += n
                                val now = System.currentTimeMillis()
                                if (now - lastUi >= 200L) {
                                    lastUi = now
                                    val mb = done / (1024.0 * 1024.0)
                                    if (total > 0) {
                                        val totMb = total / (1024.0 * 1024.0)
                                        val pct = ((done * 100L) / total).toInt()
                                        setBusyProgress(String.format("Downloading... %.1f / %.1f MB (%d%%)", mb, totMb, pct), pct)
                                    } else {
                                        setBusyProgress(String.format("Downloading... %.1f MB", mb), null)
                                    }
                                }
                            }
                        }
                    }
                } finally {
                    conn.disconnect()
                }
                extractArchiveFileAndLaunch(dlFile, deleteArchiveAfterExtract = true)
            } catch (e: Exception) {
                setImportError("Download failed: ${e.message}")
            } finally {
                dlFile.delete()
            }
        }
    }

    private fun importGameArchiveUri(archiveUri: Uri) {
        importCancel.set(false)
        setBusyProgress("Copying selected archive...", null)
        thread(name = "RBOArchiveImport") {
            val tmpArchive = File(filesDir, "game_import.tmp")
            try {
                tmpArchive.delete()
                contentResolver.openInputStream(archiveUri)?.use { input ->
                    FileOutputStream(tmpArchive).use { fos ->
                        val buf = ByteArray(131072)
                        var done = 0L
                        var lastUi = 0L
                        while (true) {
                            if (importCancel.get()) throw IllegalStateException("Import cancelled.")
                            val n = input.read(buf)
                            if (n <= 0) break
                            fos.write(buf, 0, n)
                            done += n
                            val now = System.currentTimeMillis()
                            if (now - lastUi >= 250L) {
                                lastUi = now
                                setBusyProgress(String.format("Staging archive... %.1f MB", done / (1024.0 * 1024.0)), null)
                            }
                        }
                    }
                } ?: throw IllegalStateException("Could not read selected file")
                extractArchiveFileAndLaunch(tmpArchive, deleteArchiveAfterExtract = true)
            } catch (e: Exception) {
                setImportError("Import failed: ${e.message}")
            } finally {
                tmpArchive.delete()
            }
        }
    }

    private fun detectArchiveKind(file: File): String {
        val hdr = ByteArray(6)
        val n = FileInputStream(file).use { it.read(hdr) }
        if (n >= 6 && hdr[0] == 0x37.toByte() && hdr[1] == 0x7a.toByte() &&
            hdr[2] == 0xbc.toByte() && hdr[3] == 0xaf.toByte() &&
            hdr[4] == 0x27.toByte() && hdr[5] == 0x1c.toByte()
        ) return "7z"
        if (n >= 2 && hdr[0] == 0x50.toByte() && hdr[1] == 0x4b.toByte()) return "zip"
        throw IllegalStateException("File is not a valid .zip or .7z archive")
    }

    private inner class UnpackCallbacks {
        @Suppress("unused")
        fun onProgress(msg: String, pct: Int) {
            setBusyProgress(msg, if (pct < 0) null else pct)
        }

        @Suppress("unused")
        fun isCancelled(): Boolean = importCancel.get()

        @Suppress("unused")
        fun extractRar(rarPath: String, outDir: String) {
            val dst = File(outDir)
            dst.mkdirs()
            Archive(File(rarPath)).use { arc ->
                var fh = arc.nextFileHeader()
                while (fh != null) {
                    val rawName = fh.fileName ?: ""
                    val cleanName = rawName.replace('\\', '/').trimStart('/')
                    if (cleanName.isNotEmpty() && !cleanName.contains("..")) {
                        val outFile = File(dst, cleanName)
                        if (fh.isDirectory) {
                            outFile.mkdirs()
                        } else {
                            outFile.parentFile?.mkdirs()
                            FileOutputStream(outFile).use { fos ->
                                arc.extractFile(fh, fos)
                            }
                        }
                    }
                    fh = arc.nextFileHeader()
                }
            }
        }
    }

    private fun unpackInstallersIntoGame(srcDir: File, dstDir: File) {
        setBusyProgress("Preparing installer unpacker...", null)
        val (runtimeDir, _) = ensureRuntimeExtracted()
        if (!Python.isStarted()) {
            Python.start(AndroidPlatform(this))
        }
        val py = Python.getInstance()
        val boot = py.getModule("android_boot")
        val res = boot.callAttr(
            "unpack_installers",
            runtimeDir.absolutePath,
            srcDir.absolutePath,
            dstDir.absolutePath,
            UnpackCallbacks()
        ).toString()
        if (res.startsWith("ERR:")) {
            throw IllegalStateException(res.removePrefix("ERR:"))
        }
    }

    private fun extractArchiveFileAndLaunch(archiveFile: File, deleteArchiveAfterExtract: Boolean = false) {
        val kind = detectArchiveKind(archiveFile)
        val tmpDir = File(filesDir, "GameExtractTmp")
        tmpDir.deleteRecursively()
        tmpDir.mkdirs()
        try {
            val buf = ByteArray(131072)
            if (kind == "7z") {
                setBusyProgress("Extracting .7z archive...", null)
                SevenZFile.Builder().setFile(archiveFile).get().use { sz ->
                    val totalBytes = sz.entries.sumOf { if (it.isDirectory) 0L else it.size.coerceAtLeast(0L) }
                    var doneBytes = 0L
                    var lastUi: Long
                    var entry = sz.nextEntry
                    while (entry != null) {
                        if (importCancel.get()) throw IllegalStateException("Extraction cancelled.")
                        val cleanName = entry.name.replace('\\', '/').trimStart('/')
                        if (!cleanName.contains("..") && cleanName.isNotEmpty()) {
                            val outFile = File(tmpDir, cleanName)
                            if (entry.isDirectory) {
                                outFile.mkdirs()
                            } else {
                                outFile.parentFile?.mkdirs()
                                val entrySize = entry.size.coerceAtLeast(0L)
                                var entryDone = 0L
                                val initPct = if (totalBytes > 0) ((doneBytes * 100L) / totalBytes).toInt().coerceIn(0, 99) else null
                                setBusyProgress("Extracting ${outFile.name}...", initPct)
                                lastUi = System.currentTimeMillis()
                                FileOutputStream(outFile).use { fos ->
                                    while (true) {
                                        if (importCancel.get()) throw IllegalStateException("Extraction cancelled.")
                                        val n = sz.read(buf)
                                        if (n <= 0) break
                                        fos.write(buf, 0, n)
                                        entryDone += n
                                        doneBytes += n
                                        val now = System.currentTimeMillis()
                                        if (now - lastUi >= 250L) {
                                            lastUi = now
                                            val pct = if (totalBytes > 0) ((doneBytes * 100L) / totalBytes).toInt().coerceIn(0, 99) else null
                                            val msg = if (entrySize >= 4L * 1024L * 1024L) {
                                                String.format(
                                                    "Extracting %s (%.0f / %.0f MB)...",
                                                    outFile.name,
                                                    entryDone / (1024.0 * 1024.0),
                                                    entrySize / (1024.0 * 1024.0)
                                                )
                                            } else {
                                                "Extracting ${outFile.name}..."
                                            }
                                            setBusyProgress(msg, pct)
                                        }
                                    }
                                }
                            }
                        }
                        entry = sz.nextEntry
                    }
                }
            } else {
                setBusyProgress("Extracting .zip archive...", null)
                ZipInputStream(FileInputStream(archiveFile)).use { zis ->
                    var entry = zis.nextEntry
                    while (entry != null) {
                        if (importCancel.get()) throw IllegalStateException("Extraction cancelled.")
                        val cleanName = entry.name.replace('\\', '/').trimStart('/')
                        if (!cleanName.contains("..") && cleanName.isNotEmpty()) {
                            val outFile = File(tmpDir, cleanName)
                            if (entry.isDirectory) {
                                outFile.mkdirs()
                            } else {
                                outFile.parentFile?.mkdirs()
                                setBusyProgress("Extracting ${outFile.name}...", null)
                                FileOutputStream(outFile).use { fos ->
                                    while (true) {
                                        if (importCancel.get()) throw IllegalStateException("Extraction cancelled.")
                                        val n = zis.read(buf)
                                        if (n <= 0) break
                                        fos.write(buf, 0, n)
                                    }
                                }
                            }
                        }
                        entry = zis.nextEntry
                    }
                }
            }

            // Free the downloaded/staged archive immediately before unpacking installers to save space.
            if (deleteArchiveAfterExtract) {
                archiveFile.delete()
            }

            val dstDir = File(filesDir, "Game")
            dstDir.deleteRecursively()
            dstDir.mkdirs()

            val found = findGameRootFile(tmpDir, 0)
            if (found != null) {
                // Move files cleanly into filesDir/Game (fast rename on same filesystem)
                found.listFiles()?.forEach { child ->
                    val targetName = when {
                        child.name.equals("RBO_Ex3.exe", true) -> "RBO_Ex3.exe"
                        child.name.equals("RBO_Ex3J.exe", true) -> "RBO_Ex3J.exe"
                        child.name.equals("DATA", true) -> "DATA"
                        else -> child.name
                    }
                    val dst = File(dstDir, targetName)
                    if (!child.renameTo(dst)) {
                        child.copyRecursively(dst, overwrite = true)
                    }
                }
            } else {
                // Handle archives containing original Clickteam/Inno RBO + Ex1-3 installers
                unpackInstallersIntoGame(tmpDir, dstDir)
            }

            if (!hasGameFiles(dstDir)) {
                throw IllegalStateException("Extracted game files are incomplete")
            }
            mainHandler.post { startGameExperience(dstDir) }
        } finally {
            tmpDir.deleteRecursively()
        }
    }

    private fun importGameFolder(treeUri: Uri) {
        try {
            contentResolver.takePersistableUriPermission(treeUri, Intent.FLAG_GRANT_READ_URI_PERMISSION)
        } catch (_: Exception) {}
        importCancel.set(false)
        setBusyProgress("Scanning selected folder...", null)
        thread(name = "RBOImport") {
            try {
                val rootDoc = DocumentFile.fromTreeUri(this, treeUri)
                    ?: throw IllegalStateException("Could not open selected folder")
                val gameDoc = findGameRootDoc(rootDoc, 0)
                    ?: throw IllegalStateException("Could not find RBO_Ex3.exe (or RBO_Ex3J.exe) + DATA/ inside selected folder")

                val dstDir = File(filesDir, "Game")
                dstDir.mkdirs()
                copyDocTree(gameDoc, dstDir) { msg ->
                    setBusyProgress(msg, null)
                }
                if (!hasGameFiles(dstDir)) {
                    throw IllegalStateException("Imported files are incomplete (missing RBO_Ex3.exe or DATA/)")
                }
                mainHandler.post { startGameExperience(dstDir) }
            } catch (e: Exception) {
                setImportError("Import failed: ${e.message}")
            }
        }
    }

    private fun findGameRootDoc(doc: DocumentFile, depth: Int): DocumentFile? {
        if (depth > 3 || !doc.isDirectory) return null
        val children = doc.listFiles()
        val hasExe = children.any { it.isFile && (it.name.equals("RBO_Ex3.exe", true) || it.name.equals("RBO_Ex3J.exe", true)) }
        val hasData = children.any { it.isDirectory && it.name.equals("DATA", true) }
        if (hasExe && hasData) return doc
        for (c in children) {
            if (c.isDirectory) {
                val found = findGameRootDoc(c, depth + 1)
                if (found != null) return found
            }
        }
        return null
    }

    private fun copyDocTree(src: DocumentFile, dst: File, onProgress: (String) -> Unit) {
        dst.mkdirs()
        for (child in src.listFiles()) {
            if (importCancel.get()) throw IllegalStateException("Import cancelled.")
            val name = child.name ?: continue
            if (child.isDirectory) {
                val targetName = if (name.equals("DATA", true)) "DATA" else name
                copyDocTree(child, File(dst, targetName), onProgress)
            } else if (child.isFile) {
                val targetName = when {
                    name.equals("RBO_Ex3.exe", true) -> "RBO_Ex3.exe"
                    name.equals("RBO_Ex3J.exe", true) -> "RBO_Ex3J.exe"
                    else -> name
                }
                onProgress("Importing $targetName...")
                val outFile = File(dst, targetName)
                contentResolver.openInputStream(child.uri)?.use { input ->
                    FileOutputStream(outFile).use { output -> input.copyTo(output, 65536) }
                }
            }
        }
    }

    private fun findGameRootFile(dir: File, depth: Int): File? {
        if (depth > 4 || !dir.isDirectory) return null
        val entries = dir.listFiles() ?: return null
        val hasExe = entries.any { it.isFile && (it.name.equals("RBO_Ex3.exe", true) || it.name.equals("RBO_Ex3J.exe", true)) }
        val hasData = entries.any { it.isDirectory && it.name.equals("DATA", true) }
        if (hasExe && hasData) return dir
        entries.forEach { c ->
            if (c.isDirectory) {
                val f = findGameRootFile(c, depth + 1)
                if (f != null) return f
            }
        }
        return null
    }

    private fun extractAssetDir(assetPath: String, dstDir: File) {
        val list = assets.list(assetPath) ?: return
        if (list.isEmpty()) {
            dstDir.parentFile?.mkdirs()
            assets.open(assetPath).use { input ->
                FileOutputStream(dstDir).use { output -> input.copyTo(output, 32768) }
            }
        } else {
            dstDir.mkdirs()
            for (child in list) {
                extractAssetDir("$assetPath/$child", File(dstDir, child))
            }
        }
    }

    private fun ensureRuntimeExtracted(): Pair<File, File> {
        val runtimeDir = File(filesDir, "runtime")
        val workDir = File(filesDir, "work")
        val stamp = File(runtimeDir, ".extracted_version")
        val apkVer = assets.open("rbo_runtime/VERSION").bufferedReader().use { it.readText().trim() }
        if (!stamp.isFile || stamp.readText().trim() != apkVer) {
            runtimeDir.deleteRecursively()
            extractAssetDir("rbo_runtime", runtimeDir)
            workDir.mkdirs()
            extractAssetDir("rbo_work", workDir)
            stamp.writeText(apkVer)
        }
        return runtimeDir to workDir
    }

    private fun startGameExperience(gameDir: File) {
        if (gameStarted) return
        gameStarted = true
        rootContainer.removeAllViews()

        val sv = SurfaceView(this).apply {
            holder.addCallback(this@MainActivity)
        }
        val dispPrefs = getSharedPreferences("rbo_pad_prefs", MODE_PRIVATE)
        val savedQuality = dispPrefs.getInt("display_quality", 2)
        val savedFill = dispPrefs.getInt("display_fill", 0)
        NativeBridge.nativeSetQuality(savedQuality)
        NativeBridge.nativeSetFillMode(savedFill)

        val pad = VirtualPadView(this).apply {
            listener = this@MainActivity
            fillLabel = if (savedFill != 0) "FILL" else "4:3"
            qualityLabel = if (savedQuality == 2) "HD" else "SD"
        }
        surfaceView = sv
        virtualPad = pad

        rootContainer.addView(sv, FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT, Gravity.CENTER
        ))
        rootContainer.addView(pad, FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT
        ))
        rootContainer.post { updateSurfaceAspect() }

        NativeBridge.nativeResetClose()
        mainHandler.postDelayed(uiPollRunnable, 200L)

        thread(name = "RBOEX3Python", isDaemon = true) {
            try {
                val (runtimeDir, workDir) = ensureRuntimeExtracted()
                if (!Python.isStarted()) {
                    Python.start(AndroidPlatform(this))
                }
                val py = Python.getInstance()
                val boot = py.getModule("android_boot")
                val res = boot.callAttr(
                    "launch",
                    runtimeDir.absolutePath,
                    gameDir.absolutePath,
                    workDir.absolutePath,
                    applicationInfo.nativeLibraryDir
                ).toString()
                if (res.startsWith("ERR:")) {
                    mainHandler.post {
                        gameStarted = false
                        showSetupScreen("Runtime error:\n${res.removePrefix("ERR:").take(500)}")
                    }
                } else {
                    mainHandler.post { finish() }
                }
            } catch (e: Exception) {
                mainHandler.post {
                    gameStarted = false
                    showSetupScreen("Launch error: ${e.message}")
                }
            }
        }
    }

    private fun showNameEntryDialog() {
        nameDialogShowing = true
        virtualPad?.clearInputs()
        val input = EditText(this).apply {
            hint = "Enter name (up to 7 letters)"
            filters = arrayOf(InputFilter.LengthFilter(7))
            isSingleLine = true
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
            imeOptions = EditorInfo.IME_FLAG_NO_EXTRACT_UI or EditorInfo.IME_ACTION_DONE
        }
        fun submitName() {
            val text = input.text.toString().trim().ifEmpty { "HERO" }
            for (ch in text) {
                val code = ch.code
                if (code in 32..126) NativeBridge.nativePushNameChar(code)
            }
            NativeBridge.nativePushNameChar(13)
            nameDialogShowing = false
            hideSystemBars()
        }
        val dlg = AlertDialog.Builder(this)
            .setTitle("Character Name")
            .setView(input)
            .setCancelable(false)
            .setPositiveButton("OK") { _, _ -> submitName() }
            .setNegativeButton("Cancel") { _, _ ->
                NativeBridge.nativePushNameChar(27)
                nameDialogShowing = false
                hideSystemBars()
            }
            .create()
        input.setOnEditorActionListener { _, actionId, _ ->
            if (actionId == EditorInfo.IME_ACTION_DONE) {
                dlg.dismiss()
                submitName()
                true
            } else false
        }
        dlg.window?.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_STATE_VISIBLE)
        dlg.show()
        input.requestFocus()
    }

    override fun surfaceCreated(holder: SurfaceHolder) {
        NativeBridge.nativeSetSurface(holder.surface)
    }

    override fun surfaceChanged(holder: SurfaceHolder, format: Int, width: Int, height: Int) {
        NativeBridge.nativeSetSurface(holder.surface)
    }

    override fun surfaceDestroyed(holder: SurfaceHolder) {
        NativeBridge.nativeClearSurface()
    }

    private fun updateSurfaceAspect() {
        val sv = surfaceView ?: return
        val cw = rootContainer.width
        val ch = rootContainer.height
        if (cw <= 0 || ch <= 0) return
        val fill = NativeBridge.nativeGetFillMode() != 0
        val lp = (sv.layoutParams as? FrameLayout.LayoutParams) ?: FrameLayout.LayoutParams(cw, ch, Gravity.CENTER)
        if (fill) {
            lp.width = FrameLayout.LayoutParams.MATCH_PARENT
            lp.height = FrameLayout.LayoutParams.MATCH_PARENT
        } else {
            if (cw.toLong() * 3L > ch.toLong() * 4L) {
                lp.height = ch
                lp.width = (ch * 4) / 3
            } else {
                lp.width = cw
                lp.height = (cw * 3) / 4
            }
        }
        lp.gravity = Gravity.CENTER
        sv.layoutParams = lp
    }

    override fun onToggleFill() {
        val next = if (NativeBridge.nativeGetFillMode() == 0) 1 else 0
        NativeBridge.nativeSetFillMode(next)
        getSharedPreferences("rbo_pad_prefs", MODE_PRIVATE).edit().putInt("display_fill", next).apply()
        virtualPad?.fillLabel = if (next != 0) "FILL" else "4:3"
        updateSurfaceAspect()
    }

    override fun onToggleQuality() {
        val next = if (NativeBridge.nativeGetQuality() == 2) 1 else 2
        NativeBridge.nativeSetQuality(next)
        getSharedPreferences("rbo_pad_prefs", MODE_PRIVATE).edit().putInt("display_quality", next).apply()
        virtualPad?.qualityLabel = if (next == 2) "HD" else "SD"
    }

    override fun onOpenPadSettings() {
        val pad = virtualPad ?: return
        val density = resources.displayMetrics.density
        fun dp(v: Int) = (v * density).toInt()

        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(20), dp(14), dp(20), dp(8))
        }

        // 1. Movement Pad Type selector
        root.addView(TextView(this).apply {
            text = "Movement Pad Type"
            textSize = 14f
            setTypeface(null, Typeface.BOLD)
            setPadding(0, 0, 0, dp(4))
        })
        val typeGroup = RadioGroup(this).apply {
            orientation = RadioGroup.HORIZONTAL
        }
        val typeRadios = VirtualPadView.MovePadType.entries.map { mt ->
            RadioButton(this).apply {
                id = View.generateViewId()
                text = mt.label
                textSize = 13f
                tag = mt
                setPadding(dp(2), 0, dp(12), 0)
            }.also { typeGroup.addView(it) }
        }
        typeRadios.firstOrNull { it.tag == pad.moveType }?.let { typeGroup.check(it.id) }
        typeGroup.setOnCheckedChangeListener { _, checkedId ->
            val chosen = typeRadios.firstOrNull { it.id == checkedId }?.tag as? VirtualPadView.MovePadType
            if (chosen != null) {
                pad.moveType = chosen
                pad.refreshLayoutAndSave()
            }
        }
        root.addView(typeGroup)

        fun addSlider(
            label: String,
            minPct: Int,
            maxPct: Int,
            currentPct: Int,
            onChange: (Int) -> Unit
        ) {
            val tv = TextView(this).apply {
                text = "$label: $currentPct%"
                textSize = 13f
                setPadding(0, dp(10), 0, dp(2))
            }
            val sb = SeekBar(this).apply {
                max = maxPct - minPct
                progress = (currentPct - minPct).coerceIn(0, max)
                setOnSeekBarChangeListener(object : SeekBar.OnSeekBarChangeListener {
                    override fun onProgressChanged(seekBar: SeekBar?, p: Int, fromUser: Boolean) {
                        val v = minPct + p
                        tv.text = "$label: $v%"
                        if (fromUser) onChange(v)
                    }
                    override fun onStartTrackingTouch(seekBar: SeekBar?) {}
                    override fun onStopTrackingTouch(seekBar: SeekBar?) {}
                })
            }
            root.addView(tv)
            root.addView(sb)
        }

        addSlider("Movement Pad Size", 60, 160, (pad.dpadScale * 100f).toInt()) { v ->
            pad.dpadScale = v / 100f
            pad.refreshLayoutAndSave()
        }
        addSlider("Movement Deadzone", 5, 35, (pad.deadzone * 100f).toInt()) { v ->
            pad.deadzone = v / 100f
            pad.refreshLayoutAndSave()
        }
        addSlider("Action Button Size", 60, 160, (pad.btnScale * 100f).toInt()) { v ->
            pad.btnScale = v / 100f
            pad.refreshLayoutAndSave()
        }
        addSlider("Button Spacing (resets drag layout)", 80, 160, (pad.btnSpacing * 100f).toInt()) { v ->
            pad.btnSpacing = v / 100f
            pad.applySpacingToCluster()
        }
        addSlider("Control Opacity", 20, 100, (pad.opacity * 100f).toInt()) { v ->
            pad.opacity = v / 100f
            pad.refreshLayoutAndSave()
        }

        val skillCheck = CheckBox(this).apply {
            text = "Show S / D / F Skill Shortcut Buttons"
            textSize = 13f
            isChecked = pad.showSkillRow
            setPadding(0, dp(10), 0, dp(4))
            setOnCheckedChangeListener { _, checked ->
                pad.showSkillRow = checked
                pad.refreshLayoutAndSave()
            }
        }
        root.addView(skillCheck)

        val dashCheck = CheckBox(this).apply {
            text = "Show 2× Dash / Double-Move Button (→→ / ↓↓ / ↑↑)"
            textSize = 13f
            isChecked = pad.showDashBtn
            setPadding(0, dp(4), 0, dp(4))
            setOnCheckedChangeListener { _, checked ->
                pad.showDashBtn = checked
                pad.refreshLayoutAndSave()
            }
        }
        root.addView(dashCheck)

        val edgeRunCheck = CheckBox(this).apply {
            text = "Stick Outer-Edge Auto-Run (push stick fully left/right to sprint)"
            textSize = 13f
            isChecked = pad.edgeAutoRun
            setPadding(0, dp(4), 0, dp(4))
            setOnCheckedChangeListener { _, checked ->
                pad.edgeAutoRun = checked
                pad.refreshLayoutAndSave()
            }
        }
        root.addView(edgeRunCheck)

        val scroll = ScrollView(this).apply { addView(root) }
        AlertDialog.Builder(this)
            .setTitle("Touch Controls Settings")
            .setView(scroll)
            .setPositiveButton("Done") { _, _ ->
                hideSystemBars()
            }
            .setNeutralButton("Reset Defaults") { _, _ ->
                pad.resetDefaults()
                hideSystemBars()
            }
            .show()
    }

    // ---- Hardware Bluetooth / USB / Backbone Gamepad & Keyboard Support ----
    private fun keyCodeToBit(keyCode: Int): Int = when (keyCode) {
        KeyEvent.KEYCODE_DPAD_RIGHT, KeyEvent.KEYCODE_D -> 1
        KeyEvent.KEYCODE_DPAD_LEFT, KeyEvent.KEYCODE_A -> 2
        KeyEvent.KEYCODE_DPAD_UP, KeyEvent.KEYCODE_W -> 4
        KeyEvent.KEYCODE_DPAD_DOWN, KeyEvent.KEYCODE_S -> 8
        KeyEvent.KEYCODE_BUTTON_A, KeyEvent.KEYCODE_Z, KeyEvent.KEYCODE_ENTER, KeyEvent.KEYCODE_DPAD_CENTER -> 16
        KeyEvent.KEYCODE_BUTTON_B, KeyEvent.KEYCODE_X -> 32
        KeyEvent.KEYCODE_BUTTON_X, KeyEvent.KEYCODE_C -> 64
        KeyEvent.KEYCODE_BUTTON_Y, KeyEvent.KEYCODE_V -> 128
        KeyEvent.KEYCODE_BUTTON_START -> 256
        KeyEvent.KEYCODE_BUTTON_L1 -> 512
        KeyEvent.KEYCODE_BUTTON_R1 -> 1024
        KeyEvent.KEYCODE_BUTTON_R2, KeyEvent.KEYCODE_BUTTON_L2 -> 2048
        KeyEvent.KEYCODE_BUTTON_SELECT, KeyEvent.KEYCODE_ESCAPE -> 0x10000
        else -> 0
    }

    override fun dispatchKeyEvent(event: KeyEvent): Boolean {
        if (!gameStarted || nameDialogShowing) return super.dispatchKeyEvent(event)
        val bit = keyCodeToBit(event.keyCode)
        if (bit != 0) {
            val isGamepad = (event.source and InputDevice.SOURCE_GAMEPAD) == InputDevice.SOURCE_GAMEPAD ||
                (event.source and InputDevice.SOURCE_JOYSTICK) == InputDevice.SOURCE_JOYSTICK
            if (isGamepad && virtualPad?.padVisible == true) {
                virtualPad?.padVisible = false
            }
            if (event.action == KeyEvent.ACTION_DOWN) {
                hwKeyMask = hwKeyMask or bit
            } else if (event.action == KeyEvent.ACTION_UP) {
                hwKeyMask = hwKeyMask and bit.inv()
            }
            NativeBridge.nativeSetGamepadMask(hwKeyMask or hwAxisMask)
            return true
        }
        return super.dispatchKeyEvent(event)
    }

    override fun dispatchGenericMotionEvent(event: MotionEvent): Boolean {
        if (!gameStarted || nameDialogShowing) return super.dispatchGenericMotionEvent(event)
        if ((event.source and InputDevice.SOURCE_JOYSTICK) == InputDevice.SOURCE_JOYSTICK &&
            event.action == MotionEvent.ACTION_MOVE
        ) {
            val lx = event.getAxisValue(MotionEvent.AXIS_X)
            val ly = event.getAxisValue(MotionEvent.AXIS_Y)
            val hx = event.getAxisValue(MotionEvent.AXIS_HAT_X)
            val hy = event.getAxisValue(MotionEvent.AXIS_HAT_Y)
            val x = if (abs(hx) > 0.35f) hx else lx
            val y = if (abs(hy) > 0.35f) hy else ly
            var m = 0
            if (x > 0.35f) m = m or 1
            else if (x < -0.35f) m = m or 2
            if (y < -0.35f) m = m or 4
            else if (y > 0.35f) m = m or 8
            if (m != 0 && virtualPad?.padVisible == true) {
                virtualPad?.padVisible = false
            }
            hwAxisMask = m
            NativeBridge.nativeSetGamepadMask(hwKeyMask or hwAxisMask)
            return true
        }
        return super.dispatchGenericMotionEvent(event)
    }
}
