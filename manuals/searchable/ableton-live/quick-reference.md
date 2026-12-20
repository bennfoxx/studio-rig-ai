# Ableton Live + AbletonOSC — Quick Reference

## Audio Interface & Routing Setup (TASCAM Model 12)

- **Audio Device:** Select `Model 12` for both Input and Output on macOS Core Audio (class-compliant, no driver required on Apple Silicon for standard stereo/multitrack; install TASCAM Settings Panel if needed for firmware updates/buffer tuning).
- **Sample Rate:** Match Ableton Live to **48,000 Hz** (matches Model 12 native 24-bit/48 kHz interface clock).
- **Buffer Size:** Start at **128 samples** (~5–7 ms round-trip on M1 Mac Mini) when tracking live; raise to **256–512 samples** during heavy plugin mixing.
- **Channel Map (Model 12 USB → Ableton Live External In):**
  - `Ext. In 1`: Ch 1 — Shure SM58 Dynamic Mic (Vocals / Voice Commands / Beatbox; `+48V` OFF)
  - `Ext. In 2`: Ch 2 — Guitar (front-end pedals w/ `INST` ON, or Shure SM57 on Guitar Amp / Doumbek)
  - `Ext. In 3`: Ch 3 — Electric Bass (`INST` ON if passive)
  - `Ext. In 4`: Ch 4 — Korg minilogue (mono)
  - `Ext. In 5`: Ch 5 — Casio ToneBank CT-6xx (mono)
  - `Ext. In 6`: Ch 6 — **Global External Pedal FX Return** (fed by `AUX OUTPUT 1` set to `POST FADER`!)
  - `Ext. In 7/8`: Ch 7/8 Stereo — Roland FA-08 L/R
  - `Ext. In 9/10`: Ch 9/10 Stereo — BOSS RC-500 Loop Station Return (`SUB` button OFF!)
  - `Ext. In 11/12`: Model 12 MAIN MIX L/R

## Ableton Live MIDI Sync & Remote Control

- **Master Clock Recommendation:** Make **Ableton Live** the **MIDI Clock Master** (`Sync = ON` on the MIDI Output port feeding the Roland FA-08, BOSS RC-500, and Korg minilogue). Keep `Sync` **OFF** on incoming hardware ports so clocks never loop.
- **Control Surface (`AbletonOSC`):**
  - Install path: `~/Music/Ableton/User Library/Remote Scripts/AbletonOSC`
  - Listen port: `UDP 11000` · Reply port: `UDP 11001`
  - Core OSC endpoints for voice/web automation:
    - `/live/song/set/tempo 130.0` — Set project BPM
    - `/live/song/set/metronome 1` — Enable/disable click
    - `/live/song/start_playing` / `/live/song/stop_playing` — Transport
    - `/live/song/set/record_mode 1` — Arrangement record
    - `/live/track/set/arm <track_idx> 1` — Arm track for recording
    - `/live/track/set/mute <track_idx> 0` — Unmute track
    - `/live/track/set/volume <track_idx> <0.0..1.0>` — Fader level
    - `/live/clip_slot/fire <track_idx> <scene_idx>` — Trigger clip
    - `/live/clip_slot/create_clip <track_idx> <scene_idx> <beats>` — Create empty MIDI clip
    - `/live/clip/add/notes <track_idx> <scene_idx> <pitch> <start> <dur> <vel> <mute> ...` — Write drum/synth pattern straight into a clip!
    - `/live/song/capture_midi` — Retroactively capture MIDI notes played without hitting record
- **TASCAM Model 12 DAW Control (MCU):**
  - On Model 12: `MENU → DAW CONTROL → Ableton Live` (Mackie Control emulation).
  - In Ableton: **Control Surface** = `MackieControl`, Input/Output = Model 12 DAW Control MIDI ports.
  - Note: Check `model-12_daw_control_manual_vc.md` for exact Ableton button mappings (REC, MUTE, SOLO, Transport, Bank switching).

## Turning a Mic-Recorded Beatbox / Drum Idea into Ableton Drums

Two reliable pipelines on an M1 Mac Mini:
1. **Built-in Ableton (zero extra code):** Record beatbox/hand drum (e.g., Meinl doumbek) onto Ch 1 → right-click clip → **Convert Drums to New MIDI Track** (fast offline extraction to Kick/Snare/Hat Drum Rack!).
2. **Automated AI / Voice Pipeline (Phase 3):** Record 2–4 bars on Ch 1 → run local onset/drum classifier (`librosa` energy bands + spectral centroid, or `Demucs`/beat-tracking model on M1 GPU) → quantize hits to 16th notes at project BPM → push notes directly into a loaded Drum Rack clip via `/live/clip/add/notes`.
