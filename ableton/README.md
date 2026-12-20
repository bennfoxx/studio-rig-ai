# Ableton Live + AbletonOSC + TASCAM Model 12 Integration

This folder will hold the Ableton Live set template instructions, Remote Script configuration, and Python/Node bridge scripts once Adam's M1 Mac Mini rig is cabled up.

## Planned Components

1. **TASCAM Model 12 Audio & Control Surface Setup**
   - Connect Model 12 via USB to the M1 Mac Mini.
   - Select **Model 12** as Ableton Live Audio Input & Output Device (`24-bit / 48 kHz`).
   - Enable Inputs `1/2`, `3/4`, `5/6`, `7/8`, `9/10`, and `11/12` (MAIN MIX L/R stereo bus) as needed.
   - Optional **DAW Control Mode** (`MCU` / Mackie Control Universal): gives physical faders, Mute, Solo, Rec Arm, Transport, and Jog wheel control over Ableton Live. *(Note: Model 12 must NOT be left in pure MIDI DAW-control conflict if you want analog SUB routing for the RC-500 — check `manuals/searchable/tascam-model-12/model-12_daw_control_manual_vc.md`!)*

2. **AbletonOSC Remote Script (`ideoforms/AbletonOSC`)**
   - Install `AbletonOSC` into `~/Music/Ableton/User Library/Remote Scripts/AbletonOSC`.
   - Select `AbletonOSC` under **Settings → Link, Tempo & MIDI → Control Surface**.
   - Listens on UDP port `11000`, replies on UDP port `11001`.
   - Lets our local bridge create/rename/arm tracks, set BPM (`130`), launch scenes, toggle metronome, start recording, and inject MIDI drum notes straight into a Drum Rack clip!

3. **Local Voice / Web MIDI Bridge (`bridge/`) — Next Phase**
   - Exposes a tiny WebSocket server (`ws://127.0.0.1:8765`) so the browser app (`web/index.html`) can talk to Ableton Live over OSC while also sending direct hardware MIDI via **Web MIDI** (Chrome / Edge).
   - Accepts voice intents parsed by local Apple Silicon Whisper (`mlx-whisper` / `whisper.cpp`) + deterministic intent grammar (fast, zero cloud latency, no hallucinations on studio commands!).
