export type Asset = {
  id: string;
  name: string;
  url: string;
  kind: 'Video' | 'Audio' | 'Image';
  duration: number;
  size: string;
  file: File;
  waveform?: number[];
  bpm?: number;
  beatTimestamps?: number[];
  dropTimestamps?: number[];
};

export type Clip = {
  id: string;
  assetId: string;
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
};

export type BlueprintMarker = {
  time: number;
  label: string;
  kind: 'opening' | 'anticipation' | 'drop' | 'flash' | 'ending';
};

export type ActiveBlueprint = {
  archetypeName: string;
  ratio: string;
  fps: string;
  durationSec: number;
  targetCutsPerMin: number;
  endingMode: string;
  markers: BlueprintMarker[];
};

export type ArchetypePreset = {
  id: string;
  name: string;
  creators: string[];
  ratio: string;
  fps: string;
  target_duration_sec: number;
  opening_hold_sec: number;
  ending_hold_sec: number;
  target_cuts_per_min: number;
  beat_sync_target: number;
  single_frame_flash: boolean;
  ending_mode: string;
  summary: string;
};

export type CreatorRecord = {
  creator_id: string;
  username: string;
  display_name?: string | null;
  bio?: string | null;
  profile_url: string;
  follower_count?: number | null;
  published_video_count?: number | null;
  total_likes?: number | null;
  avg_likes_per_video: number;
  craft_signature?: {
    creator: string;
    videos_analyzed: number;
    median_duration_sec: number;
    median_cuts_per_min: number;
    median_shot_sec: number;
    median_opening_shot_sec: number;
    median_ending_shot_sec: number;
    median_pacing_stddev_sec: number;
    median_fps: number;
    mean_beat_sync_ratio: number;
    drop_detected_videos: number;
    drop_anticipation_videos: number;
    top_resolution: string;
  } | null;
};

export type ReferenceVideoCard = {
  reference_id: string;
  platform_video_id?: string | null;
  creator_username: string;
  video_url: string;
  caption: string;
  duration?: number | null;
  views: number;
  likes: number;
  shares: number;
  comments: number;
  performance_tier: string;
  editing_category: string;
  analysis_status: string;
  acquisition_status: string;
  media_sha256?: string | null;
  media_url?: string | null;
  thumbnail_url?: string | null;
  cuts_per_min?: number | null;
  shot_count?: number | null;
  avg_shot_sec?: number | null;
  bpm?: number | null;
  beat_sync_ratio?: number | null;
  drop_anticipation?: boolean | null;
  drop_timestamps: number[];
};

export type PrincipleRecord = {
  principle_id: string;
  title: string;
  technique: string;
  purpose: string;
  when_appropriate: string;
  when_to_avoid: string;
  scope: string;
  validation_stage: string;
  independent_creator_count: number;
  benchmark_summary?: {
    passed: boolean;
    human_preference_win_rate?: number;
  } | null;
};
