"""The browser worklet's 16 kHz PCM16 conversion, mirrored in Python.

to_int16 and frames() copy static/pcm-worklet.js (toInt16 and PcmFramer) line for line.
The cross-check runs the real JS in Node on the same synthetic signals and requires the
same samples, so the mirror cannot drift from the code the browser runs. Node is local: the
tests that need it are skipped where it is not installed. No audio files, no network.
"""

import json
import math
import shutil
import struct
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "services" / "api" / "manzoor_api" / "static"
WORKLET = STATIC / "pcm-worklet.js"
NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="Node is not installed")


def to_int16(value: float) -> int:
    clamped = max(-1.0, min(1.0, value))
    return math.floor(clamped * 32767 + 0.5)  # JS Math.round: halves round up


def frames(input_rate: int, signal: list[float], target_rate: int = 16_000):
    """Every full frame of PcmFramer: (samples, rms)."""
    if not input_rate >= target_rate:
        raise ValueError("cannot downsample")
    out, frame, energy, total = [], [], 0.0, 0.0
    count = inputs = outputs = 0
    size = round(target_rate / 10)
    for sample in signal:
        total += sample
        count += 1
        inputs += 1
        if inputs * target_rate < (outputs + 1) * input_rate:
            continue
        outputs += 1
        value = max(-1.0, min(1.0, total / count))
        total, count = 0.0, 0
        energy += value * value
        frame.append(to_int16(value))
        if len(frame) == size:
            out.append((frame, math.sqrt(energy / size)))
            frame, energy = [], 0.0
    return out


def float32(values: list[float]) -> list[float]:
    """As the browser's Float32Array holds them."""
    return list(struct.unpack(f"<{len(values)}f", struct.pack(f"<{len(values)}f", *values)))


def tone(rate: int, seconds: float, hz: float = 440, amplitude: float = 0.5) -> list[float]:
    n = int(rate * seconds)
    return float32([amplitude * math.sin(2 * math.pi * hz * i / rate) for i in range(n)])


# ---- the conversion --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "expected"),
    [(0, 0), (1, 32767), (-1, -32767), (0.5, 16384), (-0.25, -8192), (2.5, 32767), (-7, -32767)],
)
def test_float_to_pcm16_clamps_and_scales_by_32767(value, expected) -> None:
    assert to_int16(value) == expected


@pytest.mark.parametrize("rate", [48_000, 44_100, 32_000, 16_000])
def test_one_second_at_any_rate_is_ten_frames_of_100_ms(rate) -> None:
    out = frames(rate, float32([0.25] * rate))
    assert len(out) == 10 and all(len(f) == 1600 for f, _ in out)
    assert all(set(f) == {to_int16(0.25)} for f, _ in out)


def test_downsampling_averages_each_group() -> None:
    signal = float32([0.3, 0.6, 0.9] * 1600)  # 48 kHz: groups of 3, mean 0.6
    ((frame, _),) = frames(48_000, signal)
    assert set(frame) == {to_int16(sum(float32([0.3, 0.6, 0.9])) / 3)}


def test_rms_of_a_tone_and_of_silence() -> None:
    assert all(abs(rms - 0.5 / math.sqrt(2)) < 0.01 for _, rms in frames(48_000, tone(48_000, 1)))
    assert all(rms == 0 and set(f) == {0} for f, rms in frames(48_000, [0.0] * 48_000))


def test_a_rate_below_16_khz_is_refused() -> None:
    with pytest.raises(ValueError):
        frames(8_000, [0.0])


# ---- the mirror matches the JS the browser runs --------------------------------------------

_RUN_JS = r"""
const fs = require("fs"), vm = require("vm");
const sandbox = { module: { exports: {} }, Math, Int16Array, Error };
vm.runInNewContext(fs.readFileSync(process.argv[1], "utf8"), sandbox);
const { PcmFramer } = sandbox.module.exports;
const cases = JSON.parse(fs.readFileSync(0, "utf8"));
const results = cases.map(({ rate, signal }) => {
  const out = [];
  const framer = new PcmFramer(rate, 16000, (f, rms) => out.push([Array.from(f), rms]));
  const data = Float32Array.from(signal);
  for (let i = 0; i < data.length; i += 128) framer.push(data.subarray(i, i + 128));
  return out;
});
process.stdout.write(JSON.stringify(results));
"""


@needs_node
def test_python_mirror_equals_the_worklet_in_node() -> None:
    cases = [
        {"rate": 48_000, "signal": tone(48_000, 0.5), "frames": 5},
        {"rate": 44_100, "signal": tone(44_100, 0.5, hz=1000, amplitude=1.4), "frames": 5},  # clips
        {"rate": 48_000, "signal": float32([0.3, -0.7, 0.05] * 3200), "frames": 2},
    ]
    done = subprocess.run(
        [NODE, "-e", _RUN_JS, str(WORKLET)],
        input=json.dumps(cases),
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    for case, js in zip(cases, json.loads(done.stdout), strict=True):
        mirror = frames(case["rate"], case["signal"])
        assert [f for f, _ in mirror] == [f for f, _ in js] and len(mirror) == case["frames"]
        assert all(abs(a - b) < 1e-12 for (_, a), (_, b) in zip(mirror, js, strict=True))


@needs_node
def test_js_unit_tests_pass() -> None:
    done = subprocess.run(
        [NODE, "--test", str(ROOT / "tests" / "js")], capture_output=True, text=True, timeout=60
    )
    assert done.returncode == 0, done.stdout[-2000:]


# ---- the page wires the worklet so that it runs ---------------------------------------------


def test_worklet_keeps_running_and_registers_only_in_the_browser() -> None:
    js = WORKLET.read_text(encoding="utf-8")
    assert "return true;" in js and 'registerProcessor("pcm-capture"' in js
    assert 'typeof AudioWorkletProcessor !== "undefined"' in js


def test_page_resumes_the_context_in_the_click_and_mutes_the_graph() -> None:
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    click = js[js.index("async function toggleRecording") : js.index("async function startWorklet")]
    assert click.index("new AudioContext()") < click.index("ctx.resume()") < click.index("await ")
    assert "node.connect(mute).connect(ctx.destination)" in js and "mute.gain.value = 0" in js
    assert "SILENCE_CHECK_MS = 2000" in js and "switchToRecorder(" in js


def test_debug_logs_carry_no_transcript_text() -> None:
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    calls = [line for line in js.splitlines() if "voiceDebug(" in line]
    assert len(calls) >= 6
    assert not any(word in line for line in calls for word in ("message.text", "heard", "pcm)"))
