package com.ulil.terclipper

import android.Manifest
import android.app.Activity
import android.app.AlertDialog
import android.content.BroadcastReceiver
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.graphics.BitmapFactory
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.text.Editable
import android.text.InputType
import android.text.TextWatcher
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.ScrollView
import android.widget.Switch
import android.widget.TextView
import android.widget.Toast
import androidx.core.content.ContextCompat
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import kotlin.math.abs

/**
 * Layar TerClipper: Beranda → Pengaturan → Kandidat → Hasil.
 *
 * Views polos yang dibangun dari kode, bukan Compose, supaya build-nya
 * ramping dan tidak bergantung jaringan. Yang penting di sini bukan
 * hiasannya: AI hanya mengusulkan momen, ulil yang memilih, dan setiap
 * persen yang tampil datang dari broadcast skrip. Tahap yang tidak bisa
 * diukur menampilkan indikator menunggu plus penghitung waktu, bukan persen
 * karangan.
 */
class MainActivity : Activity() {

  private lateinit var store: Store
  private var screen = "beranda"
  private lateinit var navBox: LinearLayout
  private lateinit var statusBox: LinearLayout
  private lateinit var content: LinearLayout
  private lateinit var scroll: ScrollView
  private var timerText: TextView? = null
  private var staleShown = false
  private val handler = Handler(Looper.getMainLooper())

  private val ticker = object : Runnable {
    override fun run() {
      updateTimer()
      handler.postDelayed(this, 1000)
    }
  }

  private val dynamicReceiver = object : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent?) {
      JobStatusHandler.handle(context, intent)
    }
  }

  override fun onCreate(savedInstanceState: Bundle?) {
    super.onCreate(savedInstanceState)
    store = Store(this)
    screen = store.lastScreen

    val root = LinearLayout(this).apply {
      orientation = LinearLayout.VERTICAL
      setBackgroundColor(BG)
    }
    root.addView(header())
    navBox = LinearLayout(this).apply {
      orientation = LinearLayout.HORIZONTAL
      setPadding(dp(10), dp(4), dp(10), dp(4))
    }
    root.addView(navBox)
    statusBox = LinearLayout(this).apply {
      orientation = LinearLayout.VERTICAL
      setPadding(dp(14), dp(4), dp(14), 0)
    }
    root.addView(statusBox)
    content = LinearLayout(this).apply {
      orientation = LinearLayout.VERTICAL
      setPadding(dp(14), dp(10), dp(14), dp(36))
    }
    scroll = ScrollView(this).apply {
      isFillViewport = true
      addView(content, ViewGroup.LayoutParams(MATCH, WRAP))
    }
    root.addView(scroll, LinearLayout.LayoutParams(MATCH, 0, 1f))
    setContentView(root)

    // Penerima dinamis untuk broadcast implisit; yang di manifest menangkap
    // broadcast berpaket jelas saat aplikasi di latar. Dobel disaring Store.
    try {
      ContextCompat.registerReceiver(
        this, dynamicReceiver,
        IntentFilter(TermuxRunner.ACTION_JOB_STATUS),
        ContextCompat.RECEIVER_EXPORTED,
      )
    } catch (_: Exception) { }

    JobEvents.listener = { e -> runOnUiThread { onEvent(e) } }
    handleIncoming(intent)
    rebuildAll()
  }

  override fun onNewIntent(intent: Intent?) {
    super.onNewIntent(intent)
    setIntent(intent)
    handleIncoming(intent)
    rebuildAll()
  }

  override fun onResume() {
    super.onResume()
    // Kembali dari latar: tampilkan keadaan terakhir yang tersimpan,
    // termasuk kabar yang datang saat aplikasi tidak di depan.
    rebuildAll(keepScroll = true)
    handler.removeCallbacks(ticker)
    handler.post(ticker)
  }

  override fun onPause() {
    handler.removeCallbacks(ticker)
    super.onPause()
  }

  override fun onDestroy() {
    JobEvents.listener = null
    try { unregisterReceiver(dynamicReceiver) } catch (_: Exception) { }
    super.onDestroy()
  }

  private fun onEvent(e: JobEvent) {
    if (e.state == "running") {
      // Kemajuan hanya menyentuh kotak status, supaya isian yang sedang
      // diketik tidak ikut ter-reset tiap broadcast.
      buildStatus()
      return
    }
    when (e.state) {
      "candidates" -> goTo("kandidat")
      "done" -> goTo("hasil")
      "discovered", "selftest" -> if (screen != "beranda") goTo("beranda") else rebuildAll(keepScroll = true)
      else -> rebuildAll(keepScroll = true)
    }
  }

  private fun goTo(name: String) {
    screen = name
    store.lastScreen = name
    rebuildAll()
    scroll.post { scroll.scrollTo(0, 0) }
  }

  private fun rebuildAll(keepScroll: Boolean = false) {
    val y = if (keepScroll) scroll.scrollY else 0
    buildNav()
    buildStatus()
    content.removeAllViews()
    when (screen) {
      "pengaturan" -> screenSettings()
      "kandidat" -> screenCandidates()
      "hasil" -> screenResults()
      else -> screenHome()
    }
    if (keepScroll) scroll.post { scroll.scrollTo(0, y) }
  }

  // ---------------------------------------------------------------- intent

  /**
   * Kontrak masuk: com.ulil.terclipper.OPEN_RESULT dari TermuxTube, plus
   * bagikan/buka video dari aplikasi lain. Semua extra opsional.
   */
  private fun handleIncoming(intent: Intent?) {
    if (intent == null) return
    when (intent.action) {
      "com.ulil.terclipper.OPEN_RESULT" -> handleOpenResult(intent)
      Intent.ACTION_SEND, Intent.ACTION_VIEW -> {
        val uri: Uri? = if (intent.action == Intent.ACTION_SEND) {
          if (Build.VERSION.SDK_INT >= 33) intent.getParcelableExtra(Intent.EXTRA_STREAM, Uri::class.java)
          else @Suppress("DEPRECATION") intent.getParcelableExtra(Intent.EXTRA_STREAM)
        } else intent.data
        if (uri == null) return
        val name = UriPaths.displayName(this, uri)
        val path = UriPaths.realPath(this, uri)
        screen = "beranda"; store.lastScreen = screen
        if (path != null) {
          store.source = store.source.copy(folder = "", video = path, title = name)
          toast("Video diterima. Sekarang isi subtitle-nya.")
        } else {
          // Termux tidak bisa membaca content://, jadi jangan pura-pura bisa.
          store.source = store.source.copy(title = name)
          dialog(
            "Path Video Tidak Terbaca",
            "Aplikasi lain mengirim \"$name\" sebagai URI, bukan path berkas, dan Termux hanya " +
              "bisa membaca path sungguhan. Isi path videonya manual di Beranda, misalnya " +
              "/storage/emulated/0/Movies/nama-video.mp4, atau pakai tombol Pilih Berkas.",
          )
        }
      }
    }
  }


  /**
   * Kontrak integrasi TermuxTube (lengkapnya di README-ANDROID.md).
   *
   * Pola sah: `folder`, ATAU `video`+`subtitle`; `title` opsional. Data URI
   * file:// ke folder/video diperlakukan sama. Path harus absolut, tetapi
   * path TIDAK ditolak hanya karena aplikasi ini tidak bisa melihat
   * berkasnya — penyimpanan Android bisa menyembunyikannya dari aplikasi
   * padahal Termux bisa membacanya. Skrip yang memberi error jelas kalau
   * memang tidak ada.
   */
  private fun handleOpenResult(intent: Intent) {
    fun x(k: String) = intent.getStringExtra(k)?.trim().orEmpty()
    var folder = x("folder"); var video = x("video")
    var subtitle = x("subtitle"); val title = x("title")

    intent.data?.let { uri ->
      when (uri.scheme?.lowercase()) {
        "file" -> {
          val path = uri.path?.trim().orEmpty()
          val ext = path.substringAfterLast('.', "").lowercase()
          when {
            path.isEmpty() -> Unit
            ext in VIDEO_EXTS -> if (video.isEmpty()) video = path
            ext in SUBTITLE_EXTS -> if (subtitle.isEmpty()) subtitle = path
            else -> if (folder.isEmpty()) folder = path
          }
        }
        "content" -> {
          screen = "beranda"; store.lastScreen = screen
          dialog(
            "Tautan Berkas Tidak Bisa Dibaca Termux",
            "Hasil ini dikirim sebagai URI content://, dan Termux hanya bisa membaca path " +
              "berkas sungguhan. Pakai tombol \"Cari Hasil TermuxTube\" di Beranda, atau isi " +
              "path foldernya manual.",
          )
          return
        }
        else -> Unit
      }
    }

    if (folder.isEmpty() && video.isEmpty() && subtitle.isEmpty()) {
      screen = "beranda"; store.lastScreen = screen
      dialog(
        "Hasilnya Belum Jelas",
        "TerClipper dibuka dari aplikasi lain, tetapi tidak ada folder, video, atau subtitle " +
          "yang ikut dikirim. Pakai \"Cari Hasil TermuxTube\" atau isi path-nya manual di bawah.",
      )
      return
    }
    val tidakAbsolut = listOf("folder" to folder, "video" to video, "subtitle" to subtitle)
      .filter { it.second.isNotEmpty() && !it.second.startsWith("/") }
    if (tidakAbsolut.isNotEmpty()) {
      screen = "beranda"; store.lastScreen = screen
      dialog(
        "Path Tidak Lengkap",
        "Path " + tidakAbsolut.joinToString(", ") { it.first } + " yang dikirim tidak absolut " +
          "(" + tidakAbsolut.joinToString(", ") { it.second } + "), jadi Termux tidak tahu harus " +
          "mencari ke mana. Path yang benar mulai dengan /storage/… . Isi manual saja di Beranda.",
      )
      return
    }

    val lengkap = folder.isNotEmpty() || (video.isNotEmpty() && subtitle.isNotEmpty())
    store.source = Source(folder, video, subtitle, title)
    if (!lengkap) {
      screen = "beranda"; store.lastScreen = screen
      dialog(
        "Masih Ada yang Kurang",
        when {
          video.isNotEmpty() -> "Videonya sampai, tetapi subtitle-nya tidak ikut dikirim dan " +
            "tidak ada folder hasil. TerClipper butuh subtitle bertimestamp untuk memilih momen. " +
            "Isi path subtitle-nya di Beranda, atau pakai \"Cari Hasil TermuxTube\"."
          else -> "Subtitle-nya sampai, tetapi videonya tidak ikut dikirim. " +
            "Isi path videonya di Beranda, atau pakai \"Cari Hasil TermuxTube\"."
        },
      )
      return
    }

    // Sah: sumber terisi, tersimpan, dan pengguna langsung di langkah berikutnya.
    screen = "pengaturan"; store.lastScreen = screen
    val terlihat = listOf(folder, video).filter { it.isNotEmpty() }.any { File(it).exists() }
    if (terlihat) {
      toast("Hasil dari TermuxTube diterima. Tinggal atur klipnya, lalu minta usulan momen.")
    } else {
      dialog(
        "Hasil Diterima",
        "Sumbernya sudah diisi: " + (title.ifBlank { folder.ifBlank { video } }) + "\n\n" +
          "Aplikasi ini sendiri tidak bisa melihat berkasnya, tetapi itu biasa di Android dan " +
          "bukan berarti berkasnya tidak ada. Termux yang akan memastikannya saat analisis, dan " +
          "skrip akan bilang terus terang kalau memang tidak ketemu.",
      )
    }
  }

  // ------------------------------------------------------------- pemilih

  @Deprecated("startActivityForResult cukup untuk pemilih sederhana ini")
  override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
    super.onActivityResult(requestCode, resultCode, data)
    if (resultCode != RESULT_OK) return
    val uri = data?.data ?: return
    val path = UriPaths.realPath(this, uri)
    if (path == null) {
      dialog(
        "Path Tidak Terbaca",
        "Pemilih berkas Android tidak memberi path sungguhan untuk \"${UriPaths.displayName(this, uri)}\", " +
          "dan Termux tidak bisa membaca URI. Ini sering terjadi untuk berkas di folder Unduhan atau " +
          "penyimpanan awan. Pindahkan berkasnya ke folder biasa (misalnya Movies atau Download lewat " +
          "pengelola berkas), atau isi path-nya manual.",
      )
      return
    }
    when (requestCode) {
      REQ_FOLDER -> store.source = store.source.copy(folder = path)
      REQ_VIDEO -> store.source = store.source.copy(video = path)
      REQ_SUBTITLE -> store.source = store.source.copy(subtitle = path)
      REQ_MUSIC -> store.settings = store.settings.copy(music = path)
      else -> return
    }
    rebuildAll(keepScroll = true)
  }

  private fun pickFolder() = launchPicker(Intent(Intent.ACTION_OPEN_DOCUMENT_TREE), REQ_FOLDER)

  private fun pickFile(code: Int, mime: String) = launchPicker(
    Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
      addCategory(Intent.CATEGORY_OPENABLE); type = mime
    },
    code,
  )

  private fun launchPicker(intent: Intent, code: Int) {
    try {
      @Suppress("DEPRECATION") startActivityForResult(intent, code)
    } catch (_: Exception) {
      toast("Pemilih berkas tidak tersedia. Isi path-nya manual saja.")
    }
  }

  // ---------------------------------------------------------- status/loading

  private val busy: Boolean get() = store.lastEvent?.state == "running"

  private fun elapsedSeconds(e: JobEvent, info: ProgressInfo): Long {
    val base = when {
      info.elapsedS > 0 -> e.receivedAt - (info.elapsedS * 1000).toLong()
      store.pendingJob == e.jobId && store.pendingAt > 0 -> store.pendingAt
      else -> e.receivedAt
    }
    return ((System.currentTimeMillis() - base) / 1000).coerceAtLeast(0)
  }

  private fun updateTimer() {
    val e = store.lastEvent ?: return
    if (e.state != "running") return
    val info = ProgressInfo.parse(e.payloadJson, e.percent)
    timerText?.text = timerLabel(e, info)
    val stale = System.currentTimeMillis() - e.receivedAt > STALE_MS
    if (stale != staleShown) buildStatus()
  }

  private fun timerLabel(e: JobEvent, info: ProgressInfo): String {
    val since = System.currentTimeMillis() - e.receivedAt
    val base = "Berjalan ${formatElapsed(elapsedSeconds(e, info))} · kabar terakhir ${clock(e.receivedAt)}"
    return if (since > 90_000) {
      base + "\nBelum ada kabar baru sejak ${clock(e.receivedAt)} (${formatElapsed(since / 1000)} lalu). " +
        "Prosesnya bisa saja masih jalan di Termux, bisa juga sudah berhenti tanpa kabar."
    } else base
  }

  /**
   * Loading yang jujur. Persen hanya dari broadcast skrip; tahap yang tidak
   * bisa diukur dapat indikator menunggu + penghitung waktu yang berdetak
   * sendiri. Render dapat dua bilah: klip ini dan keseluruhan antrean.
   */
  private fun buildStatus() {
    statusBox.removeAllViews()
    timerText = null
    val e = store.lastEvent ?: return
    val done = if (e.state == "done") Payloads.done(e.payloadJson) else null
    val accent = when {
      e.isError -> RED
      e.state == "done" && done?.isPartial == true -> AMBER
      e.state == "done" -> GREEN
      e.state == "running" -> ACCENT
      else -> GREEN
    }
    val box = card(accent)
    when (e.state) {
      "running" -> {
        val info = ProgressInfo.parse(e.payloadJson, e.percent)
        staleShown = System.currentTimeMillis() - e.receivedAt > STALE_MS
        val titleRow = LinearLayout(this).apply {
          orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL
        }
        if (info.indeterminate && !info.isRender) {
          titleRow.addView(ProgressBar(this).apply { isIndeterminate = true },
            LinearLayout.LayoutParams(dp(30), dp(30)).apply { rightMargin = dp(10) })
        }
        titleRow.addView(
          text(e.stage.ifBlank { "Sedang bekerja" }, 19f, TEXT, bold = true),
          LinearLayout.LayoutParams(0, WRAP, 1f),
        )
        box.addView(titleRow)
        if (e.message.isNotBlank()) box.addView(text(e.message, 15f, MUTED).top(4))

        if (info.isRender) {
          val clipLabel = "Klip ${info.clipIndex.coerceAtLeast(1)} dari ${info.clipTotal}" +
            if (info.candidateId > 0) " (kandidat ${info.candidateId})" else ""
          box.addView(progressRow(clipLabel, info.clipPercent))
          box.addView(progressRow("Keseluruhan antrean", info.overallPercent))
          if (info.clipPercent < 0 && info.overallPercent < 0) {
            box.addView(waitingRow("Menyiapkan klip ini; persen ffmpeg belum ada."))
          }
        } else if (!info.indeterminate && info.overallPercent >= 0) {
          box.addView(progressRow("Kemajuan", info.overallPercent))
        } else {
          box.addView(text(
            "Tahap ini tidak bisa diukur persennya, jadi tidak ada angka karangan di sini.",
            13f, MUTED,
          ).top(6))
        }
        timerText = text(timerLabel(e, info), 13f, MUTED).top(8)
        box.addView(timerText)
        box.addView(text("Tombol perintah dimatikan selama proses ini jalan.", 13f, AMBER).top(4))
        if (staleShown) {
          box.addView(smallButton("Anggap Berhenti dan Buka Kunci Tombol") {
            dialog(
              "Anggap Berhenti?",
              "Ini hanya membersihkan status di aplikasi. Kalau prosesnya ternyata masih jalan di " +
                "Termux, ia tetap jalan dan kabar barunya akan tampil lagi di sini.",
              "Ya, buka kunci",
            ) {
              store.setLocalEvent(JobEvent(e.jobId, "error", "Dihentikan di aplikasi",
                "Kamu menandai proses ini berhenti karena lama tidak ada kabar. " +
                  "Periksa terminal Termux kalau ragu.", -1, "", System.currentTimeMillis()))
              rebuildAll(keepScroll = true)
            }
          }.top(8))
        }
      }
      "error", "failed" -> {
        box.addView(text("Ada yang gagal" + if (e.stage.isNotBlank()) " — ${e.stage}" else "", 18f, RED, bold = true))
        box.addView(text(e.message.ifBlank { "Skrip tidak mengirim pesan." }, 15f, TEXT).top(4))
        box.addView(text("Kabar ${clock(e.receivedAt)} · job ${e.jobId}", 12f, MUTED).top(6))
      }
      "done" -> {
        val d = done ?: DoneResult(emptyList(), "")
        box.addView(text(
          when {
            d.isPartial -> "Selesai sebagian: ${d.clips.size} klip jadi, ${d.failures.size} gagal"
            d.failures.isNotEmpty() -> "Tidak ada klip yang jadi (${d.failures.size} gagal)"
            else -> "Selesai: ${d.clips.size} klip jadi"
          },
          18f, accent, bold = true,
        ))
        if (e.message.isNotBlank()) box.addView(text(e.message, 15f, TEXT).top(4))
        if (screen != "hasil") box.addView(smallButton("Lihat Hasil") { goTo("hasil") }.top(8))
      }
      else -> {
        val label = when (e.state) {
          "discovered" -> "Hasil TermuxTube ditemukan: ${Payloads.discovered(e.payloadJson).size} folder"
          "candidates" -> "Usulan momen siap: ${Payloads.candidates(e.payloadJson).candidates.size} kandidat"
          "selftest" -> "Cek kesiapan selesai"
          else -> e.stage.ifBlank { e.state }
        }
        box.addView(text(label, 17f, accent, bold = true))
        if (e.message.isNotBlank() && e.state != "selftest") {
          box.addView(text(e.message, 14f, MUTED).top(4))
        }
        box.addView(text("Kabar ${clock(e.receivedAt)}", 12f, MUTED).top(4))
      }
    }
    statusBox.addView(box)
  }

  private fun waitingRow(note: String): View = LinearLayout(this).apply {
    orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL
    setPadding(0, dp(8), 0, 0)
    addView(ProgressBar(this@MainActivity).apply { isIndeterminate = true },
      LinearLayout.LayoutParams(dp(26), dp(26)).apply { rightMargin = dp(10) })
    addView(text(note, 14f, MUTED), LinearLayout.LayoutParams(0, WRAP, 1f))
  }

  private fun progressRow(label: String, percent: Int): View = LinearLayout(this).apply {
    orientation = LinearLayout.VERTICAL
    setPadding(0, dp(10), 0, 0)
    addView(LinearLayout(this@MainActivity).apply {
      orientation = LinearLayout.HORIZONTAL
      addView(text(label, 14f, TEXT, bold = true), LinearLayout.LayoutParams(0, WRAP, 1f))
      addView(text(if (percent >= 0) "${percent.coerceIn(0, 100)}%" else "belum terukur", 14f, ACCENT, bold = true))
    })
    addView(ProgressBar(this@MainActivity, null, android.R.attr.progressBarStyleHorizontal).apply {
      max = 100
      isIndeterminate = percent < 0
      if (percent >= 0) progress = percent.coerceIn(0, 100)
    }, LinearLayout.LayoutParams(MATCH, dp(14)).apply { topMargin = dp(4) })
  }

  // --------------------------------------------------------------- beranda

  private fun screenHome() {
    val status = TermuxRunner.checkStatus(this)
    val scripts = try { TermuxRunner.assetScriptNames(this) } catch (_: Exception) { emptyList() }

    content.addView(section("1 · Kesiapan"))
    val ready = card()
    ready.addView(checkLine(status.installed,
      if (status.installed) "Termux terpasang${status.version?.let { " (versi $it)" } ?: ""}"
      else "Termux belum terpasang — pasang versi F-Droid (com.termux)"))
    ready.addView(checkLine(status.hasPermission,
      if (status.hasPermission) "Izin RUN_COMMAND aktif" else "Izin RUN_COMMAND belum diberikan"))
    ready.addView(checkLine(status.apiInstalled,
      if (status.apiInstalled) "Termux:API terpasang" else "Termux:API belum terlihat (membantu, tidak selalu wajib)"))
    ready.addView(checkLine("tc_main.py" in scripts,
      if (scripts.isEmpty()) "APK ini belum membawa skrip — ini build yang belum lengkap"
      else "Skrip di APK: ${scripts.joinToString(", ")} (paket ${TermuxRunner.SCRIPTS_VERSION})"))
    ready.addView(checkLine(store.deploySentVersion.isNotEmpty(),
      if (store.deploySentVersion.isEmpty()) "Skrip belum pernah disebarkan dari aplikasi ini"
      else "Sebarkan skrip ${store.deploySentVersion} terakhir dikirim ${clockFull(store.deploySentAt)}. " +
        "Hasil pemeriksaannya tampil di terminal Termux; Cek Kesiapan yang memastikan."))
    if (!status.installed) ready.addView(smallButton("Buka Halaman Termux di F-Droid") { TermuxRunner.openFDroid(this) }.top(10))
    if (status.installed && !status.hasPermission) {
      ready.addView(bigButton("Minta Izin RUN_COMMAND", primary = true) {
        requestPermissions(arrayOf(TermuxRunner.PERMISSION_RUN_COMMAND), REQ_PERM)
      }.top(10))
      ready.addView(smallButton("Atau Buka Info Aplikasi") { TermuxRunner.openAppSettings(this) }.top(8))
    }
    ready.addView(actionButton("Sebarkan Skrip ke Termux", primary = store.deploySentVersion.isEmpty()) {
      when (val r = TermuxRunner.deployScripts(this)) {
        is Launch.Ok -> { dialog(r.title, r.message + "\n\n" + r.preview); rebuildAll(keepScroll = true) }
        is Launch.Fail -> launchFail(r)
      }
    }.top(12))
    ready.addView(actionButton("Cek Kesiapan (selftest)") {
      val job = TermuxRunner.newJobId("cek")
      sendScript(job, "selftest", TcCommands.selftest(job), "Memeriksa kesiapan Termux",
        "Skrip memeriksa python, ffmpeg, font, dan API key di Termux.")
    }.top(8))
    ready.addView(smallButton("Salin Perintah allow-external-apps") {
      copy(TermuxRunner.ALLOW_EXTERNAL_CMD, "Perintah disalin. Tempel sekali di Termux, lalu Enter.")
    }.top(8))
    ready.addView(text(
      "Kalau Termux menolak perintah, biasanya allow-external-apps belum aktif. " +
        "Salin perintah di atas, tempel sekali di Termux, selesai.",
      13f, MUTED,
    ).top(6))
    if (store.selftestText.isNotBlank()) {
      ready.addView(text("Hasil cek kesiapan terakhir (${clockFull(store.selftestAt)})", 15f, TEXT, bold = true).top(14))
      ready.addView(text(store.selftestText, 13f, MUTED, mono = true).top(4))
    }
    content.addView(ready)

    content.addView(section("2 · Pilih sumbernya"))
    val find = card()
    find.addView(text(
      "TerClipper bisa memotong hasil TermuxTube, atau video lain yang punya subtitle " +
        "bertimestamp — film, podcast, kajian, dokumentasi.",
      15f, MUTED,
    ))
    find.addView(actionButton("Cari Hasil TermuxTube", primary = true) {
      val job = TermuxRunner.newJobId("cari")
      sendScript(job, "discover", TcCommands.discover(job), "Mencari hasil TermuxTube",
        "Skrip menyisir folder hasil yang punya video dan subtitle.")
    }.top(12))
    val folders = Payloads.discovered(store.discoveredJson)
    if (folders.isEmpty()) {
      find.addView(text(
        if (store.discoveredJson.isBlank()) "Belum ada daftar. Tekan tombol di atas, atau isi path manual di bawah."
        else "Pencarian terakhir tidak menemukan folder yang siap diklip.",
        14f, MUTED,
      ).top(10))
    }
    folders.forEach { f ->
      val c = innerCard()
      c.addView(text(f.displayTitle, 17f, TEXT, bold = true))
      if (f.path.isNotBlank()) c.addView(text(f.path, 12f, MUTED, mono = true).top(2))
      c.addView(text(
        listOfNotNull(
          f.video.takeIf { it.isNotBlank() }?.let { "video: ${it.substringAfterLast('/')}" },
          f.subtitle.takeIf { it.isNotBlank() }?.let { "subtitle: ${it.substringAfterLast('/')}" },
          if (f.hasMetadata) "ada metadata" else "tanpa metadata",
        ).joinToString(" · "),
        13f, MUTED,
      ).top(4))
      // Hasil TermuxTube rata di Downloads, jadi path beberapa film bisa
      // sama persis. Berkas videonya yang membedakan entri yang dipilih,
      // dan analyze selalu menerima --video/--subtitle entri ini.
      val chosen = f.video.isNotBlank() && store.source.video == f.video
      c.addView(bigButton(if (chosen) "Sedang Dipakai" else "Pakai Folder Ini", primary = !chosen) {
        store.source = Source(f.path, f.video, f.subtitle, f.title)
        rebuildAll(keepScroll = true)
      }.top(10))
      find.addView(c.top(10))
    }
    content.addView(find)

    val manual = card()
    manual.addView(text("Atau isi sendiri", 17f, TEXT, bold = true))
    manual.addView(text(
      "Isi folder hasil, atau video dan subtitle-nya. Termux butuh path sungguhan, " +
        "contohnya /storage/emulated/0/Download/TermuxTube/judul-film. Tombol pilih " +
        "membantu, tetapi pemilih Android kadang tidak memberi path; kalau begitu aplikasi " +
        "bilang terus terang dan isian manual ini yang dipakai.",
      13f, MUTED,
    ).top(4))
    manual.addView(field("Folder hasil (opsional kalau video+subtitle diisi)", store.source.folder,
      "/storage/emulated/0/Download/…") { store.source = store.source.copy(folder = it) })
    manual.addView(smallButton("Pilih Folder") { pickFolder() }.top(6))
    manual.addView(field("Berkas video", store.source.video, "/storage/emulated/0/Movies/video.mp4") {
      store.source = store.source.copy(video = it)
    })
    manual.addView(smallButton("Pilih Video") { pickFile(REQ_VIDEO, "video/*") }.top(6))
    manual.addView(field("Berkas subtitle bertimestamp", store.source.subtitle,
      "/storage/emulated/0/Movies/video.id.srt") { store.source = store.source.copy(subtitle = it) })
    manual.addView(smallButton("Pilih Subtitle") { pickFile(REQ_SUBTITLE, "*/*") }.top(6))
    manual.addView(field("Judul (opsional)", store.source.title, "Judul untuk ditampilkan") {
      store.source = store.source.copy(title = it)
    })
    content.addView(manual.top(12))

    val src = store.source
    val next = card(if (src.isReady) ACCENT else BORDER)
    next.addView(text(
      if (src.isReady) "Sumber siap: ${src.summary}"
      else "Sumber belum lengkap — perlu folder hasil, atau video beserta subtitlenya.",
      16f, if (src.isReady) TEXT else AMBER, bold = true,
    ))
    next.addView(bigButton("Lanjut: Atur Klipnya", primary = true) { goTo("pengaturan") }.top(10))
    content.addView(next.top(12))
  }

  // ------------------------------------------------------------ pengaturan

  private fun screenSettings() {
    val s = store.settings
    val src = store.source
    content.addView(section("Pengaturan klip"))
    content.addView(card().apply {
      addView(text(
        if (src.isReady) "Sumber: ${src.summary}" else "Sumber belum dipilih. Kembali ke Beranda dulu.",
        15f, if (src.isReady) TEXT else AMBER, bold = true,
      ))
      if (!src.isReady) addView(smallButton("Ke Beranda") { goTo("beranda") }.top(8))
    })

    content.addView(section("Profil konten"))
    content.addView(card().apply {
      addView(text("Profil itu titik awal, bukan kunci. Preset dan gaya di bawah tetap bisa kamu ubah.", 13f, MUTED))
      Profiles.ALL.forEach { p ->
        addView(choice(p.id == s.profile, p.label, p.note) {
          // Ganti profil menyetel gaya caption bawaannya; sesudah itu bebas diubah.
          store.settings = store.settings.copy(profile = p.id, captionStyle = p.defaultCaption)
          rebuildAll(keepScroll = true)
        }.top(8))
      }
    })

    content.addView(section("Preset platform"))
    content.addView(card().apply {
      Presets.ALL.forEach { p ->
        addView(choice(p.id == s.preset, "${p.label} · ${p.aspect} · ${p.duration}", p.note) {
          store.settings = store.settings.copy(preset = p.id); rebuildAll(keepScroll = true)
        }.top(8))
      }
      if (s.preset == "x") {
        addView(text("Rasio untuk X", 15f, TEXT, bold = true).top(14))
        addView(chipRow(Presets.X_ASPECTS, s.xAspect) {
          store.settings = store.settings.copy(xAspect = it); rebuildAll(keepScroll = true)
        }.top(6))
      }
    })

    content.addView(section("Gaya caption dan bingkai"))
    content.addView(card().apply {
      CaptionStyles.ALL.forEach { c ->
        addView(choice(c.id == s.captionStyle, c.label, c.note) {
          store.settings = store.settings.copy(captionStyle = c.id); rebuildAll(keepScroll = true)
        }.top(8))
      }
      addView(text("Bingkai", 15f, TEXT, bold = true).top(14))
      addView(choice(s.frame == "blur", "Latar buram", "Video utuh di tengah, sisanya buraman videonya sendiri. Aman untuk film lebar.") {
        store.settings = store.settings.copy(frame = "blur"); rebuildAll(keepScroll = true)
      }.top(8))
      addView(choice(s.frame == "crop", "Potong tengah", "Penuh layar, tetapi sisi kiri-kanan terbuang. Cocok kalau subjeknya di tengah.") {
        store.settings = store.settings.copy(frame = "crop"); rebuildAll(keepScroll = true)
      }.top(8))
      addView(text(
        "Waktu tiap baris subtitle persis dari ucapannya, tetapi pembagian kata di dalam " +
          "baris itu perkiraan proporsional — TermuxTube tidak pernah menyimpan waktu per kata " +
          "bahasa Indonesia, jadi caption tidak berpura-pura sepersis itu.",
        13f, MUTED,
      ).top(10))
      addView(text(
        "Belum ada auto-reframe mengikuti wajah atau split-screen pembicara; " +
          "di Termux hasilnya berat dan sering goyang.",
        13f, MUTED,
      ).top(10))
      addView(text(
        "TerClipper belum mengambil wake lock, jadi render panjang bergantung pada Termux " +
          "yang tetap hidup di latar. Untuk antrean banyak klip, colokkan pengisi daya dan " +
          "aktifkan Acquire wakelock di notifikasi Termux kalau tombolnya ada. Klip yang " +
          "sudah selesai tetap dilewati kalau render diulang, kecuali subtitlenya berubah " +
          "atau folder tujuannya berbeda.",
        13f, MUTED,
      ).top(10))
    })

    content.addView(section("AI yang mengusulkan momen"))
    content.addView(card().apply {
      addView(choice(s.provider == "gemini", "Gemini (bawaan)", "Pilihan utama keluarga Ter.") {
        store.settings = store.settings.copy(provider = "gemini"); rebuildAll(keepScroll = true)
      }.top(4))
      addView(choice(s.provider == "openrouter", "OpenRouter", "Pilihan sadar kalau Gemini sedang tidak tersedia atau kuotanya habis.") {
        store.settings = store.settings.copy(provider = "openrouter"); rebuildAll(keepScroll = true)
      }.top(8))
      addView(field("Model (opsional)", s.model, "Kosong = model bawaan skrip") {
        store.settings = store.settings.copy(model = it)
      })
      addView(text("Jumlah usulan paling banyak", 15f, TEXT, bold = true).top(12))
      addView(chipRow(listOf("5", "8", "12"), s.maxCandidates.toString()) {
        store.settings = store.settings.copy(maxCandidates = it.toInt()); rebuildAll(keepScroll = true)
      }.top(6))
      addView(text(
        "API key tidak pernah diminta atau disimpan aplikasi ini. Key tinggal di Termux, " +
          "di satu tempat untuk semua aplikasi keluarga Ter.",
        13f, AMBER,
      ).top(12))
    })

    content.addView(section("Teks, suara, dan hasil"))
    content.addView(card().apply {
      addView(switchRow("Watermark", "Teks tipis di klip. Mati berarti tidak ada watermark sama sekali.", s.watermarkOn) {
        store.settings = store.settings.copy(watermarkOn = it); rebuildAll(keepScroll = true)
      })
      if (s.watermarkOn) {
        addView(field("Teks watermark", s.watermark, "mis. @kanalmu") {
          store.settings = store.settings.copy(watermark = it)
        })
      }
      addView(field("Kredit sumber (opsional)", s.credit, "Kosong = otomatis dari sumbernya") {
        store.settings = store.settings.copy(credit = it)
      })
      addView(switchRow("Peredam bising", "Peredam ringan untuk dengung dan desis. Bisa saja tidak tersedia di ffmpeg Termux-mu; kalau begitu skrip melaporkannya.", s.denoise) {
        store.settings = store.settings.copy(denoise = it)
      }.top(12))
      addView(field("Musik latar (opsional, berkas milikmu)", s.music,
        "/storage/emulated/0/Music/lagu.mp3") { store.settings = store.settings.copy(music = it) })
      addView(smallButton("Pilih Berkas Musik") { pickFile(REQ_MUSIC, "audio/*") }.top(6))
      addView(text("Tidak ada musik bawaan, urusan lisensi. Volume musik diatur di bawah vokal.", 13f, MUTED).top(6))
      addView(field("Folder hasil klip", s.outputDir, ClipSettings.DEFAULT_OUTPUT_DIR) {
        store.settings = store.settings.copy(outputDir = it)
      })
    })

    val go = card(ACCENT)
    go.addView(text(
      "AI hanya mengusulkan. Kamu yang memilih mana yang jadi klip, dan tiap usulan bisa disunting dulu.",
      15f, MUTED,
    ))
    val btn = actionButton("Minta Usulan Momen dari AI", primary = true) {
      val job = TermuxRunner.newJobId("analisis")
      sendScript(job, "analyze", TcCommands.analyze(job, store.source, store.settings),
        "Meminta usulan momen", "Perintah terkirim. Menunggu kabar pertama dari skrip.")
    }
    if (!src.isReady) {
      btn.isEnabled = false
      go.addView(text("Tombolnya mati karena sumber belum lengkap di Beranda.", 13f, AMBER).top(8))
    }
    go.addView(btn.top(12))
    if (store.candidatesJson.isNotBlank()) {
      go.addView(smallButton("Lihat Usulan Terakhir") { goTo("kandidat") }.top(8))
    }
    content.addView(go.top(14))
  }

  // -------------------------------------------------------------- kandidat

  private fun screenCandidates() {
    val result = Payloads.candidates(store.candidatesJson)
    val jobId = store.candidatesJobId
    content.addView(section("Usulan momen"))
    if (result.candidates.isEmpty()) {
      content.addView(card().apply {
        addView(text("Belum ada usulan. Pilih sumber di Beranda, atur klipnya, lalu minta usulan dari AI.", 15f, MUTED))
        addView(bigButton("Ke Pengaturan", primary = true) { goTo("pengaturan") }.top(12))
      })
      return
    }
    val selection = store.selection(jobId)
    val edits = store.edits(jobId)

    content.addView(card().apply {
      if (result.sourceTitle.isNotBlank()) addView(text(result.sourceTitle, 18f, TEXT, bold = true))
      addView(text(
        listOfNotNull(
          result.profile.takeIf { it.isNotBlank() }?.let { "profil ${Profiles.byId(it).label}" },
          result.preset.takeIf { it.isNotBlank() }?.let { "preset ${Presets.byId(it).label}" },
          result.credit.takeIf { it.isNotBlank() }?.let { "kredit: $it" },
          "job $jobId",
        ).joinToString(" · "),
        13f, MUTED,
      ).top(4))
      store.lastEvent?.takeIf { it.state == "candidates" && it.message.isNotBlank() }?.let {
        addView(text(it.message, 14f, AMBER).top(8))
      }
      addView(text(
        "Tidak ada yang tercentang otomatis. Baca alasannya, centang yang kamu mau, " +
          "sunting kalau titik potong atau judulnya perlu digeser.",
        14f, MUTED,
      ).top(8))
      addView(LinearLayout(this@MainActivity).apply {
        orientation = LinearLayout.HORIZONTAL
        addView(smallButton("Pilih 3 Terbaik") {
          val best = result.candidates.sortedWith(compareByDescending<Candidate> { it.score }.thenBy { it.id })
            .take(3).map { it.id }
          store.saveSelection(jobId, best); rebuildAll(keepScroll = true)
        }, LinearLayout.LayoutParams(0, WRAP, 1f).apply { rightMargin = dp(8) })
        addView(smallButton("Kosongkan Pilihan") {
          store.saveSelection(jobId, emptyList()); rebuildAll(keepScroll = true)
        }, LinearLayout.LayoutParams(0, WRAP, 1f))
      }.top(12))
    })

    result.candidates.forEach { c ->
      val edit = edits[c.id]
      val start = edit?.startS ?: c.startS
      val end = edit?.endS ?: c.endS
      val chosen = c.id in selection
      val box = card(if (chosen) ACCENT else BORDER)
      val head = LinearLayout(this).apply {
        orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL
      }
      head.addView(CheckBox(this).apply {
        isChecked = chosen
        scaleX = 1.35f; scaleY = 1.35f
        setOnCheckedChangeListener { _, on ->
          val sel = store.selection(jobId)
          if (on) sel.add(c.id) else sel.remove(c.id)
          store.saveSelection(jobId, sel)
          rebuildAll(keepScroll = true)
        }
      })
      head.addView(LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        addView(text((edit?.title ?: c.title) + if (edit != null) "  ·  disunting" else "", 18f, TEXT, bold = true))
        addView(text(
          "${formatTime(start)} – ${formatTime(end)} · ${formatDuration(if (end > start) end - start else c.durationS)}" +
            if (c.score > 0) " · skor ${c.score}" else "",
          14f, ACCENT, bold = true,
        ).top(2))
      }, LinearLayout.LayoutParams(0, WRAP, 1f))
      box.addView(head)
      if (c.hook.isNotBlank()) box.addView(labelled("Hook", c.hook))
      if (c.reason.isNotBlank()) box.addView(labelled("Kenapa dipilih", c.reason))
      if (c.previewHeadTail.isNotBlank()) box.addView(labelled("Cuplikan awal–akhir", "“${c.previewHeadTail}”"))
      val closing = edit?.closingQuestion ?: c.closingQuestion
      if (closing.isNotBlank()) box.addView(labelled("Pertanyaan penutup", closing))
      if (c.keywords.isNotEmpty()) box.addView(labelled("Kata kunci", c.keywords.joinToString(", ")))
      if (c.hashtags.isNotEmpty()) {
        box.addView(labelled("Hashtag", c.hashtags.joinToString(" ") { if (it.startsWith("#")) it else "#$it" }))
      }
      if (edit != null) box.addView(text(editSummary(c, edit), 13f, AMBER).top(8))
      box.addView(smallButton("Sunting Kandidat Ini") { editDialog(jobId, c) }.top(10))
      content.addView(box.top(12))
    }

    val go = card(ACCENT)
    go.addView(text(
      if (selection.isEmpty()) "Belum ada yang dipilih, jadi tombol rendernya mati."
      else "${selection.size} klip akan dirender sekali jalan sebagai antrean. " +
        "Kemajuannya tampil per klip dan keseluruhan.",
      15f, if (selection.isEmpty()) AMBER else TEXT, bold = true,
    ))
    val btn = actionButton("Buat ${selection.size} Klip Terpilih", primary = true) {
      render(jobId, store.selection(jobId), force = false)
    }
    if (selection.isEmpty()) btn.isEnabled = false
    go.addView(btn.top(12))
    go.addView(text(
      "Pengaturan yang dipakai: ${Profiles.byId(store.settings.profile).label} · " +
        "${Presets.byId(store.settings.preset).label} · caption ${CaptionStyles.byId(store.settings.captionStyle).label} · " +
        if (store.settings.frame == "crop") "potong tengah" else "latar buram",
      13f, MUTED,
    ).top(8))
    go.addView(smallButton("Ubah Pengaturan Dulu") { goTo("pengaturan") }.top(8))
    content.addView(go.top(14))
  }

  private fun editSummary(c: Candidate, e: CandidateEdit): String = "Suntinganmu: " + listOfNotNull(
    e.startS?.let { "awal ${formatTime(c.startS)}→${formatTime(it)}" },
    e.endS?.let { "akhir ${formatTime(c.endS)}→${formatTime(it)}" },
    e.title?.let { "judul baru" },
    e.closingQuestion?.let { "pertanyaan penutup baru" },
    e.wordFixes.takeIf { it.isNotEmpty() }?.let { "${it.size} koreksi kata" },
    e.thumbnailS?.let { "sampul di ${formatTime(it)}" },
  ).joinToString(", ")

  /**
   * Sunting satu kandidat: titik potong dengan tombol geser yang enak di
   * tablet, durasi yang berubah langsung, judul, pertanyaan penutup, koreksi
   * kata, dan waktu sampul. Yang disimpan hanya bidang yang benar berubah.
   */
  private fun editDialog(jobId: String, c: Candidate) {
    val existing = store.edits(jobId)[c.id]
    val form = LinearLayout(this).apply {
      orientation = LinearLayout.VERTICAL
      setPadding(dp(18), dp(8), dp(18), dp(8))
    }
    val durationText = text("", 15f, ACCENT, bold = true)
    lateinit var startField: EditText
    lateinit var endField: EditText
    fun refreshDuration() {
      val a = startField.text.toString().replace(',', '.').toDoubleOrNull()
      val b = endField.text.toString().replace(',', '.').toDoubleOrNull()
      durationText.text = when {
        a == null || b == null -> "Durasi belum terbaca"
        b <= a -> "Titik akhir harus sesudah titik awal"
        else -> "Durasi klip: ${formatDuration(b - a)}  (${formatTime(a)} – ${formatTime(b)})"
      }
      durationText.setTextColor(if (a != null && b != null && b > a) ACCENT else RED)
    }
    fun timeRow(label: String, value: Double): EditText {
      form.addView(text(label, 15f, TEXT, bold = true).top(12))
      val f = editText("%.1f".format(Locale.US, value), "detik, mis. 754.5").apply {
        inputType = InputType.TYPE_CLASS_NUMBER or InputType.TYPE_NUMBER_FLAG_DECIMAL
        addTextChangedListener(simpleWatcher { refreshDuration() })
      }
      form.addView(f.top(4))
      val row = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
      listOf(-1.0 to "-1 dtk", -0.5 to "-0,5", 0.5 to "+0,5", 1.0 to "+1 dtk").forEach { (d, l) ->
        row.addView(smallButton(l) {
          val now = f.text.toString().replace(',', '.').toDoubleOrNull() ?: value
          f.setText("%.1f".format(Locale.US, (now + d).coerceAtLeast(0.0)))
        }, LinearLayout.LayoutParams(0, WRAP, 1f).apply { rightMargin = dp(6) })
      }
      form.addView(row.top(6))
      return f
    }
    startField = timeRow("Titik awal (detik dari awal video)", existing?.startS ?: c.startS)
    endField = timeRow("Titik akhir (detik)", existing?.endS ?: c.endS)
    form.addView(durationText.top(10))
    refreshDuration()

    form.addView(text("Judul singkat di klip", 15f, TEXT, bold = true).top(14))
    val titleField = editText(existing?.title ?: c.title, "3–5 kata")
    form.addView(titleField.top(4))
    form.addView(text("Pertanyaan penutup untuk komentar", 15f, TEXT, bold = true).top(14))
    val closingField = editText(existing?.closingQuestion ?: c.closingQuestion, "mis. Kamu setuju?")
    form.addView(closingField.top(4))
    form.addView(text("Koreksi kata (satu baris satu kata)", 15f, TEXT, bold = true).top(14))
    form.addView(text("Bentuknya: salah = benar", 13f, MUTED))
    val fixesField = editText(
      existing?.let { CandidateEdit.wordFixesText(it.wordFixes) }.orEmpty(),
      "salaam = salam",
    ).apply {
      inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE
      minLines = 3; gravity = Gravity.TOP
    }
    form.addView(fixesField.top(4))
    form.addView(text("Waktu sampul (opsional, detik)", 15f, TEXT, bold = true).top(14))
    val thumbField = editText(
      existing?.thumbnailS?.let { "%.1f".format(Locale.US, it) }.orEmpty(),
      "Kosong = skrip yang memilih",
    ).apply { inputType = InputType.TYPE_CLASS_NUMBER or InputType.TYPE_NUMBER_FLAG_DECIMAL }
    form.addView(thumbField.top(4))

    AlertDialog.Builder(this)
      .setTitle("Sunting kandidat ${c.id}")
      .setView(ScrollView(this).apply { addView(form) })
      .setPositiveButton("Simpan Suntingan") { _, _ ->
        val a = startField.text.toString().replace(',', '.').toDoubleOrNull()
        val b = endField.text.toString().replace(',', '.').toDoubleOrNull()
        if (a == null || b == null || b <= a) {
          toast("Titik potongnya tidak masuk akal, suntingan tidak disimpan.")
          return@setPositiveButton
        }
        val edit = CandidateEdit(
          startS = a.takeIf { abs(it - c.startS) > 0.05 },
          endS = b.takeIf { abs(it - c.endS) > 0.05 },
          title = titleField.text.toString().trim().takeIf { it.isNotBlank() && it != c.title },
          closingQuestion = closingField.text.toString().trim()
            .takeIf { it.isNotBlank() && it != c.closingQuestion },
          wordFixes = CandidateEdit.parseWordFixes(fixesField.text.toString()),
          thumbnailS = thumbField.text.toString().trim().replace(',', '.').toDoubleOrNull(),
        )
        val edits = store.edits(jobId)
        if (edit.isEmpty) edits.remove(c.id) else edits[c.id] = edit
        store.saveEdits(jobId, edits)
        toast(if (edit.isEmpty) "Tidak ada yang berubah dari usulan AI." else "Suntingan tersimpan.")
        rebuildAll(keepScroll = true)
      }
      .setNeutralButton("Hapus Suntingan") { _, _ ->
        val edits = store.edits(jobId); edits.remove(c.id); store.saveEdits(jobId, edits)
        rebuildAll(keepScroll = true)
      }
      .setNegativeButton("Batal", null)
      .show()
  }

  private fun render(jobId: String, ids: Collection<Int>, force: Boolean) {
    if (ids.isEmpty()) { toast("Tidak ada kandidat yang dipilih."); return }
    if (jobId.isBlank()) { toast("Job kandidatnya tidak diketahui. Minta usulan lagi."); return }
    val args = TcCommands.render(jobId, ids, store.settings, store.edits(jobId), force)
    sendScript(
      jobId, "render", args,
      "Menyiapkan antrean render",
      "Perintah terkirim untuk ${ids.size} klip. Menunggu kabar pertama dari skrip.",
    )
  }

  // ----------------------------------------------------------------- hasil

  private fun screenResults() {
    val d = Payloads.done(store.doneJson)
    content.addView(section("Hasil klip"))
    if (d.clips.isEmpty() && d.failures.isEmpty()) {
      content.addView(card().apply {
        addView(text("Belum ada klip. Usulan momen dulu, centang yang kamu mau, lalu render.", 15f, MUTED))
        addView(bigButton("Lihat Usulan Momen", primary = true) { goTo("kandidat") }.top(12))
      })
      return
    }
    if (d.outputDir.isNotBlank()) {
      content.addView(card().apply {
        addView(text("Folder hasil", 14f, MUTED, bold = true))
        addView(text(d.outputDir, 13f, TEXT, mono = true).top(2))
        addView(smallButton("Salin Path Folder") { copy(d.outputDir, "Path folder disalin.") }.top(8))
      })
    }
    if (Build.VERSION.SDK_INT >= 33 &&
      checkSelfPermission(Manifest.permission.READ_MEDIA_VIDEO) != PackageManager.PERMISSION_GRANTED
    ) {
      content.addView(card(AMBER).apply {
        addView(text(
          "Klipnya dibuat Termux di penyimpanan bersama, jadi Android minta izin baca video " +
            "sebelum aplikasi ini bisa membukanya, membagikannya, atau menampilkan sampulnya. " +
            "Tanpa izin itu pun path-nya tetap bisa disalin.",
          14f, MUTED,
        ))
        addView(bigButton("Izinkan Baca Video dan Gambar", primary = true) {
          requestPermissions(
            arrayOf(Manifest.permission.READ_MEDIA_VIDEO, Manifest.permission.READ_MEDIA_IMAGES),
            REQ_PERM,
          )
        }.top(10))
      }.top(12))
    }

    // Yang berhasil selalu tampil, walaupun ada yang gagal di antrean yang sama.
    d.clips.forEach { clip ->
      val box = card(if (clip.skipped) BORDER else GREEN)
      val image = ImageView(this).apply {
        adjustViewBounds = true
        scaleType = ImageView.ScaleType.CENTER_CROP
        visibility = View.GONE
        background = rounded(CARD2, BORDER, 12)
        clipToOutline = true
      }
      box.addView(image, LinearLayout.LayoutParams(MATCH, dp(190)))
      if (clip.thumbnail.isNotBlank()) loadThumbnail(clip.thumbnail, image)
      box.addView(text(clip.title, 18f, TEXT, bold = true).top(10))
      box.addView(text(
        listOfNotNull(
          if (clip.candidateId > 0) "kandidat ${clip.candidateId}" else null,
          formatDuration(clip.durationS),
          clip.resolution.takeIf { it.isNotBlank() },
          clip.preset.takeIf { it.isNotBlank() }?.let { Presets.byId(it).label },
          clip.profile.takeIf { it.isNotBlank() }?.let { Profiles.byId(it).label },
        ).joinToString(" · "),
        14f, ACCENT, bold = true,
      ).top(2))
      if (clip.skipped) {
        box.addView(text("Sudah ada, dilewati. Pakai Render Ulang Semua kalau mau dibuat lagi.", 13f, AMBER).top(6))
      }
      box.addView(text(clip.path, 12f, MUTED, mono = true).top(6))
      if (clip.thumbnail.isNotBlank()) box.addView(text("sampul: ${clip.thumbnail}", 12f, MUTED, mono = true).top(2))
      if (clip.metadataText.isNotBlank()) {
        box.addView(labelled("Metadata", clip.metadataText.take(900)))
      }
      val row = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
      row.addView(smallButton("Buka Video") { openClip(clip) },
        LinearLayout.LayoutParams(0, WRAP, 1f).apply { rightMargin = dp(8) })
      row.addView(smallButton("Bagikan") { shareClip(clip) },
        LinearLayout.LayoutParams(0, WRAP, 1f).apply { rightMargin = dp(8) })
      row.addView(smallButton("Salin Path") { copy(clip.path, "Path klip disalin.") },
        LinearLayout.LayoutParams(0, WRAP, 1f))
      box.addView(row.top(12))
      if (clip.metadataCaption.isNotBlank()) {
        box.addView(smallButton("Salin Caption") { copy(clip.metadataCaption, "Caption disalin.") }.top(8))
      }
      content.addView(box.top(12))
    }

    if (d.failures.isNotEmpty()) {
      content.addView(section("Yang gagal"))
      d.failures.forEach { f ->
        content.addView(card(RED).apply {
          addView(text(f.title, 17f, TEXT, bold = true))
          if (f.candidateId > 0) addView(text("kandidat ${f.candidateId}", 13f, MUTED).top(2))
          addView(text(f.error, 14f, RED).top(6))
        }.top(10))
      }
    }

    val jobId = store.candidatesJobId.ifBlank { store.lastEvent?.jobId.orEmpty() }
    val again = card()
    again.addView(text(
      "Tidak ada unggah otomatis di sini. Tombol Bagikan hanya mengantar klipnya ke " +
        "aplikasi resmi; kamu yang menekan unggah di sana.",
      14f, MUTED,
    ))
    if (d.failures.any { it.candidateId > 0 }) {
      again.addView(actionButton("Coba Lagi yang Gagal Saja", primary = true) {
        render(jobId, d.failures.map { it.candidateId }.filter { it > 0 }, force = false)
      }.top(12))
    }
    val allIds = (d.clips.map { it.candidateId } + d.failures.map { it.candidateId }).filter { it > 0 }
      .ifEmpty { store.selection(jobId).toList() }
    if (allIds.isNotEmpty()) {
      again.addView(actionButton("Render Ulang Semua (--force)") {
        dialog(
          "Render ulang semua?",
          "Klip yang sudah ada akan ditimpa. Ini berguna sesudah kamu mengubah gaya caption, " +
            "watermark, atau suntingan kandidatnya.",
          "Ya, render ulang",
        ) { render(jobId, allIds, force = true) }
      }.top(8))
    }
    again.addView(smallButton("Kembali ke Usulan Momen") { goTo("kandidat") }.top(8))
    content.addView(again.top(14))
  }

  /** Sampul ditampilkan hanya kalau berkasnya benar terbaca; kalau tidak,
   *  kotaknya tetap disembunyikan dan path-nya saja yang tampil. */
  private fun loadThumbnail(path: String, image: ImageView) {
    Thread {
      val bitmap = try {
        val f = File(path)
        if (f.exists() && f.canRead()) {
          val opts = BitmapFactory.Options().apply { inSampleSize = 2 }
          BitmapFactory.decodeFile(path, opts)
        } else {
          UriPaths.shareableUri(this, path)?.let { uri ->
            contentResolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it) }
          }
        }
      } catch (_: Exception) { null }
      if (bitmap != null) runOnUiThread {
        image.setImageBitmap(bitmap); image.visibility = View.VISIBLE
      }
    }.start()
  }

  private fun openClip(clip: Clip) {
    withClipUri(clip) { uri ->
      try {
        startActivity(Intent(Intent.ACTION_VIEW).apply {
          setDataAndType(uri, "video/*")
          addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        })
      } catch (_: Exception) {
        dialog("Tidak Ada Pemutar Video", "Android tidak menemukan aplikasi pemutar untuk klip ini.\n\n${clip.path}")
      }
    }
  }

  private fun shareClip(clip: Clip) {
    withClipUri(clip) { uri ->
      try {
        startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).apply {
          type = "video/*"
          putExtra(Intent.EXTRA_STREAM, uri)
          if (clip.metadataCaption.isNotBlank()) putExtra(Intent.EXTRA_TEXT, clip.metadataCaption)
          addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        }, "Bagikan klip ke aplikasi resmi"))
      } catch (_: Exception) {
        toast("Tidak ada aplikasi yang bisa menerima video ini.")
      }
    }
  }

  /** MediaStore kadang belum tahu berkas yang baru dibuat Termux, jadi minta
   *  pemindaian dulu sebelum menyerah. Menyerahnya pun terus terang. */
  private fun withClipUri(clip: Clip, use: (Uri) -> Unit) {
    UriPaths.shareableUri(this, clip.path)?.let { use(it); return }
    toast("Meminta Android memindai berkasnya dulu…")
    UriPaths.scan(this, listOf(clip.path)) {
      runOnUiThread {
        val uri = UriPaths.shareableUri(this, clip.path)
        if (uri != null) use(uri) else dialog(
          "Klip Belum Bisa Dibuka dari Sini",
          "Berkasnya ada menurut skrip, tetapi Android belum memberikannya ke aplikasi ini — " +
            "biasanya izin baca video belum aktif, atau MediaStore belum memindai foldernya. " +
            "Buka lewat pengelola berkas dengan path ini:\n\n${clip.path}",
          "Salin path",
        ) { copy(clip.path, "Path klip disalin.") }
      }
    }
  }

  // --------------------------------------------------------------- perintah

  private fun sendScript(jobId: String, what: String, args: List<String>, stage: String, message: String) {
    // Status lokal dulu, supaya layar langsung menunjukkan ada yang jalan.
    // Kabar skrip yang pertama datang akan menimpanya.
    store.rememberPending(jobId, what)
    store.setLocalEvent(JobEvent(
      jobId, "running", stage, message, -1,
      """{"phase":"$what","indeterminate":true,"elapsed_s":0}""",
      System.currentTimeMillis(),
    ))
    rebuildAll(keepScroll = true)
    when (val r = TermuxRunner.runScript(this, jobId, what, args, stage, message)) {
      is Launch.Ok -> Unit // status lokal sudah tampil; kabar berikutnya dari skrip
      is Launch.Fail -> {
        store.setLocalEvent(JobEvent(jobId, "error", r.title, r.message, -1, "", System.currentTimeMillis()))
        rebuildAll(keepScroll = true)
        launchFail(r)
      }
    }
  }

  private fun launchFail(r: Launch.Fail) {
    val b = AlertDialog.Builder(this).setTitle(r.title)
      .setMessage(r.message + "\n\n" + r.preview)
      .setNegativeButton("Tutup", null)
    if (r.needsPermission) b.setPositiveButton("Minta Izin") { _, _ ->
      requestPermissions(arrayOf(TermuxRunner.PERMISSION_RUN_COMMAND), REQ_PERM)
    }
    if (r.needsTermux) b.setPositiveButton("Buka F-Droid") { _, _ -> TermuxRunner.openFDroid(this) }
    b.show()
  }

  override fun onRequestPermissionsResult(code: Int, perms: Array<out String>, results: IntArray) {
    super.onRequestPermissionsResult(code, perms, results)
    rebuildAll(keepScroll = true)
  }

  // ----------------------------------------------------------------- widget

  private fun header(): View = LinearLayout(this).apply {
    orientation = LinearLayout.VERTICAL
    setPadding(dp(16), dp(16), dp(16), dp(2))
    addView(text("TerClipper", 26f, TEXT, bold = true))
    addView(text("Klip pendek dari film, podcast, dan kajian. AI mengusulkan, kamu yang memilih.", 13f, MUTED))
  }

  private fun buildNav() {
    navBox.removeAllViews()
    val candidates = Payloads.candidates(store.candidatesJson).candidates.size
    val clips = Payloads.done(store.doneJson).clips.size
    listOf(
      "beranda" to "Beranda",
      "pengaturan" to "Atur",
      "kandidat" to if (candidates > 0) "Momen ($candidates)" else "Momen",
      "hasil" to if (clips > 0) "Hasil ($clips)" else "Hasil",
    ).forEach { (id, label) ->
      navBox.addView(Button(this).apply {
        this.text = label
        textSize = 14f
        isAllCaps = false
        setTextColor(if (screen == id) Color.parseColor("#04211C") else MUTED)
        typeface = if (screen == id) Typeface.DEFAULT_BOLD else Typeface.DEFAULT
        background = rounded(if (screen == id) ACCENT else CARD, BORDER, 12)
        setPadding(dp(4), dp(8), dp(4), dp(8))
        setOnClickListener { goTo(id) }
      }, LinearLayout.LayoutParams(0, dp(48), 1f).apply { rightMargin = dp(6) })
    }
  }

  private fun section(title: String): View =
    text(title, 20f, TEXT, bold = true).apply { setPadding(0, dp(18), 0, dp(8)) }

  private fun card(border: Int = BORDER): LinearLayout = LinearLayout(this).apply {
    orientation = LinearLayout.VERTICAL
    background = rounded(CARD, border, 16)
    setPadding(dp(16), dp(14), dp(16), dp(14))
  }

  private fun innerCard(): LinearLayout = LinearLayout(this).apply {
    orientation = LinearLayout.VERTICAL
    background = rounded(CARD2, BORDER, 12)
    setPadding(dp(12), dp(10), dp(12), dp(10))
  }

  private fun checkLine(ok: Boolean, label: String): View = LinearLayout(this).apply {
    orientation = LinearLayout.HORIZONTAL
    setPadding(0, dp(3), 0, dp(3))
    addView(text(if (ok) "✓" else "!", 15f, if (ok) GREEN else AMBER, bold = true),
      LinearLayout.LayoutParams(dp(22), WRAP))
    addView(text(label, 14f, if (ok) TEXT else MUTED), LinearLayout.LayoutParams(0, WRAP, 1f))
  }

  private fun labelled(label: String, value: String): View = LinearLayout(this).apply {
    orientation = LinearLayout.VERTICAL
    setPadding(0, dp(8), 0, 0)
    addView(text(label.uppercase(Locale.forLanguageTag("id-ID")), 11f, MUTED, bold = true))
    addView(text(value, 15f, TEXT).top(2))
  }

  private fun choice(selected: Boolean, label: String, note: String, onPick: () -> Unit): View =
    LinearLayout(this).apply {
      orientation = LinearLayout.HORIZONTAL
      gravity = Gravity.CENTER_VERTICAL
      background = rounded(if (selected) Color.parseColor("#0E2B27") else CARD2, if (selected) ACCENT else BORDER, 12)
      setPadding(dp(12), dp(10), dp(12), dp(10))
      isClickable = true
      setOnClickListener { onPick() }
      addView(text(if (selected) "●" else "○", 18f, if (selected) ACCENT else MUTED, bold = true),
        LinearLayout.LayoutParams(dp(28), WRAP))
      addView(LinearLayout(this@MainActivity).apply {
        orientation = LinearLayout.VERTICAL
        addView(text(label, 16f, TEXT, bold = true))
        if (note.isNotBlank()) addView(text(note, 13f, MUTED).top(2))
      }, LinearLayout.LayoutParams(0, WRAP, 1f))
    }

  private fun chipRow(options: List<String>, selected: String, onPick: (String) -> Unit): View =
    LinearLayout(this).apply {
      orientation = LinearLayout.HORIZONTAL
      options.forEach { o ->
        addView(Button(this@MainActivity).apply {
          text = o; textSize = 15f; isAllCaps = false
          setTextColor(if (o == selected) Color.parseColor("#04211C") else TEXT)
          typeface = Typeface.DEFAULT_BOLD
          background = rounded(if (o == selected) ACCENT else CARD2, BORDER, 12)
          setOnClickListener { onPick(o) }
        }, LinearLayout.LayoutParams(0, dp(52), 1f).apply { rightMargin = dp(8) })
      }
    }

  private fun switchRow(label: String, note: String, on: Boolean, onChange: (Boolean) -> Unit): View =
    LinearLayout(this).apply {
      orientation = LinearLayout.HORIZONTAL
      gravity = Gravity.CENTER_VERTICAL
      addView(LinearLayout(this@MainActivity).apply {
        orientation = LinearLayout.VERTICAL
        addView(text(label, 16f, TEXT, bold = true))
        addView(text(note, 13f, MUTED).top(2))
      }, LinearLayout.LayoutParams(0, WRAP, 1f))
      addView(Switch(this@MainActivity).apply {
        isChecked = on
        setOnCheckedChangeListener { _, v -> onChange(v) }
      })
    }

  /** Tombol perintah: mati selama ada proses jalan, alasannya ada di kotak status. */
  private fun actionButton(label: String, primary: Boolean = false, onClick: () -> Unit): Button =
    bigButton(label, primary, onClick).apply { if (busy) isEnabled = false }

  private fun bigButton(label: String, primary: Boolean = false, onClick: () -> Unit): Button =
    Button(this).apply {
      text = label
      textSize = 16f
      isAllCaps = false
      typeface = Typeface.DEFAULT_BOLD
      minHeight = dp(58)
      setPadding(dp(12), dp(12), dp(12), dp(12))
      setTextColor(if (primary) Color.parseColor("#04211C") else TEXT)
      background = rounded(if (primary) ACCENT else CARD2, if (primary) ACCENT else BORDER, 14)
      setOnClickListener { onClick() }
      // Tombol mati harus kelihatan mati, bukan diam membisu.
      post { alpha = if (isEnabled) 1f else 0.42f }
    }

  private fun smallButton(label: String, onClick: () -> Unit): Button = Button(this).apply {
    text = label
    textSize = 14f
    isAllCaps = false
    minHeight = dp(48)
    setPadding(dp(10), dp(8), dp(10), dp(8))
    setTextColor(ACCENT)
    background = rounded(CARD2, BORDER, 12)
    setOnClickListener { onClick() }
  }

  private fun field(label: String, value: String, hint: String, onChange: (String) -> Unit): View =
    LinearLayout(this).apply {
      orientation = LinearLayout.VERTICAL
      setPadding(0, dp(14), 0, 0)
      addView(text(label, 14f, TEXT, bold = true))
      addView(editText(value, hint).apply {
        addTextChangedListener(simpleWatcher { onChange(it) })
      }.top(4))
    }

  private fun editText(value: String, hint: String): EditText = EditText(this).apply {
    setText(value)
    this.hint = hint
    textSize = 15f
    setTextColor(TEXT)
    setHintTextColor(Color.parseColor("#5D7183"))
    background = rounded(CARD2, BORDER, 12)
    setPadding(dp(12), dp(12), dp(12), dp(12))
    minHeight = dp(54)
  }

  private fun simpleWatcher(onText: (String) -> Unit) = object : TextWatcher {
    override fun beforeTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) = Unit
    override fun onTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) = Unit
    override fun afterTextChanged(s: Editable?) { onText(s?.toString().orEmpty()) }
  }

  private fun text(s: String, size: Float, color: Int, bold: Boolean = false, mono: Boolean = false): TextView =
    TextView(this).apply {
      text = s
      textSize = size
      setTextColor(color)
      setLineSpacing(0f, 1.15f)
      typeface = when {
        mono -> Typeface.MONOSPACE
        bold -> Typeface.DEFAULT_BOLD
        else -> Typeface.DEFAULT
      }
    }

  private fun rounded(fill: Int, border: Int, radius: Int): GradientDrawable = GradientDrawable().apply {
    shape = GradientDrawable.RECTANGLE
    setColor(fill)
    setStroke(dp(1), border)
    cornerRadius = dp(radius).toFloat()
  }

  private fun <T : View> T.top(margin: Int): T = apply {
    val lp = (layoutParams as? LinearLayout.LayoutParams) ?: LinearLayout.LayoutParams(MATCH, WRAP)
    lp.topMargin = dp(margin)
    layoutParams = lp
  }

  private fun dp(v: Int): Int = (v * resources.displayMetrics.density).toInt()
  private fun toast(s: String) = Toast.makeText(this, s, Toast.LENGTH_LONG).show()

  private fun copy(s: String, note: String) {
    (getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager)
      .setPrimaryClip(ClipData.newPlainText("TerClipper", s))
    toast(note)
  }

  private fun dialog(title: String, message: String, positive: String? = null, onPositive: (() -> Unit)? = null) {
    val b = AlertDialog.Builder(this).setTitle(title).setMessage(message)
    if (positive != null) {
      b.setPositiveButton(positive) { _, _ -> onPositive?.invoke() }
      b.setNegativeButton("Batal", null)
    } else b.setPositiveButton("Mengerti", null)
    b.show()
  }

  private fun clock(ms: Long): String =
    if (ms <= 0) "—" else SimpleDateFormat("HH:mm:ss", Locale.US).format(Date(ms))

  private fun clockFull(ms: Long): String =
    if (ms <= 0) "—" else SimpleDateFormat("d MMM HH:mm", Locale.forLanguageTag("id-ID")).format(Date(ms))

  private fun formatElapsed(seconds: Long): String = when {
    seconds < 60 -> "$seconds detik"
    seconds < 3600 -> "${seconds / 60} menit ${seconds % 60} detik"
    else -> "${seconds / 3600} jam ${(seconds % 3600) / 60} menit"
  }

  private companion object {
    const val MATCH = ViewGroup.LayoutParams.MATCH_PARENT
    const val WRAP = ViewGroup.LayoutParams.WRAP_CONTENT
    const val REQ_FOLDER = 11
    const val REQ_VIDEO = 12
    const val REQ_SUBTITLE = 13
    const val REQ_MUSIC = 14
    const val REQ_PERM = 21
    const val STALE_MS = 5 * 60 * 1000L
    val VIDEO_EXTS = setOf("mp4", "mkv", "webm", "mov", "avi", "m4v", "ts")
    val SUBTITLE_EXTS = setOf("srt", "ass", "ssa", "vtt")
    val BG = Color.parseColor("#090C10")
    val CARD = Color.parseColor("#121A24")
    val CARD2 = Color.parseColor("#0D131A")
    val BORDER = Color.parseColor("#223044")
    val TEXT = Color.parseColor("#E6EDF3")
    val MUTED = Color.parseColor("#9FB0C0")
    val ACCENT = Color.parseColor("#2DD4BF")
    val GREEN = Color.parseColor("#34D399")
    val AMBER = Color.parseColor("#FBBF24")
    val RED = Color.parseColor("#F87171")
  }
}
