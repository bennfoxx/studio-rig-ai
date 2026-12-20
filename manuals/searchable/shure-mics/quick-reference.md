# Shure SM58 & SM57 Dynamic Microphones — Quick Reference

Verified from `shure_sm58_user_guide_en.pdf`, `shure_sm57_user_guide_en.pdf`, and `model-12_owners_manual_vh4.md` (pp. 22, 39, 56).

## Mandatory Studio Rule: `PHANTOM +48V = OFF`

- Both the **Shure SM58** and **Shure SM57** are **moving-coil cardioid dynamic microphones** — they require **zero phantom power**.
- On the **TASCAM Model 12**, the front-panel `PHANTOM +48V` switch applies `+48V` **globally across all rear XLR inputs (`1–6`, `7/8`, `9/10`)**. Leave **`PHANTOM +48V` OFF** on both the Model 12 and the BOSS RC-500 so unbalanced adapters/synths can never be zapped accidentally.

## SM58 vs SM57 Roles in This Rig

| Mic | Best Studio Roles | Model 12 Channel Strip Settings |
|---|---|---|
| **Shure SM58** (spherical grille + built-in pop filter) | Lead/backing vocals, **AI voice command / push-to-talk mic**, beatbox-to-Drum-Rack capture | **Ch 1** XLR · `+48V` OFF · `INST` OFF · **`LOW CUT` (100 Hz) ON** (cuts plosives & floor rumble) · `COMP` 9–11 o'clock |
| **Shure SM57** (flat open grille, tighter proximity/presence peak) | **Guitar amp cab**, **Meinl goblet drum / doumbek**, acoustic guitar, snare/percussion | **Ch 2** XLR (if miking guitar amp instead of direct pedalboard) or swap onto **Ch 1** · `LOW CUT` ON for guitar cab / OFF if capturing deep doumbek "doum" bass |

## Gain Staging Dynamic Mics on TASCAM Model 12

- Dynamic mics output ~`-54.5` to `-56.0 dBV/Pa`, so expect the Model 12 `GAIN` knob to sit around **1–3 o'clock** (Ultra-HDDA preamps stay clean here).
- **Quiet source helper (`GAIN BOOST`, Model 12 manual p. 56):** If spoken voice commands or light hand percussion still read low with `GAIN` at 2–3 o'clock, open `MENU → MIXER → GAIN BOOST` on that channel and add **`+6 dB`** (or `+12 dB`). Turn `GAIN BOOST` back to `OFF` for loud sung vocals or cranked guitar amps.
- **Feedback rejection in a basement jam room:** Both SM58 and SM57 are **cardioid** (maximum rejection at **180° directly behind the mic**). Point studio monitors / PA speakers toward the rear null of the mic, never into the front grille.

## Placement Cheat Sheet

- **Vocals / Voice Commands (SM58):** 1–4 inches from grille; sing slightly across the ball rather than dead-center to tame `P`/`B` pops.
- **Guitar Amp Cab (SM57):** 1 inch from grille cloth, aimed where the speaker dust cap meets the paper cone (move toward center for bite, toward edge for warmth). *Eliminates any need for the Line 6 POD!*
- **Meinl Doumbek / Goblet Drum (SM57):** 3–5 inches above the rim angled 45° toward the center skin for crisp *tek/ka* slaps; keep `LOW CUT` **OFF** if you want full low-end *doum* thump.
