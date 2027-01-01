# studio-rig-ai

AI-assisted recording console, 2-way **AbletonOSC** mixer/clip controller, dual-bus universal audio/MIDI signal chain (**BOSS RC-500 Global Looper** + **`AUX 1` Global Pedal FX Bus**), **3-mic isolated studio layout**, searchable hardware manual library, grounded **Technical Reference & Signal-Chain Advisor**, and interactive **Web MIDI / Hands-Free Voice** bridge built around a **TASCAM Model 12**, **BOSS RC-500**, **Roland FA-08**, **Korg minilogue**, **Casio ToneBank**, **Shure SM58 / SM57** dynamic mics, and **Ableton Live on an M1 iMac / Mac Mini**.

## What's Inside

- **`manuals/pdfs/`** — 23 official PDF manuals + Korg minilogue's official plain-text MIDI implementation (102.59 MB total, SHA-256 verified in `manuals/manifest.json`).
- **`manuals/searchable/`** — Cleaned, page-indexed Markdown versions of every manual, plus curated `quick-reference.md` sheets for fast lookup and grounded advisor retrieval.
- **`bridge/`** — Pure-Python stdlib local bridge (`ThreadingHTTPServer` + thread-safe UDP `AbletonOSC` + shadow rig + Whisper STT + drum-to-MIDI):
  - `bridge/server.py` — Unified HTTP server serving `web/` and `/api/status`, `/api/ableton/state`, `/api/ableton/setup-rig`, `/api/ableton/track`, `/api/ableton/transport`, `/api/command`, `/api/ptt`, `/api/drum-capture`, `/api/ask`
  - `bridge/ableton_session.py` — Thread-safe 2-way Ableton Live state manager, shadow rig (runs cleanly even when Ableton is closed), 1-click 9-track Model 12 + MIDI auto-builder (`Monitor = OFF` on Ch 1–10), and recording presets
  - `bridge/osc_client.py` — Thread-safe stdlib OSC 1.0 codec and `AbletonOSC` UDP client (`127.0.0.1:11000` / reply `11001`) with stale-packet filtering
  - `bridge/intents.py` — Deterministic, non-destructive voice command parser + safety guardrails (`+48V` and delete blocks), including track setup, scenes, stop all clips, session record, tap tempo, loop, undo, and monitoring state
  - `bridge/ptt_whisper.py` — 16 kHz WAV close-talk RMS metering, non-Model-12 USB mic preference, and local `mlx-whisper` / `whisper.cpp` / `faster-whisper` transcription
  - `bridge/drum_capture.py` — Beatbox / doumbek WAV onset detector & Kick (`36`) / Snare (`38`) / Hat (`42`) classifier + editable step-grid clip builder → Ableton Drum Rack clip
  - `bridge/advisor.py` — Grounded Technical Reference & Signal-Chain Advisor (`OpenClaw · Gemini Helium` with deterministic local fallback)
- **`web/`** — Tactile pro-audio console (zero-build static HTML/CSS/JS, Ableton Live 12 Dark aesthetic):
  - **`SESSION` (default view):** 1-click **Build / Sync 9 Ableton Tracks**, recording presets (*Full Band*, *Vocal + Guitar*, *Synths + Keys*, *Print Loops & FX*, *Beatbox → Drums*, *Disarm All*), full channel strips with inline rename, 4-scene clip launch/record slots, `IN / AUTO / OFF` monitor toggles, calibrated vertical dB faders, animated stereo meters, square `M` / `S` / `R` switches, plus clickable Drum Rack step sequencer / mic beatbox capture, Korg minilogue rotary CC encoders, and BOSS RC-500 loop pads
  - **`HUD`:** Large stand-back beat ring, BPM readout, transport, track arm matrix, and RC-500 dual loop rings
  - **`PATCH`:** Filterable audio/MIDI signal-chain schematic (`MIDI CLOCK`, `SUB LOOPER`, `AUX 1 PEDALS`, `CC / AUTO`, `DIRECT AUDIO`)
  - **`MANUALS`:** Instant search across **929 indexed manual chunks** + Technical Reference & Signal-Chain Advisor + anti-feedback checklists + MIDI channel map
  - **Slide-Over `I/O` Drawer:** Isolated 3rd command mic picker, live RMS dBFS gate meter, `"studio"` hands-free wake-word mode, hold-to-talk PTT (`V` key), Voice Command Lab, and Web MIDI port controls
- **`scripts/install_mac.sh` & `Start Studio Rig.command`** — Turnkey Apple Silicon installer (`AbletonOSC`, `.venv`, `mlx-whisper`) and double-clickable launcher that opens the console in Chrome app mode.
- **`openclaw/`** — Non-personified OpenClaw agent registration (`openclaw/register_agent.py`) targeting `google/gemini-4-helium`.
- **`docs/`** — Deep-dive guides (`architecture.md`, `signal-chain.md`, `gear-inventory.md`, SVG diagrams).
- **`tools/`** — Reproducible `fetch_manuals.py` and `extract_manuals.py` scripts.
- **`ableton/`** — Setup notes for TASCAM Model 12 + `AbletonOSC`.

## Quick Start (Adam's M1 iMac)

### 1. One-Click Install (No Manual Setup)

Either send/double-click **`Install Studio Rig.command`**, **or** run this one-liner in Terminal:

```bash
curl -fsSL https://raw.githubusercontent.com/bennfoxx/studio-rig-ai/main/scripts/bootstrap_imac.sh | bash
```

This clones `studio-rig-ai` to `~/studio-rig-ai`, installs **`AbletonOSC`** into `~/Music/Ableton/User Library/Remote Scripts/AbletonOSC`, creates `.venv` with `mlx-whisper` (Apple Silicon Metal STT), checks for Chrome/Brave/Edge/Arc (required for Web MIDI — Safari does not support Web MIDI), and places **`Start Studio Rig.command`** on the Desktop.

### Automatic Updates

- **On launch:** Every time **`Start Studio Rig.command`** opens (with Wi-Fi online and no local tracked edits), it safely fast-forward pulls the latest commits from `bennfoxx/studio-rig-ai` before launching Chrome.
- **Mid-session:** Click **`UPD`** in the top-right console bar to pull the latest pushed changes live (`bridge/*.py` updates auto-restart and reload the window).

### 2. Configure Ableton Live Once (`Cmd + ,`)

- **Audio:** Input & Output Device = **`Model 12`** · Sample Rate = **`48000 Hz`** · Buffer = **`128 samples`** · Enable Inputs `1–7`, `9/10`, `11/12`.
- **Link, Tempo & MIDI:** Control Surface = **`AbletonOSC`** (Input/Output = `None`). Turn **`Sync = ON`** only on MIDI *Outputs* feeding `FA-08`, `minilogue`, and `RC-500`.
- **Keep TASCAM Model 12 in normal `LIVE` mixer mode** — do *not* enable `DAW CONTROL` (MCU) mode while tracking, or Channels 3–10 analog monitoring will be muted.

### 3. Double-Click Launch & Build Your 9 Tracks

1. Double-click **`Start Studio Rig.command`** — it auto-pulls updates, ensures `AbletonOSC` is installed, automatically launches **Ableton Live** if closed, starts `bridge.server` (`http://127.0.0.1:8765`), and opens Chrome in app mode.
2. Confirm the top-left badge switches to green **`ABLETON 1:1 LIVE`**. If it reads **`ABLETON OFFLINE`**, use the inline diagnostics banner (`OPEN ABLETON`, `INSTALL / REPAIR ABLETONOSC`, `TEST LINK`).
3. Click **`NEW SESSION`** to start a fresh 9-track Model 12 session (or **`APPLY MODEL 12 9-TRACK RIG`** to non-destructively align the current Live Set). Save the template as `StudioRig_Template.als`.

### Troubleshooting Directly from Terminal / Antigravity on the M1 iMac

```bash
cd ~/studio-rig-ai
.venv/bin/python -m bridge.ableton_installer --doctor       # Full Ableton + OSC + Model 12 USB probe
.venv/bin/python -m bridge.ableton_installer --install      # Install / repair AbletonOSC
.venv/bin/python -m bridge.ableton_installer --launch       # Open Ableton Live & wait for UDP 11000
.venv/bin/python -m bridge.ableton_installer --new-session  # Build fresh 9-track session + 4 scenes
```

### Manual Server Launch (Development / Dry Run)

```bash
python3 -m bridge.server --host 127.0.0.1 --port 8765 [--dry-run]
```

## 3-Mic Studio Layout (Isolation Rule)

- **2 Dynamic Studio Mics on TASCAM Model 12 (`+48V` OFF):**
  - `Ch 6`: **Mic 1 / Shure SM58** (vocals & vocal beatbox)
  - `Ch 7`: **Mic 2 / Shure SM57** (guitar amp cabinet or Meinl doumbek; keep `LOW CUT` OFF on doumbek)
- **3rd Dedicated Command Mic (Isolated from Mixer & Monitors):**
  - Plug a dedicated USB mic or 1-channel USB interface (e.g. Focusrite Scarlett Solo, Shure MVX2U, or Vocaster) directly into the M1 iMac, or use the iMac's built-in mic for Push-to-Talk (`V` key).
  - Never route the command mic into the Model 12 or monitor it through studio speakers; the **I/O** drawer enforces `autoGainControl: false`, `echoCancellation: false`, zero speaker loopback, and a close-talk RMS dBFS gate + `"studio, ..."` wake-word filter.

## Refresh Manuals & Search Index

```bash
python3 tools/fetch_manuals.py
python3 tools/extract_manuals.py
```

## Hardware Quick Checklist Before First Jam

1. **Keep `PHANTOM +48V` permanently OFF** on both the TASCAM Model 12 and BOSS RC-500 — all studio mics are dynamic **Shure SM58 / SM57**.
2. **FX Send / Looper Return (`Ch 9/10`):** Patch external pedals / looper return back into **`Ch 9/10`**, set `MENU → MIXER → AUX1 SEND → POST FADER` (do **not** plug into `AUX 2`, which disables Model 12's internal Reverb/Delay), keep `AUX 1` Master around 9–10 o'clock, and **keep both `Ch 9/10 SUB = OFF` and `Ch 9/10 AUX 1 = 0`** (plus `SUB Master MAIN = OFF`).
3. **Roland Piano (`Ch 1`) & Casio Keyboard (`Ch 2`):** Set FA-08 `USB Driver = GENERIC` for zero-driver USB-MIDI on Apple Silicon, and check the Casio ToneBank rear tuning knob (`A4 = 442 Hz` factory center on CT-660).
4. **Line 6 POD:** Leave off the mixer if unused so every channel matches the clean 9-track map.
