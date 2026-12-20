# Manuals Index

Official PDF manuals and MIDI specifications are stored in `manuals/pdfs/`, extracted into searchable Markdown in `manuals/searchable/`, and chunk-indexed for instant browser search inside `web/data/manuals-index.json`.

Re-download or refresh checksums with `python3 tools/fetch_manuals.py`. Re-index after adding manuals with `python3 tools/extract_manuals.py`.

## TASCAM Model 12 (`manuals/pdfs/tascam-model-12/`)

- **Curated Quick Reference:** [`manuals/searchable/tascam-model-12/quick-reference.md`](searchable/tascam-model-12/quick-reference.md)
- `model-12_owners_manual_vh4.pdf` (10.95 MB, 228 pp) → `model-12_owners_manual_vh4.md`
- `model-12_daw_control_manual_vc.pdf` (5.13 MB, 23 pp) → `model-12_daw_control_manual_vc.md`
- `model-12_daw_control_correspondence_table.pdf` (0.22 MB, 1 p) → `model-12_daw_control_correspondence_table.md`
- `model-12_block_diagram_settings_panel_v2.pdf` (0.58 MB, 1 p) → `model-12_block_diagram_settings_panel_v2.md`
- `model-12_settings_panel_v2_addendum.pdf` (0.68 MB, 2 pp) → `model-12_settings_panel_v2_addendum.md`
- `model-12_spec_sheet_vd.pdf` (0.56 MB, 5 pp) → `model-12_spec_sheet_vd.md`

## BOSS RC-500 Loop Station (`manuals/pdfs/boss-rc-500/`)

- **Curated Quick Reference:** [`manuals/searchable/boss-rc-500/quick-reference.md`](searchable/boss-rc-500/quick-reference.md)
- `rc-500_owners_manual_en.pdf` (1.90 MB, 28 pp) → `rc-500_owners_manual_en.md`
- `rc-500_parameter_guide_en.pdf` (0.56 MB, 14 pp) → `rc-500_parameter_guide_en.md`

## Roland FA-08 (`manuals/pdfs/roland-fa-08/`)

- **Curated Quick Reference:** [`manuals/searchable/roland-fa-08/quick-reference.md`](searchable/roland-fa-08/quick-reference.md)
- `fa-08_quick_start_en.pdf` (17.96 MB, 28 pp) → `fa-08_quick_start_en.md`
- `fa-08_reference_manual_en.pdf` (26.42 MB, 122 pp) → `fa-08_reference_manual_en.md`
- `fa-08_parameter_guide_en.pdf` (13.94 MB, 120 pp) → `fa-08_parameter_guide_en.md`
- `fa-08_midi_implementation_en.pdf` (0.14 MB, 36 pp) → `fa-08_midi_implementation_en.md`
- `fa-08_sound_list.pdf` (1.17 MB, 54 pp; first 30 pp indexed in web JSON to keep browser load fast) → `fa-08_sound_list.md`
- `fa-08_daw_workflow_guide_en.pdf` (7.00 MB, 16 pp) → `fa-08_daw_workflow_guide_en.md`
- `fa-08_ver20_addendum_en.pdf` (0.85 MB, 4 pp) → `fa-08_ver20_addendum_en.md`

## Korg minilogue (`manuals/pdfs/korg-minilogue/`)

- **Curated Quick Reference:** [`manuals/searchable/korg-minilogue/quick-reference.md`](searchable/korg-minilogue/quick-reference.md)
- `minilogue_owners_manual_en.pdf` (1.84 MB, 64 pp) → `minilogue_owners_manual_en.md`
- `minilogue_quick_start_efgsj.pdf` (1.28 MB, 8 pp) → `minilogue_quick_start_efgsj.md`
- `minilogue_sound_librarian_manual.pdf` (1.80 MB, 16 pp) → `minilogue_sound_librarian_manual.md`
- `minilogue_midi_implementation.txt` (Official Rev 1.10 plain-text spec, 1,100 lines) → `minilogue_midi_implementation.md`

## Casio ToneBank (`manuals/pdfs/casio-tonebank/`)

> Exact CT-6xx model badge TBD — all three 465-Sound / PCM ToneBank sibling manuals are stored here.

- **Curated Quick Reference:** [`manuals/searchable/casio-tonebank/quick-reference.md`](searchable/casio-tonebank/quick-reference.md)
- `casio_ct-660_owners_manual_en.pdf` (5.65 MB, 28 pp, **OCR searchable**) → `casio_ct-660_owners_manual_en.md`
- `casio_ct-655_owners_manual_en.pdf` (1.20 MB, 17 pp, partial scan) → `casio_ct-655_owners_manual_en.md`
- `casio_ct-650_owners_manual_en.pdf` (1.79 MB, 56 pp, image scan — no OCR text layer) → `casio_ct-650_owners_manual_en.md`

## Shure Dynamic Microphones — SM58 & SM57 (`manuals/pdfs/shure-mics/`)

- **Curated Quick Reference:** [`manuals/searchable/shure-mics/quick-reference.md`](searchable/shure-mics/quick-reference.md)
- `shure_sm58_user_guide_en.pdf` (0.46 MB) → `shure_sm58_user_guide_en.md`
- `shure_sm57_user_guide_en.pdf` (0.52 MB) → `shure_sm57_user_guide_en.md`

## Ableton Live + AbletonOSC (`manuals/searchable/ableton-live/`)

- **Curated Quick Reference:** [`manuals/searchable/ableton-live/quick-reference.md`](searchable/ableton-live/quick-reference.md)

## Next Batch (Once Pedalboard List Is Collected)

- Individual guitar/FX pedals (e.g., MXR 6-Band EQ, modulation/delay/reverb/wah pedals) — add URLs to `tools/extra_manuals.json` and run `python3 tools/fetch_manuals.py && python3 tools/extract_manuals.py`.
