# Korg minilogue (Original 4-Voice) — Quick Reference

Verified from `manuals/pdfs/korg-minilogue/minilogue_midi_implementation.txt` (Rev 1.10).

## Recommended Studio Defaults

- **Assigned Model 12 Channel:** `Ch 4` (mono 1/4" TS line input; `INST` OFF, `MODE` = `LIVE` or `PC`).
- **Assigned MIDI Channel:** `Ch 3` (avoid conflict with FA-08 on Ch 1/10/16 and RC-500 on Ch 14).
- **Clock Source:** `Auto (MIDI)` or `Auto (USB)` (set under `EDIT MODE → GLOBAL EDIT → Clock Source`) so the onboard 16-step sequencer and tempo-synced delay lock tightly to Ableton Live.
- **Local Control:** `On` when playing its keys directly into Ch 4; turn `Off` only when routing minilogue keys through Ableton MIDI tracks back to the minilogue (prevents double-triggering/phasing).
- **Enable Tx MIDI / Rx MIDI:** `On` so knob tweaks record as Ableton automation and Ableton/Web MIDI can recall synth patches in real time.

## Key MIDI Control Change (CC) Map

| CC # (Dec) | Hex | Parameter | Values |
|---:|---|---|---|
| 0 | `00` | Bank Select MSB | `0` |
| 16–19 | `10–13` | AMP EG Attack / Decay / Sustain / Release | `0–127` |
| 20–23 | `14–17` | EG Attack / Decay / Sustain / Release | `0–127` |
| 24 | `18` | LFO Rate | `0–127` |
| 26 | `1A` | LFO Int | `0–127` |
| 27 | `1B` | Voice Mode Depth | `0–127` |
| 29–31 | `1D–1F` | Delay Hi-Pass Cutoff / Time / Feedback | `0–127` |
| 32 | `20` | Bank Select LSB | `0–1` |
| 33 | `21` | Noise Level | `0–127` |
| 34–35 | `22–23` | VCO 1 Pitch / VCO 2 Pitch | `0–127` |
| 36–37 | `24–25` | VCO 1 Shape / VCO 2 Shape | `0–127` |
| 39–40 | `27–28` | VCO 1 Level / VCO 2 Level | `0–127` |
| 41–42 | `29–2A` | VCO 2 Cross Mod Depth / Pitch EG Int | `0–127` |
| 43 | `2B` | Filter Cutoff | `0–127` |
| 44 | `2C` | Filter Resonance | `0–127` |
| 45 | `2D` | Filter Cutoff EG Int | `0–127` |
| 48–49 | `30–31` | VCO 1 / VCO 2 Octave | `0, 42, 84, 127` (16'/8'/4'/2') |
| 50–51 | `32–33` | VCO 1 / VCO 2 Wave | `0, 64, 127` (SQR/TRI/SAW) |
| 56 | `38` | LFO Target | `0, 64, 127` (Cutoff/Shape/Pitch) |
| 57 | `39` | LFO EG | `0, 64, 127` (Off/Rate/Int) |
| 58 | `3A` | LFO Wave | `0, 64, 127` (SQR/TRI/SAW) |
| 80 | `50` | VCO Sync | `0, 127` (Off/On) |
| 81 | `51` | Ring Mod | `0, 127` (Off/On) |
| 82 | `52` | Cutoff Velocity | `0, 64, 127` (0/50/100%) |
| 83 | `53` | Cutoff Keyboard Track | `0, 64, 127` (0/50/100%) |
| 84 | `54` | Filter Cutoff Type | `0, 127` (2-pole / 4-pole) |
| 88 | `58` | Delay Output Routing | `0, 64, 127` (Bypass / Post HPF / Pre HPF) |
| Program Change | `Cn` | Patch Recall | `0–99` (Programs 1–100) |

## Realtime & Common Troubleshooting

- **System Realtime:** Recognizes Timing Clock (`F8`), Start (`FA`), Stop (`FC`), and Active Sensing (`FE`).
- **No sound / tuning drift:** Let the analog VCOs warm up ~10 minutes, or trigger **Auto-Tune** (`SHIFT + REC` or via Global menu — verify exact shortcut in `minilogue_owners_manual_en.md`).
- **Sequencer won't start with Ableton:** Check `Global Edit → Clock Source` = `Auto (USB)` (if USB-MIDI connected) or `MIDI` (if using 5-pin DIN). Ensure Ableton's MIDI port has `Sync` enabled.
