// Typed HTTP + SSE client strictly aligned with PhotoStudio-Contracts/openapi.yaml (v1.1.1-ps7.0.0)
// Covers all 56 frozen OpenAPI paths (62 operations) plus additive V9 desktop bridge routes.
// Never silently falls back to mock data when used in Native Production Mode.

export const PHOTOSTUDIO_CONTRACT_VERSION = '1.1.1-ps7.0.0';
export const PHOTOSTUDIO_DISCOVERY_PORT = 8766;
export const PHOTOSTUDIO_DISCOVERY_MESSAGE = 'PHOTOSTUDIO_DISCOVER_V1';

export interface ClientCredentials {
  baseUrl: string;
  deviceId?: string;
  authToken?: string;
  privateSessionToken?: string;
}

export interface ControllerHealthResponse {
  ok: boolean;
  status?: string;
  version?: string;
  api_version?: string;
  controller_version?: string;
}

export interface CapabilitiesResponse {
  api_version: string;
  controller_version: string;
  contract_version?: string;
  features?: string[];
}

export interface LibraryPageResponse {
  items: Array<{
    id: number;
    path: string;
    kind: 'photo' | 'video';
    date: string;
    size: number;
    width?: number;
    height?: number;
    duration?: number;
    fav?: boolean;
  }>;
  limit: number;
  offset: number;
  total?: number;
}

export class BackendUnavailableError extends Error {
  public readonly endpoint: string;
  public readonly statusCode?: number;

  constructor(message: string, endpoint: string, statusCode?: number) {
    super(message);
    this.name = 'BackendUnavailableError';
    this.endpoint = endpoint;
    this.statusCode = statusCode;
  }
}

function safeId(value: number | string): string {
  return encodeURIComponent(String(value));
}

export const API_ENDPOINTS = {
  // All 56 OpenAPI v1.1.1-ps7.0.0 paths
  health: '/api/mobile/v1/health',
  openapiJson: '/api/mobile/v1/openapi.json',
  pair: '/api/mobile/v1/pair',
  capabilities: '/api/mobile/v1/capabilities',
  authRenew: '/api/mobile/v1/auth/renew',
  authRevoke: '/api/mobile/v1/auth/revoke',
  info: '/api/mobile/v1/info',
  library: '/api/mobile/v1/library',
  favourites: '/api/mobile/v1/favourites',
  search: '/api/mobile/v1/search',
  mediaById: (id: number | string) => `/api/mobile/v1/media/${safeId(id)}`,
  thumbnailById: (id: number | string) => `/api/mobile/v1/thumbnails/${safeId(id)}`,
  mediaStreamById: (id: number | string) => `/api/mobile/v1/media/stream/${safeId(id)}`,
  mediaDownload: '/api/mobile/v1/media/download',
  mediaEdited: '/api/mobile/v1/media/edited',
  folders: '/api/mobile/v1/folders',
  albums: '/api/mobile/v1/albums',
  albumItems: '/api/mobile/v1/albums/items',
  mediaMove: '/api/mobile/v1/media/move',
  people: '/api/mobile/v1/people',
  peopleGroups: '/api/mobile/v1/people/groups',
  peopleReferences: '/api/mobile/v1/people/references',
  peopleProfileVerify: '/api/mobile/v1/people/profile/verify',
  peopleSubscriptions: '/api/mobile/v1/people/subscriptions',
  reviewsPending: '/api/mobile/v1/reviews/pending',
  reviewsDecide: '/api/mobile/v1/reviews/decide',
  reviewsBulk: '/api/mobile/v1/reviews/bulk',
  tasks: '/api/mobile/v1/tasks',
  taskAction: (taskId: string) => `/api/mobile/v1/tasks/${safeId(taskId)}/action`,
  workers: '/api/mobile/v1/workers',
  workersWol: '/api/mobile/v1/workers/wol',
  uploadsInit: '/api/mobile/v1/uploads/init',
  uploadsChunk: '/api/mobile/v1/uploads/chunk',
  uploadsFinalize: '/api/mobile/v1/uploads/finalize',
  transfersPreview: '/api/mobile/v1/transfers/preview',
  transfersHistory: '/api/mobile/v1/transfers/history',
  transferCancel: (transferId: string) => `/api/mobile/v1/transfers/${safeId(transferId)}/cancel`,
  syncDiff: '/api/mobile/v1/sync/diff',
  syncChanges: '/api/mobile/v1/sync/changes',
  syncRules: '/api/mobile/v1/sync/rules',
  eventsStream: '/api/mobile/v1/events/stream',
  eventsPoll: '/api/mobile/v1/events/poll',
  privateUnlock: '/api/mobile/v1/private/unlock',
  privateLibrary: '/api/mobile/v1/private/library',
  diagnostics: '/api/mobile/v1/diagnostics',
  apkManifest: '/api/mobile/v1/apk/manifest',
  apkDownload: (channel: string) => `/api/mobile/v1/apk/download/${safeId(channel)}`,
  apkUpload: '/api/mobile/v1/apk/upload',
  mediaHealth: '/api/mobile/v1/media_health',
  storage: '/api/mobile/v1/storage',
  trash: '/api/mobile/v1/trash',
  trashMove: '/api/mobile/v1/trash/move',
  trashRestore: '/api/mobile/v1/trash/restore',
  relayPending: '/api/mobile/v1/relay/pending',
  relayStage: '/api/mobile/v1/relay/stage',
  reportsSummary: '/api/mobile/v1/reports/summary',
  // Additive V9 Desktop Bridge endpoints
  desktopBootstrap: '/api/desktop/v1/bootstrap',
  desktopSnapshot: '/api/desktop/v1/library/snapshot',
  desktopLibraryPage: '/api/desktop/v1/library/page',
  desktopPeopleSummary: '/api/desktop/v1/people/summary',
  desktopPersonDetail: '/api/desktop/v1/people/detail',
  desktopReviewsPending: '/api/desktop/v1/reviews/pending',
  desktopFaceCrop: '/api/desktop/v1/faces/crop',
  desktopPerfProfile: '/api/desktop/v1/perf/profile',
  desktopDuplicates: '/api/desktop/v1/duplicates',
  desktopDuplicatesScan: '/api/desktop/v1/duplicates/scan',
  desktopDuplicatesIgnore: '/api/desktop/v1/duplicates/ignore',
  desktopTrashMove: '/api/desktop/v1/trash/move',
  desktopTrashRestore: '/api/desktop/v1/trash/restore',
  desktopUiPrefs: '/api/desktop/v1/ui_prefs',
  desktopSortingDrafts: '/api/desktop/v1/sorting/drafts',
  desktopVideoTrim: '/api/desktop/v1/editor/video/trim',
  desktopPhotoSave: '/api/desktop/v1/editor/photo/save',
  desktopWorkersManage: '/api/desktop/v1/workers/manage',
  desktopMobileManage: '/api/desktop/v1/mobile/manage',
  desktopMobileSync: '/api/desktop/v1/mobile/sync',
  desktopOnlineTm: '/api/desktop/v1/online_tm',
  desktopModeStatus: '/api/desktop/v1/mode/status',
  desktopModeSet: '/api/desktop/v1/mode/set',
  desktopModeRestore: '/api/desktop/v1/mode/restore',
  desktopReviewsDecide: '/api/desktop/v1/reviews/decide',
  desktopReviewsBulk: '/api/desktop/v1/reviews/bulk',
  desktopTasksStatus: '/api/desktop/v1/tasks/status',
  desktopTasksScan: '/api/desktop/v1/tasks/scan',
  desktopTasksScanEstimate: '/api/desktop/v1/tasks/scan_estimate',
  desktopTaskAction: (taskId: string) => `/api/desktop/v1/tasks/${safeId(taskId)}/action`,
  desktopFavouritesToggle: '/api/desktop/v1/favourites/toggle',
  desktopAlbumsManage: '/api/desktop/v1/albums/manage',
  desktopPeopleManage: '/api/desktop/v1/people/manage',
  desktopPeopleGroups: '/api/desktop/v1/people/groups',
  desktopMediaFaces: '/api/desktop/v1/media/faces',
  desktopMediaHealthRecover: '/api/desktop/v1/media_health/recover',
  desktopSystemDiagnostics: '/api/desktop/v1/system/diagnostics',
  v2pInspect: '/api/desktop/v1/v2p/inspect',
  v2pPreviewFrame: '/api/desktop/v1/v2p/frame_preview',
  v2pExtract: '/api/desktop/v1/v2p/extract',
  v2pTasks: '/api/desktop/v1/v2p/tasks',
  preferencesSync: '/api/mobile/v1/preferences/sync',
} as const;

export const FROZEN_OPENAPI_56_PATHS: ReadonlyArray<string> = [
  '/api/mobile/v1/health',
  '/api/mobile/v1/openapi.json',
  '/api/mobile/v1/pair',
  '/api/mobile/v1/capabilities',
  '/api/mobile/v1/auth/renew',
  '/api/mobile/v1/auth/revoke',
  '/api/mobile/v1/info',
  '/api/mobile/v1/library',
  '/api/mobile/v1/favourites',
  '/api/mobile/v1/search',
  '/api/mobile/v1/media/{id}',
  '/api/mobile/v1/thumbnails/{id}',
  '/api/mobile/v1/media/stream/{id}',
  '/api/mobile/v1/media/download',
  '/api/mobile/v1/media/edited',
  '/api/mobile/v1/folders',
  '/api/mobile/v1/albums',
  '/api/mobile/v1/albums/items',
  '/api/mobile/v1/media/move',
  '/api/mobile/v1/people',
  '/api/mobile/v1/people/groups',
  '/api/mobile/v1/people/references',
  '/api/mobile/v1/people/profile/verify',
  '/api/mobile/v1/people/subscriptions',
  '/api/mobile/v1/reviews/pending',
  '/api/mobile/v1/reviews/decide',
  '/api/mobile/v1/reviews/bulk',
  '/api/mobile/v1/tasks',
  '/api/mobile/v1/tasks/{task_id}/action',
  '/api/mobile/v1/workers',
  '/api/mobile/v1/workers/wol',
  '/api/mobile/v1/uploads/init',
  '/api/mobile/v1/uploads/chunk',
  '/api/mobile/v1/uploads/finalize',
  '/api/mobile/v1/transfers/preview',
  '/api/mobile/v1/transfers/history',
  '/api/mobile/v1/transfers/{transfer_id}/cancel',
  '/api/mobile/v1/sync/diff',
  '/api/mobile/v1/sync/changes',
  '/api/mobile/v1/sync/rules',
  '/api/mobile/v1/events/stream',
  '/api/mobile/v1/events/poll',
  '/api/mobile/v1/private/unlock',
  '/api/mobile/v1/private/library',
  '/api/mobile/v1/diagnostics',
  '/api/mobile/v1/apk/manifest',
  '/api/mobile/v1/apk/download/{channel}',
  '/api/mobile/v1/apk/upload',
  '/api/mobile/v1/media_health',
  '/api/mobile/v1/storage',
  '/api/mobile/v1/trash',
  '/api/mobile/v1/trash/move',
  '/api/mobile/v1/trash/restore',
  '/api/mobile/v1/relay/pending',
  '/api/mobile/v1/relay/stage',
  '/api/mobile/v1/reports/summary',
];

export class PhotoStudioApiClient {
  private creds: ClientCredentials;

  constructor(creds: ClientCredentials) {
    this.creds = { ...creds, baseUrl: creds.baseUrl.replace(/\/+$/, '') };
  }

  public updateCredentials(patch: Partial<ClientCredentials>): void {
    this.creds = {
      ...this.creds,
      ...patch,
      baseUrl: (patch.baseUrl ?? this.creds.baseUrl).replace(/\/+$/, ''),
    };
  }

  public buildHeaders(includePrivate = false): Record<string, string> {
    const headers: Record<string, string> = {
      Accept: 'application/json',
    };
    if (this.creds.deviceId) {
      headers['X-PhotoStudio-Mobile-Device'] = this.creds.deviceId;
    }
    if (this.creds.authToken) {
      headers['X-PhotoStudio-Mobile-Token'] = this.creds.authToken;
    }
    if (includePrivate) {
      headers['X-PhotoStudio-Private-Auth'] = '1';
      if (this.creds.privateSessionToken) {
        headers['X-PhotoStudio-Private-Session'] = this.creds.privateSessionToken;
      }
    }
    return headers;
  }

  public async request<T>(
    path: string,
    opts?: {
      method?: 'GET' | 'POST';
      body?: unknown;
      includePrivate?: boolean;
      signal?: AbortSignal;
      timeoutMs?: number;
    }
  ): Promise<T> {
    const url = `${this.creds.baseUrl}${path}`;
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), opts?.timeoutMs ?? 6000);
    const signal = opts?.signal ?? controller.signal;

    const headers = this.buildHeaders(opts?.includePrivate);
    if (opts?.body !== undefined) {
      headers['Content-Type'] = 'application/json';
    }

    try {
      const res = await fetch(url, {
        method: opts?.method ?? 'GET',
        credentials: 'include',
        headers,
        body: opts?.body !== undefined ? JSON.stringify(opts.body) : undefined,
        signal,
      });
      if (!res.ok) {
        throw new BackendUnavailableError(
          `Controller returned HTTP ${res.status} for ${path}`,
          path,
          res.status
        );
      }
      return (await res.json()) as T;
    } catch (err) {
      if (err instanceof BackendUnavailableError) throw err;
      const reason =
        err instanceof Error ? err.message : 'Unable to reach PhotoStudio Python controller';
      throw new BackendUnavailableError(reason, path);
    } finally {
      clearTimeout(timeout);
    }
  }

  public async checkHealth(signal?: AbortSignal): Promise<ControllerHealthResponse> {
    return this.request<ControllerHealthResponse>(API_ENDPOINTS.health, {
      signal,
      timeoutMs: 3500,
    });
  }

  public async getCapabilities(signal?: AbortSignal): Promise<CapabilitiesResponse> {
    return this.request<CapabilitiesResponse>(API_ENDPOINTS.capabilities, { signal });
  }

  public async pairDevice(payload: {
    pairing_code: string;
    device_name: string;
    platform: string;
    install_mode?: 'normal' | 'secure_folder';
  }): Promise<Record<string, unknown>> {
    return this.request(API_ENDPOINTS.pair, { method: 'POST', body: payload });
  }

  public async getLibrary(limit = 50, offset = 0, signal?: AbortSignal): Promise<LibraryPageResponse> {
    return this.request<LibraryPageResponse>(
      `${API_ENDPOINTS.library}?limit=${encodeURIComponent(limit)}&offset=${encodeURIComponent(offset)}`,
      { signal }
    );
  }

  public async getAlbums(signal?: AbortSignal): Promise<Record<string, unknown>> {
    return this.request(API_ENDPOINTS.albums, { signal });
  }

  public async getFolders(signal?: AbortSignal): Promise<Record<string, unknown>> {
    return this.request(API_ENDPOINTS.folders, { signal });
  }

  public async getPeople(signal?: AbortSignal): Promise<Record<string, unknown>> {
    return this.request(API_ENDPOINTS.people, { signal });
  }

  public async getPendingReviews(signal?: AbortSignal): Promise<Record<string, unknown>> {
    return this.request(API_ENDPOINTS.reviewsPending, { signal });
  }

  public async getTasks(signal?: AbortSignal): Promise<Record<string, unknown>> {
    return this.request(API_ENDPOINTS.tasks, { signal });
  }

  public async getWorkers(signal?: AbortSignal): Promise<Record<string, unknown>> {
    return this.request(API_ENDPOINTS.workers, { signal });
  }

  public async getMediaHealth(signal?: AbortSignal): Promise<Record<string, unknown>> {
    return this.request(API_ENDPOINTS.mediaHealth, { signal });
  }

  public async getStorage(signal?: AbortSignal): Promise<Record<string, unknown>> {
    return this.request(API_ENDPOINTS.storage, { signal });
  }

  public async getTrash(signal?: AbortSignal): Promise<Record<string, unknown>> {
    return this.request(API_ENDPOINTS.trash, { signal });
  }

  public async getDiagnostics(signal?: AbortSignal): Promise<Record<string, unknown>> {
    return this.request(API_ENDPOINTS.diagnostics, { signal });
  }

  public async unlockPrivateSession(password: string): Promise<{ session_token: string; expires_in: number }> {
    const res = await this.request<{ session_token: string; expires_in: number }>(
      API_ENDPOINTS.privateUnlock,
      { method: 'POST', body: { password } }
    );
    if (res.session_token) {
      this.updateCredentials({ privateSessionToken: res.session_token });
    }
    return res;
  }

  public async getPrivateLibrary(signal?: AbortSignal): Promise<LibraryPageResponse> {
    if (!this.creds.privateSessionToken) {
      throw new BackendUnavailableError(
        'Missing X-PhotoStudio-Private-Session token. Unlock private session first.',
        API_ENDPOINTS.privateLibrary,
        403
      );
    }
    return this.request<LibraryPageResponse>(API_ENDPOINTS.privateLibrary, {
      includePrivate: true,
      signal,
    });
  }

  public async decideReview(payload: {
    review_id: number;
    decision: 'confirm' | 'reject' | 'skip';
  }): Promise<Record<string, unknown>> {
    return this.request(API_ENDPOINTS.reviewsDecide, { method: 'POST', body: payload });
  }

  public async sendWorkerWol(deviceId: string): Promise<Record<string, unknown>> {
    return this.request(API_ENDPOINTS.workersWol, {
      method: 'POST',
      body: { device_id: deviceId },
    });
  }

  public async triggerTaskAction(
    taskId: string,
    action: 'pause' | 'resume' | 'cancel' | 'retry'
  ): Promise<Record<string, unknown>> {
    return this.request(API_ENDPOINTS.taskAction(taskId), {
      method: 'POST',
      body: { action },
    });
  }

  public getThumbnailUrl(mediaId: number | string, size = 320): string {
    return `${this.creds.baseUrl}${API_ENDPOINTS.thumbnailById(mediaId)}?size=${encodeURIComponent(size)}`;
  }

  public getMediaStreamUrl(mediaId: number | string): string {
    return `${this.creds.baseUrl}${API_ENDPOINTS.mediaStreamById(mediaId)}`;
  }

  public async inspectVideoForExtraction(videoPath: string, signal?: AbortSignal): Promise<Record<string, unknown>> {
    return this.request(API_ENDPOINTS.v2pInspect, {
      method: 'POST',
      body: { video_path: videoPath },
      signal,
    });
  }

  public async captureVideoFramePreview(
    payload: {
      video_path: string;
      timestamp_sec: number;
      output_format?: string;
      jpeg_quality?: number;
      max_width?: number;
      max_height?: number;
    },
    signal?: AbortSignal
  ): Promise<Record<string, unknown>> {
    return this.request(API_ENDPOINTS.v2pPreviewFrame, {
      method: 'POST',
      body: payload,
      signal,
      timeoutMs: 15000,
    });
  }

  public async bootstrapDesktopSession(signal?: AbortSignal): Promise<{
    ok: boolean;
    device_id: string;
    auth_token: string;
    controller_version: string;
    api_version: string;
    media_root?: string;
    data_dir?: string;
    hwaccels?: string[];
    models_present?: boolean;
  }> {
    const res = await this.request<{
      ok: boolean;
      device_id: string;
      auth_token: string;
      controller_version: string;
      api_version: string;
      media_root?: string;
      data_dir?: string;
      hwaccels?: string[];
      models_present?: boolean;
    }>(API_ENDPOINTS.desktopBootstrap, { method: 'POST', body: {}, signal, timeoutMs: 4000 });
    if (res.device_id && res.auth_token) {
      this.updateCredentials({ deviceId: res.device_id, authToken: res.auth_token });
    }
    return res;
  }

  public async getLibrarySnapshot(limit = 50000, signal?: AbortSignal, compact = false): Promise<Record<string, unknown>> {
    return this.request(`${API_ENDPOINTS.desktopSnapshot}?limit=${encodeURIComponent(limit)}&compact=${compact ? '1' : '0'}`, {
      signal,
      timeoutMs: 12000,
    });
  }

  public getFaceCropUrl(
    cropType: 'person' | 'review' | 'ref',
    opts: { id?: number | string; name?: string; size?: number }
  ): string {
    const q = new URLSearchParams();
    q.set('type', cropType);
    if (opts.id !== undefined) q.set('id', String(opts.id));
    if (opts.name) q.set('name', opts.name);
    q.set('size', String(opts.size ?? 192));
    return `${this.creds.baseUrl}${API_ENDPOINTS.desktopFaceCrop}?${q.toString()}`;
  }

  public async getPeopleSummary(
    params?: { search?: string; sort?: 'media_desc' | 'name_asc' | 'pending_desc' | 'refs_desc' },
    signal?: AbortSignal
  ): Promise<{ people: Array<Record<string, unknown>>; total: number }> {
    const q = new URLSearchParams();
    if (params?.search) q.set('q', params.search);
    if (params?.sort) q.set('sort', params.sort);
    return this.request(`${API_ENDPOINTS.desktopPeopleSummary}?${q.toString()}`, { signal, timeoutMs: 8000 });
  }

  public async getPersonDetail(
    params: {
      name: string;
      tab?: 'all' | 'photos' | 'videos' | 'refs' | 'pending';
      sort?: 'date_desc' | 'date_asc' | 'size_desc';
      offset?: number;
      limit?: number;
    },
    signal?: AbortSignal
  ): Promise<{
    person: Record<string, unknown>;
    tab: string;
    offset: number;
    limit: number;
    total: number;
    items: Array<Record<string, unknown>>;
  }> {
    const q = new URLSearchParams();
    q.set('name', params.name);
    if (params.tab) q.set('tab', params.tab);
    if (params.sort) q.set('sort', params.sort);
    q.set('offset', String(params.offset ?? 0));
    q.set('limit', String(params.limit ?? 80));
    return this.request(`${API_ENDPOINTS.desktopPersonDetail}?${q.toString()}`, { signal, timeoutMs: 8000 });
  }

  public async getPendingReviewsPage(
    params?: {
      person?: string;
      status?: string;
      mediaKind?: 'all' | 'photo' | 'video';
      minConf?: number;
      maxConf?: number;
      sort?: 'conf_desc' | 'conf_asc' | 'recent';
      offset?: number;
      limit?: number;
      includeCounts?: boolean;
    },
    signal?: AbortSignal
  ): Promise<{
    total: number;
    offset: number;
    limit: number;
    items: Array<Record<string, unknown>>;
    countsByPerson?: Record<string, number>;
  }> {
    const q = new URLSearchParams();
    if (params?.person) q.set('person', params.person);
    if (params?.status) q.set('status', params.status);
    if (params?.mediaKind && params.mediaKind !== 'all') q.set('media_kind', params.mediaKind);
    if (params?.minConf !== undefined) q.set('min_conf', String(params.minConf));
    if (params?.maxConf !== undefined) q.set('max_conf', String(params.maxConf));
    if (params?.sort) q.set('sort', params.sort);
    q.set('offset', String(params?.offset ?? 0));
    q.set('limit', String(params?.limit ?? 80));
    if (params?.includeCounts) q.set('include_counts', '1');
    return this.request(`${API_ENDPOINTS.desktopReviewsPending}?${q.toString()}`, { signal, timeoutMs: 8000 });
  }

  public async getLibraryPage(
    params?: {
      kind?: 'all' | 'photo' | 'video';
      fav?: boolean;
      folder?: string;
      albumId?: number;
      search?: string;
      sort?: 'date_desc' | 'date_asc' | 'size_desc';
      offset?: number;
      limit?: number;
    },
    signal?: AbortSignal
  ): Promise<{ total: number; offset: number; limit: number; items: Array<Record<string, unknown>> }> {
    const q = new URLSearchParams();
    if (params?.kind) q.set('kind', params.kind);
    if (params?.fav) q.set('fav', '1');
    if (params?.folder) q.set('folder', params.folder);
    if (params?.albumId !== undefined) q.set('album_id', String(params.albumId));
    if (params?.search) q.set('q', params.search);
    if (params?.sort) q.set('sort', params.sort);
    q.set('offset', String(params?.offset ?? 0));
    q.set('limit', String(params?.limit ?? 120));
    return this.request(`${API_ENDPOINTS.desktopLibraryPage}?${q.toString()}`, { signal, timeoutMs: 8000 });
  }

  public async getPerfProfile(signal?: AbortSignal): Promise<Record<string, unknown>> {
    return this.request(API_ENDPOINTS.desktopPerfProfile, { signal, timeoutMs: 4000 });
  }

  public async setPerfProfile(
    payload: { profile: string; cvThreads?: number; workerConcurrency?: number; thumbDecodeDim?: number; faceTiling?: boolean },
    signal?: AbortSignal
  ): Promise<Record<string, unknown>> {
    return this.request(API_ENDPOINTS.desktopPerfProfile, { method: 'POST', body: payload, signal, timeoutMs: 4000 });
  }

  public async trimVideo(
    payload: { video_path: string; start_sec: number; end_sec: number; mute?: boolean; resolution?: string },
    signal?: AbortSignal
  ): Promise<{ ok: boolean; original_preserved: boolean; output_rel_path: string; output_abs_path: string; duration_sec: number }> {
    return this.request(API_ENDPOINTS.desktopVideoTrim, {
      method: 'POST',
      body: payload,
      signal,
      timeoutMs: 90000,
    });
  }

  public async saveEditedPhoto(
    payload: { source_path: string; data_url: string },
    signal?: AbortSignal
  ): Promise<{ ok: boolean; original_preserved: boolean; output_rel_path: string; output_abs_path: string; width: number; height: number; size: number }> {
    return this.request(API_ENDPOINTS.desktopPhotoSave, {
      method: 'POST',
      body: payload,
      signal,
      timeoutMs: 30000,
    });
  }

  public async saveSortingDrafts(
    sortingDrafts: Record<string, string>,
    signal?: AbortSignal
  ): Promise<{ ok: boolean; count: number }> {
    return this.request(API_ENDPOINTS.desktopSortingDrafts, {
      method: 'POST',
      body: { sortingDrafts },
      signal,
      timeoutMs: 8000,
    });
  }

  public async manageWorker(payload: { action: 'approve' | 'revoke' | 'wol'; deviceId: string }): Promise<{ ok: boolean; deviceId: string; approved?: boolean; wolSent?: boolean; macAddress?: string }> {
    return this.request(API_ENDPOINTS.desktopWorkersManage, { method: 'POST', body: payload, timeoutMs: 8000 });
  }

  public async manageMobileDevice(payload: {
    action: 'pair_code' | 'approve' | 'revoke' | 'set_permissions';
    deviceId?: string;
    host?: string;
    port?: number;
    permissions?: Record<string, boolean>;
    privateAuthorized?: boolean;
  }): Promise<Record<string, unknown>> {
    return this.request(API_ENDPOINTS.desktopMobileManage, { method: 'POST', body: payload, timeoutMs: 8000 });
  }

  public async manageMobileSync(payload: {
    action: 'list_rules' | 'upsert_rule' | 'toggle_rule' | 'delete_rule' | 'trigger_diff';
    deviceId?: string;
    ruleId?: string;
    phoneFolder?: string;
    pcDestFolder?: string;
    syncMode?: string;
    enabled?: boolean;
  }): Promise<Record<string, unknown>> {
    return this.request(API_ENDPOINTS.desktopMobileSync, { method: 'POST', body: payload, timeoutMs: 12000 });
  }

  public async controlOnlineTaskManager(payload: { action: 'start' | 'stop' | 'enable' | 'disable' | 'restart' | 'set_password'; password?: string }): Promise<Record<string, unknown>> {
    return this.request(API_ENDPOINTS.desktopOnlineTm, { method: 'POST', body: payload, timeoutMs: 8000 });
  }

  public async syncPreferences(prefs: Record<string, unknown>, signal?: AbortSignal): Promise<Record<string, unknown>> {
    return this.request(API_ENDPOINTS.preferencesSync, { method: 'POST', body: prefs, signal });
  }

  public async startVideoToPictureExtraction(
    payload: Record<string, unknown>,
    signal?: AbortSignal
  ): Promise<Record<string, unknown>> {
    return this.request(API_ENDPOINTS.v2pExtract, {
      method: 'POST',
      body: payload,
      signal,
      timeoutMs: 60000,
    });
  }

  public async getOperatingModeStatus(signal?: AbortSignal): Promise<Record<string, unknown>> {
    return this.request(API_ENDPOINTS.desktopModeStatus, { signal, timeoutMs: 4000 });
  }

  public async setOperatingMode(
    operatingMode: 'readonly_preview' | 'functional_test',
    confirm = false
  ): Promise<Record<string, unknown>> {
    return this.request(API_ENDPOINTS.desktopModeSet, {
      method: 'POST',
      body: { operatingMode, confirm },
      timeoutMs: 25000,
    });
  }

  public async restoreIsolatedDbBackup(confirm: boolean): Promise<Record<string, unknown>> {
    return this.request(API_ENDPOINTS.desktopModeRestore, {
      method: 'POST',
      body: { confirm },
      timeoutMs: 25000,
    });
  }

  public async decidePendingReview(payload: {
    reviewId?: number;
    personName?: string;
    path?: string;
    faceIdx?: number;
    decision: 'confirmed' | 'rejected' | 'skipped';
  }): Promise<{ ok: boolean; review_id?: number; status: string; audit_id?: string | null; idempotent?: boolean }> {
    return this.request(API_ENDPOINTS.desktopReviewsDecide, { method: 'POST', body: payload, timeoutMs: 8000 });
  }

  public async bulkPendingReviews(payload: {
    action?: 'undo';
    auditId?: string;
    decision?: 'confirmed' | 'rejected' | 'skipped';
    items?: Array<{ reviewId?: number; personName?: string; path?: string; faceIdx?: number }>;
    filterScope?: { person?: string; status?: string; media_kind?: string; min_conf?: number; max_conf?: number };
    limit?: number;
  }): Promise<{ ok: boolean; audit_id?: string | null; affected_count?: number; restored_count?: number; affected_ids?: number[] }> {
    return this.request(API_ENDPOINTS.desktopReviewsBulk, { method: 'POST', body: payload, timeoutMs: 20000 });
  }

  public async getTasksStatus(signal?: AbortSignal): Promise<{ tasks: Array<Record<string, unknown>> }> {
    return this.request(API_ENDPOINTS.desktopTasksStatus, { signal, timeoutMs: 6000 });
  }

  public async estimateScanScope(payload: {
    personName?: string;
    scope: Record<string, unknown>;
  }): Promise<{ total_files: number; photos: number; videos: number }> {
    return this.request(API_ENDPOINTS.desktopTasksScanEstimate, { method: 'POST', body: payload, timeoutMs: 8000 });
  }

  public async startPersonScan(payload: {
    personName?: string;
    personNames?: string[];
    priority?: number;
    scanMode?: 'new' | 'unprocessed' | 'all';
    scope?: Record<string, unknown>;
  }): Promise<{ status: string; task_id: string; deduplicated?: boolean; tasks?: Array<Record<string, unknown>> }> {
    return this.request(API_ENDPOINTS.desktopTasksScan, { method: 'POST', body: payload, timeoutMs: 12000 });
  }

  public async performTaskAction(
    taskId: string,
    action: 'pause' | 'resume' | 'cancel' | 'retry' | 'remove'
  ): Promise<{ ok: boolean; tasks: Array<Record<string, unknown>> }> {
    return this.request(API_ENDPOINTS.desktopTaskAction(taskId), { method: 'POST', body: { action }, timeoutMs: 8000 });
  }

  public async toggleFavourite(path: string, fav?: boolean): Promise<{ ok: boolean; path: string; fav: boolean }> {
    return this.request(API_ENDPOINTS.desktopFavouritesToggle, { method: 'POST', body: { path, fav }, timeoutMs: 6000 });
  }

  public async manageAlbum(payload: Record<string, unknown>): Promise<Record<string, unknown>> {
    return this.request(API_ENDPOINTS.desktopAlbumsManage, { method: 'POST', body: payload, timeoutMs: 8000 });
  }

  public async managePerson(payload: Record<string, unknown>): Promise<Record<string, unknown>> {
    return this.request(API_ENDPOINTS.desktopPeopleManage, { method: 'POST', body: payload, timeoutMs: 8000 });
  }

  public async getPeopleGroups(signal?: AbortSignal): Promise<{ ok: boolean; groups: Array<Record<string, unknown>> }> {
    return this.request(API_ENDPOINTS.desktopPeopleGroups, { signal, timeoutMs: 8000 });
  }

  public async managePeopleGroup(payload: {
    action: 'list' | 'create' | 'rename' | 'add_member' | 'remove_member' | 'ungroup';
    groupId?: string | number;
    name?: string;
    newName?: string;
    memberType?: 'person' | 'album';
    memberName?: string;
    personIds?: number[];
  }): Promise<{ ok: boolean; groups: Array<Record<string, unknown>>; profilesPreserved?: boolean }> {
    return this.request(API_ENDPOINTS.desktopPeopleGroups, { method: 'POST', body: payload, timeoutMs: 8000 });
  }

  public async getSystemDiagnostics(signal?: AbortSignal): Promise<Record<string, unknown>> {
    return this.request(API_ENDPOINTS.desktopSystemDiagnostics, { signal, timeoutMs: 8000 });
  }

  public async getMediaDetectedFaces(path: string): Promise<{ path: string; faces: Array<Record<string, unknown>> }> {
    return this.request(`${API_ENDPOINTS.desktopMediaFaces}/prepare`, { method: 'POST', body: { path }, timeoutMs: 60000 });
  }

  public async scanDuplicates(limit = 2500): Promise<{ ok: boolean; groupsCount: number; duplicates: Array<Record<string, unknown>> }> {
    return this.request(API_ENDPOINTS.desktopDuplicatesScan, { method: 'POST', body: { limit }, timeoutMs: 60000 });
  }

  public async ignoreDuplicateGroup(groupId: number): Promise<{ ok: boolean; groupId: number; ignored: boolean }> {
    return this.request(API_ENDPOINTS.desktopDuplicatesIgnore, { method: 'POST', body: { groupId }, timeoutMs: 8000 });
  }

  public async moveToTrash(paths: string[]): Promise<{ ok: boolean; count: number }> {
    return this.request(API_ENDPOINTS.desktopTrashMove, { method: 'POST', body: { paths }, timeoutMs: 15000 });
  }

  public async restoreFromTrash(paths: string[]): Promise<{ ok: boolean; count: number }> {
    return this.request(API_ENDPOINTS.desktopTrashRestore, { method: 'POST', body: { paths }, timeoutMs: 15000 });
  }

  public async getDesktopUiPrefs(): Promise<{ ok: boolean; prefs: Record<string, unknown> }> {
    return this.request(API_ENDPOINTS.desktopUiPrefs, { timeoutMs: 5000 });
  }

  public async saveDesktopUiPrefs(prefs: Record<string, unknown>): Promise<{ ok: boolean; prefs: Record<string, unknown> }> {
    return this.request(API_ENDPOINTS.desktopUiPrefs, { method: 'POST', body: { prefs }, timeoutMs: 5000 });
  }
}
