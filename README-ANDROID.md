# TerClipper — sisi Android

Aplikasi `com.ulil.terclipper` (versionName 1.3.0, versionCode 4, minSdk 24,
targetSdk 37, ikon keluarga Ter dengan gunting kecil) yang mengantar pengguna dari
hasil TermuxTube — atau video lain bersubtitle bertimestamp — ke klip pendek.
Pekerjaan beratnya tetap di Termux: aplikasi ini tidak punya izin INTERNET,
tidak pernah meminta atau menyimpan API key, dan tidak mengunggah apa pun.
AI hanya mengusulkan momen; pengguna yang memilih, menyunting, dan menekan
unggah di aplikasi resmi.

UI-nya Views/Kotlin polos dari kode (tanpa Compose, tanpa pustaka JSON atau
jaringan), empat langkah: Beranda → Atur → Momen → Hasil. Perintah ke Termux
memakai pola RUN_COMMAND yang sama seperti TermuxTube.

Rupanya sejak v1.2.0 sistem desain bersama keluarga Ter, satu sumbernya di
`TerDesign.kt`: latar `#07130E` bercahaya hijau, kartu kaca, gradasi
`#C6F432` ke `#2DD4C4`. Tata letaknya khusus tablet — landscape lebar
(840dp ke atas) memakai rel navigasi kiri dan isi dua kolom, portrait dan
jendela sempit memakai navigasi bawah mengambang. Memutar tablet membuat ulang
activity, dan keadaannya ada di `Store`, jadi tidak ada yang hilang. Ikonnya
vektor XML murni di `drawable/` plus `mipmap-anydpi` untuk Android sebelum
ikon adaptif, sehingga repo tidak butuh berkas gambar biner.

## Kontrak integrasi TermuxTube

TermuxTube versi yang lebih baru sudah punya tombol membuka hasil di
TerClipper, dan sisi penerimanya stabil di sini. Tombol itu belum pernah
dicoba di tablet. "Cari Hasil TermuxTube" dan isian path manual di Beranda
wajib tetap ada, karena TerClipper juga harus bisa mengklip video yang tidak
pernah lewat TermuxTube.

- **Action:** `com.ulil.terclipper.OPEN_RESULT`, category `DEFAULT`,
  activity exported (`MainActivity`, `singleTop`, jadi `onNewIntent` juga
  ditangani saat aplikasi sudah terbuka).
- **Paket:** pengirim disarankan `setPackage("com.ulil.terclipper")`.
- **Extras String**, semua opsional, tetapi minimal satu pola harus lengkap:

  | Extra | Isi | Keterangan |
  |---|---|---|
  | `folder` | path absolut folder hasil | pola yang diutamakan |
  | `video` | path absolut berkas video | harus berpasangan dengan `subtitle` |
  | `subtitle` | path absolut subtitle bertimestamp | harus berpasangan dengan `video` |
  | `title` | judul untuk tampilan | opsional |

  Hasil baru TermuxTube satu folder per film, tetapi hasil lama rata di
  Downloads (beberapa film berbagi folder yang sama, nama dasar
  `<judul> [<video_id>]`), jadi pengirim yang tahu berkas persisnya sebaiknya
  tetap mengirim `video` dan `subtitle` juga, bukan hanya `folder`.
  TerClipper meneruskan ketiganya ke `analyze`; kalau hanya folder yang
  diberikan dan isinya banyak film, skrip memakai yang terbaru. Nama generik
  seperti `translated.id.srt` dan `metadata.json` polos hanya dipakai skrip
  bila pasangan pekerjaannya terbukti, jadi mengirim path persis juga
  menghindarkan pengguna dari penolakan yang sebenarnya benar.
- **Data URI** juga diterima. `file://` ke folder atau berkas video
  diperlakukan sama seperti extras-nya (dibedakan dari ekstensinya: mp4,
  mkv, webm, mov, avi, m4v, ts = video; srt, ass, ssa, vtt = subtitle;
  selain itu folder). `content://` tidak bisa memberi path yang bisa dibaca
  Termux, jadi TerClipper bilang terus terang dan mengarahkan pengguna ke
  "Cari Hasil TermuxTube" atau isian path manual.
- **Bila tidak sah:** extras kosong atau pola tidak lengkap (misalnya video
  tanpa subtitle dan tanpa folder) menampilkan pesan yang menyebut apa yang
  kurang, aplikasi tetap terbuka di Beranda, tidak crash. Bagian yang sampai
  tetap diisikan supaya pengguna tinggal melengkapi. Path yang tidak absolut
  ditolak dengan pesan. Tetapi path **tidak** ditolak hanya karena
  TerClipper sendiri tidak bisa melihat berkasnya — penyimpanan Android bisa
  menyembunyikan berkas dari aplikasi padahal Termux bisa membacanya. Path-nya
  diterima apa adanya dengan catatan bahwa Termux yang akan memastikannya
  saat analisis, dan skrip yang memberi error jelas kalau memang tidak ada.
- **Bila sah:** sumber terpilih langsung terisi, tersimpan seperti pilihan
  manual, dan pengguna dibawa ke layar pengaturan klip.

Contoh pengirim di TermuxTube:

```kotlin
fun openInTerClipper(
    context: Context,
    folder: String?,
    video: String?,
    subtitle: String?,
    title: String?,
): Boolean {
    val intent = Intent("com.ulil.terclipper.OPEN_RESULT").apply {
        setPackage("com.ulil.terclipper")
        addCategory(Intent.CATEGORY_DEFAULT)
        folder?.takeIf { it.isNotBlank() }?.let { putExtra("folder", it) }
        video?.takeIf { it.isNotBlank() }?.let { putExtra("video", it) }
        subtitle?.takeIf { it.isNotBlank() }?.let { putExtra("subtitle", it) }
        title?.takeIf { it.isNotBlank() }?.let { putExtra("title", it) }
    }
    // Belum terpasang = bilang terus terang, bukan tombol palsu.
    if (context.packageManager.resolveActivity(intent, 0) == null) return false
    return try {
        context.startActivity(intent)
        true
    } catch (_: ActivityNotFoundException) {
        false
    }
}

fun terClipperInstalled(context: Context): Boolean = try {
    context.packageManager.getPackageInfo("com.ulil.terclipper", 0)
    true
} catch (_: Exception) {
    false
}
```

Supaya pemeriksaan itu bekerja di Android 11 ke atas, TermuxTube butuh
potongan `<queries>` ini di manifest-nya:

```xml
<queries>
    <package android:name="com.ulil.terclipper" />
    <intent>
        <action android:name="com.ulil.terclipper.OPEN_RESULT" />
    </intent>
</queries>
```

Kalau TerClipper belum terpasang, TermuxTube sebaiknya menyembunyikan
tombolnya atau menampilkannya mati dengan keterangan "TerClipper belum
terpasang" — jangan tombol yang kelihatan jalan padahal tidak membuka apa
pun.

TerClipper juga menerima `ACTION_SEND` dan `ACTION_VIEW` untuk `video/*`
dari aplikasi lain. URI-nya diterjemahkan ke path sebisa mungkin; kalau tidak
bisa, pengguna diminta mengisi path manual.

## Cara deploy skrip bekerja

Tombol "Sebarkan Skrip" membaca daftar berkas dari `assets/scripts/` saat
runtime (`list("scripts")`, menyaring `__pycache__` dan `.pyc`), jadi modul
pendamping boleh bertambah tanpa mengubah kode Android. Sejak v1.3.0 isinya
`tc_main.py` dan `ter_ai.py`, modul bersama keluarga Ter yang salinannya sama
persis di tiap aplikasi, dan deploy menolak jalan kalau salah satunya hilang
dari APK.

Polanya sama seperti TermuxTube, dan deploy jalan di terminal yang kelihatan
karena hasilnya perlu dibaca manusia:

1. Periksa `~/terclipper/.terclipper-scripts-version` dulu, sekalian
   `TER_AI_VERSION` modul bersama yang sudah ada di `~/.ter-family/`. Kalau
   versi skrip di tablet lebih baru daripada paket aplikasi (1.3.0), seluruh
   deploy dibatalkan sebelum satu berkas pun diubah.
2. Cadangkan berkas lama ke `~/terclipper/backup-<stempel-waktu>/`.
3. Pasang tiap berkas dari muatan gzip+Base64 lewat berkas sementara lalu
   `mv`, `chmod +x`, dan laporkan ukurannya.
4. Sebarkan `ter_ai.py` ke `~/.ter-family/`. Modul tablet yang lebih baru,
   dari aplikasi Ter lain, dilewati dengan pesan `[LEWATI]` dan tidak
   menggagalkan deploy TerClipper; yang lebih tua atau sama dicadangkan ke
   `~/.ter-family/backup-<stempel>/` dulu, lalu ditulis lewat berkas
   sementara. `tc_main.py` mencari `~/.ter-family/` lebih dulu dan salinan di
   `~/terclipper/` cuma jaring pengaman.
5. Penanda versi hanya ditulis kalau semua berkas berhasil.

Shell deploy itu dijalankan sungguhan oleh tes Python, yang mengambilnya dari
`TermuxRunner.kt` sendiri: deploy baru, modul lama yang dicadangkan, modul
lebih baru yang tidak ditimpa, dan skrip tablet lebih baru yang membatalkan
semuanya.

Perintah job (`discover`, `analyze`, `render`, `selftest`) jalan di latar
lewat `bash -lc 'exec python3 "$HOME/terclipper/tc_main.py" "$@"'` dengan
argumen sebagai **array** `RUN_COMMAND_ARGUMENTS`, persis seperti
TermuxRunner TermuxTube. Karena itu `--edits-json` yang berisi tanda kutip
dan apostrof dari teks pengguna tidak melewati pengutipan shell sama sekali;
tidak ada yang perlu di-escape dan tidak ada yang bisa pecah. Shell login
dipakai supaya lingkungan Termux pengguna ikut terbaca — di sanalah API key
tinggal. Pending intent hasil RUN_COMMAND jadi jaring pengaman kalau skrip
mati sebelum sempat mengirim broadcast (misalnya skrip belum disebarkan).

Broadcast `com.ulil.terclipper.JOB_STATUS` diterima dua jalur: penerima di
manifest dan penerima dinamis `RECEIVER_EXPORTED`. Kabar dobel disaring di
penyimpanan. `payload_b64` dibaca lebih dulu, `payload_json` jadi cadangan.

Sejak v1.1.0 tiap payload membawa `payload_version` dan dipotong sebelum
dikirim, bukan hanya kandidat. Batasnya byte UTF-8, dan payload besar hanya
lewat `payload_b64` dengan `payload_json` kosong, karena mengirim JSON yang
sama dua kali menggandakan baris perintah `am` tanpa menambah apa pun.
Penerima v1.0.0 pun sudah membaca base64 lebih dulu, jadi bentuk ini tetap
terbaca aplikasi lama. Nama action, extra, state, preset, profil, gaya
caption, rasio, versi, dan argumen perintah dijaga
`tests/test_kontrak_duplikat.py`, yang membaca Kotlin, manifest, dan Gradle
sungguhan lalu membandingkannya dengan nilai skrip.

`tc_main.py` sekarang mengirim broadcast itu secara eksplisit, dengan
`-p com.ulil.terclipper` pada `am broadcast`. Itu penting, karena broadcast
implisit tidak membangunkan penerima manifest kalau Android sudah mematikan
proses aplikasinya, jadi kabar selesai atau error bisa hilang begitu saja
padahal penerimanya siap. Kalau bentuk eksplisit itu gagal di Termux tertentu
(kode keluar `am` bukan nol, atau perintahnya melempar), skrip mencoba sekali
lagi bentuk implisit lama yang ditangkap penerima dinamis saat aplikasi
terbuka. Apa pun hasilnya, broadcast tidak pernah menjatuhkan pekerjaan yang
dikabarkannya: status yang sama sudah tercetak sebagai satu baris JSON ke
stdout, dan pending intent RUN_COMMAND tetap jadi jaring pengaman terakhir.
Tiga keadaan itu — eksplisit berhasil, eksplisit gagal lalu jatuh ke implisit,
dan `am` tidak ada sama sekali — punya tes Python sendiri dengan `am` palsu.
Yang belum terbukti adalah broadcast sungguhannya di tablet.

Sejak v1.3.0 kabar itu ada kabar keduanya, dan yang kedua bukan urusan
aplikasi ini: `tc_main.py` mengirim `id.ulil.terintegrasi.FAMILY_EVENT`
langsung ke TerIntegrasi lewat `FamilyReporter` di modul bersama, karena
broadcast ke paket sendiri memang tidak diantarkan Android ke aplikasi lain.
Pemetaannya di sisi pengirim — `candidates` jadi `done`/`analysis`, render
`done`/`render` dengan folder dan klipnya, `error` jadi `failed`, `selftest`
jadi `info`, `discover` tidak dikirim — dan `JOB_STATUS` tidak berubah.
Satu-satunya kolom baru di payload lama adalah `job_kind` aditif, yang dipakai
`JobHistory` supaya cek kesiapan dan pencarian, termasuk error-nya, tidak ikut
persen keberhasilan Beranda.

Penyedia AI juga bukan urusan layar ini lagi. `ClipSettings` tidak punya
penyedia atau model, `TcCommands.analyze` tidak mengirim `--provider` atau
`--model`, dan pilihan lama di SharedPreferences tidak dibaca. Layar Pengaturan
menampilkan `AiShared.parse(store.selftestJson)` — penyedia, model, asalnya,
ada tidaknya key, versi modul — plus kapan itu terbaca, karena tulisan itu bisa
ketinggalan sakelar yang baru dipindah sedangkan pekerjaannya selalu membaca
yang paling baru. Tombol **Buka TerIntegrasi** mengantar ke sakelarnya; paket
`id.ulil.terintegrasi` karena itu ada di `<queries>`, dan itu satu-satunya
alasan ia di sana.

Keadaan terakhir (tahap/persen, daftar discover, kandidat, centang,
suntingan, hasil, layar terakhir) disimpan di SharedPreferences tiap ada
perubahan dan dipulihkan saat aplikasi dibuka.

## Loading yang jujur

Persen yang tampil hanya dari broadcast skrip. Saat render ada dua bilah
nyata — klip ini (`clip_percent` dari ffmpeg, label "Klip 2 dari 3") dan
keseluruhan antrean (`overall_percent`). Tahap yang tidak bisa diukur
(`indeterminate`, misalnya menunggu AI atau membaca subtitle) menampilkan
indikator menunggu, keterangan sedang menunggu apa, dan penghitung waktu yang
berdetak sendiri di aplikasi, tanpa persen karangan. Kalau status terakhir
"running" tetapi sudah lama tidak ada kabar, layar bilang "belum ada kabar
baru sejak …" dan sesudah lima menit menawarkan membuka kunci tombol,
bukannya berpura-pura masih jalan. Selesai, selesai-sebagian, dan error
tampil berbeda dengan pesan skrip apa adanya.

## Batas pemilih berkas

Termux hanya bisa membaca path filesystem sungguhan, sedangkan pemilih berkas
Android (SAF) memberi URI `content://`. Aplikasi menerjemahkannya sebisa
mungkin: penyimpanan utama lewat DocumentsProvider (`primary:…` →
`/storage/emulated/0/…`), dokumen media, dan kolom `DATA` MediaStore. Berkas
di folder Unduhan versi baru atau penyimpanan awan sering tidak memberi path
yang sah; dalam keadaan itu aplikasi bilang terus terang dan isian path teks
dengan contoh yang dipakai. Tidak ada tombol palsu.

Membuka dan membagikan klip hasil memakai URI MediaStore sebagai jalur utama,
karena klipnya dibuat Termux di penyimpanan bersama (`Movies/TerClipper`),
bukan oleh aplikasi ini. Kalau MediaStore belum tahu berkasnya, aplikasi
minta pemindaian dulu; FileProvider hanya cadangan kalau berkasnya memang
terbaca. Sampul klip ditampilkan hanya kalau gambarnya benar terbaca —
kalau izin penyimpanan menghalangi, path-nya saja yang tampil, bukan kotak
gambar rusak. Izin baca video/gambar diminta di layar Hasil, dan tanpa izin
itu pun salin path tetap jalan.

## Yang sengaja belum ada

Unggah otomatis, OAuth/token/cookie, layanan aksesibilitas, rotasi API key,
FreeLLMAPI, auto-reframe wajah, split-screen pembicara, B-roll/SFX otomatis,
musik bawaan, dan wake lock sendiri. Wake lock ditunda karena pelepasannya
belum bisa dibuktikan di tablet; skrip yang dimatikan paksa bisa meninggalkan
wake lock menyala atau melepas wake lock pekerjaan lain, jadi layar meminta
pengguna mengaktifkan Acquire wakelock Termux untuk antrean panjang. UI tidak mengklaim satu pun dari itu. Sunting caption per
baris penuh juga belum; koreksi kata ("salah = benar") per kandidat yang ada
di v1.

Soal timing caption: waktu tiap baris subtitle persis dari ucapannya, tetapi
pembagian kata di dalam baris itu perkiraan proporsional. TermuxTube tidak
pernah menyimpan waktu per kata bahasa Indonesia, jadi aplikasi tidak
berpura-pura caption-nya sepersis itu.

## Build

Gradle 9.3.1, AGP 9.1.1, JDK 21, Kotlin 2.4.21 (dipatok lewat plugin compose
di akar yang tidak diterapkan ke modul app, karena Kotlin bawaan AGP 2.2.10
tidak ada di cache VM). Beberapa dependensi transitif `core-ktx` juga dipatok
ke versi yang ada di cache. Keystore debug milik TerClipper sendiri ada di
`debug.keystore` proyek, bukan punya TermuxTube.
