package com.ulil.terclipper

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class PayloadTest {

  @Test fun jsonDasarDanRusak() {
    assertEquals("a", Json.parseObject("""{"k":"a"}""").str("k"))
    assertEquals(3, Json.parseObject("""{"n":3.4}""").int("n"))
    assertTrue(Json.parseObject("{rusak").isEmpty())
    assertNull(Json.parse("""{"a":1} sampah"""))
    assertEquals("dia berkata \"salam\" — café", Json.parseObject("""{"t":"dia berkata \"salam\" — café"}""").str("t"))
    assertEquals("😀", Json.parseObject("""{"t":"\ud83d\ude00"}""").str("t"))
  }

  @Test fun kandidatLengkapDanBidangHilang() {
    val r = Payloads.candidates(
      """{"source_title":"Film","credit":"Kanal X","preset":"reels","profile":"podcast","candidates":[
        {"id":2,"start_s":754.5,"end_s":800,"duration_s":45.5,"title":"Jawaban Ayah","hook":"Tunggu dulu",
         "reason":"Punchline utuh","closing_question":"Setuju?","keywords":["ayah"],"score":88,
         "preview_text":"awal","hashtags":["film","#sabar"]},
        {"start_s":10,"end_s":50},
        {"id":0,"title":"tanpa id sah"}]}""",
    )
    assertEquals(2, r.candidates.size)
    assertEquals("podcast", r.profile)
    assertEquals(88, r.candidates[0].score)
    assertEquals(listOf("film", "#sabar"), r.candidates[0].hashtags)
    // Bidang hilang tidak crash: id dari urutan, durasi dihitung, judul cadangan.
    assertEquals(2, r.candidates[1].id)
    assertEquals(40.0, r.candidates[1].durationS, 0.001)
    assertEquals("Kandidat 2", r.candidates[1].title)
    assertTrue(Payloads.candidates("bukan json").candidates.isEmpty())
  }

  @Test fun cuplikanAwalAkhir() {
    val c = Candidate(1, 0.0, 40.0, 40.0, "t", "", "", "", emptyList(), 0,
      "A".repeat(200) + " tengah " + "B".repeat(200))
    assertTrue(c.previewHeadTail.contains("…"))
    assertTrue(c.previewHeadTail.length < 320)
  }

  @Test fun hasilSebagianTetapMenampilkanYangJadi() {
    val d = Payloads.done(
      """{"output_dir":"/storage/emulated/0/Movies/TerClipper",
        "clips":[{"candidate_id":1,"path":"/x/a.mp4","title":"A","duration_s":41,"width":1080,"height":1920,
                  "thumbnail":"/x/a.jpg","metadata":{"caption":"Halo #film"},"profile":"film","preset":"tiktok","skipped":true},
                 {"title":"tanpa path dibuang"}],
        "failures":[{"candidate_id":3,"title":"C","error":"ffmpeg gagal"}]}""",
    )
    assertEquals(1, d.clips.size)
    assertTrue(d.clips[0].skipped)
    assertEquals("1080×1920", d.clips[0].resolution)
    assertEquals("Halo #film", d.clips[0].metadataCaption)
    assertEquals(1, d.failures.size)
    assertTrue(d.isPartial)
  }

  @Test fun metadataSebagaiPathJugaTerbaca() {
    val d = Payloads.done("""{"clips":[{"path":"/x/a.mp4","metadata":"/x/a.json"}]}""")
    assertEquals("/x/a.json", d.clips[0].metadataText)
  }

  @Test fun kemajuanRenderDanMenunggu() {
    val r = ProgressInfo.parse(
      """{"phase":"Merender klip","indeterminate":false,"elapsed_s":65.5,"clip_index":2,
          "clip_total":3,"clip_percent":40,"overall_percent":46,"candidate_id":5}""", 46)
    assertTrue(r.isRender); assertEquals(40, r.clipPercent); assertEquals(2, r.clipIndex)
    val w = ProgressInfo.parse("""{"phase":"AI memilih momen","indeterminate":true,"elapsed_s":12}""", -1)
    assertTrue(w.indeterminate); assertFalse(w.isRender); assertEquals(-1, w.overallPercent)
    assertTrue(ProgressInfo.parse("", -1).indeterminate)
  }

  @Test fun suntinganHanyaBidangBerubahDanKutipAman() {
    val edits = mapOf(
      3 to CandidateEdit(startS = 751.0, title = "Judul \"hebat\" kata'nya",
        wordFixes = mapOf("salaam" to "salam")),
      4 to CandidateEdit(),
      9 to CandidateEdit(title = "tidak dipilih"),
    )
    val json = CandidateEdit.editsJson(edits, listOf(3, 4))
    val back = CandidateEdit.parseEdits(json)
    assertEquals(setOf(3), back.keys)
    assertEquals("Judul \"hebat\" kata'nya", back[3]?.title)
    assertEquals(751.0, back[3]?.startS)
    assertNull(back[3]?.endS)
    assertEquals(mapOf("salaam" to "salam"), back[3]?.wordFixes)
    assertEquals(mapOf("a" to "b"), CandidateEdit.parseWordFixes("a = b\nbaris rusak\n= kosong"))
  }

  @Test fun argumenKontrakSkrip() {
    val s = ClipSettings(preset = "x", profile = "dokumentasi", captionStyle = "tenang",
      watermarkOn = false, watermark = "@kanal", denoise = true, xAspect = "4:5")
    val a = TcCommands.analyze("j1", Source(folder = "/f", video = "/f/v.mp4", subtitle = "/f/v.srt"), s)
    assertTrue(a.containsAll(listOf("analyze", "--job-id", "j1", "--folder", "/f", "--video", "/f/v.mp4",
      "--subtitle", "/f/v.srt", "--preset", "x", "--profile", "dokumentasi", "--x-aspect", "4:5")))
    val r = TcCommands.render("j1", listOf(3, 1, 3), s, mapOf(1 to CandidateEdit(title = "Baru")), force = true)
    fun value(flag: String) = r[r.indexOf(flag) + 1]
    assertEquals("1,3", value("--candidates"))
    assertEquals("", value("--watermark")) // sakelar mati mengalahkan teks tersimpan
    assertEquals("1", value("--denoise"))
    assertEquals("tenang", value("--caption-style"))
    assertEquals("4:5", value("--x-aspect"))
    assertTrue(r.contains("--force"))
    // JSON utuh satu argumen, bukan potongan string shell.
    assertEquals("Baru", CandidateEdit.parseEdits(value("--edits-json"))[1]?.title)
    val biasa = TcCommands.render("j1", listOf(1), ClipSettings())
    assertFalse(biasa.contains("--x-aspect"))
    assertFalse(biasa.contains("--force"))
    assertEquals("{}", biasa[biasa.indexOf("--edits-json") + 1])
  }

  @Test fun presetPersisPunyaSkrip() {
    assertEquals(listOf("tiktok", "reels", "shorts", "facebook", "x"), Presets.ALL.map { it.id })
    assertEquals(listOf("film", "podcast", "dokumentasi"), Profiles.ALL.map { it.id })
    assertEquals("tenang", Profiles.byId("dokumentasi").defaultCaption)
    assertEquals("sorot", Profiles.byId("film").defaultCaption)
  }

  @Test fun waktuTerbaca() {
    assertEquals("12:35", formatTime(754.5))
    assertEquals("1:02:05", formatTime(3725.0))
    assertEquals("46 detik", formatDuration(45.5))
  }

  @Test fun payloadBerversiDanDipotongTetapTerbaca() {
    // Skrip v1.1.0 menambahkan payload_version dan, bila kabarnya kepenuhan,
    // payload_dipotong. Dua-duanya aditif: aplikasi tidak wajib melihatnya
    // dan hasil yang ikut tetap harus tampil.
    val d = Payloads.done(
      """{"payload_version":1,"payload_dipotong":{"clips":3},"output_dir":"/m",
          "clips":[{"candidate_id":1,"path":"/x/a.mp4","title":"A"}],"failures":[]}""")
    assertEquals(1, d.clips.size)
    assertEquals("/m", d.outputDir)
    val f = Payloads.discovered(
      """{"payload_version":1,"folders":[{"path":"/d/F","video":"/d/F/v.mkv","subtitle":"/d/F/v.srt"}]}""")
    assertEquals(1, f.size)
    // Payload lama tanpa versi tetap sah, dan versi yang lebih baru tidak crash.
    assertEquals(1, Payloads.done("""{"clips":[{"path":"/x/a.mp4"}]}""").clips.size)
    assertEquals(1, Payloads.done("""{"payload_version":9,"clips":[{"path":"/x/a.mp4"}]}""").clips.size)
    assertTrue(ProgressInfo.parse("""{"payload_version":1,"phase":"Merender","indeterminate":true}""", -1).indeterminate)
  }

  @Test fun discoverDanSelftest() {
    val f = Payloads.discovered("""{"folders":[{"path":"/d/Film A","video":"/d/Film A/v.mkv","subtitle":"/d/Film A/v.srt","has_metadata":true},{"title":"kosong"}]}""")
    assertEquals(1, f.size); assertEquals("Film A", f[0].displayTitle); assertTrue(f[0].hasMetadata)
    assertTrue(Payloads.describe("""{"ffmpeg":true,"python":"3.12"}""").contains("ffmpeg: ya"))
  }

  @Test fun persenKeberhasilanTanpaDataBukanNol() {
    // Cincin tanpa data menulis "belum ada data"; 0% adalah kabar buruk yang
    // tidak pernah terjadi, jadi persennya memang tidak ada.
    assertNull(JobHistory().percent)
    assertEquals(0, JobHistory().total)
    assertNull(JobHistory.decode("").percent)
    assertNull(JobHistory.decode("{rusak").percent)
  }

  @Test fun satuJobDihitungSekaliDenganKeadaanTerakhirnya() {
    var h = JobHistory()
    h = h.record("cek-1", true)
    h = h.record("analisis-2", true)
    // Render memakai job analisis yang sama dan gagal: satu pekerjaan gagal,
    // bukan satu berhasil ditambah satu gagal.
    h = h.record("analisis-2", false)
    h = h.record("", true) // tanpa id tidak dicatat
    assertEquals(2, h.total)
    assertEquals(1, h.done)
    assertEquals(1, h.failed)
    assertEquals(50, h.percent)
    assertEquals("1 dari 2 pekerjaan", h.fraction)
    assertEquals(h, JobHistory.decode(h.encode()))
  }

  @Test fun hanyaKabarAkhirYangMasukRiwayat() {
    fun e(state: String, payload: String = "") =
      JobEvent("job-1", state, "", "", -1, payload, 0L)
    assertNull(JobHistory.outcomeOf(e("running")))
    assertNull(JobHistory.outcomeOf(e("tidak-dikenal")))
    // Cek kesiapan dan pencarian bukan pekerjaan yang dinilai, persis tabel
    // job_kind kontrak keluarga. Error-nya pun tidak ikut.
    assertNull(JobHistory.outcomeOf(e("selftest")))
    assertNull(JobHistory.outcomeOf(e("discovered")))
    assertNull(JobHistory.outcomeOf(e("error", """{"job_kind":"selftest"}""")))
    assertNull(JobHistory.outcomeOf(e("error", """{"job_kind":"discover"}""")))
    assertEquals(false, JobHistory.outcomeOf(e("error", """{"job_kind":"analysis"}""")))
    assertEquals(true, JobHistory.outcomeOf(e("candidates")))
    assertEquals(false, JobHistory.outcomeOf(e("error")))
    // Selesai sebagian tetap pekerjaan selesai; selesai tanpa satu klip pun
    // jadi adalah kegagalan, walaupun state-nya "done".
    assertEquals(true, JobHistory.outcomeOf(e("done",
      """{"clips":[{"path":"/x/a.mp4"}],"failures":[{"candidate_id":2,"error":"x"}]}""")))
    assertEquals(false, JobHistory.outcomeOf(e("done",
      """{"clips":[],"failures":[{"candidate_id":2,"error":"x"}]}""")))
  }
  @Test fun penyediaBersamaDariCekKesiapanBukanPilihanLokal() {
    val ai = AiShared.parse(
      """{"version":"1.3.0","key_present":{"gemini":true,"openrouter":false},
         "ai":{"provider":"openrouter","provider_name":"OpenRouter",
               "model":"vendor/model-uji","source":"konfigurasi",
               "config_exists":true,"module_version":"1.0.0"}}""")
    assertEquals("OpenRouter", ai?.providerName)
    assertEquals("vendor/model-uji", ai?.model)
    assertEquals("konfigurasi", ai?.source)
    assertEquals(false, ai?.keyPresent) // key penyedia aktif, bukan yang lain
    // Belum pernah terbaca berarti null; layar bilang begitu, bukan menebak.
    assertNull(AiShared.parse(""))
    assertNull(AiShared.parse("""{"ffmpeg":true}"""))
    assertNull(AiShared.parse("""{"ai":{"provider":"gemini"}}"""))
    assertNull(AiShared.parse("{rusak"))
  }

  @Test fun analisisTidakMengirimPenyediaAtauModel() {
    val a = TcCommands.analyze(
      "j1", Source(folder = "/f"), ClipSettings(preset = "reels"))
    // Sakelar TerIntegrasi sumber kebenarannya; aplikasi tidak punya pintu
    // untuk menimpanya lewat argumen.
    assertFalse(a.contains("--provider"))
    assertFalse(a.contains("--model"))
    assertTrue(a.containsAll(listOf("analyze", "--job-id", "j1", "--preset", "reels")))
  }
}
