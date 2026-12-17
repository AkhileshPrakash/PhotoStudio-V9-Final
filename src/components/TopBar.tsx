import React, { useRef } from 'react';
import {
  ArrowLeft,
  ArrowRight,
  Search,
  Upload,
  ChevronRight,
  Palette,
  Wifi,
  WifiOff,
  FlaskConical,
  LayoutGrid,
  List,
} from 'lucide-react';
import {
  BackendConnectionState,
  GalleryLayoutMode,
  GallerySortKey,
  NavSection,
  RuntimeMode,
  TimeScope,
} from '../types';
import { ThemedSelect } from './ThemedSelect';

interface TopBarProps {
  currentView: NavSection;
  breadcrumb: string[];
  onBreadcrumbReset: () => void;
  canBack: boolean;
  canForward: boolean;
  onBack: () => void;
  onForward: () => void;
  timeScope: TimeScope;
  onTimeScopeChange: (scope: TimeScope) => void;
  showGalleryControls: boolean;
  galleryLayout: GalleryLayoutMode;
  onGalleryLayoutChange: (m: GalleryLayoutMode) => void;
  gallerySort: GallerySortKey;
  onGallerySortChange: (s: GallerySortKey) => void;
  searchQuery: string;
  onSearchChange: (q: string) => void;
  runtimeMode: RuntimeMode;
  connection: BackendConnectionState;
  onSwitchRuntimeMode: (mode: RuntimeMode) => void;
  onOpenThemeSettings: () => void;
  onImportFiles: (files: FileList) => void;
  infoText: string;
}

const SCOPES: { id: TimeScope; label: string }[] = [
  { id: 'all', label: 'All' },
  { id: 'years', label: 'Years' },
  { id: 'months', label: 'Months' },
  { id: 'days', label: 'Days' },
];

export const TopBar: React.FC<TopBarProps> = ({
  currentView,
  breadcrumb,
  onBreadcrumbReset,
  canBack,
  canForward,
  onBack,
  onForward,
  timeScope,
  onTimeScopeChange,
  showGalleryControls,
  galleryLayout,
  onGalleryLayoutChange,
  gallerySort,
  onGallerySortChange,
  searchQuery,
  onSearchChange,
  runtimeMode,
  connection,
  onSwitchRuntimeMode,
  onOpenThemeSettings,
  onImportFiles,
  infoText,
}) => {
  const fileRef = useRef<HTMLInputElement>(null);

  return (
    <header className="shrink-0 px-3 pt-2.5 pb-1 space-y-1.5">
      <div className="ps-glass rounded-2xl flex flex-wrap items-center gap-2 px-3.5 py-2">
        <div className="flex items-center gap-1">
          <button
            className="ps-icon-circle border cursor-pointer disabled:opacity-40"
            style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border)', color: 'var(--text-primary)' }}
            disabled={!canBack}
            onClick={onBack}
            title="Back (Alt+Left)"
          >
            <ArrowLeft size={15} />
          </button>
          <button
            className="ps-icon-circle border cursor-pointer disabled:opacity-40"
            style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border)', color: 'var(--text-primary)' }}
            disabled={!canForward}
            onClick={onForward}
            title="Forward (Alt+Right)"
          >
            <ArrowRight size={15} />
          </button>
        </div>

        <h1 className="text-[16px] font-bold tracking-tight m-0 px-1 min-w-[110px]">
          {currentView}
        </h1>

        {showGalleryControls && (
          <div className="flex flex-wrap items-center gap-1.5">
            <div
              className="flex items-center p-0.5 rounded-full border"
              style={{ backgroundColor: 'var(--bg-input)', borderColor: 'var(--border)' }}
            >
              {SCOPES.map((s) => {
                const active = timeScope === s.id;
                return (
                  <button
                    key={s.id}
                    onClick={() => onTimeScopeChange(s.id)}
                    className="px-2.5 py-1 rounded-full text-[11.5px] font-semibold cursor-pointer transition-colors"
                    style={{
                      backgroundColor: active ? 'var(--accent)' : 'transparent',
                      color: active ? 'var(--accent-text)' : 'var(--text-secondary)',
                    }}
                  >
                    {s.label}
                  </button>
                );
              })}
            </div>

            <ThemedSelect
              ariaLabel="Sort gallery"
              size="sm"
              className="w-36"
              value={gallerySort}
              onChange={(val) => onGallerySortChange(val as GallerySortKey)}
              options={[
                { value: 'date_desc', label: 'Newest First' },
                { value: 'date_asc', label: 'Oldest First' },
                { value: 'name_asc', label: 'Name A–Z' },
                { value: 'size_desc', label: 'Largest First' },
              ]}
            />

            <div
              className="flex items-center p-0.5 rounded-full border"
              style={{ backgroundColor: 'var(--bg-input)', borderColor: 'var(--border)' }}
            >
              <button
                onClick={() => onGalleryLayoutChange('grid')}
                title="Grid View"
                className="p-1.5 rounded-full cursor-pointer"
                style={{
                  backgroundColor: galleryLayout === 'grid' ? 'var(--accent)' : 'transparent',
                  color: galleryLayout === 'grid' ? 'var(--accent-text)' : 'var(--text-secondary)',
                }}
              >
                <LayoutGrid size={13} />
              </button>
              <button
                onClick={() => onGalleryLayoutChange('list')}
                title="List View"
                className="p-1.5 rounded-full cursor-pointer"
                style={{
                  backgroundColor: galleryLayout === 'list' ? 'var(--accent)' : 'transparent',
                  color: galleryLayout === 'list' ? 'var(--accent-text)' : 'var(--text-secondary)',
                }}
              >
                <List size={13} />
              </button>
            </div>
          </div>
        )}

        <div className="relative flex-1 min-w-[170px] max-w-[290px] ml-auto">
          <Search
            size={14}
            className="absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none"
            style={{ color: 'var(--text-muted)' }}
          />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder="Search photos, camera, location…"
            className="ps-input w-full !pl-8 !py-1.5 !rounded-full text-[12px]"
          />
        </div>

        {/* Strict Runtime Mode Indicator */}
        <button
          onClick={() => onSwitchRuntimeMode(runtimeMode === 'preview' ? 'native' : 'preview')}
          title="Switch between Browser Preview Mode (synthetic demo) and Native Backend Mode (real Ubuntu Python controller)"
          className="px-3 py-1.5 rounded-full text-[11.5px] font-semibold border cursor-pointer flex items-center gap-1.5"
          style={{
            backgroundColor:
              runtimeMode === 'preview'
                ? 'rgba(245, 184, 65, 0.14)'
                : connection.status === 'connected'
                ? 'rgba(52, 211, 153, 0.16)'
                : 'rgba(248, 113, 113, 0.16)',
            borderColor:
              runtimeMode === 'preview'
                ? 'var(--warning)'
                : connection.status === 'connected'
                ? 'var(--success)'
                : 'var(--error)',
            color:
              runtimeMode === 'preview'
                ? 'var(--warning)'
                : connection.status === 'connected'
                ? 'var(--success)'
                : 'var(--error)',
          }}
        >
          {runtimeMode === 'preview' ? (
            <>
              <FlaskConical size={13} />
              <span>Preview Mode (Demo)</span>
            </>
          ) : connection.status === 'connected' ? (
            <>
              <Wifi size={13} />
              <span>Native Connected</span>
            </>
          ) : (
            <>
              <WifiOff size={13} />
              <span>Native Disconnected</span>
            </>
          )}
        </button>

        <input
          ref={fileRef}
          type="file"
          multiple
          accept="image/*,video/*"
          className="hidden"
          onChange={(e) => {
            if (e.target.files && e.target.files.length > 0) {
              onImportFiles(e.target.files);
              e.target.value = '';
            }
          }}
        />

        {runtimeMode === 'preview' && (
          <button className="ps-btn !py-1.5" onClick={() => fileRef.current?.click()} title="Import demo files">
            <Upload size={13} />
            <span>Import</span>
          </button>
        )}

        <button className="ps-btn !py-1.5" onClick={onOpenThemeSettings} title="Themes & Accents (12 Themes · 7 Accents)">
          <Palette size={13} />
          <span>Themes</span>
        </button>
      </div>

      {/* Subtle Breadcrumb & context strip */}
      <div className="flex items-center justify-between px-3 text-[11.5px]" style={{ color: 'var(--text-muted)' }}>
        <div className="flex items-center gap-1">
          {breadcrumb.map((crumb, idx) => (
            <React.Fragment key={`${crumb}-${idx}`}>
              {idx > 0 && <ChevronRight size={12} />}
              <button
                onClick={idx === 0 ? onBreadcrumbReset : undefined}
                className={idx === 0 && breadcrumb.length > 1 ? 'hover:underline cursor-pointer' : 'cursor-default'}
                style={{
                  color: idx === breadcrumb.length - 1 ? 'var(--accent-ink)' : 'var(--text-secondary)',
                  fontWeight: idx === breadcrumb.length - 1 ? 600 : 400,
                }}
              >
                {crumb}
              </button>
            </React.Fragment>
          ))}
        </div>
        <span>{infoText}</span>
      </div>
    </header>
  );
};
