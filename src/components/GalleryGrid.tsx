import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Heart, Play, Sliders, Trash2, CheckSquare, Square, FolderPlus, Eye } from 'lucide-react';
import { GalleryLayoutMode, GallerySortKey, MediaItem, TimeScope } from '../types';

const GRID_CARD_HEIGHT = 216;
const LIST_ROW_HEIGHT = 56;
const GROUP_HEADER_HEIGHT = 44;
const OVERSCAN_ROWS = 4;
const MAX_DOM_ITEMS = 72;

export interface VirtualWindowRange {
  startRow: number;
  endRow: number;
  topPaddingPx: number;
  bottomPaddingPx: number;
  totalRows: number;
}

export function computeVirtualWindowRange(opts: {
  totalItems: number;
  columns: number;
  rowHeightPx: number;
  scrollTopPx: number;
  viewportHeightPx: number;
  overscanRows?: number;
}): VirtualWindowRange {
  const cols = Math.max(1, opts.columns);
  const totalRows = Math.ceil(opts.totalItems / cols);
  if (totalRows === 0) {
    return { startRow: 0, endRow: 0, topPaddingPx: 0, bottomPaddingPx: 0, totalRows: 0 };
  }
  const overscan = opts.overscanRows ?? OVERSCAN_ROWS;
  const visibleRowCount = Math.ceil(Math.max(300, opts.viewportHeightPx) / opts.rowHeightPx);
  const firstVisibleRow = Math.max(0, Math.floor(Math.max(0, opts.scrollTopPx) / opts.rowHeightPx));

  const maxWindowRows = Math.max(6, Math.ceil(MAX_DOM_ITEMS / cols));
  const rawStart = Math.max(0, firstVisibleRow - overscan);
  const rawEnd = Math.min(totalRows, firstVisibleRow + visibleRowCount + overscan);
  const endRow = Math.min(rawEnd, rawStart + maxWindowRows);
  const startRow = Math.max(0, Math.min(rawStart, endRow));

  const topPaddingPx = startRow * opts.rowHeightPx;
  const bottomPaddingPx = Math.max(0, (totalRows - endRow) * opts.rowHeightPx);

  return { startRow, endRow, topPaddingPx, bottomPaddingPx, totalRows };
}

interface GalleryGridProps {
  items: MediaItem[];
  thumbnailSize: number;
  timeScope: TimeScope;
  layoutMode?: GalleryLayoutMode;
  sortKey?: GallerySortKey;
  showMetadataBadges?: boolean;
  selectedPaths: Set<string>;
  onToggleSelect: (path: string, shiftRangePaths?: string[]) => void;
  onOpenViewer: (item: MediaItem) => void;
  onOpenEditor: (item: MediaItem) => void;
  onToggleFav: (path: string) => void;
  onTrashItems: (paths: string[]) => void;
  onClearSelection: () => void;
  onBulkAddToAlbum?: (paths: string[]) => void;
  onOpenVideoToPicture?: (videoPaths: string[], initialTimestampSec?: number) => void;
  onDropFiles?: (files: FileList) => void;
  emptyMessage?: string;
  totalAvailableCount?: number;
}

function formatDuration(seconds?: number): string {
  if (!seconds) return '0:00';
  const m = Math.floor(seconds / 60);
  const s = Math.floor(seconds % 60);
  return `${m}:${s.toString().padStart(2, '0')}`;
}

function formatMB(bytes: number): string {
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function groupKey(dateIso: string, scope: TimeScope): string {
  if (scope === 'years') return dateIso.slice(0, 4);
  if (scope === 'months') return dateIso.slice(0, 7);
  if (scope === 'days') return dateIso.slice(0, 10);
  return 'All Media';
}

function isPlayableVideoSrc(src: string): boolean {
  return (
    src.startsWith('blob:') ||
    src.startsWith('http://') ||
    src.startsWith('https://') ||
    /\.(mp4|webm|mov|mkv)(\?|$)/i.test(src)
  );
}

interface GalleryItemRowProps {
  item: MediaItem;
  flatIdx: number;
  selected: boolean;
  focused: boolean;
  showMetadataBadges: boolean;
  onSelect: (e: React.MouseEvent, path: string, flatIdx: number) => void;
  onOpenViewer: (item: MediaItem) => void;
  onOpenEditor: (item: MediaItem) => void;
  onToggleFav: (path: string) => void;
  onContextMenu: (e: React.MouseEvent, item: MediaItem) => void;
}

const GalleryListRow = React.memo<GalleryItemRowProps>(
  ({ item, flatIdx, selected, focused, onSelect, onOpenViewer, onToggleFav, onContextMenu }) => (
    <div
      onClick={() => onOpenViewer(item)}
      onContextMenu={(e) => {
        e.preventDefault();
        onContextMenu(e, item);
      }}
      className="flex items-center gap-3 px-3.5 py-2 cursor-pointer hover:bg-[var(--bg-hover)] transition-colors"
      style={{
        backgroundColor: selected ? 'var(--bg-selected)' : undefined,
        borderColor: 'var(--border)',
        outline: focused ? '2px solid var(--accent)' : undefined,
      }}
    >
      <button
        onClick={(e) => onSelect(e, item.path, flatIdx)}
        className="cursor-pointer"
        style={{ color: selected ? 'var(--accent-ink)' : 'var(--text-muted)' }}
      >
        {selected ? <CheckSquare size={16} /> : <Square size={16} />}
      </button>
      <img
        src={item.src}
        alt={item.name}
        loading="lazy"
        decoding="async"
        className="w-14 h-10 rounded-lg object-cover shrink-0"
      />
      <div className="flex-1 min-w-0">
        <div className="font-semibold text-[13px] truncate">{item.name}</div>
        <div className="text-[11px] truncate" style={{ color: 'var(--text-muted)' }}>
          {item.folder} · {item.camera || item.kind}
        </div>
      </div>
      <span className="text-[11.5px] hidden md:inline" style={{ color: 'var(--text-secondary)' }}>
        {formatMB(item.size)}
      </span>
      <span className="text-[11.5px]" style={{ color: 'var(--text-muted)' }}>
        {item.date.slice(0, 10)}
      </span>
      <button
        onClick={(e) => {
          e.stopPropagation();
          onToggleFav(item.path);
        }}
        className="p-1.5 rounded-full cursor-pointer"
        style={{ color: item.fav ? 'var(--accent-ink)' : 'var(--text-muted)' }}
      >
        <Heart size={14} fill={item.fav ? 'currentColor' : 'none'} />
      </button>
    </div>
  )
);
GalleryListRow.displayName = 'GalleryListRow';

const GalleryGridCard = React.memo<GalleryItemRowProps>(
  ({ item, flatIdx, selected, focused, showMetadataBadges, onSelect, onOpenViewer, onOpenEditor, onToggleFav, onContextMenu }) => (
    <div
      className="group relative rounded-2xl overflow-hidden border transition-colors cursor-pointer"
      style={{
        backgroundColor: 'var(--bg-surface)',
        borderColor: selected || focused ? 'var(--accent)' : 'var(--border)',
        boxShadow: selected || focused ? '0 0 0 2px var(--accent)' : 'none',
      }}
      onContextMenu={(e) => {
        e.preventDefault();
        onContextMenu(e, item);
      }}
      onClick={(e) => {
        if (e.ctrlKey || e.metaKey || e.shiftKey) {
          onSelect(e, item.path, flatIdx);
        } else {
          onOpenViewer(item);
        }
      }}
    >
      <div className="relative aspect-[4/3] overflow-hidden bg-black/40">
        {item.kind === 'video' && !item.streamSrc && isPlayableVideoSrc(item.src) ? (
          <video src={item.src} className="w-full h-full object-cover" muted preload="metadata" />
        ) : (
          <img
            src={item.src}
            alt={item.name}
            className="w-full h-full object-cover group-hover:scale-[1.03] transition-transform duration-200"
            loading="lazy"
            decoding="async"
          />
        )}

        <button
          onClick={(e) => onSelect(e, item.path, flatIdx)}
          title="Select (Shift+Click for range)"
          className="absolute top-2 left-2 p-1.5 rounded-full cursor-pointer opacity-80 group-hover:opacity-100"
          style={{
            backgroundColor: 'rgba(16, 25, 35, 0.78)',
            color: selected ? 'var(--accent)' : '#E8EDF3',
          }}
        >
          {selected ? <CheckSquare size={14} /> : <Square size={14} />}
        </button>

        <div className="absolute top-2 right-2 flex items-center gap-1">
          {item.kind === 'photo' && (
            <button
              onClick={(e) => {
                e.stopPropagation();
                onOpenEditor(item);
              }}
              title="Open in Editor"
              className="p-1.5 rounded-full cursor-pointer opacity-0 group-hover:opacity-100 transition-opacity"
              style={{ backgroundColor: 'rgba(16, 25, 35, 0.82)', color: '#E8EDF3' }}
            >
              <Sliders size={13} />
            </button>
          )}
          <button
            onClick={(e) => {
              e.stopPropagation();
              onToggleFav(item.path);
            }}
            title={item.fav ? 'Unfavourite' : 'Favourite'}
            className="p-1.5 rounded-full cursor-pointer"
            style={{
              backgroundColor: 'rgba(16, 25, 35, 0.82)',
              color: item.fav ? 'var(--accent)' : '#E8EDF3',
            }}
          >
            <Heart size={13} fill={item.fav ? 'currentColor' : 'none'} />
          </button>
        </div>

        {item.kind === 'video' && (
          <div
            className="absolute bottom-2 right-2 px-2 py-0.5 rounded-full text-[11px] font-semibold flex items-center gap-1"
            style={{ backgroundColor: 'rgba(16, 25, 35, 0.86)', color: '#E8EDF3' }}
          >
            <Play size={10} fill="currentColor" />
            {formatDuration(item.duration)}
          </div>
        )}
      </div>

      {showMetadataBadges && (
        <div className="px-3 py-2 flex items-center justify-between gap-2">
          <span className="text-[12px] font-semibold truncate">{item.name}</span>
          <span className="text-[11px] shrink-0" style={{ color: 'var(--text-muted)' }}>
            {item.date.slice(0, 10)}
          </span>
        </div>
      )}
    </div>
  )
);
GalleryGridCard.displayName = 'GalleryGridCard';

export const GalleryGrid: React.FC<GalleryGridProps> = ({
  items,
  thumbnailSize,
  timeScope,
  layoutMode = 'grid',
  sortKey = 'date_desc',
  showMetadataBadges = true,
  selectedPaths,
  onToggleSelect,
  onOpenViewer,
  onOpenEditor,
  onToggleFav,
  onTrashItems,
  onClearSelection,
  onBulkAddToAlbum,
  onOpenVideoToPicture,
  onDropFiles,
  emptyMessage = 'No media items match the current view.',
  totalAvailableCount,
}) => {
  const rootRef = useRef<HTMLDivElement>(null);
  const lastClickedIdx = useRef<number | null>(null);
  const scrollRafRef = useRef<number | null>(null);
  const metricsRef = useRef({ scrollTop: 0, viewportHeight: 768, containerWidth: 1120 });
  const [, setMetricTick] = useState(0);
  const [focusedIndex, setFocusedIndex] = useState<number>(-1);
  const [contextMenu, setContextMenu] = useState<{ x: number; y: number; item: MediaItem } | null>(null);

  const sortedItems = useMemo(() => {
    const copy = [...items];
    if (sortKey === 'date_asc') copy.sort((a, b) => a.date.localeCompare(b.date));
    else if (sortKey === 'name_asc') copy.sort((a, b) => a.name.localeCompare(b.name));
    else if (sortKey === 'size_desc') copy.sort((a, b) => b.size - a.size);
    else copy.sort((a, b) => b.date.localeCompare(a.date));
    return copy;
  }, [items, sortKey]);

  // O(1) index map eliminates O(N^2) findIndex lag on 10k-100k item libraries
  const pathToIndex = useMemo(() => {
    const map = new Map<string, number>();
    sortedItems.forEach((m, idx) => map.set(m.path, idx));
    return map;
  }, [sortedItems]);

  // Attach scroll & resize listeners to nearest scrollable parent so offscreen items unmount cleanly
  useEffect(() => {
    const root = rootRef.current;
    if (!root) return;

    let scrollParent: HTMLElement | Window = window;
    let cursor: HTMLElement | null = root.parentElement;
    while (cursor) {
      const style = window.getComputedStyle(cursor);
      if (style.overflowY === 'auto' || style.overflowY === 'scroll') {
        scrollParent = cursor;
        break;
      }
      cursor = cursor.parentElement;
    }

    const applyMetrics = () => {
      scrollRafRef.current = null;
      const nextTop =
        scrollParent instanceof HTMLElement ? scrollParent.scrollTop : window.scrollY || 0;
      const nextVh =
        scrollParent instanceof HTMLElement
          ? scrollParent.clientHeight || 768
          : window.innerHeight || 768;
      const nextCw =
        scrollParent instanceof HTMLElement
          ? scrollParent.clientWidth || 1120
          : root.clientWidth || 1120;

      const prev = metricsRef.current;
      const cellW = Math.max(140, thumbnailSize) + 12;
      const prevCols = layoutMode === 'list' ? 1 : Math.max(1, Math.floor((prev.containerWidth - 32) / cellW));
      const nextCols = layoutMode === 'list' ? 1 : Math.max(1, Math.floor((nextCw - 32) / cellW));
      const rowH = layoutMode === 'list' ? LIST_ROW_HEIGHT : GRID_CARD_HEIGHT;
      const prevWin = computeVirtualWindowRange({
        totalItems: sortedItems.length,
        columns: prevCols,
        rowHeightPx: rowH,
        scrollTopPx: prev.scrollTop,
        viewportHeightPx: prev.viewportHeight,
      });
      const nextWin = computeVirtualWindowRange({
        totalItems: sortedItems.length,
        columns: nextCols,
        rowHeightPx: rowH,
        scrollTopPx: nextTop,
        viewportHeightPx: nextVh,
      });

      metricsRef.current = { scrollTop: nextTop, viewportHeight: nextVh, containerWidth: nextCw };
      if (
        prevWin.startRow !== nextWin.startRow ||
        prevWin.endRow !== nextWin.endRow ||
        prevCols !== nextCols ||
        prev.viewportHeight !== nextVh
      ) {
        setMetricTick((t) => t + 1);
      }
    };

    const scheduleMetrics = () => {
      if (scrollRafRef.current !== null) return;
      scrollRafRef.current = window.requestAnimationFrame(applyMetrics);
    };

    applyMetrics();
    scrollParent.addEventListener('scroll', scheduleMetrics, { passive: true });
    window.addEventListener('resize', scheduleMetrics, { passive: true });

    let ro: ResizeObserver | null = null;
    if (typeof ResizeObserver !== 'undefined') {
      ro = new ResizeObserver(scheduleMetrics);
      ro.observe(root);
    }

    return () => {
      if (scrollRafRef.current !== null) {
        window.cancelAnimationFrame(scrollRafRef.current);
      }
      scrollParent.removeEventListener('scroll', scheduleMetrics);
      window.removeEventListener('resize', scheduleMetrics);
      ro?.disconnect();
    };
  }, [layoutMode, sortedItems.length, thumbnailSize]);

  useEffect(() => {
    if (!contextMenu) return;
    const close = () => setContextMenu(null);
    window.addEventListener('click', close);
    window.addEventListener('keydown', close);
    return () => {
      window.removeEventListener('click', close);
      window.removeEventListener('keydown', close);
    };
  }, [contextMenu]);

  const effectiveCellWidth = Math.max(140, thumbnailSize) + 12;
  const { scrollTop, viewportHeight, containerWidth } = metricsRef.current;
  const columns = layoutMode === 'list' ? 1 : Math.max(1, Math.floor((containerWidth - 32) / effectiveCellWidth));
  const rowHeightPx = layoutMode === 'list' ? LIST_ROW_HEIGHT : GRID_CARD_HEIGHT;

  const virtualWindow = useMemo(
    () =>
      computeVirtualWindowRange({
        totalItems: sortedItems.length,
        columns,
        rowHeightPx,
        scrollTopPx: scrollTop,
        viewportHeightPx: viewportHeight,
      }),
    [sortedItems.length, columns, rowHeightPx, scrollTop, viewportHeight]
  );

  // Only slice the active viewport window — DOM node count stays strictly <= MAX_DOM_ITEMS (72) even at 100,000 items
  const windowedItems = useMemo(() => {
    const startIdx = virtualWindow.startRow * columns;
    const endIdx = Math.min(sortedItems.length, virtualWindow.endRow * columns);
    return sortedItems.slice(startIdx, endIdx);
  }, [sortedItems, virtualWindow.startRow, virtualWindow.endRow, columns]);

  const groups = useMemo(() => {
    if (timeScope === 'all') {
      return [{ title: '', items: windowedItems }];
    }
    const map = new Map<string, MediaItem[]>();
    for (const item of windowedItems) {
      const k = groupKey(item.date, timeScope);
      const list = map.get(k) || [];
      list.push(item);
      map.set(k, list);
    }
    return Array.from(map.entries()).map(([title, list]) => ({ title, items: list }));
  }, [windowedItems, timeScope]);

  const handleItemSelect = useCallback(
    (e: React.MouseEvent, path: string, flatIdx: number) => {
      e.stopPropagation();
      if (e.shiftKey && lastClickedIdx.current !== null && flatIdx >= 0) {
        const start = Math.min(lastClickedIdx.current, flatIdx);
        const end = Math.max(lastClickedIdx.current, flatIdx);
        const range = sortedItems.slice(start, end + 1).map((m) => m.path);
        onToggleSelect(path, range);
      } else {
        onToggleSelect(path);
      }
      lastClickedIdx.current = flatIdx;
      setFocusedIndex(flatIdx);
    },
    [sortedItems, onToggleSelect]
  );

  const handleOpenContextMenu = useCallback((e: React.MouseEvent, item: MediaItem) => {
    setContextMenu({ x: e.clientX, y: e.clientY, item });
  }, []);

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (sortedItems.length === 0) return;
    if (e.key === 'ArrowRight') {
      e.preventDefault();
      setFocusedIndex((prev) => Math.min(sortedItems.length - 1, Math.max(0, prev + 1)));
    } else if (e.key === 'ArrowLeft') {
      e.preventDefault();
      setFocusedIndex((prev) => Math.max(0, prev - 1));
    } else if (e.key === 'ArrowDown') {
      e.preventDefault();
      setFocusedIndex((prev) => Math.min(sortedItems.length - 1, Math.max(0, prev + columns)));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setFocusedIndex((prev) => Math.max(0, prev - columns));
    } else if (e.key === 'Enter' && focusedIndex >= 0 && sortedItems[focusedIndex]) {
      e.preventDefault();
      onOpenViewer(sortedItems[focusedIndex]);
    } else if (e.key === ' ' && focusedIndex >= 0 && sortedItems[focusedIndex]) {
      e.preventDefault();
      onToggleSelect(sortedItems[focusedIndex].path);
    } else if (e.key === 'Escape' && selectedPaths.size > 0) {
      e.preventDefault();
      onClearSelection();
    }
  };

  if (items.length === 0) {
    return (
      <div
        className="flex flex-col items-center justify-center h-64 text-center px-6"
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => {
          e.preventDefault();
          if (onDropFiles && e.dataTransfer.files?.length) onDropFiles(e.dataTransfer.files);
        }}
      >
        <p className="text-[14px]" style={{ color: 'var(--text-muted)' }}>
          {emptyMessage}
        </p>
      </div>
    );
  }

  return (
    <div
      ref={rootRef}
      tabIndex={0}
      onKeyDown={handleKeyDown}
      className="p-4 space-y-4 relative outline-none"
      onDragOver={(e) => e.preventDefault()}
      onDrop={(e) => {
        e.preventDefault();
        if (onDropFiles && e.dataTransfer.files?.length) onDropFiles(e.dataTransfer.files);
      }}
    >
      {selectedPaths.size > 0 && (
        <div className="sticky top-2 z-20 pointer-events-none">
          <div
            className="ps-glass pointer-events-auto flex flex-wrap items-center gap-2 px-4 py-2.5 rounded-full border"
            style={{ borderColor: 'var(--accent)' }}
          >
            <span className="font-bold text-[12.5px]" style={{ color: 'var(--accent-ink)' }}>
              {selectedPaths.size} selected
            </span>
            {onOpenVideoToPicture && (() => {
              const selectedVids: string[] = [];
              for (const p of selectedPaths) {
                const idx = pathToIndex.get(p);
                const m = idx !== undefined ? sortedItems[idx] : undefined;
                if (m && m.kind === 'video') selectedVids.push(m.path);
              }
              if (selectedVids.length === 0) return null;
              return (
                <button
                  className="ps-btn-primary !py-1"
                  onClick={() => onOpenVideoToPicture(selectedVids)}
                >
                  <Play size={13} /> Video to Picture ({selectedVids.length})
                </button>
              );
            })()}
            {onBulkAddToAlbum && (
              <button
                className="ps-btn !py-1"
                onClick={() => onBulkAddToAlbum(Array.from(selectedPaths))}
              >
                <FolderPlus size={14} /> Add to Album
              </button>
            )}
            <button
              className="ps-btn-danger !py-1"
              onClick={() => {
                onTrashItems(Array.from(selectedPaths));
                onClearSelection();
              }}
            >
              <Trash2 size={14} /> Move to Trash
            </button>
            <button className="ps-btn !py-1 ml-auto" onClick={onClearSelection}>
              Clear
            </button>
          </div>
        </div>
      )}

      {/* Top virtualized spacer keeps scrollbar accurate while offscreen rows unmount */}
      {virtualWindow.topPaddingPx > 0 && (
        <div style={{ height: `${virtualWindow.topPaddingPx}px` }} aria-hidden="true" />
      )}

      {groups.map((grp) => (
        <section key={grp.title || 'all'} className="space-y-3">
          {grp.title && (
            <div
              className="flex items-center justify-between border-b pb-1.5"
              style={{ borderColor: 'var(--border)', minHeight: `${GROUP_HEADER_HEIGHT - 12}px` }}
            >
              <h2 className="text-[14px] font-bold m-0" style={{ color: 'var(--accent-ink)' }}>
                {grp.title}
              </h2>
              <span className="text-[11.5px]" style={{ color: 'var(--text-muted)' }}>
                {totalAvailableCount !== undefined && totalAvailableCount > sortedItems.length
                  ? `${grp.items.length.toLocaleString()} in viewport · ${sortedItems.length.toLocaleString()} loaded of ${totalAvailableCount.toLocaleString()} total`
                  : `${grp.items.length.toLocaleString()} in viewport · ${sortedItems.length.toLocaleString()} total`}
              </span>
            </div>
          )}

          {layoutMode === 'list' ? (
            <div className="ps-card overflow-hidden divide-y" style={{ borderColor: 'var(--border)' }}>
              {grp.items.map((item) => {
                const flatIdx = pathToIndex.get(item.path) ?? -1;
                return (
                  <GalleryListRow
                    key={item.path}
                    item={item}
                    flatIdx={flatIdx}
                    selected={selectedPaths.has(item.path)}
                    focused={flatIdx === focusedIndex}
                    showMetadataBadges={showMetadataBadges}
                    onSelect={handleItemSelect}
                    onOpenViewer={onOpenViewer}
                    onOpenEditor={onOpenEditor}
                    onToggleFav={onToggleFav}
                    onContextMenu={handleOpenContextMenu}
                  />
                );
              })}
            </div>
          ) : (
            <div
              className="grid gap-3"
              style={{
                gridTemplateColumns: `repeat(auto-fill, minmax(${Math.max(140, thumbnailSize)}px, 1fr))`,
                contain: 'layout style paint',
              }}
            >
              {grp.items.map((item) => {
                const flatIdx = pathToIndex.get(item.path) ?? -1;
                return (
                  <GalleryGridCard
                    key={item.path}
                    item={item}
                    flatIdx={flatIdx}
                    selected={selectedPaths.has(item.path)}
                    focused={flatIdx === focusedIndex}
                    showMetadataBadges={showMetadataBadges}
                    onSelect={handleItemSelect}
                    onOpenViewer={onOpenViewer}
                    onOpenEditor={onOpenEditor}
                    onToggleFav={onToggleFav}
                    onContextMenu={handleOpenContextMenu}
                  />
                );
              })}
            </div>
          )}
        </section>
      ))}

      {/* Bottom virtualized spacer preserves scroll height while recycling offscreen elements */}
      {virtualWindow.bottomPaddingPx > 0 && (
        <div style={{ height: `${virtualWindow.bottomPaddingPx}px` }} aria-hidden="true" />
      )}

      {/* Right-click context menu */}
      {contextMenu && (
        <div
          className="fixed z-50 ps-card py-1.5 w-48 shadow-2xl"
          style={{
            left: Math.min(contextMenu.x, window.innerWidth - 208),
            top: Math.min(contextMenu.y, window.innerHeight - 210),
            backgroundColor: 'var(--bg-surface)',
          }}
          onClick={(e) => e.stopPropagation()}
        >
          <button
            className="w-full flex items-center gap-2 px-3 py-1.5 text-[12.5px] hover:bg-[var(--bg-hover)] cursor-pointer text-left"
            onClick={() => {
              onOpenViewer(contextMenu.item);
              setContextMenu(null);
            }}
          >
            <Eye size={14} /> Open Viewer
          </button>
          {contextMenu.item.kind === 'photo' && (
            <button
              className="w-full flex items-center gap-2 px-3 py-1.5 text-[12.5px] hover:bg-[var(--bg-hover)] cursor-pointer text-left"
              onClick={() => {
                onOpenEditor(contextMenu.item);
                setContextMenu(null);
              }}
            >
              <Sliders size={14} /> Edit Photo
            </button>
          )}
          {contextMenu.item.kind === 'video' && onOpenVideoToPicture && (
            <button
              className="w-full flex items-center gap-2 px-3 py-1.5 text-[12.5px] hover:bg-[var(--bg-hover)] cursor-pointer text-left"
              style={{ color: 'var(--accent-ink)' }}
              onClick={() => {
                onOpenVideoToPicture([contextMenu.item.path]);
                setContextMenu(null);
              }}
            >
              <Play size={14} /> Video to Picture
            </button>
          )}
          {contextMenu.item.sourceVideoPath && onOpenVideoToPicture && (
            <button
              className="w-full flex items-center gap-2 px-3 py-1.5 text-[12.5px] hover:bg-[var(--bg-hover)] cursor-pointer text-left"
              onClick={() => {
                onOpenVideoToPicture(
                  [contextMenu.item.sourceVideoPath!],
                  contextMenu.item.sourceTimestampSec
                );
                setContextMenu(null);
              }}
            >
              <Play size={14} /> Open Video @ {(contextMenu.item.sourceTimestampSec ?? 0).toFixed(1)}s
            </button>
          )}
          <button
            className="w-full flex items-center gap-2 px-3 py-1.5 text-[12.5px] hover:bg-[var(--bg-hover)] cursor-pointer text-left"
            onClick={() => {
              onToggleFav(contextMenu.item.path);
              setContextMenu(null);
            }}
          >
            <Heart size={14} /> {contextMenu.item.fav ? 'Remove Favourite' : 'Add Favourite'}
          </button>
          {onBulkAddToAlbum && (
            <button
              className="w-full flex items-center gap-2 px-3 py-1.5 text-[12.5px] hover:bg-[var(--bg-hover)] cursor-pointer text-left"
              onClick={() => {
                onBulkAddToAlbum([contextMenu.item.path]);
                setContextMenu(null);
              }}
            >
              <FolderPlus size={14} /> Add to Album
            </button>
          )}
          <div className="my-1 border-t" style={{ borderColor: 'var(--border)' }} />
          <button
            className="w-full flex items-center gap-2 px-3 py-1.5 text-[12.5px] hover:bg-[var(--bg-hover)] cursor-pointer text-left"
            style={{ color: 'var(--error)' }}
            onClick={() => {
              onTrashItems([contextMenu.item.path]);
              setContextMenu(null);
            }}
          >
            <Trash2 size={14} /> Move to Trash
          </button>
        </div>
      )}
    </div>
  );
};
