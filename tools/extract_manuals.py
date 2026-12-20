#!/usr/bin/env python3
"""Extract official PDF/TXT manuals into searchable Markdown files and a client-side JSON index."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parent.parent
PDF_DIR = ROOT / "manuals" / "pdfs"
OUT_DIR = ROOT / "manuals" / "searchable"
WEB_INDEX = ROOT / "web" / "data" / "manuals-index.json"

DEVICE_LABELS = {
    "tascam-model-12": "TASCAM Model 12",
    "boss-rc-500": "BOSS RC-500",
    "roland-fa-08": "Roland FA-08",
    "korg-minilogue": "Korg minilogue",
    "casio-tonebank": "Casio ToneBank (CT-6xx)",
    "shure-mics": "Shure SM58 / SM57",
    "ableton-live": "Ableton Live + AbletonOSC",
}

MAX_CHUNK_CHARS = 1600
SKIP_SOUND_LIST_CHUNKS = 30  # Keep Sound List searchable without bloating web index with 2000 patch rows


def clean_text(text: str) -> str:
    text = text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    # Collapse excessive single-letter spacing artifacts from scanned PDFs lightly
    return text.strip()


def extract_pdf(pdf_path: Path, device: str) -> tuple[str, list[dict[str, Any]], int]:
    reader = PdfReader(str(pdf_path))
    num_pages = len(reader.pages)
    doc_name = pdf_path.stem.replace("_", " ").title()
    md_parts = [
        f"# {DEVICE_LABELS.get(device, device)} — {doc_name}",
        "",
        f"- **Source PDF:** `{pdf_path.relative_to(ROOT)}`",
        f"- **Pages:** {num_pages}",
        "",
        "---",
        "",
    ]

    chunks: list[dict[str, Any]] = []
    is_sound_list = "sound_list" in pdf_path.name.lower()

    for idx, page in enumerate(reader.pages, start=1):
        try:
            raw = page.extract_text() or ""
        except Exception as exc:  # pragma: no cover
            raw = f"[Extraction error on page {idx}: {exc}]"
        cleaned = clean_text(raw)
        if not cleaned:
            continue

        md_parts.append(f"## Page {idx}")
        md_parts.append("")
        md_parts.append(cleaned)
        md_parts.append("")

        # Build compact searchable chunks for the browser app
        if is_sound_list and idx > SKIP_SOUND_LIST_CHUNKS:
            continue

        # Infer a crisp title from the first meaningful line
        first_line = next(
            (ln.strip() for ln in cleaned.splitlines() if len(ln.strip()) > 3),
            f"Page {idx}",
        )[:90]

        if len(cleaned) <= MAX_CHUNK_CHARS:
            chunks.append(
                {
                    "id": f"{device}:{pdf_path.stem}:p{idx}",
                    "device": device,
                    "device_label": DEVICE_LABELS.get(device, device),
                    "doc": pdf_path.stem,
                    "page": idx,
                    "heading": first_line,
                    "text": cleaned,
                }
            )
        else:
            # Split long pages into overlapping paragraph chunks
            paras = cleaned.split("\n\n")
            buf: list[str] = []
            buf_len = 0
            part_no = 1
            for para in paras:
                if buf and buf_len + len(para) > MAX_CHUNK_CHARS:
                    chunks.append(
                        {
                            "id": f"{device}:{pdf_path.stem}:p{idx}.{part_no}",
                            "device": device,
                            "device_label": DEVICE_LABELS.get(device, device),
                            "doc": pdf_path.stem,
                            "page": idx,
                            "heading": f"{first_line} (pt {part_no})",
                            "text": "\n\n".join(buf)[: MAX_CHUNK_CHARS + 200],
                        }
                    )
                    part_no += 1
                    buf = []
                    buf_len = 0
                buf.append(para)
                buf_len += len(para) + 2
            if buf:
                chunks.append(
                    {
                        "id": f"{device}:{pdf_path.stem}:p{idx}.{part_no}",
                        "device": device,
                        "device_label": DEVICE_LABELS.get(device, device),
                        "doc": pdf_path.stem,
                        "page": idx,
                        "heading": f"{first_line} (pt {part_no})" if part_no > 1 else first_line,
                        "text": "\n\n".join(buf)[: MAX_CHUNK_CHARS + 200],
                    }
                )

    return "\n".join(md_parts), chunks, num_pages


def extract_txt(txt_path: Path, device: str) -> tuple[str, list[dict[str, Any]], int]:
    raw = clean_text(txt_path.read_text(encoding="utf-8", errors="replace"))
    doc_name = txt_path.stem.replace("_", " ").title()
    md = "\n".join(
        [
            f"# {DEVICE_LABELS.get(device, device)} — {doc_name}",
            "",
            f"- **Source TXT:** `{txt_path.relative_to(ROOT)}`",
            "",
            "---",
            "",
            "```text",
            raw,
            "```",
            "",
        ]
    )
    chunks: list[dict[str, Any]] = []
    # Split by numbered top-level sections like "1.TRANSMITTED DATA", "2.RECOGNIZED..."
    sections = re.split(r"(?m)^(?=\d+(?:-\d+)?[.\s]+[A-Z])", raw)
    for idx, sec in enumerate(sections, start=1):
        sec = sec.strip()
        if not sec:
            continue
        heading = sec.splitlines()[0].strip()[:90]
        chunks.append(
            {
                "id": f"{device}:{txt_path.stem}:s{idx}",
                "device": device,
                "device_label": DEVICE_LABELS.get(device, device),
                "doc": txt_path.stem,
                "page": idx,
                "heading": heading,
                "text": sec[: MAX_CHUNK_CHARS + 200],
            }
        )
    return md, chunks, len(sections)


def extract_curated_md(md_path: Path, device: str) -> list[dict[str, Any]]:
    raw = clean_text(md_path.read_text(encoding="utf-8", errors="replace"))
    chunks: list[dict[str, Any]] = []
    sections = re.split(r"(?m)^(?=##\s+)", raw)
    for idx, sec in enumerate(sections, start=1):
        sec = sec.strip()
        if len(sec) < 40:
            continue
        heading = sec.splitlines()[0].lstrip("#").strip()[:90]
        chunks.append(
            {
                "id": f"{device}:{md_path.stem}:md{idx}",
                "device": device,
                "device_label": DEVICE_LABELS.get(device, device),
                "doc": md_path.stem,
                "page": idx,
                "heading": heading,
                "text": sec[: MAX_CHUNK_CHARS + 200],
            }
        )
    return chunks


def main() -> int:
    all_chunks: list[dict[str, Any]] = []
    summary: list[dict[str, Any]] = []

    for device_dir in sorted(p for p in PDF_DIR.iterdir() if p.is_dir()):
        device = device_dir.name
        out_dev_dir = OUT_DIR / device
        out_dev_dir.mkdir(parents=True, exist_ok=True)
        for src in sorted(device_dir.iterdir()):
            if src.suffix.lower() == ".pdf":
                md_text, chunks, units = extract_pdf(src, device)
                md_path = out_dev_dir / f"{src.stem}.md"
                md_path.write_text(md_text, encoding="utf-8")
                all_chunks.extend(chunks)
                summary.append(
                    {
                        "device": device,
                        "file": src.name,
                        "markdown": str(md_path.relative_to(ROOT)),
                        "pages": units,
                        "chunks": len(chunks),
                        "md_bytes": md_path.stat().st_size,
                    }
                )
                print(f"[pdf] {device}/{src.name} -> {units} pages, {len(chunks)} chunks")
            elif src.suffix.lower() == ".txt":
                md_text, chunks, units = extract_txt(src, device)
                md_path = out_dev_dir / f"{src.stem}.md"
                md_path.write_text(md_text, encoding="utf-8")
                all_chunks.extend(chunks)
                summary.append(
                    {
                        "device": device,
                        "file": src.name,
                        "markdown": str(md_path.relative_to(ROOT)),
                        "pages": units,
                        "chunks": len(chunks),
                        "md_bytes": md_path.stat().st_size,
                    }
                )
                print(f"[txt] {device}/{src.name} -> {units} sections, {len(chunks)} chunks")

    # Also index curated quick-reference markdown files in searchable/
    for md_path in sorted(OUT_DIR.rglob("*.md")):
        if md_path.name.startswith("quick-reference") or md_path.parent.name == "ableton-live":
            device = md_path.parent.name
            chunks = extract_curated_md(md_path, device)
            all_chunks.extend(chunks)
            print(f"[cur] {device}/{md_path.name} -> {len(chunks)} chunks")

    # Deduplicate any accidental duplicate IDs
    seen: set[str] = set()
    deduped = []
    for c in all_chunks:
        if c["id"] not in seen:
            seen.add(c["id"])
            deduped.append(c)

    # Sort curated quick references first so search surfaces crisp answers at the top
    def sort_key(c: dict[str, Any]) -> tuple[int, str, int]:
        is_curated = 0 if ("quick-reference" in c["doc"] or c["device"] == "ableton-live") else 1
        return (is_curated, c["device"], int(c["page"]))

    deduped.sort(key=sort_key)

    WEB_INDEX.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "devices": DEVICE_LABELS,
        "chunk_count": len(deduped),
        "documents": summary,
        "chunks": deduped,
    }
    WEB_INDEX.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    mb = WEB_INDEX.stat().st_size / (1024 * 1024)
    print(f"\nWrote {WEB_INDEX.relative_to(ROOT)}: {len(deduped)} chunks ({mb:.2f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
