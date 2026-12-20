# studio-rig-ai

AI-assisted recording setup, universal audio/MIDI signal chain, searchable hardware manual library, and interactive Web MIDI studio console built around a **TASCAM Model 12**, **BOSS RC-500**, **Roland FA-08**, **Korg minilogue**, **Casio ToneBank**, and **Ableton Live on an M1 Mac Mini**.

## What's Inside

- **`manuals/pdfs/`** — 21 official PDF manuals + Korg minilogue's official plain-text MIDI implementation (101.62 MB total, SHA-256 verified in `manuals/manifest.json`).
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

1. Confirm the **Casio ToneBank** badge on the right speaker grille (`CT-650`, `CT-660`, or `CT-655`) and check its tuning knob (default `A4 = 442 Hz` on CT-660).
2. Confirm the exact **Line 6 POD** model on Ch 6 and whether the **Ch 1 Mic** is dynamic or condenser (`+48V` only if condenser).
3. On the **TASCAM Model 12**, double-check **`Ch 9/10 SUB = OFF`** and **`SUB Master MAIN = OFF`** before raising faders with the RC-500 patched in!
4. Set **Roland FA-08** `USB Driver = GENERIC` for zero-driver USB-MIDI on the M1 Mac Mini.
