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
import android.content.res.Configuration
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
import android.widget.FrameLayout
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
 * ramping dan tidak bergantung jaringan. Rupanya sistem desain bersama
 * keluarga Ter (lihat TerDesign.kt): hijau sangat gelap, kartu kaca, satu
 * gradasi limau-toska. Tata letaknya khusus tablet Tab A9+ — landscape
 * memakai rel navigasi kiri dan isi dua kolom, portrait memakai navigasi
 * bawah mengambang — bukan tata letak HP yang ditarik lebar.
 *
 * Yang penting di sini tetap bukan hiasannya: AI hanya mengusulkan momen,
 * ulil yang memilih, dan setiap persen yang tampil datang dari broadcast
 * skrip atau riwayat pekerjaan yang benar tercatat. Tahap yang tidak bisa
 * diukur menampilkan indikator menunggu plus penghitung waktu, bukan persen
 * karangan, dan cincin tanpa data menulis "belum ada data".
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
  /** Landscape tablet: rel kiri + dua kolom. Ditentukan sekali di onCreate;
   *  memutar tablet membuat ulang activity, dan keadaannya ada di Store. */
  private var wide = false
  // Rincian yang sedang dibuka ketukan. Sengaja hanya di ingatan: ini soal
  // apa yang sedang dilihat, bukan data pekerjaan.
  private var focusedCandidate = 0
  private var manualOpen: Boolean? = null
  private var selftestOpen = false
  private var notesOpen = false
  private val clipDetailOpen = mutableSetOf<String>()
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

    // Tablet, bukan HP yang ditarik: landscape yang benar lebar dapat rel
    // navigasi kiri dan isi dua kolom, portrait dapat navigasi bawah
    // mengambang seperti gambar acuan. Ambang 840dp menjaga jendela sempit
    // (layar belah) tetap memakai bentuk portrait yang rapi.
    val config = resources.configuration
    wide = config.orientation == Configuration.ORIENTATION_LANDSCAPE &&
      config.screenWidthDp >= 840

    statusBox = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
    content = LinearLayout(this).apply {
      orientation = LinearLayout.VERTICAL
      setPadding(0, dp(6), 0, dp(40))
    }
    scroll = ScrollView(this).apply {
      isFillViewport = true
      isVerticalScrollBarEnabled = false
      addView(content, ViewGroup.LayoutParams(MATCH, WRAP))
    }
    navBox = LinearLayout(this).apply {
      orientation = if (wide) LinearLayout.VERTICAL else LinearLayout.HORIZONTAL
    }

    val main = LinearLayout(this).apply {
      orientation = LinearLayout.VERTICAL
      if (!wide) addView(header())
      addView(statusBox)
      addView(scroll, LinearLayout.LayoutParams(MATCH, 0, 1f))
    }
    val shell = if (wide) {
      LinearLayout(this).apply {
        orientation = LinearLayout.HORIZONTAL
        setPadding(dp(18), dp(18), dp(22), dp(18))
        addView(rail(), LinearLayout.LayoutParams(dp(238), MATCH).apply { rightMargin = dp(22) })
        addView(main, LinearLayout.LayoutParams(0, MATCH, 1f))
      }
    } else {
      LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        setPadding(dp(22), dp(14), dp(22), dp(16))
        addView(main, LinearLayout.LayoutParams(MATCH, 0, 1f))
        // Navigasi bawah mengambang: kartu kaca membulat yang terpisah dari
        // tepi layar, persis gambar acuan.
        addView(LinearLayout(this@MainActivity).apply {
          orientation = LinearLayout.VERTICAL
          background = rounded(CARD, BORDER, 34)
          setPadding(dp(10), dp(10), dp(10), dp(10))
          elevation = dp(6).toFloat()
          addView(navBox)
        }, LinearLayout.LayoutParams(MATCH, WRAP).apply { topMargin = dp(10) })
      }
    }
    setContentView(FrameLayout(this).apply {
      addView(GlowBackground(this@MainActivity), FrameLayout.LayoutParams(MATCH, MATCH))
      addView(shell, FrameLayout.LayoutParams(MATCH, MATCH))
    })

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
          titleRow.addView(ProgressBar(this).apply { isIndeterminate = true; indeterminateTintList = android.content.res.ColorStateList.valueOf(Ter.TEAL) },
            LinearLayout.LayoutParams(dp(30), dp(30)).apply { rightMargin = dp(10) })
        }
        titleRow.addView(
          text(e.stage.ifBlank { "Sedang bekerja" }, 19f, TEXT, bold = true),
          LinearLayout.LayoutParams(0, WRAP, 1f),
        )
        box.addView(titleRow)
        if (e.message.isNotBlank()) box.addView(text(e.message, 16f, MUTED).top(4))

        if (info.isRender) {
          val clipLabel = "Klip ${info.clipIndex.coerceAtLeast(1)} dari ${info.clipTotal}" +
            if (info.candidateId > 0) " (kandidat ${info.candidateId})" else ""
          val bars = col().apply {
            addView(progressRow(clipLabel, info.clipPercent))
            addView(progressRow("Keseluruhan antrean", info.overallPercent))
            if (info.clipPercent < 0 && info.overallPercent < 0) {
              addView(waitingRow("Menyiapkan klip ini; persen ffmpeg belum ada."))
            }
          }
          // Cincinnya hanya muncul bila persen antreannya benar datang dari
          // ffmpeg. Sebelum kabar pertama itu, tidak ada cincin kosong yang
          // berpura-pura jadi 0%.
          if (info.overallPercent >= 0) {
            box.addView(LinearLayout(this).apply {
              orientation = LinearLayout.HORIZONTAL
              gravity = Gravity.CENTER_VERTICAL
              addView(ringWithCenter(info.overallPercent.coerceIn(0, 100), 132, "antrean"),
                LinearLayout.LayoutParams(dp(132), dp(132)).apply { rightMargin = dp(20) })
              addView(bars, LinearLayout.LayoutParams(0, WRAP, 1f))
            }.top(10))
          } else box.addView(bars)
        } else if (!info.indeterminate && info.overallPercent >= 0) {
          box.addView(progressRow("Kemajuan", info.overallPercent))
        } else {
          box.addView(text(
            "Tahap ini tidak bisa diukur persennya, jadi tidak ada angka karangan di sini.",
            16f, MUTED,
          ).top(6))
        }
        timerText = text(timerLabel(e, info), 16f, MUTED).top(8)
        box.addView(timerText)
        box.addView(text("Tombol perintah dimatikan selama proses ini jalan.", 16f, AMBER).top(4))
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
        box.addView(statusChip("GAGAL", RED, Ter.RED_CHIP))
        box.addView(text("Ada yang gagal" + if (e.stage.isNotBlank()) " — ${e.stage}" else "", 18f, RED, bold = true).top(10))
        box.addView(text(e.message.ifBlank { "Skrip tidak mengirim pesan." }, 16f, TEXT).top(4))
        box.addView(text("Kabar ${clock(e.receivedAt)} · job ${e.jobId}", 14f, MUTED).top(6))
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
        if (e.message.isNotBlank()) box.addView(text(e.message, 16f, TEXT).top(4))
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
          box.addView(text(e.message, 16f, MUTED).top(4))
        }
        box.addView(text("Kabar ${clock(e.receivedAt)}", 14f, MUTED).top(4))
      }
    }
    statusBox.addView(box)
  }

  private fun waitingRow(note: String): View = LinearLayout(this).apply {
    orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL
    setPadding(0, dp(8), 0, 0)
    addView(ProgressBar(this@MainActivity).apply { isIndeterminate = true; indeterminateTintList = android.content.res.ColorStateList.valueOf(Ter.TEAL) },
      LinearLayout.LayoutParams(dp(26), dp(26)).apply { rightMargin = dp(10) })
    addView(text(note, 16f, MUTED), LinearLayout.LayoutParams(0, WRAP, 1f))
  }

  private fun progressRow(label: String, percent: Int): View = LinearLayout(this).apply {
    orientation = LinearLayout.VERTICAL
    setPadding(0, dp(10), 0, 0)
    addView(LinearLayout(this@MainActivity).apply {
      orientation = LinearLayout.HORIZONTAL
      addView(text(label, 16f, TEXT, bold = true), LinearLayout.LayoutParams(0, WRAP, 1f))
      addView(text(if (percent >= 0) "${percent.coerceIn(0, 100)}%" else "belum terukur", 16f, ACCENT, bold = true))
    })
    addView(ProgressBar(this@MainActivity, null, android.R.attr.progressBarStyleHorizontal).apply {
      max = 100
      isIndeterminate = percent < 0
      progressDrawable = Ter.progressDrawable(dp(7).toFloat())
      indeterminateTintList = android.content.res.ColorStateList.valueOf(Ter.TEAL)
      if (percent >= 0) progress = percent.coerceIn(0, 100)
    }, LinearLayout.LayoutParams(MATCH, dp(14)).apply { topMargin = dp(6) })
  }

  // --------------------------------------------------------------- beranda

  /**
   * Keadaan dalam sekali lihat: cincin keberhasilan dari riwayat pekerjaan
   * yang benar berakhir (dengan pecahannya, supaya persennya bisa
   * dipercaya), lalu angka usulan dan klip terakhir. Belum ada data berarti
   * cincin redup dan tulisan "belum ada data" — bukan 0%, dan angka yang
   * belum pernah ada ditulis "—", bukan nol karangan.
   */
  private fun homeSummary(): View {
    val history = store.jobHistory
    val ring = card().apply {
      addView(text("Keberhasilan pekerjaan", 16f, MUTED, bold = true))
      addView(LinearLayout(this@MainActivity).apply {
        orientation = LinearLayout.HORIZONTAL
        gravity = Gravity.CENTER_VERTICAL
        addView(
          ringWithCenter(history.percent, 168, if (history.percent == null) "belum ada data" else ""),
          LinearLayout.LayoutParams(dp(168), dp(168)).apply { rightMargin = dp(18) },
        )
        addView(col().apply {
          if (history.percent == null) {
            addView(text("Belum ada pekerjaan yang berakhir dan tercatat.", 16f, TEXT, bold = true))
            addView(text(
              "Analisis atau render pertamamu akan jadi catatan pertamanya; cek " +
                "kesiapan dan pencarian hasil tidak ikut persen ini, sama seperti " +
                "di TerIntegrasi. Riwayat ini mulai dicatat di v1.2.0, jadi " +
                "pekerjaan sebelum itu tidak dikarang mundur.",
              16f, MUTED,
            ).top(6))
          } else {
            addView(text(history.fraction, 20f, TEXT, bold = true))
            addView(text("${history.done} selesai · ${history.failed} gagal", 16f, MUTED).top(6))
            addView(text(
              "Analisis dan render yang berakhir dan tercatat sejak v1.2.0. Cek " +
                "kesiapan dan pencarian hasil tidak ikut sejak v1.3.0, sama seperti " +
                "kontrak TerIntegrasi; catatan lama yang sudah tersimpan tidak " +
                "dihitung ulang. Satu job dihitung sekali dengan keadaan " +
                "terakhirnya; yang masih berjalan tidak masuk hitungan.",
              16f, MUTED,
            ).top(6))
          }
        }, LinearLayout.LayoutParams(0, WRAP, 1f))
      }.top(10))
    }

    val candidates = Payloads.candidates(store.candidatesJson).candidates
    val done = Payloads.done(store.doneJson)
    val src = store.source
    val stats = listOf<View>(
      statCard(
        "Usulan momen",
        if (store.candidatesJson.isBlank()) "—" else "${candidates.size}",
        when {
          store.candidatesJson.isBlank() -> "Belum ada usulan. Pilih sumber, lalu minta usulan dari AI."
          candidates.isEmpty() -> "Analisis terakhir tidak mengusulkan momen."
          else -> "${store.selection(store.candidatesJobId).size} dipilih untuk dirender"
        },
      ),
      statCard(
        "Klip render terakhir",
        if (store.doneJson.isBlank()) "—" else "${done.clips.size}",
        when {
          store.doneJson.isBlank() -> "Belum ada render yang selesai."
          done.failures.isNotEmpty() -> "${done.failures.size} gagal di antrean itu; sebabnya di layar Hasil."
          else -> "Semua klip antrean itu jadi."
        },
      ),
    )
    val source = card(if (src.isReady) BORDER else AMBER).apply {
      addView(text("Sumber sekarang", 16f, MUTED, bold = true))
      addView(text(if (src.isReady) "Siap" else "Belum lengkap", 32f, TEXT, bold = true).top(4))
      addView(text(
        if (src.isReady) src.summary
        else "Perlu folder hasil, atau video beserta subtitlenya.",
        16f, MUTED,
      ).top(4))
    }

    return if (wide) LinearLayout(this).apply {
      orientation = LinearLayout.HORIZONTAL
      addView(ring, LinearLayout.LayoutParams(0, WRAP, 1.35f).apply { rightMargin = dp(16) })
      addView(col().apply {
        addView(grid(stats))
        addView(source.top(16))
      }, LinearLayout.LayoutParams(0, WRAP, 1.65f))
    } else col().apply {
      addView(ring)
      addView(grid(stats).top(16))
      addView(source.top(16))
    }
  }

  private fun screenHome() {
    val status = TermuxRunner.checkStatus(this)
    val scripts = try { TermuxRunner.assetScriptNames(this) } catch (_: Exception) { emptyList() }

    content.addView(homeSummary().top(14))
    // Kesiapan di kiri, sumber di kanan saat landscape; bertumpuk di portrait.
    val left = col(); val right = col()
    left.addView(section("1 · Kesiapan"))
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
    if (status.installed) ready.addView(smallButton("Buka Termux") {
      if (!TermuxRunner.openTermux(this)) toast("Termux tidak bisa dibuka dari sini.")
    }.top(8))
    ready.addView(text(
      "Kalau Termux menolak perintah, biasanya allow-external-apps belum aktif. " +
        "Salin perintah di atas, tempel sekali di Termux, selesai.",
      16f, MUTED,
    ).top(6))
    if (store.selftestText.isNotBlank()) {
      // Rincian panjangnya di balik ketukan; keadaan ringkasnya sudah di
      // baris centang di atas.
      ready.addView(toggleRow(
        "Hasil cek kesiapan terakhir (${clockFull(store.selftestAt)})", selftestOpen,
      ) { selftestOpen = !selftestOpen; rebuildAll(keepScroll = true) }.top(12))
      if (selftestOpen) ready.addView(text(store.selftestText, 14f, MUTED, mono = true).top(4))
    }
    left.addView(ready)

    right.addView(section("2 · Pilih sumbernya"))
    val find = card()
    find.addView(text(
      "TerClipper bisa memotong hasil TermuxTube, atau video lain yang punya subtitle " +
        "bertimestamp — film, podcast, kajian, dokumentasi.",
      16f, MUTED,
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
        16f, MUTED,
      ).top(10))
    }
    folders.forEach { f ->
      val c = innerCard()
      c.addView(text(f.displayTitle, 17f, TEXT, bold = true))
      if (f.path.isNotBlank()) c.addView(text(f.path, 14f, MUTED, mono = true).top(2))
      c.addView(text(
        listOfNotNull(
          f.video.takeIf { it.isNotBlank() }?.let { "video: ${it.substringAfterLast('/')}" },
          f.subtitle.takeIf { it.isNotBlank() }?.let { "subtitle: ${it.substringAfterLast('/')}" },
          if (f.hasMetadata) "ada metadata" else "tanpa metadata",
        ).joinToString(" · "),
        16f, MUTED,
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
    right.addView(find)

    val manual = card()
    // Isian manual terbuka sendiri kalau belum ada daftar hasil — saat itu
    // ia jalan utamanya. Kalau daftarnya sudah ada, ia menunggu di balik
    // ketukan supaya kolomnya tidak panjang berantakan.
    val manualShown = manualOpen ?: folders.isEmpty()
    manual.addView(toggleRow("Atau isi sendiri", manualShown) {
      manualOpen = !manualShown; rebuildAll(keepScroll = true)
    })
    if (manualShown) {
      manual.addView(text(
        "Isi folder hasil, atau video dan subtitle-nya. Termux butuh path sungguhan, " +
          "contohnya /storage/emulated/0/Download/TermuxTube/judul-film. Tombol pilih " +
          "membantu, tetapi pemilih Android kadang tidak memberi path; kalau begitu aplikasi " +
          "bilang terus terang dan isian manual ini yang dipakai.",
        16f, MUTED,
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
    }
    right.addView(manual.top(16))

    val src = store.source
    val next = card(if (src.isReady) ACCENT else BORDER)
    next.addView(text(
      if (src.isReady) "Sumber siap: ${src.summary}"
      else "Sumber belum lengkap — perlu folder hasil, atau video beserta subtitlenya.",
      16f, if (src.isReady) TEXT else AMBER, bold = true,
    ))
    next.addView(bigButton("Lanjut: Atur Klipnya", primary = true) { goTo("pengaturan") }.top(10))
    right.addView(next.top(16))
    content.addView(columns(1f to left, 1.15f to right))
  }

  // ------------------------------------------------------------ pengaturan

  private fun screenSettings() {
    val s = store.settings
    val src = store.source
    content.addView(section("Pengaturan klip"))
    content.addView(card().apply {
      addView(text(
        if (src.isReady) "Sumber: ${src.summary}" else "Sumber belum dipilih. Kembali ke Beranda dulu.",
        16f, if (src.isReady) TEXT else AMBER, bold = true,
      ))
      if (!src.isReady) addView(smallButton("Ke Beranda") { goTo("beranda") }.top(8))
    })

    // Bentuk klipnya di kiri, AI dan hasil di kanan. Pilihan pendek jadi pil
    // tersegmentasi dengan keterangan pilihan aktifnya saja di bawah, jadi
    // lima preset tidak lagi lima kartu bertumpuk — tetapi tidak ada
    // keterangan yang hilang, ia hanya mengikuti pilihanmu.
    val left = col(); val right = col()

    left.addView(section("Profil konten"))
    left.addView(card().apply {
      addView(segmented(Profiles.ALL.map { p ->
        Triple(p.id, if (p.id == "dokumentasi") "Dokumentasi" else p.label, p.id == s.profile)
      }) { id ->
        // Ganti profil menyetel gaya caption bawaannya; sesudah itu bebas diubah.
        val p = Profiles.byId(id)
        store.settings = store.settings.copy(profile = p.id, captionStyle = p.defaultCaption)
        rebuildAll(keepScroll = true)
      })
      val p = Profiles.byId(s.profile)
      addView(text(p.label, 18f, TEXT, bold = true).top(14))
      addView(text(p.note, 16f, MUTED).top(4))
      addView(text(
        "Profil itu titik awal, bukan kunci. Preset dan gaya di bawah tetap bisa kamu ubah.",
        16f, MUTED,
      ).top(10))
    })

    left.addView(section("Preset platform"))
    left.addView(card().apply {
      val short = mapOf(
        "tiktok" to "TikTok", "reels" to "Reels", "shorts" to "Shorts",
        "facebook" to "Facebook", "x" to "X",
      )
      addView(segmented(Presets.ALL.map { p ->
        Triple(p.id, short[p.id] ?: p.label, p.id == s.preset)
      }) { id ->
        store.settings = store.settings.copy(preset = id); rebuildAll(keepScroll = true)
      })
      val p = Presets.byId(s.preset)
      addView(text("${p.label} · ${p.aspect} · ${p.duration}", 18f, TEXT, bold = true).top(14))
      addView(text(p.note, 16f, MUTED).top(4))
      addView(text(
        "Rentang durasi preset ini tidak pernah dilanggar diam-diam.",
        16f, MUTED,
      ).top(10))
      if (s.preset == "x") {
        addView(text("Rasio untuk X", 16f, TEXT, bold = true).top(16))
        addView(segmented(Presets.X_ASPECTS.map { Triple(it, it, it == s.xAspect) }) {
          store.settings = store.settings.copy(xAspect = it); rebuildAll(keepScroll = true)
        }.top(8))
      }
    })

    left.addView(section("Gaya caption dan bingkai"))
    left.addView(card().apply {
      addView(segmented(CaptionStyles.ALL.map { c ->
        Triple(c.id, c.label, c.id == s.captionStyle)
      }) { id ->
        store.settings = store.settings.copy(captionStyle = id); rebuildAll(keepScroll = true)
      })
      val c = CaptionStyles.byId(s.captionStyle)
      addView(text("Caption ${c.label}", 18f, TEXT, bold = true).top(14))
      addView(text(c.note, 16f, MUTED).top(4))
      addView(text("Bingkai", 16f, TEXT, bold = true).top(18))
      addView(segmented(listOf(
        Triple("blur", "Latar buram", s.frame == "blur"),
        Triple("crop", "Potong tengah", s.frame == "crop"),
      )) { id ->
        store.settings = store.settings.copy(frame = id); rebuildAll(keepScroll = true)
      }.top(8))
      addView(text(
        if (s.frame == "crop") {
          "Penuh layar, tetapi sisi kiri-kanan terbuang. Cocok kalau subjeknya di tengah."
        } else {
          "Video utuh di tengah, sisanya buraman videonya sendiri. Aman untuk film lebar."
        },
        16f, MUTED,
      ).top(10))
      addView(toggleRow("Catatan jujur soal caption dan render", notesOpen) {
        notesOpen = !notesOpen; rebuildAll(keepScroll = true)
      }.top(12))
      if (notesOpen) {
        addView(text(
          "Waktu tiap baris subtitle persis dari ucapannya, tetapi pembagian kata di dalam " +
            "baris itu perkiraan proporsional — TermuxTube tidak pernah menyimpan waktu per kata " +
            "bahasa Indonesia, jadi caption tidak berpura-pura sepersis itu.",
          16f, MUTED,
        ).top(6))
        addView(text(
          "Belum ada auto-reframe mengikuti wajah atau split-screen pembicara; " +
            "di Termux hasilnya berat dan sering goyang.",
          16f, MUTED,
        ).top(10))
        addView(text(
          "TerClipper belum mengambil wake lock, jadi render panjang bergantung pada Termux " +
            "yang tetap hidup di latar. Untuk antrean banyak klip, colokkan pengisi daya dan " +
            "aktifkan Acquire wakelock di notifikasi Termux kalau tombolnya ada. Klip yang " +
            "sudah selesai tetap dilewati kalau render diulang, kecuali subtitlenya berubah " +
            "atau folder tujuannya berbeda.",
          16f, MUTED,
        ).top(10))
      }
    })

    right.addView(section("AI yang mengusulkan momen"))
    right.addView(card().apply {
      // Bukan pemilih lagi. Sakelar di TerIntegrasi menulis konfigurasi
      // bersama, ter_ai.py menyelesaikannya, dan layar ini cuma menampilkan
      // hasilnya dari Cek Kesiapan terakhir. Pilihan lokal kedua di sini
      // hanya akan diam-diam mengalahkan sakelar itu.
      val ai = AiShared.parse(store.selftestJson)
      if (ai == null) {
        addView(text("Penyedia bersama belum terbaca", 18f, TEXT, bold = true))
        addView(text(
          "Jalankan Cek Kesiapan di Beranda sesudah menyebarkan skrip. Hasilnya " +
            "menyebut penyedia dan model yang benar-benar akan dipakai, jadi " +
            "layar ini tidak perlu menebak bawaannya.",
          16f, MUTED,
        ).top(4))
      } else {
        addView(text("${ai.providerName} · ${ai.model}", 18f, TEXT, bold = true))
        addView(text(
          when {
            ai.source == "konfigurasi" ->
              "Ini pilihan sakelar penyedia AI di TerIntegrasi, dan pekerjaan " +
                "berikutnya memakainya apa adanya."
            ai.configExists ->
              "Konfigurasi bersama ada, tetapi belum menyebut penyedia utama " +
                "yang dikenal, jadi modul bersama memakai bawaannya."
            else ->
              "Sakelar TerIntegrasi belum pernah menulis konfigurasi bersama, " +
                "jadi modul bersama memakai bawaannya — sama seperti sebelum " +
                "sakelar itu ada."
          },
          16f, MUTED,
        ).top(4))
        addView(text(
          when (ai.keyPresent) {
            true -> "Key ${ai.providerName} ada di Termux."
            false -> "Key ${ai.providerName} belum ada di Termux, jadi usulan " +
              "momen belum bisa jalan. Simpan key itu di Termux, atau pindah " +
              "penyedia lewat sakelar TerIntegrasi."
            null -> "Ada tidaknya key belum ikut terbaca; Cek Kesiapan lagi."
          } + if (ai.moduleVersion.isNotBlank()) " Modul bersama ter_ai.py ${ai.moduleVersion}." else "",
          16f, if (ai.keyPresent == false) AMBER else MUTED,
        ).top(8))
        if (store.selftestAt > 0) addView(text(
          "Terbaca saat Cek Kesiapan ${clockFull(store.selftestAt)}. Kalau " +
            "sakelarnya baru kamu pindahkan, cek kesiapan lagi supaya tulisan " +
            "ini ikut berubah; pekerjaannya sendiri selalu membaca sakelar " +
            "yang paling baru.",
          16f, MUTED,
        ).top(8))
      }
      addView(text(
        "Mau ganti penyedia atau model? Tempatnya satu: sakelar penyedia AI di " +
          "TerIntegrasi. TerClipper tidak menyimpan pilihan sendiri, dan kalau " +
          "penyedia aktif kena limit, pekerjaan berhenti dengan pilihanmu — " +
          "tunggu, atau pindah lewat sakelar itu. Tidak ada pindah diam-diam " +
          "dan tidak ada rotasi key.",
        16f, MUTED,
      ).top(12))
      addView(smallButton("Buka TerIntegrasi") {
        if (!TermuxRunner.openTerIntegrasi(this@MainActivity)) {
          toast("TerIntegrasi belum terlihat terpasang. Sakelar penyedia AI ada di aplikasi itu.")
        }
      }.top(8))
      addView(text("Jumlah usulan paling banyak", 16f, TEXT, bold = true).top(16))
      addView(segmented(listOf("5", "8", "12").map {
        Triple(it, it, it == s.maxCandidates.toString())
      }) {
        store.settings = store.settings.copy(maxCandidates = it.toInt()); rebuildAll(keepScroll = true)
      }.top(8))
      addView(text(
        "API key tidak pernah diminta atau disimpan aplikasi ini. Key tinggal di Termux, " +
          "di satu tempat untuk semua aplikasi keluarga Ter.",
        16f, AMBER,
      ).top(14))
    })

    right.addView(section("Teks, suara, dan hasil"))
    right.addView(card().apply {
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
      addView(text("Tidak ada musik bawaan, urusan lisensi. Volume musik diatur di bawah vokal.", 16f, MUTED).top(6))
      addView(field("Folder hasil klip", s.outputDir, ClipSettings.DEFAULT_OUTPUT_DIR) {
        store.settings = store.settings.copy(outputDir = it)
      })
    })

    val go = card(ACCENT)
    go.addView(text(
      "AI hanya mengusulkan. Kamu yang memilih mana yang jadi klip, dan tiap usulan bisa disunting dulu.",
      16f, MUTED,
    ))
    val btn = actionButton("Minta Usulan Momen dari AI", primary = true) {
      val job = TermuxRunner.newJobId("analisis")
      sendScript(job, "analyze", TcCommands.analyze(job, store.source, store.settings),
        "Meminta usulan momen", "Perintah terkirim. Menunggu kabar pertama dari skrip.")
    }
    if (!src.isReady) {
      btn.isEnabled = false
      go.addView(text("Tombolnya mati karena sumber belum lengkap di Beranda.", 16f, AMBER).top(8))
    }
    go.addView(btn.top(12))
    if (store.candidatesJson.isNotBlank()) {
      go.addView(smallButton("Lihat Usulan Terakhir") { goTo("kandidat") }.top(8))
    }
    content.addView(columns(1f to left, 1f to right))
    content.addView(go.top(20))
  }

  // -------------------------------------------------------------- kandidat

  private fun screenCandidates() {
    val result = Payloads.candidates(store.candidatesJson)
    val jobId = store.candidatesJobId
    content.addView(section("Usulan momen"))
    if (result.candidates.isEmpty()) {
      content.addView(card().apply {
        addView(text("Belum ada usulan. Pilih sumber di Beranda, atur klipnya, lalu minta usulan dari AI.", 16f, MUTED))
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
        16f, MUTED,
      ).top(4))
      store.lastEvent?.takeIf { it.state == "candidates" && it.message.isNotBlank() }?.let {
        addView(text(it.message, 16f, AMBER).top(8))
      }
      addView(text(
        "Tidak ada yang tercentang otomatis. Ketuk satu momen untuk membaca alasannya, " +
          "centang yang kamu mau, sunting kalau titik potong atau judulnya perlu digeser.",
        16f, MUTED,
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

    // Daftar momennya ringkas, rinciannya di balik ketukan. Di landscape
    // daftar di kiri dan rincian kandidat yang sedang dibuka di kanan, jadi
    // membandingkan delapan usulan tidak berarti menggulir delapan kartu
    // panjang. Centangnya tetap di daftar: memilih tidak harus membuka dulu.
    // Kolom kanan landscape tidak boleh kosong; portrait mulai tertutup
    // semua, supaya daftarnya yang terlihat lebih dulu.
    if (wide && result.candidates.none { it.id == focusedCandidate }) {
      focusedCandidate = result.candidates.first().id
    }
    fun detail(c: Candidate): LinearLayout {
      val edit = edits[c.id]
      val start = edit?.startS ?: c.startS
      val end = edit?.endS ?: c.endS
      return card(if (c.id in selection) Ter.TEAL else BORDER).apply {
        addView(statusChip(
          if (c.id in selection) "DIPILIH UNTUK DIRENDER" else "BELUM DIPILIH",
          if (c.id in selection) Ter.TEAL else MUTED,
        ))
        addView(text((edit?.title ?: c.title) + if (edit != null) "  ·  disunting" else "",
          22f, TEXT, bold = true).top(12))
        addView(text(
          "${formatTime(start)} – ${formatTime(end)} · " +
            formatDuration(if (end > start) end - start else c.durationS) +
            if (c.score > 0) " · skor ${c.score}" else "",
          17f, Ter.TEAL, bold = true,
        ).top(6))
        if (c.hook.isNotBlank()) addView(labelled("Hook", c.hook))
        if (c.reason.isNotBlank()) addView(labelled("Kenapa dipilih", c.reason))
        if (c.previewHeadTail.isNotBlank()) {
          addView(labelled("Cuplikan awal–akhir", "“${c.previewHeadTail}”"))
        }
        val closing = edit?.closingQuestion ?: c.closingQuestion
        if (closing.isNotBlank()) addView(labelled("Pertanyaan penutup", closing))
        if (c.keywords.isNotEmpty()) addView(labelled("Kata kunci", c.keywords.joinToString(", ")))
        if (c.hashtags.isNotEmpty()) {
          addView(labelled("Hashtag",
            c.hashtags.joinToString(" ") { if (it.startsWith("#")) it else "#$it" }))
        }
        if (edit != null) addView(text(editSummary(c, edit), 16f, AMBER).top(12))
        addView(LinearLayout(this@MainActivity).apply {
          orientation = LinearLayout.HORIZONTAL
          addView(bigButton(
            if (c.id in selection) "Batalkan Pilihan Ini" else "Pilih Klip Ini",
            primary = c.id !in selection,
          ) {
            val sel = store.selection(jobId)
            if (c.id in sel) sel.remove(c.id) else sel.add(c.id)
            store.saveSelection(jobId, sel)
            rebuildAll(keepScroll = true)
          }, LinearLayout.LayoutParams(0, WRAP, 1f).apply { rightMargin = dp(10) })
          addView(bigButton("Sunting Kandidat Ini") { editDialog(jobId, c) },
            LinearLayout.LayoutParams(0, WRAP, 1f))
        }.top(18))
      }
    }

    val list = col()
    result.candidates.forEach { c ->
      val edit = edits[c.id]
      val start = edit?.startS ?: c.startS
      val end = edit?.endS ?: c.endS
      val chosen = c.id in selection
      val focused = c.id == focusedCandidate
      val box = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        background = rounded(
          if (focused) android.graphics.Color.argb(235, 0x14, 0x33, 0x28) else CARD,
          if (chosen || focused) Ter.TEAL else BORDER, 20,
        )
        setPadding(dp(16), dp(12), dp(16), dp(12))
        minimumHeight = dp(76)
        isClickable = true
        setOnClickListener {
          // Portrait: ketukan kedua pada yang sama menutup rinciannya lagi.
          focusedCandidate = if (!wide && focused) 0 else c.id
          rebuildAll(keepScroll = true)
        }
      }
      val head = LinearLayout(this).apply {
        orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL
      }
      head.addView(CheckBox(this).apply {
        isChecked = chosen
        scaleX = 1.4f; scaleY = 1.4f
        minimumWidth = dp(56); minimumHeight = dp(56)
        buttonTintList = android.content.res.ColorStateList.valueOf(Ter.TEAL)
        setOnCheckedChangeListener { _, on ->
          val sel = store.selection(jobId)
          if (on) sel.add(c.id) else sel.remove(c.id)
          store.saveSelection(jobId, sel)
          rebuildAll(keepScroll = true)
        }
      })
      head.addView(LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        addView(text((edit?.title ?: c.title) + if (edit != null) "  ·  disunting" else "",
          17f, TEXT, bold = true))
        addView(text(
          "${formatTime(start)} – ${formatTime(end)} · " +
            formatDuration(if (end > start) end - start else c.durationS) +
            if (c.score > 0) " · skor ${c.score}" else "",
          16f, Ter.TEAL, bold = true,
        ).top(2))
        if (c.hook.isNotBlank()) addView(text(c.hook, 16f, MUTED).apply {
          maxLines = 2
          ellipsize = android.text.TextUtils.TruncateAt.END
        }.top(4))
      }, LinearLayout.LayoutParams(0, WRAP, 1f))
      head.addView(text(if (focused) "▴" else "▾", 18f, MUTED, bold = true))
      box.addView(head)
      list.addView(box.top(12))
      // Portrait membuka rinciannya persis di bawah barisnya.
      if (!wide && focused) list.addView(detail(c).top(10))
    }

    if (wide) {
      val right = col()
      right.addView(text("Rincian momen", 16f, MUTED, bold = true).apply {
        setPadding(dp(4), dp(16), 0, dp(8))
      })
      result.candidates.firstOrNull { it.id == focusedCandidate }?.let { right.addView(detail(it)) }
      content.addView(columns(1f to list, 1.1f to right))
    } else content.addView(list)

    val go = card(ACCENT)
    go.addView(text(
      if (selection.isEmpty()) "Belum ada yang dipilih, jadi tombol rendernya mati."
      else "${selection.size} klip akan dirender sekali jalan sebagai antrean. " +
        "Kemajuannya tampil per klip dan keseluruhan.",
      16f, if (selection.isEmpty()) AMBER else TEXT, bold = true,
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
      16f, MUTED,
    ).top(8))
    go.addView(smallButton("Ubah Pengaturan Dulu") { goTo("pengaturan") }.top(8))
    content.addView(go.top(20))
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
    val durationText = text("", 16f, ACCENT, bold = true)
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
      form.addView(text(label, 16f, TEXT, bold = true).top(12))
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

    form.addView(text("Judul singkat di klip", 16f, TEXT, bold = true).top(14))
    val titleField = editText(existing?.title ?: c.title, "3–5 kata")
    form.addView(titleField.top(4))
    form.addView(text("Pertanyaan penutup untuk komentar", 16f, TEXT, bold = true).top(14))
    val closingField = editText(existing?.closingQuestion ?: c.closingQuestion, "mis. Kamu setuju?")
    form.addView(closingField.top(4))
    form.addView(text("Koreksi kata (satu baris satu kata)", 16f, TEXT, bold = true).top(14))
    form.addView(text("Bentuknya: salah = benar", 16f, MUTED))
    val fixesField = editText(
      existing?.let { CandidateEdit.wordFixesText(it.wordFixes) }.orEmpty(),
      "salaam = salam",
    ).apply {
      inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE
      minLines = 3; gravity = Gravity.TOP
    }
    form.addView(fixesField.top(4))
    form.addView(text("Waktu sampul (opsional, detik)", 16f, TEXT, bold = true).top(14))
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
        addView(text("Belum ada klip. Usulan momen dulu, centang yang kamu mau, lalu render.", 16f, MUTED))
        addView(bigButton("Lihat Usulan Momen", primary = true) { goTo("kandidat") }.top(12))
      })
      return
    }
    // Angka antrean ini apa adanya: yang jadi dan yang gagal sama-sama
    // terlihat, bukan persen tanpa pecahan.
    val total = d.clips.size + d.failures.size
    content.addView(grid(listOf<View>(
      statCard("Klip jadi", "${d.clips.size}",
        if (total > 0) "dari $total klip antrean terakhir" else ""),
      statCard("Gagal", "${d.failures.size}",
        if (d.failures.isEmpty()) "Tidak ada yang gagal di antrean itu."
        else "Sebabnya tertulis di bawah, per klip."),
    )))
    if (d.outputDir.isNotBlank()) {
      content.addView(card().apply {
        addView(text("Folder hasil", 16f, MUTED, bold = true))
        addView(text(d.outputDir, 14f, TEXT, mono = true).top(4))
        addView(smallButton("Salin Path Folder") { copy(d.outputDir, "Path folder disalin.") }.top(10))
      }.top(16))
    }
    if (Build.VERSION.SDK_INT >= 33 &&
      checkSelfPermission(Manifest.permission.READ_MEDIA_VIDEO) != PackageManager.PERMISSION_GRANTED
    ) {
      content.addView(card(AMBER).apply {
        addView(text(
          "Klipnya dibuat Termux di penyimpanan bersama, jadi Android minta izin baca video " +
            "sebelum aplikasi ini bisa membukanya, membagikannya, atau menampilkan sampulnya. " +
            "Tanpa izin itu pun path-nya tetap bisa disalin.",
          16f, MUTED,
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
    // Kartunya berkisi dua kolom; path dan metadata panjangnya di balik ketukan.
    val clipCards = d.clips.map { clip ->
      val box = card(if (clip.skipped) BORDER else GREEN)
      val image = ImageView(this).apply {
        adjustViewBounds = true
        scaleType = ImageView.ScaleType.CENTER_CROP
        visibility = View.GONE
        background = rounded(CARD2, BORDER, 18)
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
        16f, ACCENT, bold = true,
      ).top(2))
      if (clip.skipped) {
        box.addView(statusChip("SUDAH ADA · DILEWATI", AMBER).top(10))
        box.addView(text("Pakai Render Ulang Semua kalau mau dibuat lagi.", 16f, MUTED).top(8))
      }
      val row = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
      row.addView(bigButton("Buka Video", primary = true) { openClip(clip) },
        LinearLayout.LayoutParams(0, WRAP, 1f).apply { rightMargin = dp(8) })
      row.addView(bigButton("Bagikan") { shareClip(clip) },
        LinearLayout.LayoutParams(0, WRAP, 1f))
      box.addView(row.top(14))
      val row2 = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
      row2.addView(smallButton("Salin Path") { copy(clip.path, "Path klip disalin.") },
        LinearLayout.LayoutParams(0, WRAP, 1f).apply { rightMargin = dp(8) })
      if (clip.metadataCaption.isNotBlank()) {
        row2.addView(smallButton("Salin Caption") { copy(clip.metadataCaption, "Caption disalin.") },
          LinearLayout.LayoutParams(0, WRAP, 1f))
      }
      box.addView(row2.top(8))
      val open = clip.path in clipDetailOpen
      box.addView(toggleRow("Path dan metadata", open) {
        if (open) clipDetailOpen.remove(clip.path) else clipDetailOpen.add(clip.path)
        rebuildAll(keepScroll = true)
      }.top(8))
      if (open) {
        box.addView(text(clip.path, 14f, MUTED, mono = true).top(4))
        if (clip.thumbnail.isNotBlank()) {
          box.addView(text("sampul: ${clip.thumbnail}", 14f, MUTED, mono = true).top(6))
        }
        if (clip.metadataText.isNotBlank()) {
          box.addView(labelled("Metadata", clip.metadataText.take(900)))
        }
      }
      box
    }
    if (clipCards.isNotEmpty()) content.addView(grid(clipCards).top(16))

    if (d.failures.isNotEmpty()) {
      content.addView(section("Yang gagal"))
      content.addView(grid(d.failures.map { f ->
        card(RED).apply {
          addView(statusChip("GAGAL", RED, Ter.RED_CHIP))
          addView(text(f.title, 17f, TEXT, bold = true).top(10))
          if (f.candidateId > 0) addView(text("kandidat ${f.candidateId}", 16f, MUTED).top(2))
          addView(text(f.error, 16f, RED).top(6))
        } as View
      }))
    }

    val jobId = store.candidatesJobId.ifBlank { store.lastEvent?.jobId.orEmpty() }
    val again = card()
    again.addView(text(
      "Tidak ada unggah otomatis di sini. Tombol Bagikan hanya mengantar klipnya ke " +
        "aplikasi resmi; kamu yang menekan unggah di sana.",
      16f, MUTED,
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

  /** Kepala portrait: tanda keluarga, nama, satu kalimat peran. */
  private fun header(): View = LinearLayout(this).apply {
    orientation = LinearLayout.HORIZONTAL
    gravity = Gravity.CENTER_VERTICAL
    setPadding(dp(4), dp(8), dp(4), dp(12))
    addView(LogoView(this@MainActivity),
      LinearLayout.LayoutParams(dp(58), dp(58)).apply { rightMargin = dp(14) })
    addView(LinearLayout(this@MainActivity).apply {
      orientation = LinearLayout.VERTICAL
      addView(text("TerClipper", 30f, TEXT, bold = true))
      addView(text("AI mengusulkan momen, kamu yang memilih klipnya.", 16f, MUTED))
    }, LinearLayout.LayoutParams(0, WRAP, 1f))
  }

  /**
   * Rel navigasi kiri untuk landscape. Ramping dan tetap: tanda keluarga di
   * atas, empat langkah di tengah, dan di bawah keterangan jujur soal apa
   * yang aplikasi ini tidak lakukan — bukan tombol pajangan.
   */
  private fun rail(): View = LinearLayout(this).apply {
    orientation = LinearLayout.VERTICAL
    background = rounded(CARD, BORDER, 28)
    setPadding(dp(16), dp(20), dp(16), dp(18))
    addView(LogoView(this@MainActivity),
      LinearLayout.LayoutParams(dp(72), dp(72)).apply { gravity = Gravity.CENTER_HORIZONTAL })
    addView(text("TerClipper", 26f, TEXT, bold = true).apply { gravity = Gravity.CENTER }.top(10))
    addView(text("Klip pendek dari film, podcast, dan kajian.", 16f, MUTED).apply {
      gravity = Gravity.CENTER
    }.top(4))
    addView(navBox.top(26))
    addView(View(this@MainActivity), LinearLayout.LayoutParams(MATCH, 0, 1f))
    addView(text(
      "Tanpa internet, tanpa unggah otomatis. Pekerjaan beratnya jalan di Termux.",
      16f, DIM,
    ).top(12))
    val version = try {
      packageManager.getPackageInfo(packageName, 0).versionName.orEmpty()
    } catch (_: Exception) { "" }
    if (version.isNotBlank()) addView(text("Versi $version", 14f, DIM).top(6))
  }

  private fun buildNav() {
    navBox.removeAllViews()
    val candidates = Payloads.candidates(store.candidatesJson).candidates.size
    val clips = Payloads.done(store.doneJson).clips.size
    // Angka di navigasi hanya muncul bila datanya memang ada.
    val items = listOf(
      Triple("beranda", "⌂", "Beranda"),
      Triple("pengaturan", "⚙", "Atur"),
      Triple("kandidat", "✂", if (candidates > 0) "Momen · $candidates" else "Momen"),
      Triple("hasil", "▦", if (clips > 0) "Hasil · $clips" else "Hasil"),
    )
    items.forEach { (id, glyph, label) ->
      val active = screen == id
      val item = TextView(this).apply {
        text = if (wide) "$glyph   $label" else "$glyph\n$label"
        textSize = if (wide) 17f else 15f
        setLineSpacing(0f, 1.1f)
        gravity = if (wide) Gravity.CENTER_VERTICAL else Gravity.CENTER
        typeface = Typeface.DEFAULT_BOLD
        setTextColor(if (active) Ter.ON_GRADIENT else MUTED)
        background = if (active) Ter.gradient(dp(20).toFloat()) else null
        if (wide) setPadding(dp(18), 0, dp(10), 0)
        isClickable = true
        contentDescription = label
        setOnClickListener { goTo(id) }
      }
      navBox.addView(
        item,
        if (wide) LinearLayout.LayoutParams(MATCH, dp(64)).apply { bottomMargin = dp(8) }
        else LinearLayout.LayoutParams(0, dp(74), 1f).apply { rightMargin = dp(6) },
      )
    }
  }

  private fun section(title: String): View =
    text(title, 22f, TEXT, bold = true).apply { setPadding(dp(4), dp(22), 0, dp(10)) }

  /** Kartu kaca keluarga Ter: isi tembus cahaya, tepi 1dp, sudut 24dp. */
  private fun card(border: Int = BORDER): LinearLayout = LinearLayout(this).apply {
    orientation = LinearLayout.VERTICAL
    background = rounded(CARD, border, 24)
    setPadding(dp(20), dp(18), dp(20), dp(18))
  }

  private fun innerCard(): LinearLayout = LinearLayout(this).apply {
    orientation = LinearLayout.VERTICAL
    background = rounded(CARD2, BORDER, 20)
    setPadding(dp(16), dp(14), dp(16), dp(14))
  }

  private fun col(): LinearLayout = LinearLayout(this).apply {
    orientation = LinearLayout.VERTICAL
  }

  /**
   * Isi dua kolom di landscape, bertumpuk rapi di portrait. Inilah yang
   * membuat layar tablet tidak jadi gulungan panjang: kelompoknya tetap
   * sama, hanya tempatnya yang mengikuti lebar.
   */
  private fun columns(vararg cols: Pair<Float, LinearLayout>): View =
    if (!wide) col().apply { cols.forEach { addView(it.second) } }
    else LinearLayout(this).apply {
      orientation = LinearLayout.HORIZONTAL
      cols.forEachIndexed { i, (weight, column) ->
        addView(column, LinearLayout.LayoutParams(0, WRAP, weight).apply {
          if (i < cols.size - 1) rightMargin = dp(20)
        })
      }
    }

  /** Kartu-kartu sejenis dalam kisi; portrait tablet pun muat dua kolom. */
  private fun grid(cards: List<View>, perRow: Int = 2): View = col().apply {
    cards.chunked(perRow).forEachIndexed { rowIndex, rowCards ->
      addView(LinearLayout(this@MainActivity).apply {
        orientation = LinearLayout.HORIZONTAL
        rowCards.forEachIndexed { i, c ->
          addView(c, LinearLayout.LayoutParams(0, WRAP, 1f).apply {
            if (i < perRow - 1) rightMargin = dp(16)
          })
        }
        // Baris terakhir yang ganjil tidak ditarik selebar layar.
        repeat(perRow - rowCards.size) {
          addView(View(this@MainActivity), LinearLayout.LayoutParams(0, 1, 1f))
        }
      }.apply { if (rowIndex > 0) top(16) })
    }
  }

  /**
   * Pil tersegmentasi seperti gambar acuan: satu rel kaca membulat, pilihan
   * aktifnya bergradasi limau-toska. Hanya untuk pilihan pendek; keterangan
   * pilihan yang aktif ditampilkan pemanggilnya di bawah pil, jadi lima
   * preset tidak lagi jadi lima kartu bertumpuk.
   */
  private fun segmented(
    options: List<Triple<String, String, Boolean>>,
    onPick: (String) -> Unit,
  ): View = LinearLayout(this).apply {
    orientation = LinearLayout.HORIZONTAL
    background = rounded(CARD2, BORDER, 34)
    setPadding(dp(6), dp(6), dp(6), dp(6))
    options.forEach { (id, label, active) ->
      addView(TextView(this@MainActivity).apply {
        text = label
        textSize = 16f
        gravity = Gravity.CENTER
        typeface = Typeface.DEFAULT_BOLD
        setTextColor(if (active) Ter.ON_GRADIENT else MUTED)
        background = if (active) Ter.gradient(dp(28).toFloat()) else null
        minHeight = dp(56)
        isClickable = true
        contentDescription = label
        setOnClickListener { if (!active) onPick(id) }
      }, LinearLayout.LayoutParams(0, dp(56), 1f))
    }
  }

  /** Chip status: warna membantu, katanya yang memutuskan. */
  private fun statusChip(label: String, color: Int, fill: Int = CARD2): View =
    TextView(this).apply {
      text = label
      textSize = 14f
      typeface = Typeface.DEFAULT_BOLD
      setTextColor(color)
      background = rounded(fill, color, 20)
      setPadding(dp(14), dp(6), dp(14), dp(6))
      layoutParams = LinearLayout.LayoutParams(WRAP, WRAP)
    }

  /** Baris yang membuka rincian di balik ketukan, dengan target sentuh penuh. */
  private fun toggleRow(label: String, open: Boolean, onToggle: () -> Unit): View =
    LinearLayout(this).apply {
      orientation = LinearLayout.HORIZONTAL
      gravity = Gravity.CENTER_VERTICAL
      minimumHeight = dp(56)
      isClickable = true
      contentDescription = label
      setOnClickListener { onToggle() }
      addView(text(label, 16f, Ter.TEAL, bold = true), LinearLayout.LayoutParams(0, WRAP, 1f))
      addView(text(if (open) "▴" else "▾", 18f, Ter.TEAL, bold = true))
    }

  /**
   * Cincin persen dengan angka besar di tengah. [percent] null berarti belum
   * ada data: cincinnya redup dan tengahnya "—", tidak pernah 0%.
   */
  private fun ringWithCenter(percent: Int?, sizeDp: Int, under: String): View =
    FrameLayout(this).apply {
      addView(RingView(this@MainActivity, percent ?: -1),
        FrameLayout.LayoutParams(dp(sizeDp), dp(sizeDp), Gravity.CENTER))
      addView(col().apply {
        gravity = Gravity.CENTER
        addView(text(percent?.let { "$it%" } ?: "—", if (sizeDp >= 150) 42f else 32f,
          if (percent == null) DIM else TEXT, bold = true).apply { gravity = Gravity.CENTER })
        if (under.isNotBlank()) addView(text(under, 14f, MUTED).apply { gravity = Gravity.CENTER })
      }, FrameLayout.LayoutParams(WRAP, WRAP, Gravity.CENTER))
    }

  /** Kartu angka besar: label, angkanya, lalu asal angka itu. */
  private fun statCard(label: String, value: String, note: String): LinearLayout = card().apply {
    addView(text(label, 16f, MUTED, bold = true))
    addView(text(value, 40f, TEXT, bold = true).top(4))
    if (note.isNotBlank()) addView(text(note, 16f, MUTED).top(4))
  }

  private fun checkLine(ok: Boolean, label: String): View = LinearLayout(this).apply {
    orientation = LinearLayout.HORIZONTAL
    setPadding(0, dp(5), 0, dp(5))
    addView(text(if (ok) "✓" else "!", 17f, if (ok) GREEN else AMBER, bold = true),
      LinearLayout.LayoutParams(dp(26), WRAP))
    addView(text(label, 16f, if (ok) TEXT else MUTED), LinearLayout.LayoutParams(0, WRAP, 1f))
  }

  private fun labelled(label: String, value: String): View = LinearLayout(this).apply {
    orientation = LinearLayout.VERTICAL
    setPadding(0, dp(12), 0, 0)
    addView(text(label.uppercase(Locale.forLanguageTag("id-ID")), 13f, DIM, bold = true))
    addView(text(value, 16f, TEXT).top(3))
  }

  private fun switchRow(label: String, note: String, on: Boolean, onChange: (Boolean) -> Unit): View =
    LinearLayout(this).apply {
      orientation = LinearLayout.HORIZONTAL
      gravity = Gravity.CENTER_VERTICAL
      addView(LinearLayout(this@MainActivity).apply {
        orientation = LinearLayout.VERTICAL
        addView(text(label, 16f, TEXT, bold = true))
        addView(text(note, 16f, MUTED).top(2))
      }, LinearLayout.LayoutParams(0, WRAP, 1f))
      addView(Switch(this@MainActivity).apply {
        minimumHeight = dp(56)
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
      minHeight = dp(62)
      setPadding(dp(16), dp(12), dp(16), dp(12))
      // Tombol utama bergradasi limau-toska dengan teks gelap di atasnya;
      // yang lain kaca, supaya satu layar punya satu tindakan yang menonjol.
      setTextColor(if (primary) Ter.ON_GRADIENT else TEXT)
      background = if (primary) Ter.gradient(dp(31).toFloat()) else rounded(CARD2, BORDER, 31)
      setOnClickListener { onClick() }
      // Tombol mati harus kelihatan mati, bukan diam membisu.
      post { alpha = if (isEnabled) 1f else 0.42f }
    }

  private fun smallButton(label: String, onClick: () -> Unit): Button = Button(this).apply {
    text = label
    textSize = 16f
    isAllCaps = false
    // Target sentuh keluarga Ter minimal 56dp, termasuk tombol kecil.
    minHeight = dp(56)
    setPadding(dp(14), dp(8), dp(14), dp(8))
    setTextColor(Ter.TEAL)
    background = rounded(CARD2, BORDER, 28)
    setOnClickListener { onClick() }
  }

  private fun field(label: String, value: String, hint: String, onChange: (String) -> Unit): View =
    LinearLayout(this).apply {
      orientation = LinearLayout.VERTICAL
      setPadding(0, dp(14), 0, 0)
      addView(text(label, 16f, TEXT, bold = true))
      addView(editText(value, hint).apply {
        addTextChangedListener(simpleWatcher { onChange(it) })
      }.top(4))
    }

  private fun editText(value: String, hint: String): EditText = EditText(this).apply {
    setText(value)
    this.hint = hint
    textSize = 16f
    setTextColor(TEXT)
    setHintTextColor(DIM)
    background = rounded(CARD2, BORDER, 18)
    setPadding(dp(16), dp(12), dp(16), dp(12))
    minHeight = dp(58)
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

  private fun rounded(fill: Int, border: Int, radius: Int): GradientDrawable =
    Ter.rounded(fill, border, dp(radius).toFloat(), dp(1))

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
    // Warna keluarga Ter, satu sumbernya di TerDesign.kt.
    val CARD get() = Ter.CARD
    val CARD2 get() = Ter.CARD2
    val BORDER get() = Ter.BORDER
    val TEXT get() = Ter.TEXT
    val MUTED get() = Ter.MUTED
    val DIM get() = Ter.DIM
    val ACCENT get() = Ter.TEAL
    val GREEN get() = Ter.GREEN
    val AMBER get() = Ter.AMBER
    val RED get() = Ter.RED
  }
}
