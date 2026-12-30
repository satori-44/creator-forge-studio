const $ = (id) => document.getElementById(id);

const state = {
  caps: {},
  keyDirty: false,
  hfDirty: false,
  stitchKeyDirty: false,
  videoInfo: null,
  genResult: null,
  channels: [],
  selected: new Set(),
  publishJob: null,
  motionJob: null,
  assemblyJob: null,
  narrations: [],
};

const THUMB_PRESETS = {
  hook: "Vertical 9:16 social thumbnail for a short-form video. One huge 3-word headline in the upper-middle safe area, ultra-bold condensed type, high contrast neon accent on a dark background. A single expressive human face looking directly at the camera, dramatic rim light, clean negative space. Readable at postage-stamp size.",
  curiosity: "Vertical 9:16 thumbnail design for a viral short. Centered oversized text reading 'THE PART NOBODY TELLS YOU', electric yellow on deep black, one mysterious glowing object slightly off-center, strong diagonal composition, minimal details, no small text.",
  problem: "Vertical 9:16 split-screen thumbnail for a short video. Left half: frustrated person in muted grey tones with a bold 'BEFORE' label. Right half: same person confident, vivid color, 'AFTER' label. Huge readable type, sharp vertical divider, extreme contrast, clean modern style.",
  contrast: "Vertical 9:16 before-and-after thumbnail. Hard diagonal split, left side desaturated and cluttered, right side bright and ordered, same subject mirrored across the divide, two short labels in oversized type, strong visual tension, no fine detail.",
  custom: "",
};

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  let data = {};
  try { data = await response.json(); } catch (_) { /* empty response */ }
  if (!response.ok) throw new Error(data.detail || data.error || `Request failed (${response.status})`);
  return data;
}

function setStatus(el, text, kind = "") {
  el.textContent = text;
  el.className = "status-box" + (kind ? " " + kind : "");
}

function fmtDuration(seconds) {
  if (!seconds && seconds !== 0) return "—";
  const s = Math.round(seconds);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

/* ---------- setup ---------- */

function renderCapabilities() {
  const items = [
    ["ffmpeg", "FFmpeg"],
    ["ytdlp", "yt-dlp"],
    ["clipsai", "Clips AI"],
    ["stitch_sdk", "Stitch SDK"],
    ["hyperframes", "HyperFrames"],
    ["gsap", "GSAP"],
    ["filmcraft", "FilmCraft"],
  ];
  $("capabilities").innerHTML = "";
  for (const [key, label] of items) {
    const on = !!state.caps[key];
    const chip = document.createElement("div");
    chip.className = "chip " + (on ? "on" : "off");
    const dot = document.createElement("i");
    chip.append(dot, document.createTextNode(label));
    $("capabilities").appendChild(chip);
  }
  const engine = $("engine");
  const clipsaiOption = engine.querySelector('option[value="clipsai"]');
  clipsaiOption.disabled = !state.caps.clipsai;
  if (!state.caps.clipsai && engine.value === "clipsai") engine.value = "auto";
}

async function loadConfig() {
  const cfg = await api("/api/config");
  state.caps = cfg.capabilities || {};
  renderCapabilities();
  $("postizUrl").value = cfg.postiz.base_url || "";

  const key = cfg.postiz.api_key || "";
  $("postizKey").value = key.startsWith("•") ? "" : key;
  if (key.startsWith("•")) $("postizKey").placeholder = "Saved key — leave blank to keep";

  const hf = cfg.clips.hf_token || "";
  $("hfToken").value = hf.startsWith("•") ? "" : hf;
  if (hf.startsWith("•")) $("hfToken").placeholder = "Saved token — leave blank to keep";

  const stitchKey = cfg.stitch?.api_key || "";
  $("stitchKey").value = stitchKey.startsWith("•") ? "" : stitchKey;
  if (stitchKey.startsWith("•")) $("stitchKey").placeholder = "Saved key — leave blank to keep";
  $("stitchProject").value = cfg.stitch?.project_id || "";
  if (stitchKey) setStatus($("stitchStatus"), "Saved key found — test to verify.");

  $("voiceStudioUrl").value = cfg.voicestudio?.base_url || "http://localhost:3900";
  $("filmcraftPath").value = cfg.filmcraft?.cli_path || "";

  if (key) setStatus($("connectionStatus"), "Saved credentials found — test to verify.");
  await refreshAudioStatus();
  await refreshAudioFiles();
  await refreshJobs();
}

async function saveConfig() {
  const btn = $("saveConfig");
  btn.disabled = true;
  try {
    const baseUrl = $("postizUrl").value.trim();
    const patch = {
      postiz: { base_url: baseUrl },
      clips: {},
      stitch: { project_id: $("stitchProject").value.trim() },
    };
    if (state.keyDirty) patch.postiz.api_key = $("postizKey").value.trim();
    if (state.hfDirty) patch.clips.hf_token = $("hfToken").value.trim();
    if (state.stitchKeyDirty) patch.stitch.api_key = $("stitchKey").value.trim();

    await api("/api/config", { method: "POST", body: JSON.stringify({ patch }) });
    state.keyDirty = false;
    state.hfDirty = false;

    setStatus($("connectionStatus"), "Testing connection…");
    const result = await api("/api/config/test-postiz", {
      method: "POST",
      body: JSON.stringify({ base_url: baseUrl, api_key: null }),
    });
    if (!result.ok) {
      setStatus($("connectionStatus"), result.error || "Connection failed", "bad");
    } else {
      setStatus($("connectionStatus"), `Connected · ${result.count} channel(s) found`, "ok");
      state.channels = result.channels;
      if (!$("publishStep").classList.contains("hidden")) renderChannels();
    }
  } catch (err) {
    setStatus($("connectionStatus"), err.message, "bad");
  } finally {
    btn.disabled = false;
  }
}

async function testStitch() {
  const btn = $("testStitch");
  btn.disabled = true;
  try {
    const patch = { stitch: { project_id: $("stitchProject").value.trim() } };
    if (state.stitchKeyDirty) patch.stitch.api_key = $("stitchKey").value.trim();
    await api("/api/config", { method: "POST", body: JSON.stringify({ patch }) });
    state.stitchKeyDirty = false;

    setStatus($("stitchStatus"), "Testing Stitch…");
    const result = await api("/api/config/test-stitch", {
      method: "POST",
      body: JSON.stringify({ api_key: null }),
    });
    if (!result.ok) {
      setStatus($("stitchStatus"), result.error || "Connection failed", "bad");
      return;
    }
    if (!$("stitchProject").value.trim() && result.projects?.length) {
      $("stitchProject").value = result.projects[0].id;
      await api("/api/config", {
        method: "POST",
        body: JSON.stringify({ patch: { stitch: { project_id: result.projects[0].id } } }),
      });
    }
    setStatus($("stitchStatus"), `Connected · ${result.count} project(s) found`, "ok");
  } catch (err) {
    setStatus($("stitchStatus"), err.message, "bad");
  } finally {
    btn.disabled = false;
  }
}

/* ---------- source ---------- */

async function fetchInfo() {
  const url = $("videoUrl").value.trim();
  if (!/^https?:\/\//.test(url)) {
    showSourceError("Enter a full http(s) video URL.");
    return;
  }
  const btn = $("fetchInfo");
  btn.disabled = true;
  btn.textContent = "Reading…";
  $("sourceError").classList.add("hidden");
  try {
    const info = await api("/api/video/info", {
      method: "POST",
      body: JSON.stringify({ url }),
    });
    state.videoInfo = info;
    $("videoThumb").src = info.thumbnail || "";
    $("videoTitle").textContent = info.title || "Untitled video";
    $("videoSub").textContent = `${info.channel || "Unknown channel"} · ${fmtDuration(info.duration)}`;
    $("videoInfo").classList.remove("hidden");
  } catch (err) {
    showSourceError(err.message);
  } finally {
    btn.disabled = false;
    btn.textContent = "Fetch info";
  }
}

function showSourceError(message) {
  $("sourceError").textContent = message;
  $("sourceError").classList.remove("hidden");
}

/* ---------- generation ---------- */

function clearConsole() {
  $("console").innerHTML = "";
}

function appendLog(lines) {
  const el = $("console");
  if (el.querySelector(".console-empty")) el.innerHTML = "";
  for (const line of lines) {
    const row = document.createElement("div");
    row.textContent = line;
    el.appendChild(row);
  }
  while (el.children.length > 400) el.removeChild(el.firstChild);
  el.scrollTop = el.scrollHeight;
}

function updateProgress(job) {
  $("progressWrap").classList.remove("hidden");
  $("progressStage").textContent = job.stage;
  $("progressPct").textContent = `${job.progress}%`;
  $("progressBar").style.width = `${job.progress}%`;
}

function pollJob(id, onDone) {
  let seenLogs = 0;
  const tick = async () => {
    try {
      const job = await api(`/api/jobs/${id}`);
      updateProgress(job);
      if (job.logs.length < seenLogs) seenLogs = 0;
      if (job.logs.length > seenLogs) {
        appendLog(job.logs.slice(seenLogs));
        seenLogs = job.logs.length;
      }
      if (job.status === "done" || job.status === "error") {
        onDone(job);
        return;
      }
      setTimeout(tick, 850);
    } catch (err) {
      appendLog([`Polling error: ${err.message}`]);
      setTimeout(tick, 1800);
    }
  };
  tick();
}

async function generate() {
  const url = $("videoUrl").value.trim();
  if (!/^https?:\/\//.test(url)) {
    showSourceError("Enter a full http(s) video URL before generating.");
    return;
  }
  const min = Number($("minLength").value);
  const max = Number($("maxLength").value);
  if (!(min >= 5 && max > min)) {
    showSourceError("Max length must be greater than min length (min ≥ 5s).");
    return;
  }

  clearConsole();
  const btn = $("generateBtn");
  btn.disabled = true;
  btn.innerHTML = "Working…";
  $("clipsStep").classList.add("hidden");
  $("publishStep").classList.add("hidden");

  const payload = {
    url,
    source_title: state.videoInfo?.title || "",
    engine: $("engine").value,
    min_length: min,
    max_length: max,
    max_clips: Number($("maxClips").value),
    quality: Number($("quality").value),
    vertical: $("vertical").checked,
    speaker_aware: $("speakerAware").checked,
    hf_token: $("hfToken").value.trim(),
  };

  try {
    const started = await api("/api/jobs/generate", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    pollJob(started.job_id, (job) => {
      btn.disabled = false;
      btn.innerHTML = 'Generate clips <span>→</span>';
      if (job.status === "error") {
        appendLog([`FAILED: ${job.error}`]);
        return;
      }
      state.genResult = job.result;
      renderClips();
      $("clipsStep").classList.remove("hidden");
      $("publishStep").classList.remove("hidden");
      loadChannels();
      refreshJobs();
    });
  } catch (err) {
    showSourceError(err.message);
    btn.disabled = false;
    btn.innerHTML = 'Generate clips <span>→</span>';
  }
}

/* ---------- clips ---------- */

function renderClips() {
  const grid = $("clipGrid");
  grid.innerHTML = "";
  const previousSelection = new Set(state.selected);
  state.selected.clear();
  const clips = state.genResult?.clips || [];

  const thumbSelect = $("thumbClip");
  const oldThumbClip = thumbSelect.value;
  thumbSelect.innerHTML = "";
  for (const clip of clips) {
    const option = document.createElement("option");
    option.value = clip.id;
    option.textContent = `Clip ${clip.index} · ${fmtDuration(clip.start)}`;
    thumbSelect.appendChild(option);
  }
  if (clips.some((c) => c.id === oldThumbClip)) thumbSelect.value = oldThumbClip;
  fillClipSelects();

  for (const clip of clips) {
    const card = document.createElement("div");
    card.className = "clip-card" + (state.genResult.vertical ? " portrait" : "");
    card.dataset.id = clip.id;

    const video = document.createElement("video");
    video.src = clip.url;
    if (clip.custom_thumbnail || clip.thumbnail) video.poster = clip.custom_thumbnail || clip.thumbnail;
    video.controls = true;
    video.muted = true;
    video.loop = true;
    video.playsInline = true;
    video.preload = "metadata";
    card.appendChild(video);

    const body = document.createElement("div");
    body.className = "clip-body";

    const top = document.createElement("div");
    top.className = "clip-top";
    const title = document.createElement("div");
    title.className = "clip-title";
    title.textContent = `Clip ${clip.index}`;
    const badge = document.createElement("span");
    badge.className = "clip-badge";
    badge.textContent = `${clip.duration}s · ${clip.engine}${clip.custom_thumbnail ? " · ★ thumb" : ""}`;
    top.append(title, badge);
    body.appendChild(top);

    const time = document.createElement("div");
    time.className = "clip-time";
    time.textContent = `${fmtDuration(clip.start)} → ${fmtDuration(clip.end)} · ${clip.size_mb} MB`;
    body.appendChild(time);

    if (clip.transcript) {
      const excerpt = document.createElement("div");
      excerpt.className = "clip-excerpt";
      excerpt.textContent = `“${clip.transcript}”`;
      body.appendChild(excerpt);
    }

    const actions = document.createElement("div");
    actions.className = "clip-actions";
    const label = document.createElement("label");
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.checked = previousSelection.size ? previousSelection.has(clip.id) : true;
    checkbox.addEventListener("change", () => {
      if (checkbox.checked) state.selected.add(clip.id);
      else state.selected.delete(clip.id);
      card.classList.toggle("selected", checkbox.checked);
      updateClipCount();
    });
    if (checkbox.checked) state.selected.add(clip.id);
    card.classList.toggle("selected", checkbox.checked);
    label.append(checkbox, document.createTextNode("Publish"));
    const link = document.createElement("a");
    link.href = clip.url;
    link.download = `${clip.id}.mp4`;
    link.textContent = "Download ↓";
    actions.append(label, link);
    body.appendChild(actions);

    card.appendChild(body);
    grid.appendChild(card);
  }
  updateClipCount();
}

function updateClipCount() {
  const total = state.genResult?.clips?.length || 0;
  $("clipCount").textContent = `${state.selected.size} of ${total} selected`;
}

function setAllClips(checked) {
  for (const card of $("clipGrid").querySelectorAll(".clip-card")) {
    const box = card.querySelector("input[type=checkbox]");
    box.checked = checked;
    card.classList.toggle("selected", checked);
  }
  state.selected = new Set(
    checked ? (state.genResult?.clips || []).map((c) => c.id) : []
  );
  updateClipCount();
}

async function reloadClips() {
  if (!state.genResult?.job_id) return;
  const data = await api(`/api/clips/${state.genResult.job_id}`);
  state.genResult = data;
  renderClips();
  const clip = data.clips.find((c) => c.id === $("thumbClip").value);
  if (clip?.custom_thumbnail) {
    $("thumbPreview").src = clip.custom_thumbnail;
    $("thumbPreview").classList.remove("hidden");
  }
  return data;
}

async function generateThumbnail() {
  if (!state.genResult?.job_id) return alert("Generate clips first.");
  const prompt = $("thumbPrompt").value.trim();
  if (!prompt) return alert("Write a thumbnail prompt or choose a style preset.");
  const clipId = $("thumbClip").value || state.genResult.clips[0]?.id;
  if (!clipId) return alert("No clip selected.");

  const btn = $("generateThumb");
  btn.disabled = true;
  btn.innerHTML = "Generating…";
  $("thumbStatus").textContent = "Calling Google Stitch…";

  try {
    const started = await api("/api/thumbnails/generate", {
      method: "POST",
      body: JSON.stringify({
        job_id: state.genResult.job_id,
        clip_id: clipId,
        prompt,
        project_id: $("stitchProject").value.trim(),
      }),
    });
    pollJob(started.job_id, (job) => {
      btn.disabled = false;
      btn.innerHTML = 'Generate 9:16 thumbnail <span>→</span>';
      if (job.status === "error") {
        $("thumbStatus").textContent = job.error;
        return;
      }
      reloadClips().then(() => {
        $("thumbStatus").textContent = `9:16 thumbnail ready for ${clipId}`;
      });
    });
  } catch (err) {
    btn.disabled = false;
    btn.innerHTML = 'Generate 9:16 thumbnail <span>→</span>';
    $("thumbStatus").textContent = err.message;
  }
}

function renderOpenMotionAssets(assets) {
  const box = $("openmotionAssets");
  box.innerHTML = "";
  const heading = document.createElement("h4");
  heading.textContent = "OpenMotion Cloud import URLs";
  box.appendChild(heading);
  for (const asset of assets) {
    const row = document.createElement("div");
    row.className = "asset-row";
    const label = document.createElement("b");
    label.textContent = asset.clip_id;
    const code = document.createElement("code");
    code.textContent = asset.url;
    code.title = asset.url;
    const copy = document.createElement("button");
    copy.className = "btn btn-small";
    copy.textContent = "Copy";
    copy.addEventListener("click", () => navigator.clipboard.writeText(asset.url));
    row.append(label, code, copy);
    box.appendChild(row);
  }
  box.classList.remove("hidden");
}

async function prepareOpenMotion() {
  if (!state.genResult?.job_id) return alert("Generate clips first.");
  const clipIds = [...state.selected];
  if (!clipIds.length) return alert("Select at least one clip.");
  const btn = $("prepareOpenMotion");
  btn.disabled = true;
  btn.textContent = "Preparing…";
  $("openmotionAssets").classList.remove("hidden");
  $("openmotionAssets").textContent = "Uploading clips to get public URLs…";
  try {
    const started = await api("/api/openmotion/prepare", {
      method: "POST",
      body: JSON.stringify({ job_id: state.genResult.job_id, clip_ids: clipIds }),
    });
    pollJob(started.job_id, (job) => {
      btn.disabled = false;
      btn.textContent = "Prepare for OpenMotion";
      if (job.status === "error") {
        $("openmotionAssets").textContent = job.error;
        return;
      }
      renderOpenMotionAssets(job.result?.assets || []);
    });
  } catch (err) {
    btn.disabled = false;
    btn.textContent = "Prepare for OpenMotion";
    $("openmotionAssets").textContent = err.message;
  }
}

/* ---------- audio + motion ---------- */

function fillClipSelects() {
  for (const id of ["thumbClip", "motionClip"]) {
    const el = $(id);
    const prev = el.value;
    el.innerHTML = "";
    for (const clip of state.genResult?.clips || []) {
      const opt = document.createElement("option");
      opt.value = clip.id;
      opt.textContent = `${clip.id} · ${fmtDuration(clip.duration)}`;
      el.appendChild(opt);
    }
    if (prev) el.value = prev;
  }
}

async function refreshAudioStatus() {
  try {
    const s = await api("/api/audio/status");
    const dl = await api("/api/audio/kokoro/download-status");
    const vs = s.voicestudio?.running ? "VoiceStudio online" : "VoiceStudio offline";
    const kk = dl.model_ready ? `Kokoro ready · ${dl.voices.length} voice(s)` : `Kokoro downloading · ${Math.round(dl.model_bytes / 1048576)}/${Math.round(dl.expected_bytes / 1048576)} MB`;
    setStatus($("audioStatus"), `${vs} · ${kk}`, s.voicestudio?.running || dl.model_ready ? "ok" : "");
    $("audioStatus").classList.remove("hidden");
    if (!$("speechVoice").value && dl.voices.length) $("speechVoice").value = dl.voices[0];
  } catch (err) {
    setStatus($("audioStatus"), err.message, "bad");
    $("audioStatus").classList.remove("hidden");
  }
}

async function testVoiceStudio() {
  const btn = $("testVoiceStudio");
  btn.disabled = true;
  try {
    const baseUrl = $("voiceStudioUrl").value.trim();
    const result = await api("/api/config/test-voicestudio", {
      method: "POST",
      body: JSON.stringify({ base_url: baseUrl }),
    });
    if (!result.ok) {
      setStatus($("voiceStudioStatus"), result.detail ? `Not running: ${result.detail}` : "Not running", "bad");
    } else {
      setStatus($("voiceStudioStatus"), `Connected · ${(result.voices || []).length} voice(s)`, "ok");
    }
    await refreshAudioStatus();
  } catch (err) {
    setStatus($("voiceStudioStatus"), err.message, "bad");
  } finally {
    btn.disabled = false;
  }
}

async function generateSpeech() {
  const text = $("speechText").value.trim();
  if (!text) return alert("Enter narration text first.");
  $("speechStatus").textContent = "Generating…";
  try {
    const result = await api("/api/audio/speech", {
      method: "POST",
      body: JSON.stringify({
        text,
        out_name: `narration_${Date.now()}.wav`,
        provider: $("speechProvider").value,
        voice: $("speechVoice").value.trim(),
      }),
    });
    $("speechPreview").src = result.url;
    $("speechPreview").classList.remove("hidden");
    $("speechPreview").play();
    if (!state.narrations.includes(result.file)) state.narrations.unshift(result.file);
    fillAudioSelects();
    $("assemblyNarration").value = result.url;
    $("speechStatus").textContent = `Generated with ${result.provider}`;
    setStatus($("audioStatus"), `Last narration generated with ${result.provider}`, "ok");
  } catch (err) {
    $("speechStatus").textContent = err.message;
    setStatus($("audioStatus"), err.message, "bad");
  }
}

async function renderMotion() {
  if (!state.genResult?.job_id) return alert("Generate clips first.");
  const clipId = $("motionClip").value || state.genResult.clips[0]?.id;
  if (!clipId) return alert("No clip selected.");
  if (!state.caps.hyperframes) return alert("HyperFrames is not installed.");
  $("motionStatus").textContent = "Rendering…";
  try {
    const start = await api("/api/motion/render", {
      method: "POST",
      body: JSON.stringify({
        job_id: state.genResult.job_id,
        clip_id: clipId,
        title: $("motionTitle").value.trim() || "Untitled",
        subtitle: $("motionSubtitle").value.trim(),
        style: $("motionStyle").value,
        vertical: !!state.genResult.vertical,
      }),
    });
    const job = await new Promise((resolve) => {
      pollJob(start.job_id, (final) => resolve(final));
    });
    if (job.status !== "done") throw new Error(job.error || "Render failed");
    const box = $("openmotionAssets");
    box.classList.remove("hidden");
    const row = document.createElement("div");
    row.className = "asset-row";
    row.innerHTML = `<span>Motion graphics · ${job.result.style}</span>`;
    const link = document.createElement("button");
    link.className = "btn btn-small";
    link.textContent = "Download";
    link.addEventListener("click", () => { window.location.href = job.result.url; });
    row.appendChild(link);
    box.prepend(row);
    $("motionStatus").textContent = "Rendered";
  } catch (err) {
    $("motionStatus").textContent = err.message;
  }
}

async function installKokoroIntoVoiceStudio() {
  try {
    const result = await api("/api/audio/kokoro/install-into-voicestudio", { method: "POST" });
    setStatus($("audioStatus"), `Kokoro copied into VoiceStudio cache (${result.files.length} files)`, "ok");
  } catch (err) {
    setStatus($("audioStatus"), err.message, "bad");
  }
}

/* ---------- FilmCraft final assembly ---------- */

async function testFilmcraft() {
  const btn = $("testFilmcraft");
  btn.disabled = true;
  try {
    const result = await api("/api/config/test-filmcraft", {
      method: "POST",
      body: JSON.stringify({ cli_path: $("filmcraftPath").value.trim() }),
    });
    if (!result.ok) {
      setStatus($("filmcraftStatus"), result.error || "Not found", "bad");
    } else {
      setStatus($("filmcraftStatus"), `${result.version} · ready`, "ok");
      state.caps.filmcraft = true;
      renderCapabilities();
    }
  } catch (err) {
    setStatus($("filmcraftStatus"), err.message, "bad");
  } finally {
    btn.disabled = false;
  }
}

function fillAudioSelects() {
  // Collect narration + music WAV/MP3 files previously generated by the app.
  const opts = [""];
  for (const file of state.narrations || []) opts.push(file);
  for (const id of ["assemblyNarration", "assemblyMusic"]) {
    const el = $(id);
    const prev = el.value;
    el.innerHTML = "";
    for (const f of opts) {
      const o = document.createElement("option");
      o.value = f ? `/api/media/audio/${f}` : "";
      o.textContent = f || "None";
      el.appendChild(o);
    }
    if (prev) el.value = prev;
  }
}

async function refreshAudioFiles() {
  try {
    const data = await api("/api/audio/files");
    state.narrations = data.files || [];
    fillAudioSelects();
  } catch (_) { /* no-op */ }
}

async function assembleFinal() {
  if (!state.genResult?.job_id) return alert("Generate clips first.");
  const clipIds = [...state.selected];
  if (!clipIds.length) return alert("Select at least one clip (checkboxes above).");
  if (!state.caps.filmcraft) return alert("FilmCraft is not detected. Set its CLI path in Connections.");
  $("assemblyStatus").textContent = "Assembling…";
  $("assembleBtn").disabled = true;
  try {
    const start = await api("/api/filmcraft/assemble", {
      method: "POST",
      body: JSON.stringify({
        job_id: state.genResult.job_id,
        clip_ids: clipIds,
        title: $("assemblyTitle").value.trim(),
        narration_url: $("assemblyNarration").value,
        music_url: $("assemblyMusic").value,
        music_volume_db: parseFloat($("assemblyMusicVol").value) || -12,
        transitions: $("assemblyTransitions").checked,
        vertical: !!state.genResult.vertical,
      }),
    });
    const job = await new Promise((resolve) => pollJob(start.job_id, resolve));
    if (job.status !== "done") throw new Error(job.error || "Assembly failed");
    const result = job.result;
    $("assemblyPreview").src = result.url;
    $("assemblyPreview").classList.remove("hidden");
    const box = $("assemblyResult");
    box.classList.remove("hidden");
    box.innerHTML = `<span>Final cut · ${result.duration}s · ${result.size_mb} MB</span>`;
    const link = document.createElement("button");
    link.className = "btn btn-small";
    link.textContent = "Download MP4";
    link.addEventListener("click", () => { window.location.href = result.url; });
    box.appendChild(link);
    $("assemblyStatus").textContent = "Done — open the .fcproj in FilmCraft to fine-tune";
  } catch (err) {
    $("assemblyStatus").textContent = err.message;
  } finally {
    $("assembleBtn").disabled = false;
  }
}

/* ---------- publishing ---------- */

async function loadChannels() {
  try {
    const data = await api("/api/postiz/integrations");
    state.channels = data.channels || [];
    renderChannels();
  } catch (err) {
    const box = $("channelList");
    box.innerHTML = "";
    const span = document.createElement("span");
    span.className = "inline-error";
    span.textContent = err.message;
    box.appendChild(span);
  }
}

function renderChannels() {
  const box = $("channelList");
  box.innerHTML = "";
  if (!state.channels.length) {
    const span = document.createElement("span");
    span.className = "muted";
    span.textContent = "No channels found. Connect one in Postiz first.";
    box.appendChild(span);
    return;
  }
  for (const channel of state.channels) {
    const label = document.createElement("label");
    label.className = "channel";
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.value = channel.id;
    checkbox.checked = true;
    const name = document.createElement("span");
    name.textContent = channel.name || channel.profile || "Account";
    const platform = document.createElement("span");
    platform.className = "platform";
    platform.textContent = channel.identifier;
    label.append(checkbox, name, platform);
    box.appendChild(label);
  }
}

async function publish() {
  const integrationIds = [...$("channelList").querySelectorAll("input:checked")].map((i) => i.value);
  const clipIds = [...state.selected];
  if (!clipIds.length) return alert("Select at least one clip.");
  if (!integrationIds.length) return alert("Select at least one Postiz channel.");

  const mode = $("mode").value;
  let date = null;
  if (mode === "schedule") {
    if (!$("scheduledAt").value) return alert("Pick a date and time for scheduling.");
    date = new Date($("scheduledAt").value).toISOString();
  }

  const btn = $("publishBtn");
  btn.disabled = true;
  btn.innerHTML = "Publishing…";
  $("publishResults").innerHTML = "";
  clearConsole();

  try {
    const started = await api("/api/publish", {
      method: "POST",
      body: JSON.stringify({
        job_id: state.genResult.job_id,
        clip_ids: clipIds,
        integration_ids: integrationIds,
        caption: $("caption").value,
        mode,
        date,
      }),
    });
    pollJob(started.job_id, (job) => {
      btn.disabled = false;
      btn.innerHTML = 'Publish selected <span>→</span>';
      if (job.status === "error") appendLog([`FAILED: ${job.error}`]);
      renderPublishResults(job.result);
      refreshJobs();
    });
  } catch (err) {
    btn.disabled = false;
    btn.innerHTML = 'Publish selected <span>→</span>';
    alert(err.message);
  }
}

function renderPublishResults(result) {
  const box = $("publishResults");
  box.innerHTML = "";
  for (const item of result?.results || []) {
    const row = document.createElement("div");
    row.className = "result-line " + (item.status === "created" ? "ok" : "bad");
    row.textContent =
      item.status === "created"
        ? `${item.clip_id} → ${item.channels.join(", ")} · created`
        : `${item.clip_id} → ${item.error}`;
    box.appendChild(row);
  }
}

/* ---------- recent jobs ---------- */

async function refreshJobs() {
  try {
    const data = await api("/api/jobs");
    const box = $("jobList");
    box.innerHTML = "";
    if (!data.jobs.length) {
      const span = document.createElement("span");
      span.className = "muted";
      span.textContent = "No jobs yet.";
      box.appendChild(span);
      return;
    }
    for (const job of data.jobs.slice(0, 6)) {
      const row = document.createElement("div");
      row.className = "job-item " + job.status;
      const label = document.createElement("b");
      label.textContent = `${job.kind} · ${job.id}`;
      const status = document.createElement("span");
      status.textContent = `${job.status} ${job.progress}%`;
      row.append(label, status);
      box.appendChild(row);
    }
  } catch (_) { /* offline — ignore */ }
}

/* ---------- wiring ---------- */

$("postizKey").addEventListener("input", () => { state.keyDirty = true; });
$("hfToken").addEventListener("input", () => { state.hfDirty = true; });
$("stitchKey").addEventListener("input", () => { state.stitchKeyDirty = true; });
$("saveConfig").addEventListener("click", saveConfig);
$("testStitch").addEventListener("click", testStitch);
$("thumbPreset").addEventListener("change", () => {
  $("thumbPrompt").value = THUMB_PRESETS[$("thumbPreset").value] || "";
});
$("generateThumb").addEventListener("click", generateThumbnail);
$("prepareOpenMotion").addEventListener("click", prepareOpenMotion);
$("thumbPrompt").value = THUMB_PRESETS.hook;
$("fetchInfo").addEventListener("click", fetchInfo);
$("generateBtn").addEventListener("click", generate);
$("selectAll").addEventListener("click", () => setAllClips(true));
$("selectNone").addEventListener("click", () => setAllClips(false));
$("publishBtn").addEventListener("click", publish);
$("testVoiceStudio").addEventListener("click", testVoiceStudio);
$("generateSpeech").addEventListener("click", generateSpeech);
$("renderMotion").addEventListener("click", renderMotion);
$("testFilmcraft").addEventListener("click", testFilmcraft);
$("assembleBtn").addEventListener("click", assembleFinal);
$("mode").addEventListener("change", () => {
  $("scheduledAt").classList.toggle("hidden", $("mode").value !== "schedule");
});
$("vertical").addEventListener("change", () => {
  $("resizeRow").classList.toggle("hidden", !$("vertical").checked);
});
$("videoUrl").addEventListener("keydown", (e) => {
  if (e.key === "Enter") fetchInfo();
});

loadConfig().catch((err) => console.error(err));
setInterval(refreshJobs, 8000);
