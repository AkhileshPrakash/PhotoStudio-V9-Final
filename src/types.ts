import { AccentId, DensityMode, RenderingMode, ThemeId } from './design/tokens';

export type { AccentId, DensityMode, RenderingMode, ThemeId };

export type RuntimeMode = 'preview' | 'native';
export type TimeScope = 'all' | 'years' | 'months' | 'days';
export type GalleryLayoutMode = 'grid' | 'list';
export type GallerySortKey = 'date_desc' | 'date_asc' | 'name_asc' | 'size_desc';

export type NavSection =
  | 'Home'
  | 'Photos'
  | 'Videos'
  | 'Timeline'
  | 'Albums'
  | 'People'
  | 'Favourites'
  | 'Folders'
  | 'AI Face'
  | 'Task Manager'
  | 'Operations Center'
  | 'Connected Devices'
  | 'Mobile Devices'
  | 'Online Task Manager'
  | 'Video to Picture'
  | 'Editor'
  | 'Duplicates'
  | 'Media Health'
  | 'Trash'
  | 'Storage'
  | 'Private Album'
  | 'Sorting'
  | 'Settings'
  | 'Help';

export type PerformanceProfileId =
  | 'automatic'
  | 'battery_saver'
  | 'smooth_ui'
  | 'balanced'
  | 'maximum_processing'
  | 'custom';

export type VideoToPictureMode =
  | 'manual'
  | 'time_interval'
  | 'frame_interval'
  | 'fixed_count'
  | 'range'
  | 'scene_change'
  | 'best_picture'
  | 'smart'
  | 'people';

export type VideoToPictureOutputFormat = 'jpg' | 'png' | 'webp' | 'tiff' | 'bmp';

export type VideoToPictureDestination =
  | 'original_folder'
  | 'custom_folder'
  | 'video_subfolder'
  | 'existing_album'
  | 'new_album'
  | 'gallery_only'
  | 'person_sorting_draft'
  | 'private_vault';

export type VideoToPictureFolderGrouping =
  | 'per_video'
  | 'per_session'
  | 'by_video_date'
  | 'by_person';

export type VideoToPictureWorkerTarget =
  | 'ubuntu_only'
  | 'windows_worker'
  | 'auto_select'
  | 'distributed_batch';

export interface ExtractedPictureCandidate {
  id: string;
  sourceVideoPath: string;
  sourceVideoName: string;
  sourceVideoSha256: string;
  timestampSec: number;
  frameNumber: number;
  sourceWidth: number;
  sourceHeight: number;
  outputWidth: number;
  outputHeight: number;
  outputFormat: VideoToPictureOutputFormat;
  outputFilename: string;
  estimatedBytes: number;
  extractionMode: VideoToPictureMode;
  sharpnessScore: number; // 0-100 estimate
  brightnessScore: number; // 0-255
  contrastScore: number; // 0-128
  overallQuality: number; // 0-100 estimate
  dhashHex: string;
  isBlurry: boolean;
  isDark: boolean;
  isOverexposed: boolean;
  isBlack: boolean;
  similarityGroup?: number;
  detectedPeople: string[];
  faceConfidence: number;
  matchStatus: 'confirmed' | 'pending_review' | 'none' | 'not_scanned';
  selected: boolean;
  previewSrc: string;
}

export interface VideoToPictureSettings {
  defaultMode: VideoToPictureMode;
  defaultIntervalSec: number;
  defaultFrameStep: number;
  defaultFixedCount: number;
  defaultBestCount: number;
  defaultFormat: VideoToPictureOutputFormat;
  jpegQuality: number; // 1-100
  webpQuality: number; // 1-100
  losslessOutput: boolean;
  defaultResolution: 'original' | '2160p' | '1440p' | '1080p' | '720p' | 'custom';
  customMaxWidth: number;
  customMaxHeight: number;
  preserveAspectRatio: boolean;
  defaultDestination: VideoToPictureDestination;
  folderGrouping: VideoToPictureFolderGrouping;
  customDestinationFolder: string;
  filenamePattern: string;
  skipBlurryFrames: boolean;
  skipDarkFrames: boolean;
  skipOverexposedFrames: boolean;
  skipBlackFrames: boolean;
  skipDuplicateFrames: boolean;
  preferSharpFrames: boolean;
  preferFaces: boolean;
  minQualityThreshold: number; // 0-95
  minTimeGapSec: number;
  sceneSensitivity: number; // 0.05-0.80
  aiSamplingIntervalSec: number; // 0.25-10.0
  maxOutputCount: number; // 1-2000
  tempCacheLimitMb: number; // 128-4096
  cpuLimitPercent: number; // 20-100
  processingConcurrency: number; // 1-8
  hardwareAcceleration: 'auto' | 'vaapi' | 'qsv' | 'software';
  windowsWorkerMode: VideoToPictureWorkerTarget;
  autoGalleryIndexing: boolean;
  reviewBeforeExport: boolean;
}

export interface ModuleConfig {
  id: NavSection;
  label: string;
  group: 'LIBRARY' | 'AI & ECOSYSTEM' | 'TOOLS' | 'MANAGEMENT';
  enabled: boolean;
  pinned: boolean;
  lockedCore: boolean; // Cannot be disabled via appearance customization
  order: number;
}

export type DashboardCardId =
  | 'library_overview'
  | 'recent_media'
  | 'albums_spotlight'
  | 'people_ai'
  | 'pending_reviews'
  | 'storage_usage'
  | 'active_tasks'
  | 'ecosystem_devices'
  | 'sync_backup'
  | 'media_health'
  | 'quick_actions';

export interface DashboardCardConfig {
  id: DashboardCardId;
  label: string;
  visible: boolean;
  order: number;
}

export type MediaKind = 'photo' | 'video';

export interface MediaItem {
  id: number;
  path: string;
  name: string;
  folder: string;
  kind: MediaKind;
  date: string;
  size: number;
  width: number;
  height: number;
  duration?: number;
  fps?: number;
  codec?: string;
  isVfr?: boolean;
  isHdr?: boolean;
  rotation?: number;
  fav: boolean;
  hidden: boolean;
  trashDate: string | null;
  hash: string;
  phash: string;
  faces: number;
  reviewed: boolean;
  camera?: string;
  location?: string;
  src: string;
  streamSrc?: string;
  healthStatus: 'ok' | 'unchecked' | 'corrupted' | 'unreadable' | 'missing' | 'unsupported' | 'recovered';
  // Video-to-Picture provenance metadata (links extracted pictures back to their source video)
  sourceVideoPath?: string;
  sourceVideoName?: string;
  sourceTimestampSec?: number;
  sourceFrameNumber?: number;
  extractionMode?: VideoToPictureMode;
  qualityScore?: number;
}

export interface Album {
  id: number;
  name: string;
  description: string;
  created: string;
  mediaPaths: string[];
}

export interface PersonProfile {
  personId: number;
  name: string;
  color: string;
  coverPath: string | null;
  coverCropUrl?: string;
  mediaCount?: number;
  photoCount?: number;
  videoCount?: number;
  pendingCount?: number;
  verifiedRefs: number;
  refVersion: number;
  lastScanAt: string | null;
  subscribed: boolean;
  mediaPaths: string[];
  rejectedPaths: string[];
}

export interface PendingFaceReview {
  id: number;
  personName: string;
  path: string;
  confidence: number;
  matchStatus: 'pending_review' | 'auto_assigned' | 'confirmed' | 'rejected' | 'skipped';
  bbox: { x: number; y: number; w: number; h: number };
  qualityStatus: 'ok' | 'unclear';
  cropUrl?: string;
  mediaId?: number | null;
  mediaKind?: string;
  orientation?: string;
  faceIdx?: number;
  date?: string;
}

export interface PersonGroupMember {
  id?: number;
  group_id: string;
  member_type: 'person' | 'album';
  member_name: string;
  is_private?: number | boolean;
  added_at?: string;
}

export interface PersonGroup {
  id?: number;
  group_id: string;
  name: string;
  cover_media_path?: string | null;
  person_ids?: number[];
  sub_album_count?: number;
  members: PersonGroupMember[];
  created_at?: string;
  updated_at?: string;
}

export interface MobileSyncRule {
  rule_id: string;
  device_id: string;
  phone_folder: string;
  pc_dest_folder: string;
  sync_mode: 'phone_to_pc' | 'pc_to_phone' | 'two_way_additive' | 'upload_only' | 'download_only' | 'two_way';
  enabled: boolean;
  exclude_private?: boolean;
  last_sync_at?: string | null;
}

export interface SystemDiagnosticsReport {
  ok: boolean;
  controllerVersion: string;
  aiModelVersion: string;
  pythonVersion: string;
  sqliteVersion: string;
  operatingMode: string;
  safePreviewMode: boolean;
  externalMediaReadOnly: boolean;
  driveMounted: boolean;
  database: {
    path: string;
    journalMode: string;
    integrityOk: boolean;
    mediaCount: number;
    peopleCount: number;
  };
  models: {
    yunetPresent: boolean;
    yunetPath: string;
    sfacePresent: boolean;
    sfacePath: string;
  };
  tools: {
    ffmpeg: boolean;
    ffprobe: boolean;
  };
  hwaccels: string[];
  onlineTmHost: string;
  autoMergePolicy: string;
}

export type TaskStatus =
  | 'Running'
  | 'Preparing'
  | 'Paused'
  | 'Cooling Break'
  | 'Queued'
  | 'Scheduled'
  | 'Completed'
  | 'Completed with Pending Review'
  | 'Awaiting Profile Verification'
  | 'Interrupted'
  | 'Failed'
  | 'Cancelled';

export type TaskType =
  | 'person_scan'
  | 'face_extract'
  | 'health_check'
  | 'duplicate_scan'
  | 'v2p_manual'
  | 'v2p_interval'
  | 'v2p_scene'
  | 'v2p_smart'
  | 'v2p_people'
  | 'v2p_batch';

export interface AITask {
  taskId: string;
  personId: number;
  personName: string;
  taskType: TaskType | string;
  priority: number;
  createdAt: string;
  scheduledStart: string | null;
  executionDevice: string;
  status: TaskStatus;
  totalWork: number;
  completedWork: number;
  failedWork: number;
  pendingReviewCount: number;
  profileVersion: number;
  modelVersion: string;
  sourceVideoPath?: string;
  currentStage?: string;
  currentFile?: string;
  errorInfo?: string | null;
  speedFps?: number;
  etaSec?: number;
  elapsedSec?: number;
  scopeJson?: string | null;
}

export interface ScanScopeConfig {
  scope_type:
    | 'entire_library'
    | 'unprocessed'
    | 'pending_review'
    | 'rescan_all'
    | 'albums'
    | 'folders'
    | 'selected_media'
    | 'person_album';
  targets?: string[];
  media_kind?: 'both' | 'photo' | 'video';
  scan_mode?: 'new' | 'unprocessed' | 'all';
  include_subfolders?: boolean;
}

export interface ConnectedWorker {
  deviceId: string;
  name: string;
  platform: 'Windows' | 'Linux' | 'macOS';
  cpuModel: string;
  cpuPercent: number;
  ramUsedGb: number;
  ramTotalGb: number;
  threads: number;
  status: 'online' | 'busy' | 'pending_approval' | 'offline';
  approved: boolean;
  lastHeartbeat: string;
  jobsCompleted: number;
  ed25519Fingerprint: string;
  macAddress?: string;
}

export interface MobileDevice {
  deviceId: string;
  name: string;
  model: string;
  osVersion?: string;
  ipAddress?: string;
  installationType: 'normal' | 'secure_folder';
  appVersion: string;
  pairedAt: string;
  lastSyncAt: string;
  syncedCount: number;
  pendingUpload: number;
  privateAuthorized: boolean;
  permissions?: Record<string, boolean>;
  status: 'connected' | 'idle' | 'revoked' | 'pending';
}

export interface DuplicateGroup {
  groupId: number;
  reason: 'exact_sha256' | 'perceptual_dhash';
  similarity: number;
  paths: string[];
  keptPath: string | null;
  ignored: boolean;
}

export interface VaultEntry {
  id: string;
  name: string;
  mimeType: string;
  size: number;
  addedAt: string;
  saltB64: string;
  ivB64: string;
  cipherB64: string;
}

export interface AuditLogEntry {
  id: string;
  ts: string;
  actor: string;
  action: string;
  target: string;
  ip: string;
}

export interface CrossDeviceSyncPrefs {
  enabled: boolean;
  syncTheme: boolean;
  syncAccent: boolean;
  syncGallerySort: boolean;
  syncFavourites: boolean;
  syncAlbumPrefs: boolean;
  syncDashboard: boolean;
  syncModuleVisibility: boolean;
  conflictStrategy: 'newest_wins' | 'desktop_wins' | 'ask_manual';
  lastSyncedAt: string | null;
}

export interface AppSettings {
  // 1. Appearance & Themes
  themeId: ThemeId;
  followSystemTheme: boolean;
  // 2. Accent & Typography
  accentId: AccentId;
  fontFamily: 'jakarta' | 'inter' | 'system';
  uiScale: number; // 90 - 120
  // 3. Layout & Rendering Performance
  performanceProfile: PerformanceProfileId;
  renderingMode: RenderingMode;
  glassOpacity: number; // 0.55 - 1.0
  reducedMotion: boolean;
  density: DensityMode;
  sidebarCollapsed: boolean;
  // 6. Gallery & Media
  galleryLayout: GalleryLayoutMode;
  thumbnailSize: number; // 140 - 280
  thumbnailQuality: 'fast' | 'balanced' | 'high';
  defaultTimeScope: TimeScope;
  gallerySort: GallerySortKey;
  showHiddenMedia: boolean;
  videoHoverPreview: boolean;
  showMetadataBadges: boolean;
  // 7. Viewer & Slideshow
  slideshowIntervalSec: number;
  viewerZoomStep: number;
  viewerShowExifPanel: boolean;
  // 8. Photo & Video Editor + Video to Picture
  editorPreserveOriginal: boolean;
  editorExportFormat: 'png' | 'jpeg' | 'webp';
  videoDefaultResolution: 'source' | '2160p' | '1080p' | '720p';
  v2p: VideoToPictureSettings;
  // 9. AI Engine & People
  autoAssignThreshold: number; // 0.80 - 0.98
  reviewThreshold: number; // 0.60 - 0.85
  faceMinQualityScore: number; // 0.40 - 0.90
  aiScanScope: 'incremental' | 'full_library' | 'selected_folders';
  aiBackgroundProcessing: boolean;
  manualOnlyPeopleLock: true; // Enforced invariant: never auto-merge
  // 10. Task Queue & Workers
  maxWorkerThreads: number;
  cpuLimitPercent: number;
  ramLimitMb: number;
  defaultTaskPriority: number;
  // 11. Android Sync & Backup
  autoBackupEnabled: boolean;
  syncDirection: 'bidirectional' | 'android_to_desktop' | 'desktop_to_android';
  syncConflictPolicy: 'keep_both' | 'skip_existing' | 'manual_review';
  transferConcurrency: number;
  wifiOnlySync: boolean;
  backupDestination: string;
  // 12. Connected Devices & Pairing
  lanDiscoveryEnabled: boolean;
  controllerUrl: string;
  onlineTmPort: number;
  controllerBindHost: string;
  tailscalePrivateOnly: boolean;
  // 13. Private Vault & Security
  vaultAutoLockMinutes: number;
  privateSessionTimeoutMin: number;
  maskSensitiveThumbnails: boolean;
  requirePinForVault: boolean;
  redactLogs: boolean;
  // 14. Storage & External Drives
  mediaRootPath: string;
  dbLocation: string;
  cacheLocation: string;
  cacheLimitMb: number;
  modelDirPath: string;
  driveMounted: boolean;
  hardwareAcceleration: boolean;
  // 15. Cross-Device Settings Sync
  settingsSync: CrossDeviceSyncPrefs;
  // 16. Desktop System & Shortcuts
  startOnLogin: boolean;
  minimizeToTray: boolean;
  backgroundController: boolean;
  desktopNotifications: boolean;
  fileAssociations: boolean;
  updateChannel: 'stable' | 'rc';
  // 17. Runtime & Diagnostics
  runtimeMode: RuntimeMode;
  logLevel: 'error' | 'warn' | 'info' | 'debug';
}

export interface BackendConnectionState {
  status: 'preview_mode' | 'connecting' | 'connected' | 'disconnected';
  controllerVersion: string | null;
  apiVersion: string | null;
  lastCheckedAt: string | null;
  errorMessage: string | null;
  operatingMode?: 'readonly_preview' | 'functional_test' | 'standard';
  safePreviewMode?: boolean;
  functionalTestMode?: boolean;
  externalMediaReadOnly?: boolean;
  isolatedDbPath?: string | null;
  backupExists?: boolean;
  backupUpdatedAt?: string | null;
  v9OutputDir?: string | null;
  driveMounted?: boolean;
  pendingReviewTotal?: number;
  pendingReviewCountsByPerson?: Record<string, number>;
  faceEmbeddingsCount?: number;
  storageInfo?: {
    totalBytes: number;
    freeBytes: number;
    usedBytes: number;
    libraryRoot: string;
  };
}
