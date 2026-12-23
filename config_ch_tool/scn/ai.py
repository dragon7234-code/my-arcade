"""AI 모드 (선택): Claude + 웹 검색으로 벤더 매뉴얼·Q&A·블로그·커뮤니티를 근거로 답변.

- 기본은 꺼짐. 환경변수 SCN_AI=1 이고 `pip install anthropic` 이 되어 있을 때만 동작한다.
- 인증: `ant auth login` 프로필 또는 ANTHROPIC_API_KEY 를 SDK 가 자동으로 읽는다.
- 외부로 나가기 전 비밀번호·SNMP 커뮤니티·키 값을 mask_secrets() 로 치환한다.
- CoT: 모델의 추론 요약(thinking summary), CoD: 응답에 포함된 '## CoD' 초안 단계.
"""
from __future__ import annotations

import os
import re

try:
    import anthropic
except ImportError:  # AI 모드는 선택 기능
    anthropic = None

MODEL = os.environ.get("SCN_MODEL", "claude-opus-5-5")

SYSTEM = """당신은 멀티벤더 네트워크 장비(Cisco, Juniper, Arista, Huawei, HPE Aruba 등) 교체·마이그레이션 전문 엔지니어입니다.

근거 우선순위: 1) 벤더 공식 매뉴얼·설정 가이드·릴리스 노트 2) 벤더 공식 Q&A 커뮤니티 3) 신뢰할 수 있는 기술 블로그·소셜 게시판.
웹 검색으로 확인한 내용은 출처를 남기고, 확인하지 못했거나 OS 버전·모델에 따라 달라지는 부분은 '검증 필요'로 표시합니다.
입력 설정의 <...> 형태 값은 마스킹된 민감정보이므로 그대로 둡니다.

응답은 한국어로, 아래 형식을 지킵니다.
## CoD
- 핵심 판단 단계를 한 줄 10단어 이내의 초안으로 3~6줄
## 답변
설명과 바로 적용 가능한 설정 코드 블록
## 주의사항
- 적용 전 확인할 점"""

_SECRET_PATTERNS = [
    r"(snmp-server community\s+)(\S+)",
    r"(snmp-agent community (?:read|write)\s+(?:cipher\s+)?)(\S+)",
    r"(snmp community\s+)(\S+)",
    r"((?:secret|password)\s+(?:\d\s+)?(?:irreversible-cipher\s+|cipher\s+|plaintext\s+|ciphertext\s+)?)(\S+)",
    r"((?:encrypted-password|plain-text-password)\s+)(\S+)",
    r"((?:tacacs-server|radius-server)\s+(?:host\s+\S+\s+)?key\s+(?:\d\s+)?)(\S+)",
    r"(\bkey\s+(?:\d\s+)?)(?!generate\b|chain\b|config\b)(\S+)",
]


def mask_secrets(text: str) -> str:
    for pat in _SECRET_PATTERNS:
        text = re.sub(pat, lambda m: m.group(1) + "<MASKED>", text, flags=re.I)
    return text


def enabled() -> bool:
    return anthropic is not None and os.environ.get("SCN_AI", "0") == "1"


def status() -> dict:
    if anthropic is None:
        return {"enabled": False, "reason": "anthropic 패키지 미설치 (pip install anthropic)"}
    if os.environ.get("SCN_AI", "0") != "1":
        return {"enabled": False, "reason": "SCN_AI=1 로 서버를 시작하면 활성화됩니다"}
    return {"enabled": True, "reason": f"Claude ({MODEL}) + 웹 검색"}


def _parse(text: str) -> tuple[list[str], str]:
    """'## CoD' 섹션은 추론 단계 목록으로, 나머지는 답변 본문으로 분리."""
    m = re.search(r"##\s*CoD\s*\n(.*?)(?=\n##\s|\Z)", text, re.S)
    if not m:
        return [], text.strip()
    steps = [re.sub(r"^[-*\d.)\s]+", "", s).strip() for s in m.group(1).splitlines() if s.strip()]
    body = (text[: m.start()] + text[m.end():]).strip()
    return steps, body


def _ask(prompt: str) -> dict:
    if not enabled():
        raise RuntimeError(status()["reason"])
    client = anthropic.Anthropic()
    tools = [{"type": "web_search_20260318", "name": "web_search", "max_uses": 6}]
    kwargs = dict(
        model=MODEL,
        max_tokens=16000,
        system=SYSTEM,
        thinking={"type": "adaptive", "display": "summarized"},
        output_config={"effort": "medium"},
        tools=tools,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    messages = [{"role": "user", "content": prompt}]
    blocks = []
    container = None
    try:
        resp = client.beta.messages.create(messages=messages, **kwargs)
        blocks += resp.content
        for _ in range(5):                      # 서버 도구 루프가 멈춘 경우 이어서 진행
            if resp.stop_reason != "pause_turn":
                break
            if getattr(resp, "container", None):
                container = resp.container.id
            messages.append({"role": "assistant", "content": resp.content})
            extra = {"container": container} if container else {}
            resp = client.beta.messages.create(messages=messages, **kwargs, **extra)
            blocks += resp.content
    except anthropic.AuthenticationError:
        raise RuntimeError("Claude 인증 실패 — 'ant auth login' 또는 ANTHROPIC_API_KEY 를 확인하세요.")
    except anthropic.RateLimitError:
        raise RuntimeError("요청 한도 초과 — 잠시 후 다시 시도하세요.")
    except anthropic.APIStatusError as e:
        raise RuntimeError(f"Claude API 오류 ({e.status_code}): {e.message}")
    except anthropic.APIConnectionError:
        raise RuntimeError("Claude API 연결 실패 — 네트워크/프록시를 확인하세요.")

    if resp.stop_reason == "refusal":
        raise RuntimeError("모델이 이 요청에 답변하지 않았습니다. 질문을 바꿔 다시 시도하세요.")

    text, cot, sources, seen = [], [], [], set()

    def add_src(url, title):
        if url and url not in seen:
            seen.add(url)
            sources.append({"title": title or url, "url": url})

    for b in blocks:
        if b.type == "thinking" and getattr(b, "thinking", ""):
            cot.append(b.thinking.strip())
        elif b.type == "text":
            text.append(b.text)
            for c in getattr(b, "citations", None) or []:
                add_src(getattr(c, "url", None), getattr(c, "title", None))
        elif b.type == "web_search_tool_result" and isinstance(b.content, list):
            for r in b.content:
                add_src(getattr(r, "url", None), getattr(r, "title", None))

    steps, body = _parse("".join(text))
    return {"answer": body, "reasoning": steps, "cot": "\n\n".join(cot), "sources": sources[:12], "engine": "claude"}


def ask_wiki(question: str, vendor_label: str) -> dict:
    return _ask(f"[대상 벤더] {vendor_label}\n[질문]\n{question}\n\n"
                f"{vendor_label} 공식 매뉴얼과 Q&A 게시판, 관련 블로그·커뮤니티를 검색해 근거와 함께 답하세요.")


def review_conversion(config: str, src_label: str, tgt_label: str, rule_output: str, unsupported: list[dict]) -> dict:
    unsup = "\n".join(f"{u['no']}: {u['text'].strip()}  ({u['reason']})" for u in unsupported[:80]) or "(없음)"
    return _ask(
        f"[원본 벤더] {src_label}\n[대상 벤더] {tgt_label}\n\n"
        f"[원본 설정]\n{mask_secrets(config)[:60000]}\n\n"
        f"[규칙 엔진 변환 결과]\n{rule_output[:60000]}\n\n"
        f"[규칙 엔진이 변환하지 못한 라인]\n{unsup}\n\n"
        f"할 일: 1) 변환하지 못한 라인마다 {tgt_label} 의 등가 설정을 공식 문서 근거로 제안 "
        f"2) 규칙 엔진 결과에서 문법·기본값 차이로 문제가 될 부분 지적 "
        f"3) 최종 추가/수정 설정을 하나의 코드 블록으로 정리."
    )
