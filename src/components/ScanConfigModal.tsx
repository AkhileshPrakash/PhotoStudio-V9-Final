import React, { useEffect, useMemo, useState } from 'react';
import { ScanFace, X, Play, Lock, Loader2, FolderOpen, Images } from 'lucide-react';
import { PhotoStudioStore } from '../store/usePhotoStudioStore';
import { PhotoStudioApiClient } from '../api/photostudioClient';
import { ThemedSelect } from './ThemedSelect';
import { ScanScopeConfig } from '../types';

export interface ScanConfigModalProps {
  open: boolean;
  store: PhotoStudioStore;
  initialPerson?: string;
  selectedMediaPaths?: string[];
  onClose: () => void;
  onQueued: (msg: string) => void;
}

export const ScanConfigModal: React.FC<ScanConfigModalProps> = ({
  open,
  store,
  initialPerson,
  selectedMediaPaths = [],
  onClose,
  onQueued,
}) => {
  const [selectedPeople, setSelectedPeople] = useState<string[]>([]);
  const [scopeType, setScopeType] = useState<ScanScopeConfig['scope_type']>('unprocessed');
  const [mediaKind, setMediaKind] = useState<'both' | 'photo' | 'video'>('both');
  const [scanMode, setScanMode] = useState<'new' | 'unprocessed' | 'all'>('new');
  const [selectedAlbums, setSelectedAlbums] = useState<string[]>([]);
  const [selectedFolders, setSelectedFolders] = useState<string[]>([]);
  const [includeSubfolders, setIncludeSubfolders] = useState(true);
  const [priority, setPriority] = useState<string>('5');
  const [estimate, setEstimate] = useState<{ total_files: number; photos: number; videos: number } | null>(null);
  const [estimating, setEstimating] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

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

  const folderOptions = useMemo(() => {
    const set = new Set<string>();
    for (const m of store.state.media) {
      if (m.folder && m.folder !== 'Root') set.add(m.folder);
    }
    return Array.from(set).sort().slice(0, 120);
  }, [store.state.media]);

  useEffect(() => {
    if (!open) return;
    setErrorMsg(null);
    const defaultPerson =
      initialPerson && store.state.people.some((p) => p.name === initialPerson)
        ? initialPerson
        : store.state.people[0]?.name;
    setSelectedPeople(defaultPerson ? [defaultPerson] : []);
    if (selectedMediaPaths.length > 0) {
      setScopeType('selected_media');
    } else {
      setScopeType('unprocessed');
    }
    setScanMode('new');
    setMediaKind('both');
  }, [open, initialPerson, selectedMediaPaths.length, store.state.people]);

  const currentScope: ScanScopeConfig = useMemo(() => {
    let targets: string[] | undefined;
    if (scopeType === 'albums') targets = selectedAlbums;
    else if (scopeType === 'folders') targets = selectedFolders;
    else if (scopeType === 'selected_media') targets = selectedMediaPaths;
    else if (scopeType === 'person_album') targets = selectedPeople;
    return {
      scope_type: scopeType,
      targets,
      media_kind: mediaKind,
      scan_mode: scopeType === 'rescan_all' ? 'all' : scanMode,
      include_subfolders: includeSubfolders,
    };
  }, [scopeType, selectedAlbums, selectedFolders, selectedMediaPaths, selectedPeople, mediaKind, scanMode, includeSubfolders]);

  useEffect(() => {
    if (!open || !isNativeMode) {
      setEstimate(null);
      return;
    }
    let cancelled = false;
    setEstimating(true);
    apiClient
      .estimateScanScope({
        personName: selectedPeople[0] || undefined,
        scope: currentScope as unknown as Record<string, unknown>,
      })
      .then((res) => {
        if (!cancelled) {
          setEstimate(res);
          setEstimating(false);
        }
      })
      .catch(() => {
        if (!cancelled) setEstimating(false);
      });
    return () => {
      cancelled = true;
    };
  }, [open, isNativeMode, apiClient, selectedPeople, currentScope]);

  if (!open) return null;

  const isReadOnly = Boolean(store.connection.safePreviewMode);

  const handleQueue = async () => {
    setErrorMsg(null);
    if (selectedPeople.length === 0) {
      setErrorMsg('Select at least one person profile to scan.');
      return;
    }
    if (scopeType === 'albums' && selectedAlbums.length === 0) {
      setErrorMsg('Select at least one album.');
      return;
    }
    if (scopeType === 'folders' && selectedFolders.length === 0) {
      setErrorMsg('Select at least one folder.');
      return;
    }
    if (scopeType === 'selected_media' && selectedMediaPaths.length === 0) {
      setErrorMsg('No media items selected in Gallery.');
      return;
    }
    setSubmitting(true);
    const res = await store.enqueuePersonScan(selectedPeople[0], Number(priority), {
      personNames: selectedPeople,
      scanMode: currentScope.scan_mode,
      scope: currentScope as unknown as Record<string, unknown>,
    });
    setSubmitting(false);
    if (!res.ok) {
      setErrorMsg(res.error || 'Failed to queue scan');
      return;
    }
    const label = selectedPeople.length > 1 ? `${selectedPeople.length} people` : selectedPeople[0];
    onQueued(
      res.deduplicated
        ? `Attached to active scan task ${res.taskId} for ${label}`
        : `Queued YuNet+SFace scan (${res.taskId}) for ${label}`
    );
    onClose();
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4"
      style={{ backgroundColor: 'rgba(10, 12, 16, 0.72)' }}
      role="dialog"
      aria-modal="true"
      aria-label="Configure AI Person Scan"
    >
      <div
        className="ps-card w-full max-w-2xl max-h-[90vh] overflow-y-auto p-5 space-y-4 shadow-2xl"
        style={{ backgroundColor: 'var(--bg-surface)', color: 'var(--text-primary)' }}
      >
        <div className="flex items-center justify-between gap-3 border-b pb-3" style={{ borderColor: 'var(--border)' }}>
          <div className="flex items-center gap-2">
            <ScanFace size={18} style={{ color: 'var(--accent-ink)' }} />
            <h3 className="text-[15px] font-bold m-0">Configure YuNet + SFace Person Scan</h3>
          </div>
          <button type="button" className="ps-btn !p-1.5" onClick={onClose} aria-label="Close scan configuration">
            <X size={15} />
          </button>
        </div>

        {isReadOnly && (
          <div
            className="p-3 rounded-lg border text-[12px] flex items-center gap-2"
            style={{ backgroundColor: 'rgba(245, 184, 65, 0.12)', borderColor: 'var(--warning)', color: 'var(--text-primary)' }}
          >
            <Lock size={14} style={{ color: 'var(--warning)' }} />
            <span>
              Mode A (Read-Only Safe Preview) is active. Switch to <strong>Mode B (Isolated Functional Test Mode)</strong> in the top bar or Settings before queuing AI scan tasks.
            </span>
          </div>
        )}

        {/* 1. Target People */}
        <div className="space-y-1.5">
          <div className="flex items-center justify-between">
            <span className="text-[12.5px] font-semibold">Target Person Profile(s) ({selectedPeople.length} selected)</span>
            <div className="flex gap-2 text-[11.5px]">
              <button
                type="button"
                className="ps-btn !py-0.5 !px-2"
                onClick={() => setSelectedPeople(store.state.people.filter((p) => p.verifiedRefs > 0).map((p) => p.name))}
              >
                All Verified
              </button>
              <button type="button" className="ps-btn !py-0.5 !px-2" onClick={() => setSelectedPeople([])}>
                Clear
              </button>
            </div>
          </div>
          <div
            className="max-h-32 overflow-y-auto p-2 rounded-lg border grid grid-cols-2 sm:grid-cols-3 gap-1.5"
            style={{ backgroundColor: 'var(--bg-input)', borderColor: 'var(--border-control)' }}
          >
            {store.state.people.map((p) => {
              const checked = selectedPeople.includes(p.name);
              return (
                <label
                  key={p.personId}
                  className="flex items-center gap-2 px-2 py-1 rounded text-[12px] cursor-pointer"
                  style={{ backgroundColor: checked ? 'var(--bg-selected)' : 'transparent' }}
                >
                  <input
                    type="checkbox"
                    checked={checked}
                    onChange={(e) => {
                      if (e.target.checked) setSelectedPeople((prev) => [...prev, p.name]);
                      else setSelectedPeople((prev) => prev.filter((x) => x !== p.name));
                    }}
                  />
                  <span className="truncate">{p.name}</span>
                  <span className="ml-auto text-[10.5px]" style={{ color: 'var(--text-muted)' }}>
                    {p.verifiedRefs}r
                  </span>
                </label>
              );
            })}
          </div>
        </div>

        {/* 2. Scope + Media Kind + Mode */}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <label className="space-y-1 block">
            <span className="text-[12px] font-semibold">Scan Scope</span>
            <ThemedSelect
              ariaLabel="Scan Scope"
              className="w-full"
              value={scopeType}
              onChange={(v) => setScopeType(v as ScanScopeConfig['scope_type'])}
              options={[
                { value: 'unprocessed', label: 'Unprocessed Items Only' },
                { value: 'entire_library', label: 'Entire Library (Smart Incremental)' },
                { value: 'pending_review', label: 'Re-Score Pending Reviews' },
                { value: 'albums', label: 'Selected Album(s)' },
                { value: 'folders', label: 'Selected Folder(s)' },
                {
                  value: 'selected_media',
                  label: `Selected Media (${selectedMediaPaths.length})`,
                  disabled: selectedMediaPaths.length === 0,
                },
                { value: 'rescan_all', label: 'Full Library Rescan (All Eligible)' },
              ]}
            />
          </label>

          <label className="space-y-1 block">
            <span className="text-[12px] font-semibold">Media Types</span>
            <ThemedSelect
              ariaLabel="Media Types"
              className="w-full"
              value={mediaKind}
              onChange={(v) => setMediaKind(v as 'both' | 'photo' | 'video')}
              options={[
                { value: 'both', label: 'Photos & Videos' },
                { value: 'photo', label: 'Photos Only' },
                { value: 'video', label: 'Videos Only' },
              ]}
            />
          </label>

          <label className="space-y-1 block">
            <span className="text-[12px] font-semibold">Evaluation Mode</span>
            <ThemedSelect
              ariaLabel="Evaluation Mode"
              className="w-full"
              value={scanMode}
              onChange={(v) => setScanMode(v as 'new' | 'unprocessed' | 'all')}
              options={[
                { value: 'new', label: 'Incremental (New refs / Changed files)' },
                { value: 'unprocessed', label: 'Unprocessed (Skip previously scanned)' },
                { value: 'all', label: 'Re-evaluate All Matching Scope' },
              ]}
            />
          </label>

          <label className="space-y-1 block">
            <span className="text-[12px] font-semibold">Task Priority</span>
            <ThemedSelect
              ariaLabel="Task Priority"
              className="w-full"
              value={priority}
              onChange={setPriority}
              options={[
                { value: '1', label: 'High Priority (P1)' },
                { value: '5', label: 'Normal Priority (P5)' },
                { value: '8', label: 'Background Low (P8)' },
              ]}
            />
          </label>
        </div>

        {/* Dynamic Scope Selectors */}
        {scopeType === 'albums' && (
          <div className="space-y-1.5">
            <span className="text-[12px] font-semibold flex items-center gap-1.5">
              <Images size={13} /> Select Albums
            </span>
            <div
              className="max-h-28 overflow-y-auto p-2 rounded-lg border grid grid-cols-2 gap-1.5"
              style={{ backgroundColor: 'var(--bg-input)', borderColor: 'var(--border-control)' }}
            >
              {store.state.albums.map((a) => (
                <label key={a.id} className="flex items-center gap-2 text-[12px] cursor-pointer px-1.5 py-0.5">
                  <input
                    type="checkbox"
                    checked={selectedAlbums.includes(a.name)}
                    onChange={(e) => {
                      if (e.target.checked) setSelectedAlbums((p) => [...p, a.name]);
                      else setSelectedAlbums((p) => p.filter((x) => x !== a.name));
                    }}
                  />
                  <span className="truncate">{a.name} ({a.mediaPaths.length})</span>
                </label>
              ))}
            </div>
          </div>
        )}

        {scopeType === 'folders' && (
          <div className="space-y-1.5">
            <div className="flex items-center justify-between">
              <span className="text-[12px] font-semibold flex items-center gap-1.5">
                <FolderOpen size={13} /> Select Folders
              </span>
              <label className="flex items-center gap-1.5 text-[11.5px] cursor-pointer">
                <input
                  type="checkbox"
                  checked={includeSubfolders}
                  onChange={(e) => setIncludeSubfolders(e.target.checked)}
                />
                Include subfolders
              </label>
            </div>
            <div
              className="max-h-28 overflow-y-auto p-2 rounded-lg border space-y-1"
              style={{ backgroundColor: 'var(--bg-input)', borderColor: 'var(--border-control)' }}
            >
              {folderOptions.map((f) => (
                <label key={f} className="flex items-center gap-2 text-[12px] cursor-pointer px-1.5 py-0.5">
                  <input
                    type="checkbox"
                    checked={selectedFolders.includes(f)}
                    onChange={(e) => {
                      if (e.target.checked) setSelectedFolders((p) => [...p, f]);
                      else setSelectedFolders((p) => p.filter((x) => x !== f));
                    }}
                  />
                  <span className="truncate font-mono text-[11px]">{f}</span>
                </label>
              ))}
            </div>
          </div>
        )}

        {/* Scope Estimate */}
        <div
          className="p-3 rounded-lg border flex items-center justify-between text-[12px]"
          style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border)' }}
        >
          <span>Estimated eligible media in scope:</span>
          {estimating ? (
            <span className="inline-flex items-center gap-1.5" style={{ color: 'var(--text-muted)' }}>
              <Loader2 size={13} className="animate-spin" /> Estimating…
            </span>
          ) : estimate ? (
            <span className="font-semibold" style={{ color: 'var(--accent-ink)' }}>
              {estimate.total_files.toLocaleString()} files ({estimate.photos.toLocaleString()} photos · {estimate.videos.toLocaleString()} videos)
            </span>
          ) : (
            <span style={{ color: 'var(--text-muted)' }}>Preview mode</span>
          )}
        </div>

        {errorMsg && (
          <div className="p-2.5 rounded border text-[12px]" style={{ borderColor: 'var(--error)', color: 'var(--error)' }}>
            {errorMsg}
          </div>
        )}

        <div className="flex items-center justify-end gap-2 pt-2 border-t" style={{ borderColor: 'var(--border)' }}>
          <button type="button" className="ps-btn" onClick={onClose}>
            Cancel
          </button>
          <button
            type="button"
            className="ps-btn-primary"
            disabled={isReadOnly || submitting || selectedPeople.length === 0}
            title={isReadOnly ? 'Enable Isolated Functional Test Mode (Mode B) first' : 'Queue local YuNet+SFace scan'}
            onClick={() => void handleQueue()}
          >
            {submitting ? <Loader2 size={14} className="animate-spin" /> : <Play size={14} />}
            <span>Queue Person Scan</span>
          </button>
        </div>
      </div>
    </div>
  );
};
