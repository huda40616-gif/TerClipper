package com.ulil.terclipper

import android.app.PendingIntent
import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.provider.Settings
import android.util.Base64
import androidx.core.content.ContextCompat
import java.io.ByteArrayOutputStream
import java.util.zip.GZIPOutputStream

sealed class Launch {
  data class Ok(val title: String, val message: String, val preview: String) : Launch()
  data class Fail(
    val title: String,
    val message: String,
    val preview: String,
    val needsPermission: Boolean = false,
    val needsTermux: Boolean = false,
  ) : Launch()
}

data class TermuxStatus(
  val installed: Boolean,
  val apiInstalled: Boolean,
  val hasPermission: Boolean,
  val version: String?,
)

/**
 * Semua perintah TerClipper ke Termux lewat RUN_COMMAND resmi, dengan pola
 * yang sama seperti TermuxTube: intent ke RunCommandService, argumen sebagai
 * array, dan pending intent hasil akhir sebagai jaring pengaman kalau
 * broadcast status tidak pernah datang.
 *
 * Tanda § di skrip shell bawah adalah tanda dolar milik shell, diganti oleh
 * [shell] sebelum dikirim, supaya tidak tertukar dengan interpolasi Kotlin.
 */
object TermuxRunner {
  const val TERMUX_PACKAGE = "com.termux"
  const val TERMUX_API_PACKAGE = "com.termux.api"
  const val FDROID_TERMUX_URL = "https://f-droid.org/packages/com.termux/"
  const val PERMISSION_RUN_COMMAND = "com.termux.permission.RUN_COMMAND"
  const val ACTION_JOB_STATUS = "com.ulil.terclipper.JOB_STATUS"

  private const val ACTION_RUN_COMMAND = "com.termux.RUN_COMMAND"
  private const val RUN_COMMAND_SERVICE = "com.termux.app.RunCommandService"
  private const val TERMUX_HOME = "/data/data/com.termux/files/home"
  private const val TERMUX_SHELL = "/data/data/com.termux/files/usr/bin/bash"

  /** Versi paket skrip yang dibawa aplikasi ini. Deploy menulisnya ke
   *  ~/terclipper/.terclipper-scripts-version dan menolak menimpa yang lebih baru. */
  const val SCRIPTS_VERSION = "1.3.0"
  const val SCRIPTS_DIR = "terclipper" // relatif terhadap rumah Termux

  const val ALLOW_EXTERNAL_CMD =
    "mkdir -p ~/.termux && (grep -q '^allow-external-apps' ~/.termux/termux.properties 2>/dev/null && sed -i 's/^allow-external-apps.*/allow-external-apps = true/' ~/.termux/termux.properties || echo 'allow-external-apps = true' >> ~/.termux/termux.properties) && termux-reload-settings"

  private fun shell(raw: String): String = raw.trimIndent().replace('§', '$')

  fun newJobId(prefix: String): String {
    val stamp = java.text.SimpleDateFormat("yyyyMMdd-HHmmss", java.util.Locale.US)
      .format(java.util.Date())
    return "tc-$prefix-$stamp-${(1000..9999).random()}"
  }

  fun checkStatus(context: Context): TermuxStatus {
    val pm = context.packageManager
    fun info(pkg: String) = try {
      if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
        pm.getPackageInfo(pkg, PackageManager.PackageInfoFlags.of(0))
      } else {
        @Suppress("DEPRECATION") pm.getPackageInfo(pkg, 0)
      }
    } catch (_: Exception) { null }

    val termux = info(TERMUX_PACKAGE)
    return TermuxStatus(
      installed = termux != null,
      apiInstalled = info(TERMUX_API_PACKAGE) != null,
      hasPermission = ContextCompat.checkSelfPermission(context, PERMISSION_RUN_COMMAND) ==
        PackageManager.PERMISSION_GRANTED,
      version = termux?.versionName,
    )
  }

  fun openAppSettings(context: Context) {
    try {
      context.startActivity(
        Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS).apply {
          data = Uri.fromParts("package", context.packageName, null)
          addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        },
      )
    } catch (_: Exception) { }
  }

  fun openTermux(context: Context): Boolean = try {
    val i = context.packageManager.getLaunchIntentForPackage(TERMUX_PACKAGE) ?: return false
    context.startActivity(i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)); true
  } catch (_: Exception) { false }

  /** TerIntegrasi memegang sakelar penyedia AI bersama; TerClipper hanya
   *  mengantar ke sana. Paketnya disebut di <queries> manifest supaya
   *  Android 11+ tidak menyembunyikannya. */
  const val TERINTEGRASI_PACKAGE = "id.ulil.terintegrasi"

  fun openTerIntegrasi(context: Context): Boolean = try {
    val i = context.packageManager.getLaunchIntentForPackage(TERINTEGRASI_PACKAGE)
      ?: return false
    context.startActivity(i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)); true
  } catch (_: Exception) { false }

  fun openFDroid(context: Context): Boolean = try {
    context.startActivity(
      Intent(Intent.ACTION_VIEW, Uri.parse(FDROID_TERMUX_URL))
        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
    ); true
  } catch (_: Exception) { false }

  /** Nama berkas skrip di assets saat runtime. Daftarnya sengaja tidak
   *  ditulis di kode: agen skrip boleh menambah modul tc_*.py kapan pun. */
  fun assetScriptNames(context: Context): List<String> =
    (context.assets.list("scripts") ?: emptyArray())
      .filter { name ->
        name.isNotBlank() && !name.startsWith(".") && !name.endsWith(".pyc") &&
          name != "__pycache__"
      }
      .sorted()

  /**
   * Jalankan tc_main.py. Lewat bash login supaya lingkungan Termux pengguna
   * ikut terbaca (di sanalah API key tinggal), tetapi argumennya tetap array
   * utuh lewat "$@", jadi spasi di path atau watermark tidak merusak apa pun.
   * Kalau skripnya belum disebarkan, bash keluar dengan pesan jelas dan
   * pending intent membawanya kembali ke aplikasi.
   */
  fun runScript(
    context: Context,
    jobId: String,
    what: String,
    args: List<String>,
    successTitle: String,
    successMessage: String,
  ): Launch {
    Store(context).rememberPending(jobId, what)
    val wrapper = shell(
      """
      if [ ! -f "§HOME/$SCRIPTS_DIR/tc_main.py" ]; then
        echo "Skrip TerClipper belum ada di ~/terclipper/. Tekan tombol Sebarkan Skrip di aplikasi dulu." >&2
        exit 3
      fi
      exec python3 "§HOME/$SCRIPTS_DIR/tc_main.py" "§@"
      """,
    )
    return dispatch(
      context = context,
      arguments = (listOf("-lc", wrapper, "terclipper") + args).toTypedArray(),
      background = true,
      successTitle = successTitle,
      successMessage = successMessage,
      preview = TcCommands.preview(args),
      jobId = jobId,
    )
  }

  /**
   * Sebarkan semua skrip dari assets/scripts/ ke ~/terclipper/, lalu modul
   * bersama ter_ai.py ke ~/.ter-family/ (lihat [deploySharedModule]).
   *
   * Polanya sama seperti TermuxTube: periksa versi dulu sebelum satu berkas
   * pun diubah, tolak seluruh deploy kalau skrip di tablet lebih baru,
   * cadangkan berkas lama dengan stempel waktu, pasang lewat berkas sementara
   * lalu mv. Muatan gzip+Base64 supaya satu argumen perintah tetap kecil.
   * Deploy jalan di terminal yang kelihatan, karena hasilnya memang perlu
   * dibaca manusia; perintah job yang jalan di latar.
   */
  fun deployScripts(context: Context): Launch {
    val names = try {
      assetScriptNames(context)
    } catch (e: Exception) {
      return Launch.Fail(
        "Skrip di Aplikasi Tidak Terbaca",
        "Aplikasi tidak bisa membaca assets/scripts/ (${e.localizedMessage ?: e.javaClass.simpleName}). Tidak ada yang dikirim ke Termux.",
        "deploy assets/scripts/* -> ~/terclipper/",
      )
    }
    if (names.isEmpty() || "tc_main.py" !in names || "ter_ai.py" !in names) {
      return Launch.Fail(
        "Skrip Belum Ada di APK Ini",
        "APK ini belum membawa tc_main.py beserta modul bersama ter_ai.py" +
          (if (names.isEmpty()) " (assets/scripts/ kosong)" else " (isinya: ${names.joinToString(", ")})") +
          ". Ini build yang belum lengkap; pakai APK finalnya.",
        "deploy assets/scripts/* -> ~/terclipper/",
      )
    }
    val payloads = try {
      names.map { name ->
        name to gzipBase64(context.assets.open("scripts/$name").use { it.readBytes() })
      }
    } catch (e: Exception) {
      return Launch.Fail(
        "Skrip Gagal Dibaca",
        "Salah satu skrip di assets tidak terbaca (${e.localizedMessage ?: e.javaClass.simpleName}). Tidak ada yang dikirim.",
        "deploy assets/scripts/* -> ~/terclipper/",
      )
    }

    val script = buildString {
      appendLine(deployPreamble())
      payloads.forEach { (name, _) -> appendLine("check_existing '${shellSafe(name)}'") }
      appendLine(deployGate())
      payloads.forEach { (name, payload) -> appendLine("install_script '${shellSafe(name)}' '$payload'") }
      appendLine(deployEpilogue(names.size))
    }
    val result = dispatch(
      context = context,
      arguments = arrayOf("-lc", script),
      background = false,
      successTitle = "Sebarkan Skrip $SCRIPTS_VERSION Terkirim",
      successMessage = "Termux memeriksa versi yang sudah ada dulu. Skrip tablet yang lebih baru " +
        "tidak akan ditimpa, berkas lama dicadangkan dengan stempel waktu, dan hasilnya tampil " +
        "di terminal Termux. Modul bersama keluarga Ter ikut disebarkan ke ~/.ter-family/, " +
        "kecuali tablet sudah punya yang lebih baru dari aplikasi lain. Sesudah itu tekan " +
        "Cek Kesiapan untuk memastikan.",
      preview = "deploy ${names.joinToString(", ")} -> ~/terclipper/",
      jobId = null,
    )
    if (result is Launch.Ok) Store(context).deploySentVersion = SCRIPTS_VERSION
    return result
  }

  private fun shellSafe(name: String): String = name.filter { it.isLetterOrDigit() || it in "._-" }

  private fun deployPreamble() = shell(
    """
    set -u
    TC_NEW_VERSION="$SCRIPTS_VERSION"
    TC_DIR="§HOME/$SCRIPTS_DIR"
    mkdir -p "§TC_DIR"
    STAMP="§(date +%Y%m%d-%H%M%S)"
    BACKUP_DIR="§TC_DIR/backup-§STAMP"
    VERSION_FILE="§TC_DIR/.terclipper-scripts-version"
    REFUSED=0
    FAILED=0
    pause_end() { read -r -p 'Tekan Enter untuk selesai...' _ || true; }
    echo "=== TerClipper: Sebarkan Skrip Versi §TC_NEW_VERSION ==="
    version_gt() {
      [ "§1" != "§2" ] && [ "§(printf '%s\n%s\n' "§1" "§2" | sort -V | tail -n 1)" = "§1" ]
    }
    CURRENT=""
    if [ -f "§VERSION_FILE" ]; then
      CURRENT="§(tr -d ' \t\r\n' < "§VERSION_FILE")"
    fi
    FAM_DIR="§HOME/.ter-family"
    module_version() {
      [ -f "§1" ] || return 0
      sed -n 's/^TER_AI_VERSION = "\([0-9][0-9A-Za-z.\-]*\)".*/\1/p' "§1" | head -n 1
    }
    # Versi modul bersama yang sudah ada dibaca sebelum satu berkas pun
    # diubah, persis kontraknya. Aplikasi yang lebih tua tidak boleh
    # memundurkan fondasi bersama, dan keputusannya tidak boleh bergantung
    # pada keadaan sesudah deploy ini sendiri mulai menulis.
    FAM_OLD="§(module_version "§FAM_DIR/ter_ai.py")"
    if [ -n "§CURRENT" ] && version_gt "§CURRENT" "§TC_NEW_VERSION"; then
      echo "[TOLAK] Skrip TerClipper di tablet versi §CURRENT, lebih baru daripada §TC_NEW_VERSION dari aplikasi ini."
      REFUSED=1
    elif [ -n "§CURRENT" ]; then
      echo "Versi di tablet §CURRENT, akan dipasang §TC_NEW_VERSION."
    else
      echo "Belum ada penanda versi di tablet, akan dipasang §TC_NEW_VERSION dengan cadangan."
    fi
    check_existing() {
      if [ -f "§TC_DIR/§1" ]; then echo "  §1: sudah ada, akan diganti (dicadangkan dulu)"
      else echo "  §1: belum ada, akan dipasang"; fi
    }
    install_script() {
      name="§1"
      payload="§2"
      target="§TC_DIR/§name"
      tmp="§target.tmp.§§"
      if [ -f "§target" ]; then
        mkdir -p "§BACKUP_DIR"
        cp -p "§target" "§BACKUP_DIR/§name"
      fi
      if ! printf '%s' "§payload" | base64 -d | gzip -d > "§tmp"; then
        echo "[GAGAL] §name tidak bisa dibongkar di tablet. Berkas lama tidak diubah."
        rm -f "§tmp"
        FAILED=1
        return
      fi
      chmod +x "§tmp"
      mv "§tmp" "§target"
      echo "[OK] ~/terclipper/§name (§(wc -c < "§target") byte)"
    }
    """,
  )

  private fun deployGate() = shell(
    """
    if [ "§REFUSED" -ne 0 ]; then
      echo ""
      echo "Deploy dibatalkan seluruhnya dan tidak ada berkas yang diubah."
      echo "Menimpa skrip yang lebih baru hanya akan memundurkan perbaikanmu. Perbarui aplikasinya dulu."
      pause_end
      exit 1
    fi
    echo ""
    echo "Memasang skrip..."
    """,
  )

  /**
   * Sebarkan modul bersama ke ~/.ter-family/, tanpa memundurkannya.
   *
   * Tiap aplikasi keluarga Ter membawa salinan ter_ai.py yang sama persis,
   * jadi tablet bisa saja sudah punya yang lebih baru dari aplikasi lain.
   * Deploy yang lebih tua melewati modulnya dengan pesan yang jelas, bukan
   * menimpanya dan bukan menggagalkan deploy skrip TerClipper sendiri. Yang
   * lebih tua atau sama dicadangkan ke ~/.ter-family/backup-<stempel>/ dulu,
   * ditulis ke berkas sementara, baru dipindahkan. Salinan di
   * ~/terclipper/ tetap ada sebagai jaring pengaman, dan tc_main.py mencari
   * ~/.ter-family/ lebih dulu.
   */
  private fun deploySharedModule() = shell(
    """
    echo ""
    echo "Modul bersama keluarga Ter (~/.ter-family/ter_ai.py)..."
    mkdir -p "§FAM_DIR"
    FAM_NEW="§(module_version "§TC_DIR/ter_ai.py")"
    if [ -z "§FAM_NEW" ]; then
      echo "[GAGAL] ter_ai.py dari aplikasi ini tidak menyatakan versinya, jadi modul bersama tidak diubah."
      FAILED=1
    elif [ -n "§FAM_OLD" ] && version_gt "§FAM_OLD" "§FAM_NEW"; then
      echo "[LEWATI] Modul bersama di tablet versi §FAM_OLD, lebih baru daripada §FAM_NEW dari aplikasi ini. Tidak ditimpa."
    else
      if [ -f "§FAM_DIR/ter_ai.py" ]; then
        mkdir -p "§FAM_DIR/backup-§STAMP"
        cp -p "§FAM_DIR/ter_ai.py" "§FAM_DIR/backup-§STAMP/ter_ai.py"
      fi
      cp "§TC_DIR/ter_ai.py" "§FAM_DIR/ter_ai.py.tmp.§§"
      mv "§FAM_DIR/ter_ai.py.tmp.§§" "§FAM_DIR/ter_ai.py"
      echo "[OK] ~/.ter-family/ter_ai.py versi §FAM_NEW"
    fi
    """,
  )

  private fun deployEpilogue(count: Int): String = deploySharedModule() + "\n" + shell(
    """
    echo ""
    if [ -d "§BACKUP_DIR" ]; then echo "Cadangan berkas lama ada di §BACKUP_DIR"; fi
    if [ "§FAILED" -ne 0 ]; then
      echo "Ada berkas yang gagal dipasang, jadi penanda versi tidak diubah. Baca pesan [GAGAL] di atas."
      pause_end
      exit 1
    fi
    printf '%s\n' "§TC_NEW_VERSION" > "§VERSION_FILE"
    echo "Selesai. $count berkas skrip versi §TC_NEW_VERSION ada di ~/terclipper/."
    echo "Langkah berikutnya: tombol Cek Kesiapan di TerClipper."
    pause_end
    """,
  )

  private fun gzipBase64(bytes: ByteArray): String {
    val out = ByteArrayOutputStream()
    GZIPOutputStream(out).use { it.write(bytes) }
    return Base64.encodeToString(out.toByteArray(), Base64.NO_WRAP)
  }

  /** Pending intent hasil RUN_COMMAND: harus mutable di Android 12+, dan unik
   *  per job supaya hasil job kedua tidak tertelan job pertama. */
  private fun resultPendingIntent(context: Context, jobId: String): PendingIntent {
    val intent = Intent(context, TermuxResultReceiver::class.java).apply {
      action = context.packageName + ".TC_RESULT"
      data = Uri.parse("terclipper://job/" + Uri.encode(jobId))
      putExtra(TermuxResultReceiver.EXTRA_JOB_ID, jobId)
    }
    val flags = PendingIntent.FLAG_ONE_SHOT or
      if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) PendingIntent.FLAG_MUTABLE else 0
    return PendingIntent.getBroadcast(context, jobId.hashCode(), intent, flags)
  }

  private fun dispatch(
    context: Context,
    arguments: Array<String>,
    background: Boolean,
    successTitle: String,
    successMessage: String,
    preview: String,
    jobId: String?,
  ): Launch {
    val status = checkStatus(context)
    if (!status.installed) {
      return Launch.Fail(
        "Termux Belum Terpasang",
        "Pasang Termux versi F-Droid (com.termux) dulu, karena skrip TerClipper jalan di sana.",
        preview, needsTermux = true,
      )
    }
    if (!status.hasPermission) {
      return Launch.Fail(
        "Izin RUN_COMMAND Diperlukan",
        "Berikan izin 'Run commands in Termux environment' supaya perintah bisa dikirim ke Termux.",
        preview, needsPermission = true,
      )
    }
    val intent = Intent(ACTION_RUN_COMMAND).apply {
      setClassName(TERMUX_PACKAGE, RUN_COMMAND_SERVICE)
      putExtra("com.termux.RUN_COMMAND_PATH", TERMUX_SHELL)
      putExtra("com.termux.RUN_COMMAND_ARGUMENTS", arguments)
      putExtra("com.termux.RUN_COMMAND_WORKDIR", TERMUX_HOME)
      putExtra("com.termux.RUN_COMMAND_BACKGROUND", background)
      putExtra("com.termux.RUN_COMMAND_SESSION_ACTION", "0")
      if (jobId != null) {
        putExtra("com.termux.RUN_COMMAND_PENDING_INTENT", resultPendingIntent(context, jobId))
      }
    }
    return try {
      if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
        try { context.startForegroundService(intent) }
        catch (_: IllegalStateException) { context.startService(intent) }
      } else context.startService(intent)
      Launch.Ok(successTitle, successMessage, preview)
    } catch (e: SecurityException) {
      Launch.Fail(
        "Izin Termux Ditolak",
        "Pastikan 'allow-external-apps = true' aktif di ~/.termux/termux.properties dan izin " +
          "RUN_COMMAND aktif (${e.localizedMessage ?: "SecurityException"}).",
        preview, needsPermission = true,
      )
    } catch (_: ActivityNotFoundException) {
      Launch.Fail(
        "Layanan Termux Tidak Ditemukan",
        "Pasang ulang Termux versi F-Droid (com.termux) supaya RunCommandService tersedia.",
        preview, needsTermux = true,
      )
    } catch (e: Exception) {
      Launch.Fail(
        "Gagal Mengirim ke Termux",
        e.localizedMessage ?: "Kesalahan saat memanggil RunCommandService. Buka Termux sekali dulu, lalu coba lagi.",
        preview,
      )
    }
  }
}
