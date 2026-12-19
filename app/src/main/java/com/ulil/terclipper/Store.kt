package com.ulil.terclipper

import android.content.Context
import android.content.SharedPreferences

/**
 * Penyimpanan lokal TerClipper (SharedPreferences).
 *
 * Di sinilah kabar terakhir dari skrip bertahan. Broadcast bisa datang saat
 * aplikasi di latar atau prosesnya mati; penerima menulisnya ke sini, dan
 * layar membacanya lagi saat dibuka. Tidak ada API key di sini, dan tidak
 * akan pernah ada: key tinggal di Termux.
 */
class Store(context: Context) {
  private val p: SharedPreferences =
    context.applicationContext.getSharedPreferences("terclipper", Context.MODE_PRIVATE)

  // ---- sumber dan pengaturan ----

  var source: Source
    get() = Source(
      folder = p.getString("src_folder", "").orEmpty(),
      video = p.getString("src_video", "").orEmpty(),
      subtitle = p.getString("src_subtitle", "").orEmpty(),
      title = p.getString("src_title", "").orEmpty(),
    )
    set(v) = p.edit()
      .putString("src_folder", v.folder).putString("src_video", v.video)
      .putString("src_subtitle", v.subtitle).putString("src_title", v.title).apply()

  var settings: ClipSettings
    get() = ClipSettings(
      preset = p.getString("set_preset", "tiktok").orEmpty().ifEmpty { "tiktok" },
      frame = p.getString("set_frame", "blur").orEmpty().ifEmpty { "blur" },
      xAspect = p.getString("set_x_aspect", "16:9").orEmpty().ifEmpty { "16:9" },
      // set_provider/set_model lama sengaja tidak dibaca lagi; lihat Models.kt.
      maxCandidates = p.getInt("set_max_candidates", 8),
      watermark = p.getString("set_watermark", "").orEmpty(),
      credit = p.getString("set_credit", "").orEmpty(),
      music = p.getString("set_music", "").orEmpty(),
      outputDir = p.getString("set_output_dir", ClipSettings.DEFAULT_OUTPUT_DIR).orEmpty()
        .ifEmpty { ClipSettings.DEFAULT_OUTPUT_DIR },
      profile = p.getString("set_profile", "film").orEmpty().ifEmpty { "film" },
      captionStyle = p.getString("set_caption_style", "sorot").orEmpty().ifEmpty { "sorot" },
      watermarkOn = p.getBoolean("set_watermark_on", false),
      denoise = p.getBoolean("set_denoise", false),
    )
    set(v) = p.edit()
      .putString("set_preset", v.preset).putString("set_frame", v.frame)
      .putString("set_x_aspect", v.xAspect)
      .putInt("set_max_candidates", v.maxCandidates)
      .putString("set_watermark", v.watermark).putString("set_credit", v.credit)
      .putString("set_music", v.music).putString("set_output_dir", v.outputDir)
      .putString("set_profile", v.profile).putString("set_caption_style", v.captionStyle)
      .putBoolean("set_watermark_on", v.watermarkOn).putBoolean("set_denoise", v.denoise).apply()

  // ---- kabar dari skrip ----

  val lastEvent: JobEvent?
    get() {
      val state = p.getString("ev_state", "").orEmpty()
      if (state.isEmpty()) return null
      return JobEvent(
        jobId = p.getString("ev_job", "").orEmpty(),
        state = state,
        stage = p.getString("ev_stage", "").orEmpty(),
        message = p.getString("ev_message", "").orEmpty(),
        percent = p.getInt("ev_percent", -1),
        payloadJson = p.getString("ev_payload", "").orEmpty(),
        receivedAt = p.getLong("ev_at", 0L),
      )
    }

  var discoveredJson: String
    get() = p.getString("discovered_json", "").orEmpty()
    private set(v) = p.edit().putString("discovered_json", v).apply()

  var candidatesJson: String
    get() = p.getString("candidates_json", "").orEmpty()
    private set(v) = p.edit().putString("candidates_json", v).apply()

  /** Job analyze yang menghasilkan kandidat tersimpan. Render wajib memakai
   *  job-id yang sama, karena daftar kandidatnya disimpan skrip per job. */
  var candidatesJobId: String
    get() = p.getString("candidates_job", "").orEmpty()
    private set(v) = p.edit().putString("candidates_job", v).apply()

  var doneJson: String
    get() = p.getString("done_json", "").orEmpty()
    private set(v) = p.edit().putString("done_json", v).apply()

  var selftestText: String
    get() = p.getString("selftest_text", "").orEmpty()
    private set(v) = p.edit().putString("selftest_text", v).apply()

  /** Payload Cek Kesiapan apa adanya, supaya layar Pengaturan bisa membaca
   *  penyedia AI bersama yang diselesaikan ter_ai.py. Teks di atas untuk
   *  manusia; ini untuk kode, dan dua-duanya tanpa key. */
  var selftestJson: String
    get() = p.getString("selftest_json", "").orEmpty()
    private set(v) = p.edit().putString("selftest_json", v).apply()

  var selftestAt: Long
    get() = p.getLong("selftest_at", 0L)
    private set(v) = p.edit().putLong("selftest_at", v).apply()

  /** Centang kandidat, hanya berlaku untuk job kandidat yang sama. */
  fun selection(jobId: String): MutableSet<Int> =
    if (p.getString("sel_job", "") != jobId) mutableSetOf()
    else p.getString("sel_ids", "").orEmpty().split(',')
      .mapNotNull { it.trim().toIntOrNull() }.toMutableSet()

  fun saveSelection(jobId: String, ids: Collection<Int>) {
    p.edit().putString("sel_job", jobId)
      .putString("sel_ids", ids.distinct().sorted().joinToString(",")).apply()
  }

  var deploySentVersion: String
    get() = p.getString("deploy_version", "").orEmpty()
    set(v) = p.edit().putString("deploy_version", v)
      .putLong("deploy_at", System.currentTimeMillis()).apply()

  val deploySentAt: Long get() = p.getLong("deploy_at", 0L)

  /** Perintah terakhir yang dikirim, untuk jaring pengaman pending intent. */
  fun rememberPending(jobId: String, what: String) {
    p.edit().putString("pending_job", jobId).putString("pending_what", what)
      .putLong("pending_at", System.currentTimeMillis()).apply()
  }

  val pendingJob: String get() = p.getString("pending_job", "").orEmpty()
  val pendingAt: Long get() = p.getLong("pending_at", 0L)


  /**
   * Riwayat pekerjaan yang berakhir, untuk persen keberhasilan di Beranda.
   * Mulai dicatat di v1.2.0; pekerjaan sebelum itu tidak punya catatan per
   * job, jadi tidak dikarang mundur. Satu-satunya pengecualian yang memang
   * nyata: kabar akhir terakhir yang sudah tersimpan saat update ini dipasang
   * ikut dihitung, selama ia kabar dari Termux (kunci saring dobelnya ada),
   * bukan status lokal.
   */
  val jobHistory: JobHistory
    get() {
      p.getString("job_history", null)?.let { return JobHistory.decode(it) }
      val last = lastEvent
      val outcome = if (last != null && p.getString("ev_dedupe", "").orEmpty().isNotEmpty()) {
        JobHistory.outcomeOf(last)
      } else null
      return if (last != null && outcome != null) {
        JobHistory().record(last.jobId, outcome)
      } else JobHistory()
    }

  /**
   * Terapkan satu kabar. Mengembalikan false kalau kabar yang sama persis
   * sudah pernah diterima (penerima manifest + dinamis bisa dua-duanya kena).
   */
  fun applyEvent(e: JobEvent): Boolean {
    if (p.getString("ev_dedupe", "") == e.dedupeKey) return false
    val ed = p.edit()
      .putString("ev_job", e.jobId).putString("ev_state", e.state)
      .putString("ev_stage", e.stage).putString("ev_message", e.message)
      .putInt("ev_percent", e.percent).putString("ev_payload", e.payloadJson)
      .putLong("ev_at", e.receivedAt).putString("ev_dedupe", e.dedupeKey)
    when (e.state) {
      "discovered" -> ed.putString("discovered_json", e.payloadJson)
      "candidates" -> {
        // Kandidat baru = pilihan lama tidak berlaku lagi. Tidak ada yang
        // tercentang otomatis; ulil yang memilih.
        if (p.getString("candidates_job", "") != e.jobId ||
          p.getString("candidates_json", "") != e.payloadJson
        ) {
          ed.putString("sel_job", e.jobId).putString("sel_ids", "")
            .putString("edits_job", e.jobId).putString("edits_json", "")
        }
        ed.putString("candidates_json", e.payloadJson).putString("candidates_job", e.jobId)
      }
      "done" -> ed.putString("done_json", e.payloadJson)
      "selftest" -> ed.putString(
        "selftest_text",
        listOf(e.message, Payloads.describe(e.payloadJson)).filter { it.isNotBlank() }.joinToString("\n"),
      ).putLong("selftest_at", e.receivedAt).putString("selftest_json", e.payloadJson)
    }
    // Kabar akhir masuk riwayat sebelum ev_* ditimpa, supaya kabar lama yang
    // jadi benih riwayat (lihat jobHistory) tidak ikut hilang. Yang masih
    // berjalan tidak dicatat: ia belum berakhir, jadi belum punya hasil.
    JobHistory.outcomeOf(e)?.let { success ->
      ed.putString("job_history", jobHistory.record(e.jobId, success).encode())
    }
    ed.apply()
    return true
  }

  /** Suntingan kandidat, hanya berlaku untuk job kandidat yang sama. */
  fun edits(jobId: String): MutableMap<Int, CandidateEdit> =
    if (p.getString("edits_job", "") != jobId) mutableMapOf()
    else CandidateEdit.parseEdits(p.getString("edits_json", "").orEmpty()).toMutableMap()

  fun saveEdits(jobId: String, edits: Map<Int, CandidateEdit>) {
    p.edit().putString("edits_job", jobId)
      .putString("edits_json", CandidateEdit.editsJson(edits)).apply()
  }

  /** Layar terakhir, supaya kembali ke aplikasi tidak mulai dari kosong. */
  var lastScreen: String
    get() = p.getString("last_screen", "beranda").orEmpty().ifEmpty { "beranda" }
    set(v) = p.edit().putString("last_screen", v).apply()

  /** Status lokal saat perintah baru dikirim atau pengguna menandai berhenti.
   *  Ini bukan kabar skrip, dan pesannya bilang begitu. */
  fun setLocalEvent(e: JobEvent) {
    p.edit().putString("ev_job", e.jobId).putString("ev_state", e.state)
      .putString("ev_stage", e.stage).putString("ev_message", e.message)
      .putInt("ev_percent", e.percent).putString("ev_payload", e.payloadJson)
      .putLong("ev_at", e.receivedAt).putString("ev_dedupe", "").apply()
  }

}
