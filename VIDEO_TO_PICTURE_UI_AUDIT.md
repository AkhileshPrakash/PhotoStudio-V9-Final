# PhotoStudio V9 — Video to Picture UI & Accessibility Audit

## 1. Design System Compliance (Android RC2 Midnight Glassmorphism & Bento)

The **Video to Picture** module (`/src/components/VideoToPictureView.tsx`) strictly follows the shared design tokens (`/shared-design-tokens.json` and `/src/design/tokens.ts`):
- **Default Theme Palette**: Midnight (`#101923`), Blue-Grey surface (`#1C2B38`), Glass surface (`#293B4B`), Lime selection (`#C5F568`), Primary text (`#E8EDF3`), Secondary text (`#9DAFBE`).
- **All 12 Themes, 7 Accents & 4 Visual Effects Modes Supported**: Automatically adapts to `glass_full` (`18px`), `glass_balanced` (`12px`), `glass_lightweight` (`6px`), and `opaque_performance` (`0px` blur for Intel UHD integrated graphics).
- **4-Panel Desktop Architecture**:
  1. **Left Queue Panel**: Single/multi-video batch queue with resolution, FPS, codec, duration badges, and remove/clear controls.
  2. **Center Video Player & Pure Decoded Frame Preview**: Frame-accurate timeline scrubber, `-10f` / `-1f` / `+1f` / `+10f` transport controls, `Set In` / `Set Out` range markers, interactive timeline thumbnail strip, zoomable (`100%`–`300%`) and fullscreen decoded frame preview without player UI overlays, plus side-by-side Candidate Comparison mode.
  3. **Right Extraction Configuration Inspector**: 9 extraction mode tabs, Smart Quality Filters, YuNet+SFace People filter with non-merge safety notice, Output Format/Quality/Resolution selector, Filename Pattern Builder with live preview, Destination selector (including Private Vault and Person Sorting Draft), and Hardware Acceleration / Windows Worker controls.
  4. **Bottom Review & Active Task Bar**: Virtualized (`<= 48` cards/page) candidate review grid with Sharpness/Luminance/Quality/dHash badges, bulk selection actions (`Select All`, `Reject Blurry`, `Keep 1 Per Scene Group`, `Commit & Save`), and real-time pause/resume/cancel task telemetry.

---

## 2. Responsive Desktop Breakpoint Verification

| Resolution | Layout Behavior | Overflow / Clipping Status |
| :--- | :--- | :--- |
| **`1366 × 768`** (Laptop HD) | 12-column responsive Bento grid wraps Queue (`col-span-12 xl:col-span-3`), Frame Preview (`col-span-12 xl:col-span-5`), and Inspector (`col-span-12 xl:col-span-4`) cleanly with independent vertical scrolling and zero horizontal page overflow. | Verified clean |
| **`1920 × 1080`** (Full HD Desktop) | Full 3-column top workspace (`3 + 5 + 4`) + bottom Review & Task workspace visible simultaneously with balanced spacing. | Verified clean |
| **`2560 × 1440`** (QHD Desktop) | High-density 4-column candidate review grid and expanded timeline thumbnail strip with crisp SVG/canvas rendering. | Verified clean |

---

## 3. Keyboard Shortcuts & Accessibility Verification

- `Space`: Play / Pause active video preview.
- `[` / `]`: Step `-1` frame / `+1` frame.
- `Shift + [` / `Shift + ]`: Step `-10` frames / `+10` frames.
- `I` / `O`: Set range start (`In`) / range end (`Out`) at current playhead timestamp.
- `C`: Capture current decoded frame immediately into the candidate review tray.
- All interactive buttons include explicit `title` / accessible labels, keyboard focus rings, and high-contrast status badges.
