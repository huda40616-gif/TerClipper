package com.ulil.terclipper

/**
 * Parser JSON kecil yang tahan banting.
 *
 * Kenapa ditulis sendiri: org.json bawaan Android adalah stub di tes unit,
 * dan pustaka JSON lain berarti dependensi jaringan baru hanya untuk membaca
 * payload broadcast. Yang dibutuhkan di sini sederhana: ubah teks JSON jadi
 * Map/List/String/Double/Boolean/null, dan jangan pernah crash karena kabar
 * yang rusak. Teks yang tidak terbaca mengembalikan null.
 */
object Json {

  fun parse(text: String?): Any? {
    if (text.isNullOrBlank()) return null
    return try {
      val p = Parser(text)
      val value = p.value()
      p.skipWs()
      // Sisa sampah di belakang nilai utama berarti kabarnya tidak utuh.
      if (p.atEnd()) value else null
    } catch (_: Exception) {
      null
    }
  }

  fun parseObject(text: String?): Map<String, Any?> =
    (parse(text) as? Map<*, *>)?.entries?.associate { it.key.toString() to it.value } ?: emptyMap()

  /** Tulis lagi nilai sederhana jadi JSON (untuk menyimpan payload apa adanya). */
  fun stringify(value: Any?): String = buildString { write(value) }

  private fun StringBuilder.write(value: Any?) {
    when (value) {
      null -> append("null")
      is String -> writeString(value)
      is Boolean -> append(value.toString())
      is Number -> {
        val d = value.toDouble()
        if (d.isFinite()) append(if (d == d.toLong().toDouble()) d.toLong().toString() else d.toString())
        else append("null")
      }
      is Map<*, *> -> {
        append('{')
        var first = true
        for ((k, v) in value) {
          if (!first) append(',')
          first = false
          writeString(k.toString()); append(':'); write(v)
        }
        append('}')
      }
      is Iterable<*> -> {
        append('[')
        var first = true
        for (v in value) {
          if (!first) append(',')
          first = false
          write(v)
        }
        append(']')
      }
      else -> writeString(value.toString())
    }
  }

  private fun StringBuilder.writeString(s: String) {
    append('"')
    for (c in s) when (c) {
      '"' -> append("\\\"")
      '\\' -> append("\\\\")
      '\n' -> append("\\n")
      '\r' -> append("\\r")
      '\t' -> append("\\t")
      else -> if (c < ' ') append("\\u%04x".format(c.code)) else append(c)
    }
    append('"')
  }

  private class Parser(private val s: String) {
    private var i = 0

    fun atEnd() = i >= s.length

    fun skipWs() { while (i < s.length && s[i].isWhitespace()) i++ }

    private fun peek(): Char {
      skipWs()
      if (i >= s.length) throw IllegalArgumentException("JSON terpotong")
      return s[i]
    }

    private fun expect(c: Char) {
      if (peek() != c) throw IllegalArgumentException("diharapkan $c")
      i++
    }

    fun value(): Any? = when (peek()) {
      '{' -> obj()
      '[' -> arr()
      '"' -> string()
      't' -> { literal("true"); true }
      'f' -> { literal("false"); false }
      'n' -> { literal("null"); null }
      else -> number()
    }

    private fun literal(word: String) {
      if (!s.startsWith(word, i)) throw IllegalArgumentException("literal rusak")
      i += word.length
    }

    private fun obj(): Map<String, Any?> {
      expect('{')
      val out = LinkedHashMap<String, Any?>()
      if (peek() == '}') { i++; return out }
      while (true) {
        val key = string()
        expect(':')
        out[key] = value()
        when (peek()) {
          ',' -> i++
          '}' -> { i++; return out }
          else -> throw IllegalArgumentException("objek rusak")
        }
      }
    }

    private fun arr(): List<Any?> {
      expect('[')
      val out = mutableListOf<Any?>()
      if (peek() == ']') { i++; return out }
      while (true) {
        out += value()
        when (peek()) {
          ',' -> i++
          ']' -> { i++; return out }
          else -> throw IllegalArgumentException("array rusak")
        }
      }
    }

    private fun string(): String {
      expect('"')
      val sb = StringBuilder()
      while (true) {
        if (i >= s.length) throw IllegalArgumentException("string terpotong")
        val c = s[i++]
        when (c) {
          '"' -> return sb.toString()
          '\\' -> {
            if (i >= s.length) throw IllegalArgumentException("escape terpotong")
            when (val e = s[i++]) {
              '"' -> sb.append('"')
              '\\' -> sb.append('\\')
              '/' -> sb.append('/')
              'b' -> sb.append('\b')
              'f' -> sb.append('\u000C')
              'n' -> sb.append('\n')
              'r' -> sb.append('\r')
              't' -> sb.append('\t')
              'u' -> {
                if (i + 4 > s.length) throw IllegalArgumentException("\\u terpotong")
                val code = s.substring(i, i + 4).toInt(16)
                i += 4
                // Pasangan surrogate: gabungkan kalau memang berpasangan,
                // kalau tidak biarkan apa adanya daripada gagal total.
                if (code in 0xD800..0xDBFF && s.startsWith("\\u", i) && i + 6 <= s.length) {
                  val low = s.substring(i + 2, i + 6).toIntOrNull(16)
                  if (low != null && low in 0xDC00..0xDFFF) {
                    i += 6
                    sb.appendCodePoint(0x10000 + ((code - 0xD800) shl 10) + (low - 0xDC00))
                  } else sb.append(code.toChar())
                } else sb.append(code.toChar())
              }
              else -> sb.append(e)
            }
          }
          else -> sb.append(c)
        }
      }
    }

    private fun number(): Double {
      val start = i
      while (i < s.length && s[i] in "-+0123456789.eE") i++
      if (start == i) throw IllegalArgumentException("nilai tidak dikenal")
      return s.substring(start, i).toDouble()
    }
  }
}

// Pembaca bidang yang tidak pernah melempar: bidang hilang atau salah tipe
// jadi nilai bawaan, bukan crash. Ini kontrak utama payload broadcast.

fun Map<String, Any?>.str(key: String, default: String = ""): String =
  when (val v = this[key]) {
    is String -> v
    is Number, is Boolean -> v.toString()
    else -> default
  }

fun Map<String, Any?>.dbl(key: String, default: Double = 0.0): Double =
  when (val v = this[key]) {
    is Number -> v.toDouble().takeIf { it.isFinite() } ?: default
    is String -> v.trim().toDoubleOrNull() ?: default
    else -> default
  }

fun Map<String, Any?>.int(key: String, default: Int = 0): Int =
  when (val v = this[key]) {
    is Number -> v.toDouble().takeIf { it.isFinite() }?.let { kotlin.math.round(it).toInt() } ?: default
    is String -> v.trim().toDoubleOrNull()?.let { kotlin.math.round(it).toInt() } ?: default
    else -> default
  }

fun Map<String, Any?>.bool(key: String, default: Boolean = false): Boolean =
  when (val v = this[key]) {
    is Boolean -> v
    is String -> v.trim().lowercase() in setOf("true", "1", "ya", "yes")
    is Number -> v.toDouble() != 0.0
    else -> default
  }

@Suppress("UNCHECKED_CAST")
fun Map<String, Any?>.objList(key: String): List<Map<String, Any?>> =
  (this[key] as? List<*>)?.mapNotNull { it as? Map<String, Any?> } ?: emptyList()

fun Map<String, Any?>.strList(key: String): List<String> =
  (this[key] as? List<*>)?.mapNotNull { (it as? String)?.takeIf { s -> s.isNotBlank() } } ?: emptyList()
