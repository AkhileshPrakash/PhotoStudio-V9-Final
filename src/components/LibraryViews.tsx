import React, { useEffect, useMemo, useState } from 'react';
import {
  FolderKanban,
  Plus,
  Trash2,
  Users,
  ScanFace,
  Folder,
  RotateCcw,
  UserMinus,
  ChevronRight,
  Pencil,
  Check,
  X,
  FolderMinus,
  Search,
  Lock,
  SlidersHorizontal,
  ShieldCheck,
} from 'lucide-react';
import { MediaItem, PendingFaceReview, TimeScope } from '../types';
import { PhotoStudioStore } from '../store/usePhotoStudioStore';
import { PhotoStudioApiClient } from '../api/photostudioClient';
import { GalleryGrid } from './GalleryGrid';
import { ThemedSelect } from './ThemedSelect';
import { ScanConfigModal } from './ScanConfigModal';

interface SharedCallbacks {
  store: PhotoStudioStore;
  activeMedia: MediaItem[];
  thumbnailSize: number;
  timeScope: TimeScope;
  selectedPaths: Set<string>;
  onToggleSelect: (path: string, shiftRangePaths?: string[]) => void;
  onClearSelection: () => void;
  onOpenViewer: (item: MediaItem, scopeItems: MediaItem[]) => void;
  onOpenEditor: (item: MediaItem) => void;
  onOpenVideoToPicture?: (videoPaths: string[], initialTimestampSec?: number) => void;
  onStatus: (msg: string) => void;
}

export const AlbumsView: React.FC<SharedCallbacks & { activeAlbumId: number | null; setActiveAlbumId: (id: number | null) => void }> = ({
  store,
  activeMedia,
  thumbnailSize,
  timeScope,
  selectedPaths,
  onToggleSelect,
  onClearSelection,
  onOpenViewer,
  onOpenEditor,
  onOpenVideoToPicture,
  onStatus,
  activeAlbumId,
  setActiveAlbumId,
}) => {
  const [name, setName] = useState('');
  const [desc, setDesc] = useState('');
  const [editingAlbum, setEditingAlbum] = useState(false);
  const [editAlbumName, setEditAlbumName] = useState('');
  const [editAlbumDesc, setEditAlbumDesc] = useState('');

  const mediaByPath = useMemo(() => new Map(activeMedia.map((m) => [m.path, m])), [activeMedia]);
  const selectedAlbum = store.state.albums.find((a) => a.id === activeAlbumId) || null;

  useEffect(() => {
    setEditingAlbum(false);
  }, [activeAlbumId]);

  if (selectedAlbum) {
    const albumItems = selectedAlbum.mediaPaths
      .map((p) => mediaByPath.get(p))
      .filter((m): m is MediaItem => Boolean(m));
    const albumVideoPaths = albumItems.filter((m) => m.kind === 'video').map((m) => m.path);
    const selectedInAlbum = albumItems.filter((m) => selectedPaths.has(m.path)).map((m) => m.path);

    return (
      <div className="flex flex-col h-full">
        <div
          className="flex flex-wrap items-center justify-between gap-3 px-5 py-3 border-b"
          style={{ borderColor: 'var(--border)', backgroundColor: 'var(--bg-surface)' }}
        >
          {editingAlbum ? (
            <form
              className="flex flex-wrap items-center gap-2 flex-1"
              onSubmit={(e) => {
                e.preventDefault();
                if (!editAlbumName.trim()) return;
                store.renameAlbum(selectedAlbum.id, editAlbumName, editAlbumDesc);
                setEditingAlbum(false);
                onStatus(`Updated album "${editAlbumName.trim()}"`);
              }}
            >
              <input
                className="ps-input w-48"
                value={editAlbumName}
                onChange={(e) => setEditAlbumName(e.target.value)}
                placeholder="Album name"
                autoFocus
              />
              <input
                className="ps-input flex-1 min-w-[160px]"
                value={editAlbumDesc}
                onChange={(e) => setEditAlbumDesc(e.target.value)}
                placeholder="Description"
              />
              <button type="submit" className="ps-btn-primary !py-1">
                <Check size={13} /> Save
              </button>
              <button type="button" className="ps-btn !py-1" onClick={() => setEditingAlbum(false)}>
                <X size={13} /> Cancel
              </button>
            </form>
          ) : (
            <div>
              <h2 className="text-[15px] font-bold m-0">{selectedAlbum.name}</h2>
              <p className="text-[12px] m-0" style={{ color: 'var(--text-muted)' }}>
                {selectedAlbum.description || 'No description'} · {albumItems.length} items
              </p>
            </div>
          )}
          <div className="flex flex-wrap gap-2">
            {onOpenVideoToPicture && albumVideoPaths.length > 0 && (
              <button
                className="ps-btn-primary"
                onClick={() => onOpenVideoToPicture(albumVideoPaths)}
              >
                Video to Picture ({albumVideoPaths.length})
              </button>
            )}
            {selectedInAlbum.length > 0 && (
              <button
                className="ps-btn"
                onClick={() => {
                  store.removeMediaFromAlbum(selectedAlbum.id, selectedInAlbum);
                  onClearSelection();
                  onStatus(`Removed ${selectedInAlbum.length} item(s) from "${selectedAlbum.name}"`);
                }}
              >
                <FolderMinus size={14} /> Remove Selected ({selectedInAlbum.length})
              </button>
            )}
            {!editingAlbum && (
              <button
                className="ps-btn"
                onClick={() => {
                  setEditAlbumName(selectedAlbum.name);
                  setEditAlbumDesc(selectedAlbum.description);
                  setEditingAlbum(true);
                }}
              >
                <Pencil size={13} /> Rename
              </button>
            )}
            <button className="ps-btn" onClick={() => setActiveAlbumId(null)}>
              All Albums
            </button>
            <button
              className="ps-btn-danger"
              onClick={() => {
                store.deleteAlbum(selectedAlbum.id);
                setActiveAlbumId(null);
                onStatus(`Deleted album "${selectedAlbum.name}"`);
              }}
            >
              <Trash2 size={14} /> Delete Album
            </button>
          </div>
        </div>
        <div className="flex-1 overflow-y-auto">
          <GalleryGrid
            items={albumItems}
            thumbnailSize={thumbnailSize}
            timeScope={timeScope}
            layoutMode={store.state.settings.galleryLayout}
            sortKey={store.state.settings.gallerySort}
            showMetadataBadges={store.state.settings.showMetadataBadges}
            selectedPaths={selectedPaths}
            onToggleSelect={onToggleSelect}
            onClearSelection={onClearSelection}
            onOpenViewer={(item) => onOpenViewer(item, albumItems)}
            onOpenEditor={onOpenEditor}
            onOpenVideoToPicture={onOpenVideoToPicture}
            onToggleFav={store.toggleFav}
            onTrashItems={store.moveToTrash}
            emptyMessage="This album is empty. Select photos from Home or Photos to add them here."
          />
        </div>
      </div>
    );
  }

  return (
    <div className="p-5 space-y-5 overflow-y-auto h-full">
      <form
        className="ps-card p-4 flex flex-wrap items-end gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          if (!name.trim()) return;
          store.createAlbum(name, desc);
          onStatus(`Created album "${name.trim()}"`);
          setName('');
          setDesc('');
        }}
      >
        <div className="flex-1 min-w-[180px]">
          <label className="block text-[11.5px] mb-1" style={{ color: 'var(--text-secondary)' }}>
            New Album Name
          </label>
          <input
            className="ps-input w-full"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="e.g. Autumn Landscapes"
          />
        </div>
        <div className="flex-[2] min-w-[220px]">
          <label className="block text-[11.5px] mb-1" style={{ color: 'var(--text-secondary)' }}>
            Description
          </label>
          <input
            className="ps-input w-full"
            value={desc}
            onChange={(e) => setDesc(e.target.value)}
            placeholder="Optional description"
          />
        </div>
        <button type="submit" className="ps-btn-primary">
          <Plus size={14} /> Create Album
        </button>
      </form>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
        {store.state.albums.map((album) => {
          let cover: MediaItem | undefined;
          for (const p of album.mediaPaths) {
            cover = mediaByPath.get(p);
            if (cover) break;
          }
          return (
            <div
              key={album.id}
              onClick={() => setActiveAlbumId(album.id)}
              className="ps-card overflow-hidden cursor-pointer hover:border-[var(--accent)] transition-colors"
            >
              <div className="aspect-[16/10] bg-black/30 flex items-center justify-center overflow-hidden">
                {cover ? (
                  <img src={cover.src} alt={album.name} className="w-full h-full object-cover" />
                ) : (
                  <FolderKanban size={36} style={{ color: 'var(--text-muted)' }} />
                )}
              </div>
              <div className="p-3">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-[13.5px]">{album.name}</span>
                  <span className="text-[11.5px]" style={{ color: 'var(--accent-ink)' }}>
                    {album.mediaPaths.length} items
                  </span>
                </div>
                <p className="text-[12px] mt-1 mb-0 truncate" style={{ color: 'var(--text-muted)' }}>
                  {album.description || `Created ${album.created}`}
                </p>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};

interface PersonSummaryRow {
  personId: number;
  name: string;
  color: string;
  coverCropUrl?: string;
  mediaCount: number;
  photoCount: number;
  videoCount: number;
  verifiedRefs: number;
  pendingCount: number;
  rejectedCount: number;
  refVersion: number;
  lastScanAt: string | null;
}

interface PersonFaceRefRow {
  id: number;
  sourcePath: string;
  faceIdx: number;
  status: string;
  qualityScore: number;
  orientation: string;
  videoTimestamp: number;
  matchScore: number;
  cropUrl: string;
}

export const PeopleView: React.FC<
  SharedCallbacks & {
    activePersonName: string | null;
    setActivePersonName: (name: string | null) => void;
    onOpenTaskManager: () => void;
  }
> = ({
  store,
  activeMedia,
  thumbnailSize,
  timeScope,
  selectedPaths,
  onToggleSelect,
  onClearSelection,
  onOpenViewer,
  onOpenEditor,
  onStatus,
  activePersonName,
  setActivePersonName,
  onOpenTaskManager,
}) => {
  const [newName, setNewName] = useState('');
  const [editingPerson, setEditingPerson] = useState(false);
  const [editPersonName, setEditPersonName] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const [sortBy, setSortBy] = useState<'media_desc' | 'pending_desc' | 'name_asc' | 'refs_desc'>('media_desc');
  const [detailTab, setDetailTab] = useState<'all' | 'photos' | 'videos' | 'refs' | 'pending'>('all');
  const [failedCovers, setFailedCovers] = useState<Record<string, boolean>>({});
  const [activeGroupId, setActiveGroupId] = useState<string>('');
  const [showGroupsPanel, setShowGroupsPanel] = useState(false);
  const [newGroupName, setNewGroupName] = useState('');
  const [editingGroupId, setEditingGroupId] = useState<string | null>(null);
  const [editGroupName, setEditGroupName] = useState('');
  const [memberAddTarget, setMemberAddTarget] = useState<string>('');
  const [memberAddType, setMemberAddType] = useState<'person' | 'album'>('person');

  const isNativeMode = store.state.settings.runtimeMode === 'native' && store.connection.status === 'connected';
  const apiClient = useMemo(
    () =>
      new PhotoStudioApiClient({
        baseUrl: store.state.settings.controllerUrl,
        deviceId: store.credentials.deviceId,
        authToken: store.credentials.authToken,
      }),
    [store.state.settings.controllerUrl, store.credentials.deviceId, store.credentials.authToken]
  );

  // Fast SQLite summary list (~12 KB) in native mode
  const [summaryRows, setSummaryRows] = useState<PersonSummaryRow[] | null>(null);
  const [summaryLoading, setSummaryLoading] = useState(false);
  const [summaryRefreshTick, setSummaryRefreshTick] = useState(0);
  useEffect(() => {
    if (!isNativeMode || activePersonName) return;
    const ac = new AbortController();
    setSummaryLoading(true);
    apiClient
      .getPeopleSummary({ search: searchQuery, sort: sortBy }, ac.signal)
      .then((res) => {
        if (ac.signal.aborted) return;
        setSummaryRows((res.people || []) as unknown as PersonSummaryRow[]);
        setSummaryLoading(false);
      })
      .catch(() => {
        if (!ac.signal.aborted) setSummaryLoading(false);
      });
    return () => ac.abort();
  }, [isNativeMode, activePersonName, searchQuery, sortBy, apiClient, summaryRefreshTick, store.state.people.length]);

  // Fast paginated person detail data (all / photos / videos / refs / pending)
  const [detailState, setDetailState] = useState<{
    loading: boolean;
    total: number;
    photoCount: number;
    videoCount: number;
    pendingCount: number;
    verifiedRefs: number;
    mediaItems: MediaItem[];
    refs: PersonFaceRefRow[];
    pendingItems: PendingFaceReview[];
  }>({
    loading: false,
    total: 0,
    photoCount: 0,
    videoCount: 0,
    pendingCount: 0,
    verifiedRefs: 0,
    mediaItems: [],
    refs: [],
    pendingItems: [],
  });
  const [detailOffset, setDetailOffset] = useState(0);
  const [detailReloadTick, setDetailReloadTick] = useState(0);
  const [scanModalOpen, setScanModalOpen] = useState(false);
  const [refCandidateFaces, setRefCandidateFaces] = useState<
    Array<{ faceIdx: number; qualityScore: number; orientation: string }>
  >([]);
  const [refCandidatePath, setRefCandidatePath] = useState<string>('');

  useEffect(() => {
    setDetailOffset(0);
    setDetailTab('all');
    setEditingPerson(false);
  }, [activePersonName]);

  useEffect(() => {
    if (!isNativeMode || !activePersonName) return;
    const ac = new AbortController();
    setDetailState((prev) => ({ ...prev, loading: true }));
    apiClient
      .getPersonDetail({ name: activePersonName, tab: detailTab, offset: detailOffset, limit: 80 }, ac.signal)
      .then((res) => {
        if (ac.signal.aborted) return;
        const pMeta = res.person || {};
        const rawItems = res.items || [];
        setDetailState((prev) => {
          const base = detailOffset === 0 ? { mediaItems: [], refs: [], pendingItems: [] } : prev;
          let mediaItems = base.mediaItems;
          let refs = base.refs;
          let pendingItems = base.pendingItems;
          if (detailTab === 'refs') {
            refs = [
              ...(detailOffset === 0 ? [] : prev.refs),
              ...(rawItems as unknown as PersonFaceRefRow[]),
            ];
          } else if (detailTab === 'pending') {
            pendingItems = [
              ...(detailOffset === 0 ? [] : prev.pendingItems),
              ...(rawItems as unknown as PendingFaceReview[]),
            ];
          } else {
            const mapped = rawItems.map((m) => {
              const id = Number(m.id || 0);
              return {
                id,
                path: String(m.path || ''),
                name: String(m.name || ''),
                folder: String(m.folder || ''),
                kind: m.kind === 'video' ? 'video' : 'photo',
                date: String(m.date || ''),
                size: Number(m.size || 0),
                width: Number(m.width || 0),
                height: Number(m.height || 0),
                duration: m.duration != null ? Number(m.duration) : undefined,
                fav: Boolean(m.fav),
                hidden: Boolean(m.hidden),
                trashDate: m.trashDate ? String(m.trashDate) : null,
                hash: String(m.hash || ''),
                phash: String(m.phash || ''),
                faces: Number(m.faces || 0),
                reviewed: Boolean(m.reviewed),
                src: apiClient.getThumbnailUrl(id, 320),
                streamSrc: apiClient.getMediaStreamUrl(id),
                healthStatus: (m.healthStatus as MediaItem['healthStatus']) || 'ok',
              } as MediaItem;
            });
            mediaItems = [...(detailOffset === 0 ? [] : prev.mediaItems), ...mapped];
          }
          return {
            loading: false,
            total: Number(res.total || 0),
            photoCount: Number(pMeta.photoCount || 0),
            videoCount: Number(pMeta.videoCount || 0),
            pendingCount: Number(pMeta.pendingCount || 0),
            verifiedRefs: Number(pMeta.verifiedRefs || 0),
            mediaItems,
            refs,
            pendingItems,
          };
        });
      })
      .catch(() => {
        if (!ac.signal.aborted) setDetailState((prev) => ({ ...prev, loading: false }));
      });
    return () => ac.abort();
  }, [isNativeMode, activePersonName, detailTab, detailOffset, detailReloadTick, apiClient]);

  const mediaByPath = useMemo(() => new Map(activeMedia.map((m) => [m.path, m])), [activeMedia]);
  const pendingByPerson = useMemo(() => {
    const map = new Map<string, number>();
    const serverCounts = store.connection.pendingReviewCountsByPerson;
    if (serverCounts && Object.keys(serverCounts).length > 0) {
      for (const [k, v] of Object.entries(serverCounts)) {
        map.set(k, v);
      }
      return map;
    }
    for (const r of store.state.pendingReviews) {
      if (r.matchStatus === 'pending_review') {
        map.set(r.personName, (map.get(r.personName) || 0) + 1);
      }
    }
    return map;
  }, [store.connection.pendingReviewCountsByPerson, store.state.pendingReviews]);

  const selectedPerson = store.state.people.find((p) => p.name === activePersonName) || null;

  const fallbackPeopleList: PersonSummaryRow[] = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    const list = store.state.people
      .filter((p) => !q || p.name.toLowerCase().includes(q))
      .map((p) => {
        let photoCount = 0;
        let videoCount = 0;
        for (const mp of p.mediaPaths) {
          const item = mediaByPath.get(mp);
          if (item?.kind === 'video') videoCount++;
          else photoCount++;
        }
        return {
          personId: p.personId,
          name: p.name,
          color: p.color,
          coverCropUrl: p.coverCropUrl,
          mediaCount: p.mediaCount ?? p.mediaPaths.length,
          photoCount: p.photoCount ?? photoCount,
          videoCount: p.videoCount ?? videoCount,
          verifiedRefs: p.verifiedRefs,
          pendingCount: p.pendingCount ?? (pendingByPerson.get(p.name) || 0),
          rejectedCount: p.rejectedPaths.length,
          refVersion: p.refVersion,
          lastScanAt: p.lastScanAt,
        };
      });
    if (sortBy === 'media_desc') list.sort((a, b) => b.mediaCount - a.mediaCount || a.name.localeCompare(b.name));
    else if (sortBy === 'pending_desc') list.sort((a, b) => b.pendingCount - a.pendingCount || b.mediaCount - a.mediaCount);
    else if (sortBy === 'refs_desc') list.sort((a, b) => b.verifiedRefs - a.verifiedRefs || b.mediaCount - a.mediaCount);
    else list.sort((a, b) => a.name.localeCompare(b.name));
    return list;
  }, [store.state.people, searchQuery, sortBy, mediaByPath, pendingByPerson]);

  const basePeopleList = isNativeMode && summaryRows ? summaryRows : fallbackPeopleList;
  const activeGroup = store.state.peopleGroups.find((g) => g.group_id === activeGroupId) || null;
  const displayedPeople = useMemo(() => {
    if (!activeGroup) return basePeopleList;
    const memberPersonNames = new Set(
      (activeGroup.members || [])
        .filter((m) => m.member_type === 'person')
        .map((m) => m.member_name.toLowerCase())
    );
    const memberPersonIds = new Set(activeGroup.person_ids || []);
    return basePeopleList.filter(
      (p) => memberPersonNames.has(p.name.toLowerCase()) || memberPersonIds.has(p.personId)
    );
  }, [basePeopleList, activeGroup]);

  if (selectedPerson) {
    const fallbackPersonMedia = selectedPerson.mediaPaths
      .map((p) => mediaByPath.get(p))
      .filter((m): m is MediaItem => Boolean(m));
    const activeItems = isNativeMode
      ? detailState.mediaItems
      : detailTab === 'videos'
      ? fallbackPersonMedia.filter((m) => m.kind === 'video')
      : detailTab === 'photos'
      ? fallbackPersonMedia.filter((m) => m.kind === 'photo')
      : fallbackPersonMedia;
    const personCoverUrl = isNativeMode
      ? apiClient.getFaceCropUrl('person', { name: selectedPerson.name, size: 192 })
      : null;

    return (
      <div className="flex flex-col h-full">
        <div
          className="flex flex-wrap items-center justify-between gap-3 px-5 py-3 border-b"
          style={{ borderColor: 'var(--border)', backgroundColor: 'var(--bg-surface)' }}
        >
          <div className="flex items-center gap-3 flex-1 min-w-[220px]">
            {personCoverUrl && !failedCovers[`detail:${selectedPerson.name}`] ? (
              <img
                src={personCoverUrl}
                alt={selectedPerson.name}
                onError={() => setFailedCovers((c) => ({ ...c, [`detail:${selectedPerson.name}`]: true }))}
                className="w-11 h-11 rounded-full object-cover shrink-0 border"
                style={{ borderColor: selectedPerson.color || 'var(--accent)' }}
              />
            ) : (
              <span
                className="w-11 h-11 rounded-full shrink-0 flex items-center justify-center font-bold text-sm"
                style={{ backgroundColor: selectedPerson.color, color: '#101923' }}
              >
                {selectedPerson.name.slice(0, 2).toUpperCase()}
              </span>
            )}
            {editingPerson ? (
              <form
                className="flex items-center gap-2"
                onSubmit={(e) => {
                  e.preventDefault();
                  const trimmed = editPersonName.trim();
                  if (!trimmed || trimmed === selectedPerson.name) {
                    setEditingPerson(false);
                    return;
                  }
                  const duplicate = store.state.people.some(
                    (p) =>
                      p.personId !== selectedPerson.personId &&
                      p.name.toLowerCase() === trimmed.toLowerCase()
                  );
                  if (duplicate) {
                    onStatus(`Cannot rename: a profile named "${trimmed}" already exists (auto-merge forbidden)`);
                    return;
                  }
                  store.renamePerson(selectedPerson.name, trimmed);
                  setEditingPerson(false);
                  setActivePersonName(trimmed);
                  setDetailReloadTick((t) => t + 1);
                  onStatus(`Renamed person profile to "${trimmed}"`);
                }}
              >
                <input
                  className="ps-input w-48"
                  value={editPersonName}
                  onChange={(e) => setEditPersonName(e.target.value)}
                  autoFocus
                />
                <button type="submit" className="ps-btn-primary !py-1">
                  <Check size={13} /> Save
                </button>
                <button type="button" className="ps-btn !py-1" onClick={() => setEditingPerson(false)}>
                  <X size={13} /> Cancel
                </button>
              </form>
            ) : (
              <div>
                <h2 className="text-[15.5px] font-bold m-0 flex items-center gap-2">
                  <span>{selectedPerson.name}</span>
                  {store.connection.safePreviewMode && (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10.5px] font-semibold" style={{ backgroundColor: 'var(--bg-selected)', color: 'var(--accent-ink)' }}>
                      <Lock size={10} /> Mode A Read-Only
                    </span>
                  )}
                </h2>
                <p className="text-[12px] m-0" style={{ color: 'var(--text-muted)' }}>
                  {isNativeMode
                    ? `${detailState.photoCount} photos · ${detailState.videoCount} videos · ${detailState.verifiedRefs} verified refs · ${detailState.pendingCount} pending reviews`
                    : `${fallbackPersonMedia.length} assigned items · ${selectedPerson.verifiedRefs} verified refs · Manual-only profile`}
                </p>
              </div>
            )}
          </div>
          <div className="flex flex-wrap gap-2">
            {!editingPerson && !store.connection.safePreviewMode && (
              <button
                type="button"
                className="ps-btn"
                onClick={() => {
                  setEditPersonName(selectedPerson.name);
                  setEditingPerson(true);
                }}
              >
                <Pencil size={13} /> Rename
              </button>
            )}
            <button
              type="button"
              className="ps-btn-primary"
              disabled={Boolean(store.connection.safePreviewMode)}
              title={
                store.connection.safePreviewMode
                  ? 'Requires Mode B (Isolated Functional Test Mode) to run scans'
                  : `Queue incremental YuNet+SFace scan for ${selectedPerson.name}`
              }
              onClick={async () => {
                const res = await store.enqueuePersonScan(selectedPerson.name, 5, { scanMode: 'new' });
                if (res.ok) {
                  onStatus(
                    res.deduplicated
                      ? `Attached to active scan task ${res.taskId} for ${selectedPerson.name}`
                      : `Queued YuNet+SFace person scan (${res.taskId}) for ${selectedPerson.name}`
                  );
                  onOpenTaskManager();
                } else {
                  onStatus(res.error || 'Failed to queue person scan');
                }
              }}
            >
              <ScanFace size={14} /> Queue Person Scan
            </button>
            <button
              type="button"
              className="ps-btn"
              onClick={() => setScanModalOpen(true)}
            >
              <SlidersHorizontal size={13} /> Scoped Scan…
            </button>
            <button className="ps-btn" onClick={() => setActivePersonName(null)}>
              All People
            </button>
          </div>
        </div>

        {/* Detail Tabs */}
        <div
          className="px-5 py-2 border-b flex flex-wrap items-center gap-1.5"
          style={{ borderColor: 'var(--border)', backgroundColor: 'var(--bg-main)' }}
        >
          {(
            [
              { id: 'all', label: `All Media (${isNativeMode ? detailState.photoCount + detailState.videoCount : fallbackPersonMedia.length})` },
              { id: 'photos', label: `Photos (${isNativeMode ? detailState.photoCount : fallbackPersonMedia.filter((m) => m.kind === 'photo').length})` },
              { id: 'videos', label: `Videos (${isNativeMode ? detailState.videoCount : fallbackPersonMedia.filter((m) => m.kind === 'video').length})` },
              { id: 'refs', label: `Face References (${isNativeMode ? detailState.verifiedRefs : selectedPerson.verifiedRefs})` },
              { id: 'pending', label: `Pending Reviews (${isNativeMode ? detailState.pendingCount : pendingByPerson.get(selectedPerson.name) || 0})` },
            ] as const
          ).map((t) => (
            <button
              key={t.id}
              onClick={() => {
                setDetailTab(t.id);
                setDetailOffset(0);
              }}
              className={`px-3 py-1 rounded-full text-[12px] font-semibold transition-colors ${
                detailTab === t.id ? 'ps-pill-active' : 'ps-btn'
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        <div className="flex-1 overflow-y-auto">
          {detailTab === 'refs' ? (
            <div className="p-5 space-y-4">
              {isNativeMode && (
                <div className="ps-card p-3 flex flex-wrap items-center justify-between gap-2 text-[12px]">
                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      className="ps-btn !py-1"
                      disabled={Boolean(store.connection.safePreviewMode)}
                      title={store.connection.safePreviewMode ? 'Requires Mode B: Isolated Functional Test Mode' : 'Verify and audit reference embeddings'}
                      onClick={async () => {
                        try {
                          const res = await store.verifyPersonProfile(selectedPerson.name);
                          setDetailReloadTick((t) => t + 1);
                          onStatus(
                            `Verified ${selectedPerson.name}: ${Number(res.usable_refs ?? 0)} usable refs`
                          );
                        } catch (err) {
                          onStatus(err instanceof Error ? err.message : 'Profile verify failed');
                        }
                      }}
                    >
                      <ShieldCheck size={13} /> Verify &amp; Audit Refs
                    </button>
                    {selectedPaths.size === 1 && (
                      <button
                        type="button"
                        className="ps-btn-primary !py-1"
                        disabled={Boolean(store.connection.safePreviewMode)}
                        onClick={async () => {
                          const firstPath = Array.from(selectedPaths)[0];
                          setRefCandidatePath(firstPath);
                          try {
                            const fRes = await apiClient.getMediaDetectedFaces(firstPath);
                            const list = (fRes.faces || []).filter((f) => f.qualityOk === true && Number(f.faceIdx) >= 0).map((f) => ({
                              faceIdx: Number(f.faceIdx || 0),
                              qualityScore: Number(f.qualityScore || 0),
                              orientation: String(f.orientation || 'front'),
                            }));
                            setRefCandidateFaces(list);
                            if (list.length === 0) onStatus('No usable faces found. Choose a clearer image.');
                          } catch (err) {
                            onStatus(err instanceof Error ? err.message : 'Failed to inspect faces');
                          }
                        }}
                      >
                        <Plus size={13} /> Add Face Ref from Selected Photo
                      </button>
                    )}
                  </div>
                  <span style={{ color: 'var(--text-muted)' }}>
                    Strict manual-only: auto-merge forbidden · Select a single photo in Gallery to assign one face as reference
                  </span>
                </div>
              )}

              {refCandidatePath && refCandidateFaces.length > 0 && (
                <div className="ps-card p-3 flex flex-wrap items-center gap-2 text-[12px]">
                  <span className="font-semibold">Pick face from {refCandidatePath.split('/').pop()}:</span>
                  {refCandidateFaces.map((f) => (
                    <button
                      key={f.faceIdx}
                      type="button"
                      className="ps-btn-primary !py-1 !text-[11.5px]"
                      onClick={async () => {
                        try {
                          await store.addPersonFaceRef(selectedPerson.name, refCandidatePath, f.faceIdx);
                          setRefCandidateFaces([]);
                          setRefCandidatePath('');
                          setDetailReloadTick((t) => t + 1);
                          onStatus(`Added face #${f.faceIdx + 1} to ${selectedPerson.name}'s verified references`);
                        } catch (err) {
                          onStatus(err instanceof Error ? err.message : 'Failed to add face reference');
                        }
                      }}
                    >
                      Face #{f.faceIdx + 1} ({f.orientation} · {Math.round(f.qualityScore * 100)}%)
                    </button>
                  ))}
                  <button
                    type="button"
                    className="ps-btn !py-1 ml-auto"
                    onClick={() => {
                      setRefCandidateFaces([]);
                      setRefCandidatePath('');
                    }}
                  >
                    Dismiss
                  </button>
                </div>
              )}

              {detailState.refs.length === 0 ? (
                <div className="ps-tile p-8 text-center text-[13px]" style={{ color: 'var(--text-muted)' }}>
                  {detailState.loading ? 'Loading face references…' : 'No stored face reference crops found for this profile.'}
                </div>
              ) : (
                <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-3">
                  {detailState.refs.map((r) => (
                    <div key={r.id} className="ps-tile overflow-hidden flex flex-col">
                      <div className="aspect-square bg-black/30 overflow-hidden">
                        <img
                          src={`${store.state.settings.controllerUrl}${r.cropUrl}`}
                          alt={`Ref ${r.id}`}
                          loading="lazy"
                          decoding="async"
                          className="w-full h-full object-cover"
                        />
                      </div>
                      <div className="p-2 text-[11px] space-y-1">
                        <div className="flex justify-between font-semibold">
                          <span className="capitalize">{r.orientation || 'front'}</span>
                          <span style={{ color: 'var(--accent-ink)' }}>{Math.round((r.qualityScore || 0) * 100)}%</span>
                        </div>
                        <div className="truncate" style={{ color: 'var(--text-muted)' }}>
                          {r.status} · {r.sourcePath.split('/').pop()}
                        </div>
                        {isNativeMode && !store.connection.safePreviewMode && (
                          <button
                            type="button"
                            className="ps-btn-danger w-full !py-0.5 !text-[10.5px]"
                            onClick={async () => {
                              try {
                                await store.removePersonFaceRef(selectedPerson.name, r.id);
                                setDetailReloadTick((t) => t + 1);
                                onStatus(`Removed face reference #${r.id} from ${selectedPerson.name}`);
                              } catch (err) {
                                onStatus(err instanceof Error ? err.message : 'Failed to remove reference');
                              }
                            }}
                          >
                            Remove Ref
                          </button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}
              {detailState.refs.length < detailState.total && (
                <div className="flex justify-center">
                  <button className="ps-btn-primary" onClick={() => setDetailOffset((o) => o + 80)}>
                    Load More Face References ({detailState.refs.length} / {detailState.total})
                  </button>
                </div>
              )}
            </div>
          ) : detailTab === 'pending' ? (
            <div className="p-5 space-y-4">
              {detailState.pendingItems.length === 0 ? (
                <div className="ps-tile p-8 text-center text-[13px]" style={{ color: 'var(--text-muted)' }}>
                  {detailState.loading ? 'Loading pending matches…' : 'No pending review matches for this profile.'}
                </div>
              ) : (
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                  {detailState.pendingItems.map((rev) => (
                    <div key={rev.id} className="ps-tile overflow-hidden flex flex-col">
                      <div className="aspect-square bg-black/30 relative overflow-hidden">
                        <img
                          src={rev.cropUrl ? `${store.state.settings.controllerUrl}${rev.cropUrl}` : ''}
                          alt={rev.path}
                          loading="lazy"
                          decoding="async"
                          className="w-full h-full object-cover"
                        />
                        <span
                          className="absolute top-2 left-2 px-2 py-0.5 rounded text-[11px] font-bold"
                          style={{ backgroundColor: 'rgba(16,25,35,0.88)', color: '#F0F4F8' }}
                        >
                          {Math.round(rev.confidence * 100)}%
                        </span>
                      </div>
                      <div className="p-2.5 space-y-2">
                        <div className="text-[11.5px] font-medium truncate">{rev.path.split('/').pop()}</div>
                        <div className="grid grid-cols-3 gap-1">
                          <button
                            type="button"
                            className="ps-btn-primary !py-1 !text-[11px]"
                            disabled={Boolean(store.connection.safePreviewMode)}
                            title={store.connection.safePreviewMode ? 'Requires Mode B: Isolated Functional Test Mode' : 'Confirm match'}
                            onClick={async () => {
                              const res = await store.resolvePendingReview(rev.id, 'confirmed', {
                                personName: rev.personName,
                                path: rev.path,
                                faceIdx: rev.faceIdx,
                              });
                              if (res.ok) {
                                setDetailState((prev) => ({
                                  ...prev,
                                  pendingItems: prev.pendingItems.filter((x) => x.id !== rev.id),
                                  pendingCount: Math.max(0, prev.pendingCount - 1),
                                }));
                                onStatus(`Confirmed ${rev.personName}`);
                              } else {
                                onStatus(res.error || 'Confirm failed');
                              }
                            }}
                          >
                            Confirm
                          </button>
                          <button
                            type="button"
                            className="ps-btn-danger !py-1 !text-[11px]"
                            disabled={Boolean(store.connection.safePreviewMode)}
                            title={store.connection.safePreviewMode ? 'Requires Mode B: Isolated Functional Test Mode' : 'Reject match'}
                            onClick={async () => {
                              const res = await store.resolvePendingReview(rev.id, 'rejected', {
                                personName: rev.personName,
                                path: rev.path,
                                faceIdx: rev.faceIdx,
                              });
                              if (res.ok) {
                                setDetailState((prev) => ({
                                  ...prev,
                                  pendingItems: prev.pendingItems.filter((x) => x.id !== rev.id),
                                  pendingCount: Math.max(0, prev.pendingCount - 1),
                                }));
                                onStatus(`Rejected ${rev.personName}`);
                              } else {
                                onStatus(res.error || 'Reject failed');
                              }
                            }}
                          >
                            Reject
                          </button>
                          <button
                            type="button"
                            className="ps-btn !py-1 !text-[11px]"
                            disabled={Boolean(store.connection.safePreviewMode)}
                            title={store.connection.safePreviewMode ? 'Requires Mode B: Isolated Functional Test Mode' : 'Skip for later'}
                            onClick={async () => {
                              const res = await store.resolvePendingReview(rev.id, 'skipped', {
                                personName: rev.personName,
                                path: rev.path,
                                faceIdx: rev.faceIdx,
                              });
                              if (res.ok) {
                                setDetailState((prev) => ({
                                  ...prev,
                                  pendingItems: prev.pendingItems.filter((x) => x.id !== rev.id),
                                  pendingCount: Math.max(0, prev.pendingCount - 1),
                                }));
                                onStatus('Skipped face match');
                              } else {
                                onStatus(res.error || 'Skip failed');
                              }
                            }}
                          >
                            Skip
                          </button>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
              {detailState.pendingItems.length < detailState.total && (
                <div className="flex justify-center">
                  <button className="ps-btn-primary" onClick={() => setDetailOffset((o) => o + 80)}>
                    Load More Pending Reviews ({detailState.pendingItems.length} / {detailState.total})
                  </button>
                </div>
              )}
            </div>
          ) : (
            <div className="space-y-3 pb-4">
              <GalleryGrid
                items={activeItems}
                thumbnailSize={thumbnailSize}
                timeScope={timeScope}
                layoutMode={store.state.settings.galleryLayout}
                sortKey={store.state.settings.gallerySort}
                showMetadataBadges={store.state.settings.showMetadataBadges}
                totalAvailableCount={isNativeMode ? detailState.total : undefined}
                selectedPaths={selectedPaths}
                onToggleSelect={onToggleSelect}
                onClearSelection={onClearSelection}
                onOpenViewer={(item) => onOpenViewer(item, activeItems)}
                onOpenEditor={onOpenEditor}
                onToggleFav={store.toggleFav}
                onTrashItems={store.moveToTrash}
                emptyMessage={
                  detailState.loading
                    ? `Loading ${selectedPerson.name}'s library…`
                    : `No confirmed items assigned to ${selectedPerson.name} yet.`
                }
              />
              {isNativeMode && activeItems.length < detailState.total && (
                <div className="flex justify-center pt-2">
                  <button
                    className="ps-btn-primary"
                    disabled={detailState.loading}
                    onClick={() => setDetailOffset((o) => o + 80)}
                  >
                    {detailState.loading
                      ? 'Loading…'
                      : `Load More Media (${activeItems.length} / ${detailState.total})`}
                  </button>
                </div>
              )}
            </div>
          )}
        </div>

        <ScanConfigModal
          open={scanModalOpen}
          store={store}
          initialPerson={selectedPerson.name}
          selectedMediaPaths={Array.from(selectedPaths)}
          onClose={() => setScanModalOpen(false)}
          onQueued={(msg) => {
            onStatus(msg);
            onOpenTaskManager();
          }}
        />
      </div>
    );
  }

  return (
    <div className="p-5 space-y-4 overflow-y-auto h-full">
      <div className="ps-card p-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-[15px] font-bold m-0">
            Manual People Workspace ({displayedPeople.length} profiles)
          </h2>
          <p className="text-[12px] m-0 mt-0.5" style={{ color: 'var(--text-muted)' }}>
            Strict manual-only profiles · Never auto-merged · Indexed portrait face crops
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search size={13} className="absolute left-3 top-1/2 -translate-y-1/2" style={{ color: 'var(--text-muted)' }} />
            <input
              className="ps-input !pl-8 w-44"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Filter people…"
              aria-label="Filter people"
            />
          </div>
          <ThemedSelect
            ariaLabel="Sort people"
            value={sortBy}
            onChange={(v) => setSortBy(v as typeof sortBy)}
            options={[
              { value: 'media_desc', label: 'Sort: Most Media' },
              { value: 'pending_desc', label: 'Sort: Pending Reviews' },
              { value: 'refs_desc', label: 'Sort: Verified Refs' },
              { value: 'name_asc', label: 'Sort: Name (A–Z)' },
            ]}
          />
          <form
            className="flex items-center gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              const trimmed = newName.trim();
              if (!trimmed || store.connection.safePreviewMode) return;
              store.createPerson(trimmed);
              // Refresh summaryRows immediately and again after DB commit so the new profile appears without navigating away (QA-035).
              setSummaryRefreshTick((t) => t + 1);
              window.setTimeout(() => setSummaryRefreshTick((t) => t + 1), 350);
              onStatus(`Created person profile "${trimmed}"`);
              setNewName('');
            }}
          >
            <input
              className="ps-input w-40"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              placeholder="New person…"
              disabled={Boolean(store.connection.safePreviewMode)}
            />
            <button
              type="submit"
              className="ps-btn-primary"
              disabled={Boolean(store.connection.safePreviewMode)}
            >
              <Plus size={14} /> Add
            </button>
          </form>
        </div>
      </div>

      {/* People Groups Organization Bar (Non-destructive grouping folder; never merges profiles) */}
      <div className="ps-card p-3.5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-[12px] font-bold flex items-center gap-1.5 mr-1" style={{ color: 'var(--text-secondary)' }}>
              <Users size={14} style={{ color: 'var(--accent-ink)' }} />
              Groups ({store.state.peopleGroups.length}):
            </span>
            <button
              type="button"
              className={!activeGroupId ? 'ps-pill-active px-2.5 py-1 rounded-full text-[11.5px] font-semibold' : 'ps-btn !py-1 !text-[11.5px]'}
              onClick={() => setActiveGroupId('')}
            >
              All People
            </button>
            {store.state.peopleGroups.map((grp) => (
              <button
                key={grp.group_id}
                type="button"
                className={activeGroupId === grp.group_id ? 'ps-pill-active px-2.5 py-1 rounded-full text-[11.5px] font-semibold' : 'ps-btn !py-1 !text-[11.5px]'}
                onClick={() => setActiveGroupId((prev) => (prev === grp.group_id ? '' : grp.group_id))}
              >
                {grp.name} ({grp.members?.length ?? grp.person_ids?.length ?? 0})
              </button>
            ))}
          </div>
          <button
            type="button"
            className="ps-btn !py-1 !text-[11.5px]"
            onClick={() => setShowGroupsPanel((v) => !v)}
          >
            {showGroupsPanel ? 'Hide Group Manager' : 'Manage Groups'}
          </button>
        </div>

        {(showGroupsPanel || activeGroup) && (
          <div className="pt-2.5 border-t space-y-3" style={{ borderColor: 'var(--border)' }}>
            {showGroupsPanel && (
              <form
                className="flex flex-wrap items-center gap-2"
                onSubmit={async (e) => {
                  e.preventDefault();
                  const res = await store.createPersonGroup(newGroupName);
                  if (res.ok) {
                    onStatus(`Created People group "${newGroupName.trim()}"`);
                    setNewGroupName('');
                  } else {
                    onStatus(res.error || 'Failed to create group');
                  }
                }}
              >
                <input
                  className="ps-input w-56 !py-1 !text-[12px]"
                  value={newGroupName}
                  onChange={(e) => setNewGroupName(e.target.value)}
                  placeholder="New People Group (e.g. Family)…"
                  disabled={Boolean(store.connection.safePreviewMode)}
                />
                <button
                  type="submit"
                  className="ps-btn-primary !py-1 !text-[12px]"
                  disabled={Boolean(store.connection.safePreviewMode) || !newGroupName.trim()}
                >
                  <Plus size={13} /> Create Group
                </button>
                <span className="text-[11px]" style={{ color: 'var(--text-muted)' }}>
                  Grouping organizes profiles and sub-albums without merging identities or media.
                </span>
              </form>
            )}

            {activeGroup && (
              <div className="p-3 rounded-xl border space-y-2.5" style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border)' }}>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  {editingGroupId === activeGroup.group_id ? (
                    <form
                      className="flex items-center gap-1.5"
                      onSubmit={async (e) => {
                        e.preventDefault();
                        const res = await store.renamePersonGroup(activeGroup.group_id, editGroupName);
                        if (res.ok) {
                          setEditingGroupId(null);
                          onStatus(`Renamed group to "${editGroupName.trim()}"`);
                        } else {
                          onStatus(res.error || 'Rename group failed');
                        }
                      }}
                    >
                      <input
                        className="ps-input !py-1 w-44 text-[12px]"
                        value={editGroupName}
                        onChange={(e) => setEditGroupName(e.target.value)}
                        autoFocus
                      />
                      <button type="submit" className="ps-btn-primary !py-1 !text-[11.5px]"><Check size={12} /> Save</button>
                      <button type="button" className="ps-btn !py-1 !text-[11.5px]" onClick={() => setEditingGroupId(null)}><X size={12} /></button>
                    </form>
                  ) : (
                    <div className="font-bold text-[13px] flex items-center gap-2">
                      <span>{activeGroup.name}</span>
                      <span className="text-[11px] font-normal" style={{ color: 'var(--text-muted)' }}>
                        {activeGroup.members.length} member(s)
                      </span>
                    </div>
                  )}

                  {!store.connection.safePreviewMode && (
                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        className="ps-btn !py-1 !text-[11px]"
                        onClick={() => {
                          setEditingGroupId(activeGroup.group_id);
                          setEditGroupName(activeGroup.name);
                        }}
                      >
                        <Pencil size={12} /> Rename
                      </button>
                      <button
                        type="button"
                        className="ps-btn-danger !py-1 !text-[11px]"
                        title="Dissolve only this group folder; keeps all People profiles, albums, and media intact"
                        onClick={async () => {
                          const gName = activeGroup.name;
                          const res = await store.ungroupPersonGroup(activeGroup.group_id);
                          if (res.ok) {
                            setActiveGroupId('');
                            onStatus(`Ungrouped "${gName}" — all profiles and media remain preserved`);
                          } else {
                            onStatus(res.error || 'Failed to ungroup');
                          }
                        }}
                      >
                        <FolderMinus size={12} /> Safe Ungroup
                      </button>
                    </div>
                  )}
                </div>

                <div className="flex flex-wrap gap-1.5">
                  {activeGroup.members.length === 0 ? (
                    <span className="text-[11.5px]" style={{ color: 'var(--text-muted)' }}>No members in this group yet.</span>
                  ) : (
                    activeGroup.members.map((m) => (
                      <span
                        key={`${m.member_type}:${m.member_name}`}
                        className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11.5px] border"
                        style={{ borderColor: 'var(--border)', backgroundColor: 'var(--bg-surface)' }}
                      >
                        <span className="text-[10px] uppercase" style={{ color: 'var(--text-muted)' }}>{m.member_type}</span>
                        <span>{m.member_name}</span>
                        {!store.connection.safePreviewMode && (
                          <button
                            type="button"
                            className="cursor-pointer hover:opacity-80"
                            title={`Remove ${m.member_name} from group (profile preserved)`}
                            onClick={async () => {
                              const res = await store.removePersonGroupMember(activeGroup.group_id, m.member_name, m.member_type);
                              onStatus(res.ok ? `Removed ${m.member_name} from ${activeGroup.name}` : res.error || 'Remove failed');
                            }}
                          >
                            <UserMinus size={11} />
                          </button>
                        )}
                      </span>
                    ))
                  )}
                </div>

                {!store.connection.safePreviewMode && (
                  <div className="flex flex-wrap items-center gap-2 pt-1">
                    <ThemedSelect
                      ariaLabel="Group member type"
                      value={memberAddType}
                      onChange={(v) => {
                        setMemberAddType(v as 'person' | 'album');
                        setMemberAddTarget('');
                      }}
                      options={[
                        { value: 'person', label: 'Person Profile' },
                        { value: 'album', label: 'Sub-Album' },
                      ]}
                    />
                    <ThemedSelect
                      ariaLabel="Select member to add"
                      value={memberAddTarget}
                      onChange={(v) => setMemberAddTarget(v)}
                      options={[
                        { value: '', label: memberAddType === 'person' ? 'Pick a person…' : 'Pick an album…' },
                        ...(memberAddType === 'person'
                          ? store.state.people.map((p) => ({ value: p.name, label: p.name }))
                          : store.state.albums.map((a) => ({ value: a.name, label: a.name }))),
                      ]}
                    />
                    <button
                      type="button"
                      className="ps-btn-primary !py-1 !text-[11.5px]"
                      disabled={!memberAddTarget}
                      onClick={async () => {
                        if (!memberAddTarget) return;
                        const res = await store.addPersonGroupMember(activeGroup.group_id, memberAddTarget, memberAddType);
                        if (res.ok) {
                          onStatus(`Added ${memberAddTarget} to group "${activeGroup.name}"`);
                          setMemberAddTarget('');
                        } else {
                          onStatus(res.error || 'Failed to add member');
                        }
                      }}
                    >
                      <Plus size={12} /> Add Member
                    </button>
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </div>

      {summaryLoading && !summaryRows ? (
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 gap-4">
          {Array.from({ length: 10 }).map((_, i) => (
            <div key={i} className="ps-tile h-56 opacity-60 animate-pulse" />
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 gap-4">
          {displayedPeople.map((person) => {
            const cropSrc =
              isNativeMode && person.coverCropUrl
                ? `${store.state.settings.controllerUrl}${person.coverCropUrl}`
                : null;
            const showFailed = failedCovers[person.name];
            return (
              <div
                key={person.personId}
                onClick={() => setActivePersonName(person.name)}
                className="ps-tile overflow-hidden cursor-pointer hover:border-[var(--accent)] transition-colors"
              >
                <div className="aspect-square bg-black/30 flex items-center justify-center relative overflow-hidden">
                  {cropSrc && !showFailed ? (
                    <img
                      src={cropSrc}
                      alt={person.name}
                      loading="lazy"
                      decoding="async"
                      onError={() => setFailedCovers((c) => ({ ...c, [person.name]: true }))}
                      className="w-full h-full object-cover"
                    />
                  ) : (
                    <div
                      className="w-16 h-16 rounded-full flex items-center justify-center font-bold text-lg"
                      style={{ backgroundColor: person.color, color: '#101923' }}
                    >
                      {person.name.slice(0, 2).toUpperCase()}
                    </div>
                  )}
                  {person.pendingCount > 0 && (
                    <span
                      className="absolute top-2 right-2 px-2 py-0.5 rounded-full text-[10.5px] font-bold"
                      style={{ backgroundColor: 'var(--warning)', color: '#171815' }}
                    >
                      {person.pendingCount.toLocaleString()} review
                    </span>
                  )}
                </div>
                <div className="p-3 space-y-1">
                  <div className="flex items-center justify-between gap-1">
                    <span className="font-bold text-[13.5px] flex items-center gap-2 min-w-0">
                      <span className="w-2.5 h-2.5 rounded-full shrink-0" style={{ backgroundColor: person.color }} />
                      <span className="truncate">{person.name}</span>
                    </span>
                    <span className="text-[11px] font-semibold shrink-0" style={{ color: 'var(--accent-ink)' }}>
                      {person.mediaCount.toLocaleString()}
                    </span>
                  </div>
                  <div className="text-[11px] flex items-center justify-between" style={{ color: 'var(--text-muted)' }}>
                    <span>
                      {person.photoCount}p · {person.videoCount}v
                    </span>
                    <span>{person.verifiedRefs} refs</span>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};

export const FoldersView: React.FC<SharedCallbacks> = ({
  store,
  activeMedia,
  thumbnailSize,
  timeScope,
  selectedPaths,
  onToggleSelect,
  onClearSelection,
  onOpenViewer,
  onOpenEditor,
  onOpenVideoToPicture,
}) => {
  const folders = useMemo(() => {
    const map = new Map<string, MediaItem[]>();
    for (const m of activeMedia) {
      const list = map.get(m.folder) || [];
      list.push(m);
      map.set(m.folder, list);
    }
    return Array.from(map.entries()).sort((a, b) => a[0].localeCompare(b[0]));
  }, [activeMedia]);

  const [selectedFolder, setSelectedFolder] = useState<string>(folders[0]?.[0] || '');

  useEffect(() => {
    if (folders.length === 0) {
      if (selectedFolder !== '') setSelectedFolder('');
      return;
    }
    if (!folders.some(([f]) => f === selectedFolder)) {
      setSelectedFolder(folders[0][0]);
    }
  }, [folders, selectedFolder]);

  const currentItems = folders.find(([f]) => f === selectedFolder)?.[1] || [];
  const folderVideoPaths = currentItems.filter((m) => m.kind === 'video').map((m) => m.path);

  return (
    <div className="flex h-full min-h-0">
      <div
        className="w-64 shrink-0 border-r p-3 overflow-y-auto space-y-1"
        style={{ borderColor: 'var(--border)', backgroundColor: 'var(--bg-surface)' }}
      >
        <div className="text-[11px] font-bold uppercase tracking-wider px-2 pb-1.5" style={{ color: 'var(--text-muted)' }}>
          Library Folders ({folders.length})
        </div>
        {folders.map(([folder, items]) => {
          const active = folder === selectedFolder;
          return (
            <button
              key={folder}
              onClick={() => setSelectedFolder(folder)}
              className="w-full flex items-center justify-between gap-2 px-2.5 py-2 rounded text-left cursor-pointer"
              style={{
                backgroundColor: active ? 'var(--bg-selected)' : 'transparent',
                color: active ? 'var(--accent-ink)' : 'var(--text-primary)',
              }}
            >
              <span className="flex items-center gap-2 truncate text-[12.5px]">
                <Folder size={15} />
                <span className="truncate">{folder}</span>
              </span>
              <span className="text-[11px] flex items-center gap-0.5" style={{ color: 'var(--text-muted)' }}>
                {items.length}
                <ChevronRight size={12} />
              </span>
            </button>
          );
        })}
      </div>
      <div className="flex-1 flex flex-col overflow-hidden">
        {onOpenVideoToPicture && folderVideoPaths.length > 0 && (
          <div
            className="px-4 py-2 border-b flex items-center justify-between text-xs"
            style={{ borderColor: 'var(--border)', backgroundColor: 'var(--bg-surface)' }}
          >
            <span style={{ color: 'var(--text-secondary)' }}>
              Folder <strong style={{ color: 'var(--text-primary)' }}>{selectedFolder}</strong> contains{' '}
              {folderVideoPaths.length} video(s)
            </span>
            <button
              className="ps-btn-primary !py-1"
              onClick={() => onOpenVideoToPicture(folderVideoPaths)}
            >
              Extract Pictures from Folder Videos ({folderVideoPaths.length})
            </button>
          </div>
        )}
        <div className="flex-1 overflow-y-auto">
          <GalleryGrid
            items={currentItems}
            thumbnailSize={thumbnailSize}
            timeScope={timeScope}
            layoutMode={store.state.settings.galleryLayout}
            sortKey={store.state.settings.gallerySort}
            showMetadataBadges={store.state.settings.showMetadataBadges}
            selectedPaths={selectedPaths}
            onToggleSelect={onToggleSelect}
            onClearSelection={onClearSelection}
            onOpenViewer={(item) => onOpenViewer(item, currentItems)}
            onOpenEditor={onOpenEditor}
            onOpenVideoToPicture={onOpenVideoToPicture}
            onToggleFav={store.toggleFav}
            onTrashItems={store.moveToTrash}
          />
        </div>
      </div>
    </div>
  );
};

export const TrashView: React.FC<{ store: PhotoStudioStore; onStatus: (msg: string) => void }> = ({
  store,
  onStatus,
}) => {
  const trashed = store.state.media.filter((m) => m.trashDate !== null);

  return (
    <div className="p-5 space-y-4 overflow-y-auto h-full">
      <div className="ps-card p-4 flex items-center justify-between">
        <div>
          <h2 className="text-[14.5px] font-bold m-0">Trash ({trashed.length})</h2>
          <p className="text-[12px] m-0 mt-0.5" style={{ color: 'var(--text-muted)' }}>
            Restore items back to your library or delete them permanently.
          </p>
        </div>
        {trashed.length > 0 && (
          <button
            className="ps-btn-danger"
            onClick={() => {
              store.deletePermanently(trashed.map((t) => t.path));
              onStatus(`Permanently emptied ${trashed.length} items from Trash`);
            }}
          >
            <Trash2 size={14} /> Empty Trash
          </button>
        )}
      </div>

      {trashed.length === 0 ? (
        <div className="ps-card p-10 text-center" style={{ color: 'var(--text-muted)' }}>
          Trash is empty.
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {trashed.map((item) => (
            <div key={item.path} className="ps-card overflow-hidden">
              <div className="aspect-[16/10] bg-black/30 overflow-hidden">
                <img src={item.src} alt={item.name} className="w-full h-full object-cover opacity-75" />
              </div>
              <div className="p-3 space-y-2">
                <div className="font-semibold text-[13px] truncate">{item.name}</div>
                <div className="text-[11.5px]" style={{ color: 'var(--text-muted)' }}>
                  Deleted: {item.trashDate?.replace('T', ' ')}
                </div>
                <div className="flex gap-2">
                  <button
                    className="ps-btn flex-1"
                    onClick={() => {
                      store.restoreFromTrash([item.path]);
                      onStatus(`Restored ${item.name}`);
                    }}
                  >
                    <RotateCcw size={13} /> Restore
                  </button>
                  <button
                    className="ps-btn-danger flex-1"
                    onClick={() => {
                      store.deletePermanently([item.path]);
                      onStatus(`Permanently deleted ${item.name}`);
                    }}
                  >
                    <Trash2 size={13} /> Delete
                  </button>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
