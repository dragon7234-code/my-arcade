(() => {
'use strict';

/* ───────── 설정 ───────── */
const PASS = 5.0;            // 썰매가 화면을 가로지르는 시간(초)
const GAP = 0.8;             // 다음 비행까지 쉬는 시간(초)
const CYCLE = PASS + GAP;
const INTRO = 1.2;           // 첫 비행 전 눈만 내리는 시간
const now0 = new Date();
const YEAR = now0.getMonth() >= 9 ? now0.getFullYear() + 1 : now0.getFullYear();
const PHRASES = [
  { main: 'Merry Christmas!', sub: '' },
  { main: 'Happy New Year!', sub: '\u2726  ' + YEAR + '  \u2726' },
];
const FONT = '"Great Vibes", "Segoe Script", "Brush Script MT", cursive';

const cv = document.getElementById('c');
const ctx = cv.getContext('2d');
let W, H, DPR, s;
let skyC, landC, nearC, vignC, maskC, maskG;
let textC = [], textY = 0, textH = 0;
let stars = [], flakes = [], bokeh = [], trail = [];
let sprGold, sprWhite, sprIce, sprRed, sprSnow;

/* ───────── 유틸 ───────── */
function mulberry32(a) {
  return function () {
    a |= 0; a = a + 0x6D2B79F5 | 0;
    let t = Math.imul(a ^ a >>> 15, 1 | a);
    t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
    return ((t ^ t >>> 14) >>> 0) / 4294967296;
  };
}
const rand = mulberry32(20261225);   // 결정적 난수: 영상 내보내기 때 매번 같은 결과
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const smooth = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };

function layer(w, h) {
  const c = document.createElement('canvas');
  c.width = Math.max(1, Math.round(w * DPR));
  c.height = Math.max(1, Math.round(h * DPR));
  const g = c.getContext('2d');
  g.setTransform(DPR, 0, 0, DPR, 0, 0);
  return [c, g];
}

function glowSprite(r, g, b, core) {
  const c = document.createElement('canvas');
  c.width = c.height = 64;
  const x = c.getContext('2d');
  const gr = x.createRadialGradient(32, 32, 0, 32, 32, 32);
  gr.addColorStop(0, `rgba(255,255,255,1)`);
  gr.addColorStop(core, `rgba(${r},${g},${b},0.9)`);
  gr.addColorStop(0.45, `rgba(${r},${g},${b},0.25)`);
  gr.addColorStop(1, `rgba(${r},${g},${b},0)`);
  x.fillStyle = gr;
  x.fillRect(0, 0, 64, 64);
  return c;
}

/* ───────── 유럽 전나무 ───────── */
function drawFir(g, x, by, h, col, snow, rnd, snowAmt) {
  const w = h * 0.4;
  const tiers = clamp(Math.round(h / (26 * s)), 6, 16);
  const top = by - h, body = h * 0.9, step = body / tiers;
  g.fillStyle = col;
  g.fillRect(x - h * 0.018, by - h * 0.12, h * 0.036, h * 0.13);
  for (let i = 0; i < tiers; i++) {
    const t1 = (i + 1) / tiers;
    const ay = top + Math.max(0, i * step - step * 0.55);
    const byy = top + (i + 1) * step + step * 0.25;
    const hw = w / 2 * (0.1 + 0.9 * Math.pow(t1, 0.9)) * (0.9 + rnd() * 0.2);
    const droop = step * 0.35;
    g.beginPath();
    g.moveTo(x, ay);
    g.quadraticCurveTo(x + hw * 0.45, ay + (byy - ay) * 0.55, x + hw, byy + droop * 0.6);
    const n = 2 * (2 + Math.floor(hw / (14 * s)));
    for (let k = 1; k < n; k++) {
      const fx = 1 - 2 * k / n, px = x + hw * fx;
      const tip = k % 2 === 0;
      const py = tip ? byy + droop * Math.abs(fx) * 0.6 + rnd() * step * 0.1
                     : byy - step * 0.28 * (1 - 0.5 * Math.abs(fx));
      g.lineTo(px + (rnd() - 0.5) * hw * 0.08, py);
    }
    g.lineTo(x - hw, byy + droop * 0.6);
    g.quadraticCurveTo(x - hw * 0.45, ay + (byy - ay) * 0.55, x, ay);
    g.fillStyle = col;
    g.fill();

    if (snowAmt > 0) {
      const f = 0.42 + rnd() * 0.25 * snowAmt;
      const sy = ay + (byy - ay) * f;
      const sx = hw * f * 0.95;
      g.beginPath();
      g.moveTo(x, ay);
      g.quadraticCurveTo(x + sx * 0.45, ay + (sy - ay) * 0.55, x + sx, sy + droop * 0.3);
      const m = 3 + Math.floor(sx / (9 * s));
      for (let k = 1; k <= m; k++) {
        const fx = 1 - 2 * k / m, px = x + sx * fx;
        const py = sy - Math.abs(Math.sin(k * 1.7 + rnd() * 3)) * step * 0.16
                      - (1 - Math.abs(fx)) * step * 0.1 + (k === m ? droop * 0.3 : 0);
        g.lineTo(px, py);
      }
      g.quadraticCurveTo(x - sx * 0.45, ay + (sy - ay) * 0.55, x, ay);
      g.fillStyle = snow;
      g.fill();
    }
  }
}

function groundBand(g, yFn, top, colA, colB) {
  g.beginPath();
  g.moveTo(0, H);
  for (let x = 0; x <= W + 8; x += 8) g.lineTo(x, yFn(x));
  g.lineTo(W, H);
  g.closePath();
  const gr = g.createLinearGradient(0, top, 0, H);
  gr.addColorStop(0, colA);
  gr.addColorStop(1, colB);
  g.fillStyle = gr;
  g.fill();
}

/* ───────── 장면 구성 (리사이즈마다) ───────── */
function build() {
  DPR = Math.min(window.devicePixelRatio || 1, 2);
  W = window.innerWidth; H = window.innerHeight;
  s = Math.min(H / 1080, W / 1920 * 1.25);
  cv.width = Math.round(W * DPR); cv.height = Math.round(H * DPR);

  sprGold = glowSprite(255, 205, 110, 0.12);
  sprWhite = glowSprite(235, 240, 255, 0.12);
  sprIce = glowSprite(150, 200, 255, 0.12);
  sprRed = glowSprite(255, 60, 50, 0.15);
  sprSnow = glowSprite(235, 242, 255, 0.3);

  /* 하늘 + 달 */
  let g;
  [skyC, g] = layer(W, H);
  let gr = g.createLinearGradient(0, 0, 0, H);
  gr.addColorStop(0, '#03071a');
  gr.addColorStop(0.35, '#0a1636');
  gr.addColorStop(0.62, '#1d3160');
  gr.addColorStop(0.8, '#3a5384');
  gr.addColorStop(1, '#4a6290');
  g.fillStyle = gr; g.fillRect(0, 0, W, H);
  const mx = W * 0.76, my = H * 0.2, mr = H * 0.055;
  gr = g.createRadialGradient(mx, my, mr * 0.8, mx, my, mr * 7);
  gr.addColorStop(0, 'rgba(255,244,214,0.35)');
  gr.addColorStop(0.3, 'rgba(200,215,255,0.10)');
  gr.addColorStop(1, 'rgba(200,215,255,0)');
  g.fillStyle = gr; g.fillRect(0, 0, W, H);
  gr = g.createRadialGradient(mx - mr * 0.3, my - mr * 0.3, mr * 0.1, mx, my, mr);
  gr.addColorStop(0, '#fffdf2'); gr.addColorStop(1, '#efe3bd');
  g.fillStyle = gr; g.beginPath(); g.arc(mx, my, mr, 0, Math.PI * 2); g.fill();
  g.fillStyle = 'rgba(190,175,140,0.22)';
  [[-0.3, -0.2, 0.22], [0.25, 0.1, 0.16], [-0.05, 0.38, 0.12], [0.35, -0.35, 0.09]].forEach(([dx, dy, r]) => {
    g.beginPath(); g.arc(mx + dx * mr, my + dy * mr, r * mr, 0, Math.PI * 2); g.fill();
  });

  /* 별 */
  const rs = mulberry32(11);
  stars = [];
  const nStars = Math.round(W * H / 7000);
  for (let i = 0; i < nStars; i++) {
    stars.push({ x: rs() * W, y: Math.pow(rs(), 1.4) * H * 0.68, r: (0.4 + rs() * rs() * 1.6) * Math.max(s, 0.6),
      a: 0.35 + rs() * 0.65, f: 0.6 + rs() * 2.5, p: rs() * 6.28 });
  }

  /* 먼 숲 · 중간 숲 · 설원 */
  const rnd = mulberry32(2025);
  [landC, g] = layer(W, H);
  const y1 = x => H * 0.665 + Math.sin(x / W * 6 + 1) * H * 0.016 + Math.sin(x / W * 17) * H * 0.006;
  // 아주 먼 숲 (안개 낀)
  let list = [];
  for (let i = 0, n = Math.round(W / 9); i < n; i++) list.push({ x: rnd() * W, h: H * (0.07 + rnd() * 0.08) });
  list.sort((a, b) => a.h - b.h).forEach(t => drawFir(g, t.x, y1(t.x) - H * 0.012, t.h, '#2c4369', '#6f88ad', rnd, 0.8));
  gr = g.createLinearGradient(0, H * 0.5, 0, H * 0.7);
  gr.addColorStop(0, 'rgba(120,150,195,0)'); gr.addColorStop(1, 'rgba(120,150,195,0.35)');
  g.fillStyle = gr; g.fillRect(0, H * 0.5, W, H * 0.2);
  // 먼 숲
  list = [];
  for (let i = 0, n = Math.round(W / 16); i < n; i++) list.push({ x: rnd() * W, h: H * (0.1 + rnd() * 0.12) });
  list.sort((a, b) => a.h - b.h).forEach(t => drawFir(g, t.x, y1(t.x) + H * 0.01, t.h, '#1c3152', '#8aa2c4', rnd, 1));
  groundBand(g, x => y1(x) + H * 0.008, H * 0.64, '#7f97bb', '#a7bbd8');
  // 중간 숲
  const y2 = x => H * 0.79 + Math.sin(x / W * 4 + 2) * H * 0.022 + Math.sin(x / W * 11 + 1) * H * 0.008;
  gr = g.createLinearGradient(0, H * 0.62, 0, H * 0.8);
  gr.addColorStop(0, 'rgba(160,185,220,0)'); gr.addColorStop(1, 'rgba(160,185,220,0.25)');
  g.fillStyle = gr; g.fillRect(0, H * 0.62, W, H * 0.18);
  list = [];
  for (let i = 0, n = Math.round(W / 38); i < n; i++) {
    let x = rnd() * W;
    if (x > W * 0.3 && x < W * 0.7 && rnd() < 0.5) x = rnd() < 0.5 ? x - W * 0.25 : x + W * 0.25;
    list.push({ x, h: H * (0.17 + rnd() * 0.17) });
  }
  list.sort((a, b) => a.h - b.h).forEach(t => drawFir(g, t.x, y2(t.x) + H * 0.012, t.h, '#0f2238', '#c3d3e8', rnd, 1.2));
  groundBand(g, y2, H * 0.76, '#c4d3e8', '#e3ebf6');
  // 설원 반짝임
  for (let i = 0; i < W / 6; i++) {
    const x = rnd() * W, y = y2(x) + rnd() * (H - y2(x));
    g.fillStyle = `rgba(255,255,255,${0.3 + rnd() * 0.6})`;
    g.fillRect(x, y, 1.2 * s + 0.4, 1.2 * s + 0.4);
  }

  /* 화면을 감싸는 앞쪽 큰 전나무 */
  const rn = mulberry32(77);
  [nearC, g] = layer(W, H);
  const near = [
    { x: -W * 0.02, h: H * 0.92 }, { x: W * 0.07, h: H * 0.7 }, { x: W * 0.13, h: H * 0.48 },
    { x: W * 1.02, h: H * 0.95 }, { x: W * 0.935, h: H * 0.68 }, { x: W * 0.875, h: H * 0.45 },
  ];
  near.sort((a, b) => a.h - b.h).forEach(t => drawFir(g, t.x, H * 1.03, t.h, '#06121c', '#dbe6f3', rn, 1.3));
  const y3 = x => H * 0.955 + Math.sin(x / W * 3.2 + 0.5) * H * 0.02;
  groundBand(g, y3, H * 0.93, '#e8f0fa', '#cdd9ea');

  /* 비네트 */
  [vignC, g] = layer(W, H);
  gr = g.createRadialGradient(W / 2, H * 0.45, Math.min(W, H) * 0.35, W / 2, H * 0.5, Math.max(W, H) * 0.75);
  gr.addColorStop(0, 'rgba(0,0,0,0)'); gr.addColorStop(1, 'rgba(0,0,10,0.55)');
  g.fillStyle = gr; g.fillRect(0, 0, W, H);

  /* 눈송이 */
  const rf = mulberry32(5);
  flakes = [];
  const nF = Math.round(W * H / 3600);
  for (let i = 0; i < nF; i++) {
    const z = rf();
    flakes.push({ x: rf() * W, y: rf() * H, z, r: (0.6 + z * 2.2) * s + 0.3, v: (22 + z * 75) * s,
      sw: (8 + z * 25) * s, f: 0.4 + rf() * 1.2, p: rf() * 6.28 });
  }
  bokeh = [];
  for (let i = 0; i < Math.round(W / 45); i++) {
    bokeh.push({ x: rf() * W, y: rf() * H, r: (5 + rf() * 9) * s, v: (90 + rf() * 70) * s,
      sw: 30 * s, f: 0.3 + rf() * 0.6, p: rf() * 6.28, a: 0.25 + rf() * 0.35 });
  }

  /* 문구 */
  [maskC, maskG] = layer(W, H * 0.4);
  renderText();
  trail = [];
}

function renderText() {
  textH = H * 0.4;
  textY = H * 0.445 - textH / 2;
  textC = PHRASES.map(ph => {
    const [c, g] = layer(W, textH);
    const size = Math.min(H * 0.16, W * 0.095);
    const cy = ph.sub ? textH * 0.44 : textH * 0.52;
    g.textAlign = 'center';
    g.textBaseline = 'middle';
    g.font = `${size}px ${FONT}`;
    const gr = g.createLinearGradient(0, cy - size * 0.5, 0, cy + size * 0.5);
    gr.addColorStop(0, '#fffbe8');
    gr.addColorStop(0.45, '#f7dc8c');
    gr.addColorStop(1, '#d19a3c');
    // 영사 시 가독성을 위한 어두운 후광
    g.shadowColor = 'rgba(2,6,24,0.95)';
    g.shadowBlur = size * 0.45;
    g.fillStyle = 'rgba(2,6,24,0.5)';
    g.fillText(ph.main, W / 2, cy);
    // 바깥 빛번짐
    g.shadowColor = 'rgba(255,200,110,0.85)';
    g.shadowBlur = size * 0.35;
    g.fillStyle = gr;
    g.fillText(ph.main, W / 2, cy);
    g.shadowBlur = size * 0.1;
    g.shadowColor = 'rgba(255,240,200,0.9)';
    g.fillText(ph.main, W / 2, cy);
    if (ph.sub) {
      const ss = size * 0.36;
      g.font = `600 ${ss}px "Georgia", "Times New Roman", serif`;
      g.shadowBlur = ss * 0.6;
      g.shadowColor = 'rgba(255,210,130,0.9)';
      g.fillStyle = '#fbe7b0';
      g.fillText(ph.sub, W / 2, cy + size * 0.78);
    }
    return c;
  });
}

/* ───────── 루돌프와 친구들 ───────── */
function leg(g, hx, hy, a, a2, len) {
  const kx = hx + Math.sin(a) * len, ky = hy + Math.cos(a) * len;
  const fx = kx + Math.sin(a2) * len * 0.95, fy = ky + Math.cos(a2) * len * 0.95;
  g.beginPath(); g.moveTo(hx, hy); g.lineTo(kx, ky); g.lineTo(fx, fy); g.stroke();
  return [fx, fy];
}

function drawDeer(g, ph, lead) {
  g.lineCap = 'round'; g.lineJoin = 'round';
  // 다리 (먼 쪽 → 가까운 쪽)
  for (let side = 0; side < 2; side++) {
    const o = side === 0 ? 0.45 : 0;
    g.strokeStyle = side === 0 ? '#3b2213' : '#5b3a21';
    g.lineWidth = side === 0 ? 3 : 3.6;
    const sf = Math.sin(ph + o), sb = Math.sin(ph + o + 1.2);
    leg(g, 15, 4, 1.0 + 0.5 * sf, 0.2 + 0.9 * (0.5 + 0.5 * sf), 13);
    leg(g, -17, 4, -1.0 + 0.45 * sb, -0.2 - 0.8 * (0.5 - 0.5 * sb), 13);
  }
  // 꼬리
  g.fillStyle = '#f3ead8';
  g.beginPath(); g.ellipse(-27, -6, 5, 3, -0.5, 0, Math.PI * 2); g.fill();
  // 몸통
  let gr = g.createLinearGradient(0, -12, 0, 12);
  gr.addColorStop(0, '#9a6236'); gr.addColorStop(1, '#5e3a1f');
  g.fillStyle = gr;
  g.beginPath(); g.ellipse(0, 0, 27, 11.5, 0, 0, Math.PI * 2); g.fill();
  g.fillStyle = 'rgba(240,220,190,0.45)';
  g.beginPath(); g.ellipse(2, 6, 18, 4.5, 0, 0, Math.PI * 2); g.fill();
  // 목
  g.fillStyle = '#86542d';
  g.beginPath();
  g.moveTo(13, -7); g.quadraticCurveTo(22, -19, 29, -27);
  g.lineTo(37, -22); g.quadraticCurveTo(29, -8, 22, 5); g.closePath(); g.fill();
  // 뿔
  g.strokeStyle = '#e0cba4'; g.lineWidth = 1.8;
  g.beginPath();
  g.moveTo(31, -31); g.quadraticCurveTo(27, -40, 22, -47);
  g.moveTo(27, -40); g.lineTo(31, -48);
  g.moveTo(24, -44); g.lineTo(18, -47);
  g.moveTo(34, -31); g.quadraticCurveTo(33, -40, 30, -50);
  g.moveTo(32, -42); g.lineTo(37, -47);
  g.stroke();
  // 머리
  g.fillStyle = '#8c5a31';
  g.beginPath(); g.ellipse(36, -27, 9, 6, 0.35, 0, Math.PI * 2); g.fill();
  g.beginPath(); g.ellipse(43, -23, 5.5, 4.2, 0.3, 0, Math.PI * 2); g.fill();
  // 귀
  g.fillStyle = '#6e4424';
  g.beginPath(); g.moveTo(30, -31); g.lineTo(24, -36); g.lineTo(31, -34); g.closePath(); g.fill();
  // 눈
  g.fillStyle = '#111';
  g.beginPath(); g.arc(37, -29, 1.3, 0, Math.PI * 2); g.fill();
  // 코
  g.fillStyle = lead ? '#ff3b30' : '#2a1a10';
  g.beginPath(); g.arc(48, -21.5, lead ? 2.8 : 2, 0, Math.PI * 2); g.fill();
  // 마구 + 방울
  g.strokeStyle = '#b3122a'; g.lineWidth = 3;
  g.beginPath(); g.moveTo(10, -10); g.quadraticCurveTo(13, 0, 9, 11); g.stroke();
  g.beginPath(); g.moveTo(19, -12); g.quadraticCurveTo(27, -9, 31, -21); g.stroke();
  g.fillStyle = '#f5c84c';
  [[12, -3], [12, 5], [25, -9]].forEach(([x, y]) => { g.beginPath(); g.arc(x, y, 2, 0, Math.PI * 2); g.fill(); });
}

function drawSleigh(g, t) {
  // 선물 자루
  g.fillStyle = '#7f5228';
  g.beginPath(); g.ellipse(-58, -24, 19, 22, -0.15, 0, Math.PI * 2); g.fill();
  g.fillStyle = '#2f8a55'; g.fillRect(-73, -52, 17, 15);
  g.fillStyle = '#3c6fc0'; g.fillRect(-57, -49, 14, 13);
  g.fillStyle = '#f5c84c';
  g.fillRect(-66, -52, 3, 15); g.fillRect(-73, -46, 17, 3);
  g.fillRect(-51, -49, 2.5, 13); g.fillRect(-57, -44, 14, 2.5);
  // 산타 몸
  g.fillStyle = '#c8182f';
  g.beginPath(); g.ellipse(-18, -20, 17, 19, 0, 0, Math.PI * 2); g.fill();
  g.fillStyle = '#f4f1ea'; g.fillRect(-21, -38, 6, 26);
  // 얼굴
  g.fillStyle = '#f2c6a2';
  g.beginPath(); g.arc(-12, -46, 8, 0, Math.PI * 2); g.fill();
  // 수염
  g.fillStyle = '#f7f6f2';
  g.beginPath();
  g.moveTo(-20, -46); g.quadraticCurveTo(-21, -30, -10, -27);
  g.quadraticCurveTo(-1, -31, -4, -45); g.quadraticCurveTo(-8, -41, -12, -42);
  g.quadraticCurveTo(-16, -41, -20, -46); g.fill();
  g.fillStyle = '#111';
  g.beginPath(); g.arc(-7, -48.5, 1.2, 0, Math.PI * 2); g.fill();
  g.fillStyle = '#e8907a';
  g.beginPath(); g.arc(-4.5, -45.5, 1.8, 0, Math.PI * 2); g.fill();
  // 모자
  const flop = Math.sin(t * 6) * 1.5;
  g.fillStyle = '#c8182f';
  g.beginPath();
  g.moveTo(-21, -51); g.lineTo(-3, -51);
  g.quadraticCurveTo(-7, -63, -19, -66 + flop);
  g.quadraticCurveTo(-28, -66 + flop, -33, -58 + flop);
  g.quadraticCurveTo(-24, -60, -21, -51); g.fill();
  g.fillStyle = '#f7f6f2';
  g.beginPath(); g.ellipse(-12, -51.5, 10.5, 3.2, 0, 0, Math.PI * 2); g.fill();
  g.beginPath(); g.arc(-33, -57 + flop, 3.6, 0, Math.PI * 2); g.fill();

  // 썰매 몸체
  g.beginPath();
  g.moveTo(-78, 16); g.lineTo(48, 16);
  g.quadraticCurveTo(72, 16, 74, -4);
  g.quadraticCurveTo(76, -18, 62, -16);
  g.quadraticCurveTo(56, -15, 52, -8);
  g.lineTo(10, -6);
  g.quadraticCurveTo(-30, -4, -48, -14);
  g.quadraticCurveTo(-58, -36, -74, -40);
  g.quadraticCurveTo(-90, -42, -92, -30);
  g.quadraticCurveTo(-92, -22, -82, -22);
  g.quadraticCurveTo(-80, 0, -78, 16);
  g.closePath();
  const gr = g.createLinearGradient(0, -42, 0, 16);
  gr.addColorStop(0, '#ec3349'); gr.addColorStop(1, '#7d0c1d');
  g.fillStyle = gr; g.fill();
  g.strokeStyle = '#f2c14e'; g.lineWidth = 2.4; g.stroke();
  // 금장 소용돌이
  g.lineWidth = 1.6;
  g.beginPath(); g.arc(-28, 5, 6, 0.3, 5.2); g.stroke();
  g.beginPath(); g.arc(-12, 5, 6, Math.PI + 0.3, Math.PI + 5.2); g.stroke();
  g.beginPath(); g.moveTo(5, 5); g.lineTo(40, 5); g.stroke();
  // 팔 + 장갑
  g.strokeStyle = '#c8182f'; g.lineWidth = 6.5; g.lineCap = 'round';
  g.beginPath(); g.moveTo(-14, -30); g.quadraticCurveTo(0, -30, 12, -25); g.stroke();
  g.fillStyle = '#2b2b2b';
  g.beginPath(); g.arc(13, -25, 3.8, 0, Math.PI * 2); g.fill();
  // 썰매 날
  g.strokeStyle = '#f2c14e'; g.lineWidth = 3.2;
  g.beginPath();
  g.moveTo(-88, 28); g.lineTo(60, 28);
  g.quadraticCurveTo(96, 28, 92, 8);
  g.quadraticCurveTo(88, -3, 79, 3);
  g.stroke();
  g.lineWidth = 2.6;
  g.beginPath(); g.moveTo(-58, 16); g.lineTo(-58, 28); g.moveTo(32, 16); g.lineTo(32, 28); g.stroke();
}

const DEER_N = 4, DEER_X0 = 170, DEER_DX = 92;
function deerPos(i, t) {
  return [DEER_X0 + i * DEER_DX, -10 - i * 4 + Math.sin(t * 9 + i * 0.9) * 3.5];
}

function drawTeam(g, t, gx, gy, dir, tilt, S) {
  // 마법 빛
  g.save();
  g.globalCompositeOperation = 'lighter';
  g.globalAlpha = 0.28;
  const gw = 520 * S;
  g.drawImage(sprGold, gx + dir * 150 * S - gw / 2, gy - gw * 0.35, gw, gw * 0.7);
  g.restore();

  g.save();
  g.translate(gx, gy);
  g.rotate(tilt);
  g.scale(dir * S, S);

  // 고삐
  g.strokeStyle = 'rgba(70,40,20,0.9)'; g.lineWidth = 1.6;
  let px = 70, py = -2;
  for (let i = 0; i < DEER_N; i++) {
    const [dx, dy] = deerPos(i, t);
    g.beginPath(); g.moveTo(px, py);
    g.quadraticCurveTo((px + dx - 26) / 2, (py + dy) / 2 + 6, dx - 26, dy);
    g.stroke();
    px = dx + 12; py = dy - 4;
  }
  g.strokeStyle = 'rgba(245,205,110,0.85)'; g.lineWidth = 1.1;
  for (let i = 0; i < DEER_N; i++) {
    const [dx, dy] = deerPos(i, t);
    g.beginPath(); g.moveTo(13, -25);
    g.quadraticCurveTo((13 + dx + 22) / 2, (dy - 25) / 2 + 14, dx + 22, dy - 12);
    g.stroke();
  }

  for (let i = 0; i < DEER_N; i++) {
    const [dx, dy] = deerPos(i, t);
    g.save(); g.translate(dx, dy);
    drawDeer(g, t * 9 + i * 0.9, i === DEER_N - 1);
    g.restore();
  }
  drawSleigh(g, t);
  g.restore();

  // 선두 사슴 빨간 코 빛
  const [lx, ly] = deerPos(DEER_N - 1, t);
  const p = toScreen(lx + 48, ly - 21.5, gx, gy, dir, tilt, S);
  g.save();
  g.globalCompositeOperation = 'lighter';
  g.globalAlpha = 0.75 + Math.sin(t * 7) * 0.2;
  const rr = 46 * S;
  g.drawImage(sprRed, p[0] - rr / 2, p[1] - rr / 2, rr, rr);
  g.restore();
}

function toScreen(lx, ly, gx, gy, dir, tilt, S) {
  const X = dir * lx * S, Y = ly * S, c = Math.cos(tilt), sn = Math.sin(tilt);
  return [gx + c * X - sn * Y, gy + sn * X + c * Y];
}

/* ───────── 별빛 발자국 ───────── */
function emit(x, y, big) {
  const sprites = [sprGold, sprGold, sprWhite, sprIce];
  const life = big ? 3.5 + rand() * 2.5 : 1.8 + rand() * 2.4;
  trail.push({
    x: x + (rand() - 0.5) * 8 * s, y: y + (rand() - 0.5) * 8 * s,
    vx: (rand() - 0.5) * 18 * s, vy: (8 + rand() * 26) * s,
    life, max: life,
    size: big ? (9 + rand() * 7) * s : (2.5 + rand() * 5) * s,
    spr: big ? sprGold : sprites[(rand() * sprites.length) | 0],
    tw: 4 + rand() * 8, tp: rand() * 6.28, star: big || rand() < 0.18,
  });
  if (trail.length > 3000) trail.splice(0, trail.length - 3000);
}

function drawTrail(dt, t) {
  ctx.save();
  ctx.globalCompositeOperation = 'lighter';
  ctx.lineCap = 'round';
  for (let i = trail.length - 1; i >= 0; i--) {
    const p = trail[i];
    p.life -= dt;
    if (p.life <= 0) { trail.splice(i, 1); continue; }
    p.x += p.vx * dt; p.y += p.vy * dt; p.vx *= 0.985;
    const k = p.life / p.max;
    const tw = 0.65 + 0.35 * Math.sin(t * p.tw + p.tp);
    const a = Math.min(1, k * 1.6) * tw * Math.min(1, (p.max - p.life) * 8);
    const sz = p.size * (0.6 + 0.4 * k);
    ctx.globalAlpha = a;
    ctx.drawImage(p.spr, p.x - sz * 2, p.y - sz * 2, sz * 4, sz * 4);
    if (p.star) {
      const L = sz * 2.4 * tw;
      ctx.strokeStyle = 'rgba(255,248,225,1)';
      ctx.lineWidth = Math.max(0.8, sz * 0.14);
      ctx.beginPath();
      ctx.moveTo(p.x - L, p.y); ctx.lineTo(p.x + L, p.y);
      ctx.moveTo(p.x, p.y - L); ctx.lineTo(p.x, p.y + L);
      ctx.stroke();
    }
  }
  ctx.restore();
}

/* ───────── 눈 ───────── */
function drawSnow(dt, t, from, to) {
  const wind = Math.sin(t * 0.13) * 18 * s;
  ctx.fillStyle = '#eef4ff';
  for (const bucket of [[from, (from + to) / 2], [(from + to) / 2, to]]) {
    ctx.globalAlpha = 0.45 + bucket[1] * 0.5;
    ctx.beginPath();
    for (const f of flakes) {
      if (f.z < bucket[0] || f.z >= bucket[1]) continue;
      f.y += f.v * dt;
      f.x += (Math.sin(t * f.f + f.p) * f.sw + wind * (0.4 + f.z)) * dt;
      if (f.y > H + 5) { f.y = -5; f.x = rand() * W; }
      if (f.x > W + 5) f.x = -5; else if (f.x < -5) f.x = W + 5;
      ctx.moveTo(f.x + f.r, f.y);
      ctx.arc(f.x, f.y, f.r, 0, Math.PI * 2);
    }
    ctx.fill();
  }
  ctx.globalAlpha = 1;
}

function drawBokeh(dt, t) {
  const wind = Math.sin(t * 0.13) * 18 * s;
  for (const b of bokeh) {
    b.y += b.v * dt;
    b.x += (Math.sin(t * b.f + b.p) * b.sw + wind * 1.6) * dt;
    if (b.y > H + 30) { b.y = -30; b.x = rand() * W; }
    if (b.x > W + 30) b.x = -30; else if (b.x < -30) b.x = W + 30;
    ctx.globalAlpha = b.a;
    ctx.drawImage(sprSnow, b.x - b.r * 2, b.y - b.r * 2, b.r * 4, b.r * 4);
  }
  ctx.globalAlpha = 1;
}

/* ───────── 문구 ───────── */
function drawPhrase(idx, alpha, edge, dir) {
  if (alpha <= 0.002) return;
  const c = textC[idx];
  if (edge === null) {
    ctx.globalAlpha = alpha;
    ctx.drawImage(c, 0, textY, W, textH);
    ctx.globalAlpha = 1;
    return;
  }
  const soft = 260 * s;
  maskG.save();
  maskG.globalCompositeOperation = 'source-over';
  maskG.clearRect(0, 0, W, textH);
  maskG.drawImage(c, 0, 0, W, textH);
  maskG.globalCompositeOperation = 'destination-in';
  const gr = maskG.createLinearGradient(edge - dir * soft, 0, edge, 0);
  gr.addColorStop(0, 'rgba(0,0,0,1)');
  gr.addColorStop(1, 'rgba(0,0,0,0)');
  maskG.fillStyle = gr;
  maskG.fillRect(0, 0, W, textH);
  maskG.restore();
  ctx.globalAlpha = alpha;
  ctx.drawImage(maskC, 0, textY, W, textH);
  ctx.globalAlpha = 1;
}

/* ───────── 시간 진행 + 그리기 ───────── */
let clock = 0, paused = false, emitAcc = 0, stepAcc = 0, lastCycle = -1, flying = false;

function emitEvent(name, detail) {
  window.dispatchEvent(new CustomEvent(name, { detail }));
}

function renderFrame(dt) {
  if (paused) dt = 0;
  clock += dt;
  const t = clock - INTRO;

  ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
  ctx.globalCompositeOperation = 'source-over';
  ctx.globalAlpha = 1;
  ctx.drawImage(skyC, 0, 0, W, H);

  // 반짝이는 별
  ctx.fillStyle = '#ffffff';
  for (const st of stars) {
    ctx.globalAlpha = st.a * (0.55 + 0.45 * Math.sin(clock * st.f + st.p));
    ctx.fillRect(st.x - st.r, st.y - st.r, st.r * 2, st.r * 2);
  }
  ctx.globalAlpha = 1;

  ctx.drawImage(landC, 0, 0, W, H);
  drawSnow(dt, clock, 0, 0.55);          // 뒤쪽 눈

  let team = null;
  flying = false;
  if (t >= 0) {
    const cycleIdx = Math.floor(t / CYCLE);
    const lt = t - cycleIdx * CYCLE;
    const dir = cycleIdx % 2 === 0 ? 1 : -1;
    if (cycleIdx !== lastCycle) {
      lastCycle = cycleIdx;
      emitEvent('card:pass', { dir, phrase: PHRASES[cycleIdx % 2].main });
    }
    if (lt <= PASS) {
      flying = true;
      const S = 0.95 * s;
      const front = (DEER_X0 + (DEER_N - 1) * DEER_DX + 55) * S, back = 100 * S;
      const u = lt / PASS;
      const xs = dir > 0 ? -front : W + front;
      const xe = dir > 0 ? W + back : -back;
      const baseY = dir > 0 ? H * 0.29 : H * 0.235;
      const yAt = uu => baseY - Math.sin(uu * Math.PI) * H * 0.075;
      const gx = xs + (xe - xs) * u;
      const gy = yAt(u) + Math.sin(t * 1.8) * 5 * s;
      const du = 0.01;
      // 좌우 반전(scale(dir))된 좌표계 기준으로 기울기 계산: 방향과 무관하게 진행 방향을 따라 부드럽게 기울어짐
      const tilt = clamp(Math.atan2(dir * (yAt(u + du) - yAt(u)), Math.abs(xe - xs) * du), -0.25, 0.25);
      team = { gx, gy, dir, tilt, S, u };

      // 썰매 날과 사슴 발 아래로 별가루
      emitAcc += dt * 260;
      while (emitAcc >= 1) {
        emitAcc -= 1;
        let lx, ly;
        if (rand() < 0.55) { lx = -88 + rand() * 40; ly = 26 + rand() * 6; }
        else {
          const [dx, dy] = deerPos((rand() * DEER_N) | 0, t);
          lx = dx + (rand() - 0.5) * 40; ly = dy + 26;
        }
        const [x, y] = toScreen(lx, ly, gx, gy, dir, tilt, S);
        emit(x, y, false);
      }
      // 발굽이 디딘 자리에 큰 별 발자국
      stepAcc += dt;
      if (stepAcc > 0.09) {
        stepAcc = 0;
        const [dx, dy] = deerPos((rand() * DEER_N) | 0, t);
        const [x, y] = toScreen(dx + (rand() < 0.5 ? 18 : -14), dy + 28, gx, gy, dir, tilt, S);
        emit(x, y, true);
      }
    }

    // 문구: 썰매가 지나간 자리부터 드러나고, 다음 비행이 시작되면 사라짐
    const idx = cycleIdx % 2;
    const edge = team ? team.gx - team.dir * 90 * team.S : null;
    drawPhrase(idx, smooth(0.5, 2.0, lt), edge, dir);
    if (cycleIdx > 0) drawPhrase(1 - idx, 1 - smooth(0.15, 1.3, lt), null, -dir);
  }

  drawTrail(dt, clock);
  if (team) drawTeam(ctx, t, team.gx, team.gy, team.dir, team.tilt, team.S);

  drawSnow(dt, clock, 0.55, 1.0001);     // 앞쪽 눈
  ctx.drawImage(nearC, 0, 0, W, H);
  drawBokeh(dt, clock);
  ctx.drawImage(vignC, 0, 0, W, H);

  window.__cardState = { flying, u: team ? team.u : 0, dir: team ? team.dir : 0, x: team ? team.gx / W : 0 };
}

/* ───────── 실행 모드 ───────── */
const params = new URLSearchParams(location.search);
const CAPTURE = params.has('capture');   // Python 영상 내보내기용: 프레임을 외부에서 한 장씩 진행

let fontsReady = Promise.resolve();
if (document.fonts && document.fonts.load) {
  fontsReady = Promise.race([
    document.fonts.load('80px "Great Vibes"').then(() => document.fonts.ready),
    new Promise(r => setTimeout(r, 4000)),
  ]).then(() => renderText()).catch(() => {});
}

build();

if (CAPTURE) {
  document.documentElement.classList.add('capture');
  window.__card = {
    ready: () => fontsReady.then(() => true),
    step: (dt, n = 1) => { for (let i = 0; i < n; i++) renderFrame(dt); return clock; },
    cycle: CYCLE,
    intro: INTRO,
  };
} else {
  let last = performance.now();
  const loop = ms => {
    const dt = Math.min(0.05, (ms - last) / 1000);
    last = ms;
    renderFrame(dt);
    requestAnimationFrame(loop);
  };
  requestAnimationFrame(loop);

  /* 이벤트 */
  const toggleFS = () => {
    if (!document.fullscreenElement) document.documentElement.requestFullscreen?.().catch(() => {});
    else document.exitFullscreen?.();
  };
  window.addEventListener('keydown', e => {
    if (e.target.closest('input, textarea, dialog[open]')) return;   // 방명록 입력 중에는 단축키 무시
    if (e.key === 'f' || e.key === 'F') toggleFS();
    if (e.code === 'Space') { paused = !paused; e.preventDefault(); emitEvent('card:pause', { paused }); }
  });

  const hint = document.getElementById('hint');
  let idleT;
  const wake = () => {
    document.body.classList.remove('idle');
    clearTimeout(idleT);
    idleT = setTimeout(() => { document.body.classList.add('idle'); hint?.classList.add('hide'); }, 2500);
  };
  window.addEventListener('mousemove', wake);
  wake();
  setTimeout(() => hint?.classList.add('hide'), 5000);

  let rt;
  window.addEventListener('resize', () => { clearTimeout(rt); rt = setTimeout(build, 150); });
}
})();
