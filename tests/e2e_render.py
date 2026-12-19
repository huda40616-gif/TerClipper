#!/usr/bin/env python3
"""Bukti ujung ke ujung TerClipper dengan ffmpeg sungguhan.

Membuat video landscape contoh dan subtitle Indonesia dengan jeda mati nyata,
menjalankan discover -> analyze --fake-ai -> render, lalu memeriksa MP4-nya
dengan ffprobe.  Validasi produksi tidak dilemahkan untuk tes ini: presetnya
Reels dan X yang rentangnya memang lebih pendek, kandidatnya tetap harus
lolos pemeriksaan yang sama.

    python3 ~/workspace/clipper/tests/e2e_render.py

Artefak besar tinggal di /tmp; yang disimpan hanya frame, sampul, ASS, dan
ringkasan angkanya.
"""
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "app", "src", "main", "assets", "scripts", "tc_main.py")
ART = os.path.join(HERE, "artifacts")
WORK = "/tmp/terclipper-e2e"
ENV = dict(os.environ, TC_JOBS_DIR=os.path.join(WORK, "jobs"))

KALIMAT = [
    "Alhamdullilah kita akhirnya sampai di rumah keluarga ini",
    "Ibu menunggu sejak pagi di depan pintu yang sama",
    "Keberanian itu bukan tidak takut sama sekali kawan",
    "Keberanian artinya tetap melangkah walau hati gemetar",
    "Dulu ayah selalu bilang jangan tinggalkan saudaramu sendiri",
    "Kata kata itu terus terngiang sepanjang perjalanan pulang",
    "Kota ini berubah banyak sejak kita pergi dulu",
    "Tetapi bau roti di ujung gang masih sama",
    "Aku takut mereka sudah tidak mengenaliku lagi sekarang",
    "Ternyata ibu langsung memelukku tanpa bertanya apa pun",
    "Keluarga memang tidak menghitung berapa lama kita hilang",
    "Mereka hanya menghitung bahwa kita akhirnya pulang juga",
    "Malam itu kami makan bersama seperti masa kecil",
    "Tidak ada yang membahas kesalahan yang sudah lewat",
    "Kadang maaf memang tidak perlu diucapkan keras keras",
    "Cukup sepiring makanan hangat dan kursi yang ditarikkan",
]


def run(*args, expect=0):
    result = subprocess.run([sys.executable, SCRIPT, *args], capture_output=True,
                            text=True, env=ENV)
    baris = []
    for line in result.stdout.splitlines():
        try:
            baris.append(json.loads(line))
        except ValueError:
            pass
    if expect is not None and result.returncode != expect:
        raise AssertionError(f"{args} keluar {result.returncode}\n"
                             f"{result.stdout[-2000:]}\n{result.stderr[-2000:]}")
    return baris, result


def payload(baris, state):
    return json.loads([b for b in baris if b["state"] == state][-1]["payload_json"])


def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format",
                          "-of", "json", path], capture_output=True, text=True).stdout
    d = json.loads(out)
    v = [s for s in d["streams"] if s["codec_type"] == "video"][0]
    a = [s for s in d["streams"] if s["codec_type"] == "audio"]
    return {"duration": float(d["format"]["duration"]), "width": v["width"],
            "height": v["height"], "video_codec": v["codec_name"],
            "audio_codec": a[0]["codec_name"] if a else None,
            "size_mb": round(os.path.getsize(path) / 1e6, 2)}


def main():
    shutil.rmtree(WORK, ignore_errors=True)
    os.makedirs(ART, exist_ok=True)
    dl = os.path.join(WORK, "Download")
    os.makedirs(dl)
    dasar = "Film Uji Pulang [YGTBEXqt3rs]"

    # Subtitle: cue 2,8 dtk, jeda biasa 0,4, tiap cue keempat jeda mati 3,2.
    cues, t = [], 1.0
    for i in range(48):
        cues.append((t, t + 2.8, KALIMAT[i % len(KALIMAT)]))
        t += 2.8 + (3.2 if (i + 1) % 4 == 0 else 0.4)
    durasi = t + 2
    def ts(s):
        return f"{int(s//3600):02d}:{int(s%3600//60):02d}:{s%60:06.3f}".replace(".", ",")
    with open(os.path.join(dl, dasar + ".id.srt"), "w", encoding="utf-8") as f:
        for i, (a, b, teks) in enumerate(cues, 1):
            f.write(f"{i}\n{ts(a)} --> {ts(b)}\n{teks}\n\n")
    json.dump({"version": 1, "original_title": "Film Uji Pulang",
               "source_url": "https://www.youtube.com/watch?v=YGTBEXqt3rs",
               "video_id": "YGTBEXqt3rs"},
              open(os.path.join(dl, dasar + ".metadata.json"), "w"))
    print(f"Sumber contoh {durasi:.0f} detik, {len(cues)} cue, "
          f"jeda mati 3,2 detik tiap 4 cue")
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error",
         "-f", "lavfi", "-i", f"testsrc2=size=854x480:rate=24:duration={durasi}",
         "-f", "lavfi", "-i",
         f"sine=frequency=180:sample_rate=48000:duration={durasi}",
         "-filter:a", "tremolo=f=3:d=0.8,volume=0.5",
         "-c:v", "libx264", "-preset", "ultrafast", "-crf", "28",
         "-c:a", "aac", os.path.join(dl, dasar + ".mkv")], check=True)
    musik = os.path.join(WORK, "musik-saya.m4a")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                    "-i", "sine=frequency=110:sample_rate=48000:duration=12",
                    "-c:a", "aac", musik], check=True)

    ringkas = {"source_duration_s": round(durasi, 1), "cues": len(cues)}
    baris, _ = run("discover", "--job-id", "uji", "--root", dl)
    folders = payload(baris, "discovered")["folders"]
    assert len(folders) == 1 and folders[0]["has_metadata"], folders
    ringkas["discovered"] = folders[0]

    # --- film, Reels 9:16, antrean dengan satu klip rusak di depan -------- #
    baris, _ = run("analyze", "--job-id", "film1", "--folder", dl,
                   "--video", folders[0]["video"], "--subtitle", folders[0]["subtitle"],
                   "--preset", "reels", "--profile", "film", "--fake-ai",
                   "--max-candidates", "4")
    data = payload(baris, "candidates")
    assert data["profile"] == "film" and data["candidates"], data
    cand = data["candidates"][0]
    print(f"Kandidat film 1: {cand['start_s']}-{cand['end_s']} "
          f"({cand['duration_s']} dtk) {cand['title']!r} tag={cand['hashtags']}")
    edits = {"1": {"title": "Akhirnya Pulang Ke Rumah",
                   "closing_question": "Bagian mana yang paling kena buatmu?",
                   "word_fixes": {"alhamdullilah": "Alhamdulillah"},
                   "thumbnail_s": cand["start_s"] + 5},
             "2": {"start_s": 10, "end_s": 13}}          # 3 dtk: ditolak per klip
    out = os.path.join(WORK, "hasil-film")
    baris, _ = run("render", "--job-id", "film1", "--candidates", "2,1",
                   "--preset", "reels", "--frame", "blur", "--watermark", "ulil",
                   "--music", musik, "--denoise", "1",
                   "--edits-json", json.dumps(edits), "--output-dir", out)
    done = payload(baris, "done")
    kemajuan = []
    for b in baris:
        if b["state"] == "running":
            p = json.loads(b["payload_json"])
            if p.get("clip_total") and b["stage"] == "Merender klip":
                kemajuan.append({"stage": b["stage"], "percent": b["percent"],
                                 "clip_percent": p["clip_percent"],
                                 "overall_percent": p["overall_percent"],
                                 "message": b["message"]})
    assert len(done["clips"]) == 1 and len(done["failures"]) == 1, done
    assert done["failures"][0]["candidate_id"] == 2
    klip = done["clips"][0]
    info = probe(klip["path"])
    print("Klip film:", info, "| gagal:", done["failures"][0]["error"][:90])
    print("Kemajuan nyata:", [(k["clip_percent"], k["overall_percent"])
                              for k in kemajuan])
    assert (info["width"], info["height"]) == (1080, 1920)
    assert info["video_codec"] == "h264" and info["audio_codec"] == "aac"
    assert info["duration"] < cand["duration_s"] - 3, (info, cand)   # jeda benar dibuang
    assert os.path.getsize(klip["thumbnail"]) > 5000
    meta = json.load(open(klip["metadata"]))
    assert "YGTBEXqt3rs" in meta["description"] and meta["title"] == "Akhirnya Pulang Ke Rumah"
    ass = open(os.path.join(WORK, "jobs", "film1", "clip01.ass"), encoding="utf-8").read()
    assert "Alhamdulillah" in ass and "Alhamdullilah " not in ass
    assert r"\c&H0000FFFF" in ass                       # kata kunci tersorot
    shutil.copy(os.path.join(WORK, "jobs", "film1", "clip01.ass"),
                os.path.join(ART, "film-reels.ass"))
    shutil.copy(klip["thumbnail"], os.path.join(ART, "film-reels-sampul.jpg"))
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", "1.0", "-i", klip["path"],
                    "-frames:v", "1", "-q:v", "3",
                    os.path.join(ART, "film-reels-frame.jpg")], check=True)
    persen = [k["overall_percent"] for k in kemajuan if k["percent"] >= 0]
    ringkas["film_reels"] = {
        "candidate": {k: cand[k] for k in ("start_s", "end_s", "duration_s", "title")},
        "clip": info, "dead_air_removed_s": round(cand["duration_s"] - info["duration"], 2),
        "failures": done["failures"], "thumbnail_kb": os.path.getsize(klip["thumbnail"]) // 1024,
        "metadata_title": meta["title"], "credit_in_description": True,
        "progress_sample": kemajuan[:3] + kemajuan[-3:],
        "overall_percents": persen,
        "files": sorted(os.listdir(out))}

    # Checkpoint: render ulang melewati yang selesai.
    baris, _ = run("render", "--job-id", "film1", "--candidates", "1",
                   "--preset", "reels", "--frame", "blur", "--watermark", "ulil",
                   "--music", musik, "--denoise", "1",
                   "--edits-json", json.dumps(edits), "--output-dir", out)
    ulang = payload(baris, "done")
    assert ulang["clips"][0]["skipped"] is True, ulang
    print("Checkpoint: render ulang dilewati (skipped=true)")
    ringkas["checkpoint_skipped"] = True

    # --- dokumentasi, X 16:9, gaya tenang bawaan profil ------------------- #
    baris, _ = run("analyze", "--job-id", "dok1", "--folder", dl,
                   "--video", folders[0]["video"], "--subtitle", folders[0]["subtitle"],
                   "--preset", "x", "--x-aspect", "16:9", "--profile", "dokumentasi",
                   "--fake-ai", "--max-candidates", "3")
    data = payload(baris, "candidates")
    cand2 = data["candidates"][0]
    out2 = os.path.join(WORK, "hasil-dokumentasi")
    baris, _ = run("render", "--job-id", "dok1", "--candidates", "1",
                   "--preset", "x", "--frame", "crop", "--output-dir", out2)
    done2 = payload(baris, "done")
    klip2 = done2["clips"][0]
    info2 = probe(klip2["path"])
    print(f"Klip dokumentasi X: kandidat {cand2['duration_s']} dtk -> {info2}")
    assert (info2["width"], info2["height"]) == (1920, 1080)
    assert info2["duration"] < cand2["duration_s"] - 3
    ass2 = open(os.path.join(WORK, "jobs", "dok1", "clip01.ass"), encoding="utf-8").read()
    assert r"\c&H0000FFFF" not in ass2                  # tenang: tanpa kuning
    caption = [x for x in ass2.splitlines() if ",Caption," in x]
    import re as _re
    kata = [len(_re.sub(r"\{[^}]*\}", "", x.split(",,", 1)[-1]).split())
            for x in caption]
    shutil.copy(os.path.join(WORK, "jobs", "dok1", "clip01.ass"),
                os.path.join(ART, "dokumentasi-x.ass"))
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", "1.0", "-i", klip2["path"],
                    "-frames:v", "1", "-q:v", "3",
                    os.path.join(ART, "dokumentasi-x-frame.jpg")], check=True)
    shutil.copy(klip2["thumbnail"], os.path.join(ART, "dokumentasi-x-sampul.jpg"))
    ringkas["dokumentasi_x"] = {
        "candidate_duration_s": cand2["duration_s"], "clip": info2,
        "dead_air_removed_s": round(cand2["duration_s"] - info2["duration"], 2),
        "caption_word_counts": sorted(set(kata)), "profile": klip2["profile"],
        "files": sorted(os.listdir(out2))}

    json.dump(ringkas, open(os.path.join(ART, "ringkasan-e2e.json"), "w"),
              ensure_ascii=False, indent=2)
    print(json.dumps(ringkas, ensure_ascii=False, indent=2)[:4000])
    print("SEMUA BUKTI E2E LOLOS")


if __name__ == "__main__":
    main()
