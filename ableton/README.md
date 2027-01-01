# Ableton Live + AbletonOSC + TASCAM Model 12 Integration

Setup notes for Adam's **M1 iMac** connected to his **TASCAM Model 12** and **Ableton Live**.

## 1. TASCAM Model 12 Audio & Mixer Mode (CRITICAL)

- Connect the Model 12 USB-C cable **directly** to an M1 iMac port (do not route audio through a USB hub).
- Select **Model 12** as Ableton Live Audio Input & Output Device (`24-bit / 48,000 Hz`, buffer **`128 samples`** for tracking).
- Enable Mono Inputs `1–7` and Stereo Inputs `9/10` and `11/12` (MAIN MIX L/R).
- **Keep the Model 12 in normal `LIVE` mixer mode while tracking!** Per `manuals/searchable/tascam-model-12/model-12_daw_control_manual_vc.md`, enabling `DAW CONTROL` (MCU) mode mutes live analog monitoring on **Channels 3–10** (only Ch 1–2 remain audible). Use the `studio-rig-ai` web console + `AbletonOSC` for faders, arming, clips, and transport instead.

## 2. AbletonOSC Remote Script (`ideoforms/AbletonOSC`)

Running `./scripts/install_mac.sh` installs `AbletonOSC` automatically into:
`~/Music/Ableton/User Library/Remote Scripts/AbletonOSC`

In Ableton Live → **Settings (`Cmd + ,`) → Link, Tempo & MIDI**:
- Select **`AbletonOSC`** under **Control Surface** (leave Input/Output as `None`).
- Listens on UDP port `11000`, sends replies on UDP port `11001`.
- Enable `Sync = ON` only on outgoing MIDI ports feeding the FA-08, minilogue, and RC-500.

## 3. One-Click 9-Track Setup & Template Creation

1. Double-click **`Start Studio Rig.command`** to launch `bridge.server` (`http://127.0.0.1:8765`) and Chrome in app mode.
2. Once the top-left badge reads **`ABLETON LIVE`**, click **`BUILD / SYNC 9 ABLETON TRACKS`**.
   - Non-destructively creates/aligns Tracks `0–8` (`1 Roland Piano`, `2 Casio Keyboard`, `3 Korg minilogue`, `4 Guitar`, `5 Bass`, `6 Mic 1`, `7 Mic 2`, `9/10 FX Send`, and `9 Drum Rack MIDI`).
   - Colors tracks, routes `Ext. In 1..7`, `9/10`, sets unity gain (`0.85` ≈ `0.0 dB`), and sets **`Monitor = OFF`** (`current_monitoring_state = 2`) on all Model 12 audio tracks so there is zero phasey double-monitoring.
3. Save the resulting Live Set in Ableton as **`StudioRig_Template.als`** (or set it as your default Live Set).

## 4. Bridge HTTP API (`bridge/server.py`)

| Endpoint | Method | Purpose |
|---|---|---|
| `/api/status` | `GET` | OSC ping, local Whisper STT backends, audio inputs, OpenClaw probe |
| `/api/ableton/state` | `GET` | Live 2-way snapshot of song transport, scenes, tracks, panning, meters, routing, monitoring, and clip slots |
| `/api/ableton/diagnostics` | `GET` | Non-destructive Ableton Live + `AbletonOSC` + UDP `11000` + log diagnostics (`?hardware=1` adds USB/CoreAudio) |
| `/api/ableton/install-osc` | `POST` | Download/repair upstream `AbletonOSC` into User Library, custom `Library.cfg`, and writable app bundle |
| `/api/ableton/test` | `POST` | Send `/live/test` + `/live/application/get/version` to verify 2-way OSC link |
| `/api/ableton/launch` | `POST` | Auto-install `AbletonOSC` if missing, open Ableton Live, and wait for UDP `11000` |
| `/api/ableton/new-session` | `POST` | Launch Ableton if closed and build a fresh 9-track Model 12 session + 4 named scenes (with clip-clear confirm) |
| `/api/ableton/setup-rig` | `POST` | Build/align 9 Model 12 + MIDI tracks (`mode: "setup"`) or apply arming preset (`mode: "preset"`) |
| `/api/ableton/track` | `POST` | Update `arm`, `mute`, `solo`, `volume`, `panning`, `monitoring_state`, `input_routing_type`, `input_routing_channel`, `name`, `stop_clips`, `duplicate`, `delete`, or create audio/MIDI tracks |
| `/api/ableton/transport` | `POST` | `play`, `stop`, `arrangement_record`, `session_record`, `metronome`, `loop`, `set_tempo`, `tap_tempo`, `undo`, `redo`, `capture_midi`, `stop_all_clips`, `set_count_in`, `fire_scene`, `create_scene`, `rename_scene`, `fire_clip`, `stop_clip`, `delete_clip` |
| `/api/command` | `POST` | Deterministic natural-language command execution (OSC + MIDI + pipeline actions) |
| `/api/ptt` | `POST` | RMS-gated close-talk WAV transcription (`mlx-whisper` + fallback) and command execution |
| `/api/drum-capture` | `POST` | Beatbox/doumbek WAV onset-to-MIDI, demo beat, or custom step-grid `notes` pushed to Track 9 |
| `/api/ask` | `POST` | Grounded technical reference advisor backed by 929 manual chunks |
