#!/usr/bin/env python3
"""Download official studio hardware manuals into manuals/pdfs/ with SHA-256 manifest."""

from __future__ import annotations

import hashlib
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PDF_DIR = ROOT / "manuals" / "pdfs"
MANIFEST_PATH = ROOT / "manuals" / "manifest.json"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
    )
}

MANUALS: list[dict[str, str]] = [
    # TASCAM Model 12
    {
        "device": "tascam-model-12",
        "filename": "model-12_owners_manual_vh4.pdf",
        "title": "TASCAM Model 12 Owner's Manual (Rev H4)",
        "url": "https://tascam.com/wp-content/uploads/downloads/products/tascam/model_12/model-12_om_efs_vh4.pdf",
        "source_page": "https://tascam.com/us/product/model_12/download",
    },
    {
        "device": "tascam-model-12",
        "filename": "model-12_daw_control_manual_vc.pdf",
        "title": "TASCAM Model 12 DAW Control Mode Manual (Rev C)",
        "url": "https://tascam.com/wp-content/uploads/downloads/products/tascam/model_12/e_model-12_daw_control_om_vc.pdf",
        "source_page": "https://tascam.com/us/product/model_12/download",
    },
    {
        "device": "tascam-model-12",
        "filename": "model-12_daw_control_correspondence_table.pdf",
        "title": "TASCAM Model 12 DAW Control Correspondence Table",
        "url": "https://tascam.com/wp-content/uploads/downloads/products/tascam/model_12/e_model_12_daw_control_correspondence_table.pdf",
        "source_page": "https://tascam.com/us/product/model_12/download",
    },
    {
        "device": "tascam-model-12",
        "filename": "model-12_block_diagram_settings_panel_v2.pdf",
        "title": "TASCAM Model 12 Block Diagram (Settings Panel v2)",
        "url": "https://tascam.com/wp-content/uploads/downloads/products/tascam/model_12/model_12_ins_settingspanel-v2_block-diagram.pdf",
        "source_page": "https://tascam.com/us/product/model_12/download",
    },
    {
        "device": "tascam-model-12",
        "filename": "model-12_settings_panel_v2_addendum.pdf",
        "title": "TASCAM Model Series Settings Panel v2 Addendum",
        "url": "https://tascam.com/wp-content/uploads/downloads/products/tascam/model_12/model-series_add_settingspanel_v2_e_va.pdf",
        "source_page": "https://tascam.com/us/product/model_12/download",
    },
    {
        "device": "tascam-model-12",
        "filename": "model-12_spec_sheet_vd.pdf",
        "title": "TASCAM Model 12 Specifications Sheet (Rev D)",
        "url": "https://tascam.com/wp-content/uploads/downloads/products/tascam/model_12/model-12_e-spec_om_vd.pdf",
        "source_page": "https://tascam.com/us/product/model_12/download",
    },
    # BOSS RC-500
    {
        "device": "boss-rc-500",
        "filename": "rc-500_owners_manual_en.pdf",
        "title": "BOSS RC-500 Owner's Manual (EN)",
        "url": "https://static.roland.com/assets/media/pdf/RC-500_eng02_W.pdf",
        "source_page": "https://www.boss.info/global/support/by_product/rc-500/owners_manuals/",
    },
    {
        "device": "boss-rc-500",
        "filename": "rc-500_parameter_guide_en.pdf",
        "title": "BOSS RC-500 Parameter Guide (EN)",
        "url": "https://static.roland.com/assets/media/pdf/RC-500_Parameter_eng01_W.pdf",
        "source_page": "https://www.boss.info/global/support/by_product/rc-500/owners_manuals/",
    },
    # Roland FA-08 (FA-06 / FA-07 / FA-08 shared series)
    {
        "device": "roland-fa-08",
        "filename": "fa-08_quick_start_en.pdf",
        "title": "Roland FA-06/07/08 Quick Start (EN)",
        "url": "https://static.roland.com/assets/media/pdf/FA-06_07_08_Quick_eng01_W.pdf",
        "source_page": "https://www.roland.com/global/support/by_product/fa-08/owners_manuals/",
    },
    {
        "device": "roland-fa-08",
        "filename": "fa-08_reference_manual_en.pdf",
        "title": "Roland FA-06/07/08 Reference Manual (EN)",
        "url": "https://static.roland.com/assets/media/pdf/FA-06_07_08_Reference_eng01_W.pdf",
        "source_page": "https://www.roland.com/global/support/by_product/fa-08/owners_manuals/",
    },
    {
        "device": "roland-fa-08",
        "filename": "fa-08_parameter_guide_en.pdf",
        "title": "Roland FA-06/07/08 Parameter Guide (EN)",
        "url": "https://static.roland.com/assets/media/pdf/FA-06_07_08_Parameter_eng01_W.pdf",
        "source_page": "https://www.roland.com/global/support/by_product/fa-08/owners_manuals/",
    },
    {
        "device": "roland-fa-08",
        "filename": "fa-08_midi_implementation_en.pdf",
        "title": "Roland FA-06/07/08 MIDI Implementation (EN)",
        "url": "https://static.roland.com/assets/media/pdf/FA-06_07_08_MIDI_Imple_eng01_W.pdf",
        "source_page": "https://www.roland.com/global/support/by_product/fa-08/owners_manuals/",
    },
    {
        "device": "roland-fa-08",
        "filename": "fa-08_sound_list.pdf",
        "title": "Roland FA-06/07/08 Sound List",
        "url": "https://static.roland.com/assets/media/pdf/FA-06_07_08_SoundList_multi01_W.pdf",
        "source_page": "https://www.roland.com/global/support/by_product/fa-08/owners_manuals/",
    },
    {
        "device": "roland-fa-08",
        "filename": "fa-08_daw_workflow_guide_en.pdf",
        "title": "Roland FA-06/07/08 Track-making and DAW Workflow (EN)",
        "url": "https://static.roland.com/assets/media/pdf/FA-06_07_08_App_Guide_eng01_W.pdf",
        "source_page": "https://www.roland.com/global/support/by_product/fa-08/owners_manuals/",
    },
    {
        "device": "roland-fa-08",
        "filename": "fa-08_ver20_addendum_en.pdf",
        "title": "Roland FA-06/07/08 Functions Added in Ver. 2.0 (EN)",
        "url": "https://static.roland.com/assets/media/pdf/FA-06_07_08_ver20_eng01_W.pdf",
        "source_page": "https://www.roland.com/global/support/by_product/fa-08/owners_manuals/",
    },
    # Korg minilogue (original 4-voice silver analog synth)
    {
        "device": "korg-minilogue",
        "filename": "minilogue_owners_manual_en.pdf",
        "title": "Korg minilogue Owner's Manual (EN)",
        "url": "https://cdn.korg.com/us/support/download/files/aaf54ac0657b42e2b47be6bd33516bde.pdf",
        "source_page": "https://www.korg.com/us/support/download/product/0/544/",
    },
    {
        "device": "korg-minilogue",
        "filename": "minilogue_quick_start_efgsj.pdf",
        "title": "Korg minilogue Quick Start Guide",
        "url": "https://cdn.korg.com/us/support/download/files/3fbac55f263dad15293ede13199e4a06.pdf",
        "source_page": "https://www.korg.com/us/support/download/product/0/544/",
    },
    {
        "device": "korg-minilogue",
        "filename": "minilogue_sound_librarian_manual.pdf",
        "title": "Korg minilogue Sound Librarian Owner's Manual",
        "url": "https://cdn.korg.com/us/support/download/files/fafbcdf057184cbbaaf1a64897748699.pdf",
        "source_page": "https://www.korg.com/us/support/download/product/0/544/",
    },
    # Casio ToneBank CT-650 / CT-660 / CT-655 (confirm exact CT-6xx badge on right speaker grille!)
    {
        "device": "casio-tonebank",
        "filename": "casio_ct-650_owners_manual_en.pdf",
        "title": "Casio CT-650 Owner's Manual (EN, Circuit Bending Wiki scan)",
        "url": "https://static.wikitide.net/circuitbendingwiki/3/33/Casio_CT-650_Owners_Manual.pdf",
        "source_page": "https://circuitbending.miraheze.org/wiki/File:Casio_CT-650_Owners_Manual.pdf",
    },
    {
        "device": "casio-tonebank",
        "filename": "casio_ct-660_owners_manual_en.pdf",
        "title": "Casio CT-660 Owner's Manual (EN, OCR text PDF)",
        "url": "https://archive.org/download/manual_CT660_OM_CASIO_EN/CT660_OM_CASIO_EN_text.pdf",
        "source_page": "https://archive.org/details/manual_CT660_OM_CASIO_EN",
    },
    {
        "device": "casio-tonebank",
        "filename": "casio_ct-655_owners_manual_en.pdf",
        "title": "Casio CT-655 Owner's Manual (EN, OCR text PDF)",
        "url": "https://archive.org/download/manual_CT655_OM_CASIO_EN/CT655_OM_CASIO_EN_text.pdf",
        "source_page": "https://archive.org/details/manual_CT655_OM_CASIO_EN",
    },
    # Shure Dynamic Microphones (SM58 & SM57)
    {
        "device": "shure-mics",
        "filename": "shure_sm58_user_guide_en.pdf",
        "title": "Shure SM58 Dynamic Vocal Microphone User Guide (EN)",
        "url": "https://pubs.shure.com/view/guide/SM58/en-US.pdf",
        "source_page": "https://www.shure.com/en-US/products/microphones/sm58",
    },
    {
        "device": "shure-mics",
        "filename": "shure_sm57_user_guide_en.pdf",
        "title": "Shure SM57 Dynamic Instrument Microphone User Guide (EN)",
        "url": "https://pubs.shure.com/view/guide/SM57/en-US.pdf",
        "source_page": "https://www.shure.com/en-US/products/microphones/sm57",
    },
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def download(item: dict[str, str], force: bool = False) -> dict[str, object]:
    dest = PDF_DIR / item["device"] / item["filename"]
    dest.parent.mkdir(parents=True, exist_ok=True)
    record: dict[str, object] = {**item, "local_path": str(dest.relative_to(ROOT))}

    if dest.exists() and dest.stat().st_size > 1000 and not force:
        record["status"] = "cached"
        record["bytes"] = dest.stat().st_size
        record["sha256"] = sha256_file(dest)
        return record

    req = urllib.request.Request(item["url"], headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = resp.read()
        if len(data) < 1000 or not data.startswith(b"%PDF"):
            record["status"] = "invalid_response"
            record["bytes"] = len(data)
            return record
        dest.write_bytes(data)
        record["status"] = "downloaded"
        record["bytes"] = len(data)
        record["sha256"] = sha256_file(dest)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        record["status"] = "error"
        record["error"] = str(exc)
    return record


def main() -> int:
    force = "--force" in sys.argv
    extra_path = ROOT / "tools" / "extra_manuals.json"
    items = list(MANUALS)
    if extra_path.exists():
        items.extend(json.loads(extra_path.read_text()))

    results = []
    for item in items:
        rec = download(item, force=force)
        mb = (rec.get("bytes", 0) or 0) / (1024 * 1024)
        print(f"[{rec['status']:10s}] {rec['device']}/{rec['filename']} ({mb:.2f} MB)")
        if rec["status"] == "error":
            print(f"    -> {rec.get('error')}")
        results.append(rec)

    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(json.dumps({"manuals": results}, indent=2) + "\n")
    ok = sum(1 for r in results if r["status"] in ("downloaded", "cached"))
    total_mb = sum((r.get("bytes", 0) or 0) for r in results if r["status"] in ("downloaded", "cached")) / (1024 * 1024)
    print(f"\nDone: {ok}/{len(results)} PDFs ready ({total_mb:.2f} MB total).")
    return 0 if ok == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
