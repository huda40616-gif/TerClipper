plugins { id("com.android.application") }

android {
  namespace = "com.ulil.terclipper"
  compileSdk { version = release(37) { minorApiLevel = 0 } }

  defaultConfig {
    applicationId = "com.ulil.terclipper"
    minSdk = 24
    targetSdk = 37
    versionCode = 2
    versionName = "1.1.0"
  }

  signingConfigs {
    create("debugConfig") {
      // Keystore debug milik TerClipper sendiri (bukan punya TermuxTube),
      // supaya versi berikutnya bisa menimpa yang sudah terpasang.
      storeFile = file("${rootDir}/debug.keystore")
      storePassword = "android"
      keyAlias = "androiddebugkey"
      keyPassword = "android"
    }
  }

  buildTypes {
    debug { signingConfig = signingConfigs.getByName("debugConfig") }
    release {
      isMinifyEnabled = false
      proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
    }
  }
  compileOptions {
    sourceCompatibility = JavaVersion.VERSION_11
    targetCompatibility = JavaVersion.VERSION_11
  }
  dependenciesInfo { includeInApk = false; includeInBundle = true }
}

dependencies {
  // Sengaja ramping: Views polos + core-ktx (FileProvider, ContextCompat).
  // Tidak ada Compose, jaringan, atau pustaka JSON; parser JSON kecil ada
  // di kode sendiri supaya bisa dites unit tanpa Android.
  implementation("androidx.core:core-ktx:1.18.0")
  testImplementation("junit:junit:4.13.2")
}

// Versi transitif yang ada di cache VM (dari build TermuxTube). Tanpa patokan
// ini Gradle meminta collection 1.4.2 dan coroutines 1.9.0 yang tidak ada di
// cache, dan jaringan VM tidak bisa mengambilnya.
dependencies {
  implementation("androidx.collection:collection:1.5.0")
  implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.10.2")
}
dependencies {
  implementation("androidx.lifecycle:lifecycle-runtime:2.8.7")
  implementation("androidx.profileinstaller:profileinstaller:1.4.0")
}
