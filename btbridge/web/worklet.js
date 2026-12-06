// Runs on the audio thread: packs mono 16-bit frames of exactly 10 ms.
class PCMCapture extends AudioWorkletProcessor {
  constructor(options) {
    super();
    this.n = options.processorOptions.frame;
    this.buf = new Int16Array(this.n);
    this.i = 0;
    this.peak = 0;
  }
  process(inputs) {
    const ch = inputs[0];
    if (!ch || !ch.length) return true;
    const a = ch[0], b = ch.length > 1 ? ch[1] : null;
    for (let k = 0; k < a.length; k++) {
      let s = b ? (a[k] + b[k]) * 0.5 : a[k];
      s = s > 1 ? 1 : s < -1 ? -1 : s;
      this.buf[this.i++] = s < 0 ? s * 32768 : s * 32767;
      const m = s < 0 ? -s : s;
      if (m > this.peak) this.peak = m;
      if (this.i === this.n) {
        this.port.postMessage({ pcm: this.buf, peak: this.peak }, [this.buf.buffer]);
        this.buf = new Int16Array(this.n);
        this.i = 0;
        this.peak = 0;
      }
    }
    return true;
  }
}
registerProcessor("pcm-capture", PCMCapture);
