import React, { useEffect, useRef, useState } from 'react';
import {
  RotateCcw,
  RotateCw,
  FlipHorizontal,
  FlipVertical,
  Sparkles,
  Save,
  Download,
  RefreshCcw,
  Undo2,
  Redo2,
  Brush,
  Type,
  Film,
  Image as ImageIcon,
  VolumeX,
  Volume2,
  Scissors,
  XCircle,
} from 'lucide-react';
import { MediaItem } from '../types';
import { PhotoStudioApiClient } from '../api/photostudioClient';
import { ThemedSelect } from './ThemedSelect';

interface QuickEditorViewProps {
  photos: MediaItem[];
  videos: MediaItem[];
  initialPath: string | null;
  runtimeMode: 'preview' | 'native';
  controllerUrl?: string;
  credentials?: { deviceId?: string; authToken?: string };
  onSaveCopy: (sourcePath: string, dataUrl: string) => Promise<{ ok: boolean; outputPath?: string; error?: string }> | void;
  onOpenVideoToPicture?: (videoPaths: string[], initialTimestampSec?: number) => void;
  onStatus: (msg: string) => void;
}

type CropRatio = 'original' | '1:1' | '4:3' | '16:9';
type FilterPreset = 'none' | 'midnight' | 'warm_film' | 'mono' | 'vivid';
type ResizeScale = 100 | 75 | 50 | 25;

interface PhotoEditState {
  exposure: number;
  brightness: number;
  contrast: number;
  saturate: number;
  filter: FilterPreset;
  angle: number;
  flipH: boolean;
  flipV: boolean;
  cropRatio: CropRatio;
  resizePercent: ResizeScale;
  overlayText: string;
}

const DEFAULT_EDIT: PhotoEditState = {
  exposure: 100,
  brightness: 100,
  contrast: 100,
  saturate: 100,
  filter: 'none',
  angle: 0,
  flipH: false,
  flipV: false,
  cropRatio: 'original',
  resizePercent: 100,
  overlayText: '',
};

export const QuickEditorView: React.FC<QuickEditorViewProps> = ({
  photos,
  videos,
  initialPath,
  runtimeMode,
  controllerUrl,
  credentials,
  onSaveCopy,
  onOpenVideoToPicture,
  onStatus,
}) => {
  const [tab, setTab] = useState<'photo' | 'video'>('photo');
  const [selectedPath, setSelectedPath] = useState<string>(initialPath || photos[0]?.path || '');
  const [edit, setEdit] = useState<PhotoEditState>(DEFAULT_EDIT);
  const [undoStack, setUndoStack] = useState<PhotoEditState[]>([]);
  const [redoStack, setRedoStack] = useState<PhotoEditState[]>([]);
  const [brushMode, setBrushMode] = useState(false);
  const [brushColor, setBrushColor] = useState('#C5F568');
  const [strokes, setStrokes] = useState<Array<{ color: string; points: Array<{ x: number; y: number }> }>>([]);
  const drawingRef = useRef(false);

  // Video editor state
  const [selectedVideoPath, setSelectedVideoPath] = useState<string>(videos[0]?.path || '');
  const [trimStart, setTrimStart] = useState(0);
  const [trimEnd, setTrimEnd] = useState(30);
  const [videoMuted, setVideoMuted] = useState(false);
  const [videoRes, setVideoRes] = useState<'source' | '2160p' | '1080p' | '720p'>('1080p');
  const [videoProgress, setVideoProgress] = useState<number | null>(null);
  const videoTimerRef = useRef<number | null>(null);
  const videoAbortRef = useRef<AbortController | null>(null);

  const canvasRef = useRef<HTMLCanvasElement>(null);
  const loadedImageRef = useRef<{ path: string; el: HTMLImageElement } | null>(null);
  const [loadedImageVersion, setLoadedImageVersion] = useState(0);
  const [imageLoaded, setImageLoaded] = useState(false);
  const [imageError, setImageError] = useState<string | null>(null);
  const currentPhoto = photos.find((p) => p.path === selectedPath) || photos[0] || null;
  const currentVideo = videos.find((v) => v.path === selectedVideoPath) || videos[0] || null;

  useEffect(() => {
    if (initialPath) {
      setSelectedPath(initialPath);
      setTab('photo');
    }
  }, [initialPath]);

  useEffect(() => {
    if (photos.length > 0 && !photos.some((p) => p.path === selectedPath)) {
      setSelectedPath(photos[0].path);
    }
  }, [photos, selectedPath]);

  useEffect(() => {
    const dur = Math.max(10, Math.round(currentVideo?.duration || 30));
    setTrimStart(0);
    setTrimEnd(dur);
  }, [currentVideo?.path, currentVideo?.duration]);

  useEffect(() => {
    return () => {
      if (videoTimerRef.current !== null) {
        clearInterval(videoTimerRef.current);
        videoTimerRef.current = null;
      }
    };
  }, []);

  const commitEdit = (patch: Partial<PhotoEditState>) => {
    setUndoStack((u) => [...u.slice(-19), edit]);
    setRedoStack([]);
    setEdit((prev) => ({ ...prev, ...patch }));
  };

  const handleUndo = () => {
    if (undoStack.length === 0) return;
    const prev = undoStack[undoStack.length - 1];
    setUndoStack((u) => u.slice(0, -1));
    setRedoStack((r) => [...r, edit]);
    setEdit(prev);
  };

  const handleRedo = () => {
    if (redoStack.length === 0) return;
    const next = redoStack[redoStack.length - 1];
    setRedoStack((r) => r.slice(0, -1));
    setUndoStack((u) => [...u, edit]);
    setEdit(next);
  };

  const applyPixelAdjustments = (
    ctx: CanvasRenderingContext2D,
    width: number,
    height: number,
    effectiveBrightnessPct: number,
    contrastPct: number,
    saturatePct: number,
    filter: FilterPreset,
  ) => {
    const isIdentity =
      effectiveBrightnessPct === 100 &&
      contrastPct === 100 &&
      saturatePct === 100 &&
      filter === 'none';
    if (isIdentity) return;

    const imgData = ctx.getImageData(0, 0, width, height);
    const d = imgData.data;

    let bMul = effectiveBrightnessPct / 100;
    let cMul = contrastPct / 100;
    let sMul = saturatePct / 100;
    let sepiaAmt = 0;
    let hueRad = 0;

    if (filter === 'midnight') {
      cMul *= 1.12;
      sMul *= 0.85;
      hueRad = (190 * Math.PI) / 180;
    } else if (filter === 'warm_film') {
      sepiaAmt = 0.24;
      cMul *= 1.06;
      sMul *= 1.12;
    } else if (filter === 'mono') {
      sMul = 0;
      cMul *= 1.16;
    } else if (filter === 'vivid') {
      sMul *= 1.38;
      cMul *= 1.08;
    }

    const cosH = Math.cos(hueRad);
    const sinH = Math.sin(hueRad);
    const hasHue = hueRad !== 0;

    const clamp = (v: number) => (v < 0 ? 0 : v > 255 ? 255 : v);

    for (let i = 0; i < d.length; i += 4) {
      let r = d[i] * bMul;
      let g = d[i + 1] * bMul;
      let b = d[i + 2] * bMul;

      // Contrast around mid-gray (128)
      r = (r - 128) * cMul + 128;
      g = (g - 128) * cMul + 128;
      b = (b - 128) * cMul + 128;

      // Saturation (Rec. 709 luma weights)
      if (sMul !== 1) {
        const lum = 0.2126 * r + 0.7152 * g + 0.0722 * b;
        r = lum + (r - lum) * sMul;
        g = lum + (g - lum) * sMul;
        b = lum + (b - lum) * sMul;
      }

      // Sepia blend (warm_film)
      if (sepiaAmt > 0) {
        const sr = r * 0.393 + g * 0.769 + b * 0.189;
        const sg = r * 0.349 + g * 0.686 + b * 0.168;
        const sb = r * 0.272 + g * 0.534 + b * 0.131;
        r = r * (1 - sepiaAmt) + sr * sepiaAmt;
        g = g * (1 - sepiaAmt) + sg * sepiaAmt;
        b = b * (1 - sepiaAmt) + sb * sepiaAmt;
      }

      // Hue rotation (midnight)
      if (hasHue) {
        const nr = r * (0.213 + cosH * 0.787 - sinH * 0.213) + g * (0.715 - cosH * 0.715 - sinH * 0.715) + b * (0.072 - cosH * 0.072 + sinH * 0.928);
        const ng = r * (0.213 - cosH * 0.213 + sinH * 0.143) + g * (0.715 + cosH * 0.285 + sinH * 0.140) + b * (0.072 - cosH * 0.072 - sinH * 0.283);
        const nb = r * (0.213 - cosH * 0.213 - sinH * 0.787) + g * (0.715 - cosH * 0.715 + sinH * 0.715) + b * (0.072 + cosH * 0.928 + sinH * 0.072);
        r = nr;
        g = ng;
        b = nb;
      }

      d[i] = clamp(r);
      d[i + 1] = clamp(g);
      d[i + 2] = clamp(b);
    }

    ctx.putImageData(imgData, 0, 0);
  };

  // Fetch & decode the source image only when the selected photo changes.
  useEffect(() => {
    if (tab !== 'photo' || !currentPhoto) return;
    let cancelled = false;
    let objectUrl: string | null = null;
    loadedImageRef.current = null;
    setImageLoaded(false);
    setImageError(null);

    const loadPhoto = async () => {
      const candidateSrc = currentPhoto.streamSrc || currentPhoto.src;
      const loadViaElement = (srcUrl: string, withCors: boolean) =>
        new Promise<HTMLImageElement>((resolve, reject) => {
          const el = new Image();
          if (withCors) el.crossOrigin = 'anonymous';
          el.onload = () => resolve(el);
          el.onerror = () => reject(new Error('Image load failed'));
          el.src = srcUrl;
        });

      try {
        let el: HTMLImageElement;
        if (/^https?:\/\//i.test(candidateSrc)) {
          const headers: Record<string, string> = {};
          if (credentials?.deviceId && credentials?.authToken) {
            headers['X-PhotoStudio-Mobile-Device'] = credentials.deviceId;
            headers['X-PhotoStudio-Mobile-Token'] = credentials.authToken;
          }
          const resp = await fetch(candidateSrc, { credentials: 'include', headers });
          if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
          const blob = await resp.blob();
          objectUrl = URL.createObjectURL(blob);
          el = await loadViaElement(objectUrl, false);
        } else {
          el = await loadViaElement(candidateSrc, true);
        }
        if (!cancelled) {
          loadedImageRef.current = { path: currentPhoto.path, el };
          setLoadedImageVersion((v) => v + 1);
        }
      } catch (err) {
        if (!cancelled) {
          setImageLoaded(false);
          setImageError(err instanceof Error ? err.message : 'Unable to load source photo');
        }
      }
    };

    loadPhoto();
    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [tab, currentPhoto?.path, currentPhoto?.streamSrc, currentPhoto?.src, credentials?.deviceId, credentials?.authToken]);

  // Redraw canvas instantaneously using pixel-level ImageData adjustments (WebKitGTK 4.1 ignores ctx.filter).
  useEffect(() => {
    if (tab !== 'photo' || !currentPhoto || !canvasRef.current) return;
    const cached = loadedImageRef.current;
    if (!cached || cached.path !== currentPhoto.path) return;
    const img = cached.el;
    const canvas = canvasRef.current;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const sw = img.naturalWidth;
    const sh = img.naturalHeight;
    if (!sw || !sh) {
      setImageError('Source image has zero dimensions');
      return;
    }
    let sx = 0;
    let sy = 0;
    let cw = sw;
    let ch = sh;
    if (edit.cropRatio !== 'original') {
      const target = edit.cropRatio === '1:1' ? 1 : edit.cropRatio === '4:3' ? 4 / 3 : 16 / 9;
      const current = sw / sh;
      if (current > target) {
        cw = Math.round(sh * target);
        sx = Math.round((sw - cw) / 2);
      } else {
        ch = Math.round(sw / target);
        sy = Math.round((sh - ch) / 2);
      }
    }

    const rotated = Math.abs(edit.angle % 180) === 90;
    const outW = rotated ? ch : cw;
    const outH = rotated ? cw : ch;
    const maxDim = 960;
    const baseScale = Math.min(1, maxDim / Math.max(outW, outH));
    const scale = baseScale * (edit.resizePercent / 100);

    canvas.width = Math.max(1, Math.round(outW * scale));
    canvas.height = Math.max(1, Math.round(outH * scale));

    const effectiveBrightness = Math.round((edit.brightness * edit.exposure) / 100);

    ctx.save();
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.translate(canvas.width / 2, canvas.height / 2);
    ctx.rotate((edit.angle * Math.PI) / 180);
    ctx.scale(edit.flipH ? -1 : 1, edit.flipV ? -1 : 1);

    const drawW = Math.round(cw * scale);
    const drawH = Math.round(ch * scale);
    ctx.drawImage(img, sx, sy, cw, ch, -drawW / 2, -drawH / 2, drawW, drawH);
    ctx.restore();

    applyPixelAdjustments(
      ctx,
      canvas.width,
      canvas.height,
      effectiveBrightness,
      edit.contrast,
      edit.saturate,
      edit.filter,
    );

    // Draw brush annotations
    for (const stroke of strokes) {
      if (stroke.points.length < 2) continue;
      ctx.save();
      ctx.strokeStyle = stroke.color;
      ctx.lineWidth = 4;
      ctx.lineCap = 'round';
      ctx.lineJoin = 'round';
      ctx.beginPath();
      stroke.points.forEach((pt, idx) => {
        const px = pt.x * canvas.width;
        const py = pt.y * canvas.height;
        if (idx === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      });
      ctx.stroke();
      ctx.restore();
    }

    // Draw text overlay
    if (edit.overlayText.trim()) {
      ctx.save();
      ctx.font = '700 28px "Plus Jakarta Sans", Inter, sans-serif';
      ctx.fillStyle = '#E8EDF3';
      ctx.strokeStyle = 'rgba(16, 25, 35, 0.85)';
      ctx.lineWidth = 5;
      ctx.textAlign = 'center';
      ctx.strokeText(edit.overlayText.trim(), canvas.width / 2, canvas.height - 34);
      ctx.fillText(edit.overlayText.trim(), canvas.width / 2, canvas.height - 34);
      ctx.restore();
    }
    setImageLoaded(true);
  }, [tab, currentPhoto?.path, loadedImageVersion, edit, strokes]);

  const toCanvasNorm = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    return {
      x: (e.clientX - rect.left) / Math.max(1, rect.width),
      y: (e.clientY - rect.top) / Math.max(1, rect.height),
    };
  };

  const startVideoExport = async () => {
    if (videoProgress !== null || !currentVideo) return;
    if (runtimeMode === 'native' && controllerUrl) {
      setVideoProgress(15);
      const ac = new AbortController();
      videoAbortRef.current = ac;
      try {
        const client = new PhotoStudioApiClient({
          baseUrl: controllerUrl,
          deviceId: credentials?.deviceId,
          authToken: credentials?.authToken,
        });
        const res = await client.trimVideo(
          {
            video_path: currentVideo.path,
            start_sec: trimStart,
            end_sec: Math.max(trimStart + 0.25, trimEnd),
            mute: videoMuted,
            resolution: videoRes,
          },
          ac.signal
        );
        setVideoProgress(100);
        onStatus(`FFmpeg native trim completed: ${res.output_rel_path} (${videoRes}${videoMuted ? ', muted' : ''}, original preserved)`);
      } catch (err) {
        if (ac.signal.aborted) {
          onStatus('Cancelled native FFmpeg video export');
        } else {
          const msg = err instanceof Error ? err.message : 'Native FFmpeg trim failed';
          onStatus(`Native FFmpeg trim error: ${msg}`);
        }
      } finally {
        videoAbortRef.current = null;
        window.setTimeout(() => setVideoProgress(null), 500);
      }
      return;
    }

    setVideoProgress(5);
    videoTimerRef.current = window.setInterval(() => {
      setVideoProgress((prev) => {
        if (prev === null) return null;
        if (prev >= 100) {
          if (videoTimerRef.current) clearInterval(videoTimerRef.current);
          onStatus(
            'Preview Mode: Simulated FFmpeg trim/export completed (native FFmpeg runs on Ubuntu/Windows)'
          );
          return null;
        }
        return Math.min(100, prev + 15);
      });
    }, 320);
  };

  const cancelVideoExport = () => {
    if (videoTimerRef.current) clearInterval(videoTimerRef.current);
    videoAbortRef.current?.abort();
    videoAbortRef.current = null;
    setVideoProgress(null);
    onStatus('Cancelled video export job');
  };

  return (
    <div className="flex flex-col h-full min-h-0 p-3 gap-3">
      {/* Mode switcher */}
      <div className="ps-glass rounded-2xl px-4 py-2 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1.5">
          <button
            className={tab === 'photo' ? 'ps-btn-primary !py-1.5' : 'ps-btn !py-1.5'}
            onClick={() => setTab('photo')}
          >
            <ImageIcon size={14} /> Photo Editor
          </button>
          <button
            className={tab === 'video' ? 'ps-btn-primary !py-1.5' : 'ps-btn !py-1.5'}
            onClick={() => setTab('video')}
          >
            <Film size={14} /> Video Editor (FFmpeg)
          </button>
        </div>

        {tab === 'photo' && currentPhoto && (
          <div className="flex flex-wrap items-center gap-2">
            <ThemedSelect
              ariaLabel="Select photo to edit"
              size="sm"
              className="w-60"
              value={currentPhoto.path}
              onChange={(val) => {
                setSelectedPath(val);
                setEdit(DEFAULT_EDIT);
                setStrokes([]);
              }}
              options={(photos.some((p) => p.path === currentPhoto.path)
                ? photos.slice(0, 120)
                : [currentPhoto, ...photos.slice(0, 119)]
              ).map((p) => ({ value: p.path, label: p.name }))}
            />
            <button className="ps-btn !py-1.5" disabled={undoStack.length === 0} onClick={handleUndo} title="Undo">
              <Undo2 size={14} />
            </button>
            <button className="ps-btn !py-1.5" disabled={redoStack.length === 0} onClick={handleRedo} title="Redo">
              <Redo2 size={14} />
            </button>
            <button
              className="ps-btn !py-1.5"
              disabled={!imageLoaded}
              onClick={() => {
                if (!canvasRef.current || !imageLoaded) return;
                const link = document.createElement('a');
                link.download = `${currentPhoto.name.replace(/\.[^.]+$/, '')}_edited.png`;
                link.href = canvasRef.current.toDataURL('image/png');
                link.click();
              }}
            >
              <Download size={14} /> Export
            </button>
            <button
              className="ps-btn-primary !py-1.5"
              disabled={!imageLoaded}
              onClick={async () => {
                if (!canvasRef.current || !imageLoaded) {
                  onStatus(imageError ? `Cannot save copy: ${imageError}` : 'Photo is still loading');
                  return;
                }
                const res = await onSaveCopy(currentPhoto.path, canvasRef.current.toDataURL('image/png'));
                if (res && !res.ok) {
                  onStatus(`Failed to save copy: ${res.error || 'Unknown error'}`);
                } else if (res?.outputPath) {
                  onStatus(`Saved non-destructive edited copy: ${res.outputPath} (original preserved)`);
                } else {
                  onStatus(`Saved non-destructive edited copy of ${currentPhoto.name} (original preserved)`);
                }
              }}
            >
              <Save size={14} /> Save Copy
            </button>
          </div>
        )}
      </div>

      {tab === 'photo' ? (
        <div className="flex-1 flex flex-col lg:flex-row gap-3 min-h-0">
          <div className="ps-card flex-1 flex items-center justify-center p-5 overflow-auto bg-[var(--bg-input)]">
            {currentPhoto ? (
              <canvas
                ref={canvasRef}
                onMouseDown={(e) => {
                  if (!brushMode) return;
                  drawingRef.current = true;
                  const pt = toCanvasNorm(e);
                  setStrokes((prev) => [...prev, { color: brushColor, points: [pt] }]);
                }}
                onMouseMove={(e) => {
                  if (!brushMode || !drawingRef.current) return;
                  const pt = toCanvasNorm(e);
                  setStrokes((prev) => {
                    if (prev.length === 0) return prev;
                    const last = prev[prev.length - 1];
                    return [...prev.slice(0, -1), { ...last, points: [...last.points, pt] }];
                  });
                }}
                onMouseUp={() => {
                  drawingRef.current = false;
                }}
                onMouseLeave={() => {
                  drawingRef.current = false;
                }}
                className={`max-w-full max-h-full rounded-xl shadow-2xl border ${brushMode ? 'cursor-crosshair' : ''}`}
                style={{ borderColor: 'var(--border)' }}
              />
            ) : (
              <span style={{ color: 'var(--text-muted)' }}>No photos available.</span>
            )}
          </div>

          <aside className="ps-card w-full lg:w-80 shrink-0 p-4 overflow-y-auto space-y-4">
            <div className="flex items-center justify-between">
              <span className="font-bold text-[13.5px]" style={{ color: 'var(--accent-ink)' }}>Photo Adjustments</span>
              <button
                className="ps-btn !py-1 !text-[11px]"
                onClick={() => {
                  commitEdit(DEFAULT_EDIT);
                  setStrokes([]);
                }}
              >
                <RefreshCcw size={12} /> Reset
              </button>
            </div>

            <button
              className="ps-btn-primary w-full"
              onClick={() => commitEdit({ exposure: 104, brightness: 104, contrast: 112, saturate: 115 })}
            >
              <Sparkles size={14} /> Smart Auto-Enhance
            </button>

            <div className="space-y-2.5">
              {(
                [
                  ['Exposure', 'exposure', 50, 160],
                  ['Brightness', 'brightness', 40, 180],
                  ['Contrast', 'contrast', 40, 180],
                  ['Saturation', 'saturate', 0, 200],
                ] as const
              ).map(([label, key, min, max]) => (
                <div key={key} className="space-y-1">
                  <div className="flex justify-between text-[12px]">
                    <span style={{ color: 'var(--text-secondary)' }}>{label}</span>
                    <span className="font-mono" style={{ color: 'var(--accent-ink)' }}>{edit[key]}%</span>
                  </div>
                  <input
                    type="range"
                    min={min}
                    max={max}
                    value={edit[key]}
                    onChange={(e) => commitEdit({ [key]: Number(e.target.value) })}
                    className="w-full accent-[var(--accent)]"
                  />
                </div>
              ))}
            </div>

            <div className="pt-2 border-t space-y-2" style={{ borderColor: 'var(--border)' }}>
              <div className="text-[12px] font-semibold" style={{ color: 'var(--text-secondary)' }}>Filters</div>
              <div className="flex flex-wrap gap-1.5">
                {(['none', 'midnight', 'warm_film', 'mono', 'vivid'] as FilterPreset[]).map((f) => (
                  <button
                    key={f}
                    onClick={() => commitEdit({ filter: f })}
                    className={edit.filter === f ? 'ps-btn-primary !py-1 !px-2.5 !text-[11.5px]' : 'ps-btn !py-1 !px-2.5 !text-[11.5px]'}
                  >
                    {f.replace('_', ' ')}
                  </button>
                ))}
              </div>
            </div>

            <div className="pt-2 border-t space-y-2" style={{ borderColor: 'var(--border)' }}>
              <div className="text-[12px] font-semibold" style={{ color: 'var(--text-secondary)' }}>Crop &amp; Transform</div>
              <div className="grid grid-cols-4 gap-1.5">
                {(['original', '1:1', '4:3', '16:9'] as CropRatio[]).map((r) => (
                  <button
                    key={r}
                    onClick={() => commitEdit({ cropRatio: r })}
                    className={edit.cropRatio === r ? 'ps-btn-primary !py-1 !px-1 !text-[11px]' : 'ps-btn !py-1 !px-1 !text-[11px]'}
                  >
                    {r === 'original' ? 'Orig' : r}
                  </button>
                ))}
              </div>
              <div className="grid grid-cols-2 gap-1.5">
                <button className="ps-btn !py-1" onClick={() => commitEdit({ angle: (edit.angle - 90 + 360) % 360 })}>
                  <RotateCcw size={13} /> -90°
                </button>
                <button className="ps-btn !py-1" onClick={() => commitEdit({ angle: (edit.angle + 90) % 360 })}>
                  <RotateCw size={13} /> +90°
                </button>
                <button className="ps-btn !py-1" onClick={() => commitEdit({ flipH: !edit.flipH })}>
                  <FlipHorizontal size={13} /> Flip H
                </button>
                <button className="ps-btn !py-1" onClick={() => commitEdit({ flipV: !edit.flipV })}>
                  <FlipVertical size={13} /> Flip V
                </button>
              </div>
              <div className="space-y-1 pt-1">
                <div className="text-[11.5px]" style={{ color: 'var(--text-secondary)' }}>Resize Scale</div>
                <div className="grid grid-cols-4 gap-1.5">
                  {([100, 75, 50, 25] as ResizeScale[]).map((pct) => (
                    <button
                      key={pct}
                      onClick={() => commitEdit({ resizePercent: pct })}
                      className={edit.resizePercent === pct ? 'ps-btn-primary !py-1 !px-1 !text-[11px]' : 'ps-btn !py-1 !px-1 !text-[11px]'}
                    >
                      {pct}%
                    </button>
                  ))}
                </div>
              </div>
            </div>

            <div className="pt-2 border-t space-y-2" style={{ borderColor: 'var(--border)' }}>
              <div className="flex items-center justify-between">
                <span className="text-[12px] font-semibold flex items-center gap-1.5" style={{ color: 'var(--text-secondary)' }}>
                  <Brush size={13} /> Brush &amp; Text Overlay
                </span>
                <button
                  className={brushMode ? 'ps-btn-primary !py-0.5 !px-2.5 !text-[11px]' : 'ps-btn !py-0.5 !px-2.5 !text-[11px]'}
                  onClick={() => setBrushMode((b) => !b)}
                >
                  {brushMode ? 'Drawing On' : 'Brush Off'}
                </button>
              </div>
              <div className="flex items-center gap-1.5">
                {['#C5F568', '#4FD1F9', '#F87171', '#FFFFFF'].map((c) => (
                  <button
                    key={c}
                    onClick={() => setBrushColor(c)}
                    className="w-6 h-6 rounded-full cursor-pointer border"
                    style={{
                      backgroundColor: c,
                      borderColor: brushColor === c ? '#FFFFFF' : 'transparent',
                      transform: brushColor === c ? 'scale(1.15)' : undefined,
                    }}
                  />
                ))}
                {strokes.length > 0 && (
                  <button className="ps-btn !py-0.5 !px-2 !text-[11px] ml-auto" onClick={() => setStrokes([])}>
                    Clear Brush
                  </button>
                )}
              </div>
              <div className="flex items-center gap-1.5">
                <Type size={14} style={{ color: 'var(--text-muted)' }} />
                <input
                  className="ps-input flex-1 !py-1.5 text-[12px]"
                  placeholder="Optional text caption…"
                  value={edit.overlayText}
                  onChange={(e) => commitEdit({ overlayText: e.target.value })}
                />
              </div>
            </div>
          </aside>
        </div>
      ) : (
        <div className="flex-1 grid grid-cols-1 lg:grid-cols-3 gap-3 min-h-0">
          <div className="ps-card lg:col-span-2 p-5 flex flex-col items-center justify-center gap-4 bg-[var(--bg-input)]">
            {currentVideo ? (
              <>
                <img src={currentVideo.src} alt={currentVideo.name} className="max-h-80 rounded-xl border" style={{ borderColor: 'var(--border)' }} />
                <div className="text-[13px] font-semibold">
                  {currentVideo.name} · Duration: {currentVideo.duration || 30}s · Trim: {trimStart}s → {trimEnd}s
                </div>
              </>
            ) : (
              <span style={{ color: 'var(--text-muted)' }}>No videos in library.</span>
            )}
          </div>

          <aside className="ps-card p-4 space-y-4 overflow-y-auto">
            <div className="font-bold text-[14px]" style={{ color: 'var(--accent-ink)' }}>
              Video Editor (FFmpeg Pipeline)
            </div>
            {runtimeMode === 'preview' && (
              <div className="p-2.5 rounded-xl text-[11.5px] border" style={{ borderColor: 'var(--warning)', color: 'var(--warning)' }}>
                Preview Mode: Trim &amp; export progress are simulated. Real FFmpeg transcoding runs on Ubuntu/Windows native backend.
              </div>
            )}

            <label className="space-y-1 block">
              <span className="text-[12px] font-semibold">Select Video</span>
              <ThemedSelect
                ariaLabel="Select video to trim"
                size="sm"
                className="w-full"
                value={selectedVideoPath}
                onChange={(val) => setSelectedVideoPath(val)}
                options={(currentVideo && !videos.slice(0, 120).some((v) => v.path === currentVideo.path)
                  ? [currentVideo, ...videos.slice(0, 119)]
                  : videos.slice(0, 120)
                ).map((v) => ({ value: v.path, label: v.name }))}
              />
            </label>

            <div className="space-y-2">
              <label className="block text-[12px]">
                <Scissors size={12} className="inline mr-1" /> Trim Start: {trimStart}s
                <input
                  type="range"
                  min={0}
                  max={Math.max(1, trimEnd - 1)}
                  value={trimStart}
                  onChange={(e) => setTrimStart(Number(e.target.value))}
                  className="w-full accent-[var(--accent)]"
                />
              </label>
              <label className="block text-[12px]">
                Trim End: {trimEnd}s
                <input
                  type="range"
                  min={trimStart + 1}
                  max={Math.max(10, Math.round(currentVideo?.duration || 45))}
                  value={trimEnd}
                  onChange={(e) => setTrimEnd(Number(e.target.value))}
                  className="w-full accent-[var(--accent)]"
                />
              </label>
            </div>

            <button className="ps-btn w-full" onClick={() => setVideoMuted((m) => !m)}>
              {videoMuted ? <VolumeX size={14} /> : <Volume2 size={14} />}
              <span>{videoMuted ? 'Audio Muted' : 'Audio Enabled'}</span>
            </button>

            <label className="space-y-1 block">
              <span className="text-[12px] font-semibold">Export Resolution</span>
              <ThemedSelect
                ariaLabel="Video export resolution"
                size="sm"
                className="w-full"
                value={videoRes}
                onChange={(val) => setVideoRes(val as 'source' | '2160p' | '1080p' | '720p')}
                options={[
                  { value: 'source', label: 'Original Resolution' },
                  { value: '2160p', label: '4K (2160p)' },
                  { value: '1080p', label: 'Full HD (1080p)' },
                  { value: '720p', label: 'HD (720p)' },
                ]}
              />
            </label>

            {videoProgress !== null ? (
              <div className="space-y-2">
                <div className="flex justify-between text-[12px]">
                  <span>Exporting copy…</span>
                  <span className="font-mono" style={{ color: 'var(--accent-ink)' }}>{videoProgress}%</span>
                </div>
                <div className="h-2 rounded-full overflow-hidden" style={{ backgroundColor: 'var(--bg-input)' }}>
                  <div className="h-full" style={{ width: `${videoProgress}%`, backgroundColor: 'var(--accent)' }} />
                </div>
                <button className="ps-btn-danger w-full" onClick={cancelVideoExport}>
                  <XCircle size={14} /> Cancel Export
                </button>
              </div>
            ) : (
              <div className="space-y-2">
                <button className="ps-btn-primary w-full" onClick={startVideoExport} disabled={!currentVideo}>
                  <Download size={14} /> Export Trimmed Copy
                </button>
                {onOpenVideoToPicture && currentVideo && (
                  <button
                    className="ps-btn w-full"
                    onClick={() => onOpenVideoToPicture([currentVideo.path], trimStart)}
                  >
                    <Film size={14} /> Open in Video to Picture Extractor
                  </button>
                )}
              </div>
            )}
          </aside>
        </div>
      )}
    </div>
  );
};
