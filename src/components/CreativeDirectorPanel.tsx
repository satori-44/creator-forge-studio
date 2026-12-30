import React, { useEffect, useState } from 'react';
import {
  BookOpen,
  CheckCircle2,
  Download,
  LoaderCircle,
  Sparkles,
  WandSparkles,
} from 'lucide-react';
import { intelligenceApi, type BriefResponse } from '../lib/intelligenceApi';
import type { ActiveBlueprint, ArchetypePreset, PrincipleRecord } from './types';

type Props = {
  projectName: string;
  onApplyBlueprintToStudio: (bp: ActiveBlueprint) => void;
  notify: (msg: string) => void;
};

export default function CreativeDirectorPanel({
  projectName,
  onApplyBlueprintToStudio,
  notify,
}: Props) {
  const [subTab, setSubTab] = useState<'blueprint' | 'principles' | 'philosophy'>('blueprint');
  const [archetypes, setArchetypes] = useState<ArchetypePreset[]>([]);
  const [principles, setPrinciples] = useState<PrincipleRecord[]>([]);
  const [philosophyMd, setPhilosophyMd] = useState('');
  const [principlesMd, setPrinciplesMd] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  // Blueprint controls
  const [archetypeId, setArchetypeId] = useState('widescreen_cinema_architect');
  const [emotion, setEmotion] = useState('anticipation_and_release');
  const [durationSec, setDurationSec] = useState('30');
  const [bpm, setBpm] = useState('120');
  const [dropsInput, setDropsInput] = useState('8.5, 19.0');
  const [generating, setGenerating] = useState(false);
  const [brief, setBrief] = useState<BriefResponse | null>(null);

  useEffect(() => {
    setLoading(true);
    intelligenceApi
      .principles()
      .then((res) => {
        setArchetypes(res.archetypes);
        setPrinciples(res.principles);
        setPhilosophyMd(res.philosophy_markdown);
        setPrinciplesMd(res.principles_markdown);
        setError('');
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : 'Backend unavailable on :8765');
      })
      .finally(() => setLoading(false));
  }, []);

  async function handleGenerateBrief(e: React.FormEvent) {
    e.preventDefault();
    setGenerating(true);
    try {
      const drops = dropsInput
        .split(/[\s,]+/)
        .map((x) => parseFloat(x))
        .filter((n) => Number.isFinite(n) && n > 0);
      const res = await intelligenceApi.buildBrief({
        archetype_id: archetypeId,
        target_emotion: emotion,
        duration_sec: parseFloat(durationSec) || undefined,
        bpm: parseFloat(bpm) || 120,
        drop_timestamps: drops,
        project_name: projectName,
      });
      setBrief(res);
      notify(`Creative Director blueprint ready (${res.archetype.name})`);
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Could not build blueprint');
    } finally {
      setGenerating(false);
    }
  }

  function handleApplyToStudio() {
    if (!brief) return;
    onApplyBlueprintToStudio({
      archetypeName: brief.archetype.name,
      ratio: brief.blueprint.ratio,
      fps: brief.blueprint.fps,
      durationSec: brief.blueprint.duration_sec,
      targetCutsPerMin: brief.blueprint.target_cuts_per_min,
      endingMode: brief.blueprint.ending_mode,
      markers: brief.blueprint.markers,
    });
  }

  async function handleExportFilmCraft() {
    if (!brief) return;
    try {
      const drops = dropsInput
        .split(/[\s,]+/)
        .map((x) => parseFloat(x))
        .filter((n) => Number.isFinite(n) && n > 0);
      const res = await intelligenceApi.exportFilmCraft({
        archetype_id: archetypeId,
        target_emotion: emotion,
        duration_sec: parseFloat(durationSec) || undefined,
        bpm: parseFloat(bpm) || 120,
        drop_timestamps: drops,
        project_name: projectName,
      });
      notify(`Exported ${res.marker_count} FilmCraft markers (${res.run_id})`);
    } catch (err) {
      notify(err instanceof Error ? err.message : 'FilmCraft export failed');
    }
  }

  return (
    <main id="main-content" className="editor intel-shell">
      <div className="editor-bar">
        <div className="crumb">
          Creator Forge <span>/</span> AI Lab · CINEFORGE Creative Director
        </div>
        <div className="bar-right">
          <span className={error ? 'engine-dot' : 'live-dot'} aria-hidden="true" />
          <span>Evidence-backed guidance (non-destructive proposals)</span>
        </div>
      </div>

      {error && (
        <div className="intel-banner error">
          <b>Local API offline:</b> {error}. Run <code>start-creator-forge.bat</code>.
        </div>
      )}

      <div className="intel-subtabs" role="tablist" aria-label="Creative Director views">
        <button
          type="button"
          role="tab"
          aria-selected={subTab === 'blueprint'}
          className={subTab === 'blueprint' ? 'on' : ''}
          onClick={() => setSubTab('blueprint')}
        >
          <WandSparkles size={13} aria-hidden="true" /> Edit Blueprint Generator
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={subTab === 'principles'}
          className={subTab === 'principles' ? 'on' : ''}
          onClick={() => setSubTab('principles')}
        >
          <CheckCircle2 size={13} aria-hidden="true" /> Validated Principles ({principles.length})
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={subTab === 'philosophy'}
          className={subTab === 'philosophy' ? 'on' : ''}
          onClick={() => setSubTab('philosophy')}
        >
          <BookOpen size={13} aria-hidden="true" /> Philosophy & Full Rules Doc
        </button>
      </div>

      {loading ? (
        <div className="intel-loading" role="status" aria-live="polite">
          <LoaderCircle className="spin" size={18} aria-hidden="true" /> Loading Creative Director knowledge base…
        </div>
      ) : subTab === 'blueprint' ? (
        <div className="discover-wrap">
          <form className="discover-card" onSubmit={handleGenerateBrief}>
            <span className="eyebrow">90-MP4 CALIBRATED ARCHETYPE</span>
            <h2>Generate Studio Edit Blueprint</h2>
            <label>
              Editing Archetype
              <select
                name="archetypeId"
                value={archetypeId}
                onChange={(e) => {
                  const id = e.target.value;
                  setArchetypeId(id);
                  const found = archetypes.find((a) => a.id === id);
                  if (found) setDurationSec(String(found.target_duration_sec));
                }}
              >
                {archetypes.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name} ({a.ratio} · {a.fps}fps · {a.target_cuts_per_min} cpm)
                  </option>
                ))}
              </select>
            </label>
            <label>
              Target Emotional State
              <select name="targetEmotion" value={emotion} onChange={(e) => setEmotion(e.target.value)}>
                <option value="anticipation_and_release">Anticipation & Musical Release</option>
                <option value="awe_and_scale">Awe, Scale & Cinema Majesty</option>
                <option value="nostalgia_and_identity">Nostalgia & Identity Resonance (Share-Led)</option>
                <option value="adrenaline_and_loop">Adrenaline & Replay Loop (Save-Led)</option>
                <option value="dread_and_tension">Dread, Tension & Off-Beat Subversion</option>
              </select>
            </label>
            <div className="discover-row">
              <label>
                Target Duration (sec)
                <div className="field">
                  <input
                    name="targetDuration"
                    type="number"
                    min={8}
                    max={180}
                    value={durationSec}
                    onChange={(e) => setDurationSec(e.target.value)}
                  />
                </div>
              </label>
              <label>
                Track BPM
                <div className="field">
                  <input
                    name="trackBpm"
                    type="number"
                    min={60}
                    max={200}
                    value={bpm}
                    onChange={(e) => setBpm(e.target.value)}
                  />
                </div>
              </label>
            </div>
            <label>
              Musical Drop Timestamps (sec, comma-separated)
              <div className="field">
                <input
                  name="dropTimestamps"
                  autoComplete="off"
                  spellCheck={false}
                  value={dropsInput}
                  onChange={(e) => setDropsInput(e.target.value)}
                  placeholder="8.5, 19.0"
                />
              </div>
            </label>
            <button className="primary" type="submit" disabled={generating}>
              {generating ? (
                <LoaderCircle className="spin" size={14} aria-hidden="true" />
              ) : (
                <Sparkles size={14} aria-hidden="true" />
              )}{' '}
              Generate Blueprint
            </button>
          </form>

          <div className="discover-card">
            <span className="eyebrow">PROPOSED TIMELINE ARCHITECTURE</span>
            {brief ? (
              <>
                <h2>{brief.archetype.name}</h2>
                <p className="hint-copy">{brief.archetype.summary}</p>
                <div className="detail-metrics">
                  <div>
                    <span>FRAMING / FPS</span>
                    <b>{brief.blueprint.ratio} @ {brief.blueprint.fps}fps</b>
                  </div>
                  <div>
                    <span>OPENING → ENDING</span>
                    <b>
                      {brief.blueprint.opening_hold_sec}s → {brief.blueprint.ending_hold_sec}s (
                      {brief.blueprint.ending_mode})
                    </b>
                  </div>
                  <div>
                    <span>TARGET CADENCE</span>
                    <b>{brief.blueprint.target_cuts_per_min} cpm</b>
                  </div>
                  <div>
                    <span>0.033s FLASH PIVOT</span>
                    <b>{brief.blueprint.single_frame_flash_recommended ? 'Recommended on drop' : 'Omit (clean cut)'}</b>
                  </div>
                </div>
                <div className="marker-section">
                  <span className="eyebrow">PROPOSED TIMELINE GUIDE MARKERS</span>
                  <div className="chip-row">
                    {brief.blueprint.markers.map((m, i) => (
                      <span key={i} className={`chip ${m.kind === 'drop' ? 'drop' : ''}`}>
                        {m.time.toFixed(2)}s · {m.label}
                      </span>
                    ))}
                  </div>
                </div>
                <div className="detail-actions" style={{ marginTop: 14 }}>
                  <button type="button" className="primary" onClick={handleApplyToStudio}>
                    <Sparkles size={13} aria-hidden="true" /> Apply Framing & Markers to Studio
                  </button>
                  <button type="button" className="ghost" onClick={handleExportFilmCraft}>
                    <Download size={13} aria-hidden="true" /> Export FilmCraft JSONL
                  </button>
                </div>
                <p className="hint-copy" style={{ marginTop: 12 }}>
                  {brief.advisory_notice}
                </p>
              </>
            ) : (
              <p className="hint-copy">
                Choose an empirical archetype calibrated from the 90-MP4 study and click <b>Generate Blueprint</b> to
                preview non-destructive framing, pacing, and beat-drop timeline markers.
              </p>
            )}
          </div>
        </div>
      ) : subTab === 'principles' ? (
        <div className="principles-grid">
          {principles.map((p) => (
            <article key={p.principle_id} className="principle-card">
              <div className="ref-top">
                <span className="pill accent">{p.validation_stage}</span>
                <span className="pill">{p.scope}</span>
              </div>
              <h3>{p.title}</h3>
              <p>{p.technique}</p>
              <div className="principle-meta">
                <div><b>Apply:</b> {p.when_appropriate}</div>
                <div><b>Avoid:</b> {p.when_to_avoid}</div>
              </div>
            </article>
          ))}
        </div>
      ) : (
        <div className="docs-split">
          <div className="doc-pane">
            <span className="eyebrow">CINEFORGE_EDITING_PHILOSOPHY.md</span>
            <pre className="doc-pre">{philosophyMd}</pre>
          </div>
          <div className="doc-pane">
            <span className="eyebrow">CINEFORGE_EDITING_PRINCIPLES.md</span>
            <pre className="doc-pre">{principlesMd}</pre>
          </div>
        </div>
      )}
    </main>
  );
}
