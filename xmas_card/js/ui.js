/* 우측 상단 메뉴: 카드 퍼가기 · 방명록
   방명록은 tools/serve.py 가 제공하는 /api/guestbook 에 저장하고,
   서버 없이 파일로 열었을 때는 이 브라우저(localStorage)에만 저장합니다. */
(() => {
'use strict';
if (new URLSearchParams(location.search).has('capture')) return;

const $ = (sel, root = document) => root.querySelector(sel);
const API = '/api/guestbook';
const LOCAL_KEY = 'xmas_card_guestbook';
const onHttp = location.protocol.startsWith('http');

/* ───── 공통: 패널 열고 닫기 ───── */
document.querySelectorAll('[data-open]').forEach(btn => {
  btn.addEventListener('click', e => {
    e.stopPropagation();
    const dlg = document.getElementById(btn.dataset.open);
    if (btn.dataset.open === 'guestbook') loadGuestbook();
    dlg.showModal();
  });
});
document.querySelectorAll('dialog.panel').forEach(dlg => {
  $('.close', dlg).addEventListener('click', () => dlg.close());
  // 바깥(어두운 배경) 클릭 시 닫기
  dlg.addEventListener('click', e => { if (e.target === dlg) dlg.close(); });
});

function say(dlg, text, ok = true) {
  const st = $('.status', dlg);
  st.textContent = text;
  st.classList.toggle('error', !ok);
  clearTimeout(st._t);
  st._t = setTimeout(() => { st.textContent = ''; }, 3500);
}

async function copy(text) {
  try { await navigator.clipboard.writeText(text); return true; }
  catch {
    // file:// 등 클립보드 API가 막힌 환경용 대체 방법
    const ta = document.createElement('textarea');
    ta.value = text; ta.style.position = 'fixed'; ta.style.opacity = '0';
    document.body.appendChild(ta); ta.select();
    const ok = document.execCommand('copy');
    ta.remove();
    return ok;
  }
}

/* ───── 카드 퍼가기 ───── */
const shareDlg = $('#share');
const cardURL = (() => {
  const u = new URL(location.href);
  u.search = ''; u.hash = '';
  return u.href;
})();
$('#embed').value =
  `<iframe src="${cardURL}" width="960" height="540" style="border:0;border-radius:12px" ` +
  `allow="fullscreen; autoplay" allowfullscreen title="Merry Christmas & Happy New Year"></iframe>`;

shareDlg.addEventListener('click', async e => {
  const act = e.target.closest('[data-act]')?.dataset.act;
  if (!act) return;
  if (act === 'copy-link') {
    say(shareDlg, (await copy(cardURL)) ? '링크를 복사했어요 ✦' : '복사에 실패했어요. 주소창의 링크를 사용해 주세요.');
  } else if (act === 'copy-embed') {
    $('#embed').select();
    say(shareDlg, (await copy($('#embed').value)) ? '삽입 코드를 복사했어요 ✦' : '복사에 실패했어요. 코드를 직접 선택해 복사해 주세요.');
  } else if (act === 'native-share') {
    try { await navigator.share({ title: 'Merry Christmas & Happy New Year', text: '크리스마스 카드가 도착했어요 🎄', url: cardURL }); }
    catch { /* 사용자가 취소 */ }
  }
});
if (navigator.share) $('[data-act="native-share"]', shareDlg).hidden = false;
if (!onHttp) {
  say(shareDlg, '지금은 파일로 열려 있어요. 다른 사람과 나누려면 웹에 올린 주소를 사용하세요.', false);
}
// 내보낸 MP4가 있으면 다운로드 버튼 노출
if (onHttp) {
  fetch('xmas_card.mp4', { method: 'HEAD' })
    .then(r => { if (r.ok) $('#mp4').hidden = false; })
    .catch(() => {});
}

/* ───── 방명록 ───── */
const gbDlg = $('#guestbook');
const form = $('#gb-form');
const list = $('#gb-list');
let useServer = onHttp;

function readLocal() {
  try { return JSON.parse(localStorage.getItem(LOCAL_KEY)) || []; } catch { return []; }
}
function writeLocal(items) {
  try { localStorage.setItem(LOCAL_KEY, JSON.stringify(items.slice(0, 300))); } catch {}
}

function fmtDate(iso) {
  const d = new Date(iso);
  if (isNaN(d)) return '';
  return d.toLocaleString('ko-KR', { month: 'long', day: 'numeric', hour: '2-digit', minute: '2-digit' });
}

function render(items) {
  list.replaceChildren();
  if (!items.length) {
    const li = document.createElement('li');
    li.className = 'empty';
    li.textContent = '첫 번째 별빛 인사를 남겨 주세요 ✦';
    list.append(li);
    return;
  }
  for (const it of items) {
    const li = document.createElement('li');
    const head = document.createElement('div');
    const name = document.createElement('strong');
    const time = document.createElement('time');
    const msg = document.createElement('p');
    name.textContent = it.name;               // textContent: HTML 삽입 방지
    time.textContent = fmtDate(it.time);
    time.dateTime = it.time;
    msg.textContent = it.message;
    head.append(name, time);
    li.append(head, msg);
    list.append(li);
  }
}

async function loadGuestbook() {
  if (useServer) {
    try {
      const r = await fetch(API, { cache: 'no-store' });
      if (!r.ok) throw new Error(r.status);
      render(await r.json());
      return;
    } catch {
      useServer = false;
    }
  }
  render(readLocal());
  say(gbDlg, '서버 없이 열려 있어 이 기기에만 저장됩니다. (python tools/serve.py 로 실행하면 모두가 공유)', false);
}

form.addEventListener('input', () => {
  $('.count', form).textContent = `${form.message.value.length} / 200`;
});

form.addEventListener('submit', async e => {
  e.preventDefault();
  const entry = { name: form.name.value.trim(), message: form.message.value.trim() };
  if (!entry.name || !entry.message) return;
  const btn = $('button[type=submit]', form);
  btn.disabled = true;
  try {
    if (useServer) {
      const r = await fetch(API, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(entry),
      });
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || r.status);
      render(await r.json());
    } else {
      const items = [{ ...entry, time: new Date().toISOString() }, ...readLocal()];
      writeLocal(items);
      render(items);
    }
    form.reset();
    $('.count', form).textContent = '0 / 200';
    say(gbDlg, '인사가 별빛이 되어 남았어요 ✦');
  } catch (err) {
    say(gbDlg, `저장하지 못했어요: ${err.message}`, false);
  } finally {
    btn.disabled = false;
  }
});
})();
