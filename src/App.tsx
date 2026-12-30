import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Brain,
  CheckCircle2,
  Clapperboard,
  Clock3,
  Download,
  Film,
  FolderOpen,
  Image as ImageIcon,
  LoaderCircle,
  Music,
  PanelLeftClose,
  Pause,
  Play,
  Plus,
  Redo2,
  Save,
  Scissors,
  Search,
  Settings,
  SlidersHorizontal,
  Sparkles,
  Trash2,
  Type,
  Undo2,
  Upload,
  WandSparkles,
  X,
  Zap,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import { FFmpeg } from '@ffmpeg/ffmpeg';
import { fetchFile, toBlobURL } from '@ffmpeg/util';
import CreativeDirectorPanel from './components/CreativeDirectorPanel';
import IntelligencePanel from './components/IntelligencePanel';
import type { ActiveBlueprint, Asset, BlueprintMarker, Clip } from './components/types';
import { intelligenceApi } from './lib/intelligenceApi';

type Project = { name: string; ratio: string; assets: Asset[]; clips: Clip[] };
const fmt = (n: number) => `${Math.floor(Math.max(0, n) / 60)}:${String(Math.floor(Math.max(0, n) % 60)).padStart(2, '0')}`;
const uid = () => crypto.randomUUID();
const initialProject: Project = { name: 'Untitled campaign', ratio: '16:9', assets: [], clips: [] };
const DB_NAME = 'creator-forge-media-v1';

function openMediaDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, 1);
    req.onupgradeneeded = () => {
      if (!req.result.objectStoreNames.contains('media')) req.result.createObjectStore('media', { keyPath: 'id' });
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

async function persistMedia(a: Asset) {
  const db = await openMediaDb();
  await new Promise<void>((resolve, reject) => {
    const tx = db.transaction('media', 'readwrite');
    tx.objectStore('media').put({ id: a.id, name: a.name, kind: a.kind, duration: a.duration, size: a.size, file: a.file });
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
  db.close();
}

async function restoreMedia(): Promise<Asset[]> {
  const db = await openMediaDb();
  const rows = await new Promise<any[]>((resolve, reject) => {
    const req = db.transaction('media', 'readonly').objectStore('media').getAll();
    req.onsuccess = () => resolve(req.result || []);
    req.onerror = () => reject(req.error);
  });
  db.close();
  return rows.map((r) => ({ ...r, url: URL.createObjectURL(r.file) }));
}

const VALID_TABS = new Set(['Studio', 'Intelligence', 'AI Lab', 'Clip Studio', 'Pipeline', 'Projects', 'Settings', 'Media', 'Audio', 'Graphics']);

function readInitialTab(): string {
  try {
    const t = new URLSearchParams(window.location.search).get('tab');
    if (t && VALID_TABS.has(t)) return t;
  } catch {
    // ignore URL read errors
  }
  return 'Studio';
}

export default function App() {
  const [assets, setAssets] = useState<Asset[]>([]);
  const [clips, setClips] = useState<Clip[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [playing, setPlaying] = useState(false);
  const [tab, setTab] = useState(readInitialTab);
  const [project, setProject] = useState('Untitled campaign');
  const [ratio, setRatio] = useState('16:9');
  const [zoom, setZoom] = useState(1);
  const [search, setSearch] = useState('');
  const [toast, setToast] = useState('');
  const [playhead, setPlayhead] = useState(0);
  const [exporting, setExporting] = useState(false);
  const [exportProgress, setExportProgress] = useState(0);
  const [engineReady, setEngineReady] = useState(false);
  const [engineLoading, setEngineLoading] = useState(false);
  const [resolution, setResolution] = useState('1080p');
  const [fps, setFps] = useState('30');
  const [storageReady, setStorageReady] = useState(false);
  const [activeBlueprint, setActiveBlueprint] = useState<ActiveBlueprint | null>(null);
  const [renderMode, setRenderMode] = useState<'native' | 'wasm'>('native');
  const [enableDropFlash, setEnableDropFlash] = useState(true);
  const [autoCutting, setAutoCutting] = useState(false);
  const [undoStack, setUndoStack] = useState<Clip[][]>([]);
  const [redoStack, setRedoStack] = useState<Clip[][]>([]);
  const [inspectorTab, setInspectorTab] = useState<'Transform' | 'Effects' | 'Audio'>('Transform');
  const [savedProjects, setSavedProjects] = useState<Array<{ id: string; name: string; ratio: string; clips: Clip[]; updatedAt: string }>>([]);
  const [backendHealthy, setBackendHealthy] = useState<boolean | null>(null);

  const fileRef = useRef<HTMLInputElement>(null);
  const projectFileRef = useRef<HTMLInputElement>(null);
  const videoRef = useRef<HTMLVideoElement>(null);
  const audioRef = useRef<HTMLAudioElement>(null);
  const ffmpegRef = useRef<FFmpeg | null>(null);
  const lastTick = useRef(0);
  const dragState = useRef<{
    clipId: string;
    mode: 'move' | 'trim-left' | 'trim-right';
    startX: number;
    laneWidth: number;
    origStart: number;
    origLength: number;
    origSourceIn: number;
    snapshot: Clip[];
  } | null>(null);

  const commitClips = useCallback((updater: (prev: Clip[]) => Clip[]) => {
    setClips((prev) => {
      const next = updater(prev);
      setUndoStack((u) => [...u.slice(-49), prev]);
      setRedoStack([]);
      return next;
    });
  }, []);

  const undoClips = useCallback(() => {
    setUndoStack((u) => {
      if (!u.length) return u;
      const previous = u[u.length - 1];
      setClips((curr) => {
        setRedoStack((r) => [...r.slice(-49), curr]);
        return previous;
      });
      return u.slice(0, -1);
    });
  }, []);

  const redoClips = useCallback(() => {
    setRedoStack((r) => {
      if (!r.length) return r;
      const next = r[r.length - 1];
      setClips((curr) => {
        setUndoStack((u) => [...u.slice(-49), curr]);
        return next;
      });
      return r.slice(0, -1);
    });
  }, []);

  const active = clips.find((c) => c.id === selected);
  const previewClip = clips.find((c) => c.track === 0 && playhead >= c.start && playhead < c.start + c.length) || active;
  const activeTitleClip = clips.find((c) => c.track === 2 && playhead >= c.start && playhead < c.start + c.length);
  const assetById = useCallback((id: string) => assets.find((a) => a.id === id), [assets]);
  const duration = useMemo(
    () => Math.max(0, ...clips.map((c) => c.start + c.length), activeBlueprint?.durationSec || 0),
    [clips, activeBlueprint]
  );
  const filtered = assets.filter((a) => a.name.toLowerCase().includes(search.toLowerCase()));
  const notify = (s: string) => {
    setToast(s);
    window.setTimeout(() => setToast(''), 3200);
  };

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const raw = localStorage.getItem('creator-forge-autosave');
        if (raw) {
          const p = JSON.parse(raw);
          if (alive) {
            setProject(p.name || initialProject.name);
            setRatio(p.ratio || '16:9');
            setClips(p.clips || []);
          }
        }
        const restored = await restoreMedia();
        if (alive) setAssets(restored);
        const projListRaw = localStorage.getItem('creator-forge-projects-v1');
        if (projListRaw && alive) {
          setSavedProjects(JSON.parse(projListRaw));
        }
      } catch (e) {
        console.warn('Local media restore unavailable', e);
      } finally {
        if (alive) setStorageReady(true);
      }
    })();
    return () => {
      alive = false;
    };
  }, []);

  useEffect(() => {
    try {
      const url = new URL(window.location.href);
      if (tab === 'Studio') url.searchParams.delete('tab');
      else url.searchParams.set('tab', tab);
      window.history.replaceState({}, '', url.toString());
    } catch {
      // ignore history errors
    }
  }, [tab]);

  useEffect(() => {
    if (tab === 'Settings') {
      fetch('http://127.0.0.1:8765/api/health')
        .then((r) => setBackendHealthy(r.ok))
        .catch(() => setBackendHealthy(false));
    }
  }, [tab]);

  useEffect(() => {
    if (storageReady) localStorage.setItem('creator-forge-autosave', JSON.stringify({ name: project, ratio, clips }));
  }, [project, ratio, clips, storageReady]);

  useEffect(() => {
    if (!playing) return;
    lastTick.current = performance.now();
    const id = window.setInterval(() => {
      const now = performance.now();
      const delta = (now - lastTick.current) / 1000;
      lastTick.current = now;
      setPlayhead((p) => {
        const n = p + delta;
        if (n >= duration) {
          setPlaying(false);
          return 0;
        }
        return n;
      });
    }, 40);
    return () => window.clearInterval(id);
  }, [playing, duration]);

  useEffect(() => {
    const clip = clips.find((c) => playhead >= c.start && playhead < c.start + c.length && c.track === 0);
    if (!clip) return;
    const a = assetById(clip.assetId);
    if (!a || a.kind !== 'Video' || !videoRef.current) return;
    const v = videoRef.current;
    v.playbackRate = clip.speed || 1;
    if (v.src !== a.url) {
      v.src = a.url;
      v.currentTime = clip.sourceIn + (playhead - clip.start);
      if (playing) v.play().catch(() => {});
    } else {
      const target = clip.sourceIn + (playhead - clip.start);
      if (Math.abs(v.currentTime - target) > 0.6) v.currentTime = target;
      if (playing && v.paused) v.play().catch(() => {});
      if (!playing && !v.paused) v.pause();
    }
  }, [playhead, clips, assets, playing, assetById]);

  // Sync A1 soundtrack playback with Studio playhead
  useEffect(() => {
    const aEl = audioRef.current;
    if (!aEl) return;
    const aClip = clips.find((c) => c.track === 1 && playhead >= c.start && playhead < c.start + c.length);
    if (!aClip) {
      if (!aEl.paused) aEl.pause();
      return;
    }
    const asset = assetById(aClip.assetId);
    if (!asset) return;
    aEl.volume = Math.max(0, Math.min(1, aClip.volume ?? 1));
    const target = aClip.sourceIn + (playhead - aClip.start);
    if (aEl.src !== asset.url) {
      aEl.src = asset.url;
      aEl.currentTime = target;
    } else if (Math.abs(aEl.currentTime - target) > 0.45) {
      aEl.currentTime = target;
    }
    if (playing && aEl.paused) aEl.play().catch(() => {});
    if (!playing && !aEl.paused) aEl.pause();
  }, [playhead, clips, assets, playing, assetById]);

  function importFiles(list: FileList | null) {
    if (!list) return;
    const incoming = Array.from(list);
    const added: Asset[] = incoming.map((f) => ({
      id: uid(),
      name: f.name,
      url: URL.createObjectURL(f),
      kind: f.type.startsWith('video') ? 'Video' : f.type.startsWith('audio') ? 'Audio' : 'Image',
      duration: f.type.startsWith('video') ? 0 : f.type.startsWith('audio') ? 15 : 5,
      size: (f.size / 1048576).toFixed(1) + ' MB',
      file: f,
    }));
    setAssets((p) => [...p, ...added]);
    added.forEach((a) =>
      persistMedia(a).catch((e) => {
        console.warn(e);
        notify('Browser storage could not save one or more media files. Keep the originals available.');
      })
    );
    added
      .filter((a) => a.kind === 'Video')
      .forEach((a) => {
        const probe = document.createElement('video');
        probe.preload = 'metadata';
        probe.src = a.url;
        probe.onloadedmetadata = () => {
          const updated = { ...a, duration: Number.isFinite(probe.duration) ? probe.duration : 30 };
          setAssets((p) => p.map((x) => (x.id === a.id ? updated : x)));
          persistMedia(updated).catch(console.warn);
        };
      });
    added
      .filter((a) => a.kind === 'Audio')
      .forEach((a) => {
        intelligenceApi
          .analyzeAudio(a.file)
          .then((res) => {
            setAssets((p) =>
              p.map((x) =>
                x.id === a.id
                  ? {
                      ...x,
                      duration: res.duration_sec > 0 ? res.duration_sec : x.duration,
                      waveform: res.waveform,
                      bpm: res.bpm,
                      beatTimestamps: res.beat_timestamps,
                      dropTimestamps: res.drop_timestamps,
                    }
                  : x
              )
            );
          })
          .catch(() => {
            // Local :8765 audio analyzer optional when offline
          });
      });
    notify(`${added.length} media file(s) added`);
  }

  async function importReferenceFromIntelligence(url: string, filename: string, knownDuration?: number | null) {
    const res = await fetch(url);
    if (!res.ok) throw new Error(`Could not load reference media (${res.status})`);
    const blob = await res.blob();
    const file = new File([blob], filename, { type: blob.type || 'video/mp4' });
    const asset: Asset = {
      id: uid(),
      name: filename,
      url: URL.createObjectURL(file),
      kind: 'Video',
      duration: knownDuration && knownDuration > 0 ? knownDuration : 20,
      size: (file.size / 1048576).toFixed(1) + ' MB',
      file,
    };
    setAssets((p) => [...p, asset]);
    persistMedia(asset).catch(console.warn);
    addClip(asset, 0);
    setTab('Studio');
    notify(`Imported ${filename} into Studio bin & V1 timeline`);
  }

  function applyCreativeDirectorBlueprint(bp: ActiveBlueprint) {
    setRatio(bp.ratio);
    setFps(bp.fps);
    setActiveBlueprint(bp);
    setTab('Studio');
    notify(`Applied ${bp.archetypeName} (${bp.ratio} @ ${bp.fps}fps, ${bp.markers.length} timeline guides)`);
  }

  function addClip(a: Asset, track?: number) {
    const len = a.duration || 30;
    const targetTrack = track ?? (a.kind === 'Audio' ? 1 : 0);
    const end = Math.max(0, ...clips.filter((c) => c.track === targetTrack).map((c) => c.start + c.length));
    const c: Clip = { id: uid(), assetId: a.id, start: end, length: len, sourceIn: 0, track: targetTrack };
    commitClips((p) => [...p, c]);
    setSelected(c.id);
    setPlayhead(c.start);
  }

  function updateClip(id: string, patch: Partial<Clip>) {
    commitClips((p) => p.map((c) => (c.id === id ? { ...c, ...patch } : c)));
  }

  function addTitleClip() {
    const start = Number(playhead.toFixed(2));
    const c: Clip = {
      id: uid(),
      assetId: 'title',
      start,
      length: 3,
      sourceIn: 0,
      track: 2,
      titleText: 'CINEMATIC TITLE',
      titleSize: 54,
      titleColor: '#ffffff',
      titleY: 'center',
    };
    commitClips((p) => [...p, c]);
    setSelected(c.id);
    setInspectorTab('Transform');
    notify('Title overlay added to T1 track');
  }

  function saveToProjectLibrary() {
    const entry = {
      id: uid(),
      name: project,
      ratio,
      clips,
      updatedAt: new Date().toISOString(),
    };
    setSavedProjects((prev) => {
      const next = [entry, ...prev.filter((p) => p.name !== project)].slice(0, 20);
      localStorage.setItem('creator-forge-projects-v1', JSON.stringify(next));
      return next;
    });
    notify(`Saved "${project}" to Projects library`);
  }

  function importForgeProjectFile(list: FileList | null) {
    const f = list?.[0];
    if (!f) return;
    f.text()
      .then((txt) => {
        const data = JSON.parse(txt);
        setProject(data.project || f.name.replace(/\.forge\.json$/i, ''));
        setRatio(data.aspectRatio || '16:9');
        if (data.fps) setFps(String(data.fps));
        if (Array.isArray(data.timeline)) setClips(data.timeline);
        if (data.activeBlueprint) setActiveBlueprint(data.activeBlueprint);
        setTab('Studio');
        notify(`Loaded project "${data.project || f.name}"`);
      })
      .catch(() => notify('Invalid .forge.json project file'));
  }

  function startClipDrag(
    e: React.PointerEvent,
    clip: Clip,
    mode: 'move' | 'trim-left' | 'trim-right'
  ) {
    e.stopPropagation();
    const lane = (e.currentTarget as HTMLElement).closest('.track-lane') as HTMLElement | null;
    if (!lane) return;
    dragState.current = {
      clipId: clip.id,
      mode,
      startX: e.clientX,
      laneWidth: Math.max(100, lane.getBoundingClientRect().width),
      origStart: clip.start,
      origLength: clip.length,
      origSourceIn: clip.sourceIn,
      snapshot: clips,
    };
    setSelected(clip.id);

    const onMove = (ev: PointerEvent) => {
      const st = dragState.current;
      if (!st) return;
      const dx = ev.clientX - st.startX;
      const dt = (dx / st.laneWidth) * Math.max(duration, 30);
      setClips((prev) =>
        prev.map((c) => {
          if (c.id !== st.clipId) return c;
          if (st.mode === 'move') {
            return { ...c, start: Math.max(0, Number((st.origStart + dt).toFixed(2))) };
          }
          if (st.mode === 'trim-right') {
            return { ...c, length: Math.max(0.25, Number((st.origLength + dt).toFixed(2))) };
          }
          const delta = Math.max(-st.origStart, Math.min(st.origLength - 0.25, dt));
          return {
            ...c,
            start: Number((st.origStart + delta).toFixed(2)),
            sourceIn: Math.max(0, Number((st.origSourceIn + delta).toFixed(2))),
            length: Number((st.origLength - delta).toFixed(2)),
          };
        })
      );
    };
    const onUp = () => {
      if (dragState.current) {
        const snap = dragState.current.snapshot;
        setUndoStack((u) => [...u.slice(-49), snap]);
        setRedoStack([]);
        dragState.current = null;
      }
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerup', onUp);
    };
    window.addEventListener('pointermove', onMove);
    window.addEventListener('pointerup', onUp);
  }

  function splitSelected() {
    if (!active) {
      notify('Select a clip first');
      return;
    }
    const cut = playhead - active.start;
    if (cut < 0.15 || cut > active.length - 0.15) {
      notify('Move the playhead inside the selected clip to split it');
      return;
    }
    const left = { ...active, length: cut };
    const right = { ...active, id: uid(), start: playhead, length: active.length - cut, sourceIn: active.sourceIn + cut };
    commitClips((p) => p.flatMap((c) => (c.id === active.id ? [left, right] : [c])));
    setSelected(right.id);
    notify('Clip split at playhead');
  }

  async function autoCutToBeat() {
    const visualAssets = assets.filter((a) => a.kind === 'Video' || a.kind === 'Image');
    if (!visualAssets.length) {
      notify('Import at least one video or image first');
      return;
    }
    setAutoCutting(true);
    try {
      const a1Clip = clips.find((c) => c.track === 1);
      let audioAsset = a1Clip ? assetById(a1Clip.assetId) : assets.find((a) => a.kind === 'Audio');
      let beats: number[] = [];
      let drops: number[] = [];
      let bpm = 120;
      let totalDur = activeBlueprint?.durationSec || 24;

      if (audioAsset) {
        if (!audioAsset.beatTimestamps?.length) {
          const analyzed = await intelligenceApi.analyzeAudio(audioAsset.file);
          bpm = analyzed.bpm;
          beats = analyzed.beat_timestamps;
          drops = analyzed.drop_timestamps;
          totalDur = Math.min(analyzed.duration_sec || 24, 60);
          const aId = audioAsset.id;
          setAssets((p) =>
            p.map((x) =>
              x.id === aId
                ? {
                    ...x,
                    duration: analyzed.duration_sec || x.duration,
                    waveform: analyzed.waveform,
                    bpm: analyzed.bpm,
                    beatTimestamps: analyzed.beat_timestamps,
                    dropTimestamps: analyzed.drop_timestamps,
                  }
                : x
            )
          );
        } else {
          bpm = audioAsset.bpm || 120;
          beats = audioAsset.beatTimestamps || [];
          drops = audioAsset.dropTimestamps || [];
          totalDur = Math.min(audioAsset.duration || 24, 60);
        }
      } else if (activeBlueprint?.markers?.length) {
        drops = activeBlueprint.markers.filter((m) => m.kind === 'drop').map((m) => m.time);
        totalDur = activeBlueprint.durationSec || 24;
      }

      // Build cut points: patient opening hold, then beat-locked cuts + exact drop cuts
      const cutPoints: number[] = [0];
      const firstDrop = drops.find((d) => d > 1.2) ?? 3.2;
      if (firstDrop > 1.0 && firstDrop < totalDur - 0.5) {
        cutPoints.push(Number(firstDrop.toFixed(2)));
      }
      const stepSec = Math.max(0.45, Math.min(1.6, (60 / Math.max(60, bpm)) * 2));
      const candidateGrid = beats.length ? beats : Array.from({ length: Math.ceil(totalDur / stepSec) }, (_, i) => i * stepSec);

      for (const t of candidateGrid) {
        if (t < firstDrop + 0.35 || t > totalDur - 0.8) continue;
        const last = cutPoints[cutPoints.length - 1];
        if (t - last >= 0.55) cutPoints.push(Number(t.toFixed(2)));
      }
      for (const d of drops) {
        if (d > 0.6 && d < totalDur - 0.4 && !cutPoints.some((c) => Math.abs(c - d) < 0.25)) {
          cutPoints.push(Number(d.toFixed(2)));
        }
      }
      cutPoints.sort((a, b) => a - b);
      if (totalDur - cutPoints[cutPoints.length - 1] > 0.35) {
        cutPoints.push(Number(totalDur.toFixed(2)));
      }

      const generatedV1: Clip[] = [];
      for (let i = 0; i < cutPoints.length - 1; i++) {
        const start = cutPoints[i];
        const length = Math.max(0.25, Number((cutPoints[i + 1] - start).toFixed(2)));
        const srcAsset = visualAssets[i % visualAssets.length];
        const maxIn = Math.max(0, (srcAsset.duration || 10) - length - 0.1);
        const sourceIn = srcAsset.kind === 'Video' && maxIn > 0.5 ? Number(((i * 1.7) % maxIn).toFixed(2)) : 0;
        generatedV1.push({
          id: uid(),
          assetId: srcAsset.id,
          start,
          length,
          sourceIn,
          track: 0,
        });
      }

      commitClips((prev) => {
        const keptNonV1 = prev.filter((c) => c.track !== 0);
        const hasAudioOnA1 = keptNonV1.some((c) => c.track === 1);
        const autoAudio: Clip[] =
          !hasAudioOnA1 && audioAsset
            ? [{ id: uid(), assetId: audioAsset.id, start: 0, length: totalDur, sourceIn: 0, track: 1 }]
            : [];
        return [...generatedV1, ...keptNonV1, ...autoAudio];
      });

      if (drops.length) {
        const markers: BlueprintMarker[] = [
          { time: 0, label: 'Opening Hold', kind: 'opening' },
          ...drops.flatMap((d, idx): BlueprintMarker[] => [
            { time: Number(d.toFixed(2)), label: `Beat Drop #${idx + 1}`, kind: 'drop' },
            ...(enableDropFlash
              ? [{ time: Number(Math.max(0, d - 0.033).toFixed(2)), label: '33ms Flash Pivot', kind: 'flash' as const }]
              : []),
          ]),
        ];
        setActiveBlueprint((prev) => ({
          archetypeName: prev?.archetypeName || `Auto-Cut (${Math.round(bpm)} BPM)`,
          ratio: prev?.ratio || ratio,
          fps: prev?.fps || fps,
          durationSec: totalDur,
          targetCutsPerMin: Math.round((generatedV1.length / Math.max(1, totalDur)) * 60),
          endingMode: prev?.endingMode || 'resonant_hold',
          markers,
        }));
      }

      setPlayhead(0);
      setSelected(generatedV1[0]?.id || null);
      notify(`Auto-Cut assembled ${generatedV1.length} beat-locked cuts (${Math.round(bpm)} BPM, ${drops.length} drops)`);
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Auto-Cut failed');
    } finally {
      setAutoCutting(false);
    }
  }

  function saveProject() {
    const payload = {
      app: 'Creator Forge Studio',
      version: 2,
      project,
      aspectRatio: ratio,
      fps,
      activeBlueprint,
      assets: assets.map(({ url: _u, file, ...a }) => ({ ...a, fileName: file.name, fileSize: file.size, fileType: file.type })),
      timeline: clips,
      createdAt: new Date().toISOString(),
      note: 'Media files are not embedded. Keep source files available to relink when reopening.',
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `${project.replace(/[^a-z0-9]+/gi, '-').toLowerCase()}.forge.json`;
    a.click();
    URL.revokeObjectURL(a.href);
    notify('Portable project file saved');
  }

  async function loadEngine() {
    if (ffmpegRef.current?.loaded) return ffmpegRef.current;
    setEngineLoading(true);
    try {
      const ff = new FFmpeg();
      ff.on('progress', ({ progress }) => setExportProgress(Math.max(0, Math.min(99, Math.round(progress * 100)))));
      const base = 'https://unpkg.com/@ffmpeg/core@0.12.10/dist/umd';
      await ff.load({
        coreURL: await toBlobURL(`${base}/ffmpeg-core.js`, 'text/javascript'),
        wasmURL: await toBlobURL(`${base}/ffmpeg-core.wasm`, 'application/wasm'),
      });
      ffmpegRef.current = ff;
      setEngineReady(true);
      return ff;
    } catch (e) {
      console.error(e);
      notify('Could not load render engine. Check internet access and refresh.');
      throw e;
    } finally {
      setEngineLoading(false);
    }
  }

  async function renderVideo() {
    const videoClips = clips.filter((c) => c.track === 0).sort((a, b) => a.start - b.start);
    if (!videoClips.length) {
      notify('Add at least one video or image to the V1 track');
      return;
    }
    setExporting(true);
    setExportProgress(12);

    if (renderMode === 'native') {
      try {
        const usedIds = Array.from(new Set(clips.filter((c) => c.track === 0 || c.track === 1).map((c) => c.assetId)));
        const fileBundle: Array<{ key: string; file: File }> = [];
        const keyMap = new Map<string, string>();
        usedIds.forEach((id, idx) => {
          const a = assetById(id);
          if (!a) return;
          const ext = a.file.name.split('.').pop()?.replace(/[^a-z0-9]/gi, '') || 'bin';
          const key = `asset_${idx}.${ext}`;
          keyMap.set(id, key);
          fileBundle.push({ key, file: a.file });
        });

        const flashTimestamps = enableDropFlash
          ? (activeBlueprint?.markers || []).filter((m) => m.kind === 'drop' || m.kind === 'flash').map((m) => m.time)
          : [];

        setExportProgress(45);
        const res = await intelligenceApi.renderNative(
          {
            project,
            ratio,
            resolution,
            fps,
            clips: clips
              .filter((c) => c.track === 2 || ((c.track === 0 || c.track === 1) && keyMap.has(c.assetId)))
              .map((c) => ({
                asset_key: c.track === 2 ? 'title' : keyMap.get(c.assetId)!,
                kind: c.track === 2 ? 'Title' : assetById(c.assetId)?.kind || 'Video',
                start: c.start,
                length: c.length,
                sourceIn: c.sourceIn,
                track: c.track,
                brightness: c.brightness,
                contrast: c.contrast,
                saturation: c.saturation,
                speed: c.speed,
                volume: c.volume,
                fadeIn: c.fadeIn,
                fadeOut: c.fadeOut,
                titleText: c.titleText,
                titleSize: c.titleSize,
                titleColor: c.titleColor,
                titleY: c.titleY,
              })),
            flash_timestamps: flashTimestamps,
          },
          fileBundle
        );

        setExportProgress(100);
        const link = document.createElement('a');
        link.href = intelligenceApi.fullMediaUrl(res.download_url);
        link.download = res.render_id;
        link.click();
        notify(
          `Native FFmpeg MP4 ready (${(res.size_bytes / 1048576).toFixed(1)} MB${res.audio_mixed ? ' · A1 mixed' : ''})`
        );
        return;
      } catch (e) {
        console.error(e);
        notify(`Native render failed: ${e instanceof Error ? e.message : 'check :8765 backend'}`);
        return;
      } finally {
        setExporting(false);
      }
    }

    if (clips.some((c) => c.track === 1)) {
      notify('Switch to Native FFmpeg (:8765) for full A1 soundtrack mixing; WASM renders source audio.');
    }
    setExportProgress(0);
    try {
      const ff = await loadEngine();
      const segs: string[] = [];
      const silentOutput = videoClips.some((c) => assetById(c.assetId)?.kind === 'Image');
      const [w, h] =
        ratio === '9:16'
          ? resolution === '4K UHD'
            ? [2160, 3840]
            : [1080, 1920]
          : ratio === '1:1'
            ? [1080, 1080]
            : ratio === '4:5'
              ? [1080, 1350]
              : resolution === '4K UHD'
                ? [3840, 2160]
                : resolution === '1440p'
                  ? [2560, 1440]
                  : resolution === '720p'
                    ? [1280, 720]
                    : [1920, 1080];
      let i = 0;
      for (const c of videoClips) {
        const a = assetById(c.assetId);
        if (!a) continue;
        const input = `input_${i}.${a.file.name.split('.').pop()?.replace(/[^a-z0-9]/gi, '') || 'bin'}`;
        const output = `segment_${i}.mp4`;
        await ff.writeFile(input, await fetchFile(a.file));
        const baseArgs =
          a.kind === 'Image'
            ? ['-loop', '1', '-framerate', fps, '-t', String(c.length), '-i', input]
            : ['-ss', String(c.sourceIn), '-i', input, '-t', String(c.length)];
        await ff.exec([
          ...baseArgs,
          '-vf',
          `scale=${w}:${h}:force_original_aspect_ratio=decrease,pad=${w}:${h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=${fps},format=yuv420p`,
          '-c:v',
          'libx264',
          '-preset',
          'ultrafast',
          '-crf',
          '20',
          ...(silentOutput ? ['-an'] : ['-c:a', 'aac', '-b:a', '192k', '-ar', '48000']),
          '-shortest',
          output,
        ]);
        segs.push(output);
        i++;
      }
      if (!segs.length) throw new Error('No renderable clips found');
      const final = 'final.mp4';
      if (segs.length === 1) {
        await ff.exec(['-i', segs[0], '-c', 'copy', final]);
      } else {
        const list = segs.map((s) => `file '${s}'`).join('\n');
        await ff.writeFile('concat.txt', new TextEncoder().encode(list));
        await ff.exec(['-f', 'concat', '-safe', '0', '-i', 'concat.txt', '-c', 'copy', final]);
      }
      const data = await ff.readFile(final);
      const blob = new Blob([new Uint8Array(data as Uint8Array)], { type: 'video/mp4' });
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `${project.replace(/[^a-z0-9]+/gi, '-').toLowerCase() || 'creator-forge'}-${ratio.replace(':', 'x')}.mp4`;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 60000);
      setExportProgress(100);
      notify('MP4 render complete');
    } catch (e) {
      console.error(e);
      notify(`Render failed: ${e instanceof Error ? e.message : 'unknown error'}`);
    } finally {
      setExporting(false);
    }
  }

  const playPause = useCallback(() => {
    if (playing) {
      setPlaying(false);
      videoRef.current?.pause();
      audioRef.current?.pause();
    } else {
      if (playhead >= duration) setPlayhead(0);
      setPlaying(true);
    }
  }, [playing, playhead, duration]);

  // Pro Timeline Keyboard Shortcuts: Space, S, Delete/Backspace, J/K/L, Ctrl+Z / Ctrl+Y
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      if (target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.tagName === 'SELECT' || target.isContentEditable)) {
        return;
      }
      if (tab !== 'Studio' && tab !== 'Media' && tab !== 'Audio' && tab !== 'Graphics') return;

      const mod = e.ctrlKey || e.metaKey;
      if (mod && e.key.toLowerCase() === 'z' && !e.shiftKey) {
        e.preventDefault();
        undoClips();
        return;
      }
      if ((mod && e.key.toLowerCase() === 'y') || (mod && e.shiftKey && e.key.toLowerCase() === 'z')) {
        e.preventDefault();
        redoClips();
        return;
      }
      if (e.code === 'Space') {
        e.preventDefault();
        playPause();
      } else if (e.key.toLowerCase() === 's' && !mod) {
        e.preventDefault();
        splitSelected();
      } else if ((e.key === 'Delete' || e.key === 'Backspace') && selected) {
        e.preventDefault();
        commitClips((p) => p.filter((c) => c.id !== selected));
        setSelected(null);
      } else if (e.key.toLowerCase() === 'j') {
        e.preventDefault();
        setPlayhead((p) => Math.max(0, p - 1));
      } else if (e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setPlaying(false);
        videoRef.current?.pause();
        audioRef.current?.pause();
      } else if (e.key.toLowerCase() === 'l') {
        e.preventDefault();
        setPlayhead((p) => Math.min(Math.max(duration, 30), p + 1));
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [tab, playPause, selected, duration, undoClips, redoClips, commitClips]);

  const fullWidthTab =
    tab === 'Clip Studio' ||
    tab === 'Pipeline' ||
    tab === 'Intelligence' ||
    tab === 'AI Lab' ||
    tab === 'Projects' ||
    tab === 'Settings';
  const timelineSpan = Math.max(duration, 30);
  const previewCssFilter = previewClip
    ? `brightness(${1 + (previewClip.brightness || 0)}) contrast(${previewClip.contrast ?? 1}) saturate(${previewClip.saturation ?? 1})`
    : undefined;

  return (
    <div className="app">
      <a className="skip-link" href="#main-content">
        Skip to Workspace
      </a>
      <h1 className="sr-only-input">Creator Forge Studio</h1>
      <header className="top">
        <div className="brand">
          <div className="mark" aria-hidden="true">
            <Clapperboard size={17} aria-hidden="true" />
          </div>
          <div>
            <b translate="no">CREATOR FORGE</b>
            <small translate="no">UNIFIED STUDIO · CINEFORGE</small>
          </div>
        </div>
        <div className="project">
          <span className="project-label">PROJECT</span>
          <input
            name="projectName"
            aria-label="Project name"
            autoComplete="off"
            spellCheck={false}
            value={project}
            onChange={(e) => setProject(e.target.value)}
          />
          <span className="saved">
            <CheckCircle2 size={12} aria-hidden="true" /> AUTOSAVED
          </span>
        </div>
        <div className="top-actions">
          {tab === 'Clip Studio' && (
            <a className="ghost" href="http://127.0.0.1:8765" target="_blank" rel="noopener noreferrer">
              Open Standalone
            </a>
          )}
          <button type="button" className="ghost" onClick={saveProject}>
            <Save size={14} aria-hidden="true" /> Save Project
          </button>
          <button type="button" className="primary" onClick={renderVideo} disabled={exporting || engineLoading}>
            {exporting || engineLoading ? (
              <LoaderCircle className="spin" size={14} aria-hidden="true" />
            ) : (
              <Film size={14} aria-hidden="true" />
            )}{' '}
            {exporting ? 'Rendering…' : 'Render MP4'}
          </button>
        </div>
      </header>

      <div className={`workspace ${fullWidthTab ? 'workspace-wide' : ''}`}>
        <nav className="rail" aria-label="Workspace navigation">
          {[
            [Clapperboard, 'Studio'],
            [Brain, 'Intelligence'],
            [WandSparkles, 'AI Lab'],
            [Film, 'Clip Studio'],
            [Sparkles, 'Pipeline'],
            [FolderOpen, 'Projects'],
            [SlidersHorizontal, 'Settings'],
          ].map(([I, n]: any) => (
            <button
              type="button"
              className={tab === n ? 'active' : ''}
              aria-current={tab === n ? 'page' : undefined}
              onClick={() => setTab(n)}
              key={n}
            >
              <I size={17} aria-hidden="true" />
              <span>{n}</span>
            </button>
          ))}
        </nav>

        {!fullWidthTab && (
          <aside className="library" aria-label="Media library">
            <div className="section-head">
              <div>
                <span className="eyebrow">WORKSPACE</span>
                <h2>{tab}</h2>
              </div>
              <button type="button" className="icon" aria-label="Import media" onClick={() => fileRef.current?.click()}>
                <Plus size={16} aria-hidden="true" />
              </button>
            </div>
            <div className="tabs" role="tablist" aria-label="Asset categories">
              {['Media', 'Audio', 'Graphics'].map((x) => (
                <button
                  type="button"
                  role="tab"
                  aria-selected={tab === x || (tab === 'Studio' && x === 'Media')}
                  className={tab === x || (tab === 'Studio' && x === 'Media') ? 'on' : ''}
                  onClick={() => setTab(x)}
                  key={x}
                >
                  {x}
                </button>
              ))}
            </div>
            <button type="button" className="import" onClick={() => fileRef.current?.click()}>
              <Upload size={19} aria-hidden="true" />
              <b>Import Media</b>
              <span>Video, audio, images · multi-select</span>
            </button>
            <input
              ref={fileRef}
              className="sr-only-input"
              aria-label="Import media files"
              type="file"
              multiple
              accept="video/*,audio/*,image/*"
              onChange={(e) => importFiles(e.target.files)}
            />
            <div className="search">
              <Search size={14} aria-hidden="true" />
              <input
                name="mediaSearch"
                aria-label="Search your media"
                autoComplete="off"
                spellCheck={false}
                placeholder="Search your media…"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>
            <div className="asset-label">
              PROJECT ASSETS <span>{assets.length}</span>
            </div>
            <div className="assets">
              {filtered
                .filter((a) => (tab === 'Audio' ? a.kind === 'Audio' : tab === 'Graphics' ? a.kind === 'Image' : true))
                .map((a) => (
                  <div
                    className="asset"
                    key={a.id}
                    draggable
                    onDragStart={(e) => e.dataTransfer.setData('asset', a.id)}
                    onDoubleClick={() => addClip(a)}
                  >
                    <div className="thumb" aria-hidden="true">
                      {a.kind === 'Video' ? (
                        <Film size={16} aria-hidden="true" />
                      ) : a.kind === 'Audio' ? (
                        <Music size={16} aria-hidden="true" />
                      ) : (
                        <ImageIcon size={16} aria-hidden="true" />
                      )}
                    </div>
                    <div className="asset-info">
                      <b>{a.name}</b>
                      <small>
                        {a.kind} · {a.duration ? fmt(a.duration) : 'Reading metadata…'} · {a.size}
                      </small>
                    </div>
                    <button
                      type="button"
                      className="mini"
                      aria-label={`Add ${a.name} to timeline`}
                      onClick={() => addClip(a)}
                    >
                      <Plus size={14} aria-hidden="true" />
                    </button>
                  </div>
                ))}
              {!assets.length && (
                <div className="empty">
                  Your media library is empty.
                  <br />
                  Import footage or pull a reference from Edit Intelligence.
                </div>
              )}
            </div>
            <div className="ai-card">
              <div className="ai-icon" aria-hidden="true">
                <Brain size={16} aria-hidden="true" />
              </div>
              <b>CINEFORGE Creative Director</b>
              <p>90-MP4 calibrated archetypes, framing presets, and non-destructive drop/cut timeline guides.</p>
              <button type="button" onClick={() => setTab('AI Lab')}>
                Open AI Lab <span aria-hidden="true">↗</span>
              </button>
            </div>
          </aside>
        )}

        {tab === 'Intelligence' ? (
          <IntelligencePanel onImportReferenceToBin={importReferenceFromIntelligence} notify={notify} />
        ) : tab === 'AI Lab' ? (
          <CreativeDirectorPanel
            projectName={project}
            onApplyBlueprintToStudio={applyCreativeDirectorBlueprint}
            notify={notify}
          />
        ) : tab === 'Projects' ? (
          <main id="main-content" className="editor intel-shell">
            <div className="editor-bar">
              <div className="crumb">
                Creator Forge <span>/</span> Projects
              </div>
              <div className="bar-right">
                <button type="button" className="ghost small" onClick={() => projectFileRef.current?.click()}>
                  <Upload size={12} aria-hidden="true" /> Open .forge.json
                </button>
                <button type="button" className="primary small" onClick={saveToProjectLibrary}>
                  <Save size={12} aria-hidden="true" /> Snapshot Current Project
                </button>
                <input
                  ref={projectFileRef}
                  className="sr-only-input"
                  aria-label="Open Creator Forge project file"
                  type="file"
                  accept=".json,.forge.json"
                  onChange={(e) => importForgeProjectFile(e.target.files)}
                />
              </div>
            </div>
            <div className="discover-wrap">
              <div className="discover-card">
                <span className="eyebrow">ACTIVE PROJECT</span>
                <h2>{project}</h2>
                <p className="hint-copy">
                  Aspect ratio {ratio} · {fps}fps · {clips.length} timeline clips · {assets.length} loaded media assets.
                </p>
                <div className="detail-actions" style={{ marginTop: 14 }}>
                  <button type="button" className="primary" onClick={() => setTab('Studio')}>
                    Return to Studio
                  </button>
                  <button type="button" className="ghost" onClick={saveProject}>
                    <Download size={13} aria-hidden="true" /> Export .forge.json
                  </button>
                  <button
                    type="button"
                    className="ghost"
                    onClick={() => {
                      setProject('Untitled campaign');
                      setClips([]);
                      setSelected(null);
                      setActiveBlueprint(null);
                      setTab('Studio');
                      notify('Started new blank project');
                    }}
                  >
                    New Blank Project
                  </button>
                </div>
              </div>
              <div className="discover-card">
                <span className="eyebrow">LOCAL SNAPSHOTS ({savedProjects.length})</span>
                <h2>Saved Projects</h2>
                {savedProjects.length ? (
                  <div className="ref-grid" style={{ marginTop: 10 }}>
                    {savedProjects.map((sp) => (
                      <div key={sp.id} className="ref-card" style={{ alignItems: 'center', justifyContent: 'space-between' }}>
                        <div>
                          <b>{sp.name}</b>
                          <div className="ref-stats" style={{ marginTop: 4 }}>
                            <span>{sp.ratio}</span>
                            <span>{sp.clips.length} clips</span>
                            <span>{new Date(sp.updatedAt).toLocaleDateString()}</span>
                          </div>
                        </div>
                        <div className="detail-actions">
                          <button
                            type="button"
                            className="ghost small"
                            onClick={() => {
                              setProject(sp.name);
                              setRatio(sp.ratio);
                              setClips(sp.clips);
                              setTab('Studio');
                              notify(`Loaded "${sp.name}"`);
                            }}
                          >
                            Open
                          </button>
                          <button
                            type="button"
                            className="ghost small"
                            onClick={() => {
                              const next = savedProjects.filter((x) => x.id !== sp.id);
                              setSavedProjects(next);
                              localStorage.setItem('creator-forge-projects-v1', JSON.stringify(next));
                            }}
                          >
                            Delete
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="hint-copy">No snapshots yet. Click Snapshot Current Project above to store one locally.</p>
                )}
              </div>
            </div>
          </main>
        ) : tab === 'Settings' ? (
          <main id="main-content" className="editor intel-shell">
            <div className="editor-bar">
              <div className="crumb">
                Creator Forge <span>/</span> Studio Settings
              </div>
              <div className="bar-right">
                <span className={backendHealthy ? 'live-dot' : 'engine-dot'} aria-hidden="true" />
                <span>{backendHealthy ? 'Unified API (:8765) online' : 'Checking :8765 backend…'}</span>
              </div>
            </div>
            <div className="discover-wrap">
              <div className="discover-card">
                <span className="eyebrow">RENDER & TIMELINE DEFAULTS</span>
                <h2>Engine Preferences</h2>
                <label>
                  Default Export Engine
                  <select name="settingsRenderMode" value={renderMode} onChange={(e) => setRenderMode(e.target.value as 'native' | 'wasm')}>
                    <option value="native">Native FFmpeg (:8765 · Fast + A1 Mix + Titles)</option>
                    <option value="wasm">Browser WebAssembly (Offline)</option>
                  </select>
                </label>
                <div className="discover-row">
                  <label>
                    Default Resolution
                    <select name="settingsResolution" value={resolution} onChange={(e) => setResolution(e.target.value)}>
                      <option>4K UHD</option>
                      <option>1440p</option>
                      <option>1080p</option>
                      <option>720p</option>
                    </select>
                  </label>
                  <label>
                    Default Frame Rate
                    <select name="settingsFps" value={fps} onChange={(e) => setFps(e.target.value)}>
                      <option value="60">60 fps</option>
                      <option value="30">30 fps</option>
                      <option value="25">25 fps</option>
                      <option value="24">24 fps</option>
                    </select>
                  </label>
                </div>
                <label className="inline-check" style={{ marginTop: 10 }}>
                  <input
                    name="settingsDropFlash"
                    type="checkbox"
                    checked={enableDropFlash}
                    onChange={(e) => setEnableDropFlash(e.target.checked)}
                  />{' '}
                  Apply 33ms flash frame on musical drop markers by default
                </label>
              </div>
              <div className="discover-card">
                <span className="eyebrow">LOCAL STORAGE & SHORTCUTS</span>
                <h2>System & Keybindings</h2>
                <p className="hint-copy">
                  <b>Space</b> Play/Pause · <b>S</b> Split · <b>J/K/L</b> Shuttle · <b>Del</b> Remove · <b>Ctrl+Z / Ctrl+Y</b> Undo/Redo · Drag clip body to move or pull edges to trim.
                </p>
                <div className="detail-actions" style={{ marginTop: 14 }}>
                  <button
                    type="button"
                    className="danger"
                    onClick={() => {
                      localStorage.removeItem('creator-forge-autosave');
                      notify('Cleared local autosave state');
                    }}
                  >
                    <Trash2 size={13} aria-hidden="true" /> Clear Local Autosave
                  </button>
                </div>
              </div>
            </div>
          </main>
        ) : tab === 'Clip Studio' || tab === 'Pipeline' ? (
          <main id="main-content" className="editor clip-studio-view">
            <div className="editor-bar">
              <div className="crumb">
                Creator Forge <span>/</span> {tab === 'Pipeline' ? 'Production Pipeline' : 'Clip Studio'}
              </div>
              <div className="bar-right">
                <span className="live-dot" aria-hidden="true" /> Local production tools
              </div>
            </div>
            <iframe
              title={tab === 'Pipeline' ? 'Creator Forge production pipeline' : 'Clip Studio — video repurposing'}
              src={tab === 'Pipeline' ? 'http://127.0.0.1:8765/studio-pipeline' : 'http://127.0.0.1:8765'}
            />
          </main>
        ) : (
          <main id="main-content" className="editor">
            <div className="editor-bar">
              <div className="crumb">
                Studio <span>/</span> {project}
              </div>
              <div className="bar-right">
                <span className="live-dot" aria-hidden="true" /> Local project autosave{' '}
                <button
                  type="button"
                  className="icon"
                  aria-label="Project settings"
                  onClick={() => notify('Project settings are managed in the inspector')}
                >
                  <Settings size={15} aria-hidden="true" />
                </button>
              </div>
            </div>
            <div className="preview-zone">
              <div className="preview-head">
                <div>
                  <span className="eyebrow">PROGRAM MONITOR</span>
                  <b> Preview</b>
                </div>
                <div className="preview-tools">
                  <select aria-label="Aspect ratio" name="aspectRatio" value={ratio} onChange={(e) => setRatio(e.target.value)}>
                    <option>16:9</option>
                    <option>9:16</option>
                    <option>1:1</option>
                    <option>4:5</option>
                  </select>
                  <button
                    type="button"
                    className="icon"
                    aria-label="Zoom in preview"
                    onClick={() => setZoom((z) => Math.min(1.5, z + 0.1))}
                  >
                    <ZoomIn size={15} aria-hidden="true" />
                  </button>
                  <button
                    type="button"
                    className="icon"
                    aria-label="Zoom out preview"
                    onClick={() => setZoom((z) => Math.max(0.6, z - 0.1))}
                  >
                    <ZoomOut size={15} aria-hidden="true" />
                  </button>
                </div>
              </div>
              <div className="monitor">
                <div
                  className="screen"
                  style={{
                    aspectRatio: ratio === '9:16' ? '9/16' : ratio === '1:1' ? '1/1' : ratio === '4:5' ? '4/5' : '16/9',
                    transform: `scale(${zoom})`,
                  }}
                >
                  {previewClip && assetById(previewClip.assetId)?.kind === 'Video' ? (
                    <video
                      ref={videoRef}
                      style={{ filter: previewCssFilter }}
                      src={assetById(previewClip.assetId)?.url}
                      controls={false}
                      muted={false}
                      onEnded={() => setPlaying(false)}
                    />
                  ) : previewClip && assetById(previewClip.assetId)?.kind === 'Image' ? (
                    <img
                      style={{ filter: previewCssFilter }}
                      src={assetById(previewClip.assetId)?.url}
                      alt={assetById(previewClip.assetId)?.name || 'Timeline preview frame'}
                    />
                  ) : (
                    <div className="placeholder">
                      <div className="play-orb" aria-hidden="true">
                        <Play size={22} fill="currentColor" aria-hidden="true" />
                      </div>
                      <b>{previewClip ? assetById(previewClip.assetId)?.name : 'Your story starts here.'}</b>
                      <span>{previewClip ? 'Timeline preview' : 'Import footage or pull a reference from Edit Intelligence'}</span>
                    </div>
                  )}
                  {activeTitleClip?.titleText && (
                    <div
                      className={`title-preview-overlay pos-${activeTitleClip.titleY || 'center'}`}
                      style={{
                        color: activeTitleClip.titleColor || '#ffffff',
                        fontSize: `${Math.max(14, Math.round((activeTitleClip.titleSize || 54) * 0.45))}px`,
                      }}
                    >
                      {activeTitleClip.titleText}
                    </div>
                  )}
                </div>
              </div>
              <div className="transport">
                <button type="button" aria-label={playing ? 'Pause preview' : 'Play preview'} onClick={playPause}>
                  {playing ? <Pause size={15} aria-hidden="true" /> : <Play size={15} aria-hidden="true" />}
                </button>
                <span className="timecode">
                  {fmt(playhead)} / {fmt(duration)}
                </span>
                <input
                  aria-label="Playhead position"
                  className="scrubber"
                  type="range"
                  min="0"
                  max={Math.max(duration, 0.1)}
                  step="0.05"
                  value={Math.min(playhead, duration)}
                  onChange={(e) => setPlayhead(+e.target.value)}
                />
                <span className="quality">PREVIEW · {ratio} · {fps}fps</span>
              </div>
            </div>

            <div className="timeline">
              <div className="timeline-head">
                <div>
                  <span className="eyebrow">EDIT SEQUENCE</span>
                  <h3>
                    Timeline <small>{clips.length} clips · {fmt(duration)}</small>
                  </h3>
                </div>
                <div className="timeline-actions">
                  {activeBlueprint && (
                    <button
                      type="button"
                      className="ghost small bp-pill"
                      onClick={() => {
                        setActiveBlueprint(null);
                        notify('Blueprint guides cleared');
                      }}
                      aria-label={`Clear ${activeBlueprint.archetypeName} blueprint guides`}
                      title="Clear Creative Director guides"
                    >
                      <Sparkles size={12} aria-hidden="true" /> {activeBlueprint.archetypeName} <X size={12} aria-hidden="true" />
                    </button>
                  )}
                  <button
                    type="button"
                    className="primary small"
                    disabled={autoCutting}
                    onClick={autoCutToBeat}
                    title="Auto-assemble V1 clips locked to A1 audio BPM & drops"
                  >
                    {autoCutting ? (
                      <LoaderCircle className="spin" size={12} aria-hidden="true" />
                    ) : (
                      <Zap size={12} aria-hidden="true" />
                    )}{' '}
                    Auto-Cut to Beat
                  </button>
                  <button
                    type="button"
                    className="icon"
                    aria-label="Undo timeline edit (Ctrl+Z)"
                    disabled={!undoStack.length}
                    onClick={undoClips}
                    title="Undo (Ctrl+Z)"
                  >
                    <Undo2 size={14} aria-hidden="true" />
                  </button>
                  <button
                    type="button"
                    className="icon"
                    aria-label="Redo timeline edit (Ctrl+Y)"
                    disabled={!redoStack.length}
                    onClick={redoClips}
                    title="Redo (Ctrl+Y)"
                  >
                    <Redo2 size={14} aria-hidden="true" />
                  </button>
                  <button type="button" className="ghost small" onClick={addTitleClip} title="Add kinetic title overlay on T1">
                    <Type size={13} aria-hidden="true" /> + Title
                  </button>
                  <button type="button" className="ghost small" onClick={splitSelected} title="Split at playhead (S)">
                    <Scissors size={13} aria-hidden="true" /> Split
                  </button>
                  <button
                    type="button"
                    className="icon"
                    aria-label="Zoom out timeline"
                    onClick={() => setZoom((z) => Math.max(0.5, z - 0.1))}
                  >
                    <ZoomOut size={15} aria-hidden="true" />
                  </button>
                  <button
                    type="button"
                    className="icon"
                    aria-label="Zoom in timeline"
                    onClick={() => setZoom((z) => Math.min(2, z + 0.1))}
                  >
                    <ZoomIn size={15} aria-hidden="true" />
                  </button>
                </div>
              </div>
              <div className="ruler">
                <div className="track-name">TRACKS</div>
                <div className="ruler-inner">
                  {Array.from({ length: 8 }, (_, i) => (
                    <span key={i}>{fmt(i * (timelineSpan / 7))}</span>
                  ))}
                </div>
              </div>

              {activeBlueprint && (
                <div className="track-row blueprint-row">
                  <div className="track-name">CD · GUIDES</div>
                  <div className="track-lane">
                    {activeBlueprint.markers.map((m, idx) => (
                      <button
                        type="button"
                        key={idx}
                        className={`bp-marker ${m.kind}`}
                        style={{ left: `${Math.min(96, (m.time / timelineSpan) * 100)}%` }}
                        onClick={() => setPlayhead(m.time)}
                        title={`${m.time.toFixed(2)}s — ${m.label}`}
                      >
                        {m.kind === 'drop' ? 'DROP' : m.kind === 'flash' ? '33ms' : m.kind.toUpperCase()}
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {['V1 · VIDEO', 'A1 · AUDIO', 'T1 · TITLES'].map((t, i) => (
                <div
                  className="track-row"
                  key={t}
                  onDragOver={(e) => e.preventDefault()}
                  onDrop={(e) => {
                    const id = e.dataTransfer.getData('asset');
                    const a = assetById(id);
                    if (a) addClip(a, i === 0 ? 0 : i === 1 ? 1 : 2);
                  }}
                >
                  <div className="track-name">{t}</div>
                  <div className="track-lane">
                    {clips
                      .filter((c) => c.track === i)
                      .map((c) => {
                        const clipAsset = assetById(c.assetId);
                        const wf = i === 1 ? clipAsset?.waveform : undefined;
                        return (
                          <button
                            type="button"
                            key={c.id}
                            className={
                              'clip ' +
                              (i === 1 ? 'clip-audio ' : i === 2 ? 'clip-title ' : '') +
                              (selected === c.id ? 'selected' : '')
                            }
                            style={{
                              left: `${(c.start / timelineSpan) * 100}%`,
                              width: `${Math.max(3, (c.length / timelineSpan) * 100)}%`,
                            }}
                            onPointerDown={(e) => startClipDrag(e, c, 'move')}
                            onClick={() => {
                              setSelected(c.id);
                              setPlayhead(c.start);
                            }}
                          >
                            <span
                              className="trim-handle left"
                              aria-hidden="true"
                              onPointerDown={(e) => startClipDrag(e, c, 'trim-left')}
                            />
                            {wf && wf.length > 0 && (
                              <span className="waveform-bars" aria-hidden="true">
                                {wf.filter((_, idx) => idx % 2 === 0).map((amp, idx) => (
                                  <i key={idx} style={{ height: `${Math.max(12, Math.round(amp * 100))}%` }} />
                                ))}
                              </span>
                            )}
                            <span>{i === 2 ? c.titleText || 'Title' : clipAsset?.name || 'Missing media'}</span>
                            <small>
                              {fmt(c.length)}
                              {clipAsset?.bpm ? ` · ${Math.round(clipAsset.bpm)} BPM` : ''}
                              {c.speed && c.speed !== 1 ? ` · ${c.speed}×` : ''}
                            </small>
                            <span
                              className="trim-handle right"
                              aria-hidden="true"
                              onPointerDown={(e) => startClipDrag(e, c, 'trim-right')}
                            />
                          </button>
                        );
                      })}
                    <div className="playhead" style={{ left: `${(playhead / timelineSpan) * 100}%` }} />
                  </div>
                </div>
              ))}
              {!clips.length && <div className="timeline-empty">Drag media here or pull a reference MP4 from Intelligence.</div>}
              <div className="timeline-foot">
                <span>
                  <Clock3 size={12} aria-hidden="true" /> Sequence duration · {fmt(duration)}
                </span>
                <span>Space Play · S Split · J/K/L Shuttle · Del Remove · Ctrl+Z Undo</span>
              </div>
              <audio ref={audioRef} className="sr-only-input" aria-hidden="true" />
            </div>
          </main>
        )}

        {!fullWidthTab && (
          <aside className="inspector" aria-label="Clip and export inspector">
            <div className="section-head">
              <div>
                <span className="eyebrow">CONTROL ROOM</span>
                <h2>Inspector</h2>
              </div>
              <button
                type="button"
                className="icon"
                aria-label="Inspector panel options"
                onClick={() => notify('Inspector stays docked in Studio view')}
              >
                <PanelLeftClose size={15} aria-hidden="true" />
              </button>
            </div>
            <div className="inspect-tabs" role="tablist" aria-label="Inspector tabs">
              {(['Transform', 'Effects', 'Audio'] as const).map((it) => (
                <button
                  key={it}
                  type="button"
                  role="tab"
                  aria-selected={inspectorTab === it}
                  className={inspectorTab === it ? 'on' : ''}
                  onClick={() => setInspectorTab(it)}
                >
                  {it}
                </button>
              ))}
            </div>
            {active ? (
              <>
                <div className="selected-card">
                  <div className="thumb large" aria-hidden="true">
                    {active.track === 2 ? <Type size={18} aria-hidden="true" /> : <Film size={18} aria-hidden="true" />}
                  </div>
                  <div>
                    <b>{active.track === 2 ? active.titleText || 'Title Overlay' : assetById(active.assetId)?.name}</b>
                    <small>
                      Selected clip · {active.track === 2 ? 'Title' : assetById(active.assetId)?.kind}
                    </small>
                  </div>
                </div>
                {inspectorTab === 'Transform' && (
                  <>
                    {active.track === 2 && (
                      <>
                        <label>
                          Title Text
                          <div className="field">
                            <input
                              name="titleText"
                              autoComplete="off"
                              value={active.titleText || ''}
                              onChange={(e) => updateClip(active.id, { titleText: e.target.value })}
                            />
                          </div>
                        </label>
                        <div className="discover-row">
                          <label>
                            Font Size
                            <div className="field">
                              <input
                                name="titleSize"
                                type="number"
                                min={18}
                                max={140}
                                value={active.titleSize ?? 54}
                                onChange={(e) => updateClip(active.id, { titleSize: Math.max(18, +e.target.value) })}
                              />
                              <span>px</span>
                            </div>
                          </label>
                          <label>
                            Position
                            <select
                              name="titleY"
                              value={active.titleY || 'center'}
                              onChange={(e) => updateClip(active.id, { titleY: e.target.value as 'top' | 'center' | 'bottom' })}
                            >
                              <option value="top">Top</option>
                              <option value="center">Center</option>
                              <option value="bottom">Bottom</option>
                            </select>
                          </label>
                        </div>
                      </>
                    )}
                    <label>
                      Timeline Position
                      <div className="field">
                        <input
                          name="clipStart"
                          type="number"
                          min="0"
                          step="0.1"
                          value={active.start}
                          onChange={(e) => updateClip(active.id, { start: Math.max(0, +e.target.value) })}
                        />
                        <span>sec</span>
                      </div>
                    </label>
                    <label>
                      Source In
                      <div className="field">
                        <input
                          name="clipSourceIn"
                          type="number"
                          min="0"
                          step="0.1"
                          value={active.sourceIn}
                          onChange={(e) => updateClip(active.id, { sourceIn: Math.max(0, +e.target.value) })}
                        />
                        <span>sec</span>
                      </div>
                    </label>
                    <label>
                      Clip Duration
                      <div className="field">
                        <input
                          name="clipDuration"
                          type="number"
                          min="0.1"
                          step="0.1"
                          value={active.length}
                          onChange={(e) => updateClip(active.id, { length: Math.max(0.1, +e.target.value) })}
                        />
                        <span>sec</span>
                      </div>
                    </label>
                    <label>
                      Track
                      <div className="field">
                        <select name="clipTrack" value={active.track} onChange={(e) => updateClip(active.id, { track: +e.target.value })}>
                          <option value={0}>Video 1</option>
                          <option value={1}>Audio 1</option>
                          <option value={2}>Titles 1</option>
                        </select>
                      </div>
                    </label>
                  </>
                )}

                {inspectorTab === 'Effects' && (
                  <>
                    <label>
                      Exposure / Brightness ({(active.brightness ?? 0).toFixed(2)})
                      <input
                        name="clipBrightness"
                        className="scrubber"
                        type="range"
                        min="-0.5"
                        max="0.5"
                        step="0.02"
                        value={active.brightness ?? 0}
                        onChange={(e) => updateClip(active.id, { brightness: +e.target.value })}
                      />
                    </label>
                    <label>
                      Contrast ({(active.contrast ?? 1).toFixed(2)}×)
                      <input
                        name="clipContrast"
                        className="scrubber"
                        type="range"
                        min="0.5"
                        max="2"
                        step="0.05"
                        value={active.contrast ?? 1}
                        onChange={(e) => updateClip(active.id, { contrast: +e.target.value })}
                      />
                    </label>
                    <label>
                      Saturation ({(active.saturation ?? 1).toFixed(2)}×)
                      <input
                        name="clipSaturation"
                        className="scrubber"
                        type="range"
                        min="0"
                        max="2.5"
                        step="0.05"
                        value={active.saturation ?? 1}
                        onChange={(e) => updateClip(active.id, { saturation: +e.target.value })}
                      />
                    </label>
                    <label>
                      Speed Ramp ({(active.speed ?? 1).toFixed(2)}×)
                      <input
                        name="clipSpeed"
                        className="scrubber"
                        type="range"
                        min="0.5"
                        max="2"
                        step="0.1"
                        value={active.speed ?? 1}
                        onChange={(e) => updateClip(active.id, { speed: +e.target.value })}
                      />
                    </label>
                    <button
                      type="button"
                      className="ghost full"
                      onClick={() => updateClip(active.id, { brightness: 0, contrast: 1, saturation: 1, speed: 1 })}
                    >
                      Reset Color & Speed
                    </button>
                  </>
                )}

                {inspectorTab === 'Audio' && (
                  <>
                    <label>
                      Clip Volume ({Math.round((active.volume ?? 1) * 100)}%)
                      <input
                        name="clipVolume"
                        className="scrubber"
                        type="range"
                        min="0"
                        max="2"
                        step="0.05"
                        value={active.volume ?? 1}
                        onChange={(e) => updateClip(active.id, { volume: +e.target.value })}
                      />
                    </label>
                    <div className="discover-row">
                      <label>
                        Fade In
                        <div className="field">
                          <input
                            name="clipFadeIn"
                            type="number"
                            min="0"
                            max="10"
                            step="0.1"
                            value={active.fadeIn ?? 0}
                            onChange={(e) => updateClip(active.id, { fadeIn: Math.max(0, +e.target.value) })}
                          />
                          <span>sec</span>
                        </div>
                      </label>
                      <label>
                        Fade Out
                        <div className="field">
                          <input
                            name="clipFadeOut"
                            type="number"
                            min="0"
                            max="10"
                            step="0.1"
                            value={active.fadeOut ?? 0}
                            onChange={(e) => updateClip(active.id, { fadeOut: Math.max(0, +e.target.value) })}
                          />
                          <span>sec</span>
                        </div>
                      </label>
                    </div>
                  </>
                )}
                <button
                  type="button"
                  className="danger"
                  style={{ marginTop: 10 }}
                  onClick={() => {
                    commitClips((p) => p.filter((c) => c.id !== active.id));
                    setSelected(null);
                  }}
                >
                  <Trash2 size={14} aria-hidden="true" /> Remove from Timeline
                </button>
              </>
            ) : (
              <div className="inspector-empty">
                <SlidersHorizontal size={22} aria-hidden="true" />
                <b>No clip selected</b>
                <span>Select a timeline clip to edit its properties.</span>
              </div>
            )}

            <div className="export-card">
              <span className="eyebrow">DELIVERY SETTINGS</span>
              <h3>Export Profile</h3>
              <label>
                Resolution
                <select name="exportResolution" value={resolution} onChange={(e) => setResolution(e.target.value)}>
                  <option>4K UHD</option>
                  <option>1440p</option>
                  <option>1080p</option>
                  <option>720p</option>
                </select>
              </label>
              <label>
                Frame Rate
                <select name="exportFps" value={fps} onChange={(e) => setFps(e.target.value)}>
                  <option value="60">60 fps</option>
                  <option value="30">30 fps</option>
                  <option value="25">25 fps</option>
                  <option value="24">24 fps</option>
                </select>
              </label>
              <label>
                Format
                <select name="exportFormat" value="MP4 · H.264" disabled>
                  <option>MP4 · H.264</option>
                </select>
              </label>
              <label>
                Render Engine
                <select name="renderMode" value={renderMode} onChange={(e) => setRenderMode(e.target.value as 'native' | 'wasm')}>
                  <option value="native">Native FFmpeg (:8765 · A1 Mix + Fast)</option>
                  <option value="wasm">Browser WebAssembly (Offline)</option>
                </select>
              </label>
              <label className="inline-check" style={{ margin: '8px 0' }}>
                <input
                  name="enableDropFlash"
                  type="checkbox"
                  checked={enableDropFlash}
                  onChange={(e) => setEnableDropFlash(e.target.checked)}
                />{' '}
                33ms flash frame on detected drops
              </label>
              <div className="engine-status">
                <span className={renderMode === 'native' || engineReady ? 'live-dot' : 'engine-dot'} aria-hidden="true" />
                {renderMode === 'native'
                  ? 'Local Native FFmpeg (:8765) · A1 mix ready'
                  : engineReady
                    ? 'FFmpeg WASM ready'
                    : engineLoading
                      ? 'Loading FFmpeg engine…'
                      : 'FFmpeg WebAssembly · on demand'}
              </div>
              {exporting && (
                <div className="progress-wrap" role="status" aria-live="polite">
                  <div style={{ width: `${exportProgress}%` }} />
                  <small>{exportProgress}%</small>
                </div>
              )}
              <div className="export-note">Renders the V1 sequence to MP4 in your browser. Source clips are preserved.</div>
              <button type="button" className="primary full" disabled={exporting || engineLoading} onClick={renderVideo}>
                {exporting ? (
                  <LoaderCircle className="spin" size={14} aria-hidden="true" />
                ) : (
                  <Download size={14} aria-hidden="true" />
                )}{' '}
                {exporting ? 'Rendering MP4…' : 'Render MP4'}
              </button>
              <button type="button" className="ghost full save-edit" onClick={saveProject}>
                <Save size={14} aria-hidden="true" /> Save Project File
              </button>
            </div>
          </aside>
        )}
      </div>
      {toast && (
        <div className="toast" role="status" aria-live="polite">
          {toast}
        </div>
      )}
    </div>
  );
}
