# PLAN.md — 이기종 네트워크 장비 설정 자동 변환 웹 (Config Converter)

## 1. 배경 및 목적

### 1.1 배경
- 노후 네트워크 장비 교체 시 기존 장비와 신규 장비의 **제조사(OS)가 다른 경우**가 많음
  (예: Cisco IOS → Juniper Junos, Cisco → Arista EOS, Huawei VRP → Cisco IOS-XE, 국산 L2/L3 → 외산 등)
- 제조사별 CLI 문법·계층 구조·인터페이스 명명 규칙이 달라 **엔지니어가 수작업으로 설정을 재작성**
- 수작업 변환은 시간 소요가 크고(장비당 수 시간~수일), 누락·오타로 인한 **장애 위험**이 존재

### 1.2 목적
- 기존 장비의 running-config를 업로드하면 **대상 제조사 문법으로 자동 변환**하는 웹 도구 개발
- 변환 결과의 **검토(Diff)·수정·다운로드**를 한 화면에서 제공
- 변환 불가/불확실 항목을 명확히 표시해 **누락 없는 교체 작업** 지원

### 1.3 기대 효과 (목표 KPI)
| 항목 | 현재(수작업) | 목표 |
|---|---|---|
| 장비 1대 설정 변환 시간 | 2~8시간 | 30분 이내 (검토 포함) |
| 주요 기능 자동 변환율 | - | 85% 이상 (L2/L3 기본 설정 기준) |
| 변환 누락 항목 | 파악 어려움 | 100% 리포트화 |

---

## 2. 범위 (Scope)

### 2.1 지원 제조사 / OS (단계별)
| 우선순위 | 제조사 | OS | 비고 |
|---|---|---|---|
| P1 | Cisco | IOS / IOS-XE | 가장 많은 기존 장비, 기준 포맷 |
| P1 | Juniper | Junos (set 형식 / 계층 형식) | |
| P1 | Arista | EOS | Cisco와 유사, 빠른 구현 가능 |
| P2 | Cisco | NX-OS | |
| P2 | Huawei | VRP | |
| P2 | HPE Aruba | AOS-CX / ProCurve | |
| P3 | 국산 | 다산네트웍스, 유비쿼스, 한드림넷 등 | 실 설정 샘플 확보 후 |

### 2.2 변환 대상 기능 (단계별)
- **1단계 (기본)**: hostname, 관리 IP, 계정(local user), banner, NTP, DNS, Syslog, SNMP, 인터페이스(description, shutdown, IP), VLAN, Access/Trunk 포트, SVI, Static Route
- **2단계 (L2/L3 확장)**: Port-channel(LACP), STP(MSTP/RSTP), ACL(Standard/Extended), VRF, DHCP Relay, HSRP/VRRP
- **3단계 (라우팅/보안)**: OSPF ✅, BGP ✅ (v0.2 구현 — 기본 이웃·광고·재분배), Route-map/Prefix-list, AAA(TACACS+/RADIUS), QoS(기본), Port-security

### 2.3 범위 외 (Out of Scope, 초기)
- 장비에 직접 접속하여 설정 수집/적용 (추후 확장 항목)
- 방화벽/로드밸런서 정책 변환
- 고급 QoS, MPLS, Multicast 등 복잡 기능 (변환 불가 리포트로만 처리)

---

## 3. 핵심 설계: 중간 모델(Vendor-Neutral IR) 방식

N개 제조사 간 1:1 변환기를 만들면 N×(N-1)개가 필요하므로,
**파서(Parser) → 공통 중간 모델(IR) → 생성기(Generator)** 구조로 N+N개로 축소한다.

```
 [원본 Config]                                                 [대상 Config]
 Cisco IOS ─┐                                              ┌─> Cisco IOS-XE
 Junos ─────┼─> Parser ─> [ 공통 중간 모델(IR, JSON) ] ─> Generator ─┼─> Junos
 Huawei ────┤                    │                         ├─> Arista EOS
 Arista ────┘                    ▼                         └─> Huawei VRP
                      인터페이스 매핑 / 사용자 편집
                      변환 불가 항목 리포트
```

### 3.1 중간 모델(IR) 예시 (Pydantic 스키마)
```json
{
  "system": { "hostname": "CORE-SW01", "domain": "corp.local",
              "ntp_servers": ["10.0.0.1"], "dns_servers": ["10.0.0.53"] },
  "vlans": [ { "id": 10, "name": "USER" }, { "id": 20, "name": "SERVER" } ],
  "interfaces": [
    { "name": "GigabitEthernet1/0/1", "normalized": { "type": "ethernet", "speed": "1G", "slot": 1, "port": 1 },
      "description": "TO-PC", "enabled": true,
      "switchport": { "mode": "access", "access_vlan": 10 } },
    { "name": "Vlan10", "normalized": { "type": "svi", "vlan": 10 },
      "ipv4": [ { "address": "192.168.10.1", "prefix": 24 } ] }
  ],
  "static_routes": [ { "prefix": "0.0.0.0/0", "next_hop": "192.168.1.254", "vrf": null } ],
  "unparsed_lines": [ { "line_no": 152, "text": "mls qos trust dscp", "reason": "unsupported" } ]
}
```

### 3.2 설계 원칙
- **손실 없는 추적**: 원본의 모든 라인은 "변환됨 / 부분 변환 / 미지원 / 무시(주석·기본값)" 중 하나로 분류
- **원본 라인 ↔ 결과 라인 매핑** 유지 → UI에서 클릭 시 상호 하이라이트
- **결정적(Deterministic) 변환**: 같은 입력 → 항상 같은 출력 (규칙 기반이 기본)
- 플러그인 구조: 제조사 추가 시 `parsers/<vendor>.py`, `generators/<vendor>/` 템플릿만 추가

---

## 4. 주요 기능 (Features)

### 4.1 설정 입력
- 파일 업로드(.txt/.cfg/.conf, 다중 파일) 또는 텍스트 붙여넣기
- **원본 제조사 자동 감지** (키워드 기반: `interface GigabitEthernet`, `set interfaces`, `sysname` 등) + 수동 선택
- 대상 제조사/OS/모델 선택 (모델별 포트 수·포트 명명 규칙 프로파일)

### 4.2 인터페이스 매핑 (핵심 UX)
- 기존 포트 ↔ 신규 포트 **매핑 테이블** 자동 제안
  - 예: `GigabitEthernet1/0/1` → `ge-0/0/0` (Junos는 0부터 시작) → `Ethernet1` (Arista)
- 드래그/드롭 또는 표 편집으로 수정, **CSV 업로드/다운로드** 지원
- 포트 수 부족, 속도 불일치(1G→10G), Uplink 재배치 경고

### 4.3 변환 결과 검토
- **Side-by-side Diff 뷰** (원본 / 변환 결과), 구문 하이라이팅
- 라인별 상태 색상: 🟢 변환 완료 / 🟡 부분 변환·검토 필요 / 🔴 변환 불가
- 결과 편집기에서 직접 수정 가능
- **변환 리포트**: 기능별 변환 통계, 미지원 라인 목록, 주의사항 (예: "Junos는 STP 기본 비활성")

### 4.4 출력
- 변환 Config 다운로드 (.txt), 변환 리포트 다운로드 (.html / .xlsx)
- Junos의 경우 `set` 형식 / 계층(curly brace) 형식 선택
- (선택) 작업 이력 저장 및 재사용 (프로젝트 단위)

### 4.5 검증 (2단계 이후)
- 대상 문법 기본 검증 (괄호/계층, 필수 항목, VLAN 존재 여부, IP 중복)
- [Batfish](https://www.batfish.org/) 연동: 원본/변환 설정의 **의미적 동등성** 비교 (인터페이스 IP, 라우팅, ACL 동작)

---

## 5. 기술 스택 (확정 · v0.1 구현)

| 구분 | 선택 | 이유 |
|---|---|---|
| 언어 | **Python + HTML5 / CSS / JavaScript** | 백엔드는 네트워크 자동화 생태계가 큰 Python, 화면은 순수 웹 표준 |
| 웹 서버 | Python 표준 라이브러리 `http.server` (ThreadingHTTPServer) | 설치 없이 사내망 PC·서버에서 바로 실행 |
| 변환 엔진 | 자체 파서·생성기 (`scn/converter.py`, dataclass IR) | 외부 의존성 없음, 라인 단위 추적 |
| 화면 | 원페이지 (헤더 / 메인 / 푸터 3단), 해시 라우팅 | 메뉴 3개(장비 마이그레이션, 설명서, NW Wiki)를 한 페이지에서 전환 |
| 앱 환경 | 반응형 CSS + Web App Manifest | 모바일 브라우저에서 홈 화면에 앱처럼 설치 |
| AI 보강 (선택) | Claude API (`anthropic` SDK) + 웹 검색 | 벤더 매뉴얼·Q&A·블로그·커뮤니티 근거의 CoT 요약 / CoD 단계 답변 |
| 테스트 | `unittest`, Headless Chrome UI 점검 | |
| 확장 시 | FastAPI, Monaco DiffEditor, Batfish, PostgreSQL | 사용자·이력 관리, Diff 편집기, 의미적 동등성 검증 |

---

## 6. 디렉터리 구조 (v0.1)

```
config_ch_tool/
├── PLAN.md / README.md / requirements.txt / config.json
├── app.py                    # 웹 서버 + REST API
├── scn/
│   ├── converter.py          # 감지·파싱·IR·생성·검증
│   ├── routing.py            # OSPF·BGP (v0.2 추가)
│   ├── wiki.py               # NW Wiki 내장 Q&A (17개 주제 × 6개 벤더)
│   ├── ai.py                 # Claude + 웹 검색 (민감정보 마스킹 후 전송)
│   ├── vendors.py            # 벤더 메타·공식 문서/커뮤니티 링크
│   └── samples.py            # 데모 설정
├── static/
│   ├── index.html            # 원페이지 (header / main / footer)
│   ├── css/style.css         # 공통 스타일 (메뉴 hover: 굵게 + 3D)
│   ├── js/app.js             # 라우팅·변환·리포트·Wiki
│   ├── manifest.webmanifest
│   └── icon.svg
└── tests/test_converter.py
```

---

## 7. API (v0.1)

| Method | Path | 설명 |
|---|---|---|
| GET | `/api/meta` | 서비스 정보(config.json), 벤더 목록, AI 모드 상태 |
| GET | `/api/sample?vendor=` | 샘플 설정 |
| POST | `/api/convert` | `{config, source, target, mask, mapping, ai}` → 변환 결과·통계·CoD·매핑·미지원·참고 링크(·AI 보강) |
| POST | `/api/wiki` | `{question, vendor}` (내장 KB 전용) → 답변·CoD·벤더 비교·출처 |

---

## 8. 보안 고려사항 (중요)

네트워크 설정 파일에는 **비밀번호 해시, SNMP 커뮤니티, TACACS/RADIUS 키, 내부 IP 체계**가 포함됨.

- **사내망 전용 배포**, 외부 인터넷 전송 금지 (외부 API·클라우드 LLM 사용 시 별도 승인 필요)
- 업로드 원본은 기본적으로 **메모리 처리 후 미저장**, 이력 저장 시 암호화(at-rest) 및 보존 기간 설정
- 비밀번호/키는 변환 시 **마스킹 옵션** 제공, 제조사 간 해시 호환 불가 항목(Type 5/7/8/9 ↔ Junos `$6$` 등)은
  "재설정 필요" 플레이스홀더로 출력하고 리포트에 명시
- 사용자 인증(사내 SSO/LDAP), 작업 이력 접근 권한 분리, 감사 로그
- 테스트 픽스처는 반드시 **익명화**(IP·호스트명·키 치환) 후 저장소에 커밋

---

## 9. 개발 일정 (마일스톤)

| 단계 | 기간 | 주요 산출물 |
|---|---|---|
| **M0. 준비** | 1주 | 실제 교체 대상 장비 설정 샘플 수집·익명화, 우선 변환 시나리오 확정 (예: Cisco IOS → Junos/Arista) |
| **M1. 코어 엔진** | 3주 | IR 스키마, Cisco IOS 파서, Junos/Arista 생성기, 1단계 기능, 골든 테스트, CLI 실행 도구 |
| **M2. 웹 MVP** | 2주 | 업로드 → 자동감지 → 포트 매핑 → Diff 검토 → 다운로드, 변환 리포트 |
| **M3. 파일럿** | 2주 | 실제 교체 건 2~3개 적용, 현업 피드백, 변환율 측정 |
| **M4. 기능 확장** | 4주 | 2단계 기능(LACP, STP, ACL, VRF, HSRP/VRRP), 역방향 파서(Junos/Arista → Cisco), Huawei/NX-OS |
| **M5. 검증·운영** | 3주 | Batfish 동등성 검증, 작업 이력·인증, Docker 배포, 운영 매뉴얼 |
| **M6. 확장** | 지속 | 3단계 기능(OSPF/BGP/AAA), 국산 장비, (선택) 장비 직접 수집/적용 |

---

## 10. 테스트 전략

- **골든 파일 테스트**: `fixtures/cisco_ios/core01.cfg` → `golden/cisco_ios_to_junos/core01.conf`와 정확히 일치 여부
- **Round-trip 테스트**: A → IR → A 재생성 시 의미 동일 (파서/생성기 동시 검증)
- **커버리지 리포트**: 샘플 설정 전체의 라인 분류 비율(변환/미지원)을 CI에서 추적 → 변환율 KPI
- **문법 검증**: 가능하면 가상 장비(Containerlab: cEOS, vJunos, CSR1000v/Cat8000v)에 실제 적용해 오류 확인
- **E2E**: Playwright로 업로드~다운로드 흐름 테스트

---

## 11. 리스크 및 대응

| 리스크 | 영향 | 대응 |
|---|---|---|
| 제조사별 기본값 차이 (STP, 포트 shutdown 기본 상태 등) | 변환 후 동작 차이 | 제조사별 "기본값 차이" 규칙을 명시적으로 출력 + 리포트 경고 |
| 1:1 대응 불가 기능 | 누락 | 미지원 라인 100% 리포트, 수동 처리 가이드 문구 제공 |
| 비밀번호 해시 비호환 | 접속 불가 | 플레이스홀더 + 적용 전 체크리스트 |
| 포트 구성 차이 (포트 수, 속도, 브레이크아웃) | 매핑 오류 | 모델 프로파일 기반 매핑 + 사용자 확인 단계 필수 |
| OS 버전별 문법 차이 | 적용 오류 | 대상 OS 버전 선택 옵션, 버전별 템플릿 분기 |
| 변환 결과 과신 | 장애 | "검토 필수" 안내, 적용 전 Diff 확인 및 승인 절차 권고 |

---

## 12. 향후 확장 아이디어

- **LLM 보조 변환(선택)**: 규칙 기반으로 변환하지 못한 라인에 한해 사내 승인된 LLM으로 *제안*만 생성(🟡 표시, 자동 적용 금지)
- 장비 직접 연동(Netmiko/NAPALM): 기존 장비에서 설정 수집 → 변환 → 신규 장비 적용(Dry-run/Commit confirm)
- 교체 작업 체크리스트·작업계획서(MOP) 자동 생성
- 다수 장비 일괄 변환 (사이트 단위)

---

## 13. 다음 액션 (Next Steps)

1. 교체 대상 장비의 **원본/대상 제조사 조합 우선순위** 확정 (가장 빈번한 조합 1~2개)
2. 실제 설정 샘플 5~10개 확보 및 익명화
3. IR 스키마 1단계 항목 정의 및 리뷰
4. 백엔드 프로젝트 스캐폴딩 (FastAPI + pytest) 후 Cisco IOS 파서부터 착수
