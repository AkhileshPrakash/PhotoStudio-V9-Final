import { describe, expect, it } from 'vitest';
import tokensJson from '../../shared-design-tokens.json';
import { ACCENTS, LIGHT_ACCENT_INK, THEMES, getThemeById } from '../design/tokens';

const COMPONENT_SOURCES = import.meta.glob('../components/*.tsx', {
  query: '?raw',
  import: 'default',
  eager: true,
}) as Record<string, string>;

function hexToRgb(hex: string): [number, number, number] {
  const clean = hex.trim().replace('#', '');
  const full = clean.length === 3 ? clean.split('').map((c) => c + c).join('') : clean.slice(0, 6);
  const num = Number.parseInt(full, 16);
  return [(num >> 16) & 255, (num >> 8) & 255, num & 255];
}

function relLuminance([r, g, b]: [number, number, number]): number {
  const linear = [r, g, b].map((v) => {
    const s = v / 255;
    return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
  });
  return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2];
}

function contrastRatio(fgHex: string, bgHex: string): number {
  const l1 = relLuminance(hexToRgb(fgHex));
  const l2 = relLuminance(hexToRgb(bgHex));
  const [hi, lo] = l1 >= l2 ? [l1, l2] : [l2, l1];
  return (hi + 0.05) / (lo + 0.05);
}

describe('PhotoStudio V9 Global Theme Contrast & Custom Controls', () => {
  it('enforces WCAG AA (>= 4.5:1) contrast on primary, secondary, and muted text across all 12 themes', () => {
    expect(THEMES.length).toBe(12);
    for (const theme of THEMES) {
      const surfaces = [theme.tokens.bgMain, theme.tokens.bgSurface, theme.tokens.bgElevated, theme.tokens.bgInput];
      for (const bg of surfaces) {
        expect(contrastRatio(theme.tokens.textPrimary, bg), `${theme.id} textPrimary on ${bg}`).toBeGreaterThanOrEqual(4.5);
        expect(contrastRatio(theme.tokens.textSecondary, bg), `${theme.id} textSecondary on ${bg}`).toBeGreaterThanOrEqual(4.5);
        expect(contrastRatio(theme.tokens.textMuted, bg), `${theme.id} textMuted on ${bg}`).toBeGreaterThanOrEqual(4.5);
      }
    }
  });

  it('enforces WCAG AA contrast for accent buttons (--accent-text on --accent) and accessible --accent-ink on light themes', () => {
    for (const accent of ACCENTS) {
      expect(contrastRatio(accent.textOnAccent, accent.color), `${accent.id} textOnAccent`).toBeGreaterThanOrEqual(4.5);
      for (const lightTheme of THEMES.filter((t) => t.mode === 'light')) {
        const ink = LIGHT_ACCENT_INK[accent.id];
        expect(ink, `Missing light ink mapping for ${accent.id}`).toBeTruthy();
        expect(contrastRatio(ink, lightTheme.tokens.bgSurface), `${lightTheme.id} ${accent.id} accentInk`).toBeGreaterThanOrEqual(4.5);
      }
    }
    const graphite = getThemeById('graphite_studio');
    expect(graphite.id).toBe('graphite_studio');
    expect(tokensJson.themes.length).toBe(12);
  });

  it('contains zero raw HTML <select> elements in src/components views', () => {
    const entries = Object.entries(COMPONENT_SOURCES);
    expect(entries.length).toBeGreaterThan(10);
    const rawSelectViolations: string[] = [];
    for (const [file, raw] of entries) {
      const stripped = raw.replace(/\/\*[\s\S]*?\*\//g, '').replace(/\/\/.*$/gm, '');
      if (/<select[\s>]/i.test(stripped)) {
        rawSelectViolations.push(file);
      }
    }
    expect(rawSelectViolations).toEqual([]);
  });
});
