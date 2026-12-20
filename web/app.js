/* Studio Rig — OLED C→A Recording/Looping HUD + Modular Colored-Cable Patchbay */

const state = {
  view: "hud",
  bpm: 130,
  playing: false,
  recording: false,
  clickOn: true,
  step: 0,
  bar: 1,
  clockTimer: 0,
  armedTracks: new Set([0, 1, 2, 3, 4, 6]),
  loopState: { 1: "idle", 2: "idle" },
  cableFilter: "all",
  knobs: { 43: 90, 44: 24, 24: 40, 30: 64 },
  index: null,
  midiSpecs: null,
  selectedDevice: "all",
  askMode: "search",
  bridgeOnline: false,
  bridgeStatus: null,
  midiAccess: null,
  selectedOutId: "",
  midiLogLines: [],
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
    if (!t) { if (inList) { parts.push("</ul>"); inList = false; } continue; }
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

function toast(msg) {
  const el = qs("#hud-toast");
  if (el) el.textContent = msg;
}

// ---------------------------------------------------------------------------
// View Routing (HUD <-> PATCH <-> DOCS <-> MIC)
// ---------------------------------------------------------------------------

function switchView(viewName) {
  state.view = viewName;
  qsa(".seg-btn").forEach((b) => {
    const active = b.dataset.view === viewName;
    b.classList.toggle("active", active);
    b.setAttribute("aria-selected", String(active));
  });
  qsa(".view").forEach((v) => v.classList.toggle("active", v.id === `view-${viewName}`));
  requestAnimationFrame(() => {
    if (viewName === "hud") drawHudCables();
    if (viewName === "patch") drawPatchCables();
  });
}

// ---------------------------------------------------------------------------
// HUD Clock Ring, Oscilloscope & Interactive SVG Colored Patch Cables
// ---------------------------------------------------------------------------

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
      `fill="none" stroke="${isBeat ? "#2b2f3d" : "#181c25"}" stroke-width="${isBeat ? 9 : 6}" stroke-linecap="round" />`
    );
  }
  svg.innerHTML = segs.join("");
  updateClockVisuals();
}

function updateClockVisuals() {
  const cur = state.step % 16;
  const beat = Math.floor(cur / 4) + 1;
  qsa(".clk-seg").forEach((el) => {
    const i = Number(el.dataset.step);
    if (i === cur) {
      el.setAttribute("stroke", state.recording ? "#ff5252" : "#ffab00");
      el.style.filter = state.recording ? "drop-shadow(0 0 8px #ff5252)" : "drop-shadow(0 0 8px #ffab00)";
    } else if (i < cur && state.playing) {
      el.setAttribute("stroke", i % 4 === 0 ? "#8a682a" : "#3a3222");
      el.style.filter = "none";
    } else {
      el.setAttribute("stroke", i % 4 === 0 ? "#2e3342" : "#181b24");
      el.style.filter = "none";
    }
  });
  qs("#hud-bar").textContent = `BAR ${String(state.bar).padStart(2, "0")} · ${beat}`;
  qs("#hud-bpm").textContent = Math.round(state.bpm);
  qs("#tb-bpm").textContent = state.bpm.toFixed(2);
  const pb = qs("#patch-bpm-badge");
  if (pb) pb.textContent = `${state.bpm.toFixed(2)} BPM · 4/4`;
  qs("#clock-status").textContent = state.recording
    ? "RECORDING · ABLETON CLK"
    : state.playing
      ? "PLAYING · ABLETON CLK"
      : "STOPPED · ABLETON CLK";
  qs("#tr-play").classList.toggle("active", state.playing);
  qs("#tr-rec").classList.toggle("active", state.recording);
  qs("#tr-click").classList.toggle("active", state.clickOn);

  // Sync FA-08 mini sequencer strip
  qsa("#hud-fa-steps i").forEach((el, idx) => el.classList.toggle("on", idx === Math.floor(cur / 2)));

  // Animate RC-500 active loop progress arcs
  [1, 2].forEach((t) => {
    const arc = qs(`#lr-arc-${t}`);
    const st = state.loopState[t];
    if (!arc) return;
    if (st === "idle") {
      arc.style.strokeDashoffset = "172";
    } else {
      const frac = (cur + 1) / 16;
      arc.style.strokeDashoffset = String((226.2 * (1 - frac)).toFixed(1));
    }
  });
}

function setBpm(next) {
  state.bpm = Math.max(40, Math.min(240, Number(next)));
  updateClockVisuals();
  if (state.playing) startClockLoop();
  if (state.bridgeOnline) {
    fetch("/api/command", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ utterance: `set tempo to ${state.bpm}`, require_wake_word: false, execute_osc: true }),
    }).catch(() => {});
  }
}

function startClockLoop() {
  clearInterval(state.clockTimer);
  const stepMs = (60 / state.bpm / 4) * 1000;
  state.clockTimer = setInterval(() => {
    state.step = (state.step + 1) % 16;
    if (state.step === 0) state.bar += 1;
    updateClockVisuals();
    pulseActivityBar(state.step, state.recording ? "#ff5252" : "#00e5ff");
  }, stepMs);
}

function drawMinilogueScopes() {
  const cutoff = state.knobs[43] / 127;
  const reso = state.knobs[44] / 127;
  const lfo = state.knobs[24] / 127;
  ["#minilogue-scope", "#patch-scope"].forEach((sel) => {
    const svg = qs(sel);
    if (!svg) return;
    const w = sel === "#patch-scope" ? 260 : 220;
    const h = sel === "#patch-scope" ? 54 : 42;
    const freq = 1.6 + lfo * 3.8;
    const amp = (h * 0.22) + cutoff * (h * 0.2);
    const pts = [];
    for (let x = 0; x <= w; x += 3) {
      const t = (x / w) * Math.PI * 2 * freq;
      const harmonic = Math.sin(t * 2) * reso * 0.45 * cutoff;
      const y = h / 2 - (Math.sin(t) + harmonic) * (amp * 0.72);
      pts.push(`${x === 0 ? "M" : "L"}${x} ${y.toFixed(1)}`);
    }
    svg.innerHTML =
      `<line x1="0" y1="${h / 2}" x2="${w}" y2="${h / 2}" stroke="#1c202a" stroke-width="1"/>` +
      `<path d="${pts.join(" ")}" fill="none" stroke="#ff2e97" stroke-width="2" style="filter:drop-shadow(0 0 5px rgba(255,46,151,0.6))"/>`;
  });
}

function makeBezier(svg, x1, y1, x2, y2, color, opts = {}) {
  const dx = Math.abs(x2 - x1);
  const cx1 = x1 + (opts.dir1 ?? (x2 > x1 ? 1 : -1)) * Math.max(44, dx * 0.45);
  const cx2 = x2 - (opts.dir2 ?? (x2 > x1 ? 1 : -1)) * Math.max(44, dx * 0.45);
  const d = `M ${x1.toFixed(1)} ${y1.toFixed(1)} C ${cx1.toFixed(1)} ${y1.toFixed(1)}, ${cx2.toFixed(1)} ${y2.toFixed(1)}, ${x2.toFixed(1)} ${y2.toFixed(1)}`;
  const cls = opts.dim ? "cable-dim" : "";
  const strokeDash = opts.dotted ? `stroke-dasharray="3 6"` : "";
  svg.insertAdjacentHTML(
    "beforeend",
    `<path class="${cls}" d="${d}" fill="none" stroke="${color}" stroke-width="${opts.width || 2.1}" stroke-opacity="${opts.opacity || 0.78}" ${strokeDash} style="filter:drop-shadow(0 0 5px ${color}88)" />` +
    (opts.flow && !opts.dim ? `<path class="cable-flow" d="${d}" fill="none" stroke="#ffffff" stroke-width="1.6" stroke-opacity="0.7" />` : "")
  );
}

function centerIn(el, container, anchor = "center") {
  const r = el.getBoundingClientRect();
  const c = container.getBoundingClientRect();
  let x = r.left - c.left + r.width / 2;
  let y = r.top - c.top + r.height / 2;
  if (anchor === "left") x = r.left - c.left;
  if (anchor === "right") x = r.right - c.left;
  return [x, y];
}

function drawHudCables() {
  const stage = qs("#hud-stage");
  const svg = qs("#hud-cables");
  if (!stage || !svg || !qs("#view-hud").classList.contains("active")) return;
  svg.innerHTML = "";
  const ring = qs("#clock-ring-svg");
  if (!ring) return;
  const [rx, ry] = centerIn(ring, stage);

  const pairs = [
    ["#hud-model12", "right", rx - 140, ry - 48, "#d4d8e2", { flow: true, width: 1.8 }],
    ["#hud-pedals", "right", rx - 145, ry, "#00e676", { flow: true }],
    ["#hud-casio", "right", rx - 130, ry + 78, "#b2ff1f", { flow: true }],
    ["#hud-rc500", "left", rx + 135, ry - 60, "#ffab00", { flow: true, width: 2.6 }],
    ["#hud-fa08", "left", rx + 148, ry + 4, "#00e5ff", { flow: true }],
    ["#hud-minilogue", "left", rx + 125, ry + 82, "#ff2e97", { flow: true }],
  ];
  for (const [sel, side, tx, ty, color, opts] of pairs) {
    const el = qs(sel);
    if (!el) continue;
    const [sx, sy] = centerIn(el, stage, side);
    makeBezier(svg, sx, sy, tx, ty, color, opts);
  }
  // Cross arc linking Model 12 SUB -> BOSS RC-500 over top
  const m12 = qs("#hud-model12"), rc = qs("#hud-rc500");
  if (m12 && rc) {
    const [x1, y1] = centerIn(m12, stage, "right");
    const [x2, y2] = centerIn(rc, stage, "left");
    const d = `M ${x1.toFixed(1)} ${(y1 - 24).toFixed(1)} Q ${((x1 + x2) / 2).toFixed(1)} ${(Math.min(y1, y2) - 96).toFixed(1)} ${x2.toFixed(1)} ${(y2 - 26).toFixed(1)}`;
    svg.insertAdjacentHTML("beforeend", `<path d="${d}" fill="none" stroke="#ffab00" stroke-width="2" stroke-opacity="0.72" style="filter:drop-shadow(0 0 6px rgba(255,171,0,0.55))" /><path class="cable-flow" d="${d}" fill="none" stroke="#fff3c4" stroke-width="1.3" stroke-opacity="0.7"/>`);
  }
}

function drawPatchCables() {
  const canvas = qs("#patchbay-canvas");
  const svg = qs("#patch-cables");
  if (!canvas || !svg || !qs("#view-patch").classList.contains("active")) return;
  svg.innerHTML = "";
  const f = state.cableFilter;
  const dim = (kind) => f !== "all" && f !== kind;

  const links = [
    // USB-MIDI & Clock (Cyan)
    ["#jk-ab-clk", "#jk-fa-midi", "#00e5ff", "midi", { flow: true }],
    ["#jk-ab-clk", "#jk-ml-midi", "#00e5ff", "midi", { flow: true }],
    ["#jk-ab-clk", "#jk-rc-midi", "#00e5ff", "midi", { flow: true }],
    ["#jk-m12-din", "#jk-cs-midi", "#00e5ff", "midi", { flow: true }],
    // MIDI CC / Automation (Magenta)
    ["#jk-fa-cc", "#jk-ml-cc", "#ff2e97", "cc", { flow: true }],
    ["#jk-ab-cc", "#jk-ml-cc", "#ff2e97", "cc", { flow: true }],
    // SUB -> RC-500 Looper (Amber)
    ["#jk-m12-sub", "#jk-rc-in", "#ffab00", "sub", { flow: true, width: 2.8 }],
    ["#jk-rc-out", "#jk-m12-910", "#ffab00", "sub", { flow: true, width: 2.4 }],
    // AUX 1 -> Global Pedals -> CH 6 (Emerald)
    ["#jk-m12-aux1", "#jk-pd-in", "#00e676", "aux", { flow: true, width: 2.6 }],
    ["#jk-pd-out", "#jk-m12-ch6", "#00e676", "aux", { flow: true, width: 2.4 }],
    // Direct Audio (Silver dotted)
    ["#jk-fa-aud", "#jk-m12-fa", "#cfd5e2", "audio", { dotted: true, width: 1.8 }],
    ["#jk-ml-aud", "#jk-m12-ml", "#cfd5e2", "audio", { dotted: true, width: 1.8 }],
    ["#jk-cs-aud", "#jk-m12-cs", "#cfd5e2", "audio", { dotted: true, width: 1.8 }],
    ["#jk-mc-1", "#jk-m12-mic1", "#cfd5e2", "audio", { dotted: true, width: 1.8 }],
    ["#jk-mc-2", "#jk-m12-mic2", "#cfd5e2", "audio", { dotted: true, width: 1.8 }],
  ];

  for (const [a, b, color, kind, opts] of links) {
    const ea = qs(a), eb = qs(b);
    if (!ea || !eb) continue;
    const [x1, y1] = centerIn(ea, canvas);
    const [x2, y2] = centerIn(eb, canvas);
    makeBezier(svg, x1, y1, x2, y2, color, { ...opts, dim: dim(kind) });
  }
}

function buildPatchModules() {
  const strips = [
    { ch: "CH1", name: "SM58", color: "#ff5252", lvl: 74, sub: false, aux: true },
    { ch: "CH2", name: "GTR", color: "#ff8f32", lvl: 68, sub: true, aux: true },
    { ch: "CH3", name: "BASS", color: "#ffab00", lvl: 72, sub: true, aux: false },
    { ch: "CH4", name: "KORG", color: "#ff2e97", lvl: 60, sub: false, aux: true },
    { ch: "CH5", name: "CSIO", color: "#b2ff1f", lvl: 52, sub: false, aux: true },
    { ch: "CH6", name: "FX RT", color: "#00e676", lvl: 58, sub: false, aux: "lock" },
    { ch: "7/8", name: "FA08", color: "#00e5ff", lvl: 80, sub: true, aux: false },
    { ch: "9/10", name: "RC500", color: "#2979ff", lvl: 76, sub: "lock", aux: false },
  ];
  qs("#patch-mixer-strips").innerHTML = strips
    .map(
      (s) => `
      <div class="m-strip">
        <div class="m-strip-head" style="background:${s.color}">${s.ch}</div>
        <div class="m-fader-track">
          <div class="m-fader-fill" style="height:${s.lvl}%"></div>
          <div class="m-fader-cap" style="bottom:${s.lvl - 4}%"></div>
        </div>
        <span class="mono" style="font-size:8px;color:#b8bfce">${s.name}</span>
        <div class="m-btn ${s.sub === "lock" ? "lock" : s.sub ? "on-sub" : ""}">${s.sub === "lock" ? "SUB0" : "SUB"}</div>
        <div class="m-btn ${s.aux === "lock" ? "lock" : s.aux ? "on-aux" : ""}">${s.aux === "lock" ? "AUX0" : "AUX1"}</div>
      </div>`
    )
    .join("");

  qs("#patch-fa-pads").innerHTML = Array.from({ length: 16 }, (_, i) => `<i class="fa-pad ${[0, 3, 6, 8, 12, 14].includes(i) ? "on" : ""}"></i>`).join("");
  qs("#hud-fa-steps").innerHTML = Array.from({ length: 8 }, (_, i) => `<i class="${i === 0 ? "on" : ""}"></i>`).join("");
  qs("#activity-bars").innerHTML = Array.from({ length: 16 }, () => `<i></i>`).join("");
}

function pulseActivityBar(idx, color = "#00e5ff") {
  const bars = qsa("#activity-bars i");
  const el = bars[idx % bars.length];
  if (!el) return;
  el.style.height = `${45 + Math.random() * 55}%`;
  el.style.background = color;
  el.classList.add("hot");
  setTimeout(() => {
    el.style.height = "18%";
    el.style.background = "#1d2230";
    el.classList.remove("hot");
  }, 140);
}

// ---------------------------------------------------------------------------
// Interactive SVG Rotary Encoder Knobs (Bottom Dock -> Live Web MIDI CC!)
// ---------------------------------------------------------------------------

function renderKnobSvg(unit) {
  const val = Number(unit.dataset.val || 0);
  const color = unit.dataset.color || "#00e5ff";
  const frac = val / 127;
  const cx = 24, cy = 24, r = 18;
  const start = (135 * Math.PI) / 180;
  const sweep = (270 * frac * Math.PI) / 180;
  const arcPt = (a) => [cx + r * Math.cos(a), cy + r * Math.sin(a)];
  const [sx, sy] = arcPt(start);
  const [ex, ey] = arcPt(start + sweep);
  const [bx, by] = arcPt(start + (270 * Math.PI) / 180);
  const large = 270 * frac > 180 ? 1 : 0;
  const [px, py] = [cx + 12 * Math.cos(start + sweep), cy + 12 * Math.sin(start + sweep)];

  unit.querySelector(".knob-svg").innerHTML =
    `<path d="M ${sx.toFixed(1)} ${sy.toFixed(1)} A ${r} ${r} 0 1 1 ${bx.toFixed(1)} ${by.toFixed(1)}" fill="none" stroke="#1f2330" stroke-width="3.5" stroke-linecap="round"/>` +
    (frac > 0.01 ? `<path d="M ${sx.toFixed(1)} ${sy.toFixed(1)} A ${r} ${r} 0 ${large} 1 ${ex.toFixed(1)} ${ey.toFixed(1)}" fill="none" stroke="${color}" stroke-width="3.5" stroke-linecap="round" style="filter:drop-shadow(0 0 4px ${color}aa)"/>` : "") +
    `<circle cx="24" cy="24" r="12" fill="#101218" stroke="#2c3242" stroke-width="1"/>` +
    `<line x1="24" y1="24" x2="${px.toFixed(1)}" y2="${py.toFixed(1)}" stroke="#ffffff" stroke-width="1.8" stroke-linecap="round"/>`;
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
// Data Loading, Status Probe, Inspector & Search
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

    qs("#index-status").textContent = `${state.index.chunk_count} chunks · ${Object.keys(state.index.devices).length} gear groups`;
    renderDeviceFilters();
    runSearch();
    renderTroubleshooting(trb.scenarios || []);
    renderMidiSpecs(state.midiSpecs);
  } catch (err) {
    qs("#index-status").textContent = `offline (${err.message})`;
  }
}

async function probeBridgeStatus() {
  const pill = qs("#bridge-dot");
  const sttBadge = qs("#ptt-stt-badge");
  try {
    const res = await fetch("/api/status", { cache: "no-store" });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    state.bridgeOnline = true;
    state.bridgeStatus = data;

    const oscLive = data.osc && data.osc.reachable;
    pill.className = `led-pill ${oscLive ? "ok" : "warn"}`;
    pill.innerHTML = `<i class="led ${oscLive ? "green" : "amber"}"></i>${oscLive ? "OSC LIVE" : "BRIDGE"}`;

    const pref = data.stt && data.stt.preferred_backend;
    sttBadge.textContent = pref ? `STT: ${pref}` : "STT: Web Speech fallback";
    sttBadge.className = `tag-pill ${pref ? "ok" : "warn"}`;

    if (data.openclaw) {
      const m = String(data.openclaw.target_model || "").includes("helium") ? "Gemini Helium" : data.openclaw.target_model;
      qs("#ask-model-badge").textContent = `OpenClaw · ${m} (${data.openclaw.gateway_reachable ? "gw" : "local"})`;
    }
    qs("#ask-offline-hint").classList.add("hidden");
    await refreshAudioInputDevices();
  } catch {
    state.bridgeOnline = false;
    pill.className = "led-pill warn";
    pill.innerHTML = `<i class="led amber"></i>OFFLINE`;
    sttBadge.textContent = "STT: bridge offline";
    await refreshAudioInputDevices();
  }
}

function renderDeviceFilters() {
  const row = qs("#device-filters");
  const items = [["all", "All"], ...Object.entries(state.index.devices)];
  row.innerHTML = items.map(([id, label]) => `<button class="chip ${state.selectedDevice === id ? "active" : ""}" data-dev="${escHtml(id)}">${escHtml(label)}</button>`).join("");
  row.querySelectorAll(".chip").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.selectedDevice = btn.dataset.dev;
      row.querySelectorAll(".chip").forEach((b) => b.classList.toggle("active", b === btn));
      qs("#ask-scope-badge").textContent = state.selectedDevice === "all" ? "Scope: All Gear" : `Scope: ${state.index.devices[state.selectedDevice]}`;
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
      const snip = ch.text.slice(0, 220);
      return `<article class="result-card" data-cid="${escHtml(ch.id)}">
        <div class="box-head" style="margin:0;"><span class="tag-pill ${isQ ? "ok" : "cyan"}">${escHtml(ch.device_label)}</span><span class="mono muted small">${isQ ? "REF" : `p.${ch.page}`}</span></div>
        <h3 class="result-title">${highlight(ch.heading, terms)}</h3>
        <p class="result-snippet">${highlight(snip, terms)}</p>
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
      body: JSON.stringify({ query, device: state.selectedDevice === "all" ? null : state.selectedDevice, mode: state.askMode, allow_llm: true }),
    });
    const data = await res.json();
    if (!res.ok || !data.ok) throw new Error(data.error || `HTTP ${res.status}`);
    qs("#ask-offline-hint").classList.add("hidden");
    const pb = qs("#ask-provider-badge");
    pb.textContent = `${data.provider} · ${data.model}`; pb.classList.remove("hidden");
    qs("#ask-warnings").innerHTML = (data.safety_warnings || []).map((w) => `<div class="warn-strip mono">Safety: ${escHtml(w)}</div>`).join("");
    qs("#ask-answer").innerHTML = renderAdvisorMarkdown(data.answer || "");
    const cits = data.citations || [];
    qs("#ask-citations").innerHTML = cits.map((c) => `<button class="chip citation" data-cid="${escHtml(c.id)}">${escHtml(c.device_label)} p.${escHtml(c.page)}</button>`).join("");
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
    btn.disabled = false; btn.textContent = "Query";
  }
}

function renderTroubleshooting(scenarios) {
  qs("#troubleshooting-list").innerHTML = scenarios
    .map((sc, i) => {
      const cls = sc.severity === "critical" ? "critical" : sc.severity === "warning" ? "warn" : "cyan";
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
    qsa("#rc500-pads .pad-btn").forEach((b) => b.addEventListener("click", () => sendCC(Number(b.dataset.ch), Number(b.dataset.cc), Number(b.dataset.val))));
  }
}

// ---------------------------------------------------------------------------
// Web MIDI Engine
// ---------------------------------------------------------------------------

function logMidi(line) {
  state.midiLogLines.unshift(line);
  if (state.midiLogLines.length > 3) state.midiLogLines.pop();
  qs("#midi-log").textContent = state.midiLogLines.join("\n");
}

function refreshMidiPorts() {
  if (!state.midiAccess) return;
  const ins = Array.from(state.midiAccess.inputs.values());
  const outs = Array.from(state.midiAccess.outputs.values());
  qs("#midi-in-count").textContent = ins.length;
  qs("#midi-out-count").textContent = outs.length;
  qs("#midi-status-txt").textContent = outs.length ? "Connected" : "No outputs";
  qs("#top-midi-label").textContent = outs.length ? `MIDI ${outs.length}` : "MIDI 0";
  qs("#btn-top-midi").className = "led-pill action ok";

  const sel = qs("#midi-out-select");
  sel.innerHTML = outs.length ? outs.map((o) => `<option value="${escHtml(o.id)}">${escHtml(o.name || o.id)}</option>`).join("") : `<option value="">No MIDI Output</option>`;
  if (outs.length && !outs.some((o) => o.id === state.selectedOutId)) state.selectedOutId = outs[0].id;
  sel.value = state.selectedOutId;

  ins.forEach((inp) => {
    inp.onmidimessage = (e) => {
      const [st, d1, d2] = e.data;
      if (st === 0xf8 || st === 0xfe) return;
      const hex = Array.from(e.data).map((b) => b.toString(16).padStart(2, "0").toUpperCase()).join(" ");
      logMidi(`IN  ${hex}  CH${(st & 0x0f) + 1}  d1=${d1 ?? "-"} d2=${d2 ?? "-"}`);
      pulseActivityBar(d1 || 0, "#00e5ff");
    };
  });
}

function sendCC(ch, cc, val) {
  const status = 0xb0 | ((ch - 1) & 0x0f);
  const out = state.midiAccess && state.midiAccess.outputs.get(state.selectedOutId);
  const hex = [status, cc & 0x7f, val & 0x7f].map((b) => b.toString(16).padStart(2, "0").toUpperCase()).join(" ");
  if (!out) { logMidi(`SIM ${hex}  CH${ch} CC${cc}=${val}`); return { live: false, text: hex }; }
  out.send([status, cc & 0x7f, val & 0x7f]);
  logMidi(`OUT ${hex}  CH${ch} CC${cc}=${val}`);
  return { live: true, text: hex };
}

function sendPC(ch, prog) {
  const status = 0xc0 | ((ch - 1) & 0x0f);
  const out = state.midiAccess && state.midiAccess.outputs.get(state.selectedOutId);
  const hex = [status, prog & 0x7f].map((b) => b.toString(16).padStart(2, "0").toUpperCase()).join(" ");
  if (!out) { logMidi(`SIM ${hex}  CH${ch} PC${prog}`); return { live: false, text: hex }; }
  out.send([status, prog & 0x7f]);
  logMidi(`OUT ${hex}  CH${ch} PC${prog}`);
  return { live: true, text: hex };
}

function dispatchMidiActions(actions) {
  return (actions || []).map((a) => {
    const res = String(a.type || "cc").toLowerCase() === "pc" ? sendPC(Number(a.channel || 1), Number(a.number || 0)) : sendCC(Number(a.channel || 1), Number(a.number || 0), Number(a.value || 0));
    pulseActivityBar(Number(a.number || 0), "#ffab00");
    return { label: a.label || `${a.device} ${a.type}`, live: res.live, wire: res.text };
  });
}

async function connectWebMidi() {
  if (!navigator.requestMIDIAccess) {
    qs("#midi-status-txt").textContent = "Use Chrome/Edge";
    toast("Web MIDI requires Chrome, Edge, Brave, or Arc.");
    return;
  }
  try {
    state.midiAccess = await navigator.requestMIDIAccess({ sysex: false });
    state.midiAccess.onstatechange = refreshMidiPorts;
    refreshMidiPorts();
    logMidi("Web MIDI ready.");
  } catch (err) {
    logMidi(`MIDI denied: ${err.message}`);
  }
}

// ---------------------------------------------------------------------------
// 3-Mic Isolation, Live dBFS Gate, Hands-Free VAD & PTT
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
  sel.innerHTML = opts.map((o, i) => `<option value="${escHtml(o.deviceId || `idx:${i}`)}">${escHtml(o.label + (isModel12Label(o.label) ? " [MIXER]" : ""))}</option>`).join("");
  if (!state.mic.userPicked) {
    const pick = (recName && opts.find((o) => o.label.toLowerCase().includes(recName.toLowerCase()))) || [...opts].sort((a, b) => rankMic(a.label) - rankMic(b.label))[0];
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
  silentGain.gain.value = 0.0; // NEVER leak mic audio to speakers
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
  try { state.mic.processorNode?.disconnect(); state.mic.sourceNode?.disconnect(); state.mic.analyserNode?.disconnect(); state.mic.silentGain?.disconnect(); } catch {}
  state.mic.stream?.getTracks().forEach((t) => t.stop());
  state.mic.audioCtx?.close().catch(() => {});
  Object.assign(state.mic, { stream: null, streamDeviceId: "", audioCtx: null, sourceNode: null, analyserNode: null, processorNode: null, silentGain: null, meterRaf: 0 });
}

function startMeterLoop() {
  const buf = new Float32Array(state.mic.analyserNode.fftSize);
  const tick = () => {
    if (!state.mic.analyserNode) return;
    state.mic.analyserNode.getFloatTimeDomainData(buf);
    let sq = 0; for (let i = 0; i < buf.length; i++) sq += buf[i] * buf[i];
    const rms = Math.sqrt(sq / buf.length);
    const db = rms <= 1e-3 ? -60 : Math.max(-60, Math.min(0, 20 * Math.log10(rms)));
    qs("#rms-meter-fill").style.width = `${(((db + 60) / 60) * 100).toFixed(1)}%`;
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
  const out = new Float32Array(total); let off = 0;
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
  const bytes = new Uint8Array(buf); let bin = "";
  for (let i = 0; i < bytes.length; i += 8192) bin += String.fromCharCode(...bytes.subarray(i, i + 8192));
  return btoa(bin);
}

function setHfBadge(txt, cls = "") {
  const b = qs("#handsfree-state");
  b.textContent = txt; b.className = `tag-pill ${cls}`;
  qs("#hud-mic-text").textContent = txt === "ARMED" ? `"studio" LIVE` : `"studio" ready`;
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
      setHfBadge("LISTENING…", "warn");
    }
    return;
  }
  state.mic.handsFreeChunks.push(ds); state.mic.handsFreeSampleCount += ds.length;
  state.mic.handsFreeSilenceMs = db >= thr ? 0 : state.mic.handsFreeSilenceMs + frameMs;
  if (state.mic.handsFreeSilenceMs >= 750 || state.mic.handsFreeSampleCount >= 7 * 16000) {
    state.mic.handsFreeSpeaking = false;
    const merged = concatF32(state.mic.handsFreeChunks, state.mic.handsFreeSampleCount);
    state.mic.handsFreeChunks = []; state.mic.handsFreeSampleCount = 0; state.mic.handsFreeSilenceMs = 0;
    submitPtt(encodeWav16kBase64(merged), true, thr, null, "Hands-Free");
  }
}

async function submitPtt(wavB64, requireWakeWord, minRms, fallbackTranscript, label) {
  state.mic.inFlight = true;
  try {
    const res = await fetch("/api/ptt", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ wav_b64: wavB64, mime_type: "audio/wav", require_wake_word: requireWakeWord, min_rms_dbfs: minRms, execute_osc: qs("#voice-exec-osc").checked, fallback_transcript: fallbackTranscript }),
    });
    const data = await res.json();
    if (data.gated) { qs("#voice-summary-bar").textContent = `[${label}] Gated (${data.levels?.rms_dbfs} dBFS)`; return; }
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
  const oscHtml = (res.osc_actions || []).map((a) => `<li><code>${escHtml(a.address)} ${escHtml(JSON.stringify(a.args || []))}</code></li>`).join("") || `<li class="muted">None</li>`;
  const midiHtml = midi.map((m) => `<li><code>${m.live ? "LIVE" : "SIM"}</code> ${escHtml(m.label)}</li>`).join("") || `<li class="muted">None</li>`;
  qs("#voice-packets").innerHTML = `<div class="packet-box"><h4>ABLETON OSC</h4><ul>${oscHtml}</ul></div><div class="packet-box"><h4>WEB MIDI</h4><ul>${midiHtml}</ul></div>`;
  // Mirror arming changes to HUD pills
  (res.osc_actions || []).forEach((a) => {
    if (a.address === "/live/track/set/arm") {
      if (a.args[1] === 1) state.armedTracks.add(a.args[0]);
      else state.armedTracks.delete(a.args[0]);
    } else if (a.address === "/live/song/set/tempo" && a.args[0]) {
      state.bpm = Number(a.args[0]);
      updateClockVisuals();
    }
  });
  syncArmPills();
}

function syncArmPills() {
  qsa(".arm-pill").forEach((b) => b.classList.toggle("armed", state.armedTracks.has(Number(b.dataset.track))));
}

async function runCommand(utterance) {
  const text = String(utterance || "").trim();
  if (!text) return;
  try {
    const res = await fetch("/api/command", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ utterance: text, require_wake_word: false, execute_osc: qs("#voice-exec-osc").checked }),
    });
    renderExecResult(await res.json(), "CMD");
  } catch (err) {
    toast(`Bridge offline (${err.message})`);
  }
}

async function runDrumDemo(bpmOverride) {
  const bpm = bpmOverride || Number(qs("#drum-bpm").value || state.bpm);
  const bars = Number(qs("#drum-bars").value || 2);
  try {
    const res = await fetch("/api/drum-capture", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ demo: true, bpm, bars, target_track: Number(qs("#drum-track").value || 8), clip_slot: Number(qs("#drum-slot").value || 0), execute_osc: qs("#voice-exec-osc").checked }),
    });
    const data = await res.json();
    renderDrumGrid(data);
    toast(`Drum clip ready: ${data.notes?.length || 0} quantized hits @ ${bpm} BPM`);
  } catch (err) {
    toast(`Drum demo needs bridge: python3 -m bridge.server`);
  }
}

function renderDrumGrid(capture) {
  const grid = qs("#drum-grid");
  if (!capture || !capture.ok) { qs("#drum-meta").textContent = "Capture failed."; return; }
  const bars = Number(capture.bars || 2), total = bars * 16, notes = capture.notes || [];
  qs("#drum-meta").textContent = `${notes.length} hits · ${bars} bars @ ${capture.bpm} BPM → Track ${(capture.target_track ?? 8) + 1}`;
  const map = new Map();
  notes.forEach((n) => map.set(`${n.pitch}:${Math.round(Number(n.start_beat) / 0.25)}`, n.velocity));
  grid.innerHTML = [
    { p: 42, l: "HAT 42", c: "hit-hat" },
    { p: 38, l: "SNR 38", c: "hit-snare" },
    { p: 36, l: "KCK 36", c: "hit-kick" },
  ]
    .map((r) => `<div class="drum-row"><span class="drum-row-label">${r.l}</span><div class="drum-steps" style="--steps:${total}">` +
      Array.from({ length: total }, (_, s) => `<div class="drum-cell ${s % 4 === 0 ? "beat-start" : ""} ${map.get(`${r.p}:${s}`) ? r.c : ""}"></div>`).join("") +
      `</div></div>`)
    .join("");
}

async function toggleHandsFree() {
  const btn = qs("#btn-handsfree-toggle");
  if (state.mic.handsFreeArmed) {
    state.mic.handsFreeArmed = false;
    btn.textContent = "Arm Hands-Free Live Mic";
    btn.classList.remove("armed");
    setHfBadge("IDLE");
    if (!state.mic.pttActive && !state.mic.drumRecActive) teardownMicPipeline();
    return;
  }
  try {
    await ensureMicPipeline();
    state.mic.handsFreeArmed = true;
    btn.textContent = "Disarm Hands-Free Live Mic";
    btn.classList.add("armed");
    setHfBadge("ARMED", "ok");
  } catch (err) {
    toast(`Mic error: ${err.message}`);
  }
}

async function beginPtt() {
  if (state.mic.pttActive) return;
  try { await ensureMicPipeline(); } catch (err) { toast(`Mic error: ${err.message}`); return; }
  state.mic.pttActive = true; state.mic.pttChunks = []; state.mic.pttSampleCount = 0;
  qs("#btn-ptt-hold").classList.add("recording");
  setHfBadge("PTT REC", "critical");
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  state.mic.pttFallbackTranscript = "";
  if (SR) {
    const rec = new SR(); rec.lang = "en-US"; rec.interimResults = true;
    let done; state.mic.pttSpeechEndedPromise = new Promise((r) => (done = r));
    rec.onresult = (e) => { state.mic.pttFallbackTranscript = Array.from(e.results).map((x) => x[0].transcript).join(" ").trim(); };
    rec.onend = done; rec.onerror = done;
    try { rec.start(); state.mic.pttSpeechRec = rec; } catch { done(); }
  }
}

async function endPtt() {
  if (!state.mic.pttActive) return;
  state.mic.pttActive = false;
  qs("#btn-ptt-hold").classList.remove("recording");
  try { state.mic.pttSpeechRec?.stop(); } catch {}
  const samples = concatF32(state.mic.pttChunks, state.mic.pttSampleCount);
  state.mic.pttChunks = []; state.mic.pttSampleCount = 0;
  if (state.mic.pttSpeechEndedPromise) await Promise.race([state.mic.pttSpeechEndedPromise, new Promise((r) => setTimeout(r, 250))]);
  if (!state.mic.handsFreeArmed && !state.mic.drumRecActive) teardownMicPipeline();
  if (samples.length < 1600) { setHfBadge(state.mic.handsFreeArmed ? "ARMED" : "IDLE", state.mic.handsFreeArmed ? "ok" : ""); return; }
  submitPtt(encodeWav16kBase64(samples), false, Number(qs("#ptt-threshold").value), state.mic.pttFallbackTranscript || null, "PTT");
}

// ---------------------------------------------------------------------------
// Init
// ---------------------------------------------------------------------------

function init() {
  buildClockRing();
  buildPatchModules();
  drawMinilogueScopes();
  initKnobs();
  syncArmPills();

  // View nav & HUD <-> PATCH transitions
  qsa(".seg-btn").forEach((b) => b.addEventListener("click", () => switchView(b.dataset.view)));
  qs("#btn-expand-patch").addEventListener("click", () => switchView("patch"));
  qs("#btn-collapse-hud").addEventListener("click", () => switchView("hud"));

  // Cable filters
  qsa(".cf-btn").forEach((b) => b.addEventListener("click", () => {
    state.cableFilter = b.dataset.cable;
    qsa(".cf-btn").forEach((x) => x.classList.toggle("active", x === b));
    drawPatchCables();
  }));

  // Clicking any hardware module opens Docs filtered to that device
  qsa("[data-inspect]").forEach((el) => {
    el.addEventListener("click", (e) => {
      if (e.target.closest("button")) return;
      const dev = el.dataset.inspect;
      if (dev === "aux1-pedals") {
        switchView("docs");
        qs("#ask-input").value = "How do AUX 1 and SUB interact so global pedals and RC-500 never form a feedback loop?";
        runReferenceQuery();
      } else {
        state.selectedDevice = dev;
        switchView("docs");
        if (state.index) renderDeviceFilters();
        runSearch();
      }
    });
  });

  // Spotlight Cmd+K
  const runSpotlight = () => {
    const q = qs("#spotlight-input").value.trim();
    if (!q) return;
    if (/(bpm|prime|arm|disarm|loop|cutoff|drum|play|stop|undo|studio)/i.test(q)) {
      runCommand(q);
    } else {
      switchView("docs");
      qs("#search-input").value = q;
      runSearch();
    }
  };
  qs("#spotlight-go").addEventListener("click", runSpotlight);
  qs("#spotlight-input").addEventListener("keydown", (e) => { if (e.key === "Enter") runSpotlight(); });
  window.addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
      e.preventDefault(); qs("#spotlight-input").focus(); qs("#spotlight-input").select();
    }
    if (e.key === "Escape" && qs("#chunk-dialog").open) qs("#chunk-dialog").close();
  });

  // Transport & BPM
  qs("#bpm-up").addEventListener("click", () => setBpm(state.bpm + 1));
  qs("#bpm-down").addEventListener("click", () => setBpm(state.bpm - 1));
  qs("#tr-play").addEventListener("click", () => {
    state.playing = !state.playing;
    if (state.playing) startClockLoop(); else clearInterval(state.clockTimer);
    updateClockVisuals();
    runCommand(state.playing ? "play" : "stop");
  });
  qs("#tr-stop").addEventListener("click", () => {
    state.playing = false; state.recording = false; state.step = 0; state.bar = 1;
    clearInterval(state.clockTimer); updateClockVisuals(); runCommand("stop");
  });
  qs("#tr-rec").addEventListener("click", () => {
    state.recording = !state.recording;
    if (state.recording && !state.playing) { state.playing = true; startClockLoop(); }
    updateClockVisuals();
    if (state.recording) runCommand("start recording");
  });
  qs("#tr-click").addEventListener("click", () => {
    state.clickOn = !state.clickOn; updateClockVisuals();
    runCommand(state.clickOn ? "metronome on" : "metronome off");
  });

  // HUD arming & RC-500 loop rings
  qsa(".arm-pill").forEach((b) => b.addEventListener("click", () => {
    const t = Number(b.dataset.track);
    if (state.armedTracks.has(t)) state.armedTracks.delete(t); else state.armedTracks.add(t);
    syncArmPills();
    pulseActivityBar(t, "#ff5252");
    runCommand(`${state.armedTracks.has(t) ? "arm" : "disarm"} ${b.dataset.cmd || "mic 1"}`);
  }));
  qs("#hud-prime-all").addEventListener("click", () => {
    state.armedTracks = new Set([0, 1, 2, 3, 4, 6]); syncArmPills();
    runCommand(`start up a project in ${Math.round(state.bpm)} bpm and prime the instruments to record`);
  });
  qs("#hud-disarm-all").addEventListener("click", () => { state.armedTracks.clear(); syncArmPills(); runCommand("disarm all"); });

  [1, 2].forEach((t) => {
    const btn = qs(`#loop-t${t}`);
    btn.addEventListener("click", () => {
      const next = state.loopState[t] === "idle" ? "recording" : state.loopState[t] === "recording" ? "playing" : "idle";
      state.loopState[t] = next;
      btn.classList.toggle("recording", next === "recording");
      qs(`#lr-st-${t}`).textContent = next.toUpperCase();
      sendCC(14, t === 1 ? 80 : 81, 127);
      if (next !== "idle" && !state.playing) { state.playing = true; startClockLoop(); }
      updateClockVisuals();
    });
  });
  qsa("[data-midi-cc]").forEach((b) => b.addEventListener("click", () => {
    sendCC(Number(b.dataset.midiCh), Number(b.dataset.midiCc), Number(b.dataset.midiVal));
    pulseActivityBar(Number(b.dataset.midiCc), "#ffab00");
  }));

  qs("#btn-hud-voice").addEventListener("click", () => switchView("mic"));
  qs("#btn-hud-drum").addEventListener("click", () => { switchView("mic"); runDrumDemo(state.bpm); });

  // Web MIDI, Search, Advisor, Mic
  qs("#btn-top-midi").addEventListener("click", connectWebMidi);
  qs("#btn-midi-connect").addEventListener("click", connectWebMidi);
  qs("#midi-out-select").addEventListener("change", (e) => { state.selectedOutId = e.target.value; });
  qs("#search-input").addEventListener("input", runSearch);
  qs("#quick-only").addEventListener("change", runSearch);
  qs("#modal-close").addEventListener("click", () => qs("#chunk-dialog").close());
  qsa(".ask-mode").forEach((b) => b.addEventListener("click", () => {
    state.askMode = b.dataset.mode;
    qsa(".ask-mode").forEach((x) => x.classList.toggle("active", x === b));
  }));
  qs("#btn-ask-run").addEventListener("click", runReferenceQuery);
  qs("#ask-input").addEventListener("keydown", (e) => { if (e.key === "Enter") runReferenceQuery(); });

  const thr = qs("#ptt-threshold");
  const syncThr = () => {
    qs("#ptt-threshold-val").textContent = `${thr.value} dBFS`;
    qs("#rms-threshold-marker").style.left = `${(((Number(thr.value) + 60) / 60) * 100).toFixed(1)}%`;
  };
  thr.addEventListener("input", syncThr); syncThr();
  qs("#ptt-device-select").addEventListener("change", (e) => {
    state.mic.userPicked = true; state.mic.selectedDeviceId = e.target.value;
    state.mic.selectedLabel = e.target.options[e.target.selectedIndex]?.textContent || "";
    qs("#ptt-device-warning").classList.toggle("hidden", !isModel12Label(state.mic.selectedLabel));
  });
  qs("#btn-refresh-mics").addEventListener("click", refreshAudioInputDevices);
  qs("#btn-handsfree-toggle").addEventListener("click", toggleHandsFree);
  qs("#btn-ptt-hold").addEventListener("pointerdown", (e) => { e.preventDefault(); beginPtt(); });
  window.addEventListener("pointerup", endPtt);
  qs("#btn-voice-parse").addEventListener("click", () => runCommand(qs("#voice-input").value));
  qs("#btn-drum-demo").addEventListener("click", () => runDrumDemo());
  qs("#btn-drum-record").addEventListener("click", async () => {
    try {
      await ensureMicPipeline();
      const bpm = Number(qs("#drum-bpm").value || state.bpm), bars = Number(qs("#drum-bars").value || 2);
      const targetSamples = Math.round(((bars * 4 * 60) / bpm) * 16000);
      qs("#drum-meta").textContent = `Recording ${bars} bars @ ${bpm} BPM…`;
      const captured = await new Promise((res) => Object.assign(state.mic, { drumRecChunks: [], drumRecSampleCount: 0, drumRecTargetSamples: targetSamples, drumRecResolve: res, drumRecActive: true }));
      if (!state.mic.handsFreeArmed && !state.mic.pttActive) teardownMicPipeline();
      const r = await fetch("/api/drum-capture", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ wav_b64: encodeWav16kBase64(captured), demo: false, bpm, bars, target_track: Number(qs("#drum-track").value || 8), clip_slot: Number(qs("#drum-slot").value || 0), execute_osc: qs("#voice-exec-osc").checked }) });
      renderDrumGrid(await r.json());
    } catch (err) { toast(`Drum rec error: ${err.message}`); }
  });

  window.addEventListener("resize", () => { drawHudCables(); drawPatchCables(); });
  setTimeout(() => { drawHudCables(); drawPatchCables(); }, 120);

  loadData();
  probeBridgeStatus();
}

document.addEventListener("DOMContentLoaded", init);
