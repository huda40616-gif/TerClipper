#!/usr/bin/env python3
"""Penjaga nilai yang ditulis dua kali di Kotlin dan Python.

Tes ini sengaja TIDAK menulis ulang daftarnya sendiri.  Ia membaca sisi
Kotlin, manifest, dan Gradle yang sungguhan, lalu membandingkannya dengan
nilai yang dipakai tc_main.py saat berjalan.  Mengubah rentang preset di
Python saja, mengganti nama extra broadcast di Kotlin saja, atau menaikkan
versi skrip tanpa versinya di aplikasi akan menggagalkan tes ini, bukan
membuat layar berbohong diam-diam.

Setiap pengurai di bawah memastikan ia menemukan sesuatu.  Pengurai yang
diam-diam mengembalikan daftar kosong adalah penjaga pajangan.
"""
import math
import os
import re
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
JAVA = os.path.join(ROOT, "app", "src", "main", "java", "com", "ulil", "terclipper")
sys.path.insert(0, os.path.join(ROOT, "app", "src", "main", "assets", "scripts"))
import tc_main as tc  # noqa: E402


def baca(*bagian):
    with open(os.path.join(*bagian), encoding="utf-8") as f:
        return f.read()


MODELS = baca(JAVA, "Models.kt")
RUNNER = baca(JAVA, "TermuxRunner.kt")
RECEIVERS = baca(JAVA, "Receivers.kt")
MAIN = baca(JAVA, "MainActivity.kt")
MANIFEST = baca(ROOT, "app", "src", "main", "AndroidManifest.xml")
GRADLE = baca(ROOT, "app", "build.gradle.kts")
SCRIPT = baca(ROOT, "app", "src", "main", "assets", "scripts", "tc_main.py")
SEMUA_KOTLIN = "\n".join(baca(JAVA, n) for n in sorted(os.listdir(JAVA))
                         if n.endswith(".kt"))


def konstanta(sumber, nama):
    m = re.search(rf'const val {nama} = "([^"]+)"', sumber)
    assert m, f"konstanta {nama} tidak ditemukan; pengurainya yang rusak"
    return m.group(1)


class BroadcastDuplikatTest(unittest.TestCase):
    def test_action_dan_paket_sama_di_tiga_tempat(self):
        self.assertEqual(konstanta(RUNNER, "ACTION_JOB_STATUS"), tc.ACTION)
        actions = re.findall(r'android:name="([^"]+)"\s*/>', MANIFEST)
        self.assertIn(tc.ACTION, actions, "penerima manifest harus mendengar action skrip")
        paket = re.search(r'applicationId = "([^"]+)"', GRADLE).group(1)
        self.assertEqual(paket, tc.PACKAGE)
        self.assertEqual(re.search(r'namespace = "([^"]+)"', GRADLE).group(1), tc.PACKAGE)
        # Broadcast eksplisit skrip menunjuk paket itu; kalau paketnya ganti,
        # kabar selesai hilang saat proses aplikasi dimatikan Android.
        self.assertTrue(tc.ACTION.startswith(tc.PACKAGE + "."))

    def test_nama_extra_yang_dikirim_persis_yang_dibaca(self):
        dibaca = set(re.findall(r'\bs\("([a-z0-9_]+)"\)', RECEIVERS))
        dibaca |= set(re.findall(r'extras\?\.\s*get\("([a-z0-9_]+)"\)', RECEIVERS))
        dikirim = set(tc.BROADCAST_STRING_EXTRAS) | set(tc.BROADCAST_INT_EXTRAS)
        self.assertTrue(dibaca, "pengurai Receivers.kt tidak menemukan extra")
        self.assertEqual(dibaca, dikirim)

    def test_state_skrip_dikenal_aplikasi(self):
        dikirim = set(re.findall(r'\.emit\("([a-z]+)"', SCRIPT))
        dikirim |= set(re.findall(r'reporter\.emit\("([a-z]+)"', SCRIPT))
        terminal = re.search(r'state in setOf\(([^)]+)\)', RECEIVERS)
        self.assertIsNotNone(terminal)
        dikenal = set(re.findall(r'"([a-z]+)"', terminal.group(1))) | {"running"}
        self.assertTrue(dikirim)
        self.assertEqual(dikirim, dikenal)

    def test_open_result_sama_di_manifest_dan_kode(self):
        di_kode = set(re.findall(r'"(com\.ulil\.terclipper\.OPEN_RESULT)"', MAIN))
        self.assertEqual(len(di_kode), 1)
        self.assertIn(f'android:name="{di_kode.pop()}"', MANIFEST)

    def test_tidak_ada_izin_internet(self):
        # Bukan duplikat, tetapi sifat paling aman aplikasi ini.  Key tinggal
        # di Termux, jadi izin ini tidak boleh muncul lewat pintu belakang.
        self.assertNotIn("android.permission.INTERNET", MANIFEST)
        self.assertNotIn("AccessibilityService", MANIFEST)


class VersiDuplikatTest(unittest.TestCase):
    def test_versi_aplikasi_skrip_dan_penanda_naik_bersama(self):
        penanda = re.search(r"^# terclipper-scripts-version: (\S+)$", SCRIPT, re.M)
        self.assertIsNotNone(penanda, "penanda versi di kepala tc_main.py hilang")
        version_name = re.search(r'versionName = "([^"]+)"', GRADLE).group(1)
        self.assertEqual(tc.TC_VERSION, konstanta(RUNNER, "SCRIPTS_VERSION"))
        self.assertEqual(tc.TC_VERSION, penanda.group(1))
        self.assertEqual(tc.TC_VERSION, version_name)
        # Penanda di tablet ditulis dari konstanta yang sama, bukan angka lain.
        self.assertIn('TC_NEW_VERSION="$SCRIPTS_VERSION"', RUNNER)
        self.assertIn(".terclipper-scripts-version", RUNNER)

    def test_checkpoint_tidak_terikat_versi_aplikasi(self):
        # Keputusan v1.1.0 yang dijaga tes: tanda tangan memakai nomornya
        # sendiri, jadi update aplikasi tidak merender ulang semuanya.
        badan = SCRIPT.split("def clip_signature")[1].split("\ndef ")[0]
        self.assertIn("RENDER_SIGNATURE_VERSION", badan)
        self.assertNotIn('"version": TC_VERSION', badan)


class PilihanDuplikatTest(unittest.TestCase):
    def preset_kotlin(self):
        found = re.findall(
            r'Preset\("([a-z]+)", "([^"]+)", "([^"]+)", "(\d+)–(\d+) detik"', MODELS)
        self.assertEqual(len(found), len(tc.PRESETS),
                         "pengurai Presets Kotlin tidak menemukan semuanya")
        return found

    def test_preset_label_dan_rentang_sama(self):
        kotlin = self.preset_kotlin()
        self.assertEqual([k[0] for k in kotlin], list(tc.PRESETS))
        for nama, label, rasio, lo, hi in kotlin:
            spec = tc.PRESETS[nama]
            self.assertEqual(label, spec["label"], nama)
            self.assertEqual((int(lo), int(hi)), (spec["min_s"], spec["max_s"]),
                             f"layar menyebut {lo}-{hi} detik untuk {nama}")
            if nama == "x":
                self.assertEqual(rasio, " / ".join(tc.X_ASPECTS))
            else:
                bagi = math.gcd(spec["width"], spec["height"])
                self.assertEqual(rasio, f"{spec['width'] // bagi}:{spec['height'] // bagi}",
                                 nama)

    def test_rasio_x_sama_dan_ukurannya_benar(self):
        m = re.search(r"X_ASPECTS = listOf\(([^)]+)\)", MODELS)
        self.assertIsNotNone(m)
        self.assertEqual(re.findall(r'"([^"]+)"', m.group(1)), list(tc.X_ASPECTS))
        for rasio, (w, h) in tc.X_ASPECTS.items():
            a, b = (int(x) for x in rasio.split(":"))
            self.assertEqual(w * b, h * a, f"{rasio} bukan {w}x{h}")

    def test_profil_dan_gaya_caption_bawaannya(self):
        found = re.findall(r'ContentProfile\("([a-z]+)", "([^"]+)",\s*"[^"]+", "([a-z]+)"\)',
                           MODELS)
        self.assertEqual(len(found), len(tc.PROFILES), found)
        self.assertEqual([f[0] for f in found], list(tc.PROFILES))
        for nama, _label, gaya in found:
            self.assertEqual(gaya, tc.PROFILES[nama]["caption_style"], nama)
        gaya_kotlin = re.findall(r'CaptionStyle\("([a-z]+)",', MODELS)
        self.assertEqual(gaya_kotlin, list(tc.CAPTION_STYLES))
        # Gaya bawaan profil harus gaya yang memang ada di kedua sisi.
        for profil in tc.PROFILES.values():
            self.assertIn(profil["caption_style"], gaya_kotlin)

    def test_penyedia_bingkai_dan_folder_hasil(self):
        # Penyedia tidak lagi dipilih di aplikasi ini. Yang dijaga sekarang
        # justru ketiadaannya: tidak ada pemilih, tidak ada pilihan lokal
        # yang disimpan, tidak ada argumen penyedia/model ke skrip, dan
        # daftar penyedia hanya hidup di modul bersama.
        self.assertEqual(set(re.findall(r'provider == "([a-z]+)"', MAIN)), set())
        self.assertNotIn("copy(provider", MAIN)
        self.assertNotIn("copy(model", MAIN)
        self.assertNotIn('"--provider"', MODELS)
        self.assertNotIn('"--model"', MODELS)
        self.assertNotIn('getString("set_provider"', SEMUA_KOTLIN)
        self.assertNotIn('getString("set_model"', SEMUA_KOTLIN)
        self.assertIn("AiShared.parse", MAIN)
        self.assertIn("TerIntegrasi", MAIN)
        self.assertEqual(set(tc.ter_ai.PROVIDERS), set(tc.ter_ai.API_KEY_ENV))
        parser = tc.build_parser()
        render = parser._subparsers._group_actions[0].choices["render"]
        frame = next(a for a in render._actions if a.dest == "frame")
        self.assertEqual(set(re.findall(r's\.frame == "([a-z]+)"', MAIN)),
                         set(frame.choices))
        self.assertEqual(konstanta(MODELS, "DEFAULT_OUTPUT_DIR"),
                         tc.DEFAULT_OUTPUT_DIR)

    def test_nama_model_bawaan_hanya_di_satu_tempat(self):
        # Satu tempat itu sekarang ter_ai.py, modul bersama keluarga Ter.
        # Nama model bawaan dan cadangannya tidak boleh muncul di tc_main.py,
        # Kotlin, atau manifest; salinan kedua adalah persis cara nama model
        # pensiun bertahan di satu aplikasi sesudah diperbaiki di aplikasi
        # lain. Alamat API dan nama variabel key ikut dijaga, karena
        # kontraknya menyebut ketiganya.
        bersama = baca(ROOT, "app", "src", "main", "assets", "scripts", "ter_ai.py")
        model = list(tc.ter_ai.DEFAULT_MODELS.values()) + \
            list(tc.ter_ai.DEFAULT_FALLBACK_MODELS.values())
        self.assertTrue(model)
        for nama in model:
            self.assertIn(nama, bersama, nama)
            self.assertNotIn(nama, SCRIPT, nama)
            self.assertNotIn(nama, SEMUA_KOTLIN, nama)
            self.assertNotIn(nama, MANIFEST, nama)
        for hilang in ("DEFAULT_MODELS", "API_KEY_ENV", "GEMINI_URL",
                       "OPENROUTER_URL", "key_from_bashrc", "urllib_transport",
                       "raise_for_status", "generativelanguage.googleapis.com",
                       "openrouter.ai/api"):
            self.assertNotIn(hilang, SCRIPT, hilang)
        self.assertNotIn("Kosong = model bawaan skrip", MAIN)


class PerintahDuplikatTest(unittest.TestCase):
    def test_subperintah_dan_argumen_aplikasi_ada_di_skrip(self):
        choices = tc.build_parser()._subparsers._group_actions[0].choices
        dipanggil = set(re.findall(r'\("([a-z]+)", "--job-id"', MODELS))
        self.assertTrue(dipanggil)
        self.assertEqual(dipanggil, set(choices))
        dikenal = set()
        for sub in choices.values():
            for action in sub._actions:
                dikenal |= set(action.option_strings)
        dipakai = set(re.findall(r'"(--[a-z][a-z-]*)"', MODELS))
        self.assertTrue(dipakai)
        self.assertEqual(dipakai - dikenal, set(),
                         "aplikasi mengirim argumen yang tidak dikenal skrip")

    def test_argumen_tiap_perintah_bukan_cuma_gabungannya(self):
        choices = tc.build_parser()._subparsers._group_actions[0].choices
        # Potong TcCommands per fungsi, lalu cocokkan ke subparser-nya.
        for perintah in ("discover", "selftest", "analyze", "render"):
            m = re.search(rf"\n  fun {perintah}\b(.*?)(?=\n  fun |\n\}})",
                          MODELS, re.S)
            self.assertIsNotNone(m, perintah)
            dipakai = set(re.findall(r'"(--[a-z][a-z-]*)"', m.group(1)))
            dikenal = set()
            for action in choices[perintah]._actions:
                dikenal |= set(action.option_strings)
            self.assertEqual(dipakai - dikenal, set(), perintah)
            self.assertIn("--job-id", dipakai, perintah)

    def test_nama_skrip_dan_folder_deploy(self):
        self.assertTrue(os.path.isfile(os.path.join(
            ROOT, "app", "src", "main", "assets", "scripts", "tc_main.py")))
        self.assertIn("tc_main.py", RUNNER)
        self.assertEqual(konstanta(RUNNER, "SCRIPTS_DIR"), "terclipper")
        # Layar pratinjau perintah menyebut path yang sama dengan deploy.
        self.assertIn("~/terclipper/tc_main.py", MODELS)


if __name__ == "__main__":
    unittest.main(verbosity=2)
