package com.ulil.terclipper

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.Bundle

/** Jembatan ke layar yang sedang hidup. Kalau tidak ada layar, Store saja
 *  yang menyimpan, dan kabarnya tampil lagi saat aplikasi dibuka. */
object JobEvents {
  @Volatile var listener: ((JobEvent) -> Unit)? = null
  fun emit(e: JobEvent) { listener?.invoke(e) }
}

object JobStatusHandler {
  /**
   * Uraikan satu broadcast JOB_STATUS. Extra yang hilang jadi kosong/-1,
   * bukan crash; percent diterima sebagai int maupun teks, karena skrip
   * mengirimnya lewat `am broadcast` yang tipenya gampang meleset.
   */
  fun parse(intent: Intent?): JobEvent? {
    if (intent == null) return null
    fun s(key: String): String = try {
      when (val v = intent.extras?.get(key)) {
        is String -> v
        null -> ""
        else -> v.toString()
      }
    } catch (_: Exception) { "" }

    val state = s("state").trim().lowercase()
    if (state.isEmpty()) return null
    val percent = try {
      when (val v = intent.extras?.get("percent")) {
        is Number -> v.toInt()
        is String -> v.trim().toDoubleOrNull()?.toInt() ?: -1
        else -> -1
      }
    } catch (_: Exception) { -1 }

    return JobEvent(
      jobId = s("job_id").trim(),
      state = state,
      stage = s("stage").trim(),
      message = s("message").trim(),
      percent = percent,
      payloadJson = payload(s("payload_b64"), s("payload_json")),
      receivedAt = System.currentTimeMillis(),
    )
  }

  /**
   * Skrip mengirim payload_json mentah dan payload_b64. JSON mentah lewat
   * baris perintah `am` rapuh terhadap spasi dan tanda kutip, jadi base64
   * yang menang kalau terbaca; yang mentah jadi cadangan.
   */
  private fun payload(b64: String, raw: String): String {
    if (b64.isNotBlank()) {
      try {
        val decoded = String(android.util.Base64.decode(b64.trim(), android.util.Base64.DEFAULT), Charsets.UTF_8)
        if (Json.parse(decoded) != null) return decoded
      } catch (_: Exception) { }
    }
    return raw
  }

  fun handle(context: Context, intent: Intent?) {
    val event = parse(intent) ?: return
    // Kabar dobel (manifest + dinamis) berhenti di sini.
    if (Store(context).applyEvent(event)) JobEvents.emit(event)
  }
}

/**
 * Penerima manifest untuk com.ulil.terclipper.JOB_STATUS. Ini yang membuat
 * kabar tetap sampai saat aplikasi di latar, selama skrip menyebut paket
 * tujuannya. Kabar hanya dipakai untuk menampilkan status; tidak ada perintah
 * yang dijalankan dari isi broadcast.
 */
class JobStatusReceiver : BroadcastReceiver() {
  override fun onReceive(context: Context, intent: Intent?) {
    JobStatusHandler.handle(context, intent)
  }
}

/**
 * Hasil akhir RUN_COMMAND dari pending intent: jaring pengaman kalau skrip
 * mati sebelum sempat mengirim broadcast (skrip belum disebarkan, python
 * belum terpasang, dan sejenisnya). Kalau broadcast terminal untuk job yang
 * sama sudah datang, kabar skrip yang menang dan hasil ini tidak menimpanya.
 */
class TermuxResultReceiver : BroadcastReceiver() {

  override fun onReceive(context: Context, intent: Intent?) {
    val jobId = intent?.getStringExtra(EXTRA_JOB_ID)?.trim().orEmpty()
    if (jobId.isEmpty()) return
    val store = Store(context)

    @Suppress("DEPRECATION")
    val bundle: Bundle? = try { intent?.getBundleExtra("result") } catch (_: Exception) { null }
    fun intOrNull(key: String): Int? {
      if (bundle == null || !bundle.containsKey(key)) return null
      return try {
        when (val v = bundle.get(key)) {
          is Number -> v.toInt()
          is String -> v.trim().toIntOrNull()
          else -> null
        }
      } catch (_: Exception) { null }
    }
    fun text(key: String): String = try { bundle?.getString(key).orEmpty() } catch (_: Exception) { "" }

    val exit = intOrNull("exitCode") ?: return // hasil tidak terbaca: mengaku tidak tahu
    val internal = intOrNull("err")
    val errmsg = text("errmsg").trim()
    val last = store.lastEvent
    val alreadyTerminal = last != null && last.jobId == jobId &&
      last.state in setOf("discovered", "candidates", "selftest", "done", "error")

    if (exit == 0 && (internal == null || internal == -1)) {
      // Sukses tanpa broadcast terminal itu janggal, bukan sukses karangan.
      if (!alreadyTerminal) {
        val e = JobEvent(
          jobId, "error", "termux",
          "Proses di Termux selesai dengan kode 0, tetapi skrip tidak mengirim kabar hasil. " +
            "Biasanya termux-am belum terpasang, jadi broadcast-nya tidak sampai. " +
            "Jalankan Cek Kesiapan, atau lihat terminal Termux.",
          -1, "", System.currentTimeMillis(),
        )
        if (store.applyEvent(e)) JobEvents.emit(e)
      }
      return
    }
    if (alreadyTerminal && last?.isError == true) return
    val detail = listOf(errmsg, lastLine(text("stderr")), lastLine(text("stdout")))
      .firstOrNull { it.isNotBlank() }.orEmpty()
    val e = JobEvent(
      jobId, "error", "termux",
      "Proses di Termux berakhir dengan kode keluar $exit." +
        if (detail.isNotBlank()) " $detail" else "",
      -1, "", System.currentTimeMillis(),
    )
    if (store.applyEvent(e)) JobEvents.emit(e)
  }

  private fun lastLine(t: String): String =
    t.lineSequence().map { it.trim() }.filter { it.isNotEmpty() }.lastOrNull()?.take(300).orEmpty()

  companion object { const val EXTRA_JOB_ID = "com.ulil.terclipper.JOB_ID" }
}
