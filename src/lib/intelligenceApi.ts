import type {
  ArchetypePreset,
  BlueprintMarker,
  CreatorRecord,
  PrincipleRecord,
  ReferenceVideoCard,
} from '../components/types';

export const API_BASE = 'http://127.0.0.1:8765';

async function apiJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, init);
  const text = await res.text();
  let data: any = null;
  try {
    data = text ? JSON.parse(text) : {};
  } catch {
    throw new Error(`API ${res.status}: ${text.slice(0, 180)}`);
  }
  if (!res.ok) {
    throw new Error(data?.detail || data?.error || `HTTP ${res.status}`);
  }
  return data as T;
}

export type OverviewResponse = {
  ok: boolean;
  counts: {
    creators: number;
    videos: number;
    downloaded_mp4s: number;
    analyzed_videos: number;
    principles_total: number;
    principles_approved: number;
    style_profiles: number;
  };
  global_medians: Record<string, number>;
  technique_prevalence: Record<string, { count: number; rate: number }>;
  archetypes: ArchetypePreset[];
  capabilities: Record<string, boolean>;
};

export type VideoDetailResponse = {
  ok: boolean;
  video: any;
  media_url: string | null;
  thumbnail_url: string | null;
  analysis: {
    stream_info?: { width: number; height: number; fps: number; duration_sec: number };
    shot_analysis?: {
      shot_count: number;
      cuts_per_minute: number;
      median_shot_duration_sec: number;
      shots: Array<{ shot_id: string; start_sec: number; end_sec: number; duration_sec: number }>;
    };
    audio_analysis?: {
      bpm: number;
      beat_sync_ratio: number;
      drop_timestamps: number[];
      drop_anticipation_observed: boolean;
    };
    visual_analysis?: {
      observed_techniques: Array<{ technique_key: string; description: string; start_sec: number; end_sec: number }>;
    };
  } | null;
};

export type BriefResponse = {
  ok: boolean;
  generated_at: string;
  archetype: ArchetypePreset;
  target_emotion: string;
  blueprint: {
    ratio: string;
    fps: string;
    duration_sec: number;
    opening_hold_sec: number;
    ending_hold_sec: number;
    target_cuts_per_min: number;
    beat_sync_target: number;
    ending_mode: string;
    single_frame_flash_recommended: boolean;
    markers: BlueprintMarker[];
    filmcraft_jsonl: string;
  };
  advisory_notice: string;
  approved_principles: PrincipleRecord[];
};

export type AudioAnalysisResponse = {
  ok: boolean;
  filename: string;
  duration_sec: number;
  bpm: number;
  beat_timestamps: number[];
  drop_timestamps: number[];
  waveform: number[];
  backend: string;
};

export type NativeRenderResponse = {
  ok: boolean;
  render_id: string;
  download_url: string;
  size_bytes: number;
  duration_sec: number;
  audio_mixed: boolean;
  flash_count: number;
  title_count?: number;
};

export type BenchmarkResponse = {
  ok: boolean;
  ran_at: string;
  total_principles: number;
  passed_count: number;
  pass_rate: number;
  corpus_medians: Record<string, number>;
  top_techniques: Array<{ key: string; count: number; rate: number }>;
  results: Array<{
    principle_id: string;
    title: string;
    scope: string;
    validation_stage: string;
    independent_creator_count: number;
    win_rate: number;
    passed: boolean;
  }>;
};

export type CommentInsightReport = {
  analysis_id: string;
  video_id: string;
  analyzed_at: string;
  source_provider: string;
  sample_size: number;
  meaningful_comment_count: number;
  filtered_low_signal_count: number;
  sarcasm_flagged_count: number;
  technique_specific_praise_ratio: number;
  dimensions: Record<string, Record<string, number>>;
  contradictory_responses: string[];
  caveats: string[];
};

export const intelligenceApi = {
  overview: () => apiJson<OverviewResponse>('/api/intelligence/overview'),
  creators: () => apiJson<{ ok: boolean; count: number; creators: CreatorRecord[] }>('/api/intelligence/creators'),
  videos: (params?: { creator?: string; hasMedia?: boolean }) => {
    const qs = new URLSearchParams();
    if (params?.creator) qs.set('creator', params.creator);
    if (params?.hasMedia) qs.set('has_media', 'true');
    const q = qs.toString();
    return apiJson<{ ok: boolean; count: number; videos: ReferenceVideoCard[] }>(
      `/api/intelligence/videos${q ? `?${q}` : ''}`
    );
  },
  videoDetail: (refId: string) => apiJson<VideoDetailResponse>(`/api/intelligence/videos/${refId}`),
  principles: () =>
    apiJson<{
      ok: boolean;
      principles: PrincipleRecord[];
      archetypes: ArchetypePreset[];
      philosophy_markdown: string;
      principles_markdown: string;
    }>('/api/intelligence/principles'),
  startDiscovery: (payload: {
    usernames: string[];
    video_urls: string[];
    categories: string[];
    max_videos: number;
    authorize_urls: string[];
    download_authorized: boolean;
  }) =>
    apiJson<{ ok: boolean; job_id: string; status: string }>('/api/intelligence/discover', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  getJob: (jobId: string) => apiJson<any>(`/api/jobs/${jobId}`),
  buildBrief: (payload: {
    archetype_id: string;
    target_emotion: string;
    duration_sec?: number;
    bpm: number;
    drop_timestamps: number[];
    project_name: string;
  }) =>
    apiJson<BriefResponse>('/api/intelligence/creative-director/brief', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  exportFilmCraft: (payload: {
    archetype_id: string;
    target_emotion: string;
    duration_sec?: number;
    bpm: number;
    drop_timestamps: number[];
    project_name: string;
  }) =>
    apiJson<{ ok: boolean; run_id: string; file_path: string; marker_count: number; jsonl: string }>(
      '/api/intelligence/export/filmcraft-markers',
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      }
    ),
  getComments: (refId: string) =>
    apiJson<{ ok: boolean; reference_id: string; insight: CommentInsightReport | null }>(
      `/api/intelligence/videos/${refId}/comments`
    ),
  analyzeComments: (refId: string, rawText: string) =>
    apiJson<{ ok: boolean; reference_id: string; insight: CommentInsightReport }>(
      `/api/intelligence/videos/${refId}/comments/analyze`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ raw_text: rawText, source_provider: 'user_comment_export' }),
      }
    ),
  analyzeAudio: async (file: File): Promise<AudioAnalysisResponse> => {
    const fd = new FormData();
    fd.append('file', file, file.name);
    const res = await fetch(`${API_BASE}/api/studio/analyze-audio`, { method: 'POST', body: fd });
    const data = await res.json();
    if (!res.ok) throw new Error(data?.detail || `Audio analysis failed (${res.status})`);
    return data as AudioAnalysisResponse;
  },
  runBenchmark: () =>
    apiJson<BenchmarkResponse>('/api/intelligence/benchmark/run', { method: 'POST' }),
  renderNative: async (
    spec: {
      project: string;
      ratio: string;
      resolution: string;
      fps: string;
      clips: Array<{
        asset_key: string;
        kind: string;
        start: number;
        length: number;
        sourceIn: number;
        track: number;
        brightness?: number;
        contrast?: number;
        saturation?: number;
        speed?: number;
        volume?: number;
        fadeIn?: number;
        fadeOut?: number;
        titleText?: string;
        titleSize?: number;
        titleColor?: string;
        titleY?: 'top' | 'center' | 'bottom';
      }>;
      flash_timestamps: number[];
    },
    files: Array<{ key: string; file: File }>
  ): Promise<NativeRenderResponse> => {
    const fd = new FormData();
    fd.append('spec', JSON.stringify(spec));
    for (const item of files) {
      fd.append('files', item.file, item.key);
    }
    const res = await fetch(`${API_BASE}/api/studio/render-native`, { method: 'POST', body: fd });
    const data = await res.json();
    if (!res.ok) throw new Error(data?.detail || `Native render failed (${res.status})`);
    return data as NativeRenderResponse;
  },
  fullMediaUrl: (path: string | null | undefined) => (path ? `${API_BASE}${path}` : ''),
};
