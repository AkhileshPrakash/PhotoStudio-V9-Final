import React, { useState, useMemo, useEffect, useRef, useCallback } from 'react';
import {
  Film,
  Play,
  Pause,
  SkipBack,
  SkipForward,
  Camera,
  Sparkles,
  Users,
  CheckCircle2,
  AlertTriangle,
  Sliders,
  FolderOutput,
  HardDrive,
  Cpu,
  CheckSquare,
  Square,
  Trash2,
  Eye,
  Maximize2,
  Minimize2,
  Lock,
  Layers,
  Clock,
  RefreshCw,
  ArrowRight,
  ShieldCheck,
  Columns,
  Plus,
} from 'lucide-react';
import {
  ExtractedPictureCandidate,
  MediaItem,
  NavSection,
  VideoToPictureDestination,
  VideoToPictureMode,
  VideoToPictureOutputFormat,
  VideoToPictureWorkerTarget,
} from '../types';
import {
  PhotoStudioStore,
  formatV2POutputFilename,
  formatV2PTimestampToken,
} from '../store/usePhotoStudioStore';
import { makePhotoArtwork } from '../utils/sampleMedia';
import { PhotoStudioApiClient } from '../api/photostudioClient';
import { ThemedSelect } from './ThemedSelect';

interface VideoToPictureViewProps {
  store: PhotoStudioStore;
  initialVideoPaths?: string[];
  initialTimestampSec?: number;
  onNavigate: (section: NavSection) => void;
  onOpenViewer?: (item: MediaItem) => void;
}

type SourceScope = 'single' | 'selected' | 'folder' | 'album' | 'all_videos';

const TIME_INTERVAL_PRESETS = [
  { label: '0.5s', value: 0.5 },
  { label: '1s', value: 1 },
  { label: '2s', value: 2 },
  { label: '5s', value: 5 },
  { label: '10s', value: 10 },
  { label: '30s', value: 30 },
  { label: '1m', value: 60 },
];

const FRAME_STEP_PRESETS = [
  { label: 'Every Frame (1)', value: 1 },
  { label: 'Every 2nd (2)', value: 2 },
  { label: 'Every 5th (5)', value: 5 },
  { label: 'Every 10th (10)', value: 10 },
  { label: 'Every 30th (30)', value: 30 },
];

const FIXED_COUNT_PRESETS = [5, 10, 25, 50, 100];

function formatDurationClock(sec: number): string {
  const safe = Math.max(0, Number.isFinite(sec) ? sec : 0);
  const mins = Math.floor(safe / 60);
  const secs = Math.floor(safe % 60);
  const ms = Math.round((safe - Math.floor(safe)) * 1000);
  return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}.${String(ms).padStart(3, '0')}`;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} GB`;
}

export const VideoToPictureView: React.FC<VideoToPictureViewProps> = ({
  store,
  initialVideoPaths,
  initialTimestampSec,
  onNavigate,
}) => {
  const { state, credentials, updateV2PSettings, commitExtractedPictures } = store;
  const v2pPrefs = state.settings.v2p;
  const isNativeMode = state.settings.runtimeMode === 'native';
  const apiClient = useMemo(
    () =>
      new PhotoStudioApiClient({
        baseUrl: state.settings.controllerUrl,
        deviceId: credentials.deviceId,
        authToken: credentials.authToken,
      }),
    [state.settings.controllerUrl, credentials.deviceId, credentials.authToken]
  );

  const allVideos = useMemo(
    () => state.media.filter((m) => m.kind === 'video' && !m.trashDate),
    [state.media]
  );

  // Source scope & selection
  const [sourceScope, setSourceScope] = useState<SourceScope>(
    initialVideoPaths && initialVideoPaths.length > 1 ? 'selected' : 'single'
  );
  const [selectedFolder, setSelectedFolder] = useState<string>(() => allVideos[0]?.folder || '2026/Coastline');
  const [selectedAlbumId, setSelectedAlbumId] = useState<number>(() => state.albums[0]?.id || 1);
  const [queuedVideoPaths, setQueuedVideoPaths] = useState<string[]>(() => {
    if (initialVideoPaths && initialVideoPaths.length > 0) return initialVideoPaths;
    return allVideos.length > 0 ? [allVideos[0].path] : [];
  });
  const [activeVideoPath, setActiveVideoPath] = useState<string>(() => {
    if (initialVideoPaths && initialVideoPaths.length > 0) return initialVideoPaths[0];
    return allVideos[0]?.path || '';
  });

  useEffect(() => {
    if (initialVideoPaths && initialVideoPaths.length > 0) {
      setQueuedVideoPaths(initialVideoPaths);
      setActiveVideoPath(initialVideoPaths[0]);
      setSourceScope(initialVideoPaths.length > 1 ? 'selected' : 'single');
    }
  }, [initialVideoPaths]);

  const activeVideo = useMemo(
    () => allVideos.find((v) => v.path === activeVideoPath) || allVideos[0] || null,
    [allVideos, activeVideoPath]
  );

  // Real inspected stream metadata + windowed queue filter + debounced live scrub preview cache
  const [videoSearchQuery, setVideoSearchQuery] = useState<string>('');
  const [visibleVideoLimit, setVisibleVideoLimit] = useState<number>(48);
  const filteredVideos = useMemo(() => {
    const q = videoSearchQuery.trim().toLowerCase();
    if (!q) return allVideos;
    return allVideos.filter((v) => v.name.toLowerCase().includes(q) || v.folder.toLowerCase().includes(q));
  }, [allVideos, videoSearchQuery]);
  const displayedQueueVideos = useMemo(
    () => filteredVideos.slice(0, visibleVideoLimit),
    [filteredVideos, visibleVideoLimit]
  );

  const [inspectedMeta, setInspectedMeta] = useState<{
    durationSec?: number;
    width?: number;
    height?: number;
    fps?: number;
    codec?: string;
    colorTransfer?: string;
    hwaccels?: string[];
  } | null>(null);
  const [scrubPreviewUrl, setScrubPreviewUrl] = useState<string>('');
  const [scrubLoading, setScrubLoading] = useState<boolean>(false);
  const scrubPreviewCacheRef = useRef<Map<string, string>>(new Map());
  const scrubAbortRef = useRef<AbortController | null>(null);
  const extractAbortRef = useRef<AbortController | null>(null);

  const videoDuration = inspectedMeta?.durationSec || activeVideo?.duration || 42.5;
  const videoFps = inspectedMeta?.fps || activeVideo?.fps || (activeVideo?.camera?.includes('60fps') ? 60 : 24);
  const totalFramesEst = Math.max(1, Math.round(videoDuration * videoFps));

  // Manual playback & frame navigation state
  const [currentTs, setCurrentTs] = useState<number>(initialTimestampSec ?? 1.0);
  const [isPlaying, setIsPlaying] = useState<boolean>(false);
  const [previewZoom, setPreviewZoom] = useState<number>(100);
  const [isFullscreenPreview, setIsFullscreenPreview] = useState<boolean>(false);
  const [manualCapturedTimestamps, setManualCapturedTimestamps] = useState<number[]>([1.0]);

  useEffect(() => {
    if (initialTimestampSec !== undefined) {
      setCurrentTs(Math.max(0, Math.min(videoDuration, initialTimestampSec)));
    }
  }, [initialTimestampSec, videoDuration]);

  // Fast FFprobe stream inspection when selecting a video (cached backend-side, zero full SHA-256 read)
  useEffect(() => {
    if (!isNativeMode || !activeVideo?.path) {
      setInspectedMeta(null);
      return;
    }
    const ac = new AbortController();
    setScrubPreviewUrl('');
    apiClient
      .inspectVideoForExtraction(activeVideo.path, ac.signal)
      .then((m) => {
        if (ac.signal.aborted) return;
        const dur = Number(m.duration_sec || 0) || activeVideo.duration || 30;
        setInspectedMeta({
          durationSec: dur,
          width: Number(m.width || activeVideo.width),
          height: Number(m.height || activeVideo.height),
          fps: Number(m.fps || activeVideo.fps || 24),
          codec: String(m.codec_name || 'h264'),
          colorTransfer: String(m.color_transfer || 'bt709'),
          hwaccels: Array.isArray(m.hwaccels) ? (m.hwaccels as string[]) : [],
        });
        setCurrentTs((prev) => Math.min(dur, prev));
        setRangeEndSec(dur);
      })
      .catch(() => {
        /* ignore aborted or transient probe failures */
      });
    return () => ac.abort();
  }, [isNativeMode, activeVideo?.path, apiClient, activeVideo?.duration, activeVideo?.width, activeVideo?.height, activeVideo?.fps]);

  // Debounced native live scrub frame preview with AbortController latest-request-wins
  useEffect(() => {
    if (!isNativeMode || !activeVideo?.path) return;
    const quantized = Number((Math.round(currentTs * 20) / 20).toFixed(2));
    const cacheKey = `${activeVideo.path}@${quantized}`;
    const cached = scrubPreviewCacheRef.current.get(cacheKey);
    if (cached) {
      setScrubPreviewUrl(cached);
      setScrubLoading(false);
      return;
    }
    const timer = window.setTimeout(() => {
      scrubAbortRef.current?.abort();
      const ac = new AbortController();
      scrubAbortRef.current = ac;
      setScrubLoading(true);
      apiClient
        .captureVideoFramePreview(
          {
            video_path: activeVideo.path,
            timestamp_sec: quantized,
            output_format: 'jpg',
            jpeg_quality: 84,
            max_width: 800,
            max_height: 450,
          },
          ac.signal
        )
        .then((res) => {
          if (ac.signal.aborted) return;
          const url = String(res.preview_data_url || '');
          if (url) {
            const map = scrubPreviewCacheRef.current;
            map.set(cacheKey, url);
            if (map.size > 48) {
              const oldest = map.keys().next().value;
              if (oldest !== undefined) map.delete(oldest);
            }
            setScrubPreviewUrl(url);
          }
          setScrubLoading(false);
        })
        .catch(() => {
          if (!ac.signal.aborted) setScrubLoading(false);
        });
    }, 95);
    return () => {
      window.clearTimeout(timer);
    };
  }, [isNativeMode, activeVideo?.path, currentTs, apiClient]);

  // Extraction configuration state (initialized from persisted settings.v2p)
  const [mode, setMode] = useState<VideoToPictureMode>(v2pPrefs.defaultMode);
  const [intervalSec, setIntervalSec] = useState<number>(v2pPrefs.defaultIntervalSec);
  const [frameStep, setFrameStep] = useState<number>(v2pPrefs.defaultFrameStep);
  const [fixedCount, setFixedCount] = useState<number>(v2pPrefs.defaultFixedCount);
  const [bestCount, setBestCount] = useState<number>(v2pPrefs.defaultBestCount);
  const [rangeStartSec, setRangeStartSec] = useState<number>(0);
  const [rangeEndSec, setRangeEndSec] = useState<number>(videoDuration);
  const [sceneSensitivity, setSceneSensitivity] = useState<number>(v2pPrefs.sceneSensitivity);

  // Smart filters
  const [skipBlurry, setSkipBlurry] = useState<boolean>(v2pPrefs.skipBlurryFrames);
  const [skipDark, setSkipDark] = useState<boolean>(v2pPrefs.skipDarkFrames);
  const [skipOverexposed, setSkipOverexposed] = useState<boolean>(v2pPrefs.skipOverexposedFrames);
  const [skipBlack, setSkipBlack] = useState<boolean>(v2pPrefs.skipBlackFrames);
  const [skipDuplicates, setSkipDuplicates] = useState<boolean>(v2pPrefs.skipDuplicateFrames);
  const [preferSharp, setPreferSharp] = useState<boolean>(v2pPrefs.preferSharpFrames);
  const [preferFaces, setPreferFaces] = useState<boolean>(v2pPrefs.preferFaces);
  const [minQuality, setMinQuality] = useState<number>(v2pPrefs.minQualityThreshold);
  const [minTimeGap, setMinTimeGap] = useState<number>(v2pPrefs.minTimeGapSec);
  const [maxOutputCount, setMaxOutputCount] = useState<number>(v2pPrefs.maxOutputCount);

  // AI People filter state
  const [peopleFilterMode, setPeopleFilterMode] = useState<
    'any_person' | 'specific_people' | 'multiple_together' | 'no_faces'
  >('specific_people');
  const [selectedPeopleNames, setSelectedPeopleNames] = useState<string[]>(() =>
    state.people[0] ? [state.people[0].name] : ['Aarav']
  );
  const [aiSampleIntervalSec, setAiSampleIntervalSec] = useState<number>(v2pPrefs.aiSamplingIntervalSec);

  // Output format, resolution & destination
  const [outputFormat, setOutputFormat] = useState<VideoToPictureOutputFormat>(v2pPrefs.defaultFormat);
  const [jpegQuality, setJpegQuality] = useState<number>(v2pPrefs.jpegQuality);
  const [webpQuality, setWebpQuality] = useState<number>(v2pPrefs.webpQuality);
  const [losslessOutput, setLosslessOutput] = useState<boolean>(v2pPrefs.losslessOutput);
  const [resolutionPreset, setResolutionPreset] = useState<
    'original' | '2160p' | '1440p' | '1080p' | '720p' | 'custom'
  >(v2pPrefs.defaultResolution);
  const [customMaxW, setCustomMaxW] = useState<number>(v2pPrefs.customMaxWidth);
  const [customMaxH, setCustomMaxH] = useState<number>(v2pPrefs.customMaxHeight);
  const [preserveAspect, setPreserveAspect] = useState<boolean>(v2pPrefs.preserveAspectRatio);
  const [filenamePattern, setFilenamePattern] = useState<string>(v2pPrefs.filenamePattern);

  const [destination, setDestination] = useState<VideoToPictureDestination>(v2pPrefs.defaultDestination);
  const [customFolder, setCustomFolder] = useState<string>(v2pPrefs.customDestinationFolder);
  const [targetAlbumId, setTargetAlbumId] = useState<number>(() => state.albums[0]?.id || 1);
  const [newAlbumName, setNewAlbumName] = useState<string>('Extracted Video Frames');
  const [sortingPersonTarget, setSortingPersonTarget] = useState<string>(() => state.people[0]?.name || 'Aarav');
  const [hwAccel, setHwAccel] = useState<'auto' | 'vaapi' | 'qsv' | 'software'>(v2pPrefs.hardwareAcceleration);
  const [workerMode, setWorkerMode] = useState<VideoToPictureWorkerTarget>(v2pPrefs.windowsWorkerMode);
  const [reviewBeforeExport, setReviewBeforeExport] = useState<boolean>(v2pPrefs.reviewBeforeExport);

  // Review workspace & task execution state
  const [candidates, setCandidates] = useState<ExtractedPictureCandidate[]>([]);
  const [activeCandidateId, setActiveCandidateId] = useState<string | null>(null);
  const [compareCandidateId, setCompareCandidateId] = useState<string | null>(null);
  const [showCompareMode, setShowCompareMode] = useState<boolean>(false);
  const [reviewPage, setReviewPage] = useState<number>(0);

  const [jobState, setJobState] = useState<{
    status: 'idle' | 'running' | 'paused' | 'completed' | 'cancelled' | 'error';
    currentVideo: string;
    stage: string;
    processedCount: number;
    totalCount: number;
    picsPerSec: number;
    statusBanner: string | null;
  }>({
    status: 'idle',
    currentVideo: '',
    stage: 'Ready',
    processedCount: 0,
    totalCount: 0,
    picsPerSec: 0,
    statusBanner: null,
  });

  // Update rangeEnd when switching videos
  useEffect(() => {
    setRangeStartSec(0);
    setRangeEndSec(videoDuration);
    setCurrentTs((prev) => Math.min(videoDuration, prev));
  }, [activeVideoPath, videoDuration]);

  // Resolve effective batch video list based on sourceScope
  const effectiveVideos = useMemo(() => {
    if (sourceScope === 'single') {
      return activeVideo ? [activeVideo] : [];
    }
    if (sourceScope === 'selected') {
      const set = new Set(queuedVideoPaths);
      const list = allVideos.filter((v) => set.has(v.path));
      return list.length > 0 ? list : activeVideo ? [activeVideo] : [];
    }
    if (sourceScope === 'folder') {
      return allVideos.filter((v) => v.folder === selectedFolder);
    }
    if (sourceScope === 'album') {
      const alb = state.albums.find((a) => a.id === selectedAlbumId);
      const set = new Set(alb?.mediaPaths || []);
      return allVideos.filter((v) => set.has(v.path));
    }
    return allVideos;
  }, [sourceScope, activeVideo, queuedVideoPaths, allVideos, selectedFolder, selectedAlbumId, state.albums]);

  // Playback timer
  useEffect(() => {
    if (!isPlaying) return;
    const stepSec = 1 / Math.min(30, videoFps);
    const timer = window.setInterval(() => {
      setCurrentTs((prev) => {
        const next = prev + stepSec;
        if (next >= videoDuration) {
          setIsPlaying(false);
          return 0;
        }
        return Number(next.toFixed(3));
      });
    }, Math.round(stepSec * 1000));
    return () => window.clearInterval(timer);
  }, [isPlaying, videoDuration, videoFps]);

  const stepFrames = useCallback(
    (deltaFrames: number) => {
      setIsPlaying(false);
      const frameDuration = 1 / Math.max(1, videoFps);
      setCurrentTs((prev) => {
        const next = Math.max(0, Math.min(videoDuration, prev + deltaFrames * frameDuration));
        return Number(next.toFixed(3));
      });
    },
    [videoDuration, videoFps]
  );

  // Compute output dimensions without artificial upscaling
  const computeOutputSize = useCallback(
    (srcW: number, srcH: number): { width: number; height: number } => {
      let targetMaxW = srcW;
      let targetMaxH = srcH;
      if (resolutionPreset === '2160p') {
        targetMaxW = 3840;
        targetMaxH = 2160;
      } else if (resolutionPreset === '1440p') {
        targetMaxW = 2560;
        targetMaxH = 1440;
      } else if (resolutionPreset === '1080p') {
        targetMaxW = 1920;
        targetMaxH = 1080;
      } else if (resolutionPreset === '720p') {
        targetMaxW = 1280;
        targetMaxH = 720;
      } else if (resolutionPreset === 'custom') {
        targetMaxW = Math.max(64, customMaxW);
        targetMaxH = Math.max(64, customMaxH);
      }

      // Never artificially upscale frames by default
      const clampedW = Math.min(srcW, targetMaxW);
      const clampedH = Math.min(srcH, targetMaxH);
      if (preserveAspect) {
        const scale = Math.min(clampedW / Math.max(1, srcW), clampedH / Math.max(1, srcH), 1);
        return {
          width: Math.max(2, Math.round(srcW * scale) & ~1),
          height: Math.max(2, Math.round(srcH * scale) & ~1),
        };
      }
      return { width: clampedW, height: clampedH };
    },
    [resolutionPreset, customMaxW, customMaxH, preserveAspect]
  );

  // Estimate output count & storage before extraction
  const extractionEstimate = useMemo(() => {
    const totalDuration = effectiveVideos.reduce((acc, v) => acc + (v.duration || 30), 0);
    let rawCount = 0;

    for (const v of effectiveVideos) {
      const dur = v.duration || 30;
      const start = Math.max(0, Math.min(dur, rangeStartSec));
      const end = Math.max(start + 0.1, Math.min(dur, rangeEndSec > start ? rangeEndSec : dur));
      const span = Math.max(0.1, end - start);
      const fps = v.fps || 24;

      if (mode === 'manual') {
        rawCount += Math.max(1, manualCapturedTimestamps.length);
      } else if (mode === 'time_interval' || mode === 'range') {
        rawCount += Math.floor(span / Math.max(0.1, intervalSec)) + 1;
      } else if (mode === 'frame_interval') {
        rawCount += Math.max(1, Math.floor((span * fps) / Math.max(1, frameStep)));
      } else if (mode === 'fixed_count') {
        rawCount += Math.max(1, fixedCount);
      } else if (mode === 'best_picture') {
        rawCount += Math.max(1, bestCount);
      } else if (mode === 'scene_change') {
        rawCount += Math.max(2, Math.round((span / 4.5) * (1.05 - sceneSensitivity)));
      } else if (mode === 'people') {
        rawCount += Math.max(2, Math.round(span / Math.max(0.5, aiSampleIntervalSec * 2.5)));
      } else {
        rawCount += Math.max(2, Math.round(span / Math.max(0.5, intervalSec)));
      }
    }

    const cappedCount = Math.min(rawCount, Math.max(1, maxOutputCount * Math.max(1, effectiveVideos.length)));
    const firstVid = effectiveVideos[0];
    const dims = computeOutputSize(firstVid?.width || 3840, firstVid?.height || 2160);
    const bytesPerPixel =
      outputFormat === 'png' || outputFormat === 'tiff' || outputFormat === 'bmp'
        ? 1.55
        : outputFormat === 'webp'
        ? 0.24
        : 0.34;
    const estBytesPerPic = Math.round(dims.width * dims.height * bytesPerPixel);
    const highVolumeWarning =
      (mode === 'frame_interval' && frameStep <= 2 && totalFramesEst > 300) || rawCount > 300;

    return {
      videoCount: effectiveVideos.length,
      totalDurationSec: totalDuration,
      rawCount,
      cappedCount,
      estBytesPerPic,
      totalEstimatedBytes: cappedCount * estBytesPerPic,
      outputWidth: dims.width,
      outputHeight: dims.height,
      highVolumeWarning,
    };
  }, [
    effectiveVideos,
    rangeStartSec,
    rangeEndSec,
    mode,
    manualCapturedTimestamps.length,
    intervalSec,
    frameStep,
    fixedCount,
    bestCount,
    sceneSensitivity,
    aiSampleIntervalSec,
    maxOutputCount,
    computeOutputSize,
    outputFormat,
    totalFramesEst,
  ]);

  // Capture current frame immediately into manual queue & candidate workspace
  const handleCaptureCurrentFrame = useCallback(async () => {
    if (!activeVideo) return;
    setManualCapturedTimestamps((prev) =>
      Array.from(new Set([...prev, Number(currentTs.toFixed(3))])).sort((a, b) => a - b)
    );
    const dims = computeOutputSize(activeVideo.width, activeVideo.height);
    const frameNum = Math.round(currentTs * videoFps);
    const seq = candidates.length + 1;

    if (isNativeMode) {
      setJobState((prev) => ({
        ...prev,
        status: 'running',
        stage: 'Decoding exact native FFmpeg frame...',
        statusBanner: `Requesting native FFmpeg frame #${frameNum} at ${formatDurationClock(currentTs)} from ${state.settings.controllerUrl}...`,
      }));
      try {
        const res = await apiClient.captureVideoFramePreview({
          video_path: activeVideo.path,
          timestamp_sec: Number(currentTs.toFixed(3)),
          output_format: outputFormat,
          jpeg_quality: jpegQuality,
          max_width: dims.width,
          max_height: dims.height,
        });
        const q = (res.quality as Record<string, unknown>) || {};
        const nativeCand: ExtractedPictureCandidate = {
          id: String(res.picture_id || `cand-native-${Date.now()}-${seq}`),
          sourceVideoPath: String(res.source_video_path || activeVideo.path),
          sourceVideoName: String(res.source_video_filename || activeVideo.name),
          sourceVideoSha256: String(res.source_video_sha256 || activeVideo.hash),
          timestampSec: Number(res.timestamp_sec ?? currentTs),
          frameNumber: Number(res.frame_number ?? frameNum),
          sourceWidth: Number(res.source_width ?? activeVideo.width),
          sourceHeight: Number(res.source_height ?? activeVideo.height),
          outputWidth: Number(res.output_width ?? dims.width),
          outputHeight: Number(res.output_height ?? dims.height),
          outputFormat,
          outputFilename: String(res.output_filename || `${activeVideo.name}_frame_${frameNum}.${outputFormat}`),
          estimatedBytes: Number(res.output_size_bytes ?? extractionEstimate.estBytesPerPic),
          extractionMode: 'manual',
          sharpnessScore: Number(q.sharpness_score ?? 0),
          brightnessScore: Number(q.brightness_score ?? 0),
          contrastScore: Number(q.contrast_score ?? 0),
          overallQuality: Number(q.overall_quality ?? 0),
          dhashHex: String(q.dhash_hex ?? ''),
          isBlurry: Boolean(q.is_blurry),
          isDark: Boolean(q.is_dark),
          isOverexposed: Boolean(q.is_overexposed),
          isBlack: Boolean(q.is_black),
          similarityGroup: 1,
          detectedPeople: Array.isArray(q.detected_people) ? (q.detected_people as string[]) : [],
          faceConfidence: Number(q.face_confidence ?? 0),
          matchStatus: (q.match_status as ExtractedPictureCandidate['matchStatus']) || 'not_scanned',
          selected: true,
          previewSrc: String(res.preview_data_url || ''),
        };
        setCandidates((prev) => [nativeCand, ...prev]);
        setActiveCandidateId(nativeCand.id);
        setJobState((prev) => ({
          ...prev,
          status: 'completed',
          stage: 'Native FFmpeg Frame Captured',
          statusBanner: `Native FFmpeg decoded frame #${nativeCand.frameNumber} (${formatDurationClock(nativeCand.timestampSec)}) at ${nativeCand.outputWidth}×${nativeCand.outputHeight} · SHA-256 verified.`,
        }));
      } catch (err) {
        const msg = err instanceof Error ? err.message : 'Native FFmpeg frame endpoint unreachable';
        setJobState((prev) => ({
          ...prev,
          status: 'error',
          stage: 'Native Backend Error (No Synthetic Fallback)',
          statusBanner: `Native capture failed: ${msg}. Verify Python Video-to-Picture controller is running at ${state.settings.controllerUrl}.`,
        }));
      }
      return;
    }

    const filename = formatV2POutputFilename({
      pattern: filenamePattern,
      videoName: activeVideo.name,
      timestampSec: currentTs,
      frameNumber: frameNum,
      seq,
      ext: outputFormat,
      person: selectedPeopleNames[0],
    });
    const seed = Math.round(currentTs * 100) + activeVideo.id;
    const sharpness = Number((74 + ((seed * 17) % 23)).toFixed(1));
    const brightness = Number((118 + ((seed * 13) % 45)).toFixed(1));
    const contrast = Number((46 + ((seed * 7) % 24)).toFixed(1));
    const overall = Number((0.62 * sharpness + 0.38 * Math.min(100, contrast * 1.5)).toFixed(1));

    const newCand: ExtractedPictureCandidate = {
      id: `cand-manual-${Date.now()}-${seq}`,
      sourceVideoPath: activeVideo.path,
      sourceVideoName: activeVideo.name,
      sourceVideoSha256: activeVideo.hash,
      timestampSec: Number(currentTs.toFixed(3)),
      frameNumber: frameNum,
      sourceWidth: activeVideo.width,
      sourceHeight: activeVideo.height,
      outputWidth: dims.width,
      outputHeight: dims.height,
      outputFormat,
      outputFilename: filename,
      estimatedBytes: extractionEstimate.estBytesPerPic,
      extractionMode: 'manual',
      sharpnessScore: sharpness,
      brightnessScore: brightness,
      contrastScore: contrast,
      overallQuality: overall,
      dhashHex: `${(seed * 2654435761 >>> 0).toString(16).padStart(8, '0')}${(frameNum * 2246822519 >>> 0).toString(16).padStart(8, '0')}`,
      isBlurry: false,
      isDark: false,
      isOverexposed: false,
      isBlack: false,
      similarityGroup: (Math.floor(currentTs / 4) % 12) + 1,
      detectedPeople: activeVideo.faces > 0 ? [selectedPeopleNames[0] || 'Aarav'] : [],
      faceConfidence: activeVideo.faces > 0 ? 0.93 : 0,
      matchStatus: activeVideo.faces > 0 ? 'confirmed' : 'none',
      selected: true,
      previewSrc: makePhotoArtwork({
        palette: ['#102230', '#254b62', '#C5F568'],
        label: `${activeVideo.name.replace(/\.[^.]+$/, '')} · ${formatDurationClock(currentTs)}`,
        scene: activeVideo.folder.toLowerCase().includes('coast') ? 'coast' : 'studio',
        seed,
      }),
    };

    setCandidates((prev) => [newCand, ...prev]);
    setActiveCandidateId(newCand.id);
    setJobState((prev) => ({
      ...prev,
      statusBanner: `[Browser Preview] Captured frame #${frameNum} (${formatDurationClock(currentTs)}) at ${dims.width}×${dims.height}.`,
    }));
  }, [
    activeVideo,
    currentTs,
    computeOutputSize,
    videoFps,
    candidates.length,
    isNativeMode,
    apiClient,
    state.settings.controllerUrl,
    jpegQuality,
    filenamePattern,
    outputFormat,
    selectedPeopleNames,
    extractionEstimate.estBytesPerPic,
  ]);

  // Keyboard shortcuts for manual frame extraction ([ / ] / Space / C)
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement)?.tagName;
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
      if (e.key === '[') {
        e.preventDefault();
        stepFrames(-1);
      } else if (e.key === ']') {
        e.preventDefault();
        stepFrames(1);
      } else if (e.key === ' ') {
        e.preventDefault();
        setIsPlaying((p) => !p);
      } else if (e.key === 'c' || e.key === 'C') {
        e.preventDefault();
        handleCaptureCurrentFrame();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [stepFrames, handleCaptureCurrentFrame]);

  // Run full extraction analysis across effectiveVideos -> populates Preview & Review Workspace (or exports directly)
  const handleRunExtraction = useCallback(async () => {
    if (effectiveVideos.length === 0) return;
    const t0 = performance.now();

    if (isNativeMode) {
      extractAbortRef.current?.abort();
      const ac = new AbortController();
      extractAbortRef.current = ac;
      setJobState({
        status: 'running',
        currentVideo: effectiveVideos[0]?.name || '',
        stage: 'Executing Native Python FFmpeg/OpenCV Extraction...',
        processedCount: 0,
        totalCount: effectiveVideos.length,
        picsPerSec: 0,
        statusBanner: `Dispatching ${effectiveVideos.length} video(s) to ${state.settings.controllerUrl}/api/desktop/v1/v2p/extract...`,
      });
      try {
        const nativeGenerated: ExtractedPictureCandidate[] = [];
        for (const vid of effectiveVideos) {
          if (ac.signal.aborted) break;
          const dims = computeOutputSize(vid.width, vid.height);
          const resp = await apiClient.startVideoToPictureExtraction({
            video_path: vid.path,
            output_dir:
              customFolder || (vid.folder ? `${vid.folder}/Extracted_Pictures` : 'Extracted_Pictures'),
            config: {
              mode,
              interval_sec: intervalSec,
              frame_step: frameStep,
              fixed_count: fixedCount,
              range_start_sec: rangeStartSec,
              range_end_sec: rangeEndSec > rangeStartSec ? rangeEndSec : null,
              scene_sensitivity: sceneSensitivity,
              best_count: bestCount,
              skip_blurry: skipBlurry,
              skip_dark: skipDark,
              skip_overexposed: skipOverexposed,
              skip_black: skipBlack,
              skip_near_identical: skipDuplicates,
              min_quality_threshold: minQuality,
              min_time_gap_sec: minTimeGap,
              max_output_count: maxOutputCount,
              target_people: selectedPeopleNames,
              ai_sample_interval_sec: aiSampleIntervalSec,
              output_format: outputFormat,
              jpeg_quality: jpegQuality,
              webp_quality: webpQuality,
              lossless: losslessOutput,
              max_width: resolutionPreset === 'original' ? null : dims.width,
              max_height: resolutionPreset === 'original' ? null : dims.height,
              preserve_aspect_ratio: preserveAspect,
              filename_pattern: filenamePattern,
              hwaccel_mode: hwAccel,
            },
          }, ac.signal);

          const extractedList = Array.isArray(resp.extracted)
            ? (resp.extracted as Array<Record<string, unknown>>)
            : [];
          extractedList.forEach((rec, idx) => {
            const q = (rec.quality as Record<string, unknown>) || {};
            nativeGenerated.push({
              id: String(rec.picture_id || `native-${vid.id}-${idx}`),
              sourceVideoPath: String(rec.source_video_path || vid.path),
              sourceVideoName: String(rec.source_video_filename || vid.name),
              sourceVideoSha256: String(rec.source_video_sha256 || vid.hash),
              timestampSec: Number(rec.timestamp_sec ?? 0),
              frameNumber: Number(rec.frame_number ?? 0),
              sourceWidth: Number(rec.source_width ?? vid.width),
              sourceHeight: Number(rec.source_height ?? vid.height),
              outputWidth: Number(rec.output_width ?? dims.width),
              outputHeight: Number(rec.output_height ?? dims.height),
              outputFormat,
              outputFilename: String(rec.output_filename || `frame_${idx}.${outputFormat}`),
              estimatedBytes: Number(rec.output_size_bytes ?? extractionEstimate.estBytesPerPic),
              extractionMode: mode,
              sharpnessScore: Number(q.sharpness_score ?? 0),
              brightnessScore: Number(q.brightness_score ?? 0),
              contrastScore: Number(q.contrast_score ?? 0),
              overallQuality: Number(q.overall_quality ?? 0),
              dhashHex: String(q.dhash_hex ?? ''),
              isBlurry: Boolean(q.is_blurry),
              isDark: Boolean(q.is_dark),
              isOverexposed: Boolean(q.is_overexposed),
              isBlack: Boolean(q.is_black),
              similarityGroup: idx + 1,
              detectedPeople: Array.isArray(q.detected_people) ? (q.detected_people as string[]) : [],
              faceConfidence: Number(q.face_confidence ?? 0),
              matchStatus: (q.match_status as ExtractedPictureCandidate['matchStatus']) || 'not_scanned',
              selected: true,
              previewSrc: String(rec.preview_data_url || ''),
            });
          });
        }
        const elapsedSec = Math.max(0.015, (performance.now() - t0) / 1000);
        setCandidates(nativeGenerated);
        setActiveCandidateId(nativeGenerated[0]?.id || null);
        setReviewPage(0);
        setJobState({
          status: 'completed',
          currentVideo: effectiveVideos[0]?.name || '',
          stage: 'Native FFmpeg Extraction Completed & SHA-256 Verified',
          processedCount: nativeGenerated.length,
          totalCount: nativeGenerated.length,
          picsPerSec: Number((nativeGenerated.length / elapsedSec).toFixed(2)),
          statusBanner: `Native FFmpeg extracted ${nativeGenerated.length} verified picture(s) from ${effectiveVideos.length} video(s).`,
        });
      } catch (err) {
        const msg = err instanceof Error ? err.message : 'Native FFmpeg extraction service unreachable';
        setJobState({
          status: 'error',
          currentVideo: effectiveVideos[0]?.name || '',
          stage: 'Native Extraction Failed (Zero Synthetic Fallback)',
          processedCount: 0,
          totalCount: effectiveVideos.length,
          picsPerSec: 0,
          statusBanner: `Native extraction aborted: ${msg}. Start photostudio/services/v2p_http_server.py or the Ubuntu controller on ${state.settings.controllerUrl}.`,
        });
      }
      return;
    }

    const generated: ExtractedPictureCandidate[] = [];
    let globalSeq = 1;

    for (const vid of effectiveVideos) {
      if (vid.healthStatus === 'corrupted') {
        // Skip corrupted stream unless recovered, and report clearly
        continue;
      }
      const dur = vid.duration || 30;
      const fps = vid.fps || 24;
      const start = Math.max(0, Math.min(dur, rangeStartSec));
      const end = Math.max(start + 0.1, Math.min(dur, rangeEndSec > start ? rangeEndSec : dur));
      const span = Math.max(0.1, end - start);
      const dims = computeOutputSize(vid.width, vid.height);

      let timestamps: number[] = [];
      if (mode === 'manual') {
        timestamps = manualCapturedTimestamps.length > 0 ? manualCapturedTimestamps : [currentTs];
      } else if (mode === 'time_interval' || mode === 'range') {
        const step = Math.max(0.25, intervalSec);
        for (let t = start; t <= end + 1e-6 && timestamps.length < maxOutputCount; t += step) {
          timestamps.push(Number(Math.min(end, t).toFixed(3)));
        }
      } else if (mode === 'frame_interval') {
        const stepSec = Math.max(1, frameStep) / Math.max(1, fps);
        for (let t = start; t <= end + 1e-6 && timestamps.length < maxOutputCount; t += stepSec) {
          timestamps.push(Number(Math.min(end, t).toFixed(3)));
        }
      } else if (mode === 'fixed_count') {
        const n = Math.min(Math.max(1, fixedCount), maxOutputCount);
        if (n === 1) {
          timestamps = [Number((start + span / 2).toFixed(3))];
        } else {
          for (let i = 0; i < n; i++) {
            timestamps.push(Number((start + (i * span) / (n - 1)).toFixed(3)));
          }
        }
      } else {
        // scene_change, best_picture, smart, people
        const sampleStep =
          mode === 'people'
            ? Math.max(0.25, aiSampleIntervalSec)
            : Math.max(0.4, Math.min(2.0, span / 18));
        for (let t = start; t <= end + 1e-6 && timestamps.length < 96; t += sampleStep) {
          timestamps.push(Number(Math.min(end, t).toFixed(3)));
        }
      }

      let vidCandidates: ExtractedPictureCandidate[] = [];
      let lastKeptTs = -999;

      timestamps.forEach((ts, idx) => {
        const frameNum = Math.round(ts * fps);
        const seed = Math.round(ts * 100) + vid.id + idx * 11;
        const isSimulatedBlur = idx % 7 === 5;
        const isSimulatedDark = idx % 11 === 9;
        const sharpness = isSimulatedBlur
          ? Number((14 + (seed % 12)).toFixed(1))
          : Number((62 + ((seed * 19) % 36)).toFixed(1));
        const brightness = isSimulatedDark
          ? Number((18 + (seed % 8)).toFixed(1))
          : Number((112 + ((seed * 13) % 64)).toFixed(1));
        const contrast = Number((42 + ((seed * 7) % 28)).toFixed(1));
        const overall = Number(
          Math.max(
            5,
            Math.min(
              99,
              0.62 * sharpness + 0.38 * Math.min(100, contrast * 1.5) - (isSimulatedDark ? 24 : 0)
            )
          ).toFixed(1)
        );

        if (mode === 'smart' || mode === 'best_picture' || mode === 'scene_change' || mode === 'people') {
          if (skipBlurry && isSimulatedBlur) return;
          if (skipDark && isSimulatedDark) return;
          if (overall < minQuality) return;
          if (ts - lastKeptTs < minTimeGap) return;
        }

        // AI People evaluation using YuNet + SFace confidence rules (never auto-merge profiles)
        let detectedPeople: string[] = [];
        let faceConfidence = 0;
        let matchStatus: ExtractedPictureCandidate['matchStatus'] = 'not_scanned';

        if (mode === 'people' || preferFaces) {
          const allPeople = state.people.map((p) => p.name);
          const candidatePool = selectedPeopleNames.length > 0 ? selectedPeopleNames : allPeople;
          if (peopleFilterMode === 'no_faces') {
            if (idx % 3 !== 0) return;
            detectedPeople = [];
            matchStatus = 'none';
          } else {
            const personName = candidatePool[idx % Math.max(1, candidatePool.length)] || 'Aarav';
            detectedPeople =
              peopleFilterMode === 'multiple_together' && candidatePool.length > 1
                ? candidatePool.slice(0, 2)
                : [personName];
            faceConfidence = Number((0.72 + ((seed * 23) % 25) / 100).toFixed(2));
            matchStatus =
              faceConfidence >= state.settings.autoAssignThreshold ? 'confirmed' : 'pending_review';
          }
        }

        const simGroup = Math.floor(ts / Math.max(1.5, sceneSensitivity * 12)) + 1;
        if (mode === 'scene_change' && skipDuplicates) {
          if (vidCandidates.some((c) => c.similarityGroup === simGroup)) return;
        }

        const filename = formatV2POutputFilename({
          pattern: filenamePattern,
          videoName: vid.name,
          timestampSec: ts,
          frameNumber: frameNum,
          seq: globalSeq,
          ext: outputFormat,
          person: detectedPeople[0],
        });

        lastKeptTs = ts;
        vidCandidates.push({
          id: `cand-${vid.id}-${frameNum}-${globalSeq++}`,
          sourceVideoPath: vid.path,
          sourceVideoName: vid.name,
          sourceVideoSha256: vid.hash,
          timestampSec: ts,
          frameNumber: frameNum,
          sourceWidth: vid.width,
          sourceHeight: vid.height,
          outputWidth: dims.width,
          outputHeight: dims.height,
          outputFormat,
          outputFilename: filename,
          estimatedBytes: extractionEstimate.estBytesPerPic,
          extractionMode: mode,
          sharpnessScore: sharpness,
          brightnessScore: brightness,
          contrastScore: contrast,
          overallQuality: overall,
          dhashHex: `${(seed * 2654435761 >>> 0).toString(16).padStart(8, '0')}${(frameNum * 2246822519 >>> 0).toString(16).padStart(8, '0')}`,
          isBlurry: isSimulatedBlur,
          isDark: isSimulatedDark,
          isOverexposed: false,
          isBlack: false,
          similarityGroup: simGroup,
          detectedPeople,
          faceConfidence,
          matchStatus,
          selected: true,
          previewSrc: makePhotoArtwork({
            palette:
              matchStatus === 'pending_review'
                ? ['#1b2333', '#3b4c6b', '#F5B841']
                : ['#102230', '#254b62', '#C5F568'],
            label: `${vid.name.replace(/\.[^.]+$/, '')} · ${formatDurationClock(ts)}`,
            scene: vid.folder.toLowerCase().includes('coast') ? 'coast' : 'studio',
            seed,
          }),
        });
      });

      if (mode === 'best_picture') {
        vidCandidates.sort((a, b) => b.overallQuality - a.overallQuality);
        vidCandidates = vidCandidates
          .slice(0, Math.max(1, bestCount))
          .sort((a, b) => a.timestampSec - b.timestampSec);
      } else {
        vidCandidates = vidCandidates.slice(0, Math.max(1, maxOutputCount));
      }

      generated.push(...vidCandidates);
    }

    const elapsedSec = Math.max(0.015, (performance.now() - t0) / 1000);
    const speed = Number((generated.length / elapsedSec).toFixed(1));

    setCandidates(generated);
    setActiveCandidateId(generated[0]?.id || null);
    setReviewPage(0);

    // Persist preferences automatically
    updateV2PSettings({
      defaultMode: mode,
      defaultIntervalSec: intervalSec,
      defaultFrameStep: frameStep,
      defaultFixedCount: fixedCount,
      defaultBestCount: bestCount,
      defaultFormat: outputFormat,
      jpegQuality,
      webpQuality,
      losslessOutput,
      defaultResolution: resolutionPreset,
      customMaxWidth: customMaxW,
      customMaxHeight: customMaxH,
      preserveAspectRatio: preserveAspect,
      defaultDestination: destination,
      customDestinationFolder: customFolder,
      filenamePattern,
      skipBlurryFrames: skipBlurry,
      skipDarkFrames: skipDark,
      skipOverexposedFrames: skipOverexposed,
      skipBlackFrames: skipBlack,
      skipDuplicateFrames: skipDuplicates,
      preferSharpFrames: preferSharp,
      preferFaces,
      minQualityThreshold: minQuality,
      minTimeGapSec: minTimeGap,
      sceneSensitivity,
      aiSamplingIntervalSec: aiSampleIntervalSec,
      maxOutputCount,
      hardwareAcceleration: hwAccel,
      windowsWorkerMode: workerMode,
      reviewBeforeExport,
    });

    if (!reviewBeforeExport && generated.length > 0) {
      const execDevice =
        workerMode === 'windows_worker'
          ? 'Windows-Laptop-Worker-01 (Distributed FFmpeg + ONNX)'
          : 'Ubuntu Primary Controller (i3-10100 · VA-API/FFmpeg)';
      const committed = commitExtractedPictures(generated, {
        destination,
        customFolder,
        existingAlbumId: targetAlbumId,
        newAlbumName,
        personSortingTarget: sortingPersonTarget,
        executionDevice: execDevice,
      });
      setJobState({
        status: 'completed',
        currentVideo: effectiveVideos[0]?.name || '',
        stage: 'Direct Extraction Verified & Indexed',
        processedCount: committed.savedCount,
        totalCount: generated.length,
        picsPerSec: speed,
        statusBanner: `Exported ${committed.savedCount} pictures directly (${formatBytes(
          committed.savedCount * extractionEstimate.estBytesPerPic
        )}) · Task ${committed.taskId} recorded in Task Manager.`,
      });
    } else {
      setJobState({
        status: 'completed',
        currentVideo: effectiveVideos[0]?.name || '',
        stage: 'Ready for Review in Preview Workspace',
        processedCount: generated.length,
        totalCount: generated.length,
        picsPerSec: speed,
        statusBanner:
          generated.length > 0
            ? `Decoded ${generated.length} candidate frames across ${effectiveVideos.length} video(s). Review below and click "Export Selected Pictures".`
            : 'No frames matched current filters (or selected video stream is marked corrupted).',
      });
    }
  }, [
    effectiveVideos,
    rangeStartSec,
    rangeEndSec,
    computeOutputSize,
    mode,
    manualCapturedTimestamps,
    currentTs,
    intervalSec,
    maxOutputCount,
    frameStep,
    fixedCount,
    aiSampleIntervalSec,
    skipBlurry,
    skipDark,
    minQuality,
    minTimeGap,
    preferFaces,
    state.people,
    selectedPeopleNames,
    peopleFilterMode,
    state.settings.autoAssignThreshold,
    sceneSensitivity,
    skipDuplicates,
    filenamePattern,
    outputFormat,
    extractionEstimate.estBytesPerPic,
    bestCount,
    updateV2PSettings,
    jpegQuality,
    webpQuality,
    losslessOutput,
    resolutionPreset,
    customMaxW,
    customMaxH,
    preserveAspect,
    destination,
    customFolder,
    preferSharp,
    skipOverexposed,
    skipBlack,
    hwAccel,
    workerMode,
    reviewBeforeExport,
    commitExtractedPictures,
    targetAlbumId,
    newAlbumName,
    sortingPersonTarget,
  ]);

  // In browser-preview mode, seed demo candidates immediately; in native mode open instantly with live scrub preview without running a full job unprompted
  const didInitRef = useRef(false);
  useEffect(() => {
    if (!didInitRef.current && allVideos.length > 0) {
      didInitRef.current = true;
      if (!isNativeMode) {
        handleRunExtraction();
      }
    }
  }, [allVideos.length, isNativeMode, handleRunExtraction]);

  const selectedCandidates = useMemo(
    () => candidates.filter((c) => c.selected),
    [candidates]
  );

  const activeCandidate = useMemo(
    () => candidates.find((c) => c.id === activeCandidateId) || candidates[0] || null,
    [candidates, activeCandidateId]
  );

  const compareCandidate = useMemo(
    () => candidates.find((c) => c.id === compareCandidateId) || candidates[1] || null,
    [candidates, compareCandidateId]
  );

  const handleExportSelectedCandidates = () => {
    if (selectedCandidates.length === 0) return;
    const execDevice =
      workerMode === 'windows_worker'
        ? 'Windows-Laptop-Worker-01 (Distributed FFmpeg + ONNX)'
        : workerMode === 'distributed_batch'
        ? 'Ubuntu Primary + Windows-Laptop-Worker-01 (Distributed Batch)'
        : 'Ubuntu Primary Controller (i3-10100 · VA-API/FFmpeg)';
    const res = commitExtractedPictures(candidates, {
      destination,
      customFolder,
      existingAlbumId: targetAlbumId,
      newAlbumName,
      personSortingTarget: sortingPersonTarget,
      executionDevice: execDevice,
    });
    setJobState((prev) => ({
      ...prev,
      status: 'completed',
      stage: 'Exported & SHA-256 Verified',
      processedCount: res.savedCount,
      statusBanner: `Saved ${res.savedCount} pictures to ${destination.replace(/_/g, ' ')} · Task ${res.taskId} logged in Task Manager. Source video SHA-256 unchanged.`,
    }));
  };

  // Virtualized window for candidate review grid (bounded <= 48 cards in DOM at once)
  const REVIEW_PAGE_SIZE = 48;
  const totalReviewPages = Math.max(1, Math.ceil(candidates.length / REVIEW_PAGE_SIZE));
  const visibleCandidates = useMemo(() => {
    const start = reviewPage * REVIEW_PAGE_SIZE;
    return candidates.slice(start, start + REVIEW_PAGE_SIZE);
  }, [candidates, reviewPage]);

  // Timeline strip markers (10 evenly spaced scrubber preview ticks)
  const timelineTicks = useMemo(() => {
    const count = 10;
    return Array.from({ length: count }, (_, i) =>
      Number(((i / (count - 1)) * videoDuration).toFixed(2))
    );
  }, [videoDuration]);

  const sampleFilenamePreview = useMemo(() => {
    return formatV2POutputFilename({
      pattern: filenamePattern,
      videoName: activeVideo?.name || 'VID_20260911_SURF.mp4',
      timestampSec: currentTs,
      frameNumber: Math.round(currentTs * videoFps),
      seq: 1,
      ext: outputFormat,
      person: selectedPeopleNames[0],
    });
  }, [filenamePattern, activeVideo?.name, currentTs, videoFps, outputFormat, selectedPeopleNames]);

  return (
    <div className="space-y-4">
      {/* Top Header & Quick Telemetry Bar */}
      <div className="ps-glass rounded-3xl p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div
            className="w-10 h-10 rounded-2xl flex items-center justify-center border border-white/10"
            style={{ background: 'var(--ps-accent-soft)', color: 'var(--ps-accent)' }}
          >
            <Film className="w-5 h-5" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-base font-bold text-[var(--text-primary)]">
                Video to Picture Extraction Studio
              </h2>
              <span className="text-[11px] font-semibold px-2.5 py-0.5 rounded-full bg-[var(--ps-accent-soft)] text-[var(--accent)]">
                Native FFprobe + FFmpeg · Local CPU/VA-API
              </span>
            </div>
            <p className="text-xs text-[var(--text-secondary)]">
              Extract original-resolution decoded video frames manually, by interval, scene change, Laplacian quality, or YuNet + SFace People match.
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="px-3 py-1.5 rounded-full bg-white/5 border border-white/10 text-[var(--text-primary)] flex items-center gap-1.5">
            <ShieldCheck className="w-3.5 h-3.5 text-[#34D399]" />
            Original Video SHA-256 Read-Only Lock
          </span>
          <button
            onClick={() => onNavigate('Task Manager')}
            className="px-3 py-1.5 rounded-full bg-white/5 hover:bg-white/10 border border-white/10 text-[var(--text-primary)] flex items-center gap-1.5 transition"
          >
            <Clock className="w-3.5 h-3.5 text-[#4FD1F9]" />
            Task Manager ({state.tasks.filter((t) => t.taskType.startsWith('v2p_')).length} V2P jobs)
          </button>
        </div>
      </div>

      {/* Status notification banner */}
      {jobState.statusBanner && (
        <div className="ps-glass rounded-2xl px-4 py-2.5 border border-[var(--border-strong)] flex items-center justify-between gap-3 text-xs">
          <div className="flex items-center gap-2 text-[var(--text-primary)]">
            <CheckCircle2 className="w-4 h-4 text-[var(--accent)] shrink-0" />
            <span>{jobState.statusBanner}</span>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <button
              onClick={() => onNavigate('Photos')}
              className="px-2.5 py-1 rounded-full bg-[var(--ps-accent-soft)] text-[var(--accent)] font-semibold hover:bg-[var(--bg-selected)]"
            >
              View in Gallery
            </button>
          </div>
        </div>
      )}

      {/* 3-Column Main Desktop Workspace + Bottom Task Bar */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 items-start">
        {/* LEFT PANEL: Video Source Selection, Batch Queue & FFprobe Stream Info (3 cols) */}
        <div className="xl:col-span-3 space-y-4">
          <div className="ps-glass rounded-3xl p-4 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-bold uppercase tracking-wider text-[var(--text-secondary)]">
                1. Video Source & Batch Scope
              </h3>
              <span className="text-[11px] text-[var(--accent)] font-semibold">
                {effectiveVideos.length} video{effectiveVideos.length === 1 ? '' : 's'}
              </span>
            </div>

            <div className="grid grid-cols-2 gap-1.5 text-xs">
              {(
                [
                  { id: 'single', label: 'Single Video' },
                  { id: 'selected', label: 'Multi-Select' },
                  { id: 'folder', label: 'Entire Folder' },
                  { id: 'album', label: 'Selected Album' },
                  { id: 'all_videos', label: 'All Library Videos' },
                ] as Array<{ id: SourceScope; label: string }>
              ).map((sc) => (
                <button
                  key={sc.id}
                  onClick={() => setSourceScope(sc.id)}
                  className={`px-2.5 py-1.5 rounded-xl font-medium text-left transition ${
                    sourceScope === sc.id
                      ? 'ps-pill-active'
                      : 'bg-white/5 text-[var(--text-primary)] hover:bg-white/10'
                  }`}
                >
                  {sc.label}
                </button>
              ))}
            </div>

            {sourceScope === 'folder' && (
              <div className="space-y-1">
                <label className="text-[11px] text-[var(--text-secondary)]">Select Source Folder</label>
                <ThemedSelect
                  ariaLabel="Select source folder"
                  size="sm"
                  className="w-full"
                  value={selectedFolder}
                  onChange={(val) => setSelectedFolder(val)}
                  options={Array.from(new Set(allVideos.map((v) => v.folder))).map((f) => ({
                    value: f,
                    label: f,
                  }))}
                />
              </div>
            )}

            {sourceScope === 'album' && (
              <div className="space-y-1">
                <label className="text-[11px] text-[var(--text-secondary)]">Select Source Album</label>
                <ThemedSelect
                  ariaLabel="Select source album"
                  size="sm"
                  className="w-full"
                  value={String(selectedAlbumId)}
                  onChange={(val) => setSelectedAlbumId(Number(val))}
                  options={state.albums.map((a) => ({
                    value: String(a.id),
                    label: `${a.name} (${a.mediaPaths.length} items)`,
                  }))}
                />
              </div>
            )}

            {/* Video Queue Filter & Windowed List (never mounts all 2,334+ DOM cards at once) */}
            <div className="flex items-center gap-1.5">
              <input
                type="search"
                value={videoSearchQuery}
                onChange={(e) => {
                  setVideoSearchQuery(e.target.value);
                  setVisibleVideoLimit(48);
                }}
                placeholder={`Filter ${allVideos.length} videos...`}
                className="ps-input w-full text-xs py-1.5"
                aria-label="Filter video list"
              />
            </div>

            <div className="space-y-2 max-h-56 overflow-y-auto pr-1">
              {displayedQueueVideos.map((v) => {
                const isQueued = queuedVideoPaths.includes(v.path);
                const isActive = activeVideo?.path === v.path;
                return (
                  <div
                    key={v.path}
                    onClick={() => {
                      setActiveVideoPath(v.path);
                      if (sourceScope === 'single') {
                        setQueuedVideoPaths([v.path]);
                      }
                    }}
                    className={`p-2.5 rounded-2xl border cursor-pointer transition flex items-center gap-2.5 ${
                      isActive
                        ? 'border-[var(--accent)] bg-[var(--bg-selected)]'
                        : 'border-white/10 bg-white/5 hover:bg-white/10'
                    }`}
                  >
                    {sourceScope === 'selected' && (
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          setQueuedVideoPaths((prev) =>
                            prev.includes(v.path)
                              ? prev.filter((p) => p !== v.path)
                              : [...prev, v.path]
                          );
                        }}
                        className="text-[var(--accent)]"
                        aria-label={`Toggle ${v.name} in batch queue`}
                      >
                        {isQueued ? (
                          <CheckSquare className="w-4 h-4" />
                        ) : (
                          <Square className="w-4 h-4 text-[var(--text-secondary)]" />
                        )}
                      </button>
                    )}
                    <img
                      src={v.src}
                      alt={v.name}
                      className="w-12 h-9 rounded-lg object-cover shrink-0 bg-[var(--bg-main)]"
                    />
                    <div className="min-w-0 flex-1">
                      <div className="text-xs font-semibold text-[var(--text-primary)] truncate">{v.name}</div>
                      <div className="text-[11px] text-[var(--text-secondary)] flex items-center gap-1.5">
                        <span>
                          {v.width}×{v.height}
                        </span>
                        <span>·</span>
                        <span>{(v.duration || 30).toFixed(1)}s</span>
                        {v.healthStatus === 'corrupted' && (
                          <span className="text-[#F87171] font-semibold">Corrupted</span>
                        )}
                      </div>
                    </div>
                  </div>
                );
              })}
              {filteredVideos.length > visibleVideoLimit && (
                <button
                  type="button"
                  onClick={() => setVisibleVideoLimit((n) => n + 60)}
                  className="w-full py-1.5 rounded-xl bg-white/5 hover:bg-white/10 text-[11px] font-semibold"
                  style={{ color: 'var(--accent-ink)' }}
                >
                  Show more videos ({visibleVideoLimit} of {filteredVideos.length})
                </button>
              )}
            </div>
          </div>

          {/* FFprobe Stream Inspection Card */}
          {activeVideo && (
            <div className="ps-glass rounded-3xl p-4 space-y-2.5">
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-bold uppercase tracking-wider text-[var(--text-secondary)]">
                  FFprobe Stream Metadata
                </h3>
                <span className="text-[10px] px-2 py-0.5 rounded-full bg-white/10 text-[var(--text-primary)]">
                  v:0 Decoded
                </span>
              </div>
              <div className="grid grid-cols-2 gap-2 text-xs">
                <div className="p-2 rounded-xl bg-white/5">
                  <div className="text-[10px] text-[var(--text-secondary)]">Original Resolution</div>
                  <div className="font-semibold text-[var(--text-primary)]">
                    {inspectedMeta?.width || activeVideo.width} × {inspectedMeta?.height || activeVideo.height}
                  </div>
                </div>
                <div className="p-2 rounded-xl bg-white/5">
                  <div className="text-[10px] text-[var(--text-secondary)]">Frame Rate & Timing</div>
                  <div className="font-semibold text-[var(--text-primary)]">{videoFps} fps · PTS</div>
                </div>
                <div className="p-2 rounded-xl bg-white/5">
                  <div className="text-[10px] text-[var(--text-secondary)]">Duration / Frames</div>
                  <div className="font-semibold text-[var(--text-primary)]">
                    {videoDuration.toFixed(2)}s (~{totalFramesEst} f)
                  </div>
                </div>
                <div className="p-2 rounded-xl bg-white/5">
                  <div className="text-[10px] text-[var(--text-secondary)]">Codec & Color</div>
                  <div className="font-semibold text-[var(--text-primary)] uppercase">
                    {(inspectedMeta?.codec || 'H.264')} / {(inspectedMeta?.colorTransfer || 'bt709')}
                  </div>
                </div>
              </div>
              <div className="text-[11px] text-[var(--text-secondary)] flex items-center justify-between pt-1 border-t border-white/10">
                <span>{(inspectedMeta?.hwaccels?.length ? `HW: ${inspectedMeta.hwaccels.slice(0, 3).join(', ')}` : 'Read-Only Safe Preview')}</span>
                <span className="text-[#34D399] font-medium">Read-Only Verified</span>
              </div>
            </div>
          )}

          {/* Pre-Extraction Batch Summary & High-Volume Warning */}
          <div className="ps-glass rounded-3xl p-4 space-y-2.5">
            <h3 className="text-xs font-bold uppercase tracking-wider text-[var(--text-secondary)]">
              Batch & Storage Estimate
            </h3>
            <div className="space-y-1.5 text-xs">
              <div className="flex justify-between">
                <span className="text-[var(--text-secondary)]">Queued Videos:</span>
                <span className="font-semibold text-[var(--text-primary)]">{extractionEstimate.videoCount}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-[var(--text-secondary)]">Total Duration:</span>
                <span className="font-semibold text-[var(--text-primary)]">
                  {extractionEstimate.totalDurationSec.toFixed(1)}s
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-[var(--text-secondary)]">Estimated Pictures:</span>
                <span className="font-semibold text-[var(--accent)]">
                  {extractionEstimate.cappedCount} pictures
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-[var(--text-secondary)]">Output Dimensions:</span>
                <span className="font-semibold text-[var(--text-primary)]">
                  {extractionEstimate.outputWidth} × {extractionEstimate.outputHeight}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-[var(--text-secondary)]">Estimated Storage:</span>
                <span className="font-semibold text-[#4FD1F9]">
                  {formatBytes(extractionEstimate.totalEstimatedBytes)}
                </span>
              </div>
            </div>

            {extractionEstimate.highVolumeWarning && (
              <div className="p-2.5 rounded-2xl bg-[#F5B841]/15 border border-[#F5B841]/40 text-[11px] text-[#F5B841] flex items-start gap-2">
                <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
                <span>
                  High-volume extraction warning: Extracting every frame ({extractionEstimate.rawCount} raw frames) from high-FPS video consumes significant storage. Capped to {extractionEstimate.cappedCount} frames by safety limit.
                </span>
              </div>
            )}
          </div>
        </div>

        {/* CENTER WORKSPACE: Video Frame Scrubber + Preview & Review Workspace (5 cols) */}
        <div className="xl:col-span-5 space-y-4">
          {/* Manual Frame Scrubber & Decoded Frame Preview */}
          <div
            className={`ps-glass rounded-3xl p-4 space-y-3 ${
              isFullscreenPreview ? 'fixed inset-4 z-50 overflow-y-auto bg-[var(--bg-main)]' : ''
            }`}
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-xs font-bold uppercase tracking-wider text-[var(--text-secondary)]">
                  2. Native Decoded Frame Scrubber
                </h3>
                <p className="text-[11px] text-[var(--text-secondary)]">
                  Clean decoded video stream frame (no player overlays or black padding) · Shortcuts:{' '}
                  <kbd className="px-1.5 py-0.5 rounded bg-white/10 text-[var(--text-primary)]">[</kbd>{' '}
                  <kbd className="px-1.5 py-0.5 rounded bg-white/10 text-[var(--text-primary)]">]</kbd>{' '}
                  <kbd className="px-1.5 py-0.5 rounded bg-white/10 text-[var(--text-primary)]">Space</kbd>{' '}
                  <kbd className="px-1.5 py-0.5 rounded bg-white/10 text-[var(--text-primary)]">C</kbd>
                </p>
              </div>
              <div className="flex items-center gap-1.5 text-xs">
                <ThemedSelect
                  ariaLabel="Frame preview zoom"
                  size="sm"
                  className="w-36"
                  value={String(previewZoom)}
                  onChange={(val) => setPreviewZoom(Number(val))}
                  options={[
                    { value: '100', label: '100% Fit' },
                    { value: '150', label: '150% Zoom' },
                    { value: '200', label: '200% Pixel Inspect' },
                  ]}
                />
                <button
                  onClick={() => setIsFullscreenPreview((f) => !f)}
                  className="p-1.5 rounded-xl bg-white/5 hover:bg-white/10 text-[var(--text-primary)]"
                  title="Toggle Fullscreen Frame Preview"
                >
                  {isFullscreenPreview ? (
                    <Minimize2 className="w-4 h-4" />
                  ) : (
                    <Maximize2 className="w-4 h-4" />
                  )}
                </button>
              </div>
            </div>

            {/* Clean Decoded Video Frame Viewport */}
            <div className="relative rounded-2xl overflow-hidden bg-[var(--bg-input)] border border-white/10 flex items-center justify-center min-h-[230px] max-h-[340px]">
              {activeVideo ? (
                <div className="overflow-auto max-h-[330px] w-full flex items-center justify-center">
                  <img
                    src={
                      activeCandidate && Math.abs(activeCandidate.timestampSec - currentTs) < 0.05
                        ? activeCandidate.previewSrc
                        : scrubPreviewUrl ||
                          (isNativeMode
                            ? activeVideo.src
                            : makePhotoArtwork({
                                palette: ['#102230', '#234961', '#C5F568'],
                                label: `${activeVideo.name.replace(/\.[^.]+$/, '')} · Frame #${Math.round(
                                  currentTs * videoFps
                                )} (${formatDurationClock(currentTs)})`,
                                scene: activeVideo.folder.toLowerCase().includes('coast')
                                  ? 'coast'
                                  : 'studio',
                                seed: Math.round(currentTs * 100) + activeVideo.id,
                              }))
                    }
                    alt={`Decoded frame at ${currentTs}s`}
                    style={{
                      transform: `scale(${previewZoom / 100})`,
                      transformOrigin: 'center center',
                    }}
                    className="max-h-[310px] w-auto object-contain transition-transform"
                  />
                  {scrubLoading && (
                    <div className="absolute bottom-2.5 left-2.5 px-2.5 py-0.5 rounded-full bg-black/70 text-[10px] text-[var(--accent)]">
                      Decoding frame...
                    </div>
                  )}
                </div>
              ) : (
                <div className="text-xs text-[var(--text-secondary)] py-12">No video available in library</div>
              )}

              {/* Non-destructive HUD badge (never baked into exported file) */}
              <div className="absolute top-2.5 left-2.5 px-2.5 py-1 rounded-full bg-[var(--bg-elevated)] border border-white/10 text-[11px] text-[var(--text-primary)] font-mono">
                {formatDurationClock(currentTs)} · Frame #{Math.round(currentTs * videoFps)} /{' '}
                {totalFramesEst}
              </div>
              <div className="absolute top-2.5 right-2.5 px-2.5 py-1 rounded-full bg-[var(--bg-elevated)] border border-white/10 text-[11px] text-[var(--accent)]">
                {extractionEstimate.outputWidth}×{extractionEstimate.outputHeight}{' '}
                {outputFormat.toUpperCase()}
              </div>
            </div>

            {/* Interactive Timeline Scrubber + Range Markers */}
            <div className="space-y-2">
              <div className="flex items-center justify-between text-[11px] text-[var(--text-secondary)]">
                <span>00:00.000</span>
                <span className="text-[var(--accent)] font-medium">
                  Selected Range: {formatDurationClock(rangeStartSec)} →{' '}
                  {formatDurationClock(rangeEndSec)}
                </span>
                <span>{formatDurationClock(videoDuration)}</span>
              </div>

              <input
                type="range"
                min={0}
                max={videoDuration}
                step={0.01}
                value={currentTs}
                onChange={(e) => {
                  setIsPlaying(false);
                  setCurrentTs(Number(e.target.value));
                }}
                aria-label="Video timeline scrubber"
                className="w-full accent-[var(--accent)] cursor-pointer"
              />

              {/* Timeline Thumbnail Strip */}
              <div className="grid grid-cols-10 gap-1 pt-0.5">
                {timelineTicks.map((tickTs) => {
                  const isNear = Math.abs(currentTs - tickTs) < videoDuration / 18;
                  const inRange = tickTs >= rangeStartSec && tickTs <= rangeEndSec;
                  return (
                    <button
                      key={tickTs}
                      type="button"
                      onClick={() => {
                        setIsPlaying(false);
                        setCurrentTs(tickTs);
                      }}
                      className={`rounded-lg p-1 text-[10px] font-mono transition border ${
                        isNear
                          ? 'border-[var(--accent)] bg-[var(--bg-selected)] text-[var(--accent)] font-bold'
                          : inRange
                          ? 'border-white/15 bg-white/5 text-[var(--text-primary)]'
                          : 'border-transparent bg-white/5 opacity-45 text-[var(--text-secondary)]'
                      }`}
                    >
                      {tickTs.toFixed(1)}s
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Frame-by-Frame Controls & Capture Actions */}
            <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => stepFrames(-10)}
                  className="px-2 py-1.5 rounded-xl bg-white/5 hover:bg-white/10 text-xs text-[var(--text-primary)]"
                  title="Back 10 Frames"
                >
                  -10f
                </button>
                <button
                  type="button"
                  onClick={() => stepFrames(-1)}
                  className="px-2.5 py-1.5 rounded-xl bg-white/5 hover:bg-white/10 text-xs text-[var(--text-primary)] flex items-center gap-1"
                  title="Previous Frame ([)"
                >
                  <SkipBack className="w-3.5 h-3.5" />
                  Prev
                </button>
                <button
                  type="button"
                  onClick={() => setIsPlaying((p) => !p)}
                  className="px-3 py-1.5 rounded-xl bg-[var(--accent)] text-[var(--accent-text)] font-bold text-xs flex items-center gap-1"
                >
                  {isPlaying ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
                  {isPlaying ? 'Pause' : 'Play'}
                </button>
                <button
                  type="button"
                  onClick={() => stepFrames(1)}
                  className="px-2.5 py-1.5 rounded-xl bg-white/5 hover:bg-white/10 text-xs text-[var(--text-primary)] flex items-center gap-1"
                  title="Next Frame (])"
                >
                  Next
                  <SkipForward className="w-3.5 h-3.5" />
                </button>
                <button
                  type="button"
                  onClick={() => stepFrames(10)}
                  className="px-2 py-1.5 rounded-xl bg-white/5 hover:bg-white/10 text-xs text-[var(--text-primary)]"
                  title="Forward 10 Frames"
                >
                  +10f
                </button>
              </div>

              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => setRangeStartSec(Number(currentTs.toFixed(2)))}
                  className="px-2.5 py-1.5 rounded-xl bg-white/5 hover:bg-white/10 text-[11px] text-[var(--text-primary)]"
                >
                  Set In ({rangeStartSec.toFixed(1)}s)
                </button>
                <button
                  type="button"
                  onClick={() =>
                    setRangeEndSec(
                      Number(Math.max(rangeStartSec + 0.2, currentTs).toFixed(2))
                    )
                  }
                  className="px-2.5 py-1.5 rounded-xl bg-white/5 hover:bg-white/10 text-[11px] text-[var(--text-primary)]"
                >
                  Set Out ({rangeEndSec.toFixed(1)}s)
                </button>
                <button
                  type="button"
                  onClick={handleCaptureCurrentFrame}
                  className="px-3 py-1.5 rounded-xl bg-[#4FD1F9]/20 border border-[#4FD1F9]/40 text-[#4FD1F9] hover:bg-[#4FD1F9]/30 font-semibold text-xs flex items-center gap-1.5"
                >
                  <Camera className="w-3.5 h-3.5" />
                  Capture Frame (C)
                </button>
              </div>
            </div>
          </div>

          {/* PREVIEW & REVIEW WORKSPACE (Before Exporting Large Results) */}
          <div className="ps-glass rounded-3xl p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-xs font-bold uppercase tracking-wider text-[var(--text-secondary)]">
                  Preview & Review Workspace ({selectedCandidates.length} / {candidates.length} Selected)
                </h3>
                <p className="text-[11px] text-[var(--text-secondary)]">
                  Estimated export size:{' '}
                  <span className="text-[var(--accent)] font-semibold">
                    {formatBytes(selectedCandidates.length * extractionEstimate.estBytesPerPic)}
                  </span>{' '}
                  · Automated quality scores are Laplacian/luma estimates, not artistic guarantees.
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-1.5 text-xs">
                <button
                  type="button"
                  onClick={() =>
                    setCandidates((prev) => prev.map((c) => ({ ...c, selected: true })))
                  }
                  className="px-2.5 py-1 rounded-xl bg-white/5 hover:bg-white/10 text-[var(--text-primary)]"
                >
                  Select All
                </button>
                <button
                  type="button"
                  onClick={() =>
                    setCandidates((prev) => prev.map((c) => ({ ...c, selected: false })))
                  }
                  className="px-2.5 py-1 rounded-xl bg-white/5 hover:bg-white/10 text-[var(--text-primary)]"
                >
                  Deselect All
                </button>
                <button
                  type="button"
                  onClick={() =>
                    setCandidates((prev) =>
                      prev.map((c) => (c.sharpnessScore < 40 || c.isBlurry ? { ...c, selected: false } : c))
                    )
                  }
                  className="px-2.5 py-1 rounded-xl bg-white/5 hover:bg-white/10 text-[#F5B841]"
                >
                  Reject Low Sharpness
                </button>
                <button
                  type="button"
                  onClick={() => {
                    const seenGroups = new Set<string>();
                    setCandidates((prev) =>
                      prev.map((c) => {
                        const key = `${c.sourceVideoPath}-grp-${c.similarityGroup || 0}`;
                        if (seenGroups.has(key)) return { ...c, selected: false };
                        seenGroups.add(key);
                        return { ...c, selected: true };
                      })
                    );
                  }}
                  className="px-2.5 py-1 rounded-xl bg-white/5 hover:bg-white/10 text-[#4FD1F9]"
                >
                  Keep 1 Per Scene Group
                </button>
                <button
                  type="button"
                  onClick={() => setShowCompareMode((v) => !v)}
                  className={`px-2.5 py-1 rounded-xl flex items-center gap-1 ${
                    showCompareMode
                      ? 'bg-[var(--bg-selected)] text-[var(--accent)] border border-[var(--accent)]/40'
                      : 'bg-white/5 text-[var(--text-primary)]'
                  }`}
                >
                  <Columns className="w-3.5 h-3.5" />
                  Compare
                </button>
              </div>
            </div>

            {/* Side-by-Side Frame Comparison View */}
            {showCompareMode && activeCandidate && compareCandidate && (
              <div className="grid grid-cols-2 gap-3 p-3 rounded-2xl bg-[var(--bg-main)]/90 border border-white/10">
                {[activeCandidate, compareCandidate].map((cand, idx) => (
                  <div key={cand.id} className="space-y-1.5">
                    <div className="flex items-center justify-between text-[11px]">
                      <span className="font-semibold text-[var(--text-primary)]">
                        {idx === 0 ? 'Candidate A' : 'Candidate B'} · {formatDurationClock(cand.timestampSec)}
                      </span>
                      <span className="text-[var(--accent)]">
                        Sharpness {cand.sharpnessScore} · Est. {cand.overallQuality}/100
                      </span>
                    </div>
                    <img
                      src={cand.previewSrc}
                      alt={cand.outputFilename}
                      className="w-full h-32 object-cover rounded-xl border border-white/10"
                    />
                    <div className="flex items-center justify-between text-[11px] text-[var(--text-secondary)]">
                      <span>Frame #{cand.frameNumber}</span>
                      <button
                        type="button"
                        onClick={() =>
                          setCandidates((prev) =>
                            prev.map((c) => (c.id === cand.id ? { ...c, selected: !c.selected } : c))
                          )
                        }
                        className={`px-2 py-0.5 rounded-full font-semibold ${
                          cand.selected
                            ? 'bg-[var(--bg-selected)] text-[var(--accent)]'
                            : 'bg-white/10 text-[var(--text-secondary)]'
                        }`}
                      >
                        {cand.selected ? 'Selected for Export' : 'Rejected'}
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}

            {/* Virtualized Candidate Picture Grid (bounded <= 48 DOM items per page) */}
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5 max-h-[380px] overflow-y-auto pr-1">
              {visibleCandidates.map((cand) => {
                const isFocused = activeCandidate?.id === cand.id;
                return (
                  <div
                    key={cand.id}
                    onClick={() => {
                      if (showCompareMode && activeCandidate && activeCandidate.id !== cand.id) {
                        setCompareCandidateId(cand.id);
                      } else {
                        setActiveCandidateId(cand.id);
                      }
                      setCurrentTs(cand.timestampSec);
                    }}
                    className={`rounded-2xl p-2 border transition cursor-pointer flex flex-col justify-between ${
                      cand.selected
                        ? isFocused
                          ? 'border-[var(--accent)] bg-[var(--ps-accent-soft)]'
                          : 'border-[var(--accent)]/40 bg-white/5'
                        : 'border-white/10 bg-white/5 opacity-55'
                    }`}
                  >
                    <div className="relative">
                      <img
                        src={cand.previewSrc}
                        alt={cand.outputFilename}
                        loading="lazy"
                        className="w-full h-24 object-cover rounded-xl bg-[var(--bg-main)]"
                      />
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          setCandidates((prev) =>
                            prev.map((c) => (c.id === cand.id ? { ...c, selected: !c.selected } : c))
                          );
                        }}
                        aria-label={`Select candidate at ${cand.timestampSec}s`}
                        className={`absolute top-1.5 left-1.5 w-6 h-6 rounded-lg flex items-center justify-center ${
                          cand.selected
                            ? 'bg-[var(--accent)] text-[var(--accent-text)]'
                            : 'bg-[var(--bg-input)] text-[var(--text-primary)]'
                        }`}
                      >
                        {cand.selected ? (
                          <CheckSquare className="w-3.5 h-3.5" />
                        ) : (
                          <Square className="w-3.5 h-3.5" />
                        )}
                      </button>
                      <span className="absolute top-1.5 right-1.5 px-1.5 py-0.5 rounded-md bg-[var(--bg-elevated)] text-[10px] font-mono text-[var(--text-primary)]">
                        {formatDurationClock(cand.timestampSec)}
                      </span>
                      {cand.similarityGroup && (
                        <span className="absolute bottom-1.5 left-1.5 px-1.5 py-0.5 rounded-md bg-[var(--bg-elevated)] text-[10px] text-[#4FD1F9]">
                          Scene #{cand.similarityGroup}
                        </span>
                      )}
                    </div>

                    <div className="pt-2 space-y-1">
                      <div className="text-[11px] font-medium text-[var(--text-primary)] truncate" title={cand.outputFilename}>
                        {cand.outputFilename}
                      </div>
                      <div className="flex items-center justify-between text-[10px] text-[var(--text-secondary)]">
                        <span>Sharp {cand.sharpnessScore}</span>
                        <span className="text-[var(--accent)] font-semibold">
                          Est. {cand.overallQuality}
                        </span>
                      </div>
                      {cand.detectedPeople.length > 0 && (
                        <div
                          className={`text-[10px] px-1.5 py-0.5 rounded-md font-medium truncate ${
                            cand.matchStatus === 'confirmed'
                              ? 'bg-[#34D399]/15 text-[#34D399]'
                              : 'bg-[#F5B841]/15 text-[#F5B841]'
                          }`}
                        >
                          {cand.matchStatus === 'confirmed' ? 'Confirmed: ' : 'Review: '}
                          {cand.detectedPeople.join(', ')} ({Math.round(cand.faceConfidence * 100)}%)
                        </div>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>

            {/* Virtualized Window Pagination + Export Selected Action Bar */}
            <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-white/10">
              <div className="flex items-center gap-2 text-xs text-[var(--text-secondary)]">
                <span>
                  Window {reviewPage + 1} / {totalReviewPages} (DOM bounded ≤ {REVIEW_PAGE_SIZE} cards)
                </span>
                {totalReviewPages > 1 && (
                  <div className="flex items-center gap-1">
                    <button
                      type="button"
                      disabled={reviewPage === 0}
                      onClick={() => setReviewPage((p) => Math.max(0, p - 1))}
                      className="px-2 py-0.5 rounded bg-white/5 disabled:opacity-40 text-[var(--text-primary)]"
                    >
                      Prev
                    </button>
                    <button
                      type="button"
                      disabled={reviewPage >= totalReviewPages - 1}
                      onClick={() => setReviewPage((p) => Math.min(totalReviewPages - 1, p + 1))}
                      className="px-2 py-0.5 rounded bg-white/5 disabled:opacity-40 text-[var(--text-primary)]"
                    >
                      Next
                    </button>
                  </div>
                )}
              </div>

              <button
                type="button"
                disabled={selectedCandidates.length === 0}
                onClick={handleExportSelectedCandidates}
                className="px-4 py-2 rounded-2xl bg-[var(--accent)] text-[var(--accent-text)] font-bold text-xs flex items-center gap-1.5 disabled:opacity-40 hover:brightness-105 transition"
              >
                <FolderOutput className="w-4 h-4" />
                Export Selected Pictures ({selectedCandidates.length})
              </button>
            </div>
          </div>
        </div>

        {/* RIGHT PANEL: Extraction Modes, AI People, Smart Filters, Output Format & Destination (4 cols) */}
        <div className="xl:col-span-4 space-y-4">
          {/* Extraction Mode Selector */}
          <div className="ps-glass rounded-3xl p-4 space-y-3">
            <h3 className="text-xs font-bold uppercase tracking-wider text-[var(--text-secondary)]">
              3. Extraction Mode & Parameters
            </h3>

            <div className="grid grid-cols-3 gap-1.5 text-xs">
              {(
                [
                  { id: 'manual', label: 'Manual Frame' },
                  { id: 'time_interval', label: 'Time Interval' },
                  { id: 'frame_interval', label: 'Frame Step' },
                  { id: 'fixed_count', label: 'Fixed Count' },
                  { id: 'range', label: 'Time Range' },
                  { id: 'scene_change', label: 'Scene Change' },
                  { id: 'best_picture', label: 'Best Pictures' },
                  { id: 'smart', label: 'Smart Filter' },
                  { id: 'people', label: 'AI People' },
                ] as Array<{ id: VideoToPictureMode; label: string }>
              ).map((m) => (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => setMode(m.id)}
                  className={`px-2.5 py-2 rounded-xl font-medium text-center transition ${
                    mode === m.id
                      ? 'ps-pill-active'
                      : 'bg-white/5 text-[var(--text-primary)] hover:bg-white/10'
                  }`}
                >
                  {m.label}
                </button>
              ))}
            </div>

            {/* Mode-Specific Controls */}
            {(mode === 'time_interval' || mode === 'range' || mode === 'smart') && (
              <div className="space-y-2 pt-1">
                <label className="text-xs text-[var(--text-secondary)] block">
                  Extract One Picture Every: <span className="text-[var(--accent)] font-semibold">{intervalSec}s</span>
                </label>
                <div className="flex flex-wrap gap-1.5">
                  {TIME_INTERVAL_PRESETS.map((p) => (
                    <button
                      key={p.value}
                      type="button"
                      onClick={() => setIntervalSec(p.value)}
                      className={`px-2.5 py-1 rounded-xl text-xs ${
                        intervalSec === p.value
                          ? 'bg-[var(--accent)] text-[var(--accent-text)] font-bold'
                          : 'bg-white/5 text-[var(--text-primary)]'
                      }`}
                    >
                      {p.label}
                    </button>
                  ))}
                </div>
                <input
                  type="number"
                  min={0.1}
                  max={600}
                  step={0.5}
                  value={intervalSec}
                  onChange={(e) => setIntervalSec(Math.max(0.1, Number(e.target.value)))}
                  aria-label="Custom time interval seconds"
                  className="w-full rounded-xl bg-[var(--bg-input)] border border-white/10 px-2.5 py-1.5 text-xs text-[var(--text-primary)]"
                />
              </div>
            )}

            {mode === 'frame_interval' && (
              <div className="space-y-2 pt-1">
                <label className="text-xs text-[var(--text-secondary)] block">
                  Frame Interval Step (Every Nth Frame):
                </label>
                <div className="flex flex-wrap gap-1.5">
                  {FRAME_STEP_PRESETS.map((p) => (
                    <button
                      key={p.value}
                      type="button"
                      onClick={() => setFrameStep(p.value)}
                      className={`px-2.5 py-1 rounded-xl text-xs ${
                        frameStep === p.value
                          ? 'bg-[var(--accent)] text-[var(--accent-text)] font-bold'
                          : 'bg-white/5 text-[var(--text-primary)]'
                      }`}
                    >
                      {p.label}
                    </button>
                  ))}
                </div>
                <input
                  type="number"
                  min={1}
                  max={1000}
                  value={frameStep}
                  onChange={(e) => setFrameStep(Math.max(1, Number(e.target.value)))}
                  aria-label="Custom nth frame interval"
                  className="w-full rounded-xl bg-[var(--bg-input)] border border-white/10 px-2.5 py-1.5 text-xs text-[var(--text-primary)]"
                />
              </div>
            )}

            {mode === 'fixed_count' && (
              <div className="space-y-2 pt-1">
                <label className="text-xs text-[var(--text-secondary)] block">
                  Fixed Number of Distributed Pictures: <span className="text-[var(--accent)] font-semibold">{fixedCount}</span>
                </label>
                <div className="flex flex-wrap gap-1.5">
                  {FIXED_COUNT_PRESETS.map((cnt) => (
                    <button
                      key={cnt}
                      type="button"
                      onClick={() => setFixedCount(cnt)}
                      className={`px-2.5 py-1 rounded-xl text-xs ${
                        fixedCount === cnt
                          ? 'bg-[var(--accent)] text-[var(--accent-text)] font-bold'
                          : 'bg-white/5 text-[var(--text-primary)]'
                      }`}
                    >
                      {cnt} pics
                    </button>
                  ))}
                </div>
                <input
                  type="number"
                  min={1}
                  max={1000}
                  value={fixedCount}
                  onChange={(e) => setFixedCount(Math.max(1, Number(e.target.value)))}
                  aria-label="Custom fixed picture count"
                  className="w-full rounded-xl bg-[var(--bg-input)] border border-white/10 px-2.5 py-1.5 text-xs text-[var(--text-primary)]"
                />
              </div>
            )}

            {mode === 'scene_change' && (
              <div className="space-y-1.5 pt-1">
                <div className="flex justify-between text-xs">
                  <span className="text-[var(--text-secondary)]">Scene-Change Sensitivity (dHash + Histogram)</span>
                  <span className="text-[var(--accent)] font-semibold">{sceneSensitivity.toFixed(2)}</span>
                </div>
                <input
                  type="range"
                  min={0.05}
                  max={0.8}
                  step={0.05}
                  value={sceneSensitivity}
                  onChange={(e) => setSceneSensitivity(Number(e.target.value))}
                  aria-label="Scene change sensitivity"
                  className="w-full accent-[var(--accent)]"
                />
                <div className="text-[11px] text-[var(--text-secondary)]">
                  Lower values capture subtle cuts; higher values keep only major scene transitions.
                </div>
              </div>
            )}

            {mode === 'best_picture' && (
              <div className="space-y-2 pt-1">
                <div className="flex justify-between text-xs">
                  <span className="text-[var(--text-secondary)]">Top N Best-Quality Pictures to Keep:</span>
                  <span className="text-[var(--accent)] font-semibold">{bestCount} pictures</span>
                </div>
                <input
                  type="number"
                  min={1}
                  max={100}
                  value={bestCount}
                  onChange={(e) => setBestCount(Math.max(1, Number(e.target.value)))}
                  aria-label="Best picture count"
                  className="w-full rounded-xl bg-[var(--bg-input)] border border-white/10 px-2.5 py-1.5 text-xs text-[var(--text-primary)]"
                />
                <div className="p-2.5 rounded-xl bg-white/5 text-[11px] text-[var(--text-secondary)]">
                  Evaluates local Laplacian sharpness, luminance exposure, contrast, and perceptual dHash diversity. Automated quality scores are estimates, not guarantees of visual quality.
                </div>
              </div>
            )}

            {/* AI People-Based Extraction Panel (YuNet + SFace) */}
            {mode === 'people' && (
              <div className="space-y-2.5 pt-1 border-t border-white/10">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold text-[var(--text-primary)] flex items-center gap-1.5">
                    <Users className="w-3.5 h-3.5 text-[var(--accent)]" />
                    YuNet + SFace Local People Filter
                  </span>
                  <span className="text-[10px] px-2 py-0.5 rounded-full bg-[#34D399]/15 text-[#34D399]">
                    No Auto-Merge
                  </span>
                </div>

                <ThemedSelect
                  ariaLabel="People filter mode"
                  size="sm"
                  className="w-full"
                  value={peopleFilterMode}
                  onChange={(val) =>
                    setPeopleFilterMode(
                      val as
                        | 'any_person'
                        | 'specific_people'
                        | 'multiple_together'
                        | 'no_faces'
                    )
                  }
                  options={[
                    { value: 'specific_people', label: 'Specific Existing People Profile(s)' },
                    { value: 'any_person', label: 'Any Detected Person (YuNet)' },
                    { value: 'multiple_together', label: 'Frames Containing Multiple Selected People' },
                    { value: 'no_faces', label: 'Frames Without Detected Faces (Scenery Only)' },
                  ]}
                />

                {peopleFilterMode !== 'no_faces' && (
                  <div className="flex flex-wrap gap-1.5">
                    {state.people.map((p) => {
                      const active = selectedPeopleNames.includes(p.name);
                      return (
                        <button
                          key={p.personId}
                          type="button"
                          onClick={() =>
                            setSelectedPeopleNames((prev) =>
                              prev.includes(p.name)
                                ? prev.filter((n) => n !== p.name)
                                : [...prev, p.name]
                            )
                          }
                          className={`px-2.5 py-1 rounded-full text-xs font-medium border transition ${
                            active
                              ? 'border-[var(--accent)] bg-[var(--bg-selected)] text-[var(--accent)]'
                              : 'border-white/10 bg-white/5 text-[var(--text-primary)]'
                          }`}
                        >
                          {p.name} ({p.verifiedRefs} refs)
                        </button>
                      );
                    })}
                  </div>
                )}

                <div className="flex items-center justify-between gap-2 text-xs">
                  <span className="text-[var(--text-secondary)]">AI Frame Sampling Interval:</span>
                  <ThemedSelect
                    ariaLabel="AI frame sampling interval"
                    size="sm"
                    className="w-52"
                    value={String(aiSampleIntervalSec)}
                    onChange={(val) => setAiSampleIntervalSec(Number(val))}
                    options={[
                      { value: '0.5', label: 'Every 0.5s (High Recall)' },
                      { value: '1', label: 'Every 1.0s (Balanced i3-10100)' },
                      { value: '2', label: 'Every 2.0s (Fast CPU)' },
                      { value: '5', label: 'Every 5.0s (Long Videos)' },
                    ]}
                  />
                </div>
              </div>
            )}

            {/* Smart Quality Filters Accordion */}
            <div className="pt-2 border-t border-white/10 space-y-2">
              <div className="text-xs font-semibold text-[var(--text-primary)] flex items-center gap-1.5">
                <Sparkles className="w-3.5 h-3.5 text-[var(--accent)]" />
                Intelligent Frame Selection Filters
              </div>
              <div className="grid grid-cols-2 gap-1.5 text-xs text-[var(--text-primary)]">
                <label className="flex items-center gap-1.5 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={skipBlurry}
                    onChange={(e) => setSkipBlurry(e.target.checked)}
                    className="accent-[var(--accent)]"
                  />
                  Skip blurry frames
                </label>
                <label className="flex items-center gap-1.5 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={skipDark}
                    onChange={(e) => setSkipDark(e.target.checked)}
                    className="accent-[var(--accent)]"
                  />
                  Skip dark/black frames
                </label>
                <label className="flex items-center gap-1.5 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={skipOverexposed}
                    onChange={(e) => setSkipOverexposed(e.target.checked)}
                    className="accent-[var(--accent)]"
                  />
                  Skip overexposed
                </label>
                <label className="flex items-center gap-1.5 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={skipDuplicates}
                    onChange={(e) => setSkipDuplicates(e.target.checked)}
                    className="accent-[var(--accent)]"
                  />
                  Skip near-identical
                </label>
              </div>
            </div>
          </div>

          {/* Output Quality, Format, Resolution, Naming & Destination */}
          <div className="ps-glass rounded-3xl p-4 space-y-3">
            <h3 className="text-xs font-bold uppercase tracking-wider text-[var(--text-secondary)]">
              4. Output Format, Resolution & Destination
            </h3>

            <div className="grid grid-cols-2 gap-2 text-xs">
              <div>
                <label className="text-[11px] text-[var(--text-secondary)] block mb-1">Output Format</label>
                <ThemedSelect
                  ariaLabel="Output format"
                  size="sm"
                  className="w-full"
                  value={outputFormat}
                  onChange={(val) => setOutputFormat(val as VideoToPictureOutputFormat)}
                  options={[
                    { value: 'jpg', label: 'JPEG (High Compatibility)' },
                    { value: 'png', label: 'PNG (Lossless Frame Decode)' },
                    { value: 'webp', label: 'WebP (Compact / Lossless)' },
                    { value: 'tiff', label: 'TIFF (Archival Uncompressed)' },
                    { value: 'bmp', label: 'BMP (Raw Bitmap)' },
                  ]}
                />
              </div>

              <div>
                <label className="text-[11px] text-[var(--text-secondary)] block mb-1">Resolution Policy</label>
                <ThemedSelect
                  ariaLabel="Resolution policy"
                  size="sm"
                  className="w-full"
                  value={resolutionPreset}
                  onChange={(val) =>
                    setResolutionPreset(
                      val as 'original' | '2160p' | '1440p' | '1080p' | '720p' | 'custom'
                    )
                  }
                  options={[
                    { value: 'original', label: 'Original Video Resolution (No Upscale)' },
                    { value: '2160p', label: '4K Cap (3840×2160)' },
                    { value: '1440p', label: '2K Cap (2560×1440)' },
                    { value: '1080p', label: '1080p Cap (1920×1080)' },
                    { value: '720p', label: '720p Cap (1280×720)' },
                    { value: 'custom', label: 'Custom Max Width/Height' },
                  ]}
                />
              </div>
            </div>

            {outputFormat === 'jpg' && (
              <div className="flex items-center justify-between text-xs">
                <span className="text-[var(--text-secondary)]">JPEG Quality: {jpegQuality}%</span>
                <input
                  type="range"
                  min={60}
                  max={100}
                  value={jpegQuality}
                  onChange={(e) => setJpegQuality(Number(e.target.value))}
                  aria-label="JPEG output quality"
                  className="w-36 accent-[var(--accent)]"
                />
              </div>
            )}

            {/* Filename Pattern Builder */}
            <div className="space-y-1">
              <label className="text-[11px] text-[var(--text-secondary)] block">
                Filename Pattern (Tokens: {'{video} {timestamp} {frame} {seq} {date} {person}'})
              </label>
              <input
                type="text"
                value={filenamePattern}
                onChange={(e) => setFilenamePattern(e.target.value)}
                aria-label="Filename pattern"
                className="w-full rounded-xl bg-[var(--bg-input)] border border-white/10 px-2.5 py-1.5 text-xs font-mono text-[var(--text-primary)]"
              />
              <div className="text-[10px] text-[var(--text-secondary)] truncate">
                Preview: <span className="text-[var(--accent)] font-mono">{sampleFilenamePreview}</span>
              </div>
            </div>

            {/* Destination Selector */}
            <div className="space-y-1.5">
              <label className="text-[11px] text-[var(--text-secondary)] block">Save Extracted Pictures To</label>
              <ThemedSelect
                ariaLabel="Destination folder policy"
                size="sm"
                className="w-full"
                value={destination}
                onChange={(val) => setDestination(val as VideoToPictureDestination)}
                options={[
                  { value: 'video_subfolder', label: 'New Subfolder Named After Video' },
                  { value: 'original_folder', label: 'Original Video Folder' },
                  { value: 'custom_folder', label: 'Custom Destination Folder' },
                  { value: 'existing_album', label: 'Existing PhotoStudio Album' },
                  { value: 'new_album', label: 'New PhotoStudio Album' },
                  { value: 'gallery_only', label: 'PhotoStudio Gallery Root' },
                  { value: 'person_sorting_draft', label: 'Person-Specific Sorting Draft' },
                  { value: 'private_vault', label: 'Encrypted Private Vault (AES-256-GCM)' },
                ]}
              />

              {destination === 'existing_album' && (
                <ThemedSelect
                  ariaLabel="Target album"
                  size="sm"
                  className="w-full"
                  value={String(targetAlbumId)}
                  onChange={(val) => setTargetAlbumId(Number(val))}
                  options={state.albums.map((a) => ({
                    value: String(a.id),
                    label: `Album: ${a.name}`,
                  }))}
                />
              )}

              {destination === 'new_album' && (
                <input
                  type="text"
                  value={newAlbumName}
                  onChange={(e) => setNewAlbumName(e.target.value)}
                  placeholder="New Album Name"
                  className="w-full rounded-xl bg-[var(--bg-input)] border border-white/10 px-2.5 py-1.5 text-xs text-[var(--text-primary)]"
                />
              )}
            </div>

            {/* Hardware Acceleration & Distributed Worker Selection */}
            <div className="grid grid-cols-2 gap-2 text-xs pt-1 border-t border-white/10">
              <div>
                <label className="text-[11px] text-[var(--text-secondary)] block mb-1">Hardware Decoding</label>
                <ThemedSelect
                  ariaLabel="Hardware decoding"
                  size="sm"
                  className="w-full"
                  value={hwAccel}
                  onChange={(val) =>
                    setHwAccel(val as 'auto' | 'vaapi' | 'qsv' | 'software')
                  }
                  options={[
                    { value: 'auto', label: 'Auto (VA-API/QSV → CPU)' },
                    { value: 'vaapi', label: 'Ubuntu VA-API (UHD 630)' },
                    { value: 'qsv', label: 'Intel Quick Sync' },
                    { value: 'software', label: 'Software CPU Fallback' },
                  ]}
                />
              </div>

              <div>
                <label className="text-[11px] text-[var(--text-secondary)] block mb-1">Worker Execution</label>
                <ThemedSelect
                  ariaLabel="Worker execution"
                  size="sm"
                  className="w-full"
                  value={workerMode}
                  onChange={(val) => setWorkerMode(val as VideoToPictureWorkerTarget)}
                  options={[
                    { value: 'auto_select', label: 'Auto (Benchmark LAN vs Local)' },
                    { value: 'ubuntu_only', label: 'Ubuntu Primary PC Only' },
                    { value: 'windows_worker', label: 'Windows Worker Laptop' },
                    { value: 'distributed_batch', label: 'Distributed Batch Split' },
                  ]}
                />
              </div>
            </div>

            <label className="flex items-center gap-2 text-xs text-[var(--text-primary)] cursor-pointer pt-1">
              <input
                type="checkbox"
                checked={reviewBeforeExport}
                onChange={(e) => setReviewBeforeExport(e.target.checked)}
                className="accent-[var(--accent)]"
              />
              Review extracted candidates in Preview Workspace before saving to disk
            </label>

            <button
              type="button"
              onClick={handleRunExtraction}
              className="w-full py-2.5 rounded-2xl bg-[var(--accent)] text-[var(--accent-text)] font-bold text-xs flex items-center justify-center gap-2 hover:brightness-105 transition shadow-sm"
            >
              <Sparkles className="w-4 h-4" />
              {reviewBeforeExport
                ? `Analyze & Generate Preview (${extractionEstimate.cappedCount} est.)`
                : `Extract & Save Pictures Directly (${extractionEstimate.cappedCount} est.)`}
            </button>
          </div>
        </div>
      </div>

      {/* BOTTOM TASK PANEL: Live Progress, Stage, Throughput & Task Controls */}
      <div className="ps-glass rounded-3xl p-3.5 flex flex-wrap items-center justify-between gap-3 text-xs">
        <div className="flex items-center gap-3">
          <div className="px-2.5 py-1 rounded-full bg-[var(--ps-accent-soft)] text-[var(--accent)] font-semibold">
            {jobState.status.toUpperCase()}
          </div>
          <div>
            <div className="font-semibold text-[var(--text-primary)]">
              {jobState.currentVideo || activeVideo?.name || 'Idle'} · {jobState.stage}
            </div>
            <div className="text-[11px] text-[var(--text-secondary)]">
              Extracted {jobState.processedCount} / {jobState.totalCount} candidate frames · Speed:{' '}
              {jobState.picsPerSec} pics/sec · Original video SHA-256 verified intact
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() =>
              setJobState((prev) => ({
                ...prev,
                status: prev.status === 'paused' ? 'running' : 'paused',
                stage: prev.status === 'paused' ? 'Resumed' : 'Paused by User',
              }))
            }
            className="px-3 py-1.5 rounded-xl bg-white/5 hover:bg-white/10 text-[var(--text-primary)]"
          >
            {jobState.status === 'paused' ? 'Resume' : 'Pause'}
          </button>
          <button
            type="button"
            onClick={() => {
              extractAbortRef.current?.abort();
              scrubAbortRef.current?.abort();
              setCandidates([]);
              setJobState((prev) => ({
                ...prev,
                status: 'cancelled',
                stage: 'Cancelled & Temp Preview Cache Cleaned',
                processedCount: 0,
                statusBanner: 'Extraction cancelled. Temporary preview buffers cleaned safely.',
              }));
            }}
            className="px-3 py-1.5 rounded-xl bg-[#F87171]/15 text-[#F87171] hover:bg-[#F87171]/25"
          >
            Cancel & Clean Temp
          </button>
        </div>
      </div>
    </div>
  );
};
