package com.ulil.terclipper

import android.content.ContentUris
import android.content.Context
import android.media.MediaScannerConnection
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.DocumentsContract
import android.provider.MediaStore
import android.provider.OpenableColumns
import androidx.core.content.FileProvider
import java.io.File

/**
 * Jembatan URI Android <-> path filesystem.
 *
 * Ini batas yang harus jujur: Termux hanya bisa membaca path sungguhan
 * (/storage/emulated/0/...), bukan content:// dari pemilih berkas. Di sini
 * URI diterjemahkan sebisa mungkin (penyimpanan utama, MediaStore), dan
 * kalau memang tidak bisa, hasilnya null supaya layar meminta path manual
 * alih-alih pura-pura berhasil.
 */
object UriPaths {

  fun displayName(context: Context, uri: Uri): String {
    try {
      context.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)
        ?.use { c -> if (c.moveToFirst()) c.getString(0)?.let { return it } }
    } catch (_: Exception) { }
    return uri.lastPathSegment?.substringAfterLast('/').orEmpty()
  }

  /** Path sungguhan dari URI pemilih berkas / bagikan, atau null. */
  fun realPath(context: Context, uri: Uri): String? {
    try {
      when (uri.scheme?.lowercase()) {
        "file" -> return uri.path
        "content" -> Unit
        else -> return null
      }
      // Folder/berkas dari penyimpanan utama lewat DocumentsProvider.
      val docId = when {
        DocumentsContract.isTreeUri(uri) -> DocumentsContract.getTreeDocumentId(uri)
        DocumentsContract.isDocumentUri(context, uri) -> DocumentsContract.getDocumentId(uri)
        else -> null
      }
      if (docId != null) {
        externalStoragePath(docId)?.let { return it }
        mediaDocumentPath(context, docId)?.let { return it }
        // Unduhan dan penyedia lain sering tidak memberi path yang sah.
        dataColumn(context, uri)?.let { return it }
        return null
      }
      return dataColumn(context, uri)
    } catch (_: Exception) {
      return null
    }
  }

  private fun externalStoragePath(docId: String): String? {
    val parts = docId.split(":", limit = 2)
    if (parts.size != 2) return null
    val root = Environment.getExternalStorageDirectory().absolutePath
    return when (parts[0].lowercase()) {
      "primary" -> if (parts[1].isEmpty()) root else "$root/${parts[1]}"
      // Kartu SD / USB: /storage/<id>/... biasanya benar, tetapi tidak dijamin.
      else -> if (parts[1].isEmpty()) "/storage/${parts[0]}" else "/storage/${parts[0]}/${parts[1]}"
    }
  }

  private fun mediaDocumentPath(context: Context, docId: String): String? {
    val parts = docId.split(":", limit = 2)
    if (parts.size != 2) return null
    val id = parts[1].toLongOrNull() ?: return null
    val base = when (parts[0]) {
      "video" -> MediaStore.Video.Media.EXTERNAL_CONTENT_URI
      "audio" -> MediaStore.Audio.Media.EXTERNAL_CONTENT_URI
      "image" -> MediaStore.Images.Media.EXTERNAL_CONTENT_URI
      else -> return null
    }
    return dataColumn(context, ContentUris.withAppendedId(base, id))
  }

  @Suppress("DEPRECATION")
  private fun dataColumn(context: Context, uri: Uri): String? {
    return try {
      context.contentResolver.query(uri, arrayOf(MediaStore.MediaColumns.DATA), null, null, null)
        ?.use { c ->
          if (!c.moveToFirst()) return null
          c.getString(0)?.takeIf { it.startsWith("/") }
        }
    } catch (_: Exception) { null }
  }

  /**
   * URI yang bisa dibuka/dibagikan untuk klip hasil. Jalur utama MediaStore,
   * karena klipnya di penyimpanan bersama dan dibuat Termux, bukan aplikasi
   * ini. Kalau MediaStore belum tahu berkasnya, minta pemindaian dulu dan
   * coba lagi; FileProvider hanya kalau berkasnya memang terbaca.
   */
  fun shareableUri(context: Context, path: String): Uri? {
    mediaStoreUri(context, path)?.let { return it }
    val f = File(path)
    if (f.exists() && f.canRead()) {
      return try {
        FileProvider.getUriForFile(context, "com.ulil.terclipper.fileprovider", f)
      } catch (_: Exception) { null }
    }
    return null
  }

  fun scan(context: Context, paths: List<String>, onDone: () -> Unit = {}) {
    if (paths.isEmpty()) { onDone(); return }
    var left = paths.size
    try {
      MediaScannerConnection.scanFile(context, paths.toTypedArray(), arrayOf("video/mp4")) { _, _ ->
        if (--left <= 0) onDone()
      }
    } catch (_: Exception) { onDone() }
  }

  @Suppress("DEPRECATION")
  private fun mediaStoreUri(context: Context, path: String): Uri? {
    val collection = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
      MediaStore.Video.Media.getContentUri(MediaStore.VOLUME_EXTERNAL)
    } else MediaStore.Video.Media.EXTERNAL_CONTENT_URI
    return try {
      context.contentResolver.query(
        collection,
        arrayOf(MediaStore.Video.Media._ID),
        "${MediaStore.MediaColumns.DATA} = ?",
        arrayOf(path),
        null,
      )?.use { c ->
        if (c.moveToFirst()) ContentUris.withAppendedId(collection, c.getLong(0)) else null
      }
    } catch (_: Exception) { null }
  }
}
