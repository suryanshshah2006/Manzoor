"""Measure photos with the document check's image-quality gate. By hand, offline, no LLM call:

    python tools/measure_photos.py
    python tools/measure_photos.py path/to/folder

For each .jpg / .jpeg / .png in the folder (default tests/fixtures/documents/phone/, which is
git-ignored), prints the shorter side in pixels, the sharpness, the page fraction and the text
line height (manzoor_agents.measure_image, the same measures as the gate) and the gate's result
with the journey's documents.yaml thresholds: none, not_legible, or maybe_unclear and / or
doc_small ("refused" for a file the gate would not take).
Prints only file names and numbers, never anything from the image. Exit code 0, or 2 if the
folder is missing or has no photos.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from manzoor_agents import DocumentRefused, measure_image
from manzoor_agents.documents import check_file, image_findings
from manzoor_rules import JOURNEYS_DIR, ImageQuality, load_image_quality

ROOT = Path(__file__).resolve().parents[1]
PACK = JOURNEYS_DIR / "gst_registration_proprietorship"
FOLDER = ROOT / "tests" / "fixtures" / "documents" / "phone"
TYPES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}


def photos(folder: Path) -> list[Path]:
    """The photos in folder (not its subfolders), by name."""
    return sorted(
        (p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in TYPES),
        key=lambda p: p.name,
    )


Row = tuple[str, str, str, str, str]  # shorter side, sharpness, page, line height, gate


def measure(path: Path, quality: ImageQuality) -> Row:
    """The row printed for one photo. The gate's file checks first."""
    data, mime_type = path.read_bytes(), TYPES[path.suffix.lower()]
    try:
        check_file(data, mime_type)
        found = measure_image(data, mime_type)
    except DocumentRefused as exc:
        return "-", "-", "-", "-", f"refused: {exc}"
    finally:
        del data
    assert found is not None  # only images are listed
    result = image_findings(found, quality)
    line = "-" if found.line_height is None else f"{found.line_height:.1f}"
    return (
        str(found.shorter_side),
        f"{found.sharpness:.1f}",
        f"{found.page_fraction:.3f}",
        line,
        " + ".join(result) or "none",
    )


def table(rows: Sequence[tuple[str, ...]], quality: ImageQuality) -> str:
    lines = [
        f"Thresholds: shorter side >= {quality.min_side_px} px; sharpness: under"
        f" {quality.blurred_below:g} not_legible, under {quality.unclear_below:g} maybe_unclear;"
        f" page fraction under {quality.min_page_fraction:g} or line height under"
        f" {quality.min_line_height_px:g} px (or none found) doc_small.",
        "",
        "| Photo | Shorter side (px) | Sharpness | Page fraction | Line height (px) | Gate |",
        "|---|---|---|---|---|---|",
    ]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path, nargs="?", default=FOLDER)
    args = parser.parse_args(argv)
    if not args.folder.is_dir():
        print(f"No folder {args.folder}", file=sys.stderr)
        return 2
    found = photos(args.folder)
    if not found:
        print(f"No .jpg, .jpeg or .png files in {args.folder}", file=sys.stderr)
        return 2
    quality = load_image_quality(PACK)
    print(table([(p.name, *measure(p, quality)) for p in found], quality))
    return 0


if __name__ == "__main__":
    sys.exit(main())
