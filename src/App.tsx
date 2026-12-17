import React, { Suspense, lazy, useCallback, useEffect, useMemo, useState } from 'react';
import { MediaItem, NavSection, TimeScope } from './types';
import { usePhotoStudioStore } from './store/usePhotoStudioStore';
import { Sidebar } from './components/Sidebar';
import { TopBar } from './components/TopBar';
import { HomeDashboard } from './components/HomeDashboard';
import { NativeDisconnectedView } from './components/NativeDisconnectedView';
import { GalleryGrid } from './components/GalleryGrid';
import { MediaViewerModal } from './components/MediaViewerModal';
import { AlbumsView, FoldersView, PeopleView, TrashView } from './components/LibraryViews';

const AIFaceView = lazy(() =>
  import('./components/AIAndTasksViews').then((m) => ({ default: m.AIFaceView }))
);
const ConnectedDevicesView = lazy(() =>
  import('./components/AIAndTasksViews').then((m) => ({ default: m.ConnectedDevicesView }))
);
const MobileDevicesView = lazy(() =>
  import('./components/AIAndTasksViews').then((m) => ({ default: m.MobileDevicesView }))
);
const OnlineTaskManagerView = lazy(() =>
  import('./components/AIAndTasksViews').then((m) => ({ default: m.OnlineTaskManagerView }))
);
const TaskManagerView = lazy(() =>
  import('./components/AIAndTasksViews').then((m) => ({ default: m.TaskManagerView }))
);
const OperationsCenterView = lazy(() =>
  import('./components/OperationsCenterView').then((m) => ({ default: m.OperationsCenterView }))
);
const QuickEditorView = lazy(() =>
  import('./components/QuickEditorView').then((m) => ({ default: m.QuickEditorView }))
);
const VideoToPictureView = lazy(() =>
  import('./components/VideoToPictureView').then((m) => ({ default: m.VideoToPictureView }))
);
const PrivateVaultView = lazy(() =>
  import('./components/PrivateVaultView').then((m) => ({ default: m.PrivateVaultView }))
);
const DuplicatesView = lazy(() =>
  import('./components/ToolsAndManagementViews').then((m) => ({ default: m.DuplicatesView }))
);
const HelpView = lazy(() =>
  import('./components/ToolsAndManagementViews').then((m) => ({ default: m.HelpView }))
);
const MediaHealthView = lazy(() =>
  import('./components/ToolsAndManagementViews').then((m) => ({ default: m.MediaHealthView }))
);
const SortingView = lazy(() =>
  import('./components/ToolsAndManagementViews').then((m) => ({ default: m.SortingView }))
);
const StorageView = lazy(() =>
  import('./components/ToolsAndManagementViews').then((m) => ({ default: m.StorageView }))
);
const SettingsWorkspace = lazy(() =>
  import('./components/SettingsWorkspace').then((m) => ({ default: m.SettingsWorkspace }))
);

interface NavState {
  view: NavSection;
  albumId: number | null;
  personName: string | null;
  settingsCategory?: string;
}

const GALLERY_CONTROL_VIEWS = new Set<NavSection>([
  'Photos',
  'Videos',
  'Timeline',
  'Favourites',
  'Albums',
  'People',
  'Folders',
]);

export function App() {
  const store = usePhotoStudioStore();
  const [history, setHistory] = useState<NavState[]>([
    { view: 'Home', albumId: null, personName: null },
  ]);
  const [histIdx, setHistIdx] = useState(0);
  const [timeScope, setTimeScope] = useState<TimeScope>(store.state.settings.defaultTimeScope);
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedPaths, setSelectedPaths] = useState<Set<string>>(new Set());
  const [viewerState, setViewerState] = useState<{ item: MediaItem; scope: MediaItem[] } | null>(null);
  const [editorTargetPath, setEditorTargetPath] = useState<string | null>(null);
  const [v2pTargetPaths, setV2pTargetPaths] = useState<string[] | undefined>(undefined);
  const [v2pTargetTimestampSec, setV2pTargetTimestampSec] = useState<number | undefined>(undefined);
  const [bulkAlbumPaths, setBulkAlbumPaths] = useState<string[] | null>(null);
  const [modeModalAction, setModeModalAction] = useState<null | 'enable_functional_test' | 'restore_backup'>(null);
  const [modeActionBusy, setModeActionBusy] = useState(false);
  const [statusMessage, setStatusMessage] = useState('Ready');

  const currentNav = history[histIdx];
  const currentView = currentNav.view;

  const navigate = useCallback(
    (
      view: NavSection,
      extra?: { albumId?: number | null; personName?: string | null; settingsCategory?: string }
    ) => {
      const next: NavState = {
        view,
        albumId: extra?.albumId ?? null,
        personName: extra?.personName ?? null,
        settingsCategory: extra?.settingsCategory,
      };
      setHistory((prev) => [...prev.slice(0, histIdx + 1), next]);
      setHistIdx((i) => i + 1);
      // People reference enrollment consumes the selection made in the gallery.
      if (view !== 'People') setSelectedPaths(new Set());
      if (view === 'Timeline') setTimeScope('months');
    },
    [histIdx]
  );

  const canBack = histIdx > 0;
  const canForward = histIdx < history.length - 1;

  const goBack = useCallback(() => {
    if (histIdx > 0) setHistIdx((i) => i - 1);
  }, [histIdx]);

  const goForward = useCallback(() => {
    if (histIdx < history.length - 1) setHistIdx((i) => i + 1);
  }, [histIdx, history.length]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.altKey && e.key === 'ArrowLeft') {
        e.preventDefault();
        goBack();
      } else if (e.altKey && e.key === 'ArrowRight') {
        e.preventDefault();
        goForward();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [goBack, goForward]);

  const activeMedia = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return store.state.media.filter((m) => {
      if (m.trashDate !== null) return false;
      if (m.hidden && !store.state.settings.showHiddenMedia) return false;
      if (!q) return true;
      return (
        m.name.toLowerCase().includes(q) ||
        m.path.toLowerCase().includes(q) ||
        (m.camera || '').toLowerCase().includes(q) ||
        (m.location || '').toLowerCase().includes(q) ||
        m.date.toLowerCase().includes(q)
      );
    });
  }, [store.state.media, store.state.settings.showHiddenMedia, searchQuery]);

  const photosOnly = useMemo(() => activeMedia.filter((m) => m.kind === 'photo'), [activeMedia]);
  const videosOnly = useMemo(() => activeMedia.filter((m) => m.kind === 'video'), [activeMedia]);
  const favOnly = useMemo(() => activeMedia.filter((m) => m.fav), [activeMedia]);

  const toggleSelect = useCallback((path: string, shiftRangePaths?: string[]) => {
    setSelectedPaths((prev) => {
      const next = new Set(prev);
      if (shiftRangePaths && shiftRangePaths.length > 0) {
        shiftRangePaths.forEach((p) => next.add(p));
      } else if (next.has(path)) {
        next.delete(path);
      } else {
        next.add(path);
      }
      return next;
    });
  }, []);

  const openEditor = useCallback(
    (item: MediaItem) => {
      setViewerState(null);
      setEditorTargetPath(item.path);
      navigate('Editor');
    },
    [navigate]
  );

  const openVideoToPicture = useCallback(
    (videoPaths?: string[], initialTimestampSec?: number) => {
      setViewerState(null);
      setV2pTargetPaths(videoPaths && videoPaths.length > 0 ? videoPaths : undefined);
      setV2pTargetTimestampSec(initialTimestampSec);
      navigate('Video to Picture');
    },
    [navigate]
  );

  const pendingReviewsCount =
    store.connection.pendingReviewTotal ??
    store.state.pendingReviews.filter((r) => r.matchStatus === 'pending_review').length;
  const trashCount = store.state.media.filter((m) => m.trashDate !== null).length;
  const activeMediaPaths = useMemo(
    () => new Set(store.state.media.filter((m) => m.trashDate === null).map((m) => m.path)),
    [store.state.media]
  );
  const duplicateCount = useMemo(
    () =>
      store.state.duplicates.filter(
        (g) => !g.ignored && g.paths.filter((p) => activeMediaPaths.has(p)).length > 1
      ).length,
    [store.state.duplicates, activeMediaPaths]
  );
  const healthIssueCount = store.state.media.filter(
    (m) => !m.trashDate && (m.healthStatus === 'corrupted' || m.healthStatus === 'unreadable')
  ).length;

  const breadcrumb = useMemo(() => {
    const list: string[] = [currentView];
    if (currentView === 'Albums' && currentNav.albumId) {
      const a = store.state.albums.find((x) => x.id === currentNav.albumId);
      if (a) list.push(a.name);
    }
    if (currentView === 'People' && currentNav.personName) {
      list.push(currentNav.personName);
    }
    return list;
  }, [currentView, currentNav, store.state.albums]);

  const infoText = useMemo(() => {
    if (store.state.settings.runtimeMode === 'native' && store.connection.status !== 'connected') {
      return 'Native Backend Disconnected — No mock fallback';
    }
    if (currentView === 'Photos') return `${photosOnly.length} photos`;
    if (currentView === 'Videos') return `${videosOnly.length} videos`;
    if (currentView === 'Favourites') return `${favOnly.length} favourites`;
    if (currentView === 'Trash') return `${trashCount} trashed items`;
    return statusMessage;
  }, [
    store.state.settings.runtimeMode,
    store.connection.status,
    currentView,
    photosOnly.length,
    videosOnly.length,
    favOnly.length,
    trashCount,
    statusMessage,
  ]);

  // Native Mode Guard: never silently fall back to synthetic demo data for media/backend views
  const isNativeBlocked =
    store.state.settings.runtimeMode === 'native' &&
    store.connection.status !== 'connected' &&
    currentView !== 'Settings' &&
    currentView !== 'Help';

  const sharedLibraryProps = {
    store,
    activeMedia,
    thumbnailSize: store.state.settings.thumbnailSize,
    timeScope,
    selectedPaths,
    onToggleSelect: toggleSelect,
    onClearSelection: () => setSelectedPaths(new Set()),
    onOpenViewer: (item: MediaItem, scope: MediaItem[]) => setViewerState({ item, scope }),
    onOpenEditor: openEditor,
    onOpenVideoToPicture: openVideoToPicture,
    onStatus: setStatusMessage,
  };

  return (
    <div
      className="flex h-screen w-screen overflow-hidden"
      style={{ backgroundColor: 'var(--bg-main)', color: 'var(--text-primary)' }}
    >
      <Sidebar
        current={currentView}
        collapsed={store.state.settings.sidebarCollapsed}
        modules={store.state.modules}
        onToggleCollapse={() =>
          store.updateSettings({ sidebarCollapsed: !store.state.settings.sidebarCollapsed })
        }
        onSelect={(section) => navigate(section)}
        badges={{
          'AI Face': pendingReviewsCount,
          Duplicates: duplicateCount,
          'Media Health': healthIssueCount,
          Trash: trashCount,
        }}
      />

      <div className="flex-1 flex flex-col min-w-0 h-full">
        <TopBar
          currentView={currentView}
          breadcrumb={breadcrumb}
          onBreadcrumbReset={() => navigate(currentView)}
          canBack={canBack}
          canForward={canForward}
          onBack={goBack}
          onForward={goForward}
          timeScope={timeScope}
          onTimeScopeChange={setTimeScope}
          showGalleryControls={GALLERY_CONTROL_VIEWS.has(currentView)}
          galleryLayout={store.state.settings.galleryLayout}
          onGalleryLayoutChange={(m) => store.updateSettings({ galleryLayout: m })}
          gallerySort={store.state.settings.gallerySort}
          onGallerySortChange={(s) => store.updateSettings({ gallerySort: s })}
          searchQuery={searchQuery}
          onSearchChange={setSearchQuery}
          runtimeMode={store.state.settings.runtimeMode}
          connection={store.connection}
          onSwitchRuntimeMode={(mode) => {
            store.updateSettings({ runtimeMode: mode });
            setStatusMessage(
              mode === 'native'
                ? 'Switched to Native Mode — probing local Python controller…'
                : 'Switched to Browser Preview Mode (synthetic demo data)'
            );
          }}
          onOpenThemeSettings={() => navigate('Settings', { settingsCategory: 'themes' })}
          onImportFiles={async (files) => {
            if (store.connection.safePreviewMode) {
              setStatusMessage('Read-only personal library preview: file import is disabled.');
              return;
            }
            const count = await store.importFiles(files);
            setStatusMessage(`Imported ${count} file(s) into preview library`);
          }}
          infoText={infoText}
        />

        {store.state.settings.runtimeMode === 'native' && store.connection.status === 'connected' && store.connection.driveMounted === false && (
          <div
            className="px-4 py-2 text-[12px] flex items-center justify-between gap-3 border-b"
            style={{ backgroundColor: 'rgba(248, 113, 113, 0.14)', borderColor: 'var(--error)', color: 'var(--text-primary)' }}
          >
            <span>
              <strong>External Drive Disconnected:</strong>{' '}
              {store.state.settings.mediaRootPath} is unavailable. Cached SQLite metadata is preserved read-only — no records were deleted or replaced.
            </span>
            <button className="ps-btn !py-1 !text-[11.5px]" onClick={() => void store.probeBackend()}>
              Re-check Drive
            </button>
          </div>
        )}

        {store.state.settings.runtimeMode === 'native' && store.connection.status === 'connected' && (
          <div
            className="px-4 py-1.5 text-[11.5px] flex flex-wrap items-center justify-between gap-2 border-b"
            style={{
              backgroundColor: store.connection.functionalTestMode
                ? 'rgba(79, 209, 249, 0.12)'
                : 'rgba(163, 230, 53, 0.10)',
              borderColor: 'var(--border)',
              color: 'var(--text-secondary)',
            }}
          >
            <span>
              <strong style={{ color: 'var(--accent-ink)' }}>
                {store.connection.functionalTestMode
                  ? 'Mode B · Isolated Functional Test Mode:'
                  : 'Mode A · Safe Personal Library Preview (Read-Only):'}
              </strong>{' '}
              Original V7 DB &amp; external media strictly read-only · {store.state.media.length.toLocaleString()} items ·{' '}
              {store.state.albums.length} albums · {store.state.people.length} People
              {store.connection.functionalTestMode && ' · DB writes confined to isolated V9 workspace.'}
            </span>
            <div className="flex items-center gap-2">
              {store.connection.safePreviewMode ? (
                <button
                  type="button"
                  className="ps-btn-primary !py-0.5 !px-2.5 !text-[11px]"
                  onClick={() => setModeModalAction('enable_functional_test')}
                >
                  Enable Functional Test Mode…
                </button>
              ) : store.connection.functionalTestMode ? (
                <>
                  <button
                    type="button"
                    className="ps-btn !py-0.5 !px-2.5 !text-[11px]"
                    disabled={modeActionBusy}
                    onClick={async () => {
                      setModeActionBusy(true);
                      const res = await store.setOperatingMode('readonly_preview', true);
                      setModeActionBusy(false);
                      setStatusMessage(
                        res.ok ? res.message || 'Returned to Mode A (Read-Only Safe Preview)' : res.error || 'Switch failed'
                      );
                    }}
                  >
                    Return to Read-Only Mode A
                  </button>
                </>
              ) : null}
              {store.connection.backupExists && (
                <button
                  type="button"
                  className="ps-btn !py-0.5 !px-2.5 !text-[11px]"
                  disabled={modeActionBusy}
                  onClick={() => setModeModalAction('restore_backup')}
                >
                  Restore Pre-Test Backup…
                </button>
              )}
            </div>
          </div>
        )}

        <main className="flex-1 min-h-0 overflow-hidden">
          {isNativeBlocked ? (
            <NativeDisconnectedView
              controllerUrl={store.state.settings.controllerUrl}
              connection={store.connection}
              onUpdateUrl={(url) => store.updateSettings({ controllerUrl: url })}
              onRetry={(url) => void store.probeBackend(url)}
              onSwitchToPreview={() => store.updateSettings({ runtimeMode: 'preview' })}
            />
          ) : (
            <Suspense
              fallback={
                <div className="h-full w-full flex items-center justify-center text-[13px]" style={{ color: 'var(--text-secondary)' }}>
                  Loading PhotoStudio module…
                </div>
              }
            >
              {currentView === 'Home' && (
                <HomeDashboard
                  store={store}
                  activeMedia={activeMedia}
                  onNavigate={(section) => navigate(section)}
                  onOpenViewer={(item, scope) => setViewerState({ item, scope })}
                  onOpenEditor={openEditor}
                />
              )}

              {(currentView === 'Photos' || currentView === 'Timeline') && (
                <div className="h-full overflow-y-auto">
                  <GalleryGrid
                    items={currentView === 'Timeline' ? activeMedia : photosOnly}
                    thumbnailSize={store.state.settings.thumbnailSize}
                    timeScope={currentView === 'Timeline' && timeScope === 'all' ? 'months' : timeScope}
                    layoutMode={store.state.settings.galleryLayout}
                    sortKey={store.state.settings.gallerySort}
                    showMetadataBadges={store.state.settings.showMetadataBadges}
                    selectedPaths={selectedPaths}
                    onToggleSelect={toggleSelect}
                    onClearSelection={() => setSelectedPaths(new Set())}
                    onOpenViewer={(item) =>
                      setViewerState({ item, scope: currentView === 'Timeline' ? activeMedia : photosOnly })
                    }
                    onOpenEditor={openEditor}
                    onOpenVideoToPicture={openVideoToPicture}
                    onToggleFav={store.toggleFav}
                    onTrashItems={(paths) => {
                      store.moveToTrash(paths);
                      setStatusMessage(`Moved ${paths.length} item(s) to Trash`);
                    }}
                    onBulkAddToAlbum={(paths) => setBulkAlbumPaths(paths)}
                    onDropFiles={async (files) => {
                      const n = await store.importFiles(files);
                      setStatusMessage(`Dropped & imported ${n} preview item(s)`);
                    }}
                  />
                </div>
              )}

              {currentView === 'Videos' && (
                <div className="h-full overflow-y-auto">
                  <GalleryGrid
                    items={videosOnly}
                    thumbnailSize={store.state.settings.thumbnailSize}
                    timeScope={timeScope}
                    layoutMode={store.state.settings.galleryLayout}
                    sortKey={store.state.settings.gallerySort}
                    showMetadataBadges={store.state.settings.showMetadataBadges}
                    selectedPaths={selectedPaths}
                    onToggleSelect={toggleSelect}
                    onClearSelection={() => setSelectedPaths(new Set())}
                    onOpenViewer={(item) => setViewerState({ item, scope: videosOnly })}
                    onOpenEditor={openEditor}
                    onOpenVideoToPicture={openVideoToPicture}
                    onToggleFav={store.toggleFav}
                    onTrashItems={store.moveToTrash}
                    onBulkAddToAlbum={(paths) => setBulkAlbumPaths(paths)}
                  />
                </div>
              )}

              {currentView === 'Favourites' && (
                <div className="h-full overflow-y-auto">
                  <GalleryGrid
                    items={favOnly}
                    thumbnailSize={store.state.settings.thumbnailSize}
                    timeScope={timeScope}
                    layoutMode={store.state.settings.galleryLayout}
                    sortKey={store.state.settings.gallerySort}
                    showMetadataBadges={store.state.settings.showMetadataBadges}
                    selectedPaths={selectedPaths}
                    onToggleSelect={toggleSelect}
                    onClearSelection={() => setSelectedPaths(new Set())}
                    onOpenViewer={(item) => setViewerState({ item, scope: favOnly })}
                    onOpenEditor={openEditor}
                    onOpenVideoToPicture={openVideoToPicture}
                    onToggleFav={store.toggleFav}
                    onTrashItems={store.moveToTrash}
                    emptyMessage="No favourites yet. Click the heart icon on any photo or video."
                  />
                </div>
              )}

              {currentView === 'Albums' && (
                <AlbumsView
                  {...sharedLibraryProps}
                  activeAlbumId={currentNav.albumId}
                  setActiveAlbumId={(id) => navigate('Albums', { albumId: id })}
                />
              )}

              {currentView === 'People' && (
                <PeopleView
                  {...sharedLibraryProps}
                  activePersonName={currentNav.personName}
                  setActivePersonName={(name) => navigate('People', { personName: name })}
                  onOpenTaskManager={() => navigate('Task Manager')}
                />
              )}

              {currentView === 'Folders' && <FoldersView {...sharedLibraryProps} />}
              {currentView === 'Trash' && <TrashView store={store} onStatus={setStatusMessage} />}
              {currentView === 'AI Face' && <AIFaceView store={store} onStatus={setStatusMessage} />}
              {currentView === 'Task Manager' && (
                <TaskManagerView
                  store={store}
                  onStatus={setStatusMessage}
                  onOpenReview={() => navigate('AI Face')}
                  onOpenVideoToPicture={() => openVideoToPicture()}
                />
              )}
              {currentView === 'Operations Center' && (
                <OperationsCenterView store={store} onStatus={setStatusMessage} />
              )}
              {currentView === 'Connected Devices' && (
                <ConnectedDevicesView store={store} onStatus={setStatusMessage} />
              )}
              {currentView === 'Mobile Devices' && (
                <MobileDevicesView store={store} onStatus={setStatusMessage} />
              )}
              {currentView === 'Online Task Manager' && (
                <OnlineTaskManagerView store={store} onStatus={setStatusMessage} />
              )}
              {currentView === 'Video to Picture' && (
                <div className="h-full overflow-y-auto p-4">
                  <VideoToPictureView
                    store={store}
                    initialVideoPaths={v2pTargetPaths}
                    initialTimestampSec={v2pTargetTimestampSec}
                    onNavigate={(sec) => navigate(sec)}
                    onOpenViewer={(item) => setViewerState({ item, scope: activeMedia })}
                  />
                </div>
              )}
              {currentView === 'Editor' && (
                <QuickEditorView
                  photos={photosOnly}
                  videos={videosOnly}
                  initialPath={editorTargetPath}
                  runtimeMode={store.state.settings.runtimeMode}
                  controllerUrl={store.state.settings.controllerUrl}
                  credentials={store.credentials}
                  onSaveCopy={store.saveEditedCopy}
                  onOpenVideoToPicture={openVideoToPicture}
                  onStatus={setStatusMessage}
                />
              )}
              {currentView === 'Duplicates' && <DuplicatesView store={store} onStatus={setStatusMessage} />}
              {currentView === 'Media Health' && <MediaHealthView store={store} onStatus={setStatusMessage} />}
              {currentView === 'Storage' && <StorageView store={store} />}
              {currentView === 'Private Album' && <PrivateVaultView store={store} onStatus={setStatusMessage} />}
              {currentView === 'Sorting' && <SortingView store={store} onStatus={setStatusMessage} />}
              {currentView === 'Settings' && (
                <SettingsWorkspace
                  store={store}
                  initialCategory={currentNav.settingsCategory}
                  onStatus={setStatusMessage}
                />
              )}
              {currentView === 'Help' && <HelpView store={store} onStatus={setStatusMessage} />}
            </Suspense>
          )}
        </main>
      </div>

      {/* Bulk Add to Album Modal */}
      {bulkAlbumPaths && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
          <div className="ps-card p-5 w-full max-w-sm space-y-4">
            <h3 className="text-[15px] font-bold m-0">
              Add {bulkAlbumPaths.length} item(s) to Album
            </h3>
            <div className="space-y-1.5 max-h-56 overflow-y-auto">
              {store.state.albums.map((a) => (
                <button
                  key={a.id}
                  className="ps-btn w-full !justify-between"
                  onClick={() => {
                    store.addMediaToAlbum(a.id, bulkAlbumPaths);
                    setStatusMessage(`Added ${bulkAlbumPaths.length} item(s) to "${a.name}"`);
                    setBulkAlbumPaths(null);
                    setSelectedPaths(new Set());
                  }}
                >
                  <span>{a.name}</span>
                  <span style={{ color: 'var(--text-muted)' }}>{a.mediaPaths.length}</span>
                </button>
              ))}
            </div>
            <div className="flex justify-end">
              <button className="ps-btn" onClick={() => setBulkAlbumPaths(null)}>Cancel</button>
            </div>
          </div>
        </div>
      )}

      {/* Operating Mode Switch / Restore Backup Confirmation Modal */}
      {modeModalAction && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4"
          role="dialog"
          aria-modal="true"
          aria-label="Operating Mode Confirmation"
        >
          <div className="ps-card p-5 w-full max-w-lg space-y-4">
            <h3 className="text-[15px] font-bold m-0">
              {modeModalAction === 'enable_functional_test'
                ? 'Enable Mode B · Isolated Functional Test Mode?'
                : 'Restore Pre-Test Isolated Database Backup?'}
            </h3>
            {modeModalAction === 'enable_functional_test' ? (
              <div className="text-[12.5px] space-y-2" style={{ color: 'var(--text-secondary)' }}>
                <p className="m-0">
                  Enabling <strong>Functional Test Mode</strong> runs preflight isolation checks and creates a verified SQLite backup snapshot before allowing writes to the isolated V9 database:
                </p>
                <ul className="list-disc pl-5 space-y-1 m-0">
                  <li>Original V7 database and external drive (<code>{store.state.settings.mediaRootPath}</code>) stay strictly <strong>read-only</strong>.</li>
                  <li>Original photos and videos can never be deleted, moved, renamed, or overwritten.</li>
                  <li>Only the isolated V9 SQLite DB (<code>{store.connection.isolatedDbPath || 'isolated-v9-db'}</code>) and V9 test output folder are writable.</li>
                  <li>You can restore the pre-test SQLite backup at any time.</li>
                </ul>
              </div>
            ) : (
              <div className="text-[12.5px] space-y-2" style={{ color: 'var(--text-secondary)' }}>
                <p className="m-0">
                  This restores the isolated V9 SQLite database from the pre-functional-test baseline backup (<code>{store.connection.backupUpdatedAt || 'verified snapshot'}</code>). Any test confirmations, rejections, edits, or queued tasks made after the snapshot will be reverted cleanly.
                </p>
              </div>
            )}
            <div className="flex justify-end gap-2 pt-2 border-t" style={{ borderColor: 'var(--border)' }}>
              <button type="button" className="ps-btn" disabled={modeActionBusy} onClick={() => setModeModalAction(null)}>
                Cancel
              </button>
              <button
                type="button"
                className={modeModalAction === 'restore_backup' ? 'ps-btn-danger' : 'ps-btn-primary'}
                disabled={modeActionBusy}
                onClick={async () => {
                  setModeActionBusy(true);
                  const res =
                    modeModalAction === 'enable_functional_test'
                      ? await store.setOperatingMode('functional_test', true)
                      : await store.restoreDbBackup(true);
                  setModeActionBusy(false);
                  setModeModalAction(null);
                  setStatusMessage(
                    res.ok
                      ? res.message || 'Operation completed'
                      : res.error || 'Operation blocked by safety preflight'
                  );
                }}
              >
                {modeActionBusy
                  ? 'Verifying…'
                  : modeModalAction === 'enable_functional_test'
                  ? 'Verify & Enable Mode B'
                  : 'Confirm Restore Backup'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Fullscreen Media Viewer */}
      {viewerState && (
        <MediaViewerModal
          item={store.state.media.find((m) => m.path === viewerState.item.path) || viewerState.item}
          items={viewerState.scope}
          albums={store.state.albums}
          people={store.state.people}
          slideshowIntervalSec={store.state.settings.slideshowIntervalSec}
          zoomStepPercent={store.state.settings.viewerZoomStep}
          defaultShowInfo={store.state.settings.viewerShowExifPanel}
          onClose={() => setViewerState(null)}
          onNavigate={(nextItem) => setViewerState((prev) => (prev ? { ...prev, item: nextItem } : null))}
          onToggleFav={store.toggleFav}
          onOpenEditor={openEditor}
          onOpenVideoToPicture={openVideoToPicture}
          onMoveToTrash={(path) => {
            store.moveToTrash([path]);
            setStatusMessage('Moved item to Trash');
          }}
          onAddToAlbum={(albumId, path) => {
            store.addMediaToAlbum(albumId, [path]);
            setStatusMessage('Added item to album');
          }}
          onAssignPerson={(personName, path) => {
            store.assignMediaToPerson(personName, [path]);
            setStatusMessage(`Assigned photo to ${personName}`);
          }}
        />
      )}
    </div>
  );
}

export default App;
