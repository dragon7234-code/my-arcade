// 모든 페이지가 함께 쓰는 상단 메뉴를 <body> 맨 위에 넣습니다.
// 사용법: <script src="(상대경로)/common/site-nav.js" data-root="(포트폴리오 폴더까지의 상대경로)" data-current="works"></script>
//  - data-root    : 포트폴리오 index.html이 있는 폴더 (예: "../", 같은 폴더면 "")
//  - data-current : 지금 페이지에 해당하는 메뉴 (about | works | guestbook | intro)
//  - data-mode    : "overlay"면 전체 화면 게임처럼 본문을 내리지 않고 위에 겹쳐 둠
(function () {
  const me = document.currentScript;
  const root = me.dataset.root || '';
  const current = me.dataset.current || '';
  if (me.dataset.mode !== 'overlay') document.documentElement.classList.add('sn-flow');

  const items = [
    ['about', '소개', root + 'index.html#about'],
    ['works', '작품', root + 'index.html#works'],
    ['guestbook', '방명록', root + 'index.html#guestbook'],
    ['intro', '자기소개<span class="sn-long"> 페이지</span>', root + 'first-test/intro.html'],  // 모바일에서는 "자기소개"만
  ];

  const bar = document.createElement('div');
  bar.className = 'sn-bar';
  bar.setAttribute('role', 'navigation');
  bar.setAttribute('aria-label', '공통 메뉴');
  bar.innerHTML =
    '<div class="sn-inner">' +
      '<a class="sn-logo" href="' + root + 'index.html#about" aria-label="클로드 코드 스터디 첫 화면">🌱 <span>클로드 코드</span><b> 스터디</b></a>' +
      '<ul class="sn-menu">' +
        items.map(([id, label, href]) =>
          '<li><a href="' + href + '"' + (id === current ? ' aria-current="page"' : '') + '>' + label + '</a></li>'
        ).join('') +
      '</ul>' +
    '</div>';

  function insert() { document.body.prepend(bar); }
  if (document.body) insert(); else document.addEventListener('DOMContentLoaded', insert);
})();
