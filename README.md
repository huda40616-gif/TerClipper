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
skrip Python `tc_main.py` yang memakai ffmpeg, ditemani `ter_ai.py`,
modul bersama keluarga Ter untuk penyedia AI dan kabar ke TerIntegrasi. Karena itu API key tetap
tinggal di satu tempat, yaitu Termux, persis seperti TermuxTube. Aplikasi ini
tidak punya izin internet, tidak pernah meminta API key, dan tidak menyimpan
key apa pun.

- Paket `com.ulil.terclipper`, versi 1.3.0 (versionCode 4), Android 7.0 ke atas (minSdk 24)
- Ikon dan rupanya sistem desain bersama keluarga Ter; pembeda TerClipper cuma gunting kecil di sudut ikonnya
- Aplikasi terpisah dari TermuxTube supaya tiap aplikasi punya peran sendiri dan update-nya mudah

## Cara pasang

1. Pasang `TerClipper-v1.3.0-debug.apk`. Tanda tangannya sama dengan versi sebelumnya, jadi ia menimpa yang sudah terpasang tanpa uninstall, dan klip yang sudah jadi tidak dirender ulang hanya karena nomor versinya naik. Kalau Android bertanya soal memasang
   aplikasi dari luar Play Store, izinkan untuk berkas ini saja.
2. Buka TerClipper. Di Beranda ada bagian kesiapan Termux. Tekan **Minta Izin
   RUN_COMMAND** kalau izinnya belum aktif.
3. Kalau Termux menolak perintah, tekan **Salin Perintah allow-external-apps**,
   tempel sekali di Termux, lalu Enter. Sekali saja seumur hidup.
4. Tekan **Sebarkan Skrip ke Termux**. Terminal Termux akan terbuka dan
   hasilnya bisa kamu baca sendiri. Skrip lama dicadangkan dulu, dan kalau
   versi di tablet lebih baru daripada paket aplikasi, penyebaran dibatalkan
   sebelum satu berkas pun diubah. Modul bersama `ter_ai.py` ikut disebarkan
   ke `~/.ter-family/` dengan cadangan yang sama, kecuali tablet sudah punya
   modul yang lebih baru dari aplikasi Ter lain; yang lebih baru itu dilewati
   dengan pesan, tidak ditimpa.
5. Tekan **Cek Kesiapan (selftest)**. Ini langkah wajib pertama, jangan
   diloncati. Skrip memeriksa python, ffmpeg, ffprobe, libass, font, dan ada
   atau tidaknya API key, lalu menyebut penyedia dan model AI bersama yang
   benar-benar akan dipakai. Nilai key-nya tidak pernah ditampilkan, cuma
   ada/tidaknya.

Kalau Cek Kesiapan bilang ffmpeg belum ada, pasang di Termux dengan
`pkg install ffmpeg`, lalu cek lagi.

## Uji pertama yang aman

Jangan langsung membuat delapan klip dari film dua jam. Urutan ini membuktikan
tiap bagian satu-satu, dan kalau ada yang gagal, kamu tahu persis di mana.

1. **Cek Kesiapan dulu**, sampai hasilnya bilang siap dan key penyedia AI bersama yang aktif ada.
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
- **Usulan momen dari AI.** Penyedia dan modelnya datang dari sakelar bersama
  di TerIntegrasi, lewat modul `ter_ai.py`; tanpa sakelar itu, bawaannya
  Gemini seperti dulu. TerClipper tidak punya pemilih sendiri lagi. Tiap kandidat datang dengan hook, alasan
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

## Apa yang berubah di v1.3.0

TerClipper tersambung ke fondasi keluarga Ter. Dua celah yang ditutupnya nyata:
TerIntegrasi dulu hanya tahu pekerjaan TerClipper dari memindai berkas, jadi
kegagalan yang tidak meninggalkan berkas hilang tanpa suara, dan sakelar
penyedia AI di TerIntegrasi belum dibaca aplikasi ini sama sekali. Perilaku
klipnya sendiri tidak berubah — preset, profil, caption, jeda mati, metadata,
dan kontrak broadcast serta intent artinya sama persis.

- **Kabar langsung ke TerIntegrasi.** `tc_main.py` sekarang mengirim kabar
  kedua yang kecil, `FAMILY_EVENT`, langsung ke paket TerIntegrasi lewat
  modul bersama. Broadcast `JOB_STATUS` lama ke TerClipper sendiri tidak
  berubah nama atau artinya. Kata TerClipper diterjemahkan di sisi pengirim:
  usulan selesai jadi `done`/`analysis`, render selesai `done`/`render`
  dengan folder klip dan klipnya, error jadi `failed` dengan jenis pekerjaan
  yang sedang jalan, dan cek kesiapan jadi `info`. Pencarian hasil tidak
  dikirim, karena itu daftar untuk layar sendiri. Analisis dan render ikut
  persen keberhasilan; cek kesiapan dan pencarian tidak, di TerIntegrasi
  maupun di cincin Beranda aplikasi ini. Render yang selesai tanpa satu klip
  pun dikabarkan gagal, sama seperti cincin lokal sudah menghitungnya.
  Persen hanya ikut bila nyata — kemajuan ffmpeg iya, menunggu AI tidak — dan
  kabar yang gagal terkirim tidak pernah menggagalkan pekerjaannya.
- **Satu sakelar penyedia AI, di TerIntegrasi.** Usulan momen memakai
  `ter_ai.py` untuk penyedia, model, key, dan kebijakan limit, dengan angka
  TerClipper sendiri: suhu 0,4, dua kali menunggu limit, dua kali mengulang
  gangguan server, dan menyerah bila server meminta menunggu lebih dari lima
  menit. Pemilih Gemini/OpenRouter dan isian model di Pengaturan berhenti
  memilih. Layar itu sekarang menampilkan penyedia dan model yang
  diselesaikan modul saat Cek Kesiapan terakhir, lengkap dengan ada tidaknya
  key-nya, lalu mengarahkanmu ke sakelar TerIntegrasi dengan tombol
  **Buka TerIntegrasi**. Pilihan lama yang telanjur tersimpan tidak dibaca
  lagi, dan argumen manual lama `--provider`/`--model` diabaikan dengan pesan,
  bukan diam-diam menang. Nama model bawaan tidak lagi tertulis di kode
  TerClipper; tes penjaga memastikan itu, karena salinan kedua adalah persis
  cara nama model pensiun bertahan di satu aplikasi.
- **Limit berhenti dengan pilihanmu.** Kalau penyedia aktif tetap membatasi
  laju sesudah ditunggu, pekerjaan berhenti dengan pesan yang menyebut
  pilihannya: tunggu sebentar lalu jalankan lagi, atau pindah penyedia lewat
  sakelar TerIntegrasi. TerClipper tidak pindah penyedia diam-diam, tidak
  memutar key, dan tetap satu key per penyedia di Termux. Key itu tidak
  muncul di log, payload, URL, argumen, atau pesan error, termasuk bila server
  menggemakannya balik.
- **Modul bersama yang tidak bisa dimundurkan.** APK membawa salinan
  `ter_ai.py` v1.0.0 yang sama persis kata per kata dengan modul keluarga,
  dijaga tes perbandingan. Sebarkan Skrip membaca versi modul yang sudah ada
  di tablet sebelum mengubah apa pun, mencadangkan yang lebih tua atau sama ke
  `~/.ter-family/backup-<stempel>/`, dan melewati yang lebih baru dengan pesan
  yang jelas tanpa menggagalkan deploy TerClipper sendiri. Skrip mencari modul
  di `~/.ter-family/` lebih dulu, lalu di sebelahnya sendiri sebagai jaring
  pengaman.
- **Checkpoint selamat dari update ini.** Nomor tanda tangan checkpoint tidak
  naik, karena cara render tidak berubah. Tesnya merender sungguhan lewat jalur
  `cmd_render`, menaikkan nomor versi aplikasi sekaligus skrip, lalu
  membuktikan klipnya dilewati dan ffmpeg tidak dipanggil lagi.

Yang belum terbukti tetap belum terbukti: belum ada yang menjalankan ini di
tablet, jadi `termux-am` yang membangunkan TerIntegrasi, deploy sungguhan ke
`~/.ter-family/`, dan panggilan Gemini atau OpenRouter sungguhan masih
menunggu uji di tanganmu. Uji terkecilnya ada di bagian bawah.

## Apa yang berubah di v1.2.0

Rupa dan kerapian, bukan fitur baru besar. Perilaku klipnya tidak berubah:
kontrak broadcast `JOB_STATUS`, intent `OPEN_RESULT`, checkpoint, dan metadata
artinya sama persis, dan skrip Termux-nya hanya berganti nomor versi — dua
baris, tidak lebih. Nomor itu harus naik bersama versi aplikasi karena tes
penjaga duplikat memang mengikatnya, tetapi tanda tangan checkpoint punya
nomornya sendiri sejak v1.1.0, jadi update ini tidak merender ulang apa pun.
Skrip 1.1.0 yang sudah ada di tablet juga tetap bisa dipakai; menyebarkan
ulang hanya menyamakan nomor versinya.

- **Sistem desain bersama keluarga Ter.** Latar hijau sangat gelap `#07130E`
  dengan cahaya hijau lembut, kartu kaca, satu gradasi limau-toska untuk
  pilihan aktif, tombol utama, cincin persen, dan navigasi aktif. Warna dan
  bentuknya persis sama di semua aplikasi Ter, satu sumbernya di
  `TerDesign.kt`. Ikonnya sekarang vektor XML murni — T bergradasi di dalam
  cincin toska, gunting kecil sebagai pembeda — jadi tidak ada lagi PNG atau
  JPG ikon biner yang tertinggal di luar repo.
- **Tata letak tablet, bukan HP yang ditarik.** Di landscape Tab A9+ ada rel
  navigasi kiri dan isi dua kolom: kesiapan berdampingan dengan sumber, bentuk
  klip berdampingan dengan AI, dan daftar momen di kiri dengan rincian
  kandidat yang sedang dibuka di kanan. Di portrait navigasinya mengambang di
  bawah seperti gambar acuan, dan rincian membuka persis di bawah barisnya.
  Target sentuh minimal 56dp, teks isi minimal 16sp.
- **Layar tidak lagi gulungan panjang.** Pilihan pendek jadi pil tersegmentasi
  dengan keterangan pilihan aktifnya saja, hasil cek kesiapan dan catatan
  caption di balik ketukan, path dan metadata klip juga. Tidak ada keterangan
  yang dibuang; ia hanya menunggu diminta.
- **Cincin yang jujur.** Beranda menunjukkan persen keberhasilan pekerjaan
  Termux yang benar berakhir, lengkap dengan pecahannya ("7 dari 8
  pekerjaan"). Satu job dihitung sekali dengan keadaan terakhirnya, yang
  masih berjalan tidak masuk hitungan, dan render yang selesai tanpa satu
  klip pun jadi dihitung gagal. Riwayatnya mulai dicatat di versi ini, jadi
  sebelum ada data cincinnya redup dan menulis "belum ada data" — bukan 0%.
  Saat render, cincin antrean hanya muncul sesudah persen ffmpeg sungguhan
  datang.
- **Repo dibersihkan.** Artefak uji ujung ke ujung yang dibuat ulang oleh
  `tests/e2e_render.py` tidak lagi terlacak, kode mati yang terbukti tidak
  dipakai dibuang, dan `.gitignore` menjaga sampah yang sama tidak kembali.
  Penghapusan itu lewat commit biasa, jadi bisa dibalik kapan pun; riwayat,
  branch, dan berkas rilis tidak disentuh. Keystore memang tidak pernah ada
  di repo ini.

Satu tombol kecil yang baru kelihatan: **Buka Termux** di bagian kesiapan.
Fungsinya sudah ada di kode sejak lama tetapi tidak pernah dipasang ke layar,
dan ia berguna persis sesudah menyalin perintah allow-external-apps.

## Apa yang berubah di v1.1.0

Versi ini menambal titik rapuh dari audit integrasi keluarga Ter. Tidak ada
fitur baru, karena fondasinya belum pernah terbukti di tablet.

- **Nama generik tidak lagi bisa menempelkan film lain.** `translated.id.srt`,
  `styled.ass`, `metadata.json` polos, `title.txt`, dan `info.json` tidak
  menyebut filmnya sama sekali, jadi dulu satu berkas nyasar di Downloads yang
  rata bisa menempelkan subtitle, judul, kanal, atau kredit film lain ke klip
  ini. Sekarang nama-nama itu hanya dipakai bila pasangan pekerjaannya
  terbukti: foldernya memang folder per video, atau `video_id`/`video_file` di
  dalam berkasnya cocok dengan video ini. Kalau ragu, berkasnya diabaikan dan
  peringatannya ikut ke layar. Berkas yang kamu pilih sendiri satu-satu tetap
  diterima apa adanya, karena itu keputusanmu, bukan tebakan skrip.
- **Checkpoint tahu folder keluaran dan isi subtitle.** Subtitle yang kamu
  perbaiki di tempat sekarang memicu render ulang, dan folder tujuan yang
  berbeda tidak lagi dianggap sudah selesai hanya karena klipnya ada di folder
  lain. Keputusan yang perlu disebut terus terang: **update ini membatalkan
  checkpoint lama sekali saja**, karena checkpoint lama tidak menyimpan dua
  hal itu, jadi klip lama tidak bisa dibuktikan masih benar. Berkas klip lama
  tidak dihapus oleh update; ia hanya tertimpa kalau klip yang sama memang
  dirender lagi ke folder yang sama. Sesudah ini versi aplikasi tidak lagi ikut
  di tanda tangan checkpoint, jadi update berikutnya tidak akan merender ulang
  semuanya hanya karena nomor versinya naik.
- **Metadata klip mengikuti kontrak bersama keluarga Ter.** Berkasnya menulis
  `schema_version` dan `version` yang nilainya sama-sama 1, plus `producer`,
  `video_file`, `subtitle_file`, dan `folder_name` bila datanya diketahui, dan
  kolom keluarga yang datanya memang ada (`titles`, `source_url`,
  `duration_sec`, `orientation`, `status`, `job_id`, `video_id`). Kolom lama
  tidak ada yang diganti nama atau dihapus. Tanpa kolom keluarga itu, metadata
  klip hanya terbaca sebagian oleh TerUpload dan tautan kreditnya hilang tanpa
  suara. Penulis JSON juga menolak `NaN`, yang bukan JSON yang sah.
- **Pembaca metadata TermuxTube tidak lagi diam.** Kedua nama versi diterima,
  jadi peringatan "versi lebih baru" sekarang benar-benar muncul untuk berkas
  `schema_version` juga. Dua nama versi yang nilainya berbeda ditolak dengan
  sebabnya, BOM UTF-8 diterima, `NaN` dan JSON rusak ditolak, `status: failed`
  dikenali tanpa peduli huruf besar-kecil, dan tipe kolom yang salah
  menghasilkan peringatan yang terlihat. Berkas lama tetap sah, dan metadata
  yang buruk tidak menggagalkan pekerjaan yang masih bisa jalan dari nama
  berkas — hanya judul dan kreditnya yang tidak dipakai.
- **Kabar broadcast berversi dan muat.** Semua payload sekarang membawa
  `payload_version` dan dipotong sebelum dikirim, bukan hanya kandidat.
  Batasnya dihitung dalam byte, karena judul Arab jauh lebih besar dalam byte
  daripada dalam huruf, dan payload besar tidak lagi dikirim dua kali sebagai
  JSON mentah plus base64. Pemotongan diakui lewat `payload_dipotong`; berkas
  lengkapnya tetap ada di disk.
- **Nilai yang ditulis dua kali sekarang dijaga tes.** Tes penjaga membaca sisi
  Kotlin, manifest, dan Gradle yang sungguhan, lalu membandingkannya dengan
  nilai yang dipakai skrip: action dan extra broadcast, state, versi aplikasi
  dan skrip dan penandanya, preset beserta rentangnya, profil, gaya caption,
  rasio, penyedia, folder hasil, serta subperintah dan argumen tiap perintah.
  Nama model Gemini bawaan hanya hidup di skrip, dan layar membacanya dari hasil
  Cek Kesiapan, jadi tidak ada salinan kedua yang bisa ketinggalan. (Sejak
  v1.3.0 tempatnya pindah ke modul bersama `ter_ai.py`; lihat di atas.)

Wake lock sengaja belum dibuat. Jalan yang benar adalah wake lock milik Termux
sendiri, tetapi pelepasannya belum bisa dibuktikan di tablet, dan skrip yang
dimatikan paksa bisa meninggalkan wake lock menyala atau justru melepas wake
lock pekerjaan lain. Untuk antrean banyak klip, colokkan pengisi daya dan
aktifkan Acquire wakelock di notifikasi Termux kalau tombolnya ada. Layar
aplikasinya bilang begitu juga.

## Dua hal yang perlu jujur disebut

**Hasil TermuxTube baru satu folder per film; hasil lama rata.** Hasil baru
selesai di `<judul> [<video_id>]/`, sedangkan hasil lama menulis
`<judul> [<video_id>].mkv` beserta `.id.srt` dan `.metadata.json`-nya langsung
di Downloads, jadi beberapa film berbagi folder yang sama. Pencarian hasil
mengerti keduanya, folder job sementara TermuxTube, dan folder video biasa yang
tidak pernah lewat TermuxTube. Kalau kamu cuma memberi folder yang isinya banyak
film, skrip memakai yang terbaru dan mengatakannya.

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
- Wake lock sendiri. Render panjang masih bergantung pada Termux yang tetap
  hidup di latar, seperti dijelaskan di bagian v1.1.0 di atas.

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

Singkatnya: `folder` saja boleh, atau `video` + `subtitle`. Hasil baru
TermuxTube memang satu folder per film, tetapi hasil lama rata di Downloads,
jadi pengirim yang tahu berkas persisnya sebaiknya tetap mengirim `video` dan
`subtitle` juga, bukan hanya `folder`, supaya tidak ada tebak-tebakan film mana
yang dimaksud.

Kalau extras-nya kosong atau polanya tidak lengkap, TerClipper menampilkan
pesan yang menyebut apa yang kurang, tetap terbuka di Beranda, dan tidak crash.
Bagian yang sampai tetap diisikan supaya tinggal dilengkapi. Path yang tidak
absolut ditolak dengan pesan. Tetapi path tidak ditolak hanya karena TerClipper
sendiri tidak bisa melihat berkasnya — penyimpanan Android bisa menyembunyikan
berkas dari aplikasi padahal Termux bisa membacanya, jadi Termux yang
memastikannya saat analisis dan skrip yang memberi error jelas kalau memang
tidak ada.

TermuxTube versi yang lebih baru sudah punya tombol membuka hasil di sini.
**Cari Hasil TermuxTube** dan isian path manual di Beranda tetap wajib ada,
karena TerClipper juga harus bisa mengklip video yang tidak pernah lewat
TermuxTube. Tombol antar-aplikasi itu sendiri belum pernah dicoba di tablet.

Contoh kode pengirim dan potongan `<queries>` yang dibutuhkan manifest
TermuxTube ada di [README-ANDROID.md](README-ANDROID.md).

## APK dan berkas biner di repo ini

APK diunggah pemilik repo sendiri lewat **Add file → Upload files** ke folder
[`releases/`](releases/), karena jalur GitHub yang dipakai agen hanya bisa
mengirim berkas teks UTF-8. Bukan soal izin, jalurnya memang teks saja.

APK v1.3.0: `TerClipper-v1.3.0-debug.apk`, 2.485.393 byte, SHA-256
`7b934ac49bd89bab2f2ef5187b3dbb3137d7deadd31736c486a691aff7c205e4`. Itu satu-
satunya berkas yang tinggal diunggah pemilik lewat **Add file → Upload files**
ke `releases/`; kodenya sendiri sudah sampai ke `main`. Sertifikat
penandatangannya `CN=TerClipper Debug, OU=Ulil, O=Ulil, C=ID` dengan sidik jari
SHA-256 `82b32bd39ad6dd0f157161fea8473e7a1a199a83af4159ea3c5d8292bf4a475b`, sama
persis dengan versi-versi sebelumnya yang diperiksa ulang dengan `apksigner`,
jadi APK ini bisa menimpa yang sudah terpasang tanpa uninstall dulu, dan ia
tetap tanpa izin INTERNET.

Satu hal soal build kali ini perlu disebut apa adanya. Daemon Gradle tidak bisa
jalan di mesin pengembangan karena memori bersama mesin itu sedang penuh oleh
pekerjaan lain — bukan karena kodenya — jadi APK ini dirakit dari komponen
toolchain yang sama: compiler Kotlin 2.4.21 untuk sumbernya, `aapt2` dengan
ID resource stabil dari build sebelumnya, `d8`, `zipalign`, lalu `apksigner`
dengan keystore yang sama. Pustaka dan resource-nya hasil Gradle v1.2.0 yang
tidak berubah, dan perbandingan berkas per berkas terhadap APK lama
membuktikannya: yang berbeda hanya manifest, dex proyek, `tc_main.py`, dan
`ter_ai.py` yang baru, sedangkan `resources.arsc` dan seluruh `res/` sama
persis. Tes unit Kotlin-nya juga dijalankan langsung dengan JUnit. Build Gradle
biasa tetap jalan yang benar begitu memorinya longgar, dan tidak ada yang
berubah di berkas build untuk mengakali keadaan ini.
Keystore debug-nya milik TerClipper sendiri, bukan punya TermuxTube, supaya
versi berikutnya bisa menimpa yang sudah terpasang. Keystore itu sendiri tidak
pernah naik ke repo.

Berkas biner yang **tidak** ikut naik ke GitHub:

- `gradle/wrapper/gradle-wrapper.jar` (Gradle bisa membuatkannya lagi dengan
  `gradle wrapper`)
- `debug.keystore` (sengaja, ini kunci penandatanganan; ia tidak pernah ada di
  riwayat repo ini)
- Artefak uji ujung ke ujung di `tests/artifacts/` — frame, sampul, ASS, dan
  ringkasan angkanya. Semuanya dibuat ulang oleh `tests/e2e_render.py`, dan
  angka yang penting sudah tertulis di README ini, jadi berkas antaranya tidak
  perlu terlacak.
- APK-nya sendiri, sampai pemilik mengunggahnya ke `releases/`

Ikon tidak lagi masuk daftar itu. Sejak v1.2.0 ikonnya vektor XML, jadi clone
repo ini hanya kekurangan wrapper jar dan keystore debug untuk bisa di-build,
bukan lagi gambar yang tidak bisa dibuat ulang dari sumbernya.

Paket zip rilis yang dibagikan terpisah berisi APK final beserta sumbernya
termasuk wrapper jar, jadi zip itu yang lengkap. Zip itu tetap tanpa
keystore, tanpa folder build, dan tanpa rahasia apa pun.

## Yang sudah dibuktikan, dan yang belum

Sudah dibuktikan di mesin pengembangan:

- 116 tes Python lolos lewat `unittest discover`: 96 yang lama (51 tes awal,
  30 tes perbaikan v1.1.0, 15 tes penjaga nilai duplikat) plus 20 tes v1.3.0.
  Yang baru menuntut kabar keluarga ujung ke ujung dengan `am` tiruan —
  analisis dan render selesai, kegagalan analisis, render kosong yang
  dikabarkan gagal, cek kesiapan dan pencarian yang tidak ikut persen, payload
  kecil walau pekerjaannya besar, dan kabar yang gagal tanpa menjatuhkan
  pekerjaan — lalu sakelar konfigurasi yang benar-benar mengubah penyedia dan
  model usulan momen dengan transport tiruan, argumen penyedia lama yang
  diabaikan dengan pesan, limit yang berhenti dengan pilihan dan tidak mencoba
  penyedia kedua, checkpoint yang selamat dari kenaikan versi, key yang tidak
  muncul di URL, payload, log, pesan error, `repr`, maupun argv broadcast,
  salinan `ter_ai.py` yang sama persis, dan shell deploy dari `TermuxRunner.kt`
  yang dijalankan sungguhan untuk deploy baru, modul lama yang dicadangkan,
  modul lebih baru yang tidak ditimpa, dan skrip tablet lebih baru yang
  membatalkan semuanya. Jalur checkpoint-nya dicoba ujung ke
  ujung di `cmd_render` sungguhan — render, ulangi, perbaiki subtitle di tempat,
  ganti folder tujuan — dengan ffmpeg dan ffprobe yang dipalsukan, jadi yang
  terbukti keputusan checkpoint-nya, bukan kecepatan render-nya. Penjaga
  duplikatnya juga dicoba dengan sengaja merusak rentang preset dan nama extra
  broadcast di salinan Kotlin, dan dua-duanya memang menggagalkan tes.
- 17 tes unit Kotlin lolos, dijalankan dengan JUnit: 15 yang lama, dengan tes
  riwayat pekerjaan yang sekarang juga menuntut cek kesiapan dan pencarian
  tidak ikut persen, plus dua untuk penyedia bersama dari Cek Kesiapan dan
  analisis yang tidak lagi mengirim penyedia atau model.
- Dua render ffmpeg sungguhan berhasil ujung ke ujung, dan dijalankan ulang
  untuk v1.3.0 sampai "SEMUA BUKTI E2E LOLOS". Klip film profil Film
  pada preset Reels keluar 1080x1920, dari kandidat 40,4 detik jadi 35,0 detik
  sesudah jeda mati dibuang. Klip profil Dokumentasi pada preset X keluar
  1920x1080, dari 49,6 detik jadi 41,5 detik. Antrean yang berisi satu kandidat
  rusak juga terbukti tetap menyelesaikan klip yang sehat. Artefaknya tidak
  lagi terlacak di repo; menjalankan `tests/e2e_render.py` membuat ulang
  ringkasan dan gambarnya di `tests/artifacts/`.
- APK final terverifikasi sebagai berkas: ukuran, SHA-256, paket/versi/minSdk
  dan daftar izinnya lewat `aapt2` (tanpa INTERNET), tanda tangan lewat
  `apksigner`, serta `tc_main.py` dan `ter_ai.py` di dalam APK dengan hash yang
  sama persis seperti sumbernya. Cara merakitnya kali ini dijelaskan di bagian
  APK di atas, karena daemon Gradle-nya tidak kebagian memori.

**Belum terverifikasi di tablet sama sekali.** Belum ada yang memasang APK ini
di tablet ulil, jadi belum terbukti: izin RUN_COMMAND dan penyebaran skripnya
jalan, ffmpeg Termux punya libass dan filter yang dibutuhkan, font-nya ketemu,
panggilan Gemini atau OpenRouter sungguhan berhasil dengan key di Termux,
broadcast kabarnya sampai ke aplikasi (termasuk saat proses aplikasi sudah
dimatikan Android), kabar `FAMILY_EVENT` membangunkan TerIntegrasi yang
prosesnya sudah dimatikan, deploy sungguhan ke `~/.ter-family/`, dan perilaku
limit 429 yang sebenarnya, kecepatan render-nya di tablet, dan apakah klip
hasil bisa dibuka serta dibagikan dari `Movies/TerClipper`. Video uji di mesin pengembangan juga video
buatan, bukan film Arab sungguhan, jadi rasa caption dan potongan jedanya pada
dialog asli belum ada yang menonton.

Itu sebabnya urutan uji pertama di atas dimulai dari Cek Kesiapan dan satu klip
pendek. Hasil Cek Kesiapan di tablet adalah bukti pertama yang menentukan.

Uji terkecil khusus v1.3.0, sesudah itu: pindahkan sakelar penyedia AI di
TerIntegrasi, tutup TerIntegrasi, lalu jalankan satu analisis dan satu klip
pendek di TerClipper. Pengaturan TerClipper harus menyebut penyedia yang baru
sesudah Cek Kesiapan, dan log TerIntegrasi harus memuat pekerjaan itu sekali,
bertanda "kabar langsung", tanpa catatan kedua sesudah pemindaian berkas.
Cek kesiapan dan pencarian hasil tidak boleh menggerakkan persennya.

## Struktur dan build

```
app/src/main/java/com/ulil/terclipper/   UI Views/Kotlin polos, empat layar
  TerDesign.kt                            warna dan bentuk bersama keluarga Ter
app/src/main/assets/scripts/tc_main.py   skrip Termux TerClipper
app/src/main/assets/scripts/ter_ai.py    modul bersama keluarga Ter, salinan persis
app/src/test/                            tes unit Kotlin
tests/test_tc_main.py                    tes Python, tanpa jaringan
tests/test_perbaikan_110.py              tes perbaikan audit v1.1.0
tests/test_kontrak_duplikat.py           penjaga nilai Kotlin lawan Python
tests/test_kabar_dan_ai_130.py           kabar keluarga, sakelar AI, deploy modul
tests/e2e_render.py                      render ffmpeg sungguhan, lambat
SPEC.md                                  spesifikasi awal dari ulil
README-ANDROID.md                        kontrak intent dan catatan build
```

Skripnya hanya memakai stdlib: ffmpeg lewat subprocess, tanpa SDK dan tanpa
pip. Yang dulu satu berkas sekarang dua, dan yang kedua bukan milik
TerClipper — `ter_ai.py` disalin apa adanya dari modul bersama keluarga Ter,
jadi memperbaikinya berarti memperbaikinya di sana lalu menyalinnya lagi.
Deploy menolak jalan kalau salah satu berkas hilang dari APK.

Build-nya Gradle 9.3.1, AGP 9.1.1, JDK 21, Kotlin 2.4.21. Catatan lengkap soal
patokan versi dan cache ada di [README-ANDROID.md](README-ANDROID.md). Ingat
bahwa clone repo ini butuh wrapper jar dan keystore debug dulu sebelum bisa
di-build,
seperti dijelaskan di atas.

Tes Python bisa dijalankan tanpa jaringan dan tanpa key sungguhan:

```
python3 -m unittest discover -s tests -v
```
