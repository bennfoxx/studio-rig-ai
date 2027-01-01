/* Studio Rig AI — Tactile Pro-Audio Console & 2-Way AbletonOSC Controller */

const UNITY_VOL = 0.85;
const VALID_VIEWS = ["session", "hud", "patch", "manuals"];

const state = {
  view: "session",
  session: {
    synced: false,
    osc_reachable: false,
    dry_run: true,
    active_preset: "full_band",
    song: {
      tempo: 130.0,
      is_playing: false,
      record_mode: false,
      session_record: false,
      metronome: true,
      loop: false,
      count_in: 2,
      time_signature: "4/4",
    },
    scenes: [
      { index: 0, name: "1 · Groove" },
      { index: 1, name: "2 · Verse" },
      { index: 2, name: "3 · Chorus" },
      { index: 3, name: "4 · Takes" },
    ],
    tracks: [],
    presets: [],
  },
  step: 0,
  bar: 1,
  clockTimer: 0,
  vuTimer: 0,
  pollTimer: 0,
  pollInFlight: false,
  pollIntervalMs: 1500,
  diagTimer: 0,
  diagInFlight: false,
  statusTimer: 0,
  draggingTrackIdx: null,
  panningTrackIdx: null,
  selectedTrackIdx: 0,
  volThrottleTimers: new Map(),
  panThrottleTimers: new Map(),
  renamingTrackIdx: null,
  diagnostics: null,
  loopState: { 1: "idle", 2: "idle" },
  mlPatch: 1,
  rcMemory: 1,
  cableFilter: "all",
  knobs: { 43: 90, 44: 24, 24: 40, 30: 64 },
  drumBars: 2,
  drumNotes: new Set([
    "36:0", "36:8", "36:10", "36:16", "36:24", "36:26",
    "38:4", "38:12", "38:20", "38:28",
    "42:0", "42:2", "42:4", "42:6", "42:8", "42:10", "42:12", "42:14",
    "42:16", "42:18", "42:20", "42:22", "42:24", "42:26", "42:28", "42:30",
  ]),
  index: null,
  midiSpecs: null,
  selectedDevice: "all",
  askMode: "search",
  bridgeOnline: false,
  bridgeStatus: null,
  midiAccess: null,
  selectedOutId: "",
  midiLogLines: [],
  vKeyHeld: false,
  mic: {
    devices: [],
    selectedDeviceId: "",
    selectedLabel: "",
    userPicked: false,
    stream: null,
    streamDeviceId: "",
    audioCtx: null,
    sourceNode: null,
    analyserNode: null,
    processorNode: null,
    silentGain: null,
    meterRaf: 0,
    handsFreeArmed: false,
    handsFreeSpeaking: false,
    handsFreeChunks: [],
    handsFreeSampleCount: 0,
    handsFreeSilenceMs: 0,
    preRollChunks: [],
    preRollSamples: 0,
    pttActive: false,
    pttChunks: [],
    pttSampleCount: 0,
    pttSpeechRec: null,
    pttFallbackTranscript: "",
    pttSpeechEndedPromise: null,
    drumRecActive: false,
    drumRecChunks: [],
    drumRecSampleCount: 0,
    drumRecTargetSamples: 0,
    drumRecResolve: null,
    inFlight: false,
  },
};

const qs = (s) => document.querySelector(s);
const qsa = (s) => Array.from(document.querySelectorAll(s));
const escHtml = (s) =>
  String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

function volToDbLabel(vol) {
  const v = Math.max(0, Math.min(1, Number(vol) || 0));
  if (v <= 0.001) return "-inf";
  let db;
  if (v >= UNITY_VOL) {
    db = ((v - UNITY_VOL) / (1 - UNITY_VOL)) * 6.0;
  } else {
    db = 20.0 * Math.log10(v / UNITY_VOL) * 1.45;
  }
  if (db <= -69.5) return "-inf";
  return `${db >= 0.05 ? "+" : ""}${db.toFixed(1)} dB`;
}

function toast(msg) {
  const el = qs("#toast-line");
  if (el) el.textContent = msg;
}

function highlight(text, terms) {
  let safe = escHtml(text);
  for (const t of terms) {
    if (t.length < 2) continue;
    safe = safe.replace(new RegExp(`(${t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")})`, "gi"), "<mark>$1</mark>");
  }
  return safe;
}

function formatInlineMarkdown(raw) {
  return escHtml(raw)
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
}

function renderAdvisorMarkdown(text) {
  const parts = [];
  let inList = false;
  for (const line of String(text || "").split(/\r?\n/)) {
    const t = line.trim();
    if (!t) {
      if (inList) { parts.push("</ul>"); inList = false; }
      continue;
    }
    const m = t.match(/^(?:[-*]|\d+\.)\s+(.+)$/);
    if (m) {
      if (!inList) { parts.push("<ul>"); inList = true; }
      parts.push(`<li>${formatInlineMarkdown(m[1])}</li>`);
    } else {
      if (inList) { parts.push("</ul>"); inList = false; }
      parts.push(`<p>${formatInlineMarkdown(t)}</p>`);
    }
  }
  if (inList) parts.push("</ul>");
  return parts.join("");
}

// ---------------------------------------------------------------------------
// View Routing (Hash-Aware) & I/O Drawer
// ---------------------------------------------------------------------------

function switchView(viewName, updateHash = true) {
  const next = VALID_VIEWS.includes(viewName) ? viewName : "session";
  state.view = next;
  qsa(".seg-btn").forEach((b) => {
    const active = b.dataset.view === next;
    b.classList.toggle("active", active);
    b.setAttribute("aria-selected", String(active));
  });
  qsa(".view").forEach((v) => v.classList.toggle("active", v.id === `view-${next}`));
  if (updateHash && location.hash !== `#${next}`) {
    history.replaceState(null, "", `#${next}`);
  }
  requestAnimationFrame(() => {
    if (next === "patch") drawPatchCables();
    if (next === "hud") updateClockVisuals();
  });
}

function openIoDrawer() {
  qs("#io-backdrop").classList.remove("hidden");
  qs("#io-drawer").classList.remove("hidden");
  refreshAudioInputDevices();
}

function closeIoDrawer() {
  qs("#io-backdrop").classList.add("hidden");
  qs("#io-drawer").classList.add("hidden");
}

// ---------------------------------------------------------------------------
// Two-Way Ableton Session API & Rendering
// ---------------------------------------------------------------------------

function applySessionState(payload) {
  if (!payload || !payload.ok) return;
  const prevTracks = new Map(state.session.tracks.map((t) => [t.index, t]));
  const nextTracks = (payload.tracks || []).map((t) => {
    if (prevTracks.has(t.index)) {
      const prev = prevTracks.get(t.index);
      const patched = { ...t };
      if (state.draggingTrackIdx === t.index) {
        patched.volume = prev.volume;
        patched.volume_db = prev.volume_db;
      }
      if (state.panningTrackIdx === t.index) {
        patched.panning = prev.panning;
      }
      return patched;
    }
    return t;
  });

  const wasReachable = Boolean(state.session.osc_reachable);
  state.session = {
    synced: Boolean(payload.synced),
    osc_reachable: Boolean(payload.osc_reachable),
    ableton_version: payload.ableton_version || null,
    dry_run: Boolean(payload.dry_run),
    active_preset: payload.active_preset || null,
    song: { ...state.session.song, ...(payload.song || {}) },
    scenes: payload.scenes || state.session.scenes,
    tracks: nextTracks,
    presets: payload.presets || state.session.presets,
  };

  syncConnectionPill();
  syncDiagBannerVisibility();
  if (wasReachable !== state.session.osc_reachable) {
    rescheduleAbletonPolling();
    if (!state.session.osc_reachable) fetchAbletonDiagnostics();
  }
  syncTransportUi();
  renderPresets();
  if (
    state.renamingTrackIdx === null &&
    state.draggingTrackIdx === null &&
    state.panningTrackIdx === null
  ) {
    renderConsole();
  } else {
    syncTrackButtonsOnly();
    updateLiveMetersOnly();
  }
  renderHudArmStrip();
  syncClockTimer();
}

function panToLabel(pan) {
  const p = Number(pan) || 0;
  if (Math.abs(p) < 0.025) return "C";
  const pct = Math.round(Math.abs(p) * 50);
  return p < 0 ? `${pct}L` : `${pct}R`;
}

function syncDiagBannerVisibility() {
  const banner = qs("#ableton-diag-banner");
  if (!banner) return;
  if (state.session.osc_reachable) {
    banner.classList.add("hidden");
  } else {
    banner.classList.remove("hidden");
  }
}

function renderDiagnosticsBanner(diag) {
  if (!diag || !diag.ok) return;
  state.diagnostics = diag;
  const headline = qs("#diag-headline");
  const chipsEl = qs("#diag-chips");
  const stepsEl = qs("#diag-steps");
  const logEl = qs("#diag-log");
  if (headline) headline.textContent = diag.headline || "Ableton Live offline";
  if (chipsEl) {
    const chips = [
      { label: diag.primary_app ? `APP: ${diag.primary_app.replace(".app", "")}` : "APP: MISSING", cls: diag.primary_app ? "ok" : "bad" },
      { label: diag.script_installed ? "ABLETONOSC: OK" : "ABLETONOSC: MISSING", cls: diag.script_installed ? "ok" : "bad" },
      { label: diag.ableton_running ? "LIVE: RUNNING" : "LIVE: CLOSED", cls: diag.ableton_running ? "ok" : "warn" },
      {
        label: diag.connected ? "UDP 11000: LIVE" : diag.udp_11000_listening === true ? "UDP 11000: OPEN" : "UDP 11000: OFF",
        cls: diag.connected ? "ok" : diag.udp_11000_listening === true ? "warn" : "bad",
      },
    ];
    chipsEl.innerHTML = chips.map((c) => `<span class="diag-chip ${c.cls}">${escHtml(c.label)}</span>`).join("");
  }
  if (stepsEl) {
    stepsEl.innerHTML = (diag.steps || []).map((s) => `<li>${escHtml(s)}</li>`).join("");
  }
  if (logEl) {
    const errLine = diag.last_osc_error || (diag.osc_log_tail && diag.osc_log_tail[diag.osc_log_tail.length - 1]) || (diag.live_log_errors && diag.live_log_errors[diag.live_log_errors.length - 1]) || "";
    if (errLine) {
      logEl.textContent = errLine;
      logEl.classList.remove("hidden");
    } else {
      logEl.classList.add("hidden");
    }
  }
  syncDiagBannerVisibility();
}

async function fetchAbletonDiagnostics() {
  if (state.diagInFlight) return;
  state.diagInFlight = true;
  try {
    const res = await fetch("/api/ableton/diagnostics", { cache: "no-store" });
    if (!res.ok) return;
    const data = await res.json();
    renderDiagnosticsBanner(data);
  } catch {
    // Bridge unreachable.
  } finally {
    state.diagInFlight = false;
  }
}

async function openAbletonLive(buildRig = false) {
  const btn = qs("#btn-diag-open-ableton");
  if (btn) { btn.disabled = true; btn.textContent = "OPENING…"; }
  toast("Launching Ableton Live and waiting for AbletonOSC (UDP 11000)…");
  try {
    const res = await fetch("/api/ableton/launch", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ use_template: true, wait_for_osc: true, build_rig: Boolean(buildRig) }),
    });
    const data = await res.json();
    if (data.diagnostics) renderDiagnosticsBanner(data.diagnostics);
    if (data.state) applySessionState(data.state);
    if (!res.ok || !data.ok) {
      toast(`Could not open Ableton Live: ${data.launch?.error || data.error || "Unknown error"}`);
      return;
    }
    if (data.launch && data.launch.osc_reachable) {
      toast(`Ableton Live ${data.launch.ableton_version || ""} connected 1:1!`);
    } else {
      toast(`Opened ${data.launch?.app || "Ableton Live"}. Select Control Surface = AbletonOSC if prompted.`);
    }
  } catch (err) {
    toast(`Launch failed: ${err.message}`);
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = "OPEN ABLETON"; }
  }
}

async function startNewAbletonSession(forceClear = false) {
  const btns = [qs("#btn-new-session"), qs("#btn-diag-new-session")].filter(Boolean);
  btns.forEach((b) => { b.disabled = true; });
  toast("Starting new 9-track Ableton Live session…");
  try {
    const res = await fetch("/api/ableton/new-session", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        preset: state.session.active_preset || "full_band",
        force_clear: Boolean(forceClear),
        allow_shadow: true,
      }),
    });
    const data = await res.json();
    if (data.diagnostics) renderDiagnosticsBanner(data.diagnostics);
    if (data.state) applySessionState(data.state);

    if (data.needs_confirm && !forceClear) {
      const ok = window.confirm(
        `Your current Ableton Live Set has ${data.clip_count} clip(s).\n\n` +
        `Clear all tracks and start a fresh 9-track Model 12 session?\n` +
        `(Undoable with Cmd+Z in Ableton.)`
      );
      if (ok) {
        btns.forEach((b) => { b.disabled = false; });
        return startNewAbletonSession(true);
      }
      toast("New session cancelled — current clips kept.");
      return;
    }

    if (!data.osc_reachable && data.launched) {
      toast("Ableton Live opened, waiting for Control Surface = AbletonOSC. See banner above.");
      return;
    }
    if (!res.ok || !data.ok) {
      toast(`New session failed: ${data.error || `HTTP ${res.status}`}`);
      return;
    }
    toast(
      data.live
        ? "Fresh 9-track Model 12 session ready in Ableton Live (Monitor OFF on Ch 1–10)."
        : "Shadow session reset to 9 Model 12 tracks (open Ableton to sync live)."
    );
  } catch (err) {
    toast(`New session error: ${err.message}`);
  } finally {
    btns.forEach((b) => { b.disabled = false; });
  }
}

async function installOrRepairAbletonOsc() {
  const btn = qs("#btn-diag-install-osc");
  if (btn) { btn.disabled = true; btn.textContent = "INSTALLING…"; }
  toast("Installing / repairing AbletonOSC Remote Script…");
  try {
    const res = await fetch("/api/ableton/install-osc", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({}),
    });
    const data = await res.json();
    if (data.diagnostics) renderDiagnosticsBanner(data.diagnostics);
    if (!res.ok || !data.ok) {
      toast(`AbletonOSC install failed: ${data.error || `HTTP ${res.status}`}`);
      return;
    }
    toast(data.message || "AbletonOSC installed. Restart Ableton Live if it is open.");
  } catch (err) {
    toast(`Install error: ${err.message}`);
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = "INSTALL / REPAIR ABLETONOSC"; }
  }
}

async function testAbletonLink() {
  const btn = qs("#btn-diag-test-osc");
  if (btn) btn.disabled = true;
  try {
    const res = await fetch("/api/ableton/test", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({}),
    });
    const data = await res.json();
    if (data.diagnostics) renderDiagnosticsBanner(data.diagnostics);
    if (data.state) applySessionState(data.state);
    if (data.ok) {
      toast(`AbletonOSC 1:1 link confirmed (Live ${data.test?.version || ""}) — check Live status bar.`);
    } else {
      toast(`AbletonOSC not responding yet: ${data.diagnostics?.headline || "check banner steps"}`);
    }
  } catch (err) {
    toast(`Link test failed: ${err.message}`);
  } finally {
    if (btn) btn.disabled = false;
  }
}

function rescheduleAbletonPolling() {
  const desired = state.session.osc_reachable ? 450 : 1500;
  if (state.pollTimer && state.pollIntervalMs === desired) return;
  if (state.pollTimer) clearInterval(state.pollTimer);
  state.pollIntervalMs = desired;
  state.pollTimer = setInterval(fetchAbletonState, desired);
}

function updateLiveMetersOnly() {
  if (!state.session.osc_reachable) return;
  state.session.tracks.forEach((t) => {
    const lEl = qs(`#vu-${t.index}-l`);
    const rEl = qs(`#vu-${t.index}-r`);
    if (!lEl || !rEl) return;
    const ml = Math.max(0, Math.min(1, Number(t.meter_left) || 0));
    const mr = Math.max(0, Math.min(1, Number(t.meter_right) || 0));
    lEl.style.height = `${Math.round(Math.min(1, Math.pow(ml, 0.65)) * 98)}%`;
    rEl.style.height = `${Math.round(Math.min(1, Math.pow(mr, 0.65)) * 98)}%`;
  });
}

function syncConnectionPill() {
  const pill = qs("#conn-pill");
  if (!pill) return;
  if (state.session.osc_reachable) {
    const ver = state.session.ableton_version ? ` ${state.session.ableton_version}` : "";
    pill.className = "status-tag live";
    pill.title = `Ableton Live${ver} connected 1:1 via AbletonOSC — click to test link`;
    pill.innerHTML = `<i class="led green"></i><span id="conn-label">LIVE 1:1</span>`;
  } else {
    pill.className = "status-tag offline";
    pill.title = "Ableton Live Offline — click to test link or view diagnostics";
    pill.innerHTML = `<i class="led red"></i><span id="conn-label">OFFLINE</span>`;
  }
}

function syncTransportUi() {
  const song = state.session.song;
  const bpmInput = qs("#tb-bpm-input");
  if (bpmInput && document.activeElement !== bpmInput) {
    bpmInput.value = Number(song.tempo || 130).toFixed(2);
  }
  const cntSel = qs("#cnt-select");
  if (cntSel && document.activeElement !== cntSel) {
    cntSel.value = String(song.count_in ?? 2);
  }
  qs("#tr-play").classList.toggle("active", Boolean(song.is_playing));
  qs("#tr-rec").classList.toggle("active", Boolean(song.record_mode));
  qs("#tr-session-rec").classList.toggle("active", Boolean(song.session_record));
  qs("#tr-loop").classList.toggle("active", Boolean(song.loop));
  qs("#tr-click").classList.toggle("active", Boolean(song.metronome));
  qs("#hud-play").classList.toggle("active", Boolean(song.is_playing));
  qs("#hud-rec").classList.toggle("active", Boolean(song.record_mode || song.session_record));

  const patchBadge = qs("#patch-bpm-badge");
  if (patchBadge) patchBadge.textContent = `${Number(song.tempo || 130).toFixed(2)} BPM · ${song.time_signature || "4/4"}`;

  const armedCount = state.session.tracks.filter((t) => t.arm).length;
  const monOffCount = state.session.tracks.filter((t) => t.kind === "audio" && t.monitoring_state === 2).length;
  const audioCount = state.session.tracks.filter((t) => t.kind === "audio").length;
  const modeTag = state.session.osc_reachable ? "Live Sync" : "Shadow Rig";
  const stEl = qs("#rig-status-text");
  if (stEl) {
    stEl.textContent = `${armedCount} armed · Mon OFF ${monOffCount}/${audioCount} · ${modeTag}`;
  }
  updateClockVisuals();
}

function renderPresets() {
  const bar = qs("#preset-bar");
  if (!bar) return;
  const presets = state.session.presets || [];
  bar.innerHTML = presets
    .map(
      (p) =>
        `<button class="preset-btn ${state.session.active_preset === p.id ? "active" : ""}" data-preset="${escHtml(p.id)}">${escHtml(p.label)}</button>`
    )
    .join("");
  bar.querySelectorAll(".preset-btn").forEach((btn) => {
    btn.addEventListener("click", () => applyPreset(btn.dataset.preset));
  });
}

function renderConsole() {
  const el = qs("#session-console");
  if (!el) return;
  const scenes = state.session.scenes || [];
  const tracks = state.session.tracks || [];

  const trackHtml = tracks
    .map((t) => {
      const volPct = Math.round(Math.max(0, Math.min(1, Number(t.volume) || 0)) * 100);
      const mon = Number(t.monitoring_state ?? 2);
      const clipsHtml = scenes
        .map((sc) => {
          const slot = (t.clips && t.clips[sc.index]) || { index: sc.index, has_clip: false, is_playing: false, is_triggered: false, is_recording: false, name: "", color: null };
          const cls = [
            "clip-slot",
            slot.has_clip ? "has-clip" : "",
            slot.is_triggered ? "triggered" : "",
            slot.is_playing ? "playing" : "",
            slot.is_recording ? "recording" : "",
            !slot.has_clip && t.arm ? "arm-ready" : "",
          ]
            .filter(Boolean)
            .join(" ");
          const label = slot.is_recording ? "REC" : slot.has_clip ? (slot.name || `Clip ${sc.index + 1}`) : (t.arm ? "Rec" : "—");
          const colorStyle = slot.has_clip && slot.color ? ` style="box-shadow: inset 3px 0 0 ${escHtml(slot.color)}"` : "";
          const tip = slot.has_clip
            ? "Launch clip · Alt-click / Right-click to delete clip"
            : (t.arm ? "Record clip" : "Empty slot");
          return `<button class="${cls}"${colorStyle} data-fire-track="${t.index}" data-fire-slot="${sc.index}" data-has-clip="${slot.has_clip ? "1" : "0"}" title="${tip}">
            <span class="clip-dot"></span>
            <span class="clip-slot-label">${escHtml(label)}</span>
          </button>`;
        })
        .join("");

      const subCls = t.sub_role === "lock" ? "bus-tag lock" : t.sub_role === "on" ? "bus-tag on" : "bus-tag";
      const subTxt = t.sub_role === "lock" ? "SUB 0" : t.sub_role === "na" ? (t.kind === "group" ? "GRP" : "MIDI") : "SUB";
      const auxCls = t.aux1_role === "lock" ? "bus-tag lock" : t.aux1_role === "on" ? "bus-tag on" : "bus-tag";
      const auxTxt = t.aux1_role === "lock" ? "AUX 0" : t.aux1_role === "na" ? (t.role_id === "midi_drums" ? "DRUM" : "—") : "AUX1";
      const availChans = Array.isArray(t.available_input_routing_channels) ? t.available_input_routing_channels : [];
      const curCh = t.input_routing_channel || t.ext_in || "";
      let ioControlHtml;
      if (t.kind === "group") {
        ioControlHtml = `<span class="strip-io">GRP</span>`;
      } else if (availChans.length > 0 && state.session.osc_reachable) {
        const opts = availChans.includes(curCh) || !curCh ? availChans : [curCh, ...availChans];
        ioControlHtml = `<select class="strip-io-select" data-io-track="${t.index}" title="Input routing channel" aria-label="Input routing for ${escHtml(t.name)}">${opts
          .map((ch) => `<option value="${escHtml(ch)}" ${ch === curCh ? "selected" : ""}>${escHtml(ch)}</option>`)
          .join("")}</select>`;
      } else {
        const ioBadge = t.kind === "midi" ? "MIDI" : `IN ${curCh || t.index + 1}`;
        ioControlHtml = `<span class="strip-io">${escHtml(ioBadge)}</span>`;
      }
      const isSelected = state.selectedTrackIdx === t.index;
      const layerTag = Number(t.layer || 1) > 1 ? `<span class="strip-layer-tag">L${Number(t.layer)}</span>` : "";
      const panVal = Math.max(-1, Math.min(1, Number(t.panning) || 0));
      const panLeftPct = panVal < 0 ? 50 + panVal * 50 : 50;
      const panWidthPct = Math.abs(panVal) * 50;
      const canArm = t.can_be_armed !== false && t.kind !== "group";

      return `<article class="track-strip ${t.arm ? "is-armed" : ""} ${t.mute ? "is-muted" : ""} ${isSelected ? "is-selected" : ""}" data-track-idx="${t.index}">
        <header class="strip-cap" style="background:${escHtml(t.color || "#5c667a")}">
          <div class="strip-cap-top">
            <span class="strip-ch">${escHtml(t.short || `TRK ${t.index + 1}`)}${layerTag ? " " + layerTag : ""}</span>
            <div class="strip-cap-right">
              ${ioControlHtml}
              <button class="strip-dup-btn" data-dup-track="${t.index}" title="Duplicate ${escHtml(t.name)} (Shift-click to include clips)" aria-label="Duplicate ${escHtml(t.name)}">
                <svg viewBox="0 0 12 12" aria-hidden="true"><rect x="1.5" y="1.5" width="6" height="6" rx="1" fill="none" stroke="currentColor" stroke-width="1.2"/><path d="M4.5 9.5h5a1 1 0 0 0 1-1v-5M6.5 4.5h-4M4.5 2.5v4" fill="none" stroke="currentColor" stroke-width="1.2" stroke-linecap="round"/></svg>
              </button>
              <button class="strip-del-btn" data-del-track="${t.index}" title="Delete ${escHtml(t.name)}" aria-label="Delete ${escHtml(t.name)}">&times;</button>
            </div>
          </div>
          <div class="strip-name" data-rename-idx="${t.index}" title="Double-click to rename (1:1 with Ableton)">${escHtml(t.name)}</div>
        </header>

        <div class="clip-stack">${clipsHtml}</div>

        <button class="strip-stop-btn" data-stop-track="${t.index}" title="Stop clips on ${escHtml(t.name)}">
          <svg viewBox="0 0 8 8" aria-hidden="true"><rect x="1" y="1" width="6" height="6" rx="0.8" fill="currentColor"/></svg>
          <span>STOP</span>
        </button>

        <div class="mon-seg" role="group" aria-label="Monitoring state for ${escHtml(t.name)}">
          <button class="mon-btn m-in ${mon === 0 ? "active" : ""}" data-mon-track="${t.index}" data-mon-val="0"${t.kind === "group" ? " disabled" : ""}>IN</button>
          <button class="mon-btn m-auto ${mon === 1 ? "active" : ""}" data-mon-track="${t.index}" data-mon-val="1"${t.kind === "group" ? " disabled" : ""}>AUTO</button>
          <button class="mon-btn m-off ${mon === 2 ? "active" : ""}" data-mon-track="${t.index}" data-mon-val="2"${t.kind === "group" ? " disabled" : ""}>OFF</button>
        </div>

        <div class="fader-well">
          <div class="db-scale"><span>+6</span><span>0</span><span>-6</span><span>-12</span><span>-24</span><span>-48</span></div>
          <div class="fader-track" data-fader-track="${t.index}" title="Drag to adjust volume · Double-click for 0.0 dB">
            <div class="fader-groove"></div>
            <div class="fader-unity" style="bottom:85%"></div>
            <div class="fader-cap" id="fc-${t.index}" style="bottom:${volPct}%"></div>
          </div>
          <div class="vu-pair" aria-hidden="true">
            <div class="vu-col"><div class="vu-fill" id="vu-${t.index}-l"></div></div>
            <div class="vu-col"><div class="vu-fill" id="vu-${t.index}-r"></div></div>
          </div>
        </div>

        <div class="db-readout" id="db-${t.index}">${escHtml(volToDbLabel(t.volume))}</div>

        <div class="pan-bar" data-pan-track="${t.index}" title="Drag to pan · Double-click to center">
          <div class="pan-center-tick"></div>
          <div class="pan-fill" id="pf-${t.index}" style="left:${panLeftPct.toFixed(1)}%;width:${panWidthPct.toFixed(1)}%"></div>
          <span class="pan-label" id="pl-${t.index}">${escHtml(panToLabel(panVal))}</span>
        </div>

        <div class="bus-row">
          <span class="${subCls}">${subTxt}</span>
          <span class="${auxCls}">${auxTxt}</span>
        </div>

        <div class="msr-row">
          <button class="msr-btn m ${t.mute ? "active" : ""}" data-toggle-prop="mute" data-track-idx="${t.index}" title="Mute">M</button>
          <button class="msr-btn s ${t.solo ? "active" : ""}" data-toggle-prop="solo" data-track-idx="${t.index}" title="Solo">S</button>
          <button class="msr-btn r ${t.arm ? "active" : ""}" data-toggle-prop="arm" data-track-idx="${t.index}" title="Record Arm"${canArm ? "" : " disabled"}>R</button>
        </div>
      </article>`;
    })
    .join("");

  const scenesHtml = scenes
    .map(
      (sc) => `<button class="scene-btn" data-fire-scene="${sc.index}" title="Launch Scene ${sc.index + 1} · Double-click to rename">
        <span>${escHtml(sc.name)}</span>
        <svg viewBox="0 0 12 12" aria-hidden="true"><path d="M2.5 1.8v8.4L10 6z" fill="currentColor"/></svg>
      </button>`
    )
    .join("");

  const masterHtml = `<aside class="scene-col" aria-label="Master scenes">
    <div class="scene-cap">
      <strong>SCENES</strong>
      <span>SESSION MASTER</span>
    </div>
    <div class="scene-list">${scenesHtml}
      <button class="btn-sm scene-add-btn" id="master-add-scene" type="button">+ SCENE</button>
    </div>
    <div class="scene-meta">
      <div>48 kHz &middot; 24-bit</div>
      <div>PRE-COMP USB</div>
      <div>+48V LOCKED OFF</div>
      <div>9/10 SUB &amp; AUX 0</div>
      <div>CH 7 MONO / L</div>
    </div>
    <div class="scene-foot">
      <button class="btn-sm" id="master-stop-clips">STOP ALL</button>
      <button class="btn-sm accent" id="master-sess-rec">OVR / REC</button>
    </div>
  </aside>`;

  el.innerHTML = trackHtml + masterHtml;
  const drumMetaEl = qs(".mod-drum .deck-meta");
  if (drumMetaEl) drumMetaEl.textContent = `TRK ${getDrumTrackIndex() + 1} · CLIP 1`;
  bindConsoleEvents(el);
}

function getDrumTrackIndex() {
  const found = (state.session.tracks || []).find((t) => t.role_id === "midi_drums");
  return found ? Number(found.index) : 8;
}

async function duplicateTrack(trackIdx, includeClips = false) {
  const idx = Math.max(0, Math.min(Math.max(0, state.session.tracks.length - 1), Number(trackIdx ?? state.selectedTrackIdx ?? 0)));
  try {
    const res = await fetch("/api/ableton/track", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: "duplicate", track_index: idx, include_clips: Boolean(includeClips) }),
    });
    const data = await res.json();
    if (!res.ok || !data.ok) throw new Error(data.error || `HTTP ${res.status}`);
    if (typeof data.created_index === "number") state.selectedTrackIdx = data.created_index;
    if (data.state) applySessionState(data.state);
    const created = (data.state && data.state.tracks && data.state.tracks[data.created_index]) || null;
    const routingInfo = created ? (created.kind === "midi" ? "MIDI" : `IN ${created.input_routing_channel || created.ext_in}`) : "";
    const monInfo = created && created.kind === "audio" ? ` · Mon ${created.monitoring_state === 2 ? "OFF" : created.monitoring_state === 1 ? "AUTO" : "IN"}` : "";
    toast(`Created "${data.created_name}" (${routingInfo}${monInfo}${includeClips ? " · Clips copied" : ""})`);
    pulseActivityBar(data.created_index || 0, "#1ca3d8");
  } catch (err) {
    toast(`Duplicate failed: ${err.message}`);
  }
}

function syncTrackButtonsOnly() {
  state.session.tracks.forEach((t) => {
    const strip = qs(`.track-strip[data-track-idx="${t.index}"]`);
    if (!strip) return;
    strip.classList.toggle("is-armed", Boolean(t.arm));
    strip.classList.toggle("is-muted", Boolean(t.mute));
    strip.querySelector('[data-toggle-prop="mute"]')?.classList.toggle("active", Boolean(t.mute));
    strip.querySelector('[data-toggle-prop="solo"]')?.classList.toggle("active", Boolean(t.solo));
    strip.querySelector('[data-toggle-prop="arm"]')?.classList.toggle("active", Boolean(t.arm));
  });
}

function bindConsoleEvents(root) {
  // Track selection (for Cmd+D and toolbar DUP TRACK)
  root.querySelectorAll(".track-strip").forEach((strip) => {
    strip.addEventListener("pointerdown", () => {
      const idx = Number(strip.dataset.trackIdx);
      if (Number.isNaN(idx)) return;
      state.selectedTrackIdx = idx;
      root.querySelectorAll(".track-strip").forEach((s) => s.classList.toggle("is-selected", s === strip));
    });
  });

  // Per-strip Duplicate Track button
  root.querySelectorAll("[data-dup-track]").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      duplicateTrack(Number(btn.dataset.dupTrack), e.shiftKey);
    });
  });

  // Per-strip Delete Track button
  root.querySelectorAll("[data-del-track]").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      const idx = Number(btn.dataset.delTrack);
      const track = state.session.tracks.find((t) => t.index === idx);
      if (!track) return;
      if (state.session.tracks.length <= 1) {
        toast("Cannot delete the last remaining track.");
        return;
      }
      if (!window.confirm(`Delete track "${track.name}"? (Undoable with Cmd+Z in Ableton.)`)) return;
      sendTrackUpdate({ action: "delete", track_index: idx });
      toast(`Deleted "${track.name}"`);
    });
  });

  // Live per-strip input routing dropdown
  root.querySelectorAll("[data-io-track]").forEach((sel) => {
    sel.addEventListener("change", (e) => {
      e.stopPropagation();
      const idx = Number(sel.dataset.ioTrack);
      sendTrackUpdate({ action: "set", track_index: idx, input_routing_channel: sel.value });
      toast(`Track ${idx + 1} input routed to ${sel.value}`);
    });
    sel.addEventListener("pointerdown", (e) => e.stopPropagation());
  });

  // M / S / R toggles
  root.querySelectorAll("[data-toggle-prop]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const idx = Number(btn.dataset.trackIdx);
      const prop = btn.dataset.toggleProp;
      const track = state.session.tracks.find((t) => t.index === idx);
      if (!track) return;
      const next = !track[prop];
      track[prop] = next;
      syncTrackButtonsOnly();
      syncTransportUi();
      renderHudArmStrip();
      sendTrackUpdate({ action: "set", track_index: idx, [prop]: next });
      pulseActivityBar(idx, prop === "arm" ? "#d93b33" : prop === "mute" ? "#e0a319" : "#2f7de8");
    });
  });

  // Monitor 3-state selector
  root.querySelectorAll("[data-mon-track]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const idx = Number(btn.dataset.monTrack);
      const val = Number(btn.dataset.monVal);
      const track = state.session.tracks.find((t) => t.index === idx);
      if (!track) return;
      track.monitoring_state = val;
      btn.parentElement.querySelectorAll(".mon-btn").forEach((b) => b.classList.toggle("active", b === btn));
      syncTransportUi();
      sendTrackUpdate({ action: "set", track_index: idx, monitoring_state: val });
      const label = val === 0 ? "IN" : val === 1 ? "AUTO" : "OFF";
      toast(`${track.name}: Monitor ${label}`);
    });
  });

  // Clip slot launch/record (Alt-click or right-click deletes existing clip / stops slot)
  root.querySelectorAll("[data-fire-track]").forEach((btn) => {
    const deleteOrStop = (e) => {
      e.preventDefault();
      const tIdx = Number(btn.dataset.fireTrack);
      const sIdx = Number(btn.dataset.fireSlot);
      if (btn.dataset.hasClip === "1") {
        sendTransport({ action: "delete_clip", track_index: tIdx, clip_slot: sIdx });
        toast(`Deleted clip on Track ${tIdx + 1}, Scene ${sIdx + 1}`);
      } else {
        sendTransport({ action: "stop_clip", track_index: tIdx, clip_slot: sIdx });
      }
    };
    btn.addEventListener("click", (e) => {
      if (e.altKey) {
        deleteOrStop(e);
        return;
      }
      const tIdx = Number(btn.dataset.fireTrack);
      const sIdx = Number(btn.dataset.fireSlot);
      sendTransport({ action: "fire_clip", track_index: tIdx, clip_slot: sIdx });
      pulseActivityBar(tIdx + sIdx, "#22b85b");
    });
    btn.addEventListener("contextmenu", deleteOrStop);
  });

  // Track stop clips
  root.querySelectorAll("[data-stop-track]").forEach((btn) => {
    btn.addEventListener("click", () => {
      sendTrackUpdate({ action: "stop_clips", track_index: Number(btn.dataset.stopTrack) });
    });
  });

  // Master scenes (double-click to rename, + SCENE to add)
  root.querySelectorAll("[data-fire-scene]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const sIdx = Number(btn.dataset.fireScene);
      sendTransport({ action: "fire_scene", scene_index: sIdx });
      toast(`Scene ${sIdx + 1} launched`);
    });
    btn.addEventListener("dblclick", (e) => {
      e.preventDefault();
      e.stopPropagation();
      const sIdx = Number(btn.dataset.fireScene);
      const cur = (state.session.scenes[sIdx] || {}).name || `Scene ${sIdx + 1}`;
      const next = window.prompt(`Rename Scene ${sIdx + 1}:`, cur);
      if (next && next.trim() && next.trim() !== cur) {
        sendTransport({ action: "rename_scene", scene_index: sIdx, name: next.trim() });
      }
    });
  });
  root.querySelector("#master-add-scene")?.addEventListener("click", () => {
    sendTransport({ action: "create_scene" });
    toast("Added scene");
  });
  root.querySelector("#master-stop-clips")?.addEventListener("click", () => {
    sendTransport({ action: "stop_all_clips" });
    toast("All clips stopped");
  });
  root.querySelector("#master-sess-rec")?.addEventListener("click", () => {
    sendTransport({ action: "session_record" });
  });

  // Inline track rename on double-click
  root.querySelectorAll("[data-rename-idx]").forEach((el) => {
    el.addEventListener("dblclick", () => {
      const idx = Number(el.dataset.renameIdx);
      const track = state.session.tracks.find((t) => t.index === idx);
      if (!track || state.renamingTrackIdx !== null) return;
      state.renamingTrackIdx = idx;
      const input = document.createElement("input");
      input.type = "text";
      input.className = "strip-rename-input";
      input.value = track.name;
      el.replaceWith(input);
      input.focus();
      const sep = " · ";
      const sepIdx = track.name.indexOf(sep);
      if (sepIdx !== -1) {
        input.setSelectionRange(sepIdx + sep.length, track.name.length);
      } else {
        input.select();
      }
      const finish = (commit) => {
        const nextName = input.value.trim();
        state.renamingTrackIdx = null;
        if (commit && nextName && nextName !== track.name) {
          sendTrackUpdate({ action: "set", track_index: idx, name: nextName, keep_prefix: false });
          toast(`Renamed Track ${idx + 1} to "${nextName}"`);
        } else {
          renderConsole();
        }
      };
      input.addEventListener("keydown", (e) => {
        if (e.key === "Enter") finish(true);
        if (e.key === "Escape") finish(false);
      });
      input.addEventListener("blur", () => finish(true), { once: true });
    });
  });

  // Draggable vertical console faders (pointer + double-click unity + wheel)
  root.querySelectorAll("[data-fader-track]").forEach((well) => {
    const idx = Number(well.dataset.faderTrack);
    const setLocalVolume = (vol) => {
      const clamped = Math.max(0, Math.min(1, Number(vol)));
      const track = state.session.tracks.find((t) => t.index === idx);
      if (track) track.volume = clamped;
      const cap = qs(`#fc-${idx}`);
      if (cap) cap.style.bottom = `${Math.round(clamped * 100)}%`;
      const dbEl = qs(`#db-${idx}`);
      if (dbEl) dbEl.textContent = volToDbLabel(clamped);
      queueVolumeSend(idx, clamped);
    };

    const yToVol = (clientY) => {
      const rect = well.getBoundingClientRect();
      return 1 - (clientY - rect.top) / Math.max(1, rect.height);
    };

    well.addEventListener("pointerdown", (e) => {
      e.preventDefault();
      state.draggingTrackIdx = idx;
      setLocalVolume(yToVol(e.clientY));
      const onMove = (ev) => setLocalVolume(yToVol(ev.clientY));
      const onUp = () => {
        state.draggingTrackIdx = null;
        window.removeEventListener("pointermove", onMove);
        window.removeEventListener("pointerup", onUp);
      };
      window.addEventListener("pointermove", onMove);
      window.addEventListener("pointerup", onUp);
    });

    well.addEventListener("dblclick", (e) => {
      e.preventDefault();
      setLocalVolume(UNITY_VOL);
      toast(`Track ${idx + 1} fader reset to 0.0 dB`);
    });

    well.addEventListener("wheel", (e) => {
      e.preventDefault();
      const track = state.session.tracks.find((t) => t.index === idx);
      const cur = track ? Number(track.volume) : UNITY_VOL;
      setLocalVolume(cur - Math.sign(e.deltaY) * 0.025);
    }, { passive: false });
  });

  // Horizontal bipolar pan controls (drag + double-click center)
  root.querySelectorAll("[data-pan-track]").forEach((bar) => {
    const idx = Number(bar.dataset.panTrack);
    const setLocalPan = (pan) => {
      const clamped = Math.max(-1, Math.min(1, Number(pan)));
      const track = state.session.tracks.find((t) => t.index === idx);
      if (track) track.panning = clamped;
      const fill = qs(`#pf-${idx}`);
      if (fill) {
        fill.style.left = `${(clamped < 0 ? 50 + clamped * 50 : 50).toFixed(1)}%`;
        fill.style.width = `${(Math.abs(clamped) * 50).toFixed(1)}%`;
      }
      const lbl = qs(`#pl-${idx}`);
      if (lbl) lbl.textContent = panToLabel(clamped);
      queuePanSend(idx, clamped);
    };
    const xToPan = (clientX) => {
      const rect = bar.getBoundingClientRect();
      return ((clientX - rect.left) / Math.max(1, rect.width)) * 2 - 1;
    };
    bar.addEventListener("pointerdown", (e) => {
      e.preventDefault();
      state.panningTrackIdx = idx;
      setLocalPan(xToPan(e.clientX));
      const onMove = (ev) => setLocalPan(xToPan(ev.clientX));
      const onUp = () => {
        state.panningTrackIdx = null;
        window.removeEventListener("pointermove", onMove);
        window.removeEventListener("pointerup", onUp);
      };
      window.addEventListener("pointermove", onMove);
      window.addEventListener("pointerup", onUp);
    });
    bar.addEventListener("dblclick", (e) => {
      e.preventDefault();
      setLocalPan(0);
      toast(`Track ${idx + 1} pan centered`);
    });
  });
}

function queuePanSend(trackIdx, panning) {
  const prev = state.panThrottleTimers.get(trackIdx);
  if (prev) clearTimeout(prev);
  state.panThrottleTimers.set(
    trackIdx,
    setTimeout(() => {
      state.panThrottleTimers.delete(trackIdx);
      fetch("/api/ableton/track", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "set", track_index: trackIdx, panning: Number(panning.toFixed(3)) }),
      }).catch(() => {});
    }, 45)
  );
}

function queueVolumeSend(trackIdx, volume) {
  const prev = state.volThrottleTimers.get(trackIdx);
  if (prev) clearTimeout(prev);
  state.volThrottleTimers.set(
    trackIdx,
    setTimeout(() => {
      state.volThrottleTimers.delete(trackIdx);
      fetch("/api/ableton/track", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "set", track_index: trackIdx, volume: Number(volume.toFixed(4)) }),
      })
        .then((r) => r.json())
        .then((d) => {
          if (d && d.state && state.draggingTrackIdx === null) {
            state.session.osc_reachable = Boolean(d.state.osc_reachable);
          }
        })
        .catch(() => {});
    }, 45)
  );
}

async function fetchAbletonState() {
  if (state.pollInFlight) return;
  state.pollInFlight = true;
  try {
    const res = await fetch("/api/ableton/state", { cache: "no-store" });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    applySessionState(data);
  } catch {
    state.session.osc_reachable = false;
    syncConnectionPill();
    syncDiagBannerVisibility();
  } finally {
    state.pollInFlight = false;
  }
}

async function sendTrackUpdate(body) {
  try {
    const res = await fetch("/api/ableton/track", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await res.json();
    if (!res.ok || !data.ok) throw new Error(data.error || `HTTP ${res.status}`);
    if (data.state) applySessionState(data.state);
  } catch (err) {
    toast(`Track update failed: ${err.message}`);
  }
}

async function sendTransport(body) {
  try {
    const res = await fetch("/api/ableton/transport", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await res.json();
    if (!res.ok || !data.ok) throw new Error(data.error || `HTTP ${res.status}`);
    if (data.state) applySessionState(data.state);
    pulseActivityBar(body.action.length, body.action.includes("record") ? "#d93b33" : "#22b85b");
  } catch (err) {
    toast(`Transport failed: ${err.message}`);
  }
}

async function setupStudioTracks() {
  const btn = qs("#btn-setup-tracks");
  btn.disabled = true;
  const orig = btn.querySelector("span").textContent;
  btn.querySelector("span").textContent = "BUILDING TRACKS…";
  try {
    const res = await fetch("/api/ableton/setup-rig", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode: "setup", preset: state.session.active_preset || "full_band" }),
    });
    const data = await res.json();
    if (!res.ok || !data.ok) throw new Error(data.error || `HTTP ${res.status}`);
    applySessionState(data.state);
    toast(
      data.live
        ? "Synced 9 Model 12 + MIDI tracks in Ableton Live (Monitor OFF on Ch 1–10)."
        : "Built 9 tracks in shadow rig (open Ableton Live with AbletonOSC to push live)."
    );
  } catch (err) {
    toast(`Track setup failed: ${err.message}`);
  } finally {
    btn.disabled = false;
    btn.querySelector("span").textContent = orig;
  }
}

async function applyPreset(presetId) {
  try {
    const res = await fetch("/api/ableton/setup-rig", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode: "preset", preset: presetId }),
    });
    const data = await res.json();
    if (!res.ok || !data.ok) throw new Error(data.error || `HTTP ${res.status}`);
    applySessionState(data.state);
    const label = (state.session.presets.find((p) => p.id === presetId) || {}).label || presetId;
    toast(`Preset applied: ${label}`);
  } catch (err) {
    toast(`Preset failed: ${err.message}`);
  }
}

// ---------------------------------------------------------------------------
// Clock, VU Meters, Scopes, Knobs & HUD / PATCH Rendering
// ---------------------------------------------------------------------------

function syncClockTimer() {
  const playing = Boolean(state.session.song.is_playing);
  const bpm = Math.max(40, Math.min(260, Number(state.session.song.tempo) || 130));
  if (!playing) {
    if (state.clockTimer) {
      clearInterval(state.clockTimer);
      state.clockTimer = 0;
    }
    return;
  }
  const stepMs = (60 / bpm / 4) * 1000;
  clearInterval(state.clockTimer);
  state.clockTimer = setInterval(() => {
    state.step = (state.step + 1) % 16;
    if (state.step === 0) state.bar += 1;
    updateClockVisuals();
    updateDrumPlayhead();
  }, stepMs);
}

function startVuTimer() {
  if (state.vuTimer) clearInterval(state.vuTimer);
  state.vuTimer = setInterval(() => {
    // When connected 1:1 to Ableton Live, drive VU meters from real stereo levels (zero fake jitter).
    if (state.session.osc_reachable) {
      updateLiveMetersOnly();
      return;
    }
    const playing = Boolean(state.session.song.is_playing);
    state.session.tracks.forEach((t) => {
      const lEl = qs(`#vu-${t.index}-l`);
      const rEl = qs(`#vu-${t.index}-r`);
      if (!lEl || !rEl) return;
      const activeClip = (t.clips || []).some((c) => c.is_playing || c.is_recording);
      if (t.mute || (!playing && !t.arm && !activeClip)) {
        lEl.style.height = "0%";
        rEl.style.height = "0%";
        return;
      }
      const gain = Math.max(0.1, Number(t.volume) || 0.85);
      const base = activeClip ? 54 : playing && t.arm ? 46 : t.arm ? 10 : 0;
      const jitter = activeClip || playing ? Math.random() * 28 : Math.random() * 8;
      const lv = Math.min(96, Math.round((base + jitter) * gain));
      const rv = Math.min(96, Math.round((base + Math.max(0, jitter - 3 + Math.random() * 6)) * gain));
      lEl.style.height = `${lv}%`;
      rEl.style.height = `${rv}%`;
    });
  }, 140);
}

function buildClockRing() {
  const svg = qs("#clock-ring-svg");
  if (!svg) return;
  const cx = 160, cy = 160, r = 136, steps = 16;
  const segs = [];
  for (let i = 0; i < steps; i++) {
    const a0 = (i / steps) * Math.PI * 2 - Math.PI / 2 + 0.045;
    const a1 = ((i + 1) / steps) * Math.PI * 2 - Math.PI / 2 - 0.045;
    const x0 = cx + r * Math.cos(a0), y0 = cy + r * Math.sin(a0);
    const x1 = cx + r * Math.cos(a1), y1 = cy + r * Math.sin(a1);
    const isBeat = i % 4 === 0;
    segs.push(
      `<path class="clk-seg" data-step="${i}" d="M ${x0.toFixed(1)} ${y0.toFixed(1)} A ${r} ${r} 0 0 1 ${x1.toFixed(1)} ${y1.toFixed(1)}" ` +
      `fill="none" stroke="${isBeat ? "#353b4a" : "#222630"}" stroke-width="${isBeat ? 9 : 6}" stroke-linecap="round" />`
    );
  }
  svg.innerHTML = segs.join("");
}

function updateClockVisuals() {
  const cur = state.step % 16;
  const beat = Math.floor(cur / 4) + 1;
  const barStr = `${String(state.bar).padStart(2, "0")}.${beat}`;
  const song = state.session.song;
  const isRec = Boolean(song.record_mode || song.session_record);

  qs("#tb-bar").textContent = barStr;
  qs("#hud-bar").textContent = `BAR ${barStr}`;
  qs("#hud-bpm").textContent = Math.round(Number(song.tempo || 130));
  qs("#hud-status").textContent = isRec
    ? "RECORDING · ABLETON CLK"
    : song.is_playing
      ? "PLAYING · ABLETON CLK"
      : "STOPPED · ABLETON CLK";

  qsa(".clk-seg").forEach((el) => {
    const i = Number(el.dataset.step);
    if (i === cur && song.is_playing) {
      el.setAttribute("stroke", isRec ? "#d93b33" : "#e0a319");
    } else if (i < cur && song.is_playing) {
      el.setAttribute("stroke", i % 4 === 0 ? "#7a5e22" : "#443a24");
    } else {
      el.setAttribute("stroke", i % 4 === 0 ? "#363c4b" : "#222630");
    }
  });
  qsa("#hud-fa-steps i").forEach((el, idx) => el.classList.toggle("on", idx === Math.floor(cur / 2)));

  [1, 2].forEach((t) => {
    const arc = qs(`#lr-arc-${t}`);
    const st = state.loopState[t];
    if (!arc) return;
    arc.style.strokeDashoffset = st === "idle" ? "170" : String((226.2 * (1 - (cur + 1) / 16)).toFixed(1));
  });
}

function renderHudArmStrip() {
  const strip = qs("#hud-arm-strip");
  if (!strip) return;
  const items = state.session.tracks.slice(0, 9);
  strip.innerHTML = items
    .map(
      (t) =>
        `<button class="hud-arm-btn ${t.arm ? "armed" : ""}" data-hud-arm="${t.index}">${escHtml(t.short || `T${t.index + 1}`)}<small>${escHtml(t.subtitle || "")}</small></button>`
    )
    .join("");
  strip.querySelectorAll("[data-hud-arm]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const idx = Number(btn.dataset.hudArm);
      const track = state.session.tracks.find((t) => t.index === idx);
      if (!track) return;
      sendTrackUpdate({ action: "set", track_index: idx, arm: !track.arm });
    });
  });
}

function renderPatchModules() {
  const strips = [
    { ch: "CH1", name: "PIANO", color: "#1ca3d8", lvl: 80, sub: true, aux: false },
    { ch: "CH2", name: "CASIO", color: "#7cb324", lvl: 56, sub: false, aux: true },
    { ch: "CH3", name: "KORG", color: "#d4488b", lvl: 62, sub: false, aux: true },
    { ch: "CH4", name: "GTR", color: "#e67e35", lvl: 68, sub: true, aux: true },
    { ch: "CH5", name: "BASS", color: "#d9a520", lvl: 72, sub: true, aux: false },
    { ch: "CH6", name: "MIC 1", color: "#e04f3e", lvl: 74, sub: false, aux: true },
    { ch: "CH7", name: "MIC 2", color: "#c95b42", lvl: 66, sub: false, aux: true },
    { ch: "9/10", name: "FX BUS", color: "#18a974", lvl: 60, sub: "lock", aux: "lock" },
  ];
  qs("#patch-mixer-strips").innerHTML = strips
    .map(
      (s) => `<div class="p-strip">
        <div class="p-strip-head" style="background:${s.color}">${s.ch}</div>
        <div class="p-fader"><i style="height:${s.lvl}%"></i></div>
        <span class="mono" style="font-size:8px;color:#9aa3b4">${s.name}</span>
        <div class="p-tag ${s.sub === "lock" ? "lock" : s.sub ? "on-sub" : ""}">${s.sub === "lock" ? "SUB0" : "SUB"}</div>
        <div class="p-tag ${s.aux === "lock" ? "lock" : s.aux ? "on-aux" : ""}">${s.aux === "lock" ? "AUX0" : "AUX1"}</div>
      </div>`
    )
    .join("");
  qs("#patch-fa-pads").innerHTML = Array.from({ length: 16 }, (_, i) => `<i class="fa-pad ${[0, 3, 6, 8, 12, 14].includes(i) ? "on" : ""}"></i>`).join("");
  qs("#hud-fa-steps").innerHTML = Array.from({ length: 8 }, (_, i) => `<i class="${i === 0 ? "on" : ""}"></i>`).join("");
  qs("#activity-bars").innerHTML = Array.from({ length: 16 }, () => `<i></i>`).join("");
}

function drawMinilogueScopes() {
  const cutoff = state.knobs[43] / 127;
  const reso = state.knobs[44] / 127;
  const lfo = state.knobs[24] / 127;
  [
    ["#session-ml-scope", 260, 36],
    ["#hud-ml-scope", 260, 40],
    ["#patch-ml-scope", 260, 44],
  ].forEach(([sel, w, h]) => {
    const svg = qs(sel);
    if (!svg) return;
    const freq = 1.6 + lfo * 3.6;
    const amp = h * 0.22 + cutoff * (h * 0.2);
    const pts = [];
    for (let x = 0; x <= w; x += 3) {
      const t = (x / w) * Math.PI * 2 * freq;
      const y = h / 2 - (Math.sin(t) + Math.sin(t * 2) * reso * 0.4 * cutoff) * (amp * 0.72);
      pts.push(`${x === 0 ? "M" : "L"}${x} ${y.toFixed(1)}`);
    }
    svg.innerHTML =
      `<line x1="0" y1="${h / 2}" x2="${w}" y2="${h / 2}" stroke="#232732" stroke-width="1"/>` +
      `<path d="${pts.join(" ")}" fill="none" stroke="#d4488b" stroke-width="1.8"/>`;
  });
}

function makeBezier(svg, x1, y1, x2, y2, color, opts = {}) {
  const dx = Math.abs(x2 - x1);
  const dy = Math.abs(y2 - y1);
  const dir1 = opts.dir1 ?? (x2 >= x1 ? 1 : -1);
  const dir2 = opts.dir2 ?? (x2 >= x1 ? -1 : 1);
  const bend = Math.max(36, Math.min(110, Math.max(dx * 0.42, dy * 0.35)));
  const cx1 = x1 + dir1 * bend;
  const cx2 = x2 + dir2 * bend;
  const d = `M ${x1.toFixed(1)} ${y1.toFixed(1)} C ${cx1.toFixed(1)} ${y1.toFixed(1)}, ${cx2.toFixed(1)} ${y2.toFixed(1)}, ${x2.toFixed(1)} ${y2.toFixed(1)}`;
  const op = opts.dim ? 0.1 : 0.78;
  svg.insertAdjacentHTML(
    "beforeend",
    `<path d="${d}" fill="none" stroke="${color}" stroke-width="${opts.width || 1.9}" stroke-opacity="${op}" ${opts.dotted ? 'stroke-dasharray="3 5"' : ""} />` +
    (!opts.dim ? `<circle cx="${x1.toFixed(1)}" cy="${y1.toFixed(1)}" r="2.6" fill="${color}" fill-opacity="0.95"/><circle cx="${x2.toFixed(1)}" cy="${y2.toFixed(1)}" r="2.6" fill="${color}" fill-opacity="0.95"/>` : "")
  );
}

function centerIn(el, container) {
  const r = el.getBoundingClientRect();
  const c = container.getBoundingClientRect();
  return [r.left - c.left + r.width / 2, r.top - c.top + r.height / 2];
}

function edgeIn(el, container, side) {
  const r = el.getBoundingClientRect();
  const c = container.getBoundingClientRect();
  const cy = r.top - c.top + r.height / 2;
  if (side === "left") return [r.left - c.left, cy];
  if (side === "right") return [r.right - c.left, cy];
  if (side === "top") return [r.left - c.left + r.width / 2, r.top - c.top];
  if (side === "bottom") return [r.left - c.left + r.width / 2, r.bottom - c.top];
  return [r.left - c.left + r.width / 2, cy];
}

function drawPatchCables() {
  const canvas = qs("#patchbay-canvas");
  const svg = qs("#patch-cables");
  if (!canvas || !svg || !qs("#view-patch").classList.contains("active")) return;
  svg.innerHTML = "";
  const f = state.cableFilter;
  const dim = (kind) => f !== "all" && f !== kind;
  const links = [
    ["#jk-ab-clk", "left", "#jk-fa-midi", "right", "#1ca3d8", "midi", { dir1: -1, dir2: 1 }],
    ["#jk-ab-clk", "left", "#jk-ml-midi", "right", "#1ca3d8", "midi", { dir1: -1, dir2: 1 }],
    ["#jk-ab-usb", "right", "#jk-rc-midi", "left", "#1ca3d8", "midi", { dir1: 1, dir2: -1 }],
    ["#jk-m12-din", "bottom", "#jk-cs-midi", "right", "#1ca3d8", "midi", { dir1: -1, dir2: 1 }],
    ["#jk-fa-cc", "bottom", "#jk-ml-cc", "top", "#d4488b", "cc", { dir1: -1, dir2: -1 }],
    ["#jk-ab-cc", "bottom", "#jk-ml-cc", "right", "#d4488b", "cc", { dir1: -1, dir2: 1 }],
    ["#jk-m12-sub", "right", "#jk-rc-in", "left", "#d9a520", "sub", { width: 2.4, dir1: 1, dir2: -1 }],
    ["#jk-rc-out", "left", "#jk-m12-910", "bottom", "#d9a520", "sub", { width: 2.2, dir1: -1, dir2: 1 }],
    ["#jk-m12-aux1", "right", "#jk-pd-in", "left", "#18a974", "aux", { width: 2.2, dir1: 1, dir2: -1 }],
    ["#jk-pd-out", "left", "#jk-m12-910", "bottom", "#18a974", "aux", { width: 2.1, dir1: -1, dir2: 1 }],
    ["#jk-fa-aud", "right", "#jk-m12-ch1", "left", "#9aa3b2", "audio", { dotted: true, width: 1.7, dir1: 1, dir2: -1 }],
    ["#jk-cs-aud", "right", "#jk-m12-ch2", "left", "#9aa3b2", "audio", { dotted: true, width: 1.7, dir1: 1, dir2: -1 }],
    ["#jk-ml-aud", "right", "#jk-m12-ch3", "left", "#9aa3b2", "audio", { dotted: true, width: 1.7, dir1: 1, dir2: -1 }],
    ["#jk-mc-1", "left", "#jk-m12-ch6", "bottom", "#9aa3b2", "audio", { dotted: true, width: 1.7, dir1: -1, dir2: 1 }],
    ["#jk-mc-2", "left", "#jk-m12-ch7", "bottom", "#9aa3b2", "audio", { dotted: true, width: 1.7, dir1: -1, dir2: 1 }],
  ];
  for (const [a, sa, b, sb, color, kind, opts] of links) {
    const ea = qs(a), eb = qs(b);
    if (!ea || !eb) continue;
    const [x1, y1] = edgeIn(ea, canvas, sa);
    const [x2, y2] = edgeIn(eb, canvas, sb);
    makeBezier(svg, x1, y1, x2, y2, color, { ...opts, dim: dim(kind) });
  }
}

function pulseActivityBar(idx, color = "#1ca3d8") {
  const bars = qsa("#activity-bars i");
  const el = bars[Math.abs(idx) % Math.max(1, bars.length)];
  if (!el) return;
  el.style.height = `${48 + Math.random() * 52}%`;
  el.style.background = color;
  setTimeout(() => {
    el.style.height = "22%";
    el.style.background = "#262b36";
  }, 150);
}

function renderKnobSvg(unit) {
  const val = Number(unit.dataset.val || 0);
  const color = unit.dataset.color || "#1ca3d8";
  const frac = val / 127;
  const cx = 26, cy = 26, r = 19;
  const start = (135 * Math.PI) / 180;
  const sweep = (270 * frac * Math.PI) / 180;
  const pt = (a) => [cx + r * Math.cos(a), cy + r * Math.sin(a)];
  const [sx, sy] = pt(start);
  const [ex, ey] = pt(start + sweep);
  const [bx, by] = pt(start + (270 * Math.PI) / 180);
  const large = 270 * frac > 180 ? 1 : 0;
  const [px, py] = [cx + 12 * Math.cos(start + sweep), cy + 12 * Math.sin(start + sweep)];

  unit.querySelector(".knob-svg").innerHTML =
    `<path d="M ${sx.toFixed(1)} ${sy.toFixed(1)} A ${r} ${r} 0 1 1 ${bx.toFixed(1)} ${by.toFixed(1)}" fill="none" stroke="#232732" stroke-width="3.5" stroke-linecap="round"/>` +
    (frac > 0.01 ? `<path d="M ${sx.toFixed(1)} ${sy.toFixed(1)} A ${r} ${r} 0 ${large} 1 ${ex.toFixed(1)} ${ey.toFixed(1)}" fill="none" stroke="${color}" stroke-width="3.5" stroke-linecap="round"/>` : "") +
    `<circle cx="26" cy="26" r="13" fill="#1b1e25" stroke="#363d4d" stroke-width="1"/>` +
    `<line x1="26" y1="26" x2="${px.toFixed(1)}" y2="${py.toFixed(1)}" stroke="#e9ecf1" stroke-width="1.8" stroke-linecap="round"/>`;
}

function initKnobs() {
  qsa(".knob-unit").forEach((unit) => {
    renderKnobSvg(unit);
    const ch = Number(unit.dataset.ch);
    const cc = Number(unit.dataset.cc);
    const updateVal = (next) => {
      const v = Math.max(0, Math.min(127, Math.round(next)));
      unit.dataset.val = String(v);
      state.knobs[cc] = v;
      const lbl = qs(`#kv-${cc}`);
      if (lbl) lbl.textContent = String(v);
      renderKnobSvg(unit);
      drawMinilogueScopes();
      sendCC(ch, cc, v);
      pulseActivityBar(cc, unit.dataset.color);
    };
    unit.addEventListener("pointerdown", (e) => {
      e.preventDefault();
      const startY = e.clientY;
      const startV = Number(unit.dataset.val);
      const onMove = (ev) => updateVal(startV + (startY - ev.clientY) * 0.7);
      const onUp = () => {
        window.removeEventListener("pointermove", onMove);
        window.removeEventListener("pointerup", onUp);
      };
      window.addEventListener("pointermove", onMove);
      window.addEventListener("pointerup", onUp);
    });
    unit.addEventListener("wheel", (e) => {
      e.preventDefault();
      updateVal(Number(unit.dataset.val) - Math.sign(e.deltaY) * 3);
    }, { passive: false });
  });
}

// ---------------------------------------------------------------------------
// Interactive Drum Rack Step Sequencer & Beatbox Capture
// ---------------------------------------------------------------------------

function buildNotesPayloadFromGrid() {
  const out = [];
  state.drumNotes.forEach((key) => {
    const [pitchStr, stepStr] = key.split(":");
    const pitch = Number(pitchStr);
    const step = Number(stepStr);
    if (step >= state.drumBars * 16) return;
    out.push({
      pitch,
      start_beat: Number((step * 0.25).toFixed(4)),
      duration: 0.225,
      velocity: pitch === 36 ? 114 : pitch === 38 ? 106 : 92,
      mute: 0,
    });
  });
  return out;
}

function renderDrumGrid() {
  const grid = qs("#drum-grid");
  if (!grid) return;
  const total = state.drumBars * 16;
  const rows = [
    { p: 42, l: "HAT 42", c: "hit-hat" },
    { p: 38, l: "SNR 38", c: "hit-snare" },
    { p: 36, l: "KCK 36", c: "hit-kick" },
  ];
  grid.innerHTML = rows
    .map(
      (r) => `<div class="drum-row">
        <span class="drum-row-label">${r.l}</span>
        <div class="drum-steps" style="--steps:${total}">
          ${Array.from({ length: total }, (_, s) => {
            const on = state.drumNotes.has(`${r.p}:${s}`);
            return `<button type="button" class="drum-cell ${s % 4 === 0 ? "beat-start" : ""} ${on ? r.c : ""}" data-drum-p="${r.p}" data-drum-s="${s}" aria-label="${r.l} step ${s + 1}"></button>`;
          }).join("")}
        </div>
      </div>`
    )
    .join("");
  grid.querySelectorAll("[data-drum-p]").forEach((cell) => {
    cell.addEventListener("click", () => {
      const key = `${cell.dataset.drumP}:${cell.dataset.drumS}`;
      if (state.drumNotes.has(key)) state.drumNotes.delete(key);
      else state.drumNotes.add(key);
      renderDrumGrid();
      pushCustomDrumClip(false);
    });
  });
  updateDrumPlayhead();
}

function updateDrumPlayhead() {
  const total = state.drumBars * 16;
  const activeStep = state.session.song.is_playing ? (state.step % total) : -1;
  qsa("#drum-grid .drum-cell").forEach((cell) => {
    cell.classList.toggle("playhead", Number(cell.dataset.drumS) === activeStep);
  });
}

async function pushCustomDrumClip(verbose = true) {
  const notes = buildNotesPayloadFromGrid();
  const bpm = Number(state.session.song.tempo || 130);
  const targetTrack = getDrumTrackIndex();
  try {
    const res = await fetch("/api/drum-capture", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        notes,
        bpm,
        bars: state.drumBars,
        target_track: targetTrack,
        clip_slot: 0,
        execute_osc: qs("#voice-exec-osc").checked,
      }),
    });
    const data = await res.json();
    if (!res.ok || !data.ok) throw new Error(data.error || `HTTP ${res.status}`);
    qs("#drum-meta").textContent = `${data.onset_count} hits · ${state.drumBars} bars @ ${bpm.toFixed(0)} BPM pushed to Track ${targetTrack + 1} Clip 1.`;
    if (verbose) toast(`Pushed ${data.onset_count} drum hits to Track ${targetTrack + 1} Clip 1`);
    fetchAbletonState();
  } catch (err) {
    if (verbose) toast(`Drum push failed: ${err.message}`);
  }
}

async function runDrumDemo() {
  const bpm = Number(state.session.song.tempo || 130);
  const targetTrack = getDrumTrackIndex();
  try {
    const res = await fetch("/api/drum-capture", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        demo: true,
        bpm,
        bars: state.drumBars,
        target_track: targetTrack,
        clip_slot: 0,
        execute_osc: qs("#voice-exec-osc").checked,
      }),
    });
    const data = await res.json();
    if (!data.ok) throw new Error(data.error || "demo failed");
    state.drumNotes = new Set();
    (data.notes || []).forEach((n) => state.drumNotes.add(`${n.pitch}:${Math.round(Number(n.start_beat) / 0.25)}`));
    renderDrumGrid();
    qs("#drum-meta").textContent = `Demo groove loaded: ${data.notes.length} quantized hits @ ${bpm.toFixed(0)} BPM -> Track ${targetTrack + 1} Clip 1.`;
    toast(`Demo drum clip sent (${data.notes.length} hits)`);
    fetchAbletonState();
  } catch (err) {
    toast(`Demo beat error: ${err.message}`);
  }
}

async function runCountIn(labelText) {
  const bars = Number(state.session.song.count_in ?? 2);
  if (bars <= 0) return;
  const beats = bars * 4;
  const beatMs = (60 / Math.max(40, Number(state.session.song.tempo) || 130)) * 1000;
  const overlay = qs("#countin-overlay");
  const numEl = qs("#countin-num");
  const lblEl = qs("#countin-label");
  lblEl.textContent = labelText;
  overlay.classList.remove("hidden");
  for (let b = beats; b >= 1; b--) {
    numEl.textContent = String(b);
    await new Promise((r) => setTimeout(r, beatMs));
  }
  overlay.classList.add("hidden");
}

async function recordDrumFromMic(barsOverride) {
  const btn = qs("#btn-drum-rec");
  const bars = barsOverride || state.drumBars;
  const bpm = Number(state.session.song.tempo || 130);
  try {
    await ensureMicPipeline();
    btn.classList.add("active");
    await runCountIn(`BEATBOX / DOUMBEK · ${bars} BAR${bars > 1 ? "S" : ""}`);
    const targetSamples = Math.round(((bars * 4 * 60) / bpm) * 16000);
    qs("#drum-meta").textContent = `Recording ${bars} bars @ ${bpm.toFixed(0)} BPM…`;
    const captured = await new Promise((res) =>
      Object.assign(state.mic, {
        drumRecChunks: [],
        drumRecSampleCount: 0,
        drumRecTargetSamples: targetSamples,
        drumRecResolve: res,
        drumRecActive: true,
      })
    );
    if (!state.mic.handsFreeArmed && !state.mic.pttActive) teardownMicPipeline();
    const targetTrack = getDrumTrackIndex();
    const res = await fetch("/api/drum-capture", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        wav_b64: encodeWav16kBase64(captured),
        demo: false,
        bpm,
        bars,
        target_track: targetTrack,
        clip_slot: 0,
        execute_osc: qs("#voice-exec-osc").checked,
      }),
    });
    const data = await res.json();
    if (!data.ok) throw new Error(data.error || "capture failed");
    state.drumBars = Math.min(2, Math.max(1, bars));
    qs("#drum-bars").value = String(state.drumBars);
    state.drumNotes = new Set();
    (data.notes || []).forEach((n) => state.drumNotes.add(`${n.pitch}:${Math.round(Number(n.start_beat) / 0.25)}`));
    renderDrumGrid();
    qs("#drum-meta").textContent = `Captured ${data.notes.length} quantized hits @ ${bpm.toFixed(0)} BPM -> Track ${targetTrack + 1} Clip 1.`;
    toast(`Captured ${data.notes.length} drum hits from mic`);
    fetchAbletonState();
  } catch (err) {
    toast(`Mic drum capture error: ${err.message}`);
  } finally {
    btn.classList.remove("active");
    qs("#countin-overlay").classList.add("hidden");
  }
}

// ---------------------------------------------------------------------------
// RC-500 Loop Pads & Minilogue Program Change
// ---------------------------------------------------------------------------

function cycleRcLoop(t) {
  const next = state.loopState[t] === "idle" ? "recording" : state.loopState[t] === "recording" ? "playing" : "idle";
  state.loopState[t] = next;
  const pad = qs(`#rc-t${t}-pad`);
  const st = qs(`#rc-t${t}-state`);
  const ring = qs(`#hud-loop-t${t}`);
  const ringSt = qs(`#lr-st-${t}`);
  if (pad) {
    pad.classList.toggle("recording", next === "recording");
    pad.classList.toggle("playing", next === "playing");
  }
  if (st) st.textContent = next.toUpperCase();
  if (ring) {
    ring.classList.toggle("recording", next === "recording");
    ring.classList.toggle("playing", next === "playing");
  }
  if (ringSt) ringSt.textContent = next.toUpperCase();
  updateClockVisuals();
}

// ---------------------------------------------------------------------------
// Manuals Data Loading, Status Probe, Search & OpenClaw Reference Advisor
// ---------------------------------------------------------------------------

async function loadData() {
  try {
    const [idxRes, midiRes, trbRes] = await Promise.all([
      fetch("data/manuals-index.json"),
      fetch("data/midi-specs.json"),
      fetch("data/troubleshooting.json"),
    ]);
    state.index = await idxRes.json();
    state.midiSpecs = await midiRes.json();
    const trb = await trbRes.json();
    qs("#index-status").textContent = `${state.index.chunk_count} chunks · ${Object.keys(state.index.devices).length} groups`;
    renderDeviceFilters();
    runSearch();
    renderTroubleshooting(trb.scenarios || []);
    renderMidiSpecs(state.midiSpecs);
  } catch (err) {
    qs("#index-status").textContent = `offline (${err.message})`;
  }
}

async function runSystemUpdate() {
  const btn = qs("#btn-top-update");
  if (!btn) return;
  btn.disabled = true;
  btn.textContent = "UPD…";
  try {
    const res = await fetch("/api/system/update", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ allow_restart: true }),
    });
    const data = await res.json();
    if (!res.ok || !data.ok) {
      toast(`Update check failed: ${data.error || `HTTP ${res.status}`}`);
      return;
    }
    toast(data.message || "Update check complete.");
    if (data.updated) {
      setTimeout(() => location.reload(), data.restarting ? 900 : 250);
    }
  } catch (err) {
    toast(`Update failed: ${err.message}`);
  } finally {
    btn.disabled = false;
    btn.textContent = "UPD";
  }
}

async function probeBridgeStatus() {
  const sttBadge = qs("#ptt-stt-badge");
  try {
    const res = await fetch("/api/status", { cache: "no-store" });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    state.bridgeOnline = true;
    state.bridgeStatus = data;

    const pref = data.stt && data.stt.preferred_backend;
    sttBadge.textContent = pref ? `STT: ${pref}` : "STT: Web Speech";
    sttBadge.className = `tag-pill ${pref ? "ok" : "warn"}`;

    if (data.openclaw) {
      const m = String(data.openclaw.target_model || "").includes("helium") ? "Gemini Helium" : data.openclaw.target_model;
      qs("#ask-model-badge").textContent = `OpenClaw · ${m} (${data.openclaw.gateway_reachable ? "gw" : "local"})`;
    }
    const updBtn = qs("#btn-top-update");
    if (updBtn && data.version && data.version.sha) {
      updBtn.title = `Version ${data.version.sha} — click to pull latest updates from GitHub`;
    }
    qs("#ask-offline-hint").classList.add("hidden");
    syncConnectionPill();
  } catch {
    state.bridgeOnline = false;
    sttBadge.textContent = "STT: offline";
    syncConnectionPill();
  }
}

function renderDeviceFilters() {
  const row = qs("#device-filters");
  const items = [["all", "All"], ...Object.entries(state.index.devices)];
  row.innerHTML = items
    .map(([id, label]) => `<button class="chip ${state.selectedDevice === id ? "active" : ""}" data-dev="${escHtml(id)}">${escHtml(label)}</button>`)
    .join("");
  row.querySelectorAll(".chip").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.selectedDevice = btn.dataset.dev;
      row.querySelectorAll(".chip").forEach((b) => b.classList.toggle("active", b === btn));
      qs("#ask-scope-badge").textContent = state.selectedDevice === "all" ? "All Gear" : state.index.devices[state.selectedDevice];
      runSearch();
    });
  });
}

function runSearch() {
  if (!state.index) return;
  const raw = qs("#search-input").value.trim();
  const quickOnly = qs("#quick-only").checked;
  const terms = raw.toLowerCase().split(/\s+/).filter(Boolean);
  const scored = [];
  for (const ch of state.index.chunks) {
    if (state.selectedDevice !== "all" && ch.device !== state.selectedDevice) continue;
    const isQuick = ch.doc.includes("quick-reference") || ch.device === "ableton-live";
    if (quickOnly && !isQuick) continue;
    if (!terms.length) {
      if (isQuick || scored.length < 24) scored.push({ ch, score: isQuick ? 50 : 1 });
      continue;
    }
    const hayTitle = ch.heading.toLowerCase();
    const hayBody = ch.text.toLowerCase();
    let score = 0, hits = 0;
    for (const t of terms) {
      let ok = false;
      if (hayTitle.includes(t)) { score += 18; ok = true; }
      if (hayBody.includes(t)) { score += 5; ok = true; }
      if (ok) hits++;
    }
    if (terms.length > 1 && hits < terms.length) continue;
    if (score > 0) scored.push({ ch, score: score + (isQuick ? 14 : 0) });
  }
  scored.sort((a, b) => b.score - a.score);
  const top = scored.slice(0, 36);
  qs("#search-meta").textContent = terms.length ? `${scored.length} matches (top ${top.length})` : `${top.length} featured (Quick Refs first)`;
  const grid = qs("#search-results");
  grid.innerHTML = top
    .map(({ ch }) => {
      const isQ = ch.doc.includes("quick-reference") || ch.device === "ableton-live";
      const cleanSnip = ch.text
        .replace(/^#+\s*/gm, "")
        .replace(/\*\*([^*]+)\*\*/g, "$1")
        .replace(/`([^`]+)`/g, "$1")
        .replace(/\s+/g, " ")
        .trim()
        .slice(0, 210);
      return `<article class="result-card" data-cid="${escHtml(ch.id)}">
        <div class="box-head" style="margin:0;"><span class="tag-pill ${isQ ? "ok" : ""}">${escHtml(ch.device_label)}</span><span class="mono muted small">${isQ ? "REF" : `p.${ch.page}`}</span></div>
        <h3 class="result-title">${highlight(ch.heading, terms)}</h3>
        <p class="result-snippet">${highlight(cleanSnip, terms)}</p>
      </article>`;
    })
    .join("");
  grid.querySelectorAll(".result-card").forEach((card) => {
    card.addEventListener("click", () => {
      const found = state.index.chunks.find((c) => c.id === card.dataset.cid);
      if (found) openChunkModal(found);
    });
  });
}

function openChunkModal(ch) {
  qs("#modal-device").textContent = ch.device_label;
  qs("#modal-title").textContent = ch.heading;
  qs("#modal-meta").textContent = `${ch.doc} · p.${ch.page}`;
  qs("#modal-body").textContent = ch.text;
  qs("#chunk-dialog").showModal();
}

async function runReferenceQuery() {
  const query = qs("#ask-input").value.trim();
  if (!query) return;
  const btn = qs("#btn-ask-run");
  btn.disabled = true; btn.textContent = "…";
  try {
    const res = await fetch("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        query,
        device: state.selectedDevice === "all" ? null : state.selectedDevice,
        mode: state.askMode,
        allow_llm: true,
      }),
    });
    const data = await res.json();
    if (!res.ok || !data.ok) throw new Error(data.error || `HTTP ${res.status}`);
    qs("#ask-offline-hint").classList.add("hidden");
    const pb = qs("#ask-provider-badge");
    pb.textContent = `${data.provider} · ${data.model}`;
    pb.classList.remove("hidden");
    qs("#ask-warnings").innerHTML = (data.safety_warnings || []).map((w) => `<div class="warn-bar mono">Safety: ${escHtml(w)}</div>`).join("");
    qs("#ask-answer").innerHTML = renderAdvisorMarkdown(data.answer || "");
    const cits = data.citations || [];
    qs("#ask-citations").innerHTML = cits
      .map((c) => `<button class="chip citation" data-cid="${escHtml(c.id)}">${escHtml(c.device_label)} p.${escHtml(c.page)}</button>`)
      .join("");
    qs("#ask-citations").querySelectorAll(".citation").forEach((b, idx) => {
      b.addEventListener("click", () => {
        const found = state.index && state.index.chunks.find((c) => c.id === b.dataset.cid);
        openChunkModal(found || { device_label: cits[idx].device_label, heading: cits[idx].heading, doc: cits[idx].doc, page: cits[idx].page, text: cits[idx].snippet });
      });
    });
    qs("#ask-result").classList.remove("hidden");
  } catch {
    qs("#ask-offline-hint").classList.remove("hidden");
  } finally {
    btn.disabled = false; btn.textContent = "QUERY";
  }
}

function renderTroubleshooting(scenarios) {
  qs("#troubleshooting-list").innerHTML = scenarios
    .map((sc, i) => {
      const cls = sc.severity === "critical" ? "critical" : sc.severity === "warning" ? "warn" : "";
      return `<details class="trouble-item" ${i === 0 ? "open" : ""}>
        <summary><span>${escHtml(sc.title)}</span><span class="tag-pill ${cls}">${escHtml(sc.severity.toUpperCase())}</span></summary>
        ${sc.steps.map((st) => `<label class="step-check"><input type="checkbox"/><span>${escHtml(st)}</span></label>`).join("")}
      </details>`;
    })
    .join("");
  qsa(".step-check input").forEach((cb) => cb.addEventListener("change", () => cb.closest(".step-check").classList.toggle("done", cb.checked)));
}

function renderMidiSpecs(specs) {
  qs("#midi-map-cards").innerHTML = specs.devices
    .map((d) => `<div class="map-card"><h4>${escHtml(d.name)}</h4><p>${escHtml(d.audio_channel)}</p><p class="muted">${escHtml(d.clock_setting)}</p></div>`)
    .join("");
  const rc = specs.devices.find((d) => d.id === "boss-rc-500");
  if (rc && rc.quick_ccs) {
    qs("#rc500-pads").innerHTML = rc.quick_ccs
      .map((c) => `<button class="pad-btn" data-ch="14" data-cc="${c.cc}" data-val="${c.default}">${escHtml(c.name.replace(/^ASSIGN \d+ → /, ""))}<span class="pad-sub">CH14 CC${c.cc}</span></button>`)
      .join("");
    qsa("#rc500-pads .pad-btn").forEach((b) =>
      b.addEventListener("click", () => sendCC(Number(b.dataset.ch), Number(b.dataset.cc), Number(b.dataset.val)))
    );
  }
}

// ---------------------------------------------------------------------------
// Web MIDI Engine
// ---------------------------------------------------------------------------

function logMidi(line) {
  state.midiLogLines.unshift(line);
  if (state.midiLogLines.length > 1) state.midiLogLines.pop();
  qs("#midi-log").textContent = state.midiLogLines[0];
}

function refreshMidiPorts() {
  if (!state.midiAccess) return;
  const ins = Array.from(state.midiAccess.inputs.values());
  const outs = Array.from(state.midiAccess.outputs.values());
  qs("#midi-in-count").textContent = ins.length;
  qs("#midi-out-count").textContent = outs.length;
  qs("#midi-status-txt").textContent = outs.length ? "Connected" : "No MIDI outputs";
  qs("#top-midi-label").textContent = outs.length ? `MIDI ${outs.length}` : "MIDI 0";
  qs("#top-midi-led").className = outs.length ? "led green" : "led amber";
  qs("#btn-top-midi").classList.toggle("connected", outs.length > 0);

  const sel = qs("#midi-out-select");
  sel.innerHTML = outs.length
    ? outs.map((o) => `<option value="${escHtml(o.id)}">${escHtml(o.name || o.id)}</option>`).join("")
    : `<option value="">No MIDI Output</option>`;
  if (outs.length && !outs.some((o) => o.id === state.selectedOutId)) state.selectedOutId = outs[0].id;
  sel.value = state.selectedOutId;

  ins.forEach((inp) => {
    inp.onmidimessage = (e) => {
      const [st, d1, d2] = e.data;
      if (st === 0xf8 || st === 0xfe) return;
      const hex = Array.from(e.data).map((b) => b.toString(16).padStart(2, "0").toUpperCase()).join(" ");
      logMidi(`IN  ${hex}  CH${(st & 0x0f) + 1}  d1=${d1 ?? "-"} d2=${d2 ?? "-"}`);
      pulseActivityBar(d1 || 0, "#1ca3d8");
    };
  });
}

function sendCC(ch, cc, val) {
  const status = 0xb0 | ((ch - 1) & 0x0f);
  const out = state.midiAccess && state.midiAccess.outputs.get(state.selectedOutId);
  const hex = [status, cc & 0x7f, val & 0x7f].map((b) => b.toString(16).padStart(2, "0").toUpperCase()).join(" ");
  if (!out) {
    logMidi(`SIM ${hex}  CH${ch} CC${cc}=${val}`);
    return { live: false, text: hex };
  }
  out.send([status, cc & 0x7f, val & 0x7f]);
  logMidi(`OUT ${hex}  CH${ch} CC${cc}=${val}`);
  return { live: true, text: hex };
}

function sendPC(ch, prog) {
  const status = 0xc0 | ((ch - 1) & 0x0f);
  const out = state.midiAccess && state.midiAccess.outputs.get(state.selectedOutId);
  const hex = [status, prog & 0x7f].map((b) => b.toString(16).padStart(2, "0").toUpperCase()).join(" ");
  if (!out) {
    logMidi(`SIM ${hex}  CH${ch} PC${prog}`);
    return { live: false, text: hex };
  }
  out.send([status, prog & 0x7f]);
  logMidi(`OUT ${hex}  CH${ch} PC${prog}`);
  return { live: true, text: hex };
}

function dispatchMidiActions(actions) {
  return (actions || []).map((a) => {
    const res =
      String(a.type || "cc").toLowerCase() === "pc"
        ? sendPC(Number(a.channel || 1), Number(a.number || 0))
        : sendCC(Number(a.channel || 1), Number(a.number || 0), Number(a.value || 0));
    pulseActivityBar(Number(a.number || 0), "#e0a319");
    return { label: a.label || `${a.device} ${a.type}`, live: res.live, wire: res.text };
  });
}

async function connectWebMidi() {
  if (!navigator.requestMIDIAccess) {
    qs("#midi-status-txt").textContent = "Use Chrome / Edge / Arc";
    toast("Web MIDI requires Chrome, Edge, Brave, or Arc.");
    return;
  }
  try {
    state.midiAccess = await navigator.requestMIDIAccess({ sysex: false });
    state.midiAccess.onstatechange = refreshMidiPorts;
    refreshMidiPorts();
    logMidi("MIDI READY");
  } catch (err) {
    logMidi(`MIDI DENIED: ${err.message}`);
  }
}

// ---------------------------------------------------------------------------
// 3-Mic Isolation, Live RMS Gate, Hands-Free VAD & Hold-to-Talk PTT
// ---------------------------------------------------------------------------

const isModel12Label = (l) => /model\s*12/i.test(String(l || ""));
const isVirtualLabel = (l) => /(blackhole|soundflower|loopback|vb-cable|teams audio|zoom audio|krisp)/i.test(String(l || ""));
const rankMic = (l) => {
  const s = String(l || "").toLowerCase();
  if (isModel12Label(s)) return 99;
  if (isVirtualLabel(s)) return 50;
  if (/(usb|scarlett|vocaster|mvx2u|shure|focusrite|rode)/.test(s)) return 0;
  return /(macbook|built-in|imac|mac mini)/.test(s) ? 2 : 1;
};

async function refreshAudioInputDevices() {
  const sel = qs("#ptt-device-select");
  const be = state.bridgeStatus && state.bridgeStatus.audio_inputs;
  const recName = be && be.recommended_ptt_device;
  const beList = (be && be.devices) || [];
  let list = [];
  if (navigator.mediaDevices && navigator.mediaDevices.enumerateDevices) {
    try { list = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === "audioinput"); } catch {}
  }
  const opts = list.length
    ? list.map((d, i) => ({ deviceId: d.deviceId, label: d.label || (beList[i] ? beList[i].name : `Input ${i + 1}`) }))
    : beList.length ? beList.map((d) => ({ deviceId: "", label: d.name })) : [{ deviceId: "", label: "Default Audio Input" }];

  state.mic.devices = opts;
  sel.innerHTML = opts
    .map((o, i) => `<option value="${escHtml(o.deviceId || `idx:${i}`)}">${escHtml(o.label + (isModel12Label(o.label) ? " [MIXER]" : ""))}</option>`)
    .join("");
  if (!state.mic.userPicked) {
    const pick =
      (recName && opts.find((o) => o.label.toLowerCase().includes(recName.toLowerCase()))) ||
      [...opts].sort((a, b) => rankMic(a.label) - rankMic(b.label))[0];
    if (pick) {
      state.mic.selectedDeviceId = pick.deviceId;
      state.mic.selectedLabel = pick.label;
      sel.value = pick.deviceId || `idx:${opts.indexOf(pick)}`;
    }
  }
  qs("#ptt-device-warning").classList.toggle("hidden", !isModel12Label(state.mic.selectedLabel));
}

async function ensureMicPipeline() {
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) throw new Error("Mic API unavailable");
  const id = state.mic.selectedDeviceId || "";
  if (state.mic.stream && state.mic.streamDeviceId === id && state.mic.audioCtx) {
    if (state.mic.audioCtx.state === "suspended") await state.mic.audioCtx.resume();
    return;
  }
  teardownMicPipeline();
  const c = { echoCancellation: false, noiseSuppression: true, autoGainControl: false };
  if (id && !id.startsWith("idx:")) c.deviceId = { exact: id };
  const stream = await navigator.mediaDevices.getUserMedia({ audio: c });
  const audioCtx = new (window.AudioContext || window.webkitAudioContext)();
  const sourceNode = audioCtx.createMediaStreamSource(stream);
  const analyserNode = audioCtx.createAnalyser();
  analyserNode.fftSize = 1024;
  const processorNode = audioCtx.createScriptProcessor(2048, 1, 1);
  const silentGain = audioCtx.createGain();
  silentGain.gain.value = 0.0; // Never leak command mic to speakers
  sourceNode.connect(analyserNode);
  sourceNode.connect(processorNode);
  processorNode.connect(silentGain);
  silentGain.connect(audioCtx.destination);
  processorNode.onaudioprocess = handleMicFrame;
  Object.assign(state.mic, { stream, streamDeviceId: id, audioCtx, sourceNode, analyserNode, processorNode, silentGain });
  await refreshAudioInputDevices();
  startMeterLoop();
}

function teardownMicPipeline() {
  if (state.mic.meterRaf) cancelAnimationFrame(state.mic.meterRaf);
  try {
    state.mic.processorNode?.disconnect();
    state.mic.sourceNode?.disconnect();
    state.mic.analyserNode?.disconnect();
    state.mic.silentGain?.disconnect();
  } catch {}
  state.mic.stream?.getTracks().forEach((t) => t.stop());
  state.mic.audioCtx?.close().catch(() => {});
  Object.assign(state.mic, { stream: null, streamDeviceId: "", audioCtx: null, sourceNode: null, analyserNode: null, processorNode: null, silentGain: null, meterRaf: 0 });
  const topFill = qs("#top-rms-fill");
  if (topFill) topFill.style.width = "0%";
}

function startMeterLoop() {
  const buf = new Float32Array(state.mic.analyserNode.fftSize);
  const tick = () => {
    if (!state.mic.analyserNode) return;
    state.mic.analyserNode.getFloatTimeDomainData(buf);
    let sq = 0; for (let i = 0; i < buf.length; i++) sq += buf[i] * buf[i];
    const rms = Math.sqrt(sq / buf.length);
    const db = rms <= 1e-3 ? -60 : Math.max(-60, Math.min(0, 20 * Math.log10(rms)));
    const pct = `${(((db + 60) / 60) * 100).toFixed(1)}%`;
    qs("#rms-meter-fill").style.width = pct;
    qs("#top-rms-fill").style.width = pct;
    qs("#rms-readout").textContent = `${db.toFixed(1)} dBFS`;
    state.mic.meterRaf = requestAnimationFrame(tick);
  };
  state.mic.meterRaf = requestAnimationFrame(tick);
}

function downsampleTo16k(samples, inRate) {
  if (inRate === 16000) return new Float32Array(samples);
  const ratio = inRate / 16000;
  const out = new Float32Array(Math.max(1, Math.floor(samples.length / ratio)));
  for (let i = 0; i < out.length; i++) out[i] = samples[Math.min(samples.length - 1, Math.floor(i * ratio))] || 0;
  return out;
}

function concatF32(chunks, total) {
  const out = new Float32Array(total);
  let off = 0;
  for (const ch of chunks) { out.set(ch, off); off += ch.length; }
  return out;
}

function encodeWav16kBase64(s) {
  const buf = new ArrayBuffer(44 + s.length * 2);
  const v = new DataView(buf);
  const w = (o, str) => { for (let i = 0; i < str.length; i++) v.setUint8(o + i, str.charCodeAt(i)); };
  w(0, "RIFF"); v.setUint32(4, 36 + s.length * 2, true); w(8, "WAVE"); w(12, "fmt ");
  v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
  v.setUint32(24, 16000, true); v.setUint32(28, 32000, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true);
  w(36, "data"); v.setUint32(40, s.length * 2, true);
  for (let i = 0; i < s.length; i++) {
    const c = Math.max(-1, Math.min(1, s[i]));
    v.setInt16(44 + i * 2, c < 0 ? c * 0x8000 : c * 0x7fff, true);
  }
  const bytes = new Uint8Array(buf);
  let bin = "";
  for (let i = 0; i < bytes.length; i += 8192) bin += String.fromCharCode(...bytes.subarray(i, i + 8192));
  return btoa(bin);
}

function setHfBadge(txt, cls = "") {
  const b = qs("#handsfree-state");
  if (b) { b.textContent = txt; b.className = `tag-pill ${cls}`; }
  qs("#btn-top-hf")?.classList.toggle("active", state.mic.handsFreeArmed);
}

function handleMicFrame(e) {
  const ds = downsampleTo16k(e.inputBuffer.getChannelData(0), e.inputBuffer.sampleRate || 48000);
  if (state.mic.drumRecActive) {
    state.mic.drumRecChunks.push(ds); state.mic.drumRecSampleCount += ds.length;
    if (state.mic.drumRecSampleCount >= state.mic.drumRecTargetSamples) {
      state.mic.drumRecActive = false;
      const merged = concatF32(state.mic.drumRecChunks, state.mic.drumRecSampleCount).subarray(0, state.mic.drumRecTargetSamples);
      const r = state.mic.drumRecResolve;
      state.mic.drumRecChunks = []; state.mic.drumRecSampleCount = 0; state.mic.drumRecResolve = null;
      if (r) r(merged);
    }
  }
  if (state.mic.pttActive) { state.mic.pttChunks.push(ds); state.mic.pttSampleCount += ds.length; }
  if (!state.mic.handsFreeArmed || state.mic.pttActive || state.mic.drumRecActive) return;

  let sq = 0; for (let i = 0; i < ds.length; i++) sq += ds[i] * ds[i];
  const rms = Math.sqrt(sq / Math.max(1, ds.length));
  const db = rms <= 1e-3 ? -60 : Math.max(-60, Math.min(0, 20 * Math.log10(rms)));
  const thr = Number(qs("#ptt-threshold").value);
  const frameMs = (ds.length / 16000) * 1000;

  state.mic.preRollChunks.push(ds); state.mic.preRollSamples += ds.length;
  while (state.mic.preRollSamples > 4000 && state.mic.preRollChunks.length > 1) {
    state.mic.preRollSamples -= state.mic.preRollChunks.shift().length;
  }
  if (!state.mic.handsFreeSpeaking) {
    if (db >= thr && !state.mic.inFlight) {
      state.mic.handsFreeSpeaking = true;
      state.mic.handsFreeChunks = [...state.mic.preRollChunks];
      state.mic.handsFreeSampleCount = state.mic.preRollSamples;
      state.mic.handsFreeSilenceMs = 0;
      setHfBadge("LISTENING", "warn");
    }
    return;
  }
  state.mic.handsFreeChunks.push(ds); state.mic.handsFreeSampleCount += ds.length;
  state.mic.handsFreeSilenceMs = db >= thr ? 0 : state.mic.handsFreeSilenceMs + frameMs;
  if (state.mic.handsFreeSilenceMs >= 750 || state.mic.handsFreeSampleCount >= 7 * 16000) {
    state.mic.handsFreeSpeaking = false;
    const merged = concatF32(state.mic.handsFreeChunks, state.mic.handsFreeSampleCount);
    state.mic.handsFreeChunks = []; state.mic.handsFreeSampleCount = 0; state.mic.handsFreeSilenceMs = 0;
    submitPtt(encodeWav16kBase64(merged), true, thr, null, "HF");
  }
}

async function submitPtt(wavB64, requireWakeWord, minRms, fallbackTranscript, label) {
  state.mic.inFlight = true;
  try {
    const res = await fetch("/api/ptt", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        wav_b64: wavB64,
        mime_type: "audio/wav",
        require_wake_word: requireWakeWord,
        min_rms_dbfs: minRms,
        execute_osc: qs("#voice-exec-osc").checked,
        fallback_transcript: fallbackTranscript,
      }),
    });
    const data = await res.json();
    if (data.gated) {
      qs("#voice-summary-bar").textContent = `[${label}] Gated (${data.levels?.rms_dbfs} dBFS)`;
      return;
    }
    if (data.stt && data.stt.text) qs("#voice-input").value = data.stt.text;
    if (data.execution) renderExecResult(data.execution, label);
    else qs("#voice-summary-bar").textContent = `[${label}] ${data.error || "No transcript"}`;
  } catch (err) {
    qs("#voice-summary-bar").textContent = `[${label}] Offline: ${err.message}`;
  } finally {
    state.mic.inFlight = false;
    setHfBadge(state.mic.handsFreeArmed ? "ARMED" : "IDLE", state.mic.handsFreeArmed ? "ok" : "");
  }
}

function renderExecResult(res, label = "") {
  const midi = dispatchMidiActions(res.midi_actions || []);
  const txt = `[${label}] ${res.summary || "Done"}`;
  qs("#voice-summary-bar").textContent = txt;
  toast(txt);
  const oscHtml =
    (res.osc_actions || []).map((a) => `<li><code>${escHtml(a.address)} ${escHtml(JSON.stringify(a.args || []))}</code></li>`).join("") ||
    `<li class="muted">None</li>`;
  const midiHtml =
    midi.map((m) => `<li><code>${m.live ? "LIVE" : "SIM"}</code> ${escHtml(m.label)}</li>`).join("") ||
    `<li class="muted">None</li>`;
  qs("#voice-packets").innerHTML = `<div class="packet-box"><h4>ABLETON OSC</h4><ul>${oscHtml}</ul></div><div class="packet-box"><h4>WEB MIDI</h4><ul>${midiHtml}</ul></div>`;

  // Execute any follow-on pipeline actions
  for (const p of res.pipeline_actions || []) {
    if (p.action === "capture_drum_beat") {
      switchView("session");
      recordDrumFromMic(Number((p.params && p.params.bars) || state.drumBars));
    }
  }
  fetchAbletonState();
}

async function runCommand(utterance) {
  const text = String(utterance || "").trim();
  if (!text) return;
  try {
    const res = await fetch("/api/command", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        utterance: text,
        require_wake_word: false,
        execute_osc: qs("#voice-exec-osc").checked,
      }),
    });
    renderExecResult(await res.json(), "CMD");
  } catch (err) {
    toast(`Bridge offline (${err.message})`);
  }
}

async function toggleHandsFree() {
  const btn = qs("#btn-handsfree-toggle");
  if (state.mic.handsFreeArmed) {
    state.mic.handsFreeArmed = false;
    btn.textContent = "ARM HANDS-FREE";
    btn.classList.remove("active");
    setHfBadge("IDLE");
    if (!state.mic.pttActive && !state.mic.drumRecActive) teardownMicPipeline();
    return;
  }
  try {
    await ensureMicPipeline();
    state.mic.handsFreeArmed = true;
    btn.textContent = "DISARM HANDS-FREE";
    btn.classList.add("active");
    setHfBadge("ARMED", "ok");
    toast("Hands-free armed. Start commands with \"studio\".");
  } catch (err) {
    toast(`Mic error: ${err.message}`);
  }
}

async function beginPtt() {
  if (state.mic.pttActive) return;
  try { await ensureMicPipeline(); } catch (err) { toast(`Mic error: ${err.message}`); return; }
  state.mic.pttActive = true; state.mic.pttChunks = []; state.mic.pttSampleCount = 0;
  qs("#btn-ptt-hold").classList.add("recording");
  qs("#btn-top-ptt").classList.add("recording");
  setHfBadge("REC", "critical");
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  state.mic.pttFallbackTranscript = "";
  if (SR) {
    const rec = new SR();
    rec.lang = "en-US"; rec.interimResults = true;
    let done; state.mic.pttSpeechEndedPromise = new Promise((r) => (done = r));
    rec.onresult = (e) => {
      state.mic.pttFallbackTranscript = Array.from(e.results).map((x) => x[0].transcript).join(" ").trim();
    };
    rec.onend = done; rec.onerror = done;
    try { rec.start(); state.mic.pttSpeechRec = rec; } catch { done(); }
  }
}

async function endPtt() {
  if (!state.mic.pttActive) return;
  state.mic.pttActive = false;
  qs("#btn-ptt-hold").classList.remove("recording");
  qs("#btn-top-ptt").classList.remove("recording");
  try { state.mic.pttSpeechRec?.stop(); } catch {}
  const samples = concatF32(state.mic.pttChunks, state.mic.pttSampleCount);
  state.mic.pttChunks = []; state.mic.pttSampleCount = 0;
  if (state.mic.pttSpeechEndedPromise) {
    await Promise.race([state.mic.pttSpeechEndedPromise, new Promise((r) => setTimeout(r, 250))]);
  }
  if (!state.mic.handsFreeArmed && !state.mic.drumRecActive) teardownMicPipeline();
  if (samples.length < 1600) {
    setHfBadge(state.mic.handsFreeArmed ? "ARMED" : "IDLE", state.mic.handsFreeArmed ? "ok" : "");
    return;
  }
  submitPtt(encodeWav16kBase64(samples), false, Number(qs("#ptt-threshold").value), state.mic.pttFallbackTranscript || null, "PTT");
}

// ---------------------------------------------------------------------------
// Initialization
// ---------------------------------------------------------------------------

function init() {
  buildClockRing();
  renderPatchModules();
  renderDrumGrid();
  drawMinilogueScopes();
  initKnobs();

  // Hash route support (#session, #hud, #patch, #manuals)
  const initialHash = location.hash.replace(/^#/, "").toLowerCase();
  if (VALID_VIEWS.includes(initialHash)) switchView(initialHash, false);
  window.addEventListener("hashchange", () => {
    const h = location.hash.replace(/^#/, "").toLowerCase();
    if (VALID_VIEWS.includes(h)) switchView(h, false);
  });

  // View switchers
  qsa(".seg-btn").forEach((b) => b.addEventListener("click", () => switchView(b.dataset.view)));
  qs("#btn-hud-to-session").addEventListener("click", () => switchView("session"));
  qs("#btn-hud-to-patch").addEventListener("click", () => switchView("patch"));
  qs("#btn-patch-to-session").addEventListener("click", () => switchView("session"));

  // I/O Drawer
  qs("#btn-open-io").addEventListener("click", openIoDrawer);
  qs("#btn-close-io").addEventListener("click", closeIoDrawer);
  qs("#io-backdrop").addEventListener("click", closeIoDrawer);

  // Rig setup, new session, diagnostics & track creation / duplication
  qs("#conn-pill")?.addEventListener("click", () => {
    switchView("session");
    testAbletonLink();
  });
  qs("#btn-diag-open-ableton")?.addEventListener("click", () => openAbletonLive(false));
  qs("#btn-diag-new-session")?.addEventListener("click", () => startNewAbletonSession(false));
  qs("#btn-diag-install-osc")?.addEventListener("click", installOrRepairAbletonOsc);
  qs("#btn-diag-test-osc")?.addEventListener("click", testAbletonLink);
  qs("#btn-setup-tracks").addEventListener("click", setupStudioTracks);
  qs("#btn-new-session")?.addEventListener("click", () => startNewAbletonSession(false));
  qs("#btn-dup-track").addEventListener("click", (e) => duplicateTrack(state.selectedTrackIdx ?? 0, e.shiftKey));
  qs("#btn-add-audio").addEventListener("click", () => sendTrackUpdate({ action: "create_audio" }));
  qs("#btn-add-midi").addEventListener("click", () => sendTrackUpdate({ action: "create_midi" }));
  qs("#btn-stop-clips").addEventListener("click", () => sendTransport({ action: "stop_all_clips" }));
  qs("#hud-prime-all").addEventListener("click", () => applyPreset("full_band"));
  qs("#hud-disarm-all").addEventListener("click", () => applyPreset("disarm_all"));

  // Transport controls
  qs("#btn-tap-tempo").addEventListener("click", () => sendTransport({ action: "tap_tempo" }));
  qs("#bpm-up").addEventListener("click", () => sendTransport({ action: "set_tempo", bpm: Number(state.session.song.tempo || 130) + 1 }));
  qs("#bpm-down").addEventListener("click", () => sendTransport({ action: "set_tempo", bpm: Number(state.session.song.tempo || 130) - 1 }));
  qs("#tb-bpm-input").addEventListener("change", (e) => sendTransport({ action: "set_tempo", bpm: Number(e.target.value) }));
  qs("#cnt-select").addEventListener("change", (e) => sendTransport({ action: "set_count_in", bars: Number(e.target.value) }));

  qs("#tr-play").addEventListener("click", () => sendTransport({ action: state.session.song.is_playing ? "stop" : "play" }));
  qs("#tr-stop").addEventListener("click", () => {
    state.step = 0; state.bar = 1;
    sendTransport({ action: "stop" });
  });
  qs("#tr-rec").addEventListener("click", () => sendTransport({ action: "arrangement_record" }));
  qs("#tr-session-rec").addEventListener("click", () => sendTransport({ action: "session_record" }));
  qs("#tr-loop").addEventListener("click", () => sendTransport({ action: "loop" }));
  qs("#tr-click").addEventListener("click", () => sendTransport({ action: "metronome" }));
  qs("#tr-capture").addEventListener("click", () => { sendTransport({ action: "capture_midi" }); toast("Capture MIDI sent"); });
  qs("#tr-undo").addEventListener("click", () => { sendTransport({ action: "undo" }); toast("Undo sent to Ableton"); });

  qs("#hud-play").addEventListener("click", () => sendTransport({ action: state.session.song.is_playing ? "stop" : "play" }));
  qs("#hud-stop").addEventListener("click", () => { state.step = 0; state.bar = 1; sendTransport({ action: "stop" }); });
  qs("#hud-rec").addEventListener("click", () => sendTransport({ action: "arrangement_record" }));

  // Spotlight Cmd+K
  const runSpotlight = () => {
    const q = qs("#spotlight-input").value.trim();
    if (!q) return;
    if (/(ableton|open|launch|bpm|prime|arm|disarm|duplicate|clone|add another|loop|cutoff|drum|play|stop|undo|scene|track|monitor|tap|session record|studio)/i.test(q)) {
      runCommand(q);
    } else {
      switchView("manuals");
      qs("#search-input").value = q;
      runSearch();
    }
  };
  qs("#spotlight-go").addEventListener("click", runSpotlight);
  qs("#spotlight-input").addEventListener("keydown", (e) => { if (e.key === "Enter") runSpotlight(); });

  // Global keyboard shortcuts (Cmd+K, Cmd+D duplicate, Escape, Space play/stop, Hold V for PTT)
  window.addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      qs("#spotlight-input").focus();
      qs("#spotlight-input").select();
      return;
    }
    if (e.key === "Escape") {
      if (qs("#chunk-dialog").open) qs("#chunk-dialog").close();
      closeIoDrawer();
      return;
    }
    const tag = (document.activeElement && document.activeElement.tagName) || "";
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "d") {
      e.preventDefault();
      duplicateTrack(state.selectedTrackIdx ?? 0, e.shiftKey);
      return;
    }
    if (e.code === "Space" && !e.repeat) {
      e.preventDefault();
      sendTransport({ action: state.session.song.is_playing ? "stop" : "play" });
    } else if (e.key.toLowerCase() === "v" && !e.repeat && !state.vKeyHeld) {
      state.vKeyHeld = true;
      beginPtt();
    }
  });
  window.addEventListener("keyup", (e) => {
    if (e.key.toLowerCase() === "v" && state.vKeyHeld) {
      state.vKeyHeld = false;
      endPtt();
    }
  });

  // Drum Rack Deck
  qs("#drum-bars").addEventListener("change", (e) => {
    state.drumBars = Number(e.target.value);
    renderDrumGrid();
  });
  qs("#btn-drum-demo").addEventListener("click", runDrumDemo);
  qs("#btn-drum-rec").addEventListener("click", () => recordDrumFromMic());
  qs("#btn-drum-clear").addEventListener("click", () => {
    state.drumNotes.clear();
    renderDrumGrid();
    qs("#drum-meta").textContent = "Pattern cleared. Click steps or record from mic.";
  });
  qs("#btn-drum-push").addEventListener("click", () => pushCustomDrumClip(true));

  // Minilogue & RC-500 hardware buttons
  qs("#ml-pc-down").addEventListener("click", () => {
    state.mlPatch = Math.max(1, state.mlPatch - 1);
    qs("#ml-pc-val").textContent = String(state.mlPatch).padStart(2, "0");
    sendPC(3, state.mlPatch - 1);
  });
  qs("#ml-pc-up").addEventListener("click", () => {
    state.mlPatch = Math.min(100, state.mlPatch + 1);
    qs("#ml-pc-val").textContent = String(state.mlPatch).padStart(2, "0");
    sendPC(3, state.mlPatch - 1);
  });
  qs("#rc-mem-down").addEventListener("click", () => {
    state.rcMemory = Math.max(1, state.rcMemory - 1);
    qs("#rc-mem-val").textContent = String(state.rcMemory).padStart(2, "0");
    sendPC(14, state.rcMemory - 1);
  });
  qs("#rc-mem-up").addEventListener("click", () => {
    state.rcMemory = Math.min(99, state.rcMemory + 1);
    qs("#rc-mem-val").textContent = String(state.rcMemory).padStart(2, "0");
    sendPC(14, state.rcMemory - 1);
  });
  qsa("[data-midi-cc]").forEach((b) => {
    b.addEventListener("click", () => {
      sendCC(Number(b.dataset.midiCh), Number(b.dataset.midiCc), Number(b.dataset.midiVal));
      if (b.dataset.loop) cycleRcLoop(Number(b.dataset.loop));
      pulseActivityBar(Number(b.dataset.midiCc), "#e0a319");
    });
  });

  // Patch cable filters & module inspection
  qsa(".cf-btn").forEach((b) =>
    b.addEventListener("click", () => {
      state.cableFilter = b.dataset.cable;
      qsa(".cf-btn").forEach((x) => x.classList.toggle("active", x === b));
      drawPatchCables();
    })
  );
  qsa("[data-inspect]").forEach((el) => {
    el.addEventListener("click", (e) => {
      if (e.target.closest("button")) return;
      const dev = el.dataset.inspect;
      switchView("manuals");
      if (dev === "aux1-pedals") {
        qs("#ask-input").value = "How do AUX 1 and SUB interact so global pedals and RC-500 never form a feedback loop?";
        runReferenceQuery();
      } else {
        state.selectedDevice = dev;
        if (state.index) renderDeviceFilters();
        runSearch();
      }
    });
  });

  // Voice / MIDI / Update controls
  qs("#btn-top-midi").addEventListener("click", connectWebMidi);
  qs("#btn-top-update")?.addEventListener("click", runSystemUpdate);
  qs("#btn-midi-connect").addEventListener("click", connectWebMidi);
  qs("#midi-out-select").addEventListener("change", (e) => { state.selectedOutId = e.target.value; });
  qs("#btn-top-hf").addEventListener("click", toggleHandsFree);
  qs("#btn-handsfree-toggle").addEventListener("click", toggleHandsFree);
  qs("#btn-top-ptt").addEventListener("pointerdown", (e) => { e.preventDefault(); beginPtt(); });
  qs("#btn-ptt-hold").addEventListener("pointerdown", (e) => { e.preventDefault(); beginPtt(); });
  window.addEventListener("pointerup", endPtt);
  qs("#btn-voice-parse").addEventListener("click", () => runCommand(qs("#voice-input").value));

  const thr = qs("#ptt-threshold");
  const syncThr = () => {
    qs("#ptt-threshold-val").textContent = `${thr.value} dBFS`;
    qs("#rms-threshold-marker").style.left = `${(((Number(thr.value) + 60) / 60) * 100).toFixed(1)}%`;
  };
  thr.addEventListener("input", syncThr); syncThr();
  qs("#ptt-device-select").addEventListener("change", (e) => {
    state.mic.userPicked = true;
    state.mic.selectedDeviceId = e.target.value;
    state.mic.selectedLabel = e.target.options[e.target.selectedIndex]?.textContent || "";
    qs("#ptt-device-warning").classList.toggle("hidden", !isModel12Label(state.mic.selectedLabel));
  });
  qs("#btn-refresh-mics").addEventListener("click", refreshAudioInputDevices);

  // Manuals search & advisor
  qs("#search-input").addEventListener("input", runSearch);
  qs("#quick-only").addEventListener("change", runSearch);
  qs("#modal-close").addEventListener("click", () => qs("#chunk-dialog").close());
  qsa(".ask-mode").forEach((b) =>
    b.addEventListener("click", () => {
      state.askMode = b.dataset.mode;
      qsa(".ask-mode").forEach((x) => x.classList.toggle("active", x === b));
    })
  );
  qs("#btn-ask-run").addEventListener("click", runReferenceQuery);
  qs("#ask-input").addEventListener("keydown", (e) => { if (e.key === "Enter") runReferenceQuery(); });

  window.addEventListener("resize", () => {
    if (state.view === "patch") drawPatchCables();
  });

  // Boot & start 2-way Ableton polling + diagnostics
  loadData();
  probeBridgeStatus();
  fetchAbletonState();
  fetchAbletonDiagnostics();
  startVuTimer();
  state.pollIntervalMs = 1500;
  state.pollTimer = setInterval(fetchAbletonState, state.pollIntervalMs);
  state.diagTimer = setInterval(() => {
    if (!state.session.osc_reachable) fetchAbletonDiagnostics();
  }, 5000);
  state.statusTimer = setInterval(probeBridgeStatus, 6000);
}

document.addEventListener("DOMContentLoaded", init);
