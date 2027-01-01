# Studio Rig AI — Local Agent Guide (`AGENTS.md`)

Applies to any coding agent (including Antigravity running directly on the **M1 iMac**) operating inside `studio-rig-ai`.

## 1. Hardware Channel Map (TASCAM Model 12 + Ableton Live)

| Ableton Track Index | Track Name | Model 12 Input | Kind | Default Monitor | Bus / Safety Rule |
|---:|---|---|---|---|---|
| `0` | `1 Roland Piano` | `Ext. In 1` | Audio | `OFF` (2) | FA-08 USB-MIDI `GENERIC`, Sync `SLAVE` |
| `1` | `2 Casio Keyboard` | `Ext. In 2` | Audio | `OFF` (2) | Verify `A4 = 440 Hz` (factory `442 Hz`) |
| `2` | `3 Korg minilogue` | `Ext. In 3` | Audio | `OFF` (2) | MIDI Ch `3`, Clock `AUTO (USB)` |
| `3` | `4 Guitar` | `Ext. In 4` | Audio | `OFF` (2) | Direct monitoring via Model 12 |
| `4` | `5 Bass` | `Ext. In 5` | Audio | `OFF` (2) | Direct monitoring via Model 12 |
| `5` | `6 Mic 1` | `Ext. In 6` | Audio | `OFF` (2) | Shure SM58 dynamic (`+48V` OFF) |
| `6` | `7 Mic 2` | `Ext. In 7` | Audio | `OFF` (2) | Shure SM57 dynamic (`+48V` OFF, mono/L) |
| `7` | `9/10 FX Send` | `Ext. In 9/10` | Audio | `OFF` (2) | **`SUB = OFF` & `AUX 1 = 0` locked** |
| `8` | `9 Drum Rack MIDI` | `All Ins` | MIDI | `AUTO` (1) | Target for beatbox/doumbek clip capture |

## 2. Critical Hardware Safety Locks
- **Model 12 MUST stay in normal `LIVE` mixer mode** (never `DAW CONTROL`/MCU mode during tracking — MCU mutes analog monitoring on Ch 3–10).
- **Keep `PHANTOM +48V` OFF** on both the TASCAM Model 12 and BOSS RC-500 (dynamic SM58/SM57 mics).
- **Keep `Ch 9/10 SUB = OFF`, `Ch 9/10 AUX 1 = 0`, and `SUB Master MAIN = OFF`** to prevent feedback loops.
- **Direct USB-C** from Model 12 to the M1 iMac (`48,000 Hz`, `128 samples`, inputs `1–7`, `9/10`, `11/12` enabled).

## 3. Instant Diagnostic & Auto-Setup Commands (Run on M1 iMac)

Always run inside the repo root with `.venv/bin/python` (fallback `python3`):

```bash
# 1. Full JSON diagnostics (Ableton app, AbletonOSC, UDP 11000, logs, Model 12 CoreAudio/USB)
.venv/bin/python -m bridge.ableton_installer --doctor

# 2. Install or repair AbletonOSC Remote Script (User Library + Library.cfg + app bundle)
.venv/bin/python -m bridge.ableton_installer --install

# 3. Auto-launch Ableton Live and wait for AbletonOSC UDP 11000
.venv/bin/python -m bridge.ableton_installer --launch

# 4. Launch Ableton if closed and build a brand-new 9-track Model 12 session + 4 scenes
.venv/bin/python -m bridge.ableton_installer --new-session
# (Add --force only after confirming clearing existing clips)
```

### Key Local Paths on macOS
- Default Remote Script dir: `~/Music/Ableton/User Library/Remote Scripts/AbletonOSC/`
- AbletonOSC runtime log: `~/Music/Ableton/User Library/Remote Scripts/AbletonOSC/logs/abletonosc.log`
- Ableton Live log: `~/Library/Preferences/Ableton/Live */Log.txt`
- Local Bridge Console: `http://127.0.0.1:8765` (UDP `11000` -> AbletonOSC, UDP `11001` <- replies)

### Ableton Live Settings (`Cmd + ,`) Checklist
1. **Audio:** Input & Output Device = `Model 12`, Sample Rate = `48000 Hz`, Buffer = `128`.
2. **Link, Tempo & MIDI:** Control Surface = `AbletonOSC` (Input = `None`, Output = `None`).
3. Verify bottom status bar shows: `AbletonOSC: Listening for OSC on port 11000`.

## 4. Public Repo & DLP Rules
- **Never commit** `/Users/...` home paths, emails, API keys, tokens, or private LAN/Tailscale IPs.
- Keep `bridge/*.py` pure Python stdlib (no required third-party deps beyond optional `mlx-whisper` and dev `pytest`).
- Run tests before pushing: `.venv/bin/pytest -v && node --check web/app.js`.
- Note on `AbletonOSC` wire protocol: never put `track.volume`, `track.arm`, or `track.output_meter_left`/`right` in `/live/song/get/track_data` (`track.volume` lives on `mixer_device.volume`, `track.arm` crashes on Group tracks, and output meters crash on MIDI tracks with `has_audio_output == False`).
