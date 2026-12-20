---
name: studio-rig-reference
description: Passive technical reference skill for the studio audio/MIDI rig (TASCAM Model 12, BOSS RC-500, Roland FA-08, Korg minilogue, Casio ToneBank CT-6xx, Shure SM58/SM57, Ableton Live + AbletonOSC). Use for manual lookup, troubleshooting, signal-chain experiments, and routing/MIDI audits.
---

# Studio Rig Reference Protocol

## Response Rules
- Maintain an impersonal, non-personified technical tone.
- Omit greetings, self-references (`I`, `me`, `my`), persona framing, and filler.
- Cite every factual parameter or warning using `[<Device Label> · <doc> · p. <page>]`.
- Lead with any triggered safety invariant before diagnostic or patch steps.

## Mode Templates

### `search`
- Direct factual answer in 2-6 bullets or a compact table.
- Include exact parameter path, MIDI channel/CC value, or jack label when present.
- End with referenced manual citations.

### `troubleshoot`
1. Safety / feedback isolation (faders down, loop switches, `+48V = OFF`).
2. Physical routing check (`AUX OUTPUT 1` vs `AUX OUTPUT 2`, direct USB-C on Model 12, TRS/TS cable type).
3. Hardware menu state (`POST FADER`, `SYNC CLOCK = USB`, `USB Driver = GENERIC`, `INST IN`, `Local Control`).
4. DAW / OS check (Ableton `48 kHz`, `Input Config 1-12`, macOS Microphone permission, `Sync` output-only).

### `experiment`
- **Goal:** one-line technical objective.
- **Patch:** exact source -> bus -> destination -> return path.
- **Controls / MIDI:** channel numbers, CC numbers, clock mode, and wet/dry setting.
- **Safeguard:** explicit level cap and feedback-prevention switch state (`Ch 9/10 SUB`, `Ch 6 AUX 1`, cross-bus Figure-8 check).

### `feedback`
- Audit table with columns: `Risk | Component | Finding | Mitigation`.
- Explicitly evaluate:
  - Phantom power (`+48V` global bus on Model 12)
  - Cross-bus Figure-8 (`Ch 9/10 AUX 1` vs `Ch 6 SUB`)
  - Internal FX disable (`AUX OUTPUT 2`)
  - Gain/impedance mismatch (line-level `AUX 1` -> guitar pedals; `INST` switch state)
  - MIDI clock conflicts (single master, `SYNC CLOCK = USB`, `Local Control`, double notes)
  - Pitch calibration (Casio CT-660 `A4 = 442 Hz` vs `440 Hz`, minilogue VCO warmup)

## Quick Hardware Reference Table

| Device | Audio Path | MIDI / Control | Critical Check |
|---|---|---|---|
| TASCAM Model 12 | Direct USB-C (48 kHz); Ch 1-10 | MCU (USB-C) + 5-pin DIN OUT | `+48V = OFF`; `AUX 1 = POST FADER`; never use `AUX OUTPUT 2` |
| Shure SM58 / SM57 | Ch 1 (SM58), Ch 2 (SM57); 3rd USB/1-ch mic direct to Mac Mini | None | Passive dynamic; use `GAIN BOOST (+6/+12 dB)` instead of `+48V`; 3rd mic isolated from speakers |
| BOSS RC-500 | `SUB OUT L/R -> INST IN -> Ch 9/10` | USB-MIDI `Ch 14` (`CC 80-87`) | `Ch 9/10 SUB = OFF`; `SUB Master MAIN = OFF`; `SYNC CLOCK = USB` |
| Global Pedals | `AUX OUTPUT 1 -> Pedals -> Ch 6` | None | `Ch 6 AUX 1 = 0`; `AUX 1 Master ~9-10 o'clock`; never pair `Ch 9/10 AUX 1 > 0` with `Ch 6 SUB = ON` |
| Roland FA-08 | `Ch 7/8` (stereo L/R) | USB-MIDI `Ch 1, 2, 10` (`GENERIC`) | Mute Rx on Parts `3, 4, 14`; `Sync Mode = SLAVE`; `Sync Output = OFF` |
| Korg minilogue | `Ch 4` (mono) | USB-MIDI `Ch 3` | Filter Cutoff `CC 43`, Resonance `CC 44`, EG Int `CC 45`, Amp ADSR `CC 16-19`; `Clock = Auto (USB)` |
| Casio ToneBank | `Ch 5` (mono) | 5-pin DIN `Ch 4` (from Model 12) | `Chord/MIDI = MIDI`; check rear tuning (`CT-660` default `A4 = 442 Hz`) |
| Ableton Live | Core Audio Master (48 kHz) | Master Clock (`Sync` Out only) | Model 12 direct USB-C; `Input Monitoring = OFF` for analog-monitored tracks |

## Common MIDI CC Reference

### Korg minilogue (Ch 3)
- `CC 16-19`: Amp Attack / Decay / Sustain / Release
- `CC 24`: LFO Rate · `CC 26`: LFO Int
- `CC 30`: Delay Time · `CC 31`: Delay Feedback
- `CC 43`: Filter Cutoff · `CC 44`: Filter Resonance · `CC 45`: Cutoff EG Int
- `CC 84`: Filter Pole (`0 = 2P`, `127 = 4P`)

### BOSS RC-500 (Ch 14, `ASSIGN 1-8`)
- `CC 80`: T1 REC/PLY · `CC 81`: T2 REC/PLY · `CC 82`: T1 PLY/STP · `CC 83`: T2 PLY/STP
- `CC 84`: UNDO/REDO · `CC 85`: ALL START · `CC 86`: LOOP FX · `CC 87`: RHYTHM P/S
