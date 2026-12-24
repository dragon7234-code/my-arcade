/* 십장생 작명소 — 계산 엔진 (사주·작명·토정비결·MBTI·바이오리듬) */
'use strict';

const DAY_MS = 86400000;
const dayNumber = (y, m, d) => Math.floor(Date.UTC(y, m - 1, d) / DAY_MS);
const mod = (n, m) => ((n % m) + m) % m;
const elIdx = el => ELEMENTS.indexOf(el);

/* ── 오행 관계 ───────────────────────── */
function relation(a, b) {
  const i = elIdx(a), j = elIdx(b);
  if (i === j) return 'same';
  if (mod(i + 1, 5) === j || mod(j + 1, 5) === i) return 'gen';    // 상생
  return 'clash';                                                    // 상극
}
const RELATION_KO = { same: '비화(比和)', gen: '상생(相生)', clash: '상극(相剋)' };

function initialOf(syllable) {
  const code = syllable.charCodeAt(0) - 0xac00;
  if (code < 0 || code > 11171) return null;
  return INITIALS[Math.floor(code / 588)];
}
const soundEl = syllable => INITIAL_EL[initialOf(syllable)];

/* ── 사주 ───────────────────────────── */
// 절기(절입일) 근사값: 1월 소한 6일, 2월 입춘 4일 ... 12월 대설 7일
const TERM_DAY = [6, 4, 6, 5, 6, 6, 7, 8, 8, 8, 7, 7];
const DAY_BASE = dayNumber(1900, 1, 1); // 1900-01-01 = 甲戌일 (60갑자 순번 10)

const pillar = idx60 => ({ s: idx60 % 10, b: idx60 % 12 });
const idx60Of = (s, b) => { for (let i = 0; i < 60; i++) if (i % 10 === s && i % 12 === b) return i; return 0; };

function dayPillar(y, m, d) { return pillar(mod(dayNumber(y, m, d) - DAY_BASE + 10, 60)); }
function yearPillarOfYear(y) { return { s: mod(y - 4, 10), b: mod(y - 4, 12) }; }
function monthPillarFor(yearStem, branch) {
  const start = mod((yearStem % 5) * 2 + 2, 10);      // 인월(寅月)의 천간
  return { s: mod(start + mod(branch - 2, 12), 10), b: branch };
}

function computeSaju(dateStr, hourIdx) {
  const [y, m, d] = dateStr.split('-').map(Number);
  const sajuYear = (m < 2 || (m === 2 && d < TERM_DAY[1])) ? y - 1 : y;
  const year = yearPillarOfYear(sajuYear);
  const mBranch = d >= TERM_DAY[m - 1] ? m % 12 : mod(m - 1, 12);
  const month = monthPillarFor(year.s, mBranch);
  const day = dayPillar(y, m, d);
  const hour = hourIdx >= 0 ? { s: mod((day.s % 5) * 2 + hourIdx, 10), b: hourIdx } : null;

  const count = Object.fromEntries(ELEMENTS.map(e => [e, 0]));
  [year, month, day, hour].filter(Boolean).forEach(p => { count[STEM_EL[p.s]]++; count[BRANCH_EL[p.b]]++; });
  const sorted = [...ELEMENTS].sort((a, b) => count[b] - count[a]);
  const min = Math.min(...ELEMENTS.map(e => count[e]));
  return {
    y, m, d, year, month, day, hour, count,
    strong: sorted[0], lacking: ELEMENTS.filter(e => count[e] === min),
    dayMaster: STEMS[day.s], dayMasterEl: STEM_EL[day.s], zodiac: ZODIAC[year.b],
  };
}
const ganji = p => p ? STEMS[p.s] + BRANCHES[p.b] : '—';
const ganjiKo = p => p ? STEMS_KO[p.s] + BRANCHES_KO[p.b] : '모름';

/* ── 81수리 ─────────────────────────── */
const reduce81 = n => { while (n > 81) n -= 80; return n; };
function fourFrames(sur, a, b) {
  return {
    won:  { name: '원격(元格)', age: '초년운 (~20세)', n: reduce81(a.strokes + b.strokes) },
    hyung:{ name: '형격(亨格)', age: '청년운 (20~40세)', n: reduce81(sur.strokes + a.strokes) },
    lee:  { name: '이격(利格)', age: '중년운 (40~60세)', n: reduce81(sur.strokes + b.strokes) },
    jung: { name: '정격(貞格)', age: '총운·말년운 (60세~)', n: reduce81(sur.strokes + a.strokes + b.strokes) },
  };
}

/* ── 작명 점수 ───────────────────────── */
function scoreName(sur, a, b, saju) {
  const fr = fourFrames(sur, a, b);
  const w = { won: 10, hyung: 12, lee: 8, jung: 10 };
  let suri = 0;
  for (const k in fr) { fr[k].good = !!SURI[fr[k].n][1]; if (fr[k].good) suri += w[k]; }

  // 자원오행: 사주에 부족한 오행을 채우면 가점
  const fill = el => [12.5, 9, 5, 1, 0][Math.min(saju.count[el], 4)];
  const jawon = Math.round(fill(a.el) + fill(b.el) - (a.el === b.el && saju.count[a.el] > 0 ? 2 : 0));

  // 음령오행: 성 → 이름1 → 이름2
  const last = sur.ko.slice(-1);   // 복성은 이름과 맞닿는 끝 글자 소리로 본다
  const s0 = soundEl(last), s1 = soundEl(a.ko), s2 = soundEl(b.ko);
  const rp = { gen: 10, same: 6, clash: 0 };
  const r1 = relation(s0, s1), r2 = relation(s1, s2);
  const sound = rp[r1] + rp[r2];

  // 획수 음양
  const par = [sur.strokes, a.strokes, b.strokes].map(n => n % 2);
  const yinyang = par.every(p => p === par[0]) ? 0 : 10;

  // 발음
  let pron = 5;
  if (a.ko === b.ko) pron -= 5;
  if (a.ko === last || b.ko === last) pron -= 3;
  pron = Math.max(0, pron);

  const total = Math.max(0, Math.min(100, suri + Math.max(0, jawon) + sound + yinyang + pron));
  return {
    sur, a, b, total, frames: fr,
    parts: { suri, jawon: Math.max(0, jawon), sound, yinyang, pron },
    soundEls: [s0, s1, s2], soundRel: [r1, r2],
  };
}

function recommendNames({ surIdx, gender, dolrim, dolrimPos, saju }, limit = 5) {
  const [ko, ch, strokes, el] = SURNAMES[surIdx];
  const sur = { ko, ch, strokes, el };
  const pool = HANJA.filter(h => h.g === 'u' || h.g === gender);
  const fixed = dolrim && dolrimPos !== 'none' ? HANJA_BY_CHAR[dolrim] : null;
  const results = [];
  if (fixed) {
    for (const h of pool) {
      if (h.ch === fixed.ch) continue;
      results.push(dolrimPos === 'mid' ? scoreName(sur, fixed, h, saju) : scoreName(sur, h, fixed, saju));
    }
  } else {
    for (const a of pool) for (const b of pool) if (a.ch !== b.ch) results.push(scoreName(sur, a, b, saju));
  }
  results.sort((x, y) => y.total - x.total || (x.a.strokes + x.b.strokes) - (y.a.strokes + y.b.strokes));
  // 같은 소리(한글 이름)는 가장 좋은 한자 하나만, 같은 글자가 너무 몰리지 않게
  const seen = new Set(), used = {}, out = [];
  for (const r of results) {
    const key = r.a.ko + r.b.ko;
    const free = fixed ? (dolrimPos === 'mid' ? r.b.ch : r.a.ch) : null;
    if (seen.has(key)) continue;
    if (!fixed && ((used[r.a.ch] || 0) >= 2 || (used[r.b.ch] || 0) >= 2)) continue;
    if (fixed && used[free]) continue;
    seen.add(key);
    [r.a.ch, r.b.ch].forEach(c => used[c] = (used[c] || 0) + 1);
    out.push(r);
    if (out.length >= limit) break;
  }
  return out;
}

/* ── 음력 (브라우저 내장 중국력 = 한국 음력과 거의 같음) ── */
let lunarFmt = null;
try {
  lunarFmt = new Intl.DateTimeFormat('en-u-ca-chinese', { timeZone: 'Asia/Seoul', year: 'numeric', month: 'numeric', day: 'numeric' });
  if (!lunarFmt.resolvedOptions().calendar.includes('chinese')) lunarFmt = null;
} catch (e) { lunarFmt = null; }

function lunarOf(y, m, d) {
  if (!lunarFmt) return { y, m, d, leap: false, ok: false };
  const parts = lunarFmt.formatToParts(new Date(Date.UTC(y, m - 1, d, 3)));
  const get = t => (parts.find(p => p.type === t) || {}).value || '';
  const monthRaw = get('month');
  return {
    y: +(get('relatedYear') || get('year')) || y,
    m: parseInt(monthRaw, 10), d: parseInt(get('day'), 10),
    leap: /\D/.test(monthRaw), ok: true,
  };
}
function lunarMonthDays(y, m, d) {
  const l = lunarOf(y, m, d);
  if (!l.ok) return 30;
  const t = new Date(Date.UTC(y, m - 1, d) + (30 - l.d) * DAY_MS);
  const l2 = lunarOf(t.getUTCFullYear(), t.getUTCMonth() + 1, t.getUTCDate());
  return l2.d === 30 ? 30 : 29;
}

// 음력 → 양력. 음력 날짜는 같은 숫자의 양력 날짜보다 대략 3~7주 늦으므로 그 범위를 하루씩 훑는다.
// 그런 날이 없으면(윤달이 없는 해, 29일까지인 달의 30일) null
function solarOfLunar(ly, lm, ld, leap) {
  if (!lunarFmt) return null;
  const start = Date.UTC(ly, lm - 1, ld);
  for (let off = 0; off <= 75; off++) {
    const t = new Date(start + off * DAY_MS);
    const y = t.getUTCFullYear(), m = t.getUTCMonth() + 1, d = t.getUTCDate();
    const l = lunarOf(y, m, d);
    if (l.y === ly && l.m === lm && l.d === ld && l.leap === !!leap) return { y, m, d };
  }
  return null;
}
// 그 음력 해의 윤달(없으면 0)
function leapMonthOf(ly) {
  if (!lunarFmt) return 0;
  for (let off = 0; off < 400; off += 14) {
    const t = new Date(Date.UTC(ly, 0, 20) + off * DAY_MS);
    const l = lunarOf(t.getUTCFullYear(), t.getUTCMonth() + 1, t.getUTCDate());
    if (l.y === ly && l.leap) return l.m;
    if (l.y > ly) break;
  }
  return 0;
}

/* ── 토정비결 작괘 ───────────────────── */
const sumNum = p => STEM_NUM[p.s] + BRANCH_NUM[p.b];
function makeGwae(age, yearP, lunarMonth, monthDays, lunarDay, dayP) {
  const monthP = monthPillarFor(yearP.s, mod(lunarMonth + 1, 12));
  const upper = mod(age + sumNum(yearP), 8) || 8;
  const middle = mod(monthDays + sumNum(monthP), 6) || 6;
  const lower = mod(lunarDay + sumNum(dayP), 3) || 3;
  return { upper, middle, lower, code: `${upper}${middle}${lower}`, taese: sumNum(yearP), wolgeon: sumNum(monthP), iljin: sumNum(dayP) };
}

function computeTojeong(saju, targetYear) {
  const { y, m, d } = saju;
  const lunar = lunarOf(y, m, d);
  const days = lunarMonthDays(y, m, d);
  // 평생 총운: 태어난 해·달·날로 작괘 (나이 1세)
  const life = makeGwae(1, yearPillarOfYear(lunar.y), lunar.m, days, lunar.d, dayPillar(y, m, d));
  // 올해 신수: 올해 나이(세는나이)와 올해 태세, 올해 생일의 일진
  const age = targetYear - lunar.y + 1;
  const safeDay = Math.min(d, new Date(Date.UTC(targetYear, m, 0)).getUTCDate());
  const year = makeGwae(age, yearPillarOfYear(targetYear), lunar.m, days, lunar.d, dayPillar(targetYear, m, safeDay));
  const months = Array.from({ length: 12 }, (_, i) =>
    1 + mod(year.upper * 7 + year.middle * 5 + year.lower * 3 + (i + 1) * (year.middle + 2) + Math.floor(i / 3), 5));
  return { lunar, life, year, age, targetYear, months };
}

/* ── MBTI 추정 ───────────────────────── */
const AXES = [
  { pos: 'E', neg: 'I', label: '외향 E · 내향 I', w: { 木: 1, 火: 2, 土: 0, 金: -1, 水: -2 } },
  { pos: 'N', neg: 'S', label: '직관 N · 감각 S', w: { 木: 1, 火: 1, 土: -2, 金: -1, 水: 2 } },
  { pos: 'T', neg: 'F', label: '사고 T · 감정 F', w: { 木: -1, 火: -1, 土: 0, 金: 2, 水: 1 } },
  { pos: 'J', neg: 'P', label: '판단 J · 인식 P', w: { 木: 0, 火: -1, 土: 2, 金: 1, 水: -1 } },
];
function computeMbti(saju, name) {
  const cnt = { ...saju.count };
  [name.sur, name.a, name.b].forEach(h => cnt[h.el] += 1);
  const total = ELEMENTS.reduce((s, e) => s + cnt[e], 0);
  const yang = saju.day.s % 2 === 0;
  const axes = AXES.map((ax, i) => {
    let score = ELEMENTS.reduce((s, e) => s + ax.w[e] * (cnt[e] - total / 5), 0);
    if (i === 0) score += yang ? 0.8 : -0.8;   // 일간 음양
    const p = Math.min(0.88, Math.max(0.12, 1 / (1 + Math.exp(-0.45 * score))));
    return { ...ax, p, letter: p >= 0.5 ? ax.pos : ax.neg };
  });
  const type = axes.map(a => a.letter).join('');
  const matchOf = t => Math.round(axes.reduce((s, a, i) => s + (t[i] === a.pos ? a.p : 1 - a.p), 0) / 4 * 100);
  const ranking = Object.keys(MBTI_INFO).map(t => ({ t, pct: matchOf(t) })).sort((a, b) => b.pct - a.pct);
  return { axes, type, matchOf, ranking, cnt };
}

/* ── 바이오리듬 ──────────────────────── */
const BIO = [
  { key: 'physical', name: '신체', period: 23, color: '#c0392b' },
  { key: 'emotional', name: '감성', period: 28, color: '#1f6f6a' },
  { key: 'intellectual', name: '지성', period: 33, color: '#c9962b' },
];
function bioValues(birthStr, dateStr) {
  const [by, bm, bd] = birthStr.split('-').map(Number);
  const [y, m, d] = dateStr.split('-').map(Number);
  const t = dayNumber(y, m, d) - dayNumber(by, bm, bd);
  return BIO.map(b => ({ ...b, t, v: Math.sin(2 * Math.PI * t / b.period) }));
}
