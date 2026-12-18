import rawTokens from '../../shared-design-tokens.json';

export type ThemeId =
  | 'midnight_glass'
  | 'deep_slate'
  | 'obsidian_oled'
  | 'nordic_fjord'
  | 'oceanic_abyss'
  | 'forest_pine'
  | 'graphite_studio'
  | 'nebula_indigo'
  | 'frost_light'
  | 'daylight_slate'
  | 'high_contrast_dark'
  | 'golden_taupe_legacy';

export type AccentId =
  | 'lime_pulse'
  | 'cyan_wave'
  | 'cobalt_sky'
  | 'emerald_mint'
  | 'amber_glow'
  | 'coral_spark'
  | 'violet_mist';

export type RenderingMode =
  | 'glass_full'
  | 'glass_balanced'
  | 'glass_lightweight'
  | 'opaque_performance';
export type DensityMode = 'compact' | 'comfortable' | 'spacious';

export const RENDERING_MODES: ReadonlyArray<{
  id: RenderingMode;
  title: string;
  description: string;
  blurPx: number;
}> = [
  { id: 'glass_full', title: 'Full Glassmorphism', description: '18px backdrop blur & deep ambient elevation', blurPx: 18 },
  { id: 'glass_balanced', title: 'Balanced Frosted', description: '12px frosted blur balancing polish and GPU budget', blurPx: 12 },
  { id: 'glass_lightweight', title: 'Lightweight Blur', description: '6px blur tuned for Intel Core i3 / 8 GB RAM', blurPx: 6 },
  { id: 'opaque_performance', title: 'Opaque Performance', description: 'Zero blur or shadows for maximum frame rate', blurPx: 0 },
];

export interface ThemeDefinition {
  id: ThemeId;
  name: string;
  mode: 'dark' | 'light';
  description: string;
  tokens: {
    bgMain: string;
    bgSurface: string;
    bgGlass: string;
    bgGlassSolid: string;
    bgElevated: string;
    bgSidebar: string;
    bgInput: string;
    bgHover: string;
    bgSelected: string;
    border: string;
    borderStrong: string;
    textPrimary: string;
    textSecondary: string;
    textMuted: string;
    success: string;
    warning: string;
    error: string;
    info: string;
  };
}

export interface AccentDefinition {
  id: AccentId;
  name: string;
  color: string;
  hover: string;
  textOnAccent: string;
}

export const SHARED_DESIGN_TOKENS = rawTokens;
export const THEMES: ThemeDefinition[] = rawTokens.themes as ThemeDefinition[];
export const ACCENTS: AccentDefinition[] = rawTokens.accents as AccentDefinition[];

export const DEFAULT_THEME_ID: ThemeId = rawTokens.defaultThemeId as ThemeId;
export const DEFAULT_ACCENT_ID: AccentId = rawTokens.defaultAccentId as AccentId;

export function getThemeById(id: string): ThemeDefinition {
  return THEMES.find((t) => t.id === id) || THEMES[0];
}

export function getAccentById(id: string): AccentDefinition {
  return ACCENTS.find((a) => a.id === id) || ACCENTS[0];
}

function hexToRgba(hex: string, alpha: number): string {
  const clean = hex.replace('#', '').trim();
  if (!/^[0-9a-fA-F]{6}$/.test(clean)) return hex;
  const r = parseInt(clean.slice(0, 2), 16);
  const g = parseInt(clean.slice(2, 4), 16);
  const b = parseInt(clean.slice(4, 6), 16);
  return `rgba(${r}, ${g}, ${b}, ${alpha.toFixed(2)})`;
}

export const LIGHT_ACCENT_INK: Record<AccentId, string> = {
  lime_pulse: '#3A6600',
  cyan_wave: '#0369A1',
  cobalt_sky: '#1D4ED8',
  emerald_mint: '#047857',
  amber_glow: '#9A5B00',
  coral_spark: '#BE123C',
  violet_mist: '#6D28D9',
};

export function applyDesignTokensToDocument(opts: {
  themeId: ThemeId;
  followSystemTheme: boolean;
  accentId: AccentId;
  renderingMode: RenderingMode;
  glassOpacity: number; // 0.5 - 1.0
  reducedMotion: boolean;
  uiScale: number; // 90 - 120
  density: DensityMode;
  fontFamily: 'jakarta' | 'inter' | 'system';
}): void {
  if (typeof document === 'undefined') return;
  const root = document.documentElement;

  let effectiveTheme = getThemeById(opts.themeId);
  if (opts.followSystemTheme && typeof window !== 'undefined' && window.matchMedia) {
    const prefersLight = window.matchMedia('(prefers-color-scheme: light)').matches;
    if (prefersLight && effectiveTheme.mode === 'dark') {
      effectiveTheme = getThemeById('frost_light');
    } else if (!prefersLight && effectiveTheme.mode === 'light') {
      effectiveTheme = getThemeById('midnight_glass');
    }
  }

  const accent = getAccentById(opts.accentId);
  const renderCfg = rawTokens.renderingModes[opts.renderingMode];
  const t = effectiveTheme.tokens;

  root.setAttribute('data-theme', effectiveTheme.id);
  root.setAttribute('data-color-mode', effectiveTheme.mode);
  root.setAttribute('data-rendering', opts.renderingMode);
  root.setAttribute('data-density', opts.density);
  root.setAttribute('data-reduced-motion', opts.reducedMotion ? 'true' : 'false');
  root.style.colorScheme = effectiveTheme.mode;

  const effectiveOpacity =
    opts.renderingMode === 'opaque_performance'
      ? 1
      : Math.max(0.5, Math.min(0.98, opts.glassOpacity || renderCfg.surfaceOpacity));

  const borderControl =
    effectiveTheme.mode === 'light'
      ? 'rgba(51, 65, 85, 0.52)'
      : 'rgba(205, 215, 226, 0.38)';
  const accentInk =
    effectiveTheme.mode === 'light' ? LIGHT_ACCENT_INK[accent.id] || accent.color : accent.color;

  const vars: Record<string, string> = {
    '--bg-main': t.bgMain,
    '--bg-surface': t.bgSurface,
    '--bg-glass':
      opts.renderingMode === 'opaque_performance'
        ? t.bgGlassSolid
        : hexToRgba(t.bgGlassSolid, effectiveOpacity),
    '--bg-glass-solid': t.bgGlassSolid,
    '--bg-elevated': t.bgElevated,
    '--bg-sidebar':
      opts.renderingMode === 'opaque_performance'
        ? t.bgSurface
        : hexToRgba(t.bgSurface, Math.min(0.96, effectiveOpacity + 0.12)),
    '--bg-input': t.bgInput,
    '--bg-hover': t.bgHover,
    '--bg-selected': hexToRgba(accent.color, effectiveTheme.mode === 'light' ? 0.22 : 0.16),
    '--ps-accent-soft': hexToRgba(accent.color, effectiveTheme.mode === 'light' ? 0.20 : 0.15),
    '--ps-accent': accentInk,
    '--border': t.border,
    '--border-control': borderControl,
    '--border-strong': hexToRgba(accentInk, 0.58),
    '--text-primary': t.textPrimary,
    '--text-secondary': t.textSecondary,
    '--text-muted': t.textMuted,
    '--accent': accent.color,
    '--accent-ink': accentInk,
    '--accent-hover': accent.hover,
    '--accent-text': accent.textOnAccent,
    '--secondary': t.info,
    '--success': t.success,
    '--warning': t.warning,
    '--error': t.error,
    '--info': t.info,
    '--glass-blur': `${renderCfg.blurPx}px`,
    '--glass-opacity': String(effectiveOpacity),
    '--glass-shadow': renderCfg.shadow,
    '--ui-scale': `${opts.uiScale}%`,
    '--font-sans':
      opts.fontFamily === 'inter'
        ? rawTokens.typography.fontUi
        : opts.fontFamily === 'system'
        ? 'system-ui, -apple-system, BlinkMacSystemFont, sans-serif'
        : rawTokens.typography.fontSans,
    '--font-mono': rawTokens.typography.fontMono,
  };

  for (const [k, v] of Object.entries(vars)) {
    root.style.setProperty(k, v);
  }
}
