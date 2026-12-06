"use strict";
(() => {
  const $ = (id) => document.getElementById(id);
  const NS = "http://www.w3.org/2000/svg";
  const TICKS = 48;
  const S = { ws: null, ctx: null, stream: null, stream2: null, node: null, osc: null, running: false, seq: 0, rate: 48000,
              retry: 0, token: "", bytes: 0, dropped: 0, level: 0, shown: -1, wake: null, timers: [], lastBytes: 0, lastT: 0 };

  // Level ring: 48 ticks around the start button that light up with the signal.
  const ring = $("ticks"), ticks = [];
  for (let k = 0; k < TICKS; k++) {
    const a = (k / TICKS) * 2 * Math.PI - Math.PI / 2, c = Math.cos(a), s = Math.sin(a);
    const l = document.createElementNS(NS, "line");
    l.setAttribute("class", "tick");
    l.setAttribute("x1", 100 + c * 84); l.setAttribute("y1", 100 + s * 84);
    l.setAttribute("x2", 100 + c * 96); l.setAttribute("y2", 100 + s * 96);
    ring.appendChild(l); ticks.push(l);
  }
  function paintLevel() {
    const on = Math.round(Math.min(1, S.level * 1.6) * TICKS);
    if (on !== S.shown) { ticks.forEach((t, i) => t.classList.toggle("on", i < on)); S.shown = on; }
    S.level *= 0.92;
    requestAnimationFrame(paintLevel);
  }
  requestAnimationFrame(paintLevel);

  const chip = (state, text) => { $("chip").dataset.s = state; $("chipText").textContent = text; };
  const hint = (text) => { $("hint").textContent = text; };

  fetch("/api/info").then((r) => r.json()).then((j) => { $("mac").textContent = j.name; }).catch(() => {});
  const canTab = !!(navigator.mediaDevices && navigator.mediaDevices.getDisplayMedia) &&
                 !/Android|iPhone|iPad|iPod/i.test(navigator.userAgent);
  document.querySelectorAll("input[value=tab], input[value=mix]").forEach((i) => { i.disabled = !canTab; });
  $("modeNote").hidden = canTab;
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});

  function connect() {
    const q = S.token ? `?t=${encodeURIComponent(S.token)}` : "";
    const ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws${q}`);
    ws.binaryType = "arraybuffer";
    S.ws = ws;
    ws.onopen = () => { S.retry = 0; chip("live", "Streaming"); hint("Streaming. Audio plays from your Mac."); };
    ws.onmessage = (e) => {
      if (typeof e.data !== "string") return;
      try { $("rtt").textContent = Math.round(performance.now() - JSON.parse(e.data).t) + " ms"; } catch (_) {}
    };
    ws.onclose = () => {
      if (!S.running) return;
      if (S.token && S.retry >= 3) {                         // the Mac keeps refusing: the code changed
        localStorage.removeItem("btb-token");
        stop().then(() => showPairing("The code changed. Enter the new one from your Mac."));
        return;
      }
      chip("warn", "Reconnecting");
      hint("Lost the connection to your Mac. Trying again…");
      setTimeout(() => S.running && connect(), Math.min(2000, 150 * 2 ** S.retry++));
    };
    ws.onerror = () => ws.close();
  }

  function onFrame(e) {
    const { pcm, peak } = e.data;
    if (peak > S.level) S.level = peak;
    const seq = S.seq++ >>> 0;                       // always advance: the Mac conceals gaps
    const ws = S.ws;
    if (!ws || ws.readyState !== 1) return;
    if (ws.bufferedAmount > pcm.byteLength * 6) { S.dropped++; return; }   // never queue stale audio
    const buf = new ArrayBuffer(8 + pcm.byteLength), dv = new DataView(buf);
    dv.setUint8(0, 1); dv.setUint8(1, 1);
    dv.setUint16(2, Math.round(S.rate / 100), true);
    dv.setUint32(4, seq, true);
    new Int16Array(buf, 8).set(pcm);
    ws.send(buf);
    S.bytes += buf.byteLength;
  }

  async function keepAwake() {
    try { if ("wakeLock" in navigator) S.wake = await navigator.wakeLock.request("screen"); } catch (_) {}
  }
  document.addEventListener("visibilitychange", () => {
    if (!S.running) return;
    if (document.visibilityState === "visible") keepAwake();
    else chip("warn", "In background");
  });

  // ---- pairing (only when the Mac is in public Wi-Fi mode)
  function showPairing(msg) {
    $("pairCard").hidden = false;
    $("pairErr").textContent = "";
    chip("warn", "Pairing needed");
    hint(msg || "Enter the pairing code shown on your Mac.");
    $("pairCode").focus();
  }
  async function needsCode() {
    let info = { required: false, ok: false };
    try {
      const saved = localStorage.getItem("btb-token") || "";
      info = await (await fetch("/api/pair?t=" + encodeURIComponent(saved))).json();
      if (!info.required) { S.token = ""; return false; }
      if (info.ok) { S.token = saved; return false; }
    } catch (_) { return false; }
    localStorage.removeItem("btb-token");
    showPairing();
    return true;
  }
  $("pairBtn").addEventListener("click", async () => {
    $("pairErr").textContent = "";
    try {
      const r = await fetch("/api/pair", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ code: $("pairCode").value }) });
      if (!r.ok) { $("pairErr").textContent = "That code didn't work. Check the Mac, or wait a minute if you tried several times."; return; }
      localStorage.setItem("btb-token", (await r.json()).token);
      $("pairCard").hidden = true; $("pairCode").value = "";
      start();
    } catch (_) { $("pairErr").textContent = "Couldn't reach your Mac."; }
  });

  async function start() {
    if (S.running) return;
    try {
      chip("warn", "Starting");
      if (await needsCode()) return;
      if (!window.isSecureContext) throw new Error("Open this page with https:// so the browser allows audio capture.");
      const mode = document.querySelector("input[name=src]:checked").value;
      let ctx;
      try { ctx = new AudioContext({ sampleRate: 48000, latencyHint: "interactive" }); }
      catch (_) { ctx = new (window.AudioContext || window.webkitAudioContext)({ latencyHint: "interactive" }); }
      S.ctx = ctx; S.rate = ctx.sampleRate;
      await ctx.resume();
      await ctx.audioWorklet.addModule("/static/worklet.js");
      const node = new AudioWorkletNode(ctx, "pcm-capture", {
        numberOfInputs: 1, numberOfOutputs: 1, outputChannelCount: [1],
        processorOptions: { frame: Math.round(ctx.sampleRate / 100) } });
      let srcs = [];
      if (mode === "tone") {
        S.osc = ctx.createOscillator(); S.osc.frequency.value = 440;
        const g = ctx.createGain(); g.gain.value = 0.15;
        S.osc.connect(g); S.osc.start(); srcs = [g];
      } else {
        const raw = $("raw").checked, off = { echoCancellation: false, noiseSuppression: false, autoGainControl: false };
        if (mode === "mic" || mode === "mix") {                     // the phone/PC microphone
          S.stream = await navigator.mediaDevices.getUserMedia({
            audio: { echoCancellation: !raw, noiseSuppression: !raw, autoGainControl: !raw, channelCount: 1 } });
          srcs.push(ctx.createMediaStreamSource(S.stream));
        }
        if (mode === "tab" || mode === "mix") {                     // "background" audio: a tab or the system (desktop only)
          S.stream2 = await navigator.mediaDevices.getDisplayMedia({ video: true, audio: off });
          if (!S.stream2.getAudioTracks().length) throw new Error("No audio was shared. Tick “Share audio” in the picker.");
          S.stream2.getVideoTracks().forEach((t) => t.stop());
          srcs.push(ctx.createMediaStreamSource(S.stream2));
        }
      }
      const silent = ctx.createGain(); silent.gain.value = 0;      // keeps the graph pulling without playing locally
      srcs.forEach((x) => x.connect(node)); node.connect(silent); silent.connect(ctx.destination);
      node.port.onmessage = onFrame; S.node = node;

      S.running = true; S.seq = 0; S.bytes = 0; S.dropped = 0; S.lastBytes = 0; S.lastT = performance.now(); S.retry = 0;
      connect(); keepAwake();
      $("rate").textContent = (S.rate / 1000).toFixed(S.rate % 1000 ? 1 : 0) + " kHz";
      S.timers.push(setInterval(() => {
        if (S.ws && S.ws.readyState === 1) S.ws.send(JSON.stringify({ t: performance.now() }));
      }, 1000));
      S.timers.push(setInterval(() => {
        const now = performance.now();
        $("kbps").textContent = Math.round(((S.bytes - S.lastBytes) * 8) / (now - S.lastT)) + " kbps";
        $("drop").textContent = S.dropped;
        S.lastBytes = S.bytes; S.lastT = now;
      }, 1000));
      $("go").setAttribute("aria-pressed", "true"); $("go").setAttribute("aria-label", "Stop streaming");
      $("goLabel").textContent = "Stop";
      hint("Connecting to your Mac…");
    } catch (err) {
      await stop();
      chip("err", "Couldn’t start");
      hint(err && err.name === "NotAllowedError" ? "Microphone access was blocked. Allow it in the browser’s site settings, then tap Start." : String(err && err.message || err));
    }
  }

  async function stop() {
    S.running = false;
    S.timers.forEach(clearInterval); S.timers = [];
    try { if (S.ws) { S.ws.onclose = null; S.ws.close(); } } catch (_) {}
    try { if (S.osc) S.osc.stop(); } catch (_) {}
    try { [S.stream, S.stream2].forEach((st) => st && st.getTracks().forEach((t) => t.stop())); } catch (_) {}
    try { if (S.ctx) await S.ctx.close(); } catch (_) {}
    try { if (S.wake) await S.wake.release(); } catch (_) {}
    S.ws = S.ctx = S.stream = S.stream2 = S.node = S.osc = S.wake = null;
    $("go").setAttribute("aria-pressed", "false"); $("go").setAttribute("aria-label", "Start streaming");
    $("goLabel").textContent = "Start";
    $("kbps").textContent = $("rtt").textContent = "–";
    chip("idle", "Ready");
    hint("Sends this phone’s audio to your Mac. Plug your headphones into the Mac.");
  }

  $("go").addEventListener("click", () => (S.running ? stop() : start()));
})();
