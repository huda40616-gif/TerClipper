#!/usr/bin/env python3
"""Modul bersama keluarga Ter: penyedia AI dan kabar langsung ke TerIntegrasi.

Satu berkas, dengan sengaja.  TermuxTube dan TerClipper masing-masing membawa
salinan yang sama persis di assets-nya dan menyebarkannya ke
``~/.ter-family/ter_ai.py``; dua berkas terpisah hanya membuka peluang satu
terdeploy dan satunya tidak.  Kontrak lengkapnya ada di
``KONTRAK-KABAR-DAN-AI.md``; berkas ini adalah pelaksanaannya, bukan tempat
kontraknya ditafsir ulang.

Yang tinggal hanya di sini, dan tidak boleh ditulis ulang di aplikasi mana
pun: nama model bawaan Gemini dan OpenRouter, alamat API keduanya, nama
variabel key, pembacaan ``~/.ter-family/ai-providers.json``, dan bentuk
broadcast ``id.ulil.terintegrasi.FAMILY_EVENT``.

Aturan yang tidak ditawar:

* **Konfigurasi bersama adalah sumber kebenaran.**  Penyedia aktif dan
  modelnya datang dari ``ai-providers.json`` yang ditulis sakelar
  TerIntegrasi.  Aplikasi tidak mengirim pilihan lokalnya ke sini, karena
  API-nya memang tidak punya pintu untuk itu; pilihan lokal yang diam-diam
  menimpa sakelar adalah kerusakan yang modul ini lahir untuk menutupnya.
* **Satu key per penyedia, tanpa rotasi, tanpa pindah diam-diam.**  Error
  permanen berhenti seketika.  429 menghormati ``Retry-After`` sebagai batas
  bawah; bila limit tetap kena, errornya menyebut pilihan ulil (tunggu, atau
  pindah penyedia lewat sakelar TerIntegrasi) dan berhenti di sana.
* **Key tidak pernah keluar.**  Key dibaca dari lingkungan Termux atau
  ``~/.bashrc`` yang diparse (tidak dieksekusi), tinggal di header HTTP, dan
  tidak muncul di URL, pesan error, log, ``repr``, atau nilai kembalian apa
  pun.  Detail error dari server dibersihkan dari key sebelum dipakai,
  karena server yang menggemakan key bukan alasan untuk meneruskannya.
* **Kabar tidak pernah menjatuhkan pekerjaan.**  Pengirim kabar keluarga
  diam bila ``termux-am`` tidak ada dan menelan semua kegagalannya sendiri.

Hanya pustaka bawaan Python.  Transport HTTP bisa disuntikkan, jadi tes tidak
butuh jaringan dan tidak butuh key sungguhan.
"""

from __future__ import annotations

import base64
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Callable

# Penanda versi modul.  Deploy membandingkan angka ini dengan yang sudah ada
# di ~/.ter-family/ dan menolak menimpa yang lebih baru; naikkannya wajib
# setiap kali isi modul berubah, kalau tidak deploy akan mengira salinan lama
# dan baru sama saja.
TER_AI_VERSION = "1.0.0"

PROVIDERS = ("gemini", "openrouter")
PROVIDER_NAMES = {"gemini": "Gemini", "openrouter": "OpenRouter"}
API_KEY_ENV = {"gemini": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
               "openrouter": ("OPENROUTER_API_KEY",)}
# Satu-satunya tempat nama model bawaan hidup.  Nilainya persis yang dipakai
# translate_ai.py dan tc_main.py sebelum modul ini ada, jadi berpindah ke
# modul bersama tidak mengubah model yang bekerja.
DEFAULT_MODELS = {"gemini": "gemini-3.5-flash-lite",
                  "openrouter": "openrouter/auto"}
DEFAULT_FALLBACK_MODELS = {"gemini": "gemini-3.5-flash"}
GEMINI_URL = "https://generativelanguage.googleapis.com"
OPENROUTER_URL = "https://openrouter.ai/api/v1"

CONFIG_SCHEMA_VERSION = 1

# Kabar keluarga.  Action dan paketnya tetap, payload-nya berversi.
FAMILY_ACTION = "id.ulil.terintegrasi.FAMILY_EVENT"
FAMILY_PACKAGE = "id.ulil.terintegrasi"
FAMILY_PAYLOAD_VERSION = 1
FAMILY_APPS = ("termuxtube", "terclipper", "terupload")
FAMILY_STATES = ("running", "done", "failed", "info")
# Jenis pekerjaan yang dikenal penerima.  Yang tidak dikenal tetap dicatat,
# tapi tidak pernah ikut menghitung persen keberhasilan.
FAMILY_JOB_KINDS = ("main", "analysis", "render", "upload", "metadata",
                    "move", "result", "selftest", "discover")
FAMILY_COUNTED_KINDS = ("main", "analysis", "render", "upload")
TERMUX_AM = "/data/data/com.termux/files/usr/bin/am"
# Payload kabar memang kecil: ia kabar, bukan daftar kandidat.  Batas ini
# jauh di bawah batas baris perintah am, dan pengirim memotong pesannya
# supaya kabar selesai tidak pernah gagal utuh gara-gara kepanjangan.
FAMILY_MAX_BYTES = 6000
FAMILY_MAX_MESSAGE = 400
FAMILY_MAX_TITLE = 160
FAMILY_MAX_OUTPUTS = 12
FAMILY_MAX_PATH = 500


def _log(message: str) -> None:
    print(f"[ter_ai] {message}", file=sys.stderr, flush=True)


# --------------------------------------------------------------------------- #
# Error: jenisnya menentukan apa yang boleh dilakukan sesudahnya
# --------------------------------------------------------------------------- #

class AiError(RuntimeError):
    """Kegagalan AI yang pesannya layak dibaca ulil apa adanya."""


class PermanentError(AiError):
    """400/401/403/404 dan key yang belum ada.  Mengulang tidak menolong."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


class RateLimitError(AiError):
    """429.  ``retry_after`` dari server bila ada, dalam detik."""

    def __init__(self, message: str, retry_after: float | None = None):
        super().__init__(message)
        self.status = 429
        self.retry_after = retry_after


class RateLimitExhausted(RateLimitError):
    """Limit tetap kena sesudah menunggu.  Pilihan lanjutannya milik ulil."""


class TransientError(AiError):
    """5xx atau jaringan putus.  Layak diulang terbatas."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


class ModelOutputError(AiError):
    """Keluaran model tidak bisa dipakai."""


class EmptyOutputError(ModelOutputError):
    """Model tidak memberi hasil sama sekali, termasuk yang diblokir."""


class TruncatedOutputError(ModelOutputError):
    """Keluaran terpotong batas token.  Hanya ini yang boleh memecah batch."""


# --------------------------------------------------------------------------- #
# Konfigurasi bersama: ~/.ter-family/ai-providers.json
# --------------------------------------------------------------------------- #

def family_dir(root: str | None = None) -> str:
    return os.path.join(root or os.path.expanduser("~"), ".ter-family")


def config_path(root: str | None = None) -> str:
    return os.path.join(family_dir(root), "ai-providers.json")


def load_config(root: str | None = None, path: str | None = None) -> dict:
    """Isi mentah konfigurasi bersama; ``{}`` bila belum ada atau rusak.

    Berkas yang rusak tidak menggagalkan pekerjaan: ia diperlakukan seperti
    belum ada pilihan, dan ``resolve_provider`` mengaku begitu lewat
    ``config_exists`` dan ``source``.  Kolom yang tidak dikenal tidak
    dibuang di sini, karena penulis berikutnya harus mempertahankannya.
    """
    target = path or config_path(root)
    try:
        with open(target, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _clean_model(value) -> str:
    """Nama model yang masuk akal, atau kosong.  Spasi berarti bukan model."""
    if not isinstance(value, str):
        return ""
    name = value.strip()
    if not name or len(name) > 200 or any(c.isspace() for c in name):
        return ""
    return name


@dataclass(frozen=True)
class Resolved:
    """Penyedia dan model yang benar-benar akan dipakai pekerjaan berikutnya.

    Tidak ada key di sini, dengan sengaja: objek ini aman ditampilkan di
    layar, dicatat di log, dan dikirim lewat broadcast.
    """

    provider: str
    model: str
    fallback_model: str | None = None
    config_exists: bool = False
    config_path: str = ""
    source: str = "bawaan"          # "konfigurasi" atau "bawaan"
    enabled: dict = field(default_factory=dict)
    models: dict = field(default_factory=dict)

    @property
    def provider_name(self) -> str:
        return PROVIDER_NAMES[self.provider]

    def as_dict(self) -> dict:
        return {"provider": self.provider,
                "provider_name": self.provider_name,
                "model": self.model,
                "fallback_model": self.fallback_model or "",
                "config_exists": self.config_exists,
                "config_path": self.config_path,
                "source": self.source,
                "enabled": dict(self.enabled),
                "models": dict(self.models),
                "module_version": TER_AI_VERSION}


def resolve_provider(config: dict | None = None, root: str | None = None,
                     path: str | None = None) -> Resolved:
    """Selesaikan penyedia aktif dan modelnya dari konfigurasi bersama.

    Aturan presedensinya, persis seperti kontrak:

    1. ``default`` di konfigurasi bersama menang atas segalanya.  Tidak ada
       argumen di fungsi ini untuk pilihan lokal aplikasi, dan itu memang
       intinya.
    2. Berkas belum ada, rusak, atau ``default``-nya tidak dikenal berarti
       Gemini dengan model bawaan, sama seperti sebelum sakelar ada.
    3. ``models.<penyedia>`` menimpa model bawaan penyedia itu; yang kosong
       atau bukan nama model diabaikan, bukan diteruskan ke server.
    4. Model cadangan hanya untuk Gemini: ``fallback_models.gemini`` bila
       kolomnya ada (teks kosong berarti sengaja tidak ada cadangan), dan
       bila kolomnya belum ada, cadangan bawaan hanya berlaku selama
       modelnya masih model bawaan.  Model pilihan ulil tidak diam-diam
       diganti model lain saat server sedang bermasalah.
    5. Sakelar ``enabled`` bukan pengalihan.  Penyedia utama yang sakelarnya
       mati karena berkas diedit tangan tetap penyedia utama; memindahkan
       pekerjaan ke penyedia lain harus lewat ``default``, yang memang
       pilihan sadar ulil.
    """
    target = path or config_path(root)
    raw = load_config(path=target) if config is None else (config or {})
    exists = os.path.isfile(target) if config is None else bool(raw)
    default = raw.get("default") if raw.get("default") in PROVIDERS else "gemini"
    enabled_raw = raw.get("enabled") if isinstance(raw.get("enabled"), dict) else {}
    enabled = {name: bool(enabled_raw[name])
               if isinstance(enabled_raw.get(name), bool) else name == "gemini"
               for name in PROVIDERS}
    models_raw = raw.get("models") if isinstance(raw.get("models"), dict) else {}
    models = {name: _clean_model(models_raw.get(name)) or DEFAULT_MODELS[name]
              for name in PROVIDERS}
    model = models[default]

    fallback = None
    fb_raw = raw.get("fallback_models")
    if isinstance(fb_raw, dict) and default in fb_raw:
        fallback = _clean_model(fb_raw.get(default)) or None
    elif default == "gemini" and model == DEFAULT_MODELS["gemini"]:
        fallback = DEFAULT_FALLBACK_MODELS["gemini"]
    if fallback == model:
        fallback = None
    return Resolved(provider=default, model=model, fallback_model=fallback,
                    config_exists=exists, config_path=target,
                    source="konfigurasi" if raw.get("default") in PROVIDERS
                           else "bawaan",
                    enabled=enabled, models=models)


# --------------------------------------------------------------------------- #
# Key: dari Termux, tinggal di Termux
# --------------------------------------------------------------------------- #

def _key_from_bashrc(names, path: str | None = None) -> str:
    """Parse ~/.bashrc sebagai teks.  Berkas itu tidak pernah dieksekusi."""
    target = path or os.path.expanduser("~/.bashrc")
    try:
        with open(target, encoding="utf-8", errors="replace") as f:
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
        # Baris terakhir menang seperti shell, termasuk bila ia mengosongkan.
        found[m.group(1)] = value
    for name in names:
        if found.get(name):
            return found[name]
    return ""


def _api_key(provider: str, environ=None, bashrc: str | None = None) -> str:
    names = API_KEY_ENV[provider]
    env = os.environ if environ is None else environ
    for name in names:
        if str(env.get(name, "")).strip():
            return str(env[name]).strip()
    return _key_from_bashrc(names, bashrc)


def key_present(provider: str, environ=None, bashrc: str | None = None) -> bool:
    """Ada atau tidak ada.  Ini satu-satunya hal tentang key yang boleh keluar."""
    if provider not in API_KEY_ENV:
        return False
    return bool(_api_key(provider, environ=environ, bashrc=bashrc))


def _redact(text: str, secret: str) -> str:
    text = str(text or "")
    if secret and len(secret) >= 6:
        text = text.replace(secret, "[key disembunyikan]")
    return text


# --------------------------------------------------------------------------- #
# Transport dan klasifikasi status
# --------------------------------------------------------------------------- #

@dataclass
class HttpResponse:
    status: int
    headers: dict = field(default_factory=dict)
    body: str = ""


Transport = Callable[[str, str, dict, dict, float], HttpResponse]


def urllib_transport(method: str, url: str, headers: dict, payload: dict,
                     timeout: float) -> HttpResponse:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
        method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return HttpResponse(
                response.status,
                {k.lower(): v for k, v in response.headers.items()},
                response.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        return HttpResponse(
            exc.code,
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


def _error_detail(body: str, secret: str = "") -> str:
    detail = ""
    try:
        data = json.loads(body)
        message = (data.get("error") or {}).get("message") or data.get("message")
        if message:
            detail = str(message)[:300]
    except (ValueError, AttributeError):
        pass
    if not detail:
        detail = " ".join((body or "").split())[:300]
    return _redact(detail, secret)


def raise_for_status(response: HttpResponse, provider: str, model: str,
                     secret: str = "") -> None:
    status = response.status
    if 200 <= status < 300:
        return
    detail = _error_detail(response.body, secret)
    suffix = f" Server bilang: {detail}" if detail else ""
    name = PROVIDER_NAMES.get(provider, provider)
    if status == 404:
        raise PermanentError(
            f"Model '{model}' tidak ditemukan di {name} (404). Kemungkinan "
            "besar model itu sudah pensiun atau namanya salah. Ganti nama "
            "modelnya di konfigurasi bersama lewat TerIntegrasi atau "
            "Pengaturan aplikasi, lalu jalankan lagi; pekerjaan yang sudah "
            f"selesai tersimpan di checkpoint dan tidak diulang.{suffix}",
            status)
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
        raise RateLimitError(
            f"{name} membatasi laju permintaan (429).{suffix}",
            parse_retry_after(response.headers.get("retry-after")))
    if status >= 500:
        raise TransientError(f"{name} sedang bermasalah ({status}).{suffix}",
                             status)
    raise PermanentError(f"{name} menolak permintaan ({status}).{suffix}",
                         status)


def parse_model_json(text: str):
    """JSON dari keluaran model: dict, atau list bila model memberi daftar.

    Pagar markdown dibuang, teks pengantar di sekeliling JSON ditoleransi,
    tapi isinya tidak diperbaiki diam-diam.  Bentuk akhirnya tetap urusan
    aplikasi: TermuxTube menolak yang bukan objek, TerClipper membungkus
    daftar jadi kandidat.  Yang rusak melempar ``ModelOutputError``.
    """
    cleaned = (text or "").strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[-1] if "\n" in cleaned else ""
        cleaned = cleaned.rsplit("```", 1)[0].strip()
    if cleaned.startswith("["):
        start, end = cleaned.find("["), cleaned.rfind("]")
        if start != -1 and end > start:
            try:
                return json.loads(cleaned[start:end + 1])
            except ValueError:
                pass
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end <= start:
        raise ModelOutputError("Model tidak mengembalikan JSON.")
    try:
        return json.loads(cleaned[start:end + 1])
    except ValueError as exc:
        raise ModelOutputError(f"JSON dari model rusak: {exc}") from exc


# --------------------------------------------------------------------------- #
# Klien AI
# --------------------------------------------------------------------------- #

class AiClient:
    """Satu panggilan JSON, dengan kebijakan ulang menurut jenis errornya.

    Parameter yang berbeda antar-aplikasi memang parameter, bukan salinan
    kode: TermuxTube memakai suhu 0,3, empat kali menunggu 429, dan model
    cadangan Gemini untuk gangguan server; TerClipper memakai suhu 0,4, dua
    kali percobaan ulang, dan menyerah lebih awal bila server meminta
    menunggu lebih dari lima menit.  Keduanya tinggal menyebut angkanya.
    """

    def __init__(self, resolved: Resolved | None = None, *,
                 app_name: str = "Keluarga Ter",
                 temperature: float = 0.3,
                 timeout: float = 180.0,
                 transport: Transport | None = None,
                 sleep: Callable[[float], None] = time.sleep,
                 use_fallback: bool = False,
                 max_rate_retries: int = 4,
                 max_server_retries: int = 2,
                 max_rate_wait: float | None = None,
                 rate_backoff_cap: float = 240.0,
                 max_output_tokens: int = 16384,
                 on_wait=None,
                 log=None,
                 environ=None,
                 bashrc: str | None = None,
                 root: str | None = None):
        self.resolved = resolved or resolve_provider(root=root)
        self.provider = self.resolved.provider
        self.model = self.resolved.model
        self.fallback_model = (self.resolved.fallback_model
                               if use_fallback else None)
        self.app_name = app_name
        self.temperature = temperature
        self.timeout = timeout
        self.transport = transport or urllib_transport
        self.sleep = sleep
        self.max_rate_retries = max_rate_retries
        self.max_server_retries = max_server_retries
        self.max_rate_wait = max_rate_wait
        self.rate_backoff_cap = rate_backoff_cap
        self.max_output_tokens = max_output_tokens
        self.on_wait = on_wait
        self.log = log or _log
        self._environ = environ
        self.active_model = self.model
        self.calls = 0
        self._key = _api_key(self.provider, environ=environ, bashrc=bashrc)
        if not self._key:
            names = " atau ".join(API_KEY_ENV[self.provider])
            other = PROVIDER_NAMES["openrouter" if self.provider == "gemini"
                                   else "gemini"]
            raise PermanentError(
                f"API key {self.resolved.provider_name} belum ada di Termux "
                f"({names}), jadi AI belum bisa dipanggil. Simpan key-nya "
                f"lewat Pengaturan aplikasi, atau pindah ke {other} lewat "
                "sakelar penyedia AI di TerIntegrasi kalau key itu yang kamu "
                "punya. Key tidak perlu ditempel ke chat atau ke skrip.")

    def __repr__(self) -> str:
        # Key tidak ikut, bahkan tidak sebagian.
        return (f"AiClient(provider={self.provider!r}, model={self.model!r}, "
                f"calls={self.calls})")

    # -- satu panggilan HTTP ------------------------------------------------ #

    def _request(self, model: str, system: str, user: str) -> str:
        self.calls += 1
        env = os.environ if self._environ is None else self._environ
        if self.provider == "gemini":
            # *_BASE_URL hanya untuk tes lokal dan proksi; aplikasi tidak
            # menyetelnya, dan key tetap tidak pernah masuk URL.
            base = str(env.get("GEMINI_BASE_URL", GEMINI_URL)).rstrip("/")
            url = (f"{base}/v1beta/models/"
                   f"{urllib.parse.quote(model, safe='')}:generateContent")
            headers = {"x-goog-api-key": self._key}
            payload = {
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": user}]}],
                "generationConfig": {
                    "temperature": self.temperature,
                    "responseMimeType": "application/json",
                    "maxOutputTokens": self.max_output_tokens,
                },
            }
        else:
            base = str(env.get("OPENROUTER_BASE_URL", OPENROUTER_URL)).rstrip("/")
            url = f"{base}/chat/completions"
            headers = {"Authorization": f"Bearer {self._key}",
                       "X-Title": self.app_name}
            payload = {
                "model": model,
                "temperature": self.temperature,
                "messages": [{"role": "system", "content": system},
                             {"role": "user", "content": user}],
            }
        response = self.transport("POST", url, headers, payload, self.timeout)
        raise_for_status(response, self.provider, model, secret=self._key)
        return self._extract_text(response.body)

    def _extract_text(self, body: str) -> str:
        try:
            data = json.loads(body)
        except ValueError as exc:
            raise TransientError("Respons server bukan JSON yang utuh.") from exc
        if self.provider == "gemini":
            candidates = data.get("candidates") or []
            if not candidates:
                reason = (data.get("promptFeedback") or {}).get("blockReason")
                raise EmptyOutputError(
                    "Gemini tidak memberi hasil"
                    + (f" ({reason})" if reason else "")
                    + ". Coba lagi nanti, atau pindah ke OpenRouter lewat "
                      "sakelar TerIntegrasi.")
            if str(candidates[0].get("finishReason", "")).upper() in (
                    "MAX_TOKENS", "LENGTH"):
                raise TruncatedOutputError(
                    "Keluaran model terpotong batas token.")
            parts = ((candidates[0].get("content") or {}).get("parts") or [])
            return "".join(str(p.get("text", "")) for p in parts)
        choices = data.get("choices") or []
        if not choices:
            raise EmptyOutputError(
                "OpenRouter tidak memberi hasil. Coba lagi nanti, atau pindah "
                "ke Gemini lewat sakelar TerIntegrasi.")
        if str(choices[0].get("finish_reason", "")).lower() == "length":
            raise TruncatedOutputError("Keluaran model terpotong batas token.")
        return str((choices[0].get("message") or {}).get("content") or "")

    # -- kebijakan ulang ----------------------------------------------------- #

    def _wait(self, kind: str, seconds: float, attempt: int, total: int,
              message: str) -> None:
        self.log(message)
        if self.on_wait is not None:
            try:
                self.on_wait(kind, seconds, attempt, total, message)
            except Exception:
                pass        # kabar tunggu tidak boleh menjatuhkan panggilan
        self.sleep(seconds)

    def call(self, system: str, user: str) -> str:
        """Panggil model aktif; kembalikan teks keluarannya.

        Error permanen dan keluaran yang tidak bisa dipakai naik apa adanya
        seketika.  429 ditunggu sesuai ``Retry-After`` sampai batas
        percobaannya, lalu berhenti dengan pilihan ulil, bukan dengan
        penyedia lain.  Gangguan server diulang terbatas, dan hanya sesudah
        itu model cadangan Gemini dicoba bila aplikasi memang memintanya.
        """
        name = self.resolved.provider_name
        other = PROVIDER_NAMES["openrouter" if self.provider == "gemini"
                               else "gemini"]
        models = [self.model] + ([self.fallback_model]
                                 if self.fallback_model else [])
        last: Exception | None = None
        for index, model in enumerate(models):
            rate_retries = server_retries = 0
            while True:
                try:
                    text = self._request(model, system, user)
                    self.active_model = model
                    return text
                except (PermanentError, ModelOutputError):
                    raise
                except RateLimitError as exc:
                    rate_retries += 1
                    backoff = min(self.rate_backoff_cap,
                                  15.0 * 2 ** (rate_retries - 1))
                    wait = max(exc.retry_after or 0.0, backoff)
                    if rate_retries > self.max_rate_retries or (
                            self.max_rate_wait is not None
                            and wait > self.max_rate_wait):
                        raise RateLimitExhausted(
                            f"{name} masih membatasi laju permintaan (429)"
                            + (f" dan meminta menunggu sekitar {wait:.0f} detik"
                               if exc.retry_after else
                               f" sesudah {self.max_rate_retries} kali menunggu")
                            + f". {self.app_name} tidak pindah penyedia "
                              "diam-diam dan tidak memutar key. Pilihanmu: "
                              "tunggu sebentar lalu jalankan lagi (yang sudah "
                              f"selesai ada di checkpoint), atau pindah ke "
                              f"{other} lewat sakelar penyedia AI di "
                              "TerIntegrasi kalau mau lanjut sekarang.",
                            exc.retry_after) from exc
                    self._wait(
                        "rate_limit", wait, rate_retries, self.max_rate_retries,
                        f"429 dari {name}; menunggu {wait:g} detik "
                        f"(percobaan {rate_retries}/{self.max_rate_retries}).")
                except TransientError as exc:
                    last = exc
                    server_retries += 1
                    if server_retries > self.max_server_retries:
                        break       # ke model cadangan, kalau ada
                    wait = 3.0 * 2 ** (server_retries - 1)
                    self._wait(
                        "server", wait, server_retries,
                        self.max_server_retries,
                        f"{exc} Mengulang dalam {wait:g} detik "
                        f"({server_retries}/{self.max_server_retries}).")
            if index + 1 < len(models):
                self.log(f"Model '{model}' tetap gagal; pindah ke model "
                         f"cadangan '{models[index + 1]}' di penyedia yang sama.")
        raise AiError(
            f"{name} tidak bisa dipakai sekarang: {last} Pekerjaan yang "
            f"sudah selesai ada di checkpoint. Coba lagi nanti, atau pindah "
            f"ke {other} lewat sakelar penyedia AI di TerIntegrasi.")

    def call_json(self, system: str, user: str):
        """``call`` lalu ``parse_model_json``.  Bentuknya diperiksa pemanggil."""
        return parse_model_json(self.call(system, user))


# --------------------------------------------------------------------------- #
# Kabar keluarga: id.ulil.terintegrasi.FAMILY_EVENT
# --------------------------------------------------------------------------- #

def find_am() -> str | None:
    found = shutil.which("am")
    if found:
        return found
    if os.path.isfile(TERMUX_AM) and os.access(TERMUX_AM, os.X_OK):
        return TERMUX_AM
    return None


def _clip(text, limit: int) -> str:
    value = " ".join(str(text or "").split())
    return value if len(value) <= limit else value[:limit - 1].rstrip() + "…"


def build_family_event(app: str, job_id: str, state: str, stage: str,
                       message: str = "", percent=None, title: str = "",
                       result_path: str = "", outputs=None,
                       job_kind: str = "main", parent_job_id: str = "",
                       ts: int | None = None,
                       event_id: str | None = None) -> dict:
    """Bangun payload kabar v1 yang kecil dan sah, atau ``ValueError``.

    Persen hanya ikut bila nyata: ``None`` dan -1 (cara TerClipper bilang
    tidak terukur) sama-sama jadi ``null``, NaN juga, dan angka di luar
    0..100 dijepit.  Pesan, judul, dan daftar hasil dipotong di sini supaya
    baris perintah ``am`` selalu aman; berkas di tablet tetap utuh, yang
    dipotong cuma kabarnya.
    """
    app = str(app or "").strip().lower()
    state = str(state or "").strip().lower()
    if app not in FAMILY_APPS:
        raise ValueError(f"app tidak dikenal: {app!r} (pilih {FAMILY_APPS})")
    if state not in FAMILY_STATES:
        raise ValueError(f"state tidak dikenal: {state!r} (pilih {FAMILY_STATES})")
    job_id = str(job_id or "").strip()[:200]
    stage = _clip(stage, 120)
    if not job_id:
        raise ValueError("job_id wajib: kabar tanpa pekerjaan tidak bisa "
                         "dipasangkan ke apa pun")
    if not stage:
        raise ValueError("stage wajib: kabar harus menyebut tahapnya")
    value = None
    if percent is not None:
        try:
            number = float(percent)
        except (TypeError, ValueError):
            number = math.nan
        if math.isfinite(number) and number >= 0:
            value = round(min(100.0, number), 1)
    paths = [str(p).strip()[:FAMILY_MAX_PATH] for p in (outputs or [])
             if str(p).strip()][:FAMILY_MAX_OUTPUTS]
    event = {
        "v": FAMILY_PAYLOAD_VERSION,
        "event_id": str(event_id or uuid.uuid4().hex)[:200],
        "app": app,
        "job_id": job_id,
        "state": state,
        "stage": stage,
        "percent": value,
        "message": _clip(message, FAMILY_MAX_MESSAGE),
        "ts": int(time.time() * 1000) if ts is None else int(ts),
        "job_kind": (str(job_kind or "main").strip().lower() or "main")[:40],
    }
    if str(title or "").strip():
        event["title"] = _clip(title, FAMILY_MAX_TITLE)
    if str(result_path or "").strip():
        event["result_path"] = str(result_path).strip()[:FAMILY_MAX_PATH]
    if paths:
        event["outputs"] = paths
    if str(parent_job_id or "").strip():
        event["parent_job_id"] = str(parent_job_id).strip()[:200]
    # Pagar terakhir: path yang panjang-panjang bisa tetap melewati batas.
    # Daftar hasil yang dikorbankan lebih dulu, lalu pesan, karena
    # result_path dan keadaannya yang paling perlu sampai.
    while len(json.dumps(event, ensure_ascii=False).encode("utf-8")) \
            > FAMILY_MAX_BYTES:
        if len(event.get("outputs") or []) > 1:
            event["outputs"].pop()
        elif event.get("outputs"):
            event.pop("outputs")
        elif len(event["message"]) > 80:
            event["message"] = _clip(event["message"], 80)
        elif event.get("title"):
            event.pop("title")
        else:
            break
    return event


def send_family_event(event: dict, am_path: str | None = None,
                      runner=None) -> bool:
    """Kirim satu kabar ke TerIntegrasi.  True hanya kalau ``am`` jalan.

    Tidak pernah melempar.  ``termux-am`` yang belum terpasang, TerIntegrasi
    yang belum pernah dibuka, dan ``am`` yang gagal semuanya berakhir sama:
    kabarnya hilang, pekerjaannya tetap jalan, dan pemindaian berkas menutup
    celahnya nanti.
    """
    try:
        am = am_path if am_path is not None else find_am()
        if not am:
            return False
        encoded = base64.b64encode(
            json.dumps(event, ensure_ascii=False, separators=(",", ":"),
                       allow_nan=False).encode("utf-8")).decode("ascii")
        # -p mengarahkan kabar langsung ke paket TerIntegrasi.  Tanpa itu
        # broadcast-nya implisit dan penerima manifest tidak dibangunkan
        # Android kalau proses aplikasinya sudah dimatikan, persis celah
        # yang kontrak ini tutup.
        command = [am, "broadcast", "-a", FAMILY_ACTION, "-p", FAMILY_PACKAGE,
                   "--es", "payload_b64", encoded]
        if runner is not None:
            runner(command)
            return True
        result = subprocess.run(command, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, timeout=10,
                                check=False)
        return result.returncode == 0
    except Exception:
        return False


class FamilyReporter:
    """Pengirim kabar untuk satu pekerjaan, di samping kabar aplikasi sendiri.

    Kabar ke aplikasi pemilik pekerjaan tidak berubah sedikit pun; ini kabar
    kedua yang kecil untuk TerIntegrasi.  Kabar ``running`` pada tahap yang
    sama ditahan ``min_interval`` detik supaya kemajuan ffmpeg tidak
    melahirkan proses ``am`` tiap baris, sedangkan kabar berakhir tidak
    pernah ditahan.
    """

    def __init__(self, app: str, job_id: str, *, job_kind: str = "main",
                 parent_job_id: str = "", title: str = "",
                 am_path: str | None = None, enabled: bool = True,
                 min_interval: float = 5.0, runner=None, clock=None):
        self.app = app
        self.job_id = str(job_id or "")
        self.job_kind = job_kind
        self.parent_job_id = parent_job_id
        self.title = title
        self.am_path = am_path
        self.enabled = enabled and bool(self.job_id)
        self.min_interval = max(0.0, float(min_interval))
        self.runner = runner
        self._clock = clock or time.monotonic
        self._last_stage = ""
        self._last_sent = None
        self.sent = 0

    def emit(self, state: str, stage: str, message: str = "", *,
             percent=None, title: str = "", result_path: str = "",
             outputs=None, job_kind: str = "", event_id: str | None = None,
             force: bool = False) -> dict | None:
        """Kirim satu kabar; ``None`` bila ditahan throttle atau tidak sah."""
        if not self.enabled:
            return None
        now = self._clock()
        if (state == "running" and not force and stage == self._last_stage
                and self._last_sent is not None
                and now - self._last_sent < self.min_interval):
            return None
        try:
            event = build_family_event(
                self.app, self.job_id, state, stage, message, percent=percent,
                title=title or self.title, result_path=result_path,
                outputs=outputs, job_kind=job_kind or self.job_kind,
                parent_job_id=self.parent_job_id, event_id=event_id)
        except ValueError:
            return None     # kabar yang tidak sah hilang, pekerjaan jalan terus
        self._last_stage = stage
        self._last_sent = now
        if send_family_event(event, am_path=self.am_path, runner=self.runner):
            self.sent += 1
        return event

    def running(self, stage: str, message: str = "", **kw):
        return self.emit("running", stage, message, **kw)

    def done(self, stage: str, message: str = "", **kw):
        kw.setdefault("percent", 100)
        return self.emit("done", stage, message, force=True, **kw)

    def failed(self, stage: str, message: str = "", **kw):
        return self.emit("failed", stage, message, force=True, **kw)

    def info(self, stage: str, message: str = "", **kw):
        return self.emit("info", stage, message, force=True, **kw)


if __name__ == "__main__":      # pragma: no cover - pemeriksaan di terminal
    resolved = resolve_provider()
    print(json.dumps({**resolved.as_dict(),
                      "key_present": {name: key_present(name)
                                      for name in PROVIDERS}},
                     ensure_ascii=False, indent=2))
