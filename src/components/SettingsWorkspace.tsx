import React, { useMemo, useRef, useState } from 'react';
import {
  Search,
  Palette,
  Type,
  Gauge,
  LayoutGrid,
  Grid2x2,
  Image,
  Eye,
  Sliders,
  ScanFace,
  Cpu,
  RefreshCw,
  Smartphone,
  Shield,
  HardDrive,
  CloudCog,
  Monitor,
  Terminal,
  RotateCcw,
  Download,
  Upload,
  ArrowUp,
  ArrowDown,
  Pin,
  Lock,
} from 'lucide-react';
import { ACCENTS, RenderingMode, THEMES } from '../design/tokens';
import { PhotoStudioStore } from '../store/usePhotoStudioStore';
import { DensityMode, GalleryLayoutMode, GallerySortKey, TimeScope } from '../types';
import { ThemedSelect } from './ThemedSelect';

interface CategoryDef {
  id: string;
  num: number;
  title: string;
  subtitle: string;
  keywords: string;
  icon: React.ComponentType<{ size?: number }>;
}

export const SETTINGS_CATEGORIES: CategoryDef[] = [
  { id: 'themes', num: 1, title: 'Appearance & Themes', subtitle: '12 themes, system mode, previews', keywords: 'theme dark light midnight glass oled golden taupe', icon: Palette },
  { id: 'accent', num: 2, title: 'Accent & Typography', subtitle: '7 accents, fonts, interface scaling', keywords: 'accent lime cyan font scale typography jakarta inter', icon: Type },
  { id: 'rendering', num: 3, title: 'Layout & Rendering', subtitle: 'Glass blur, performance mode, reduced motion, density', keywords: 'glass opacity blur lightweight opaque i3 performance reduced motion density', icon: Gauge },
  { id: 'modules', num: 4, title: 'Navigation & 23 Modules', subtitle: 'Enable, hide, pin, and reorder all 23 modules', keywords: 'modules sidebar navigation pin reorder hide customize', icon: LayoutGrid },
  { id: 'dashboard', num: 5, title: 'Home Dashboard Bento', subtitle: 'Customize bento card visibility & order', keywords: 'bento home dashboard cards widgets', icon: Grid2x2 },
  { id: 'gallery', num: 6, title: 'Gallery & Media', subtitle: 'Grid/list, thumbnails, date grouping, sorting', keywords: 'gallery thumbnail grid list sort filter hidden video preview', icon: Image },
  { id: 'viewer', num: 7, title: 'Viewer & Slideshow', subtitle: 'Slideshow timer, zoom step, EXIF panel', keywords: 'viewer slideshow zoom exif metadata fullscreen', icon: Eye },
  { id: 'editor', num: 8, title: 'Photo & Video Editor', subtitle: 'Non-destructive saves, export format, FFmpeg resolution', keywords: 'editor photo video crop export format resolution original', icon: Sliders },
  { id: 'ai_people', num: 9, title: 'AI Engine & People', subtitle: 'YuNet+SFace thresholds, scan scope, manual-only lock', keywords: 'ai face yunet sface threshold people manual merge quality', icon: ScanFace },
  { id: 'workers', num: 10, title: 'Task Queue & Workers', subtitle: 'CPU/RAM limits, threads, priority', keywords: 'tasks queue workers cpu ram threads priority windows', icon: Cpu },
  { id: 'sync_backup', num: 11, title: 'Sync & Backup', subtitle: 'Auto backup, direction, conflicts, Wi-Fi restriction', keywords: 'sync backup conflict wifi concurrency destination', icon: RefreshCw },
  { id: 'devices', num: 12, title: 'Device Connections', subtitle: 'Controller URL, LAN UDP 8766, Tailscale Serve', keywords: 'android windows pairing lan discovery tailscale url port 8765 8770', icon: Smartphone },
  { id: 'security', num: 13, title: 'Security & Private Vault', subtitle: 'Auto-lock, private session timeout, log redaction', keywords: 'vault security privacy pin lock timeout redact sensitive thumbnails', icon: Shield },
  { id: 'storage', num: 14, title: 'Storage & External Drives', subtitle: 'Library root, SQLite path, cache limits, drive safety', keywords: 'storage drive external sqlite cache models hardware acceleration', icon: HardDrive },
  { id: 'settings_sync', num: 15, title: 'Cross-Device Settings Sync', subtitle: 'Opt-in preference sync across Android, Ubuntu & Windows', keywords: 'cross device sync preferences theme accent conflict', icon: CloudCog },
  { id: 'desktop', num: 16, title: 'Desktop System & Shortcuts', subtitle: 'Autostart, tray, notifications, shortcuts, updates', keywords: 'desktop login tray notifications shortcuts updates file associations', icon: Monitor },
  { id: 'diagnostics', num: 17, title: 'Runtime, Logs & Config', subtitle: 'Preview vs Native mode, log level, export/import JSON', keywords: 'runtime preview native logs diagnostics export import reset json', icon: Terminal },
];

export const SettingsWorkspace: React.FC<{
  store: PhotoStudioStore;
  initialCategory?: string;
  onStatus: (msg: string) => void;
}> = ({ store, initialCategory, onStatus }) => {
  const [selectedCat, setSelectedCat] = useState<string>(initialCategory || 'themes');
  const [query, setQuery] = useState('');
  const importRef = useRef<HTMLInputElement>(null);

  const s = store.state.settings;

  const filteredCategories = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return SETTINGS_CATEGORIES;
    return SETTINGS_CATEGORIES.filter(
      (c) =>
        c.title.toLowerCase().includes(q) ||
        c.subtitle.toLowerCase().includes(q) ||
        c.keywords.toLowerCase().includes(q)
    );
  }, [query]);

  const activeCategory =
    filteredCategories.find((c) => c.id === selectedCat) || filteredCategories[0] || SETTINGS_CATEGORIES[0];

  const handleExportJson = () => {
    const data = store.exportSettingsJson();
    const blob = new Blob([data], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `photostudio-v9-settings-${new Date().toISOString().slice(0, 10)}.json`;
    a.click();
    URL.revokeObjectURL(url);
    onStatus('Exported PhotoStudio V9 configuration JSON (no credentials included)');
  };

  return (
    <div className="flex flex-col md:flex-row h-full min-h-0 p-3 gap-3">
      {/* Left searchable 17-category rail */}
      <aside className="ps-card w-full md:w-72 shrink-0 flex flex-col min-h-0 overflow-hidden">
        <div className="p-3 border-b space-y-2" style={{ borderColor: 'var(--border)' }}>
          <div className="flex items-center justify-between">
            <span className="font-bold text-[13.5px]">Settings ({SETTINGS_CATEGORIES.length})</span>
            <button
              className="ps-btn !py-1 !px-2.5 !text-[11px]"
              onClick={() => {
                store.resetSettingsToDefault();
                onStatus('Restored all 17 settings categories to V9 Midnight defaults');
              }}
              title="Reset all settings to default"
            >
              <RotateCcw size={11} /> Reset All
            </button>
          </div>
          <div className="relative">
            <Search size={13} className="absolute left-3 top-1/2 -translate-y-1/2" style={{ color: 'var(--text-muted)' }} />
            <input
              type="text"
              className="ps-input w-full !pl-8 !py-1.5 !rounded-full text-[12px]"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search 17 categories…"
            />
          </div>
        </div>

        <nav className="flex-1 overflow-y-auto p-2 space-y-1" aria-label="Settings Categories">
          {filteredCategories.map((cat) => {
            const Icon = cat.icon;
            const active = activeCategory.id === cat.id;
            return (
              <button
                key={cat.id}
                onClick={() => setSelectedCat(cat.id)}
                className="w-full flex items-center gap-2.5 px-2.5 py-2 rounded-xl text-left cursor-pointer transition-colors"
                style={{
                  backgroundColor: active ? 'var(--accent)' : 'transparent',
                  color: active ? 'var(--accent-text)' : 'var(--text-primary)',
                }}
              >
                <span
                  className="ps-icon-circle !w-7 !h-7"
                  style={{
                    backgroundColor: active ? 'rgba(13,21,16,0.16)' : 'var(--bg-elevated)',
                    color: active ? 'var(--accent-text)' : 'var(--accent-ink)',
                  }}
                >
                  <Icon size={14} />
                </span>
                <div className="min-w-0 flex-1">
                  <div className="text-[12.5px] font-semibold truncate">
                    {cat.num}. {cat.title}
                  </div>
                  <div
                    className="text-[10.5px] truncate"
                    style={{ color: active ? 'rgba(13,21,16,0.75)' : 'var(--text-muted)' }}
                  >
                    {cat.subtitle}
                  </div>
                </div>
              </button>
            );
          })}
        </nav>
      </aside>

      {/* Right detailed settings workspace */}
      <div className="ps-card flex-1 min-w-0 overflow-y-auto p-5 space-y-5">
        <div className="border-b pb-3" style={{ borderColor: 'var(--border)' }}>
          <div className="text-[11px] font-bold uppercase tracking-wider" style={{ color: 'var(--accent-ink)' }}>
            Category {activeCategory.num} of {SETTINGS_CATEGORIES.length}
          </div>
          <h2 className="text-[18px] font-bold m-0 mt-0.5">{activeCategory.title}</h2>
          <p className="text-[12.5px] m-0 mt-0.5" style={{ color: 'var(--text-secondary)' }}>
            {activeCategory.subtitle}
          </p>
        </div>

        {/* 1. Themes */}
        {activeCategory.id === 'themes' && (
          <div className="space-y-4">
            <label className="flex items-center justify-between p-3.5 rounded-2xl border cursor-pointer" style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border)' }}>
              <div>
                <div className="font-semibold text-[13px]">Follow System Appearance</div>
                <div className="text-[11.5px]" style={{ color: 'var(--text-muted)' }}>
                  Automatically switch between Midnight Glass (dark) and Frost Glass (light) using OS preference.
                </div>
              </div>
              <input
                type="checkbox"
                checked={s.followSystemTheme}
                onChange={(e) => store.updateSettings({ followSystemTheme: e.target.checked })}
                className="w-4 h-4 accent-[var(--accent)]"
              />
            </label>

            <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-3">
              {THEMES.map((theme) => {
                const selected = s.themeId === theme.id;
                return (
                  <button
                    key={theme.id}
                    onClick={() => {
                      store.updateSettings({ themeId: theme.id });
                      onStatus(`Applied theme: ${theme.name}`);
                    }}
                    className="p-3.5 rounded-2xl border text-left cursor-pointer transition-all space-y-2.5"
                    style={{
                      backgroundColor: theme.tokens.bgSurface,
                      borderColor: selected ? 'var(--accent)' : theme.tokens.border,
                      boxShadow: selected ? '0 0 0 2px var(--accent)' : 'none',
                      color: theme.tokens.textPrimary,
                    }}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-bold text-[13px] truncate">{theme.name}</span>
                      <span
                        className="text-[10px] font-bold uppercase px-2 py-0.5 rounded-full"
                        style={{
                          backgroundColor: theme.tokens.bgGlassSolid,
                          color: theme.tokens.textSecondary,
                        }}
                      >
                        {theme.mode}
                      </span>
                    </div>
                    <div className="flex items-center gap-1.5">
                      {[theme.tokens.bgMain, theme.tokens.bgSurface, theme.tokens.bgGlassSolid, theme.tokens.textPrimary].map((hex, i) => (
                        <span
                          key={i}
                          className="w-6 h-6 rounded-full border"
                          style={{ backgroundColor: hex, borderColor: 'rgba(255,255,255,0.2)' }}
                        />
                      ))}
                    </div>
                    <div className="text-[11px] leading-snug" style={{ color: theme.tokens.textSecondary }}>
                      {theme.description}
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        )}

        {/* 2. Accent & Typography */}
        {activeCategory.id === 'accent' && (
          <div className="space-y-5">
            <div className="space-y-2.5">
              <div className="font-semibold text-[13px]">Accent Palette (7 Options)</div>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5">
                {ACCENTS.map((acc) => {
                  const active = s.accentId === acc.id;
                  return (
                    <button
                      key={acc.id}
                      onClick={() => {
                        store.updateSettings({ accentId: acc.id });
                        onStatus(`Selected accent: ${acc.name}`);
                      }}
                      className="p-3 rounded-2xl border flex items-center gap-3 cursor-pointer"
                      style={{
                        backgroundColor: 'var(--bg-elevated)',
                        borderColor: active ? acc.color : 'var(--border)',
                        boxShadow: active ? `0 0 0 2px ${acc.color}` : 'none',
                      }}
                    >
                      <span className="w-7 h-7 rounded-full shrink-0" style={{ backgroundColor: acc.color }} />
                      <span className="text-[12.5px] font-semibold truncate">{acc.name}</span>
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <label className="space-y-1.5 block">
                <span className="text-[12.5px] font-semibold">Typography Family</span>
                <ThemedSelect
                  ariaLabel="Typography Family"
                  className="w-full"
                  value={s.fontFamily}
                  onChange={(val) => store.updateSettings({ fontFamily: val as 'jakarta' | 'inter' | 'system' })}
                  options={[
                    { value: 'jakarta', label: 'Plus Jakarta Sans (Android RC2 Default)' },
                    { value: 'inter', label: 'Inter UI' },
                    { value: 'system', label: 'System Native Sans' },
                  ]}
                />
              </label>

              <label className="space-y-1.5 block">
                <span className="text-[12.5px] font-semibold">Interface Scaling ({s.uiScale}%)</span>
                <input
                  type="range"
                  min={90}
                  max={120}
                  step={5}
                  value={s.uiScale}
                  onChange={(e) => store.updateSettings({ uiScale: Number(e.target.value) })}
                  className="w-full accent-[var(--accent)]"
                />
              </label>
            </div>
          </div>
        )}

        {/* 3. Layout & Rendering + Performance Profiles */}
        {activeCategory.id === 'rendering' && (
          <div className="space-y-4">
            <div className="space-y-2">
              <div className="font-semibold text-[13px]">
                Hardware Performance Profile (Intel Core i3-10100 · 8 GB RAM Presets)
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
                {(
                  [
                    { id: 'automatic', label: 'Automatic', desc: 'Adapts to battery/AC & workload' },
                    { id: 'battery_saver', label: 'Battery Saver', desc: 'Opaque UI, 2 threads, 40% CPU cap' },
                    { id: 'smooth_ui', label: 'Smooth UI (60 FPS)', desc: 'Prioritizes UI frame budget over workers' },
                    { id: 'balanced', label: 'Balanced (Default)', desc: '6px blur, 4 threads, 65% CPU cap' },
                    { id: 'maximum_processing', label: 'Maximum Processing', desc: '6 threads, 85% CPU, 2 GB cache' },
                    { id: 'custom', label: 'Custom', desc: 'Manual rendering & worker controls' },
                  ] as const
                ).map((prof) => (
                  <button
                    key={prof.id}
                    type="button"
                    onClick={() => {
                      store.applyPerformanceProfile(prof.id);
                      onStatus(`Applied performance profile: ${prof.label}`);
                    }}
                    className="p-3 rounded-2xl border text-left cursor-pointer space-y-0.5"
                    style={{
                      backgroundColor: 'var(--bg-elevated)',
                      borderColor: s.performanceProfile === prof.id ? 'var(--accent)' : 'var(--border)',
                    }}
                  >
                    <div className="font-bold text-[12.5px]">{prof.label}</div>
                    <div className="text-[11px]" style={{ color: 'var(--text-muted)' }}>
                      {prof.desc}
                    </div>
                  </button>
                ))}
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {(
                [
                  { id: 'glass_full', title: 'Full Glassmorphism', desc: '18px backdrop blur & ambient lighting' },
                  { id: 'glass_balanced', title: 'Balanced Frosted', desc: '12px frosted blur balancing visual polish & GPU usage' },
                  { id: 'glass_lightweight', title: 'Lightweight Blur (i3 Recommended)', desc: '6px blur tuned for Intel Core i3 / 8 GB RAM' },
                  { id: 'opaque_performance', title: 'Opaque Performance', desc: 'Zero blur or shadows for lowest GPU/CPU usage' },
                ] as { id: RenderingMode; title: string; desc: string }[]
              ).map((m) => (
                <button
                  key={m.id}
                  onClick={() => store.updateSettings({ renderingMode: m.id, performanceProfile: 'custom' })}
                  className="p-3.5 rounded-2xl border text-left cursor-pointer space-y-1"
                  style={{
                    backgroundColor: 'var(--bg-elevated)',
                    borderColor: s.renderingMode === m.id ? 'var(--accent)' : 'var(--border)',
                  }}
                >
                  <div className="font-bold text-[13px]">{m.title}</div>
                  <div className="text-[11.5px]" style={{ color: 'var(--text-muted)' }}>{m.desc}</div>
                </button>
              ))}
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <label className="space-y-1.5 block">
                <span className="text-[12.5px] font-semibold">Glass Opacity ({Math.round(s.glassOpacity * 100)}%)</span>
                <input
                  type="range"
                  min={0.55}
                  max={1}
                  step={0.05}
                  value={s.glassOpacity}
                  onChange={(e) => store.updateSettings({ glassOpacity: Number(e.target.value) })}
                  className="w-full accent-[var(--accent)]"
                />
              </label>

              <label className="space-y-1.5 block">
                <span className="text-[12.5px] font-semibold">Interface Density</span>
                <ThemedSelect
                  ariaLabel="Interface Density"
                  className="w-full"
                  value={s.density}
                  onChange={(val) => store.updateSettings({ density: val as DensityMode })}
                  options={[
                    { value: 'compact', label: 'Compact (1366×768 Laptop Friendly)' },
                    { value: 'comfortable', label: 'Comfortable (Default)' },
                    { value: 'spacious', label: 'Spacious (1440p+ Displays)' },
                  ]}
                />
              </label>
            </div>

            <label className="flex items-center justify-between p-3.5 rounded-2xl border cursor-pointer" style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border)' }}>
              <div>
                <div className="font-semibold text-[13px]">Reduced Motion</div>
                <div className="text-[11.5px]" style={{ color: 'var(--text-muted)' }}>Disable non-essential animations and transitions.</div>
              </div>
              <input
                type="checkbox"
                checked={s.reducedMotion}
                onChange={(e) => store.updateSettings({ reducedMotion: e.target.checked })}
                className="w-4 h-4 accent-[var(--accent)]"
              />
            </label>
          </div>
        )}

        {/* 4. Customizable Modules */}
        {activeCategory.id === 'modules' && (
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-[12px]" style={{ color: 'var(--text-secondary)' }}>
                Disabling a module hides it from navigation without deleting any data. Core security &amp; workspace modules are protected.
              </span>
              <button className="ps-btn !py-1" onClick={store.resetModulesDefault}>
                <RotateCcw size={12} /> Restore Default Order
              </button>
            </div>
            <div className="space-y-1.5">
              {[...store.state.modules]
                .sort((a, b) => a.order - b.order)
                .map((mod, idx, arr) => (
                  <div
                    key={mod.id}
                    className="flex items-center justify-between gap-2 px-3 py-2 rounded-xl border"
                    style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border)' }}
                  >
                    <div className="flex items-center gap-2.5 min-w-0">
                      <input
                        type="checkbox"
                        checked={mod.enabled}
                        disabled={mod.lockedCore}
                        onChange={() => store.toggleModuleEnabled(mod.id)}
                        className="w-4 h-4 accent-[var(--accent)]"
                      />
                      <span className="font-semibold text-[12.5px] truncate">{mod.label}</span>
                      <span className="text-[10.5px] px-2 py-0.5 rounded-full" style={{ backgroundColor: 'var(--bg-input)', color: 'var(--text-muted)' }}>
                        {mod.group}
                      </span>
                      {mod.lockedCore && (
                        <span className="text-[10.5px] flex items-center gap-1" style={{ color: 'var(--accent-ink)' }}>
                          <Lock size={10} /> Core
                        </span>
                      )}
                    </div>
                    <div className="flex items-center gap-1 shrink-0">
                      <button
                        className="ps-btn !p-1.5"
                        title="Pin"
                        style={{ color: mod.pinned ? 'var(--accent-ink)' : 'var(--text-muted)' }}
                        onClick={() => store.toggleModulePinned(mod.id)}
                      >
                        <Pin size={12} />
                      </button>
                      <button
                        className="ps-btn !p-1.5"
                        disabled={idx === 0}
                        onClick={() => store.moveModuleOrder(mod.id, -1)}
                      >
                        <ArrowUp size={12} />
                      </button>
                      <button
                        className="ps-btn !p-1.5"
                        disabled={idx === arr.length - 1}
                        onClick={() => store.moveModuleOrder(mod.id, 1)}
                      >
                        <ArrowDown size={12} />
                      </button>
                    </div>
                  </div>
                ))}
            </div>
          </div>
        )}

        {/* 5. Home Dashboard Bento */}
        {activeCategory.id === 'dashboard' && (
          <div className="space-y-2">
            {[...store.state.dashboardCards]
              .sort((a, b) => a.order - b.order)
              .map((card, idx, arr) => (
                <div
                  key={card.id}
                  className="flex items-center justify-between px-3.5 py-2.5 rounded-xl border"
                  style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border)' }}
                >
                  <label className="flex items-center gap-2.5 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={card.visible}
                      onChange={() => store.toggleDashboardCard(card.id)}
                      className="w-4 h-4 accent-[var(--accent)]"
                    />
                    <span className="font-semibold text-[13px]">{card.label}</span>
                  </label>
                  <div className="flex gap-1">
                    <button className="ps-btn !p-1.5" disabled={idx === 0} onClick={() => store.moveDashboardCard(card.id, -1)}>
                      <ArrowUp size={12} />
                    </button>
                    <button className="ps-btn !p-1.5" disabled={idx === arr.length - 1} onClick={() => store.moveDashboardCard(card.id, 1)}>
                      <ArrowDown size={12} />
                    </button>
                  </div>
                </div>
              ))}
          </div>
        )}

        {/* 6. Gallery & Media */}
        {activeCategory.id === 'gallery' && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <label className="space-y-1.5 block">
              <span className="text-[12.5px] font-semibold">Default Layout</span>
              <ThemedSelect
                ariaLabel="Default Layout"
                className="w-full"
                value={s.galleryLayout}
                onChange={(val) => store.updateSettings({ galleryLayout: val as GalleryLayoutMode })}
                options={[
                  { value: 'grid', label: 'Photo-First Grid' },
                  { value: 'list', label: 'Detailed List' },
                ]}
              />
            </label>
            <label className="space-y-1.5 block">
              <span className="text-[12.5px] font-semibold">Default Sort Order</span>
              <ThemedSelect
                ariaLabel="Default Sort Order"
                className="w-full"
                value={s.gallerySort}
                onChange={(val) => store.updateSettings({ gallerySort: val as GallerySortKey })}
                options={[
                  { value: 'date_desc', label: 'Date Captured (Newest First)' },
                  { value: 'date_asc', label: 'Date Captured (Oldest First)' },
                  { value: 'name_asc', label: 'Filename (A–Z)' },
                  { value: 'size_desc', label: 'File Size (Largest First)' },
                ]}
              />
            </label>
            <label className="space-y-1.5 block">
              <span className="text-[12.5px] font-semibold">Thumbnail Size ({s.thumbnailSize}px)</span>
              <input
                type="range"
                min={140}
                max={280}
                step={10}
                value={s.thumbnailSize}
                onChange={(e) => store.updateSettings({ thumbnailSize: Number(e.target.value) })}
                className="w-full accent-[var(--accent)]"
              />
            </label>
            <label className="space-y-1.5 block">
              <span className="text-[12.5px] font-semibold">Default Date Grouping</span>
              <ThemedSelect
                ariaLabel="Default Date Grouping"
                className="w-full"
                value={s.defaultTimeScope}
                onChange={(val) => store.updateSettings({ defaultTimeScope: val as TimeScope })}
                options={[
                  { value: 'all', label: 'All' },
                  { value: 'years', label: 'By Year' },
                  { value: 'months', label: 'By Month' },
                  { value: 'days', label: 'By Day' },
                ]}
              />
            </label>
            <label className="flex items-center gap-2.5 p-3 rounded-xl border cursor-pointer" style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border)' }}>
              <input
                type="checkbox"
                checked={s.showMetadataBadges}
                onChange={(e) => store.updateSettings({ showMetadataBadges: e.target.checked })}
                className="accent-[var(--accent)]"
              />
              <span className="text-[12.5px]">Show filename &amp; date captions on grid tiles</span>
            </label>
            <label className="flex items-center gap-2.5 p-3 rounded-xl border cursor-pointer" style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border)' }}>
              <input
                type="checkbox"
                checked={s.videoHoverPreview}
                onChange={(e) => store.updateSettings({ videoHoverPreview: e.target.checked })}
                className="accent-[var(--accent)]"
              />
              <span className="text-[12.5px]">Enable video preview badges</span>
            </label>
          </div>
        )}

        {/* 7. Viewer & Slideshow */}
        {activeCategory.id === 'viewer' && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <label className="space-y-1.5 block">
              <span className="text-[12.5px] font-semibold">Slideshow Interval ({s.slideshowIntervalSec}s)</span>
              <input
                type="range"
                min={2}
                max={20}
                value={s.slideshowIntervalSec}
                onChange={(e) => store.updateSettings({ slideshowIntervalSec: Number(e.target.value) })}
                className="w-full accent-[var(--accent)]"
              />
            </label>
            <label className="space-y-1.5 block">
              <span className="text-[12.5px] font-semibold">Zoom Step ({s.viewerZoomStep}%)</span>
              <input
                type="range"
                min={10}
                max={50}
                step={5}
                value={s.viewerZoomStep}
                onChange={(e) => store.updateSettings({ viewerZoomStep: Number(e.target.value) })}
                className="w-full accent-[var(--accent)]"
              />
            </label>
            <label className="flex items-center gap-2.5 p-3 rounded-xl border cursor-pointer sm:col-span-2" style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border)' }}>
              <input
                type="checkbox"
                checked={s.viewerShowExifPanel}
                onChange={(e) => store.updateSettings({ viewerShowExifPanel: e.target.checked })}
                className="accent-[var(--accent)]"
              />
              <span className="text-[12.5px]">Open EXIF &amp; Manual Tagging side panel by default in viewer</span>
            </label>
          </div>
        )}

        {/* 8. Photo & Video Editor + Video to Picture Extraction Preferences */}
        {activeCategory.id === 'editor' && (
          <div className="space-y-5">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <label className="space-y-1.5 block">
                <span className="text-[12.5px] font-semibold">Photo Export Format</span>
                <ThemedSelect
                  ariaLabel="Photo Export Format"
                  className="w-full"
                  value={s.editorExportFormat}
                  onChange={(val) => store.updateSettings({ editorExportFormat: val as 'png' | 'jpeg' | 'webp' })}
                  options={[
                    { value: 'png', label: 'PNG (Lossless)' },
                    { value: 'jpeg', label: 'JPEG (95% Quality)' },
                    { value: 'webp', label: 'WebP' },
                  ]}
                />
              </label>
              <label className="space-y-1.5 block">
                <span className="text-[12.5px] font-semibold">Video Export Resolution (FFmpeg Native)</span>
                <ThemedSelect
                  ariaLabel="Video Export Resolution"
                  className="w-full"
                  value={s.videoDefaultResolution}
                  onChange={(val) => store.updateSettings({ videoDefaultResolution: val as 'source' | '2160p' | '1080p' | '720p' })}
                  options={[
                    { value: 'source', label: 'Original Resolution' },
                    { value: '2160p', label: '4K (2160p)' },
                    { value: '1080p', label: 'Full HD (1080p)' },
                    { value: '720p', label: 'HD (720p)' },
                  ]}
                />
              </label>
              <label className="flex items-center gap-2.5 p-3 rounded-xl border sm:col-span-2" style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border)' }}>
                <input
                  type="checkbox"
                  checked={s.editorPreserveOriginal}
                  onChange={(e) => store.updateSettings({ editorPreserveOriginal: e.target.checked })}
                  className="accent-[var(--accent)]"
                />
                <span className="text-[12.5px]">Always preserve original files (save edited copies into Edited/)</span>
              </label>
            </div>

            {/* Video to Picture Default Preferences (Section 18 requirement) */}
            <div className="pt-4 border-t space-y-3" style={{ borderColor: 'var(--border)' }}>
              <div className="font-bold text-[13.5px]" style={{ color: 'var(--accent-ink)' }}>
                Video to Picture Extraction Defaults
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <label className="space-y-1.5 block">
                  <span className="text-[12.5px] font-semibold">Default Extraction Mode</span>
                  <ThemedSelect
                    ariaLabel="Default Extraction Mode"
                    className="w-full"
                    value={s.v2p.defaultMode}
                    onChange={(val) => store.updateV2PSettings({ defaultMode: val as typeof s.v2p.defaultMode })}
                    options={[
                      { value: 'manual', label: 'Manual Frame Extraction' },
                      { value: 'time_interval', label: 'Time Interval' },
                      { value: 'frame_interval', label: 'Frame Interval Step' },
                      { value: 'fixed_count', label: 'Fixed Picture Count' },
                      { value: 'scene_change', label: 'Scene Change Detection' },
                      { value: 'best_picture', label: 'Best Picture Selection' },
                      { value: 'smart', label: 'Smart Quality Filter' },
                      { value: 'people', label: 'AI People Match (YuNet+SFace)' },
                    ]}
                  />
                </label>

                <label className="space-y-1.5 block">
                  <span className="text-[12.5px] font-semibold">Default Picture Format</span>
                  <ThemedSelect
                    ariaLabel="Default Picture Format"
                    className="w-full"
                    value={s.v2p.defaultFormat}
                    onChange={(val) => store.updateV2PSettings({ defaultFormat: val as typeof s.v2p.defaultFormat })}
                    options={[
                      { value: 'jpg', label: `JPEG (${s.v2p.jpegQuality}% Quality)` },
                      { value: 'png', label: 'PNG (Lossless)' },
                      { value: 'webp', label: 'WebP' },
                      { value: 'tiff', label: 'TIFF' },
                      { value: 'bmp', label: 'BMP' },
                    ]}
                  />
                </label>

                <label className="space-y-1.5 block">
                  <span className="text-[12.5px] font-semibold">Default Time Interval ({s.v2p.defaultIntervalSec}s)</span>
                  <input
                    type="number"
                    min={0.5}
                    max={60}
                    step={0.5}
                    className="ps-input w-full"
                    value={s.v2p.defaultIntervalSec}
                    onChange={(e) => store.updateV2PSettings({ defaultIntervalSec: Math.max(0.5, Number(e.target.value)) })}
                  />
                </label>

                <label className="space-y-1.5 block">
                  <span className="text-[12.5px] font-semibold">Default Output Filename Pattern</span>
                  <input
                    type="text"
                    className="ps-input w-full font-mono text-[12px]"
                    value={s.v2p.filenamePattern}
                    onChange={(e) => store.updateV2PSettings({ filenamePattern: e.target.value })}
                  />
                </label>

                <label className="space-y-1.5 block">
                  <span className="text-[12.5px] font-semibold">Hardware Decoding Policy</span>
                  <ThemedSelect
                    ariaLabel="Hardware Decoding Policy"
                    className="w-full"
                    value={s.v2p.hardwareAcceleration}
                    onChange={(val) =>
                      store.updateV2PSettings({
                        hardwareAcceleration: val as typeof s.v2p.hardwareAcceleration,
                      })
                    }
                    options={[
                      { value: 'auto', label: 'Auto (VA-API / Quick Sync → Software Fallback)' },
                      { value: 'vaapi', label: 'VA-API (Ubuntu Intel UHD 630)' },
                      { value: 'qsv', label: 'Intel Quick Sync' },
                      { value: 'software', label: 'Software Decoding Only' },
                    ]}
                  />
                </label>

                <label className="space-y-1.5 block">
                  <span className="text-[12.5px] font-semibold">Windows Worker Participation</span>
                  <ThemedSelect
                    ariaLabel="Windows Worker Participation"
                    className="w-full"
                    value={s.v2p.windowsWorkerMode}
                    onChange={(val) =>
                      store.updateV2PSettings({
                        windowsWorkerMode: val as typeof s.v2p.windowsWorkerMode,
                      })
                    }
                    options={[
                      { value: 'auto_select', label: 'Automatic (Compare LAN Transfer vs Local Decode)' },
                      { value: 'ubuntu_only', label: 'Ubuntu Primary PC Only' },
                      { value: 'windows_worker', label: 'Windows Worker Laptop When Online' },
                      { value: 'distributed_batch', label: 'Distributed Multi-Video Batch Split' },
                    ]}
                  />
                </label>

                <label className="flex items-center gap-2.5 p-3 rounded-xl border cursor-pointer" style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border)' }}>
                  <input
                    type="checkbox"
                    checked={s.v2p.skipBlurryFrames}
                    onChange={(e) => store.updateV2PSettings({ skipBlurryFrames: e.target.checked })}
                    className="accent-[var(--accent)]"
                  />
                  <span className="text-[12.5px]">Skip blurry frames by default (Laplacian filter)</span>
                </label>

                <label className="flex items-center gap-2.5 p-3 rounded-xl border cursor-pointer" style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border)' }}>
                  <input
                    type="checkbox"
                    checked={s.v2p.reviewBeforeExport}
                    onChange={(e) => store.updateV2PSettings({ reviewBeforeExport: e.target.checked })}
                    className="accent-[var(--accent)]"
                  />
                  <span className="text-[12.5px]">Open Preview &amp; Review Workspace before exporting</span>
                </label>
              </div>
            </div>
          </div>
        )}

        {/* 9. AI Engine & People */}
        {activeCategory.id === 'ai_people' && (
          <div className="space-y-4">
            <div className="p-3.5 rounded-2xl border text-[12.5px]" style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--accent)' }}>
              <strong style={{ color: 'var(--accent-ink)' }}>Manual-Only People Lock Active:</strong> PhotoStudio V9 enforces manual identity management. People profiles are never auto-merged, and face embeddings stay 100% local (YuNet + SFace ONNX).
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <label className="space-y-1.5 block">
                <span className="text-[12.5px] font-semibold">Auto-Assign Threshold ({Math.round(s.autoAssignThreshold * 100)}%)</span>
                <input
                  type="range"
                  min={0.8}
                  max={0.98}
                  step={0.01}
                  value={s.autoAssignThreshold}
                  onChange={(e) => store.updateSettings({ autoAssignThreshold: Number(e.target.value) })}
                  className="w-full accent-[var(--accent)]"
                />
              </label>
              <label className="space-y-1.5 block">
                <span className="text-[12.5px] font-semibold">Pending Review Minimum ({Math.round(s.reviewThreshold * 100)}%)</span>
                <input
                  type="range"
                  min={0.6}
                  max={0.85}
                  step={0.01}
                  value={s.reviewThreshold}
                  onChange={(e) => store.updateSettings({ reviewThreshold: Number(e.target.value) })}
                  className="w-full accent-[var(--accent)]"
                />
              </label>
              <label className="space-y-1.5 block">
                <span className="text-[12.5px] font-semibold">Scan Scope</span>
                <ThemedSelect
                  ariaLabel="AI Scan Scope"
                  className="w-full"
                  value={s.aiScanScope}
                  onChange={(val) => store.updateSettings({ aiScanScope: val as 'incremental' | 'full_library' | 'selected_folders' })}
                  options={[
                    { value: 'incremental', label: 'Incremental (Unprocessed Files Only)' },
                    { value: 'full_library', label: 'Full Library' },
                    { value: 'selected_folders', label: 'Selected Folders' },
                  ]}
                />
              </label>
              <label className="flex items-center gap-2.5 p-3 rounded-xl border cursor-pointer" style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border)' }}>
                <input
                  type="checkbox"
                  checked={s.aiBackgroundProcessing}
                  onChange={(e) => store.updateSettings({ aiBackgroundProcessing: e.target.checked })}
                  className="accent-[var(--accent)]"
                />
                <span className="text-[12.5px]">Allow background AI task execution</span>
              </label>
            </div>
          </div>
        )}

        {/* 10. Task Queue & Workers */}
        {activeCategory.id === 'workers' && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <label className="space-y-1.5 block">
              <span className="text-[12.5px] font-semibold">Max Local Worker Threads ({s.maxWorkerThreads})</span>
              <input
                type="range"
                min={1}
                max={16}
                value={s.maxWorkerThreads}
                onChange={(e) => store.updateSettings({ maxWorkerThreads: Number(e.target.value) })}
                className="w-full accent-[var(--accent)]"
              />
            </label>
            <label className="space-y-1.5 block">
              <span className="text-[12.5px] font-semibold">CPU Usage Cap ({s.cpuLimitPercent}%)</span>
              <input
                type="range"
                min={20}
                max={100}
                step={5}
                value={s.cpuLimitPercent}
                onChange={(e) => store.updateSettings({ cpuLimitPercent: Number(e.target.value) })}
                className="w-full accent-[var(--accent)]"
              />
            </label>
            <label className="space-y-1.5 block">
              <span className="text-[12.5px] font-semibold">RAM Usage Cap ({s.ramLimitMb} MB)</span>
              <input
                type="range"
                min={512}
                max={8192}
                step={256}
                value={s.ramLimitMb}
                onChange={(e) => store.updateSettings({ ramLimitMb: Number(e.target.value) })}
                className="w-full accent-[var(--accent)]"
              />
            </label>
            <label className="space-y-1.5 block">
              <span className="text-[12.5px] font-semibold">Default Task Priority (P{s.defaultTaskPriority})</span>
              <input
                type="range"
                min={1}
                max={10}
                value={s.defaultTaskPriority}
                onChange={(e) => store.updateSettings({ defaultTaskPriority: Number(e.target.value) })}
                className="w-full accent-[var(--accent)]"
              />
            </label>
          </div>
        )}

        {/* 11. Sync & Backup */}
        {activeCategory.id === 'sync_backup' && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <label className="space-y-1.5 block">
              <span className="text-[12.5px] font-semibold">Synchronization Direction</span>
              <ThemedSelect
                ariaLabel="Synchronization Direction"
                className="w-full"
                value={s.syncDirection}
                onChange={(val) => store.updateSettings({ syncDirection: val as 'bidirectional' | 'android_to_desktop' | 'desktop_to_android' })}
                options={[
                  { value: 'bidirectional', label: 'Bidirectional (Tombstone-Aware)' },
                  { value: 'android_to_desktop', label: 'Android Backup → Ubuntu Only' },
                  { value: 'desktop_to_android', label: 'Ubuntu → Android Mirror' },
                ]}
              />
            </label>
            <label className="space-y-1.5 block">
              <span className="text-[12.5px] font-semibold">Conflict Handling</span>
              <ThemedSelect
                ariaLabel="Conflict Handling"
                className="w-full"
                value={s.syncConflictPolicy}
                onChange={(val) => store.updateSettings({ syncConflictPolicy: val as 'keep_both' | 'skip_existing' | 'manual_review' })}
                options={[
                  { value: 'keep_both', label: 'Keep Both (Non-Destructive Default)' },
                  { value: 'skip_existing', label: 'Skip Matching SHA-256' },
                  { value: 'manual_review', label: 'Prompt Manual Resolution' },
                ]}
              />
            </label>
            <label className="space-y-1.5 block">
              <span className="text-[12.5px] font-semibold">Backup Destination Folder</span>
              <input
                className="ps-input w-full font-mono text-[12px]"
                value={s.backupDestination}
                onChange={(e) => store.updateSettings({ backupDestination: e.target.value })}
              />
            </label>
            <label className="space-y-1.5 block">
              <span className="text-[12.5px] font-semibold">Transfer Concurrency ({s.transferConcurrency} streams)</span>
              <input
                type="range"
                min={1}
                max={6}
                value={s.transferConcurrency}
                onChange={(e) => store.updateSettings({ transferConcurrency: Number(e.target.value) })}
                className="w-full accent-[var(--accent)]"
              />
            </label>
            <label className="flex items-center gap-2.5 p-3 rounded-xl border cursor-pointer" style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border)' }}>
              <input
                type="checkbox"
                checked={s.autoBackupEnabled}
                onChange={(e) => store.updateSettings({ autoBackupEnabled: e.target.checked })}
                className="accent-[var(--accent)]"
              />
              <span className="text-[12.5px]">Enable Automatic Android Backup</span>
            </label>
            <label className="flex items-center gap-2.5 p-3 rounded-xl border cursor-pointer" style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border)' }}>
              <input
                type="checkbox"
                checked={s.wifiOnlySync}
                onChange={(e) => store.updateSettings({ wifiOnlySync: e.target.checked })}
                className="accent-[var(--accent)]"
              />
              <span className="text-[12.5px]">Require Unmetered LAN Wi-Fi for Bulk Media Sync</span>
            </label>
          </div>
        )}

        {/* 12. Device Connections */}
        {activeCategory.id === 'devices' && (
          <div className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <label className="space-y-1.5 block sm:col-span-2">
                <span className="text-[12.5px] font-semibold">Controller HTTPS Endpoint (Runtime Configurable)</span>
                <input
                  className="ps-input w-full font-mono text-[12.5px]"
                  value={s.controllerUrl}
                  onChange={(e) => store.updateSettings({ controllerUrl: e.target.value })}
                  placeholder="https://127.0.0.1:8767"
                />
              </label>
              <label className="space-y-1.5 block">
                <span className="text-[12.5px] font-semibold">Online Task Manager Bind Host (Loopback Only)</span>
                <input className="ps-input w-full font-mono" value={`${s.controllerBindHost}:${s.onlineTmPort}`} readOnly />
              </label>
              <label className="flex items-center gap-2.5 p-3 rounded-xl border cursor-pointer" style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border)' }}>
                <input
                  type="checkbox"
                  checked={s.lanDiscoveryEnabled}
                  onChange={(e) => store.updateSettings({ lanDiscoveryEnabled: e.target.checked })}
                  className="accent-[var(--accent)]"
                />
                <span className="text-[12.5px]">LAN UDP Discovery (Port 8766 · PHOTOSTUDIO_DISCOVER_V1)</span>
              </label>
            </div>
            <label className="flex items-center gap-2.5 p-3 rounded-xl border cursor-pointer" style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border)' }}>
              <input
                type="checkbox"
                checked={s.tailscalePrivateOnly}
                onChange={(e) => store.updateSettings({ tailscalePrivateOnly: e.target.checked })}
                className="accent-[var(--accent)]"
              />
              <span className="text-[12.5px]">Enforce Private LAN / Tailscale Serve Only (Never expose publicly)</span>
            </label>
          </div>
        )}

        {/* 13. Security & Private Vault */}
        {activeCategory.id === 'security' && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <label className="space-y-1.5 block">
              <span className="text-[12.5px] font-semibold">Vault Auto-Lock ({s.vaultAutoLockMinutes} min)</span>
              <input
                type="range"
                min={1}
                max={60}
                value={s.vaultAutoLockMinutes}
                onChange={(e) => store.updateSettings({ vaultAutoLockMinutes: Number(e.target.value) })}
                className="w-full accent-[var(--accent)]"
              />
            </label>
            <label className="space-y-1.5 block">
              <span className="text-[12.5px] font-semibold">Private API Session TTL ({s.privateSessionTimeoutMin} min)</span>
              <input
                type="range"
                min={5}
                max={60}
                value={s.privateSessionTimeoutMin}
                onChange={(e) => store.updateSettings({ privateSessionTimeoutMin: Number(e.target.value) })}
                className="w-full accent-[var(--accent)]"
              />
            </label>
            <label className="flex items-center gap-2.5 p-3 rounded-xl border cursor-pointer" style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border)' }}>
              <input
                type="checkbox"
                checked={s.maskSensitiveThumbnails}
                onChange={(e) => store.updateSettings({ maskSensitiveThumbnails: e.target.checked })}
                className="accent-[var(--accent)]"
              />
              <span className="text-[12.5px]">Mask sensitive vault thumbnails when app loses focus</span>
            </label>
            <label className="flex items-center gap-2.5 p-3 rounded-xl border cursor-pointer" style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border)' }}>
              <input
                type="checkbox"
                checked={s.redactLogs}
                onChange={(e) => store.updateSettings({ redactLogs: e.target.checked })}
                className="accent-[var(--accent)]"
              />
              <span className="text-[12.5px]">Redact auth tokens &amp; private paths in diagnostics logs</span>
            </label>
          </div>
        )}

        {/* 14. Storage & External Drives */}
        {activeCategory.id === 'storage' && (
          <div className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <label className="space-y-1.5 block">
                <span className="text-[12.5px] font-semibold">External Media Library Root</span>
                <input
                  className="ps-input w-full font-mono text-[12px]"
                  value={s.mediaRootPath}
                  onChange={(e) => store.updateSettings({ mediaRootPath: e.target.value })}
                />
              </label>
              <label className="space-y-1.5 block">
                <span className="text-[12.5px] font-semibold">SQLite WAL Database Location</span>
                <input
                  className="ps-input w-full font-mono text-[12px]"
                  value={s.dbLocation}
                  onChange={(e) => store.updateSettings({ dbLocation: e.target.value })}
                />
              </label>
              <label className="space-y-1.5 block">
                <span className="text-[12.5px] font-semibold">Thumbnail Cache Path</span>
                <input
                  className="ps-input w-full font-mono text-[12px]"
                  value={s.cacheLocation}
                  onChange={(e) => store.updateSettings({ cacheLocation: e.target.value })}
                />
              </label>
              <label className="space-y-1.5 block">
                <span className="text-[12.5px] font-semibold">ONNX Model Directory (YuNet / SFace)</span>
                <input
                  className="ps-input w-full font-mono text-[12px]"
                  value={s.modelDirPath}
                  onChange={(e) => store.updateSettings({ modelDirPath: e.target.value })}
                />
              </label>
              <label className="space-y-1.5 block">
                <span className="text-[12.5px] font-semibold">Thumbnail Cache Limit ({s.cacheLimitMb} MB)</span>
                <input
                  type="range"
                  min={256}
                  max={8192}
                  step={256}
                  value={s.cacheLimitMb}
                  onChange={(e) => store.updateSettings({ cacheLimitMb: Number(e.target.value) })}
                  className="w-full accent-[var(--accent)]"
                />
              </label>
              <label className="flex items-center gap-2.5 p-3 rounded-xl border cursor-pointer" style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border)' }}>
                <input
                  type="checkbox"
                  checked={s.hardwareAcceleration}
                  onChange={(e) => store.updateSettings({ hardwareAcceleration: e.target.checked })}
                  className="accent-[var(--accent)]"
                />
                <span className="text-[12.5px]">Enable hardware video/image acceleration when available</span>
              </label>
            </div>
            <label className="flex items-center gap-2.5 p-3 rounded-xl border cursor-pointer" style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border)' }}>
              <input
                type="checkbox"
                checked={s.driveMounted}
                onChange={(e) => store.updateSettings({ driveMounted: e.target.checked })}
                className="accent-[var(--accent)]"
              />
              <span className="text-[12.5px]">External Drive Mounted (uncheck to test safe offline-drive guard)</span>
            </label>
          </div>
        )}

        {/* 15. Cross-Device Settings Sync */}
        {activeCategory.id === 'settings_sync' && (
          <div className="space-y-4">
            <label className="flex items-center justify-between p-3.5 rounded-2xl border cursor-pointer" style={{ backgroundColor: 'var(--bg-elevated)', borderColor: s.settingsSync.enabled ? 'var(--accent)' : 'var(--border)' }}>
              <div>
                <div className="font-bold text-[13px]">Enable Opt-In Cross-Device Preference Sync</div>
                <div className="text-[11.5px]" style={{ color: 'var(--text-muted)' }}>
                  Synchronizes safe visual &amp; organization preferences across authenticated Android, Ubuntu, and Windows devices. Hardware limits, paths, passwords, and tokens are NEVER synchronized.
                </div>
              </div>
              <input
                type="checkbox"
                checked={s.settingsSync.enabled}
                onChange={(e) =>
                  store.updateSettings({ settingsSync: { ...s.settingsSync, enabled: e.target.checked } })
                }
                className="w-4 h-4 accent-[var(--accent)]"
              />
            </label>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              {(
                [
                  ['syncTheme', 'Theme Selection'],
                  ['syncAccent', 'Accent Color'],
                  ['syncGallerySort', 'Gallery Sorting & Grouping'],
                  ['syncFavourites', 'Favourites & Album Preferences'],
                  ['syncDashboard', 'Bento Dashboard Layout'],
                  ['syncModuleVisibility', 'Module Visibility & Pinning'],
                ] as const
              ).map(([key, label]) => (
                <label
                  key={key}
                  className="flex items-center gap-2.5 p-3 rounded-xl border cursor-pointer"
                  style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border)', opacity: s.settingsSync.enabled ? 1 : 0.55 }}
                >
                  <input
                    type="checkbox"
                    disabled={!s.settingsSync.enabled}
                    checked={s.settingsSync[key]}
                    onChange={(e) =>
                      store.updateSettings({
                        settingsSync: { ...s.settingsSync, [key]: e.target.checked },
                      })
                    }
                    className="accent-[var(--accent)]"
                  />
                  <span className="text-[12.5px]">{label}</span>
                </label>
              ))}
            </div>

            <label className="space-y-1.5 block max-w-sm">
              <span className="text-[12.5px] font-semibold">Conflict Resolution</span>
              <ThemedSelect
                ariaLabel="Settings Sync Conflict Resolution"
                className="w-full"
                value={s.settingsSync.conflictStrategy}
                onChange={(val) =>
                  store.updateSettings({
                    settingsSync: {
                      ...s.settingsSync,
                      conflictStrategy: val as 'newest_wins' | 'desktop_wins' | 'ask_manual',
                    },
                  })
                }
                options={[
                  { value: 'newest_wins', label: 'Newest Timestamp Wins' },
                  { value: 'desktop_wins', label: 'Ubuntu Desktop Wins' },
                  { value: 'ask_manual', label: 'Prompt Manual Choice' },
                ]}
              />
            </label>
          </div>
        )}

        {/* 16. Desktop System & Shortcuts */}
        {activeCategory.id === 'desktop' && (
          <div className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {(
                [
                  ['startOnLogin', 'Start PhotoStudio on Ubuntu / Windows login'],
                  ['minimizeToTray', 'Minimize to system tray when closed'],
                  ['backgroundController', 'Keep local Python controller active in background'],
                  ['desktopNotifications', 'Show native desktop notifications for sync & AI reviews'],
                  ['fileAssociations', 'Register image/video file associations'],
                ] as const
              ).map(([key, label]) => (
                <label key={key} className="flex items-center gap-2.5 p-3 rounded-xl border cursor-pointer" style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border)' }}>
                  <input
                    type="checkbox"
                    checked={s[key]}
                    onChange={(e) => store.updateSettings({ [key]: e.target.checked })}
                    className="accent-[var(--accent)]"
                  />
                  <span className="text-[12.5px]">{label}</span>
                </label>
              ))}
            </div>
            <div className="p-3.5 rounded-2xl border space-y-1.5 text-[12px]" style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border)' }}>
              <div className="font-bold" style={{ color: 'var(--accent-ink)' }}>Keyboard Shortcuts</div>
              <div className="grid grid-cols-2 gap-1.5 font-mono text-[11.5px]">
                <span>Alt + Left / Right</span><span style={{ color: 'var(--text-secondary)' }}>Navigate history</span>
                <span>Arrow Left / Right</span><span style={{ color: 'var(--text-secondary)' }}>Prev / Next in Viewer</span>
                <span>+ / - / Mouse Wheel</span><span style={{ color: 'var(--text-secondary)' }}>Zoom in Viewer</span>
                <span>Space</span><span style={{ color: 'var(--text-secondary)' }}>Toggle Slideshow</span>
                <span>Shift / Ctrl + Click</span><span style={{ color: 'var(--text-secondary)' }}>Multi-select media</span>
              </div>
            </div>
          </div>
        )}

        {/* 17. Runtime, Logs & Config */}
        {activeCategory.id === 'diagnostics' && (
          <div className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <label className="space-y-1.5 block">
                <span className="text-[12.5px] font-semibold">Operating Mode</span>
                <ThemedSelect
                  ariaLabel="Operating Mode"
                  className="w-full"
                  value={s.runtimeMode}
                  onChange={(val) => store.updateSettings({ runtimeMode: val as 'preview' | 'native' })}
                  options={[
                    { value: 'preview', label: 'Browser Preview Mode (Synthetic Demo Data)' },
                    { value: 'native', label: 'Native Application Mode (Real Python Controller)' },
                  ]}
                />
              </label>
              <label className="space-y-1.5 block">
                <span className="text-[12.5px] font-semibold">Diagnostic Log Level</span>
                <ThemedSelect
                  ariaLabel="Diagnostic Log Level"
                  className="w-full"
                  value={s.logLevel}
                  onChange={(val) => store.updateSettings({ logLevel: val as 'error' | 'warn' | 'info' | 'debug' })}
                  options={[
                    { value: 'error', label: 'Error' },
                    { value: 'warn', label: 'Warning' },
                    { value: 'info', label: 'Info' },
                    { value: 'debug', label: 'Debug' },
                  ]}
                />
              </label>
            </div>

            {store.connection.status === 'connected' && (
              <div
                className="p-4 rounded-xl border space-y-3"
                style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border)' }}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="text-[13px] font-bold flex items-center gap-2">
                      <Shield size={14} style={{ color: 'var(--accent-ink)' }} />
                      Library Safety Mode:{' '}
                      <span>
                        {store.connection.functionalTestMode
                          ? 'Mode B · Isolated Functional Test Mode (Writable Isolated DB)'
                          : 'Mode A · Read-Only Personal Library Preview'}
                      </span>
                    </div>
                    <div className="text-[11.5px] mt-1" style={{ color: 'var(--text-muted)' }}>
                      Isolated DB: <code>{store.connection.isolatedDbPath || 'N/A'}</code> · Output Dir:{' '}
                      <code>{store.connection.v9OutputDir || 'N/A'}</code> · External Media:{' '}
                      {store.connection.externalMediaReadOnly ? 'Strictly Read-Only' : 'Writable'}
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {store.connection.safePreviewMode ? (
                      <button
                        type="button"
                        className="ps-btn-primary !py-1.5"
                        onClick={async () => {
                          const res = await store.setOperatingMode('functional_test', true);
                          onStatus(res.ok ? res.message || 'Enabled Functional Test Mode' : res.error || 'Preflight blocked');
                        }}
                      >
                        Enable Mode B (Functional Test Mode)
                      </button>
                    ) : (
                      <button
                        type="button"
                        className="ps-btn !py-1.5"
                        onClick={async () => {
                          const res = await store.setOperatingMode('readonly_preview', true);
                          onStatus(res.ok ? res.message || 'Switched to Mode A' : res.error || 'Mode switch failed');
                        }}
                      >
                        Switch to Mode A (Read-Only)
                      </button>
                    )}
                    {store.connection.backupExists && (
                      <button
                        type="button"
                        className="ps-btn-danger !py-1.5"
                        onClick={async () => {
                          const res = await store.restoreDbBackup(true);
                          onStatus(res.ok ? res.message || 'Backup restored' : res.error || 'Restore failed');
                        }}
                      >
                        <RotateCcw size={13} /> Restore Pre-Test Backup ({store.connection.backupUpdatedAt || 'baseline'})
                      </button>
                    )}
                  </div>
                </div>
              </div>
            )}

            <div className="flex flex-wrap gap-2 pt-2">
              <button className="ps-btn-primary" onClick={handleExportJson}>
                <Download size={14} /> Export Configuration JSON
              </button>
              <input
                ref={importRef}
                type="file"
                accept="application/json"
                className="hidden"
                onChange={async (e) => {
                  const file = e.target.files?.[0];
                  if (!file) return;
                  const txt = await file.text();
                  const res = store.importSettingsJson(txt);
                  onStatus(res.ok ? 'Imported PhotoStudio configuration JSON' : `Import error: ${res.error}`);
                  e.target.value = '';
                }}
              />
              <button className="ps-btn" onClick={() => importRef.current?.click()}>
                <Upload size={14} /> Import Configuration JSON
              </button>
              <button
                className="ps-btn-danger ml-auto"
                onClick={() => {
                  store.resetDemoLibrary();
                  onStatus('Reset preview workspace to default dataset');
                }}
              >
                <RotateCcw size={14} /> Reset Preview Workspace
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
