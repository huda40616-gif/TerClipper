# Rilis TerClipper

Folder ini tempat APK TerClipper yang siap dipasang.

APK-nya diunggah pemilik repo sendiri lewat halaman GitHub, karena jalur
GitHub yang dipakai agen hanya bisa mengirim berkas teks UTF-8, sedangkan
APK itu biner. Caranya: buka folder ini di GitHub, tekan **Add file →
Upload files**, pilih berkas APK-nya, lalu commit. Kodenya sendiri tidak
menunggu langkah itu; kode v1.3.0 sudah ada di `main`.

Rilis sekarang: `TerClipper-v1.3.0-debug.apk` (versi 1.3.0, versionCode 4,
2.485.393 byte, SHA-256
`7b934ac49bd89bab2f2ef5187b3dbb3137d7deadd31736c486a691aff7c205e4`).
Itu satu-satunya berkas yang tinggal diunggah sendiri. Tanda tangannya sama
dengan versi-versi sebelumnya, jadi tidak perlu uninstall dulu, dan
checkpoint render tidak batal hanya karena nomor versinya naik.

Versi ini menyambungkan TerClipper ke fondasi keluarga Ter: kabar langsung
`FAMILY_EVENT` ke TerIntegrasi di samping `JOB_STATUS` lama yang tidak
berubah, dan penyedia serta model AI dari sakelar bersama TerIntegrasi lewat
modul `ter_ai.py`, jadi pemilih penyedia di Pengaturan berhenti memilih.
Perilaku klipnya tidak berubah. Belum ada yang terverifikasi di tablet;
README utama menyebut persis apa yang sudah terbukti di mesin pengembangan,
apa yang belum, dan kenapa APK kali ini dirakit dari komponen toolchain yang
sama ketika daemon Gradle tidak kebagian memori.

Kalau folder ini belum berisi APK itu, berarti unggahannya belum dilakukan;
kode sumbernya tetap lengkap di repo ini sejauh berkas teksnya, dan README
utama menyebut berkas biner apa saja yang tidak ikut naik.
