/* 썰매 방울 · 별빛 차임 · 겨울 바람 — Web Audio API로 실시간 합성 (음원 파일 없음)
   브라우저 정책상 사용자가 한 번 클릭하거나 M 키를 눌러야 소리가 켜집니다. */
(() => {
'use strict';
if (new URLSearchParams(location.search).has('capture')) return;

let ac = null, master, reverb, panner, bellBus, on = false, bellTimer = null;

function impulse(seconds, decay) {
  const rate = ac.sampleRate, len = Math.floor(rate * seconds);
  const buf = ac.createBuffer(2, len, rate);
  for (let ch = 0; ch < 2; ch++) {
    const d = buf.getChannelData(ch);
    for (let i = 0; i < len; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / len, decay);
  }
  return buf;
}

function init() {
  ac = new (window.AudioContext || window.webkitAudioContext)();
  master = ac.createGain();
  master.gain.value = 0;
  const comp = ac.createDynamicsCompressor();
  master.connect(comp).connect(ac.destination);

  reverb = ac.createConvolver();
  reverb.buffer = impulse(3.2, 2.6);
  const wet = ac.createGain(); wet.gain.value = 0.45;
  reverb.connect(wet).connect(master);

  // 썰매 방울: 위치에 따라 좌우로 이동
  panner = ac.createStereoPanner();
  bellBus = ac.createGain(); bellBus.gain.value = 0;
  bellBus.connect(panner);
  panner.connect(master);
  panner.connect(reverb);

  // 겨울 바람 (필터링된 노이즈)
  const nb = ac.createBuffer(1, ac.sampleRate * 4, ac.sampleRate);
  const nd = nb.getChannelData(0);
  for (let i = 0; i < nd.length; i++) nd[i] = Math.random() * 2 - 1;
  const noise = ac.createBufferSource(); noise.buffer = nb; noise.loop = true;
  const bp = ac.createBiquadFilter(); bp.type = 'bandpass'; bp.frequency.value = 500; bp.Q.value = 0.6;
  const lfo = ac.createOscillator(); lfo.frequency.value = 0.07;
  const lfoAmt = ac.createGain(); lfoAmt.gain.value = 260;
  lfo.connect(lfoAmt).connect(bp.frequency);
  const windG = ac.createGain(); windG.gain.value = 0.05;
  noise.connect(bp).connect(windG).connect(master);
  noise.start(); lfo.start();

  // 은은한 패드 화음 (C add9)
  const pad = ac.createGain(); pad.gain.value = 0.028;
  const lp = ac.createBiquadFilter(); lp.type = 'lowpass'; lp.frequency.value = 900;
  pad.connect(lp); lp.connect(master); lp.connect(reverb);
  [130.81, 196.0, 293.66, 329.63].forEach((f, i) => {
    for (const det of [-6, 6]) {
      const o = ac.createOscillator(); o.type = 'sawtooth';
      o.frequency.value = f; o.detune.value = det + i;
      o.connect(pad); o.start();
    }
  });
}

function bell(time, gain) {
  // 금속성 비조화 배음 + 짧은 잡음 = 썰매 방울 한 번
  const base = 2200 + Math.random() * 500;
  [1, 1.47, 2.09, 2.76].forEach((m, k) => {
    const o = ac.createOscillator(); o.type = 'sine';
    o.frequency.value = base * m;
    const g = ac.createGain();
    const a = gain * [0.5, 0.3, 0.2, 0.12][k];
    g.gain.setValueAtTime(0, time);
    g.gain.linearRampToValueAtTime(a, time + 0.004);
    g.gain.exponentialRampToValueAtTime(0.0001, time + 0.18 + 0.1 / m);
    o.connect(g).connect(bellBus);
    o.start(time); o.stop(time + 0.4);
  });
}

function chime(time, freq, gain) {
  const o = ac.createOscillator(); o.type = 'sine'; o.frequency.value = freq;
  const o2 = ac.createOscillator(); o2.type = 'sine'; o2.frequency.value = freq * 4.01;
  const g = ac.createGain(), g2 = ac.createGain();
  g.gain.setValueAtTime(0, time);
  g.gain.linearRampToValueAtTime(gain, time + 0.01);
  g.gain.exponentialRampToValueAtTime(0.0001, time + 2.2);
  g2.gain.setValueAtTime(gain * 0.25, time);
  g2.gain.exponentialRampToValueAtTime(0.0001, time + 0.5);
  o.connect(g); o2.connect(g2);
  for (const n of [g, g2]) { n.connect(master); n.connect(reverb); }
  o.start(time); o2.start(time); o.stop(time + 2.4); o2.stop(time + 0.6);
}

function sparkleRun(dir) {
  // 문구가 드러날 때 반짝이는 펜타토닉 아르페지오
  const notes = [1046.5, 1174.7, 1318.5, 1568.0, 1760.0, 2093.0, 2349.3, 2637.0];
  const seq = dir > 0 ? notes : notes.slice().reverse();
  const t0 = ac.currentTime + 1.1;
  seq.forEach((f, i) => chime(t0 + i * 0.11, f, 0.07));
}

function bellLoop() {
  const st = window.__cardState || {};
  const now = ac.currentTime;
  if (st.flying) {
    const env = Math.sin(Math.PI * Math.min(1, Math.max(0, st.u)));
    bellBus.gain.setTargetAtTime(0.9 * env, now, 0.08);
    panner.pan.setTargetAtTime(Math.max(-1, Math.min(1, st.x * 2 - 1)), now, 0.05);
    bell(now + 0.01, 0.22 + Math.random() * 0.1);
    if (Math.random() < 0.6) bell(now + 0.05 + Math.random() * 0.04, 0.12);
  } else {
    bellBus.gain.setTargetAtTime(0, now, 0.2);
  }
  bellTimer = setTimeout(bellLoop, 105);
}

function setOn(v) {
  if (v && !ac) init();
  if (!ac) return;
  on = v;
  if (on) {
    ac.resume();
    master.gain.setTargetAtTime(0.8, ac.currentTime, 0.4);
    if (!bellTimer) bellLoop();
  } else {
    master.gain.setTargetAtTime(0, ac.currentTime, 0.2);
  }
  const ind = document.getElementById('sound');
  if (ind) {
    ind.textContent = on ? '♪ 사운드 켜짐 (M)' : '사운드 꺼짐 (M)';
    ind.classList.add('show');
    clearTimeout(ind._t);
    ind._t = setTimeout(() => ind.classList.remove('show'), 1800);
  }
}

window.addEventListener('card:pass', e => { if (on) sparkleRun(e.detail.dir); });
window.addEventListener('card:pause', e => { if (ac) (e.detail.paused ? ac.suspend() : on && ac.resume()); });
window.addEventListener('keydown', e => { if (e.target.closest('input, textarea, dialog[open]')) return; if (e.key === 'm' || e.key === 'M') setOn(!on); });
// 첫 클릭(전체화면 전환)과 함께 소리 켜기
if (new URLSearchParams(location.search).has('sound')) setTimeout(() => setOn(true), 300);
window.addEventListener('pointerdown', () => { if (!ac) setOn(true); }, { once: true });
})();
