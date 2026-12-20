# Studio Gear Inventory & Photo Verification

Inventory compiled from Adam's studio photos, the baseline signal-chain diagram (`docs/diagrams/current-signal-chain.svg`), and user notes. Items marked **Verify** should be checked physically on the hardware before finalizing patch cables or MIDI channels.

## Core Rig (Confirmed)

| Gear | Role | Audio I/O | MIDI I/O | Docs Status |
|---|---|---|---|---|
| **TASCAM Model 12** | Central mixer, 12-in / 10-out USB audio interface (24-bit / 48 kHz), SD recorder, MCU/HUI DAW controller | Ch 1–6 mono XLR/TRS/Inst combo; Ch 7/8 & 9/10 stereo line; MAIN, SUB, AUX 1, AUX 2, Phones 1 & 2 | 5-pin DIN MIDI IN & OUT + USB-MIDI | Official manuals downloaded & indexed |
| **BOSS RC-500 Loop Station** | Global stereo 2-track phrase looper fed from `SUB` and returned clean into `Ch 9/10` | Stereo Inst IN A/B + XLR Mic IN (+48V); Stereo OUT A/B | 3.5 mm TRS MIDI IN & OUT (Type A) + USB-MIDI | Official manuals downloaded & indexed |
| **Roland FA-08** | 88-key workstation: onboard 16-track sequencer, drums, SuperNATURAL & PCM presets, sampler pads | Stereo MAIN OUT L/R, SUB OUT, Audio IN | 5-pin DIN MIDI IN & OUT + USB-MIDI | Official manuals downloaded & indexed |
| **Korg minilogue** (original silver 4-voice) | Polyphonic analog synth, 16-step motion sequencer, delay | Mono 1/4" OUT, Audio IN, Sync IN/OUT | 5-pin DIN MIDI IN & OUT + USB-MIDI | Official manuals + MIDI `.txt` downloaded & indexed |
| **M1 Mac Mini** | Host DAW running Ableton Live, Web MIDI/OSC bridge, voice command listener | USB-C/A to TASCAM Model 12 (core audio) | USB hub to gear / Model 12 MIDI | Ableton + AbletonOSC ref included |

## Additional Instruments & Sources (Seen in Photos / SVG)

| Gear | Evidence | Assigned Channel (Baseline SVG) | Notes / Action Needed |
|---|---|---|---|
| **Casio ToneBank (465 Sound PCM)** | Photo 1 (top tier of stand) + SVG (`Casio`) | Ch 5 (mono) | **Verify exact badge on right speaker grille** — visually consistent with `CT-650` / `CT-660` / `CT-655` family. All three manuals are stored in `manuals/pdfs/casio-tonebank/`. Confirm stereo vs mono out and 5-pin MIDI ports on rear. |
| **Line 6 POD** | SVG (`POD` on Ch 4–6) | Ch 6 (mono) | **Verify exact model** (POD 2.0, POD XT, POD HD, POD Go, POD Express, etc.) so we can pull its exact manual and MIDI CC chart. |
| **Vocal / Instrument Mic** | SVG (`Mic` on Ch 1) | Ch 1 | **Verify mic model** (dynamic vs condenser — only enable +48V phantom if condenser!). |
| **Electric Guitar (PRS SE Mira, blue)** | Photo 4 | Into pedalboard → Ch 2 (`Board`) | Check whether pedalboard feeds straight into Ch 2 (`INST` / Hi-Z) or via an amp/modeler. |
| **Electric Bass** | Photo 4 (wood/brown neck & body) | Ch 3 (`Bass`, `INST` / Hi-Z) | Confirm active vs passive pickups for Model 12 Ch 3 gain staging & `INST` button. |
| **Meinl Goblet Drum / Doumbek** | Photo 4 (floor, left) | Acoustic (via Ch 1 mic or dedicated perc mic) | Can be sampled directly into Ableton Drum Rack or FA-08 sampler pads. |
| **Second Electric Guitar (blue, leaning)** | Photo 4 (far right) | Backup / alternate guitar | Confirm if routed separately or swapped on pedalboard. |
| **Guitar Pedalboard** | Photo 2 (background) & Photo 4 | Ch 2 (`Board`) | **Verify exact pedals & order.** Visually spotted: wah/volume treadle, red single-knob pedal, purple pedal, cream 3-knob pedal, blue oval-switch pedal (Behringer-style), light-blue 4-knob pedal, silver MXR 6-Band EQ, mini white pedal, black 4-knob pedal. |
| **Sustain Pedal** | Photo 1 (resting on stand brace) | Roland FA-08 Pedal Jack | Check polarity switch if using third-party pedal. |

## Compute Note: M1 Mac Mini vs `imac-server`

- **M1 Mac Mini** (at Adam's studio desk): Best machine for **Ableton Live**, **TASCAM Model 12 USB audio**, **Web MIDI / AbletonOSC bridge**, and **on-device Apple Silicon speech-to-text** (`mlx-whisper` / `whisper.cpp` CoreML) with sub-second latency.
- **`imac-server`** (optional remote/LAN helper): Older Intel Kaby Lake hardware is **not** ideal for low-latency audio or heavy local LLM voice loops, but works great as a lightweight **host** for the static manual web app, session logs, backup archive, or async post-session tasks (e.g., transcribing/indexing recorded jams). See `docs/architecture.md` for full breakdown.
