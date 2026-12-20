# Architecture & Build Plan: AI-Powered Studio Rig

## 1. Compute Reality Check: M1 Mac Mini vs `imac-server`

You mentioned hooking the rig up to an **M1 Mac Mini** and asked about the power of the **iMac** (`imac-server` or an older Intel iMac). Here is the crisp split:

| Workload | M1 Mac Mini (Studio Desk) | Older Intel iMac / `imac-server` (Kaby Lake) |
|---|---|---|
| **Ableton Live + TASCAM Model 12 USB audio** | **Ideal.** Low round-trip latency (~5–7 ms at 128 samples / 48 kHz), silent, Apple Silicon native Core Audio. | **Skip for live audio.** Older CPU, higher noise/latency, not physically at Adam's desk. |
| **Speech-to-Text (`whisper.cpp` / `mlx-whisper`)** | **Very fast.** M1 Neural Engine / Metal runs `whisper-small` / `base.en` in <0.5–1 s per utterance completely offline! | Too slow for snappy real-time voice triggers on CPU. |
| **Web MIDI + AbletonOSC Local Bridge** | **Must run locally on the M1 Mac Mini** (Web MIDI & UDP `127.0.0.1:11000` need direct USB + local Ableton access). | Cannot see USB-MIDI cables plugged into the Mac Mini without extra networking. |
| **Static Manual Web Site & Session Archive** | Can run locally (`python3 -m http.server`) or GitHub Pages. | **Great fit** if you want an always-on LAN host for manuals, recorded stem backups, or async post-jam summaries/transcription. |
| **Heavy LLM intent parsing (optional)** | Small local model (`Qwen/Llama 3B` via Ollama/MLX) works if ≥16 GB RAM; otherwise use fast deterministic grammar + optional cloud API only for open-ended questions. | Not needed for live recording commands — keep live voice commands fast & deterministic! |

**Recommendation:** Run **everything real-time directly on the M1 Mac Mini** (Ableton Live + `AbletonOSC` + local Whisper + Python WebSocket bridge + browser UI). Don't even touch `imac-server` during live sessions — at most use it later for backups or hosting the manual site.

---

## 2. The Core Architectural Secret: Don't Over-Rely on Web MIDI Alone

**Web MIDI** (supported in **Chrome / Edge / Arc**, *not* Safari!) is awesome for:
- Discovering plugged-in USB-MIDI devices (FA-08, minilogue, RC-500, Model 12) directly in the browser.
- Sending real-time CC tweaks (Korg minilogue filter cutoff, resonance, envelope presets), Program Changes, and RC-500 loop commands (`CC 80–87` on Ch 14).
- Live MIDI monitoring & troubleshooting right from `web/index.html` with zero backend!

**Where Web MIDI falls short:** Web MIDI *cannot* reliably tell Ableton Live to *"start a new project at 130 BPM, load a Drum Rack, name tracks, arm channels 1–4, or write a drum clip from a mic recording."*

**Cleanest Hybrid Architecture:**

```mermaid
flowchart LR
    MIC["Studio / Desk Mic<br/>(Push-to-talk or Wake Word)"]
    UI["web/index.html<br/>(Chrome / Edge)<br/>Manuals · Troubleshooter · Web MIDI"]
    BRIDGE["Local Python Bridge<br/>bridge/studio_bridge.py<br/>WebSocket ws://127.0.0.1:8765"]
    STT["Local Whisper<br/>(mlx-whisper / whisper.cpp)<br/>+ Intent Parser"]
    OSC["AbletonOSC<br/>UDP 11000 / 11001"]
    LIVE["Ableton Live<br/>(Master Clock)"]
    GEAR["USB-MIDI Gear<br/>FA-08 · minilogue · RC-500 · Casio"]

    MIC --> BRIDGE
    BRIDGE --> STT --> BRIDGE
    UI <-->|"WebSocket JSON"| BRIDGE
    UI -->|"Web MIDI (CC / PC / Monitor)"| GEAR
    BRIDGE <-->|"OSC"| OSC <--> LIVE
    LIVE -->|"MIDI Clock + Notes"| GEAR
```

Why this architecture wins:
1. **Zero cloud latency or API bills** for recording commands (works in a basement studio even with bad Wi-Fi!).
2. **Deterministic intent execution** for studio actions (`set_tempo`, `arm_tracks`, `record_loop`, `drop_drum_beat`) — never hallucinates destructive actions like deleting tracks.
3. **LLM fallback only for Q&A** (e.g., *"how do I stop dry doubling on the RC-500?"*) grounded directly against `manuals/searchable/`!
4. **Still works manually without AI:** You can press buttons in the web app, use the Model 12 physical faders, or unplug the Mac Mini entirely.

---

## 3. How to Nail the Two Dream Voice Commands

### Command A: *"Hey studio, start up a project at 130 BPM and prime the instruments to record"*
- Don't try to automate creating an `.als` file from scratch mid-jam. Instead, maintain **one rock-solid Ableton Live template** (`StudioRig_Template.als`) where Tracks 1–8 match Model 12 Inputs `1–6`, `7/8`, `9/10`, and MIDI tracks match FA-08 / minilogue / Casio / RC-500!
- Voice parser extracts: `intent = "session_prep"`, `bpm = 130`, `tracks = "all"`.
- Bridge sends 10 instant `AbletonOSC` calls:
  1. `/live/song/set/tempo 130.0`
  2. `/live/song/set/metronome 1`
  3. `/live/track/set/arm <idx> 1` for each instrument track (skip Ch 9/10 if you don't want looper armed yet)
  4. `/live/song/stop_playing` + cue point reset to bar 1
  5. Optional Web MIDI Program Change to recall FA-08 Studio Set `001` and RC-500 Memory `01`!

### Command B: *"Lay down a drum beat"* (sung/beatboxed or tapped on the Meinl doumbek!)
Two stages — build v1 first (takes 1 afternoon) before v2:
- **Stage 1 (Fast & Bulletproof):** Voice triggers Ableton to arm `Ch 1 (Mic)` + count in 2 bars at current BPM + record 2–4 bars of beatbox / doumbek. Then either:
  - Right-click clip → Ableton's built-in **Convert Drums to New MIDI Track** (surprisingly great out of the box!), OR
  - Call a local Python script (`librosa` onset detection + low/mid/high band energy classifier: Kick < 180 Hz, Snare 180–2500 Hz, Hat > 2500 Hz) that quantizes hits to 16th notes and injects MIDI notes directly into your loaded Drum Rack clip via `/live/clip/add/notes`!
- **Stage 2 (AI Polish):** Swap simple band classifier for a small pretrained drum-transcription / beatbox-to-MIDI model on M1 GPU, plus allow *"give me a boom-bap beat at 92 BPM"* (pattern generator straight into AbletonOSC or FA-08 MIDI Ch 10!).

---

## 4. Phased Roadmap

1. **Phase 0 — Manuals, Signal Chain & Interactive Site (DONE ✅)**
   - Official PDFs + Korg MIDI `.txt` stored in `manuals/pdfs/`.
   - 885+ searchable Markdown/JSON chunks in `manuals/searchable/` and `web/data/manuals-index.json`.
   - Zero-build interactive HTML app (`web/index.html`) with live search, anti-feedback RC-500 troubleshooter, Web MIDI live console, and voice command intent parser preview!
2. **Phase 1 — Physical Cabling & One Golden Ableton Template**
   - Verify Casio badge (`CT-650` / `CT-660` / `CT-655`), Line 6 POD model, mic type, and pedalboard chain.
   - Wire Model 12 `SUB → RC-500 → Ch 9/10`, confirm `Ch 9/10 SUB = OFF` and `SUB→MAIN = OFF`.
   - Connect USB-MIDI hub to M1 Mac Mini, verify all devices appear inside `web/index.html` Web MIDI tab.
   - Save Ableton `StudioRig_Template.als` with `AbletonOSC` installed.
3. **Phase 2 — Local Voice + AbletonOSC Bridge (`bridge/`)**
   - Small Python FastAPI/WebSocket service connecting Chrome `web/index.html` ↔ `AbletonOSC` (`UDP 11000/11001`).
   - Add push-to-talk hotkey / footswitch (`mlx-whisper` or `whisper.cpp` on M1) — note: **push-to-talk (or dedicated desk mic)** is WAY more reliable in a loud jam room than an open always-listening room mic!
   - Implement BPM, Arm, Record, Undo Loop, RC-500 CC triggers, and minilogue patch tweaks.
4. **Phase 3 — Beatbox / Doumbek → Ableton Drum Rack**
   - Automated 2-bar mic capture → `librosa` onset + band classifier → 16th-note quantized MIDI clip pushed via `/live/clip/add/notes`.
   - Optional RAG Q&A chat backed by `web/data/manuals-index.json` + local Ollama or cloud LLM.

## 5. Practical Studio Gotcha to Plan For Early
- **Loud rooms break always-on wake words:** In a basement full of amps, drums, and speakers, a **cheap guitar/footswitch button** or **USB push-to-talk button** triggers voice listening cleanly with zero false positives mid-song.
- **Browser choice:** Use **Google Chrome** or **Edge** on the M1 Mac Mini for `web/index.html` so **Web MIDI** works natively (Safari does not ship the Web MIDI API).
- **Audio interface clock:** Keep **TASCAM Model 12** as the *sole* macOS Core Audio device (FA-08 in `USB Driver = GENERIC` mode for MIDI-only) so you never fight macOS Aggregate Device drift or clicks.
