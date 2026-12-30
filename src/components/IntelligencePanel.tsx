import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  Activity,
  Award,
  Download,
  ExternalLink,
  Film,
  LoaderCircle,
  MessageSquareText,
  Play,
  Radar,
  RefreshCw,
  Search,
  Sparkles,
  Users,
} from 'lucide-react';
import {
  intelligenceApi,
  type BenchmarkResponse,
  type CommentInsightReport,
  type OverviewResponse,
  type VideoDetailResponse,
} from '../lib/intelligenceApi';
import type { CreatorRecord, ReferenceVideoCard } from './types';

type Props = {
  onImportReferenceToBin: (url: string, filename: string, duration?: number | null) => Promise<void>;
  notify: (msg: string) => void;
};

const compactNumber = new Intl.NumberFormat('en', { notation: 'compact', maximumFractionDigits: 1 });

const fmtNum = (n?: number | null) => {
  if (!n) return '0';
  return compactNumber.format(n);
};

export default function IntelligencePanel({ onImportReferenceToBin, notify }: Props) {
  const [subTab, setSubTab] = useState<'library' | 'creators' | 'discover' | 'benchmark'>('library');
  const [benchmark, setBenchmark] = useState<BenchmarkResponse | null>(null);
  const [runningBench, setRunningBench] = useState(false);
  const [loading, setLoading] = useState(true);
  const [offlineError, setOfflineError] = useState('');
  const [overview, setOverview] = useState<OverviewResponse | null>(null);
  const [creators, setCreators] = useState<CreatorRecord[]>([]);
  const [videos, setVideos] = useState<ReferenceVideoCard[]>([]);
  const [creatorFilter, setCreatorFilter] = useState('');
  const [query, setQuery] = useState('');
  const [onlyMp4, setOnlyMp4] = useState(true);

  const [selectedRef, setSelectedRef] = useState<string | null>(null);
  const [detail, setDetail] = useState<VideoDetailResponse | null>(null);
  const [importing, setImporting] = useState(false);
  const [commentInput, setCommentInput] = useState('');
  const [commentInsight, setCommentInsight] = useState<CommentInsightReport | null>(null);
  const [analyzingComments, setAnalyzingComments] = useState(false);
  const previewVideoRef = useRef<HTMLVideoElement>(null);

  // Discovery form
  const [handlesInput, setHandlesInput] = useState('');
  const [urlsInput, setUrlsInput] = useState('');
  const [category, setCategory] = useState('cinematic_movie_edits');
  const [maxVideos, setMaxVideos] = useState(5);
  const [jobId, setJobId] = useState<string | null>(null);
  const [jobState, setJobState] = useState<any>(null);

  async function refreshAll() {
    setLoading(true);
    setOfflineError('');
    try {
      const [ov, cr, vd] = await Promise.all([
        intelligenceApi.overview(),
        intelligenceApi.creators(),
        intelligenceApi.videos({ hasMedia: false }),
      ]);
      setOverview(ov);
      setCreators(cr.creators);
      setVideos(vd.videos);
      if (!selectedRef && vd.videos.length > 0) {
        const firstWithMedia = vd.videos.find((v) => v.media_url) || vd.videos[0];
        setSelectedRef(firstWithMedia.reference_id);
      }
    } catch (err) {
      setOfflineError(
        err instanceof Error
          ? `${err.message} — start the unified local backend via start-creator-forge.bat (port 8765).`
          : 'Could not reach local CINEFORGE Intelligence API (port 8765).'
      );
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    refreshAll();
  }, []);

  useEffect(() => {
    if (!selectedRef) return;
    let alive = true;
    Promise.all([
      intelligenceApi.videoDetail(selectedRef),
      intelligenceApi.getComments(selectedRef).catch(() => ({ ok: true, reference_id: selectedRef, insight: null })),
    ])
      .then(([res, cRes]) => {
        if (alive) {
          setDetail(res);
          setCommentInsight(cRes.insight || null);
        }
      })
      .catch(() => {
        if (alive) {
          setDetail(null);
          setCommentInsight(null);
        }
      });
    return () => {
      alive = false;
    };
  }, [selectedRef]);

  async function handleRunBenchmark() {
    setRunningBench(true);
    try {
      const res = await intelligenceApi.runBenchmark();
      setBenchmark(res);
      notify(`Benchmark complete: ${res.passed_count}/${res.total_principles} principles passed (${Math.round(res.pass_rate * 100)}%)`);
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Benchmark failed');
    } finally {
      setRunningBench(false);
    }
  }

  async function handleAnalyzeComments(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedRef || !commentInput.trim()) return;
    setAnalyzingComments(true);
    try {
      const res = await intelligenceApi.analyzeComments(selectedRef, commentInput);
      setCommentInsight(res.insight);
      setCommentInput('');
      notify(`Analyzed ${res.insight.sample_size} viewer comments (${res.insight.meaningful_comment_count} meaningful)`);
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Comment analysis failed');
    } finally {
      setAnalyzingComments(false);
    }
  }

  useEffect(() => {
    if (!jobId) return;
    const id = window.setInterval(async () => {
      try {
        const snap = await intelligenceApi.getJob(jobId);
        setJobState(snap);
        if (snap.status === 'done' || snap.status === 'error') {
          window.clearInterval(id);
          if (snap.status === 'done') {
            notify('Discovery session complete — refreshing library');
            refreshAll();
          }
        }
      } catch {
        window.clearInterval(id);
      }
    }, 2000);
    return () => window.clearInterval(id);
  }, [jobId]);

  const filteredVideos = useMemo(() => {
    return videos.filter((v) => {
      if (onlyMp4 && !v.media_url) return false;
      if (creatorFilter && v.creator_username.toLowerCase() !== creatorFilter.toLowerCase()) return false;
      if (query.trim()) {
        const q = query.toLowerCase();
        return (
          v.creator_username.toLowerCase().includes(q) ||
          v.caption.toLowerCase().includes(q) ||
          (v.platform_video_id || '').includes(q)
        );
      }
      return true;
    });
  }, [videos, onlyMp4, creatorFilter, query]);

  async function handleImportSelected() {
    if (!detail?.media_url) {
      notify('This reference is metadata-only (no local MP4 downloaded).');
      return;
    }
    setImporting(true);
    try {
      const uname = detail.video?.creator_username || 'ref';
      const vid = detail.video?.platform_video_id || detail.video?.reference_id || 'clip';
      await onImportReferenceToBin(
        intelligenceApi.fullMediaUrl(detail.media_url),
        `${uname}_${vid}.mp4`,
        detail.analysis?.stream_info?.duration_sec || detail.video?.duration
      );
    } finally {
      setImporting(false);
    }
  }

  function seekPreview(sec: number) {
    if (previewVideoRef.current) {
      previewVideoRef.current.currentTime = Math.max(0, sec);
      previewVideoRef.current.play().catch(() => {});
    }
  }

  async function handleRunDiscovery(e: React.FormEvent) {
    e.preventDefault();
    const usernames = handlesInput
      .split(/[\s,]+/)
      .map((s) => s.replace(/^@/, '').trim())
      .filter(Boolean);
    const video_urls = urlsInput
      .split(/[\n\s,]+/)
      .map((s) => s.trim())
      .filter((s) => s.startsWith('http'));
    try {
      const res = await intelligenceApi.startDiscovery({
        usernames,
        video_urls,
        categories: !usernames.length && !video_urls.length ? [category] : [],
        max_videos: maxVideos,
        authorize_urls: [],
        download_authorized: false,
      });
      setJobId(res.job_id);
      setJobState({ id: res.job_id, status: 'queued', stage: 'Queued', progress: 5, logs: [] });
      notify(`Discovery job ${res.job_id} started`);
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Discovery failed to start');
    }
  }

  const uniqueCreatorsInVideos = useMemo(
    () => Array.from(new Set(videos.map((v) => v.creator_username))).sort(),
    [videos]
  );

  return (
    <main id="main-content" className="editor intel-shell">
      <div className="editor-bar">
        <div className="crumb">
          Creator Forge <span>/</span> CINEFORGE Edit Intelligence
        </div>
        <div className="bar-right">
          <span className={offlineError ? 'engine-dot' : 'live-dot'} aria-hidden="true" />
          <span>{offlineError ? 'API offline (:8765)' : 'Local Intelligence Engine live'}</span>
          <button type="button" className="ghost small" onClick={refreshAll}>
            <RefreshCw size={12} aria-hidden="true" /> Refresh
          </button>
        </div>
      </div>

      {offlineError && (
        <div className="intel-banner error">
          <b>Unified backend not reachable:</b> {offlineError}
        </div>
      )}

      {overview && (
        <div className="intel-kpi-strip">
          <div className="kpi-box">
            <span>VERIFIED CREATORS</span>
            <b>{overview.counts.creators}</b>
          </div>
          <div className="kpi-box">
            <span>ANALYZED MP4s</span>
            <b>{overview.counts.analyzed_videos} / {overview.counts.downloaded_mp4s}</b>
          </div>
          <div className="kpi-box">
            <span>MEDIAN PACE</span>
            <b>{overview.global_medians.cuts_per_min ?? '—'} cpm</b>
          </div>
          <div className="kpi-box">
            <span>MEDIAN OPENING</span>
            <b>{overview.global_medians.opening_shot_sec ?? '—'}s</b>
          </div>
          <div className="kpi-box">
            <span>MEDIAN BEAT SYNC</span>
            <b>
              {overview.global_medians.beat_sync_ratio
                ? `${(overview.global_medians.beat_sync_ratio * 100).toFixed(0)}%`
                : '—'}
            </b>
          </div>
          <div className="kpi-box">
            <span>APPROVED RULES</span>
            <b>{overview.counts.principles_approved}</b>
          </div>
        </div>
      )}

      <div className="intel-subtabs" role="tablist" aria-label="Intelligence views">
        <button type="button" role="tab" aria-selected={subTab === 'library'} className={subTab === 'library' ? 'on' : ''} onClick={() => setSubTab('library')}>
          <Film size={13} aria-hidden="true" /> 90-MP4 Reference Lab ({videos.length})
        </button>
        <button type="button" role="tab" aria-selected={subTab === 'creators'} className={subTab === 'creators' ? 'on' : ''} onClick={() => setSubTab('creators')}>
          <Users size={13} aria-hidden="true" /> Creators & Craft Signatures ({creators.length})
        </button>
        <button type="button" role="tab" aria-selected={subTab === 'discover'} className={subTab === 'discover' ? 'on' : ''} onClick={() => setSubTab('discover')}>
          <Radar size={13} aria-hidden="true" /> Live Discovery Desk
        </button>
        <button type="button" role="tab" aria-selected={subTab === 'benchmark'} className={subTab === 'benchmark' ? 'on' : ''} onClick={() => setSubTab('benchmark')}>
          <Award size={13} aria-hidden="true" /> Benchmark & Trends
        </button>
      </div>

      {loading && !overview ? (
        <div className="intel-loading" role="status" aria-live="polite">
          <LoaderCircle className="spin" size={18} aria-hidden="true" /> Loading CINEFORGE intelligence database…
        </div>
      ) : subTab === 'library' ? (
        <div className="intel-split">
          <section className="intel-list-col" aria-label="Reference video library">
            <div className="intel-filters">
              <div className="search compact">
                <Search size={13} aria-hidden="true" />
                <input
                  name="referenceSearch"
                  aria-label="Search references by creator, ID, or caption"
                  autoComplete="off"
                  spellCheck={false}
                  placeholder="Search creator, ID, or caption…"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                />
              </div>
              <select
                name="creatorFilter"
                aria-label="Filter by creator"
                value={creatorFilter}
                onChange={(e) => setCreatorFilter(e.target.value)}
              >
                <option value="">All creators</option>
                {uniqueCreatorsInVideos.map((c) => (
                  <option key={c} value={c}>
                    @{c}
                  </option>
                ))}
              </select>
              <label className="inline-check">
                <input name="onlyMp4" type="checkbox" checked={onlyMp4} onChange={(e) => setOnlyMp4(e.target.checked)} /> MP4s only
              </label>
            </div>

            <div className="ref-grid">
              {filteredVideos.map((v) => (
                <button
                  type="button"
                  key={v.reference_id}
                  className={`ref-card ${selectedRef === v.reference_id ? 'selected' : ''}`}
                  onClick={() => setSelectedRef(v.reference_id)}
                >
                  <div className="ref-thumb">
                    {v.thumbnail_url ? (
                      <img
                        src={intelligenceApi.fullMediaUrl(v.thumbnail_url)}
                        alt={`@${v.creator_username} edit thumbnail`}
                        width={60}
                        height={60}
                        loading="lazy"
                      />
                    ) : (
                      <Film size={20} aria-hidden="true" />
                    )}
                    <span className="ref-dur">{v.duration ? `${Math.round(v.duration)}s` : '—'}</span>
                  </div>
                  <div className="ref-meta">
                    <div className="ref-top">
                      <b>@{v.creator_username}</b>
                      <span className="pill">{fmtNum(v.views)} views</span>
                    </div>
                    <p>{v.caption || v.platform_video_id}</p>
                    <div className="ref-stats">
                      {v.cuts_per_min != null && <span>{v.cuts_per_min} cpm</span>}
                      {v.beat_sync_ratio != null && <span>{Math.round(v.beat_sync_ratio * 100)}% sync</span>}
                      {v.drop_anticipation && <span className="pill accent">Drop Hold</span>}
                    </div>
                  </div>
                </button>
              ))}
              {!filteredVideos.length && <div className="empty">No matching references found.</div>}
            </div>
          </section>

          <section className="intel-detail-col" aria-label="Reference deconstruction">
            {detail ? (
              <>
                <div className="detail-head">
                  <div>
                    <span className="eyebrow">REFERENCE DECONSTRUCTION</span>
                    <h2>
                      @{detail.video.creator_username} · {fmtNum(detail.video.metrics_snapshot?.views)} views
                    </h2>
                  </div>
                  <div className="detail-actions">
                    <a
                      className="ghost small"
                      href={detail.video.video_url}
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      <ExternalLink size={12} aria-hidden="true" /> TikTok
                    </a>
                    <button
                      type="button"
                      className="primary small"
                      disabled={!detail.media_url || importing}
                      onClick={handleImportSelected}
                    >
                      {importing ? (
                        <LoaderCircle className="spin" size={12} aria-hidden="true" />
                      ) : (
                        <Download size={12} aria-hidden="true" />
                      )}{' '}
                      Import to Studio Bin
                    </button>
                  </div>
                </div>

                {detail.media_url ? (
                  <div className="detail-player">
                    <video
                      ref={previewVideoRef}
                      controls
                      src={intelligenceApi.fullMediaUrl(detail.media_url)}
                    />
                  </div>
                ) : (
                  <div className="intel-banner">Metadata-only reference (no local MP4 downloaded).</div>
                )}

                {detail.analysis && (
                  <div className="detail-metrics">
                    <div>
                      <span>RESOLUTION / FPS</span>
                      <b>
                        {detail.analysis.stream_info?.width}×{detail.analysis.stream_info?.height} @{' '}
                        {Math.round(detail.analysis.stream_info?.fps || 0)}fps
                      </b>
                    </div>
                    <div>
                      <span>SHOTS / PACE</span>
                      <b>
                        {detail.analysis.shot_analysis?.shot_count} shots ·{' '}
                        {detail.analysis.shot_analysis?.cuts_per_minute} cpm
                      </b>
                    </div>
                    <div>
                      <span>BPM / BEAT SYNC</span>
                      <b>
                        {detail.analysis.audio_analysis?.bpm} BPM ·{' '}
                        {Math.round((detail.analysis.audio_analysis?.beat_sync_ratio || 0) * 100)}%
                      </b>
                    </div>
                    <div>
                      <span>SHA-256 PROVENANCE</span>
                      <b className="mono">{(detail.video.media_sha256 || 'n/a').slice(0, 14)}…</b>
                    </div>
                  </div>
                )}

                {detail.analysis?.audio_analysis?.drop_timestamps?.length ? (
                  <div className="marker-section">
                    <span className="eyebrow">DETECTED MUSICAL DROPS (CLICK TO JUMP)</span>
                    <div className="chip-row">
                      {detail.analysis.audio_analysis.drop_timestamps.map((ts, idx) => (
                        <button type="button" key={idx} className="chip drop" onClick={() => seekPreview(ts)}>
                          <Play size={10} aria-hidden="true" /> Drop #{idx + 1} @ {ts.toFixed(2)}s
                        </button>
                      ))}
                    </div>
                  </div>
                ) : null}

                {detail.analysis?.shot_analysis?.shots?.length ? (
                  <div className="marker-section">
                    <span className="eyebrow">
                      FFMPEG FRAME-ACCURATE SHOTS ({detail.analysis.shot_analysis.shots.length})
                    </span>
                    <div className="shot-strip">
                      {detail.analysis.shot_analysis.shots.slice(0, 24).map((s, idx) => (
                        <button
                          type="button"
                          key={s.shot_id}
                          className="chip"
                          onClick={() => seekPreview(s.start_sec)}
                          title={`${s.start_sec}s → ${s.end_sec}s`}
                        >
                          #{idx + 1} · {s.start_sec.toFixed(2)}s ({s.duration_sec.toFixed(2)}s)
                        </button>
                      ))}
                    </div>
                  </div>
                ) : null}

                {detail.analysis?.visual_analysis?.observed_techniques?.length ? (
                  <div className="marker-section">
                    <span className="eyebrow">OBSERVED CRAFT TECHNIQUES</span>
                    <div className="chip-row">
                      {detail.analysis.visual_analysis.observed_techniques.map((t, i) => (
                        <span key={i} className="pill accent">
                          <Sparkles size={10} aria-hidden="true" /> {t.technique_key}
                        </span>
                      ))}
                    </div>
                  </div>
                ) : null}

                <div className="marker-section comment-intel-box">
                  <span className="eyebrow">
                    <MessageSquareText size={11} aria-hidden="true" /> AUDIENCE COMMENT INTELLIGENCE
                  </span>
                  <form className="comment-form" onSubmit={handleAnalyzeComments}>
                    <textarea
                      name="commentExport"
                      aria-label="Paste viewer comments one per line"
                      rows={3}
                      autoComplete="off"
                      placeholder="Paste viewer comments (one per line) to tag emotional hooks, beat-sync praise, replay intent, and pacing complaints…"
                      value={commentInput}
                      onChange={(e) => setCommentInput(e.target.value)}
                    />
                    <button
                      type="submit"
                      className="ghost small"
                      disabled={analyzingComments || !commentInput.trim()}
                    >
                      {analyzingComments ? (
                        <LoaderCircle className="spin" size={12} aria-hidden="true" />
                      ) : (
                        <Sparkles size={12} aria-hidden="true" />
                      )}{' '}
                      Analyze Audience Reactions
                    </button>
                  </form>

                  {commentInsight && (
                    <div className="comment-results">
                      <div className="comment-kpis">
                        <span>Sample: <b>{commentInsight.sample_size}</b></span>
                        <span>Meaningful: <b>{commentInsight.meaningful_comment_count}</b></span>
                        <span>
                          Technique praise: <b>{Math.round((commentInsight.technique_specific_praise_ratio || 0) * 100)}%</b>
                        </span>
                        <span>Sarcasm filtered: <b>{commentInsight.sarcasm_flagged_count}</b></span>
                      </div>
                      <div className="chip-row">
                        {Object.entries(commentInsight.dimensions || {}).flatMap(([dim, counts]) =>
                          Object.entries(counts || {}).map(([tag, count]) => (
                            <span
                              key={`${dim}-${tag}`}
                              className={`pill ${dim === 'negative_feedback' ? 'warn' : 'accent'}`}
                              title={dim.replace(/_/g, ' ')}
                            >
                              {tag.replace(/_/g, ' ')} ×{count}
                            </span>
                          ))
                        )}
                      </div>
                      {commentInsight.contradictory_responses?.length > 0 && (
                        <p className="hint-copy" style={{ marginTop: 6 }}>
                          {commentInsight.contradictory_responses.join(' · ')}
                        </p>
                      )}
                    </div>
                  )}
                </div>
              </>
            ) : (
              <div className="empty">Select a reference video to inspect frame-accurate shots and audio drops.</div>
            )}
          </section>
        </div>
      ) : subTab === 'creators' ? (
        <div className="intel-table-wrap">
          <table className="intel-table">
            <thead>
              <tr>
                <th>Creator</th>
                <th>Followers</th>
                <th>Avg Likes / Vid</th>
                <th>Med Cuts/Min</th>
                <th>Opening → Ending</th>
                <th>FPS / Res</th>
                <th>Beat Sync</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {creators.map((c) => {
                const sig = c.craft_signature;
                return (
                  <tr key={c.creator_id}>
                    <td>
                      <b>@{c.username}</b>
                      <small className="sub">{c.bio ? c.bio.slice(0, 48) : c.profile_url}</small>
                    </td>
                    <td>{fmtNum(c.follower_count)}</td>
                    <td><b>{fmtNum(c.avg_likes_per_video)}</b></td>
                    <td>{sig ? `${sig.median_cuts_per_min} cpm` : '—'}</td>
                    <td>
                      {sig ? `${sig.median_opening_shot_sec}s → ${sig.median_ending_shot_sec}s` : '—'}
                    </td>
                    <td>{sig ? `${sig.median_fps}fps · ${sig.top_resolution}` : '—'}</td>
                    <td>{sig ? `${Math.round(sig.mean_beat_sync_ratio * 100)}%` : '—'}</td>
                    <td>
                      <button
                        type="button"
                        className="ghost small"
                        onClick={() => {
                          setCreatorFilter(c.username);
                          setSubTab('library');
                        }}
                      >
                        View Edits
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : subTab === 'benchmark' ? (
        <div className="discover-wrap">
          <div className="discover-card">
            <span className="eyebrow">CINEFORGE PRINCIPLE VALIDATION GATE</span>
            <h2>Editing Intelligence Benchmark</h2>
            <p className="hint-copy">
              Evaluates every approved CINEFORGE editing principle against independent creator thresholds and corpus win-rate gates before production promotion.
            </p>
            <button
              type="button"
              className="primary"
              disabled={runningBench}
              onClick={handleRunBenchmark}
              style={{ marginTop: 10 }}
            >
              {runningBench ? (
                <LoaderCircle className="spin" size={14} aria-hidden="true" />
              ) : (
                <Award size={14} aria-hidden="true" />
              )}{' '}
              Run Principle Benchmark
            </button>

            {benchmark && (
              <div style={{ marginTop: 16 }}>
                <div className="detail-metrics">
                  <div>
                    <span>PASS RATE</span>
                    <b>
                      {benchmark.passed_count} / {benchmark.total_principles} ({Math.round(benchmark.pass_rate * 100)}%)
                    </b>
                  </div>
                  <div>
                    <span>LAST EVALUATED</span>
                    <b>{new Date(benchmark.ran_at).toLocaleTimeString()}</b>
                  </div>
                </div>
                <div className="ref-grid" style={{ marginTop: 12 }}>
                  {benchmark.results.map((r) => (
                    <div key={r.principle_id} className="ref-card" style={{ justifyContent: 'space-between', alignItems: 'center' }}>
                      <div>
                        <b>{r.title}</b>
                        <div className="ref-stats" style={{ marginTop: 3 }}>
                          <span>{r.scope}</span>
                          <span>{r.independent_creator_count} creators</span>
                          <span>{Math.round(r.win_rate * 100)}% win</span>
                        </div>
                      </div>
                      <span className={`pill ${r.passed ? 'accent' : 'warn'}`}>{r.passed ? 'PASS' : 'REVIEW'}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>

          <div className="discover-card">
            <span className="eyebrow">CORPUS TECHNIQUE PREVALENCE & TRENDS</span>
            <h2>Top Observed Craft Signals</h2>
            {overview?.technique_prevalence ? (
              <div className="ref-grid" style={{ marginTop: 10 }}>
                {Object.entries(overview.technique_prevalence)
                  .sort((a, b) => b[1].rate - a[1].rate)
                  .slice(0, 8)
                  .map(([key, stat]) => (
                    <div key={key} className="ref-card" style={{ justifyContent: 'space-between', alignItems: 'center' }}>
                      <div>
                        <b>{key.replace(/_/g, ' ')}</b>
                        <div className="ref-stats" style={{ marginTop: 3 }}>
                          <span>{stat.count} videos observed</span>
                        </div>
                      </div>
                      <span className="pill accent">{Math.round(stat.rate * 100)}%</span>
                    </div>
                  ))}
              </div>
            ) : (
              <p className="hint-copy">No corpus prevalence data loaded.</p>
            )}
          </div>
        </div>
      ) : (
        <div className="discover-wrap">
          <form className="discover-card" onSubmit={handleRunDiscovery}>
            <span className="eyebrow">READ-ONLY API-ANYTHING DISCOVERY</span>
            <h2>Run TikTok Discovery Session</h2>
            <p className="hint-copy">
              Uses CINEFORGE&apos;s paced <code>api-anything</code> adapter and deduplication ledger. Downloads stay
              metadata-only unless URLs are explicitly authorized.
            </p>
            <label>
              Creator handles (comma-separated, without @)
              <div className="field">
                <input
                  name="creatorHandles"
                  autoComplete="off"
                  spellCheck={false}
                  placeholder="e.g. valefilmscut, areqaep"
                  value={handlesInput}
                  onChange={(e) => setHandlesInput(e.target.value)}
                />
              </div>
            </label>
            <label>
              Specific TikTok video URLs (optional, one per line)
              <textarea
                name="videoUrls"
                rows={3}
                autoComplete="off"
                spellCheck={false}
                placeholder="https://www.tiktok.com/@creator/video/…"
                value={urlsInput}
                onChange={(e) => setUrlsInput(e.target.value)}
              />
            </label>
            <div className="discover-row">
              <label>
                Query family (when handles empty)
                <select name="queryCategory" value={category} onChange={(e) => setCategory(e.target.value)}>
                  <option value="cinematic_movie_edits">A. Cinematic movie edits</option>
                  <option value="character_focused_edits">B. Character-focused edits</option>
                  <option value="editing_techniques">C. Editing techniques</option>
                  <option value="music_specific_edits">D. Music-specific edits</option>
                  <option value="narrative_driven_edits">E. Narrative-driven edits</option>
                </select>
              </label>
              <label>
                Max videos
                <div className="field">
                  <input
                    name="maxVideos"
                    type="number"
                    min={1}
                    max={15}
                    value={maxVideos}
                    onChange={(e) => setMaxVideos(Number(e.target.value) || 5)}
                  />
                </div>
              </label>
            </div>
            <button className="primary" type="submit">
              <Activity size={14} aria-hidden="true" /> Launch Discovery Job
            </button>
          </form>

          <div className="discover-card" aria-live="polite">
            <span className="eyebrow">BACKGROUND JOB TELEMETRY</span>
            <h2>{jobState ? `Job ${jobState.id} · ${jobState.status}` : 'Idle'}</h2>
            {jobState ? (
              <>
                <div className="progress-wrap">
                  <div style={{ width: `${jobState.progress || 0}%` }} />
                  <small>{jobState.progress || 0}% · {jobState.stage}</small>
                </div>
                {jobState.error && <div className="intel-banner error">{jobState.error}</div>}
                {jobState.result && (
                  <pre className="log-box">{JSON.stringify(jobState.result, null, 2)}</pre>
                )}
                <pre className="log-box">{(jobState.logs || []).join('\n') || 'Waiting for logs…'}</pre>
              </>
            ) : (
              <p className="hint-copy">
                Start a discovery session on the left to watch live JobManager logs and auto-refresh the library.
              </p>
            )}
          </div>
        </div>
      )}
    </main>
  );
}
