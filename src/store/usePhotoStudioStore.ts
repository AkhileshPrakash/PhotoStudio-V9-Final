import { useState, useEffect, useCallback, useRef } from 'react';
import {
  MediaItem,
  Album,
  PersonProfile,
  PersonGroup,
  PendingFaceReview,
  AITask,
  ConnectedWorker,
  MobileDevice,
  DuplicateGroup,
  VaultEntry,
  AuditLogEntry,
  AppSettings,
  ModuleConfig,
  DashboardCardConfig,
  BackendConnectionState,
  NavSection,
  DashboardCardId,
  PerformanceProfileId,
  VideoToPictureSettings,
  VideoToPictureMode,
  VideoToPictureOutputFormat,
  VideoToPictureDestination,
  ExtractedPictureCandidate,
  TaskType,
} from '../types';
import {
  applyDesignTokensToDocument,
  DEFAULT_ACCENT_ID,
  DEFAULT_THEME_ID,
} from '../design/tokens';
import { makePhotoArtwork } from '../utils/sampleMedia';
import { PhotoStudioApiClient } from '../api/photostudioClient';

const STORAGE_KEY = 'photostudio_v9_workspace_v2';

export interface PersistedState {
  media: MediaItem[];
  albums: Album[];
  people: PersonProfile[];
  peopleGroups: PersonGroup[];
  pendingReviews: PendingFaceReview[];
  tasks: AITask[];
  workers: ConnectedWorker[];
  mobileDevices: MobileDevice[];
  duplicates: DuplicateGroup[];
  vaultEntries: VaultEntry[];
  vaultVerifier: { saltB64: string; ivB64: string; cipherB64: string } | null;
  onlineTmPasswordSet: boolean;
  onlineTmEnabled: boolean;
  auditLogs: AuditLogEntry[];
  sortingDrafts: Record<string, string>;
  modules: ModuleConfig[];
  dashboardCards: DashboardCardConfig[];
  settings: AppSettings;
}

export function formatV2PTimestampToken(seconds: number): string {
  const safe = Math.max(0, Number.isFinite(seconds) ? seconds : 0);
  const hrs = Math.floor(safe / 3600);
  const mins = Math.floor((safe % 3600) / 60);
  const secs = Math.floor(safe % 60);
  const ms = Math.round((safe - Math.floor(safe)) * 1000);
  return `${String(hrs).padStart(2, '0')}h${String(mins).padStart(2, '0')}m${String(secs).padStart(2, '0')}s${String(ms).padStart(3, '0')}ms`;
}

export function formatV2POutputFilename(params: {
  pattern: string;
  videoName: string;
  timestampSec: number;
  frameNumber: number;
  seq: number;
  ext: VideoToPictureOutputFormat;
  person?: string;
  dateStr?: string;
}): string {
  const cleanPart = (v: string) => v.replace(/[^A-Za-z0-9._-]+/g, '_').replace(/^[._]+|[._]+$/g, '') || 'frame';
  const stem = cleanPart(params.videoName.replace(/\.[^.]+$/, ''));
  const extClean = params.ext.toLowerCase().replace(/^\./, '');
  const dateToken = (params.dateStr || new Date().toISOString().slice(0, 10)).replace(/-/g, '');
  const tokens: Record<string, string> = {
    video: stem,
    timestamp: formatV2PTimestampToken(params.timestampSec),
    frame: String(Math.max(0, Math.round(params.frameNumber))).padStart(6, '0'),
    seq: String(Math.max(1, Math.round(params.seq))).padStart(4, '0'),
    date: dateToken,
    person: params.person ? cleanPart(params.person) : 'unassigned',
    ext: extClean,
  };
  let out = params.pattern || '{video}_{timestamp}_{seq}.{ext}';
  for (const [k, v] of Object.entries(tokens)) {
    out = out.split(`{${k}}`).join(v);
  }
  const baseWithoutExt = out.replace(new RegExp(`\\.${extClean}$`, 'i'), '');
  return `${cleanPart(baseWithoutExt)}.${extClean}`;
}

export function createDefaultV2PSettings(): VideoToPictureSettings {
  return {
    defaultMode: 'time_interval',
    defaultIntervalSec: 2,
    defaultFrameStep: 10,
    defaultFixedCount: 10,
    defaultBestCount: 8,
    defaultFormat: 'jpg',
    jpegQuality: 94,
    webpQuality: 92,
    losslessOutput: false,
    defaultResolution: 'original',
    customMaxWidth: 3840,
    customMaxHeight: 2160,
    preserveAspectRatio: true,
    defaultDestination: 'video_subfolder',
    folderGrouping: 'per_video',
    customDestinationFolder: 'Extracted_Pictures/',
    filenamePattern: '{video}_{timestamp}_{seq}.{ext}',
    skipBlurryFrames: true,
    skipDarkFrames: true,
    skipOverexposedFrames: true,
    skipBlackFrames: true,
    skipDuplicateFrames: true,
    preferSharpFrames: true,
    preferFaces: true,
    minQualityThreshold: 28,
    minTimeGapSec: 0.5,
    sceneSensitivity: 0.3,
    aiSamplingIntervalSec: 1.0,
    maxOutputCount: 200,
    tempCacheLimitMb: 512,
    cpuLimitPercent: 65,
    processingConcurrency: 2,
    hardwareAcceleration: 'auto',
    windowsWorkerMode: 'auto_select',
    autoGalleryIndexing: true,
    reviewBeforeExport: true,
  };
}

export function createDefaultModules(): ModuleConfig[] {
  const list: Array<Omit<ModuleConfig, 'order'>> = [
    { id: 'Home', label: 'Home Bento', group: 'LIBRARY', enabled: true, pinned: true, lockedCore: true },
    { id: 'Photos', label: 'Photos', group: 'LIBRARY', enabled: true, pinned: true, lockedCore: true },
    { id: 'Videos', label: 'Videos', group: 'LIBRARY', enabled: true, pinned: false, lockedCore: false },
    { id: 'Timeline', label: 'Timeline', group: 'LIBRARY', enabled: true, pinned: false, lockedCore: false },
    { id: 'Albums', label: 'Albums', group: 'LIBRARY', enabled: true, pinned: true, lockedCore: false },
    { id: 'People', label: 'People', group: 'LIBRARY', enabled: true, pinned: true, lockedCore: false },
    { id: 'Favourites', label: 'Favourites', group: 'LIBRARY', enabled: true, pinned: false, lockedCore: false },
    { id: 'Folders', label: 'Folders', group: 'LIBRARY', enabled: true, pinned: false, lockedCore: false },
    { id: 'AI Face', label: 'AI Face Review', group: 'AI & ECOSYSTEM', enabled: true, pinned: true, lockedCore: false },
    { id: 'Task Manager', label: 'Task Manager', group: 'AI & ECOSYSTEM', enabled: true, pinned: false, lockedCore: false },
    { id: 'Operations Center', label: 'Operations Center', group: 'AI & ECOSYSTEM', enabled: true, pinned: true, lockedCore: true },
    { id: 'Connected Devices', label: 'Windows Workers', group: 'AI & ECOSYSTEM', enabled: true, pinned: false, lockedCore: false },
    { id: 'Mobile Devices', label: 'Android Sync', group: 'AI & ECOSYSTEM', enabled: true, pinned: false, lockedCore: false },
    { id: 'Online Task Manager', label: 'Online Task Mgr', group: 'AI & ECOSYSTEM', enabled: true, pinned: false, lockedCore: false },
    { id: 'Video to Picture', label: 'Video to Picture', group: 'TOOLS', enabled: true, pinned: true, lockedCore: false },
    { id: 'Editor', label: 'Photo & Video Editor', group: 'TOOLS', enabled: true, pinned: false, lockedCore: false },
    { id: 'Duplicates', label: 'Duplicates', group: 'TOOLS', enabled: true, pinned: false, lockedCore: false },
    { id: 'Media Health', label: 'Media Health', group: 'TOOLS', enabled: true, pinned: false, lockedCore: false },
    { id: 'Trash', label: 'Trash', group: 'TOOLS', enabled: true, pinned: false, lockedCore: true },
    { id: 'Storage', label: 'Storage & Drives', group: 'MANAGEMENT', enabled: true, pinned: false, lockedCore: false },
    { id: 'Private Album', label: 'Private Vault', group: 'MANAGEMENT', enabled: true, pinned: false, lockedCore: true },
    { id: 'Sorting', label: 'AI & Manual Sorting', group: 'MANAGEMENT', enabled: true, pinned: false, lockedCore: false },
    { id: 'Settings', label: 'Settings', group: 'MANAGEMENT', enabled: true, pinned: true, lockedCore: true },
    { id: 'Help', label: 'System & Parity', group: 'MANAGEMENT', enabled: true, pinned: false, lockedCore: false },
  ];
  return list.map((m, idx) => ({ ...m, order: idx }));
}

export function createDefaultDashboardCards(): DashboardCardConfig[] {
  const cards: Array<{ id: DashboardCardId; label: string }> = [
    { id: 'library_overview', label: 'Library Overview' },
    { id: 'recent_media', label: 'Recent Photos & Videos' },
    { id: 'quick_actions', label: 'Quick Actions' },
    { id: 'people_ai', label: 'People & AI Recognition' },
    { id: 'pending_reviews', label: 'Pending Face Reviews' },
    { id: 'albums_spotlight', label: 'Albums Spotlight' },
    { id: 'ecosystem_devices', label: 'Android & Windows Ecosystem' },
    { id: 'active_tasks', label: 'Active AI Tasks' },
    { id: 'sync_backup', label: 'Backup & Sync Status' },
    { id: 'storage_usage', label: 'Storage & External Drive' },
    { id: 'media_health', label: 'Media Health' },
  ];
  return cards.map((c, idx) => ({ ...c, visible: true, order: idx }));
}

function getShellQueryEndpoints(): { controllerUrl?: string; onlineTmPort?: number } {
  if (typeof window === 'undefined' || !window.location?.search) return {};
  try {
    const sp = new URLSearchParams(window.location.search);
    const cp = Number(sp.get('controllerPort') || 0);
    const op = Number(sp.get('onlineTmPort') || 0);
    const out: { controllerUrl?: string; onlineTmPort?: number } = {};
    if (Number.isFinite(cp) && cp >= 1 && cp <= 65535) {
      out.controllerUrl = `https://127.0.0.1:${cp}`;
    }
    if (Number.isFinite(op) && op >= 1 && op <= 65535) {
      out.onlineTmPort = op;
    }
    return out;
  } catch {
    return {};
  }
}

export function createDefaultSettings(): AppSettings {
  const envMode =
    typeof import.meta !== 'undefined' && import.meta.env?.VITE_RUNTIME_MODE === 'native'
      ? 'native'
      : 'preview';
  const queryEp = getShellQueryEndpoints();
  const envBase =
    queryEp.controllerUrl ||
    (typeof import.meta !== 'undefined' && import.meta.env?.VITE_API_BASE_URL) ||
    'https://127.0.0.1:8767';

  return {
    themeId: DEFAULT_THEME_ID,
    followSystemTheme: false,
    accentId: DEFAULT_ACCENT_ID,
    fontFamily: 'jakarta',
    uiScale: 100,
    performanceProfile: 'balanced',
    renderingMode: 'glass_lightweight',
    glassOpacity: 0.78,
    reducedMotion: false,
    density: 'comfortable',
    sidebarCollapsed: false,
    galleryLayout: 'grid',
    thumbnailSize: 190,
    thumbnailQuality: 'balanced',
    defaultTimeScope: 'all',
    gallerySort: 'date_desc',
    showHiddenMedia: false,
    videoHoverPreview: true,
    showMetadataBadges: true,
    slideshowIntervalSec: 4,
    viewerZoomStep: 25,
    viewerShowExifPanel: true,
    editorPreserveOriginal: true,
    editorExportFormat: 'png',
    videoDefaultResolution: '1080p',
    v2p: createDefaultV2PSettings(),
    autoAssignThreshold: 0.9,
    reviewThreshold: 0.7,
    faceMinQualityScore: 0.65,
    aiScanScope: 'incremental',
    aiBackgroundProcessing: true,
    manualOnlyPeopleLock: true,
    maxWorkerThreads: 4,
    cpuLimitPercent: 65,
    ramLimitMb: 2048,
    defaultTaskPriority: 5,
    autoBackupEnabled: true,
    syncDirection: 'bidirectional',
    syncConflictPolicy: 'keep_both',
    transferConcurrency: 2,
    wifiOnlySync: true,
    backupDestination: 'Mobile_Backups/',
    lanDiscoveryEnabled: true,
    controllerUrl: envBase,
    onlineTmPort: queryEp.onlineTmPort ?? 8772,
    controllerBindHost: '127.0.0.1',
    tailscalePrivateOnly: true,
    vaultAutoLockMinutes: 10,
    privateSessionTimeoutMin: 15,
    maskSensitiveThumbnails: true,
    requirePinForVault: true,
    redactLogs: true,
    mediaRootPath: '/media/photostudio/Library',
    dbLocation: '~/.local/share/photostudio/photostudio.db',
    cacheLocation: '~/.cache/photostudio/thumbnails',
    cacheLimitMb: 1024,
    modelDirPath: '~/.local/share/photostudio/models',
    driveMounted: true,
    hardwareAcceleration: true,
    settingsSync: {
      enabled: false,
      syncTheme: true,
      syncAccent: true,
      syncGallerySort: true,
      syncFavourites: true,
      syncAlbumPrefs: true,
      syncDashboard: true,
      syncModuleVisibility: true,
      conflictStrategy: 'newest_wins',
      lastSyncedAt: null,
    },
    startOnLogin: false,
    minimizeToTray: true,
    backgroundController: true,
    desktopNotifications: true,
    fileAssociations: false,
    updateChannel: 'rc',
    runtimeMode: envMode,
    logLevel: 'info',
  };
}

export function buildInitialState(): PersistedState {
  const media: MediaItem[] = [
    {
      id: 1001,
      path: '2026/Summer_Alps/IMG_4102.jpg',
      name: 'IMG_4102.jpg',
      folder: '2026/Summer_Alps',
      kind: 'photo',
      date: '2026-07-14T18:22:10',
      size: 4_820_410,
      width: 4032,
      height: 3024,
      fav: true,
      hidden: false,
      trashDate: null,
      hash: 'e3b0c44298fc1c149afbf4c8996fb924',
      phash: 'a4f8c210e3b97120',
      faces: 0,
      reviewed: true,
      camera: 'Sony A7 IV · 35mm f/1.8',
      location: 'Dolomites, IT',
      src: makePhotoArtwork({
        palette: ['#102230', '#2b4f66', '#C5F568'],
        label: 'Alps Midnight Ridge',
        scene: 'mountain',
        seed: 1,
      }),
      healthStatus: 'ok',
    },
    {
      id: 1002,
      path: '2026/Portraits/DSC_0891.jpg',
      name: 'DSC_0891.jpg',
      folder: '2026/Portraits',
      kind: 'photo',
      date: '2026-08-03T14:09:44',
      size: 5_312_004,
      width: 3840,
      height: 2880,
      fav: true,
      hidden: false,
      trashDate: null,
      hash: '9f86d081884c7d659a2feaa0c55ad015',
      phash: 'b7d21190c401ae33',
      faces: 1,
      reviewed: true,
      camera: 'Fujifilm X-T5 · 56mm f/1.2',
      location: 'Studio North',
      src: makePhotoArtwork({
        palette: ['#152331', '#35536b', '#4FD1F9'],
        label: 'Aarav · Studio Portrait',
        scene: 'portrait',
        seed: 2,
      }),
      healthStatus: 'ok',
    },
    {
      id: 1003,
      path: '2026/Portraits/DSC_0914.jpg',
      name: 'DSC_0914.jpg',
      folder: '2026/Portraits',
      kind: 'photo',
      date: '2026-08-03T14:18:12',
      size: 4_940_220,
      width: 3840,
      height: 2880,
      fav: false,
      hidden: false,
      trashDate: null,
      hash: '4b227777d4dd1fc61c6f884f48641d02',
      phash: 'b7d21190c401ae39',
      faces: 1,
      reviewed: false,
      camera: 'Fujifilm X-T5 · 56mm f/1.2',
      location: 'Studio North',
      src: makePhotoArtwork({
        palette: ['#182635', '#3e5c76', '#C5F568'],
        label: 'Maya · Window Light',
        scene: 'portrait',
        seed: 3,
      }),
      healthStatus: 'ok',
    },
    {
      id: 1004,
      path: '2026/Coastline/PXL_20260911.jpg',
      name: 'PXL_20260911.jpg',
      folder: '2026/Coastline',
      kind: 'photo',
      date: '2026-09-11T17:48:05',
      size: 3_622_118,
      width: 4080,
      height: 3072,
      fav: true,
      hidden: false,
      trashDate: null,
      hash: 'ef2d127de37b942baad06145e54b0c61',
      phash: 'c102ff9481a30041',
      faces: 0,
      reviewed: true,
      camera: 'Samsung Galaxy M51 · 26mm',
      location: 'Kochi Coast',
      src: makePhotoArtwork({
        palette: ['#102533', '#275973', '#4FD1F9'],
        label: 'Ocean Horizon',
        scene: 'coast',
        seed: 4,
      }),
      healthStatus: 'ok',
    },
    {
      id: 1005,
      path: '2026/Coastline/VID_20260911_SURF.mp4',
      name: 'VID_20260911_SURF.mp4',
      folder: '2026/Coastline',
      kind: 'video',
      date: '2026-09-11T18:05:31',
      size: 48_192_000,
      width: 3840,
      height: 2160,
      duration: 42.5,
      fav: false,
      hidden: false,
      trashDate: null,
      hash: '7902699be42c8a8e46fbbb4501726517',
      phash: 'c102ff9481a30999',
      faces: 0,
      reviewed: true,
      camera: 'Sony A7 IV · 4K 60fps',
      src: makePhotoArtwork({
        palette: ['#0f202c', '#1e4259', '#C5F568'],
        label: '4K Surf Clip · 00:42',
        scene: 'coast',
        seed: 5,
      }),
      healthStatus: 'ok',
    },
    {
      id: 1006,
      path: '2025/Tokyo_Night/IMG_8821.jpg',
      name: 'IMG_8821.jpg',
      folder: '2025/Tokyo_Night',
      kind: 'photo',
      date: '2025-11-22T21:14:00',
      size: 6_114_900,
      width: 4200,
      height: 2800,
      fav: true,
      hidden: false,
      trashDate: null,
      hash: '2c624232cdd221771294dfbb310aca00',
      phash: '9912bc74fa023100',
      faces: 2,
      reviewed: true,
      camera: 'Leica Q3 · 28mm f/1.7',
      location: 'Shinjuku, JP',
      src: makePhotoArtwork({
        palette: ['#101827', '#263854', '#C5F568'],
        label: 'Shinjuku Neon Rain',
        scene: 'city',
        seed: 6,
      }),
      healthStatus: 'ok',
    },
    {
      id: 1007,
      path: '2025/Redwoods/IMG_7704.jpg',
      name: 'IMG_7704.jpg',
      folder: '2025/Redwoods',
      kind: 'photo',
      date: '2025-10-04T08:30:19',
      size: 5_441_820,
      width: 4032,
      height: 3024,
      fav: false,
      hidden: false,
      trashDate: null,
      hash: '19581e27de7ced00ff1ce50b2047e7a5',
      phash: '5510de8912bc002a',
      faces: 0,
      reviewed: true,
      camera: 'Sony A7 IV · 24mm f/2.8',
      src: makePhotoArtwork({
        palette: ['#10211c', '#234a3c', '#C5F568'],
        label: 'Morning Mist Pines',
        scene: 'forest',
        seed: 7,
      }),
      healthStatus: 'ok',
    },
    {
      id: 1008,
      path: '2025/Redwoods/IMG_7704_copy.jpg',
      name: 'IMG_7704_copy.jpg',
      folder: '2025/Redwoods',
      kind: 'photo',
      date: '2025-10-04T08:30:19',
      size: 5_441_820,
      width: 4032,
      height: 3024,
      fav: false,
      hidden: false,
      trashDate: null,
      hash: '19581e27de7ced00ff1ce50b2047e7a5',
      phash: '5510de8912bc002a',
      faces: 0,
      reviewed: false,
      camera: 'Sony A7 IV · 24mm f/2.8',
      src: makePhotoArtwork({
        palette: ['#10211c', '#234a3c', '#C5F568'],
        label: 'Morning Mist (Copy)',
        scene: 'forest',
        seed: 7,
      }),
      healthStatus: 'ok',
    },
    {
      id: 1009,
      path: '2026/Studio_Sessions/STUDIO_019.jpg',
      name: 'STUDIO_019.jpg',
      folder: '2026/Studio_Sessions',
      kind: 'photo',
      date: '2026-10-18T11:45:00',
      size: 7_200_400,
      width: 5472,
      height: 3648,
      fav: false,
      hidden: false,
      trashDate: null,
      hash: '6b86b273ff34fce19d6b804eff5a3f57',
      phash: '4490ab1288ef7101',
      faces: 1,
      reviewed: false,
      camera: 'Canon R5 · 85mm f/1.2',
      src: makePhotoArtwork({
        palette: ['#16212c', '#334d66', '#4FD1F9'],
        label: 'Studio Rim Light',
        scene: 'studio',
        seed: 9,
      }),
      healthStatus: 'ok',
    },
    {
      id: 1010,
      path: '2026/Studio_Sessions/VID_BEHIND_SCENES.mp4',
      name: 'VID_BEHIND_SCENES.mp4',
      folder: '2026/Studio_Sessions',
      kind: 'video',
      date: '2026-10-18T12:10:00',
      size: 86_400_120,
      width: 3840,
      height: 2160,
      duration: 94.0,
      fav: false,
      hidden: false,
      trashDate: null,
      hash: 'd4735e3a265e16eee03f59718b9b5d03',
      phash: '4490ab1288ef71ff',
      faces: 2,
      reviewed: false,
      camera: 'Canon R5 · 4K 24fps',
      src: makePhotoArtwork({
        palette: ['#14202b', '#2b4257', '#C5F568'],
        label: 'BTS Reel · 01:34',
        scene: 'studio',
        seed: 10,
      }),
      healthStatus: 'corrupted',
    },
    {
      id: 1011,
      path: '2024/Archive/IMG_1029.jpg',
      name: 'IMG_1029.jpg',
      folder: '2024/Archive',
      kind: 'photo',
      date: '2024-05-19T16:02:11',
      size: 3_190_000,
      width: 3200,
      height: 2400,
      fav: false,
      hidden: false,
      trashDate: '2026-11-30T09:12:00',
      hash: '4e07408562bedb8b60ce05c1decfe3ad',
      phash: '0192ae34bc56de78',
      faces: 0,
      reviewed: true,
      camera: 'Sony A7 III · 50mm',
      src: makePhotoArtwork({
        palette: ['#18222c', '#304457', '#9DAFBE'],
        label: 'Archived Shot',
        scene: 'mountain',
        seed: 11,
      }),
      healthStatus: 'ok',
    },
  ];

  const albums: Album[] = [
    {
      id: 1,
      name: 'Midnight Selects',
      description: 'Curated landscapes and portraits',
      created: '2026-07-15',
      mediaPaths: ['2026/Summer_Alps/IMG_4102.jpg', '2026/Coastline/PXL_20260911.jpg', '2026/Portraits/DSC_0891.jpg'],
    },
    {
      id: 2,
      name: 'Urban Nights',
      description: 'Low-light street photography',
      created: '2025-11-24',
      mediaPaths: ['2025/Tokyo_Night/IMG_8821.jpg'],
    },
    {
      id: 3,
      name: 'Client Delivery — Oct',
      description: 'Studio sessions ready for review',
      created: '2026-10-19',
      mediaPaths: ['2026/Studio_Sessions/STUDIO_019.jpg', '2026/Studio_Sessions/VID_BEHIND_SCENES.mp4'],
    },
  ];

  const people: PersonProfile[] = [
    {
      personId: 1,
      name: 'Aarav',
      color: '#C5F568',
      coverPath: '2026/Portraits/DSC_0891.jpg',
      verifiedRefs: 4,
      refVersion: 2,
      lastScanAt: '2026-12-06T22:15:00',
      subscribed: true,
      mediaPaths: ['2026/Portraits/DSC_0891.jpg', '2025/Tokyo_Night/IMG_8821.jpg'],
      rejectedPaths: [],
    },
    {
      personId: 2,
      name: 'Maya',
      color: '#4FD1F9',
      coverPath: '2026/Portraits/DSC_0914.jpg',
      verifiedRefs: 3,
      refVersion: 1,
      lastScanAt: '2026-12-06T22:30:00',
      subscribed: false,
      mediaPaths: ['2026/Portraits/DSC_0914.jpg'],
      rejectedPaths: [],
    },
    {
      personId: 3,
      name: 'Elena',
      color: '#34D399',
      coverPath: '2026/Studio_Sessions/STUDIO_019.jpg',
      verifiedRefs: 2,
      refVersion: 1,
      lastScanAt: null,
      subscribed: false,
      mediaPaths: [],
      rejectedPaths: [],
    },
  ];

  const pendingReviews: PendingFaceReview[] = [
    {
      id: 1,
      personName: 'Maya',
      path: '2025/Tokyo_Night/IMG_8821.jpg',
      confidence: 0.84,
      matchStatus: 'pending_review',
      bbox: { x: 280, y: 140, w: 180, h: 180 },
      qualityStatus: 'ok',
    },
    {
      id: 2,
      personName: 'Elena',
      path: '2026/Studio_Sessions/STUDIO_019.jpg',
      confidence: 0.79,
      matchStatus: 'pending_review',
      bbox: { x: 310, y: 130, w: 190, h: 190 },
      qualityStatus: 'ok',
    },
    {
      id: 3,
      personName: 'Aarav',
      path: '2026/Studio_Sessions/STUDIO_019.jpg',
      confidence: 0.73,
      matchStatus: 'pending_review',
      bbox: { x: 310, y: 130, w: 190, h: 190 },
      qualityStatus: 'unclear',
    },
  ];

  const tasks: AITask[] = [
    {
      taskId: 'tsk-901',
      personId: 1,
      personName: 'Aarav',
      taskType: 'person_scan',
      priority: 8,
      createdAt: '2026-12-06T22:00:00',
      scheduledStart: null,
      executionDevice: 'Ubuntu Main PC (i3-10100 · YuNet+SFace)',
      status: 'Completed with Pending Review',
      totalWork: 10,
      completedWork: 10,
      failedWork: 0,
      pendingReviewCount: 1,
      profileVersion: 2,
      modelVersion: 'yunet_2023mar + sface_2021dec',
    },
    {
      taskId: 'tsk-902',
      personId: 2,
      personName: 'Maya',
      taskType: 'person_scan',
      priority: 6,
      createdAt: '2026-12-06T22:20:00',
      scheduledStart: null,
      executionDevice: 'Windows-Laptop-Worker-01',
      status: 'Completed with Pending Review',
      totalWork: 10,
      completedWork: 10,
      failedWork: 0,
      pendingReviewCount: 1,
      profileVersion: 1,
      modelVersion: 'yunet_2023mar + sface_2021dec',
    },
    {
      taskId: 'tsk-903',
      personId: 3,
      personName: 'Elena',
      taskType: 'person_scan',
      priority: 5,
      createdAt: '2026-12-07T06:10:00',
      scheduledStart: '2026-12-07T23:00:00',
      executionDevice: 'Ubuntu Main PC',
      status: 'Queued',
      totalWork: 10,
      completedWork: 0,
      failedWork: 0,
      pendingReviewCount: 0,
      profileVersion: 1,
      modelVersion: 'yunet_2023mar + sface_2021dec',
    },
  ];

  const workers: ConnectedWorker[] = [
    {
      deviceId: 'wrk-ubuntu-main',
      name: 'Ubuntu Primary Controller',
      platform: 'Linux',
      cpuModel: 'Intel Core i3-10100 (4C/8T)',
      cpuPercent: 14,
      ramUsedGb: 3.1,
      ramTotalGb: 8.0,
      threads: 4,
      status: 'online',
      approved: true,
      lastHeartbeat: '2026-12-07T08:10:00',
      jobsCompleted: 148,
      ed25519Fingerprint: 'SHA256:9fA2cE10...7bE1',
    },
    {
      deviceId: 'wrk-win-laptop',
      name: 'Windows-Laptop-Worker-01',
      platform: 'Windows',
      cpuModel: 'Windows Laptop · ONNX Runtime',
      cpuPercent: 22,
      ramUsedGb: 5.4,
      ramTotalGb: 16.0,
      threads: 8,
      status: 'online',
      approved: true,
      lastHeartbeat: '2026-12-07T08:09:42',
      jobsCompleted: 642,
      ed25519Fingerprint: 'SHA256:4c88fB91...d20A',
      macAddress: 'A4:BB:6D:91:22:10',
    },
    {
      deviceId: 'wrk-win-pending',
      name: 'Windows-Guest-Node',
      platform: 'Windows',
      cpuModel: 'Intel Core i5',
      cpuPercent: 0,
      ramUsedGb: 0,
      ramTotalGb: 8.0,
      threads: 4,
      status: 'pending_approval',
      approved: false,
      lastHeartbeat: '2026-12-07T07:55:10',
      jobsCompleted: 0,
      ed25519Fingerprint: 'SHA256:71dE03ab...90F4',
    },
  ];

  const mobileDevices: MobileDevice[] = [
    {
      deviceId: 'mob_m51_normal',
      name: 'Samsung Galaxy M51',
      model: 'SM-M515F · Android 12 (API 31)',
      installationType: 'normal',
      appVersion: '0.2.0-rc2 (vc 3)',
      pairedAt: '2026-09-01T10:12:00',
      lastSyncAt: '2026-12-07T08:02:12',
      syncedCount: 1420,
      pendingUpload: 3,
      privateAuthorized: false,
      status: 'connected',
    },
    {
      deviceId: 'mob_m51_secure',
      name: 'Samsung M51 (Secure Folder)',
      model: 'SM-M515F · Isolated Installation',
      installationType: 'secure_folder',
      appVersion: '0.2.0-rc2 (vc 3)',
      pairedAt: '2026-09-05T14:40:00',
      lastSyncAt: '2026-12-06T21:18:00',
      syncedCount: 64,
      pendingUpload: 0,
      privateAuthorized: true,
      status: 'idle',
    },
  ];

  const duplicates: DuplicateGroup[] = [
    {
      groupId: 1,
      reason: 'exact_sha256',
      similarity: 100,
      paths: ['2025/Redwoods/IMG_7704.jpg', '2025/Redwoods/IMG_7704_copy.jpg'],
      keptPath: '2025/Redwoods/IMG_7704.jpg',
      ignored: false,
    },
  ];

  const auditLogs: AuditLogEntry[] = [
    {
      id: 'aud-1',
      ts: '2026-12-07T08:02:12',
      actor: 'mob_m51_normal',
      action: 'sync_diff_completed',
      target: '/api/mobile/v1/sync/diff',
      ip: 'LAN-TLS',
    },
    {
      id: 'aud-2',
      ts: '2026-12-06T22:30:05',
      actor: 'wrk-win-laptop',
      action: 'lease_complete',
      target: 'tsk-902 (Maya)',
      ip: 'LAN-TLS',
    },
  ];

  const peopleGroups: PersonGroup[] = [
    {
      id: 1,
      group_id: 'grp_demo_studio',
      name: 'Studio Team',
      person_ids: [1, 2],
      sub_album_count: 0,
      members: [
        { group_id: 'grp_demo_studio', member_type: 'person', member_name: 'Aarav' },
        { group_id: 'grp_demo_studio', member_type: 'person', member_name: 'Maya' },
      ],
    },
  ];

  return {
    media,
    albums,
    people,
    peopleGroups,
    pendingReviews,
    tasks,
    workers,
    mobileDevices,
    duplicates,
    vaultEntries: [],
    vaultVerifier: null,
    onlineTmPasswordSet: false,
    onlineTmEnabled: true,
    auditLogs,
    sortingDrafts: {},
    modules: createDefaultModules(),
    dashboardCards: createDefaultDashboardCards(),
    settings: createDefaultSettings(),
  };
}

export function getPerformanceProfilePatch(profileId: PerformanceProfileId): Partial<AppSettings> {
  switch (profileId) {
    case 'battery_saver':
      return {
        performanceProfile: 'battery_saver',
        renderingMode: 'opaque_performance',
        reducedMotion: true,
        thumbnailQuality: 'fast',
        videoHoverPreview: false,
        maxWorkerThreads: 2,
        cpuLimitPercent: 40,
        ramLimitMb: 1024,
        cacheLimitMb: 512,
      };
    case 'smooth_ui':
      return {
        performanceProfile: 'smooth_ui',
        renderingMode: 'glass_lightweight',
        reducedMotion: false,
        thumbnailQuality: 'balanced',
        videoHoverPreview: true,
        maxWorkerThreads: 2,
        cpuLimitPercent: 50,
        ramLimitMb: 1536,
        cacheLimitMb: 768,
      };
    case 'balanced':
    case 'automatic':
      return {
        performanceProfile: profileId,
        renderingMode: 'glass_lightweight',
        reducedMotion: false,
        thumbnailQuality: 'balanced',
        videoHoverPreview: true,
        maxWorkerThreads: 4,
        cpuLimitPercent: 65,
        ramLimitMb: 2048,
        cacheLimitMb: 1024,
      };
    case 'maximum_processing':
      return {
        performanceProfile: 'maximum_processing',
        renderingMode: 'glass_balanced',
        reducedMotion: false,
        thumbnailQuality: 'high',
        videoHoverPreview: true,
        maxWorkerThreads: 6,
        cpuLimitPercent: 85,
        ramLimitMb: 3072,
        cacheLimitMb: 2048,
      };
    case 'custom':
    default:
      return { performanceProfile: 'custom' };
  }
}

export function validateSettingsPatch(patch: Partial<AppSettings>): Partial<AppSettings> {
  const clean: Partial<AppSettings> = { ...patch };
  if (clean.uiScale !== undefined) clean.uiScale = Math.max(90, Math.min(120, clean.uiScale));
  if (clean.glassOpacity !== undefined) clean.glassOpacity = Math.max(0.55, Math.min(1, clean.glassOpacity));
  if (clean.thumbnailSize !== undefined) clean.thumbnailSize = Math.max(140, Math.min(280, clean.thumbnailSize));
  if (clean.autoAssignThreshold !== undefined)
    clean.autoAssignThreshold = Math.max(0.8, Math.min(0.98, clean.autoAssignThreshold));
  if (clean.reviewThreshold !== undefined)
    clean.reviewThreshold = Math.max(0.6, Math.min(0.85, clean.reviewThreshold));
  if (clean.cpuLimitPercent !== undefined)
    clean.cpuLimitPercent = Math.max(15, Math.min(100, clean.cpuLimitPercent));
  if (clean.ramLimitMb !== undefined)
    clean.ramLimitMb = Math.max(512, Math.min(16384, clean.ramLimitMb));
  if (clean.maxWorkerThreads !== undefined)
    clean.maxWorkerThreads = Math.max(1, Math.min(32, clean.maxWorkerThreads));
  if (clean.vaultAutoLockMinutes !== undefined)
    clean.vaultAutoLockMinutes = Math.max(1, Math.min(120, clean.vaultAutoLockMinutes));
  if (clean.slideshowIntervalSec !== undefined)
    clean.slideshowIntervalSec = Math.max(2, Math.min(30, clean.slideshowIntervalSec));
  // Enforce invariant: People auto-merge is permanently prohibited
  clean.manualOnlyPeopleLock = true;
  return clean;
}

export function loadState(): PersistedState {
  try {
    const defaults = buildInitialState();
    const queryEp = getShellQueryEndpoints();
    const isStaleLocal8765 = (url?: string) =>
      url === 'https://127.0.0.1:8765' || url === 'https://localhost:8765';
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) {
      if (defaults.settings.runtimeMode === 'native') {
        return {
          ...defaults,
          media: [],
          albums: [],
          people: [],
          peopleGroups: [],
          pendingReviews: [],
          tasks: [],
          workers: [],
          mobileDevices: [],
          duplicates: [],
          auditLogs: [],
        };
      }
      return defaults;
    }
    const parsed = JSON.parse(raw) as Partial<PersistedState>;
    const mergedModules =
      Array.isArray(parsed.modules) && parsed.modules.length === defaults.modules.length
        ? parsed.modules
        : defaults.modules;
    const mergedCards =
      Array.isArray(parsed.dashboardCards) && parsed.dashboardCards.length === defaults.dashboardCards.length
        ? parsed.dashboardCards
        : defaults.dashboardCards;
    return {
      ...defaults,
      ...parsed,
      peopleGroups: Array.isArray(parsed.peopleGroups) ? parsed.peopleGroups : defaults.peopleGroups,
      modules: mergedModules,
      dashboardCards: mergedCards,
      settings: {
        ...defaults.settings,
        ...(parsed.settings ?? {}),
        ...(queryEp.controllerUrl &&
        (!parsed.settings?.controllerUrl || isStaleLocal8765(parsed.settings.controllerUrl))
          ? { controllerUrl: queryEp.controllerUrl }
          : {}),
        ...(queryEp.onlineTmPort &&
        (!parsed.settings?.onlineTmPort || parsed.settings.onlineTmPort === 8770)
          ? { onlineTmPort: queryEp.onlineTmPort }
          : {}),
        v2p: {
          ...defaults.settings.v2p,
          ...(parsed.settings?.v2p ?? {}),
        },
        settingsSync: {
          ...defaults.settings.settingsSync,
          ...(parsed.settings?.settingsSync ?? {}),
        },
        manualOnlyPeopleLock: true,
      },
    };
  } catch {
    return buildInitialState();
  }
}

function mapBackendTask(t: Record<string, unknown>): AITask {
  const status = String(t.status || 'Queued') as AITask['status'];
  return {
    taskId: String(t.task_id ?? t.taskId ?? ''),
    personId: Number(t.person_id ?? t.personId ?? 0),
    personName: String(t.person_name ?? t.personName ?? ''),
    taskType: String(t.task_type ?? t.taskType ?? 'person_scan'),
    priority: Number(t.priority ?? 5),
    createdAt: String(t.created_at ?? t.createdAt ?? ''),
    scheduledStart: t.scheduled_start != null ? String(t.scheduled_start) : null,
    executionDevice: String(t.execution_device ?? t.executionDevice ?? 'local_cpu'),
    status,
    totalWork: Number(t.total_work ?? t.totalWork ?? 0),
    completedWork: Number(t.completed_work ?? t.completedWork ?? 0),
    failedWork: Number(t.failed_work ?? t.failedWork ?? 0),
    pendingReviewCount: Number(t.pending_review_count ?? t.pendingReviewCount ?? 0),
    profileVersion: Number(t.profile_version ?? t.profileVersion ?? 1),
    modelVersion: String(t.model_version ?? t.modelVersion ?? 'yunet_2023mar + sface_2021dec'),
    currentStage: t.stage != null ? String(t.stage) : undefined,
    currentFile: t.current_file != null ? String(t.current_file) : undefined,
    errorInfo: t.error_info != null ? String(t.error_info) : null,
    speedFps: t.speed_fps != null ? Number(t.speed_fps) : undefined,
    etaSec: t.eta_sec != null ? Number(t.eta_sec) : undefined,
    elapsedSec: t.elapsed_sec != null ? Number(t.elapsed_sec) : undefined,
    scopeJson: t.scope_json != null ? String(t.scope_json) : null,
  };
}

export function usePhotoStudioStore() {
  const [state, setState] = useState<PersistedState>(loadState);
  const [credentials, setCredentials] = useState<{ deviceId?: string; authToken?: string }>({});
  const [lastReviewAuditId, setLastReviewAuditId] = useState<string | null>(null);
  const [connection, setConnection] = useState<BackendConnectionState>(() => ({
    status: state.settings.runtimeMode === 'native' ? 'connecting' : 'preview_mode',
    controllerVersion: null,
    apiVersion: null,
    lastCheckedAt: null,
    errorMessage: null,
  }));

  const isNativeConnected = state.settings.runtimeMode === 'native' && connection.status === 'connected';
  const getClient = useCallback(
    () =>
      new PhotoStudioApiClient({
        baseUrl: state.settings.controllerUrl,
        deviceId: credentials.deviceId,
        authToken: credentials.authToken,
      }),
    [state.settings.controllerUrl, credentials.deviceId, credentials.authToken]
  );

  useEffect(() => {
    try {
      const toPersist =
        state.settings.runtimeMode === 'native'
          ? {
              settings: state.settings,
              modules: state.modules,
              dashboardCards: state.dashboardCards,
            }
          : state;
      localStorage.setItem(STORAGE_KEY, JSON.stringify(toPersist));
    } catch {
      // Ignore quota exceeded in browser preview
    }
  }, [state]);

  useEffect(() => {
    applyDesignTokensToDocument({
      themeId: state.settings.themeId,
      followSystemTheme: state.settings.followSystemTheme,
      accentId: state.settings.accentId,
      renderingMode: state.settings.renderingMode,
      glassOpacity: state.settings.glassOpacity,
      reducedMotion: state.settings.reducedMotion,
      uiScale: state.settings.uiScale,
      density: state.settings.density,
      fontFamily: state.settings.fontFamily,
    });
  }, [
    state.settings.themeId,
    state.settings.followSystemTheme,
    state.settings.accentId,
    state.settings.renderingMode,
    state.settings.glassOpacity,
    state.settings.reducedMotion,
    state.settings.uiScale,
    state.settings.density,
    state.settings.fontFamily,
  ]);

  const probeBackend = useCallback(async (urlOverride?: string) => {
    const targetUrl = urlOverride ?? state.settings.controllerUrl;
    if (state.settings.runtimeMode === 'preview' && !urlOverride) {
      setConnection({
        status: 'preview_mode',
        controllerVersion: null,
        apiVersion: null,
        lastCheckedAt: new Date().toISOString().slice(0, 19),
        errorMessage: null,
      });
      return false;
    }

    setConnection((c) => ({ ...c, status: 'connecting', errorMessage: null }));
    const client = new PhotoStudioApiClient({ baseUrl: targetUrl });
    try {
      const health = await client.checkHealth();
      const boot = await client.bootstrapDesktopSession();
      setCredentials({ deviceId: boot.device_id, authToken: boot.auth_token });
      const snap = await client.getLibrarySnapshot(50000, undefined, true);
      let backendUiPrefs: Partial<AppSettings> = {};
      try {
        const up = await client.getDesktopUiPrefs();
        if (up && up.prefs && typeof up.prefs === 'object') {
          backendUiPrefs = validateSettingsPatch(up.prefs as Partial<AppSettings>);
        }
      } catch {
        // Optional endpoint on older controllers
      }

      const rawMedia = Array.isArray(snap.media) ? (snap.media as Array<Record<string, unknown>>) : [];
      const hydratedMedia: MediaItem[] = rawMedia.map((m) => {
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
          src: client.getThumbnailUrl(id, 256),
          streamSrc: client.getMediaStreamUrl(id),
          healthStatus: (m.healthStatus as MediaItem['healthStatus']) || 'unchecked',
        };
      });

      const hydratedAlbums = Array.isArray(snap.albums) ? (snap.albums as Album[]) : [];
      const hydratedPeople = Array.isArray(snap.people) ? (snap.people as PersonProfile[]) : [];
      const hydratedGroups = Array.isArray(snap.peopleGroups) ? (snap.peopleGroups as PersonGroup[]) : [];
      const hydratedReviews = Array.isArray(snap.pendingReviews)
        ? (snap.pendingReviews as PendingFaceReview[])
        : [];
      const hydratedTasks = Array.isArray(snap.tasks)
        ? (snap.tasks as Array<Record<string, unknown>>).map(mapBackendTask)
        : [];
      const hydratedDups = Array.isArray(snap.duplicates) ? (snap.duplicates as DuplicateGroup[]) : [];
      const hydratedDrafts =
        snap.sortingDrafts && typeof snap.sortingDrafts === 'object'
          ? (snap.sortingDrafts as Record<string, string>)
          : {};
      const hydratedWorkers = Array.isArray(snap.workers) ? (snap.workers as ConnectedWorker[]) : [];
      const hydratedMobile = Array.isArray(snap.mobileDevices) ? (snap.mobileDevices as MobileDevice[]) : [];
      const rawStorage = (snap.storage && typeof snap.storage === 'object' ? snap.storage : null) as Record<string, unknown> | null;
      const storageInfo = rawStorage
        ? {
            totalBytes: Number(rawStorage.total_bytes || 0),
            freeBytes: Number(rawStorage.free_bytes || 0),
            usedBytes: Number(rawStorage.used_bytes || 0),
            libraryRoot: String(rawStorage.library_root || ''),
          }
        : undefined;
      const safePreviewMode = Boolean(snap.safePreviewMode ?? (boot as Record<string, unknown>).safe_preview_mode);
      const functionalTestMode = Boolean(snap.functionalTestMode);
      const operatingMode = (snap.operatingMode as BackendConnectionState['operatingMode']) ||
        (functionalTestMode ? 'functional_test' : safePreviewMode ? 'readonly_preview' : 'standard');
      const driveMounted = snap.driveMounted !== undefined ? Boolean(snap.driveMounted) : true;
      const pendingReviewTotal = Number(snap.pendingReviewTotal ?? hydratedReviews.length);
      const pendingReviewCountsByPerson =
        snap.pendingReviewCountsByPerson && typeof snap.pendingReviewCountsByPerson === 'object'
          ? (snap.pendingReviewCountsByPerson as Record<string, number>)
          : {};
      const faceEmbeddingsCount = Number(snap.faceEmbeddingsCount ?? 0);

      setState((prev) => ({
        ...prev,
        media: hydratedMedia,
        albums: hydratedAlbums,
        people: hydratedPeople,
        peopleGroups: hydratedGroups,
        pendingReviews: hydratedReviews,
        tasks: hydratedTasks,
        workers: hydratedWorkers,
        mobileDevices: hydratedMobile,
        onlineTmEnabled: Boolean(snap.onlineTmEnabled ?? prev.onlineTmEnabled),
        duplicates: hydratedDups,
        sortingDrafts: hydratedDrafts,
        settings: {
          ...prev.settings,
          ...backendUiPrefs,
          mediaRootPath: boot.media_root || prev.settings.mediaRootPath,
          driveMounted,
        },
      }));

      setConnection({
        status: 'connected',
        controllerVersion: boot.controller_version || health.controller_version || health.version || '9.0.0',
        apiVersion: boot.api_version || health.api_version || 'v1',
        lastCheckedAt: new Date().toISOString().slice(0, 19),
        errorMessage: null,
        operatingMode,
        safePreviewMode,
        functionalTestMode,
        externalMediaReadOnly: Boolean(snap.externalMediaReadOnly ?? true),
        isolatedDbPath: snap.isolatedDbPath ? String(snap.isolatedDbPath) : null,
        backupExists: Boolean(snap.backupExists),
        backupUpdatedAt: snap.backupUpdatedAt ? String(snap.backupUpdatedAt) : null,
        v9OutputDir: snap.v9OutputDir ? String(snap.v9OutputDir) : null,
        driveMounted,
        pendingReviewTotal,
        pendingReviewCountsByPerson,
        faceEmbeddingsCount,
        storageInfo,
      });
      return true;
    } catch (err) {
      setConnection({
        status: 'disconnected',
        controllerVersion: null,
        apiVersion: null,
        lastCheckedAt: new Date().toISOString().slice(0, 19),
        errorMessage:
          err instanceof Error
            ? err.message
            : 'Python controller unreachable. Ensure Ubuntu/local controller is running.',
      });
      return false;
    }
  }, [state.settings.controllerUrl, state.settings.runtimeMode]);

  useEffect(() => {
    if (state.settings.runtimeMode === 'native') {
      void probeBackend(state.settings.controllerUrl);
    } else {
      setConnection({
        status: 'preview_mode',
        controllerVersion: null,
        apiVersion: null,
        lastCheckedAt: new Date().toISOString().slice(0, 19),
        errorMessage: null,
      });
    }
  }, [state.settings.runtimeMode, state.settings.controllerUrl, probeBackend]);

  const updateSettings = useCallback((patch: Partial<AppSettings>) => {
    const clean = validateSettingsPatch(patch);
    setState((s) => ({
      ...s,
      settings: {
        ...s.settings,
        ...clean,
        v2p: patch.v2p ? { ...s.settings.v2p, ...patch.v2p } : s.settings.v2p,
        settingsSync: patch.settingsSync
          ? { ...s.settings.settingsSync, ...patch.settingsSync }
          : s.settings.settingsSync,
      },
    }));
    const uiPrefKeys = [
      'themeId', 'accentId', 'followSystemTheme', 'renderingMode',
      'glassOpacity', 'reducedMotion', 'uiScale', 'density',
      'fontFamily', 'gridColumns', 'thumbnailSize', 'layoutMode',
    ] as const;
    const uiPatch: Record<string, unknown> = {};
    for (const k of uiPrefKeys) {
      if (k in clean) uiPatch[k] = (clean as Record<string, unknown>)[k];
    }
    if (Object.keys(uiPatch).length > 0 && state.settings.runtimeMode === 'native') {
      void getClient().saveDesktopUiPrefs(uiPatch).catch(() => undefined);
    }
  }, [state.settings.runtimeMode, getClient]);

  const updateV2PSettings = useCallback((patch: Partial<VideoToPictureSettings>) => {
    setState((s) => ({
      ...s,
      settings: {
        ...s.settings,
        v2p: {
          ...s.settings.v2p,
          ...patch,
          jpegQuality:
            patch.jpegQuality !== undefined
              ? Math.max(1, Math.min(100, patch.jpegQuality))
              : s.settings.v2p.jpegQuality,
          webpQuality:
            patch.webpQuality !== undefined
              ? Math.max(1, Math.min(100, patch.webpQuality))
              : s.settings.v2p.webpQuality,
          maxOutputCount:
            patch.maxOutputCount !== undefined
              ? Math.max(1, Math.min(2000, patch.maxOutputCount))
              : s.settings.v2p.maxOutputCount,
        },
      },
    }));
  }, []);

  const applyPerformanceProfile = useCallback(
    (profileId: PerformanceProfileId) => {
      const patch = getPerformanceProfilePatch(profileId);
      setState((s) => ({
        ...s,
        settings: {
          ...s.settings,
          ...patch,
        },
      }));
      if (state.settings.runtimeMode === 'native' && credentials.authToken) {
        const backendId =
          profileId === 'automatic'
            ? 'auto'
            : profileId === 'maximum_processing'
            ? 'max_processing'
            : profileId;
        const client = new PhotoStudioApiClient({
          baseUrl: state.settings.controllerUrl,
          deviceId: credentials.deviceId,
          authToken: credentials.authToken,
        });
        void client
          .setPerfProfile({
            profile: backendId,
            cvThreads: Math.max(1, Math.min(4, Math.ceil((patch.maxWorkerThreads ?? 2) / 2))),
            workerConcurrency: patch.maxWorkerThreads ?? 2,
            thumbDecodeDim: patch.cacheLimitMb && patch.cacheLimitMb < 768 ? 256 : 320,
          })
          .catch(() => undefined);
      }
    },
    [state.settings.runtimeMode, state.settings.controllerUrl, credentials.deviceId, credentials.authToken]
  );

  const resetSettingsToDefault = useCallback(() => {
    setState((s) => ({
      ...s,
      settings: createDefaultSettings(),
      modules: createDefaultModules(),
      dashboardCards: createDefaultDashboardCards(),
    }));
  }, []);

  const exportSettingsJson = useCallback(() => {
    // Never export raw passwords, tokens, or vault keys
    const payload = {
      schemaVersion: 'photostudio-settings-v1',
      exportedAt: new Date().toISOString(),
      settings: state.settings,
      modules: state.modules,
      dashboardCards: state.dashboardCards,
    };
    return JSON.stringify(payload, null, 2);
  }, [state.settings, state.modules, state.dashboardCards]);

  const importSettingsJson = useCallback((rawJson: string): { ok: boolean; error?: string } => {
    try {
      const parsed = JSON.parse(rawJson);
      if (!parsed || typeof parsed !== 'object' || !parsed.settings) {
        return { ok: false, error: 'Invalid PhotoStudio settings JSON file' };
      }
      const clean = validateSettingsPatch(parsed.settings);
      setState((s) => {
        const defaults = createDefaultModules();
        const lockedIds = new Set(defaults.filter((m) => m.lockedCore).map((m) => m.id));
        const nextModules = Array.isArray(parsed.modules)
          ? (parsed.modules as ModuleConfig[]).map((m) =>
              lockedIds.has(m.id) ? { ...m, lockedCore: true, enabled: true } : m
            )
          : s.modules;
        return {
          ...s,
          settings: { ...s.settings, ...clean },
          modules: nextModules,
          dashboardCards: Array.isArray(parsed.dashboardCards) ? parsed.dashboardCards : s.dashboardCards,
        };
      });
      return { ok: true };
    } catch {
      return { ok: false, error: 'Failed to parse JSON' };
    }
  }, []);

  // Module customization (23 modules)
  const toggleModuleEnabled = useCallback((id: NavSection) => {
    setState((s) => ({
      ...s,
      modules: s.modules.map((m) =>
        m.id === id && !m.lockedCore ? { ...m, enabled: !m.enabled } : m
      ),
    }));
  }, []);

  const toggleModulePinned = useCallback((id: NavSection) => {
    setState((s) => ({
      ...s,
      modules: s.modules.map((m) => (m.id === id ? { ...m, pinned: !m.pinned } : m)),
    }));
  }, []);

  const moveModuleOrder = useCallback((id: NavSection, direction: -1 | 1) => {
    setState((s) => {
      const sorted = [...s.modules].sort((a, b) => a.order - b.order);
      const idx = sorted.findIndex((m) => m.id === id);
      const target = idx + direction;
      if (idx < 0 || target < 0 || target >= sorted.length) return s;
      const copy = [...sorted];
      const [item] = copy.splice(idx, 1);
      copy.splice(target, 0, item);
      return { ...s, modules: copy.map((m, i) => ({ ...m, order: i })) };
    });
  }, []);

  const resetModulesDefault = useCallback(() => {
    setState((s) => ({ ...s, modules: createDefaultModules() }));
  }, []);

  // Bento dashboard card customization
  const toggleDashboardCard = useCallback((id: DashboardCardId) => {
    setState((s) => ({
      ...s,
      dashboardCards: s.dashboardCards.map((c) => (c.id === id ? { ...c, visible: !c.visible } : c)),
    }));
  }, []);

  const moveDashboardCard = useCallback((id: DashboardCardId, direction: -1 | 1) => {
    setState((s) => {
      const sorted = [...s.dashboardCards].sort((a, b) => a.order - b.order);
      const idx = sorted.findIndex((c) => c.id === id);
      const target = idx + direction;
      if (idx < 0 || target < 0 || target >= sorted.length) return s;
      const copy = [...sorted];
      const [item] = copy.splice(idx, 1);
      copy.splice(target, 0, item);
      return { ...s, dashboardCards: copy.map((c, i) => ({ ...c, order: i })) };
    });
  }, []);

  const importFiles = useCallback(async (files: FileList) => {
    const added: MediaItem[] = [];
    const now = new Date().toISOString().slice(0, 19);
    const baseId = Date.now();

    for (let i = 0; i < files.length; i++) {
      const file = files[i];
      const isVideo = file.type.startsWith('video/');
      const isImage = file.type.startsWith('image/');
      if (!isVideo && !isImage) continue;

      const src = await new Promise<string>((resolve) => {
        if (isVideo) {
          resolve(URL.createObjectURL(file));
        } else {
          const reader = new FileReader();
          reader.onload = () => resolve(String(reader.result || ''));
          reader.readAsDataURL(file);
        }
      });

      const folder = `Imported/${now.slice(0, 7)}`;
      const path = `${folder}/${file.name}`;
      added.push({
        id: baseId + i,
        path,
        name: file.name,
        folder,
        kind: isVideo ? 'video' : 'photo',
        date: file.lastModified ? new Date(file.lastModified).toISOString().slice(0, 19) : now,
        size: file.size,
        width: 1920,
        height: 1080,
        duration: isVideo ? 15 : undefined,
        fav: false,
        hidden: false,
        trashDate: null,
        hash: `${file.size}-${file.name}`,
        phash: `${file.size.toString(16).padStart(8, '0')}`,
        faces: 0,
        reviewed: false,
        camera: 'Preview Local Import',
        src,
        healthStatus: 'ok',
      });
    }

    if (added.length > 0) {
      setState((s) => {
        const existingPaths = new Set(s.media.map((m) => m.path));
        const unique = added.filter((a) => !existingPaths.has(a.path));
        return { ...s, media: [...unique, ...s.media] };
      });
    }
    return added.length;
  }, []);

  const setOperatingMode = useCallback(
    async (operatingMode: 'readonly_preview' | 'functional_test', confirm = false) => {
      if (!isNativeConnected) {
        return { ok: false, error: 'Native Python controller is not connected' };
      }
      try {
        const res = await getClient().setOperatingMode(operatingMode, confirm);
        setConnection((c) => ({
          ...c,
          operatingMode: (res.operatingMode as BackendConnectionState['operatingMode']) || operatingMode,
          safePreviewMode: Boolean(res.safePreviewMode),
          functionalTestMode: Boolean(res.functionalTestMode),
          externalMediaReadOnly: Boolean(res.externalMediaReadOnly ?? true),
          backupExists: Boolean(res.backupExists),
          backupUpdatedAt: res.backupUpdatedAt ? String(res.backupUpdatedAt) : c.backupUpdatedAt,
          isolatedDbPath: res.isolatedDbPath ? String(res.isolatedDbPath) : c.isolatedDbPath,
          v9OutputDir: res.v9OutputDir ? String(res.v9OutputDir) : c.v9OutputDir,
        }));
        return { ok: true, message: String(res.message || ''), data: res };
      } catch (err) {
        return { ok: false, error: err instanceof Error ? err.message : 'Mode switch failed' };
      }
    },
    [isNativeConnected, getClient]
  );

  const restoreDbBackup = useCallback(
    async (confirm: boolean) => {
      if (!isNativeConnected) return { ok: false, error: 'Native Python controller is not connected' };
      try {
        const res = await getClient().restoreIsolatedDbBackup(confirm);
        setLastReviewAuditId(null);
        await probeBackend();
        return { ok: true, message: String(res.message || 'Database backup restored') };
      } catch (err) {
        return { ok: false, error: err instanceof Error ? err.message : 'Backup restore failed' };
      }
    },
    [isNativeConnected, getClient, probeBackend]
  );

  const refreshTasks = useCallback(async () => {
    if (!isNativeConnected) return;
    try {
      const res = await getClient().getTasksStatus();
      const mapped = (res.tasks || []).map(mapBackendTask);
      setState((s) => ({ ...s, tasks: mapped }));
    } catch {
      // Transient poll errors are tolerated cleanly
    }
  }, [isNativeConnected, getClient]);

  const activeTaskCount = state.tasks.filter(
    (t) => t.status === 'Running' || t.status === 'Queued' || t.status === 'Preparing' || t.status === 'Cooling Break'
  ).length;
  const prevActiveTaskCountRef = useRef(0);

  useEffect(() => {
    if (!isNativeConnected) {
      prevActiveTaskCountRef.current = 0;
      return;
    }
    if (prevActiveTaskCountRef.current > 0 && activeTaskCount === 0) {
      void probeBackend();
    }
    prevActiveTaskCountRef.current = activeTaskCount;
    if (activeTaskCount === 0) return;
    const timer = window.setInterval(() => {
      void refreshTasks();
    }, 1500);
    return () => window.clearInterval(timer);
  }, [isNativeConnected, activeTaskCount, refreshTasks, probeBackend]);

  const toggleFav = useCallback(async (path: string) => {
    if (isNativeConnected) {
      if (connection.safePreviewMode) return;
      const res = await getClient().toggleFavourite(path);
      setState((s) => ({
        ...s,
        media: s.media.map((m) => (m.path === path ? { ...m, fav: res.fav } : m)),
      }));
      return;
    }
    setState((s) => ({
      ...s,
      media: s.media.map((m) => (m.path === path ? { ...m, fav: !m.fav } : m)),
    }));
  }, [isNativeConnected, connection.safePreviewMode, getClient]);

  const renameMediaItem = useCallback((path: string, newName: string) => {
    if (connection.safePreviewMode) return;
    const clean = newName.trim();
    if (!clean) return;
    setState((s) => ({
      ...s,
      media: s.media.map((m) => (m.path === path ? { ...m, name: clean } : m)),
    }));
  }, [connection.safePreviewMode]);

  const moveToTrash = useCallback(async (paths: string[]) => {
    if (connection.safePreviewMode) {
      throw new Error('Mode A (Read-Only Safe Preview) is active. Enable Isolated Functional Test Mode to move items to Trash.');
    }
    if (isNativeConnected) {
      await getClient().moveToTrash(paths);
    }
    const now = new Date().toISOString().slice(0, 19);
    const set = new Set(paths);
    setState((s) => ({
      ...s,
      media: s.media.map((m) => (set.has(m.path) ? { ...m, trashDate: now } : m)),
    }));
  }, [connection.safePreviewMode, isNativeConnected, getClient]);

  const restoreFromTrash = useCallback(async (paths: string[]) => {
    if (connection.safePreviewMode) {
      throw new Error('Mode A (Read-Only Safe Preview) is active. Enable Isolated Functional Test Mode to restore items.');
    }
    if (isNativeConnected) {
      await getClient().restoreFromTrash(paths);
    }
    const set = new Set(paths);
    setState((s) => ({
      ...s,
      media: s.media.map((m) => (set.has(m.path) ? { ...m, trashDate: null } : m)),
    }));
  }, [connection.safePreviewMode, isNativeConnected, getClient]);

  const deletePermanently = useCallback((paths: string[]) => {
    if (connection.safePreviewMode) return;
    const set = new Set(paths);
    setState((s) => ({
      ...s,
      media: s.media.filter((m) => !set.has(m.path)),
      albums: s.albums.map((a) => ({
        ...a,
        mediaPaths: a.mediaPaths.filter((p) => !set.has(p)),
      })),
      people: s.people.map((p) => ({
        ...p,
        mediaPaths: p.mediaPaths.filter((mp) => !set.has(mp)),
      })),
      duplicates: s.duplicates
        .map((g) => ({ ...g, paths: g.paths.filter((p) => !set.has(p)) }))
        .filter((g) => g.paths.length > 1),
    }));
  }, []);

  const saveEditedCopy = useCallback(
    async (sourcePath: string, dataUrl: string): Promise<{ ok: boolean; outputPath?: string; error?: string }> => {
      const now = new Date().toISOString().slice(0, 19);
      let persistedRel: string | null = null;
      let persistedSize = Math.round((dataUrl.length * 3) / 4);
      let persistedW: number | undefined;
      let persistedH: number | undefined;

      if (isNativeConnected) {
        try {
          const res = await getClient().saveEditedPhoto({ source_path: sourcePath, data_url: dataUrl });
          persistedRel = res.output_rel_path;
          persistedSize = res.size || persistedSize;
          persistedW = res.width;
          persistedH = res.height;
        } catch (err) {
          return { ok: false, error: err instanceof Error ? err.message : 'Failed to save edited copy' };
        }
      }

      setState((s) => {
        const orig = s.media.find((m) => m.path === sourcePath);
        const baseName = (orig?.name || 'photo.jpg').replace(/\.[^.]+$/, '');
        const fileName = persistedRel
          ? persistedRel.split('/').pop() || `${baseName}_edited.png`
          : `${baseName}_edited_${Date.now().toString().slice(-4)}.png`;
        const newPath = persistedRel || `Edited/${fileName}`;
        const item: MediaItem = {
          id: Date.now(),
          path: newPath,
          name: fileName,
          folder: 'Edited',
          kind: 'photo',
          date: now,
          size: persistedSize,
          width: persistedW || orig?.width || 1200,
          height: persistedH || orig?.height || 900,
          fav: false,
          hidden: false,
          trashDate: null,
          hash: `edit-${Date.now()}`,
          phash: `edit-${Date.now().toString(16)}`,
          faces: orig?.faces || 0,
          reviewed: true,
          camera: 'PhotoStudio Editor (Non-Destructive Copy)',
          src: dataUrl,
          healthStatus: 'ok',
        };
        return { ...s, media: [item, ...s.media] };
      });
      return { ok: true, outputPath: persistedRel || undefined };
    },
    [isNativeConnected, getClient]
  );

  const createAlbum = useCallback(async (name: string, description: string) => {
    const trimmed = name.trim();
    if (!trimmed) return;
    if (isNativeConnected) {
      if (connection.safePreviewMode) return;
      const res = await getClient().manageAlbum({ action: 'create', name: trimmed, description: description.trim() });
      const created = (res.album || {}) as Record<string, unknown>;
      const newAlb: Album = {
        id: Number(created.id || Date.now()),
        name: String(created.name || trimmed),
        description: String(created.description || description.trim()),
        created: String(created.created || new Date().toISOString().slice(0, 10)),
        mediaPaths: [],
      };
      setState((s) =>
        s.albums.some((a) => a.name.toLowerCase() === newAlb.name.toLowerCase())
          ? s
          : { ...s, albums: [...s.albums, newAlb] }
      );
      return;
    }
    setState((s) => {
      if (s.albums.some((a) => a.name.toLowerCase() === trimmed.toLowerCase())) return s;
      const nextId = Math.max(0, ...s.albums.map((a) => a.id)) + 1;
      return {
        ...s,
        albums: [
          ...s.albums,
          {
            id: nextId,
            name: trimmed,
            description: description.trim(),
            created: new Date().toISOString().slice(0, 10),
            mediaPaths: [],
          },
        ],
      };
    });
  }, [isNativeConnected, connection.safePreviewMode, getClient]);

  const deleteAlbum = useCallback(async (id: number) => {
    if (isNativeConnected) {
      if (connection.safePreviewMode) return;
      await getClient().manageAlbum({ action: 'delete', albumId: id });
    }
    setState((s) => ({ ...s, albums: s.albums.filter((a) => a.id !== id) }));
  }, [isNativeConnected, connection.safePreviewMode, getClient]);

  const renameAlbum = useCallback(async (id: number, newName: string, description?: string) => {
    const trimmed = newName.trim();
    if (!trimmed) return;
    if (isNativeConnected) {
      if (connection.safePreviewMode) return;
      await getClient().manageAlbum({ action: 'rename', albumId: id, newName: trimmed });
    }
    setState((s) => {
      if (s.albums.some((a) => a.id !== id && a.name.toLowerCase() === trimmed.toLowerCase())) return s;
      return {
        ...s,
        albums: s.albums.map((a) =>
          a.id === id
            ? {
                ...a,
                name: trimmed,
                description: description !== undefined ? description.trim() : a.description,
              }
            : a
        ),
      };
    });
  }, [isNativeConnected, connection.safePreviewMode, getClient]);

  const addMediaToAlbum = useCallback(async (albumId: number, paths: string[]) => {
    if (isNativeConnected) {
      if (connection.safePreviewMode) return;
      await getClient().manageAlbum({ action: 'add_items', albumId, paths });
    }
    setState((s) => ({
      ...s,
      albums: s.albums.map((a) => {
        if (a.id !== albumId) return a;
        return { ...a, mediaPaths: Array.from(new Set([...a.mediaPaths, ...paths])) };
      }),
    }));
  }, [isNativeConnected, connection.safePreviewMode, getClient]);

  const removeMediaFromAlbum = useCallback(async (albumId: number, paths: string | string[]) => {
    const pathList = Array.isArray(paths) ? paths : [paths];
    if (isNativeConnected) {
      if (connection.safePreviewMode) return;
      await getClient().manageAlbum({ action: 'remove_items', albumId, paths: pathList });
    }
    const removeSet = new Set(pathList);
    setState((s) => ({
      ...s,
      albums: s.albums.map((a) =>
        a.id === albumId ? { ...a, mediaPaths: a.mediaPaths.filter((p) => !removeSet.has(p)) } : a
      ),
    }));
  }, [isNativeConnected, connection.safePreviewMode, getClient]);

  const createPerson = useCallback(async (name: string) => {
    const trimmed = name.trim();
    if (!trimmed) return;
    const palette = ['#C5F568', '#4FD1F9', '#34D399', '#F5B841', '#A78BFA'];
    if (isNativeConnected) {
      if (connection.safePreviewMode) return;
      const res = await getClient().managePerson({ action: 'create', name: trimmed, color: palette[Math.floor(Math.random() * palette.length)] });
      const created = (res.person || {}) as Record<string, unknown>;
      setState((s) => ({
        ...s,
        people: [
          ...s.people,
          {
            personId: Number(created.personId || Date.now()),
            name: String(created.name || trimmed),
            color: String(created.color || '#C5F568'),
            coverPath: null,
            verifiedRefs: 0,
            refVersion: 1,
            lastScanAt: null,
            subscribed: false,
            mediaPaths: [],
            rejectedPaths: [],
          },
        ],
      }));
      return;
    }
    setState((s) => {
      if (s.people.some((p) => p.name.toLowerCase() === trimmed.toLowerCase())) return s;
      const nextId = Math.max(0, ...s.people.map((p) => p.personId)) + 1;
      return {
        ...s,
        people: [
          ...s.people,
          {
            personId: nextId,
            name: trimmed,
            color: palette[nextId % palette.length],
            coverPath: null,
            verifiedRefs: 0,
            refVersion: 1,
            lastScanAt: null,
            subscribed: false,
            mediaPaths: [],
            rejectedPaths: [],
          },
        ],
      };
    });
  }, [isNativeConnected, connection.safePreviewMode, getClient]);

  const renamePerson = useCallback(async (oldName: string, newName: string) => {
    const trimmed = newName.trim();
    if (!trimmed || trimmed === oldName) return;
    if (isNativeConnected) {
      if (connection.safePreviewMode) return;
      await getClient().managePerson({ action: 'rename', oldName, newName: trimmed });
    }
    setState((s) => {
      // Never auto-merge two People profiles
      if (s.people.some((p) => p.name.toLowerCase() === trimmed.toLowerCase())) return s;
      const nextDrafts: Record<string, string> = {};
      for (const [k, v] of Object.entries(s.sortingDrafts)) {
        nextDrafts[k] = v === oldName ? trimmed : v;
      }
      return {
        ...s,
        people: s.people.map((p) => (p.name === oldName ? { ...p, name: trimmed } : p)),
        pendingReviews: s.pendingReviews.map((r) =>
          r.personName === oldName ? { ...r, personName: trimmed } : r
        ),
        tasks: s.tasks.map((t) => (t.personName === oldName ? { ...t, personName: trimmed } : t)),
        sortingDrafts: nextDrafts,
      };
    });
  }, [isNativeConnected, connection.safePreviewMode, getClient]);

  const togglePersonSubscription = useCallback((personName: string) => {
    setState((s) => ({
      ...s,
      people: s.people.map((p) => (p.name === personName ? { ...p, subscribed: !p.subscribed } : p)),
    }));
  }, []);

  const assignMediaToPerson = useCallback(async (personName: string, paths: string[]) => {
    if (isNativeConnected) {
      if (connection.safePreviewMode) return;
      await getClient().managePerson({ action: 'assign_media', personName, paths });
    }
    setState((s) => ({
      ...s,
      people: s.people.map((p) => {
        if (p.name !== personName) return p;
        const merged = Array.from(new Set([...p.mediaPaths, ...paths]));
        return {
          ...p,
          mediaPaths: merged,
          coverPath: p.coverPath || merged[0] || null,
          rejectedPaths: p.rejectedPaths.filter((r) => !paths.includes(r)),
        };
      }),
    }));
  }, [isNativeConnected, connection.safePreviewMode, getClient]);

  const removeMediaFromPerson = useCallback(async (personName: string, path: string) => {
    if (isNativeConnected) {
      if (connection.safePreviewMode) return;
      await getClient().managePerson({ action: 'remove_media', personName, path });
    }
    setState((s) => ({
      ...s,
      people: s.people.map((p) => {
        if (p.name !== personName) return p;
        const nextMedia = p.mediaPaths.filter((m) => m !== path);
        return {
          ...p,
          mediaPaths: nextMedia,
          coverPath: p.coverPath === path ? nextMedia[0] || null : p.coverPath,
          rejectedPaths: Array.from(new Set([...p.rejectedPaths, path])),
        };
      }),
    }));
  }, [isNativeConnected, connection.safePreviewMode, getClient]);

  const addPersonFaceRef = useCallback(
    async (personName: string, sourcePath: string, faceIdx: number) => {
      if (!isNativeConnected) return { ok: true };
      const res = await getClient().managePerson({ action: 'add_ref', personName, sourcePath, faceIdx });
      return res;
    },
    [isNativeConnected, getClient]
  );

  const removePersonFaceRef = useCallback(
    async (personName: string, refId: number) => {
      if (!isNativeConnected) return { ok: true };
      return getClient().managePerson({ action: 'remove_ref', personName, refId });
    },
    [isNativeConnected, getClient]
  );

  const verifyPersonProfile = useCallback(
    async (personName: string) => {
      if (!isNativeConnected) return { ok: true };
      return getClient().managePerson({ action: 'verify_profile', personName });
    },
    [isNativeConnected, getClient]
  );

  const createPersonGroup = useCallback(
    async (name: string, personNames: string[] = []): Promise<{ ok: boolean; error?: string }> => {
      const trimmed = name.trim();
      if (!trimmed) return { ok: false, error: 'Group name is required' };
      if (isNativeConnected) {
        if (connection.safePreviewMode) {
          return { ok: false, error: 'Mode A: Enable Functional Test Mode to create People Groups.' };
        }
        try {
          const personIds = state.people
            .filter((p) => personNames.includes(p.name))
            .map((p) => p.personId);
          const res = await getClient().managePeopleGroup({
            action: 'create',
            name: trimmed,
            personIds,
          });
          setState((s) => ({ ...s, peopleGroups: res.groups as unknown as PersonGroup[] }));
          return { ok: true };
        } catch (err) {
          return { ok: false, error: err instanceof Error ? err.message : 'Failed to create group' };
        }
      }
      setState((s) => {
        if (s.peopleGroups.some((g) => g.name.toLowerCase() === trimmed.toLowerCase())) return s;
        const gid = `grp_${Date.now()}`;
        const members = personNames.map((pname) => ({
          group_id: gid,
          member_type: 'person' as const,
          member_name: pname,
        }));
        const personIds = s.people.filter((p) => personNames.includes(p.name)).map((p) => p.personId);
        return {
          ...s,
          peopleGroups: [
            ...s.peopleGroups,
            { id: s.peopleGroups.length + 1, group_id: gid, name: trimmed, person_ids: personIds, sub_album_count: 0, members },
          ],
        };
      });
      return { ok: true };
    },
    [isNativeConnected, connection.safePreviewMode, getClient, state.people]
  );

  const renamePersonGroup = useCallback(
    async (groupId: string, newName: string): Promise<{ ok: boolean; error?: string }> => {
      const trimmed = newName.trim();
      if (!trimmed) return { ok: false, error: 'New group name is required' };
      if (isNativeConnected) {
        if (connection.safePreviewMode) {
          return { ok: false, error: 'Mode A: Enable Functional Test Mode to rename People Groups.' };
        }
        try {
          const res = await getClient().managePeopleGroup({ action: 'rename', groupId, newName: trimmed });
          setState((s) => ({ ...s, peopleGroups: res.groups as unknown as PersonGroup[] }));
          return { ok: true };
        } catch (err) {
          return { ok: false, error: err instanceof Error ? err.message : 'Failed to rename group' };
        }
      }
      setState((s) => ({
        ...s,
        peopleGroups: s.peopleGroups.map((g) => (g.group_id === groupId ? { ...g, name: trimmed } : g)),
      }));
      return { ok: true };
    },
    [isNativeConnected, connection.safePreviewMode, getClient]
  );

  const addPersonGroupMember = useCallback(
    async (groupId: string, memberName: string, memberType: 'person' | 'album' = 'person'): Promise<{ ok: boolean; error?: string }> => {
      if (isNativeConnected) {
        if (connection.safePreviewMode) {
          return { ok: false, error: 'Mode A: Enable Functional Test Mode to edit group membership.' };
        }
        try {
          const res = await getClient().managePeopleGroup({ action: 'add_member', groupId, memberType, memberName });
          setState((s) => ({ ...s, peopleGroups: res.groups as unknown as PersonGroup[] }));
          return { ok: true };
        } catch (err) {
          return { ok: false, error: err instanceof Error ? err.message : 'Failed to add group member' };
        }
      }
      setState((s) => ({
        ...s,
        peopleGroups: s.peopleGroups.map((g) => {
          if (g.group_id !== groupId) return g;
          if (g.members.some((m) => m.member_type === memberType && m.member_name === memberName)) return g;
          return {
            ...g,
            members: [...g.members, { group_id: groupId, member_type: memberType, member_name: memberName }],
          };
        }),
      }));
      return { ok: true };
    },
    [isNativeConnected, connection.safePreviewMode, getClient]
  );

  const removePersonGroupMember = useCallback(
    async (groupId: string, memberName: string, memberType: 'person' | 'album' = 'person'): Promise<{ ok: boolean; error?: string }> => {
      if (isNativeConnected) {
        if (connection.safePreviewMode) {
          return { ok: false, error: 'Mode A: Enable Functional Test Mode to edit group membership.' };
        }
        try {
          const res = await getClient().managePeopleGroup({ action: 'remove_member', groupId, memberType, memberName });
          setState((s) => ({ ...s, peopleGroups: res.groups as unknown as PersonGroup[] }));
          return { ok: true };
        } catch (err) {
          return { ok: false, error: err instanceof Error ? err.message : 'Failed to remove group member' };
        }
      }
      setState((s) => ({
        ...s,
        peopleGroups: s.peopleGroups.map((g) =>
          g.group_id === groupId
            ? { ...g, members: g.members.filter((m) => !(m.member_type === memberType && m.member_name === memberName)) }
            : g
        ),
      }));
      return { ok: true };
    },
    [isNativeConnected, connection.safePreviewMode, getClient]
  );

  const ungroupPersonGroup = useCallback(
    async (groupId: string): Promise<{ ok: boolean; error?: string }> => {
      // Safe ungroup: dissolves only the grouping folder; never deletes people, albums, or media.
      if (isNativeConnected) {
        if (connection.safePreviewMode) {
          return { ok: false, error: 'Mode A: Enable Functional Test Mode to ungroup People Groups.' };
        }
        try {
          const res = await getClient().managePeopleGroup({ action: 'ungroup', groupId });
          setState((s) => ({ ...s, peopleGroups: res.groups as unknown as PersonGroup[] }));
          return { ok: true };
        } catch (err) {
          return { ok: false, error: err instanceof Error ? err.message : 'Failed to ungroup' };
        }
      }
      setState((s) => ({
        ...s,
        peopleGroups: s.peopleGroups.filter((g) => g.group_id !== groupId),
      }));
      return { ok: true };
    },
    [isNativeConnected, connection.safePreviewMode, getClient]
  );

  const resolvePendingReview = useCallback(
    async (
      reviewId: number,
      action: 'confirmed' | 'rejected' | 'skipped',
      hint?: { personName?: string; path?: string; faceIdx?: number }
    ): Promise<{ ok: boolean; auditId?: string | null; error?: string }> => {
      if (isNativeConnected) {
        try {
          const res = await getClient().decidePendingReview({
            reviewId,
            personName: hint?.personName,
            path: hint?.path,
            faceIdx: hint?.faceIdx,
            decision: action,
          });
          if (res.audit_id) setLastReviewAuditId(res.audit_id);
          const targetPerson = hint?.personName;
          setConnection((c) => {
            const counts = { ...(c.pendingReviewCountsByPerson || {}) };
            if (!res.idempotent && targetPerson && counts[targetPerson]) {
              counts[targetPerson] = Math.max(0, counts[targetPerson] - 1);
            }
            const nextTotal =
              !res.idempotent && c.pendingReviewTotal !== undefined
                ? Math.max(0, c.pendingReviewTotal - 1)
                : c.pendingReviewTotal;
            return { ...c, pendingReviewTotal: nextTotal, pendingReviewCountsByPerson: counts };
          });
          setState((s) => ({
            ...s,
            pendingReviews: s.pendingReviews.map((r) => (r.id === reviewId ? { ...r, matchStatus: action } : r)),
          }));
          return { ok: true, auditId: res.audit_id ?? null };
        } catch (err) {
          return { ok: false, error: err instanceof Error ? err.message : 'Review action failed' };
        }
      }
      setState((s) => {
        const rev = s.pendingReviews.find((r) => r.id === reviewId);
        if (!rev) return s;
        const nextReviews = s.pendingReviews.map((r) =>
          r.id === reviewId ? { ...r, matchStatus: action } : r
        );
        const nextPeople = s.people.map((p) => {
          if (p.name !== rev.personName) return p;
          if (action === 'confirmed') {
            const merged = Array.from(new Set([...p.mediaPaths, rev.path]));
            return {
              ...p,
              mediaPaths: merged,
              coverPath: p.coverPath || rev.path,
            };
          }
          if (action === 'rejected') {
            return {
              ...p,
              rejectedPaths: Array.from(new Set([...p.rejectedPaths, rev.path])),
            };
          }
          return p;
        });
        return { ...s, pendingReviews: nextReviews, people: nextPeople };
      });
      return { ok: true, auditId: null };
    },
    [isNativeConnected, getClient]
  );

  const bulkResolvePendingReviews = useCallback(
    async (
      decision: 'confirmed' | 'rejected' | 'skipped',
      opts: {
        items?: Array<{ reviewId?: number; personName?: string; path?: string; faceIdx?: number }>;
        filterScope?: { person?: string; status?: string; media_kind?: string; min_conf?: number; max_conf?: number };
        limit?: number;
      }
    ): Promise<{ ok: boolean; affectedCount: number; auditId?: string | null; error?: string }> => {
      if (isNativeConnected) {
        try {
          const res = await getClient().bulkPendingReviews({
            decision,
            items: opts.items,
            filterScope: opts.filterScope,
            limit: opts.limit,
          });
          if (res.audit_id) setLastReviewAuditId(res.audit_id);
          const count = Number(res.affected_count || 0);
          const idSet = new Set(res.affected_ids || (opts.items || []).map((i) => i.reviewId).filter(Boolean));
          setState((s) => ({
            ...s,
            pendingReviews: s.pendingReviews.map((r) => (idSet.has(r.id) ? { ...r, matchStatus: decision } : r)),
          }));
          setConnection((c) => ({
            ...c,
            pendingReviewTotal:
              c.pendingReviewTotal !== undefined ? Math.max(0, c.pendingReviewTotal - count) : c.pendingReviewTotal,
          }));
          return { ok: true, affectedCount: count, auditId: res.audit_id ?? null };
        } catch (err) {
          return { ok: false, affectedCount: 0, error: err instanceof Error ? err.message : 'Bulk review failed' };
        }
      }
      const idSet = new Set((opts.items || []).map((i) => i.reviewId));
      let count = 0;
      setState((s) => {
        const nextReviews = s.pendingReviews.map((r) => {
          if (idSet.has(r.id)) {
            count += 1;
            return { ...r, matchStatus: decision };
          }
          return r;
        });
        return { ...s, pendingReviews: nextReviews };
      });
      return { ok: true, affectedCount: count, auditId: null };
    },
    [isNativeConnected, getClient]
  );

  const undoReviewAudit = useCallback(
    async (auditId?: string): Promise<{ ok: boolean; restoredCount: number; error?: string }> => {
      const targetAudit = auditId || lastReviewAuditId;
      if (!targetAudit) return { ok: false, restoredCount: 0, error: 'Nothing to undo' };
      if (!isNativeConnected) return { ok: false, restoredCount: 0, error: 'Undo requires Native controller' };
      try {
        const res = await getClient().bulkPendingReviews({ action: 'undo', auditId: targetAudit });
        if (targetAudit === lastReviewAuditId) setLastReviewAuditId(null);
        const count = Number(res.restored_count || 0);
        setConnection((c) => ({
          ...c,
          pendingReviewTotal: c.pendingReviewTotal !== undefined ? c.pendingReviewTotal + count : c.pendingReviewTotal,
        }));
        return { ok: true, restoredCount: count };
      } catch (err) {
        return { ok: false, restoredCount: 0, error: err instanceof Error ? err.message : 'Undo failed' };
      }
    },
    [isNativeConnected, getClient, lastReviewAuditId]
  );

  const enqueuePersonScan = useCallback(
    async (
      personName: string,
      priority = 5,
      opts?: { personNames?: string[]; scanMode?: 'new' | 'unprocessed' | 'all'; scope?: Record<string, unknown> }
    ): Promise<{ ok: boolean; taskId?: string; deduplicated?: boolean; error?: string }> => {
      if (isNativeConnected) {
        try {
          const res = await getClient().startPersonScan({
            personName,
            personNames: opts?.personNames,
            priority,
            scanMode: opts?.scanMode || 'new',
            scope: opts?.scope,
          });
          if (Array.isArray(res.tasks)) {
            setState((s) => ({ ...s, tasks: res.tasks!.map(mapBackendTask) }));
          } else {
            await refreshTasks();
          }
          return { ok: true, taskId: res.task_id, deduplicated: Boolean(res.deduplicated) };
        } catch (err) {
          return { ok: false, error: err instanceof Error ? err.message : 'Failed to queue person scan' };
        }
      }
      let createdId = '';
      setState((s) => {
        const person = s.people.find((p) => p.name === personName);
        if (!person) return s;
        const activeMediaCount = s.media.filter((m) => !m.trashDate).length;
        createdId = `tsk-${Math.floor(100 + Math.random() * 900)}`;
        const task: AITask = {
          taskId: createdId,
          personId: person.personId,
          personName: person.name,
          taskType: 'person_scan',
          priority,
          createdAt: new Date().toISOString().slice(0, 19),
          scheduledStart: null,
          executionDevice: 'Ubuntu Primary Controller (YuNet + SFace)',
          status: 'Queued',
          totalWork: activeMediaCount,
          completedWork: 0,
          failedWork: 0,
          pendingReviewCount: 0,
          profileVersion: person.refVersion,
          modelVersion: 'yunet_2023mar + sface_2021dec',
        };
        return { ...s, tasks: [task, ...s.tasks] };
      });
      return { ok: Boolean(createdId), taskId: createdId };
    },
    [isNativeConnected, getClient, refreshTasks]
  );

  const updateTaskStatus = useCallback(
    async (taskId: string, status: AITask['status']): Promise<{ ok: boolean; error?: string }> => {
      if (isNativeConnected) {
        const actMap: Partial<Record<AITask['status'], 'pause' | 'resume' | 'cancel' | 'retry'>> = {
          Paused: 'pause',
          Running: 'resume',
          Queued: 'retry',
          Cancelled: 'cancel',
        };
        const act = actMap[status];
        if (!act) return { ok: false, error: `Unsupported task state transition: ${status}` };
        try {
          const res = await getClient().performTaskAction(taskId, act);
          if (Array.isArray(res.tasks)) {
            setState((s) => ({ ...s, tasks: res.tasks.map(mapBackendTask) }));
          }
          return { ok: true };
        } catch (err) {
          return { ok: false, error: err instanceof Error ? err.message : 'Task action failed' };
        }
      }
      setState((s) => ({
        ...s,
        tasks: s.tasks.map((t) => {
          if (t.taskId !== taskId) return t;
          const completedWork = status === 'Completed' ? t.totalWork : t.completedWork;
          return { ...t, status, completedWork };
        }),
      }));
      return { ok: true };
    },
    [isNativeConnected, getClient]
  );

  const runTaskStep = useCallback((taskId: string) => {
    setState((s) => ({
      ...s,
      tasks: s.tasks.map((t) => {
        if (t.taskId !== taskId) return t;
        const nextDone = Math.min(t.totalWork, t.completedWork + Math.max(2, Math.ceil(t.totalWork / 3)));
        const done = nextDone >= t.totalWork;
        return { ...t, status: done ? 'Completed' : 'Running', completedWork: nextDone };
      }),
    }));
  }, []);

  const approveWorker = useCallback(
    async (deviceId: string, approve: boolean): Promise<{ ok: boolean; error?: string }> => {
      if (isNativeConnected) {
        if (connection.safePreviewMode) {
          return { ok: false, error: 'Mode A: Enable Functional Test Mode to change worker status.' };
        }
        try {
          await getClient().manageWorker({ action: approve ? 'approve' : 'revoke', deviceId });
        } catch (err) {
          return { ok: false, error: err instanceof Error ? err.message : 'Worker update failed' };
        }
      }
      setState((s) => ({
        ...s,
        workers: s.workers.map((w) =>
          w.deviceId === deviceId
            ? { ...w, approved: approve, status: approve ? 'online' : 'offline' }
            : w
        ),
        auditLogs: [
          {
            id: `aud-${Date.now()}`,
            ts: new Date().toISOString().slice(0, 19),
            actor: 'local_admin',
            action: approve ? 'worker_approved' : 'worker_revoked',
            target: deviceId,
            ip: '127.0.0.1',
          },
          ...s.auditLogs,
        ],
      }));
      return { ok: true };
    },
    [isNativeConnected, connection.safePreviewMode, getClient]
  );

  const sendWorkerWol = useCallback(
    async (deviceId: string): Promise<{ ok: boolean; macAddress?: string; error?: string }> => {
      if (isNativeConnected) {
        try {
          const res = await getClient().manageWorker({ action: 'wol', deviceId });
          return { ok: Boolean(res.ok), macAddress: res.macAddress };
        } catch (err) {
          return { ok: false, error: err instanceof Error ? err.message : 'Wake-on-LAN failed' };
        }
      }
      return { ok: true };
    },
    [isNativeConnected, getClient]
  );

  const triggerMobileSync = useCallback(
    async (deviceId: string): Promise<{ ok: boolean; downloadCandidates?: number; enabledRulesCount?: number; error?: string }> => {
      if (isNativeConnected) {
        try {
          const res = await getClient().manageMobileSync({ action: 'trigger_diff', deviceId });
          const checkedAt = String(res.checkedAt || new Date().toISOString().slice(0, 19));
          const dlCount = Number(res.downloadCandidates || 0);
          const enCount = Number(res.enabledRulesCount || 0);
          setState((s) => ({
            ...s,
            mobileDevices: s.mobileDevices.map((d) =>
              d.deviceId === deviceId ? { ...d, lastSyncAt: checkedAt, pendingUpload: dlCount } : d
            ),
            auditLogs: [
              {
                id: `aud-${Date.now()}`,
                ts: checkedAt,
                actor: deviceId,
                action: 'mobile_sync_diff',
                target: `/api/desktop/v1/mobile/sync (${enCount} rules, ${dlCount} candidates)`,
                ip: '127.0.0.1',
              },
              ...s.auditLogs,
            ],
          }));
          return { ok: true, downloadCandidates: dlCount, enabledRulesCount: enCount };
        } catch (err) {
          return { ok: false, error: err instanceof Error ? err.message : 'Mobile sync check failed' };
        }
      }
      const now = new Date().toISOString().slice(0, 19);
      setState((s) => ({
        ...s,
        mobileDevices: s.mobileDevices.map((d) =>
          d.deviceId === deviceId
            ? { ...d, lastSyncAt: now, syncedCount: d.syncedCount + d.pendingUpload, pendingUpload: 0 }
            : d
        ),
        auditLogs: [
          {
            id: `aud-${Date.now()}`,
            ts: now,
            actor: deviceId,
            action: 'mobile_sync_diff',
            target: '/api/mobile/v1/sync/diff',
            ip: 'LAN-TLS',
          },
          ...s.auditLogs,
        ],
      }));
      return { ok: true, downloadCandidates: 0, enabledRulesCount: 0 };
    },
    [isNativeConnected, getClient]
  );

  const revokeMobileDevice = useCallback(
    async (deviceId: string): Promise<{ ok: boolean; error?: string }> => {
      if (isNativeConnected) {
        if (connection.safePreviewMode) {
          return { ok: false, error: 'Mode A: Enable Functional Test Mode to revoke mobile devices.' };
        }
        try {
          await getClient().manageMobileDevice({ action: 'revoke', deviceId });
        } catch (err) {
          return { ok: false, error: err instanceof Error ? err.message : 'Failed to revoke device' };
        }
      }
      const now = new Date().toISOString().slice(0, 19);
      setState((s) => ({
        ...s,
        mobileDevices: s.mobileDevices.map((d) =>
          d.deviceId === deviceId ? { ...d, status: 'revoked', privateAuthorized: false } : d
        ),
        auditLogs: [
          {
            id: `aud-${Date.now()}`,
            ts: now,
            actor: 'local_admin',
            action: 'mobile_device_revoked',
            target: deviceId,
            ip: '127.0.0.1',
          },
          ...s.auditLogs,
        ],
      }));
      return { ok: true };
    },
    [isNativeConnected, connection.safePreviewMode, getClient]
  );

  const recoverMediaItem = useCallback((path: string) => {
    setState((s) => ({
      ...s,
      media: s.media.map((m) => (m.path === path ? { ...m, healthStatus: 'recovered' } : m)),
    }));
  }, []);

  const ignoreDuplicateGroup = useCallback(async (groupId: number) => {
    if (connection.safePreviewMode) {
      throw new Error('Mode A (Read-Only Safe Preview) is active. Enable Isolated Functional Test Mode to ignore duplicate groups.');
    }
    if (isNativeConnected) {
      await getClient().ignoreDuplicateGroup(groupId);
    }
    setState((s) => ({
      ...s,
      duplicates: s.duplicates.map((g) => (g.groupId === groupId ? { ...g, ignored: true } : g)),
    }));
  }, [connection.safePreviewMode, isNativeConnected, getClient]);

  const scanDuplicates = useCallback(async () => {
    if (connection.safePreviewMode) {
      throw new Error('Mode A (Read-Only Safe Preview) is active. Enable Isolated Functional Test Mode to scan for duplicates.');
    }
    if (isNativeConnected) {
      const res = await getClient().scanDuplicates();
      const dups = Array.isArray(res.duplicates) ? (res.duplicates as unknown as DuplicateGroup[]) : [];
      setState((s) => ({ ...s, duplicates: dups }));
      return dups.length;
    }
    return state.duplicates.filter((g) => !g.ignored).length;
  }, [connection.safePreviewMode, isNativeConnected, getClient, state.duplicates]);

  const setVaultVerifier = useCallback(
    (verifier: { saltB64: string; ivB64: string; cipherB64: string }) => {
      setState((s) => ({ ...s, vaultVerifier: verifier }));
    },
    []
  );

  const addVaultEntry = useCallback((entry: VaultEntry) => {
    setState((s) => ({ ...s, vaultEntries: [entry, ...s.vaultEntries] }));
  }, []);

  const removeVaultEntry = useCallback((id: string) => {
    setState((s) => ({ ...s, vaultEntries: s.vaultEntries.filter((e) => e.id !== id) }));
  }, []);

  const setSortingDraft = useCallback(
    (path: string, personName: string) => {
      setState((s) => {
        const nextDrafts = { ...s.sortingDrafts, [path]: personName };
        if (isNativeConnected && !connection.safePreviewMode) {
          void getClient().saveSortingDrafts(nextDrafts).catch(() => undefined);
        }
        return { ...s, sortingDrafts: nextDrafts };
      });
    },
    [isNativeConnected, connection.safePreviewMode, getClient]
  );

  const applySortingDrafts = useCallback(async (): Promise<{ ok: boolean; count: number; error?: string }> => {
    const entries = Object.entries(state.sortingDrafts);
    if (entries.length === 0) return { ok: true, count: 0 };
    if (isNativeConnected) {
      if (connection.safePreviewMode) {
        return { ok: false, count: 0, error: 'Mode A: Enable Isolated Functional Test Mode to apply sorting drafts.' };
      }
      try {
        const byPerson = new Map<string, string[]>();
        for (const [mpath, pname] of entries) {
          const list = byPerson.get(pname) || [];
          list.push(mpath);
          byPerson.set(pname, list);
        }
        for (const [pname, paths] of byPerson.entries()) {
          await getClient().managePerson({ action: 'assign_media', personName: pname, paths });
        }
        await getClient().saveSortingDrafts({});
      } catch (err) {
        return { ok: false, count: 0, error: err instanceof Error ? err.message : 'Failed to apply sorting drafts' };
      }
    }
    setState((s) => {
      const curEntries = Object.entries(s.sortingDrafts);
      if (curEntries.length === 0) return s;
      const nextPeople = s.people.map((p) => {
        const assigned = curEntries.filter(([, pn]) => pn === p.name).map(([path]) => path);
        if (assigned.length === 0) return p;
        const merged = Array.from(new Set([...p.mediaPaths, ...assigned]));
        return { ...p, mediaPaths: merged, coverPath: p.coverPath || merged[0] || null };
      });
      return { ...s, people: nextPeople, sortingDrafts: {} };
    });
    return { ok: true, count: entries.length };
  }, [state.sortingDrafts, isNativeConnected, connection.safePreviewMode, getClient]);

  const setOnlineTmConfig = useCallback(
    async (enabled: boolean, passwordSet?: boolean, password?: string): Promise<{ ok: boolean; error?: string }> => {
      if (isNativeConnected) {
        try {
          const action = password ? 'set_password' : enabled ? 'start' : 'stop';
          const res = await getClient().controlOnlineTaskManager({ action, password });
          if (res.ok === false) {
            return { ok: false, error: String(res.error || 'Online Task Manager error') };
          }
        } catch (err) {
          return { ok: false, error: err instanceof Error ? err.message : 'Online Task Manager call failed' };
        }
      }
      setState((s) => ({
        ...s,
        onlineTmEnabled: enabled,
        onlineTmPasswordSet: passwordSet ?? s.onlineTmPasswordSet,
      }));
      return { ok: true };
    },
    [isNativeConnected, getClient]
  );

  const enqueueVideoToPictureTask = useCallback(
    (params: {
      videoName: string;
      videoPath: string;
      mode: VideoToPictureMode;
      totalFrames: number;
      executionDevice: string;
      personName?: string;
      batchVideoCount?: number;
    }): string => {
      const taskId = `v2p-${Math.floor(1000 + Math.random() * 9000)}`;
      const taskTypeMap: Record<VideoToPictureMode, TaskType> = {
        manual: 'v2p_manual',
        time_interval: 'v2p_interval',
        frame_interval: 'v2p_interval',
        fixed_count: 'v2p_interval',
        range: 'v2p_interval',
        scene_change: 'v2p_scene',
        best_picture: 'v2p_smart',
        smart: 'v2p_smart',
        people: 'v2p_people',
      };
      const taskType: TaskType =
        (params.batchVideoCount || 1) > 1 ? 'v2p_batch' : taskTypeMap[params.mode];
      const now = new Date().toISOString().slice(0, 19);

      setState((s) => {
        const task: AITask = {
          taskId,
          personId: 0,
          personName: params.personName || params.videoName,
          taskType,
          priority: s.settings.defaultTaskPriority,
          createdAt: now,
          scheduledStart: null,
          executionDevice: params.executionDevice,
          status: 'Running',
          totalWork: Math.max(1, params.totalFrames),
          completedWork: Math.max(1, params.totalFrames),
          failedWork: 0,
          pendingReviewCount: 0,
          profileVersion: 1,
          modelVersion: 'FFmpeg + Laplacian + dHash + YuNet/SFace',
          sourceVideoPath: params.videoPath,
          currentStage: 'completed_verified',
        };
        return { ...s, tasks: [task, ...s.tasks] };
      });
      return taskId;
    },
    []
  );

  const commitExtractedPictures = useCallback(
    (
      candidates: ExtractedPictureCandidate[],
      opts: {
        destination: VideoToPictureDestination;
        customFolder?: string;
        existingAlbumId?: number;
        newAlbumName?: string;
        personSortingTarget?: string;
        executionDevice?: string;
      }
    ): { savedCount: number; createdPaths: string[]; taskId: string } => {
      const selected = candidates.filter((c) => c.selected);
      if (selected.length === 0) {
        return { savedCount: 0, createdPaths: [], taskId: '' };
      }

      const now = new Date().toISOString().slice(0, 19);
      const taskId = `v2p-${Date.now().toString().slice(-5)}`;
      const createdPaths: string[] = [];

      setState((s) => {
        const existingPathSet = new Set(s.media.map((m) => m.path));
        const newMediaItems: MediaItem[] = [];
        const newVaultItems: VaultEntry[] = [];
        const nextSortingDrafts = { ...s.sortingDrafts };
        let pendingReviewsToAdd: PendingFaceReview[] = [];
        let nextReviewId = Math.max(0, ...s.pendingReviews.map((r) => r.id)) + 1;

        selected.forEach((cand, idx) => {
          const origVideo = s.media.find((m) => m.path === cand.sourceVideoPath);
          const origFolder = origVideo?.folder || 'Extracted_Pictures';
          const videoStem = cand.sourceVideoName.replace(/\.[^.]+$/, '');

          let targetFolder = `${origFolder}/${videoStem}_Frames`;
          if (opts.destination === 'original_folder') {
            targetFolder = origFolder;
          } else if (opts.destination === 'custom_folder') {
            targetFolder = (opts.customFolder || s.settings.v2p.customDestinationFolder || 'Extracted_Pictures').replace(
              /\/+$/,
              ''
            );
          } else if (opts.destination === 'person_sorting_draft') {
            const pName = opts.personSortingTarget || cand.detectedPeople[0] || 'People_Drafts';
            targetFolder = `Sorting_Drafts/${pName.replace(/[^A-Za-z0-9._-]+/g, '_')}`;
          }

          // Guarantee non-colliding path: never overwrite existing pictures silently
          let finalName = cand.outputFilename;
          let candidatePath = `${targetFolder}/${finalName}`;
          let collisionIdx = 1;
          while (existingPathSet.has(candidatePath)) {
            const dotIdx = cand.outputFilename.lastIndexOf('.');
            const base = dotIdx > 0 ? cand.outputFilename.slice(0, dotIdx) : cand.outputFilename;
            const ext = dotIdx > 0 ? cand.outputFilename.slice(dotIdx) : `.${cand.outputFormat}`;
            finalName = `${base}_${String(collisionIdx).padStart(3, '0')}${ext}`;
            candidatePath = `${targetFolder}/${finalName}`;
            collisionIdx += 1;
          }
          existingPathSet.add(candidatePath);
          createdPaths.push(candidatePath);

          if (opts.destination === 'private_vault') {
            newVaultItems.push({
              id: `vlt-v2p-${Date.now()}-${idx}`,
              name: finalName,
              mimeType: `image/${cand.outputFormat === 'jpg' ? 'jpeg' : cand.outputFormat}`,
              size: cand.estimatedBytes,
              addedAt: now,
              saltB64: btoa(`v2p-salt-${cand.id}`),
              ivB64: btoa(`v2p-iv-${cand.timestampSec}`),
              cipherB64: btoa(`AES-256-GCM:${cand.sourceVideoPath}@${cand.timestampSec}s`),
            });
            return;
          }

          const item: MediaItem = {
            id: Date.now() + idx + 1,
            path: candidatePath,
            name: finalName,
            folder: targetFolder,
            kind: 'photo',
            date: now,
            size: cand.estimatedBytes,
            width: cand.outputWidth,
            height: cand.outputHeight,
            fav: false,
            hidden: false,
            trashDate: null,
            hash: `v2p-${cand.dhashHex}-${cand.frameNumber}`,
            phash: cand.dhashHex,
            faces: cand.detectedPeople.length,
            reviewed: cand.matchStatus === 'confirmed',
            camera: `Extracted from ${cand.sourceVideoName} @ ${cand.timestampSec.toFixed(2)}s`,
            location: origVideo?.location,
            src: cand.previewSrc,
            healthStatus: 'ok',
            sourceVideoPath: cand.sourceVideoPath,
            sourceVideoName: cand.sourceVideoName,
            sourceTimestampSec: cand.timestampSec,
            sourceFrameNumber: cand.frameNumber,
            extractionMode: cand.extractionMode,
            qualityScore: cand.overallQuality,
          };
          newMediaItems.push(item);

          if (opts.destination === 'person_sorting_draft') {
            const pTarget = opts.personSortingTarget || cand.detectedPeople[0];
            if (pTarget) {
              nextSortingDrafts[candidatePath] = pTarget;
            }
          }

          if (cand.matchStatus === 'pending_review' && cand.detectedPeople.length > 0) {
            pendingReviewsToAdd.push({
              id: nextReviewId++,
              personName: cand.detectedPeople[0],
              path: candidatePath,
              confidence: cand.faceConfidence || 0.78,
              matchStatus: 'pending_review',
              bbox: { x: 240, y: 120, w: 180, h: 180 },
              qualityStatus: cand.isBlurry ? 'unclear' : 'ok',
            });
          }
        });

        let nextAlbums = s.albums;
        if (opts.destination === 'existing_album' && opts.existingAlbumId) {
          nextAlbums = s.albums.map((a) =>
            a.id === opts.existingAlbumId
              ? { ...a, mediaPaths: Array.from(new Set([...a.mediaPaths, ...createdPaths])) }
              : a
          );
        } else if (opts.destination === 'new_album' && opts.newAlbumName?.trim()) {
          const trimmed = opts.newAlbumName.trim();
          const nextAlbumId = Math.max(0, ...s.albums.map((a) => a.id)) + 1;
          nextAlbums = [
            ...s.albums,
            {
              id: nextAlbumId,
              name: trimmed,
              description: `Extracted video frames (${now.slice(0, 10)})`,
              created: now.slice(0, 10),
              mediaPaths: createdPaths,
            },
          ];
        }

        const firstCand = selected[0];
        const uniqueVideos = new Set(selected.map((c) => c.sourceVideoPath));
        const taskType: TaskType =
          uniqueVideos.size > 1
            ? 'v2p_batch'
            : firstCand.extractionMode === 'manual'
            ? 'v2p_manual'
            : firstCand.extractionMode === 'scene_change'
            ? 'v2p_scene'
            : firstCand.extractionMode === 'people'
            ? 'v2p_people'
            : firstCand.extractionMode === 'best_picture' || firstCand.extractionMode === 'smart'
            ? 'v2p_smart'
            : 'v2p_interval';

        const task: AITask = {
          taskId,
          personId: 0,
          personName:
            uniqueVideos.size > 1
              ? `Batch (${uniqueVideos.size} videos)`
              : firstCand.sourceVideoName,
          taskType,
          priority: s.settings.defaultTaskPriority,
          createdAt: now,
          scheduledStart: null,
          executionDevice:
            opts.executionDevice || 'Ubuntu Primary Controller (FFmpeg + Laplacian + YuNet/SFace)',
          status:
            pendingReviewsToAdd.length > 0 ? 'Completed with Pending Review' : 'Completed',
          totalWork: selected.length,
          completedWork: selected.length,
          failedWork: 0,
          pendingReviewCount: pendingReviewsToAdd.length,
          profileVersion: 1,
          modelVersion: 'FFmpeg + Laplacian + dHash + YuNet/SFace',
          sourceVideoPath: firstCand.sourceVideoPath,
          currentStage: 'completed_verified',
        };

        return {
          ...s,
          media: [...newMediaItems, ...s.media],
          albums: nextAlbums,
          vaultEntries: [...newVaultItems, ...s.vaultEntries],
          sortingDrafts: nextSortingDrafts,
          pendingReviews: [...pendingReviewsToAdd, ...s.pendingReviews],
          tasks: [task, ...s.tasks],
          auditLogs: [
            {
              id: `aud-${Date.now()}`,
              ts: now,
              actor: 'video_to_picture',
              action: `v2p_extracted_${selected.length}_pictures`,
              target: firstCand.sourceVideoName,
              ip: '127.0.0.1',
            },
            ...s.auditLogs,
          ],
        };
      });

      return { savedCount: selected.length, createdPaths, taskId };
    },
    []
  );

  const resetDemoLibrary = useCallback(() => {
    localStorage.removeItem(STORAGE_KEY);
    setState(buildInitialState());
  }, []);

  return {
    state,
    connection,
    credentials,
    lastReviewAuditId,
    probeBackend,
    setOperatingMode,
    restoreDbBackup,
    refreshTasks,
    updateSettings,
    updateV2PSettings,
    applyPerformanceProfile,
    resetSettingsToDefault,
    exportSettingsJson,
    importSettingsJson,
    toggleModuleEnabled,
    toggleModulePinned,
    moveModuleOrder,
    resetModulesDefault,
    toggleDashboardCard,
    moveDashboardCard,
    importFiles,
    toggleFav,
    renameMediaItem,
    moveToTrash,
    restoreFromTrash,
    deletePermanently,
    saveEditedCopy,
    createAlbum,
    deleteAlbum,
    renameAlbum,
    addMediaToAlbum,
    removeMediaFromAlbum,
    createPerson,
    renamePerson,
    togglePersonSubscription,
    assignMediaToPerson,
    removeMediaFromPerson,
    addPersonFaceRef,
    removePersonFaceRef,
    verifyPersonProfile,
    createPersonGroup,
    renamePersonGroup,
    addPersonGroupMember,
    removePersonGroupMember,
    ungroupPersonGroup,
    resolvePendingReview,
    bulkResolvePendingReviews,
    undoReviewAudit,
    enqueuePersonScan,
    enqueueVideoToPictureTask,
    commitExtractedPictures,
    updateTaskStatus,
    runTaskStep,
    approveWorker,
    sendWorkerWol,
    triggerMobileSync,
    revokeMobileDevice,
    recoverMediaItem,
    ignoreDuplicateGroup,
    scanDuplicates,
    setVaultVerifier,
    addVaultEntry,
    removeVaultEntry,
    setSortingDraft,
    applySortingDrafts,
    setOnlineTmConfig,
    resetDemoLibrary,
  };
}

export type PhotoStudioStore = ReturnType<typeof usePhotoStudioStore>;
