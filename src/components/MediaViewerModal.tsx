import React, { useEffect, useRef, useState } from 'react';
import {
  X,
  ChevronLeft,
  ChevronRight,
  Heart,
  Sliders,
  Trash2,
  FolderPlus,
  UserPlus,
  Info,
  ZoomIn,
  ZoomOut,
  RotateCw,
  Play,
  Pause,
  Volume2,
  VolumeX,
  SkipBack,
  SkipForward,
} from 'lucide-react';
import { Album, MediaItem, PersonProfile } from '../types';
import { ThemedSelect } from './ThemedSelect';

interface MediaViewerModalProps {
  item: MediaItem;
  items: MediaItem[];
  albums: Album[];
  people: PersonProfile[];
  slideshowIntervalSec: number;
  zoomStepPercent: number;
  defaultShowInfo: boolean;
  onClose: () => void;
  onNavigate: (item: MediaItem) => void;
  onToggleFav: (path: string) => void;
  onOpenEditor: (item: MediaItem) => void;
  onMoveToTrash: (path: string) => void;
  onAddToAlbum: (albumId: number, path: string) => void;
  onAssignPerson: (personName: string, path: string) => void;
  onOpenVideoToPicture?: (videoPaths: string[], initialTimestampSec?: number) => void;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export const MediaViewerModal: React.FC<MediaViewerModalProps> = ({
  item,
  items,
  albums,
  people,
  slideshowIntervalSec,
  zoomStepPercent,
  defaultShowInfo,
  onClose,
  onNavigate,
  onToggleFav,
  onOpenEditor,
  onMoveToTrash,
  onAddToAlbum,
  onAssignPerson,
  onOpenVideoToPicture,
}) => {
  const [showInfo, setShowInfo] = useState(defaultShowInfo);
  const [zoom, setZoom] = useState(100);
  const [viewerAngle, setViewerAngle] = useState(0);
  const [slideshow, setSlideshow] = useState(false);
  const [selectedAlbumId, setSelectedAlbumId] = useState<string>(albums[0] ? String(albums[0].id) : '');
  const [selectedPerson, setSelectedPerson] = useState<string>(people[0]?.name || '');
  const [notice, setNotice] = useState('');

  const idx = items.findIndex((m) => m.path === item.path);
  const prevItem = idx > 0 ? items[idx - 1] : null;
  const nextItem = idx >= 0 && idx < items.length - 1 ? items[idx + 1] : null;

  useEffect(() => {
    setZoom(100);
    setViewerAngle(0);
    setNotice('');
  }, [item.path]);

  useEffect(() => {
    if (!notice) return;
    const t = window.setTimeout(() => setNotice(''), 2500);
    return () => window.clearTimeout(t);
  }, [notice]);

  useEffect(() => {
    if (albums.length > 0 && !albums.some((a) => String(a.id) === selectedAlbumId)) {
      setSelectedAlbumId(String(albums[0].id));
    }
  }, [albums, selectedAlbumId]);

  useEffect(() => {
    if (people.length > 0 && !people.some((p) => p.name === selectedPerson)) {
      setSelectedPerson(people[0].name);
    }
  }, [people, selectedPerson]);

  useEffect(() => {
    if (!slideshow || items.length < 2) return;
    const timer = setInterval(() => {
      const next = items[(idx + 1) % items.length];
      if (next) onNavigate(next);
    }, Math.max(2, slideshowIntervalSec) * 1000);
    return () => clearInterval(timer);
  }, [slideshow, idx, items, slideshowIntervalSec, onNavigate]);

  const videoRef = useRef<HTMLVideoElement>(null);
  const [videoPlaying, setVideoPlaying] = useState(false);
  const [videoMuted, setVideoMuted] = useState(false);
  const [videoVolume, setVideoVolume] = useState(1);
  const [videoCurrentSec, setVideoCurrentSec] = useState(0);
  const [videoDurationSec, setVideoDurationSec] = useState(0);

  const taggedPeople = people.filter((p) => p.mediaPaths.includes(item.path));
  const videoPlaybackSrc = item.streamSrc || item.src;
  const isPlayableVideo =
    item.kind === 'video' &&
    (Boolean(item.streamSrc) ||
      item.src.startsWith('blob:') ||
      item.src.startsWith('http://') ||
      item.src.startsWith('https://') ||
      /\.(mp4|webm|mov|mkv)(\?|$)/i.test(item.src));

  const toggleVideoPlay = () => {
    const v = videoRef.current;
    if (!v) return;
    if (v.paused) {
      void v.play().catch(() => undefined);
    } else {
      v.pause();
    }
  };

  const seekVideoBy = (deltaSec: number) => {
    const v = videoRef.current;
    if (!v) return;
    const dur = Number.isFinite(v.duration) ? v.duration : videoDurationSec;
    const target = Math.max(0, Math.min(dur || 0, v.currentTime + deltaSec));
    v.currentTime = target;
    setVideoCurrentSec(target);
  };

  useEffect(() => {
    setVideoPlaying(false);
    setVideoCurrentSec(0);
    setVideoDurationSec(0);
  }, [item.path]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLInputElement && e.target.type !== 'range') return;
      if (e.target instanceof HTMLSelectElement) return;
      if (e.key === 'Escape') onClose();
      if (e.key === 'ArrowLeft') {
        if (isPlayableVideo && e.shiftKey) {
          e.preventDefault();
          seekVideoBy(-5);
          return;
        }
        if (prevItem && !(e.target instanceof HTMLInputElement)) onNavigate(prevItem);
      }
      if (e.key === 'ArrowRight') {
        if (isPlayableVideo && e.shiftKey) {
          e.preventDefault();
          seekVideoBy(5);
          return;
        }
        if (nextItem && !(e.target instanceof HTMLInputElement)) onNavigate(nextItem);
      }
      if (isPlayableVideo && videoRef.current) {
        if (e.key === 'm' || e.key === 'M') {
          e.preventDefault();
          videoRef.current.muted = !videoRef.current.muted;
          setVideoMuted(videoRef.current.muted);
          return;
        }
        if (e.key === 'j' || e.key === 'J') {
          e.preventDefault();
          seekVideoBy(-5);
          return;
        }
        if (e.key === 'l' || e.key === 'L') {
          e.preventDefault();
          seekVideoBy(5);
          return;
        }
        if (e.key === 'k' || e.key === 'K') {
          e.preventDefault();
          toggleVideoPlay();
          return;
        }
        if (e.key === 'ArrowUp') {
          e.preventDefault();
          const nv = Math.min(1, Math.round((videoRef.current.volume + 0.1) * 10) / 10);
          videoRef.current.volume = nv;
          videoRef.current.muted = false;
          setVideoVolume(nv);
          setVideoMuted(false);
          return;
        }
        if (e.key === 'ArrowDown') {
          e.preventDefault();
          const nv = Math.max(0, Math.round((videoRef.current.volume - 0.1) * 10) / 10);
          videoRef.current.volume = nv;
          setVideoVolume(nv);
          return;
        }
      }
      if (e.key === '+' || e.key === '=') setZoom((z) => Math.min(300, z + zoomStepPercent));
      if (e.key === '-') setZoom((z) => Math.max(50, z - zoomStepPercent));
      if (e.key === '0') setZoom(100);
      if (e.key === ' ') {
        if (isPlayableVideo && videoRef.current) {
          if (e.target instanceof HTMLButtonElement) return;
          e.preventDefault();
          toggleVideoPlay();
          return;
        }
        e.preventDefault();
        setSlideshow((v) => !v);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose, onNavigate, prevItem, nextItem, zoomStepPercent, isPlayableVideo, videoDurationSec]);

  return (
    <div
      className="fixed inset-0 z-50 flex flex-col"
      style={{ backgroundColor: 'rgba(10, 16, 24, 0.96)' }}
    >
      <div
        className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 border-b"
        style={{ backgroundColor: 'var(--bg-surface)', borderColor: 'var(--border)' }}
      >
        <div className="flex items-center gap-3 min-w-0">
          <span className="font-bold truncate text-[13.5px]">{item.name}</span>
          <span className="text-[12px]" style={{ color: 'var(--text-muted)' }}>
            {idx + 1} / {items.length}
          </span>
          {notice && (
            <span className="text-[12px] font-semibold" style={{ color: 'var(--accent-ink)' }}>
              {notice}
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <button
            className="ps-btn !py-1"
            onClick={() => setZoom((z) => Math.max(50, z - zoomStepPercent))}
            title="Zoom Out (-)"
          >
            <ZoomOut size={14} />
          </button>
          <button
            className="ps-btn !py-1 !px-2 font-mono text-[11.5px]"
            onClick={() => setZoom(100)}
            title="Reset Fit (0)"
          >
            {zoom}%
          </button>
          <button
            className="ps-btn !py-1"
            onClick={() => setZoom((z) => Math.min(300, z + zoomStepPercent))}
            title="Zoom In (+)"
          >
            <ZoomIn size={14} />
          </button>
          {item.kind === 'photo' && (
            <button
              className="ps-btn !py-1"
              onClick={() => setViewerAngle((a) => (a + 90) % 360)}
              title="Rotate Preview 90° CW"
            >
              <RotateCw size={14} />
            </button>
          )}
          <button
            className={slideshow ? 'ps-btn-primary !py-1' : 'ps-btn !py-1'}
            onClick={() => setSlideshow((v) => !v)}
            title="Toggle Slideshow (Space)"
          >
            {slideshow ? <Pause size={13} /> : <Play size={13} />}
            <span>Slideshow</span>
          </button>
          <button className="ps-btn !py-1" onClick={() => onToggleFav(item.path)}>
            <Heart
              size={14}
              fill={item.fav ? 'var(--accent)' : 'none'}
              color={item.fav ? 'var(--accent)' : 'currentColor'}
            />
          </button>
          {item.kind === 'photo' && (
            <button className="ps-btn-primary !py-1" onClick={() => onOpenEditor(item)}>
              <Sliders size={13} /> Edit
            </button>
          )}
          {item.kind === 'video' && onOpenVideoToPicture && (
            <button
              className="ps-btn-primary !py-1"
              onClick={() => {
                onClose();
                onOpenVideoToPicture([item.path]);
              }}
            >
              <Play size={13} /> Video to Picture
            </button>
          )}
          {item.sourceVideoPath && onOpenVideoToPicture && (
            <button
              className="ps-btn !py-1"
              onClick={() => {
                onClose();
                onOpenVideoToPicture([item.sourceVideoPath!], item.sourceTimestampSec);
              }}
              title="Open original video at extracted timestamp"
            >
              <Play size={13} /> Open Video @ {(item.sourceTimestampSec ?? 0).toFixed(2)}s
            </button>
          )}
          <button className="ps-btn !py-1" onClick={() => setShowInfo((v) => !v)}>
            <Info size={14} /> Info
          </button>
          <button
            className="ps-btn-danger !py-1"
            onClick={() => {
              onMoveToTrash(item.path);
              onClose();
            }}
          >
            <Trash2 size={14} />
          </button>
          <button className="ps-btn !p-1.5" onClick={onClose} title="Close (Esc)">
            <X size={16} />
          </button>
        </div>
      </div>

      <div className="flex-1 flex min-h-0">
        <div
          className="relative flex-1 flex items-center justify-center p-6 min-w-0 overflow-auto"
          onWheel={(e) => {
            if (isPlayableVideo) return;
            e.preventDefault();
            setZoom((z) =>
              e.deltaY < 0
                ? Math.min(300, z + Math.round(zoomStepPercent / 2))
                : Math.max(50, z - Math.round(zoomStepPercent / 2))
            );
          }}
        >
          {prevItem && (
            <button
              onClick={() => onNavigate(prevItem)}
              className="absolute left-4 z-10 ps-icon-circle !w-10 !h-10 cursor-pointer border"
              style={{ backgroundColor: 'var(--bg-surface)', borderColor: 'var(--border)', color: 'var(--text-primary)' }}
            >
              <ChevronLeft size={20} />
            </button>
          )}

          {isPlayableVideo ? (
            <div className="flex flex-col items-center gap-3 max-h-full max-w-full w-full">
              <video
                ref={videoRef}
                key={videoPlaybackSrc}
                src={videoPlaybackSrc}
                controls
                playsInline
                preload="metadata"
                onClick={toggleVideoPlay}
                onPlay={() => setVideoPlaying(true)}
                onPause={() => setVideoPlaying(false)}
                onLoadedMetadata={(e) => {
                  const v = e.currentTarget;
                  setVideoDurationSec(Number.isFinite(v.duration) ? v.duration : 0);
                  setVideoMuted(v.muted);
                  setVideoVolume(v.volume);
                }}
                onTimeUpdate={(e) => setVideoCurrentSec(e.currentTarget.currentTime)}
                onVolumeChange={(e) => {
                  setVideoMuted(e.currentTarget.muted);
                  setVideoVolume(e.currentTarget.volume);
                }}
                className="max-h-[72vh] max-w-full rounded-xl shadow-2xl cursor-pointer"
              />
              <div
                className="ps-glass flex flex-wrap items-center gap-2 px-3 py-1.5 rounded-full border text-[12px]"
                style={{ borderColor: 'var(--border)' }}
              >
                <button
                  type="button"
                  className="ps-btn !py-1 !px-2"
                  onClick={toggleVideoPlay}
                  aria-label={videoPlaying ? 'Pause video' : 'Play video'}
                >
                  {videoPlaying ? <Pause size={13} /> : <Play size={13} />}
                  <span>{videoPlaying ? 'Pause' : 'Play'}</span>
                </button>
                <button
                  type="button"
                  className="ps-btn !py-1 !px-2"
                  onClick={() => seekVideoBy(-5)}
                  aria-label="Seek back 5 seconds"
                >
                  <SkipBack size={13} /> -5s
                </button>
                <input
                  type="range"
                  min={0}
                  max={Math.max(1, videoDurationSec)}
                  step={0.1}
                  value={Math.min(videoCurrentSec, Math.max(1, videoDurationSec))}
                  onChange={(e) => {
                    const t = Number(e.target.value);
                    if (videoRef.current) videoRef.current.currentTime = t;
                    setVideoCurrentSec(t);
                  }}
                  aria-label="Video seek timeline"
                  className="w-36 accent-[var(--accent)]"
                />
                <span className="font-mono text-[11px]" style={{ color: 'var(--text-muted)' }}>
                  {videoCurrentSec.toFixed(1)}s / {videoDurationSec.toFixed(1)}s
                </span>
                <button
                  type="button"
                  className="ps-btn !py-1 !px-2"
                  onClick={() => seekVideoBy(5)}
                  aria-label="Seek forward 5 seconds"
                >
                  +5s <SkipForward size={13} />
                </button>
                <button
                  type="button"
                  className="ps-btn !py-1 !px-2"
                  onClick={() => {
                    if (!videoRef.current) return;
                    videoRef.current.muted = !videoRef.current.muted;
                    setVideoMuted(videoRef.current.muted);
                  }}
                  aria-label={videoMuted ? 'Unmute video' : 'Mute video'}
                >
                  {videoMuted ? <VolumeX size={13} /> : <Volume2 size={13} />}
                </button>
                <input
                  type="range"
                  min={0}
                  max={1}
                  step={0.05}
                  value={videoMuted ? 0 : videoVolume}
                  onChange={(e) => {
                    const nv = Number(e.target.value);
                    if (videoRef.current) {
                      videoRef.current.volume = nv;
                      videoRef.current.muted = nv === 0;
                    }
                    setVideoVolume(nv);
                    setVideoMuted(nv === 0);
                  }}
                  aria-label="Video volume"
                  className="w-20 accent-[var(--accent)]"
                />
              </div>
            </div>
          ) : (
            <img
              src={item.streamSrc || item.src}
              alt={item.name}
              style={{ transform: `scale(${zoom / 100}) rotate(${viewerAngle}deg)` }}
              className="max-h-full max-w-full object-contain rounded-xl shadow-2xl transition-transform duration-150"
            />
          )}

          {nextItem && (
            <button
              onClick={() => onNavigate(nextItem)}
              className="absolute right-4 z-10 ps-icon-circle !w-10 !h-10 cursor-pointer border"
              style={{ backgroundColor: 'var(--bg-surface)', borderColor: 'var(--border)', color: 'var(--text-primary)' }}
            >
              <ChevronRight size={20} />
            </button>
          )}
        </div>

        {showInfo && (
          <aside
            className="w-[310px] shrink-0 border-l p-4 overflow-y-auto space-y-4"
            style={{ backgroundColor: 'var(--bg-surface)', borderColor: 'var(--border)' }}
          >
            <h3 className="text-[13.5px] font-bold m-0" style={{ color: 'var(--accent-ink)' }}>
              Media Details &amp; EXIF
            </h3>
            <dl className="space-y-1.5 text-[12px]">
              <div className="flex justify-between gap-2">
                <dt style={{ color: 'var(--text-muted)' }}>Path</dt>
                <dd className="truncate text-right" title={item.path}>{item.path}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt style={{ color: 'var(--text-muted)' }}>Captured</dt>
                <dd>{item.date.replace('T', ' ')}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt style={{ color: 'var(--text-muted)' }}>Dimensions</dt>
                <dd>{item.width} × {item.height}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt style={{ color: 'var(--text-muted)' }}>File Size</dt>
                <dd>{formatBytes(item.size)}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt style={{ color: 'var(--text-muted)' }}>Camera</dt>
                <dd className="text-right">{item.camera || 'Unknown'}</dd>
              </div>
              {item.location && (
                <div className="flex justify-between gap-2">
                  <dt style={{ color: 'var(--text-muted)' }}>Location</dt>
                  <dd className="text-right">{item.location}</dd>
                </div>
              )}
              <div className="flex justify-between gap-2">
                <dt style={{ color: 'var(--text-muted)' }}>SHA-256</dt>
                <dd className="font-mono text-[11px]">{item.hash.slice(0, 12)}…</dd>
              </div>
            </dl>

            <div className="pt-3 border-t space-y-2" style={{ borderColor: 'var(--border)' }}>
              <label className="text-[12px] font-semibold block" style={{ color: 'var(--text-secondary)' }}>
                Add to Album
              </label>
              <div className="flex gap-1.5">
                <ThemedSelect
                  ariaLabel="Select album"
                  size="sm"
                  className="flex-1 min-w-0"
                  value={selectedAlbumId}
                  onChange={(v) => setSelectedAlbumId(v)}
                  options={albums.map((a) => ({ value: String(a.id), label: a.name }))}
                />
                <button
                  className="ps-btn !px-3"
                  disabled={!selectedAlbumId}
                  onClick={() => {
                    onAddToAlbum(Number(selectedAlbumId), item.path);
                    setNotice('Added to album');
                  }}
                >
                  <FolderPlus size={14} />
                </button>
              </div>
            </div>

            <div className="pt-3 border-t space-y-2" style={{ borderColor: 'var(--border)' }}>
              <label className="text-[12px] font-semibold block" style={{ color: 'var(--text-secondary)' }}>
                People (Manual Assignment)
              </label>
              <div className="flex flex-wrap gap-1.5">
                {taggedPeople.length === 0 ? (
                  <span className="text-[11.5px]" style={{ color: 'var(--text-muted)' }}>
                    No people assigned
                  </span>
                ) : (
                  taggedPeople.map((p) => (
                    <span
                      key={p.personId}
                      className="px-2.5 py-0.5 rounded-full text-[11.5px] font-semibold"
                      style={{ backgroundColor: 'var(--bg-elevated)', border: `1px solid ${p.color}` }}
                    >
                      {p.name}
                    </span>
                  ))
                )}
              </div>
              <div className="flex gap-1.5">
                <ThemedSelect
                  ariaLabel="Select person"
                  size="sm"
                  className="flex-1 min-w-0"
                  value={selectedPerson}
                  onChange={(v) => setSelectedPerson(v)}
                  options={people.map((p) => ({ value: p.name, label: p.name }))}
                />
                <button
                  className="ps-btn !px-3"
                  disabled={!selectedPerson}
                  onClick={() => {
                    onAssignPerson(selectedPerson, item.path);
                    setNotice(`Tagged ${selectedPerson}`);
                  }}
                >
                  <UserPlus size={14} />
                </button>
              </div>
            </div>
          </aside>
        )}
      </div>
    </div>
  );
};
