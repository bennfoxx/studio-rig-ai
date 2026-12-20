# studio-rig-ai

AI-assisted recording setup, dual-bus universal audio/MIDI signal chain (**BOSS RC-500 Global Looper** + **`AUX 1` Global Pedal FX Bus**), **3-mic isolated studio layout**, searchable hardware manual library, grounded **Technical Reference & Signal-Chain Advisor**, and interactive **Web MIDI / AbletonOSC / Hands-Free Voice** console built around a **TASCAM Model 12**, **BOSS RC-500**, **Roland FA-08**, **Korg minilogue**, **Casio ToneBank**, **Shure SM58 / SM57** dynamic mics, and **Ableton Live on an M1 Mac Mini**.

## What's Inside

- **`manuals/pdfs/`** — 23 official PDF manuals + Korg minilogue's official plain-text MIDI implementation (102.59 MB total, SHA-256 verified in `manuals/manifest.json`).
- **`manuals/searchable/`** — Cleaned, page-indexed Markdown versions of every manual, plus curated `quick-reference.md` sheets for fast lookup and grounded advisor retrieval.
- **`bridge/`** — Pure-Python stdlib local bridge (`ThreadingHTTPServer` + UDP `AbletonOSC` + Whisper STT + drum-to-MIDI):
  - `bridge/server.py` — Unified HTTP server serving `web/` and `/api/status`, `/api/command`, `/api/ptt`, `/api/drum-capture`, `/api/ask`
  - `bridge/osc_client.py` — Stdlib OSC 1.0 codec and `AbletonOSC` UDP client (`127.0.0.1:11000` / reply `11001`)
  - `bridge/intents.py` — Deterministic, non-destructive voice command parser + safety guardrails (`+48V` and delete blocks)
  - `bridge/ptt_whisper.py` — 16 kHz WAV close-talk RMS metering, non-Model-12 USB mic preference, and local `mlx-whisper` / `whisper.cpp` / `faster-whisper` transcription
  - `bridge/drum_capture.py` — Beatbox / doumbek WAV onset detector & Kick (`36`) / Snare (`38`) / Hat (`42`) classifier → Ableton Drum Rack clip
  - `bridge/advisor.py` — Grounded Technical Reference & Signal-Chain Advisor (`OpenClaw · Gemini Helium` with deterministic local fallback)
- **`web/`** — Zero-build static HTML/CSS/JS studio console featuring:
  - Instant full-text search across **929 indexed manual chunks** (filterable by device) + **Technical Reference & Signal-Chain Advisor** (`Search Synthesis`, `Troubleshoot`, `Experiment Patch`, `Audit Setup`)
  - Interactive **Signal Chain & RC-500 Anti-Feedback Troubleshooter**
  - Live **MIDI Channel & CC Reference** + working **Web MIDI** console (Chrome / Edge / Arc)
  - **Hands-Free & PTT** voice console (3-mic isolation picker, live dBFS gate meter, `"studio, ..."` wake-word live mode, Hold-to-Talk PTT, automatic Web MIDI + AbletonOSC dispatch, and Beatbox/Doumbek → Drum Rack visualizer)
- **`openclaw/`** — Non-personified OpenClaw agent registration (`openclaw/register_agent.py`) targeting `google/gemini-4-helium`.
- **`docs/`** — Deep-dive guides:
  - [`docs/architecture.md`](docs/architecture.md) — M1 Mac Mini vs `imac-server`, Web MIDI vs `AbletonOSC`, local Whisper voice pipeline, beatbox/doumbek-to-Drum-Rack roadmap
  - [`docs/signal-chain.md`](docs/signal-chain.md) — Complete audio + 3-mic layout + USB-MIDI star topology & anti-feedback rules
  - [`docs/gear-inventory.md`](docs/gear-inventory.md) — Confirmed gear + items spotted in studio photos to verify
  - [`docs/diagrams/current-signal-chain.svg`](docs/diagrams/current-signal-chain.svg) — Baseline SVG diagram
- **`tools/`** — Reproducible `fetch_manuals.py` and `extract_manuals.py` scripts.
- **`ableton/`** — Setup notes for TASCAM Model 12 + `AbletonOSC`.

## Quick Start

### 1. Start the Unified Bridge & Web Console

```bash
# Start local bridge + static console (add --dry-run to test without sending live UDP OSC)
python3 -m bridge.server --host 127.0.0.1 --port 8765
```

Then open **`http://127.0.0.1:8765`** in **Google Chrome** (or Edge / Brave / Arc — Safari does not support Web MIDI).

### 2. Install Local Apple Silicon Whisper STT (M1 Mac Mini)

```bash
pip install mlx-whisper
# Optional audio format conversion fallback (16 kHz mono WAV is encoded directly in browser JS):
brew install ffmpeg
```

### 3. Register the Passive Technical Reference Agent (OpenClaw · Gemini Helium)

```bash
# Preview registration first with --dry-run, then run without --dry-run when ready
python3 openclaw/register_agent.py --dry-run
```

## 3-Mic Studio Layout (Isolation Rule)

- **2 Dynamic Studio Mics on TASCAM Model 12 (`+48V` OFF):**
  - `Ch 1`: **Shure SM58** (vocals & vocal beatbox)
  - `Ch 2`: **Shure SM57** (guitar amp cabinet or Meinl doumbek; keep `LOW CUT` OFF on doumbek)
- **3rd Dedicated Command Mic (Isolated from Mixer & Monitors):**
  - Plug a dedicated USB mic or small 1-channel USB interface (e.g. Focusrite Scarlett Solo, Shure MVX2U, or Vocaster) directly into the **M1 Mac Mini**.
  - Never route the command mic into the Model 12 or monitor it through studio speakers; the **Hands-Free & PTT** tab enforces `autoGainControl: false`, `echoCancellation: false`, zero speaker loopback, and a close-talk RMS dBFS gate + `"studio, ..."` wake-word filter.

## Refresh Manuals & Search Index

```bash
# Verify or re-download all official PDF manuals
python3 tools/fetch_manuals.py

# Re-extract Markdown files and rebuild web/data/manuals-index.json
python3 tools/extract_manuals.py
```

## Hardware Quick Checklist Before First Jam

1. **Keep `PHANTOM +48V` permanently OFF** on both the TASCAM Model 12 and BOSS RC-500 — all studio mics are dynamic **Shure SM58 / SM57**.
2. **Global Pedal FX Bus (`AUX 1 → Pedals → Ch 6`):** Patch out of **`AUX OUTPUT 1`** (NOT `AUX 2`, which disables Model 12's internal Reverb/Delay!), set `MENU → MIXER → AUX1 SEND → POST FADER`, keep `AUX 1` Master around 9–10 o'clock, and **keep `Ch 6`'s `AUX 1` knob at `0`**.
3. **Global Looper (`SUB → RC-500 → Ch 9/10`):** Keep **`Ch 9/10 SUB = OFF`** and **`SUB Master MAIN = OFF`**, and never turn up `Ch 9/10 AUX 1` at the same time `Ch 6 SUB` is ON (figure-8 cross-bus loop).
4. **Roland FA-08 & Casio:** Set FA-08 `USB Driver = GENERIC` for zero-driver USB-MIDI on the M1 Mac Mini, and check the Casio ToneBank rear tuning knob (`A4 = 442 Hz` factory center on CT-660).
5. **Line 6 POD:** Leave off the mixer so `Ch 6` stays free for your Global Pedal FX Return (only pull out inline on `Ch 2` if jamming computer-free with direct overdrive pedals and no guitar amp).
