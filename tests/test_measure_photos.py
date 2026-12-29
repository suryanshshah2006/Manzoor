"""tools/measure_photos.py: synthetic images only (the phone photos are git-ignored, not used)."""

import importlib.util
import io
import sys
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from manzoor_rules import JOURNEYS_DIR, load_image_quality

TOOL = Path(__file__).resolve().parents[1] / "tools" / "measure_photos.py"
QUALITY = load_image_quality(JOURNEYS_DIR / "gst_registration_proprietorship")


@pytest.fixture(scope="module")
def tool():
    spec = importlib.util.spec_from_file_location("measure_photos", TOOL)
    module = importlib.util.module_from_spec(spec)
    sys.modules["measure_photos"] = module
    spec.loader.exec_module(module)
    yield module
    del sys.modules["measure_photos"]


def page(fmt="PNG", size=(800, 1000), blur=0.0) -> bytes:
    image = Image.new("RGB", size, "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=28)
    for y in range(40, size[1] - 40, 48):
        draw.text((40, y), "SAMPLE text line 0123456789", fill="black", font=font)
    if blur:
        image = image.filter(ImageFilter.GaussianBlur(blur))
    out = io.BytesIO()
    image.save(out, fmt)
    return out.getvalue()


def far(blur=0.0) -> bytes:
    """A sharp page pasted small (about 5% of the frame) on a dark background."""
    frame = Image.new("RGB", (1200, 1600), (35, 35, 40))
    sheet = Image.open(io.BytesIO(page())).resize((268, 358), Image.Resampling.LANCZOS)
    frame.paste(sheet, (466, 621))
    if blur:
        frame = frame.filter(ImageFilter.GaussianBlur(blur))
    out = io.BytesIO()
    frame.save(out, "JPEG")
    return out.getvalue()


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    (tmp_path / "a_sharp.png").write_bytes(page())
    (tmp_path / "b_soft.JPG").write_bytes(page("JPEG", blur=2.0))
    (tmp_path / "c_blurred.jpeg").write_bytes(page("JPEG", blur=6.0))
    (tmp_path / "d_small.png").write_bytes(page(size=(500, 700)))
    (tmp_path / "e_broken.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\0" * 50)
    (tmp_path / "f_not_a_png.png").write_bytes(b"GIF89a" + b"\0" * 50)
    (tmp_path / "g_far.jpeg").write_bytes(far())
    (tmp_path / "h_far_soft.jpeg").write_bytes(far(blur=1.2))
    white = io.BytesIO()
    Image.new("L", (800, 1000), 255).save(white, "PNG")
    (tmp_path / "i_white.png").write_bytes(white.getvalue())
    (tmp_path / "notes.txt").write_text("not a photo", encoding="utf-8")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "x.png").write_bytes(page())
    return tmp_path


def test_only_photos_in_the_folder_itself_are_listed(tool, folder) -> None:
    assert [p.name for p in tool.photos(folder)] == [
        "a_sharp.png",
        "b_soft.JPG",
        "c_blurred.jpeg",
        "d_small.png",
        "e_broken.png",
        "f_not_a_png.png",
        "g_far.jpeg",
        "h_far_soft.jpeg",
        "i_white.png",
    ]


def test_each_photo_gets_the_gates_result(tool, folder) -> None:
    got = {p.name: tool.measure(p, QUALITY) for p in tool.photos(folder)}
    side, sharp, fraction, line, gate = got["a_sharp.png"]
    assert (side, gate) == ("800", "none") and float(sharp) >= QUALITY.unclear_below
    assert float(fraction) > 0.9 and float(line) >= QUALITY.min_line_height_px
    assert got["b_soft.JPG"][4] == "maybe_unclear"
    assert got["c_blurred.jpeg"][4] == "not_legible"
    assert got["d_small.png"][0] == "500" and got["d_small.png"][4] == "not_legible"
    assert got["g_far.jpeg"][4] == "doc_small"
    assert got["h_far_soft.jpeg"][4] == "maybe_unclear + doc_small"
    assert got["i_white.png"][3:] == ("-", "not_legible")  # no lines; blank: not sharp either
    refused = "refused: the image could not be read as a image/png file"
    assert got["e_broken.png"] == ("-", "-", "-", "-", refused)
    no_png = "refused: the file is not a image/png file"
    assert got["f_not_a_png.png"] == ("-", "-", "-", "-", no_png)


def test_main_prints_the_table(tool, folder, capsys) -> None:
    assert tool.main([str(folder)]) == 0
    out = capsys.readouterr().out
    assert out.startswith(
        "Thresholds: shorter side >= 600 px; sharpness: under 50 not_legible, under 1000"
        " maybe_unclear; page fraction under 0.13 or line height under 8 px (or none found)"
        " doc_small.\n\n| Photo | Shorter side (px) | Sharpness | Page fraction |"
        " Line height (px) | Gate |\n|---|"
    )
    assert "| c_blurred.jpeg | 800 |" in out and out.count("\n| ") == 10  # header + 9 photos


def test_main_without_photos_exits_2(tool, tmp_path, capsys) -> None:
    assert tool.main([str(tmp_path / "gone")]) == 2
    assert "No folder" in capsys.readouterr().err
    assert tool.main([str(tmp_path)]) == 2
    assert "No .jpg, .jpeg or .png files" in capsys.readouterr().err
