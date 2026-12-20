/* Studio Rig AI — Manuals Search, Technical Reference Advisor, Web MIDI & Hands-Free/PTT Console */

const state = {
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

const qs = (sel) => document.querySelector(sel);
const qsa = (sel) => Array.from(document.querySelectorAll(sel));

function escHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function highlight(text, terms) {
  let safe = escHtml(text);
  for (const t of terms) {
    if (t.length < 2) continue;
    const rx = new RegExp(`(${t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")})`, "gi");
    safe = safe.replace(rx, "<mark>$1</mark>");
  }
  return safe;
}

function formatInlineMarkdown(raw) {
  let html = escHtml(raw);
  html = html.replace(/`([^`]+)`/g, "<code>$1</code>");
  html = html.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  return html;
}

function renderAdvisorMarkdown(text) {
  const lines = String(text || "").split(/\r?\n/);
  const parts = [];
  let inList = false;

  const closeList = () => {
    if (inList) {
      parts.push("</ul>");
      inList = false;
    }
  };

  for (const line of lines) {
    const trimmed = line.trim();
    if (!trimmed) {
      closeList();
      continue;
    }
    const bullet = trimmed.match(/^(?:[-*]|\d+\.)\s+(.+)$/);
    if (bullet) {
      if (!inList) {
        parts.push("<ul>");
        inList = true;
      }
      parts.push(`<li>${formatInlineMarkdown(bullet[1])}</li>`);
    } else {
      closeList();
      parts.push(`<p>${formatInlineMarkdown(trimmed)}</p>`);
    }
  }
  closeList();
  return parts.join("");
}

function initTabs() {
  qsa(".tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = btn.dataset.tab;
      qsa(".tab").forEach((b) => {
        const active = b === btn;
        b.classList.toggle("active", active);
        b.setAttribute("aria-selected", String(active));
      });
      qsa(".panel").forEach((p) => p.classList.toggle("active", p.id === `tab-${target}`));
    });
  });
}

// ---------------------------------------------------------------------------
// Data loading & Bridge status probe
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

    const pill = qs("#index-status");
    pill.textContent = `${state.index.chunk_count} chunks · ${Object.keys(state.index.devices).length} gear groups`;
    pill.classList.add("ok");

    renderDeviceFilters();
    runSearch();
    renderTroubleshooting(trb.scenarios || []);
    renderMidiSpecs(state.midiSpecs);
  } catch (err) {
    qs("#index-status").textContent = "Index load failed (use http://localhost)";
    qs("#index-status").classList.add("warn");
    qs("#search-meta").textContent = `Run: python3 -m bridge.server (${err.message})`;
  }
}

async function probeBridgeStatus() {
  const bridgePill = qs("#bridge-status");
  const sttBadge = qs("#ptt-stt-badge");
  try {
    const res = await fetch("/api/status", { cache: "no-store" });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    state.bridgeOnline = true;
    state.bridgeStatus = data;

    const oscText = data.dry_run
      ? "OSC dry-run"
      : data.osc && data.osc.reachable
        ? `OSC ${data.osc.version || "live"}`
        : "OSC offline";
    bridgePill.textContent = `Bridge: online · ${oscText}`;
    bridgePill.className = `pill ${data.osc && data.osc.reachable ? "ok" : "warn"}`;

    const prefStt = data.stt && data.stt.preferred_backend;
    if (prefStt) {
      sttBadge.textContent = `STT: ${prefStt}`;
      sttBadge.className = "badge ok";
    } else {
      const hasSR = Boolean(window.SpeechRecognition || window.webkitSpeechRecognition);
      sttBadge.textContent = hasSR ? "STT: Web Speech fallback (no Whisper)" : "STT: install mlx-whisper";
      sttBadge.className = "badge warn";
    }

    if (data.openclaw) {
      const modelShort = String(data.openclaw.target_model || "google/gemini-4-helium").includes("helium")
        ? "Gemini Helium"
        : data.openclaw.target_model;
      const gwState = data.openclaw.gateway_reachable ? "gateway ready" : "local fallback";
      qs("#ask-model-badge").textContent = `OpenClaw · ${modelShort} (${gwState})`;
    }

    qs("#ask-offline-hint").classList.add("hidden");
    await refreshAudioInputDevices();
  } catch {
    state.bridgeOnline = false;
    state.bridgeStatus = null;
    bridgePill.textContent = "Bridge: offline (run python3 -m bridge.server)";
    bridgePill.className = "pill warn";
    sttBadge.textContent = "STT: bridge offline";
    sttBadge.className = "badge warn";
    await refreshAudioInputDevices();
  }
}

// ---------------------------------------------------------------------------
// Manuals Search & Chunk Modal
// ---------------------------------------------------------------------------

function updateAskScopeBadge() {
  const badge = qs("#ask-scope-badge");
  if (!badge) return;
  if (state.selectedDevice === "all" || !state.index) {
    badge.textContent = "Scope: All Gear";
    return;
  }
  const label = state.index.devices[state.selectedDevice] || state.selectedDevice;
  badge.textContent = `Scope: ${label}`;
}

function renderDeviceFilters() {
  const row = qs("#device-filters");
  const items = [["all", "All Gear"], ...Object.entries(state.index.devices)];
  row.innerHTML = items
    .map(
      ([id, label]) =>
        `<button class="chip ${state.selectedDevice === id ? "active" : ""}" data-dev="${escHtml(id)}">${escHtml(label)}</button>`
    )
    .join("");
  row.querySelectorAll(".chip").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.selectedDevice = btn.dataset.dev;
      row.querySelectorAll(".chip").forEach((b) => b.classList.toggle("active", b === btn));
      updateAskScopeBadge();
      runSearch();
    });
  });
  updateAskScopeBadge();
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
      if (isQuick || scored.length < 36) scored.push({ ch, score: isQuick ? 50 : 1 });
      continue;
    }

    const hayTitle = ch.heading.toLowerCase();
    const hayDoc = `${ch.device_label} ${ch.doc}`.toLowerCase();
    const hayBody = ch.text.toLowerCase();

    let score = 0;
    let matchedAll = true;
    for (const t of terms) {
      let termHits = 0;
      if (hayTitle.includes(t)) { score += 18; termHits++; }
      if (hayDoc.includes(t)) { score += 8; termHits++; }
      const bodyIdx = hayBody.indexOf(t);
      if (bodyIdx >= 0) {
        termHits++;
        let count = 0;
        let pos = 0;
        while ((pos = hayBody.indexOf(t, pos)) >= 0 && count < 6) {
          count++;
          pos += t.length;
        }
        score += 3 + count * 2;
      }
      if (termHits === 0) matchedAll = false;
    }
    if (!matchedAll && terms.length > 1) continue;
    if (score === 0) continue;
    if (isQuick) score += 16;
    scored.push({ ch, score });
  }

  scored.sort((a, b) => b.score - a.score);
  const top = scored.slice(0, 48);
  qs("#search-meta").textContent = terms.length
    ? `${scored.length} matching sections (showing top ${top.length})`
    : `Showing ${top.length} featured sections — Quick Refs prioritized first`;

  const grid = qs("#search-results");
  if (!top.length) {
    grid.innerHTML = `<div class="card muted">No matches for <code>${escHtml(raw)}</code>. Try a shorter keyword or switch gear filter to All Gear.</div>`;
    return;
  }

  grid.innerHTML = top
    .map(({ ch }) => {
      const isQuick = ch.doc.includes("quick-reference") || ch.device === "ableton-live";
      let snippet = ch.text;
      if (terms.length) {
        const pos = ch.text.toLowerCase().indexOf(terms[0]);
        if (pos > 80) snippet = "…" + ch.text.slice(pos - 60);
      }
      snippet = snippet.slice(0, 320);
      return `
        <article class="result-card" data-cid="${escHtml(ch.id)}">
          <div class="result-top">
            <span class="badge ${isQuick ? "quick" : ""}">${escHtml(ch.device_label)}</span>
            <span class="result-foot">${isQuick ? "Quick Ref" : `p. ${ch.page}`}</span>
          </div>
          <h3 class="result-title">${highlight(ch.heading, terms)}</h3>
          <p class="result-snippet">${highlight(snippet, terms)}</p>
          <span class="result-foot">${escHtml(ch.doc)}</span>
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
  qs("#modal-meta").textContent = `Document: ${ch.doc} · Page/Section: ${ch.page}`;
  qs("#modal-body").textContent = ch.text;
  qs("#chunk-dialog").showModal();
}

// ---------------------------------------------------------------------------
// Technical Reference & Signal-Chain Advisor (/api/ask)
// ---------------------------------------------------------------------------

async function runReferenceQuery() {
  const input = qs("#ask-input");
  const query = input.value.trim();
  if (!query) {
    input.focus();
    return;
  }

  const btn = qs("#btn-ask-run");
  const warnBox = qs("#ask-warnings");
  const resBox = qs("#ask-result");
  const offlineBox = qs("#ask-offline-hint");
  const providerBadge = qs("#ask-provider-badge");

  btn.disabled = true;
  btn.textContent = "Querying…";
  offlineBox.classList.add("hidden");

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
    if (!res.ok || !data.ok) {
      throw new Error(data.error || `HTTP ${res.status}`);
    }

    providerBadge.textContent = `${data.provider} · ${data.model}`;
    providerBadge.classList.remove("hidden");

    const warnings = Array.isArray(data.safety_warnings) ? data.safety_warnings : [];
    if (warnings.length) {
      warnBox.innerHTML = warnings
        .map((w) => `<div class="banner warn"><strong>Safety Check:</strong> ${escHtml(w)}</div>`)
        .join("");
      warnBox.classList.remove("hidden");
    } else {
      warnBox.innerHTML = "";
      warnBox.classList.add("hidden");
    }

    qs("#ask-answer").innerHTML = renderAdvisorMarkdown(data.answer || "No answer returned.");

    const citations = Array.isArray(data.citations) ? data.citations : [];
    const citWrap = qs("#ask-citations");
    if (citations.length) {
      citWrap.innerHTML =
        `<span class="label" style="font-size:0.78rem;color:var(--muted);">Citations:</span>` +
        citations
          .map(
            (cit) =>
              `<button class="chip citation" type="button" data-cid="${escHtml(cit.id)}">${escHtml(cit.device_label)} · p.${escHtml(cit.page)} (${escHtml(cit.heading || cit.doc)})</button>`
          )
          .join("");
      citWrap.querySelectorAll(".chip.citation").forEach((chip, idx) => {
        chip.addEventListener("click", () => {
          const cid = chip.dataset.cid;
          const found = state.index && state.index.chunks.find((c) => c.id === cid);
          if (found) {
            openChunkModal(found);
          } else {
            const cit = citations[idx];
            openChunkModal({
              device_label: cit.device_label || "Manual",
              heading: cit.heading || "Excerpt",
              doc: cit.doc || "",
              page: cit.page || 1,
              text: cit.snippet || "",
            });
          }
        });
      });
    } else {
      citWrap.innerHTML = "";
    }

    resBox.classList.remove("hidden");
  } catch (err) {
    offlineBox.innerHTML = `Start local bridge: <code>python3 -m bridge.server</code> (${escHtml(err.message)})`;
    offlineBox.classList.remove("hidden");
    resBox.classList.add("hidden");
  } finally {
    btn.disabled = false;
    btn.textContent = "Run Reference Query";
  }
}

function initAdvisor() {
  qsa(".ask-mode").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.askMode = btn.dataset.mode || "search";
      qsa(".ask-mode").forEach((b) => b.classList.toggle("active", b === btn));
    });
  });

  qs("#btn-ask-run").addEventListener("click", runReferenceQuery);
  qs("#ask-input").addEventListener("keydown", (e) => {
    if (e.key === "Enter") runReferenceQuery();
  });

  qsa(".ask-ex").forEach((btn) => {
    btn.addEventListener("click", () => {
      const mode = btn.dataset.mode || "search";
      state.askMode = mode;
      qsa(".ask-mode").forEach((b) => b.classList.toggle("active", b.dataset.mode === mode));
      qs("#ask-input").value = btn.dataset.q || "";
      runReferenceQuery();
    });
  });
}

// ---------------------------------------------------------------------------
// Troubleshooting & Web MIDI
// ---------------------------------------------------------------------------

function renderTroubleshooting(scenarios) {
  const wrap = qs("#troubleshooting-list");
  wrap.innerHTML = scenarios
    .map((sc, idx) => {
      const sevClass = sc.severity === "critical" ? "critical" : sc.severity === "warning" ? "warn" : "";
      const steps = sc.steps
        .map(
          (st) =>
            `<label class="step-check"><input type="checkbox" /><span>${escHtml(st)}</span></label>`
        )
        .join("");
      return `
        <details class="trouble-item" ${idx < 2 ? "open" : ""}>
          <summary>
            <span>${escHtml(sc.title)}</span>
            <span class="badge ${sevClass}">${escHtml(sc.severity.toUpperCase())}</span>
          </summary>
          <p class="hint"><strong>Symptom:</strong> ${escHtml(sc.symptom)}</p>
          ${steps}
          <p class="result-foot">Source: ${escHtml(sc.ref)}</p>
        </details>`;
    })
    .join("");

  wrap.querySelectorAll(".step-check input").forEach((cb) => {
    cb.addEventListener("change", () => cb.closest(".step-check").classList.toggle("done", cb.checked));
  });
}

function renderMidiSpecs(specs) {
  qs("#midi-map-cards").innerHTML = specs.devices
    .map((d) => {
      const chs = d.midi_channels.length ? d.midi_channels.map((c) => `Ch ${c}`).join(", ") : "MCU / Bridge";
      return `
        <div class="map-card">
          <h4>${escHtml(d.name)}</h4>
          <p><strong>Audio:</strong> ${escHtml(d.audio_channel)}</p>
          <p><strong>MIDI:</strong> ${escHtml(d.midi_connection)}</p>
          <p><strong>Channels:</strong> <code>${escHtml(chs)}</code></p>
          <p><strong>Clock:</strong> ${escHtml(d.clock_setting)}</p>
        </div>`;
    })
    .join("");

  const rc = specs.devices.find((d) => d.id === "boss-rc-500");
  if (rc && rc.quick_ccs) {
    qs("#rc500-pads").innerHTML = rc.quick_ccs
      .map(
        (c) => `<button class="pad-btn" data-ch="14" data-cc="${c.cc}" data-val="${c.default}">
          ${escHtml(c.name.replace(/^ASSIGN \d+ → /, ""))}
          <span class="pad-sub">Ch 14 · CC ${c.cc} = ${c.default}</span>
        </button>`
      )
      .join("");
    qs("#rc500-pads").querySelectorAll(".pad-btn").forEach((b) => {
      b.addEventListener("click", () => sendCC(Number(b.dataset.ch), Number(b.dataset.cc), Number(b.dataset.val)));
    });
  }

  const ml = specs.devices.find((d) => d.id === "korg-minilogue");
  if (ml && ml.quick_ccs) {
    qs("#minilogue-sliders").innerHTML = ml.quick_ccs
      .map(
        (c) => `<div class="slider-row">
          <label for="cc-${c.cc}">${escHtml(c.name)} <span class="muted">(${c.cc})</span></label>
          <input id="cc-${c.cc}" type="range" min="0" max="127" value="${c.default}" data-ch="3" data-cc="${c.cc}" />
          <span class="slider-val" id="cc-val-${c.cc}">${c.default}</span>
        </div>`
      )
      .join("");
    qs("#minilogue-sliders").querySelectorAll("input[type='range']").forEach((sl) => {
      sl.addEventListener("input", () => {
        qs(`#cc-val-${sl.dataset.cc}`).textContent = sl.value;
        sendCC(Number(sl.dataset.ch), Number(sl.dataset.cc), Number(sl.value));
      });
    });
  }
}

function logMidi(line) {
  const ts = new Date().toLocaleTimeString();
  state.midiLogLines.unshift(`[${ts}] ${line}`);
  if (state.midiLogLines.length > 60) state.midiLogLines.pop();
  qs("#midi-log").textContent = state.midiLogLines.join("\n");
}

function refreshMidiPorts() {
  if (!state.midiAccess) return;
  const inputs = Array.from(state.midiAccess.inputs.values());
  const outputs = Array.from(state.midiAccess.outputs.values());

  qs("#midi-inputs").innerHTML = inputs.length
    ? inputs.map((i) => `<li>${escHtml(i.name || i.id)}</li>`).join("")
    : `<li class="muted">No MIDI inputs detected</li>`;
  qs("#midi-outputs").innerHTML = outputs.length
    ? outputs.map((o) => `<li>${escHtml(o.name || o.id)}</li>`).join("")
    : `<li class="muted">No MIDI outputs detected</li>`;

  const sel = qs("#midi-out-select");
  sel.innerHTML = outputs.length
    ? outputs.map((o) => `<option value="${escHtml(o.id)}">${escHtml(o.name || o.id)}</option>`).join("")
    : `<option value="">No MIDI Output detected</option>`;
  if (outputs.length && !outputs.some((o) => o.id === state.selectedOutId)) {
    state.selectedOutId = outputs[0].id;
  }
  sel.value = state.selectedOutId;

  inputs.forEach((inp) => {
    inp.onmidimessage = (e) => {
      const [status, d1, d2] = e.data;
      if (status === 0xf8 || status === 0xfe) return;
      const hex = Array.from(e.data).map((b) => b.toString(16).padStart(2, "0").toUpperCase()).join(" ");
      logMidi(`IN  ${inp.name}: [${hex}] (d1=${d1 ?? "-"} d2=${d2 ?? "-"})`);
    };
  });

  const pill = qs("#midi-status");
  pill.textContent = `Web MIDI: ${inputs.length} in / ${outputs.length} out`;
  pill.className = "pill ok";
}

function sendCC(channel1To16, cc, value) {
  const status = 0xb0 | ((channel1To16 - 1) & 0x0f);
  const out = state.midiAccess && state.midiAccess.outputs.get(state.selectedOutId);
  if (!out) {
    const msg = `SIM OUT Ch ${channel1To16} CC ${cc} = ${value} (connect Web MIDI output to transmit live)`;
    logMidi(msg);
    return { live: false, text: msg };
  }
  out.send([status, cc & 0x7f, value & 0x7f]);
  const msg = `OUT ${out.name}: Ch ${channel1To16} CC ${cc} = ${value}`;
  logMidi(msg);
  return { live: true, text: msg };
}

function sendPC(channel1To16, program) {
  const status = 0xc0 | ((channel1To16 - 1) & 0x0f);
  const out = state.midiAccess && state.midiAccess.outputs.get(state.selectedOutId);
  if (!out) {
    const msg = `SIM OUT Ch ${channel1To16} PC ${program} (connect Web MIDI output to transmit live)`;
    logMidi(msg);
    return { live: false, text: msg };
  }
  out.send([status, program & 0x7f]);
  const msg = `OUT ${out.name}: Ch ${channel1To16} PC ${program}`;
  logMidi(msg);
  return { live: true, text: msg };
}

function dispatchMidiActions(midiActions) {
  if (!Array.isArray(midiActions) || !midiActions.length) return [];
  const results = [];
  for (const act of midiActions) {
    const ch = Number(act.channel || 1);
    const num = Number(act.number ?? 0);
    const val = Number(act.value ?? 0);
    const kind = String(act.type || "cc").toLowerCase();
    let res;
    if (kind === "pc") {
      res = sendPC(ch, num);
    } else {
      res = sendCC(ch, num, val);
    }
    results.push({
      label: act.label || `${act.device || "MIDI"} ${kind.toUpperCase()} ${num}`,
      live: res.live,
      wire: res.text,
    });
  }
  return results;
}

async function connectWebMidi() {
  if (!navigator.requestMIDIAccess) {
    qs("#midi-status").textContent = "Web MIDI unsupported in this browser";
    qs("#midi-status").className = "pill warn";
    qs("#midi-browser-note").innerHTML =
      "<strong>This browser does not expose <code>navigator.requestMIDIAccess</code>.</strong> Open <code>http://127.0.0.1:8765</code> in Google Chrome, Edge, Brave, or Arc.";
    return;
  }
  try {
    state.midiAccess = await navigator.requestMIDIAccess({ sysex: false });
    state.midiAccess.onstatechange = refreshMidiPorts;
    refreshMidiPorts();
    logMidi("Web MIDI connected.");
  } catch (err) {
    qs("#midi-status").textContent = `Web MIDI denied`;
    qs("#midi-status").className = "pill warn";
    logMidi(`Permission error: ${err.message}`);
  }
}

// ---------------------------------------------------------------------------
// 3-Mic Isolation Picker, Live dBFS Meter & 16 kHz Mono WAV Encoder
// ---------------------------------------------------------------------------

function isModel12Label(label) {
  return /model\s*12/i.test(String(label || ""));
}

function isVirtualLabel(label) {
  return /(blackhole|soundflower|loopback|vb-cable|aggregate|teams audio|zoom audio|krisp|webex)/i.test(
    String(label || "")
  );
}

function rankMicCandidate(label) {
  const low = String(label || "").toLowerCase();
  if (!low) return 4;
  if (isModel12Label(low)) return 99;
  if (isVirtualLabel(low)) return 50;
  const isBuiltin = /(macbook|built-in|imac|mac mini|iphone)/.test(low);
  const isUsb = /(usb|scarlett|vocaster|mvx2u|shure|focusrite|rode|blue|audio interface)/.test(low);
  if (isUsb && !isBuiltin) return 0;
  if (!isBuiltin) return 1;
  return 2;
}

function updateMicWarning() {
  const warn = qs("#ptt-device-warning");
  const sel = qs("#ptt-device-select");
  const opt = sel.options[sel.selectedIndex];
  const label = opt ? opt.textContent : state.mic.selectedLabel;
  if (isModel12Label(label)) {
    warn.classList.remove("hidden");
  } else {
    warn.classList.add("hidden");
  }
}

async function refreshAudioInputDevices() {
  const sel = qs("#ptt-device-select");
  const backendAudio = state.bridgeStatus && state.bridgeStatus.audio_inputs;
  const recommendedName = backendAudio && backendAudio.recommended_ptt_device;
  const backendDevices = (backendAudio && backendAudio.devices) || [];

  let browserInputs = [];
  if (navigator.mediaDevices && navigator.mediaDevices.enumerateDevices) {
    try {
      const all = await navigator.mediaDevices.enumerateDevices();
      browserInputs = all.filter((d) => d.kind === "audioinput");
    } catch {
      browserInputs = [];
    }
  }

  const options = [];
  if (browserInputs.length) {
    browserInputs.forEach((dev, idx) => {
      let label = dev.label || "";
      if (!label && backendDevices[idx]) {
        label = `${backendDevices[idx].name} (grant mic permission to bind exact ID)`;
      } else if (!label) {
        label = `Audio Input ${idx + 1}`;
      }
      options.push({ deviceId: dev.deviceId, label });
    });
  } else if (backendDevices.length) {
    backendDevices.forEach((dev) => {
      options.push({ deviceId: "", label: dev.name });
    });
  } else {
    options.push({ deviceId: "", label: "Default Audio Input" });
  }

  state.mic.devices = options;
  sel.innerHTML = options
    .map((opt, idx) => {
      const tag = isModel12Label(opt.label) ? " [MIXER — DO NOT USE FOR PTT]" : "";
      return `<option value="${escHtml(opt.deviceId || `idx:${idx}`)}" data-label="${escHtml(opt.label)}">${escHtml(opt.label + tag)}</option>`;
    })
    .join("");

  if (!state.mic.userPicked || !options.some((o) => (o.deviceId || "") === state.mic.selectedDeviceId)) {
    let chosen = null;
    if (recommendedName) {
      chosen = options.find((o) => o.label.toLowerCase().includes(recommendedName.toLowerCase()));
    }
    if (!chosen) {
      chosen = [...options].sort((a, b) => rankMicCandidate(a.label) - rankMicCandidate(b.label))[0];
    }
    if (chosen) {
      state.mic.selectedDeviceId = chosen.deviceId;
      state.mic.selectedLabel = chosen.label;
      sel.value = chosen.deviceId || `idx:${options.indexOf(chosen)}`;
    }
  } else {
    sel.value = state.mic.selectedDeviceId || sel.options[0].value;
  }

  updateMicWarning();
}

async function ensureMicPipeline() {
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    throw new Error("Browser microphone API unavailable (use Chrome/Edge on http://127.0.0.1:8765).");
  }

  const desiredId = state.mic.selectedDeviceId || "";
  if (state.mic.stream && state.mic.streamDeviceId === desiredId && state.mic.audioCtx) {
    if (state.mic.audioCtx.state === "suspended") {
      await state.mic.audioCtx.resume();
    }
    return;
  }

  teardownMicPipeline();

  const audioConstraints = {
    echoCancellation: false,
    noiseSuppression: true,
    autoGainControl: false,
  };
  if (desiredId && !desiredId.startsWith("idx:")) {
    audioConstraints.deviceId = { exact: desiredId };
  }

  const stream = await navigator.mediaDevices.getUserMedia({ audio: audioConstraints });
  const AudioCtx = window.AudioContext || window.webkitAudioContext;
  const audioCtx = new AudioCtx();
  const sourceNode = audioCtx.createMediaStreamSource(stream);
  const analyserNode = audioCtx.createAnalyser();
  analyserNode.fftSize = 1024;

  // IMPORTANT: Never connect sourceNode directly to audioCtx.destination;
  // route processorNode through a 0.0 gain sink so zero mic audio leaks to speakers.
  const processorNode = audioCtx.createScriptProcessor(2048, 1, 1);
  const silentGain = audioCtx.createGain();
  silentGain.gain.value = 0.0;

  sourceNode.connect(analyserNode);
  sourceNode.connect(processorNode);
  processorNode.connect(silentGain);
  silentGain.connect(audioCtx.destination);

  processorNode.onaudioprocess = handleMicAudioFrame;

  state.mic.stream = stream;
  state.mic.streamDeviceId = desiredId;
  state.mic.audioCtx = audioCtx;
  state.mic.sourceNode = sourceNode;
  state.mic.analyserNode = analyserNode;
  state.mic.processorNode = processorNode;
  state.mic.silentGain = silentGain;

  await refreshAudioInputDevices();
  startMeterLoop();
}

function teardownMicPipeline() {
  if (state.mic.meterRaf) {
    cancelAnimationFrame(state.mic.meterRaf);
    state.mic.meterRaf = 0;
  }
  try {
    if (state.mic.processorNode) {
      state.mic.processorNode.onaudioprocess = null;
      state.mic.processorNode.disconnect();
    }
    if (state.mic.sourceNode) state.mic.sourceNode.disconnect();
    if (state.mic.analyserNode) state.mic.analyserNode.disconnect();
    if (state.mic.silentGain) state.mic.silentGain.disconnect();
  } catch {
    // Ignore disconnect cleanup errors
  }
  if (state.mic.stream) {
    state.mic.stream.getTracks().forEach((t) => t.stop());
  }
  if (state.mic.audioCtx) {
    state.mic.audioCtx.close().catch(() => {});
  }
  state.mic.stream = null;
  state.mic.streamDeviceId = "";
  state.mic.audioCtx = null;
  state.mic.sourceNode = null;
  state.mic.analyserNode = null;
  state.mic.processorNode = null;
  state.mic.silentGain = null;
}

function startMeterLoop() {
  if (!state.mic.analyserNode) return;
  const buf = new Float32Array(state.mic.analyserNode.fftSize);
  const tick = () => {
    if (!state.mic.analyserNode) return;
    state.mic.analyserNode.getFloatTimeDomainData(buf);
    let sumSq = 0;
    for (let i = 0; i < buf.length; i++) sumSq += buf[i] * buf[i];
    const rms = Math.sqrt(sumSq / buf.length);
    const dbfs = rms <= 1e-3 ? -60 : Math.max(-60, Math.min(0, 20 * Math.log10(rms)));
    const pct = ((dbfs + 60) / 60) * 100;
    qs("#rms-meter-fill").style.width = `${pct.toFixed(1)}%`;
    qs("#rms-readout").textContent = `${dbfs.toFixed(1)} dBFS`;
    state.mic.meterRaf = requestAnimationFrame(tick);
  };
  state.mic.meterRaf = requestAnimationFrame(tick);
}

function updateThresholdUI() {
  const val = Number(qs("#ptt-threshold").value);
  qs("#ptt-threshold-val").textContent = `${val} dBFS`;
  qs("#ptt-threshold-num").textContent = `${val}`;
  const pct = ((val + 60) / 60) * 100;
  qs("#rms-threshold-marker").style.left = `${pct.toFixed(1)}%`;
}

function downsampleTo16k(floatSamples, inputRate) {
  if (inputRate === 16000) return new Float32Array(floatSamples);
  const ratio = inputRate / 16000;
  const outLen = Math.max(1, Math.floor(floatSamples.length / ratio));
  const out = new Float32Array(outLen);
  for (let i = 0; i < outLen; i++) {
    const pos = i * ratio;
    const idx = Math.floor(pos);
    const frac = pos - idx;
    const s0 = floatSamples[idx] || 0;
    const s1 = floatSamples[Math.min(idx + 1, floatSamples.length - 1)] || 0;
    out[i] = s0 + frac * (s1 - s0);
  }
  return out;
}

function concatFloat32(chunks, totalLen) {
  const out = new Float32Array(totalLen);
  let offset = 0;
  for (const ch of chunks) {
    out.set(ch, offset);
    offset += ch.length;
  }
  return out;
}

function encodeWav16kBase64(floatSamples16k) {
  const numSamples = floatSamples16k.length;
  const buffer = new ArrayBuffer(44 + numSamples * 2);
  const view = new DataView(buffer);

  const writeAscii = (offset, str) => {
    for (let i = 0; i < str.length; i++) view.setUint8(offset + i, str.charCodeAt(i));
  };

  writeAscii(0, "RIFF");
  view.setUint32(4, 36 + numSamples * 2, true);
  writeAscii(8, "WAVE");
  writeAscii(12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, 16000, true);
  view.setUint32(28, 32000, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  writeAscii(36, "data");
  view.setUint32(40, numSamples * 2, true);

  let pos = 44;
  for (let i = 0; i < numSamples; i++) {
    const clamped = Math.max(-1, Math.min(1, floatSamples16k[i]));
    view.setInt16(pos, clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff, true);
    pos += 2;
  }

  const bytes = new Uint8Array(buffer);
  let bin = "";
  const chunkSize = 8192;
  for (let i = 0; i < bytes.length; i += chunkSize) {
    bin += String.fromCharCode(...bytes.subarray(i, i + chunkSize));
  }
  return btoa(bin);
}

// ---------------------------------------------------------------------------
// Hands-Free VAD + Hold-to-Talk Audio Frame Handler
// ---------------------------------------------------------------------------

function setHandsFreeBadge(label, cls = "") {
  const badge = qs("#handsfree-state");
  badge.textContent = label;
  badge.className = `badge ${cls}`.trim();
}

function handleMicAudioFrame(event) {
  const raw = event.inputBuffer.getChannelData(0);
  const inputRate = event.inputBuffer.sampleRate || 48000;
  const ds = downsampleTo16k(raw, inputRate);

  // 1. Fixed-duration Drum Capture recording
  if (state.mic.drumRecActive) {
    state.mic.drumRecChunks.push(ds);
    state.mic.drumRecSampleCount += ds.length;
    if (state.mic.drumRecSampleCount >= state.mic.drumRecTargetSamples) {
      state.mic.drumRecActive = false;
      const merged = concatFloat32(state.mic.drumRecChunks, state.mic.drumRecSampleCount)
        .subarray(0, state.mic.drumRecTargetSamples);
      const resolve = state.mic.drumRecResolve;
      state.mic.drumRecChunks = [];
      state.mic.drumRecSampleCount = 0;
      state.mic.drumRecResolve = null;
      if (resolve) resolve(merged);
    }
  }

  // 2. Push-to-Talk hold capture
  if (state.mic.pttActive) {
    state.mic.pttChunks.push(ds);
    state.mic.pttSampleCount += ds.length;
  }

  // 3. Always-Live Hands-Free VAD capture
  if (!state.mic.handsFreeArmed || state.mic.pttActive || state.mic.drumRecActive) return;

  let sumSq = 0;
  for (let i = 0; i < ds.length; i++) sumSq += ds[i] * ds[i];
  const rms = Math.sqrt(sumSq / Math.max(1, ds.length));
  const dbfs = rms <= 1e-3 ? -60 : Math.max(-60, Math.min(0, 20 * Math.log10(rms)));
  const thresholdDbfs = Number(qs("#ptt-threshold").value);
  const frameMs = (ds.length / 16000) * 1000;

  // Keep ~250 ms pre-roll so leading wake word syllable isn't clipped
  state.mic.preRollChunks.push(ds);
  state.mic.preRollSamples += ds.length;
  while (state.mic.preRollSamples > 4000 && state.mic.preRollChunks.length > 1) {
    const dropped = state.mic.preRollChunks.shift();
    state.mic.preRollSamples -= dropped.length;
  }

  if (!state.mic.handsFreeSpeaking) {
    if (dbfs >= thresholdDbfs && !state.mic.inFlight) {
      state.mic.handsFreeSpeaking = true;
      state.mic.handsFreeChunks = [...state.mic.preRollChunks];
      state.mic.handsFreeSampleCount = state.mic.preRollSamples;
      state.mic.handsFreeSilenceMs = 0;
      setHandsFreeBadge("CAPTURING SPEECH…", "warn");
    }
    return;
  }

  state.mic.handsFreeChunks.push(ds);
  state.mic.handsFreeSampleCount += ds.length;

  if (dbfs >= thresholdDbfs) {
    state.mic.handsFreeSilenceMs = 0;
  } else {
    state.mic.handsFreeSilenceMs += frameMs;
  }

  const maxSamples = 7 * 16000;
  if (state.mic.handsFreeSilenceMs >= 750 || state.mic.handsFreeSampleCount >= maxSamples) {
    state.mic.handsFreeSpeaking = false;
    let totalSamples = state.mic.handsFreeSampleCount;
    let merged = concatFloat32(state.mic.handsFreeChunks, totalSamples);
    state.mic.handsFreeChunks = [];
    state.mic.handsFreeSampleCount = 0;

    // Trim excess trailing silence while keeping ~150 ms tail so whole-clip RMS reflects speech
    if (state.mic.handsFreeSilenceMs >= 750) {
      const trimSamples = Math.floor((600 / 1000) * 16000);
      if (merged.length > trimSamples + 3200) {
        merged = merged.subarray(0, merged.length - trimSamples);
      }
    } else if (merged.length > maxSamples) {
      merged = merged.subarray(0, maxSamples);
    }

    state.mic.handsFreeSilenceMs = 0;
    const wavB64 = encodeWav16kBase64(merged);
    submitPttAudio({
      wavB64,
      requireWakeWord: true,
      minRmsDbfs: thresholdDbfs,
      fallbackTranscript: null,
      sourceLabel: "Hands-Free",
    });
  }
}

// ---------------------------------------------------------------------------
// Voice Command Execution, Client Fallback & Packet Rendering
// ---------------------------------------------------------------------------

function parseVoiceCommandClientFallback(text) {
  const lower = text.toLowerCase();
  const oscActions = [];
  const midiActions = [];
  const pipelineActions = [];

  const bpmMatch = lower.match(/\b(\d{2,3})\s*bpm\b|\bin\s+(\d{2,3})\b|\bat\s+(\d{2,3})\b/);
  if (bpmMatch) {
    const bpm = Number(bpmMatch[1] || bpmMatch[2] || bpmMatch[3]);
    if (bpm >= 40 && bpm <= 260) {
      oscActions.push({ address: "/live/song/set/tempo", args: [bpm], label: `Set tempo to ${bpm} BPM` });
    }
  }

  if (/(prime|arm).*(all|instruments)|start up a project/.test(lower)) {
    oscActions.push({ address: "/live/song/set/metronome", args: [1], label: "Turn metronome ON" });
    [0, 1, 2, 3, 4, 6].forEach((idx) =>
      oscActions.push({ address: "/live/track/set/arm", args: [idx, 1], label: `Arm Track ${idx}` })
    );
    midiActions.push({
      device: "BOSS RC-500",
      channel: 14,
      type: "pc",
      number: 0,
      value: 0,
      label: "Recall BOSS RC-500 Memory 01 (PC 0 on Ch 14)",
    });
  } else {
    if (/\bmic|vocal|sm58\b/.test(lower) && /\barm|prime\b/.test(lower)) oscActions.push({ address: "/live/track/set/arm", args: [0, 1], label: "Arm Track 0" });
    if (/\bguitar|sm57|doumbek\b/.test(lower) && /\barm|prime\b/.test(lower)) oscActions.push({ address: "/live/track/set/arm", args: [1, 1], label: "Arm Track 1" });
    if (/\bbass\b/.test(lower) && /\barm|prime\b/.test(lower)) oscActions.push({ address: "/live/track/set/arm", args: [2, 1], label: "Arm Track 2" });
    if (/\bminilogue|korg\b/.test(lower) && /\barm|prime\b/.test(lower)) oscActions.push({ address: "/live/track/set/arm", args: [3, 1], label: "Arm Track 3" });
    if (/\bcasio\b/.test(lower) && /\barm|prime\b/.test(lower)) oscActions.push({ address: "/live/track/set/arm", args: [4, 1], label: "Arm Track 4" });
    if (/\bfa-?08|roland|keys\b/.test(lower) && /\barm|prime\b/.test(lower)) oscActions.push({ address: "/live/track/set/arm", args: [6, 1], label: "Arm Track 6" });
  }

  if (/\bclick|metronome\b/.test(lower)) {
    const on = /\boff|stop|disable\b/.test(lower) ? 0 : 1;
    oscActions.push({ address: "/live/song/set/metronome", args: [on], label: `Turn metronome ${on ? "ON" : "OFF"}` });
  }

  if (/drum beat|lay down.*drum|beatbox|doumbek/.test(lower)) {
    oscActions.push({ address: "/live/track/set/arm", args: [0, 1], label: "Arm drum capture source" });
    oscActions.push({ address: "/live/song/set/metronome", args: [1], label: "Turn metronome ON" });
    pipelineActions.push({ action: "capture_drum_beat", label: "Capture beatbox/doumbek -> Drum Rack Track 9" });
  }

  if (/loop track 1|punch in.*1/.test(lower)) {
    midiActions.push({ device: "BOSS RC-500", channel: 14, type: "cc", number: 80, value: 127, label: "BOSS RC-500 Track 1 REC/PLY (CC 80)" });
  }
  if (/loop track 2|punch in.*2/.test(lower)) {
    midiActions.push({ device: "BOSS RC-500", channel: 14, type: "cc", number: 81, value: 127, label: "BOSS RC-500 Track 2 REC/PLY (CC 81)" });
  }
  if (/undo.*loop/.test(lower)) {
    midiActions.push({ device: "BOSS RC-500", channel: 14, type: "cc", number: 84, value: 127, label: "BOSS RC-500 UNDO/REDO (CC 84)" });
  }

  const cutMatch = lower.match(/cutoff(?:\s+to)?\s+(\d{1,3})/);
  if (cutMatch) {
    const val = Math.max(0, Math.min(127, Number(cutMatch[1])));
    midiActions.push({ device: "Korg minilogue", channel: 3, type: "cc", number: 43, value: val, label: `Korg minilogue Filter Cutoff -> ${val} (CC 43 on Ch 3)` });
  }

  return {
    ok: true,
    client_fallback: true,
    utterance: text,
    matched: Boolean(oscActions.length || midiActions.length || pipelineActions.length),
    summary: oscActions.length || midiActions.length ? "Parsed via client fallback (bridge offline)." : "No studio command matched.",
    osc_actions: oscActions,
    midi_actions: midiActions,
    pipeline_actions: pipelineActions,
    osc_results: [],
    safety_notes: [],
  };
}

function renderExecutionResult(execRes, contextLabel = "") {
  if (!execRes) return;
  const dispatchedMidi = dispatchMidiActions(execRes.midi_actions || []);

  const summaryBar = qs("#voice-summary-bar");
  summaryBar.textContent = `${contextLabel ? `[${contextLabel}] ` : ""}${execRes.summary || "Done"}`;

  const oscActions = execRes.osc_actions || [];
  const oscResults = execRes.osc_results || [];
  const pipelineActions = execRes.pipeline_actions || [];

  const oscHtml = oscActions.length
    ? oscActions
        .map((a, idx) => {
          const r = oscResults[idx];
          const status = r
            ? r.dry_run
              ? "DRY-RUN"
              : r.sent
                ? "SENT"
                : `ERR: ${r.error || "failed"}`
            : "PLANNED";
          return `<li><code>${escHtml(a.address)} ${escHtml(JSON.stringify(a.args || []))}</code> — ${escHtml(status)}</li>`;
        })
        .join("")
    : `<li class="muted">No AbletonOSC packets</li>`;

  const midiHtml = dispatchedMidi.length
    ? dispatchedMidi
        .map(
          (m) =>
            `<li><code>${escHtml(m.live ? "LIVE" : "SIM OUT")}</code> ${escHtml(m.label)} <span class="muted">(${escHtml(m.wire)})</span></li>`
        )
        .join("")
    : `<li class="muted">No Web MIDI packets</li>`;

  const pipeHtml = pipelineActions.length
    ? `<div class="packet-box"><h4>Pipeline Actions</h4><ul>${pipelineActions.map((p) => `<li>${escHtml(p.label)}</li>`).join("")}</ul></div>`
    : "";

  qs("#voice-packets").innerHTML = `
    <div class="packet-box"><h4>AbletonOSC Packets (${oscActions.length})</h4><ul>${oscHtml}</ul></div>
    <div class="packet-box"><h4>Web MIDI Dispatch (${dispatchedMidi.length})</h4><ul>${midiHtml}</ul></div>
    ${pipeHtml}
  `;

  qs("#voice-output").textContent = JSON.stringify({ ...execRes, web_midi_dispatch: dispatchedMidi }, null, 2);
}

async function runTypedCommand() {
  const utterance = qs("#voice-input").value.trim();
  const executeOsc = qs("#voice-exec-osc").checked;
  if (!utterance) return;

  try {
    const res = await fetch("/api/command", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        utterance,
        require_wake_word: false,
        execute_osc: executeOsc,
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
    renderExecutionResult(data, "Bridge Command");
  } catch {
    const fallback = parseVoiceCommandClientFallback(utterance);
    renderExecutionResult(fallback, "Offline Preview");
  }
}

async function submitPttAudio({ wavB64, requireWakeWord, minRmsDbfs, fallbackTranscript, sourceLabel }) {
  state.mic.inFlight = true;
  if (state.mic.handsFreeArmed) setHandsFreeBadge("PROCESSING…", "warn");

  try {
    const res = await fetch("/api/ptt", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        wav_b64: wavB64,
        mime_type: "audio/wav",
        require_wake_word: Boolean(requireWakeWord),
        min_rms_dbfs: Number(minRmsDbfs),
        execute_osc: qs("#voice-exec-osc").checked,
        fallback_transcript: fallbackTranscript || null,
      }),
    });
    const data = await res.json();

    if (data.gated) {
      qs("#voice-summary-bar").textContent =
        `[${sourceLabel}] Gated (${data.levels?.rms_dbfs} dBFS < ${minRmsDbfs} dBFS gate) — Whisper skipped.`;
      qs("#voice-output").textContent = JSON.stringify(data, null, 2);
      return;
    }

    if (!data.ok) {
      qs("#voice-summary-bar").textContent = `[${sourceLabel}] ${data.error || "STT unavailable"}`;
      qs("#voice-output").textContent = JSON.stringify(data, null, 2);
      return;
    }

    const transcript = (data.stt && data.stt.text) || "";
    if (transcript) {
      qs("#voice-input").value = transcript;
    }
    if (data.execution) {
      const backendTag = data.stt ? data.stt.backend : "stt";
      renderExecutionResult(data.execution, `${sourceLabel} · ${backendTag} · ${data.levels?.rms_dbfs} dBFS`);
    } else {
      qs("#voice-summary-bar").textContent = `[${sourceLabel}] Empty transcript (${data.levels?.rms_dbfs} dBFS).`;
      qs("#voice-output").textContent = JSON.stringify(data, null, 2);
    }
  } catch (err) {
    if (fallbackTranscript) {
      qs("#voice-input").value = fallbackTranscript;
      renderExecutionResult(parseVoiceCommandClientFallback(fallbackTranscript), `${sourceLabel} · Offline Web Speech`);
    } else {
      qs("#voice-summary-bar").textContent = `[${sourceLabel}] Bridge offline (${err.message}). Start: python3 -m bridge.server`;
    }
  } finally {
    state.mic.inFlight = false;
    if (state.mic.handsFreeArmed) {
      setHandsFreeBadge("ARMED · LISTENING", "ok");
    } else {
      setHandsFreeBadge("IDLE");
    }
  }
}

async function toggleHandsFree() {
  const btn = qs("#btn-handsfree-toggle");
  if (state.mic.handsFreeArmed) {
    state.mic.handsFreeArmed = false;
    state.mic.handsFreeSpeaking = false;
    state.mic.handsFreeChunks = [];
    state.mic.handsFreeSampleCount = 0;
    btn.textContent = "Arm Hands-Free Live Mic";
    btn.classList.remove("armed");
    setHandsFreeBadge("IDLE");
    if (!state.mic.pttActive && !state.mic.drumRecActive) {
      teardownMicPipeline();
      qs("#rms-meter-fill").style.width = "0%";
      qs("#rms-readout").textContent = "-60.0 dBFS";
    }
    return;
  }

  try {
    await ensureMicPipeline();
    state.mic.handsFreeArmed = true;
    state.mic.handsFreeSpeaking = false;
    btn.textContent = "Disarm Hands-Free Live Mic";
    btn.classList.add("armed");
    setHandsFreeBadge("ARMED · LISTENING", "ok");
  } catch (err) {
    qs("#voice-summary-bar").textContent = `Mic error: ${err.message}`;
    setHandsFreeBadge("MIC ERROR", "critical");
  }
}

function startFallbackSpeechRec() {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) {
    state.mic.pttSpeechRec = null;
    state.mic.pttSpeechEndedPromise = null;
    return;
  }
  state.mic.pttFallbackTranscript = "";
  const rec = new SR();
  rec.lang = "en-US";
  rec.interimResults = true;
  rec.maxAlternatives = 1;

  let resolveEnd;
  state.mic.pttSpeechEndedPromise = new Promise((res) => {
    resolveEnd = res;
  });

  rec.onresult = (e) => {
    let txt = "";
    for (let i = 0; i < e.results.length; i++) {
      txt += e.results[i][0].transcript + " ";
    }
    state.mic.pttFallbackTranscript = txt.trim();
  };
  rec.onend = () => resolveEnd();
  rec.onerror = () => resolveEnd();
  try {
    rec.start();
    state.mic.pttSpeechRec = rec;
  } catch {
    state.mic.pttSpeechRec = null;
    resolveEnd();
  }
}

async function beginPttHold() {
  if (state.mic.pttActive) return;
  const btn = qs("#btn-ptt-hold");
  try {
    await ensureMicPipeline();
  } catch (err) {
    qs("#voice-summary-bar").textContent = `Mic error: ${err.message}`;
    return;
  }

  state.mic.pttActive = true;
  state.mic.pttChunks = [];
  state.mic.pttSampleCount = 0;
  btn.textContent = "Recording… Release to Send";
  btn.classList.add("recording");
  setHandsFreeBadge("PTT RECORDING…", "critical");
  startFallbackSpeechRec();
}

async function endPttHold() {
  if (!state.mic.pttActive) return;
  state.mic.pttActive = false;
  const btn = qs("#btn-ptt-hold");
  btn.textContent = "Hold to Talk (PTT)";
  btn.classList.remove("recording");

  if (state.mic.pttSpeechRec) {
    try {
      state.mic.pttSpeechRec.stop();
    } catch {
      // Ignore stop errors
    }
  }

  const samples = concatFloat32(state.mic.pttChunks, state.mic.pttSampleCount);
  state.mic.pttChunks = [];
  state.mic.pttSampleCount = 0;

  if (state.mic.pttSpeechEndedPromise) {
    await Promise.race([
      state.mic.pttSpeechEndedPromise,
      new Promise((res) => setTimeout(res, 300)),
    ]);
  }

  if (!state.mic.handsFreeArmed && !state.mic.drumRecActive) {
    teardownMicPipeline();
    qs("#rms-meter-fill").style.width = "0%";
    qs("#rms-readout").textContent = "-60.0 dBFS";
  }

  if (samples.length < 1600) {
    qs("#voice-summary-bar").textContent = "PTT hold too short (<100 ms); hold while speaking.";
    setHandsFreeBadge(state.mic.handsFreeArmed ? "ARMED · LISTENING" : "IDLE", state.mic.handsFreeArmed ? "ok" : "");
    return;
  }

  const wavB64 = encodeWav16kBase64(samples);
  await submitPttAudio({
    wavB64,
    requireWakeWord: false,
    minRmsDbfs: Number(qs("#ptt-threshold").value),
    fallbackTranscript: state.mic.pttFallbackTranscript || null,
    sourceLabel: "PTT",
  });
}

// ---------------------------------------------------------------------------
// Beatbox / Doumbek -> Ableton Drum Rack
// ---------------------------------------------------------------------------

function renderDrumGrid(capture) {
  const grid = qs("#drum-grid");
  const meta = qs("#drum-meta");
  const out = qs("#drum-output");

  if (!capture || !capture.ok) {
    meta.textContent = `Drum capture failed: ${(capture && capture.error) || "unknown error"}`;
    grid.innerHTML = "";
    return;
  }

  const bars = Number(capture.bars || 2);
  const totalSteps = bars * 16;
  const notes = Array.isArray(capture.notes) ? capture.notes : [];
  const stepBeats = 4.0 / 16;

  meta.textContent = `Captured ${notes.length} quantized hits across ${bars} bar(s) at ${capture.bpm} BPM (${capture.demo ? "synthesized demo" : "live mic"}) → Track ${Number(capture.target_track ?? 8) + 1}, Clip Slot ${capture.clip_slot ?? 0}.`;

  const rows = [
    { pitch: 42, label: "Hat (42)", cls: "hit-hat" },
    { pitch: 38, label: "Snare (38)", cls: "hit-snare" },
    { pitch: 36, label: "Kick (36)", cls: "hit-kick" },
  ];

  const hitMap = new Map();
  for (const n of notes) {
    const step = Math.round(Number(n.start_beat) / stepBeats);
    hitMap.set(`${n.pitch}:${step}`, n.velocity);
  }

  grid.innerHTML = rows
    .map((r) => {
      const cells = [];
      for (let s = 0; s < totalSteps; s++) {
        const vel = hitMap.get(`${r.pitch}:${s}`);
        const beatClass = s % 4 === 0 ? "beat-start" : "";
        const hitClass = vel ? r.cls : "";
        const opacity = vel ? Math.max(0.45, Math.min(1, vel / 127)).toFixed(2) : "1";
        const title = vel ? `${r.label} @ step ${s + 1} (vel ${vel})` : `Step ${s + 1}`;
        cells.push(
          `<div class="drum-cell ${beatClass} ${hitClass}" style="opacity:${opacity}" title="${escHtml(title)}"></div>`
        );
      }
      return `
        <div class="drum-row">
          <span class="drum-row-label">${escHtml(r.label)}</span>
          <div class="drum-steps" style="--steps:${totalSteps}">${cells.join("")}</div>
        </div>`;
    })
    .join("");

  out.textContent = JSON.stringify(capture, null, 2);
  out.classList.remove("hidden");
}

async function runDrumDemo() {
  const btn = qs("#btn-drum-demo");
  const bpm = Number(qs("#drum-bpm").value || 130);
  const bars = Number(qs("#drum-bars").value || 2);
  const targetTrack = Number(qs("#drum-track").value || 8);
  const clipSlot = Number(qs("#drum-slot").value || 0);
  const executeOsc = qs("#voice-exec-osc").checked;

  btn.disabled = true;
  btn.textContent = "Generating…";
  try {
    const res = await fetch("/api/drum-capture", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        demo: true,
        bpm,
        bars,
        target_track: targetTrack,
        clip_slot: clipSlot,
        execute_osc: executeOsc,
      }),
    });
    const data = await res.json();
    renderDrumGrid(data);
  } catch (err) {
    qs("#drum-meta").textContent = `Bridge offline (${err.message}). Start: python3 -m bridge.server`;
  } finally {
    btn.disabled = false;
    btn.textContent = `Demo Beat → Drum Rack (${bpm} BPM)`;
  }
}

async function recordDrumFromMic() {
  const btn = qs("#btn-drum-record");
  const bpm = Number(qs("#drum-bpm").value || 130);
  const bars = Number(qs("#drum-bars").value || 2);
  const targetTrack = Number(qs("#drum-track").value || 8);
  const clipSlot = Number(qs("#drum-slot").value || 0);
  const executeOsc = qs("#voice-exec-osc").checked;

  if (state.mic.drumRecActive) return;

  try {
    await ensureMicPipeline();
  } catch (err) {
    qs("#drum-meta").textContent = `Mic error: ${err.message}`;
    return;
  }

  const durationSec = (bars * 4 * 60) / bpm;
  const targetSamples = Math.max(8000, Math.round(durationSec * 16000));
  btn.disabled = true;
  btn.classList.add("recording");
  btn.textContent = `Recording ${bars} bars (${durationSec.toFixed(1)}s)…`;
  qs("#drum-meta").textContent = `Recording ${bars} bars at ${bpm} BPM from isolated mic…`;

  const capturedSamples = await new Promise((resolve) => {
    state.mic.drumRecChunks = [];
    state.mic.drumRecSampleCount = 0;
    state.mic.drumRecTargetSamples = targetSamples;
    state.mic.drumRecResolve = resolve;
    state.mic.drumRecActive = true;
  });

  btn.classList.remove("recording");
  btn.textContent = "Analyzing…";

  if (!state.mic.handsFreeArmed && !state.mic.pttActive) {
    teardownMicPipeline();
    qs("#rms-meter-fill").style.width = "0%";
    qs("#rms-readout").textContent = "-60.0 dBFS";
  }

  try {
    const wavB64 = encodeWav16kBase64(capturedSamples);
    const res = await fetch("/api/drum-capture", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        wav_b64: wavB64,
        demo: false,
        bpm,
        bars,
        target_track: targetTrack,
        clip_slot: clipSlot,
        execute_osc: executeOsc,
      }),
    });
    const data = await res.json();
    renderDrumGrid(data);
  } catch (err) {
    qs("#drum-meta").textContent = `Bridge offline (${err.message}). Start: python3 -m bridge.server`;
  } finally {
    btn.disabled = false;
    btn.textContent = "Record 2 Bars from Mic";
  }
}

// ---------------------------------------------------------------------------
// Init wiring
// ---------------------------------------------------------------------------

function initVoiceAndDrumControls() {
  qs("#ptt-threshold").addEventListener("input", updateThresholdUI);
  updateThresholdUI();

  qs("#ptt-device-select").addEventListener("change", async (e) => {
    const sel = e.target;
    const opt = sel.options[sel.selectedIndex];
    state.mic.userPicked = true;
    state.mic.selectedDeviceId = sel.value;
    state.mic.selectedLabel = opt ? (opt.dataset.label || opt.textContent) : "";
    updateMicWarning();
    if (state.mic.handsFreeArmed) {
      await ensureMicPipeline().catch(() => {});
    }
  });

  qs("#btn-refresh-mics").addEventListener("click", refreshAudioInputDevices);
  qs("#btn-handsfree-toggle").addEventListener("click", toggleHandsFree);

  const pttBtn = qs("#btn-ptt-hold");
  pttBtn.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    beginPttHold();
  });
  window.addEventListener("pointerup", () => endPttHold());
  window.addEventListener("pointercancel", () => endPttHold());
  pttBtn.addEventListener("keydown", (e) => {
    if ((e.code === "Space" || e.key === " ") && !e.repeat) {
      e.preventDefault();
      beginPttHold();
    }
  });
  pttBtn.addEventListener("keyup", (e) => {
    if (e.code === "Space" || e.key === " ") {
      e.preventDefault();
      endPttHold();
    }
  });

  qs("#btn-voice-parse").addEventListener("click", runTypedCommand);
  qs("#voice-input").addEventListener("keydown", (e) => {
    if (e.key === "Enter") runTypedCommand();
  });
  qsa(".voice-ex").forEach((b) =>
    b.addEventListener("click", () => {
      qs("#voice-input").value = b.dataset.v;
      runTypedCommand();
    })
  );

  qs("#btn-drum-demo").addEventListener("click", runDrumDemo);
  qs("#btn-drum-record").addEventListener("click", recordDrumFromMic);

  // Initial preview without hitting AbletonOSC
  renderExecutionResult(parseVoiceCommandClientFallback(qs("#voice-input").value), "Preview");
}

function init() {
  initTabs();
  loadData();
  probeBridgeStatus();

  qs("#search-input").addEventListener("input", runSearch);
  qs("#quick-only").addEventListener("change", runSearch);
  qsa(".quick-queries .chip[data-q]").forEach((b) => {
    b.addEventListener("click", () => {
      qs("#search-input").value = b.dataset.q;
      runSearch();
    });
  });

  initAdvisor();

  qs("#btn-midi-connect").addEventListener("click", connectWebMidi);
  qs("#midi-out-select").addEventListener("change", (e) => { state.selectedOutId = e.target.value; });
  qs("#btn-clear-log").addEventListener("click", () => { state.midiLogLines = []; qs("#midi-log").textContent = "Cleared."; });
  qs("#modal-close").addEventListener("click", () => qs("#chunk-dialog").close());

  initVoiceAndDrumControls();
}

document.addEventListener("DOMContentLoaded", init);
