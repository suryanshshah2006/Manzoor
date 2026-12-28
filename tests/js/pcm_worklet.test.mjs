// Unit tests for the worklet's arithmetic (PcmFramer, toInt16), run in Node:
//   node --test tests/js
// tests/test_pcm_worklet.py runs this from pytest (when Node is installed). Synthetic signals only.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

const source = readFileSync(new URL("../../services/api/manzoor_api/static/pcm-worklet.js", import.meta.url), "utf8");
const sandbox = { module: { exports: {} }, Math, Int16Array, Error };
vm.runInNewContext(source, sandbox); // no AudioWorkletProcessor here: nothing is registered
const { PcmFramer, toInt16 } = sandbox.module.exports;

function frames(inputRate, signal) {
  const out = [];
  const framer = new PcmFramer(inputRate, 16000, (frame, rms) => out.push({ frame: Array.from(frame), rms }));
  for (let i = 0; i < signal.length; i += 128) framer.push(signal.subarray(i, i + 128)); // render quanta
  return out;
}

test("toInt16 scales and clamps", () => {
  assert.equal(toInt16(0), 0);
  assert.equal(toInt16(1), 32767);
  assert.equal(toInt16(-1), -32767);
  assert.equal(toInt16(0.5), 16384); // 16383.5 rounds up
  assert.equal(toInt16(-0.25), -8192); // -8191.75
  assert.equal(toInt16(2.5), 32767); // clamped, never wraps round to negative
  assert.equal(toInt16(-7), -32767);
});

test("48 kHz becomes 1600-sample (100 ms) frames at 16 kHz", () => {
  const signal = new Float32Array(48000).fill(0.25); // 1 s
  const out = frames(48000, signal);
  assert.equal(out.length, 10);
  for (const { frame, rms } of out) {
    assert.equal(frame.length, 1600);
    assert.ok(frame.every((v) => v === toInt16(0.25)));
    assert.ok(Math.abs(rms - 0.25) < 1e-6);
  }
});

test("44.1 kHz (a fractional step) keeps the 16 kHz sample count", () => {
  const out = frames(44100, new Float32Array(44100).fill(-0.5));
  assert.equal(out.length, 10); // 16,000 samples from 44,100
  assert.ok(out.every(({ frame }) => frame.every((v) => v === toInt16(-0.5))));
});

test("downsampling averages each group of input samples", () => {
  const signal = new Float32Array(4800);
  for (let i = 0; i < signal.length; i += 3) signal.set([0.3, 0.6, 0.9], i); // mean 0.6
  const [{ frame }] = frames(48000, signal);
  assert.ok(frame.every((v) => v === toInt16(0.6)));
});

test("a 440 Hz tone keeps its level; silence has RMS 0", () => {
  const tone = Float32Array.from({ length: 48000 }, (_, i) => 0.5 * Math.sin((2 * Math.PI * 440 * i) / 48000));
  const loud = frames(48000, tone);
  assert.ok(loud.every(({ rms }) => Math.abs(rms - 0.5 / Math.SQRT2) < 0.01));
  const quiet = frames(48000, new Float32Array(48000));
  assert.ok(quiet.every(({ rms, frame }) => rms === 0 && frame.every((v) => v === 0)));
});

test("a rate below 16 kHz is refused", () => {
  assert.throws(() => new PcmFramer(8000, 16000, () => {}), /cannot downsample/);
});
