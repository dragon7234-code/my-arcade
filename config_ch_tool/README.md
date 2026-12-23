# Smart Change Network

이기종 네트워크 장비 교체 시 설정을 대상 제조사 문법으로 자동 변환하는 원페이지 웹 서비스입니다.

- **백엔드**: Python 3.10+ 표준 라이브러리 (변환 엔진, NW Wiki, API 서버)
- **프론트엔드**: HTML5 · CSS · JavaScript (한 페이지, 헤더 / 메인 / 푸터 3단, 웹·모바일 앱 화면 겸용)
- **AI 모드 (선택)**: Claude + 웹 검색으로 벤더 매뉴얼·Q&A·블로그·커뮤니티를 근거로 CoT 요약과 CoD 단계 답변

## 실행

```bash
python app.py
# → http://127.0.0.1:8000
```

AI 모드:

```bash
pip install -r requirements.txt
ant auth login            # 또는 ANTHROPIC_API_KEY 환경변수 설정
SCN_AI=1 python app.py    # PowerShell: $env:SCN_AI=1; python app.py
```

| 환경변수 | 기본값 | 설명 |
|---|---|---|
| `SCN_HOST` | `127.0.0.1` | 바인드 주소 (사내망 공개 시 `0.0.0.0`) |
| `SCN_PORT` | `8000` | 포트 |
| `SCN_AI` | `0` | `1` 이면 AI 모드 사용 가능 |
| `SCN_MODEL` | `claude-opus-5-5` | AI 모드 모델 |

## 메뉴

| 메뉴 | 내용 |
|---|---|
| 장비 마이그레이션 | 좌측: 변경 전 벤더(자동 감지) + 설정 입력 / 우측: 변경할 벤더 + 변환 결과. 아래에 변환 요약(CoD), 포트 매핑(수정 후 재변환), 미지원 항목, 참고 자료, AI 보강 |
| 설명서 | 서비스 취지, 사용 방법, 변환 원리, 지원 범위, 주의사항 |
| NW Wiki | 벤더 선택 → 문의 창 / 자동답변 창. 내장 Q&A(17개 주제 × 6개 벤더) 답변 |

## 지원 벤더

Cisco IOS/IOS-XE · Cisco NX-OS · Arista EOS · Juniper Junos(set 형식) · Huawei VRP · HPE Aruba AOS-CX

## 자동 변환 범위

- 시스템·관리: hostname, DNS, NTP, Syslog, SNMP, 로컬 계정, SSH, 배너
- L2: VLAN, Access/Trunk, LACP, STP 모드, Edge 포트, MTU
- L3: SVI, Loopback, 관리 IP, 정적 경로
- **OSPF**: router-id, network 문 ↔ 인터페이스 단위 활성화 상호 변환, passive, cost, p2p, 재분배, default-information originate
- **BGP**: AS, router-id, iBGP/eBGP 이웃 옵션, network 광고, 재분배 (Junos 는 group·export 정책으로 생성)
- 미지원(리포트 표시): VRF, route-map·prefix-list 조건, OSPF 인증/스텁, EIGRP·RIP·IS-IS, ACL, QoS

## 구조

```
app.py               웹 서버 (정적 파일 + /api/meta, /api/sample, /api/convert, /api/wiki)
config.json          서비스명·공급사명·이메일·규정 준수 사항 (푸터에 표시)
scn/converter.py     감지 → 파싱 → 중간 모델(IR) → 생성, 라인별 변환/무시/미지원 추적
scn/routing.py       OSPF · BGP 파싱/생성 (network 문 ↔ 인터페이스 단위 정규화)
scn/wiki.py          NW Wiki 내장 Q&A
scn/ai.py            AI 모드 (Claude + web search, 민감정보 마스킹 후 전송)
scn/vendors.py       벤더 메타데이터·공식 문서 링크
scn/samples.py       데모용 샘플 설정
static/              index.html, css/style.css, js/app.js, manifest, icon
tests/               단위 테스트
```

## 테스트

```bash
python -m unittest discover -s tests -t .
```

## 회사 정보 변경

`config.json` 의 `company`, `email`, `compliance` 값을 실제 서비스 공급사 정보로 바꾸면 푸터에 바로 반영됩니다.
