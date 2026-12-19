// Plugin di akar; versi sama persis dengan TermuxTube yang sudah terbukti
// jalan dengan toolchain VM ini (AGP 9.1.1, Gradle 9.3.1, JDK 21).
// AGP 9 sudah membawa Kotlin bawaan, jadi tidak perlu plugin Kotlin terpisah.
// Plugin compose di sini hanya mematok versi Kotlin 2.4.21 yang ada di cache
// (bawaan AGP 2.2.10 tidak ada di cache VM); UI TerClipper sendiri Views polos
// dan plugin ini tidak diterapkan ke modul app.
plugins {
  id("com.android.application") version "9.1.1" apply false
  id("org.jetbrains.kotlin.plugin.compose") version "2.4.21" apply false
}
