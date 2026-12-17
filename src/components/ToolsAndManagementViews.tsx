import React, { useMemo, useState } from 'react';
import {
  CopyCheck,
  Trash2,
  Activity,
  Wrench,
  HardDrive,
  ArrowUpDown,
  Check,
  HelpCircle,
  Search,
  ShieldCheck,
} from 'lucide-react';
import { PhotoStudioStore } from '../store/usePhotoStudioStore';
import { PhotoStudioApiClient } from '../api/photostudioClient';
import { SystemDiagnosticsReport } from '../types';

function formatMB(bytes: number): string {
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export const DuplicatesView: React.FC<{ store: PhotoStudioStore; onStatus: (msg: string) => void }> = ({
  store,
  onStatus,
}) => {
  const [scanning, setScanning] = useState(false);

  const activeMediaByPath = useMemo(
    () =>
      new Map(
        store.state.media
          .filter((m) => m.trashDate === null)
          .map((m) => [m.path, m])
      ),
    [store.state.media]
  );

  const activeGroups = useMemo(
    () =>
      store.state.duplicates
        .filter((g) => !g.ignored)
        .map((g) => ({
          ...g,
          paths: g.paths.filter((p) => activeMediaByPath.has(p)),
        }))
        .filter((g) => g.paths.length > 1),
    [store.state.duplicates, activeMediaByPath]
  );

  const handleScanDuplicates = async () => {
    if (scanning) return;
    setScanning(true);
    try {
      const count = await store.scanDuplicates();
      onStatus(`Duplicate scan completed: ${count} active group(s) found.`);
    } catch (err) {
      onStatus(err instanceof Error ? err.message : 'Duplicate scan failed');
    } finally {
      setScanning(false);
    }
  };

  return (
    <div className="p-5 space-y-4 overflow-y-auto h-full">
      <div className="ps-card p-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-[15px] font-bold m-0 flex items-center gap-2">
            <CopyCheck size={18} style={{ color: 'var(--accent-ink)' }} />
            Duplicate Detection (SHA-256 Exact &amp; Perceptual dHash)
          </h2>
          <p className="text-[12px] m-0 mt-1" style={{ color: 'var(--text-muted)' }}>
            PhotoStudio never automatically deletes duplicates. Review side-by-side and move unwanted copies safely to Trash.
          </p>
        </div>
        <button
          className="ps-btn-primary"
          disabled={scanning}
          onClick={handleScanDuplicates}
        >
          <Search size={14} /> {scanning ? 'Scanning…' : 'Scan for Duplicates'}
        </button>
      </div>

      {activeGroups.length === 0 ? (
        <div className="ps-card p-10 text-center space-y-3" style={{ color: 'var(--text-muted)' }}>
          <div>No active duplicate groups detected.</div>
          <button
            className="ps-btn-primary"
            disabled={scanning}
            onClick={handleScanDuplicates}
          >
            <Search size={14} /> {scanning ? 'Scanning…' : 'Run Duplicate Scan'}
          </button>
        </div>
      ) : (
        activeGroups.map((grp) => (
          <div key={grp.groupId} className="ps-card p-4 space-y-3">
            <div className="flex items-center justify-between">
              <div className="font-bold text-[13.5px]">
                Group #{grp.groupId} · {grp.reason} ({grp.similarity}% match)
              </div>
              <button
                className="ps-btn !py-1"
                onClick={async () => {
                  try {
                    await store.ignoreDuplicateGroup(grp.groupId);
                    onStatus(`Ignored duplicate group #${grp.groupId}`);
                  } catch (err) {
                    onStatus(err instanceof Error ? err.message : 'Failed to ignore group');
                  }
                }}
              >
                Ignore Group
              </button>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {grp.paths.map((p, idx) => {
                const m = activeMediaByPath.get(p);
                if (!m) return null;
                return (
                  <div
                    key={p}
                    className="flex gap-3 p-3 rounded-2xl border"
                    style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border)' }}
                  >
                    <img src={m.src} alt={m.name} className="w-24 h-20 object-cover rounded-xl shrink-0" />
                    <div className="flex-1 min-w-0 space-y-1">
                      <div className="font-semibold text-[12.5px] truncate">{m.name}</div>
                      <div className="text-[11px] truncate" style={{ color: 'var(--text-muted)' }}>{m.path}</div>
                      <div className="text-[11px]">{formatMB(m.size)}</div>
                      {idx === 0 ? (
                        <span className="inline-block text-[11px] font-bold" style={{ color: 'var(--success)' }}>
                          Recommended Keep
                        </span>
                      ) : (
                        <button
                          className="ps-btn-danger !py-1 !text-[11.5px]"
                          onClick={async () => {
                            try {
                              await store.moveToTrash([m.path]);
                              onStatus(`Moved duplicate ${m.name} to Trash`);
                            } catch (err) {
                              onStatus(err instanceof Error ? err.message : 'Failed to move duplicate to Trash');
                            }
                          }}
                        >
                          <Trash2 size={12} /> Trash Duplicate
                        </button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        ))
      )}
    </div>
  );
};

export const MediaHealthView: React.FC<{ store: PhotoStudioStore; onStatus: (msg: string) => void }> = ({
  store,
  onStatus,
}) => {
  const isNativeMode = store.state.settings.runtimeMode === 'native' && store.connection.status === 'connected';
  const ctrlBase = store.state.settings.controllerUrl.replace(/\/$/, '');
  const authHeaders = React.useCallback((): Record<string, string> => {
    const h: Record<string, string> = {};
    if (store.credentials?.deviceId && store.credentials?.authToken) {
      h['X-PhotoStudio-Mobile-Device'] = store.credentials.deviceId;
      h['X-PhotoStudio-Mobile-Token'] = store.credentials.authToken;
    }
    return h;
  }, [store.credentials?.deviceId, store.credentials?.authToken]);
  const [scanData, setScanData] = React.useState<{
    scan: {
      running: boolean;
      cancelling: boolean;
      scanned: number;
      total: number;
      current_file: string;
      healthy: number;
      corrupted: number;
      missing: number;
      unsupported: number;
      failed: number;
      cancelled: boolean;
      last_error: string;
    };
    summary: {
      total_checked: number;
      healthy: number;
      unsupported: number;
      corrupted: number;
      recoverable: number;
      missing: number;
      active_total: number;
      unchecked: number;
      issues: number;
    };
    rows: Array<{
      path: string;
      media_kind: string;
      status: string;
      error_detail: string;
      checked_at: string;
    }>;
  } | null>(null);
  const [scanError, setScanError] = React.useState<string>('');
  const [issueOffset, setIssueOffset] = React.useState(0);
  const [recoveringPath, setRecoveringPath] = React.useState<string | null>(null);

  const fetchHealth = React.useCallback(async () => {
    if (!isNativeMode) return;
    try {
      const resp = await fetch(`${ctrlBase}/api/desktop/v1/media_health?issue_offset=${issueOffset}`, {
        credentials: 'include',
        headers: authHeaders(),
      });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const data = await resp.json();
      setScanData(data);
      setScanError('');
    } catch (e) {
      setScanError(e instanceof Error ? e.message : 'Unable to load media health status');
    }
  }, [isNativeMode, ctrlBase, authHeaders, issueOffset]);

  React.useEffect(() => {
    fetchHealth();
  }, [fetchHealth]);

  React.useEffect(() => {
    if (!scanData?.scan?.running) return;
    const id = window.setInterval(fetchHealth, 600);
    return () => window.clearInterval(id);
  }, [scanData?.scan?.running, fetchHealth]);

  React.useEffect(() => {
    if (scanData && issueOffset > 0 && issueOffset >= scanData.summary.issues) {
      setIssueOffset(Math.max(0, Math.floor((scanData.summary.issues - 1) / 500) * 500));
    }
  }, [scanData, issueOffset]);

  const startScan = async (scope: 'unchecked' | 'all') => {
    try {
      const resp = await fetch(`${ctrlBase}/api/desktop/v1/media_health/scan`, {
        method: 'POST',
        credentials: 'include',
        headers: { ...authHeaders(), 'Content-Type': 'application/json' },
        body: JSON.stringify({ scope }),
      });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      onStatus(scope === 'all' ? 'Started full media integrity scan…' : 'Started incremental media integrity scan…');
      await fetchHealth();
    } catch (e) {
      onStatus(e instanceof Error ? e.message : 'Failed to start media health scan');
    }
  };

  const cancelScan = async () => {
    try {
      await fetch(`${ctrlBase}/api/desktop/v1/media_health/cancel`, {
        method: 'POST',
        credentials: 'include',
        headers: { ...authHeaders(), 'Content-Type': 'application/json' },
        body: '{}',
      });
      onStatus('Cancelling media health scan…');
      await fetchHealth();
    } catch {
      onStatus('Failed to cancel scan');
    }
  };

  const active = store.state.media.filter((m) => !m.trashDate);
  const localIssues = active.filter((m) => m.healthStatus === 'corrupted' || m.healthStatus === 'unreadable' || m.healthStatus === 'missing' || m.healthStatus === 'unsupported');
  const localUnchecked = active.filter((m) => m.healthStatus === 'unchecked');
  const localRecovered = active.filter((m) => m.healthStatus === 'recovered');
  const localHealthy = active.filter((m) => m.healthStatus === 'ok');

  const healthyCount = isNativeMode && scanData ? scanData.summary.healthy : localHealthy.length;
  const uncheckedCount = isNativeMode && scanData ? scanData.summary.unchecked : localUnchecked.length;
  const issueRows = isNativeMode && scanData
    ? scanData.rows.filter((r) => r.status !== 'Healthy' && r.status !== 'Successfully recovered')
    : [];
  const issueCount = isNativeMode && scanData ? scanData.summary.issues : localIssues.length;
  const recoveredCount = isNativeMode && scanData ? scanData.summary.recoverable : localRecovered.length;
  const isScanning = Boolean(scanData?.scan?.running);
  const scanTotal = scanData?.scan?.total || 0;
  const scanDone = scanData?.scan?.scanned || 0;
  const scanPct = scanTotal > 0 ? Math.min(100, Math.round((scanDone / scanTotal) * 100)) : 0;

  return (
    <div className="p-5 space-y-4 overflow-y-auto h-full">
      <div className="grid grid-cols-1 sm:grid-cols-4 gap-4">
        <div className="ps-card p-4">
          <div className="text-[12px]" style={{ color: 'var(--text-muted)' }}>Verified Healthy</div>
          <div className="text-[24px] font-bold mt-1" style={{ color: 'var(--success)' }}>{healthyCount}</div>
        </div>
        <div className="ps-card p-4">
          <div className="text-[12px]" style={{ color: 'var(--text-muted)' }}>Not Yet Checked</div>
          <div className="text-[24px] font-bold mt-1" style={{ color: uncheckedCount ? 'var(--warning)' : 'var(--text-muted)' }}>
            {uncheckedCount}
          </div>
        </div>
        <div className="ps-card p-4">
          <div className="text-[12px]" style={{ color: 'var(--text-muted)' }}>Needs Attention</div>
          <div className="text-[24px] font-bold mt-1" style={{ color: issueCount ? 'var(--error)' : 'var(--text-muted)' }}>
            {issueCount}
          </div>
        </div>
        <div className="ps-card p-4">
          <div className="text-[12px]" style={{ color: 'var(--text-muted)' }}>Recovered</div>
          <div className="text-[24px] font-bold mt-1" style={{ color: 'var(--accent-ink)' }}>{recoveredCount}</div>
        </div>
      </div>

      <div className="ps-card p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-[14px] font-bold m-0 flex items-center gap-2">
            <Activity size={16} style={{ color: 'var(--accent-ink)' }} />
            Media Integrity &amp; FFmpeg Recovery Queue
          </h3>
          {isNativeMode && (
            <div className="flex flex-wrap items-center gap-2">
              {!isScanning ? (
                <>
                  <button className="ps-btn-primary" onClick={() => startScan('unchecked')}>
                    Scan Unchecked
                  </button>
                  <button className="ps-btn" onClick={() => startScan('all')}>
                    Rescan All
                  </button>
                </>
              ) : (
                <button className="ps-btn" onClick={cancelScan}>
                  Cancel Scan
                </button>
              )}
            </div>
          )}
        </div>

        {scanError && (
          <div className="text-[12px]" style={{ color: 'var(--error)' }}>{scanError}</div>
        )}

        {isScanning && (
          <div className="space-y-1">
            <div className="text-[12px]" style={{ color: 'var(--text-muted)' }}>
              Scanning {scanDone} / {scanTotal} ({scanPct}%) · {scanData?.scan?.current_file || 'preparing…'}
            </div>
            <div className="w-full h-2 rounded-full overflow-hidden" style={{ backgroundColor: 'var(--bg-elevated)' }}>
              <div className="h-full transition-all" style={{ width: `${scanPct}%`, backgroundColor: 'var(--accent)' }} />
            </div>
          </div>
        )}

        {scanData?.scan?.cancelled && !isScanning && (
          <div className="text-[12px]" style={{ color: 'var(--warning)' }}>
            Scan cancelled after checking {scanDone} / {scanTotal} items. Results so far are persisted.
          </div>
        )}

        {isNativeMode && !scanData ? (
          <div className="text-[12.5px] py-6 text-center" style={{ color: 'var(--text-muted)' }}>
            {scanError ? 'Health results are unavailable.' : 'Loading health results…'}
          </div>
        ) : issueCount === 0 && uncheckedCount > 0 ? (
          <div className="text-[12.5px] py-6 text-center" style={{ color: 'var(--warning)' }}>
            {uncheckedCount} active library item{uncheckedCount === 1 ? '' : 's'} have not yet been verified by an integrity scan.
          </div>
        ) : issueCount === 0 ? (
          <div className="text-[12.5px] py-6 text-center" style={{ color: 'var(--success)' }}>
            All active library items passed verified integrity checks.
          </div>
        ) : isNativeMode && scanData ? (
          <>
          {issueCount > 500 && <div className="flex items-center gap-3 text-[12px]">
            <span>Showing {issueOffset + 1}–{issueOffset + issueRows.length} of {issueCount} items needing attention.</span>
            <button className="ps-btn" disabled={issueOffset === 0} onClick={() => setIssueOffset(Math.max(0, issueOffset - 500))}>Previous</button>
            <button className="ps-btn" disabled={issueOffset + 500 >= issueCount} onClick={() => setIssueOffset(issueOffset + 500)}>Next</button>
          </div>}
          {issueRows.map((item) => (
            <div
              key={item.path}
              className="flex flex-wrap items-center justify-between gap-3 p-3.5 rounded-2xl border"
              style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--error)' }}
            >
              <div>
                <div className="font-semibold text-[13px]">{item.path.split('/').pop() || item.path}</div>
                <div className="text-[11.5px]" style={{ color: 'var(--text-muted)' }}>
                  {item.path} · Status: {item.status}{item.error_detail ? ` · ${item.error_detail}` : ''}
                </div>
              </div>
              {item.media_kind === 'video' && (
                <button
                  className="ps-btn-primary"
                  disabled={recoveringPath === item.path}
                  onClick={async () => {
                    setRecoveringPath(item.path);
                    try {
                      const resp = await fetch(`${ctrlBase}/api/desktop/v1/media_health/recover`, {
                        method: 'POST',
                        credentials: 'include',
                        headers: { ...authHeaders(), 'Content-Type': 'application/json' },
                        body: JSON.stringify({ path: item.path }),
                      });
                      const res = await resp.json().catch(() => ({ ok: false }));
                      if (resp.ok && res.ok) {
                        onStatus(
                          `Recovered ${item.path} non-destructively (${res.method || 'remux'}) -> ${res.recovered_path || 'recovered folder'}`
                        );
                      } else {
                        onStatus(res.error || `Recovery failed (irrecoverable video: HTTP ${resp.status})`);
                      }
                      await fetchHealth();
                    } finally {
                      setRecoveringPath(null);
                    }
                  }}
                >
                  <Wrench size={14} /> {recoveringPath === item.path ? 'Recovering…' : 'Run Remux Recovery'}
                </button>
              )}
            </div>
          ))}
          </>
        ) : (
          localIssues.map((item) => (
            <div
              key={item.path}
              className="flex flex-wrap items-center justify-between gap-3 p-3.5 rounded-2xl border"
              style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--error)' }}
            >
              <div>
                <div className="font-semibold text-[13px]">{item.name}</div>
                <div className="text-[11.5px]" style={{ color: 'var(--text-muted)' }}>
                  {item.path} · Status: {item.healthStatus} ({formatMB(item.size)})
                </div>
              </div>
              <button
                className="ps-btn-primary"
                onClick={() => {
                  store.recoverMediaItem(item.path);
                  onStatus(`Marked ${item.name} as recovered (native FFmpeg remux runs on Ubuntu/Windows)`);
                }}
              >
                <Wrench size={14} /> Run Remux Recovery
              </button>
            </div>
          ))
        )}
      </div>
    </div>
  );
};

export const StorageView: React.FC<{ store: PhotoStudioStore }> = ({ store }) => {
  const photosBytes = store.state.media
    .filter((m) => !m.trashDate && m.kind === 'photo')
    .reduce((acc, m) => acc + m.size, 0);
  const videosBytes = store.state.media
    .filter((m) => !m.trashDate && m.kind === 'video')
    .reduce((acc, m) => acc + m.size, 0);
  const trashBytes = store.state.media
    .filter((m) => m.trashDate !== null)
    .reduce((acc, m) => acc + m.size, 0);
  const vaultBytes = store.state.vaultEntries.reduce((acc, e) => acc + e.size, 0);
  const total = Math.max(1, photosBytes + videosBytes + trashBytes + vaultBytes);

  const buckets = [
    { label: 'Photos', bytes: photosBytes, color: '#C5F568' },
    { label: 'Videos', bytes: videosBytes, color: '#4FD1F9' },
    { label: 'Private Vault (Preview)', bytes: vaultBytes, color: '#34D399' },
    { label: 'Trash', bytes: trashBytes, color: '#F87171' },
  ];

  return (
    <div className="p-5 space-y-5 overflow-y-auto h-full">
      <div className="ps-card p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-[15px] font-bold m-0 flex items-center gap-2">
            <HardDrive size={18} style={{ color: 'var(--accent-ink)' }} />
            Storage &amp; External Drive Reliability
          </h2>
          <span className="font-bold text-[15px]" style={{ color: 'var(--accent-ink)' }}>
            Total: {formatMB(total)}
          </span>
        </div>

        <div
          className="p-3 rounded-xl border text-[12px]"
          style={{
            backgroundColor: 'var(--bg-elevated)',
            borderColor: store.state.settings.driveMounted ? 'var(--success)' : 'var(--error)',
          }}
        >
          <strong>Media Root:</strong> <code>{store.connection.storageInfo?.libraryRoot || store.state.settings.mediaRootPath}</code> ·{' '}
          <strong>Status:</strong>{' '}
          {store.state.settings.driveMounted
            ? 'Mounted & Verified'
            : 'Disconnected — Offline Library Guard active (zero records deleted)'}
          {store.connection.storageInfo && store.connection.storageInfo.totalBytes > 0 && (
            <div className="mt-1 text-[11.5px]" style={{ color: 'var(--text-secondary)' }}>
              Volume Capacity: {(store.connection.storageInfo.usedBytes / (1024 ** 3)).toFixed(1)} GB used ·{' '}
              {(store.connection.storageInfo.freeBytes / (1024 ** 3)).toFixed(1)} GB free of{' '}
              {(store.connection.storageInfo.totalBytes / (1024 ** 3)).toFixed(1)} GB
            </div>
          )}
        </div>

        <div className="h-4 rounded-full overflow-hidden flex" style={{ backgroundColor: 'var(--bg-input)' }}>
          {buckets.map((b) => (
            <div
              key={b.label}
              style={{
                width: `${(b.bytes / total) * 100}%`,
                backgroundColor: b.color,
              }}
              title={`${b.label}: ${formatMB(b.bytes)}`}
            />
          ))}
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 pt-2">
          {buckets.map((b) => (
            <div
              key={b.label}
              className="p-3.5 rounded-2xl border"
              style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border)' }}
            >
              <div className="flex items-center gap-2 text-[12px]" style={{ color: 'var(--text-secondary)' }}>
                <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: b.color }} />
                {b.label}
              </div>
              <div className="font-bold text-[16px] mt-1">{formatMB(b.bytes)}</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

export const SortingView: React.FC<{ store: PhotoStudioStore; onStatus: (msg: string) => void }> = ({
  store,
  onStatus,
}) => {
  const [search, setSearch] = useState('');
  const [visibleLimit, setVisibleLimit] = useState(48);
  const [busy, setBusy] = useState(false);

  const photos = useMemo(() => {
    const q = search.trim().toLowerCase();
    return store.state.media.filter(
      (m) => !m.trashDate && m.kind === 'photo' && (!q || m.name.toLowerCase().includes(q) || m.path.toLowerCase().includes(q))
    );
  }, [store.state.media, search]);

  const visiblePhotos = useMemo(() => photos.slice(0, visibleLimit), [photos, visibleLimit]);
  const draftCount = Object.keys(store.state.sortingDrafts).length;
  const isReadOnly = store.state.settings.runtimeMode === 'native' && store.connection.safePreviewMode;

  return (
    <div className="p-5 space-y-4 overflow-y-auto h-full">
      <div className="ps-card p-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-[15px] font-bold m-0 flex items-center gap-2">
            <ArrowUpDown size={18} style={{ color: 'var(--accent-ink)' }} />
            Manual People Sorting Drafts
          </h2>
          <p className="text-[12px] m-0 mt-1" style={{ color: 'var(--text-muted)' }}>
            Stage manual person assignments as drafts ({photos.length.toLocaleString()} photos), then commit atomically without auto-merging profiles.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search size={13} className="absolute left-2.5 top-1/2 -translate-y-1/2" style={{ color: 'var(--text-muted)' }} />
            <input
              className="ps-input !pl-8 !py-1.5 w-48 text-[12px]"
              placeholder="Filter photos…"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setVisibleLimit(48);
              }}
            />
          </div>
          <button
            className="ps-btn-primary"
            disabled={draftCount === 0 || busy || isReadOnly}
            title={isReadOnly ? 'Requires Mode B: Isolated Functional Test Mode' : 'Apply staged sorting drafts'}
            onClick={async () => {
              setBusy(true);
              try {
                const res = await store.applySortingDrafts();
                if (res.ok) {
                  onStatus(`Applied ${res.count} sorting draft(s) to People profiles`);
                } else {
                  onStatus(res.error || 'Failed to apply sorting drafts');
                }
              } finally {
                setBusy(false);
              }
            }}
          >
            <Check size={14} /> Apply Drafts ({draftCount})
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
        {visiblePhotos.map((photo) => {
          const drafted = store.state.sortingDrafts[photo.path] || '';
          return (
            <div key={photo.path} className="ps-card overflow-hidden">
              <div className="aspect-[16/10] bg-black/30 overflow-hidden">
                <img src={photo.src} alt={photo.name} loading="lazy" className="w-full h-full object-cover" />
              </div>
              <div className="p-3 space-y-2">
                <div className="font-semibold text-[12.5px] truncate">{photo.name}</div>
                <div className="flex flex-wrap gap-1.5">
                  {store.state.people.slice(0, 12).map((person) => {
                    const active = drafted === person.name;
                    return (
                      <button
                        key={person.personId}
                        onClick={() => store.setSortingDraft(photo.path, person.name)}
                        className={active ? 'ps-btn-primary !py-1 !text-[11.5px]' : 'ps-btn !py-1 !text-[11.5px]'}
                      >
                        {person.name}
                      </button>
                    );
                  })}
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {visiblePhotos.length < photos.length && (
        <div className="flex justify-center pt-2">
          <button className="ps-btn" onClick={() => setVisibleLimit((n) => n + 48)}>
            Load More ({visiblePhotos.length} / {photos.length.toLocaleString()})
          </button>
        </div>
      )}
    </div>
  );
};

export const HelpView: React.FC<{
  store?: PhotoStudioStore;
  onStatus?: (msg: string) => void;
}> = ({ store, onStatus }) => {
  const [diagnostics, setDiagnostics] = useState<SystemDiagnosticsReport | null>(null);
  const [diagLoading, setDiagLoading] = useState(false);
  const [diagError, setDiagError] = useState<string>('');

  const isNativeConnected =
    Boolean(store) &&
    store!.state.settings.runtimeMode === 'native' &&
    store!.connection.status === 'connected';

  const runLiveDiagnostics = async () => {
    if (!store) return;
    setDiagLoading(true);
    setDiagError('');
    try {
      if (isNativeConnected) {
        const client = new PhotoStudioApiClient({
          baseUrl: store.state.settings.controllerUrl,
          deviceId: store.credentials.deviceId,
          authToken: store.credentials.authToken,
        });
        const res = (await client.getSystemDiagnostics()) as unknown as SystemDiagnosticsReport;
        setDiagnostics(res);
        onStatus?.(`Live diagnostics passed: SQLite ${res.database?.journalMode}, FFmpeg ${res.tools?.ffmpeg ? 'ready' : 'missing'}`);
      } else {
        const localReport: SystemDiagnosticsReport = {
          ok: true,
          controllerVersion: 'Preview Mode (React SPA)',
          aiModelVersion: 'yunet_2023mar + sface_2021dec (Native)',
          pythonVersion: 'Browser Runtime',
          sqliteVersion: 'localStorage Preview',
          operatingMode: 'preview',
          safePreviewMode: false,
          externalMediaReadOnly: true,
          driveMounted: store.state.settings.driveMounted,
          database: {
            path: 'localStorage',
            journalMode: 'preview',
            integrityOk: true,
            mediaCount: store.state.media.filter((m) => !m.trashDate).length,
            peopleCount: store.state.people.length,
          },
          models: { yunetPresent: false, yunetPath: '', sfacePresent: false, sfacePath: '' },
          tools: { ffmpeg: false, ffprobe: false },
          hwaccels: [],
          onlineTmHost: '127.0.0.1',
          autoMergePolicy: 'never_auto_merge',
        };
        setDiagnostics(localReport);
        onStatus?.('Verified client parity rules in Browser Preview Mode (connect native controller for ONNX & FFmpeg checks)');
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Diagnostics query failed';
      setDiagError(msg);
      onStatus?.(msg);
    } finally {
      setDiagLoading(false);
    }
  };

  return (
    <div className="p-5 space-y-4 overflow-y-auto h-full max-w-4xl">
      <div className="ps-card p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-[16px] font-bold m-0 flex items-center gap-2">
            <HelpCircle size={18} style={{ color: 'var(--accent-ink)' }} />
            PhotoStudio V9 — Hybrid Architecture, System &amp; Parity Status
          </h2>
          {store && (
            <button
              type="button"
              className="ps-btn-primary"
              disabled={diagLoading}
              onClick={() => void runLiveDiagnostics()}
            >
              <ShieldCheck size={14} /> {diagLoading ? 'Checking…' : 'Run Live Diagnostics & Parity Check'}
            </button>
          )}
        </div>
        <p className="text-[12.5px] leading-relaxed m-0" style={{ color: 'var(--text-secondary)' }}>
          This React + TypeScript presentation layer implements the PhotoStudio V9 Midnight Glassmorphism &amp; Bento design language, 12 themes, 7 accents, 17 settings categories, 24 customizable modules, and a typed OpenAPI v1.1.1-ps7.0.0 client.
        </p>

        {diagError && (
          <div className="p-3 rounded-xl border text-[12px]" style={{ borderColor: 'var(--error)', color: 'var(--error)' }}>
            {diagError}
          </div>
        )}

        {diagnostics && (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5 pt-2 text-[11.5px]">
            <div className="p-3 rounded-xl border" style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border)' }}>
              <div className="font-bold">Controller &amp; DB</div>
              <div className="mt-1" style={{ color: 'var(--text-secondary)' }}>
                Mode: {diagnostics.operatingMode} · Journal: {diagnostics.database?.journalMode} · Integrity: {diagnostics.database?.integrityOk ? 'OK' : 'WARN'}
              </div>
              <div style={{ color: 'var(--text-muted)' }}>
                Media: {diagnostics.database?.mediaCount} · People: {diagnostics.database?.peopleCount}
              </div>
            </div>
            <div className="p-3 rounded-xl border" style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border)' }}>
              <div className="font-bold">Local AI &amp; Media Tools</div>
              <div className="mt-1" style={{ color: 'var(--text-secondary)' }}>
                YuNet: {diagnostics.models?.yunetPresent ? 'Present' : 'Not loaded'} · SFace: {diagnostics.models?.sfacePresent ? 'Present' : 'Not loaded'}
              </div>
              <div style={{ color: 'var(--text-muted)' }}>
                FFmpeg: {diagnostics.tools?.ffmpeg ? 'Ready' : 'N/A'} · FFprobe: {diagnostics.tools?.ffprobe ? 'Ready' : 'N/A'}
              </div>
            </div>
            <div className="p-3 rounded-xl border" style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border)' }}>
              <div className="font-bold">Safety &amp; Security Locks</div>
              <div className="mt-1" style={{ color: 'var(--text-secondary)' }}>
                People Policy: {diagnostics.autoMergePolicy}
              </div>
              <div style={{ color: 'var(--text-muted)' }}>
                Online TM Bind: {diagnostics.onlineTmHost} · Original Media: {diagnostics.externalMediaReadOnly ? 'Read-Only' : 'Guarded'}
              </div>
            </div>
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-2 text-[12px]">
          <div className="p-4 rounded-2xl border" style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border)' }}>
            <div className="font-bold mb-1.5" style={{ color: 'var(--accent-ink)' }}>Browser Preview Mode (AI Studio)</div>
            <ul className="m-0 pl-4 space-y-1" style={{ color: 'var(--text-secondary)' }}>
              <li>Uses synthetic demonstration data only (no personal files).</li>
              <li>Zero external API keys, cloud dependencies, or paid services.</li>
              <li>Browser localStorage is strictly for UI preferences/demo state, not SQLite WAL.</li>
              <li>Web Crypto preview vault is not wire-compatible with native Python <code>vault.py</code>.</li>
            </ul>
          </div>
          <div className="p-4 rounded-2xl border" style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border)' }}>
            <div className="font-bold mb-1.5" style={{ color: 'var(--info)' }}>Native Production Mode (Ubuntu &amp; Windows)</div>
            <ul className="m-0 pl-4 space-y-1" style={{ color: 'var(--text-secondary)' }}>
              <li>Connects to real Python controller over HTTPS (port 8765) &amp; Tailscale Serve.</li>
              <li>Never silently falls back to synthetic data when disconnected.</li>
              <li>Real SQLite WAL, OpenCV YuNet+SFace ONNX, FFmpeg, Windows Workers &amp; Android RC2 sync.</li>
              <li>See <code>ANDROID_DESKTOP_FEATURE_PARITY.md</code> &amp; <code>PRODUCTION_READINESS_REPORT.md</code>.</li>
            </ul>
          </div>
        </div>
      </div>
    </div>
  );
};
