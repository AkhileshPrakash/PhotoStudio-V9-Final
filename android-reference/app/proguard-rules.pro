# PhotoStudio R8 / ProGuard keep rules

# Referenced by string value in AndroidManifest.xml <meta-data> for Google Cast Framework
-keep class androidx.media3.cast.DefaultCastOptionsProvider {
    public <init>();
    *;
}

# Kotlinx Serialization DTOs & encrypted session envelopes
-keepattributes *Annotation*,InnerClasses,Signature
-keepclassmembers class com.photostudio.core.model.** {
    *** Companion;
}
-keepclassmembers class com.photostudio.core.security.** {
    *** Companion;
}
-keep,includedescriptorclasses class com.photostudio.core.model.**$$serializer { *; }
-keep,includedescriptorclasses class com.photostudio.core.security.**$$serializer { *; }

# Keep AndroidX Startup & WorkManager initializers intact
-keep class * extends androidx.startup.Initializer {
    <init>();
}
-keep class * extends androidx.work.CoroutineWorker {
    public <init>(android.content.Context, androidx.work.WorkerParameters);
}

# Optional / compileOnly / desktop-only annotations referenced in dependencies
-dontwarn org.slf4j.**
-dontwarn java.lang.instrument.**
-dontwarn javax.annotation.**
