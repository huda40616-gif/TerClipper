# TerClipper — spesifikasi awal

> Ini spesifikasi awal, bukan keadaan sekarang. Beberapa hal berubah sesudah
> ia ditulis: ikonnya sekarang ikon keluarga Ter dengan gunting kecil, bukan
> ikon TermuxTube, dan TermuxTube ternyata tidak pernah menyimpan waktu per
> kata bahasa Indonesia, jadi pembagian kata di dalam satu baris subtitle
> adalah perkiraan proporsional. Berkas ini disimpan karena kode menunjuknya
> sebagai asal preset platform dan karena keputusan awal ulil ada di sini;
> yang berlaku hari ini ada di [README.md](README.md).

Nama dari ulil, 19 Desember 2026: TerClipper (C besar), dengan ikon yang sama seperti TermuxTube. Aplikasi terpisah, tetapi terintegrasi dengan TermuxTube: TermuxTube punya tombol membuka hasil langsung di TerClipper, TerClipper menerima intent berisi identitas job/folder hasil dan membaca kontrak file yang sama, dan keduanya tetap bisa diperbarui sendiri-sendiri. Kalau TerClipper belum terpasang, TermuxTube bilang terus terang, bukan tombol palsu.

Keputusan ulil, 19 Desember 2026: clipper jadi aplikasi sendiri, bukan fitur TermuxTube v2.2. Alasannya, tiap aplikasi punya peran sendiri supaya update-nya mudah dan terus. Antre sesudah TermuxTube v2.1 (metadata) selesai, dan idealnya sesudah satu uji klip pendek di tablet, karena mesin timing yang jadi fondasinya belum pernah jalan di Termux sungguhan.

## Kontrak antar-aplikasi

TermuxTube menulis folder hasil berisi video, subtitle Indonesia dengan waktu per kata, dan metadata.json berversi skema. Clipper membaca folder itu. Clipper juga harus bisa mengklip video lain yang tidak pernah lewat TermuxTube, selama ada subtitle bertimestamp. API key tinggal di satu tempat, yaitu Termux.

## Versi pertama

- AI memilih kandidat momen dari subtitle bertimestamp: hook 1-3 detik pertama, alur utuh awal-tengah-akhir (masalah, eskalasi, punchline), durasi sesuai preset platform. Pengguna yang memilih kandidat mana yang jadi klip, bukan otomatis semua.
- Potong jeda mati (dead air) dengan pemetaan ulang waktu supaya caption tetap sinkron.
- Bingkai 9:16 dengan latar buram atau potong tengah, menghormati safe zone: hindari 20% bawah, 15% kanan, 15% atas.
- Caption dinamis 2-4 kata per kemunculan dari waktu per kata yang sudah ada, kata kunci berwarna kontras, font sans-serif tebal dengan outline atau bayangan.
- Judul 3-5 kata di atas, kredit sumber asli di sudut aman, watermark tipis yang bisa diatur, pertanyaan penutup untuk komentar.
- Audio: bersihkan seperlunya, stabilkan volume vokal. Musik latar hanya dari file milik pengguna, volume diatur otomatis di bawah vokal.
- Preset platform: TikTok 9:16 30-60 dtk, Instagram Reels 9:16 20-60 dtk, YouTube Shorts 9:16 30-55 dtk dengan akhiran yang enak diulang, Facebook Reels 9:16 45-90 dtk font lebih besar, X 16:9/1:1/4:5 15-60 dtk subtitle besar.

## Sengaja belum

- Auto-reframe mengikuti wajah dan split-screen mengikuti pembicara: deteksi wajah tiap frame berat di Termux dan hasilnya sering goyang.
- B-roll, meme, SFX otomatis: tanpa melihat videonya biasanya salah konteks. Musik bawaan: urusan lisensi.
- Unggah otomatis ke platform mana pun, OAuth, token bot, cookie, dan cara menghindari deteksi hak cipta. Kredit sumber tetap dicantumkan, unggah tetap pengguna yang menekan tombol.
