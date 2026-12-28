// AudioWorklet: microphone samples -> mono 16 kHz PCM16 frames of ~100 ms (3200 bytes).
// Downsampling averages the input samples that fall into each output sample (a simple
// low-pass, so higher frequencies do not fold back as noise). Each frame is posted to the
// page with its RMS level (0..1) for the level bar. No audio is kept here.
//
// PcmFramer holds the arithmetic and does not depend on the Web Audio API, so
// tests/js/pcm_worklet.test.mjs runs it in Node. The processor is registered only where
// AudioWorkletProcessor exists (in the browser's audio thread).
"use strict";

// One float sample as a signed 16-bit integer: clamped to [-1, 1], scaled by 32767,
// rounded (so -1 -> -32767, 1 -> 32767). tests/test_pcm_worklet.py mirrors this in Python.
function toInt16(value) {
  const clamped = Math.max(-1, Math.min(1, value));
  return Math.round(clamped * 32767);
}

class PcmFramer {
  // inputRate: the AudioContext's sampleRate (often 48000 or 44100).
  // onFrame(Int16Array, rms) is called with each full frame of targetRate / 10 samples.
  constructor(inputRate, targetRate, onFrame) {
    if (!(inputRate >= targetRate)) throw new Error(`cannot downsample ${inputRate} Hz to ${targetRate} Hz`);
    // Exact integer counts (no fractional step that drifts): output sample n+1 is due once
    // inputs * targetRate >= (n + 1) * inputRate. E.g. 3 inputs per output at 48 kHz, 2.75625
    // on average at 44.1 kHz. Within 2^53 for days of audio.
    this.inputRate = inputRate;
    this.targetRate = targetRate;
    this.inputs = 0;
    this.outputs = 0;
    this.onFrame = onFrame;
    this.sum = 0;
    this.count = 0;
    this.frame = new Int16Array(Math.round(targetRate / 10));
    this.filled = 0;
    this.energy = 0;
  }

  push(channel) {
    for (let i = 0; i < channel.length; i += 1) {
      this.sum += channel[i];
      this.count += 1;
      this.inputs += 1;
      if (this.inputs * this.targetRate < (this.outputs + 1) * this.inputRate) continue;
      this.outputs += 1;
      const value = Math.max(-1, Math.min(1, this.sum / this.count));
      this.sum = 0;
      this.count = 0;
      this.energy += value * value;
      this.frame[this.filled] = toInt16(value);
      this.filled += 1;
      if (this.filled === this.frame.length) {
        const rms = Math.sqrt(this.energy / this.filled);
        const full = this.frame;
        this.frame = new Int16Array(full.length);
        this.filled = 0;
        this.energy = 0;
        this.onFrame(full, rms);
      }
    }
  }
}

if (typeof AudioWorkletProcessor !== "undefined") {
  class PcmCapture extends AudioWorkletProcessor {
    constructor(options) {
      super();
      const target = (options.processorOptions && options.processorOptions.targetRate) || 16000;
      this.framer = new PcmFramer(sampleRate, target, (frame, level) => {
        this.port.postMessage({ pcm: frame.buffer, level }, [frame.buffer]);
      });
    }

    process(inputs) {
      const channel = inputs[0] && inputs[0][0];
      if (channel) this.framer.push(channel);
      return true; // keep running even while the input has no data yet
    }
  }

  registerProcessor("pcm-capture", PcmCapture);
}

if (typeof module !== "undefined") module.exports = { PcmFramer, toInt16 };
