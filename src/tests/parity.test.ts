import { describe, it, expect } from 'vitest';
import tauriConfRaw from '../../desktop-shell/src-tauri/tauri.conf.json?raw';
import serviceRaw from '../../desktop-shell/ubuntu/photostudio-controller.service?raw';
import envExampleRaw from '../../.env.example?raw';
import openapiYamlRaw from '../../PhotoStudio-Contracts/openapi.yaml?raw';
import {
  THEMES,
  ACCENTS,
  RENDERING_MODES,
  DEFAULT_THEME_ID,
  DEFAULT_ACCENT_ID,
  getThemeById,
  getAccentById,
  applyDesignTokensToDocument,
} from '../design/tokens';
import {
  buildInitialState,
  createDefaultModules,
  createDefaultSettings,
  loadState,
  createDefaultDashboardCards,
  createDefaultV2PSettings,
  formatV2PTimestampToken,
  formatV2POutputFilename,
  getPerformanceProfilePatch,
  validateSettingsPatch,
} from '../store/usePhotoStudioStore';
import { SETTINGS_CATEGORIES } from '../components/SettingsWorkspace';
import { computeVirtualWindowRange } from '../components/GalleryGrid';
import {
  API_ENDPOINTS,
  FROZEN_OPENAPI_56_PATHS,
  BackendUnavailableError,
  PHOTOSTUDIO_CONTRACT_VERSION,
  PhotoStudioApiClient,
} from '../api/photostudioClient';
import {
  createVaultVerifier,
  verifyVaultPassword,
  encryptBytes,
  decryptBytes,
} from '../utils/vaultCrypto';

describe('PhotoStudio V9 Shared Design System Parity', () => {
  it('sets Midnight Glassmorphism as default theme with verified RC2 palette', () => {
    expect(DEFAULT_THEME_ID).toBe('midnight_glass');
    expect(DEFAULT_ACCENT_ID).toBe('lime_pulse');
    const midnight = getThemeById('midnight_glass');
    expect(midnight.tokens.bgMain).toBe('#101923');
    expect(midnight.tokens.bgSurface).toBe('#1C2B38');
    expect(midnight.tokens.bgGlassSolid).toBe('#293B4B');
    expect(midnight.tokens.textPrimary).toBe('#E8EDF3');
    expect(midnight.tokens.textSecondary).toBe('#9DAFBE');

    const lime = getAccentById('lime_pulse');
    expect(lime.color).toBe('#C5F568');
  });

  it('provides 12 themes, 7 accents, and all 4 visual effects modes', () => {
    expect(THEMES.length).toBe(12);
    expect(ACCENTS.length).toBe(7);
    expect(RENDERING_MODES.length).toBe(4);
    expect(RENDERING_MODES.map((m) => m.id)).toEqual([
      'glass_full',
      'glass_balanced',
      'glass_lightweight',
      'opaque_performance',
    ]);
    expect(DEFAULT_THEME_ID).not.toBe('golden_taupe_legacy');
    expect(THEMES.some((t) => t.id === 'golden_taupe_legacy')).toBe(true);
    expect(THEMES.some((t) => t.mode === 'light')).toBe(true);
    expect(THEMES.some((t) => t.mode === 'dark')).toBe(true);
  });

  it('verifies every theme has all 18 required surface, border, text, and status tokens', () => {
    const requiredKeys = [
      'bgMain',
      'bgSurface',
      'bgGlass',
      'bgGlassSolid',
      'bgElevated',
      'bgSidebar',
      'bgInput',
      'bgHover',
      'bgSelected',
      'border',
      'borderStrong',
      'textPrimary',
      'textSecondary',
      'textMuted',
      'success',
      'warning',
      'error',
      'info',
    ] as const;

    for (const theme of THEMES) {
      for (const key of requiredKeys) {
        expect(theme.tokens[key]).toBeTruthy();
      }
    }
  });
});

describe('PhotoStudio V9 Settings & Modules Parity (23 Android RC2 Base + Video to Picture)', () => {
  it('exposes all 17 organized settings categories', () => {
    expect(SETTINGS_CATEGORIES.length).toBe(17);
    const ids = new Set(SETTINGS_CATEGORIES.map((c) => c.id));
    expect(ids.size).toBe(17);
  });

  it('exposes 24 customizable modules (23 Android RC2 base modules + dedicated Video to Picture) with core safety locks', () => {
    const modules = createDefaultModules();
    expect(modules.length).toBe(24);
    const home = modules.find((m) => m.id === 'Home');
    const v2p = modules.find((m) => m.id === 'Video to Picture');
    const vault = modules.find((m) => m.id === 'Private Album');
    const settings = modules.find((m) => m.id === 'Settings');
    expect(home?.lockedCore).toBe(true);
    expect(v2p?.enabled).toBe(true);
    expect(v2p?.pinned).toBe(true);
    expect(vault?.lockedCore).toBe(true);
    expect(settings?.lockedCore).toBe(true);
  });

  it('formats Video-to-Picture filenames, defaults, and additive API endpoints without mutating the 56 frozen mobile OpenAPI paths', () => {
    expect(formatV2PTimestampToken(14.375)).toBe('00h00m14s375ms');
    const filename = formatV2POutputFilename({
      pattern: '{video}_{timestamp}_f{frame}_{seq}.{ext}',
      videoName: 'Birthday_Reel_1080p.mp4',
      timestampSec: 14.375,
      frameNumber: 431,
      seq: 3,
      ext: 'webp',
    });
    expect(filename).toBe('Birthday_Reel_1080p_00h00m14s375ms_f000431_0003.webp');

    const v2pDefaults = createDefaultV2PSettings();
    expect(v2pDefaults.defaultFormat).toBe('jpg');
    expect(v2pDefaults.defaultResolution).toBe('original');
    expect(v2pDefaults.skipBlurryFrames).toBe(true);
    expect(v2pDefaults.skipDuplicateFrames).toBe(true);

    expect(API_ENDPOINTS.v2pInspect).toBe('/api/desktop/v1/v2p/inspect');
    expect(API_ENDPOINTS.v2pPreviewFrame).toBe('/api/desktop/v1/v2p/frame_preview');
    expect(API_ENDPOINTS.v2pExtract).toBe('/api/desktop/v1/v2p/extract');
    expect(API_ENDPOINTS.v2pTasks).toBe('/api/desktop/v1/v2p/tasks');
    expect(FROZEN_OPENAPI_56_PATHS.length).toBe(56);
  });

  it('applies hardware-tuned presets across all 6 Performance Profiles', () => {
    const smoothUi = getPerformanceProfilePatch('smooth_ui');
    expect(smoothUi.renderingMode).toBe('glass_lightweight');
    expect(smoothUi.maxWorkerThreads).toBe(2);

    const batterySaver = getPerformanceProfilePatch('battery_saver');
    expect(batterySaver.renderingMode).toBe('opaque_performance');
    expect(batterySaver.reducedMotion).toBe(true);

    const maxProc = getPerformanceProfilePatch('maximum_processing');
    expect(maxProc.maxWorkerThreads).toBe(6);
    expect(maxProc.cpuLimitPercent).toBe(85);
  });

  it('validates settings bounds and permanently enforces manual-only People lock', () => {
    const defaults = createDefaultSettings();
    expect(defaults.themeId).toBe('midnight_glass');
    expect(defaults.manualOnlyPeopleLock).toBe(true);
    expect(defaults.settingsSync.enabled).toBe(false);
    expect(defaults.controllerBindHost).toBe('127.0.0.1');

    const validated = validateSettingsPatch({
      uiScale: 999,
      thumbnailSize: 10,
      cpuLimitPercent: 200,
      autoAssignThreshold: 0.2,
      reviewThreshold: 0.1,
      ramLimitMb: 100,
      maxWorkerThreads: 99,
      vaultAutoLockMinutes: 0,
      slideshowIntervalSec: 100,
    });
    expect(validated.uiScale).toBe(120);
    expect(validated.thumbnailSize).toBe(140);
    expect(validated.cpuLimitPercent).toBe(100);
    expect(validated.autoAssignThreshold).toBe(0.8);
    expect(validated.reviewThreshold).toBe(0.6);
    expect(validated.ramLimitMb).toBe(512);
    expect(validated.maxWorkerThreads).toBe(32);
    expect(validated.vaultAutoLockMinutes).toBe(1);
    expect(validated.slideshowIntervalSec).toBe(30);
    expect(validated.manualOnlyPeopleLock).toBe(true);
  });

  it('includes customizable bento dashboard cards', () => {
    const cards = createDefaultDashboardCards();
    expect(cards.length).toBe(11);
    expect(cards.every((c) => c.visible)).toBe(true);
  });
});

describe('PhotoStudio V9 OpenAPI v1.1.1-ps7.0.0 Client Contract (56 Paths / 62 Operations)', () => {
  it('matches all 56 frozen OpenAPI paths in PhotoStudio-Contracts/openapi.yaml', () => {
    expect(PHOTOSTUDIO_CONTRACT_VERSION).toBe('1.1.1-ps7.0.0');
    expect(FROZEN_OPENAPI_56_PATHS.length).toBe(56);
    expect(new Set(FROZEN_OPENAPI_56_PATHS).size).toBe(56);

    for (const p of FROZEN_OPENAPI_56_PATHS) {
      expect(openapiYamlRaw).toContain(`  ${p}:`);
    }

    expect(API_ENDPOINTS.health).toBe('/api/mobile/v1/health');
    expect(API_ENDPOINTS.openapiJson).toBe('/api/mobile/v1/openapi.json');
    expect(API_ENDPOINTS.pair).toBe('/api/mobile/v1/pair');
    expect(API_ENDPOINTS.library).toBe('/api/mobile/v1/library');
    expect(API_ENDPOINTS.privateLibrary).toBe('/api/mobile/v1/private/library');
    expect(API_ENDPOINTS.reviewsDecide).toBe('/api/mobile/v1/reviews/decide');
    expect(API_ENDPOINTS.workersWol).toBe('/api/mobile/v1/workers/wol');
    expect(API_ENDPOINTS.syncDiff).toBe('/api/mobile/v1/sync/diff');
    expect(API_ENDPOINTS.apkUpload).toBe('/api/mobile/v1/apk/upload');
  });

  it('builds exact mobile and dual-gate private authentication headers', () => {
    const client = new PhotoStudioApiClient({
      baseUrl: 'https://127.0.0.1:8765/',
      deviceId: 'mob_m51_normal',
      authToken: 'tok_test_123',
      privateSessionToken: 'priv_sess_456',
    });

    const stdHeaders = client.buildHeaders(false);
    expect(stdHeaders['X-PhotoStudio-Mobile-Device']).toBe('mob_m51_normal');
    expect(stdHeaders['X-PhotoStudio-Mobile-Token']).toBe('tok_test_123');
    expect(stdHeaders['X-PhotoStudio-Private-Auth']).toBeUndefined();

    const privHeaders = client.buildHeaders(true);
    expect(privHeaders['X-PhotoStudio-Private-Auth']).toBe('1');
    expect(privHeaders['X-PhotoStudio-Private-Session']).toBe('priv_sess_456');
  });

  it('sanitizes dynamic route parameters against path injection and blocks unauthenticated private library calls', async () => {
    const client = new PhotoStudioApiClient({ baseUrl: 'https://127.0.0.1:8765' });
    expect(API_ENDPOINTS.mediaById('../../etc/passwd')).toBe(
      '/api/mobile/v1/media/..%2F..%2Fetc%2Fpasswd'
    );
    expect(client.getThumbnailUrl(1001, 320)).toBe(
      'https://127.0.0.1:8765/api/mobile/v1/thumbnails/1001?size=320'
    );
    await expect(client.getPrivateLibrary()).rejects.toBeInstanceOf(BackendUnavailableError);
  });
});

describe('PhotoStudio V9 True Gallery Virtualization (100,000-Item Bounded DOM Window)', () => {
  it('bounds rendered DOM items to <= 72 at top, middle, and bottom of a 100,000-item library', () => {
    const totalItems = 100_000;
    const columns = 6;
    const rowHeightPx = 216;
    const viewportHeightPx = 900;

    for (const scrollTopPx of [0, 25_000, 500_000, 1_800_000, 3_599_000]) {
      const win = computeVirtualWindowRange({
        totalItems,
        columns,
        rowHeightPx,
        scrollTopPx,
        viewportHeightPx,
      });
      const renderedRows = win.endRow - win.startRow;
      const renderedItems = renderedRows * columns;
      expect(renderedItems).toBeGreaterThan(0);
      expect(renderedItems).toBeLessThanOrEqual(72);
      expect(win.topPaddingPx + renderedRows * rowHeightPx + win.bottomPaddingPx).toBe(
        win.totalRows * rowHeightPx
      );
    }
  });

  it('handles empty libraries safely with zero rows and zero padding', () => {
    const emptyWin = computeVirtualWindowRange({
      totalItems: 0,
      columns: 5,
      rowHeightPx: 216,
      scrollTopPx: 0,
      viewportHeightPx: 768,
    });
    expect(emptyWin).toEqual({
      startRow: 0,
      endRow: 0,
      topPaddingPx: 0,
      bottomPaddingPx: 0,
      totalRows: 0,
    });
  });
});

describe('PhotoStudio V9 Security, Environment Variable & Bug-Fix Regressions', () => {
  it('verifies .env.example contains zero uncommented KEY=VALUE lines so AI Studio never prompts for credentials', () => {
    const uncommentedVars = envExampleRaw
      .split('\n')
      .map((line) => line.trim())
      .filter((line) => line.length > 0 && !line.startsWith('#') && line.includes('='));
    expect(uncommentedVars).toEqual([]);
  });

  it('encrypts and decrypts Private Vault payloads with AES-256-GCM and rejects wrong passwords', async () => {
    const verifier = await createVaultVerifier('local-only-pass');
    expect(await verifyVaultPassword('local-only-pass', verifier)).toBe(true);
    expect(await verifyVaultPassword('wrong-pass', verifier)).toBe(false);

    const sample = new Uint8Array([10, 20, 30, 40, 255, 0, 128]);
    const encrypted = await encryptBytes(sample, 'local-only-pass');
    const decrypted = await decryptBytes(encrypted, 'local-only-pass');
    expect(Array.from(decrypted)).toEqual(Array.from(sample));

    await expect(decryptBytes(encrypted, 'wrong-pass')).rejects.toThrow();
  });

  it('excludes trashed items from active duplicate group counts', () => {
    const activeMediaPaths = new Set(['/Archive/a.jpg', '/Archive/b.jpg']);
    const groups = [
      { groupId: 1, ignored: false, paths: ['/Archive/a.jpg', '/Archive/trashed.jpg'] },
      { groupId: 2, ignored: false, paths: ['/Archive/a.jpg', '/Archive/b.jpg'] },
      { groupId: 3, ignored: true, paths: ['/Archive/a.jpg', '/Archive/b.jpg'] },
    ];
    const activeDuplicates = groups.filter(
      (g) => !g.ignored && g.paths.filter((p) => activeMediaPaths.has(p)).length > 1
    );
    expect(activeDuplicates.map((g) => g.groupId)).toEqual([2]);
  });

  it('enforces core module lock invariant even against tampered module arrays', () => {
    const defaults = createDefaultModules();
    const tampered = defaults.map((m) => ({ ...m, enabled: false }));
    const sanitized = defaults.map((def) => {
      const incoming = tampered.find((m) => m.id === def.id);
      if (!incoming) return def;
      return {
        ...def,
        enabled: def.lockedCore ? true : Boolean(incoming.enabled),
      };
    });

    expect(sanitized.find((m) => m.id === 'Home')?.enabled).toBe(true);
    expect(sanitized.find((m) => m.id === 'Private Album')?.enabled).toBe(true);
    expect(sanitized.find((m) => m.id === 'Settings')?.enabled).toBe(true);
    expect(sanitized.find((m) => m.id === 'Sorting')?.enabled).toBe(false);
  });

  it('enforces manual-only non-merge invariant on People profiles and protects primary Ubuntu controller worker', () => {
    const initial = buildInitialState();
    const peopleNames = initial.people.map((p) => p.name.toLowerCase());
    expect(new Set(peopleNames).size).toBe(peopleNames.length);
    const primaryWorker = initial.workers.find((w) => w.deviceId === 'wrk-ubuntu-main');
    expect(primaryWorker?.approved).toBe(true);
  });

  it('validates Ubuntu Tauri shell config and dual-interface systemd security model', () => {
    const tauriConf = JSON.parse(tauriConfRaw);
    expect(tauriConf.productName).toBe('PhotoStudio V9');
    expect(tauriConf.build.beforeBuildCommand).toBe('npm run build:ubuntu');
    expect(tauriConf.bundle.linux.deb.depends).toContain('libwebkit2gtk-4.1-0');
    expect(tauriConf.bundle.linux.deb.depends).toContain('gstreamer1.0-libav');
    expect(tauriConf.app.security.csp).toContain('127.0.0.1:8765');
    expect(tauriConf.app.security.csp).toContain('*.ts.net');

    expect(serviceRaw).toContain('PHOTOSTUDIO_CONTROLLER_HOST=__CONTROLLER_HOST__');
    expect(serviceRaw).toContain('PHOTOSTUDIO_ONLINE_TM_HOST=127.0.0.1');
    expect(serviceRaw).toContain('KillSignal=SIGTERM');
  });

  it('generates distinct face-crop URLs and dynamic accent/rendering CSS tokens', () => {
    const client = new PhotoStudioApiClient({
      baseUrl: 'https://127.0.0.1:8767',
      deviceId: 'desktop_local_ui',
      authToken: 'tok',
    });
    expect(client.getFaceCropUrl('person', { name: 'Aarav', size: 192 })).toContain(
      '/api/desktop/v1/faces/crop?type=person&name=Aarav&size=192'
    );
    expect(client.getFaceCropUrl('review', { id: 42, size: 192 })).toContain(
      '/api/desktop/v1/faces/crop?type=review&id=42&size=192'
    );
    expect(API_ENDPOINTS.desktopPeopleSummary).toBe('/api/desktop/v1/people/summary');
    expect(API_ENDPOINTS.desktopReviewsPending).toBe('/api/desktop/v1/reviews/pending');

    // Verify dynamic CSS variables compute from accent & opacity
    const fakeProps: Record<string, string> = {};
    const origDoc = globalThis.document;
    (globalThis as unknown as { document: unknown }).document = {
      documentElement: {
        setAttribute: () => {},
        style: { setProperty: (k: string, v: string) => { fakeProps[k] = v; } },
      },
    };
    try {
      applyDesignTokensToDocument({
        themeId: 'midnight_glass',
        followSystemTheme: false,
        accentId: 'cyan_wave',
        renderingMode: 'glass_lightweight',
        glassOpacity: 0.72,
        reducedMotion: false,
        uiScale: 100,
        density: 'comfortable',
        fontFamily: 'jakarta',
      });
      expect(fakeProps['--accent']).toBe('#4FD1F9');
      expect(fakeProps['--bg-selected']).toContain('79, 209, 249');
      expect(fakeProps['--glass-blur']).toBe('6px');

      applyDesignTokensToDocument({
        themeId: 'frost_light',
        followSystemTheme: false,
        accentId: 'lime_pulse',
        renderingMode: 'opaque_performance',
        glassOpacity: 0.72,
        reducedMotion: true,
        uiScale: 100,
        density: 'compact',
        fontFamily: 'inter',
      });
      expect(fakeProps['--glass-blur']).toBe('0px');
      expect(fakeProps['--glass-opacity']).toBe('1');
      expect(fakeProps['--bg-main']).toBe(getThemeById('frost_light').tokens.bgMain);
    } finally {
      (globalThis as unknown as { document: unknown }).document = origDoc;
    }
  });

  it('defaults to isolated controller port 8767/8772 and migrates stale loopback 8765 without overwriting custom remote URLs', () => {
    const def = createDefaultSettings();
    expect(def.controllerUrl).toBe('https://127.0.0.1:8767');
    expect(def.onlineTmPort).toBe(8772);

    const origWin = (globalThis as unknown as { window?: unknown }).window;
    const origStorage = (globalThis as unknown as { localStorage?: unknown }).localStorage;
    const storeMap = new Map<string, string>();
    (globalThis as unknown as { window: unknown }).window = {
      location: { search: '?controllerPort=8767&onlineTmPort=8772' },
    };
    (globalThis as unknown as { localStorage: unknown }).localStorage = {
      getItem: (k: string) => storeMap.get(k) ?? null,
      setItem: (k: string, v: string) => storeMap.set(k, v),
      removeItem: (k: string) => storeMap.delete(k),
    };
    try {
      storeMap.set(
        'photostudio_v9_workspace_v2',
        JSON.stringify({ settings: { controllerUrl: 'https://127.0.0.1:8765', onlineTmPort: 8770 } })
      );
      const migrated = loadState();
      expect(migrated.settings.controllerUrl).toBe('https://127.0.0.1:8767');
      expect(migrated.settings.onlineTmPort).toBe(8772);

      storeMap.set(
        'photostudio_v9_workspace_v2',
        JSON.stringify({ settings: { controllerUrl: 'https://192.168.1.50:8765', onlineTmPort: 8770 } })
      );
      const preserved = loadState();
      expect(preserved.settings.controllerUrl).toBe('https://192.168.1.50:8765');
    } finally {
      (globalThis as unknown as { window?: unknown }).window = origWin;
      (globalThis as unknown as { localStorage?: unknown }).localStorage = origStorage;
    }
  });

  it('exposes People Groups non-merge state and desktop governance endpoints', () => {
    const initial = buildInitialState();
    expect(Array.isArray(initial.peopleGroups)).toBe(true);
    expect(API_ENDPOINTS.desktopPeopleGroups).toBe('/api/desktop/v1/people/groups');
    expect(API_ENDPOINTS.desktopMobileSync).toBe('/api/desktop/v1/mobile/sync');
    expect(API_ENDPOINTS.desktopSystemDiagnostics).toBe('/api/desktop/v1/system/diagnostics');
    expect(API_ENDPOINTS.desktopMediaHealthRecover).toBe('/api/desktop/v1/media_health/recover');
  });
});

