#!/usr/bin/env python3
"""Tes TerClipper.  Tanpa jaringan, tanpa key sungguhan.

Jalankan: python3 -m unittest discover -s ~/workspace/clipper/tests -v
Render ffmpeg sungguhan ada di e2e_render.py, terpisah karena lambat.
"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..",
                                "app", "src", "main", "assets", "scripts"))
import tc_main as tc  # noqa: E402


def cues_every(n=60, step=3.0, dur=2.6, start=0.0):
    return [tc.Cue(start + i * step, start + i * step + dur,
                   f"kalimat nomor {i} tentang keberanian dan keluarga besar")
            for i in range(n)]


class SubtitleTest(unittest.TestCase):
    def test_srt(self):
        cues = tc.parse_srt_vtt(
            "1\n00:00:01,500 --> 00:00:04,000\nHalo <i>dunia</i>\nbaris dua\n\n"
            "2\n00:01:00,000 --> 00:01:02,250\nLanjutan\n")
        self.assertEqual(len(cues), 2)
        self.assertEqual((cues[0].start, cues[0].end), (1.5, 4.0))
        self.assertEqual(cues[0].plain, "Halo dunia baris dua")
        self.assertEqual(cues[1].start, 60.0)

    def test_vtt_dengan_id_dan_pengaturan(self):
        cues = tc.parse_srt_vtt(
            "WEBVTT\n\nintro-1\n00:02.000 --> 00:05.000 align:start\nHalo\n\n"
            "intro-2\n00:06.000 --> 00:08.000\nDunia\n")
        self.assertEqual([c.plain for c in cues], ["Halo", "Dunia"])
        self.assertEqual(cues[1].start, 6.0)

    def test_ass_dan_karaoke_asli(self):
        ass = ("[Script Info]\nPlayResX: 1080\n\n[Events]\n"
               "Format: Layer, Start, End, Style, Name, MarginL, MarginR, "
               "MarginV, Effect, Text\n"
               "Dialogue: 0,0:00:01.00,0:00:04.00,Default,,0,0,0,,"
               "{\\k100}Halo {\\k200}keberanian\n")
        cues = tc.parse_ass(ass)
        self.assertEqual(cues[0].plain, "Halo keberanian")
        words = tc.word_times(cues[0])
        self.assertEqual(words[0], (1.0, 2.0, "Halo"))      # waktu sungguhan
        self.assertEqual(words[1][0], 2.0)

    def test_interpolasi_kata_menutup_cue_persis(self):
        cue = tc.Cue(10.0, 14.0, "dia keberanianluarbiasa pergi")
        words = tc.word_times(cue)
        self.assertEqual(words[0][0], 10.0)
        self.assertEqual(words[-1][1], 14.0)
        self.assertGreater(words[1][1] - words[1][0], words[0][1] - words[0][0])

    def test_word_fixes_tidak_menggeser_waktu(self):
        cue = tc.Cue(5.0, 9.0, "Alhamdullilah kita sampai, Alhamdullilah!")
        before = tc.word_times(cue)
        after = tc.word_times(cue, {"alhamdullilah": "Alhamdulillah"})
        self.assertEqual([(s, e) for s, e, _ in before],
                         [(s, e) for s, e, _ in after])
        self.assertEqual(after[0][2], "Alhamdulillah")
        self.assertEqual(after[-1][2], "Alhamdulillah!")


class PresetProfileTest(unittest.TestCase):
    def test_preset_persis_spec(self):
        harap = {"tiktok": (1080, 1920, 30, 60), "reels": (1080, 1920, 20, 60),
                 "shorts": (1080, 1920, 30, 55), "facebook": (1080, 1920, 45, 90),
                 "x": (1920, 1080, 15, 60)}
        for nama, (w, h, lo, hi) in harap.items():
            s = tc.preset_spec(nama)
            self.assertEqual((s["width"], s["height"], s["min_s"], s["max_s"]),
                             (w, h, lo, hi), nama)
        self.assertGreater(tc.preset_spec("facebook")["font"],
                           tc.preset_spec("tiktok")["font"])
        self.assertEqual((tc.preset_spec("x", "1:1")["width"],
                          tc.preset_spec("x", "1:1")["height"]), (1080, 1080))
        self.assertEqual((tc.preset_spec("x", "4:5")["width"],
                          tc.preset_spec("x", "4:5")["height"]), (1080, 1350))
        with self.assertRaises(tc.TcError):
            tc.preset_spec("youtube")

    def test_profil_caption_target_dan_instruksi(self):
        spec = tc.preset_spec("tiktok")          # 30-60
        self.assertEqual(tc.PROFILES["film"]["caption_words"], (2, 4))
        self.assertEqual(tc.PROFILES["podcast"]["caption_words"], (3, 4))
        self.assertEqual(tc.PROFILES["dokumentasi"]["caption_words"], (4, 6))
        self.assertEqual(tc.target_duration(spec, tc.profile_spec("film")), 45.0)
        self.assertEqual(tc.target_duration(spec, tc.profile_spec("podcast")), 55.5)
        self.assertEqual(tc.target_duration(spec, tc.profile_spec("dokumentasi")), 49.5)
        for nama in tc.PROFILES:                  # target tidak melanggar rentang
            t = tc.target_duration(spec, tc.profile_spec(nama))
            self.assertTrue(spec["min_s"] <= t <= spec["max_s"])
        instruksi = [tc.PROFILES[n]["instruction"] for n in tc.PROFILES]
        self.assertEqual(len(set(instruksi)), 3)
        self.assertIn("punchline", tc.PROFILES["film"]["instruction"])
        self.assertIn("tengah jawaban", tc.PROFILES["podcast"]["instruction"])
        self.assertIn("heboh", tc.PROFILES["dokumentasi"]["instruction"])
        self.assertEqual(tc.PROFILES["dokumentasi"]["caption_style"], "tenang")

    def test_gaya_besar_mengurangi_kata(self):
        self.assertEqual(tc.caption_word_range(tc.profile_spec("film"), "besar"), (2, 3))
        self.assertEqual(tc.caption_word_range(tc.profile_spec("podcast"), "besar"), (2, 3))
        self.assertEqual(tc.caption_word_range(tc.profile_spec("dokumentasi"), "besar"), (3, 5))
        self.assertEqual(tc.caption_word_range(tc.profile_spec("film"), "sorot"), (2, 4))


class CandidateTest(unittest.TestCase):
    def setUp(self):
        self.cues = cues_every(80)               # 0..~240 dtk
        self.spec = tc.preset_spec("tiktok")

    def cand(self, **kw):
        d = {"start_s": 30.4, "end_s": 74.9, "title": "Keberanian Keluarga Besar",
             "hook": "Dengar dulu", "reason": "Utuh", "score": 80,
             "closing_question": "Menurutmu?", "keywords": ["keberanian", "ngawur"],
             "hashtags": ["#Keluarga", "fyp", "viral", "film arab", "a"]}
        d.update(kw)
        return d

    def test_tempel_ke_batas_cue_dan_bersihkan(self):
        out = tc.validate_candidates([self.cand()], self.cues, 240, self.spec)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["start_s"], 30.0)          # awal cue sungguhan
        self.assertEqual(out[0]["keywords"], ["keberanian"])   # 'ngawur' tidak di dialog
        self.assertEqual(out[0]["hashtags"], ["Keluarga", "filmarab"])
        self.assertEqual(out[0]["id"], 1)

    def test_rusak_dibuang(self):
        raw = [self.cand(start_s=50, end_s=40), self.cand(start_s="x"),
               self.cand(start_s=5000, end_s=5100), "bukan dict",
               ]
        self.assertEqual(tc.validate_candidates(raw, self.cues, 240, self.spec), [])
        # Judul kosong diperbaiki dari dialognya sendiri, bukan dikarang.
        out = tc.validate_candidates([self.cand(title="", keywords=[], hook="")],
                                     self.cues, 240, self.spec)
        self.assertTrue(3 <= len(out[0]["title"].split()) <= 5)

    def test_kepanjangan_dipangkas_kependekan_dipanjangkan(self):
        panjang = tc.validate_candidates([self.cand(start_s=0, end_s=200)],
                                         self.cues, 240, self.spec)[0]
        self.assertLessEqual(panjang["duration_s"], 66)
        pendek = tc.validate_candidates([self.cand(start_s=30, end_s=39)],
                                        self.cues, 240, self.spec)[0]
        self.assertGreaterEqual(pendek["duration_s"], 27)

    def test_tumpang_tindih_berat_skor_tinggi_menang(self):
        out = tc.validate_candidates(
            [self.cand(score=60), self.cand(start_s=33, end_s=78, score=95),
             self.cand(start_s=150, end_s=195, score=70)],
            self.cues, 240, self.spec)
        self.assertEqual(len(out), 2)
        self.assertEqual(out[0]["score"], 95)

    def test_judul_3_sampai_5_kata(self):
        out = tc.validate_candidates(
            [self.cand(title="Satu dua tiga empat lima enam tujuh delapan")],
            self.cues, 240, self.spec)
        self.assertEqual(len(out[0]["title"].split()), 5)
        out = tc.validate_candidates([self.cand(title="Keberanian")],
                                     self.cues, 240, self.spec)
        self.assertTrue(3 <= len(out[0]["title"].split()) <= 5)

    def test_payload_dibatasi(self):
        payload = {"candidates": [{"id": i, "preview_text": "x" * 9000,
                                   "title": "A B C"} for i in range(12)],
                   "source_title": "Film", "credit": "Sumber", "preset": "tiktok"}
        fit = tc.fit_payload(payload)
        self.assertLessEqual(len(json.dumps(fit, ensure_ascii=False,
                                            separators=(",", ":"))), 60000)
        self.assertEqual(fit["credit"], "Sumber")     # kredit tidak dikorbankan

    def test_fake_ai_deterministik_dan_valid(self):
        for profile in ("film", "podcast", "dokumentasi"):
            raw = tc.fake_candidates(self.cues, 240, self.spec,
                                     tc.profile_spec(profile), 4)
            out = tc.validate_candidates(raw, self.cues, 240, self.spec, 4)
            self.assertTrue(out, profile)
            self.assertEqual(raw, tc.fake_candidates(self.cues, 240, self.spec,
                                                     tc.profile_spec(profile), 4))
        film = tc.fake_candidates(self.cues, 240, self.spec, tc.profile_spec("film"), 4)
        pod = tc.fake_candidates(self.cues, 240, self.spec, tc.profile_spec("podcast"), 4)
        self.assertGreater(pod[0]["end_s"] - pod[0]["start_s"],
                           film[0]["end_s"] - film[0]["start_s"])


class DeadAirTest(unittest.TestCase):
    def setUp(self):
        self.cues = [tc.Cue(10, 13, "satu dua tiga empat"),
                     tc.Cue(13.4, 16, "lima enam tujuh"),       # jeda 0,4: tinggal
                     tc.Cue(20, 23, "delapan sembilan sepuluh"),  # jeda 4: dipangkas
                     tc.Cue(23.2, 26, "sebelas duabelas")]

    def test_jeda_besar_dibuang_napas_disisakan(self):
        segs = tc.speaking_segments(self.cues, 10, 26)
        self.assertEqual(segs, [(10, 16.25), (19.75, 26)])
        m = tc.TimeMap(segs)
        self.assertAlmostEqual(m.duration, 12.5)
        self.assertAlmostEqual(m(20.0), 6.5)       # awal ucapan kedua
        self.assertAlmostEqual(m(18.0), 6.25)      # di dalam jeda yang dibuang

    def test_jeda_awal_dan_akhir(self):
        segs = tc.speaking_segments(self.cues, 5, 32)
        self.assertEqual(segs[0][0], 9.75)
        self.assertEqual(segs[-1][1], 26.25)

    def test_tanpa_jeda_dan_tanpa_cue(self):
        rapat = [tc.Cue(0, 3, "a b"), tc.Cue(3.2, 6, "c d")]
        self.assertEqual(tc.speaking_segments(rapat, 0, 6), [(0, 6)])
        self.assertEqual(tc.speaking_segments([], 2, 9), [(2, 9)])
        self.assertAlmostEqual(tc.TimeMap([(2, 9)])(5), 3)

    def test_caption_tetap_sinkron_sesudah_pemetaan(self):
        segs = tc.speaking_segments(self.cues, 10, 26)
        m = tc.TimeMap(segs)
        caps = tc.build_captions(self.cues, 10, 26, m, 2, 4)
        self.assertTrue(all(0 <= c["start"] < c["end"] <= m.duration for c in caps))
        self.assertEqual([c["start"] for c in caps],
                         sorted(c["start"] for c in caps))
        # Kata pertama sesudah jeda muncul tepat saat ucapannya, bukan 4 dtk telat.
        sesudah = [c for c in caps if "delapan" in c["words"]][0]
        self.assertAlmostEqual(sesudah["start"], 6.5, places=2)
        for a, b in zip(caps, caps[1:]):
            self.assertLessEqual(a["end"], b["start"] + 0.001)


class CaptionAssTest(unittest.TestCase):
    def test_pengelompokan(self):
        for n in range(1, 30):
            for lo, hi in ((2, 4), (3, 4), (4, 6), (2, 3), (3, 5)):
                sizes = tc.group_sizes(n, lo, hi)
                self.assertEqual(sum(sizes), n)
                if n > hi:
                    self.assertTrue(all(lo - 1 <= s <= hi for s in sizes), (n, lo, hi, sizes))
        self.assertEqual(tc.group_sizes(5, 2, 4), [3, 2])

    def test_kata_kunci_berwarna_dan_tenang_tanpa_warna(self):
        sorot = tc.highlight(["Keberanian", "itu", "nyata"], ["keberanian"], "sorot")
        self.assertIn(r"{\c&H0000FFFF}Keberanian", sorot)
        tenang = tc.highlight(["Keberanian", "itu"], ["keberanian"], "tenang")
        self.assertIn(r"{\b1}Keberanian", tenang)
        self.assertNotIn("FFFF", tenang)

    def test_safe_zone_semua_preset_dan_gaya(self):
        specs = [tc.preset_spec(n) for n in tc.PRESETS] + \
                [tc.preset_spec("x", "1:1"), tc.preset_spec("x", "4:5")]
        for spec in specs:
            for style in tc.CAPTION_STYLES:
                lay = tc.layout(spec, style)
                safe = lay["safe"]
                for nama in ("title_pos", "credit_pos", "watermark_pos",
                             "question_pos", "caption_pos"):
                    _, x, y = lay[nama]
                    self.assertTrue(safe["x_min"] <= x <= safe["x_max"],
                                    (spec, style, nama, x))
                    self.assertTrue(safe["y_min"] <= y <= safe["y_max"],
                                    (spec, style, nama, y))
                # Margin kanan menahan teks terbungkus di luar 15% kanan.
                self.assertLessEqual(lay["width"] - lay["margin_r"], safe["x_max"])
                ass = tc.build_ass(spec, style,
                                   [{"start": 0, "end": 2, "words": ["halo", "dunia"]}],
                                   title="Judul Tiga Kata", credit_short="Sumber: Kanal",
                                   watermark="ulil", closing_question="Menurutmu?",
                                   duration=30, keywords=["dunia"])
                for x, y in __import__("re").findall(r"\\pos\((\d+),(\d+)\)", ass):
                    self.assertTrue(safe["x_min"] <= int(x) <= safe["x_max"])
                    self.assertTrue(safe["y_min"] <= int(y) <= safe["y_max"])
                self.assertIn(f"PlayResX: {spec['width']}", ass)

    def test_gaya_besar_lebih_besar_pertanyaan_di_akhir(self):
        spec = tc.preset_spec("tiktok")
        self.assertGreater(tc.layout(spec, "besar")["caption_font"],
                           tc.layout(spec, "sorot")["caption_font"] * 1.3)
        ass = tc.build_ass(spec, "sorot", [], title="A B C", credit_short="Sumber",
                           closing_question="Menurutmu?", duration=40)
        self.assertIn("0:00:38.00,0:00:40.00,Question", ass)


class AiErrorTest(unittest.TestCase):
    """Perilaku error yang dulu milik klien sendiri, sekarang modul bersama.

    Tesnya tetap menuntut perilaku yang sama — permanen berhenti seketika,
    429 menghormati Retry-After, gangguan terbatas — tetapi kliennya datang
    dari make_ai_client, jadi angka TerClipper yang ikut teruji juga.
    """

    def client(self, responses, **kw):
        antrian = list(responses)
        tidur = []
        resolved = tc.ter_ai.resolve_provider(config={"default": "gemini"})
        c = tc.make_ai_client(
            resolved=resolved, transport=lambda *a: antrian.pop(0),
            sleep=tidur.append, environ={"GEMINI_API_KEY": "kunci-tes"},
            bashrc="/tidak/ada/.bashrc", **kw)
        c.tidur = tidur
        return c

    def test_klasifikasi(self):
        ta = tc.ter_ai
        for status, jenis in ((400, ta.PermanentError), (401, ta.PermanentError),
                              (403, ta.PermanentError), (404, ta.PermanentError),
                              (429, ta.RateLimitError), (500, ta.TransientError),
                              (503, ta.TransientError)):
            with self.assertRaises(jenis):
                ta.raise_for_status(ta.HttpResponse(status, {}, '{"error":{"message":"x"}}'),
                                    "gemini", "m")
        ta.raise_for_status(ta.HttpResponse(200, {}, "{}"), "gemini", "m")

    def test_permanen_berhenti_seketika(self):
        c = self.client([tc.ter_ai.HttpResponse(404, {}, "{}")])
        with self.assertRaises(tc.ter_ai.PermanentError) as ctx:
            c.call("s", "u")
        self.assertEqual(c.calls, 1)
        self.assertEqual(c.tidur, [])
        self.assertIn("pensiun", str(ctx.exception))

    def test_429_menghormati_retry_after_lalu_berhasil(self):
        ok = tc.ter_ai.HttpResponse(200, {}, json.dumps(
            {"candidates": [{"content": {"parts": [{"text": '{"candidates":[]}'}]}}]}))
        c = self.client([tc.ter_ai.HttpResponse(429, {"retry-after": "42"}, "{}"), ok])
        self.assertIn("candidates", c.call("s", "u"))
        self.assertEqual(c.tidur, [42.0])

    def test_429_terus_berhenti_rapi_tanpa_pindah_penyedia(self):
        c = self.client([tc.ter_ai.HttpResponse(429, {"retry-after": "10"}, "{}")] * 5)
        with self.assertRaises(tc.ter_ai.RateLimitExhausted) as ctx:
            c.call("s", "u")
        self.assertIn("OpenRouter", str(ctx.exception))
        self.assertIn("TerIntegrasi", str(ctx.exception))
        self.assertIn("tidak memutar key", str(ctx.exception))
        self.assertEqual(c.calls, 3)               # dua kali menunggu, lalu berhenti

    def test_5xx_diulang_terbatas(self):
        c = self.client([tc.ter_ai.HttpResponse(503, {}, "{}")] * 5)
        with self.assertRaises(tc.ter_ai.AiError):
            c.call("s", "u")
        self.assertEqual(c.calls, 3)

    def test_key_dari_bashrc_tanpa_dieksekusi(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, ".bashrc")
            open(path, "w").write(
                "export GEMINI_API_KEY=lama\n"
                "echo jahat\n"
                "export GEMINI_API_KEY='baru'\n"
                "OPENROUTER_API_KEY=or-123\n")
            # Yang boleh keluar cuma ada/tidaknya, jadi itu yang dituntut.
            self.assertTrue(tc.ter_ai.key_present("gemini", environ={}, bashrc=path))
            self.assertTrue(tc.ter_ai.key_present("openrouter", environ={}, bashrc=path))
            self.assertFalse(tc.ter_ai.key_present(
                "gemini", environ={}, bashrc=os.path.join(d, "tidak-ada")))

    def test_tanpa_key_pesan_jelas(self):
        with self.assertRaises(tc.TcError) as ctx:
            tc.make_ai_client(
                resolved=tc.ter_ai.resolve_provider(config={"default": "openrouter"}),
                environ={}, bashrc="/tidak/ada/.bashrc")
        self.assertIn("OPENROUTER_API_KEY", str(ctx.exception))
        self.assertIn("TerIntegrasi", str(ctx.exception))

    def test_parse_json_model(self):
        parse = lambda t: tc.bungkus_kandidat(tc.ter_ai.parse_model_json(t))
        self.assertEqual(parse('```json\n{"a":1}\n```'), {"a": 1})
        # Daftar dari call_json dibungkus jadi kandidat di sisi TerClipper.
        self.assertEqual(parse('[{"a":1}]'), {"candidates": [{"a": 1}]})
        with self.assertRaises(tc.ter_ai.ModelOutputError):
            parse("maaf, tidak bisa")

class DiscoverTest(unittest.TestCase):
    def test_downloads_rata_dan_folder_job(self):
        with tempfile.TemporaryDirectory() as d:
            dl = os.path.join(d, "Download"); os.makedirs(dl)
            for nama in ("Film Satu [YGTBEXqt3rs].mkv",
                         "Film Satu [YGTBEXqt3rs].hardsub.mp4",
                         "Film Satu [YGTBEXqt3rs].id.srt",
                         "Film Satu [YGTBEXqt3rs].ar.srt",
                         "Film Dua [abcdefghijk].hardsub.mp4",
                         "Film Dua [abcdefghijk].id.srt",
                         "Tanpa Subtitle.mp4"):
                open(os.path.join(dl, nama), "w").write("x")
            json.dump({"original_title": "Film Satu Asli",
                       "source_url": "https://www.youtube.com/watch?v=YGTBEXqt3rs"},
                      open(os.path.join(dl, "Film Satu [YGTBEXqt3rs].metadata.json"), "w"))
            job = os.path.join(d, "tmp", "zzzzzzzzzzz"); os.makedirs(job)
            for nama in ("source.mp4", "translated.id.srt", "title.txt"):
                open(os.path.join(job, nama), "w").write("Film Job" if nama == "title.txt" else "x")
            entries = tc.discover([dl, os.path.join(d, "tmp")])
            self.assertEqual(len(entries), 3)
            satu = [e for e in entries if "Satu" in e["title"]][0]
            self.assertTrue(satu["video"].endswith(".mkv"))       # softsub menang
            self.assertTrue(satu["subtitle"].endswith(".id.srt"))
            self.assertTrue(satu["has_metadata"])
            self.assertEqual(satu["title"], "Film Satu Asli")
            sumber = tc.resolve_source(dl, satu["video"], satu["subtitle"])
            self.assertEqual(sumber["url"],
                             "https://www.youtube.com/watch?v=YGTBEXqt3rs")
            self.assertIn("YGTBEXqt3rs", sumber["credit"])
            self.assertTrue(any(e["title"] == "Film Job" for e in entries))

    def test_folder_tanpa_pasangan_gagal_jelas(self):
        with tempfile.TemporaryDirectory() as d:
            open(os.path.join(d, "a.mp4"), "w").write("x")
            with self.assertRaises(tc.TcError) as ctx:
                tc.resolve_source(d)
            self.assertIn("subtitle", str(ctx.exception))


class EditsMetadataTest(unittest.TestCase):
    def setUp(self):
        self.cand = {"id": 1, "start_s": 30.0, "end_s": 75.0, "duration_s": 45.0,
                     "title": "Judul Lama Sekali", "hook": "Hooknya",
                     "closing_question": "Lama?", "keywords": [], "score": 80,
                     "hashtags": ["keluarga"]}
        self.spec = tc.preset_spec("tiktok")

    def test_edits_diterapkan_dan_boleh_keluar_preset(self):
        out = tc.apply_edits(self.cand, {"start_s": 28, "end_s": 100,
                                         "title": "Judul Baru Manusia",
                                         "closing_question": "Baru?",
                                         "word_fixes": {"salah": "benar"},
                                         "thumbnail_s": 40}, 240, self.spec)
        self.assertEqual((out["start_s"], out["end_s"], out["title"]),
                         (28.0, 100.0, "Judul Baru Manusia"))
        self.assertTrue(out["outside_preset"])     # 72 dtk > 60, keputusan manusia
        self.assertEqual(out["word_fixes"], {"salah": "benar"})
        self.assertEqual(out["thumbnail_s"], 40.0)

    def test_rentang_absurd_ditolak(self):
        for edit in ({"start_s": 30, "end_s": 33}, {"start_s": 0, "end_s": 200},
                     {"start_s": 60, "end_s": 40}, {"start_s": -5, "end_s": 40},
                     {"start_s": 200, "end_s": 300}):
            with self.assertRaises(tc.TcError, msg=str(edit)):
                tc.apply_edits(self.cand, edit, 240, self.spec)

    def test_metadata_kredit_dan_url_wajib(self):
        with tempfile.TemporaryDirectory() as d:
            cand = tc.apply_edits(self.cand, {"title": "Judul Baru Manusia"}, 240, self.spec)
            source = {"title": "Film Asli", "url": "https://www.youtube.com/watch?v=abc",
                      "credit": "Video asli: Film Asli | https://www.youtube.com/watch?v=abc",
                      "video": "/x/film.mkv", "channel": "Kanal"}
            path, txt = tc.write_clip_metadata(
                os.path.join(d, "klip"), cand, source, self.spec, "podcast",
                {"duration": 42.5, "width": 1080, "height": 1920},
                os.path.join(d, "klip.mp4"), os.path.join(d, "klip.jpg"),
                source["credit"])
            m = json.load(open(path))
            self.assertEqual(m["schema_version"], 1)
            self.assertEqual(m["app"], "TerClipper")
            self.assertIn("https://www.youtube.com/watch?v=abc", m["description"])
            self.assertIn("Film Asli", m["description"])
            self.assertEqual(m["source"]["url"], source["url"])
            self.assertEqual(m["candidate"]["id"], 1)
            self.assertEqual(m["profile"], "podcast")
            self.assertTrue(os.path.isfile(txt))
            for bidang in ("title", "description", "hashtags", "preset",
                           "duration_s", "width", "height", "clip_path",
                           "thumbnail_path", "created_at"):
                self.assertIn(bidang, m)


class FiltergraphTest(unittest.TestCase):
    def test_blur_crop_musik_dan_tanpa_audio(self):
        spec = tc.preset_spec("tiktok")
        graph, _ = tc.build_filtergraph(spec, [(0, 10), (14, 30)], frame="blur",
                                        ass_path="/tmp/a.ass", duration=26)
        self.assertIn("concat=n=2", graph)
        self.assertIn("gblur", graph)
        self.assertIn("dynaudnorm", graph)
        self.assertNotIn("loudnorm", graph)
        crop, _ = tc.build_filtergraph(spec, [(0, 30)], frame="crop", duration=30)
        self.assertIn("crop=1080:1920", crop)
        musik, _ = tc.build_filtergraph(spec, [(0, 30)], music=True, duration=30)
        self.assertIn("sidechaincompress", musik)
        hening, notes = tc.build_filtergraph(spec, [(0, 30)], has_audio=False,
                                             duration=30)
        self.assertIn("anullsrc", hening)
        self.assertTrue(notes)

    def test_denoise_hanya_bila_filternya_ada(self):
        spec = tc.preset_spec("x")
        lama = tc._FILTERS
        try:
            tc._FILTERS = {"ass", "dynaudnorm"}
            graph, notes = tc.build_filtergraph(spec, [(0, 20)], denoise=True,
                                                duration=20)
            self.assertNotIn("afftdn", graph)
            self.assertIn("tanpa denoise", notes[0])
            tc._FILTERS = {"ass", "afftdn"}
            graph, _ = tc.build_filtergraph(spec, [(0, 20)], denoise=True, duration=20)
            self.assertIn("afftdn", graph)
        finally:
            tc._FILTERS = lama


class ReporterTest(unittest.TestCase):
    def test_broadcast_gagal_lembut_dan_persen_jujur(self):
        import io
        from contextlib import redirect_stdout
        r = tc.Reporter("job1", am_path="")
        buf = io.StringIO()
        with redirect_stdout(buf):
            r.running("AI memilih momen", "menunggu", indeterminate=True)
            r.running("Merender klip", "klip 1", indeterminate=False, clip_index=1,
                      clip_total=2, clip_percent=50, overall_percent=25,
                      candidate_id=3)
        baris = [json.loads(x) for x in buf.getvalue().splitlines()]
        self.assertEqual(baris[0]["percent"], -1)
        self.assertTrue(json.loads(baris[0]["payload_json"])["indeterminate"])
        self.assertNotIn("clip_total", json.loads(baris[0]["payload_json"]))
        self.assertEqual(baris[1]["percent"], 25)
        payload = json.loads(baris[1]["payload_json"])
        self.assertEqual((payload["clip_index"], payload["clip_total"],
                          payload["clip_percent"], payload["overall_percent"],
                          payload["candidate_id"]), (1, 2, 50, 25, 3))

    def _am_palsu(self, kode_eksplisit):
        """Skrip am palsu: catat argv tiap panggilan, gagal bila ada -p."""
        d = tempfile.mkdtemp()
        log = os.path.join(d, "argv.jsonl")
        am = os.path.join(d, "am")
        with open(am, "w", encoding="utf-8") as f:
            f.write("#!/usr/bin/env python3\n"
                    "import json, sys\n"
                    f"open({log!r}, 'a').write(json.dumps(sys.argv[1:]) + chr(10))\n"
                    f"sys.exit({kode_eksplisit} if '-p' in sys.argv else 0)\n")
        os.chmod(am, 0o755)
        return am, log

    def test_broadcast_eksplisit_ke_paket_aplikasi(self):
        import io
        from contextlib import redirect_stdout
        am, log = self._am_palsu(kode_eksplisit=0)
        with redirect_stdout(io.StringIO()):
            tc.Reporter("j1", am_path=am).emit("done", "Selesai", "ok", 100, {})
        semua = [json.loads(x) for x in open(log, encoding="utf-8")]
        panggilan = [a for a in semua if tc.ACTION in a]
        self.assertEqual(len(panggilan), 1)  # eksplisit berhasil, tanpa cadangan
        self.assertEqual(panggilan[0][:5], ["broadcast", "-a", tc.ACTION,
                                            "-p", "com.ulil.terclipper"])
        # Kabar keduanya ke TerIntegrasi; bentuknya diuji test_kabar_dan_ai_130.
        self.assertEqual(len([a for a in semua
                              if tc.ter_ai.FAMILY_ACTION in a]), 1)

    def test_broadcast_jatuh_ke_implisit_bila_eksplisit_gagal(self):
        import io
        from contextlib import redirect_stdout
        am, log = self._am_palsu(kode_eksplisit=1)
        buf = io.StringIO()
        with redirect_stdout(buf):
            record = tc.Reporter("j2", am_path=am).emit("error", "Render", "x", -1, {})
        semua = [json.loads(x) for x in open(log, encoding="utf-8")]
        panggilan = [a for a in semua if tc.ACTION in a]
        self.assertEqual(len(panggilan), 2)
        # am yang menolak -p juga menolak kabar keluarga, dan itu tidak
        # menggagalkan apa pun.
        self.assertEqual(len([a for a in semua
                              if tc.ter_ai.FAMILY_ACTION in a]), 1)
        self.assertIn("-p", panggilan[0])
        self.assertNotIn("-p", panggilan[1])  # cadangan implisit lama
        self.assertEqual(record["state"], "error")  # pekerjaan tidak ikut mati
        self.assertIn('"state": "error"', buf.getvalue())

    def test_am_tidak_ada_tidak_menjatuhkan_pekerjaan(self):
        import io
        from contextlib import redirect_stdout
        buf = io.StringIO()
        with redirect_stdout(buf):
            record = tc.Reporter("j3", am_path="/tidak/ada/am").emit(
                "done", "Selesai", "ok", 100, {})
        self.assertEqual(record["percent"], 100)
        self.assertIn('"state": "done"', buf.getvalue())


if __name__ == "__main__":
    unittest.main(verbosity=2)


class FolderTidakSahTest(unittest.TestCase):
    """Skrip ini pemeriksa terakhir path; pesannya harus menyebut yang kurang."""

    def folder(self, *nama, isi=None):
        d = tempfile.mkdtemp()
        for n in nama:
            with open(os.path.join(d, n), "w", encoding="utf-8") as f:
                f.write((isi or {}).get(n, "x"))
        return d

    def test_foldernya_tidak_ada(self):
        with self.assertRaises(tc.TcError) as c:
            tc.resolve_source("/storage/emulated/0/Download/tidak-pernah-ada")
        self.assertIn("Foldernya tidak ada", str(c.exception))
        self.assertIn("tidak-pernah-ada", str(c.exception))

    def test_video_ada_subtitle_tidak_ketemu(self):
        d = self.folder("Film [YGTBEXqt3rs].mkv")
        with self.assertRaises(tc.TcError) as c:
            tc.resolve_source(d)
        self.assertIn("subtitlenya tidak ketemu", str(c.exception))
        self.assertIn(".id.srt", str(c.exception))

    def test_subtitle_ada_video_tidak_ketemu(self):
        d = self.folder("Film [YGTBEXqt3rs].id.srt", "Film [YGTBEXqt3rs].ar.srt")
        with self.assertRaises(tc.TcError) as c:
            tc.resolve_source(d)
        self.assertIn("videonya tidak ketemu", str(c.exception))
        self.assertIn("mode subtitle", str(c.exception))

    def test_folder_kosong_dan_nama_tidak_berpasangan(self):
        with self.assertRaises(tc.TcError) as c:
            tc.resolve_source(self.folder())
        self.assertIn("kosong dari video maupun subtitle", str(c.exception))
        d = self.folder("a.mkv", "b.mp4", "c.srt", "d.srt")
        with self.assertRaises(tc.TcError) as c:
            tc.resolve_source(d)
        self.assertIn("tidak berpasangan", str(c.exception))

    def test_metadata_rusak_lanjut_tanpa_metadata(self):
        d = self.folder("Film Pulang [YGTBEXqt3rs].mkv",
                        "Film Pulang [YGTBEXqt3rs].id.srt",
                        "Film Pulang [YGTBEXqt3rs].metadata.json",
                        isi={"Film Pulang [YGTBEXqt3rs].metadata.json": "{rusak,"})
        s = tc.resolve_source(d)
        self.assertEqual(s["title"], "Film Pulang")          # dari nama berkas
        self.assertIn("YGTBEXqt3rs", s["url"])               # kredit tetap ada
        self.assertIn("metadata.json-nya rusak", s["warnings"][0])
        self.assertIn("lanjut tanpa metadata", s["warnings"][0])

    def test_metadata_versi_lebih_baru_tetap_dipakai(self):
        d = self.folder("Film [YGTBEXqt3rs].mkv", "Film [YGTBEXqt3rs].id.srt",
                        "Film [YGTBEXqt3rs].metadata.json",
                        isi={"Film [YGTBEXqt3rs].metadata.json": json.dumps(
                            {"version": 2, "original_title": "Judul Asli",
                             "source_url": "https://www.youtube.com/watch?v=YGTBEXqt3rs"})})
        s = tc.resolve_source(d)
        self.assertEqual(s["title"], "Judul Asli")
        self.assertIn("versi 2", s["warnings"][0])

    def test_hasil_termuxtube_apa_adanya(self):
        # Downloads rata persis keluaran termux-url-opener mode 6 + metadata,
        # dan folder job ~/.yt_automation_tmp/<id>/.
        d = self.folder(
            "Film Pulang [YGTBEXqt3rs].mkv", "Film Pulang [YGTBEXqt3rs].id.srt",
            "Film Pulang [YGTBEXqt3rs].id.ass", "Film Pulang [YGTBEXqt3rs].ar.srt",
            "Film Pulang [YGTBEXqt3rs].metadata.txt",
            "Film Pulang [YGTBEXqt3rs].metadata.json",
            isi={"Film Pulang [YGTBEXqt3rs].metadata.json": json.dumps(
                {"version": 1, "job_id": "YGTBEXqt3rs", "video_id": "YGTBEXqt3rs",
                 "status": "ok", "titles": ["A", "B", "C"], "description": "x",
                 "hashtags": [], "source_url": "https://www.youtube.com/watch?v=YGTBEXqt3rs",
                 "original_title": "Film Pulang", "duration_sec": 5400.0,
                 "width": 1280, "height": 720, "orientation": "landscape",
                 "output_kind": "softsub-mkv"})})
        s = tc.resolve_source(d)
        self.assertTrue(s["video"].endswith(".mkv"))
        self.assertTrue(s["subtitle"].endswith(".id.srt"))   # bukan .ar.srt
        self.assertEqual(s["warnings"], [])
        job = self.folder("source.mp4", "translated.id.srt", "styled.ass",
                          "cleaned.srt", "info.json", "done.json", "title.txt",
                          isi={"title.txt": "Film Job",
                               "info.json": json.dumps(
                                   {"title": "Film Job", "id": "YGTBEXqt3rs",
                                    "channel": "Kanal Uji",
                                    "webpage_url": "https://www.youtube.com/watch?v=YGTBEXqt3rs"})})
        s = tc.resolve_source(job)
        self.assertTrue(s["subtitle"].endswith("translated.id.srt"))
        self.assertEqual(s["channel"], "Kanal Uji")
        self.assertIn("Kanal Uji", s["credit"])

    def test_broadcast_error_dari_main(self):
        import io
        from contextlib import redirect_stdout
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = tc.main(["analyze", "--job-id", "x",
                            "--folder", "/tidak/ada/sama/sekali"])
        self.assertEqual(code, 1)
        baris = [json.loads(x) for x in buf.getvalue().splitlines() if x.strip()]
        self.assertEqual(baris[-1]["state"], "error")
        self.assertIn("Foldernya tidak ada", baris[-1]["message"])
        self.assertEqual(baris[-1]["percent"], -1)


class HeartbeatTest(unittest.TestCase):
    def test_kabar_berkala_saat_menunggu_ai(self):
        import io, time
        from contextlib import redirect_stdout
        os.environ["TC_HEARTBEAT_S"] = "0.05"
        try:
            r = tc.Reporter("j", am_path="")
            buf = io.StringIO()
            with redirect_stdout(buf):
                with r.heartbeat("AI memilih momen", "menunggu"):
                    time.sleep(0.18)
        finally:
            os.environ.pop("TC_HEARTBEAT_S", None)
        baris = [json.loads(x) for x in buf.getvalue().splitlines() if x.strip()]
        self.assertGreaterEqual(len(baris), 2)
        self.assertTrue(all(b["percent"] == -1 for b in baris))   # tidak dikarang
