"""Smart Change Network 웹 서버 (Python 표준 라이브러리만 사용).

실행:  python app.py            → http://127.0.0.1:8000
옵션:  SCN_HOST / SCN_PORT      바인드 주소·포트 (기본 127.0.0.1:8000)
       SCN_AI=1                 AI 모드 활성화 (pip install anthropic 필요)
"""
from __future__ import annotations

import json
import mimetypes
import os
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from scn import ai, wiki
from scn.converter import convert
from scn.samples import SAMPLES
from scn.vendors import VENDORS, vendor_list

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
MAX_BODY = 2 * 1024 * 1024  # 2 MB

# Windows 레지스트리 값에 따라 .js 가 text/plain 으로 잡히는 문제 방지 (nosniff 와 충돌)
for _ext, _type in {".js": "application/javascript", ".css": "text/css", ".svg": "image/svg+xml",
                    ".webmanifest": "application/manifest+json", ".html": "text/html"}.items():
    mimetypes.add_type(_type, _ext)


def load_settings() -> dict:
    return json.loads((ROOT / "config.json").read_text(encoding="utf-8"))


class Handler(BaseHTTPRequestHandler):
    server_version = "SmartChangeNetwork/0.1"

    # ── 공통 응답 ──
    def _send(self, status: int, body: bytes, ctype: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data, status: int = 200) -> None:
        self._send(status, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _error(self, msg: str, status: int = 400) -> None:
        self._json({"error": msg}, status)

    def _body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            raise ValueError("요청이 너무 큽니다 (최대 2MB).")
        return json.loads(self.rfile.read(n).decode("utf-8") or "{}")

    def log_message(self, fmt, *args):  # 요청 본문(설정)은 기록하지 않음
        print(f"[{self.log_date_time_string()}] {self.command} {self.path.split('?')[0]} {args[1] if len(args) > 1 else ''}")

    # ── GET ──
    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/api/meta":
            return self._json({"settings": load_settings(), "vendors": vendor_list(), "ai": ai.status()})
        if url.path == "/api/sample":
            v = parse_qs(url.query).get("vendor", ["cisco_ios"])[0]
            return self._json({"vendor": v, "config": SAMPLES.get(v, SAMPLES["cisco_ios"])})
        return self._static(url.path)

    def _static(self, path: str):
        rel = "index.html" if path in ("", "/") else path.lstrip("/")
        target = (STATIC / rel).resolve()
        if STATIC not in target.parents or not target.is_file():
            return self._error("Not found", HTTPStatus.NOT_FOUND)
        ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        self._send(200, target.read_bytes(), ctype)

    # ── POST ──
    def do_POST(self):
        try:
            data = self._body()
        except (ValueError, json.JSONDecodeError) as e:
            return self._error(str(e))
        path = urlparse(self.path).path
        try:
            if path == "/api/convert":
                return self._convert(data)
            if path == "/api/wiki":
                return self._wiki(data)
        except ValueError as e:
            return self._error(str(e))
        except RuntimeError as e:          # AI 오류: 메시지를 그대로 안내
            return self._error(str(e), 502)
        return self._error("Not found", HTTPStatus.NOT_FOUND)

    def _convert(self, d: dict):
        config = (d.get("config") or "").strip()
        if not config:
            raise ValueError("변경 전 설정을 입력하세요.")
        result = convert(config, d.get("source", "auto"), d.get("target", ""),
                         {"mask": bool(d.get("mask", True)), "mapping": d.get("mapping") or {}})
        if d.get("ai"):
            try:
                result["ai"] = ai.review_conversion(config, VENDORS[result["source"]]["label"],
                                                    VENDORS[result["target"]]["label"], result["output"], result["unsupported"])
            except RuntimeError as e:
                result["ai_error"] = str(e)
        return self._json(result)

    def _wiki(self, d: dict):
        q = (d.get("question") or "").strip()
        vendor = d.get("vendor", "")
        if not q:
            raise ValueError("문의 내용을 입력하세요.")
        # NW Wiki 는 내장 Q&A(KB) 답변만 사용 (AI 웹 검색 답변 비활성화)
        return self._json(wiki.answer(q, vendor))


def main():
    host = os.environ.get("SCN_HOST", "127.0.0.1")
    port = int(os.environ.get("SCN_PORT", "8000"))
    srv = ThreadingHTTPServer((host, port), Handler)
    print(f"Smart Change Network 실행 중 → http://{host}:{port}  (AI: {ai.status()['reason']})")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
