#!/usr/bin/env python3
"""TerClipper: potong klip pendek dari video ber-subtitle bertimestamp.

Berjalan di Termux, dipanggil aplikasi Android lewat RUN_COMMAND.  Stdlib
saja: ffmpeg/ffprobe lewat subprocess, AI lewat ``urllib`` murni, tanpa SDK
dan tanpa pip.  Satu berkas dengan sengaja, supaya daftar deploy Android
tidak bisa melupakan modul pendamping.

Yang jujur perlu disebut di muka:

* **Waktu per kata Indonesia tidak ada di kontrak TermuxTube.**  json3
  YouTube memang membawa waktu per kata, tapi itu kata Arab aslinya;
  terjemahan Indonesia yang disimpan hanya SRT/ASS per cue
  (``translated.id.srt`` / ``<judul> [<id>].id.srt``).  Kata Arab dan kata
  Indonesia tidak berpasangan satu-satu, jadi skrip ini TIDAK berpura-pura
  memetakan keduanya.  Waktu per kata diinterpolasi proporsional terhadap
  panjang kata di dalam cue-nya; batas cue-nya sendiri persis dari ucapan,
  jadi caption tidak pernah meleset lebih jauh dari satu cue.  Kalau
  subtitle masuk membawa karaoke ASS (``\\k``), waktu sungguhan itu dipakai.
* **Hasil TermuxTube itu rata, bukan folder per film.**  termux-url-opener
  menulis ``<judul> [<video_id>].mkv`` + ``.id.srt`` + ``.metadata.json``
  langsung di Downloads, dan folder job ``~/.yt_automation_tmp/<id>/`` yang
  bisa dibersihkan aplikasi.  ``discover`` mengerti keduanya, plus folder
  video biasa yang tidak pernah lewat TermuxTube.
* **Tidak ada unggahan, OAuth, token, cookie, atau jalan pintas hak cipta.**
  Kredit sumber selalu ikut ke video, .txt, dan metadata.json.  Pengguna
  yang menekan tombol unggah.  Auto-reframe wajah, split-screen pembicara,
  B-roll/SFX otomatis, dan musik bawaan juga tidak ada di sini.

Kontrak broadcast (jangan diubah tanpa mengubah aplikasi): action
``com.ulil.terclipper.JOB_STATUS``, extra string job_id/state/stage/message/
payload_json, extra int percent (-1 kalau tidak terukur).  payload_b64
dikirim juga sebagai extra tambahan, mengikuti pola tt_status.py, karena
JSON mentah di baris perintah ``am`` rapuh terhadap spasi dan kutip; yang
tidak membacanya tidak dirugikan.  tt_status.py tidak memakai ``--user 0``,
jadi skrip ini juga tidak.  Broadcast-nya eksplisit (``-p
com.ulil.terclipper``) supaya penerima manifest tetap dibangunkan walau
proses aplikasi sudah dimatikan Android; bentuk implisit lama hanya jadi
cadangan bila bentuk eksplisit itu gagal.  Di luar Termux broadcast gagal dengan lembut dan
tiap status tetap dicetak sebagai satu baris JSON ke stdout.

Persen tidak pernah dikarang: render memakai ``-progress`` ffmpeg, tahap
yang tidak bisa diukur (menunggu AI) mengirim percent -1 dengan
indeterminate true plus kabar berkala.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

TC_VERSION = "1.0.0"
ACTION = "com.ulil.terclipper.JOB_STATUS"
PACKAGE = "com.ulil.terclipper"
TERMUX_AM = "/data/data/com.termux/files/usr/bin/am"
DEFAULT_OUTPUT_DIR = "/storage/emulated/0/Movies/TerClipper"
MAX_PAYLOAD_CHARS = 60000

# Jeda mati: jeda antar-cue di atas ambang ini dipangkas, dengan napas kecil
# disisakan di tiap sisi supaya potongannya tidak terdengar menyentak.
GAP_THRESHOLD_S = 0.8
GAP_BREATH_S = 0.25

# --------------------------------------------------------------------------- #
# Preset platform (persis dari SPEC) dan profil konten
# --------------------------------------------------------------------------- #
# Resolusi tetap per preset, bukan mengikuti sumber.  Konsistensi menang:
# platform menilai klip dari bentuk yang ia terima, dan sumber 720p yang
# di-encode ke 1080x1920 tidak kehilangan apa pun selain waktu encode.
# Waktu encode itu nyata di tablet, jadi preset x264-nya veryfast dan latar
# buram dihitung di ukuran seperempat dulu.

PRESETS = {
    "tiktok":   {"width": 1080, "height": 1920, "min_s": 30, "max_s": 60,
                 "font": 76, "label": "TikTok"},
    "reels":    {"width": 1080, "height": 1920, "min_s": 20, "max_s": 60,
                 "font": 76, "label": "Instagram Reels"},
    "shorts":   {"width": 1080, "height": 1920, "min_s": 30, "max_s": 55,
                 "font": 76, "label": "YouTube Shorts"},
    "facebook": {"width": 1080, "height": 1920, "min_s": 45, "max_s": 90,
                 "font": 90, "label": "Facebook Reels"},   # font lebih besar
    "x":        {"width": 1920, "height": 1080, "min_s": 15, "max_s": 60,
                 "font": 72, "label": "X"},                # subtitle besar
}
X_ASPECTS = {"16:9": (1920, 1080), "1:1": (1080, 1080), "4:5": (1080, 1350)}


def preset_spec(name: str, x_aspect: str = "16:9") -> dict:
    if name not in PRESETS:
        raise TcError(f"Preset '{name}' tidak dikenal. Pilih salah satu: "
                      + ", ".join(PRESETS) + ".")
    spec = dict(PRESETS[name])
    spec["name"] = name
    if name == "x":
        if x_aspect not in X_ASPECTS:
            raise TcError(f"Rasio X '{x_aspect}' tidak dikenal. "
                          "Pilih 16:9, 1:1, atau 4:5.")
        spec["width"], spec["height"] = X_ASPECTS[x_aspect]
        spec["aspect"] = x_aspect
        if x_aspect in ("1:1", "4:5"):
            spec["font"] = 76
    return spec


# target_frac: posisi target durasi di dalam rentang preset (0=ujung bawah,
# 1=ujung atas).  Rentang kerasnya sendiri tidak pernah dilanggar profil.
PROFILES = {
    "film": {
        "label": "Film",
        "caption_words": (2, 4),
        "caption_style": "sorot",
        "target_frac": 0.50,
        "instruction": (
            "Ini film. Cari momen narasi: 1-3 detik pertama harus punya hook "
            "yang membuat orang berhenti menggulir, lalu alurnya utuh "
            "awal-tengah-akhir (masalah, eskalasi, punchline atau jawaban "
            "emosionalnya). Jangan pilih adegan yang butuh konteks sepuluh "
            "menit sebelumnya untuk dimengerti, dan jangan akhiri klip di "
            "tengah ketegangan tanpa bayarannya."),
    },
    "podcast": {
        "label": "Podcast",
        "caption_words": (3, 4),
        "caption_style": "sorot",
        "target_frac": 0.85,
        "instruction": (
            "Ini podcast atau percakapan. Cari cuplikan yang utuh dan berdiri "
            "sendiri: satu gagasan tuntas, dari pertanyaan atau pernyataan "
            "pembuka sampai jawabannya selesai. JANGAN potong di tengah "
            "jawaban dan jangan mulai dari 'jadi seperti tadi...' yang "
            "menggantung ke bagian sebelumnya. Klip yang bagus di sini terasa "
            "seperti satu potong obrolan yang memang selesai."),
    },
    "dokumentasi": {
        "label": "Dokumentasi / kajian",
        "caption_words": (4, 6),
        "caption_style": "tenang",
        "target_frac": 0.65,
        "instruction": (
            "Ini dokumentasi atau kajian. Cari satu poin ilmu yang tuntas: "
            "dalil, penjelasan, atau kesimpulan yang bisa dipahami sendiri "
            "tanpa ceramah lengkapnya. Nadanya tenang dan hormat; hindari "
            "gaya heboh, judul umpan-klik, dan kata seperti 'mengejutkan' "
            "atau 'bongkar'. Ketuntasan poinnya lebih penting daripada "
            "hook yang keras."),
    },
}

CAPTION_STYLES = ("sorot", "tenang", "besar")


def profile_spec(name: str) -> dict:
    if name not in PROFILES:
        raise TcError(f"Profil '{name}' tidak dikenal. "
                      "Pilih film, podcast, atau dokumentasi.")
    spec = dict(PROFILES[name])
    spec["name"] = name
    return spec


def target_duration(spec: dict, profile: dict) -> float:
    return spec["min_s"] + profile["target_frac"] * (spec["max_s"] - spec["min_s"])


def caption_word_range(profile: dict, style: str) -> tuple[int, int]:
    """Kata per kemunculan caption; gaya 'besar' mengurangi kata supaya muat."""
    lo, hi = profile["caption_words"]
    if style == "besar":
        lo = 2 if lo <= 3 else lo - 1
        hi = max(lo, hi - 1)
    return lo, hi


class TcError(RuntimeError):
    """Kegagalan yang pesannya layak dibaca pengguna."""


def log(message: str) -> None:
    print(f"[TerClipper] {message}", file=sys.stderr, flush=True)


# --------------------------------------------------------------------------- #
# Status / broadcast / loading yang jujur
# --------------------------------------------------------------------------- #

def find_am() -> str | None:
    found = shutil.which("am")
    if found:
        return found
    if os.path.isfile(TERMUX_AM) and os.access(TERMUX_AM, os.X_OK):
        return TERMUX_AM
    return None


class Reporter:
    """Satu pintu untuk semua kabar ke aplikasi.

    Tiap broadcast running membawa payload kemajuan yang sama bentuknya,
    persen -1 bila tidak terukur.  Broadcast yang gagal tidak pernah
    menjatuhkan pekerjaan yang dikabarkannya.
    """

    def __init__(self, job_id: str, am_path: str | None = None):
        self.job_id = str(job_id or "")
        self.am = find_am() if am_path is None else (am_path or None)
        self.started = time.monotonic()
        self._lock = threading.Lock()

    @staticmethod
    def _broadcast(command: list) -> bool:
        """Kirim satu broadcast; True hanya kalau am keluar dengan kode nol."""
        try:
            result = subprocess.run(command, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL,
                                    timeout=10, check=False)
            return result.returncode == 0
        except (OSError, subprocess.SubprocessError):
            return False

    def emit(self, state: str, stage: str, message: str = "",
             percent: int = -1, payload: dict | None = None) -> dict:
        payload = payload or {}
        payload_json = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        percent = -1 if percent is None or percent < 0 else min(100, int(percent))
        record = {"job_id": self.job_id, "state": state, "stage": stage,
                  "message": message, "percent": percent,
                  "payload_json": payload_json}
        with self._lock:
            print(json.dumps(record, ensure_ascii=False), flush=True)
            if self.am:
                encoded = base64.b64encode(payload_json.encode("utf-8")).decode("ascii")
                extras = ["--es", "job_id", self.job_id,
                          "--es", "state", state,
                          "--es", "stage", stage,
                          "--es", "message", message,
                          "--es", "payload_json", payload_json,
                          "--es", "payload_b64", encoded,
                          "--ei", "percent", str(percent)]
                # -p mengarahkan broadcast langsung ke paket TerClipper.
                # Tanpa itu broadcast-nya implisit, dan penerima di manifest
                # tidak akan dibangunkan Android kalau proses aplikasinya
                # sudah dimatikan -- kabar selesai/error bisa hilang begitu
                # saja.  Kalau bentuk eksplisit ini gagal di Termux tertentu
                # (kode keluar bukan nol atau perintahnya melempar), coba
                # sekali lagi bentuk implisit lama yang ditangkap penerima
                # dinamis saat aplikasi terbuka.  Apa pun hasilnya, broadcast
                # tidak pernah menjatuhkan pekerjaan yang dikabarkannya:
                # status yang sama sudah tercetak sebagai JSON ke stdout.
                if not self._broadcast([self.am, "broadcast", "-a", ACTION,
                                        "-p", PACKAGE] + extras):
                    self._broadcast([self.am, "broadcast", "-a", ACTION] + extras)
        return record

    def running(self, stage: str, message: str = "", *, indeterminate: bool = True,
                clip_index: int | None = None, clip_total: int | None = None,
                clip_percent: int = -1, overall_percent: int = -1,
                candidate_id: int | None = None) -> dict:
        payload = {"phase": stage, "indeterminate": bool(indeterminate),
                   "elapsed_s": round(time.monotonic() - self.started, 1)}
        if clip_total is not None:
            payload.update({
                "clip_index": int(clip_index or 0), "clip_total": int(clip_total),
                "clip_percent": int(clip_percent),
                "overall_percent": int(overall_percent),
                "candidate_id": int(candidate_id or 0)})
        percent = -1 if indeterminate else overall_percent
        return self.emit("running", stage, message, percent, payload)

    def heartbeat(self, stage: str, message: str):
        """Context manager: kabar berkala selama menunggu yang tak terukur."""
        reporter = self

        class _Heartbeat:
            def __enter__(self):
                self.stop = threading.Event()
                interval = float(os.environ.get("TC_HEARTBEAT_S", "5") or 5)

                def beat():
                    while not self.stop.wait(interval):
                        reporter.running(stage, message, indeterminate=True)

                self.thread = threading.Thread(target=beat, daemon=True)
                self.thread.start()
                return self

            def __exit__(self, *exc):
                self.stop.set()
                self.thread.join(timeout=2)
                return False

        return _Heartbeat()


def write_json_atomic(path: str, data) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = f"{path}.tmp{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def read_json(path: str | None) -> dict:
    return read_json_status(path)[0]


def read_json_status(path: str | None) -> tuple[dict, str]:
    """(data, sebab_kosong).  Berkas rusak dibedakan dari berkas tidak ada."""
    if not path or not os.path.isfile(path):
        return {}, ""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except ValueError:
        return {}, "isinya bukan JSON yang utuh"
    except OSError as exc:
        return {}, f"tidak bisa dibaca ({exc.strerror or exc})"
    if not isinstance(data, dict):
        return {}, "isinya bukan objek JSON"
    return data, ""


def jobs_root() -> str:
    return os.environ.get("TC_JOBS_DIR") or os.path.expanduser("~/.terclipper_jobs")


def job_dir(job_id: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", str(job_id or "job")).strip(".") or "job"
    return os.path.join(jobs_root(), safe)


# --------------------------------------------------------------------------- #
# Subtitle: SRT, VTT, ASS (termasuk karaoke bila ada)
# --------------------------------------------------------------------------- #

@dataclass
class Cue:
    start: float
    end: float
    text: str
    words: list | None = None       # [(start, end, kata)] hanya bila karaoke asli

    @property
    def plain(self) -> str:
        return " ".join(re.sub(r"<[^>]+>", "", self.text).split())


_BIDI = re.compile("[\u200e\u200f\u202a-\u202e\u2066-\u2069\ufeff]")
_TIME_RE = re.compile(
    r"(?:(\d{1,2}):)?(\d{1,2}):(\d{2})[,.](\d{1,3})\s*-->\s*"
    r"(?:(\d{1,2}):)?(\d{1,2}):(\d{2})[,.](\d{1,3})")


def _t(h, m, s, ms) -> float:
    return int(h or 0) * 3600 + int(m) * 60 + int(s) + int(ms.ljust(3, "0")) / 1000


def parse_srt_vtt(content: str) -> list[Cue]:
    text = _BIDI.sub("", content).replace("\r\n", "\n").replace("\r", "\n")
    cues, matches = [], list(_TIME_RE.finditer(text))
    for i, m in enumerate(matches):
        g = m.groups()
        start, end = _t(*g[:4]), _t(*g[4:])
        line_end = text.find("\n", m.end())
        if line_end == -1:
            continue
        body_end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        lines = [ln.strip() for ln in text[line_end + 1:body_end].split("\n")]
        while lines and not lines[0]:
            lines.pop(0)
        # Blok cue berakhir di baris kosong pertama; sesudah itu nomor urut
        # atau id cue berikutnya, bukan dialog.
        if "" in lines:
            lines = lines[:lines.index("")]
        while lines and lines[-1].isdigit():
            lines.pop()
        joined = " ".join(ln for ln in lines if ln).strip()
        joined = re.sub(r"<[^>]+>", "", joined)
        joined = " ".join(joined.split())
        if joined and end > start:
            cues.append(Cue(start, end, joined))
    return cues


def _ass_time(value: str) -> float:
    m = re.match(r"\s*(\d+):(\d{2}):(\d{2})[.,](\d{1,2})", value or "")
    if not m:
        return 0.0
    return (int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
            + int(m.group(4).ljust(2, "0")) / 100)


def parse_ass(content: str) -> list[Cue]:
    cues, fields = [], None
    in_events = False
    for raw in _BIDI.sub("", content).replace("\r\n", "\n").split("\n"):
        line = raw.strip()
        if line.lower().startswith("[events]"):
            in_events = True
            continue
        if line.startswith("[") and in_events:
            in_events = False
        if not in_events:
            continue
        if line.lower().startswith("format:"):
            fields = [f.strip().lower() for f in line.split(":", 1)[1].split(",")]
            continue
        if not line.lower().startswith("dialogue:") or not fields:
            continue
        parts = line.split(":", 1)[1].lstrip().split(",", len(fields) - 1)
        if len(parts) < len(fields):
            continue
        row = dict(zip(fields, parts))
        start, end = _ass_time(row.get("start", "")), _ass_time(row.get("end", ""))
        body = row.get("text", "").replace(r"\N", " ").replace(r"\n", " ").replace(r"\h", " ")
        # Karaoke sungguhan (\k dalam sentidetik) dipakai apa adanya.
        words, cursor = [], start
        karaoke = re.findall(r"\{[^}]*\\k[fo]?(\d+)[^}]*\}([^{]*)", body)
        if karaoke:
            for centi, chunk in karaoke:
                dur = int(centi) / 100
                for token in chunk.split():
                    words.append((cursor, cursor + dur, token))
                cursor += dur
        plain = " ".join(re.sub(r"\{[^}]*\}", "", body).split())
        if plain and end > start:
            cues.append(Cue(start, end, plain, words or None))
    return cues


def read_subtitle(path: str) -> list[Cue]:
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            content = f.read()
    except OSError as exc:
        raise TcError(f"Subtitle tidak bisa dibaca ({path}): {exc}. "
                      "Periksa berkasnya, lalu coba lagi.") from exc
    lower = path.lower()
    cues = parse_ass(content) if lower.endswith((".ass", ".ssa")) else parse_srt_vtt(content)
    if not cues and "[Events]" in content:
        cues = parse_ass(content)
    cues.sort(key=lambda c: (c.start, c.end))
    # Duplikat persis (SRT bergulir yang belum dibersihkan) tidak berguna.
    seen, out = set(), []
    for cue in cues:
        key = (round(cue.start, 3), round(cue.end, 3), cue.plain)
        if key not in seen:
            seen.add(key)
            out.append(cue)
    return out


def word_times(cue: Cue, word_fixes: dict | None = None) -> list[tuple[float, float, str]]:
    """Waktu per kata di dalam satu cue.

    Karaoke asli menang.  Selain itu interpolasi proporsional terhadap
    panjang kata: kata panjang memang diucapkan lebih lama, dan jumlahnya
    persis menutup cue, jadi kata pertama mulai saat ucapan mulai dan kata
    terakhir selesai saat cue selesai.  Ini perkiraan di dalam cue, bukan
    pengukuran, dan laporan harus bilang begitu.
    """
    fixes = {str(k).lower(): str(v) for k, v in (word_fixes or {}).items()}

    def fixed(token: str) -> str:
        m = re.match(r"^(\W*)(.*?)(\W*)$", token)
        core = m.group(2)
        replacement = fixes.get(core.lower())
        return m.group(1) + replacement + m.group(3) if replacement else token

    if cue.words:
        return [(s, e, fixed(w)) for s, e, w in cue.words if w]
    tokens = [fixed(t) for t in cue.plain.split()]
    if not tokens:
        return []
    weights = [len(re.sub(r"\W", "", t)) + 2 for t in tokens]  # +2 ~ jeda antar-kata
    total = sum(weights)
    span, cursor, out = max(0.05, cue.end - cue.start), cue.start, []
    for i, (token, weight) in enumerate(zip(tokens, weights)):
        end = cue.end if i == len(tokens) - 1 else cursor + span * weight / total
        out.append((cursor, max(end, cursor + 0.05), token))
        cursor = end
    return out


# --------------------------------------------------------------------------- #
# Penyedia AI: Gemini utama, OpenRouter pilihan sadar pengguna
# --------------------------------------------------------------------------- #
# Satu key per penyedia, dari tempat yang sama dengan TermuxTube: aplikasi
# menulisnya ke ~/.bashrc dan sesi RUN_COMMAND tidak membacanya sendiri
# (termux-url-opener me-source berkas itu).  Di sini berkas itu DIPARSE,
# tidak dieksekusi, dan nilainya tidak pernah masuk log atau berkas hasil.
# Tidak ada rotasi key/akun dan tidak ada pindah penyedia diam-diam: bila
# Gemini habis, job berhenti rapi dan pengguna yang memilih lanjutannya.

API_KEY_ENV = {"gemini": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
               "openrouter": ("OPENROUTER_API_KEY",)}
DEFAULT_MODELS = {"gemini": "gemini-3.5-flash-lite",   # sama dengan translate_ai.py
                  "openrouter": "openrouter/auto"}
GEMINI_URL = "https://generativelanguage.googleapis.com"
OPENROUTER_URL = "https://openrouter.ai/api/v1"


def key_from_bashrc(names, path: str | None = None) -> str:
    path = path or os.path.expanduser("~/.bashrc")
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
    except OSError:
        return ""
    found = {}
    for line in lines:
        m = re.match(r"\s*(?:export\s+)?([A-Z_][A-Z0-9_]*)=(.*)$", line)
        if not m or m.group(1) not in names:
            continue
        value = m.group(2).strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        else:
            value = value.split()[0] if value.split() else ""
            value = value.strip("\"'")
        if value:
            found[m.group(1)] = value        # baris terakhir menang, seperti shell
    for name in names:
        if found.get(name):
            return found[name]
    return ""


def api_key(provider: str) -> str:
    names = API_KEY_ENV[provider]
    for name in names:
        if os.environ.get(name, "").strip():
            return os.environ[name].strip()
    return key_from_bashrc(names)


class PermanentError(TcError):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


class RateLimitError(TcError):
    def __init__(self, message, retry_after=None):
        super().__init__(message)
        self.status = 429
        self.retry_after = retry_after


class TransientError(TcError):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


@dataclass
class HttpResponse:
    status: int
    headers: dict = field(default_factory=dict)
    body: str = ""


def urllib_transport(method, url, headers, payload, timeout) -> HttpResponse:
    request = urllib.request.Request(
        url, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers}, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return HttpResponse(response.status,
                                {k.lower(): v for k, v in response.headers.items()},
                                response.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        return HttpResponse(exc.code,
                            {k.lower(): v for k, v in (exc.headers or {}).items()},
                            exc.read().decode("utf-8", "replace") if exc.fp else "")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise TransientError(f"Jaringan bermasalah: {exc}") from exc


def parse_retry_after(value) -> float | None:
    if not value:
        return None
    value = str(value).strip()
    if value.isdigit():
        return float(value)
    try:
        when = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if when is None:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return max(0.0, (when - datetime.now(timezone.utc)).total_seconds())


def _error_detail(body: str) -> str:
    try:
        data = json.loads(body)
        message = (data.get("error") or {}).get("message") or data.get("message")
        if message:
            return str(message)[:300]
    except (ValueError, AttributeError):
        pass
    return " ".join((body or "").split())[:300]


def raise_for_status(response: HttpResponse, provider: str, model: str) -> None:
    status = response.status
    if 200 <= status < 300:
        return
    detail = _error_detail(response.body)
    suffix = f" Server bilang: {detail}" if detail else ""
    name = "Gemini" if provider == "gemini" else "OpenRouter"
    if status == 404:
        raise PermanentError(
            f"Model '{model}' tidak ditemukan di {name} (404). Kemungkinan "
            "model itu sudah pensiun atau namanya salah. Ganti nama model di "
            "Pengaturan dengan model yang masih aktif, lalu coba lagi. Video "
            f"dan subtitle kamu tidak terpengaruh.{suffix}", status)
    if status in (401, 403):
        raise PermanentError(
            f"API key {name} ditolak ({status}). Periksa key yang tersimpan "
            "di Termux: mungkin salah salin, sudah dicabut, atau belum "
            f"diaktifkan untuk layanan ini.{suffix}", status)
    if status == 400:
        raise PermanentError(
            f"Permintaan ke {name} ditolak (400) untuk model '{model}'. Ini "
            f"bukan gangguan sementara, jadi mengulangnya tidak menolong.{suffix}",
            status)
    if status == 429:
        raise RateLimitError(f"{name} membatasi laju permintaan (429).{suffix}",
                             parse_retry_after(response.headers.get("retry-after")))
    if status >= 500:
        raise TransientError(f"{name} sedang bermasalah ({status}).{suffix}", status)
    raise PermanentError(f"{name} menolak permintaan ({status}).{suffix}", status)


class AiClient:
    """Satu panggilan JSON, dengan kebijakan ulang menurut jenis errornya."""

    def __init__(self, provider="gemini", model="", key=None, transport=None,
                 sleep=time.sleep, timeout=180.0, max_retries=2, reporter=None):
        if provider not in API_KEY_ENV:
            raise TcError(f"Penyedia AI '{provider}' tidak dikenal. "
                          "Pilih gemini atau openrouter.")
        self.provider = provider
        self.model = (model or "").strip() or DEFAULT_MODELS[provider]
        self.key = api_key(provider) if key is None else key
        self.transport = transport or urllib_transport
        self.sleep, self.timeout, self.max_retries = sleep, timeout, max_retries
        self.reporter = reporter
        self.calls = 0
        if not self.key:
            name = "Gemini" if provider == "gemini" else "OpenRouter"
            raise TcError(
                f"API key {name} belum ada di Termux, jadi AI belum bisa "
                f"dipanggil. Simpan key-nya lewat Pengaturan (nama "
                f"{API_KEY_ENV[provider][0]}), lalu coba lagi. Key tidak "
                "perlu ditempel ke chat atau ke skrip.")

    def _request(self, system: str, user: str) -> str:
        self.calls += 1
        if self.provider == "gemini":
            base = os.environ.get("GEMINI_BASE_URL", GEMINI_URL).rstrip("/")
            url = (f"{base}/v1beta/models/"
                   f"{urllib.parse.quote(self.model, safe='')}:generateContent")
            headers = {"x-goog-api-key": self.key}     # di header, bukan di URL
            payload = {
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": user}]}],
                "generationConfig": {"temperature": 0.4,
                                     "responseMimeType": "application/json",
                                     "maxOutputTokens": 16384}}
        else:
            base = os.environ.get("OPENROUTER_BASE_URL", OPENROUTER_URL).rstrip("/")
            url = f"{base}/chat/completions"
            headers = {"Authorization": f"Bearer {self.key}",
                       "X-Title": "TerClipper"}
            payload = {"model": self.model, "temperature": 0.4,
                       "messages": [{"role": "system", "content": system},
                                    {"role": "user", "content": user}]}
        response = self.transport("POST", url, headers, payload, self.timeout)
        raise_for_status(response, self.provider, self.model)
        try:
            data = json.loads(response.body)
        except ValueError as exc:
            raise TransientError("Respons server bukan JSON yang utuh.") from exc
        if self.provider == "gemini":
            cands = data.get("candidates") or []
            if not cands:
                reason = (data.get("promptFeedback") or {}).get("blockReason")
                raise TcError("Gemini tidak memberi hasil"
                              + (f" ({reason})" if reason else "")
                              + ". Coba lagi nanti, atau pilih OpenRouter.")
            parts = ((cands[0].get("content") or {}).get("parts") or [])
            return "".join(str(p.get("text", "")) for p in parts)
        choices = data.get("choices") or []
        if not choices:
            raise TcError("OpenRouter tidak memberi hasil. Coba lagi nanti.")
        return str((choices[0].get("message") or {}).get("content") or "")

    def call(self, system: str, user: str, stage="AI memilih momen") -> str:
        name = "Gemini" if self.provider == "gemini" else "OpenRouter"
        other = "OpenRouter" if self.provider == "gemini" else "Gemini"
        retries = 0
        while True:
            try:
                if self.reporter is not None:
                    with self.reporter.heartbeat(
                            stage, f"Menunggu jawaban {name}. Bagian ini tidak "
                                   "bisa diukur persennya, jadi tidak ada angka "
                                   "yang dikarang."):
                        return self._request(system, user)
                return self._request(system, user)
            except PermanentError:
                raise
            except RateLimitError as exc:
                retries += 1
                wait = max(exc.retry_after or 0.0, min(120.0, 15.0 * 2 ** (retries - 1)))
                if retries > self.max_retries or wait > 300:
                    raise TcError(
                        f"{name} sedang membatasi laju (429)"
                        + (f" dan meminta menunggu sekitar {wait:.0f} detik"
                           if exc.retry_after else "")
                        + f". TerClipper tidak pindah penyedia diam-diam dan "
                          f"tidak memutar key. Tunggu sebentar lalu coba lagi, "
                          f"atau pilih {other} sendiri di Pengaturan kalau mau "
                          f"lanjut sekarang.") from exc
                log(f"429 dari {name}; menunggu {wait:g} detik "
                    f"(percobaan {retries}/{self.max_retries}).")
                if self.reporter:
                    self.reporter.running(stage, f"{name} minta menunggu "
                                                 f"{wait:.0f} detik. TerClipper "
                                                 "menghormatinya.", indeterminate=True)
                self.sleep(wait)
            except TransientError as exc:
                retries += 1
                if retries > self.max_retries:
                    raise TcError(
                        f"{name} tidak bisa dipakai sekarang sesudah "
                        f"{self.max_retries} kali percobaan ulang: {exc} "
                        f"Coba lagi nanti, atau pilih {other} sendiri di "
                        "Pengaturan.") from exc
                wait = 3.0 * 2 ** (retries - 1)
                log(f"{exc} Mengulang dalam {wait:g} detik.")
                self.sleep(wait)


def parse_model_json(text: str) -> dict:
    cleaned = (text or "").strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[-1] if "\n" in cleaned else ""
        cleaned = cleaned.rsplit("```", 1)[0].strip()
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if cleaned.startswith("["):                   # model yang mengembalikan daftar
        try:
            data = json.loads(cleaned[cleaned.find("["):cleaned.rfind("]") + 1])
            return {"candidates": data}
        except ValueError:
            pass
    if start == -1 or end <= start:
        raise TcError("AI tidak mengembalikan JSON yang bisa dibaca. "
                      "Coba lagi; kalau berulang, ganti model di Pengaturan.")
    try:
        data = json.loads(cleaned[start:end + 1])
    except ValueError as exc:
        raise TcError(f"JSON dari AI rusak: {exc}. Coba lagi sekali.") from exc
    if isinstance(data, list):
        return {"candidates": data}
    if not isinstance(data, dict):
        raise TcError("Jawaban AI bukan objek JSON.")
    return data


# --------------------------------------------------------------------------- #
# Kandidat: minta ke AI, lalu periksa keras di sini
# --------------------------------------------------------------------------- #

SYSTEM_PROMPT = """\
Kamu editor klip pendek yang bekerja hanya dari subtitle bertimestamp. Kamu \
tidak melihat gambarnya, jadi jangan mengarang apa yang terjadi di layar: \
nilailah dari kata-katanya saja.

ATURAN
- Pakai HANYA timestamp yang ada di subtitle. start_s adalah awal cue, end_s \
akhir cue. Jangan mengarang waktu.
- 1-3 detik pertama tiap klip harus berdiri sendiri sebagai hook.
- Satu klip satu momen yang tuntas. Jangan gabungkan dua momen yang berjauhan.
- Judul 3-5 kata, bahasa Indonesia sederhana, jujur pada isinya. Tanpa umpan \
klik, tanpa huruf besar semua, tanpa tanda seru berderet.
- keywords: 3-6 kata penting yang BENAR-BENAR muncul di dialog klip itu, \
untuk disorot di caption.
- hashtags: paling banyak 6, relevan dengan isinya. Jangan pakai fyp, viral, \
atau janji yang tidak dipenuhi klipnya.
- closing_question: satu pertanyaan singkat untuk komentar, sungguh mengajak \
pendapat, bukan "setuju nggak?".
- score 0-100: seberapa kuat momen ini sebagai klip mandiri.
- Jangan tulis URL, jangan tulis kredit; itu ditempelkan lokal.
Jawab HANYA JSON: {"candidates":[{"start_s":0,"end_s":0,"title":"","hook":"",\
"reason":"","closing_question":"","keywords":[],"hashtags":[],"score":0}]}"""

_MISLEADING_TAGS = {"fyp", "viral", "foryou", "foryoupage", "trending", "garansi",
                    "dijamin", "gratis", "giveaway", "official", "resmi"}
_STOPWORDS = set("yang dan di ke dari itu ini dengan untuk tidak ada akan sudah "
                 "saya aku kamu dia kita mereka adalah pada juga tapi atau "
                 "karena kalau saat ketika dalam seperti lebih sangat bisa "
                 "harus jadi hanya saja pun lah kah nya".split())


def clean_hashtags(value, limit=6) -> list[str]:
    out = []
    for item in value if isinstance(value, (list, tuple)) else []:
        tag = re.sub(r"[^A-Za-z0-9_]", "", str(item).strip().lstrip("#").replace(" ", ""))
        tag = tag[:40]
        if len(tag) < 2 or tag.lower() in _MISLEADING_TAGS:
            continue
        if tag.lower() not in [t.lower() for t in out]:
            out.append(tag)
        if len(out) >= limit:
            break
    return out


def cues_in(cues, start, end) -> list[Cue]:
    return [c for c in cues if c.end > start and c.start < end]


def _clean_text(value, limit=300) -> str:
    text = re.sub(r"https?://\S+|www\.\S+", "", str(value or ""), flags=re.I)
    return " ".join(text.split())[:limit].strip()


def repair_title(title: str, keywords: list[str], hook: str = "") -> str | None:
    words = _clean_text(title, 120).strip("\"'“”").rstrip(".!").split()
    words = words[:5]
    cadangan = list(keywords) + [w for w in _clean_text(hook, 200).split()
                                 if w.strip(".,!?").lower() not in _STOPWORDS]
    for keyword in cadangan:
        if len(words) >= 3:
            break
        for token in str(keyword).split():
            if len(words) < 3 and token.lower() not in [w.lower() for w in words]:
                words.append(token.strip(".,!?"))
    return " ".join(words) if len(words) >= 3 else None


def validate_candidates(raw: list, cues: list[Cue], duration: float, spec: dict,
                        max_candidates: int = 8) -> list[dict]:
    """Buang atau perbaiki keluaran AI; yang rusak tidak diteruskan.

    Waktu ditempelkan ke batas cue sungguhan (AI suka membulatkan detik),
    klip yang sedikit kepanjangan dipangkas ke akhir cue terakhir yang muat,
    yang sedikit kependekan dipanjangkan cue demi cue.  Toleransinya 10%
    atau 3 detik, mana yang lebih besar: sesudah jeda mati dibuang klip
    memang memendek lagi, jadi batas keras preset diperiksa pada rentang
    aslinya dengan ruang itu, bukan diklaim persis.
    """
    tol_lo = max(3.0, spec["min_s"] * 0.10)
    tol_hi = max(3.0, spec["max_s"] * 0.10)
    accepted = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        try:
            start, end = float(item.get("start_s")), float(item.get("end_s"))
        except (TypeError, ValueError):
            continue
        if end <= start or start < -5 or end > duration + 5:
            continue
        start, end = max(0.0, start), min(duration, end)
        inside = cues_in(cues, start, end)
        if len(inside) < 2:
            continue
        # Tempel ke batas ucapan sungguhan.
        start, end = inside[0].start, inside[-1].end
        # Kepanjangan: pangkas ke cue terakhir yang masih muat.
        if end - start > spec["max_s"] + tol_hi:
            fitting = [c for c in inside if c.end - start <= spec["max_s"]]
            if not fitting:
                continue
            end = fitting[-1].end
            inside = cues_in(cues, start, end)
        # Kependekan: panjangkan ke cue berikutnya, lalu ke sebelumnya.
        if end - start < spec["min_s"] - tol_lo:
            for cue in cues:
                if cue.start >= end and cue.end - start <= spec["max_s"]:
                    end = cue.end
                    if end - start >= spec["min_s"]:
                        break
            if end - start < spec["min_s"] - tol_lo:
                for cue in reversed(cues):
                    if cue.end <= start and end - cue.start <= spec["max_s"]:
                        start = cue.start
                        if end - start >= spec["min_s"]:
                            break
            inside = cues_in(cues, start, end)
        length = end - start
        if not (spec["min_s"] - tol_lo <= length <= spec["max_s"] + tol_hi):
            continue
        keywords = []
        dialog = " ".join(c.plain for c in inside).lower()
        for word in item.get("keywords") or []:
            word = _clean_text(word, 40).strip(".,!?\"'")
            # Kata kunci yang tidak ada di dialog tidak akan pernah tersorot.
            if word and word.lower() in dialog and word.lower() not in \
                    [k.lower() for k in keywords]:
                keywords.append(word)
        keywords = keywords[:6]
        title = repair_title(item.get("title", ""), keywords,
                             item.get("hook") or inside[0].plain)
        if not title:
            continue
        try:
            score = int(round(float(item.get("score", 50))))
        except (TypeError, ValueError):
            score = 50
        accepted.append({
            "start_s": round(start, 3), "end_s": round(end, 3),
            "duration_s": round(length, 3), "title": title,
            "hook": _clean_text(item.get("hook") or inside[0].plain, 200),
            "reason": _clean_text(item.get("reason"), 300),
            "closing_question": _clean_text(
                item.get("closing_question") or "Menurutmu, bagaimana?", 160),
            "keywords": keywords,
            "hashtags": clean_hashtags(item.get("hashtags")),
            "score": max(0, min(100, score)),
            "preview_text": " ".join(c.plain for c in inside)[:600]})
    # Tumpang tindih berat: yang skornya lebih tinggi menang.
    accepted.sort(key=lambda c: (-c["score"], c["start_s"]))
    kept = []
    for cand in accepted:
        heavy = False
        for other in kept:
            overlap = max(0.0, min(cand["end_s"], other["end_s"])
                          - max(cand["start_s"], other["start_s"]))
            if overlap > 0.30 * min(cand["duration_s"], other["duration_s"]):
                heavy = True
                break
        if not heavy:
            kept.append(cand)
        if len(kept) >= max(1, int(max_candidates)):
            break
    for i, cand in enumerate(kept, 1):
        cand["id"] = i
    return kept


def fake_candidates(cues: list[Cue], duration: float, spec: dict, profile: dict,
                    max_candidates: int) -> list[dict]:
    """Kandidat deterministik untuk tes.  Hanya lewat --fake-ai/TC_FAKE_AI=1.

    Jalur sungguhan tidak bisa mampir ke sini: benderanya tidak ada di UI dan
    analyze memeriksanya secara eksplisit sebelum menyentuh kunci apa pun.
    """
    target = target_duration(spec, profile)
    raw, cursor = [], 0
    while cursor < len(cues) and len(raw) < max_candidates:
        start = cues[cursor].start
        end, j = cues[cursor].end, cursor
        while j + 1 < len(cues) and end - start < target:
            j += 1
            end = cues[j].end
        if end - start < spec["min_s"] * 0.9:
            break
        inside = cues[cursor:j + 1]
        words = [w.strip(".,!?\"'").lower() for c in inside for w in c.plain.split()]
        keywords = []
        for word in sorted(set(words), key=lambda w: (-words.count(w), w)):
            if len(word) >= 5 and word not in _STOPWORDS:
                keywords.append(word)
            if len(keywords) >= 4:
                break
        title_words = [w for w in inside[0].plain.split()
                       if w.strip(".,!?").lower() not in _STOPWORDS][:4]
        while len(title_words) < 3 and keywords:
            title_words.append(keywords[len(title_words) % len(keywords)].capitalize())
        raw.append({
            "start_s": start, "end_s": end,
            "title": " ".join(w.strip(".,!?") for w in title_words[:4]).capitalize(),
            "hook": inside[0].plain[:160],
            "reason": "Kandidat tiruan deterministik untuk tes, bukan pilihan AI.",
            "closing_question": "Menurutmu, bagian mana yang paling kena?",
            "keywords": keywords, "hashtags": ["terclipper", profile["name"], "fyp"],
            "score": 90 - len(raw) * 7})
        cursor = j + 1
    return raw


def ask_ai(client: AiClient, cues: list[Cue], duration: float, spec: dict,
           profile: dict, max_candidates: int, source_title: str) -> list[dict]:
    """Subtitle bertimestamp ke AI, dipecah di batas cue bila filmnya panjang."""
    lines = [f"[{c.start:.2f}-{c.end:.2f}] {c.plain}" for c in cues if c.plain]
    chunks, current, size = [], [], 0
    for line in lines:
        if current and size + len(line) > 120000:
            chunks.append(current)
            current, size = [], 0
        current.append(line)
        size += len(line) + 1
    if current:
        chunks.append(current)
    extra = ""
    if spec["name"] == "shorts":
        extra = ("\nIni YouTube Shorts: utamakan momen yang akhirannya enak "
                 "diulang ke awalnya.")
    raw = []
    for index, chunk in enumerate(chunks, 1):
        want = max(2, round(max_candidates / len(chunks)) + 2)
        user = (f"{profile['instruction']}\n\n"
                f"Platform: {spec['label']}, klip {spec['min_s']}-{spec['max_s']} "
                f"detik, target sekitar {target_duration(spec, profile):.0f} detik "
                f"(rentangnya keras, targetnya arahan).{extra}\n"
                f"Judul sumber: {source_title or '(tidak diketahui)'}\n"
                f"Bagian {index} dari {len(chunks)}. Usulkan sampai {want} kandidat "
                f"terbaik dari bagian ini saja; lebih baik sedikit yang kuat "
                f"daripada banyak yang tanggung.\n\nSUBTITLE (detik):\n"
                + "\n".join(chunk))
        data = parse_model_json(client.call(SYSTEM_PROMPT, user))
        items = data.get("candidates") or data.get("kandidat") or []
        raw.extend(items if isinstance(items, list) else [])
    return raw


def fit_payload(payload: dict, limit=MAX_PAYLOAD_CHARS) -> dict:
    """Potong preview sampai payload muat; bidang lain tidak dikorbankan."""
    payload = json.loads(json.dumps(payload, ensure_ascii=False))
    def size():
        return len(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
    for cap in (400, 200, 80, 0):
        if size() <= limit:
            return payload
        for cand in payload.get("candidates", []):
            cand["preview_text"] = cand.get("preview_text", "")[:cap]
    while size() > limit and len(payload.get("candidates", [])) > 1:
        payload["candidates"].pop()
    return payload


# --------------------------------------------------------------------------- #
# Menemukan hasil TermuxTube (dan video biasa)
# --------------------------------------------------------------------------- #

VIDEO_EXTS = (".mkv", ".mp4", ".webm", ".mov", ".m4v", ".avi")
SUB_EXTS = (".srt", ".vtt", ".ass", ".ssa")


def default_roots() -> list[str]:
    home = os.path.expanduser("~")
    return [os.path.join(home, "storage", "downloads"),
            "/storage/emulated/0/Download",
            os.path.join(home, "downloads"),
            os.path.join(home, ".yt_automation_tmp"),      # folder job TermuxTube
            "/storage/emulated/0/Movies"]


def _base_of(video_name: str) -> str:
    stem = os.path.splitext(video_name)[0]
    return stem[:-8] if stem.lower().endswith(".hardsub") else stem


def _subtitle_for(folder: str, base: str, files: list[str]) -> str:
    lowered = {f.lower(): f for f in files}
    for candidate in (f"{base}.id.srt", "translated.id.srt", f"{base}.srt",
                      f"{base}.id.ass", "styled.ass", f"{base}.vtt", f"{base}.ass"):
        if candidate.lower() in lowered:
            return os.path.join(folder, lowered[candidate.lower()])
    # "<dasar>.<bahasa>.srt" selain transkrip aslinya, lalu subtitle tunggal.
    prefixed = [f for f in files if f.lower().startswith(base.lower() + ".")
                and f.lower().endswith(SUB_EXTS)]
    if prefixed:
        return os.path.join(folder, sorted(prefixed)[0])
    return ""


def _metadata_for(folder: str, base: str, files: list[str]) -> str:
    lowered = {f.lower(): f for f in files}
    for candidate in (f"{base}.metadata.json", "metadata.json"):
        if candidate.lower() in lowered:
            return os.path.join(folder, lowered[candidate.lower()])
    return ""


def scan_folder(folder: str) -> list[dict]:
    """Semua pasangan video+subtitle di satu folder.

    Downloads itu rata dan berisi banyak film, jadi satu folder bisa
    menghasilkan banyak entri dengan ``path`` yang sama; yang membedakan
    video/subtitle-nya.  Aplikasi sebaiknya meneruskan --video/--subtitle
    ke analyze.  MKV softsub menang atas hardsub film yang sama, karena
    hardsub sudah punya subtitle terbakar dan caption klip akan bertumpuk.
    """
    try:
        files = [f for f in os.listdir(folder)
                 if os.path.isfile(os.path.join(folder, f))]
    except OSError:
        return []
    videos = [f for f in files if f.lower().endswith(VIDEO_EXTS)]
    by_base: dict[str, str] = {}
    for video in videos:
        base = _base_of(video)
        current = by_base.get(base)
        def rank(name):
            return (0 if name.lower().endswith(".hardsub.mp4") else 2,
                    1 if name.lower().endswith(".mkv") else 0)
        if current is None or rank(video) > rank(current):
            by_base[base] = video
    entries = []
    for base, video in by_base.items():
        subtitle = _subtitle_for(folder, base, files)
        if not subtitle and len(by_base) == 1:
            subs = [f for f in files if f.lower().endswith(SUB_EXTS)
                    and f.lower() not in ("cleaned.srt",)]
            subtitle = os.path.join(folder, sorted(subs)[0]) if len(subs) == 1 else ""
        if not subtitle:
            continue
        metadata_path = _metadata_for(folder, base, files)
        metadata = read_json(metadata_path)
        title = _clean_text(metadata.get("original_title"), 200)
        if not title and os.path.isfile(os.path.join(folder, "title.txt")):
            try:
                title = open(os.path.join(folder, "title.txt"),
                             encoding="utf-8", errors="replace").read().strip()[:200]
            except OSError:
                pass
        if not title:
            title = re.sub(r"\s*\[[A-Za-z0-9_-]{6,20}\]\s*$", "", base) or base
        video_path = os.path.join(folder, video)
        try:
            mtime = os.path.getmtime(video_path)
        except OSError:
            mtime = 0
        entries.append({"path": folder, "video": video_path, "subtitle": subtitle,
                        "title": title, "has_metadata": bool(metadata_path),
                        "_mtime": mtime, "_metadata": metadata_path})
    return entries


def discover(roots: list[str], limit=20) -> list[dict]:
    found, seen_videos, seen_dirs = [], set(), set()
    for root in roots:
        root = os.path.expanduser(root)
        if not os.path.isdir(root):
            continue
        folders = [root]
        try:
            for name in sorted(os.listdir(root)):
                child = os.path.join(root, name)
                if os.path.isdir(child) and not name.startswith("."):
                    folders.append(child)
                    try:
                        folders += [os.path.join(child, n) for n in sorted(os.listdir(child))
                                    if os.path.isdir(os.path.join(child, n))
                                    and not n.startswith(".")]
                    except OSError:
                        pass
        except OSError:
            pass
        for folder in folders:
            real = os.path.realpath(folder)
            if real in seen_dirs:
                continue
            seen_dirs.add(real)
            for entry in scan_folder(folder):
                key = os.path.realpath(entry["video"])
                if key not in seen_videos:
                    seen_videos.add(key)
                    found.append(entry)
    found.sort(key=lambda e: -e["_mtime"])
    return found[:limit]


def resolve_source(folder: str, video: str = "", subtitle: str = "") -> dict:
    """Tentukan video/subtitle/judul/kredit, atau gagal dengan sebab jelas."""
    folder = os.path.expanduser(folder or "")
    entry = None
    if video and subtitle:
        entry = {"path": folder or os.path.dirname(video), "video": video,
                 "subtitle": subtitle, "title": "", "has_metadata": False,
                 "_metadata": ""}
        base_folder = entry["path"] or os.path.dirname(video)
        try:
            files = os.listdir(base_folder)
        except OSError:
            files = []
        entry["_metadata"] = _metadata_for(base_folder, _base_of(os.path.basename(video)), files)
        entry["has_metadata"] = bool(entry["_metadata"])
    elif folder and os.path.isfile(folder):
        # Aplikasi boleh meneruskan berkas videonya langsung.
        return resolve_source(os.path.dirname(folder), folder, subtitle)
    elif folder and os.path.isdir(folder):
        entries = scan_folder(folder)
        if video:
            entries = [e for e in entries if os.path.realpath(e["video"]) == os.path.realpath(video)] or entries
        if not entries:
            try:
                isi = os.listdir(folder)
            except OSError:
                isi = []
            ada_video = [f for f in isi if f.lower().endswith(VIDEO_EXTS)]
            ada_sub = [f for f in isi if f.lower().endswith(SUB_EXTS)]
            if ada_video and not ada_sub:
                raise TcError(
                    f"Videonya ketemu ({ada_video[0]}), tapi subtitlenya tidak "
                    "ketemu di folder itu. TerClipper butuh subtitle "
                    "bertimestamp untuk tahu di mana momennya. Di hasil "
                    "TermuxTube namanya sama dengan videonya ditambah "
                    ".id.srt; kalau belum ada, selesaikan dulu subtitle "
                    "Indonesianya di TermuxTube.")
            if ada_sub and not ada_video:
                raise TcError(
                    f"Subtitlenya ketemu ({ada_sub[0]}), tapi videonya tidak "
                    "ketemu di folder itu. Mungkin job TermuxTube-nya baru "
                    "mode subtitle saja, atau videonya sudah dipindah. "
                    "Unduh videonya di TermuxTube, atau pilih folder yang "
                    "berisi videonya.")
            if ada_video and ada_sub:
                raise TcError(
                    "Ada video dan ada subtitle di folder itu, tapi namanya "
                    "tidak berpasangan jadi TerClipper tidak berani menebak "
                    "mana milik mana. Samakan nama dasarnya (misalnya "
                    "film.mkv dan film.id.srt), atau pilih berkasnya "
                    "satu-satu dari aplikasi.")
            raise TcError(
                "Folder itu kosong dari video maupun subtitle. Pilih folder "
                "hasil TermuxTube (biasanya Downloads, berisi .mkv dan "
                ".id.srt dengan nama dasar yang sama), atau folder lain "
                "yang berisi video beserta subtitle .srt-nya.")
        if len(entries) > 1 and not video:
            entries.sort(key=lambda e: -e["_mtime"])
            log(f"Folder berisi {len(entries)} film; memakai yang terbaru "
                f"({entries[0]['title']}). Aplikasi sebaiknya meneruskan "
                "--video/--subtitle supaya pilihannya persis.")
        entry = entries[0]
        if video:
            entry = dict(entry, video=video)
        if subtitle:
            entry = dict(entry, subtitle=subtitle)
    else:
        raise TcError(f"Foldernya tidak ada: {folder or '(kosong)'}. Termux "
                      "sudah memeriksanya langsung, jadi ini bukan soal izin "
                      "aplikasi. Periksa lagi ejaan path-nya, atau pilih "
                      "hasilnya dari daftar yang ditemukan TerClipper.")
    if not os.path.isfile(entry["video"]):
        raise TcError(f"Video tidak ditemukan: {entry['video']}. "
                      "Mungkin sudah dipindah atau dihapus.")
    if not os.path.isfile(entry["subtitle"]):
        raise TcError(f"Subtitle tidak ditemukan: {entry['subtitle']}. "
                      "Tanpa subtitle bertimestamp, momennya tidak bisa dipilih.")

    base_folder = entry["path"] or os.path.dirname(entry["video"])
    metadata, metadata_rusak = read_json_status(entry.get("_metadata"))
    peringatan = []
    if metadata_rusak:
        peringatan.append(
            f"metadata.json-nya rusak ({metadata_rusak}), jadi TerClipper "
            "lanjut tanpa metadata: judul dan kredit diambil dari nama "
            "berkasnya. Klipnya tetap bisa dibuat.")
    versi = metadata.get("version")
    if isinstance(versi, int) and versi > 1:
        peringatan.append(
            f"metadata.json-nya versi {versi}, lebih baru dari yang "
            "dikenal TerClipper ini. Bidang yang dikenal tetap dipakai.")
    info = read_json(os.path.join(base_folder, "info.json"))
    title = (entry.get("title") or _clean_text(metadata.get("original_title"), 200)
             or _clean_text(info.get("title"), 200)
             or re.sub(r"\s*\[[A-Za-z0-9_-]{6,20}\]\s*$", "",
                       _base_of(os.path.basename(entry["video"]))))
    url = str(metadata.get("source_url") or info.get("webpage_url")
              or info.get("original_url") or "").strip()
    if not url:
        match = re.search(r"\[([A-Za-z0-9_-]{11})\]", os.path.basename(entry["video"]))
        video_id = str(metadata.get("video_id") or info.get("id")
                       or (match.group(1) if match else ""))
        if video_id:
            url = f"https://www.youtube.com/watch?v={video_id}"
    channel = _clean_text(info.get("channel") or info.get("uploader"), 120)
    credit_bits = [f"Video asli: {title}"]
    if channel:
        credit_bits.append(f"Kanal: {channel}")
    if url:
        credit_bits.append(url)
    return {"folder": base_folder, "video": entry["video"],
            "subtitle": entry["subtitle"], "title": title, "url": url,
            "channel": channel, "credit": " | ".join(credit_bits),
            "metadata_path": entry.get("_metadata", ""),
            "hardsub": entry["video"].lower().endswith(".hardsub.mp4"),
            "warnings": peringatan}


# --------------------------------------------------------------------------- #
# ffprobe / filter / font
# --------------------------------------------------------------------------- #

def probe(path: str) -> dict:
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-show_streams", "-show_format",
             "-of", "json", path], capture_output=True, text=True, timeout=60)
        data = json.loads(result.stdout)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise TcError(f"ffprobe tidak bisa membaca {path}: {exc}. Periksa "
                      "ffmpeg terpasang di Termux (pkg install ffmpeg).") from exc
    video = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), {})
    audio = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    width, height = int(video.get("width") or 0), int(video.get("height") or 0)
    rotation = 0
    for side in video.get("side_data_list") or []:
        if "rotation" in side:
            rotation = int(round(float(side["rotation"])))
    if not rotation:
        try:
            rotation = int((video.get("tags") or {}).get("rotate") or 0)
        except ValueError:
            pass
    if abs(rotation) % 180 == 90:
        width, height = height, width
    try:
        duration = float((data.get("format") or {}).get("duration") or 0)
    except (TypeError, ValueError):
        duration = 0.0
    return {"duration": duration, "width": width, "height": height,
            "has_audio": audio is not None,
            "video_codec": video.get("codec_name", ""),
            "audio_codec": (audio or {}).get("codec_name", "")}


_FILTERS: set | None = None


def ffmpeg_filters() -> set:
    global _FILTERS
    if _FILTERS is None:
        try:
            out = subprocess.run(["ffmpeg", "-hide_banner", "-filters"],
                                 capture_output=True, text=True, timeout=30).stdout
            _FILTERS = {m.group(1) for m in re.finditer(r"^\s*\S+\s+(\S+)\s+", out, re.M)}
        except (OSError, subprocess.SubprocessError):
            _FILTERS = set()
    return _FILTERS


def font_choice() -> tuple[str, str]:
    """(nama font, fontsdir).  Montserrat dari TermuxTube bila ada."""
    fonts_dir = os.path.expanduser("~/fonts")
    if os.path.isfile(os.path.join(fonts_dir, "Montserrat.ttf")):
        return "Montserrat", fonts_dir
    return "DejaVu Sans", ""


# --------------------------------------------------------------------------- #
# Jeda mati dan pemetaan ulang waktu
# --------------------------------------------------------------------------- #

def speaking_segments(cues: list[Cue], start: float, end: float,
                      threshold=GAP_THRESHOLD_S, breath=GAP_BREATH_S
                      ) -> list[tuple[float, float]]:
    """Rentang yang dipertahankan sesudah jeda mati dibuang.

    Jeda antar-ucapan di atas ambang dipangkas menyisakan napas di tiap sisi,
    jadi potongannya terdengar seperti orang berhenti sebentar, bukan seperti
    kaset disambung.  Jeda di awal dan akhir klip diperlakukan sama: klip
    yang membuka dengan dua detik diam kehilangan penontonnya sebelum
    hook-nya sempat bicara.
    """
    inside = cues_in(cues, start, end)
    if not inside:
        return [(start, end)]
    # Gabungkan cue yang tumpang tindih dulu; jedanya diukur antar-ucapan.
    spans = []
    for cue in sorted(inside, key=lambda c: c.start):
        s, e = max(start, cue.start), min(end, cue.end)
        if spans and s <= spans[-1][1]:
            spans[-1] = (spans[-1][0], max(spans[-1][1], e))
        else:
            spans.append((s, e))
    segments = []
    seg_start = start if spans[0][0] - start <= threshold else max(start, spans[0][0] - breath)
    for i, (s, e) in enumerate(spans):
        if i + 1 < len(spans):
            gap = spans[i + 1][0] - e
            if gap > threshold:
                segments.append((seg_start, e + breath))
                seg_start = spans[i + 1][0] - breath
        else:
            seg_end = end if end - e <= threshold else min(end, e + breath)
            segments.append((seg_start, seg_end))
    return [(s, e) for s, e in segments if e > s + 0.01]


class TimeMap:
    """Waktu sumber -> waktu klip, sesudah jeda mati dibuang."""

    def __init__(self, segments):
        self.segments = list(segments)
        self.offsets, cursor = [], 0.0
        for s, e in self.segments:
            self.offsets.append(cursor)
            cursor += e - s
        self.duration = cursor

    def __call__(self, t: float) -> float:
        if not self.segments:
            return 0.0
        if t <= self.segments[0][0]:
            return 0.0
        for (s, e), offset in zip(self.segments, self.offsets):
            if s <= t <= e:
                return offset + (t - s)
            if t < s:
                return offset            # di dalam jeda yang dibuang
        return self.duration


# --------------------------------------------------------------------------- #
# Caption dan safe zone
# --------------------------------------------------------------------------- #

def group_sizes(count: int, lo: int, hi: int) -> list[int]:
    """Bagi ``count`` kata jadi kelompok lo-hi, tanpa sisa satu kata."""
    if count <= hi:
        return [count] if count else []
    # Batas atas yang keras, batas bawah yang mengalah: 5 kata dengan
    # arahan 3-4 tidak punya jawaban persis, dan 3+2 terbaca jauh lebih
    # baik daripada satu caption 5 kata yang meluber.
    groups = -(-count // hi)
    base, extra = divmod(count, groups)
    sizes = [base + 1] * extra + [base] * (groups - extra)
    # 5 kata dengan 2-4 jadi 3+2, bukan 4+1; yang besar ditaruh di depan.
    return [s for s in sizes if s]


def build_captions(cues, start, end, time_map: TimeMap, lo, hi, word_fixes=None):
    """Caption dalam waktu klip, dari kata di dalam tiap cue."""
    captions = []
    for cue in cues_in(cues, start, end):
        words = [w for w in word_times(cue, word_fixes)
                 if w[1] > start and w[0] < end]
        index = 0
        for size in group_sizes(len(words), lo, hi):
            chunk = words[index:index + size]
            index += size
            if not chunk:
                continue
            s = time_map(max(start, chunk[0][0]))
            e = time_map(min(end, chunk[-1][1]))
            captions.append({"start": s, "end": max(e, s + 0.30),
                             "words": [w[2] for w in chunk]})
    captions.sort(key=lambda c: c["start"])
    for i, caption in enumerate(captions):
        if i + 1 < len(captions):
            caption["end"] = min(caption["end"], max(caption["start"] + 0.10,
                                                     captions[i + 1]["start"] - 0.04)) \
                if captions[i + 1]["start"] > caption["start"] else caption["end"]
        caption["end"] = min(caption["end"], time_map.duration) \
            if caption["start"] < time_map.duration else caption["end"]
    return [c for c in captions if c["end"] > c["start"] and c["words"]]


def layout(spec: dict, style: str = "sorot") -> dict:
    """Posisi semua teks, di dalam safe zone preset.

    Yang dihindari: 20% bawah (keterangan dan tombol platform), 15% kanan
    (tombol aksi), 15% atas (tab dan pencarian).  Karena itu titik tengah
    teks bukan di tengah layar melainkan di tengah area aman (42,5% lebar),
    dan caption berlabuh di dasarnya pada 79% tinggi.  Gaya 'besar'
    menaikkan hurufnya tapi tidak memindahkan jangkarnya keluar zona.
    """
    w, h = spec["width"], spec["height"]
    scale = {"sorot": 1.0, "tenang": 0.92, "besar": 1.45}[style]
    caption_font = round(spec["font"] * scale)
    safe_cx = round(w * 0.425)
    return {
        "width": w, "height": h,
        "safe": {"x_min": round(w * 0.04), "x_max": round(w * 0.85),
                 "y_min": round(h * 0.15), "y_max": round(h * 0.80)},
        "caption_font": caption_font,
        "title_font": round(spec["font"] * 0.84),
        "credit_font": max(24, round(spec["font"] * 0.38)),
        "question_font": round(spec["font"] * 0.72),
        "margin_l": round(w * 0.05), "margin_r": round(w * 0.16),
        # (alignment ASS, x, y) -- jangkar persis yang ditulis ke \pos
        "title_pos": (8, safe_cx, round(h * 0.165)),
        "credit_pos": (7, round(w * 0.05), round(h * 0.255)),
        "watermark_pos": (9, round(w * 0.83), round(h * 0.255)),
        "question_pos": (5, safe_cx, round(h * 0.60)),
        "caption_pos": (2, safe_cx, round(h * 0.79)),
    }


def _ass_escape(text: str) -> str:
    return (str(text or "").replace("\\", "＼").replace("{", "(").replace("}", ")")
            .replace("\n", " ").strip())


def _ass_time_str(seconds: float) -> str:
    seconds = max(0.0, seconds)
    h, rest = divmod(seconds, 3600)
    m, s = divmod(rest, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


# Warna ASS itu &HAABBGGRR, jadi kuning adalah 0000FFFF, bukan FFFF00.
STYLE_COLOURS = {
    "sorot": {"primary": "&H00FFFFFF", "keyword": "&H0000FFFF", "bold": -1,
              "outline": 0.09, "shadow": 0.03, "border_style": 1,
              "outline_colour": "&H00000000", "back": "&H40000000",
              "keyword_bold_only": False},
    "tenang": {"primary": "&H00F2EFE9", "keyword": "&H00F2EFE9", "bold": 0,
               "outline": 0.16, "shadow": 0.0, "border_style": 3,
               "outline_colour": "&H66000000", "back": "&H66000000",
               "keyword_bold_only": True},
    "besar": {"primary": "&H00FFFFFF", "keyword": "&H0000FFFF", "bold": -1,
              "outline": 0.10, "shadow": 0.03, "border_style": 1,
              "outline_colour": "&H00000000", "back": "&H40000000",
              "keyword_bold_only": False},
}


def highlight(words: list[str], keywords: list[str], style: str) -> str:
    """Sorot kata kunci; gaya tenang cukup menebalkan, tanpa warna mencolok."""
    colours = STYLE_COLOURS[style]
    keys = {re.sub(r"\W", "", k).lower() for k in keywords if k}
    parts = []
    for word in words:
        text = _ass_escape(word)
        if re.sub(r"\W", "", word).lower() in keys and keys:
            if colours["keyword_bold_only"]:
                parts.append(r"{\b1}" + text + r"{\b0}")
            else:
                parts.append("{\\c%s}%s{\\c%s}" % (colours["keyword"], text,
                                                   colours["primary"]))
        else:
            parts.append(text)
    return " ".join(parts)


def build_ass(spec, style, captions, *, title, credit_short, watermark="",
              closing_question="", duration=0.0, keywords=(), font="DejaVu Sans"):
    lay = layout(spec, style)
    colours = STYLE_COLOURS[style]
    w, h = lay["width"], lay["height"]

    def style_line(name, size, primary, bold, border_style, outline_colour,
                   outline, shadow, alignment, margin_v=0):
        return (f"Style: {name},{font},{size},{primary},&H000000FF,"
                f"{outline_colour},&H40000000,{bold},0,0,0,100,100,0,0,"
                f"{border_style},{outline},{shadow},{alignment},"
                f"{lay['margin_l']},{lay['margin_r']},{margin_v},1")

    lines = [
        "[Script Info]", "ScriptType: v4.00+", "WrapStyle: 0",
        "ScaledBorderAndShadow: yes", f"PlayResX: {w}", f"PlayResY: {h}", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
        "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding",
        style_line("Caption", lay["caption_font"], colours["primary"], colours["bold"],
                   colours["border_style"], colours["outline_colour"],
                   round(lay["caption_font"] * colours["outline"], 1),
                   round(lay["caption_font"] * colours["shadow"], 1), 2),
        style_line("Title", lay["title_font"], "&H00FFFFFF", -1, 1, "&H00000000",
                   round(lay["title_font"] * 0.09, 1), 2, 8),
        style_line("Credit", lay["credit_font"], "&H00E8E8E8", 0, 3, "&H73000000",
                   round(lay["credit_font"] * 0.18, 1), 0, 7),
        style_line("Watermark", lay["credit_font"], "&H59FFFFFF", -1, 1,
                   "&H59000000", 1.5, 0, 9),
        style_line("Question", lay["question_font"], "&H00FFFFFF", -1, 3,
                   "&H59000000", round(lay["question_font"] * 0.20, 1), 0, 5),
        "", "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, "
        "Effect, Text"]

    def event(layer, start, end, style_name, pos, text):
        alignment, x, y = pos
        return (f"Dialogue: {layer},{_ass_time_str(start)},{_ass_time_str(end)},"
                f"{style_name},,0,0,0,,{{\\an{alignment}\\pos({x},{y})}}{text}")

    end_all = max(duration, 0.1)
    if title:
        lines.append(event(2, 0, end_all, "Title", lay["title_pos"],
                           _ass_escape(title)))
    if credit_short:
        lines.append(event(2, 0, end_all, "Credit", lay["credit_pos"],
                           _ass_escape(credit_short)))
    if watermark:
        lines.append(event(2, 0, end_all, "Watermark", lay["watermark_pos"],
                           _ass_escape(watermark)))
    for caption in captions:
        lines.append(event(1, caption["start"], caption["end"], "Caption",
                           lay["caption_pos"],
                           highlight(caption["words"], list(keywords), style)))
    if closing_question and duration > 2.5:
        lines.append(event(3, duration - 2.0, duration, "Question",
                           lay["question_pos"], _ass_escape(closing_question)))
    return "\n".join(lines) + "\n"


def short_credit(source: dict, override: str = "") -> str:
    if override.strip():
        return _clean_text(override, 90)
    channel = source.get("channel") or ""
    title = source.get("title") or ""
    text = f"Sumber: {channel}" if channel else f"Sumber: {title}"
    return text if len(text) <= 64 else text[:61].rsplit(" ", 1)[0] + "…"


# --------------------------------------------------------------------------- #
# Render satu klip
# --------------------------------------------------------------------------- #

def escape_ffmpeg_path(path: str) -> str:
    return path.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def build_filtergraph(spec, segments, *, frame="blur", ass_path="", fonts_dir="",
                      has_audio=True, music=False, denoise=False,
                      duration=0.0) -> tuple[str, list[str]]:
    """Filtergraph penuh: potong jeda, sambung, bingkai, caption, audio.

    Audio distabilkan dengan dynaudnorm + alimiter, bukan loudnorm.
    loudnorm yang benar butuh dua jalan (ukur, lalu terapkan) dan menaikkan
    sampel ke 192 kHz di tengah; di tablet itu berarti encode audio dua kali
    untuk beda yang tidak terdengar di speaker HP.  dynaudnorm jalan sekali
    dan menjaga dialog pelan tetap terdengar, alimiter menahan puncaknya.
    Musik pengguna di-duck dengan sidechain supaya ia turun saat orang
    bicara, bukan sekadar pelan terus-menerus.
    """
    notes = []
    w, h = spec["width"], spec["height"]
    parts = []
    for i, (s, e) in enumerate(segments):
        parts.append(f"[0:v]trim=start={s:.3f}:end={e:.3f},setpts=PTS-STARTPTS[v{i}]")
        if has_audio:
            parts.append(f"[0:a]atrim=start={s:.3f}:end={e:.3f},"
                         f"asetpts=PTS-STARTPTS[a{i}]")
    n = len(segments)
    if n == 1:
        parts.append("[v0]null[vcut]")
        if has_audio:
            parts.append("[a0]anull[acut]")
    else:
        parts.append("".join(f"[v{i}]" for i in range(n))
                     + f"concat=n={n}:v=1:a=0[vcut]")
        if has_audio:
            parts.append("".join(f"[a{i}]" for i in range(n))
                         + f"concat=n={n}:v=0:a=1[acut]")
    if frame == "crop":
        parts.append(f"[vcut]scale={w}:{h}:force_original_aspect_ratio=increase:"
                     f"flags=lanczos,crop={w}:{h},setsar=1[vframe]")
    else:
        # Latar buram dihitung seperempat ukuran dulu: blur di 1080x1920
        # penuh adalah cara termahal menghasilkan gambar yang memang kabur.
        bw, bh = max(64, w // 4), max(64, h // 4)
        parts.append("[vcut]split=2[vbg][vfg]")
        parts.append(f"[vbg]scale={bw}:{bh}:force_original_aspect_ratio=increase,"
                     f"crop={bw}:{bh},gblur=sigma=12,eq=brightness=-0.08:saturation=0.85,"
                     f"scale={w}:{h},setsar=1[vblur]")
        parts.append(f"[vfg]scale={w}:{h}:force_original_aspect_ratio=decrease:"
                     f"flags=lanczos,setsar=1[vfit]")
        parts.append("[vblur][vfit]overlay=(W-w)/2:(H-h)/2[vframe]")
    if ass_path:
        ass = f"ass='{escape_ffmpeg_path(ass_path)}'"
        if fonts_dir:
            ass += f":fontsdir='{escape_ffmpeg_path(fonts_dir)}'"
        parts.append(f"[vframe]{ass}[vout]")
    else:
        parts.append("[vframe]null[vout]")

    if not has_audio:
        parts.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{duration:.3f}[aout]")
        notes.append("Sumber tidak punya suara, jadi klip diberi trek hening.")
        return ";".join(parts), notes

    vocal = []
    if denoise:
        if "afftdn" in ffmpeg_filters():
            vocal.append("afftdn=nf=-25")
        else:
            notes.append("Peredam bising (afftdn) tidak ada di ffmpeg ini, "
                         "jadi klip dibuat tanpa denoise.")
    vocal += ["aresample=48000", "dynaudnorm=f=150:g=15:p=0.9:m=10.0"]
    parts.append("[acut]" + ",".join(vocal) + "[vox]")
    if music:
        fade_out = max(0.0, duration - 1.0)
        parts.append("[vox]asplit=2[voxmain][voxsc]")
        parts.append(f"[1:a]aresample=48000,atrim=0:{duration:.3f},"
                     f"asetpts=PTS-STARTPTS,volume=0.35,"
                     f"afade=t=in:st=0:d=0.8,afade=t=out:st={fade_out:.3f}:d=1.0[mus]")
        parts.append("[mus][voxsc]sidechaincompress=threshold=0.03:ratio=8:"
                     "attack=20:release=300[ducked]")
        parts.append("[voxmain][ducked]amix=inputs=2:duration=first:"
                     "dropout_transition=0:normalize=0,alimiter=limit=0.95[aout]")
    else:
        parts.append("[vox]alimiter=limit=0.95[aout]")
    return ";".join(parts), notes


def run_ffmpeg_progress(command, expected_s, on_progress) -> tuple[int, str]:
    """Jalankan ffmpeg, laporkan kemajuan NYATA dari -progress."""
    process = subprocess.Popen(command, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True)
    stderr_lines = []

    def drain():
        for line in process.stderr:
            stderr_lines.append(line.rstrip())
            del stderr_lines[:-60]

    thread = threading.Thread(target=drain, daemon=True)
    thread.start()
    last_report = 0.0
    best_s = 0.0
    current = {}
    for line in process.stdout:
        if "=" in line:
            key, value = line.strip().split("=", 1)
            current[key] = value
        if line.startswith("progress="):
            raw = current.get("out_time_us") or current.get("out_time_ms")
            try:
                out_s = int(raw) / 1_000_000 if raw else 0.0
            except ValueError:
                out_s = 0.0
            # ffmpeg mengirim satu blok tanpa out_time menjelang akhir;
            # persen yang jatuh ke nol di detik terakhir itu bohong.
            best_s = max(best_s, out_s)
            out_s = best_s
            percent = int(max(0, min(99, round(100 * out_s / expected_s)))) \
                if expected_s else -1
            now = time.monotonic()
            if now - last_report >= 1.0 or line.strip() == "progress=end":
                last_report = now
                on_progress(percent if line.strip() != "progress=end" else 100,
                            out_s, current.get("speed", ""))
            current = {}
    process.wait()
    thread.join(timeout=2)
    return process.returncode, "\n".join(stderr_lines[-25:])


# --------------------------------------------------------------------------- #
# Perintah
# --------------------------------------------------------------------------- #

def cmd_discover(args, reporter: Reporter) -> int:
    reporter.running("Mencari hasil TermuxTube",
                     "Melihat Downloads dan folder job TermuxTube.",
                     indeterminate=True)
    roots = args.root or default_roots()
    entries = discover(roots)
    folders = [{k: e[k] for k in ("path", "video", "subtitle", "title",
                                  "has_metadata")} for e in entries]
    message = (f"Ditemukan {len(folders)} video yang punya subtitle."
               if folders else
               "Belum ada video ber-subtitle yang ditemukan. Selesaikan satu "
               "film di TermuxTube dulu, atau taruh video dan .srt-nya dalam "
               "satu folder di Downloads.")
    reporter.emit("discovered", "Mencari hasil TermuxTube", message, 100,
                  {"folders": folders})
    return 0


def cmd_selftest(args, reporter: Reporter) -> int:
    reporter.running("Memeriksa kesiapan", "Mengecek python, ffmpeg, font, dan key.",
                     indeterminate=True)

    def version(command):
        try:
            out = subprocess.run(command, capture_output=True, text=True,
                                 timeout=20).stdout
            return out.splitlines()[0][:120] if out else ""
        except (OSError, subprocess.SubprocessError, IndexError):
            return ""

    filters = ffmpeg_filters()
    font, fonts_dir = font_choice()
    payload = {
        "version": TC_VERSION,
        "python": sys.version.split()[0],
        "ffmpeg": bool(shutil.which("ffmpeg")), "ffmpeg_version": version(["ffmpeg", "-version"]),
        "ffprobe": bool(shutil.which("ffprobe")),
        "libass": "ass" in filters, "afftdn": "afftdn" in filters,
        "thumbnail_filter": "thumbnail" in filters,
        "sidechaincompress": "sidechaincompress" in filters,
        "font": font, "fonts_dir": fonts_dir,
        "montserrat": font == "Montserrat",
        "am": bool(find_am()),
        # Ada/tidaknya saja.  Nilai key tidak pernah keluar dari sini.
        "gemini_key": bool(api_key("gemini")),
        "openrouter_key": bool(api_key("openrouter")),
        "jobs_dir": jobs_root(),
        "presets": sorted(PRESETS), "profiles": sorted(PROFILES),
    }
    missing = [n for n, ok in (("ffmpeg", payload["ffmpeg"]),
                               ("ffprobe", payload["ffprobe"]),
                               ("libass", payload["libass"])) if not ok]
    message = ("Siap. " + ("Key Gemini ada." if payload["gemini_key"] else
                           "Key Gemini belum ada, jadi analisis AI belum bisa jalan.")
               if not missing else
               "Belum siap: " + ", ".join(missing) +
               " tidak ditemukan. Pasang di Termux dengan pkg install ffmpeg.")
    reporter.emit("selftest", "Memeriksa kesiapan", message, 100, payload)
    return 0


def cmd_analyze(args, reporter: Reporter) -> int:
    spec = preset_spec(args.preset, args.x_aspect)
    profile = profile_spec(args.profile)
    reporter.running("Membaca subtitle", "Mencari video dan subtitle-nya.",
                     indeterminate=True)
    source = resolve_source(args.folder, args.video, args.subtitle)
    cues = read_subtitle(source["subtitle"])
    if len(cues) < 3:
        raise TcError("Subtitlenya hampir kosong, jadi tidak ada momen yang "
                      "bisa dipilih. Periksa berkas subtitle-nya.")
    media = probe(source["video"]) if shutil.which("ffprobe") else {"duration": 0}
    duration = media.get("duration") or (cues[-1].end + 1)
    warnings = list(source.get("warnings") or [])
    if source.get("hardsub"):
        warnings.append("Video ini hardsub, jadi subtitle lamanya sudah "
                        "terbakar dan caption klip akan tampil bersamaan "
                        "dengannya. MKV softsub film yang sama lebih bersih.")
    if duration < spec["min_s"]:
        raise TcError(f"Video ini hanya {duration:.0f} detik, sedangkan preset "
                      f"{spec['label']} butuh klip {spec['min_s']}-{spec['max_s']} "
                      "detik. Pilih preset yang lebih pendek, misalnya X atau Reels.")

    fake = bool(args.fake_ai or os.environ.get("TC_FAKE_AI") == "1")
    if fake:
        reporter.running("AI memilih momen",
                         "Mode tes: kandidat deterministik, tanpa memanggil AI.",
                         indeterminate=True)
        raw = fake_candidates(cues, duration, spec, profile, args.max_candidates)
        provider, model = "fake", "deterministik"
    else:
        client = AiClient(args.provider, args.model, reporter=reporter)
        provider, model = client.provider, client.model
        reporter.running("AI memilih momen",
                         f"{len(cues)} cue subtitle dikirim ke "
                         f"{'Gemini' if provider == 'gemini' else 'OpenRouter'} "
                         f"dengan profil {profile['label']}. Menunggu jawaban; "
                         "bagian ini tidak punya persen yang jujur.",
                         indeterminate=True)
        raw = ask_ai(client, cues, duration, spec, profile,
                     args.max_candidates, source["title"])
    reporter.running("Memeriksa kandidat",
                     "Menempelkan waktu ke batas ucapan dan membuang yang rusak.",
                     indeterminate=True)
    candidates = validate_candidates(raw, cues, duration, spec, args.max_candidates)
    if not candidates:
        raise TcError("AI tidak memberi satu pun momen yang lolos pemeriksaan "
                      f"untuk preset {spec['label']} ({spec['min_s']}-"
                      f"{spec['max_s']} detik). Coba preset lain, profil lain, "
                      "atau jalankan lagi; subtitle dan video kamu tidak berubah.")

    state = {"schema_version": 1, "job_id": args.job_id, "preset": args.preset,
             "x_aspect": args.x_aspect, "profile": args.profile,
             "provider": provider, "model": model, "source": source,
             "source_duration_s": duration, "candidates": candidates,
             "warnings": warnings,
             "word_timing": ("karaoke" if any(c.words for c in cues)
                             else "interpolasi per cue"),
             "created_at": datetime.now(timezone.utc).isoformat()}
    folder = job_dir(args.job_id)
    write_json_atomic(os.path.join(folder, "candidates.json"), state)
    write_json_atomic(os.path.join(folder, "source.json"),
                      {"source": source, "source_duration_s": duration,
                       "preset": args.preset, "profile": args.profile})
    payload = fit_payload({"candidates": candidates, "source_title": source["title"],
                           "credit": source["credit"], "preset": args.preset,
                           "profile": args.profile})
    message = f"{len(candidates)} kandidat momen siap dipilih."
    if warnings:
        message += " " + " ".join(warnings)
    reporter.emit("candidates", "AI memilih momen", message, 100, payload)
    return 0


def safe_name(text: str, limit=60) -> str:
    name = re.sub(r"[\x00-\x1f\x7f/\\:*?\"<>|]", " ", str(text or ""))
    name = " ".join(name.split()).strip(" .")
    return (name[:limit].rstrip(" .") or "klip")


def apply_edits(candidate: dict, edit: dict, duration: float, spec: dict) -> dict:
    """Terapkan suntingan manusia; rentang absurd ditolak per klip."""
    cand = dict(candidate)
    cand["edited"] = bool(edit)
    cand["outside_preset"] = False
    cand["word_fixes"] = {}
    cand["thumbnail_s"] = None
    if not edit:
        return cand
    if edit.get("title"):
        cand["title"] = _clean_text(edit["title"], 120) or cand["title"]
    if edit.get("closing_question"):
        cand["closing_question"] = _clean_text(edit["closing_question"], 160)
    if isinstance(edit.get("word_fixes"), dict):
        cand["word_fixes"] = {str(k): str(v) for k, v in edit["word_fixes"].items()
                              if str(k).strip() and str(v).strip()}
    if edit.get("thumbnail_s") is not None:
        try:
            cand["thumbnail_s"] = float(edit["thumbnail_s"])
        except (TypeError, ValueError):
            cand["thumbnail_s"] = None
    try:
        start = float(edit["start_s"]) if edit.get("start_s") is not None else cand["start_s"]
        end = float(edit["end_s"]) if edit.get("end_s") is not None else cand["end_s"]
    except (TypeError, ValueError) as exc:
        raise TcError("Waktu suntingan tidak terbaca sebagai angka. "
                      "Perbaiki awal dan akhirnya, lalu render lagi klip ini.") from exc
    if end <= start:
        raise TcError("Akhir klip harus sesudah awalnya. Perbaiki rentangnya, "
                      "lalu render lagi klip ini.")
    if start < 0 or end > duration + 0.5:
        raise TcError(f"Rentang klip keluar dari durasi sumber (0-{duration:.0f} "
                      "detik). Geser kembali ke dalam videonya.")
    end = min(end, duration)
    if end - start < 5 or end - start > 180:
        raise TcError(f"Durasi klip {end - start:.0f} detik itu di luar akal "
                      "untuk klip pendek (5-180 detik). Perbaiki rentangnya; "
                      "klip lain di antrean tetap dikerjakan.")
    cand["start_s"], cand["end_s"] = round(start, 3), round(end, 3)
    cand["duration_s"] = round(end - start, 3)
    # Geseran manusia boleh keluar dari rentang preset; itu keputusannya.
    cand["outside_preset"] = not (spec["min_s"] <= end - start <= spec["max_s"])
    return cand


def clip_signature(cand, spec, args, style, profile_name, credit) -> str:
    data = {"cand": {k: cand.get(k) for k in
                     ("id", "start_s", "end_s", "title", "closing_question",
                      "word_fixes", "thumbnail_s", "keywords")},
            "preset": spec["name"], "size": [spec["width"], spec["height"]],
            "frame": args.frame, "style": style, "profile": profile_name,
            "watermark": args.watermark, "credit": credit,
            "music": args.music, "denoise": args.denoise,
            "version": TC_VERSION}
    return hashlib.sha256(json.dumps(data, sort_keys=True,
                                     ensure_ascii=False).encode()).hexdigest()[:16]


def make_thumbnail(clip_path, thumb_path, *, time_map=None, thumbnail_s=None,
                   duration=0.0) -> str:
    """Sampul JPG dari klip jadinya, jadi rasio dan judulnya sudah benar."""
    if thumbnail_s is not None and time_map is not None:
        at = max(0.0, min(time_map(thumbnail_s), max(0.0, duration - 0.2)))
        command = ["ffmpeg", "-y", "-v", "error", "-ss", f"{at:.3f}",
                   "-i", clip_path, "-frames:v", "1", "-q:v", "3", thumb_path]
    elif "thumbnail" in ffmpeg_filters():
        # thumbnail memilih bingkai paling representatif, bukan yang hitam.
        command = ["ffmpeg", "-y", "-v", "error", "-i", clip_path,
                   "-vf", "thumbnail=n=240", "-frames:v", "1", "-q:v", "3",
                   thumb_path]
    else:
        at = max(0.2, duration / 3)
        command = ["ffmpeg", "-y", "-v", "error", "-ss", f"{at:.3f}",
                   "-i", clip_path, "-frames:v", "1", "-q:v", "3", thumb_path]
    result = subprocess.run(command, capture_output=True, text=True, timeout=300)
    if result.returncode != 0 or not os.path.isfile(thumb_path) \
            or os.path.getsize(thumb_path) == 0:
        # Cadangan terakhir: sepertiga klip, hampir selalu di tengah ucapan.
        subprocess.run(["ffmpeg", "-y", "-v", "error",
                        "-ss", f"{max(0.2, duration / 3):.3f}", "-i", clip_path,
                        "-frames:v", "1", "-q:v", "3", thumb_path],
                       capture_output=True, timeout=120)
    return thumb_path if os.path.isfile(thumb_path) and os.path.getsize(thumb_path) else ""


def write_clip_metadata(base_path, cand, source, spec, profile_name, media,
                        clip_path, thumb_path, credit) -> tuple[str, str]:
    """metadata.json per klip (kontrak TerUpload) + .txt siap salin."""
    hashtags = cand.get("hashtags") or []
    description_bits = [cand.get("hook") or cand["title"]]
    if cand.get("closing_question"):
        description_bits.append(cand["closing_question"])
    # Kredit tidak pernah jadi korban pemotongan: ia ditempelkan utuh.
    credit_block = credit if credit else source["credit"]
    if source.get("url") and source["url"] not in credit_block:
        credit_block += f"\n{source['url']}"
    description_bits.append(credit_block)
    if hashtags:
        description_bits.append(" ".join(f"#{t}" for t in hashtags))
    metadata = {
        "schema_version": 1, "app": "TerClipper", "title": cand["title"],
        "description": "\n\n".join(b for b in description_bits if b),
        "hashtags": hashtags, "profile": profile_name, "preset": spec["name"],
        "duration_s": round(media["duration"], 3), "width": media["width"],
        "height": media["height"],
        "source": {"title": source["title"], "url": source.get("url", ""),
                   "credit": credit_block, "video": source["video"]},
        "candidate": {"id": cand["id"], "start_s": cand["start_s"],
                      "end_s": cand["end_s"], "hook": cand.get("hook", ""),
                      "closing_question": cand.get("closing_question", ""),
                      "score": cand.get("score", 0)},
        "clip_path": clip_path, "thumbnail_path": thumb_path,
        "created_at": datetime.now(timezone.utc).isoformat(),
        # Tambahan, bukan pengganti: keputusan manusia yang keluar preset
        # tetap terlihat oleh aplikasi berikutnya.
        "edited": bool(cand.get("edited")),
        "outside_preset_range": bool(cand.get("outside_preset")),
    }
    metadata_path = base_path + ".metadata.json"
    write_json_atomic(metadata_path, metadata)
    txt_path = base_path + ".txt"
    with open(txt_path, "w", encoding="utf-8") as f:
        f.write(cand["title"] + "\n\n" + metadata["description"] + "\n\n"
                f"Sumber: {source['title']}\n"
                + (f"URL asli: {source['url']}\n" if source.get("url") else "")
                + f"Rentang di video asli: {cand['start_s']:.1f}-{cand['end_s']:.1f} detik\n"
                + "Unggah tetap kamu yang menekan tombolnya; kredit sumber "
                  "di atas jangan dihapus.\n")
    return metadata_path, txt_path


def cmd_render(args, reporter: Reporter) -> int:
    folder = job_dir(args.job_id)
    state = read_json(os.path.join(folder, "candidates.json"))
    if not state:
        raise TcError("Hasil analisis untuk job ini belum ada, jadi belum ada "
                      "kandidat untuk dirender. Jalankan analisisnya dulu.")
    source = state["source"]
    duration = float(state.get("source_duration_s") or 0) or probe(source["video"])["duration"]
    profile_name = args.profile or state.get("profile") or "film"
    profile = profile_spec(profile_name)
    preset_name = args.preset or state.get("preset") or "tiktok"
    spec = preset_spec(preset_name, args.x_aspect or state.get("x_aspect") or "16:9")
    style = args.caption_style or profile["caption_style"]
    if style not in CAPTION_STYLES:
        raise TcError("Gaya caption tidak dikenal. Pilih sorot, tenang, atau besar.")
    if args.music and not os.path.isfile(args.music):
        raise TcError(f"Berkas musik tidak ditemukan: {args.music}. Pilih lagi "
                      "musik milikmu, atau kosongkan untuk tanpa musik.")
    if not shutil.which("ffmpeg"):
        raise TcError("ffmpeg tidak ada di Termux. Pasang dengan pkg install "
                      "ffmpeg, lalu coba lagi.")

    try:
        edits = json.loads(args.edits_json) if args.edits_json else {}
    except ValueError as exc:
        raise TcError(f"Suntingan (--edits-json) bukan JSON yang utuh: {exc}") from exc
    if not isinstance(edits, dict):
        edits = {}
    wanted = []
    for piece in str(args.candidates or "").split(","):
        piece = piece.strip()
        if piece:
            try:
                wanted.append(int(piece))
            except ValueError:
                raise TcError(f"Nomor kandidat '{piece}' tidak terbaca.")
    by_id = {c["id"]: c for c in state.get("candidates", [])}
    if not wanted:
        raise TcError("Belum ada kandidat yang dipilih untuk dirender.")
    missing = [i for i in wanted if i not in by_id]
    if missing:
        raise TcError(f"Kandidat {missing} tidak ada di hasil analisis job ini. "
                      "Buka lagi daftar kandidatnya.")

    reporter.running("Membaca subtitle", "Menyiapkan antrean render.",
                     indeterminate=True, clip_total=len(wanted), clip_index=0)
    cues = read_subtitle(source["subtitle"])
    media_source = probe(source["video"])
    output_dir = os.path.expanduser(args.output_dir or DEFAULT_OUTPUT_DIR)
    try:
        os.makedirs(output_dir, exist_ok=True)
    except OSError as exc:
        raise TcError(f"Folder hasil tidak bisa dibuat ({output_dir}): {exc}. "
                      "Di Termux, jalankan termux-setup-storage dulu.") from exc
    render_state_path = os.path.join(folder, "render_state.json")
    render_state = read_json(render_state_path) or {"schema_version": 1, "clips": {}}
    render_state.setdefault("clips", {})
    font, fonts_dir = font_choice()
    lo, hi = caption_word_range(profile, style)
    credit_full = args.credit.strip() or source["credit"]
    notes_all = []
    clips, failures = [], []
    total = len(wanted)

    def overall(index, clip_percent):
        return int(round(100 * ((index - 1) + max(0, clip_percent) / 100) / total))

    for index, candidate_id in enumerate(wanted, 1):
        raw_cand = by_id[candidate_id]
        try:
            cand = apply_edits(raw_cand, edits.get(str(candidate_id)) or {},
                               duration, spec)
        except TcError as exc:
            failures.append({"candidate_id": candidate_id,
                             "title": raw_cand.get("title", ""), "error": str(exc)})
            reporter.running("Merender klip", f"Klip {index} dari {total} dilewati: {exc}",
                             indeterminate=False, clip_index=index, clip_total=total,
                             clip_percent=0, overall_percent=overall(index, 100),
                             candidate_id=candidate_id)
            continue
        signature = clip_signature(cand, spec, args, style, profile_name, credit_full)
        base_name = (f"{safe_name(source['title'], 40)} - klip {candidate_id:02d} - "
                     f"{safe_name(cand['title'], 50)}")
        base_path = os.path.join(output_dir, base_name)
        clip_path = base_path + ".mp4"
        done_entry = render_state["clips"].get(signature)
        if done_entry and not args.force and os.path.isfile(done_entry.get("path", "")):
            try:
                check = probe(done_entry["path"])
                valid = check["duration"] > 1 and check["width"] > 0
            except TcError:
                valid = False
            if valid:
                entry = dict(done_entry, skipped=True)
                clips.append(entry)
                reporter.running("Merender klip",
                                 f"Klip {index} dari {total} sudah selesai "
                                 "sebelumnya dan berkasnya masih valid, jadi dilewati.",
                                 indeterminate=False, clip_index=index, clip_total=total,
                                 clip_percent=100, overall_percent=overall(index, 100),
                                 candidate_id=candidate_id)
                continue
        try:
            reporter.running("Membuang jeda mati",
                             f"Klip {index} dari {total}: {cand['title']}",
                             indeterminate=False, clip_index=index, clip_total=total,
                             clip_percent=0, overall_percent=overall(index, 0),
                             candidate_id=candidate_id)
            segments = speaking_segments(cues, cand["start_s"], cand["end_s"])
            time_map = TimeMap(segments)
            if time_map.duration < 3:
                raise TcError("Sesudah jeda mati dibuang, klip ini hampir tidak "
                              "menyisakan ucapan. Pilih rentang yang ada dialognya.")
            captions = build_captions(cues, cand["start_s"], cand["end_s"], time_map,
                                      lo, hi, cand.get("word_fixes"))
            ass_path = os.path.join(folder, f"clip{candidate_id:02d}.ass")
            os.makedirs(folder, exist_ok=True)
            with open(ass_path, "w", encoding="utf-8") as f:
                f.write(build_ass(spec, style, captions, title=cand["title"],
                                  credit_short=short_credit(source, args.credit),
                                  watermark=args.watermark,
                                  closing_question=cand.get("closing_question", ""),
                                  duration=time_map.duration,
                                  keywords=cand.get("keywords", []), font=font))
            graph, notes = build_filtergraph(
                spec, segments, frame=args.frame, ass_path=ass_path,
                fonts_dir=fonts_dir, has_audio=media_source["has_audio"],
                music=bool(args.music and media_source["has_audio"]),
                denoise=bool(args.denoise), duration=time_map.duration)
            notes_all += [n for n in notes if n not in notes_all]
            tmp_path = os.path.join(folder, f"clip{candidate_id:02d}.tmp.mp4")
            command = ["ffmpeg", "-y", "-v", "error", "-i", source["video"]]
            if args.music and media_source["has_audio"]:
                command += ["-stream_loop", "-1", "-i", args.music]
            command += ["-filter_complex", graph, "-map", "[vout]", "-map", "[aout]",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
                        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
                        "-movflags", "+faststart", "-progress", "pipe:1",
                        "-nostats", tmp_path]

            def on_progress(percent, out_s, speed, index=index, cand=cand):
                reporter.running(
                    "Merender klip",
                    f"Klip {index} dari {total}: {cand['title']} "
                    f"({out_s:.0f} dari {time_map.duration:.0f} detik"
                    + (f", {speed}" if speed else "") + ")",
                    indeterminate=False, clip_index=index, clip_total=total,
                    clip_percent=percent, overall_percent=overall(index, percent),
                    candidate_id=cand["id"])

            reporter.running("Merender klip",
                             f"Klip {index} dari {total}: {cand['title']}. "
                             f"Jeda mati {cand['duration_s'] - time_map.duration:.1f} "
                             f"detik dibuang, sisa {time_map.duration:.0f} detik.",
                             indeterminate=False, clip_index=index, clip_total=total,
                             clip_percent=0, overall_percent=overall(index, 0),
                             candidate_id=candidate_id)
            code, tail = run_ffmpeg_progress(command, time_map.duration, on_progress)
            if code != 0 or not os.path.isfile(tmp_path):
                raise TcError("ffmpeg gagal merender klip ini. "
                              + (" ".join(tail.split())[-300:] if tail else
                                 "Tidak ada pesan dari ffmpeg."))
            shutil.move(tmp_path, clip_path)
            media = probe(clip_path)

            reporter.running("Membuat sampul", f"Klip {index} dari {total}.",
                             indeterminate=False, clip_index=index, clip_total=total,
                             clip_percent=100, overall_percent=overall(index, 100),
                             candidate_id=candidate_id)
            thumb_path = make_thumbnail(clip_path, base_path + ".jpg",
                                        time_map=time_map,
                                        thumbnail_s=cand.get("thumbnail_s"),
                                        duration=media["duration"])
            reporter.running("Menulis metadata", f"Klip {index} dari {total}.",
                             indeterminate=False, clip_index=index, clip_total=total,
                             clip_percent=100, overall_percent=overall(index, 100),
                             candidate_id=candidate_id)
            metadata_path, _txt = write_clip_metadata(
                base_path, cand, source, spec, profile_name, media, clip_path,
                thumb_path, credit_full)
            entry = {"candidate_id": candidate_id, "path": clip_path,
                     "title": cand["title"], "duration_s": round(media["duration"], 3),
                     "width": media["width"], "height": media["height"],
                     "thumbnail": thumb_path, "metadata": metadata_path,
                     "profile": profile_name, "preset": spec["name"],
                     "skipped": False}
            clips.append(entry)
            render_state["clips"][signature] = entry
            render_state["updated_at"] = datetime.now(timezone.utc).isoformat()
            write_json_atomic(render_state_path, render_state)
        except Exception as exc:                       # satu klip gagal != antrean gagal
            if not isinstance(exc, TcError):
                traceback.print_exc(file=sys.stderr)
            failures.append({"candidate_id": candidate_id,
                             "title": cand.get("title", ""),
                             "error": str(exc) if isinstance(exc, TcError) else
                             f"Kesalahan tak terduga ({type(exc).__name__}): {exc}"})
            reporter.running("Merender klip",
                             f"Klip {index} dari {total} gagal, antrean lanjut.",
                             indeterminate=False, clip_index=index, clip_total=total,
                             clip_percent=0, overall_percent=overall(index, 100),
                             candidate_id=candidate_id)

    # clips.json digabung, bukan ditimpa buta: render kedua tidak boleh
    # menghilangkan catatan klip yang masih ada di folder yang sama.
    clips_json = os.path.join(output_dir, "clips.json")
    existing = read_json(clips_json).get("clips") or []
    merged = {c.get("path"): c for c in existing if isinstance(c, dict)}
    for entry in clips:
        merged[entry["path"]] = entry
    write_json_atomic(clips_json, {"schema_version": 1, "app": "TerClipper",
                                   "clips": list(merged.values()),
                                   "failures": failures, "output_dir": output_dir})
    message = (f"{len(clips)} klip berhasil"
               + (f", {len(failures)} gagal" if failures else "")
               + f". Hasilnya di {output_dir}.")
    if notes_all:
        message += " " + " ".join(notes_all)
    if failures:
        message += " Sebab kegagalannya ikut dikirim per klip."
    reporter.emit("done", "Selesai", message, 100,
                  {"clips": clips, "failures": failures, "output_dir": output_dir})
    return 0 if clips or not failures else 1


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="TerClipper: klip pendek dari video ber-subtitle.")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("discover")
    p.add_argument("--job-id", default="")
    p.add_argument("--root", action="append", default=[])

    p = sub.add_parser("analyze")
    p.add_argument("--job-id", default="")
    p.add_argument("--folder", default="")
    p.add_argument("--video", default="")
    p.add_argument("--subtitle", default="")
    p.add_argument("--preset", default="tiktok")
    p.add_argument("--x-aspect", default="16:9")
    p.add_argument("--profile", default="film")
    p.add_argument("--provider", default="gemini")
    p.add_argument("--model", default="")
    p.add_argument("--max-candidates", type=int, default=8)
    p.add_argument("--fake-ai", action="store_true",
                   help="Hanya untuk tes; tidak ada di UI")

    p = sub.add_parser("render")
    p.add_argument("--job-id", default="")
    p.add_argument("--candidates", default="")
    p.add_argument("--preset", default="")
    p.add_argument("--x-aspect", default="")
    p.add_argument("--profile", default="")
    p.add_argument("--frame", default="blur", choices=("blur", "crop"))
    p.add_argument("--caption-style", default="")
    p.add_argument("--watermark", default="")
    p.add_argument("--credit", default="")
    p.add_argument("--music", default="")
    p.add_argument("--denoise", type=int, default=0)
    p.add_argument("--edits-json", default="")
    p.add_argument("--force", action="store_true")
    p.add_argument("--output-dir", default=DEFAULT_OUTPUT_DIR)

    p = sub.add_parser("selftest")
    p.add_argument("--job-id", default="")
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    reporter = Reporter(args.job_id)
    stages = {"discover": "Mencari hasil TermuxTube", "analyze": "AI memilih momen",
              "render": "Merender klip", "selftest": "Memeriksa kesiapan"}
    try:
        return {"discover": cmd_discover, "analyze": cmd_analyze,
                "render": cmd_render, "selftest": cmd_selftest}[args.command](
                    args, reporter)
    except TcError as exc:
        reporter.emit("error", stages.get(args.command, "TerClipper"), str(exc), -1,
                      {"phase": stages.get(args.command, ""), "error": str(exc),
                       "indeterminate": False})
        return 1
    except KeyboardInterrupt:
        reporter.emit("error", stages.get(args.command, "TerClipper"),
                      "Pekerjaan dihentikan. Klip yang sudah selesai tetap ada "
                      "dan akan dilewati kalau render diulang.", -1, {})
        return 130
    except Exception as exc:                            # aplikasi tidak boleh menggantung
        traceback.print_exc(file=sys.stderr)
        reporter.emit("error", stages.get(args.command, "TerClipper"),
                      f"TerClipper berhenti karena kesalahan tak terduga "
                      f"({type(exc).__name__}: {exc}). Video dan subtitle kamu "
                      "tidak diubah. Coba lagi; kalau berulang, jalankan "
                      "Pemeriksaan kesiapan dan kirim hasilnya.", -1,
                      {"phase": stages.get(args.command, ""), "error": str(exc),
                       "indeterminate": False})
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
