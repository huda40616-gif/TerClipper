package com.ulil.terclipper

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.LinearGradient
import android.graphics.Paint
import android.graphics.RadialGradient
import android.graphics.RectF
import android.graphics.Shader
import android.graphics.drawable.ClipDrawable
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.LayerDrawable
import android.view.Gravity
import android.view.View

/**
 * Sistem desain bersama keluarga Ter (diputuskan 19 Desember 2026 dari gambar
 * acuan ulil). Warna dan bentuk di sini persis sama di semua aplikasi Ter,
 * jangan ditafsir ulang per aplikasi: latar hijau sangat gelap dengan cahaya
 * hijau lembut di kanan atas dan kiri bawah, kartu kaca, dan satu gradasi
 * aksen limau ke toska untuk pilihan aktif, tombol utama, cincin persen, dan
 * penanda navigasi aktif. Gradasi tidak pernah dipakai untuk teks panjang,
 * dan warna status tidak pernah menggantikan kata — status selalu tertulis.
 */
object Ter {
  val BG = Color.parseColor("#07130E")
  /** Isi kartu kaca #16241D dengan alpha sekitar 82%. */
  val CARD = Color.argb(209, 0x16, 0x24, 0x1D)
  /** Kartu kecil di dalam kartu: dasar yang sama, sedikit lebih pekat. */
  val CARD2 = Color.argb(235, 0x0E, 0x1C, 0x15)
  val BORDER = Color.parseColor("#2E4A3C")
  val LIME = Color.parseColor("#C6F432")
  val TEAL = Color.parseColor("#2DD4C4")
  val TEXT = Color.parseColor("#F2F7F3")
  val MUTED = Color.parseColor("#A8BDB0")
  val DIM = Color.parseColor("#72887B")
  val GREEN = Color.parseColor("#7EE787")
  val AMBER = Color.parseColor("#F2C94C")
  val RED = Color.parseColor("#FF7A6B")
  /** Latar chip merah gelap untuk gagal, seperti gambar acuan. */
  val RED_CHIP = Color.argb(220, 0x3A, 0x17, 0x12)
  /** Teks di atas gradasi. */
  val ON_GRADIENT = Color.parseColor("#07130E")

  fun gradient(radiusPx: Float): GradientDrawable =
    GradientDrawable(GradientDrawable.Orientation.LEFT_RIGHT, intArrayOf(LIME, TEAL)).apply {
      shape = GradientDrawable.RECTANGLE
      cornerRadius = radiusPx
    }

  fun rounded(fill: Int, border: Int, radiusPx: Float, strokePx: Int): GradientDrawable =
    GradientDrawable().apply {
      shape = GradientDrawable.RECTANGLE
      setColor(fill)
      if (strokePx > 0) setStroke(strokePx, border)
      cornerRadius = radiusPx
    }

  /** Bilah kemajuan: rel redup membulat, isian gradasi limau-toska. */
  fun progressDrawable(radiusPx: Float): LayerDrawable {
    val track = rounded(Color.argb(140, 0x2E, 0x4A, 0x3C), BORDER, radiusPx, 0)
    val fill = ClipDrawable(gradient(radiusPx), Gravity.LEFT, ClipDrawable.HORIZONTAL)
    return LayerDrawable(arrayOf(track, fill)).apply {
      setId(0, android.R.id.background)
      setId(1, android.R.id.progress)
    }
  }
}

/**
 * Latar #07130E dengan dua cahaya hijau radial yang halus, di kanan atas dan
 * kiri bawah. Sengaja digambar, bukan gambar bitmap: ia mengikuti ukuran
 * tablet di dua orientasi tanpa berkas tambahan, dan cahayanya tetap lembut
 * supaya kartu kaca di atasnya yang berbicara.
 */
class GlowBackground(context: Context) : View(context) {
  private val paint = Paint(Paint.ANTI_ALIAS_FLAG)

  override fun onDraw(canvas: Canvas) {
    canvas.drawColor(Ter.BG)
    if (width == 0 || height == 0) return
    val r = maxOf(width, height) * 0.72f
    paint.shader = RadialGradient(
      width * 0.92f, height * 0.02f, r,
      intArrayOf(Color.argb(120, 0x2E, 0x6B, 0x45), Color.argb(46, 0x1B, 0x45, 0x2F), Color.TRANSPARENT),
      floatArrayOf(0f, 0.45f, 1f), Shader.TileMode.CLAMP,
    )
    canvas.drawRect(0f, 0f, width.toFloat(), height.toFloat(), paint)
    paint.shader = RadialGradient(
      width * 0.04f, height * 0.98f, r * 0.9f,
      intArrayOf(Color.argb(96, 0x16, 0x5A, 0x50), Color.argb(36, 0x12, 0x3A, 0x33), Color.TRANSPARENT),
      floatArrayOf(0f, 0.5f, 1f), Shader.TileMode.CLAMP,
    )
    canvas.drawRect(0f, 0f, width.toFloat(), height.toFloat(), paint)
    paint.shader = null
  }
}

/**
 * Cincin persen mengikuti gambar acuan: cincin tebal bergradasi dengan celah
 * antar-segmen. [percent] -1 berarti belum ada data — cincinnya redup utuh,
 * dan teks di tengah (digambar pemanggilnya) menulis "—" plus "belum ada
 * data", bukan 0% dan bukan angka karangan.
 */
class RingView(context: Context, private val percent: Int) : View(context) {
  private val paint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
    style = Paint.Style.STROKE
    strokeCap = Paint.Cap.ROUND
  }

  override fun onDraw(canvas: Canvas) {
    val size = minOf(width, height).toFloat()
    if (size <= 0) return
    val stroke = size * 0.115f
    val inset = stroke / 2 + size * 0.02f
    val box = RectF(
      (width - size) / 2 + inset, (height - size) / 2 + inset,
      (width + size) / 2 - inset, (height + size) / 2 - inset,
    )
    paint.strokeWidth = stroke

    // Rel redup dengan celah yang sama, supaya bentuknya tetap terbaca
    // walaupun persennya kecil atau datanya belum ada.
    paint.shader = null
    paint.color = Color.argb(if (percent < 0) 90 else 110, 0x2E, 0x4A, 0x3C)
    drawSegments(canvas, box, 360f)

    if (percent < 0) return
    paint.shader = LinearGradient(
      box.left, box.centerY(), box.right, box.centerY(),
      Ter.LIME, Ter.TEAL, Shader.TileMode.CLAMP,
    )
    drawSegments(canvas, box, 360f * percent.coerceIn(0, 100) / 100f)
    paint.shader = null
  }

  /** Busur dari atas, searah jarum jam, dipotong celah kecil tiap segmen. */
  private fun drawSegments(canvas: Canvas, box: RectF, sweep: Float) {
    if (sweep <= 0f) return
    val segment = 36f
    val gap = 5f
    var i = 0
    while (i * segment < sweep) {
      val start = i * segment
      val end = minOf(start + segment - gap, sweep)
      if (end - start > 0.5f) canvas.drawArc(box, -90f + start, end - start, false, paint)
      i++
    }
  }
}

/**
 * Tanda keluarga Ter di layar: cincin tipis toska mengelilingi huruf "T"
 * bergradasi limau-toska, dengan gunting kecil sebagai pembeda TerClipper di
 * sudut kanan bawah. Bentuk yang sama dengan ikon peluncurnya; aplikasi lain
 * hanya mengganti pembeda kecil itu.
 */
class LogoView(context: Context) : View(context) {
  private val paint = Paint(Paint.ANTI_ALIAS_FLAG)

  override fun onDraw(canvas: Canvas) {
    val s = minOf(width, height).toFloat()
    if (s <= 0) return
    val cx = width / 2f
    val cy = height / 2f

    paint.style = Paint.Style.STROKE
    paint.shader = null
    paint.color = Ter.TEAL
    paint.strokeWidth = s * 0.045f
    canvas.drawCircle(cx, cy, s * 0.44f, paint)

    // Huruf T bergradasi.
    paint.style = Paint.Style.FILL
    paint.shader = LinearGradient(cx - s * 0.24f, cy, cx + s * 0.24f, cy,
      Ter.LIME, Ter.TEAL, Shader.TileMode.CLAMP)
    val barH = s * 0.13f
    val stemW = s * 0.13f
    val top = cy - s * 0.26f
    canvas.drawRoundRect(
      RectF(cx - s * 0.24f, top, cx + s * 0.24f, top + barH),
      barH / 2, barH / 2, paint,
    )
    canvas.drawRoundRect(
      RectF(cx - stemW / 2, top, cx + stemW / 2, cy + s * 0.26f),
      stemW / 2, stemW / 2, paint,
    )
    paint.shader = null

    // Gunting kecil di kanan bawah, di atas lingkaran dasar gelap supaya
    // cincinnya tidak menelan bentuknya.
    val gx = cx + s * 0.33f
    val gy = cy + s * 0.33f
    paint.color = Color.parseColor("#0B1F16")
    canvas.drawCircle(gx, gy, s * 0.17f, paint)
    paint.style = Paint.Style.STROKE
    paint.color = Ter.TEAL
    paint.strokeWidth = s * 0.028f
    canvas.drawCircle(gx, gy, s * 0.17f, paint)

    paint.color = Ter.LIME
    paint.strokeWidth = s * 0.035f
    paint.strokeCap = Paint.Cap.ROUND
    val d = s * 0.085f
    // Dua bilah menyilang dan dua pegangan.
    canvas.drawLine(gx - d * 0.75f, gy + d * 0.35f, gx + d, gy - d, paint)
    canvas.drawLine(gx + d * 0.75f, gy + d * 0.35f, gx - d, gy - d, paint)
    paint.strokeWidth = s * 0.03f
    canvas.drawCircle(gx - d * 0.8f, gy + d * 0.75f, d * 0.38f, paint)
    canvas.drawCircle(gx + d * 0.8f, gy + d * 0.75f, d * 0.38f, paint)
  }
}
