package com.photostudio.core.model

enum class AppThemeMode(
    val displayName: String,
    val isDarkSurface: Boolean,
) {
    MIDNIGHT_GLASS("Midnight Glass", isDarkSurface = true),
    GOLDEN_DARK("Golden Dark", isDarkSurface = true),
    GOLDEN_TAUPE("Golden Taupe", isDarkSurface = true),
    GOLDEN_LIGHT("Golden Light", isDarkSurface = false),
    AMOLED_BLACK("AMOLED Black", isDarkSurface = true),
    MINIMAL_WHITE("Minimal White", isDarkSurface = false),
    GRAPHITE("Graphite", isDarkSurface = true),
    OCEAN("Ocean", isDarkSurface = true),
    SAGE("Sage", isDarkSurface = false),
    MATERIAL_DYNAMIC("Material Dynamic", isDarkSurface = false),
    CUSTOM("Custom", isDarkSurface = true),
    FOLLOW_SYSTEM("Follow System", isDarkSurface = false),
}

enum class AccentColorOption(val displayName: String) {
    LIME_GREEN("Lime Green"),
    GOLDEN_TAUPE("Golden Taupe"),
    WARM_AMBER("Warm Amber"),
    CHAMPAGNE_GOLD("Champagne Gold"),
    SLATE_BLUE("Slate Blue"),
    EMERALD_TEAL("Emerald Teal"),
    CORAL_TERRACOTTA("Coral Terracotta"),
}

enum class VisualEffectsMode(
    val label: String,
    val subtitle: String,
) {
    AUTOMATIC("Auto (Hardware)", "Adapts glass, blur & shadows to hardware tier"),
    PREMIUM_GLASS("Premium Glass", "Translucent panels, ambient blur & layered depth"),
    BALANCED_GLASS("Balanced Glass", "Higher-opacity glass & lightweight motion"),
    PERFORMANCE("Performance", "Opaque midnight surfaces, zero blur & instant motion"),
}

enum class LibraryScope {
    PHONE,
    PC,
}

enum class NavDestination(val route: String) {
    GALLERY("gallery"),
    ALBUMS("albums"),
    PEOPLE("people"),
    FOLDERS("folders"),
    PC_CONTROLLER("pc_controller"),
    SYNC("sync"),
    MORE("more"),
}

enum class PerformanceMode {
    AUTOMATIC,
    MAXIMUM,
    BALANCED,
    BATTERY_SAVER,
    ULTRA_BATTERY_SAVER,
    CUSTOM,
}

enum class CardStyleOption(val label: String) {
    TONAL("Tonal"),
    FLAT("Flat"),
    OUTLINED("Outlined"),
    ELEVATED("Elevated"),
}

enum class CornerRadiusOption(val label: String, val cardRadiusDp: Int, val chipRadiusDp: Int) {
    SHARP("Sharp", cardRadiusDp = 6, chipRadiusDp = 6),
    BALANCED("Balanced", cardRadiusDp = 16, chipRadiusDp = 12),
    ROUNDED("Rounded", cardRadiusDp = 24, chipRadiusDp = 20),
}

enum class IconStyleOption(val label: String) {
    OUTLINED("Outlined"),
    FILLED("Filled"),
}

enum class GridSpacingOption(val label: String, val spacingDp: Int, val tileRadiusDp: Int) {
    EDGE_TO_EDGE("Edge-to-Edge", spacingDp = 1, tileRadiusDp = 0),
    COMPACT("Compact", spacingDp = 3, tileRadiusDp = 4),
    COMFORTABLE("Comfortable", spacingDp = 6, tileRadiusDp = 10),
}

enum class NavigationStyleOption(val label: String) {
    STANDARD("Standard Bar"),
    COMPACT("Compact Bar"),
    FLOATING("Floating Pill"),
}

enum class AnimationIntensityOption(val label: String) {
    FULL("Smooth Full"),
    REDUCED("Reduced Motion"),
    MINIMAL("Minimal / Instant"),
}

enum class TextScaleOption(val label: String, val scaleFactor: Float) {
    COMPACT("Compact", 0.92f),
    DEFAULT("Default", 1.0f),
    COMFORTABLE("Large", 1.12f),
}

enum class GalleryLayoutMode(val label: String) {
    TIMELINE_GRID("Timeline"),
    COMPACT_GRID("Compact"),
    MASONRY_STYLE("Masonry"),
}

enum class TimelineGroupingMode(val label: String) {
    DAY("Day"),
    MONTH("Month"),
    YEAR("Year"),
}

enum class ModuleCategory(val label: String) {
    LIBRARY("Library & Curated"),
    SECURITY("Privacy & Vault"),
    ECOSYSTEM("PC & AI Operations"),
    SYSTEM("Tools & System"),
}

enum class AppModule(
    val title: String,
    val category: ModuleCategory,
    val canHide: Boolean = true,
    val navDestination: NavDestination? = null,
) {
    PHOTOS("Photos", ModuleCategory.LIBRARY, canHide = false, navDestination = NavDestination.GALLERY),
    ALBUMS("Albums", ModuleCategory.LIBRARY, canHide = true, navDestination = NavDestination.ALBUMS),
    FOLDERS("Folders", ModuleCategory.LIBRARY, canHide = true, navDestination = NavDestination.FOLDERS),
    PEOPLE("People", ModuleCategory.LIBRARY, canHide = true, navDestination = NavDestination.PEOPLE),
    FAVORITES("Favorites", ModuleCategory.LIBRARY, canHide = true),
    MEMORIES("Memories", ModuleCategory.LIBRARY, canHide = true),
    LOCATIONS("Locations", ModuleCategory.LIBRARY, canHide = true),
    VIDEOS("Videos", ModuleCategory.LIBRARY, canHide = true),
    PRIVATE_VAULT("Private Vault", ModuleCategory.SECURITY, canHide = true),
    PC_LIBRARY("PC Library", ModuleCategory.ECOSYSTEM, canHide = true),
    PC_CONTROLLER("PC Controller", ModuleCategory.ECOSYSTEM, canHide = true, navDestination = NavDestination.PC_CONTROLLER),
    BACKUP("Backup", ModuleCategory.ECOSYSTEM, canHide = true, navDestination = NavDestination.SYNC),
    SYNCHRONIZATION("Synchronization", ModuleCategory.ECOSYSTEM, canHide = true, navDestination = NavDestination.SYNC),
    AI_TASKS("AI Tasks", ModuleCategory.ECOSYSTEM, canHide = true),
    WORKER_MANAGEMENT("Worker Management", ModuleCategory.ECOSYSTEM, canHide = true),
    STORAGE_ANALYSIS("Storage Analysis", ModuleCategory.SYSTEM, canHide = true),
    DUPLICATE_MANAGEMENT("Duplicate Management", ModuleCategory.SYSTEM, canHide = true),
    MEDIA_HEALTH("Media Health", ModuleCategory.SYSTEM, canHide = true),
    PHOTO_EDITOR("Photo Editor", ModuleCategory.SYSTEM, canHide = true),
    VIDEO_EDITOR("Video Editor", ModuleCategory.SYSTEM, canHide = true),
    APPLICATION_UPDATES("Application Updates", ModuleCategory.SYSTEM, canHide = true),
    NETWORK_DIAGNOSTICS("Network Diagnostics", ModuleCategory.SYSTEM, canHide = true),
    SETTINGS("Settings", ModuleCategory.SYSTEM, canHide = false),
}
