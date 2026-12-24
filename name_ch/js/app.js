/* 십장생 작명소 — 화면 */
'use strict';

const $ = s => document.querySelector(s);
const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const STORE = 'sipjangsaeng-name-v1';
const todayStr = () => { const t = new Date(); return `${t.getFullYear()}-${String(t.getMonth() + 1).padStart(2, '0')}-${String(t.getDate()).padStart(2, '0')}`; };

const state = Object.assign({
  surIdx: 0, gender: 'm', dolrim: '', dolrimPos: 'mid', birth: '', hour: -1,
  mbti: '', picked: null, bioDate: '', cal: 'solar', lun: null,
}, JSON.parse(localStorage.getItem(STORE) || '{}'));
// 생년월일은 오늘(양력), 태어난 시는 지금 시각의 시진으로 시작한다
const nowHourIdx = () => { const t = new Date(); return Math.floor((t.getHours() * 60 + t.getMinutes() - 1410 + 1440) % 1440 / 120); };
Object.assign(state, { birth: todayStr(), hour: nowHourIdx(), cal: 'solar', lun: null });
// 성씨는 페이지를 열 때마다 김(金)으로 시작한다. 다른 성씨였다면 그 성씨에 맞춰 고른 돌림자·이름도 비운다
if (state.surIdx !== 0) Object.assign(state, { surIdx: 0, dolrim: '', dolrimSrc: '', etcOpen: false, etcQ: '', picked: null });
let recs = [];
const save = () => localStorage.setItem(STORE, JSON.stringify(state));

/* ── 공통 조각 ─────────────────────── */
const elBadge = el => `<span class="el el-${elIdx(el)}" title="${ELEMENT_KO[el]}">${el}</span>`;
const fullName = r => ({ ko: r.sur.ko + r.a.ko + r.b.ko, ch: r.sur.ch + r.a.ch + r.b.ch });
const empty = (msg, btn = true) => `<div class="card empty"><p>${msg}</p>${btn ? '<button class="btn-ghost" data-go="tab-name">✍️ 이름 추천으로 가기</button>' : ''}</div>`;

function toast(msg) {
  const t = $('#toast');
  t.textContent = msg; t.classList.add('show');
  clearTimeout(toast.timer); toast.timer = setTimeout(() => t.classList.remove('show'), 2200);
}

/* ── 탭 ─────────────────────────────── */
const tabs = [...document.querySelectorAll('[role=tab]')];
function selectTab(id, focus) {
  tabs.forEach(t => {
    const on = t.id === id;
    t.setAttribute('aria-selected', on);
    t.tabIndex = on ? 0 : -1;
    $('#' + t.getAttribute('aria-controls')).hidden = !on;
    if (on && focus) t.focus();
  });
  if (id === 'tab-bio') renderBio();
  window.scrollTo({ top: Math.min(window.scrollY, $('.tabs').offsetTop), behavior: 'smooth' });
}
tabs.forEach((t, i) => {
  t.addEventListener('click', () => selectTab(t.id));
  t.addEventListener('keydown', e => {
    const d = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0;
    if (d) { e.preventDefault(); selectTab(tabs[(i + d + tabs.length) % tabs.length].id, true); }
  });
});
document.addEventListener('click', e => {
  const go = e.target.closest('[data-go]');
  if (go) selectTab(go.dataset.go);
});

/* ── 입력 폼 ─────────────────────────── */
function initForm() {
  renderSurnames('');
  $('#surCount').textContent = `(${SURNAMES.length}개)`;
  $('#hour').innerHTML = '<option value="-1">모름</option>' + HOURS.map(h => `<option value="${h.idx}">${h.label}</option>`).join('');
  $('#birth').max = $('#bioBirth').max = todayStr();

  $('#surname').value = state.surIdx;
  document.querySelector(`[name=gender][value=${state.gender}]`).checked = true;
  $('#birth').value = state.birth;
  $('#hour').value = state.hour;
  initCalendar();
  $('#etcInput').value = state.etcQ || '';
  renderDolrim();

  const resetDolrim = () => { state.dolrim = ''; state.dolrimSrc = ''; state.etcOpen = false; state.etcQ = ''; $('#etcInput').value = ''; };
  $('#surname').addEventListener('change', e => { state.surIdx = +e.target.value; resetDolrim(); renderDolrim(true); save(); });
  $('#surSearch').addEventListener('input', e => {
    renderSurnames(e.target.value);
    const first = $('#surname').options[0];
    if (first && first.value !== '' && +first.value !== state.surIdx && e.target.value.trim()) {
      state.surIdx = +first.value; resetDolrim(); renderDolrim(true); save();
    }
  });
  document.querySelectorAll('[name=gender]').forEach(r => r.addEventListener('change', e => { state.gender = e.target.value; save(); }));
  // 위·아래 두 위치 버튼(문중 돌림자용, 기타 입력용)은 같은 설정을 쓴다
  document.querySelectorAll('[name=dolrimPos], [name=etcPos]').forEach(r => r.addEventListener('change', e => { state.dolrimPos = e.target.value; save(); renderDolrim(); }));
  $('#hour').addEventListener('change', e => { state.hour = +e.target.value; save(); });
  $('#birth').addEventListener('change', e => { state.birth = e.target.value; save(); calNote(); });
  $('#nameForm').addEventListener('submit', e => { e.preventDefault(); runRecommend(true); });
}

/* 양력·음력 생년월일. state.birth는 언제나 양력(계산용), 음력으로 넣으면 state.lun에 원래 값을 둔다 */
const ymd = o => `${o.y}-${String(o.m).padStart(2, '0')}-${String(o.d).padStart(2, '0')}`;
const lunText = l => `${l.y}년 ${l.leap ? '윤' : ''}${l.m}월 ${l.d}일`;
function lunarOfBirth() {
  if (!state.birth) return null;
  const [y, m, d] = state.birth.split('-').map(Number), l = lunarOf(y, m, d);
  return l.ok ? l : null;
}
function initCalendar() {
  const thisYear = new Date().getFullYear();
  $('#lunY').innerHTML = Array.from({ length: thisYear - 1919 }, (_, i) => thisYear - i).map(y => `<option value="${y}">${y}년</option>`).join('');
  $('#lunM').innerHTML = Array.from({ length: 12 }, (_, i) => `<option value="${i + 1}">${i + 1}월</option>`).join('');
  $('#lunD').innerHTML = Array.from({ length: 30 }, (_, i) => `<option value="${i + 1}">${i + 1}일</option>`).join('');
  if (!lunarOf(2000, 1, 1).ok) {   // 음력 달력을 모르는 브라우저
    const r = document.querySelector('[name=cal][value=lunar]');
    r.disabled = true; r.closest('label').title = '이 브라우저는 음력 변환을 지원하지 않습니다';
  }
  document.querySelectorAll('[name=cal]').forEach(r => r.addEventListener('change', e => { setCal(e.target.value); save(); }));
  ['#lunY', '#lunM', '#lunD', '#lunLeap'].forEach(id => $(id).addEventListener('change', () => { readLunar(); save(); }));
  setCal(state.cal);
}
function setCal(cal) {
  state.cal = cal;
  document.querySelector(`[name=cal][value=${cal}]`).checked = true;
  const lunar = cal === 'lunar';
  $('#birth').hidden = lunar; $('#lunarRow').hidden = !lunar;
  if (lunar) {
    // 양력에서 바꾸면 지금 날짜를 음력으로 옮겨 채운다
    const l = state.lun || lunarOfBirth() || { y: new Date().getFullYear(), m: 1, d: 1, leap: false };
    $('#lunY').value = l.y; $('#lunM').value = l.m; $('#lunD').value = l.d; $('#lunLeap').checked = !!l.leap;
    readLunar();
  } else {
    state.lun = null;
    $('#birth').value = state.birth;
    calNote();
  }
}
function readLunar() {
  const y = +$('#lunY').value, m = +$('#lunM').value, d = +$('#lunD').value, leapBox = $('#lunLeap');
  // 윤달 칸은 그해에 고른 달의 윤달이 있을 때만 쓸 수 있다
  const lm = leapMonthOf(y);
  leapBox.disabled = lm !== m;
  if (leapBox.disabled) leapBox.checked = false;
  leapBox.closest('label').title = lm ? `${y}년은 윤${lm}월이 있습니다` : `${y}년은 윤달이 없습니다`;
  state.lun = { y, m, d, leap: leapBox.checked };
  const s = solarOfLunar(y, m, d, leapBox.checked);
  state.birth = s ? ymd(s) : '';
  if (s) $('#birth').value = state.birth;
  calNote();
}
function calNote() {
  const n = $('#calNote');
  if (state.cal === 'lunar') {
    const l = state.lun;
    n.textContent = state.birth ? `→ 양력 ${state.birth}로 계산합니다` : `음력 ${l.y}년 ${l.leap ? '윤' : ''}${l.m}월은 ${l.d - 1}일까지입니다. 날짜를 다시 골라 주세요.`;
  } else {
    const l = lunarOfBirth();
    n.textContent = l ? `음력으로는 ${lunText(l)}입니다` : '';
  }
}

/* 성씨 목록: 자주 쓰는 30개를 먼저, 나머지는 초성별로 묶는다. 검색어는 한글·한자·초성 모두 됨 */
const CHO = ['ㄱ','ㄲ','ㄴ','ㄷ','ㄸ','ㄹ','ㅁ','ㅂ','ㅃ','ㅅ','ㅆ','ㅇ','ㅈ','ㅉ','ㅊ','ㅋ','ㅌ','ㅍ','ㅎ'];
const choOf = ko => CHO[Math.floor((ko.charCodeAt(0) - 0xac00) / 588)] || '';
function renderSurnames(q) {
  q = q.trim();
  const hit = ([ko, ch]) => !q || ko.includes(q) || ch.includes(q) || (/^[ㄱ-ㅎ]$/.test(q) && choOf(ko) === q) || (q === '유' && ko === '류') || (q === '류' && ko === '유');
  const opt = i => `<option value="${i}">${SURNAMES[i][0]} (${SURNAMES[i][1]})</option>`;
  const all = SURNAMES.map((s, i) => i).filter(i => hit(SURNAMES[i]));
  let html = '';
  if (!q) html += `<optgroup label="자주 쓰는 성씨">${all.filter(i => i < 30).map(opt).join('')}</optgroup>`;
  const rest = (q ? all : all.filter(i => i >= 30)).sort((a, b) => SURNAMES[a][0].localeCompare(SURNAMES[b][0], 'ko') || a - b);
  const groups = {};
  rest.forEach(i => (groups[choOf(SURNAMES[i][0])] ||= []).push(i));
  html += Object.keys(groups).sort((a, b) => CHO.indexOf(a) - CHO.indexOf(b)).map(g => `<optgroup label="${g}">${groups[g].map(opt).join('')}</optgroup>`).join('');
  $('#surname').innerHTML = html || '<option value="" disabled>검색 결과가 없습니다</option>';
  if (all.includes(state.surIdx)) $('#surname').value = state.surIdx;
}

/* ── 돌림자: 문중 돌림자 · 기타 입력 ── */
const surName = () => { const [ko, ch] = SURNAMES[state.surIdx]; return { ko, ch }; };
const hanjaChip = (h, attr, on, extra = '') =>
  `<button type="button" class="chip${on ? ' on' : ''}" ${attr}="${h.ch}" aria-pressed="${on}" title="${h.ch} ${h.ko} · ${esc(h.mean)} · ${h.el} · ${h.strokes}획"><b>${h.ch}</b> ${h.ko}<small>${esc(h.mean)} · ${h.el} · ${h.strokes}획</small>${extra}</button>`;

// 예전에 직접 등록했던 한자는 더 쓰지 않는다: 사전에 없는 돌림자가 저장돼 있으면 비운다
delete state.customHanja;
if (state.dolrim && !HANJA_BY_CHAR[state.dolrim]) state.dolrim = '';

// 한글(두음법칙 포함) 또는 한자로 찾기
const DUEUM_REV = {};   // 이 → [리, 니] 처럼 한 소리에 여러 본음이 있을 수 있다
Object.entries(DUEUM).forEach(([a, b]) => (DUEUM_REV[b] ||= []).push(a));
function searchHanja(q) {
  q = (q || '').trim();
  if (!q) return [];
  if (HANJA_BY_CHAR[q]) return [HANJA_BY_CHAR[q]];
  const keys = new Set([q, DUEUM[q], ...(DUEUM_REV[q] || [])].filter(Boolean));
  return HANJA.filter(h => keys.has(h.ko)).sort((a, b) => a.strokes - b.strokes);
}

function renderDolrim(flash) {
  const { ko, ch } = surName();
  const list = SURNAMES[state.surIdx][4];
  const chars = list.split(' ');
  const d = HANJA_BY_CHAR[state.dolrim];
  const fromEtc = !!(d && (state.dolrimSrc === 'etc' || !chars.includes(d.ch)));   // 기타 입력으로 고른 돌림자
  const etcOn = !!state.etcOpen || fromEtc;
  $('#dolrimHint').textContent = list === DEFAULT_DOLRIM ? `${ko}(${ch})씨 — 널리 쓰는 항렬자 예시` : `${ko}(${ch})씨 문중에서 자주 쓰는 돌림자`;
  // 성씨의 돌림자 + 맨 끝에 '기타 직접 입력' (고른 칩을 한 번 더 누르면 선택이 풀린다)
  $('#dolrimChips').innerHTML =
    chars.map(c => hanjaChip(HANJA_BY_CHAR[c], 'data-d', state.dolrim === c)).join('') +
    `<button type="button" class="chip chip-etc${etcOn ? ' on' : ''}" data-etc aria-expanded="${etcOn}">✏️ 기타 직접 입력</button>`;
  if (flash) { const c = $('#dolrimChips'); c.classList.remove('flash'); void c.offsetWidth; c.classList.add('flash'); }

  // 기타: ① 한글 입력 → ② 한자 후보 → ③ 고르면 가운데·끝 선택
  $('#etcBox').hidden = !etcOn;
  const q = $('#etcInput').value.trim();
  const etc = searchHanja(q);
  // 옆 칸에는 고른 기타 한자만 보여 준다 (후보는 입력창 아래 팝업으로 뜬다)
  $('#etcCands').innerHTML = fromEtc ? hanjaChip(d, 'data-d', true)
    : `<p class="note">${q && !etc.length ? '이 음의 한자가 사전에 없습니다' : '한자를 고르면 여기 표시됩니다'}</p>`;
  // 위치 버튼은 늘 옆에 보이되, 기타 한자를 고르기 전에는 잠가 둔다
  $('#etcPosWrap').classList.toggle('locked', !fromEtc);
  document.querySelectorAll('[name=etcPos]').forEach(r => { r.disabled = !fromEtc; });
  $('#dolrimPosWrap').hidden = !d || fromEtc;

  $('#selDolrim').innerHTML = d
    ? `선택한 돌림자 <b>${d.ch}</b> ${d.ko} · ${esc(d.mean)} · ${elBadge(d.el)} ${d.strokes}획 <small>(다시 누르면 선택 취소)</small>`
    : '돌림자를 고르지 않으면 두 글자를 모두 추천합니다';
  document.querySelectorAll('[name=dolrimPos], [name=etcPos]').forEach(r => { r.checked = r.value === state.dolrimPos; });
  const dc = d ? d.ch : '◇';
  document.querySelectorAll('[data-pos-label]').forEach(el => {
    const short = !!el.closest('#etcPosWrap');
    el.innerHTML = el.dataset.posLabel === 'mid' ? `가운데${short ? '' : ' 글자'} <small>${ch}${dc}○</small>` : `끝${short ? '' : ' 글자'} <small>${ch}○${dc}</small>`;
  });
}

const box = $('.dolrim-box');
box.addEventListener('click', e => {
  if (e.target.closest('[data-etc]')) {
    const list = SURNAMES[state.surIdx][4].split(' ');
    const isEtc = state.dolrim && (state.dolrimSrc === 'etc' || !list.includes(state.dolrim));
    const open = !(state.etcOpen || isEtc);
    state.etcOpen = open;
    if (open && !isEtc) state.dolrim = '';   // 기타로 바꾸면 문중 돌림자 선택은 푼다
    if (!open && isEtc) state.dolrim = '';
    save(); renderDolrim();
    if (open) $('#etcInput').focus();
    return;
  }
  const b = e.target.closest('[data-d]');
  if (b) {
    const c = b.dataset.d, inClan = SURNAMES[state.surIdx][4].split(' ').includes(c);
    const fromEtcChip = !!b.closest('#etcCands');
    state.dolrim = state.dolrim === c ? '' : c;   // 같은 칩을 다시 누르면 취소
    state.dolrimSrc = fromEtcChip ? 'etc' : 'clan';
    if (inClan && !fromEtcChip) state.etcOpen = false;
    save(); renderDolrim();
  }
});
/* 기타 돌림자 자동 팝업: 한글 입력 → 한자 목록 → [가운데]/[끝]을 누르면 바로 반영 */
const pop = $('#etcPop'), etcIn = $('#etcInput');
let popIdx = 0, popItems = [];
function openPop() {
  const q = etcIn.value.trim();
  popItems = searchHanja(q);
  if (!q) { closePop(); return; }
  popIdx = Math.max(0, popItems.findIndex(h => h.ch === state.dolrim));
  const sc = SURNAMES[state.surIdx][1];
  pop.innerHTML = popItems.length ? popItems.map((h, i) => `
    <li role="option" id="pop-${i}" class="${i === popIdx ? 'active' : ''}" aria-selected="${i === popIdx}" data-pick="${h.ch}">
      <span class="pop-main"><b>${h.ch}</b> ${h.ko}${h.ko !== q ? `(${esc(q)})` : ''} <small>${esc(h.mean)} · ${h.el} · ${h.strokes}획</small></span>
      <span class="pop-pos">
        <button type="button" data-pick="${h.ch}" data-pos="mid" class="${state.dolrim === h.ch && state.dolrimPos === 'mid' ? 'on' : ''}" aria-label="${h.ch}를 가운데 글자로">가운데<small>${sc}${h.ch}○</small></button>
        <button type="button" data-pick="${h.ch}" data-pos="end" class="${state.dolrim === h.ch && state.dolrimPos === 'end' ? 'on' : ''}" aria-label="${h.ch}를 끝 글자로">끝<small>${sc}○${h.ch}</small></button>
      </span>
    </li>`).join('')
    : `<li class="pop-empty">‘${esc(q)}’ 음의 한자가 사전에 없습니다. 다른 음으로 찾아보세요.</li>`;
  pop.hidden = false;
  etcIn.setAttribute('aria-expanded', 'true');
  etcIn.setAttribute('aria-activedescendant', popItems.length ? `pop-${popIdx}` : '');
}
function closePop() { pop.hidden = true; etcIn.setAttribute('aria-expanded', 'false'); etcIn.removeAttribute('aria-activedescendant'); }
function pickEtc(ch, pos) {
  state.dolrim = ch; state.dolrimSrc = 'etc'; state.etcOpen = true;
  if (pos) state.dolrimPos = pos;
  save(); closePop(); renderDolrim();
  const h = HANJA_BY_CHAR[ch];
  toast(`${h.ch}(${h.ko})를 ${state.dolrimPos === 'mid' ? '가운데' : '끝'} 글자로 반영했습니다`);
}
etcIn.addEventListener('input', e => { state.etcQ = e.target.value; save(); renderDolrim(); openPop(); });
etcIn.addEventListener('focus', () => { if (etcIn.value.trim()) openPop(); });
etcIn.addEventListener('keydown', e => {
  if (pop.hidden && e.key === 'ArrowDown') { openPop(); e.preventDefault(); return; }
  if (pop.hidden || !popItems.length) { if (e.key === 'Escape') closePop(); return; }
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault();
    popIdx = (popIdx + (e.key === 'ArrowDown' ? 1 : -1) + popItems.length) % popItems.length;
    pop.querySelectorAll('[role=option]').forEach((li, i) => { li.classList.toggle('active', i === popIdx); li.setAttribute('aria-selected', i === popIdx); });
    etcIn.setAttribute('aria-activedescendant', `pop-${popIdx}`);
    pop.querySelector('.active')?.scrollIntoView({ block: 'nearest' });
  } else if (e.key === 'Enter') { e.preventDefault(); pickEtc(popItems[popIdx].ch); }
  else if (e.key === 'Escape') { closePop(); }
});
pop.addEventListener('mousedown', e => e.preventDefault());   // 누르는 동안 입력창 포커스 유지
pop.addEventListener('click', e => {
  e.stopPropagation();
  const b = e.target.closest('[data-pick]');
  if (b) pickEtc(b.dataset.pick, b.dataset.pos);
});
document.addEventListener('click', e => { if (!e.target.closest('.etc-combo')) closePop(); });

/* ── ① 이름 추천 ─────────────────────── */
function currentSaju() { return state.birth ? computeSaju(state.birth, state.hour) : null; }

function runRecommend(fromUser) {
  const err = $('#formError');
  if (!state.birth) { err.textContent = state.cal === 'lunar' ? '음력 날짜가 달력에 없습니다. 날짜를 다시 골라 주세요.' : '생년월일을 선택해 주세요.'; if (fromUser) $(state.cal === 'lunar' ? '#lunD' : '#birth').focus(); return; }
  if (state.birth > todayStr() || state.birth < '1920-01-01') { err.textContent = '1920년 이후, 오늘까지의 날짜를 선택해 주세요.'; return; }
  err.textContent = '';
  const saju = currentSaju();
  recs = recommendNames({ surIdx: state.surIdx, gender: state.gender, dolrim: state.dolrim, dolrimPos: state.dolrim ? state.dolrimPos : 'none', saju });
  if (fromUser) state.picked = recs[0] ? recs[0].a.ch + recs[0].b.ch : null;
  save();
  renderSaju(saju);
  renderRecs();
  renderAll();
  if (fromUser) { toast('추천 이름 5개를 찾았습니다'); $('#sajuBox').scrollIntoView({ behavior: 'smooth', block: 'start' }); }
}

function renderSaju(s) {
  const cols = [['시주', s.hour], ['일주', s.day], ['월주', s.month], ['연주', s.year]];
  const max = Math.max(...ELEMENTS.map(e => s.count[e]), 1);
  $('#sajuBox').innerHTML = `
  <div class="card">
    <h2>② 사주팔자와 오행</h2>
    <div class="saju">${cols.map(([t, p]) => `
      <div class="pillar"><span class="ptitle">${t}</span>
        ${p ? `<span class="gz" style="color:${ELEMENT_COLOR[STEM_EL[p.s]]}">${STEMS[p.s]}</span><span class="gz" style="color:${ELEMENT_COLOR[BRANCH_EL[p.b]]}">${BRANCHES[p.b]}</span><small>${ganjiKo(p)}</small>`
            : '<span class="gz muted">?</span><span class="gz muted">?</span><small>모름</small>'}
      </div>`).join('')}
    </div>
    <div class="bars">${ELEMENTS.map(e => `
      <div class="bar-row"><span>${elBadge(e)} ${ELEMENT_KO[e]}</span>
        <div class="bar"><i style="width:${s.count[e] / max * 100}%;background:${ELEMENT_COLOR[e]}"></i></div><b>${s.count[e]}</b></div>`).join('')}
    </div>
    <p class="note">일간(나를 뜻하는 글자)은 <b>${s.dayMaster}(${ELEMENT_KO[s.dayMasterEl]})</b>, 띠는 <b>${s.zodiac}띠</b>입니다.
      가장 강한 오행은 <b>${s.strong}</b>, 부족한 오행은 <b>${s.lacking.join('·')}</b>이니 이름에 ${s.lacking.join('·')} 기운을 담으면 좋습니다.</p>
  </div>`;
}

function frameList(r) {
  return Object.values(r.frames).map(f => `
    <li class="${f.good ? 'good' : 'bad'}"><span>${f.name}<small>${f.age}</small></span>
      <b>${f.n}수 ${SURI[f.n][0]}</b><em>${f.good ? '吉' : '凶'}</em></li>`).join('');
}

function renderRecs() {
  if (!recs.length) { $('#nameResults').innerHTML = empty('조건에 맞는 이름이 없습니다. 돌림자나 성별을 바꿔 보세요.', false); return; }
  $('#nameResults').innerHTML = `<h2 class="sec-title">③ 추천 이름 <small>카드를 누르면 그 이름으로 풀이합니다</small></h2>
  <div class="rec-grid">${recs.map((r, i) => {
    const n = fullName(r), id = r.a.ch + r.b.ch, on = state.picked === id;
    return `<article class="card rec${on ? ' on' : ''}">
      <div class="rec-head"><span class="rank">${i + 1}</span>
        <div class="score" style="--p:${r.total}"><b>${r.total}</b><small>점</small></div></div>
      <p class="rec-ch">${n.ch}</p><p class="rec-ko">${n.ko}</p>
      <p class="rec-mean">${[r.sur, r.a, r.b].map(h => `${h.ch} ${h.mean ? esc(h.mean) + ' ' : ''}${h.ko} ${elBadge(h.el)} ${h.strokes}획`).join('<br>')}</p>
      <ul class="frames">${frameList(r)}</ul>
      <div class="parts">
        <span>수리 ${r.parts.suri}/40</span><span>자원오행 ${r.parts.jawon}/25</span>
        <span>음령 ${r.parts.sound}/20</span><span>음양 ${r.parts.yinyang}/10</span><span>발음 ${r.parts.pron}/5</span>
      </div>
      <button class="btn-pick" data-pick="${id}" aria-pressed="${on}">${on ? '✔ 선택한 이름' : '이 이름으로 풀이 보기'}</button>
    </article>`;
  }).join('')}</div>`;
}
$('#nameResults').addEventListener('click', e => {
  const b = e.target.closest('[data-pick]'); if (!b) return;
  state.picked = b.dataset.pick; save(); renderRecs(); renderAll();
  toast(`${fullName(pickedRec()).ko} 이름으로 풀이합니다`);
  selectTab('tab-fortune');
});

function pickedRec() { return recs.find(r => r.a.ch + r.b.ch === state.picked) || recs[0]; }

/* ── ② 토정비결 · MBTI ───────────────── */
function renderAll() {
  const r = pickedRec(), s = currentSaju();
  const cur = $('#currentName');
  if (!r || !s) { cur.hidden = true; $('#fortuneOut').innerHTML = empty('먼저 ① 이름 추천에서 생년월일을 넣고 이름을 추천받으세요.'); $('#careerOut').innerHTML = $('#fortuneOut').innerHTML; return; }
  const n = fullName(r);
  cur.hidden = false;
  cur.innerHTML = `선택한 이름 <b>${n.ch}</b> ${n.ko} · ${r.total}점 · ${state.birth}${state.cal === 'lunar' && state.lun ? ` (음력 ${lunText(state.lun)})` : ''}${state.hour >= 0 ? ' ' + BRANCHES_KO[state.hour] + '시' : ''}`;
  const tj = computeTojeong(s, new Date().getFullYear());
  const mb = computeMbti(s, r);
  renderFortune(r, s, tj, mb);
  renderCareer(r, s, tj, mb);
}

function renderFortune(r, s, tj, mb) {
  const L = tj.life, Y = tj.year;
  const up = TOJEONG_UPPER[L.upper], mid = TOJEONG_MIDDLE[L.middle], low = TOJEONG_LOWER[L.lower];
  const lunarTxt = tj.lunar.ok ? `음력 ${tj.lunar.y}년 ${tj.lunar.leap ? '윤' : ''}${tj.lunar.m}월 ${tj.lunar.d}일` : '이 브라우저는 음력 변환을 지원하지 않아 양력으로 계산했습니다';
  const my = state.mbti, pct = my ? mb.matchOf(my) : null;
  $('#fortuneOut').innerHTML = `
  <div class="card">
    <h2>📜 토정비결 평생 총운 <span class="gwae">괘 ${L.code}</span></h2>
    <p class="note">${lunarTxt} · 태세수 ${L.taese} · 월건수 ${L.wolgeon} · 일진수 ${L.iljin}</p>
    <div class="life">
      <div class="life-item"><span class="tag">초년</span><h3>${up.gwae} ${up.poem}</h3><p>${up.text}</p></div>
      <div class="life-item"><span class="tag">중년</span><h3>${mid.poem}</h3><p>${mid.text}</p></div>
      <div class="life-item"><span class="tag">말년</span><h3>${low.poem}</h3><p>${low.text}</p></div>
    </div>
  </div>
  <div class="card">
    <h2>🎍 ${tj.targetYear}년 신수 <span class="gwae">괘 ${Y.code}</span></h2>
    <p class="note">올해 ${tj.age}세(세는나이) 기준</p>
    <p class="lead">${TOJEONG_YEAR[Y.upper]} ${TOJEONG_MIDDLE[Y.middle].text.split('.')[0]}.</p>
    <div class="months" aria-label="월별 운세 (5점 만점)">${tj.months.map((v, i) => `
      <div class="m"><div class="mbar"><i style="height:${v * 20}%" class="lv${v}"></i></div><b>${v}</b><span>${i + 1}월</span></div>`).join('')}
    </div>
  </div>
  <div class="card">
    <h2>🧩 MBTI 성격 매칭</h2>
    <p class="note">사주 오행과 이름 한자 오행(${ELEMENTS.map(e => `${e} ${mb.cnt[e]}`).join(' · ')})으로 성향을 추정했습니다.</p>
    <div class="mbti-top">
      <div class="ring" style="--p:${pct ?? mb.ranking[0].pct}">
        <b>${pct ?? mb.ranking[0].pct}%</b><small>${my ? `${my} 일치도` : `${mb.type} 예측 확신도`}</small></div>
      <div>
        <p class="pred">이름·사주로 본 성향 <b>${mb.type}</b> <span>${MBTI_INFO[mb.type][0]}</span></p>
        <p>잘 맞는 유형: ${mb.ranking.slice(0, 3).map(x => `<b>${x.t}</b> ${x.pct}%`).join(' · ')}</p>
      </div>
    </div>
    <div class="axes">${mb.axes.map((a, i) => {
      const pp = Math.round(a.p * 100);
      return `<div class="axis"><span class="${a.letter === a.pos ? 'on' : ''}">${a.pos}</span>
        <div class="axis-bar" role="img" aria-label="${a.label}: ${a.pos} ${pp}%, ${a.neg} ${100 - pp}%"><i style="width:${pp}%"></i>
          ${my ? `<em style="left:${my[i] === a.pos ? pp / 2 : 50 + pp / 2}%">내 ${my[i]}</em>` : ''}</div>
        <span class="${a.letter === a.neg ? 'on' : ''}">${a.neg}</span></div>`; }).join('')}
    </div>
    <fieldset class="field"><legend>내 MBTI를 고르면 일치도(%)를 보여 드려요</legend>
      <div class="mbti-grid">${Object.keys(MBTI_INFO).map(t => `<button type="button" class="chip${t === my ? ' on' : ''}" data-mbti="${t}" aria-pressed="${t === my}">${t}</button>`).join('')}</div>
    </fieldset>
    ${my ? `<p class="lead">${my}(${MBTI_INFO[my][0]})와 이름·사주 성향의 일치도는 <b>${pct}%</b>입니다. ${pct >= 70 ? '이름의 기운이 타고난 성격과 잘 어울립니다.' : pct >= 50 ? '닮은 점과 다른 점이 고루 섞여 서로 보완합니다.' : '이름이 부족한 면을 채워 주는 보완형 조합입니다.'}</p>` : ''}
  </div>`;
}
$('#fortuneOut').addEventListener('click', e => {
  const b = e.target.closest('[data-mbti]'); if (!b) return;
  state.mbti = state.mbti === b.dataset.mbti ? '' : b.dataset.mbti; save(); renderAll();
});

/* ── ③ 성명풀이 · 직업 ───────────────── */
function renderCareer(r, s, tj, mb) {
  const n = fullName(r), type = state.mbti || mb.type, info = MBTI_INFO[type];
  const fr = r.frames, goods = Object.values(fr).filter(f => f.good).length;
  const fills = [r.a, r.b].filter(h => s.lacking.includes(h.el));
  const mainEl = fills[0] ? fills[0].el : s.strong;
  const ec1 = ELEMENT_CAREER[s.strong], ec2 = ELEMENT_CAREER[mainEl];
  const jobs = [...new Set([...info[2].slice(0, 3), ...ec2.jobs.slice(0, 3), ...ec1.jobs.slice(0, 2), ...info[2].slice(3)])].slice(0, 9);
  const up = TOJEONG_UPPER[tj.life.upper];
  $('#careerOut').innerHTML = `
  <div class="card">
    <h2>🪷 ${n.ch}(${n.ko}) 성명풀이</h2>
    <p class="lead">‘${esc(r.a.mean)} <b>${r.a.ch}</b>(${r.a.ko})’와 ‘${esc(r.b.mean)} <b>${r.b.ch}</b>(${r.b.ko})’ 두 글자의 뜻을 품은 이름입니다. 총점 <b>${r.total}점</b>.</p>
    <ul class="interp">
      <li><b>수리 4격</b> 네 격 중 ${goods}격이 길수입니다. ${Object.values(fr).map(f => `${f.name.slice(0, 2)} ${f.n}수(${SURI[f.n][0]}): ${SURI[f.n][2]}`).join('. ')}.</li>
      <li><b>음령오행</b> ${r.soundEls.join(' → ')} (${r.soundRel.map(x => RELATION_KO[x]).join(', ')}) — ${r.soundRel.includes('clash') ? '부르는 소리에 부딪힘이 조금 있으나 다른 요소가 받쳐 줍니다.' : '부를수록 기운이 순하게 이어집니다.'}</li>
      <li><b>자원오행</b> 이름 글자는 ${r.a.el}·${r.b.el}. ${fills.length ? `사주에 부족한 ${fills.map(h => h.el).join('·')} 기운을 채워 균형을 잡아 줍니다.` : `사주에서 부족한 ${s.lacking.join('·')}을(를) 직접 채우지는 않지만 강한 기운을 거스르지 않습니다.`}</li>
      <li><b>토정비결</b> 평생 괘 ${tj.life.code}: ${up.text.split('.')[0]}.</li>
      <li><b>성격(MBTI ${type})</b> ${info[0]} — ${info[1]}</li>
    </ul>
  </div>
  <div class="card">
    <h2>🧭 추천 직업</h2>
    <p class="note">${state.mbti ? `내 MBTI ${type}` : `예측 MBTI ${type}`} 직업군 + 사주에서 강한 ${s.strong}·이름이 살려 주는 ${mainEl} 오행 직업군</p>
    <div class="jobs">${jobs.map(j => `<span>${j}</span>`).join('')}</div>
  </div>
  <div class="card">
    <h2>💡 조언</h2>
    <ul class="advice">
      <li><b>타고난 힘</b> ${ec1.trait} 이 기운을 살리는 분야에서 일할 때 가장 빛납니다.</li>
      <li><b>이름이 주는 힘</b> ${ec2.trait} 이름을 자주 불러 주면 이 기운이 생활에 스며듭니다.</li>
      <li><b>성격 활용</b> ${type[0] === 'E' ? '사람을 만나며 에너지를 얻으니 협업과 발표 기회를 늘리세요.' : '혼자 깊이 생각하는 시간이 힘이니 집중할 환경을 먼저 만드세요.'}
        ${type[2] === 'T' ? '논리와 근거로 설득하는 자리에서 강합니다.' : '사람의 마음을 읽는 공감이 가장 큰 무기입니다.'}</li>
      <li><b>올해의 마음가짐</b> ${TOJEONG_YEAR[tj.year.upper]}</li>
      <li><b>보완할 점</b> 부족한 ${s.lacking.join('·')} 기운은 ${s.lacking.map(e => ({ 木: '초록 식물과 산책', 火: '햇볕과 운동', 土: '규칙적인 식사와 정리', 金: '흰색 소품과 계획 세우기', 水: '충분한 물과 독서' }[e])).join(', ')}(으)로 채워 보세요.</li>
    </ul>
  </div>`;
}

/* ── ④ 바이오리듬 ────────────────────── */
function renderBio() {
  const birth = $('#bioBirth').value || state.birth;
  if (!$('#bioBirth').value && state.birth) $('#bioBirth').value = state.birth;
  if (!$('#bioDate').value) $('#bioDate').value = state.bioDate || todayStr();
  const date = $('#bioDate').value;
  if (!birth) { $('#bioOut').innerHTML = empty('생년월일을 넣으면 바이오리듬을 볼 수 있습니다.', false); return; }
  if (date < birth) { $('#bioOut').innerHTML = empty('기준 날짜는 생년월일 이후여야 합니다.', false); return; }
  const vals = bioValues(birth, date);
  const [y, m, d] = date.split('-').map(Number);
  const dayStr = off => { const t = new Date(Date.UTC(y, m - 1, d + off)); return t.toISOString().slice(0, 10); };
  const crit = [];
  for (let off = 0; off <= 15; off++) {
    const a = bioValues(birth, dayStr(off)), b = bioValues(birth, dayStr(off + 1));
    a.forEach((v, i) => { if (v.v === 0 || Math.sign(v.v) !== Math.sign(b[i].v)) crit.push(`${dayStr(off).slice(5).replace('-', '/')} ${v.name}`); });
  }
  const level = v => v > 0.5 ? 0 : v >= 0 ? 1 : v > -0.5 ? 2 : 3;
  const word = v => ['최고조', '상승기', '저조기', '휴식 필요'][level(v)];
  const tomorrow = bioValues(birth, dayStr(1));
  // 앞으로 15일 중 세 리듬 합이 가장 높은 날 / 낮은 날
  const ahead = Array.from({ length: 15 }, (_, i) => ({ off: i + 1, sum: bioValues(birth, dayStr(i + 1)).reduce((s, v) => s + v.v, 0) }));
  const best = ahead.reduce((a, b) => b.sum > a.sum ? b : a), worst = ahead.reduce((a, b) => b.sum < a.sum ? b : a);
  const md = off => { const s = dayStr(off); return `${+s.slice(5, 7)}월 ${+s.slice(8)}일`; };
  const avg = Math.round(vals.reduce((s, v) => s + v.v, 0) / 3 * 100);
  const summary = avg > 40 ? '세 리듬이 고루 높아 무엇이든 해볼 만한 날입니다. 중요한 약속이나 도전을 잡기에 좋습니다.'
    : avg > 0 ? '전체 흐름은 무난한 편입니다. 높은 리듬을 살리고 낮은 리듬은 무리하지 않게 조절하세요.'
    : avg > -40 ? '기운이 조금 가라앉은 날입니다. 일정을 여유 있게 잡고 쉬는 시간을 꼭 넣으세요.'
    : '세 리듬이 모두 낮은 충전의 날입니다. 큰 결정은 미루고 잠과 휴식을 먼저 챙기세요.';
  $('#bioOut').innerHTML = `
  <div class="bio-cards">${vals.map(v => `
    <div class="card bio" style="--c:${v.color}"><span>${v.name} (${v.period}일)</span><b>${Math.round(v.v * 100)}%</b><small>${word(v.v)} ${tomorrow.find(t => t.key === v.key).v > v.v ? '↗' : '↘'}</small></div>`).join('')}
  </div>
  <div class="card">
    <h2>📈 ±15일 흐름 차트 <small>살아온 날 ${vals[0].t.toLocaleString()}일</small></h2>
    <div class="legend">${BIO.map(b => `<span><i style="background:${b.color}"></i>${b.name}</span>`).join('')}<span class="legend-today">▮ 기준일</span></div>
    <canvas id="bioChart" role="img" aria-label="기준일 앞뒤 15일의 신체, 감성, 지성 바이오리듬 그래프"></canvas>
    <p class="note">세로축은 -100%(가장 낮음) ~ +100%(가장 높음), 가운데 0선을 지나는 날이 리듬이 바뀌는 ‘위험일’입니다.</p>
  </div>
  <div class="card">
    <h2>📝 바이오리듬 해설 <small>${md(0)} 기준</small></h2>
    <p class="lead"><b>종합 컨디션 ${avg}%</b> — ${summary}</p>
    <div class="bio-explain">${vals.map(v => {
      const up = tomorrow.find(t => t.key === v.key).v > v.v, tx = BIO_TEXT[v.key];
      return `<div class="bx" style="--c:${v.color}">
        <h3>${v.name} 리듬 <span>${Math.round(v.v * 100)}% · ${word(v.v)} · ${up ? '오르는 중 ↗' : '내리는 중 ↘'}</span></h3>
        <p class="bx-what">${tx.what}</p>
        <p>${tx.state[level(v.v)]}</p></div>`; }).join('')}
    </div>
    <ul class="advice">
      <li><b>👍 컨디션 좋은 날</b> ${md(best.off)} (세 리듬 평균 ${Math.round(best.sum / 3 * 100)}%) — 시험·발표·운동 경기 같은 중요한 일에 알맞습니다.</li>
      <li><b>🛌 쉬어 갈 날</b> ${md(worst.off)} (세 리듬 평균 ${Math.round(worst.sum / 3 * 100)}%) — 일정을 가볍게 하고 충분히 쉬세요.</li>
      <li><b>⚠️ 위험일</b> ${crit.length ? crit.join(', ') : '앞으로 15일 안에는 없습니다'} — 리듬이 바뀌는 날은 실수와 사고가 잦으니 서두르지 마세요.</li>
    </ul>
  </div>`;
  drawBio(birth, date);
}
function drawBio(birth, date) {
  const cv = $('#bioChart'); if (!cv) return;
  const w = cv.clientWidth, h = Math.max(200, Math.min(320, w * 0.5)), dpr = window.devicePixelRatio || 1;
  cv.style.height = h + 'px'; cv.width = w * dpr; cv.height = h * dpr;
  const c = cv.getContext('2d'); c.scale(dpr, dpr);
  const pad = { l: 34, r: 10, t: 12, b: 26 }, iw = w - pad.l - pad.r, ih = h - pad.t - pad.b;
  const [by, bm, bd] = birth.split('-').map(Number), [y, m, d] = date.split('-').map(Number);
  const t0 = dayNumber(y, m, d) - dayNumber(by, bm, bd);
  const X = off => pad.l + (off + 15) / 30 * iw, Y = v => pad.t + (1 - v) / 2 * ih;
  c.font = '11px system-ui, sans-serif'; c.fillStyle = '#5b5145'; c.strokeStyle = '#e2d6bf'; c.lineWidth = 1;
  [-1, -0.5, 0, 0.5, 1].forEach(v => { c.beginPath(); c.moveTo(pad.l, Y(v)); c.lineTo(w - pad.r, Y(v)); c.strokeStyle = v === 0 ? '#9c8c74' : '#e2d6bf'; c.stroke(); c.fillText(`${v * 100}`, 2, Y(v) + 4); });
  for (let off = -15; off <= 15; off += 5) {
    const t = new Date(Date.UTC(y, m - 1, d + off));
    c.fillText(`${t.getUTCMonth() + 1}/${t.getUTCDate()}`, X(off) - 12, h - 8);
  }
  c.fillStyle = 'rgba(178,58,42,.08)'; c.fillRect(X(-0.5), pad.t, X(0.5) - X(-0.5), ih);
  BIO.forEach(b => {
    c.beginPath(); c.strokeStyle = b.color; c.lineWidth = 2.4;
    for (let k = 0; k <= 300; k++) { const off = -15 + k / 10, v = Math.sin(2 * Math.PI * (t0 + off) / b.period); k ? c.lineTo(X(off), Y(v)) : c.moveTo(X(off), Y(v)); }
    c.stroke();
    c.beginPath(); c.fillStyle = b.color; c.arc(X(0), Y(Math.sin(2 * Math.PI * t0 / b.period)), 4.5, 0, 7); c.fill();
  });
}
['#bioBirth', '#bioDate'].forEach(s => $(s).addEventListener('change', () => { state.bioDate = $('#bioDate').value; save(); renderBio(); }));
let rz; window.addEventListener('resize', () => { clearTimeout(rz); rz = setTimeout(() => { if (!$('#panel-bio').hidden) renderBio(); }, 150); });

/* ── 시작 ───────────────────────────── */
initForm();
if (state.birth) runRecommend(false); else renderAll();
