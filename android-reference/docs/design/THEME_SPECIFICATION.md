# PhotoStudio — Theme & Surface Specification

**Source Files:**
- `core/model/src/main/kotlin/com/photostudio/core/model/ThemeAndNavModels.kt`
- `app/src/main/java/com/photostudio/gallery/ui/theme/Color.kt`
- `app/src/main/java/com/photostudio/gallery/ui/theme/Theme.kt`
- `app/src/main/java/com/photostudio/gallery/ui/ThemeStudioComponents.kt`
- `docs/design/design-tokens.json`

---

## 1. Supported Theme Modes (`AppThemeMode`)

| Mode | Display Name | Surface Style | Background Hex | Surface Hex | Surface Variant Hex | On-Surface Hex |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `MIDNIGHT_GLASS` | **Midnight Glass** *(Default)* | Dark Blue-Grey Glass | `#0A101A` | `#152030` | `#1C2A40` | `#EAF1FA` |
| `GOLDEN_DARK` | Golden Dark | Deep Olive/Gold Dark | `#13110C` | `#1B1811` | `#27231A` | `#FDFBD4` |
| `GOLDEN_TAUPE` | Golden Taupe | Warm Taupe Dark | `#1A1711` | `#231F16` | `#302B1F` | `#F7F2D9` |
| `GOLDEN_LIGHT` | Golden Light | Warm Ivory Light | `#FDFCEF` | `#FFFFFF` | `#F3EED5` | `#1F1B10` |
| `AMOLED_BLACK` | AMOLED Black | True `#000000` Dark | `#000000` | `#090908` | `#151410` | `#FDFBD4` |
| `MINIMAL_WHITE` | Minimal White | Neutral Studio White | `#FAFAFB` | `#FFFFFF` | `#F0F1F4` | `#141518` |
| `GRAPHITE` | Graphite | Neutral Studio Dark | `#141619` | `#1C1F24` | `#262A31` | `#F0F2F5` |
| `OCEAN` | Ocean | Deep Slate Blue Dark | `#0E1722` | `#152231` | `#1F3044` | `#EAF3FB` |
| `SAGE` | Sage | Soft Botanical Light | `#F4F7F3` | `#FFFFFF` | `#E4ECE3` | `#17221B` |
| `MATERIAL_DYNAMIC` | Material Dynamic | Android 12+ Wallpaper | System Dynamic | System Dynamic | System Dynamic | System Dynamic |
| `CUSTOM` | Custom | User-Defined ARGB | User ARGB | User ARGB | Derived `blendColor` | Luminance-adaptive |
| `FOLLOW_SYSTEM` | Follow System | Auto Light / Dark | `GOLDEN_LIGHT` / `MIDNIGHT_GLASS` | — | — | — |

---

## 2. Accent Color Presets (`AccentColorOption`)

| Enum | Display Name | Hex Value |
| :--- | :--- | :--- |
| `LIME_GREEN` *(Default)* | **Lime Green** | `#A3E635` *(pairs with `#0B1304` foreground, or darker forest tint on bright light themes if needed)* |
| `GOLDEN_TAUPE` | Golden Taupe | `#D4AF37` *(switches to `#8A6B12` on Golden Light for contrast)* |
| `WARM_AMBER` | Warm Amber | `#DF963C` |
| `CHAMPAGNE_GOLD` | Champagne Gold | `#BDB76B` |
| `SLATE_BLUE` | Slate Blue | `#6289B5` |
| `EMERALD_TEAL` | Emerald Teal | `#3E9E82` |
| `CORAL_TERRACOTTA` | Coral Terracotta | `#D6735C` |

---

## 3. Visual Effects Modes (`VisualEffectsMode`)

Users can select any mode directly inside **Settings → Appearance & Live Theme Studio**:
1. **Automatic *(Default)*:** Resolves to `PREMIUM_GLASS` on Android 12+ (`SDK >= 31`) with normal RAM, `BALANCED_GLASS` on Android 9–11 (`SDK < 31`), and `PERFORMANCE` on low-RAM devices (`ActivityManager.isLowRamDevice`).
2. **Premium Glass:** Full translucent glass panels (`0.78f` alpha), `1.dp` luminous borders (`0.18f` alpha), ambient gradient radial orbs blurred softly behind canvas (`56.dp`), full motion scale.
3. **Balanced Glass:** Lighter GPU overhead (`0.88f` surface alpha, `0.65f` motion scale, no continuous ambient glow blur).
4. **Performance:** Solid opaque surfaces (`1.0f` alpha), `0.dp` shadows, `0.dp` blur, `0f` extra motion scaling for low-RAM devices or battery preservation.

---

## 4. Custom Theme ARGB Persistence (`AppPreferences`)
When `themeMode == AppThemeMode.CUSTOM`, users customize four ARGB palette channels in **Settings → Appearance & Live Theme Studio** (`ThemeStudioComponents.kt`):
- `customPrimaryArgb` (default `0xFFA3E635L`)
- `customAccentArgb` (default `0xFF38BDF8L`)
- `customBackgroundArgb` (default `0xFF0A101AL`)
- `customSurfaceArgb` (default `0xFF152030L`)

`isColorDark()` evaluates `Color.luminance()` (`< 0.35f`) cleanly on both Android and JVM unit tests to switch automatically between Material `darkColorScheme` and `lightColorScheme`, while `contrastForeground()` ensures every active pill, button, and badge meets legible WCAG contrast.

---

## 5. Live Theme Preview Studio
`LiveThemePreviewCard` renders an interactive live Midnight Glass / Bento preview card containing a circular avatar badge, status badge, metric bar, and lime-green `SelectionPill` CTA updating in real time as the user adjusts presets, accents, Visual Effects Mode, card style, corner radius, or custom ARGB channels.
