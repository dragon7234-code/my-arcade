/* Smart Change Network — 단일 페이지 동작 (해시 라우팅 · 변환 · NW Wiki) */
(() => {
  'use strict';

  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  const state = { meta: null, last: null, mapping: {} };

  async function api(path, body) {
    const res = await fetch(path, body ? {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    } : undefined);
    const data = await res.json().catch(() => ({ error: '서버 응답을 해석할 수 없습니다.' }));
    if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
    return data;
  }

  /* ───────── 라우팅 (원페이지) ───────── */
  const PAGES = ['migration', 'guide', 'wiki'];
  function route() {
    const page = PAGES.includes(location.hash.slice(1)) ? location.hash.slice(1) : 'migration';
    PAGES.forEach((p) => { $(`#page-${p}`).hidden = p !== page; });
    $$('.menu-item').forEach((a) => {
      const on = a.dataset.page === page;
      a.classList.toggle('active', on);
      if (on) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
    });
    window.scrollTo({ top: 0 });
  }
  window.addEventListener('hashchange', route);

  /* ───────── 초기화 ───────── */
  async function init() {
    route();
    try {
      state.meta = await api('/api/meta');
    } catch (e) {
      setStatus(`서버 연결 실패: ${e.message}`, 'err');
      return;
    }
    const { settings, vendors, ai } = state.meta;

    // 헤더·푸터
    $('#tagline').textContent = settings.tagline;
    $('#ft-company').textContent = settings.company;
    const mail = $('#ft-email');
    mail.textContent = settings.email;
    mail.href = `mailto:${settings.email}`;
    $('#ft-copy').textContent = `© ${new Date().getFullYear()} ${settings.company}. All rights reserved.`;
    $('#ft-compliance').innerHTML = settings.compliance.map((c) => `<li>${esc(c)}</li>`).join('');

    // 벤더 목록
    const opts = vendors.map((v) => `<option value="${esc(v.id)}">${esc(v.label)}</option>`).join('');
    $('#src-vendor').insertAdjacentHTML('beforeend', opts);
    $('#tgt-vendor').innerHTML = opts;
    $('#tgt-vendor').value = 'juniper_junos';
    $('#wiki-vendor').innerHTML = opts;

    // AI 모드 가능 여부
    [['#opt-ai']].forEach(([sel]) => {
      const box = $(sel);
      box.disabled = !ai.enabled;
      box.closest('label').classList.toggle('disabled', !ai.enabled);
      box.closest('label').title = ai.reason;
    });

    renderChips();
  }

  /* ───────── 장비 마이그레이션 ───────── */
  function setStatus(msg, cls = '') {
    const el = $('#convert-status');
    el.textContent = msg;
    el.className = `status ${cls}`;
  }

  $('#btn-sample').addEventListener('click', async () => {
    const v = $('#src-vendor').value === 'auto' ? 'cisco_ios' : $('#src-vendor').value;
    const { config } = await api(`/api/sample?vendor=${encodeURIComponent(v)}`);
    $('#src-config').value = config;
    state.mapping = {};
    setStatus('샘플 설정을 불러왔습니다.');
  });

  $('#src-file').addEventListener('change', (e) => {
    const f = e.target.files[0];
    if (!f) return;
    if (f.size > 2 * 1024 * 1024) { setStatus('파일이 너무 큽니다 (최대 2MB).', 'err'); return; }
    const r = new FileReader();
    r.onload = () => { $('#src-config').value = r.result; state.mapping = {}; setStatus(`${f.name} 을(를) 불러왔습니다.`); };
    r.readAsText(f);
    e.target.value = '';
  });

  $('#src-config').addEventListener('input', () => { state.mapping = {}; });
  $('#tgt-vendor').addEventListener('change', () => { state.mapping = {}; });

  async function runConvert() {
    const config = $('#src-config').value;
    if (!config.trim()) { setStatus('변경 전 설정을 입력하세요.', 'err'); return; }
    const useAI = $('#opt-ai').checked && !$('#opt-ai').disabled;
    const btn = $('#btn-convert');
    btn.disabled = true;
    setStatus(useAI ? '변환 중… (AI가 매뉴얼·커뮤니티를 검색하는 데 1~2분 걸릴 수 있습니다)' : '변환 중…');
    try {
      const r = await api('/api/convert', {
        config,
        source: $('#src-vendor').value,
        target: $('#tgt-vendor').value,
        mask: $('#opt-mask').checked,
        mapping: state.mapping,
        ai: useAI,
      });
      state.last = r;
      $('#tgt-config').value = r.output;
      renderReport(r);
      setStatus(`변환 완료 — 자동 변환율 ${r.stats.rate}%`, 'ok');
    } catch (e) {
      setStatus(e.message, 'err');
    } finally {
      btn.disabled = false;
    }
  }
  $('#btn-convert').addEventListener('click', runConvert);

  $('#btn-copy').addEventListener('click', async () => {
    const text = $('#tgt-config').value;
    if (!text) return;
    try { await navigator.clipboard.writeText(text); setStatus('클립보드에 복사했습니다.', 'ok'); }
    catch { $('#tgt-config').select(); document.execCommand('copy'); setStatus('복사했습니다.', 'ok'); }
  });

  $('#btn-download').addEventListener('click', () => {
    const text = $('#tgt-config').value;
    if (!text) return;
    const host = (text.match(/(?:hostname|host-name|sysname)\s+(\S+)/) || [])[1] || 'converted';
    const blob = new Blob([text], { type: 'text/plain;charset=utf-8' });
    const a = Object.assign(document.createElement('a'), { href: URL.createObjectURL(blob), download: `${host}_${$('#tgt-vendor').value}.txt` });
    a.click();
    URL.revokeObjectURL(a.href);
  });

  // 리포트 탭
  $$('.tab').forEach((t) => t.addEventListener('click', () => showTab(t.dataset.tab)));
  function showTab(name) {
    $$('.tab').forEach((t) => { t.classList.toggle('active', t.dataset.tab === name); t.setAttribute('aria-selected', t.dataset.tab === name); });
    $$('.tab-panel').forEach((p) => { p.hidden = p.dataset.panel !== name; });
  }

  function renderReport(r) {
    $('#report').hidden = false;
    const s = r.stats;
    const panel = (n) => $(`.tab-panel[data-panel="${n}"]`);

    panel('summary').innerHTML = `
      <div class="stats">
        <div class="stat ok"><b>${s.rate}%</b><span>자동 변환율</span></div>
        <div class="stat"><b>${s.converted}</b><span>변환 라인</span></div>
        <div class="stat bad"><b>${s.unsupported}</b><span>미지원 라인</span></div>
        <div class="stat"><b>${s.ignored}</b><span>무시(주석·기본값)</span></div>
      </div>
      <h4>판단 과정 (CoD · Chain-of-Draft)</h4>
      <ol class="cod">${r.reasoning.map((x) => `<li>${esc(x)}</li>`).join('')}</ol>
      ${r.warnings.length ? `<h4>검토 필요</h4><ul class="warn">${r.warnings.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>` : ''}
      <h4>${esc(vendorLabel(r.target))} 적용 팁</h4>
      <ul>${r.tips.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>
      ${r.ai_error ? `<p class="status err">AI 보강 실패: ${esc(r.ai_error)}</p>` : ''}`;

    panel('mapping').innerHTML = `
      <p class="muted">대상 포트 이름을 고친 뒤 <b>매핑 적용 후 재변환</b>을 누르면 결과에 반영됩니다.</p>
      <div class="table-wrap"><table>
        <thead><tr><th>원본 인터페이스</th><th>종류</th><th>속도</th><th>대상 인터페이스</th></tr></thead>
        <tbody>${r.mapping.map((m) => `<tr>
          <td class="mono">${esc(m.orig)}</td><td>${esc(kindLabel(m.kind))}</td><td>${esc(m.speed || '-')}</td>
          <td><input type="text" data-orig="${esc(m.orig)}" value="${esc(m.target)}" aria-label="${esc(m.orig)} 대상 이름"></td></tr>`).join('')}
        </tbody></table></div>
      <div class="card-foot"><button type="button" class="btn primary" id="btn-remap">매핑 적용 후 재변환</button></div>`;
    $('#btn-remap').addEventListener('click', () => {
      state.mapping = {};
      $$('input[data-orig]').forEach((i) => { if (i.value.trim()) state.mapping[i.dataset.orig] = i.value.trim(); });
      runConvert();
    });

    panel('unsupported').innerHTML = r.unsupported.length ? `
      <p class="muted">자동 변환하지 못한 라인입니다. AI 보강을 켜거나 NW Wiki에서 대상 벤더 명령을 확인하세요.</p>
      <div class="table-wrap"><table>
        <thead><tr><th>라인</th><th>원본</th><th>사유</th></tr></thead>
        <tbody>${r.unsupported.map((u) => `<tr><td>${u.no}</td><td class="mono">${esc(u.text)}</td><td>${esc(u.reason)}</td></tr>`).join('')}</tbody>
      </table></div>` : '<p>미지원 라인이 없습니다. 🎉</p>';

    panel('refs').innerHTML = `
      <p class="muted">${esc(vendorLabel(r.target))} 공식 매뉴얼·Q&amp;A 게시판과 커뮤니티입니다.</p>
      <ul class="src-list">${r.refs.map((x) => `<li><a href="${esc(x.url)}" target="_blank" rel="noopener noreferrer">${esc(x.title)}</a></li>`).join('')}</ul>`;

    const hasAI = !!r.ai;
    $('#tab-ai').hidden = !hasAI;
    panel('ai').innerHTML = hasAI ? renderAI(r.ai) : '';
    showTab(hasAI ? 'ai' : 'summary');
  }

  function vendorLabel(id) { return state.meta?.vendors.find((v) => v.id === id)?.label || id; }
  function kindLabel(k) { return { eth: '물리 포트', lag: 'LAG', svi: 'SVI', loop: 'Loopback', mgmt: '관리' }[k] || k; }

  /* ───────── 답변 렌더링 (AI / 내장 공통) ───────── */
  function md(text) {
    // 안전한 최소 마크다운: 먼저 escape 한 뒤 코드블록·제목·목록·굵게만 변환
    const blocks = [];
    let t = esc(text).replace(/```[\w-]*\n?([\s\S]*?)```/g, (_, code) => { blocks.push(code); return `\u0000${blocks.length - 1}\u0000`; });
    t = t.replace(/^#{2,4}\s*(.+)$/gm, '<h4>$1</h4>')
      .replace(/\*\*(.+?)\*\*/g, '<b>$1</b>')
      .replace(/`([^`\n]+)`/g, '<code>$1</code>')
      .replace(/^(?:[-*]|\d+\.)\s+(.+)$/gm, '<li>$1</li>')
      .replace(/(<li>.*<\/li>\n?)+/g, (m) => `<ul>${m}</ul>`)
      .replace(/\n{2,}/g, '<br><br>').replace(/\n/g, '<br>');
    return t.replace(/\u0000(\d+)\u0000/g, (_, i) => `<pre>${blocks[i]}</pre>`)
      .replace(/<br>(<\/?(?:ul|h4|pre))/g, '$1').replace(/(<\/(?:ul|h4|pre)>)<br>/g, '$1');
  }

  function sourcesHTML(list) {
    if (!list?.length) return '';
    return `<h4>참고 출처</h4><ul class="src-list">${list.map((x) =>
      `<li><a href="${esc(x.url)}" target="_blank" rel="noopener noreferrer">${esc(x.title)}</a></li>`).join('')}</ul>`;
  }

  function renderAI(a) {
    return `
      <p><span class="badge">Claude · 웹 검색</span></p>
      ${a.reasoning?.length ? `<h4>CoD (Chain-of-Draft)</h4><ol class="cod">${a.reasoning.map((x) => `<li>${esc(x)}</li>`).join('')}</ol>` : ''}
      ${a.cot ? `<details><summary>CoT 추론 요약 보기</summary><div class="cot">${esc(a.cot)}</div></details>` : ''}
      <div class="md">${md(a.answer)}</div>
      ${sourcesHTML(a.sources)}`;
  }

  /* ───────── NW Wiki ───────── */
  const CHIPS = ['VLAN 생성', 'Access 포트', 'Trunk 설정', 'LACP 묶기', 'SVI IP 설정', '기본 경로', 'OSPF', 'BGP', 'SSH 접속', 'NTP', 'SNMP', 'ACL', 'STP edge', '설정 저장', '상태 확인 show'];
  function renderChips() {
    $('#wiki-chips').innerHTML = CHIPS.map((c) => `<button type="button" class="chip">${esc(c)}</button>`).join('');
    $$('#wiki-chips .chip').forEach((b) => b.addEventListener('click', () => {
      $('#wiki-q').value = `${$('#wiki-vendor').selectedOptions[0].text}에서 ${b.textContent} 하는 방법`;
      ask();
    }));
  }

  async function ask() {
    const question = $('#wiki-q').value.trim();
    const out = $('#wiki-a');
    if (!question) { out.innerHTML = '<p class="status err">문의 내용을 입력하세요.</p>'; return; }
    const btn = $('#btn-ask');
    btn.disabled = true;
    out.innerHTML = '<p class="muted">답변을 찾고 있습니다…</p>';
    try {
      const a = await api('/api/wiki', { question, vendor: $('#wiki-vendor').value });
      if (a.engine === 'claude') {
        out.innerHTML = renderAI(a);
      } else {
        out.innerHTML = `
          <p><span class="badge">내장 KB</span>${a.ai_error ? ` <span class="status err">AI 실패: ${esc(a.ai_error)}</span>` : ''}</p>
          <h4>CoD (Chain-of-Draft)</h4>
          <ol class="cod">${a.reasoning.map((x) => `<li>${esc(x)}</li>`).join('')}</ol>
          <h4>답변</h4><pre>${esc(a.answer)}</pre>
          ${a.comparison?.length ? `<details><summary>다른 벤더 명령 비교</summary>${a.comparison.map((c) =>
            `<h4>${esc(c.vendor)}</h4><pre>${esc(c.cmd)}</pre>`).join('')}</details>` : ''}
          ${sourcesHTML(a.sources)}`;
      }
    } catch (e) {
      out.innerHTML = `<p class="status err">${esc(e.message)}</p>`;
    } finally {
      btn.disabled = false;
    }
  }
  $('#btn-ask').addEventListener('click', ask);
  $('#wiki-q').addEventListener('keydown', (e) => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) ask(); });

  init();
})();
