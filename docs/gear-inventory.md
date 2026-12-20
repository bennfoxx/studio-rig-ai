# Studio Gear Inventory & Photo Verification

Inventory compiled from Adam's studio photos, the signal-chain diagrams (`docs/diagrams/universal-signal-chain.svg` & `current-signal-chain.svg`), and confirmed user notes.

## Core Rig (Confirmed)

| Gear | Role | Audio Patch | MIDI Patch | Docs Status |
|---|---|---|---|---|
| **TASCAM Model 12** | Central mixer, 12-in / 10-out USB audio interface (24-bit / 48 kHz), SD recorder, MCU DAW controller | Direct USB-C to M1 Mac Mini; `+48V` **OFF**; `AUX 1` = `POST FADER` | USB-C (MCU) + 5-pin DIN OUT (to Casio) | 6 official PDFs downloaded & indexed |
| **BOSS RC-500 Loop Station** | Global stereo 2-track looper (`SUB → Ch 9/10`) | `SUB OUT L/R` → `INST IN A/B`; `OUT A/B` → `Ch 9/10` (`SUB` OFF!) | USB-MIDI (`RX CTL CH = 14`, `SYNC CLOCK = USB`) | 2 official PDFs downloaded & indexed |
| **Roland FA-08** | 88-key workstation: 16-track sequencer, drums, SuperNATURAL & PCM presets, sampler pads | `MAIN OUT L/R` → `Ch 7/8` | USB-MIDI (`USB Driver = GENERIC`; Ch 1, 2, 10) | 7 official PDFs downloaded & indexed |
| **Korg minilogue** (original silver 4-voice) | Polyphonic analog synth, 16-step motion sequencer, delay | Mono 1/4" OUT → `Ch 4` | USB-MIDI (`Ch 3`) | 3 official PDFs + MIDI `.txt` indexed |
| **Casio ToneBank (465 Sound PCM)** | Vintage late-80s PCM keys & percussion (`CT-650` / `CT-660` / `CT-655` family — exact badge TBD) | Mono 1/4" OUT → `Ch 5` | 5-pin DIN MIDI IN from Model 12 (`Ch 4`) | All 3 sibling PDFs stored (`CT-660` OCR-indexed) |
| **Shure SM58 & SM57 Dynamic Mics (2x on Model 12)** | Studio music mics are passive moving-coil dynamics (`+48V` stays **OFF**!) | **SM58** → `Ch 1` XLR (vocals / beatbox); **SM57** → `Ch 2` (guitar cab / Meinl doumbek) | N/A | Official Shure SM58 & SM57 PDFs indexed |
| **3rd Dedicated Command Mic (Isolated from Model 12)** | Hands-Free (`"studio, ..."`) + Push-to-Talk voice control with zero speaker/mixer feedback | Direct to **M1 Mac Mini** via small 1-ch USB interface (e.g., Scarlett / Shure MVX2U / Vocaster) or USB mic (**never** patched to Model 12 or monitors!) | Drives `bridge.server` (`autoGainControl: false` + close-talk RMS gate) | Configured in `Hands-Free & PTT` tab |
| **M1 Mac Mini** | Host DAW running Ableton Live, `bridge.server` (`AbletonOSC` + Web MIDI), local Apple Silicon `mlx-whisper`, OpenClaw Gemini Helium advisor | Direct USB-C from Model 12 + isolated 3rd Command Mic USB input | Powered USB hub to FA-08, RC-500, minilogue | Ableton + AbletonOSC ref included |

## Additional Instruments, Pedals & Optional Gear

| Gear | Status / Patch Plan | Notes / Next-Session Info |
|---|---|---|
| **Global External Pedal FX Chain** | **`AUX OUTPUT 1` (`POST FADER`) → Pedals → `Ch 6` Return** (`Ch 6 AUX 1` knob = `0`!) | Pedal list coming next visit! Visually spotted so far: silver **MXR 6-Band EQ**, wah/volume treadle, red single-knob pedal, purple pedal, cream 3-knob pedal, blue oval-switch pedal, light-blue 4-knob pedal, mini white pedal, black 4-knob pedal. Can split pedals between **Guitar front-end (`Ch 2`)**, **Channel Inserts (`INSERT 1/2`)**, and **Global FX Loop (`AUX 1 → Ch 6`)**! |
| **Electric Guitar (PRS SE Mira, blue) + 2nd Blue Guitar** | `Ch 2` (either direct front-end pedals w/ `INST` ON, or guitar amp miked by **Shure SM57**) | Miking a real amp with an SM57 (or using Ableton Amp/Cab) sounds way better than direct raw drive pedals. |
| **Electric Bass** | `Ch 3` (`INST` ON for passive pickups) | Can also tap into Global Pedal FX (`AUX 1`) or RC-500 Looper (`SUB`). |
| **Meinl Goblet Drum / Doumbek** | Acoustic — capture via **Shure SM57** (keep `LOW CUT` OFF for deep *doum* bass) | Awesome candidate for live looping (`SUB`) or converting rhythms straight into Ableton Drum Rack! |
| **Line 6 POD** *(shelved / optional)* | **Not patched into mixer** (frees `Ch 6` for Global Pedal FX Return!) | Only pull off the shelf if jamming computer-free with electric guitar overdrive *direct* into PA speakers with no guitar amp (place inline at the end of `Ch 2` strictly as an amp/cab simulator). |
