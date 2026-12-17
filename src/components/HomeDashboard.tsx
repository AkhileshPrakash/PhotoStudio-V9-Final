import React, { useMemo } from 'react';
import {
  Image,
  Video,
  FolderKanban,
  Users,
  ScanFace,
  HardDrive,
  ListChecks,
  Smartphone,
  Cpu,
  RefreshCw,
  Activity,
  Sliders,
  Lock,
  ArrowUpRight,
  Sparkles,
} from 'lucide-react';
import { DashboardCardId, MediaItem, NavSection } from '../types';
import { PhotoStudioStore } from '../store/usePhotoStudioStore';

interface HomeDashboardProps {
  store: PhotoStudioStore;
  activeMedia: MediaItem[];
  onNavigate: (section: NavSection) => void;
  onOpenViewer: (item: MediaItem, scope: MediaItem[]) => void;
  onOpenEditor: (item: MediaItem) => void;
}

function formatMB(bytes: number): string {
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export const HomeDashboard: React.FC<HomeDashboardProps> = ({
  store,
  activeMedia,
  onNavigate,
  onOpenViewer,
  onOpenEditor,
}) => {
  const visibleCards = [...store.state.dashboardCards]
    .filter((c) => c.visible)
    .sort((a, b) => a.order - b.order);

  const photos = useMemo(() => activeMedia.filter((m) => m.kind === 'photo'), [activeMedia]);
  const videos = useMemo(() => activeMedia.filter((m) => m.kind === 'video'), [activeMedia]);
  const pendingReviews = useMemo(
    () => store.state.pendingReviews.filter((r) => r.matchStatus === 'pending_review'),
    [store.state.pendingReviews]
  );
  const activeTasks = useMemo(
    () => store.state.tasks.filter((t) => t.status !== 'Completed' && t.status !== 'Cancelled'),
    [store.state.tasks]
  );
  const onlineWorkers = useMemo(
    () => store.state.workers.filter((w) => w.status === 'online' || w.status === 'busy'),
    [store.state.workers]
  );
  const totalBytes = useMemo(() => activeMedia.reduce((acc, m) => acc + m.size, 0), [activeMedia]);
  const healthIssues = useMemo(
    () => activeMedia.filter((m) => m.healthStatus === 'corrupted' || m.healthStatus === 'unreadable'),
    [activeMedia]
  );
  const recentSix = useMemo(
    () => [...activeMedia].sort((a, b) => b.date.localeCompare(a.date)).slice(0, 6),
    [activeMedia]
  );

  const renderCard = (id: DashboardCardId) => {
    switch (id) {
      case 'library_overview':
        return (
          <div
            key={id}
            onClick={() => onNavigate('Photos')}
            className="ps-card p-5 lg:col-span-5 cursor-pointer hover:border-[var(--accent)] transition-colors flex flex-col justify-between gap-4"
          >
            <div className="flex items-start justify-between">
              <div>
                <div className="text-[11px] font-bold uppercase tracking-wider" style={{ color: 'var(--accent-ink)' }}>
                  Library Overview
                </div>
                <div className="text-[26px] font-extrabold mt-1 tracking-tight">
                  {activeMedia.length} <span className="text-[14px] font-medium" style={{ color: 'var(--text-secondary)' }}>media items</span>
                </div>
              </div>
              <span className="ps-icon-circle" style={{ backgroundColor: 'var(--bg-elevated)', color: 'var(--accent-ink)' }}>
                <ArrowUpRight size={17} />
              </span>
            </div>
            <div className="grid grid-cols-3 gap-2.5">
              <div className="p-3 rounded-xl" style={{ backgroundColor: 'var(--bg-elevated)' }}>
                <div className="flex items-center gap-1.5 text-[11px]" style={{ color: 'var(--text-secondary)' }}>
                  <Image size={13} style={{ color: 'var(--accent-ink)' }} /> Photos
                </div>
                <div className="text-[18px] font-bold mt-1">{photos.length}</div>
              </div>
              <div className="p-3 rounded-xl" style={{ backgroundColor: 'var(--bg-elevated)' }}>
                <div className="flex items-center gap-1.5 text-[11px]" style={{ color: 'var(--text-secondary)' }}>
                  <Video size={13} style={{ color: 'var(--info)' }} /> Videos
                </div>
                <div className="text-[18px] font-bold mt-1">{videos.length}</div>
              </div>
              <div className="p-3 rounded-xl" style={{ backgroundColor: 'var(--bg-elevated)' }}>
                <div className="flex items-center gap-1.5 text-[11px]" style={{ color: 'var(--text-secondary)' }}>
                  <FolderKanban size={13} style={{ color: 'var(--success)' }} /> Albums
                </div>
                <div className="text-[18px] font-bold mt-1">{store.state.albums.length}</div>
              </div>
            </div>
          </div>
        );

      case 'recent_media':
        return (
          <div key={id} className="ps-card p-5 lg:col-span-7 space-y-3">
            <div className="flex items-center justify-between">
              <div>
                <div className="text-[11px] font-bold uppercase tracking-wider" style={{ color: 'var(--info)' }}>
                  Recent Photos &amp; Videos
                </div>
                <div className="text-[14px] font-bold mt-0.5">Photo-First Stream</div>
              </div>
              <button className="ps-btn !py-1" onClick={() => onNavigate('Timeline')}>
                Open Timeline <ArrowUpRight size={13} />
              </button>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
              {recentSix.map((item) => (
                <div
                  key={item.path}
                  onClick={() => onOpenViewer(item, recentSix)}
                  className="group relative aspect-[16/10] rounded-xl overflow-hidden cursor-pointer border"
                  style={{ borderColor: 'var(--border)' }}
                >
                  <img
                    src={item.src}
                    alt={item.name}
                    className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-200"
                  />
                  <div
                    className="absolute inset-x-0 bottom-0 px-2.5 py-1.5 text-[11px] font-semibold truncate"
                    style={{ background: 'linear-gradient(transparent, rgba(16,25,35,0.88))', color: '#E8EDF3' }}
                  >
                    {item.name}
                  </div>
                </div>
              ))}
            </div>
          </div>
        );

      case 'quick_actions':
        return (
          <div key={id} className="ps-card p-5 lg:col-span-4 space-y-3">
            <div className="text-[11px] font-bold uppercase tracking-wider" style={{ color: 'var(--accent-ink)' }}>
              Quick Actions
            </div>
            <div className="grid grid-cols-2 gap-2">
              <button className="ps-btn-primary !justify-start" onClick={() => onNavigate('Video to Picture')}>
                <Video size={14} /> Video to Picture
              </button>
              <button className="ps-btn !justify-start" onClick={() => onNavigate('AI Face')}>
                <ScanFace size={14} /> Review Faces
              </button>
              <button
                className="ps-btn !justify-start"
                onClick={() => {
                  if (photos[0]) onOpenEditor(photos[0]);
                  else onNavigate('Editor');
                }}
              >
                <Sliders size={14} /> Quick Editor
              </button>
              <button className="ps-btn !justify-start" onClick={() => onNavigate('Private Album')}>
                <Lock size={14} /> Private Vault
              </button>
            </div>
          </div>
        );

      case 'people_ai':
        return (
          <div
            key={id}
            onClick={() => onNavigate('People')}
            className="ps-card p-5 lg:col-span-4 cursor-pointer hover:border-[var(--accent)] transition-colors space-y-3"
          >
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-bold uppercase tracking-wider" style={{ color: 'var(--info)' }}>
                People &amp; Local AI
              </span>
              <Users size={16} style={{ color: 'var(--text-secondary)' }} />
            </div>
            <div className="flex items-center gap-2.5">
              {store.state.people.slice(0, 4).map((p) => (
                <div
                  key={p.personId}
                  className="px-3 py-1.5 rounded-full text-[12px] font-semibold flex items-center gap-1.5 border"
                  style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border)' }}
                >
                  <span className="w-2 h-2 rounded-full" style={{ backgroundColor: p.color }} />
                  {p.name}
                </div>
              ))}
            </div>
            <div className="text-[12px]" style={{ color: 'var(--text-muted)' }}>
              YuNet + SFace · Manual-only identity policy enforced (zero auto-merge).
            </div>
          </div>
        );

      case 'pending_reviews':
        return (
          <div
            key={id}
            onClick={() => onNavigate('AI Face')}
            className="ps-card p-5 lg:col-span-4 cursor-pointer hover:border-[var(--accent)] transition-colors space-y-2"
          >
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-bold uppercase tracking-wider" style={{ color: 'var(--warning)' }}>
                Pending Face Reviews
              </span>
              <ScanFace size={16} style={{ color: 'var(--warning)' }} />
            </div>
            <div className="text-[28px] font-extrabold">
              {(store.connection.pendingReviewTotal ?? pendingReviews.length).toLocaleString()}
            </div>
            <div className="text-[12px]" style={{ color: 'var(--text-secondary)' }}>
              70%–89% matches awaiting manual Confirm / Reject decision.
            </div>
          </div>
        );

      case 'ecosystem_devices':
        return (
          <div
            key={id}
            onClick={() => onNavigate('Operations Center')}
            className="ps-card p-5 lg:col-span-6 cursor-pointer hover:border-[var(--accent)] transition-colors space-y-3"
          >
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-bold uppercase tracking-wider" style={{ color: 'var(--accent-ink)' }}>
                Ubuntu · Windows · Android Ecosystem
              </span>
              <span className="text-[11px] font-mono" style={{ color: 'var(--text-muted)' }}>
                Contract 1.1.1-ps7.0.0
              </span>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              <div className="p-3 rounded-xl flex items-center gap-3" style={{ backgroundColor: 'var(--bg-elevated)' }}>
                <span className="ps-icon-circle" style={{ backgroundColor: 'var(--bg-input)', color: 'var(--info)' }}>
                  <Smartphone size={16} />
                </span>
                <div className="min-w-0">
                  <div className="font-bold text-[13px] truncate">
                    {store.state.mobileDevices.length} Android Installations
                  </div>
                  <div className="text-[11.5px]" style={{ color: 'var(--text-muted)' }}>
                    M51 Normal + Secure Folder
                  </div>
                </div>
              </div>
              <div className="p-3 rounded-xl flex items-center gap-3" style={{ backgroundColor: 'var(--bg-elevated)' }}>
                <span className="ps-icon-circle" style={{ backgroundColor: 'var(--bg-input)', color: 'var(--accent-ink)' }}>
                  <Cpu size={16} />
                </span>
                <div className="min-w-0">
                  <div className="font-bold text-[13px] truncate">
                    {onlineWorkers.length} / {store.state.workers.length} Workers Online
                  </div>
                  <div className="text-[11.5px]" style={{ color: 'var(--text-muted)' }}>
                    Ubuntu Primary + Windows Laptop
                  </div>
                </div>
              </div>
            </div>
          </div>
        );

      case 'active_tasks':
        return (
          <div
            key={id}
            onClick={() => onNavigate('Task Manager')}
            className="ps-card p-5 lg:col-span-3 cursor-pointer hover:border-[var(--accent)] transition-colors space-y-2"
          >
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-bold uppercase tracking-wider" style={{ color: 'var(--info)' }}>
                Active Tasks
              </span>
              <ListChecks size={16} style={{ color: 'var(--info)' }} />
            </div>
            <div className="text-[26px] font-extrabold">{activeTasks.length}</div>
            <div className="text-[12px]" style={{ color: 'var(--text-muted)' }}>
              {store.state.tasks.length} total jobs in persistent scheduler
            </div>
          </div>
        );

      case 'sync_backup':
        return (
          <div
            key={id}
            onClick={() => onNavigate('Mobile Devices')}
            className="ps-card p-5 lg:col-span-3 cursor-pointer hover:border-[var(--accent)] transition-colors space-y-2"
          >
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-bold uppercase tracking-wider" style={{ color: 'var(--success)' }}>
                Backup &amp; Sync
              </span>
              <RefreshCw size={16} style={{ color: 'var(--success)' }} />
            </div>
            <div className="text-[18px] font-bold">
              {store.state.settings.autoBackupEnabled ? 'Auto-Backup Ready' : 'Manual Sync'}
            </div>
            <div className="text-[12px]" style={{ color: 'var(--text-muted)' }}>
              {store.state.mobileDevices.reduce((a, d) => a + d.pendingUpload, 0)} pending delta items
            </div>
          </div>
        );

      case 'albums_spotlight':
        return (
          <div
            key={id}
            onClick={() => onNavigate('Albums')}
            className="ps-card p-5 lg:col-span-4 cursor-pointer hover:border-[var(--accent)] transition-colors space-y-2.5"
          >
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-bold uppercase tracking-wider" style={{ color: 'var(--text-secondary)' }}>
                Albums Spotlight
              </span>
              <FolderKanban size={15} style={{ color: 'var(--accent-ink)' }} />
            </div>
            <div className="space-y-1.5">
              {store.state.albums.slice(0, 3).map((alb) => (
                <div
                  key={alb.id}
                  className="flex items-center justify-between px-3 py-1.5 rounded-xl text-[12.5px]"
                  style={{ backgroundColor: 'var(--bg-elevated)' }}
                >
                  <span className="font-semibold truncate">{alb.name}</span>
                  <span className="text-[11.5px]" style={{ color: 'var(--accent-ink)' }}>
                    {alb.mediaPaths.length}
                  </span>
                </div>
              ))}
            </div>
          </div>
        );

      case 'storage_usage':
        return (
          <div
            key={id}
            onClick={() => onNavigate('Storage')}
            className="ps-card p-5 lg:col-span-4 cursor-pointer hover:border-[var(--accent)] transition-colors space-y-2"
          >
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-bold uppercase tracking-wider" style={{ color: 'var(--text-secondary)' }}>
                Storage &amp; External Drive
              </span>
              <HardDrive size={16} style={{ color: store.state.settings.driveMounted ? 'var(--success)' : 'var(--error)' }} />
            </div>
            <div className="text-[22px] font-extrabold">{formatMB(totalBytes)}</div>
            <div className="text-[12px]" style={{ color: 'var(--text-muted)' }}>
              Drive: {store.state.settings.driveMounted ? 'Mounted' : 'Disconnected (Safe Offline Mode)'}
            </div>
          </div>
        );

      case 'media_health':
        return (
          <div
            key={id}
            onClick={() => onNavigate('Media Health')}
            className="ps-card p-5 lg:col-span-4 cursor-pointer hover:border-[var(--accent)] transition-colors space-y-2"
          >
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-bold uppercase tracking-wider" style={{ color: 'var(--text-secondary)' }}>
                Media Health
              </span>
              <Activity size={16} style={{ color: healthIssues.length ? 'var(--warning)' : 'var(--success)' }} />
            </div>
            <div className="text-[22px] font-extrabold">
              {healthIssues.length === 0 ? '100% Healthy' : `${healthIssues.length} Needs Repair`}
            </div>
            <div className="text-[12px]" style={{ color: 'var(--text-muted)' }}>
              FFmpeg remux &amp; integrity verification queue
            </div>
          </div>
        );
    }
  };

  return (
    <div className="p-4 h-full overflow-y-auto space-y-4">
      {store.state.settings.runtimeMode === 'preview' && (
        <div
          className="px-4 py-2.5 rounded-2xl border flex flex-wrap items-center justify-between gap-2 text-[12px]"
          style={{
            backgroundColor: 'rgba(245, 184, 65, 0.10)',
            borderColor: 'rgba(245, 184, 65, 0.35)',
            color: 'var(--text-primary)',
          }}
        >
          <span>
            <strong style={{ color: 'var(--warning)' }}>Browser Preview Mode:</strong> Displaying synthetic demo dataset for visual parity &amp; UI development. No personal files or native AI inference are active here.
          </span>
          <button
            className="ps-btn !py-1 !text-[11.5px]"
            onClick={() => store.updateSettings({ runtimeMode: 'native' })}
          >
            Test Native Mode Connection
          </button>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        {visibleCards.map((c) => renderCard(c.id))}
      </div>
    </div>
  );
};
