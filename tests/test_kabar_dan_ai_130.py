#!/usr/bin/env python3
"""Tes TerClipper v1.3.0: kabar langsung ke TerIntegrasi dan penyedia AI bersama.

Yang dituntut di sini persis kontrak keluarga Ter (KONTRAK-KABAR-DAN-AI.md
bagian 5): FAMILY_EVENT berjalan di samping JOB_STATUS yang tidak berubah,
analisis dan render ikut persen sedangkan discover dan selftest tidak, sakelar
konfigurasi benar-benar mengubah penyedia dan model usulan momen, limit
berhenti dengan pilihan ulil, checkpoint selamat dari kenaikan versi, dan key
tidak muncul di mana pun.  Transport dan ``am``-nya tiruan, tetapi keputusan
yang diuji kode sungguhan; deploy-nya bahkan dijalankan sebagai shell yang
diambil dari TermuxRunner.kt sendiri.

Jalankan: python3 -m unittest discover -s tests -v
"""
import base64
import gzip
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SCRIPTS = os.path.join(ROOT, "app", "src", "main", "assets", "scripts")
sys.path.insert(0, SCRIPTS)
import tc_main as tc  # noqa: E402

ta = tc.ter_ai
KEY = "tiruan-" + "x" * 32


def tulis(folder, nama, isi="x"):
    path = os.path.join(folder, nama)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(isi)
    return path


class AmPalsu:
    """``am`` tiruan yang mencatat argv tiap broadcast, persis apa adanya."""

    def __init__(self, kode=0):
        self.d = tempfile.mkdtemp()
        self.log = os.path.join(self.d, "argv.jsonl")
        self.path = os.path.join(self.d, "am")
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("#!/usr/bin/env python3\nimport json, sys\n"
                    f"open({self.log!r}, 'a').write(json.dumps(sys.argv[1:]) + chr(10))\n"
                    f"sys.exit({kode})\n")
        os.chmod(self.path, 0o755)

    def argv(self):
        if not os.path.isfile(self.log):
            return []
        with open(self.log, encoding="utf-8") as f:
            return [json.loads(x) for x in f if x.strip()]

    def keluarga(self):
        """Payload FAMILY_EVENT yang benar-benar dikirim, sesudah base64 dibuka."""
        out = []
        for a in self.argv():
            if ta.FAMILY_ACTION in a:
                out.append((a, json.loads(base64.b64decode(
                    a[a.index("payload_b64") + 1]).decode("utf-8"))))
        return out

    def job_status(self):
        out = []
        for a in self.argv():
            if tc.ACTION in a:
                extras = {}
                i = 0
                while i < len(a):
                    if a[i] in ("--es", "--ei"):
                        extras[a[i + 1]] = a[i + 2]
                        i += 3
                    else:
                        i += 1
                out.append(extras)
        return out


def sumber_film(d, judul="Film Pulang"):
    folder = os.path.join(d, f"{judul} [YGTBEXqt3rs]")
    os.makedirs(folder, exist_ok=True)
    tulis(folder, f"{judul} [YGTBEXqt3rs].mkv")
    tulis(folder, f"{judul} [YGTBEXqt3rs].id.srt", "".join(
        f"{i + 1}\n00:{i * 3 // 60:02d}:{i * 3 % 60:02d},000 --> "
        f"00:{(i * 3 + 2) // 60:02d}:{(i * 3 + 2) % 60:02d},500\n"
        f"kalimat nomor {i} tentang keberanian dan keluarga besar\n\n"
        for i in range(60)))
    return folder


class JobRender:
    """Satu job render siap jalan, ffmpeg dan ffprobe-nya dipalsukan."""

    def __init__(self, testcase):
        self.d = tempfile.mkdtemp()
        self.folder = sumber_film(self.d)
        self.video = os.path.join(self.folder, "Film Pulang [YGTBEXqt3rs].mkv")
        self.subtitle = os.path.join(self.folder, "Film Pulang [YGTBEXqt3rs].id.srt")
        self.jobs = os.path.join(self.d, "jobs")
        folder_job = os.path.join(self.jobs, "job1")
        os.makedirs(folder_job)
        tc.write_json_atomic(os.path.join(folder_job, "candidates.json"), {
            "schema_version": 1, "job_id": "job1", "preset": "tiktok",
            "x_aspect": "16:9", "profile": "film", "source_duration_s": 180,
            "source": {"folder": self.folder, "video": self.video,
                       "subtitle": self.subtitle, "title": "Film Pulang",
                       "url": "https://www.youtube.com/watch?v=YGTBEXqt3rs",
                       "channel": "", "credit": "Video asli: Film Pulang",
                       "video_id": "YGTBEXqt3rs", "warnings": []},
            "candidates": [{"id": 1, "start_s": 0.0, "end_s": 45.0,
                            "duration_s": 45.0,
                            "title": "Keberanian Keluarga Besar",
                            "hook": "Dengar", "closing_question": "Menurutmu?",
                            "keywords": ["keberanian"], "score": 90,
                            "hashtags": ["keluarga"]}]})
        self.panggilan = []
        asli = (tc.probe, tc.run_ffmpeg_progress, tc.make_thumbnail)
        os.environ["TC_JOBS_DIR"] = self.jobs

        def pulihkan():
            tc.probe, tc.run_ffmpeg_progress, tc.make_thumbnail = asli
            os.environ.pop("TC_JOBS_DIR", None)
        testcase.addCleanup(pulihkan)
        tc.probe = lambda path: {"duration": 45.0, "width": 1080,
                                 "height": 1920, "has_audio": True}

        def ffmpeg_palsu(command, expected, on_progress):
            self.panggilan.append(command[-1])
            # Render sungguhan makan waktu; kabar running setahap ditahan lima
            # detik oleh modul bersama. Mundurkan stempelnya supaya kemajuan
            # ffmpeg di tengah render benar-benar sampai, seperti di tablet.
            if getattr(self, "reporter", None) is not None \
                    and self.reporter.family._last_sent is not None:
                self.reporter.family._last_sent -= 10
            on_progress(50, expected / 2, "2x")   # persen ffmpeg sungguhan bentuknya
            tulis(os.path.dirname(command[-1]),
                  os.path.basename(command[-1]), "mp4 palsu")
            return 0, ""
        tc.run_ffmpeg_progress = ffmpeg_palsu
        tc.make_thumbnail = lambda *a, **k: ""

    def render(self, keluar, am="", edits=""):
        argv = ["render", "--job-id", "job1", "--candidates", "1",
                "--output-dir", keluar]
        if edits:
            argv += ["--edits-json", edits]
        args = tc.build_parser().parse_args(argv)
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.reporter = tc.Reporter("job1", am_path=am)
            code = tc.cmd_render(args, self.reporter)
        akhir = json.loads(buf.getvalue().splitlines()[-1])
        return code, akhir, json.loads(akhir["payload_json"])


class KabarKeluargaTest(unittest.TestCase):
    def setUp(self):
        self.am = AmPalsu()
        self.d = tempfile.mkdtemp()

    def test_analisis_selesai_jadi_done_analysis(self):
        folder = sumber_film(self.d)
        jobs = os.path.join(self.d, "jobs")
        asli = tc.probe
        os.environ["TC_JOBS_DIR"] = jobs
        self.addCleanup(lambda: (setattr(tc, "probe", asli),
                                 os.environ.pop("TC_JOBS_DIR", None)))
        tc.probe = lambda path: {"duration": 180.0, "width": 1280,
                                 "height": 720, "has_audio": True}
        args = tc.build_parser().parse_args(
            ["analyze", "--job-id", "tc-analisis-1", "--folder", folder,
             "--fake-ai"])
        with redirect_stdout(io.StringIO()):
            self.assertEqual(tc.cmd_analyze(
                args, tc.Reporter("tc-analisis-1", am_path=self.am.path)), 0)

        # JOB_STATUS lama utuh: candidates tetap candidates.
        self.assertEqual(self.am.job_status()[-1]["state"], "candidates")
        kabar = [e for _a, e in self.am.keluarga()]
        self.assertTrue(kabar)
        for e in kabar:
            self.assertEqual((e["v"], e["app"], e["job_id"]),
                             (1, "terclipper", "tc-analisis-1"))
            self.assertEqual(e["job_kind"], "analysis")
            self.assertIn(e["job_kind"], ta.FAMILY_COUNTED_KINDS)
        jalan = [e for e in kabar if e["state"] == "running"]
        self.assertTrue(jalan)
        # Menunggu dan membaca tidak terukur: null, bukan 0 dan bukan -1.
        self.assertTrue(all(e["percent"] is None for e in jalan))
        akhir = kabar[-1]
        self.assertEqual((akhir["state"], akhir["stage"], akhir["percent"]),
                         ("done", "AI memilih momen", 100.0))
        self.assertEqual(akhir["title"], "Film Pulang")
        self.assertEqual(akhir["result_path"],
                         os.path.join(jobs, "tc-analisis-1"))
        self.assertEqual(akhir["outputs"], [os.path.join(
            jobs, "tc-analisis-1", "candidates.json")])
        self.assertTrue(os.path.isfile(akhir["outputs"][0]))
        # Satu kabar, satu event_id.
        self.assertEqual(len({e["event_id"] for e in kabar}), len(kabar))

    def test_render_selesai_dengan_persen_nyata_dan_klipnya(self):
        job = JobRender(self)
        keluar = os.path.join(job.d, "Klip")
        code, akhir_status, payload = job.render(keluar, am=self.am.path)
        self.assertEqual(code, 0)
        self.assertEqual(akhir_status["state"], "done")   # kata lama tidak berubah

        kabar = [e for _a, e in self.am.keluarga()]
        self.assertTrue(all(e["job_kind"] == "render" for e in kabar))
        self.assertIn("render", ta.FAMILY_COUNTED_KINDS)
        # Persen ffmpeg sampai ke TerIntegrasi apa adanya.
        persen = [e["percent"] for e in kabar
                  if e["state"] == "running" and e["percent"] is not None]
        self.assertIn(50.0, persen)
        akhir = kabar[-1]
        self.assertEqual((akhir["state"], akhir["stage"], akhir["percent"]),
                         ("done", "Merender klip", 100.0))
        self.assertEqual(akhir["result_path"], keluar)
        self.assertEqual(akhir["outputs"], [payload["clips"][0]["path"]])
        self.assertEqual(akhir["title"], "Film Pulang")
        self.assertEqual(akhir["job_id"], "job1")

    def test_kegagalan_analisis_dan_render_kosong(self):
        asli = tc.find_am
        tc.find_am = lambda: self.am.path
        self.addCleanup(lambda: setattr(tc, "find_am", asli))
        kosong = os.path.join(self.d, "kosong"); os.makedirs(kosong)
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            code = tc.main(["analyze", "--job-id", "tc-gagal-1",
                            "--folder", kosong])
        self.assertEqual(code, 1)
        self.assertEqual(self.am.job_status()[-1]["state"], "error")
        akhir = self.am.keluarga()[-1][1]
        self.assertEqual((akhir["state"], akhir["job_kind"], akhir["job_id"]),
                         ("failed", "analysis", "tc-gagal-1"))
        self.assertIsNone(akhir["percent"])
        self.assertTrue(akhir["message"])      # sebabnya ikut, tidak hilang senyap

        # Render selesai tanpa satu klip pun: JOB_STATUS tetap "done" seperti
        # dulu, tetapi kabar keluarganya failed, sama seperti cincin lokal.
        job = JobRender(self)
        keluar = os.path.join(job.d, "KlipKosong")
        am2 = AmPalsu()
        code, akhir_status, payload = job.render(
            keluar, am=am2.path,
            edits=json.dumps({"1": {"start_s": 40, "end_s": 10}}))
        self.assertEqual(code, 1)
        self.assertEqual(akhir_status["state"], "done")
        self.assertEqual(payload["clips"], [])
        akhir = am2.keluarga()[-1][1]
        self.assertEqual((akhir["state"], akhir["job_kind"], akhir["stage"]),
                         ("failed", "render", "Merender klip"))
        self.assertNotIn("outputs", akhir)

    def test_selftest_info_dan_discover_tidak_ikut_persen(self):
        args = tc.build_parser().parse_args(["selftest", "--job-id", "tc-cek-1"])
        with redirect_stdout(io.StringIO()):
            tc.cmd_selftest(args, tc.Reporter("tc-cek-1", am_path=self.am.path))
        kabar = [e for _a, e in self.am.keluarga()]
        self.assertEqual(self.am.job_status()[-1]["state"], "selftest")
        self.assertEqual((kabar[-1]["state"], kabar[-1]["job_kind"]),
                         ("info", "selftest"))
        self.assertIsNone(kabar[-1]["percent"])
        for kind in ("selftest", "discover"):
            self.assertNotIn(kind, ta.FAMILY_COUNTED_KINDS)
        for kind in ("analysis", "render"):
            self.assertIn(kind, ta.FAMILY_COUNTED_KINDS)

        am2 = AmPalsu()
        kosong = os.path.join(self.d, "tidak-ada-hasil"); os.makedirs(kosong)
        args = tc.build_parser().parse_args(
            ["discover", "--job-id", "tc-cari-1", "--root", kosong])
        with redirect_stdout(io.StringIO()):
            tc.cmd_discover(args, tc.Reporter("tc-cari-1", am_path=am2.path))
        self.assertEqual(am2.job_status()[-1]["state"], "discovered")
        self.assertEqual(am2.keluarga(), [])   # daftar untuk layar sendiri

    def test_payload_kecil_dan_sah_walau_pekerjaannya_besar(self):
        reporter = tc.Reporter("job-besar", am_path=self.am.path,
                               job_kind="render")
        reporter.title = "عنوان طويل جدا " * 40
        payload = {"clips": [{"path": "/storage/emulated/0/Movies/TerClipper/"
                              + "klip-panjang-" * 20 + f"{i}.mp4"}
                             for i in range(40)],
                   "failures": [], "output_dir": "/storage/emulated/0/Movies/TerClipper"}
        with redirect_stdout(io.StringIO()):
            reporter.emit("done", "Selesai", "Selesai. " * 500, 100, payload)
        argv, e = self.am.keluarga()[-1]
        # Eksplisit ke paket TerIntegrasi, satu extra saja.
        self.assertEqual(argv[:5], ["broadcast", "-a", ta.FAMILY_ACTION,
                                    "-p", "id.ulil.terintegrasi"])
        self.assertEqual([a for a in argv if a.startswith("--e")], ["--es"])
        mentah = base64.b64decode(argv[argv.index("payload_b64") + 1])
        self.assertLessEqual(len(mentah), ta.FAMILY_MAX_BYTES)
        for kolom in ("v", "event_id", "app", "job_id", "state", "stage",
                      "percent", "message", "ts", "job_kind"):
            self.assertIn(kolom, e)
        self.assertIsInstance(e["ts"], int)
        self.assertLessEqual(len(e["message"]), 400)
        self.assertLessEqual(len(e.get("outputs") or []), 12)
        self.assertEqual(e["result_path"],
                         "/storage/emulated/0/Movies/TerClipper")

    def test_kabar_yang_gagal_tidak_pernah_menggagalkan_pekerjaan(self):
        for am, runner in ((AmPalsu(kode=1).path, None),
                           ("/tidak/ada/am", None),
                           ("/bin/am", lambda c: (_ for _ in ()).throw(
                               RuntimeError("am meledak")))):
            reporter = tc.Reporter("j", am_path=am, job_kind="render",
                                   family_runner=runner)
            with redirect_stdout(io.StringIO()):
                record = reporter.emit(
                    "done", "Selesai", "1 klip berhasil.", 100,
                    {"clips": [{"path": "/m/a.mp4"}], "failures": [],
                     "output_dir": "/m"})
            self.assertEqual(record["state"], "done")
        # Payload yang bentuknya tidak disangka juga tidak melempar.
        reporter = tc.Reporter("j", am_path=self.am.path, job_kind="render")
        with redirect_stdout(io.StringIO()):
            record = reporter.emit("done", "Selesai", "x", 100,
                                   {"clips": [None, "bukan dict", 7],
                                    "failures": "rusak", "output_dir": 123})
        self.assertEqual(record["state"], "done")


def transport_tiruan(catatan, status=200, headers=None, isi_kandidat=None,
                      badan=None):
    kandidat = isi_kandidat if isi_kandidat is not None else {"candidates": [
        {"start_s": 0, "end_s": 45, "title": "Keberanian Keluarga Besar",
         "hook": "Dengar", "reason": "Utuh", "closing_question": "Menurutmu?",
         "keywords": ["keberanian"], "hashtags": ["keluarga"], "score": 90}]}

    def kirim(method, url, hdrs, payload, timeout):
        catatan.append({"method": method, "url": url, "headers": hdrs,
                        "payload": payload, "timeout": timeout})
        if badan is not None:
            return ta.HttpResponse(status, headers or {}, badan)
        if status != 200:
            return ta.HttpResponse(status, headers or {}, "{}")
        teks = json.dumps(kandidat)
        if "generateContent" in url:
            body = {"candidates": [{"content": {"parts": [{"text": teks}]}}]}
        else:
            body = {"choices": [{"message": {"content": teks}}]}
        return ta.HttpResponse(200, {}, json.dumps(body))
    return kirim


def cues():
    return [tc.Cue(i * 3.0, i * 3.0 + 2.5,
                   f"kalimat nomor {i} tentang keberanian dan keluarga")
            for i in range(60)]


class SakelarAiTest(unittest.TestCase):
    def rumah(self, config=None, mentah=None):
        d = tempfile.mkdtemp()
        if config is not None or mentah is not None:
            folder = os.path.join(d, ".ter-family"); os.makedirs(folder)
            tulis(folder, "ai-providers.json",
                  mentah if mentah is not None else json.dumps(config))
        return d

    def usul(self, root, catatan, **kw):
        client = tc.make_ai_client(
            root=root, transport=transport_tiruan(catatan, **kw),
            sleep=lambda s: None,
            environ={"GEMINI_API_KEY": KEY, "OPENROUTER_API_KEY": KEY},
            bashrc="/tidak/ada/.bashrc")
        raw = tc.ask_ai(client, cues(), 180, tc.preset_spec("tiktok"),
                        tc.profile_spec("film"), 8, "Film Pulang")
        return client, raw

    def test_sakelar_mengubah_penyedia_dan_model_usulan(self):
        gemini = self.rumah({"schema_version": 1, "default": "gemini",
                             "enabled": {"gemini": True, "openrouter": True},
                             "models": {"gemini": "gemini-uji-1",
                                        "openrouter": "vendor/model-uji"}})
        catatan = []
        client, raw = self.usul(gemini, catatan)
        self.assertEqual((client.provider, client.model), ("gemini", "gemini-uji-1"))
        self.assertEqual(len(raw), 1)
        self.assertIn("gemini-uji-1", catatan[0]["url"])
        self.assertEqual(
            catatan[0]["payload"]["generationConfig"]["temperature"], 0.4)

        # Sakelar yang sama dipindah; berkasnya yang berubah, bukan aplikasinya.
        tulis(os.path.join(gemini, ".ter-family"), "ai-providers.json",
              json.dumps({"schema_version": 1, "default": "openrouter",
                          "enabled": {"gemini": True, "openrouter": True},
                          "models": {"gemini": "gemini-uji-1",
                                     "openrouter": "vendor/model-uji"}}))
        catatan2 = []
        client2, raw2 = self.usul(gemini, catatan2)
        self.assertEqual((client2.provider, client2.model),
                         ("openrouter", "vendor/model-uji"))
        self.assertEqual(len(raw2), 1)
        self.assertIn("chat/completions", catatan2[0]["url"])
        self.assertEqual(catatan2[0]["payload"]["model"], "vendor/model-uji")
        self.assertEqual(catatan2[0]["payload"]["temperature"], 0.4)
        self.assertEqual(catatan2[0]["headers"]["X-Title"], "TerClipper")
        # Angka TerClipper dari kontrak, di kedua penyedia.
        for c in (client, client2):
            self.assertEqual((c.max_rate_retries, c.max_server_retries,
                              c.max_rate_wait), (2, 2, 300))
            self.assertIsNone(c.fallback_model)

    def test_tanpa_sakelar_atau_rusak_tetap_bawaan(self):
        for root in (self.rumah(), self.rumah(mentah="{rusak"),
                     self.rumah({"schema_version": 1, "default": "gemini",
                                 "enabled": {"gemini": True}})):
            resolved = ta.resolve_provider(root=root)
            self.assertEqual(resolved.provider, "gemini")
            self.assertEqual(resolved.model, ta.DEFAULT_MODELS["gemini"])

    def test_argumen_penyedia_lama_diabaikan_dengan_pesan(self):
        d = tempfile.mkdtemp()
        folder = sumber_film(d)
        jobs = os.path.join(d, "jobs")
        root = self.rumah({"schema_version": 1, "default": "gemini",
                           "models": {"gemini": "gemini-uji-1"}})
        catatan = []
        asli = (tc.probe, tc.make_ai_client)
        os.environ["TC_JOBS_DIR"] = jobs

        def pulihkan():
            tc.probe, tc.make_ai_client = asli
            os.environ.pop("TC_JOBS_DIR", None)
        self.addCleanup(pulihkan)
        tc.probe = lambda path: {"duration": 180.0, "width": 1280,
                                 "height": 720, "has_audio": True}
        tc.make_ai_client = lambda reporter=None: asli[1](
            reporter, root=root, transport=transport_tiruan(catatan),
            sleep=lambda s: None, environ={"GEMINI_API_KEY": KEY},
            bashrc="/tidak/ada/.bashrc")
        args = tc.build_parser().parse_args(
            ["analyze", "--job-id", "j-lama", "--folder", folder,
             "--provider", "openrouter", "--model", "model-pilihan-lama"])
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(tc.cmd_analyze(args, tc.Reporter("j-lama", am_path="")), 0)
        self.assertIn("gemini-uji-1", catatan[0]["url"])   # sakelar yang menang
        with open(os.path.join(jobs, "j-lama", "candidates.json"),
                  encoding="utf-8") as f:
            state = json.load(f)
        self.assertEqual((state["provider"], state["model"]),
                         ("gemini", "gemini-uji-1"))
        self.assertTrue(any("diabaikan" in w for w in state["warnings"]))

    def test_limit_berhenti_dengan_pilihan_tanpa_pindah_diam_diam(self):
        am = AmPalsu()
        root = self.rumah({"schema_version": 1, "default": "gemini"})
        catatan, tidur = [], []
        reporter = tc.Reporter("j-limit", am_path=am.path, job_kind="analysis")
        client = tc.make_ai_client(
            reporter, root=root,
            transport=transport_tiruan(catatan, status=429,
                                       headers={"retry-after": "10"}),
            sleep=tidur.append,
            environ={"GEMINI_API_KEY": KEY, "OPENROUTER_API_KEY": KEY},
            bashrc="/tidak/ada/.bashrc")
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            with self.assertRaises(tc.TcError) as ctx:
                tc.ask_ai(client, cues(), 180, tc.preset_spec("tiktok"),
                          tc.profile_spec("film"), 8, "Film", reporter=reporter)
        pesan = str(ctx.exception)
        for harus in ("429", "Pilihanmu", "tunggu", "OpenRouter",
                      "sakelar penyedia AI di TerIntegrasi",
                      "tidak pindah penyedia diam-diam", "tidak memutar key"):
            self.assertIn(harus, pesan)
        self.assertEqual(client.calls, 3)          # dua kali menunggu, lalu berhenti
        self.assertEqual(len(tidur), 2)
        self.assertTrue(all("generateContent" in c["url"] for c in catatan),
                        "penyedia kedua tidak boleh dicoba diam-diam")
        # Layar tahu ia sedang menunggu server, tanpa persen karangan.
        self.assertIn("minta menunggu", out.getvalue())

    def test_limit_yang_meminta_tunggu_kepanjangan_berhenti_seketika(self):
        root = self.rumah({"schema_version": 1, "default": "gemini"})
        catatan, tidur = [], []
        client = tc.make_ai_client(
            root=root, transport=transport_tiruan(
                catatan, status=429, headers={"retry-after": "900"}),
            sleep=tidur.append, environ={"GEMINI_API_KEY": KEY},
            bashrc="/tidak/ada/.bashrc")
        with self.assertRaises(tc.TcError) as ctx:
            tc.ask_ai(client, cues(), 180, tc.preset_spec("tiktok"),
                      tc.profile_spec("film"), 8, "Film")
        self.assertIn("900 detik", str(ctx.exception))
        self.assertEqual((client.calls, tidur), (1, []))   # batas 300 detik kontrak

    def test_daftar_dari_model_tetap_jadi_kandidat(self):
        root = self.rumah({"schema_version": 1, "default": "openrouter"})
        catatan = []
        _c, raw = self.usul(root, catatan, isi_kandidat=[
            {"start_s": 0, "end_s": 45, "title": "Keberanian Keluarga Besar"}])
        self.assertEqual(len(raw), 1)


class KeyTidakKeluarTest(unittest.TestCase):
    def test_key_hanya_di_header_dan_tidak_di_mana_pun_lainnya(self):
        am = AmPalsu()
        root = tempfile.mkdtemp()
        catatan = []
        reporter = tc.Reporter("j-key", am_path=am.path, job_kind="analysis")
        # Server yang menggemakan key bukan alasan untuk meneruskannya.
        client = tc.make_ai_client(
            reporter, root=root, transport=transport_tiruan(
                catatan, status=401,
                badan=json.dumps({"error": {"message": f"key {KEY} ditolak"}})),
            sleep=lambda s: None, environ={"GEMINI_API_KEY": KEY},
            bashrc="/tidak/ada/.bashrc")
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            with self.assertRaises(tc.TcError) as ctx:
                tc.ask_ai(client, cues(), 180, tc.preset_spec("tiktok"),
                          tc.profile_spec("film"), 8, "Film", reporter=reporter)
            reporter.emit("error", "AI memilih momen", str(ctx.exception), -1, {})
        self.assertEqual(catatan[0]["headers"]["x-goog-api-key"], KEY)
        for tempat, isi in (
                ("pesan error", str(ctx.exception)), ("stdout", out.getvalue()),
                ("stderr", err.getvalue()), ("url", catatan[0]["url"]),
                ("payload", json.dumps(catatan[0]["payload"])),
                ("repr", repr(client)),
                ("argv broadcast", json.dumps(am.argv()))):
            self.assertNotIn(KEY, isi, tempat)

    def test_selftest_tidak_membawa_key(self):
        am = AmPalsu()
        lama = os.environ.get("GEMINI_API_KEY")
        os.environ["GEMINI_API_KEY"] = KEY
        self.addCleanup(lambda: os.environ.pop("GEMINI_API_KEY", None)
                        if lama is None else
                        os.environ.__setitem__("GEMINI_API_KEY", lama))
        out = io.StringIO()
        args = tc.build_parser().parse_args(["selftest", "--job-id", "j-cek"])
        with redirect_stdout(out):
            tc.cmd_selftest(args, tc.Reporter("j-cek", am_path=am.path))
        self.assertNotIn(KEY, out.getvalue())
        self.assertNotIn(KEY, json.dumps(am.argv()))
        payload = json.loads(json.loads(out.getvalue().splitlines()[-1])["payload_json"])
        self.assertTrue(payload["key_present"]["gemini"])
        self.assertNotIn("default_models", payload)


class CheckpointVersiTest(unittest.TestCase):
    def test_checkpoint_selamat_dari_kenaikan_versi_aplikasi_dan_skrip(self):
        # Nomor tanda tangannya tidak naik di v1.3.0, dan itu keputusan:
        # cara render tidak berubah, jadi klip lama memang masih setara.
        self.assertEqual(tc.RENDER_SIGNATURE_VERSION, 2)
        job = JobRender(self)
        keluar = os.path.join(job.d, "Klip")
        code, _a, payload = job.render(keluar)
        self.assertEqual((code, len(job.panggilan)), (0, 1))
        self.assertFalse(payload["clips"][0]["skipped"])

        lama = tc.TC_VERSION
        try:
            # TC_VERSION adalah versi aplikasi sekaligus paket skrip; tes
            # duplikat mengikat keduanya, jadi menaikkannya di sini persis
            # update berikutnya.
            tc.TC_VERSION = "9.9.9"
            code, _a, payload = job.render(keluar)
        finally:
            tc.TC_VERSION = lama
        self.assertEqual(code, 0)
        self.assertEqual(len(job.panggilan), 1,
                         "update versi tidak boleh merender ulang apa pun")
        self.assertTrue(payload["clips"][0]["skipped"])


class SalinanDanDeployTest(unittest.TestCase):
    # Sidik ter_ai.py v1.0.0.  Memperbarui modul bersama berarti mengubah
    # angka ini dengan sadar, sesudah salinannya memang diganti.
    SIDIK = "8425557045cfc47d894f7b8796e9b07493da2ec1a3e3b86827e0bd58935b8857"

    def test_salinan_sama_persis_kata_per_kata(self):
        with open(os.path.join(SCRIPTS, "ter_ai.py"), "rb") as f:
            salinan = f.read()
        self.assertEqual(hashlib.sha256(salinan).hexdigest(), self.SIDIK)
        kanonis = os.path.join(ROOT, "..", "ter-family", "ter_ai.py")
        if os.path.isfile(kanonis):
            with open(kanonis, "rb") as f:
                self.assertEqual(salinan, f.read(),
                                 "salinan TerClipper beda dari modul bersama")
        self.assertEqual(ta.TER_AI_VERSION, "1.0.0")

    def test_modul_dicari_di_ter_family_dulu_lalu_sebelahnya(self):
        with open(os.path.join(SCRIPTS, "tc_main.py"), encoding="utf-8") as f:
            sumber = f.read()
        badan = sumber.split("def _load_ter_ai")[1].split("\nter_ai = ")[0]
        self.assertLess(badan.index('".ter-family"'), badan.index("__file__"))

    def _shell_deploy(self):
        """Rangkai shell deploy dari TermuxRunner.kt sendiri, bukan salinannya."""
        with open(os.path.join(ROOT, "app", "src", "main", "java", "com",
                               "ulil", "terclipper", "TermuxRunner.kt"),
                  encoding="utf-8") as f:
            kotlin = f.read()
        versi = re.search(r'const val SCRIPTS_VERSION = "([^"]+)"', kotlin).group(1)

        def blok(nama):
            sesudah = kotlin.split(f"fun {nama}", 1)[1]
            return sesudah.split('"""', 2)[1]

        bagian = [blok("deployPreamble")]
        for nama in ("tc_main.py", "ter_ai.py"):
            bagian.append(f"check_existing '{nama}'")
        bagian.append(blok("deployGate"))
        for nama in ("tc_main.py", "ter_ai.py"):
            with open(os.path.join(SCRIPTS, nama), "rb") as f:
                muatan = base64.b64encode(gzip.compress(f.read())).decode()
            bagian.append(f"install_script '{nama}' '{muatan}'")
        bagian.append(blok("deploySharedModule"))
        bagian.append(blok("deployEpilogue"))
        shell = "\n".join(bagian).replace("§", "$")
        shell = shell.replace("$SCRIPTS_VERSION", versi)
        shell = shell.replace("$SCRIPTS_DIR", "terclipper").replace("$count", "2")
        # trimIndent Kotlin: buang lekukan bersama tiap baris.
        return "\n".join(x[4:] if x.startswith("    ") else x
                         for x in shell.splitlines())

    def _deploy(self, rumah):
        hasil = subprocess.run(["bash", "-lc", self._shell_deploy()],
                               capture_output=True, text=True, input="",
                               env={**os.environ, "HOME": rumah}, timeout=60)
        return hasil

    def test_deploy_baru_menyebarkan_modul_bersama(self):
        rumah = tempfile.mkdtemp()
        hasil = self._deploy(rumah)
        self.assertEqual(hasil.returncode, 0, hasil.stdout + hasil.stderr)
        for path in ("terclipper/tc_main.py", "terclipper/ter_ai.py",
                     ".ter-family/ter_ai.py"):
            self.assertTrue(os.path.isfile(os.path.join(rumah, path)), path)
        with open(os.path.join(rumah, ".ter-family", "ter_ai.py"), "rb") as f:
            self.assertEqual(hashlib.sha256(f.read()).hexdigest(), self.SIDIK)
        self.assertIn(f"versi {ta.TER_AI_VERSION}", hasil.stdout)

    def test_modul_lama_dicadangkan_dan_yang_lebih_baru_tidak_ditimpa(self):
        # Lebih tua: dicadangkan dulu, baru diganti.
        rumah = tempfile.mkdtemp()
        tulis(os.path.join(rumah, ".ter-family"), "ter_ai.py",
              'TER_AI_VERSION = "0.9.0"\n# penanda lama\n')
        hasil = self._deploy(rumah)
        self.assertEqual(hasil.returncode, 0, hasil.stdout + hasil.stderr)
        cadangan = [d for d in os.listdir(os.path.join(rumah, ".ter-family"))
                    if d.startswith("backup-")]
        self.assertEqual(len(cadangan), 1)
        with open(os.path.join(rumah, ".ter-family", cadangan[0], "ter_ai.py"),
                  encoding="utf-8") as f:
            self.assertIn("penanda lama", f.read())
        with open(os.path.join(rumah, ".ter-family", "ter_ai.py"), "rb") as f:
            self.assertEqual(hashlib.sha256(f.read()).hexdigest(), self.SIDIK)

        # Lebih baru dari aplikasi lain: dilewati dengan pesan, deploy
        # TerClipper sendiri tetap selesai.
        rumah = tempfile.mkdtemp()
        tulis(os.path.join(rumah, ".ter-family"), "ter_ai.py",
              'TER_AI_VERSION = "9.0.0"\n# penanda lebih baru\n')
        tulis(os.path.join(rumah, "terclipper"), ".terclipper-scripts-version",
              "1.2.0\n")
        hasil = self._deploy(rumah)
        self.assertEqual(hasil.returncode, 0, hasil.stdout + hasil.stderr)
        self.assertIn("[LEWATI]", hasil.stdout)
        with open(os.path.join(rumah, ".ter-family", "ter_ai.py"),
                  encoding="utf-8") as f:
            self.assertIn("penanda lebih baru", f.read())
        self.assertTrue(os.path.isfile(os.path.join(rumah, "terclipper",
                                                    "tc_main.py")))
        with open(os.path.join(rumah, "terclipper",
                               ".terclipper-scripts-version"),
                  encoding="utf-8") as f:
            self.assertEqual(f.read().strip(), tc.TC_VERSION)

    def test_skrip_tablet_lebih_baru_membatalkan_semuanya(self):
        rumah = tempfile.mkdtemp()
        tulis(os.path.join(rumah, "terclipper"), ".terclipper-scripts-version",
              "9.9.9\n")
        tulis(os.path.join(rumah, "terclipper"), "tc_main.py", "# punyaku\n")
        tulis(os.path.join(rumah, ".ter-family"), "ter_ai.py",
              'TER_AI_VERSION = "0.9.0"\n# jangan disentuh\n')
        hasil = self._deploy(rumah)
        self.assertEqual(hasil.returncode, 1)
        self.assertIn("[TOLAK]", hasil.stdout)
        with open(os.path.join(rumah, "terclipper", "tc_main.py"),
                  encoding="utf-8") as f:
            self.assertEqual(f.read(), "# punyaku\n")
        with open(os.path.join(rumah, ".ter-family", "ter_ai.py"),
                  encoding="utf-8") as f:
            self.assertIn("jangan disentuh", f.read())


if __name__ == "__main__":
    unittest.main(verbosity=2)
