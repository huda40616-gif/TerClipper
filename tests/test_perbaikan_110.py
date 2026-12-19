#!/usr/bin/env python3
"""Tes perbaikan TerClipper v1.1.0 dari audit integrasi keluarga Ter.

Yang dijaga di sini: kontrak metadata bersama (dua nama versi, kolom
aditif, pembaca yang tidak diam), nama generik yang tidak boleh menempelkan
film lain, checkpoint yang memuat folder keluaran dan isi subtitle, dan
payload broadcast yang berversi serta muat di baris perintah am.

Jalankan: python3 -m unittest discover -s tests -v
"""
import base64
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..",
                                "app", "src", "main", "assets", "scripts"))
import tc_main as tc  # noqa: E402

ID_A = "YGTBEXqt3rs"
ID_B = "abcdefghijk"


def tulis(folder, nama, isi="x"):
    path = os.path.join(folder, nama)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    mode = "wb" if isinstance(isi, bytes) else "w"
    with open(path, mode, **({} if mode == "wb" else {"encoding": "utf-8"})) as f:
        f.write(isi)
    return path


def metadata_film(**kw):
    data = {"version": 1, "job_id": ID_A, "video_id": ID_A, "status": "ok",
            "titles": ["A"], "description": "x", "hashtags": [],
            "source_url": f"https://www.youtube.com/watch?v={ID_A}",
            "original_title": "Film Pulang", "duration_sec": 5400.0,
            "width": 1280, "height": 720, "orientation": "landscape"}
    data.update(kw)
    return data


class MetadataKlipTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.cand = tc.apply_edits(
            {"id": 1, "start_s": 30.0, "end_s": 75.0, "duration_s": 45.0,
             "title": "Judul Klip Manusia", "hook": "Hooknya",
             "closing_question": "Menurutmu?", "keywords": [], "score": 80,
             "hashtags": ["keluarga"]}, {}, 240, tc.preset_spec("tiktok"))
        self.source = {"title": "Film Asli", "url": f"https://www.youtube.com/watch?v={ID_A}",
                       "credit": f"Video asli: Film Asli | https://www.youtube.com/watch?v={ID_A}",
                       "video": f"/dl/Film [{ID_A}]/Film [{ID_A}].mkv",
                       "subtitle": f"/dl/Film [{ID_A}]/Film [{ID_A}].id.srt",
                       "channel": "Kanal", "video_id": ID_A}

    def tulis_klip(self, folder="TerClipper", media=None, source=None):
        keluar = os.path.join(self.d, folder)
        os.makedirs(keluar, exist_ok=True)
        base = os.path.join(keluar, "Film Asli - klip 01 - Judul")
        path, _ = tc.write_clip_metadata(
            base, self.cand, source or self.source, tc.preset_spec("tiktok"),
            "film", media or {"duration": 42.5, "width": 1080, "height": 1920},
            base + ".mp4", base + ".jpg", self.source["credit"],
            job_id="tc-render-1")
        with open(path, encoding="utf-8") as f:
            return json.load(f)

    def test_kontrak_bersama_lengkap_dan_kolom_lama_utuh(self):
        m = self.tulis_klip()
        self.assertEqual(m["schema_version"], 1)
        self.assertEqual(m["version"], m["schema_version"])
        self.assertEqual(m["producer"], "TerClipper")
        self.assertEqual(m["video_file"], "Film Asli - klip 01 - Judul.mp4")
        self.assertEqual(m["subtitle_file"], f"Film [{ID_A}].id.srt")
        self.assertEqual(m["folder_name"], "TerClipper")
        for kunci in ("video_file", "subtitle_file", "folder_name"):
            self.assertNotIn("/", m[kunci], kunci)   # nama saja, bukan path
        # Kolom keluarga supaya TerUpload tidak kehilangan judul/kredit.
        self.assertEqual(m["titles"], ["Judul Klip Manusia"])
        self.assertEqual(m["source_url"], self.source["url"])
        self.assertEqual(m["duration_sec"], m["duration_s"])
        self.assertEqual(m["orientation"], "portrait")
        self.assertEqual(m["status"], "ok")
        self.assertEqual(m["original_title"], "Film Asli")
        self.assertEqual(m["job_id"], "tc-render-1")
        self.assertEqual(m["video_id"], ID_A)
        # Kolom lama tidak diganti nama atau tipe.
        for kunci in ("app", "title", "description", "hashtags", "profile",
                      "preset", "duration_s", "width", "height", "source",
                      "candidate", "clip_path", "thumbnail_path", "created_at",
                      "edited", "outside_preset_range"):
            self.assertIn(kunci, m)
        self.assertEqual(m["source"]["url"], self.source["url"])

    def test_kolom_tidak_diketahui_tidak_dikarang(self):
        source = dict(self.source)
        source.pop("subtitle"); source.pop("video_id")
        m = self.tulis_klip(source=source)
        self.assertNotIn("subtitle_file", m)
        self.assertNotIn("video_id", m)
        self.assertEqual(m["video_file"], "Film Asli - klip 01 - Judul.mp4")

    def test_orientasi_dari_ukuran_sungguhan(self):
        m = self.tulis_klip(media={"duration": 20, "width": 1920, "height": 1080})
        self.assertEqual(m["orientation"], "landscape")

    def test_nan_tidak_pernah_tertulis(self):
        with self.assertRaises(ValueError):
            tc.write_json_atomic(os.path.join(self.d, "rusak.json"),
                                 {"duration_sec": float("nan")})
        self.assertFalse(os.path.exists(os.path.join(self.d, "rusak.json")))


class PembacaMetadataTest(unittest.TestCase):
    def folder_film(self, metadata=None, nama_metadata=None, mentah=None):
        d = tempfile.mkdtemp()
        folder = os.path.join(d, f"Film Pulang [{ID_A}]")
        os.makedirs(folder)
        tulis(folder, f"Film Pulang [{ID_A}].mkv")
        tulis(folder, f"Film Pulang [{ID_A}].id.srt")
        if metadata is not None or mentah is not None:
            tulis(folder, nama_metadata or f"Film Pulang [{ID_A}].metadata.json",
                  mentah if mentah is not None else json.dumps(metadata))
        return folder

    def test_berkas_lama_version_saja_tetap_sah(self):
        s = tc.resolve_source(self.folder_film(metadata_film()))
        self.assertEqual(s["title"], "Film Pulang")
        self.assertEqual(s["warnings"], [])
        self.assertEqual(s["video_id"], ID_A)

    def test_schema_version_saja_dan_dua_duanya_sama(self):
        lama = metadata_film(); lama.pop("version"); lama["schema_version"] = 1
        self.assertEqual(tc.resolve_source(self.folder_film(lama))["warnings"], [])
        dua = metadata_film(schema_version=1, producer="TermuxTube",
                            video_file=f"Film Pulang [{ID_A}].mkv",
                            subtitle_file=f"Film Pulang [{ID_A}].id.srt",
                            folder_name=f"Film Pulang [{ID_A}]")
        s = tc.resolve_source(self.folder_film(dua))
        self.assertEqual(s["warnings"], [])
        self.assertIn(ID_A, s["url"])

    def test_tanpa_nomor_versi_tetap_dibaca(self):
        data = metadata_film(); data.pop("version")
        s = tc.resolve_source(self.folder_film(data))
        self.assertEqual(s["title"], "Film Pulang")
        self.assertEqual(s["warnings"], [])

    def test_versi_lebih_baru_diperingatkan_untuk_kedua_nama(self):
        # Ini lubang auditnya: dulu hanya "version" yang dibaca, jadi
        # schema_version 2 tidak akan pernah memunculkan peringatan.
        for kunci in ("version", "schema_version"):
            data = metadata_film(); data.pop("version"); data[kunci] = 2
            s = tc.resolve_source(self.folder_film(data))
            self.assertEqual(s["title"], "Film Pulang", kunci)   # tetap dipakai
            self.assertTrue(any("versi 2" in w and "lebih baru" in w
                                for w in s["warnings"]), (kunci, s["warnings"]))

    def test_dua_nama_versi_berbeda_ditolak_dengan_sebab(self):
        s = tc.resolve_source(self.folder_film(
            metadata_film(schema_version=2, version=1,
                          original_title="Judul Dari Berkas Ditolak")))
        self.assertNotEqual(s["title"], "Judul Dari Berkas Ditolak")
        self.assertTrue(any("ditolak" in w and "schema_version 2" in w
                            for w in s["warnings"]), s["warnings"])
        self.assertIn(ID_A, s["url"])       # kredit dari nama berkas tetap ada

    def test_bom_diterima_nan_dan_json_rusak_ditolak(self):
        bom = b"\xef\xbb\xbf" + json.dumps(metadata_film()).encode("utf-8")
        s = tc.resolve_source(self.folder_film(mentah=bom))
        self.assertEqual(s["title"], "Film Pulang")
        self.assertEqual(s["warnings"], [])
        s = tc.resolve_source(self.folder_film(
            mentah='{"version": 1, "duration_sec": NaN, "original_title": "X"}'))
        self.assertTrue(any("NaN" in w for w in s["warnings"]), s["warnings"])
        self.assertNotEqual(s["title"], "X")

    def test_status_gagal_tanpa_peduli_huruf(self):
        s = tc.resolve_source(self.folder_film(metadata_film(
            status="Failed", error="model pensiun",
            original_title="Judul Gagal")))
        self.assertNotEqual(s["title"], "Judul Gagal")
        self.assertTrue(any("gagal" in w and "model pensiun" in w
                            for w in s["warnings"]), s["warnings"])

    def test_tipe_kolom_salah_terlihat_bukan_diam(self):
        s = tc.resolve_source(self.folder_film(metadata_film(
            version="2", source_url=12345)))
        self.assertTrue(any("version" in w and "bukan angka bulat" in w
                            for w in s["warnings"]), s["warnings"])
        self.assertTrue(any("source_url" in w and "kredit" in w
                            for w in s["warnings"]), s["warnings"])
        self.assertIn(ID_A, s["url"])       # cadangan dari [id] nama berkas

    def test_tautan_kredit_hilang_peringatannya_menonjol(self):
        d = tempfile.mkdtemp()
        folder = os.path.join(d, "Video Sendiri"); os.makedirs(folder)
        tulis(folder, "rekaman.mp4"); tulis(folder, "rekaman.srt")
        s = tc.resolve_source(folder)
        self.assertTrue(any(w.startswith("PERINGATAN KREDIT")
                            for w in s["warnings"]), s["warnings"])


class NamaGenerikTest(unittest.TestCase):
    def downloads_rata(self):
        d = tempfile.mkdtemp()
        dl = os.path.join(d, "Download"); os.makedirs(dl)
        return dl

    def test_subtitle_generik_tidak_menempel_di_downloads_rata(self):
        dl = self.downloads_rata()
        tulis(dl, f"Film A [{ID_A}].mkv")                    # tanpa subtitle sendiri
        tulis(dl, f"Film B [{ID_B}].mkv")
        tulis(dl, f"Film B [{ID_B}].id.srt")
        tulis(dl, "translated.id.srt", "subtitle film entah siapa")
        tulis(dl, "styled.ass", "ass film entah siapa")
        entries = tc.scan_folder(dl)
        self.assertEqual([e["title"] for e in entries], ["Film B"])

    def test_satu_video_di_downloads_bukan_bukti(self):
        dl = self.downloads_rata()
        tulis(dl, f"Film A [{ID_A}].mkv")
        tulis(dl, "translated.id.srt")
        self.assertEqual(tc.scan_folder(dl), [])
        with self.assertRaises(tc.TcError) as c:
            tc.resolve_source(dl)
        pesan = str(c.exception)
        self.assertIn("translated.id.srt", pesan)
        self.assertIn("folder sendiri", pesan)      # jalan keluarnya disebut
        self.assertIn("satu-satu", pesan)

    def test_kredit_generik_film_lain_tidak_ikut_terbakar(self):
        dl = self.downloads_rata()
        for nama in (f"Film A [{ID_A}].mkv", f"Film A [{ID_A}].id.srt",
                     f"Film B [{ID_B}].mkv", f"Film B [{ID_B}].id.srt"):
            tulis(dl, nama)
        tulis(dl, "metadata.json", json.dumps(metadata_film(
            video_id=ID_B, original_title="Film B Yang Salah",
            source_url=f"https://www.youtube.com/watch?v={ID_B}")))
        tulis(dl, "title.txt", "Film B Yang Salah")
        tulis(dl, "info.json", json.dumps(
            {"id": ID_B, "title": "Film B Yang Salah", "channel": "Kanal B",
             "webpage_url": f"https://www.youtube.com/watch?v={ID_B}"}))
        s = tc.resolve_source(dl, os.path.join(dl, f"Film A [{ID_A}].mkv"),
                              os.path.join(dl, f"Film A [{ID_A}].id.srt"))
        self.assertEqual(s["title"], "Film A")
        self.assertIn(ID_A, s["url"])
        self.assertNotIn(ID_B, s["credit"])
        self.assertEqual(s["channel"], "")
        gabung = " ".join(s["warnings"])
        for nama in ("metadata.json", "info.json", "title.txt"):
            self.assertIn(nama, gabung)
        self.assertIn("diabaikan", gabung)

    def test_metadata_generik_yang_video_id_nya_cocok_dipakai(self):
        dl = self.downloads_rata()
        for nama in (f"Film A [{ID_A}].mkv", f"Film A [{ID_A}].id.srt",
                     f"Film B [{ID_B}].mkv", f"Film B [{ID_B}].id.srt"):
            tulis(dl, nama)
        tulis(dl, "metadata.json", json.dumps(metadata_film()))
        s = tc.resolve_source(dl, os.path.join(dl, f"Film A [{ID_A}].mkv"),
                              os.path.join(dl, f"Film A [{ID_A}].id.srt"))
        self.assertEqual(s["title"], "Film Pulang")
        self.assertIn(ID_A, s["url"])

    def test_metadata_spesifik_yang_isinya_film_lain_diabaikan(self):
        dl = self.downloads_rata()
        tulis(dl, f"Film A [{ID_A}].mkv"); tulis(dl, f"Film A [{ID_A}].id.srt")
        tulis(dl, f"Film A [{ID_A}].metadata.json", json.dumps(metadata_film(
            video_id=ID_B, original_title="Bukan Film Ini",
            source_url=f"https://www.youtube.com/watch?v={ID_B}")))
        s = tc.resolve_source(dl, os.path.join(dl, f"Film A [{ID_A}].mkv"),
                              os.path.join(dl, f"Film A [{ID_A}].id.srt"))
        self.assertEqual(s["title"], "Film A")
        self.assertNotIn(ID_B, s["credit"])
        self.assertTrue(any("milik video lain" in w for w in s["warnings"]))

    def test_folder_per_video_dan_folder_job_tetap_jalan(self):
        d = tempfile.mkdtemp()
        folder = os.path.join(d, f"Film Pulang [{ID_A}]"); os.makedirs(folder)
        tulis(folder, f"Film Pulang [{ID_A}].mkv")
        tulis(folder, "translated.id.srt")
        tulis(folder, "metadata.json", json.dumps(metadata_film()))
        tulis(folder, "info.json", json.dumps({"id": ID_A, "channel": "Kanal Uji"}))
        s = tc.resolve_source(folder)
        self.assertTrue(s["subtitle"].endswith("translated.id.srt"))
        self.assertEqual(s["channel"], "Kanal Uji")
        self.assertEqual(s["warnings"], [])

        job = os.path.join(d, ".yt_automation_tmp", ID_A); os.makedirs(job)
        tulis(job, "source.mp4"); tulis(job, "translated.id.srt")
        tulis(job, "title.txt", "Film Job")
        s = tc.resolve_source(job)
        self.assertEqual(s["title"], "Film Job")

    def test_pilihan_eksplisit_pengguna_tetap_diterima(self):
        # Skrip tidak berani menebak, tetapi pengguna yang memilih sendiri
        # kedua berkasnya adalah keputusan sadar, bukan tebakan.
        dl = self.downloads_rata()
        tulis(dl, f"Film A [{ID_A}].mkv"); tulis(dl, "translated.id.srt")
        s = tc.resolve_source(dl, os.path.join(dl, f"Film A [{ID_A}].mkv"),
                              os.path.join(dl, "translated.id.srt"))
        self.assertTrue(s["subtitle"].endswith("translated.id.srt"))


class CheckpointTest(unittest.TestCase):
    def tanda(self, **kw):
        class Args: frame = "blur"; watermark = ""; music = ""; denoise = 0
        cand = {"id": 1, "start_s": 0.0, "end_s": 40.0, "title": "A B C",
                "closing_question": "", "word_fixes": {}, "thumbnail_s": None,
                "keywords": []}
        pilihan = {"output_dir": "/movies/TerClipper", "subtitle_sha256": "aaa",
                   "source_video": "/dl/film.mkv"}
        pilihan.update(kw)
        return tc.clip_signature(cand, tc.preset_spec("tiktok"), Args(),
                                 "sorot", "film", "kredit", **pilihan)

    def test_folder_dan_isi_subtitle_mengubah_tanda_tangan(self):
        dasar = self.tanda()
        self.assertNotEqual(dasar, self.tanda(output_dir="/sd/Klip"))
        self.assertNotEqual(dasar, self.tanda(subtitle_sha256="bbb"))
        self.assertNotEqual(dasar, self.tanda(source_video="/dl/lain.mkv"))
        self.assertEqual(dasar, self.tanda(output_dir="/movies/TerClipper/"))

    def test_versi_aplikasi_tidak_lagi_membatalkan_checkpoint(self):
        dasar = self.tanda()
        lama = tc.TC_VERSION
        try:
            tc.TC_VERSION = "9.9.9"
            self.assertEqual(dasar, self.tanda())
            tc.RENDER_SIGNATURE_VERSION += 1
            self.assertNotEqual(dasar, self.tanda())
        finally:
            tc.TC_VERSION = lama
            tc.RENDER_SIGNATURE_VERSION -= 1

    def test_sidik_berubah_walau_ukuran_sama(self):
        d = tempfile.mkdtemp()
        path = tulis(d, "film.id.srt", "1\n00:00:01,000 --> 00:00:03,000\nsalaam\n")
        sebelum = tc.subtitle_fingerprint(path)
        tulis(d, "film.id.srt", "1\n00:00:01,000 --> 00:00:03,000\nsalam!\n")
        self.assertNotEqual(sebelum, tc.subtitle_fingerprint(path))
        self.assertEqual(tc.subtitle_fingerprint(os.path.join(d, "tidak-ada")), "")

    def test_render_sungguhan_jalur_checkpoint(self):
        """Render, ulangi, perbaiki subtitle, ganti folder tujuan.

        ffmpeg dan ffprobe-nya dipalsukan, tetapi seluruh keputusan
        checkpoint-nya kode sungguhan cmd_render.
        """
        d = tempfile.mkdtemp()
        sumber = os.path.join(d, f"Film [{ID_A}]"); os.makedirs(sumber)
        video = tulis(sumber, f"Film [{ID_A}].mkv")
        subtitle = tulis(sumber, f"Film [{ID_A}].id.srt", "".join(
            f"{i + 1}\n00:00:{i * 3:02d},000 --> 00:00:{i * 3 + 2:02d},500\n"
            f"kalimat nomor {i} tentang keberanian keluarga\n\n"
            for i in range(20)))
        jobs = os.path.join(d, "jobs")
        folder_job = os.path.join(jobs, "job1"); os.makedirs(folder_job)
        tc.write_json_atomic(os.path.join(folder_job, "candidates.json"), {
            "schema_version": 1, "job_id": "job1", "preset": "tiktok",
            "x_aspect": "16:9", "profile": "film", "source_duration_s": 60,
            "source": {"folder": sumber, "video": video, "subtitle": subtitle,
                       "title": "Film", "url": f"https://www.youtube.com/watch?v={ID_A}",
                       "channel": "", "credit": "Video asli: Film",
                       "video_id": ID_A, "warnings": []},
            "candidates": [{"id": 1, "start_s": 0.0, "end_s": 45.0,
                            "duration_s": 45.0, "title": "Keberanian Keluarga Besar",
                            "hook": "Dengar", "closing_question": "Menurutmu?",
                            "keywords": ["keberanian"], "score": 90,
                            "hashtags": ["keluarga"]}]})
        panggilan = []
        asli = (tc.probe, tc.run_ffmpeg_progress, tc.make_thumbnail)
        os.environ["TC_JOBS_DIR"] = jobs
        try:
            tc.probe = lambda path: {"duration": 45.0, "width": 1080,
                                     "height": 1920, "has_audio": True}
            def ffmpeg_palsu(command, expected, on_progress):
                panggilan.append(command[-1])
                tulis(os.path.dirname(command[-1]), os.path.basename(command[-1]),
                      "mp4 palsu")
                return 0, ""
            tc.run_ffmpeg_progress = ffmpeg_palsu
            tc.make_thumbnail = lambda *a, **k: ""

            def render(keluar):
                args = tc.build_parser().parse_args(
                    ["render", "--job-id", "job1", "--candidates", "1",
                     "--output-dir", keluar])
                buf = io.StringIO()
                with redirect_stdout(buf):
                    code = tc.cmd_render(args, tc.Reporter("job1", am_path=""))
                akhir = json.loads(buf.getvalue().splitlines()[-1])
                return code, json.loads(akhir["payload_json"])

            keluar_a = os.path.join(d, "KlipA")
            keluar_b = os.path.join(d, "KlipB")
            code, payload = render(keluar_a)
            self.assertEqual((code, len(panggilan)), (0, 1))
            self.assertFalse(payload["clips"][0]["skipped"])
            self.assertEqual(payload["payload_version"], tc.PAYLOAD_VERSION)

            code, payload = render(keluar_a)          # tidak ada yang berubah
            self.assertEqual(len(panggilan), 1, "checkpoint sehat harus dilewati")
            self.assertTrue(payload["clips"][0]["skipped"])

            with open(subtitle, encoding="utf-8") as f:
                isi = f.read()
            tulis(sumber, f"Film [{ID_A}].id.srt",
                  isi.replace("keberanian", "ketabahan"))   # diperbaiki di tempat
            code, payload = render(keluar_a)
            self.assertEqual(len(panggilan), 2, "subtitle berubah = render ulang")
            self.assertFalse(payload["clips"][0]["skipped"])

            code, payload = render(keluar_b)          # folder tujuan berbeda
            self.assertEqual(len(panggilan), 3, "folder kosong bukan selesai")
            self.assertTrue(os.listdir(keluar_b))
            with open(payload["clips"][0]["metadata"], encoding="utf-8") as f:
                m = json.load(f)
            self.assertEqual(m["folder_name"], "KlipB")
            self.assertEqual(m["job_id"], "job1")
        finally:
            tc.probe, tc.run_ffmpeg_progress, tc.make_thumbnail = asli
            os.environ.pop("TC_JOBS_DIR", None)


class BroadcastPayloadTest(unittest.TestCase):
    def _am_palsu(self):
        d = tempfile.mkdtemp()
        log = os.path.join(d, "argv.jsonl")
        am = os.path.join(d, "am")
        with open(am, "w", encoding="utf-8") as f:
            f.write("#!/usr/bin/env python3\nimport json, sys\n"
                    f"open({log!r}, 'a').write(json.dumps(sys.argv[1:]) + chr(10))\n")
        os.chmod(am, 0o755)
        return am, log

    def test_payload_kecil_berversi_dan_utuh(self):
        with redirect_stdout(io.StringIO()):
            record = tc.Reporter("j", am_path="").emit(
                "done", "Selesai", "ok", 100, {"clips": [{"path": "/x/a.mp4"}]})
        payload = json.loads(record["payload_json"])
        self.assertEqual(payload["payload_version"], 1)
        self.assertNotIn("payload_dipotong", payload)

    def test_semua_bentuk_payload_dipotong_bukan_kandidat_saja(self):
        besar = {
            "folders": [{"path": "/dl/" + "f" * 300 + str(i), "title": "t" * 200}
                        for i in range(200)],
            "clips": [{"path": "/m/" + "k" * 300 + str(i) + ".mp4"}
                      for i in range(100)],
            "failures": [{"candidate_id": i, "error": "e" * 2000}
                         for i in range(50)],
            "output_dir": "/m"}
        fit = tc.fit_broadcast_payload(besar)
        self.assertLessEqual(tc._payload_bytes(fit), tc.MAX_PAYLOAD_CHARS)
        self.assertIn("payload_dipotong", fit)
        self.assertEqual(fit["output_dir"], "/m")
        self.assertTrue(fit["clips"])         # kabar selesai tetap membawa hasil

    def test_batasnya_byte_judul_arab_tidak_lolos(self):
        payload = {"candidates": [{"id": i, "title": "عنوان طويل " * 20,
                                   "preview_text": "نص" * 4000}
                                  for i in range(12)],
                   "credit": "Video asli: https://www.youtube.com/watch?v=x"}
        fit = tc.fit_broadcast_payload(payload)
        self.assertLessEqual(tc._payload_bytes(fit), tc.MAX_PAYLOAD_CHARS)
        self.assertIn("youtube.com", fit["credit"])   # kredit tidak dikorbankan

    def test_payload_besar_tidak_dikirim_dua_kali(self):
        am, log = self._am_palsu()
        payload = {"folders": [{"path": "/dl/" + "x" * 400 + str(i),
                                "title": "Film"} for i in range(120)]}
        with redirect_stdout(io.StringIO()):
            tc.Reporter("j", am_path=am).emit("discovered", "Cari", "ok", 100, payload)
        argv = json.loads(open(log, encoding="utf-8").readline())
        extras = {}
        i = 0
        while i < len(argv):
            if argv[i] in ("--es", "--ei"):
                extras[argv[i + 1]] = argv[i + 2]
                i += 3
            else:
                i += 1
        self.assertEqual(extras["payload_json"], "")     # mentahnya tidak ikut
        terbaca = json.loads(base64.b64decode(extras["payload_b64"]).decode("utf-8"))
        self.assertEqual(terbaca["payload_version"], 1)
        self.assertTrue(terbaca["folders"])
        # Tidak ada satu argumen pun yang mendekati batas 128 KiB Linux.
        self.assertLess(max(len(a.encode("utf-8")) for a in argv), 100000)
        self.assertEqual(set(extras), set(tc.BROADCAST_STRING_EXTRAS)
                         | set(tc.BROADCAST_INT_EXTRAS))

    def test_angka_rusak_tidak_menjatuhkan_kabar(self):
        with redirect_stdout(io.StringIO()):
            record = tc.Reporter("j", am_path="").emit(
                "done", "Selesai", "ok", 100,
                {"clips": [{"path": "/x/a.mp4", "duration_s": float("nan")}]})
        self.assertIsNone(json.loads(record["payload_json"])["clips"][0]["duration_s"])

    def test_selftest_menyebut_penyedia_bersama_dari_modulnya(self):
        args = tc.build_parser().parse_args(["selftest", "--job-id", "j"])
        buf = io.StringIO()
        with redirect_stdout(buf):
            tc.cmd_selftest(args, tc.Reporter("j", am_path=""))
        payload = json.loads(json.loads(buf.getvalue().splitlines()[-1])["payload_json"])
        # Sejak v1.3.0 yang dilaporkan penyedia bersama yang diselesaikan
        # modulnya, bukan daftar model bawaan karangan TerClipper.
        self.assertNotIn("default_models", payload)
        self.assertEqual(payload["ai"], tc.ter_ai.resolve_provider().as_dict())
        self.assertEqual(set(payload["key_present"]), set(tc.ter_ai.PROVIDERS))
        self.assertTrue(all(isinstance(v, bool)
                            for v in payload["key_present"].values()))
        self.assertEqual(payload["version"], tc.TC_VERSION)


if __name__ == "__main__":
    unittest.main(verbosity=2)
