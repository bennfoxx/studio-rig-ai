# studio-rig-ai

AI-assisted recording setup, dual-bus universal audio/MIDI signal chain (**BOSS RC-500 Global Looper** + **`AUX 1` Global Pedal FX Bus**), searchable hardware manual library, and interactive Web MIDI studio console built around a **TASCAM Model 12**, **BOSS RC-500**, **Roland FA-08**, **Korg minilogue**, **Casio ToneBank**, **Shure SM58 / SM57** dynamic mics, and **Ableton Live on an M1 Mac Mini**.

## What's Inside

- **`manuals/pdfs/`** — 23 official PDF manuals + Korg minilogue's official plain-text MIDI implementation (102.59 MB total, SHA-256 verified in `manuals/manifest.json`).
- **`manuals/searchable/`** — Cleaned, page-indexed Markdown versions of every manual, plus curated `quick-reference.md` sheets for fast lookup and LLM/RAG grounding.
- **`web/`** — Zero-build static HTML/CSS/JS studio console featuring:
  - Instant full-text search across **885+ indexed manual chunks** (filterable by device)
  - Interactive **Signal Chain & RC-500 Anti-Feedback Troubleshooter**
  - Live **MIDI Channel & CC Reference** + working **Web MIDI** tester (Chrome / Edge)
  - **Voice Command Intent Lab** (prototype parser showing exact `AbletonOSC` + Web MIDI commands for phrases like *"start up a project in 130 BPM and prime the instruments to record"*)
- **`docs/`** — Deep-dive guides:
  - [`docs/architecture.md`](docs/architecture.md) — M1 Mac Mini vs `imac-server`, Web MIDI vs `AbletonOSC`, local Whisper voice pipeline, beatbox/doumbek-to-Drum-Rack roadmap
  - [`docs/signal-chain.md`](docs/signal-chain.md) — Complete audio + USB-MIDI star topology & anti-feedback rules
  - [`docs/gear-inventory.md`](docs/gear-inventory.md) — Confirmed gear + items spotted in studio photos to verify
  - [`docs/diagrams/current-signal-chain.svg`](docs/diagrams/current-signal-chain.svg) — Baseline SVG diagram
- **`tools/`** — Reproducible `fetch_manuals.py` and `extract_manuals.py` scripts.
- **`ableton/`** — Setup notes for TASCAM Model 12 + `AbletonOSC`.

## Quick Start (Open the Interactive Manual & Web MIDI Console)

```bash
# Serve locally so Chrome enables Web MIDI and fetches JSON cleanly
python3 -m http.server 8000 --directory web
```

Then open **`http://localhost:8000`** in **Google Chrome** (or Edge/Arc — Safari does not support Web MIDI).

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
