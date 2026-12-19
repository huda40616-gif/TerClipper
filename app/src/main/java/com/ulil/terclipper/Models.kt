package com.ulil.terclipper

import kotlin.math.roundToInt

/** Preset platform dari SPEC.md. [id] persis nilai --preset di tc_main.py
 *  (tiktok, reels, shorts, facebook, x) — dicocokkan ke skripnya, bukan ditebak. */
data class Preset(
  val id: String,
  val label: String,
  val aspect: String,
  val duration: String,
  val note: String,
)

object Presets {
  val ALL = listOf(
    Preset("tiktok", "TikTok", "9:16", "30–60 detik", "Hook kuat di 1–3 detik pertama."),
    Preset("reels", "Instagram Reels", "9:16", "20–60 detik", "Sedikit lebih pendek dari TikTok."),
    Preset("shorts", "YouTube Shorts", "9:16", "30–55 detik", "Akhiran dibuat enak diulang."),
    Preset("facebook", "Facebook Reels", "9:16", "45–90 detik", "Font caption lebih besar."),
    Preset("x", "X", "16:9 / 1:1 / 4:5", "15–60 detik", "Subtitle besar, rasio bisa dipilih."),
  )
  val X_ASPECTS = listOf("16:9", "1:1", "4:5")
  fun byId(id: String): Preset = ALL.firstOrNull { it.id == id } ?: ALL[0]
}

/** Satu kabar dari skrip: broadcast com.ulil.terclipper.JOB_STATUS. */
data class JobEvent(
  val jobId: String,
  val state: String, // running, discovered, candidates, selftest, done, error
  val stage: String,
  val message: String,
  val percent: Int, // -1 = tidak diketahui
  val payloadJson: String,
  val receivedAt: Long,
) {
  val isError: Boolean get() = state == "error" || state == "failed"
  /** Kunci saring dobel: kabar yang sama persis dari dua penerima cukup sekali. */
  val dedupeKey: String get() = "$jobId|$state|$stage|$percent|$message|${payloadJson.hashCode()}"
}

data class DiscoveredFolder(
  val path: String,
  val video: String,
  val subtitle: String,
  val title: String,
  val hasMetadata: Boolean,
) {
  val displayTitle: String
    get() = title.ifBlank { path.trimEnd('/').substringAfterLast('/') }.ifBlank { path }
}

/** Profil konten: titik awal cara AI memilih momen dan gaya teksnya.
 *  Bukan kunci; preset dan gaya caption tetap bisa diubah sesudahnya. */
data class ContentProfile(val id: String, val label: String, val note: String, val defaultCaption: String)

object Profiles {
  val ALL = listOf(
    ContentProfile("film", "Film Arab",
      "AI mencari adegan utuh dengan hook dan punchline, caption pendek yang menonjolkan kata kunci.", "sorot"),
    ContentProfile("podcast", "Podcast",
      "AI mencari pendapat atau cerita yang berdiri sendiri, caption mengikuti ucapan pembicara.", "sorot"),
    ContentProfile("dokumentasi", "Dokumentasi / Kajian",
      "AI memilih penjelasan yang utuh dan tenang, caption lebih panjang dan tidak heboh.", "tenang"),
  )
  fun byId(id: String) = ALL.firstOrNull { it.id == id } ?: ALL[0]
}

data class CaptionStyle(val id: String, val label: String, val note: String)

object CaptionStyles {
  val ALL = listOf(
    CaptionStyle("sorot", "Sorot", "2–4 kata sekali muncul, kata kunci berwarna kontras."),
    CaptionStyle("tenang", "Tenang", "Baris lebih panjang, warna kalem, enak untuk kajian dan dokumentasi."),
    CaptionStyle("besar", "Besar", "Font besar dan tebal, terbaca dari jauh atau di layar kecil."),
  )
  fun byId(id: String) = ALL.firstOrNull { it.id == id } ?: ALL[0]
}

/** Rincian kemajuan dari payload broadcast running. Persen -1 = tidak
 *  diketahui; bidang klip hanya ada saat render. */
data class ProgressInfo(
  val phase: String = "",
  val indeterminate: Boolean = true,
  val elapsedS: Double = 0.0,
  val clipIndex: Int = 0,
  val clipTotal: Int = 0,
  val clipPercent: Int = -1,
  val overallPercent: Int = -1,
  val candidateId: Int = 0,
) {
  val isRender: Boolean get() = clipTotal > 0
  companion object {
    fun parse(payloadJson: String, extraPercent: Int): ProgressInfo {
      val o = Json.parseObject(payloadJson)
      if (o.isEmpty()) return ProgressInfo(indeterminate = extraPercent < 0, overallPercent = extraPercent)
      val overall = if (o.containsKey("overall_percent")) o.int("overall_percent", -1) else extraPercent
      return ProgressInfo(
        phase = o.str("phase").trim(),
        indeterminate = if (o.containsKey("indeterminate")) o.bool("indeterminate") else overall < 0 && o.int("clip_percent", -1) < 0,
        elapsedS = o.dbl("elapsed_s"),
        clipIndex = o.int("clip_index"),
        clipTotal = o.int("clip_total"),
        clipPercent = if (o.containsKey("clip_percent")) o.int("clip_percent", -1) else -1,
        overallPercent = overall,
        candidateId = o.int("candidate_id"),
      )
    }
  }
}

/** Suntingan satu kandidat. Hanya bidang yang benar diubah yang terisi. */
data class CandidateEdit(
  val startS: Double? = null,
  val endS: Double? = null,
  val title: String? = null,
  val closingQuestion: String? = null,
  val wordFixes: Map<String, String> = emptyMap(),
  val thumbnailS: Double? = null,
) {
  val isEmpty: Boolean get() = startS == null && endS == null && title == null &&
    closingQuestion == null && wordFixes.isEmpty() && thumbnailS == null

  fun toJsonMap(): Map<String, Any?> = buildMap {
    startS?.let { put("start_s", it) }
    endS?.let { put("end_s", it) }
    title?.let { put("title", it) }
    closingQuestion?.let { put("closing_question", it) }
    if (wordFixes.isNotEmpty()) put("word_fixes", wordFixes)
    thumbnailS?.let { put("thumbnail_s", it) }
  }

  companion object {
    fun fromJsonMap(o: Map<String, Any?>) = CandidateEdit(
      startS = if (o.containsKey("start_s")) o.dbl("start_s") else null,
      endS = if (o.containsKey("end_s")) o.dbl("end_s") else null,
      title = if (o.containsKey("title")) o.str("title") else null,
      closingQuestion = if (o.containsKey("closing_question")) o.str("closing_question") else null,
      wordFixes = (o["word_fixes"] as? Map<*, *>)?.entries
        ?.associate { it.key.toString() to it.value.toString() } ?: emptyMap(),
      thumbnailS = if (o.containsKey("thumbnail_s")) o.dbl("thumbnail_s") else null,
    )

    /** {"3":{...}} — id sebagai string, hanya kandidat yang diminta. */
    fun editsJson(edits: Map<Int, CandidateEdit>, onlyIds: Collection<Int>? = null): String =
      Json.stringify(edits.filter { (id, e) -> !e.isEmpty && (onlyIds == null || id in onlyIds) }
        .entries.sortedBy { it.key }.associate { it.key.toString() to it.value.toJsonMap() })

    @Suppress("UNCHECKED_CAST")
    fun parseEdits(json: String): Map<Int, CandidateEdit> =
      Json.parseObject(json).mapNotNull { (k, v) ->
        val id = k.toIntOrNull() ?: return@mapNotNull null
        val o = v as? Map<String, Any?> ?: return@mapNotNull null
        id to fromJsonMap(o)
      }.toMap()

    /** Baris "salah = benar"; baris tanpa = dilewati, bukan gagal. */
    fun parseWordFixes(text: String): Map<String, String> =
      text.lineSequence().mapNotNull { line ->
        val i = line.indexOf('=')
        if (i <= 0) null else {
          val a = line.substring(0, i).trim(); val b = line.substring(i + 1).trim()
          if (a.isEmpty() || b.isEmpty()) null else a to b
        }
      }.toMap()

    fun wordFixesText(fixes: Map<String, String>) =
      fixes.entries.joinToString("\n") { "${it.key} = ${it.value}" }
  }
}

data class Candidate(
  val id: Int,
  val startS: Double,
  val endS: Double,
  val durationS: Double,
  val title: String,
  val hook: String,
  val reason: String,
  val closingQuestion: String,
  val keywords: List<String>,
  val score: Int,
  val previewText: String,
  val hashtags: List<String> = emptyList(),
) {
  /** Awal dan akhir cuplikan, supaya manusia bisa menilai tanpa membuka video. */
  val previewHeadTail: String
    get() {
      val t = previewText.replace(Regex("\\s+"), " ").trim()
      return if (t.length <= 300) t else t.take(160).trimEnd() + " … " + t.takeLast(130).trimStart()
    }
}

data class CandidatesResult(
  val candidates: List<Candidate>,
  val sourceTitle: String,
  val credit: String,
  val preset: String,
  val profile: String = "",
)

data class Clip(
  val candidateId: Int,
  val path: String,
  val title: String,
  val durationS: Double,
  val width: Int,
  val height: Int,
  val thumbnail: String = "",
  val metadataText: String = "",
  val metadataCaption: String = "",
  val profile: String = "",
  val preset: String = "",
  val skipped: Boolean = false,
) {
  val resolution: String get() = if (width > 0 && height > 0) "${width}×${height}" else ""
}

data class ClipFailure(val candidateId: Int, val title: String, val error: String)

data class DoneResult(
  val clips: List<Clip>,
  val outputDir: String,
  val failures: List<ClipFailure> = emptyList(),
) {
  val isPartial: Boolean get() = failures.isNotEmpty() && clips.isNotEmpty()
}

/**
 * Pengurai payload. Semua bidang opsional di mata aplikasi: yang hilang jadi
 * kosong/nol, entri tanpa identitas yang bisa dipakai dilewati, dan JSON
 * rusak jadi hasil kosong. Aplikasi tidak boleh crash karena kabar skrip.
 */
object Payloads {

  fun discovered(payloadJson: String): List<DiscoveredFolder> =
    Json.parseObject(payloadJson).objList("folders").mapNotNull { o ->
      val path = o.str("path").trim()
      val video = o.str("video").trim()
      if (path.isEmpty() && video.isEmpty()) null
      else DiscoveredFolder(
        path = path,
        video = video,
        subtitle = o.str("subtitle").trim(),
        title = o.str("title").trim(),
        hasMetadata = o.bool("has_metadata"),
      )
    }

  fun candidates(payloadJson: String): CandidatesResult {
    val root = Json.parseObject(payloadJson)
    val list = root.objList("candidates").mapIndexedNotNull { index, o ->
      val start = o.dbl("start_s", Double.NaN)
      val end = o.dbl("end_s", Double.NaN)
      // Tanpa id, kandidat tidak bisa diminta render. Pakai urutan 1-based
      // hanya kalau id-nya memang tidak ada sama sekali.
      val id = if (o.containsKey("id")) o.int("id") else index + 1
      if (id <= 0) return@mapIndexedNotNull null
      val duration = o.dbl("duration_s").takeIf { it > 0 }
        ?: if (start.isFinite() && end.isFinite() && end > start) end - start else 0.0
      Candidate(
        id = id,
        startS = if (start.isFinite()) start else 0.0,
        endS = if (end.isFinite()) end else 0.0,
        durationS = duration,
        title = o.str("title").trim().ifBlank { "Kandidat $id" },
        hook = o.str("hook").trim(),
        reason = o.str("reason").trim(),
        closingQuestion = o.str("closing_question").trim(),
        keywords = o.strList("keywords"),
        score = o.int("score"),
        previewText = o.str("preview_text").trim(),
        hashtags = o.strList("hashtags"),
      )
    }
    return CandidatesResult(
      candidates = list,
      sourceTitle = root.str("source_title").trim(),
      credit = root.str("credit").trim(),
      preset = root.str("preset").trim(),
      profile = root.str("profile").trim(),
    )
  }

  fun done(payloadJson: String): DoneResult {
    val root = Json.parseObject(payloadJson)
    val clips = root.objList("clips").mapNotNull { o ->
      val path = o.str("path").trim()
      if (path.isEmpty()) null
      else {
        // metadata boleh path (teks) atau objek; dua-duanya ditampilkan apa adanya.
        val meta = o["metadata"]
        @Suppress("UNCHECKED_CAST")
        val metaObj = meta as? Map<String, Any?>
        Clip(
          candidateId = o.int("candidate_id"),
          path = path,
          title = o.str("title").trim().ifBlank { path.substringAfterLast('/') },
          durationS = o.dbl("duration_s"),
          width = o.int("width"),
          height = o.int("height"),
          thumbnail = o.str("thumbnail").trim(),
          metadataText = when (meta) {
            is String -> meta.trim()
            is Map<*, *> -> describe(Json.stringify(meta))
            else -> ""
          },
          metadataCaption = metaObj?.let { m ->
            listOf("caption", "description", "deskripsi", "text", "teks")
              .firstNotNullOfOrNull { k -> m.str(k).trim().takeIf { it.isNotBlank() } }
          }.orEmpty(),
          profile = o.str("profile").trim(),
          preset = o.str("preset").trim(),
          skipped = o.bool("skipped"),
        )
      }
    }
    val failures = root.objList("failures").map { o ->
      ClipFailure(
        candidateId = o.int("candidate_id"),
        title = o.str("title").trim().ifBlank { "Kandidat ${o.int("candidate_id")}" },
        error = o.str("error").trim().ifBlank { "Skrip tidak menyebut sebabnya." },
      )
    }
    return DoneResult(clips, root.str("output_dir").trim(), failures)
  }

  /** Payload bebas bentuk (selftest) jadi baris "kunci: nilai" yang terbaca. */
  fun describe(payloadJson: String): String {
    val root = Json.parse(payloadJson) ?: return ""
    fun render(value: Any?, indent: String): List<String> = when (value) {
      is Map<*, *> -> value.entries.flatMap { (k, v) ->
        when (v) {
          is Map<*, *>, is List<*> -> listOf("$indent$k:") + render(v, "$indent  ")
          else -> listOf("$indent$k: ${scalar(v)}")
        }
      }
      is List<*> -> value.flatMap { v ->
        when (v) {
          is Map<*, *>, is List<*> -> render(v, "$indent- ")
          else -> listOf("$indent- ${scalar(v)}")
        }
      }
      else -> listOf("$indent${scalar(value)}")
    }
    return render(root, "").joinToString("\n").take(4000)
  }

  private fun scalar(v: Any?): String = when (v) {
    null -> "—"
    is Boolean -> if (v) "ya" else "tidak"
    is Number -> {
      val d = v.toDouble()
      if (d == d.toLong().toDouble()) d.toLong().toString() else d.toString()
    }
    else -> v.toString()
  }
}

/** 754.2 -> "12:34", 3725 -> "1:02:05". */
fun formatTime(seconds: Double): String {
  if (!seconds.isFinite() || seconds < 0) return "0:00"
  val total = seconds.roundToInt()
  val h = total / 3600
  val m = (total % 3600) / 60
  val s = total % 60
  return if (h > 0) "%d:%02d:%02d".format(h, m, s) else "%d:%02d".format(m, s)
}

fun formatDuration(seconds: Double): String =
  if (seconds > 0) "${seconds.roundToInt()} detik" else "durasi tidak diketahui"

/**
 * Penyedia AI bersama seperti yang diselesaikan ter_ai.py di Termux.
 *
 * Datangnya dari payload Cek Kesiapan, bukan dari salinan nama model di
 * Kotlin dan bukan dari pilihan lokal. Null berarti belum pernah terbaca
 * (Cek Kesiapan belum jalan sejak v1.3.0), dan layar bilang begitu, bukan
 * menebak bawaannya. Tidak ada key di sini; yang ikut cuma ada/tidaknya.
 */
data class AiShared(
  val provider: String,
  val providerName: String,
  val model: String,
  val source: String, // "konfigurasi" atau "bawaan"
  val configExists: Boolean,
  val moduleVersion: String,
  val keyPresent: Boolean?,
) {
  companion object {
    @Suppress("UNCHECKED_CAST")
    fun parse(selftestJson: String): AiShared? {
      val root = Json.parseObject(selftestJson)
      val ai = root["ai"] as? Map<String, Any?> ?: return null
      val provider = ai.str("provider").trim()
      val model = ai.str("model").trim()
      if (provider.isBlank() || model.isBlank()) return null
      val keys = root["key_present"] as? Map<String, Any?>
      return AiShared(
        provider = provider,
        providerName = ai.str("provider_name").trim().ifBlank { provider },
        model = model,
        source = ai.str("source").trim(),
        configExists = ai.bool("config_exists"),
        moduleVersion = ai.str("module_version").trim(),
        keyPresent = keys?.takeIf { it.containsKey(provider) }?.bool(provider),
      )
    }
  }
}

/** Pilihan pengguna yang disimpan antar-sesi. */
data class ClipSettings(
  val preset: String = "tiktok",
  val frame: String = "blur", // blur | crop
  val xAspect: String = "16:9",
  // Penyedia dan model AI sengaja TIDAK ada di sini sejak v1.3.0.
  // Konfigurasi bersama yang ditulis sakelar TerIntegrasi adalah sumber
  // kebenarannya, dan pilihan lokal kedua di aplikasi ini persis kerusakan
  // yang kontrak keluarga tutup. Layar hanya menampilkan yang diselesaikan
  // ter_ai.py saat Cek Kesiapan.
  val maxCandidates: Int = 8,
  val watermark: String = "",
  val credit: String = "",
  val music: String = "",
  val outputDir: String = DEFAULT_OUTPUT_DIR,
  val profile: String = "film", // film | podcast | dokumentasi
  val captionStyle: String = "sorot", // sorot | tenang | besar
  val watermarkOn: Boolean = false,
  val denoise: Boolean = false,
) {
  companion object { const val DEFAULT_OUTPUT_DIR = "/storage/emulated/0/Movies/TerClipper" }
}

/** Sumber yang sedang dipilih: folder hasil, atau video+subtitle sendiri. */
data class Source(
  val folder: String = "",
  val video: String = "",
  val subtitle: String = "",
  val title: String = "",
) {
  val isReady: Boolean get() = folder.isNotBlank() || (video.isNotBlank() && subtitle.isNotBlank())
  val summary: String
    get() = when {
      title.isNotBlank() -> title
      folder.isNotBlank() -> folder.trimEnd('/').substringAfterLast('/')
      video.isNotBlank() -> video.substringAfterLast('/')
      else -> ""
    }
}

/**
 * Riwayat pekerjaan yang berakhir, untuk persen keberhasilan yang jujur.
 *
 * Rumusnya rumus bersama keluarga Ter: pekerjaan selesai dibagi pekerjaan
 * berakhir yang tercatat (selesai + gagal), dikali 100. Pekerjaan yang
 * masih berjalan tidak masuk penyebut, dan satu job_id dihitung sekali
 * dengan keadaan terakhirnya — analisis yang berhasil lalu rendernya gagal
 * dengan job yang sama berakhir sebagai satu pekerjaan gagal, bukan satu
 * berhasil plus satu gagal. Bila penyebutnya nol, [percent] null dan layar
 * menulis "belum ada data", bukan 0%.
 *
 * Yang dicatat hanya kabar sungguhan dari Termux (broadcast skrip dan jaring
 * pengaman pending intent), bukan status lokal "perintah terkirim" atau
 * penanda berhenti yang ditekan pengguna karena kabarnya lama tidak datang —
 * dua-duanya bukan bukti pekerjaannya berakhir bagaimana. Render yang
 * selesai tanpa satu klip pun jadi dihitung gagal, walaupun state-nya
 * "done"; render yang selesai sebagian dihitung selesai, dan klip gagalnya
 * tetap tampil apa adanya di layar Hasil.
 */
data class JobHistory(val outcomes: Map<String, Boolean> = emptyMap()) {
  val done: Int get() = outcomes.values.count { it }
  val failed: Int get() = outcomes.values.count { !it }
  val total: Int get() = outcomes.size
  /** Null bila belum ada pekerjaan berakhir yang tercatat. */
  val percent: Int? get() = if (total == 0) null else (done * 100.0 / total).roundToInt()
  val fraction: String get() = "$done dari $total pekerjaan"

  /** Keadaan terakhir job ini menimpa yang lama; job tanpa id tidak dicatat. */
  fun record(jobId: String, success: Boolean): JobHistory =
    if (jobId.isBlank()) this else JobHistory(outcomes + (jobId to success))

  fun encode(): String =
    Json.stringify(outcomes.mapValues { if (it.value) "selesai" else "gagal" })

  companion object {
    fun decode(json: String): JobHistory = JobHistory(
      Json.parseObject(json).mapNotNull { (k, v) ->
        when (v) {
          "selesai" -> k to true
          "gagal" -> k to false
          else -> null
        }
      }.toMap(),
    )

    /**
     * True = selesai, false = gagal, null = bukan kabar akhir (masih jalan,
     * atau state yang tidak dikenal), jadi tidak dicatat sama sekali.
     */
    fun outcomeOf(e: JobEvent): Boolean? {
      // Analisis dan render yang ikut persen; pencarian dan cek kesiapan
      // tidak, persis tabel job_kind kontrak keluarga. job_kind aditif di
      // payload sejak v1.3.0 yang membedakan error cek kesiapan dari error
      // analisis. Kabar lama tanpa job_kind tetap dinilai dari state-nya,
      // dan catatan lama yang sudah telanjur tersimpan tidak dikarang ulang.
      val kind = Json.parseObject(e.payloadJson).str("job_kind").trim()
      if (kind in setOf("discover", "selftest")) return null
      return when (e.state) {
        "candidates" -> true
        "done" -> {
          val d = Payloads.done(e.payloadJson)
          !(d.clips.isEmpty() && d.failures.isNotEmpty())
        }
        "error", "failed" -> false
        else -> null // discovered, selftest, running, yang tidak dikenal
      }
    }
  }
}

/**
 * Penyusun argumen tc_main.py. Murni (tanpa Android) supaya kontraknya bisa
 * dites unit. Argumen dikirim sebagai array ke RUN_COMMAND, bukan dirangkai
 * jadi satu string shell, jadi spasi dan tanda kutip di watermark atau path
 * tidak bisa merusak perintah.
 */
object TcCommands {

  fun discover(jobId: String) = listOf("discover", "--job-id", jobId)

  fun selftest(jobId: String) = listOf("selftest", "--job-id", jobId)

  fun analyze(jobId: String, source: Source, s: ClipSettings): List<String> = buildList {
    addAll(listOf("analyze", "--job-id", jobId))
    if (source.folder.isNotBlank()) addAll(listOf("--folder", source.folder.trim()))
    // Video+subtitle dikirim kalau keduanya ada, termasuk saat folder juga
    // ada (hasil discover tahu berkas persisnya); skrip yang memutuskan.
    if (source.video.isNotBlank() && source.subtitle.isNotBlank()) {
      addAll(listOf("--video", source.video.trim(), "--subtitle", source.subtitle.trim()))
    }
    addAll(listOf("--preset", s.preset))
    addAll(listOf("--profile", Profiles.byId(s.profile).id))
    // Tanpa --provider/--model: skrip membaca konfigurasi bersama sendiri.
    addAll(listOf("--max-candidates", s.maxCandidates.coerceIn(1, 20).toString()))
    if (s.preset == "x" && s.xAspect in Presets.X_ASPECTS) addAll(listOf("--x-aspect", s.xAspect))
  }

  fun render(
    jobId: String,
    candidateIds: Collection<Int>,
    s: ClipSettings,
    edits: Map<Int, CandidateEdit> = emptyMap(),
    force: Boolean = false,
  ): List<String> = buildList {
    val ids = candidateIds.distinct().sorted()
    addAll(listOf("render", "--job-id", jobId))
    addAll(listOf("--candidates", ids.joinToString(",")))
    addAll(listOf("--preset", s.preset))
    addAll(listOf("--profile", Profiles.byId(s.profile).id))
    addAll(listOf("--caption-style", CaptionStyles.byId(s.captionStyle).id))
    addAll(listOf("--frame", if (s.frame == "crop") "crop" else "blur"))
    // Sakelar mati berarti kosong, walaupun teksnya masih tersimpan di layar.
    addAll(listOf("--watermark", if (s.watermarkOn) s.watermark.trim() else ""))
    addAll(listOf("--credit", s.credit.trim()))
    addAll(listOf("--music", s.music.trim()))
    addAll(listOf("--denoise", if (s.denoise) "1" else "0"))
    addAll(listOf("--output-dir", s.outputDir.trim().ifEmpty { ClipSettings.DEFAULT_OUTPUT_DIR }))
    // JSON utuh sebagai satu argumen array RUN_COMMAND: tanda kutip dan
    // apostrof dari teks pengguna tidak melewati pengutipan shell sama sekali.
    addAll(listOf("--edits-json", CandidateEdit.editsJson(edits, ids)))
    // Hanya preset X yang punya pilihan rasio; preset lain selalu 9:16.
    if (s.preset == "x" && s.xAspect in Presets.X_ASPECTS) addAll(listOf("--x-aspect", s.xAspect))
    if (force) add("--force")
  }

  fun preview(args: List<String>): String =
    "python3 ~/terclipper/tc_main.py " + args.joinToString(" ") {
      if (it.isEmpty() || it.any { c -> c.isWhitespace() }) "\"$it\"" else it
    }
}
