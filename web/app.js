/* Studio Rig AI — Client-side Manual Search, Troubleshooter, Web MIDI & Voice Lab */

const state = {
  index: null,
  midiSpecs: null,
  selectedDevice: "all",
  midiAccess: null,
  selectedOutId: "",
  midiLogLines: [],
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
    qs("#search-meta").textContent = `Run: python3 -m http.server 8000 --directory web (${err.message})`;
  }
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
        // Count up to 6 occurrences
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
  // Channel map cards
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

  // RC-500 pads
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

  // minilogue sliders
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
      if (status === 0xf8 || status === 0xfe) return; // skip clock / active sensing flood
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
    logMidi(`SIM OUT Ch ${channel1To16} CC ${cc} = ${value} (connect Web MIDI output to transmit live)`);
    return;
  }
  out.send([status, cc & 0x7f, value & 0x7f]);
  logMidi(`OUT ${out.name}: Ch ${channel1To16} CC ${cc} = ${value}`);
}

async function connectWebMidi() {
  if (!navigator.requestMIDIAccess) {
    qs("#midi-status").textContent = "Web MIDI unsupported in this browser";
    qs("#midi-status").className = "pill warn";
    qs("#midi-browser-note").innerHTML =
      "<strong>This browser does not expose <code>navigator.requestMIDIAccess</code>.</strong> Open <code>http://localhost:8000</code> in Google Chrome, Edge, Brave, or Arc.";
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

function parseVoiceCommand(text) {
  const lower = text.toLowerCase();
  const actions = [];

  const bpmMatch = lower.match(/\b(\d{2,3})\s*bpm\b|\bin\s+(\d{2,3})\b|\bat\s+(\d{2,3})\b/);
  if (bpmMatch) {
    const bpm = Number(bpmMatch[1] || bpmMatch[2] || bpmMatch[3]);
    if (bpm >= 40 && bpm <= 240) {
      actions.push({ protocol: "AbletonOSC", addr: "/live/song/set/tempo", args: [bpm] });
    }
  }

  if (/(prime|arm).*(all|instruments)|start up a project/.test(lower)) {
    actions.push({ protocol: "AbletonOSC", addr: "/live/song/set/metronome", args: [1] });
    [0, 1, 2, 3, 4, 5, 6].forEach((idx) =>
      actions.push({ protocol: "AbletonOSC", addr: "/live/track/set/arm", args: [idx, 1] })
    );
    actions.push({ protocol: "Web MIDI", device: "BOSS RC-500", channel: 14, message: "PC 0 (Memory 01)" });
  } else {
    if (/\bmic|vocal\b/.test(lower) && /\barm|prime\b/.test(lower)) actions.push({ protocol: "AbletonOSC", addr: "/live/track/set/arm", args: [0, 1] });
    if (/\bguitar|board\b/.test(lower) && /\barm|prime\b/.test(lower)) actions.push({ protocol: "AbletonOSC", addr: "/live/track/set/arm", args: [1, 1] });
    if (/\bbass\b/.test(lower) && /\barm|prime\b/.test(lower)) actions.push({ protocol: "AbletonOSC", addr: "/live/track/set/arm", args: [2, 1] });
    if (/\bminilogue|korg\b/.test(lower) && /\barm|prime\b/.test(lower)) actions.push({ protocol: "AbletonOSC", addr: "/live/track/set/arm", args: [3, 1] });
    if (/\bcasio\b/.test(lower) && /\barm|prime\b/.test(lower)) actions.push({ protocol: "AbletonOSC", addr: "/live/track/set/arm", args: [4, 1] });
    if (/\bfa-?08|roland|keys\b/.test(lower) && /\barm|prime\b/.test(lower)) actions.push({ protocol: "AbletonOSC", addr: "/live/track/set/arm", args: [6, 1] });
  }

  if (/\bclick|metronome\b/.test(lower)) {
    const on = /\boff|stop|disable\b/.test(lower) ? 0 : 1;
    actions.push({ protocol: "AbletonOSC", addr: "/live/song/set/metronome", args: [on] });
  }

  if (/drum beat|lay down.*drum|beatbox/.test(lower)) {
    actions.push({ protocol: "AbletonOSC", addr: "/live/track/set/arm", args: [0, 1], note: "Arm Ch 1 Mic" });
    actions.push({ protocol: "AbletonOSC", addr: "/live/song/set/metronome", args: [1] });
    actions.push({ protocol: "Bridge Pipeline", step: "record_bars(ch=1, bars=2) -> onset_drum_classify() -> quantize_16th()" });
    actions.push({ protocol: "AbletonOSC", addr: "/live/clip/add/notes", args: [7, 0, "...MIDI drum clip notes..."] });
  }

  if (/loop track 1|punch in.*1/.test(lower)) {
    actions.push({ protocol: "Web MIDI", device: "BOSS RC-500", channel: 14, cc: 80, value: 127, target: "T1 REC/PLY" });
  }
  if (/loop track 2|punch in.*2/.test(lower)) {
    actions.push({ protocol: "Web MIDI", device: "BOSS RC-500", channel: 14, cc: 81, value: 127, target: "T2 REC/PLY" });
  }
  if (/undo.*loop/.test(lower)) {
    actions.push({ protocol: "Web MIDI", device: "BOSS RC-500", channel: 14, cc: 84, value: 127, target: "UNDO/REDO" });
  }

  const cutMatch = lower.match(/cutoff(?:\s+to)?\s+(\d{1,3})/);
  if (cutMatch) {
    const val = Math.max(0, Math.min(127, Number(cutMatch[1])));
    actions.push({ protocol: "Web MIDI", device: "Korg minilogue", channel: 3, cc: 43, value: val });
  }

  if (!actions.length) {
    return {
      utterance: text,
      matched: false,
      note: "No deterministic studio intent matched — Phase 2 bridge routes open-ended questions to manual-grounded RAG Q&A.",
    };
  }
  return { utterance: text, matched: true, planned_actions: actions };
}

function initVoiceLab() {
  const run = () => {
    const parsed = parseVoiceCommand(qs("#voice-input").value);
    qs("#voice-output").textContent = JSON.stringify(parsed, null, 2);
  };
  qs("#btn-voice-parse").addEventListener("click", run);
  qs("#voice-input").addEventListener("keydown", (e) => { if (e.key === "Enter") run(); });
  qsa(".voice-ex").forEach((b) => b.addEventListener("click", () => { qs("#voice-input").value = b.dataset.v; run(); }));

  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  const micBtn = qs("#btn-voice-listen");
  if (!SR) {
    micBtn.textContent = "Mic API unavailable (Chrome/Edge)";
    micBtn.disabled = true;
  } else {
    micBtn.addEventListener("click", () => {
      const rec = new SR();
      rec.lang = "en-US";
      rec.interimResults = false;
      micBtn.textContent = "Listening…";
      rec.onresult = (e) => {
        const transcript = e.results[0][0].transcript;
        qs("#voice-input").value = transcript;
        run();
      };
      rec.onend = () => { micBtn.textContent = "Hold / Click to Speak"; };
      rec.onerror = () => { micBtn.textContent = "Hold / Click to Speak"; };
      rec.start();
    });
  }
  run();
}

function init() {
  initTabs();
  loadData();

  qs("#search-input").addEventListener("input", runSearch);
  qs("#quick-only").addEventListener("change", runSearch);
  qsa(".quick-queries .chip[data-q]").forEach((b) => {
    b.addEventListener("click", () => {
      qs("#search-input").value = b.dataset.q;
      runSearch();
    });
  });

  qs("#btn-midi-connect").addEventListener("click", connectWebMidi);
  qs("#midi-out-select").addEventListener("change", (e) => { state.selectedOutId = e.target.value; });
  qs("#btn-clear-log").addEventListener("click", () => { state.midiLogLines = []; qs("#midi-log").textContent = "Cleared."; });
  qs("#modal-close").addEventListener("click", () => qs("#chunk-dialog").close());

  initVoiceLab();
}

document.addEventListener("DOMContentLoaded", init);
