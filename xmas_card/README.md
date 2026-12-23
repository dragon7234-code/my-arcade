# 🎄 크리스마스 영상 카드

눈 내리는 유럽 전나무숲 위로 산타 썰매가 5초 동안 날아가며 별빛 발자국을 남기고,
**Merry Christmas!** / **Happy New Year!** 문구가 페이드 인·아웃됩니다.
좌→우, 우→좌로 번갈아 끝없이 반복됩니다.

## 상영 방법

| 방법 | 명령 | 특징 |
|---|---|---|
| 창으로 보기 | `.venv\Scripts\python tools/serve.py` | Edge/Chrome 창으로 실행, 소리 켜짐, 방명록 공유 |
| 극장 상영 | `.venv\Scripts\python tools/serve.py --kiosk` | 전체화면(키오스크)으로 실행 |
| 관객 휴대폰 방명록 | `.venv\Scripts\python tools/serve.py --lan` | 같은 와이파이 기기에서 접속 가능 |
| 그냥 열기 | `index.html` 더블클릭 → `F` | 서버 불필요 (방명록은 이 기기에만 저장) |
| 영상 파일 | `xmas_card.mp4` | 영사기·미디어 플레이어용 (반복 재생 설정) |

조작: **F** 전체화면 전환 · **M** 사운드 · **Space** 일시정지 · 우측 상단 **카드 퍼가기 / 방명록**
(마우스를 2.5초 움직이지 않으면 메뉴와 커서가 숨겨집니다)

## MP4 다시 만들기

```bash
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python tools/export_video.py                     # 1080p 30fps 약 1분
.venv\Scripts\python tools/export_video.py --fps 60 --minutes 5
.venv\Scripts\python tools/export_video.py --width 3840 --height 2160 --out xmas_4k.mp4
```

## 구성

```
index.html          HTML5 구조 (canvas, dialog 메뉴)
css/style.css       화면 · 메뉴 · 패널 스타일
js/card.js          장면 렌더링 (전나무숲, 눈, 산타 썰매, 별빛 자국, 문구)
js/audio.js         Web Audio 합성 사운드 (썰매 방울, 차임, 바람)
js/ui.js            카드 퍼가기 · 방명록
tools/serve.py      상영 실행기 + 방명록 API (표준 라이브러리)
tools/export_video.py  MP4 내보내기 (Playwright + ffmpeg)
data/guestbook.json 방명록 저장 파일 (자동 생성)
```

속도·문구 변경: `js/card.js` 상단의 `PASS`(비행 시간), `GAP`, `PHRASES`.
