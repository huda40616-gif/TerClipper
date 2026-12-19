# TerClipper

TerClipper memotong klip pendek dari video yang punya subtitle bertimestamp.
Sumber utamanya hasil TermuxTube — film Arab dengan subtitle Indonesia —
tetapi video lain juga bisa, selama ada subtitle-nya: podcast, kajian,
dokumentasi, ceramah, apa saja.

Cara kerjanya sederhana. AI membaca subtitle-nya lalu mengusulkan momen yang
layak jadi klip, lengkap dengan alasannya. Kamu yang memilih momen mana yang
benar-benar dibuat, kamu yang menyunting judul dan titik potongnya, dan kamu
juga yang menekan tombol unggah di aplikasi resmi nanti. TerClipper tidak
mengunggah apa pun ke mana pun.

Aplikasi Android-nya cuma antarmuka. Pekerjaan beratnya jalan di Termux lewat
satu skrip Python, `tc_main.py`, yang memakai ffmpeg. Karena itu API key tetap
tinggal di satu tempat, yaitu Termux, persis seperti TermuxTube. Aplikasi ini
tidak punya izin internet, tidak pernah meminta API key, dan tidak menyimpan
key apa pun.

- Paket `com.ulil.terclipper`, versi 1.0.0 (versionCode 1), Android 7.0 ke atas (minSdk 24)
- Ikonnya sama seperti TermuxTube, sesuai permintaan ulil
- Aplikasi terpisah dari TermuxTube supaya tiap aplikasi punya peran sendiri dan update-nya mudah

## Cara pasang

1. Pasang `TerClipper-v1.0.0-debug.apk`. Kalau Android bertanya soal memasang
   aplikasi dari luar Play Store, izinkan untuk berkas ini saja.
2. Buka TerClipper. Di Beranda ada bagian kesiapan Termux. Tekan **Minta Izin
   RUN_COMMAND** kalau izinnya belum aktif.
3. Kalau Termux menolak perintah, tekan **Salin Perintah allow-external-apps**,
   tempel sekali di Termux, lalu Enter. Sekali saja seumur hidup.
4. Tekan **Sebarkan Skrip ke Termux**. Terminal Termux akan terbuka dan
   hasilnya bisa kamu baca sendiri. Skrip lama dicadangkan dulu, dan kalau
   versi di tablet lebih baru daripada paket aplikasi, penyebaran dibatalkan
   sebelum satu berkas pun diubah.
5. Tekan **Cek Kesiapan (selftest)**. Ini langkah wajib pertama, jangan
   diloncati. Skrip memeriksa python, ffmpeg, ffprobe, libass, font, dan ada
   atau tidaknya API key. Nilai key-nya tidak pernah ditampilkan, cuma
   ada/tidaknya.

Kalau Cek Kesiapan bilang ffmpeg belum ada, pasang di Termux dengan
`pkg install ffmpeg`, lalu cek lagi.

## Uji pertama yang aman

Jangan langsung membuat delapan klip dari film dua jam. Urutan ini membuktikan
tiap bagian satu-satu, dan kalau ada yang gagal, kamu tahu persis di mana.

1. **Cek Kesiapan dulu**, sampai hasilnya bilang siap dan key Gemini ada.
2. **Satu klip Reels pendek.** Tekan **Cari Hasil TermuxTube**, pilih satu film
   yang sudah ada hasilnya, biarkan profilnya Film, presetnya Instagram Reels,
   bingkainya latar buram. Minta usulan momen, baca usulannya, centang **satu**
   kandidat saja yang paling masuk akal, lalu render. Perhatikan bilah
   kemajuannya: persennya datang dari ffmpeg sungguhan, jadi kalau bergerak,
   render-nya memang jalan.
3. **Tonton klipnya sampai habis.** Periksa empat hal: caption-nya sejalan
   dengan ucapan atau tidak, potongan jeda matinya terdengar menyentak atau
   tidak, teksnya tertutup tombol Reels atau tidak, dan suaranya enak atau
   terlalu keras.
4. **Uji profil lain.** Ambil satu podcast atau satu kajian, ganti profilnya
   jadi Podcast atau Dokumentasi / kajian, lalu buat satu klip lagi. Profil
   itu mengubah cara AI memilih momen dan gaya caption-nya, jadi hasilnya
   seharusnya terasa beda: podcast mencari satu gagasan yang tuntas dari awal
   sampai akhir, dokumentasi mencari satu poin ilmu yang utuh dengan nada
   tenang, tanpa judul umpan-klik.

Kalau empat langkah itu beres di tablet, barulah antrean banyak klip masuk
akal dicoba. Render di tablet memang makan waktu; klip 35 detik pada 1080x1920
bukan pekerjaan sepuluh detik, dan itu normal.

## Fitur inti

- **Cari Hasil TermuxTube.** Skrip menyisir tempat hasil TermuxTube benar-benar
  berada, lalu menampilkan daftarnya untuk dipilih.
- **Usulan momen dari AI.** Gemini jadi bawaan, OpenRouter jadi pilihan sadar
  kalau Gemini sedang tidak tersedia. Tiap kandidat datang dengan hook, alasan
  kenapa dipilih, cuplikan awal–akhir dialognya, judul singkat, kata kunci,
  hashtag, dan pertanyaan penutup. Tidak ada yang tercentang otomatis.
- **Tiga profil konten.** Film, Podcast, dan Dokumentasi / kajian. Profil
  menentukan instruksi ke AI, target durasi di dalam rentang preset, jumlah
  kata per caption, dan gaya caption bawaannya.
- **Lima preset platform.** TikTok 9:16 30–60 detik, Instagram Reels 9:16
  20–60 detik, YouTube Shorts 9:16 30–55 detik, Facebook Reels 9:16 45–90
  detik dengan font lebih besar, dan X 15–60 detik dengan rasio yang bisa
  dipilih (16:9, 1:1, atau 4:5). Rentang durasi preset tidak pernah dilanggar
  diam-diam.
- **Potong jeda mati.** Jeda diam antar-baris subtitle di atas ambang dipangkas
  dengan napas kecil disisakan di tiap sisi, dan waktunya dipetakan ulang
  supaya caption tetap sinkron sesudah pemotongan.
- **Bingkai yang menghormati safe zone.** Latar buram (video utuh di tengah,
  sisanya buraman videonya sendiri) atau potong tengah. Teks menghindari 20%
  bawah, 15% kanan, dan 15% atas, jadi tidak tertutup tombol platform.
- **Caption dinamis.** Beberapa kata per kemunculan, kata kunci berwarna
  kontras, font sans-serif tebal dengan outline. Tiga gaya: Sorot, Tenang,
  Besar.
- **Judul, kredit, dan pertanyaan penutup.** Judul singkat di atas, kredit
  sumber asli di sudut aman, pertanyaan penutup untuk komentar di akhir klip.
  Kredit sumber selalu ikut, di video maupun di berkas pendampingnya.
- **Audio yang distabilkan.** Volume vokal diratakan dan dibatasi supaya tidak
  pecah. Musik latar hanya dari berkas milikmu sendiri, dan volumenya turun
  otomatis saat orang bicara.

## Fitur tambahan yang ikut di v1

- **Sunting kandidat sebelum render.** Titik awal dan akhir, judul, pertanyaan
  penutup, koreksi kata ("salah = benar", satu baris satu kata), dan waktu
  sampul kalau kamu mau memilih sendiri.
- **Watermark yang bisa dimatikan.** Teks tipis di klip; mati berarti tidak ada
  watermark sama sekali.
- **Peredam bising.** Peredam ringan untuk dengung dan desis. Kalau ffmpeg di
  Termux-mu tidak punya filternya, skrip melaporkannya terus terang dan render
  tetap jalan tanpa peredam.
- **Sampul klip.** Gambar sampul diambil dari bingkai yang paling mewakili,
  bukan bingkai hitam di awal.
- **Berkas pendamping tiap klip.** Selain MP4 dan sampul JPG, tiap klip dapat
  `.metadata.json` dan `.txt` berisi judul, caption siap salin, hashtag, dan
  kredit sumber. Folder hasilnya juga punya `clips.json` yang digabung, bukan
  ditimpa buta, jadi render kedua tidak menghilangkan catatan klip lama.
- **Antrean yang tidak ikut mati.** Satu klip gagal tidak menjatuhkan antrean;
  sebab kegagalannya dikirim per klip. Ada tombol mencoba lagi yang gagal saja,
  dan render ulang semua kalau kamu memang mau. Klip yang sudah jadi dilewati
  kalau render diulang.
- **Loading yang jujur.** Persen hanya dari data nyata: saat render ada dua
  bilah, klip ini dan keseluruhan antrean, dua-duanya dari `-progress` ffmpeg.
  Tahap yang tidak bisa diukur, seperti menunggu AI, menampilkan indikator
  menunggu, keterangan sedang menunggu apa, dan penghitung waktu — tanpa persen
  karangan. Kalau lama tidak ada kabar, layar bilang begitu dan menawarkan
  membuka kunci tombol, bukannya berpura-pura masih jalan.
- **Keadaan tersimpan.** Sumber terpilih, pengaturan, usulan, centang,
  suntingan, hasil, dan layar terakhir dipulihkan saat aplikasi dibuka lagi.
- **Kabar tetap sampai walau aplikasi dimatikan Android.** Skrip mengirim
  broadcast eksplisit ke paket `com.ulil.terclipper`, jadi penerima di manifest
  dibangunkan lagi untuk kabar selesai atau error. Bentuk implisit lama hanya
  jadi cadangan kalau bentuk eksplisit itu gagal di Termux tertentu.
- **Terima video dari aplikasi lain.** TerClipper muncul di menu Bagikan dan
  Buka untuk `video/*`. Kalau aplikasi lain hanya memberi URI `content://`
  tanpa path sungguhan, TerClipper bilang terus terang dan mengarahkanmu ke
  isian path manual, bukan tombol palsu.

## Dua hal yang perlu jujur disebut

**Hasil TermuxTube ternyata rata di Downloads, bukan folder per film.**
TermuxTube menulis `<judul> [<video_id>].mkv` beserta `.id.srt` dan
`.metadata.json`-nya langsung di Downloads, jadi beberapa film berbagi folder
yang sama. Spesifikasi awal TerClipper mengira ada folder hasil per film; yang
sebenarnya ada tidak begitu. Pencarian hasil mengerti bentuk rata itu, folder
job sementara TermuxTube, dan folder video biasa yang tidak pernah lewat
TermuxTube. Kalau kamu cuma memberi folder yang isinya banyak film, skrip
memakai yang terbaru dan mengatakannya.

**Waktu per kata bahasa Indonesia tidak ada.** json3 YouTube memang membawa
waktu per kata, tetapi itu kata Arab aslinya. Terjemahan Indonesia yang
disimpan TermuxTube hanya SRT/ASS per baris, dan kata Arab dengan kata
Indonesia tidak berpasangan satu-satu. Jadi TerClipper tidak berpura-pura
memetakan keduanya. Waktu tiap baris subtitle persis dari ucapannya, sedangkan
pembagian kata di dalam baris itu perkiraan proporsional terhadap panjang kata.
Caption karena itu tidak pernah meleset lebih jauh dari satu baris, tetapi di
dalam satu baris ia perkiraan, dan kamu mungkin melihatnya pada baris yang
panjang. Kalau subtitle masuk membawa karaoke ASS (`\k`), waktu sungguhan itu
dipakai apa adanya.

## Yang sengaja belum ada

- Unggah otomatis ke platform mana pun, OAuth, token, cookie, layanan
  aksesibilitas, dan cara menghindari deteksi hak cipta. Tombol Bagikan hanya
  mengantar klipnya ke aplikasi resmi; yang menekan unggah tetap kamu.
- Auto-reframe mengikuti wajah dan split-screen mengikuti pembicara. Deteksi
  wajah tiap frame berat di Termux dan hasilnya sering goyang.
- B-roll, meme, dan SFX otomatis. Tanpa melihat videonya, biasanya salah
  konteks.
- Musik bawaan. Itu urusan lisensi, jadi musik hanya dari berkasmu sendiri.
- Rotasi API key dan FreeLLMAPI. Key tinggal di Termux, satu tempat.
- Sunting caption per baris secara penuh. Di v1 yang ada koreksi kata per
  kandidat.
- Tombol di TermuxTube untuk membuka hasil langsung di sini. Sisi penerimanya
  sudah siap, tombolnya belum — lihat bagian berikutnya.

## Kontrak integrasi TermuxTube

TerClipper menerima intent dengan action `com.ulil.terclipper.OPEN_RESULT`,
category `DEFAULT`, pada `MainActivity` yang exported dan `singleTop`, jadi
intent yang datang saat aplikasi sudah terbuka juga ditangani. Pengirim
disarankan memasang `setPackage("com.ulil.terclipper")`.

Extras-nya String, dan minimal satu pola harus lengkap:

| Extra | Isi | Keterangan |
|---|---|---|
| `folder` | path absolut folder hasil | pola yang diutamakan |
| `video` | path absolut berkas video | harus berpasangan dengan `subtitle` |
| `subtitle` | path absolut subtitle bertimestamp | harus berpasangan dengan `video` |
| `title` | judul untuk tampilan | opsional |

Singkatnya: `folder` saja boleh, atau `video` + `subtitle`. Karena hasil
TermuxTube rata di Downloads, pengirim yang tahu berkas persisnya sebaiknya
mengirim `video` dan `subtitle` juga, bukan hanya `folder`, supaya tidak ada
tebak-tebakan film mana yang dimaksud.

Kalau extras-nya kosong atau polanya tidak lengkap, TerClipper menampilkan
pesan yang menyebut apa yang kurang, tetap terbuka di Beranda, dan tidak crash.
Bagian yang sampai tetap diisikan supaya tinggal dilengkapi. Path yang tidak
absolut ditolak dengan pesan. Tetapi path tidak ditolak hanya karena TerClipper
sendiri tidak bisa melihat berkasnya — penyimpanan Android bisa menyembunyikan
berkas dari aplikasi padahal Termux bisa membacanya, jadi Termux yang
memastikannya saat analisis dan skrip yang memberi error jelas kalau memang
tidak ada.

**TermuxTube v2.1.0 belum punya tombolnya**, karena TerClipper belum ada saat
v2.1 dibangun. Sisi penerima di sini sudah siap dan stabil, jadi tombol itu
tinggal ditambahkan sebagai update kecil di TermuxTube nanti. Sampai tombol itu
jadi, jalur yang benar-benar kamu pakai adalah **Cari Hasil TermuxTube** dan
isian path manual di Beranda. Dua-duanya memang wajib tetap ada, karena
TerClipper juga harus bisa mengklip video yang tidak pernah lewat TermuxTube.

Contoh kode pengirim dan potongan `<queries>` yang dibutuhkan manifest
TermuxTube ada di [README-ANDROID.md](README-ANDROID.md).

## APK dan berkas biner di repo ini

APK diunggah pemilik repo sendiri lewat **Add file → Upload files** ke folder
[`releases/`](releases/), karena jalur GitHub yang dipakai agen hanya bisa
mengirim berkas teks UTF-8. Bukan soal izin, jalurnya memang teks saja.

APK final v1.0.0: `TerClipper-v1.0.0-debug.apk`, 3.285.511 byte, SHA-256
`2c0b1793d77781617a5ca871b48f0938fdcd2d708dc32686c65ca573423c9c70`. Sertifikat
penandatangannya `CN=TerClipper Debug, OU=Ulil, O=Ulil, C=ID` dengan sidik jari
SHA-256 `82b32bd39ad6dd0f157161fea8473e7a1a199a83af4159ea3c5d8292bf4a475b`.
Keystore debug-nya milik TerClipper sendiri, bukan punya TermuxTube, supaya
versi berikutnya bisa menimpa yang sudah terpasang. Keystore itu sendiri tidak
pernah naik ke repo.

Berkas biner yang **tidak** ikut naik ke GitHub, dan karena itu repo ini belum
bisa di-build apa adanya dari hasil clone:

- `app/src/main/res/mipmap-*/ic_launcher.png` dan `ic_launcher_round.png`
  (sepuluh PNG ikon, mdpi sampai xxxhdpi)
- `app/src/main/res/drawable/ic_termuxtube_fg_1797632127422.jpg` (gambar depan
  ikon adaptif; XML vektor dan layer-nya ikut naik, tetapi XML itu menunjuk ke
  JPG ini)
- `gradle/wrapper/gradle-wrapper.jar` (Gradle bisa membuatkannya lagi dengan
  `gradle wrapper`)
- `debug.keystore` (sengaja, ini kunci penandatanganan)
- `tests/artifacts/*.jpg` (gambar frame dan sampul hasil uji; berkas `.ass` dan
  ringkasan JSON-nya ikut naik karena teks)
- APK-nya sendiri, sampai pemilik mengunggahnya ke `releases/`

Paket zip rilis yang dibagikan terpisah berisi APK final beserta sumbernya
termasuk ikon dan wrapper jar, jadi zip itu yang lengkap. Zip itu tetap tanpa
keystore, tanpa folder build, dan tanpa rahasia apa pun.

## Yang sudah dibuktikan, dan yang belum

Sudah dibuktikan di mesin pengembangan:

- 51 tes Python lolos, termasuk tes broadcast eksplisit, cadangan implisitnya,
  dan keadaan saat `am` tidak ada sama sekali.
- 11 tes unit Kotlin lolos.
- Dua render ffmpeg sungguhan berhasil ujung ke ujung. Klip film profil Film
  pada preset Reels keluar 1080x1920, dari kandidat 40,4 detik jadi 35,0 detik
  sesudah jeda mati dibuang. Klip profil Dokumentasi pada preset X keluar
  1920x1080, dari 49,6 detik jadi 41,5 detik. Antrean yang berisi satu kandidat
  rusak juga terbukti tetap menyelesaikan klip yang sehat. Angkanya ada di
  `tests/artifacts/ringkasan-e2e.json`.
- APK final terverifikasi sebagai berkas: ukuran, SHA-256, paket/versi/minSdk
  lewat `aapt2`, tanda tangan lewat `apksigner`, dan `tc_main.py` yang sudah
  diperbaiki ada di dalam APK dengan hash yang sama persis seperti sumbernya.

**Belum terverifikasi di tablet sama sekali.** Belum ada yang memasang APK ini
di tablet ulil, jadi belum terbukti: izin RUN_COMMAND dan penyebaran skripnya
jalan, ffmpeg Termux punya libass dan filter yang dibutuhkan, font-nya ketemu,
panggilan Gemini sungguhan berhasil dengan key di Termux, broadcast kabarnya
sampai ke aplikasi (termasuk saat proses aplikasi sudah dimatikan Android),
kecepatan render-nya di tablet, dan apakah klip hasil bisa dibuka serta
dibagikan dari `Movies/TerClipper`. Video uji di mesin pengembangan juga video
buatan, bukan film Arab sungguhan, jadi rasa caption dan potongan jedanya pada
dialog asli belum ada yang menonton.

Itu sebabnya urutan uji pertama di atas dimulai dari Cek Kesiapan dan satu klip
pendek. Hasil Cek Kesiapan di tablet adalah bukti pertama yang menentukan.

## Struktur dan build

```
app/src/main/java/com/ulil/terclipper/   UI Views/Kotlin polos, empat layar
app/src/main/assets/scripts/tc_main.py   satu-satunya skrip Termux
app/src/test/                            tes unit Kotlin
tests/test_tc_main.py                    tes Python, tanpa jaringan
tests/e2e_render.py                      render ffmpeg sungguhan, lambat
SPEC.md                                  spesifikasi awal dari ulil
README-ANDROID.md                        kontrak intent dan catatan build
```

Skripnya sengaja satu berkas dan hanya memakai stdlib: ffmpeg lewat subprocess,
AI lewat `urllib`, tanpa SDK dan tanpa pip. Daftar deploy Android karena itu
tidak bisa melupakan modul pendamping.

Build-nya Gradle 9.3.1, AGP 9.1.1, JDK 21, Kotlin 2.4.21. Catatan lengkap soal
patokan versi dan cache ada di [README-ANDROID.md](README-ANDROID.md). Ingat
bahwa clone repo ini butuh ikon dan wrapper jar dulu sebelum bisa di-build,
seperti dijelaskan di atas.

Tes Python bisa dijalankan tanpa jaringan dan tanpa key sungguhan:

```
python3 -m unittest discover -s tests -v
```
