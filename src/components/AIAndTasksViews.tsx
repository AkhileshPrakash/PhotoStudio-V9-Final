import React, { useEffect, useMemo, useState } from 'react';
import {
  ScanFace,
  Check,
  X,
  SkipForward,
  Play,
  Pause,
  CheckCircle2,
  XCircle,
  LayoutGrid,
  Table as TableIcon,
  Sun,
  Cpu,
  ShieldCheck,
  ShieldOff,
  Smartphone,
  RefreshCw,
  GlobeLock,
  KeyRound,
  Plus,
  Lock,
  RotateCcw,
  CheckSquare,
  SlidersHorizontal,
  QrCode,
  Copy,
  Trash2,
} from 'lucide-react';
import { MobileSyncRule, PendingFaceReview, TaskStatus } from '../types';
import { PhotoStudioStore } from '../store/usePhotoStudioStore';
import { PhotoStudioApiClient } from '../api/photostudioClient';
import { ThemedSelect } from './ThemedSelect';
import { ScanConfigModal } from './ScanConfigModal';

const TASK_BADGE_COLORS: Record<TaskStatus, string> = {
  Running: '#3b82f6',
  Preparing: '#D4AF37',
  Paused: '#eab308',
  'Cooling Break': '#06b6d4',
  Queued: '#f59e0b',
  Scheduled: '#8b5cf6',
  Completed: '#22c55e',
  'Completed with Pending Review': '#10b981',
  'Awaiting Profile Verification': '#eab308',
  Interrupted: '#f43f5e',
  Failed: '#ef4444',
  Cancelled: '#64748b',
};

export const AIFaceView: React.FC<{ store: PhotoStudioStore; onStatus: (msg: string) => void }> = ({
  store,
  onStatus,
}) => {
  const [filterPerson, setFilterPerson] = useState<string>('ALL');
  const [confFilter, setConfFilter] = useState<'all' | 'high' | 'medium' | 'borderline'>('all');
  const [statusFilter, setStatusFilter] = useState<'pending_review' | 'skipped' | 'confirmed' | 'rejected' | 'all'>('pending_review');
  const [mediaKindFilter, setMediaKindFilter] = useState<'all' | 'photo' | 'video'>('all');
  const [sortBy, setSortBy] = useState<'conf_desc' | 'conf_asc' | 'recent'>('conf_desc');
  const [visibleLimit, setVisibleLimit] = useState<number>(36);
  const [selectedReviewIds, setSelectedReviewIds] = useState<Set<number>>(new Set());
  const [busyId, setBusyId] = useState<number | null>(null);
  const [bulkBusy, setBulkBusy] = useState(false);
  const [confirmBulkAll, setConfirmBulkAll] = useState<'confirmed' | 'rejected' | 'skipped' | null>(null);
  const [reloadTick, setReloadTick] = useState(0);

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

  const [serverPage, setServerPage] = useState<{
    loading: boolean;
    total: number;
    items: PendingFaceReview[];
    countsByPerson: Record<string, number>;
  }>({ loading: false, total: 0, items: [], countsByPerson: {} });
  const [offset, setOffset] = useState<number>(0);

  const confRange = useMemo(() => {
    if (confFilter === 'high') return { minConf: 0.85, maxConf: 1.0 };
    if (confFilter === 'medium') return { minConf: 0.7, maxConf: 0.85 };
    if (confFilter === 'borderline') return { minConf: 0.0, maxConf: 0.7 };
    return { minConf: 0.0, maxConf: 1.0 };
  }, [confFilter]);

  useEffect(() => {
    setOffset(0);
    setSelectedReviewIds(new Set());
  }, [filterPerson, confFilter, statusFilter, mediaKindFilter, sortBy]);

  useEffect(() => {
    if (!isNativeMode) return;
    const ac = new AbortController();
    setServerPage((prev) => ({ ...prev, loading: true }));
    apiClient
      .getPendingReviewsPage(
        {
          person: filterPerson === 'ALL' ? '' : filterPerson,
          status: statusFilter,
          mediaKind: mediaKindFilter,
          minConf: confRange.minConf,
          maxConf: confRange.maxConf,
          sort: sortBy,
          offset,
          limit: 48,
          includeCounts: offset === 0,
        },
        ac.signal
      )
      .then((res) => {
        if (ac.signal.aborted) return;
        const incoming = (res.items || []) as unknown as PendingFaceReview[];
        setServerPage((prev) => ({
          loading: false,
          total: Number(res.total || 0),
          items: offset === 0 ? incoming : [...prev.items, ...incoming],
          countsByPerson: res.countsByPerson || prev.countsByPerson,
        }));
      })
      .catch(() => {
        if (!ac.signal.aborted) setServerPage((prev) => ({ ...prev, loading: false }));
      });
    return () => ac.abort();
  }, [isNativeMode, filterPerson, statusFilter, mediaKindFilter, confRange, sortBy, offset, reloadTick, apiClient]);

  const mediaByPath = useMemo(() => new Map(store.state.media.map((m) => [m.path, m])), [store.state.media]);
  const allPendingFallback = useMemo(
    () =>
      store.state.pendingReviews.filter((r) => {
        if (statusFilter !== 'all' && r.matchStatus !== statusFilter) return false;
        if (mediaKindFilter !== 'all' && (r.mediaKind || 'photo') !== mediaKindFilter) return false;
        return r.confidence >= confRange.minConf && r.confidence <= confRange.maxConf;
      }),
    [store.state.pendingReviews, statusFilter, mediaKindFilter, confRange]
  );

  const pendingCounts = useMemo(() => {
    const map = new Map<string, number>();
    const serverCounts =
      Object.keys(serverPage.countsByPerson).length > 0
        ? serverPage.countsByPerson
        : store.connection.pendingReviewCountsByPerson;
    if (serverCounts && Object.keys(serverCounts).length > 0) {
      for (const [k, v] of Object.entries(serverCounts)) map.set(k, v);
      return map;
    }
    for (const r of allPendingFallback) {
      map.set(r.personName, (map.get(r.personName) || 0) + 1);
    }
    return map;
  }, [serverPage.countsByPerson, store.connection.pendingReviewCountsByPerson, allPendingFallback]);

  const totalPendingAllDb =
    store.connection.pendingReviewTotal ??
    (Object.values(serverPage.countsByPerson).reduce((a, b) => a + b, 0) || allPendingFallback.length);

  const fallbackFiltered = useMemo(() => {
    const list = allPendingFallback.filter((r) => filterPerson === 'ALL' || r.personName === filterPerson);
    if (sortBy === 'conf_asc') list.sort((a, b) => a.confidence - b.confidence);
    else list.sort((a, b) => b.confidence - a.confidence);
    return list;
  }, [allPendingFallback, filterPerson, sortBy]);

  const visiblePending = isNativeMode ? serverPage.items : fallbackFiltered.slice(0, visibleLimit);
  const totalForCurrentFilter = isNativeMode ? serverPage.total : fallbackFiltered.length;
  const isReadOnly = Boolean(store.connection.safePreviewMode);

  const handleSingleDecision = async (rev: PendingFaceReview, decision: 'confirmed' | 'rejected' | 'skipped') => {
    setBusyId(rev.id);
    const res = await store.resolvePendingReview(rev.id, decision, {
      personName: rev.personName,
      path: rev.path,
      faceIdx: rev.faceIdx,
    });
    setBusyId(null);
    if (!res.ok) {
      onStatus(res.error || 'Failed to save decision');
      return;
    }
    if (isNativeMode) {
      setServerPage((prev) => {
        const nextCounts = { ...prev.countsByPerson };
        if (statusFilter === 'pending_review' && rev.personName in nextCounts) {
          nextCounts[rev.personName] = Math.max(0, nextCounts[rev.personName] - 1);
        }
        return {
          ...prev,
          countsByPerson: nextCounts,
          total: statusFilter === 'all' ? prev.total : Math.max(0, prev.total - 1),
          items:
            statusFilter === 'all'
              ? prev.items.map((x) => (x.id === rev.id ? { ...x, matchStatus: decision } : x))
              : prev.items.filter((x) => x.id !== rev.id),
        };
      });
      setSelectedReviewIds((prev) => {
        if (!prev.has(rev.id)) return prev;
        const next = new Set(prev);
        next.delete(rev.id);
        return next;
      });
    }
    const label =
      decision === 'confirmed'
        ? `Confirmed ${rev.personName}`
        : decision === 'rejected'
        ? `Rejected ${rev.personName} match`
        : `Skipped ${rev.personName} match`;
    onStatus(label);
  };

  const handleBulkSelected = async (decision: 'confirmed' | 'rejected' | 'skipped') => {
    const picked = visiblePending.filter((r) => selectedReviewIds.has(r.id));
    if (picked.length === 0) return;
    setBulkBusy(true);
    const res = await store.bulkResolvePendingReviews(decision, {
      items: picked.map((r) => ({ reviewId: r.id, personName: r.personName, path: r.path, faceIdx: r.faceIdx })),
    });
    setBulkBusy(false);
    if (!res.ok) {
      onStatus(res.error || 'Bulk action failed');
      return;
    }
    setSelectedReviewIds(new Set());
    if (isNativeMode) setReloadTick((t) => t + 1);
    onStatus(`${decision === 'confirmed' ? 'Confirmed' : decision === 'rejected' ? 'Rejected' : 'Skipped'} ${res.affectedCount} face match(es)`);
  };

  const handleBulkFiltered = async (decision: 'confirmed' | 'rejected' | 'skipped') => {
    setConfirmBulkAll(null);
    setBulkBusy(true);
    const res = await store.bulkResolvePendingReviews(decision, {
      filterScope: {
        person: filterPerson === 'ALL' ? '' : filterPerson,
        status: statusFilter,
        media_kind: mediaKindFilter,
        min_conf: confRange.minConf,
        max_conf: confRange.maxConf,
      },
      limit: 5000,
    });
    setBulkBusy(false);
    if (!res.ok) {
      onStatus(res.error || 'Bulk filtered action failed');
      return;
    }
    setSelectedReviewIds(new Set());
    if (isNativeMode) setReloadTick((t) => t + 1);
    onStatus(`Updated ${res.affectedCount} matching review item(s) to ${decision}`);
  };

  const personOptions = useMemo(
    () => [
      { value: 'ALL', label: `All People (${totalPendingAllDb.toLocaleString()})` },
      ...store.state.people.map((p) => ({
        value: p.name,
        label: `${p.name} (${(pendingCounts.get(p.name) || 0).toLocaleString()})`,
      })),
    ],
    [store.state.people, pendingCounts, totalPendingAllDb]
  );

  return (
    <div className="p-5 space-y-4 overflow-y-auto h-full">
      <div className="ps-card p-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-[15px] font-bold m-0 flex items-center gap-2">
            <ScanFace size={18} style={{ color: 'var(--accent-ink)' }} />
            AI Face — Pending Review Queue ({totalPendingAllDb.toLocaleString()} pending in DB)
            {isReadOnly && (
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10.5px] font-semibold" style={{ backgroundColor: 'var(--bg-selected)', color: 'var(--accent-ink)' }}>
                <Lock size={10} /> Mode A Read-Only
              </span>
            )}
          </h2>
          <p className="text-[12px] m-0 mt-1" style={{ color: 'var(--text-muted)' }}>
            Indexed YuNet + SFace face-crop queue · New auto-assign threshold ≥ {Math.round(store.state.settings.autoAssignThreshold * 100)}%; historical, multi-face, or competing-candidate matches await explicit manual confirmation.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <ThemedSelect
            ariaLabel="Filter pending reviews by person"
            value={filterPerson}
            onChange={setFilterPerson}
            options={personOptions}
          />
          <ThemedSelect
            ariaLabel="Filter by confidence band"
            value={confFilter}
            onChange={(v) => setConfFilter(v as typeof confFilter)}
            options={[
              { value: 'all', label: 'Confidence: All' },
              { value: 'high', label: 'High (≥85%)' },
              { value: 'medium', label: 'Medium (70–84%)' },
              { value: 'borderline', label: 'Borderline (<70%)' },
            ]}
          />
          <ThemedSelect
            ariaLabel="Filter by media type"
            value={mediaKindFilter}
            onChange={(v) => setMediaKindFilter(v as typeof mediaKindFilter)}
            options={[
              { value: 'all', label: 'Media: All' },
              { value: 'photo', label: 'Photos Only' },
              { value: 'video', label: 'Videos Only' },
            ]}
          />
          <ThemedSelect
            ariaLabel="Filter by review status"
            value={statusFilter}
            onChange={(v) => setStatusFilter(v as typeof statusFilter)}
            options={[
              { value: 'pending_review', label: 'Status: Pending' },
              { value: 'skipped', label: 'Status: Skipped' },
              { value: 'confirmed', label: 'Status: Confirmed' },
              { value: 'rejected', label: 'Status: Rejected' },
              { value: 'all', label: 'Status: All' },
            ]}
          />
          <ThemedSelect
            ariaLabel="Sort pending reviews"
            value={sortBy}
            onChange={(v) => setSortBy(v as typeof sortBy)}
            options={[
              { value: 'conf_desc', label: 'Sort: Highest Confidence' },
              { value: 'conf_asc', label: 'Sort: Lowest Confidence' },
              { value: 'recent', label: 'Sort: Most Recent' },
            ]}
          />
        </div>
      </div>

      {/* Selection & Undo Bar */}
      <div className="ps-card px-4 py-2.5 flex flex-wrap items-center justify-between gap-2 text-[12px]">
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            className="ps-btn !py-1 !text-[11.5px]"
            disabled={visiblePending.length === 0}
            onClick={() => setSelectedReviewIds(new Set(visiblePending.map((r) => r.id)))}
          >
            <CheckSquare size={13} /> Select Page ({visiblePending.length})
          </button>
          {selectedReviewIds.size > 0 && (
            <button
              type="button"
              className="ps-btn !py-1 !text-[11.5px]"
              onClick={() => setSelectedReviewIds(new Set())}
            >
              Clear ({selectedReviewIds.size})
            </button>
          )}
          {selectedReviewIds.size > 0 && (
            <>
              <button
                type="button"
                className="ps-btn-primary !py-1 !text-[11.5px]"
                disabled={isReadOnly || bulkBusy}
                title={isReadOnly ? 'Requires Mode B: Isolated Functional Test Mode' : 'Confirm selected face matches'}
                onClick={() => void handleBulkSelected('confirmed')}
              >
                <Check size={13} /> Confirm ({selectedReviewIds.size})
              </button>
              <button
                type="button"
                className="ps-btn-danger !py-1 !text-[11.5px]"
                disabled={isReadOnly || bulkBusy}
                title={isReadOnly ? 'Requires Mode B: Isolated Functional Test Mode' : 'Reject selected face matches'}
                onClick={() => void handleBulkSelected('rejected')}
              >
                <X size={13} /> Reject ({selectedReviewIds.size})
              </button>
              <button
                type="button"
                className="ps-btn !py-1 !text-[11.5px]"
                disabled={isReadOnly || bulkBusy}
                onClick={() => void handleBulkSelected('skipped')}
              >
                <SkipForward size={13} /> Skip ({selectedReviewIds.size})
              </button>
            </>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {store.lastReviewAuditId && (
            <button
              type="button"
              className="ps-btn !py-1 !text-[11.5px]"
              style={{ borderColor: 'var(--accent)' }}
              onClick={async () => {
                const res = await store.undoReviewAudit();
                if (res.ok) {
                  setReloadTick((t) => t + 1);
                  onStatus(`Undid last review action (restored ${res.restoredCount} item(s))`);
                } else {
                  onStatus(res.error || 'Undo failed');
                }
              }}
            >
              <RotateCcw size={13} /> Undo Last Decision
            </button>
          )}
          {totalForCurrentFilter > 0 && statusFilter === 'pending_review' && (
            <>
              <button
                type="button"
                className="ps-btn !py-1 !text-[11.5px]"
                disabled={isReadOnly || bulkBusy}
                title={isReadOnly ? 'Requires Mode B: Isolated Functional Test Mode' : 'Confirm all filtered pending reviews'}
                onClick={() => {
                  if (totalForCurrentFilter > 25) setConfirmBulkAll('confirmed');
                  else void handleBulkFiltered('confirmed');
                }}
              >
                Confirm All Matching ({totalForCurrentFilter.toLocaleString()})
              </button>
              <button
                type="button"
                className="ps-btn-danger !py-1 !text-[11.5px]"
                disabled={isReadOnly || bulkBusy}
                title={isReadOnly ? 'Requires Mode B: Isolated Functional Test Mode' : 'Reject all filtered pending reviews'}
                onClick={() => {
                  if (totalForCurrentFilter > 25) setConfirmBulkAll('rejected');
                  else void handleBulkFiltered('rejected');
                }}
              >
                Reject All Matching ({totalForCurrentFilter.toLocaleString()})
              </button>
            </>
          )}
        </div>
      </div>

      {confirmBulkAll && (
        <div
          className="ps-card p-3.5 border flex flex-wrap items-center justify-between gap-3 text-[12.5px]"
          style={{ borderColor: 'var(--warning)', backgroundColor: 'rgba(245, 184, 65, 0.12)' }}
        >
          <span>
            Confirm bulk <strong>{confirmBulkAll}</strong> across{' '}
            <strong>{totalForCurrentFilter.toLocaleString()}</strong> filtered review rows? Original files are never altered and you can Undo immediately.
          </span>
          <div className="flex gap-2">
            <button type="button" className="ps-btn !py-1" onClick={() => setConfirmBulkAll(null)}>
              Cancel
            </button>
            <button
              type="button"
              className={confirmBulkAll === 'rejected' ? 'ps-btn-danger !py-1' : 'ps-btn-primary !py-1'}
              onClick={() => void handleBulkFiltered(confirmBulkAll)}
            >
              Yes, Apply to {totalForCurrentFilter.toLocaleString()} Items
            </button>
          </div>
        </div>
      )}

      {visiblePending.length === 0 ? (
        <div className="ps-tile p-10 text-center space-y-2">
          <CheckCircle2 size={32} className="mx-auto" style={{ color: 'var(--success)' }} />
          <div className="font-semibold text-[14px]">
            {serverPage.loading ? 'Loading face review queue…' : 'No face matches match the current filter'}
          </div>
          <p className="text-[12px] m-0" style={{ color: 'var(--text-muted)' }}>
            Select another person, confidence band, or status, or queue a new Person Scan in Task Manager.
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 xl:grid-cols-4 gap-3.5">
            {visiblePending.map((rev) => {
              const media = mediaByPath.get(rev.path);
              const imgSrc =
                isNativeMode && rev.cropUrl
                  ? `${store.state.settings.controllerUrl}${rev.cropUrl}`
                  : media?.src || '';
              const isSelected = selectedReviewIds.has(rev.id);
              const isRowBusy = busyId === rev.id || bulkBusy;
              return (
                <div
                  key={rev.id}
                  className="ps-tile overflow-hidden flex flex-col"
                  style={isSelected ? { borderColor: 'var(--accent)', boxShadow: '0 0 0 1px var(--accent)' } : undefined}
                >
                  <div className="relative aspect-square bg-black/40 overflow-hidden">
                    {imgSrc && (
                      <img
                        src={imgSrc}
                        alt={`${rev.personName} crop`}
                        loading="lazy"
                        decoding="async"
                        className="w-full h-full object-cover"
                      />
                    )}
                    <label
                      className="absolute top-2 left-2 px-2 py-0.5 rounded-full text-[11px] font-bold flex items-center gap-1.5 cursor-pointer"
                      style={{ backgroundColor: 'rgba(16,25,35,0.88)', color: '#F0F4F8' }}
                    >
                      <input
                        type="checkbox"
                        checked={isSelected}
                        onChange={(e) => {
                          setSelectedReviewIds((prev) => {
                            const next = new Set(prev);
                            if (e.target.checked) next.add(rev.id);
                            else next.delete(rev.id);
                            return next;
                          });
                        }}
                      />
                      <span>
                        {rev.personName} · {Math.round(rev.confidence * 100)}%
                      </span>
                    </label>
                    <span
                      className="absolute top-2 right-2 px-2 py-0.5 rounded-full text-[10.5px] font-semibold"
                      style={{
                        backgroundColor: rev.qualityStatus === 'ok' ? 'var(--success)' : 'var(--warning)',
                        color: '#171815',
                      }}
                    >
                      {rev.orientation || 'front'} · {rev.mediaKind || 'photo'}
                    </span>
                    {rev.faceIdx !== undefined && rev.faceIdx > 0 && (
                      <span
                        className="absolute bottom-2 right-2 px-1.5 py-0.5 rounded text-[10px] font-mono"
                        style={{ backgroundColor: 'rgba(16,25,35,0.86)', color: '#F0F4F8' }}
                      >
                        Face #{rev.faceIdx + 1}
                      </span>
                    )}
                  </div>
                  <div className="p-3 space-y-2">
                    <div className="text-[12px] font-medium truncate" title={rev.path}>
                      {media?.name || rev.path.split('/').pop()}
                    </div>
                    <div className="grid grid-cols-3 gap-1.5">
                      <button
                        type="button"
                        className="ps-btn-primary !py-1.5 !text-[11.5px]"
                        disabled={isReadOnly || isRowBusy}
                        title={isReadOnly ? 'Requires Mode B: Isolated Functional Test Mode' : 'Confirm face identity'}
                        onClick={() => void handleSingleDecision(rev, 'confirmed')}
                      >
                        <Check size={13} /> Confirm
                      </button>
                      <button
                        type="button"
                        className="ps-btn-danger !py-1.5 !text-[11.5px]"
                        disabled={isReadOnly || isRowBusy}
                        title={isReadOnly ? 'Requires Mode B: Isolated Functional Test Mode' : 'Reject face match'}
                        onClick={() => void handleSingleDecision(rev, 'rejected')}
                      >
                        <X size={13} /> Reject
                      </button>
                      <button
                        type="button"
                        className="ps-btn !py-1.5 !text-[11.5px]"
                        disabled={isReadOnly || isRowBusy}
                        title={isReadOnly ? 'Requires Mode B: Isolated Functional Test Mode' : 'Skip for later review'}
                        onClick={() => void handleSingleDecision(rev, 'skipped')}
                      >
                        <SkipForward size={13} /> Skip
                      </button>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
          {visiblePending.length < totalForCurrentFilter && (
            <div className="flex justify-center pb-4">
              <button
                type="button"
                className="ps-btn-primary"
                disabled={serverPage.loading}
                onClick={() => {
                  if (isNativeMode) setOffset((o) => o + 48);
                  else setVisibleLimit((v) => v + 36);
                }}
              >
                {serverPage.loading
                  ? 'Loading more face crops…'
                  : `Load More Reviews (${visiblePending.length.toLocaleString()} / ${totalForCurrentFilter.toLocaleString()} matching)`}
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
};

export const TaskManagerView: React.FC<{
  store: PhotoStudioStore;
  onStatus: (msg: string) => void;
  onOpenReview: () => void;
  onOpenVideoToPicture?: () => void;
}> = ({ store, onStatus, onOpenReview, onOpenVideoToPicture }) => {
  const [viewMode, setViewMode] = useState<'cards' | 'table' | 'morning'>('cards');
  const [scanPerson, setScanPerson] = useState(store.state.people[0]?.name || '');
  const [scanModalOpen, setScanModalOpen] = useState(false);
  const isNativeMode = store.state.settings.runtimeMode === 'native' && store.connection.status === 'connected';
  const isReadOnly = Boolean(store.connection.safePreviewMode);

  useEffect(() => {
    if (!store.state.people.some((p) => p.name === scanPerson)) {
      setScanPerson(store.state.people[0]?.name || '');
    }
  }, [store.state.people, scanPerson]);

  const hasActiveTasks = useMemo(
    () =>
      store.state.tasks.some((t) =>
        ['Queued', 'Scheduled', 'Running', 'Preparing', 'Cooling Break', 'Paused'].includes(t.status)
      ),
    [store.state.tasks]
  );

  useEffect(() => {
    if (!isNativeMode || !hasActiveTasks) return;
    const timer = window.setInterval(() => {
      void store.refreshTasks();
    }, 1000);
    return () => window.clearInterval(timer);
  }, [isNativeMode, hasActiveTasks, store.refreshTasks]);

  const personOptions = useMemo(
    () =>
      store.state.people.map((p) => ({
        value: p.name,
        label: `${p.name} (v${p.refVersion})`,
      })),
    [store.state.people]
  );

  return (
    <div className="p-5 space-y-4 overflow-y-auto h-full">
      <div className="ps-card p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <ThemedSelect
            ariaLabel="Select person for quick scan"
            value={scanPerson}
            onChange={setScanPerson}
            options={personOptions}
          />
          <button
            type="button"
            className="ps-btn-primary"
            disabled={!scanPerson || isReadOnly}
            title={isReadOnly ? 'Requires Mode B: Isolated Functional Test Mode' : `Queue scan for ${scanPerson}`}
            onClick={async () => {
              const res = await store.enqueuePersonScan(scanPerson, 5, { scanMode: 'new' });
              if (res.ok) {
                onStatus(
                  res.deduplicated
                    ? `Attached to active scan task ${res.taskId} for ${scanPerson}`
                    : `Queued person scan (${res.taskId}) for ${scanPerson}`
                );
              } else {
                onStatus(res.error || 'Failed to queue person scan');
              }
            }}
          >
            <Plus size={14} /> New Person Scan
          </button>
          <button
            type="button"
            className="ps-btn"
            onClick={() => setScanModalOpen(true)}
          >
            <SlidersHorizontal size={14} /> Scoped Scan…
          </button>
          {isNativeMode && (
            <button
              type="button"
              className="ps-btn"
              onClick={() => void store.refreshTasks()}
              title="Refresh task queue status"
            >
              <RefreshCw size={13} /> Refresh
            </button>
          )}
          {onOpenVideoToPicture && (
            <button
              type="button"
              className="ps-btn"
              onClick={onOpenVideoToPicture}
            >
              <Play size={13} /> Video to Picture Jobs
            </button>
          )}
        </div>

        <div className="flex items-center gap-1.5">
          <button
            className={viewMode === 'cards' ? 'ps-btn-primary' : 'ps-btn'}
            onClick={() => setViewMode('cards')}
          >
            <LayoutGrid size={14} /> Cards
          </button>
          <button
            className={viewMode === 'table' ? 'ps-btn-primary' : 'ps-btn'}
            onClick={() => setViewMode('table')}
          >
            <TableIcon size={14} /> Table
          </button>
          <button
            className={viewMode === 'morning' ? 'ps-btn-primary' : 'ps-btn'}
            onClick={() => setViewMode('morning')}
          >
            <Sun size={14} /> Morning Review Centre
          </button>
        </div>
      </div>

      {viewMode === 'morning' ? (
        <div className="ps-card overflow-x-auto">
          <div className="p-4 border-b flex items-center justify-between" style={{ borderColor: 'var(--border)' }}>
            <div>
              <h3 className="text-[14.5px] font-bold m-0">Consolidated Morning Review Centre</h3>
              <p className="text-[12px] m-0 mt-0.5" style={{ color: 'var(--text-muted)' }}>
                Summary across all people profiles after overnight local or distributed scans.
              </p>
            </div>
            <button className="ps-btn-primary" onClick={onOpenReview}>
              Open Pending Review Queue
            </button>
          </div>
          <table className="w-full text-left border-collapse text-[12.5px]">
            <thead>
              <tr style={{ backgroundColor: 'var(--bg-elevated)', color: 'var(--secondary)' }}>
                <th className="p-3 border-b" style={{ borderColor: 'var(--border)' }}>Person</th>
                <th className="p-3 border-b" style={{ borderColor: 'var(--border)' }}>Last Scan</th>
                <th className="p-3 border-b" style={{ borderColor: 'var(--border)' }}>Assigned</th>
                <th className="p-3 border-b" style={{ borderColor: 'var(--border)' }}>Pending (70-89%)</th>
                <th className="p-3 border-b" style={{ borderColor: 'var(--border)' }}>Rejected</th>
                <th className="p-3 border-b" style={{ borderColor: 'var(--border)' }}>Verified Refs</th>
              </tr>
            </thead>
            <tbody>
              {store.state.people.map((p) => {
                const pendingCount =
                  store.connection.pendingReviewCountsByPerson?.[p.name] ??
                  store.state.pendingReviews.filter(
                    (r) => r.personName === p.name && r.matchStatus === 'pending_review'
                  ).length;
                return (
                  <tr key={p.personId} className="border-b" style={{ borderColor: 'var(--border)' }}>
                    <td className="p-3 font-semibold">{p.name}</td>
                    <td className="p-3" style={{ color: 'var(--text-muted)' }}>
                      {p.lastScanAt ? p.lastScanAt.replace('T', ' ') : '—'}
                    </td>
                    <td className="p-3">{p.mediaCount ?? p.mediaPaths.length}</td>
                    <td className="p-3 font-semibold" style={{ color: pendingCount > 0 ? 'var(--warning)' : 'var(--text-muted)' }}>
                      {pendingCount}
                    </td>
                    <td className="p-3">{p.rejectedPaths.length}</td>
                    <td className="p-3">{p.verifiedRefs}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : viewMode === 'cards' ? (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {store.state.tasks.map((task) => {
            const pct = task.totalWork > 0 ? Math.round((task.completedWork / task.totalWork) * 100) : 0;
            const badge = TASK_BADGE_COLORS[task.status] || '#64748b';
            return (
              <div key={task.taskId} className="ps-card p-4 space-y-3">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="font-bold text-[14px]">
                      {task.personName} · <span style={{ color: 'var(--text-muted)' }}>{task.taskId}</span>
                    </div>
                    <div className="text-[11.5px] mt-0.5" style={{ color: 'var(--text-muted)' }}>
                      {task.executionDevice} · {task.modelVersion}
                    </div>
                  </div>
                  <span
                    className="px-2 py-0.5 rounded text-[11px] font-bold text-white shrink-0"
                    style={{ backgroundColor: badge }}
                  >
                    {task.status}
                  </span>
                </div>

                <div>
                  <div className="flex justify-between text-[11.5px] mb-1">
                    <span>
                      Progress ({task.completedWork} / {task.totalWork} files)
                      {task.speedFps ? ` · ${task.speedFps} files/s` : ''}
                      {task.etaSec ? ` · ETA ${Math.round(task.etaSec)}s` : ''}
                    </span>
                    <span className="font-semibold" style={{ color: 'var(--accent-ink)' }}>{pct}%</span>
                  </div>
                  <div className="w-full h-2 rounded overflow-hidden" style={{ backgroundColor: 'var(--bg-input)' }}>
                    <div
                      className="h-full transition-all"
                      style={{ width: `${pct}%`, backgroundColor: 'var(--accent)' }}
                    />
                  </div>
                  {(task.currentFile || task.errorInfo) && (
                    <div className="text-[11px] mt-1 truncate" style={{ color: task.errorInfo ? 'var(--error)' : 'var(--text-muted)' }}>
                      {task.errorInfo ? task.errorInfo : `Current: ${task.currentFile}`}
                    </div>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-2 pt-1">
                  {(task.status === 'Failed' || task.status === 'Interrupted' || task.status === 'Cancelled' || task.status === 'Awaiting Profile Verification') && (
                    <button
                      type="button"
                      className="ps-btn-primary !py-1"
                      disabled={isReadOnly}
                      onClick={async () => {
                        const res = await store.updateTaskStatus(task.taskId, 'Queued');
                        onStatus(res.ok ? `Re-queued task ${task.taskId}` : res.error || 'Retry failed');
                      }}
                    >
                      <RefreshCw size={13} /> Retry
                    </button>
                  )}
                  {!isNativeMode &&
                    task.status !== 'Completed' &&
                    task.status !== 'Cancelled' &&
                    task.status !== 'Failed' &&
                    task.status !== 'Interrupted' && (
                    <button
                      type="button"
                      className="ps-btn-primary !py-1"
                      onClick={() => {
                        store.runTaskStep(task.taskId);
                        onStatus(`Advanced task ${task.taskId}`);
                      }}
                    >
                      <Play size={13} /> Step / Run
                    </button>
                  )}
                  {task.status === 'Running' && (
                    <button
                      type="button"
                      className="ps-btn !py-1"
                      disabled={isReadOnly}
                      onClick={async () => {
                        const res = await store.updateTaskStatus(task.taskId, 'Paused');
                        onStatus(res.ok ? `Paused task ${task.taskId}` : res.error || 'Pause failed');
                      }}
                    >
                      <Pause size={13} /> Pause
                    </button>
                  )}
                  {task.status === 'Paused' && (
                    <button
                      type="button"
                      className="ps-btn-primary !py-1"
                      disabled={isReadOnly}
                      onClick={async () => {
                        const res = await store.updateTaskStatus(task.taskId, 'Running');
                        onStatus(res.ok ? `Resumed task ${task.taskId}` : res.error || 'Resume failed');
                      }}
                    >
                      <Play size={13} /> Resume
                    </button>
                  )}
                  {['Queued', 'Scheduled', 'Running', 'Preparing', 'Paused', 'Cooling Break'].includes(task.status) && (
                    <button
                      type="button"
                      className="ps-btn-danger !py-1"
                      disabled={isReadOnly}
                      onClick={async () => {
                        const res = await store.updateTaskStatus(task.taskId, 'Cancelled');
                        onStatus(res.ok ? `Cancelled task ${task.taskId}` : res.error || 'Cancel failed');
                      }}
                    >
                      <XCircle size={13} /> Cancel
                    </button>
                  )}
                  {task.pendingReviewCount > 0 && (
                    <button type="button" className="ps-btn !py-1 ml-auto" onClick={onOpenReview}>
                      Review ({task.pendingReviewCount})
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      ) : (
        <div className="ps-card overflow-x-auto">
          <table className="w-full text-left border-collapse text-[12.5px]">
            <thead>
              <tr style={{ backgroundColor: 'var(--bg-elevated)', color: 'var(--secondary)' }}>
                <th className="p-3 border-b" style={{ borderColor: 'var(--border)' }}>Task ID</th>
                <th className="p-3 border-b" style={{ borderColor: 'var(--border)' }}>Person</th>
                <th className="p-3 border-b" style={{ borderColor: 'var(--border)' }}>Device</th>
                <th className="p-3 border-b" style={{ borderColor: 'var(--border)' }}>Status</th>
                <th className="p-3 border-b" style={{ borderColor: 'var(--border)' }}>Progress</th>
                <th className="p-3 border-b" style={{ borderColor: 'var(--border)' }}>Priority</th>
              </tr>
            </thead>
            <tbody>
              {store.state.tasks.map((task) => (
                <tr key={task.taskId} className="border-b" style={{ borderColor: 'var(--border)' }}>
                  <td className="p-3 font-mono">{task.taskId}</td>
                  <td className="p-3 font-semibold">{task.personName}</td>
                  <td className="p-3">{task.executionDevice}</td>
                  <td className="p-3">
                    <span
                      className="px-2 py-0.5 rounded text-[11px] font-bold text-white"
                      style={{ backgroundColor: TASK_BADGE_COLORS[task.status] }}
                    >
                      {task.status}
                    </span>
                  </td>
                  <td className="p-3">{task.completedWork} / {task.totalWork}</td>
                  <td className="p-3">P{task.priority}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <ScanConfigModal
        open={scanModalOpen}
        store={store}
        initialPerson={scanPerson}
        onClose={() => setScanModalOpen(false)}
        onQueued={onStatus}
      />
    </div>
  );
};

export const ConnectedDevicesView: React.FC<{ store: PhotoStudioStore; onStatus: (msg: string) => void }> = ({
  store,
  onStatus,
}) => {
  return (
    <div className="p-5 space-y-4 overflow-y-auto h-full">
      <div className="ps-card p-4">
        <h2 className="text-[15px] font-bold m-0 flex items-center gap-2">
          <Cpu size={18} style={{ color: 'var(--accent-ink)' }} />
          Distributed Worker Fleet (Ed25519 Signed Packages & Atomic Job Leasing)
        </h2>
        <p className="text-[12px] m-0 mt-1" style={{ color: 'var(--text-muted)' }}>
          Manage desktop Windows/Linux worker nodes connected to the PhotoStudio Controller.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {store.state.workers.map((w) => (
          <div key={w.deviceId} className="ps-card p-4 space-y-3">
            <div className="flex items-start justify-between gap-2">
              <div>
                <div className="font-bold text-[14px]">{w.name}</div>
                <div className="text-[12px]" style={{ color: 'var(--text-muted)' }}>
                  {w.platform} · {w.cpuModel} · {w.threads} threads
                </div>
              </div>
              <span
                className="px-2 py-0.5 rounded text-[11px] font-bold uppercase"
                style={{
                  backgroundColor:
                    w.status === 'online'
                      ? 'var(--success)'
                      : w.status === 'pending_approval'
                      ? 'var(--warning)'
                      : 'var(--bg-elevated)',
                  color: w.status === 'offline' ? 'var(--text-muted)' : '#171815',
                }}
              >
                {w.status.replace('_', ' ')}
              </span>
            </div>

            <div className="text-[11.5px] font-mono" style={{ color: 'var(--text-secondary)' }}>
              Ed25519: {w.ed25519Fingerprint} · Jobs completed: {w.jobsCompleted}
            </div>

            <div className="flex gap-2">
              {!w.approved ? (
                <button
                  className="ps-btn-primary"
                  onClick={async () => {
                    const res = await store.approveWorker(w.deviceId, true);
                    onStatus(res.ok ? `Approved worker ${w.name}` : res.error || `Failed to approve ${w.name}`);
                  }}
                >
                  <ShieldCheck size={14} /> Approve Worker
                </button>
              ) : w.deviceId === 'wrk-local' || w.deviceId === 'wrk-ubuntu-main' ? (
                <span className="text-[11.5px] font-medium" style={{ color: 'var(--success)' }}>
                  Primary Local Controller (Protected)
                </span>
              ) : (
                <button
                  className="ps-btn-danger"
                  onClick={async () => {
                    const res = await store.approveWorker(w.deviceId, false);
                    onStatus(res.ok ? `Revoked worker ${w.name}` : res.error || `Failed to revoke ${w.name}`);
                  }}
                >
                  <ShieldOff size={14} /> Revoke Access
                </button>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};

interface PairPayloadInfo {
  code: string;
  host: string;
  lanIps: string[];
  tailscaleIp: string;
  port: number;
  udpDiscoveryPort: number;
  certSha256: string;
  certSha256Prefix: string;
  expiresAt: string;
  qrSvg: string;
  qrJson: string;
}

export const MobileDevicesView: React.FC<{ store: PhotoStudioStore; onStatus: (msg: string) => void }> = ({
  store,
  onStatus,
}) => {
  const [pairingCode, setPairingCode] = useState('Generate Code');
  const [pairInfo, setPairInfo] = useState<PairPayloadInfo | null>(null);
  const [selectedHost, setSelectedHost] = useState('');
  const [syncRulesByDevice, setSyncRulesByDevice] = useState<Record<string, MobileSyncRule[]>>({});
  const [ruleDeviceId, setRuleDeviceId] = useState<string>('');
  const [newPhoneFolder, setNewPhoneFolder] = useState('DCIM/Camera');
  const [newPcFolder, setNewPcFolder] = useState('Mobile_Camera_Backup');
  const [newSyncMode, setNewSyncMode] = useState<'phone_to_pc' | 'pc_to_phone' | 'two_way_additive'>('phone_to_pc');

  useEffect(() => {
    if (!ruleDeviceId && store.state.mobileDevices.length > 0) {
      setRuleDeviceId(store.state.mobileDevices[0].deviceId);
    }
  }, [ruleDeviceId, store.state.mobileDevices]);

  const loadRulesForDevice = async (deviceId: string) => {
    if (!deviceId) return;
    if (store.state.settings.runtimeMode === 'native' && store.connection.status === 'connected') {
      try {
        const client = new PhotoStudioApiClient({
          baseUrl: store.state.settings.controllerUrl,
          deviceId: store.credentials.deviceId,
          authToken: store.credentials.authToken,
        });
        const res = await client.manageMobileSync({ action: 'list_rules', deviceId });
        const list = Array.isArray(res.rules) ? (res.rules as MobileSyncRule[]) : [];
        setSyncRulesByDevice((prev) => ({ ...prev, [deviceId]: list }));
      } catch (err) {
        onStatus(err instanceof Error ? err.message : 'Failed to load sync rules');
      }
    }
  };

  useEffect(() => {
    if (ruleDeviceId && store.state.settings.runtimeMode === 'native' && store.connection.status === 'connected') {
      void loadRulesForDevice(ruleDeviceId);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ruleDeviceId, store.connection.status]);

  const requestPairingBundle = async (hostOverride?: string) => {
    if (store.state.settings.runtimeMode === 'native' && store.connection.status === 'connected') {
      try {
        const client = new PhotoStudioApiClient({
          baseUrl: store.state.settings.controllerUrl,
          deviceId: store.credentials.deviceId,
          authToken: store.credentials.authToken,
        });
        const res = await client.manageMobileDevice({
          action: 'pair_code',
          host: hostOverride || undefined,
        });
        const code = String(res.code || res.pairing_code || '');
        if (code) {
          setPairingCode(code);
          const lanList = Array.isArray(res.lan_ips) ? (res.lan_ips as string[]) : [];
          const h = String(res.host || lanList[0] || '');
          setSelectedHost(h);
          setPairInfo({
            code,
            host: h,
            lanIps: lanList,
            tailscaleIp: String(res.tailscale_ip || ''),
            port: Number(res.port || 8767),
            udpDiscoveryPort: Number(res.udp_discovery_port || 8766),
            certSha256: String(res.cert_sha256 || ''),
            certSha256Prefix: String(res.cert_sha256_prefix || ''),
            expiresAt: String(res.expires_at || ''),
            qrSvg: String(res.qr_svg || ''),
            qrJson: String(res.qr_json || ''),
          });
          onStatus(`Generated single-use Android QR & pairing code (${code})`);
          return;
        }
      } catch (err) {
        onStatus(err instanceof Error ? err.message : 'Failed to generate pairing code');
        return;
      }
    }
    const code = `PS9-${Math.floor(1000 + Math.random() * 9000)}-${Math.random()
      .toString(36)
      .slice(2, 6)
      .toUpperCase()}`;
    setPairingCode(code);
    onStatus('Generated preview pairing code (connect native controller for live QR & cert pin)');
  };

  useEffect(() => {
    if (store.state.settings.runtimeMode === 'native' && store.connection.status === 'connected' && !pairInfo) {
      void requestPairingBundle();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [store.connection.status]);

  const copyText = async (label: string, text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      onStatus(`Copied ${label} to clipboard`);
    } catch {
      onStatus(`${label}: ${text}`);
    }
  };

  return (
    <div className="p-5 space-y-4 overflow-y-auto h-full">
      <div className="ps-card p-4 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-[15px] font-bold m-0 flex items-center gap-2">
              <Smartphone size={18} style={{ color: 'var(--accent-ink)' }} />
              Android Devices &amp; Pairing (`/api/mobile/v1/`)
            </h2>
            <p className="text-[12px] m-0 mt-1" style={{ color: 'var(--text-muted)' }}>
              Pair Samsung Galaxy M51 / S23 FE over pinned HTTPS LAN or private Tailscale (UDP discovery on port {pairInfo?.udpDiscoveryPort ?? 8766}).
            </p>
          </div>

          <div className="flex items-center gap-2">
            <code
              className="px-3 py-1.5 rounded font-mono text-[13px] font-bold border"
              style={{ backgroundColor: 'var(--bg-input)', borderColor: 'var(--accent)', color: 'var(--accent-ink)' }}
            >
              {pairingCode}
            </code>
            <button className="ps-btn-primary" onClick={() => void requestPairingBundle(selectedHost)}>
              <QrCode size={14} /> Generate QR &amp; Code
            </button>
          </div>
        </div>

        {pairInfo && (
          <div
            className="grid grid-cols-1 lg:grid-cols-[196px_1fr] gap-4 p-3 rounded-2xl border"
            style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border)' }}
          >
            <div className="flex flex-col items-center justify-center p-2 rounded-xl bg-white">
              {pairInfo.qrSvg ? (
                <img
                  src={`data:image/svg+xml;utf8,${encodeURIComponent(pairInfo.qrSvg)}`}
                  alt="Android QR Pairing Code"
                  className="w-40 h-40 object-contain"
                />
              ) : (
                <QrCode size={96} color="#0F172A" />
              )}
              <span className="text-[10.5px] font-mono font-bold mt-1 text-slate-700">
                Scan in Android APK
              </span>
            </div>

            <div className="space-y-2 text-[12px]">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                <div className="p-2 rounded-xl border" style={{ borderColor: 'var(--border)' }}>
                  <div className="text-[11px]" style={{ color: 'var(--text-muted)' }}>LAN Controller Endpoint</div>
                  <div className="font-mono font-semibold flex items-center justify-between gap-2 mt-0.5">
                    <span>https://{pairInfo.host}:{pairInfo.port}</span>
                    <button
                      className="ps-btn !py-0.5 !px-1.5 !text-[10.5px]"
                      onClick={() => void copyText('LAN URL', `https://${pairInfo.host}:${pairInfo.port}`)}
                    >
                      <Copy size={11} /> Copy
                    </button>
                  </div>
                </div>
                <div className="p-2 rounded-xl border" style={{ borderColor: 'var(--border)' }}>
                  <div className="text-[11px]" style={{ color: 'var(--text-muted)' }}>Private Tailscale Endpoint</div>
                  <div className="font-mono font-semibold flex items-center justify-between gap-2 mt-0.5">
                    <span>{pairInfo.tailscaleIp ? `https://${pairInfo.tailscaleIp}:${pairInfo.port}` : 'Not connected'}</span>
                    {pairInfo.tailscaleIp && (
                      <button
                        className="ps-btn !py-0.5 !px-1.5 !text-[10.5px]"
                        onClick={() => void copyText('Tailscale QR', pairInfo.tailscaleIp)}
                      >
                        <Copy size={11} /> Copy IP
                      </button>
                    )}
                  </div>
                </div>
              </div>

              <div className="p-2 rounded-xl border" style={{ borderColor: 'var(--border)' }}>
                <div className="text-[11px] flex items-center justify-between" style={{ color: 'var(--text-muted)' }}>
                  <span>TLS Leaf Certificate SHA-256 Pin (64-char)</span>
                  <button
                    className="ps-btn !py-0.5 !px-1.5 !text-[10.5px]"
                    onClick={() => void copyText('SHA-256 Pin', pairInfo.certSha256)}
                  >
                    <Copy size={11} /> Copy Pin
                  </button>
                </div>
                <div className="font-mono text-[11px] break-all mt-0.5">{pairInfo.certSha256 || 'Unavailable'}</div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]" style={{ color: 'var(--text-muted)' }}>
                <span>UDP Discovery: 0.0.0.0:{pairInfo.udpDiscoveryPort} · Expires: {pairInfo.expiresAt.replace('T', ' ')}</span>
                {pairInfo.tailscaleIp && (
                  <button
                    className="ps-btn !py-0.5 !text-[11px]"
                    onClick={() =>
                      void requestPairingBundle(
                        selectedHost === pairInfo.tailscaleIp ? (pairInfo.lanIps[0] || '') : pairInfo.tailscaleIp
                      )
                    }
                  >
                    {selectedHost === pairInfo.tailscaleIp ? 'Switch QR to LAN IP' : 'Switch QR to Tailscale IP'}
                  </button>
                )}
              </div>
            </div>
          </div>
        )}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {store.state.mobileDevices.length === 0 && (
          <div className="ps-card p-4 text-[12.5px] col-span-full" style={{ color: 'var(--text-muted)' }}>
            No Android installations paired yet. Scan the QR code above or enter the LAN IP, port, 64-char SHA-256 pin, and pairing code inside PhotoStudio Android RC2 (`0.2.0-rc2`).
          </div>
        )}
        {store.state.mobileDevices.map((dev) => {
          const permTags = Object.entries(dev.permissions || {})
            .filter(([, allowed]) => Boolean(allowed))
            .map(([k]) => k);
          return (
            <div key={dev.deviceId} className="ps-card p-4 space-y-3">
              <div className="flex items-start justify-between">
                <div>
                  <div className="font-bold text-[14px]">{dev.name}</div>
                  <div className="text-[12px]" style={{ color: 'var(--text-muted)' }}>
                    {dev.model} · {dev.installationType === 'secure_folder' ? 'Secure Folder' : 'Normal'} · {dev.appVersion}
                  </div>
                  <div className="text-[11px] font-mono mt-0.5" style={{ color: 'var(--text-muted)' }}>
                    ID: {dev.deviceId}{dev.ipAddress ? ` · ${dev.ipAddress}` : ''}
                  </div>
                </div>
                <span
                  className="px-2 py-0.5 rounded text-[11px] font-bold"
                  style={{
                    backgroundColor: dev.status === 'revoked' ? 'var(--error)' : dev.status === 'pending' ? 'var(--warning)' : 'var(--success)',
                    color: dev.status === 'revoked' ? '#FFFFFF' : '#171815',
                  }}
                >
                  {dev.status}
                </span>
              </div>

              <div className="grid grid-cols-2 gap-2 text-[12px]">
                <div className="p-2 rounded" style={{ backgroundColor: 'var(--bg-elevated)' }}>
                  <div style={{ color: 'var(--text-muted)' }}>Synced Items</div>
                  <div className="font-bold text-[15px]">{dev.syncedCount}</div>
                </div>
                <div className="p-2 rounded" style={{ backgroundColor: 'var(--bg-elevated)' }}>
                  <div style={{ color: 'var(--text-muted)' }}>Pending Delta</div>
                  <div className="font-bold text-[15px]" style={{ color: dev.pendingUpload > 0 ? 'var(--accent-ink)' : 'var(--success)' }}>
                    {dev.pendingUpload}
                  </div>
                </div>
              </div>

              {permTags.length > 0 && (
                <div className="flex flex-wrap gap-1">
                  {permTags.map((perm) => (
                    <span
                      key={perm}
                      className="px-1.5 py-0.5 rounded text-[10.5px] border"
                      style={{ borderColor: 'var(--border)', color: 'var(--text-secondary)' }}
                    >
                      {perm}
                    </span>
                  ))}
                </div>
              )}

              <div className="flex flex-wrap items-center justify-between gap-2 text-[11.5px]" style={{ color: 'var(--text-muted)' }}>
                <span>Last Seen: {(dev.lastSyncAt || '—').replace('T', ' ')}</span>
                <div className="flex items-center gap-1.5">
                  {dev.status === 'pending' && store.state.settings.runtimeMode === 'native' && (
                    <button
                      className="ps-btn-primary !py-1 !text-[11px]"
                      onClick={async () => {
                        try {
                          const client = new PhotoStudioApiClient({
                            baseUrl: store.state.settings.controllerUrl,
                            deviceId: store.credentials.deviceId,
                            authToken: store.credentials.authToken,
                          });
                          await client.manageMobileDevice({ action: 'approve', deviceId: dev.deviceId });
                          await store.probeBackend();
                          onStatus(`Approved ${dev.name}`);
                        } catch (err) {
                          onStatus(err instanceof Error ? err.message : `Failed to approve ${dev.name}`);
                        }
                      }}
                    >
                      <ShieldCheck size={12} /> Approve
                    </button>
                  )}
                  {store.state.settings.runtimeMode === 'native' && dev.status !== 'revoked' && (
                    <button
                      className="ps-btn !py-1 !text-[11px]"
                      onClick={async () => {
                        try {
                          const client = new PhotoStudioApiClient({
                            baseUrl: store.state.settings.controllerUrl,
                            deviceId: store.credentials.deviceId,
                            authToken: store.credentials.authToken,
                          });
                          const hasAdmin = Boolean(dev.permissions?.manage_ai_tasks && dev.permissions?.review_ai_matches);
                          await client.manageMobileDevice({
                            action: 'set_permissions',
                            deviceId: dev.deviceId,
                            permissions: {
                              browse_library: true,
                              upload_media: true,
                              download_media: true,
                              sync_folders: true,
                              manage_albums: !hasAdmin,
                              manage_people: !hasAdmin,
                              manage_ai_tasks: !hasAdmin,
                              review_ai_matches: !hasAdmin,
                              admin_controls: !hasAdmin,
                            },
                          });
                          await store.probeBackend();
                          onStatus(!hasAdmin ? `Granted functional test permissions to ${dev.name}` : `Reset standard permissions for ${dev.name}`);
                        } catch (err) {
                          onStatus(err instanceof Error ? err.message : `Failed to update permissions for ${dev.name}`);
                        }
                      }}
                    >
                      <KeyRound size={12} /> {dev.permissions?.manage_ai_tasks ? 'Reset Perms' : 'Grant All Perms'}
                    </button>
                  )}
                  <button
                    className="ps-btn-primary !py-1 !text-[11px]"
                    disabled={dev.status === 'revoked'}
                    onClick={async () => {
                      const res = await store.triggerMobileSync(dev.deviceId);
                      if (res.ok) {
                        onStatus(
                          `Completed delta sync with ${dev.name}: ${res.enabledRulesCount ?? 0} active rule(s), ${res.downloadCandidates ?? 0} download candidate(s)`
                        );
                      } else {
                        onStatus(res.error || `Failed sync for ${dev.name}`);
                      }
                    }}
                  >
                    <RefreshCw size={12} /> Sync Now
                  </button>
                  <button
                    className="ps-btn-danger !py-1 !text-[11px]"
                    disabled={dev.status === 'revoked'}
                    onClick={async () => {
                      const res = await store.revokeMobileDevice(dev.deviceId);
                      onStatus(res.ok ? `Revoked ${dev.name}` : res.error || `Failed to revoke ${dev.name}`);
                    }}
                  >
                    <ShieldOff size={12} /> Revoke
                  </button>
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {/* Folder Sync Rules Governance */}
      {store.state.mobileDevices.length > 0 && (
        <div className="ps-card p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-[14px] font-bold m-0">Folder Sync Rules (Direction Enforced)</h3>
              <p className="text-[11.5px] m-0 mt-0.5" style={{ color: 'var(--text-muted)' }}>
                Explicit per-device sync rules prevent unintended uploads/downloads. Empty or disabled rule lists block transfers fail-closed.
              </p>
            </div>
            <ThemedSelect
              ariaLabel="Select mobile device for sync rules"
              value={ruleDeviceId}
              onChange={(v) => setRuleDeviceId(v)}
              options={store.state.mobileDevices.map((d) => ({ value: d.deviceId, label: d.name }))}
            />
          </div>

          <form
            className="grid grid-cols-1 md:grid-cols-4 gap-2"
            onSubmit={async (e) => {
              e.preventDefault();
              if (!ruleDeviceId || !newPhoneFolder.trim() || !newPcFolder.trim()) return;
              if (store.state.settings.runtimeMode === 'native' && store.connection.status === 'connected') {
                try {
                  const client = new PhotoStudioApiClient({
                    baseUrl: store.state.settings.controllerUrl,
                    deviceId: store.credentials.deviceId,
                    authToken: store.credentials.authToken,
                  });
                  const res = await client.manageMobileSync({
                    action: 'upsert_rule',
                    deviceId: ruleDeviceId,
                    phoneFolder: newPhoneFolder.trim(),
                    pcDestFolder: newPcFolder.trim(),
                    syncMode: newSyncMode,
                    enabled: true,
                  });
                  const list = Array.isArray(res.rules) ? (res.rules as MobileSyncRule[]) : [];
                  setSyncRulesByDevice((prev) => ({ ...prev, [ruleDeviceId]: list }));
                  onStatus(`Saved ${newSyncMode} sync rule for ${newPhoneFolder.trim()}`);
                } catch (err) {
                  onStatus(err instanceof Error ? err.message : 'Failed to save sync rule');
                }
              } else {
                const newRule: MobileSyncRule = {
                  rule_id: `rule_${Date.now()}`,
                  device_id: ruleDeviceId,
                  phone_folder: newPhoneFolder.trim(),
                  pc_dest_folder: newPcFolder.trim(),
                  sync_mode: newSyncMode,
                  enabled: true,
                };
                setSyncRulesByDevice((prev) => ({
                  ...prev,
                  [ruleDeviceId]: [...(prev[ruleDeviceId] || []), newRule],
                }));
                onStatus(`Saved preview sync rule for ${newPhoneFolder.trim()}`);
              }
            }}
          >
            <input
              className="ps-input !py-1.5 text-[12px]"
              value={newPhoneFolder}
              onChange={(e) => setNewPhoneFolder(e.target.value)}
              placeholder="Phone folder (e.g. DCIM/Camera)"
            />
            <input
              className="ps-input !py-1.5 text-[12px]"
              value={newPcFolder}
              onChange={(e) => setNewPcFolder(e.target.value)}
              placeholder="PC destination folder"
            />
            <ThemedSelect
              ariaLabel="Sync direction mode"
              value={newSyncMode}
              onChange={(v) => setNewSyncMode(v as typeof newSyncMode)}
              options={[
                { value: 'phone_to_pc', label: 'Phone -> PC (Upload Only)' },
                { value: 'pc_to_phone', label: 'PC -> Phone (Download Only)' },
                { value: 'two_way_additive', label: 'Two-Way Additive' },
              ]}
            />
            <button
              type="submit"
              className="ps-btn-primary !py-1.5 text-[12px]"
              disabled={Boolean(store.connection.safePreviewMode)}
            >
              <Plus size={13} /> Save Sync Rule
            </button>
          </form>

          <div className="space-y-1.5">
            {(syncRulesByDevice[ruleDeviceId] || []).length === 0 ? (
              <div className="text-[12px] py-2" style={{ color: 'var(--text-muted)' }}>
                No sync rules configured for this device yet (transfers remain blocked until an enabled rule is saved).
              </div>
            ) : (
              (syncRulesByDevice[ruleDeviceId] || []).map((rule) => (
                <div
                  key={rule.rule_id}
                  className="flex flex-wrap items-center justify-between gap-2 p-2.5 rounded-xl border text-[12px]"
                  style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border)' }}
                >
                  <div>
                    <span className="font-mono font-semibold">{rule.phone_folder}</span>
                    <span className="mx-1.5" style={{ color: 'var(--text-muted)' }}>-&gt;</span>
                    <span className="font-mono">{rule.pc_dest_folder}</span>
                    <span
                      className="ml-2 px-2 py-0.5 rounded-full text-[10.5px] font-semibold"
                      style={{ backgroundColor: 'var(--bg-surface)', color: 'var(--accent-ink)' }}
                    >
                      {rule.sync_mode}
                    </span>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <button
                      type="button"
                      className={rule.enabled ? 'ps-btn-primary !py-0.5 !text-[11px]' : 'ps-btn !py-0.5 !text-[11px]'}
                      disabled={Boolean(store.connection.safePreviewMode)}
                      onClick={async () => {
                        if (store.state.settings.runtimeMode === 'native' && store.connection.status === 'connected') {
                          const client = new PhotoStudioApiClient({
                            baseUrl: store.state.settings.controllerUrl,
                            deviceId: store.credentials.deviceId,
                            authToken: store.credentials.authToken,
                          });
                          const res = await client.manageMobileSync({
                            action: 'toggle_rule',
                            deviceId: ruleDeviceId,
                            ruleId: rule.rule_id,
                            enabled: !rule.enabled,
                          });
                          setSyncRulesByDevice((prev) => ({
                            ...prev,
                            [ruleDeviceId]: (res.rules as MobileSyncRule[]) || [],
                          }));
                        } else {
                          setSyncRulesByDevice((prev) => ({
                            ...prev,
                            [ruleDeviceId]: (prev[ruleDeviceId] || []).map((r) =>
                              r.rule_id === rule.rule_id ? { ...r, enabled: !r.enabled } : r
                            ),
                          }));
                        }
                      }}
                    >
                      {rule.enabled ? 'Enabled' : 'Disabled'}
                    </button>
                    <button
                      type="button"
                      className="ps-btn-danger !py-0.5 !text-[11px]"
                      disabled={Boolean(store.connection.safePreviewMode)}
                      onClick={async () => {
                        if (store.state.settings.runtimeMode === 'native' && store.connection.status === 'connected') {
                          const client = new PhotoStudioApiClient({
                            baseUrl: store.state.settings.controllerUrl,
                            deviceId: store.credentials.deviceId,
                            authToken: store.credentials.authToken,
                          });
                          const res = await client.manageMobileSync({
                            action: 'delete_rule',
                            deviceId: ruleDeviceId,
                            ruleId: rule.rule_id,
                          });
                          setSyncRulesByDevice((prev) => ({
                            ...prev,
                            [ruleDeviceId]: (res.rules as MobileSyncRule[]) || [],
                          }));
                        } else {
                          setSyncRulesByDevice((prev) => ({
                            ...prev,
                            [ruleDeviceId]: (prev[ruleDeviceId] || []).filter((r) => r.rule_id !== rule.rule_id),
                          }));
                        }
                        onStatus(`Deleted sync rule for ${rule.phone_folder}`);
                      }}
                    >
                      <Trash2 size={11} /> Remove
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
};

export const OnlineTaskManagerView: React.FC<{ store: PhotoStudioStore; onStatus: (msg: string) => void }> = ({
  store,
  onStatus,
}) => {
  const [pw, setPw] = useState('');

  return (
    <div className="p-5 space-y-4 overflow-y-auto h-full">
      <div className="ps-card p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-[15px] font-bold m-0 flex items-center gap-2">
              <GlobeLock size={18} style={{ color: 'var(--accent-ink)' }} />
              Online Task Manager (Tailscale Serve · 127.0.0.1:{store.state.settings.onlineTmPort})
            </h2>
            <p className="text-[12px] m-0 mt-1" style={{ color: 'var(--text-muted)' }}>
              Bound strictly to localhost (127.0.0.1) behind private Tailscale Serve with PBKDF2-SHA256 authentication & CSRF protection.
            </p>
          </div>
          <button
            className={store.state.onlineTmEnabled ? 'ps-btn-danger' : 'ps-btn-primary'}
            onClick={async () => {
              const next = !store.state.onlineTmEnabled;
              const res = await store.setOnlineTmConfig(next);
              onStatus(res.ok ? (next ? 'Online Task Manager enabled' : 'Online Task Manager stopped') : res.error || 'Online Task Manager error');
            }}
          >
            {store.state.onlineTmEnabled ? 'Stop Service' : 'Start Service'}
          </button>
        </div>

        <form
          className="flex flex-wrap items-center gap-2 pt-2 border-t"
          style={{ borderColor: 'var(--border)' }}
          onSubmit={async (e) => {
            e.preventDefault();
            if (pw.length < 6) {
              onStatus('Password must be at least 6 characters');
              return;
            }
            const res = await store.setOnlineTmConfig(store.state.onlineTmEnabled, true, pw);
            if (res.ok) {
              setPw('');
              onStatus('Updated Online Task Manager PBKDF2 password');
            } else {
              onStatus(res.error || 'Failed to update password');
            }
          }}
        >
          <KeyRound size={15} style={{ color: 'var(--secondary)' }} />
          <input
            type="password"
            className="ps-input w-64"
            value={pw}
            onChange={(e) => setPw(e.target.value)}
            placeholder="Set / rotate remote password (min 6 chars)"
          />
          <button type="submit" className="ps-btn">
            Save Password
          </button>
          <span className="text-[11.5px]" style={{ color: 'var(--text-muted)' }}>
            Status: {store.state.onlineTmPasswordSet ? 'Configured' : 'Using session default'}
          </span>
        </form>
      </div>

      <div className="ps-card overflow-x-auto">
        <div className="p-3.5 border-b font-bold text-[13px]" style={{ borderColor: 'var(--border)', color: 'var(--secondary)' }}>
          Security & Remote Audit Log
        </div>
        <table className="w-full text-left border-collapse text-[12px]">
          <thead>
            <tr style={{ backgroundColor: 'var(--bg-elevated)', color: 'var(--text-secondary)' }}>
              <th className="p-2.5 border-b" style={{ borderColor: 'var(--border)' }}>Timestamp</th>
              <th className="p-2.5 border-b" style={{ borderColor: 'var(--border)' }}>Actor</th>
              <th className="p-2.5 border-b" style={{ borderColor: 'var(--border)' }}>Action</th>
              <th className="p-2.5 border-b" style={{ borderColor: 'var(--border)' }}>Target</th>
              <th className="p-2.5 border-b" style={{ borderColor: 'var(--border)' }}>IP</th>
            </tr>
          </thead>
          <tbody>
            {store.state.auditLogs.map((log) => (
              <tr key={log.id} className="border-b" style={{ borderColor: 'var(--border)' }}>
                <td className="p-2.5 font-mono">{log.ts.replace('T', ' ')}</td>
                <td className="p-2.5">{log.actor}</td>
                <td className="p-2.5 font-semibold" style={{ color: 'var(--accent-ink)' }}>{log.action}</td>
                <td className="p-2.5">{log.target}</td>
                <td className="p-2.5 font-mono">{log.ip}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
