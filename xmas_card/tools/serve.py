"""극장 상영용 실행기 + 방명록 서버 — 표준 라이브러리만 사용 (설치 불필요)

    python tools/serve.py              # Edge/Chrome 창으로 카드 열기
    python tools/serve.py --kiosk      # 극장 상영용 전체화면(키오스크)
    python tools/serve.py --lan        # 같은 와이파이의 휴대폰에서도 접속해 방명록 작성
    python tools/serve.py --no-sound   # 소리 없이 시작
    python tools/serve.py --no-browser # 서버만 실행

방명록 저장 위치: data/guestbook.json
종료: 브라우저 Alt+F4, 터미널 Ctrl+C
"""
from __future__ import annotations

import argparse
import functools
import http.server
import json
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "guestbook.json"
MAX_ENTRIES = 500
MAX_NAME, MAX_MSG = 20, 200

BROWSERS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
]


# ───────── 방명록 저장소 ─────────
class Guestbook:
    def __init__(self, path: Path):
        self.path = path
        self.lock = threading.Lock()
        self.last_post: dict[str, float] = {}

    def load(self) -> list[dict]:
        try:
            items = json.loads(self.path.read_text(encoding="utf-8"))
            return items if isinstance(items, list) else []
        except (FileNotFoundError, json.JSONDecodeError):
            return []

    def add(self, name: str, message: str, client: str) -> list[dict]:
        with self.lock:
            now = time.monotonic()
            if now - self.last_post.get(client, -99) < 3:
                raise ValueError("잠시 후 다시 남겨 주세요")
            self.last_post[client] = now
            items = self.load()
            items.insert(0, {
                "name": name,
                "message": message,
                "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            })
            items = items[:MAX_ENTRIES]
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(self.path)          # 원자적 교체: 저장 중 종료돼도 파일이 깨지지 않음
            return items


def clean(text: object, limit: int) -> str:
    if not isinstance(text, str):
        return ""
    text = "".join(ch for ch in text if ch == "\n" or ch.isprintable())
    return text.strip()[:limit]


# ───────── HTTP ─────────
class Handler(http.server.SimpleHTTPRequestHandler):
    book: Guestbook

    def log_message(self, *args):  # 상영 중 콘솔을 조용히
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()

    def _json(self, code: int, payload) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.split("?")[0] == "/api/guestbook":
            return self._json(200, self.book.load()[:200])
        if self.path.startswith(("/data/", "/tools/", "/.venv/")):
            return self.send_error(404)
        return super().do_GET()

    def do_HEAD(self):
        if self.path.startswith(("/data/", "/tools/", "/.venv/")):
            return self.send_error(404)
        return super().do_HEAD()

    def do_POST(self):
        if self.path.split("?")[0] != "/api/guestbook":
            return self.send_error(404)
        try:
            length = int(self.headers.get("Content-Length", 0))
        except ValueError:
            length = 0
        if not 0 < length <= 4096:
            return self._json(413, {"error": "내용이 너무 깁니다"})
        try:
            data = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return self._json(400, {"error": "잘못된 요청입니다"})
        if not isinstance(data, dict):
            return self._json(400, {"error": "잘못된 요청입니다"})
        name, msg = clean(data.get("name"), MAX_NAME), clean(data.get("message"), MAX_MSG)
        if not name or not msg:
            return self._json(400, {"error": "이름과 인사말을 모두 적어 주세요"})
        try:
            items = self.book.add(name, msg, self.client_address[0])
        except ValueError as e:
            return self._json(429, {"error": str(e)})
        return self._json(201, items[:200])


# ───────── 실행 ─────────
def find_browser() -> str | None:
    for p in BROWSERS:
        if Path(p).exists():
            return p
    for name in ("msedge", "google-chrome", "chromium", "chromium-browser", "chrome"):
        if found := shutil.which(name):
            return found
    return None


def free_port(host: str, preferred: int) -> int:
    for port in (preferred, 0):
        with socket.socket() as s:
            try:
                s.bind((host, port))
                return s.getsockname()[1]
            except OSError:
                continue
    raise RuntimeError("사용 가능한 포트가 없습니다")


def lan_ip() -> str:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))   # 실제 전송 없음: 내 IP 확인용
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"


def main() -> int:
    # Windows 콘솔(cp949 등)에서 출력할 수 없는 문자가 있어도 서버가 죽지 않도록
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(description="크리스마스 영상 카드 상영기 + 방명록 서버")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--lan", action="store_true", help="같은 네트워크의 다른 기기에서도 접속 허용")
    ap.add_argument("--no-browser", action="store_true", help="브라우저를 열지 않음")
    ap.add_argument("--no-sound", action="store_true", help="소리 끄고 시작")
    ap.add_argument("--kiosk", action="store_true", help="전체화면(키오스크)으로 열기")
    args = ap.parse_args()

    host = "0.0.0.0" if args.lan else "127.0.0.1"
    port = free_port(host, args.port)
    Handler.book = Guestbook(DATA)
    handler = functools.partial(Handler, directory=str(ROOT))
    server = http.server.ThreadingHTTPServer((host, port), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    local = f"http://127.0.0.1:{port}/index.html"
    print(f"카드 주소: {local}")
    if args.lan:
        print(f"다른 기기에서: http://{lan_ip()}:{port}/index.html")
    print(f"방명록 파일: {DATA}")

    if not args.no_browser:
        exe = find_browser()
        if not exe:
            print("Edge/Chrome을 찾지 못했습니다. 위 주소를 브라우저에서 열고 F 키를 누르세요.")
        else:
            url = local + ("" if args.no_sound else "?sound")
            profile = tempfile.mkdtemp(prefix="xmas_card_")
            cmd = [exe, f"--user-data-dir={profile}", "--autoplay-policy=no-user-gesture-required",
                   "--no-first-run", "--disable-session-crashed-bubble", "--disable-infobars"]
            cmd += ["--kiosk", url] if args.kiosk else [f"--app={url}", "--window-size=1280,760"]
            subprocess.Popen(cmd)
            print("브라우저를 " + ("전체화면으로" if args.kiosk else "창으로") + " 열었습니다. (F 키: 전체화면 전환)")

    try:
        # Edge/Chrome 실행 파일은 창을 띄운 뒤 바로 종료되므로 브라우저 프로세스를 기다리지 않음
        print("서버 실행 중 - 종료하려면 이 터미널에서 Ctrl+C")
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
