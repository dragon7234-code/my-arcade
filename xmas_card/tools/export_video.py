"""영상 카드를 MP4 파일로 내보냅니다 (극장 영사기/미디어 플레이어 상영용).

브라우저(Edge/Chrome)를 화면 없이 띄워 캔버스를 프레임 단위로 정확히 진행시키고,
각 프레임을 ffmpeg(H.264)로 인코딩합니다. 실시간 녹화가 아니므로 PC 성능과 무관하게
끊김 없는 영상이 나옵니다.

준비 (한 번만):
    python -m pip install -r requirements.txt

사용:
    python tools/export_video.py                          # 1920x1080, 30fps, 약 1분
    python tools/export_video.py --fps 60 --minutes 3
    python tools/export_video.py --width 3840 --height 2160 --out xmas_4k.mp4

좌→우, 우→좌 두 번의 비행이 한 묶음이며, 이 묶음이 이음매 없이 반복되도록 만들어집니다.
"""
from __future__ import annotations

import argparse
import base64
import math
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    ap = argparse.ArgumentParser(description="크리스마스 영상 카드 → MP4")
    ap.add_argument("--width", type=int, default=1920)
    ap.add_argument("--height", type=int, default=1080)
    ap.add_argument("--fps", type=int, default=30, choices=(24, 25, 30, 50, 60))
    ap.add_argument("--minutes", type=float, default=1.0, help="완성 영상 길이(분). 반복 단위로 올림")
    ap.add_argument("--crf", type=int, default=16, help="화질 (낮을수록 고화질, 14~20 권장)")
    ap.add_argument("--browser", default="msedge", choices=("msedge", "chrome"))
    ap.add_argument("--out", default=str(ROOT / "xmas_card.mp4"))
    args = ap.parse_args()

    try:
        from playwright.sync_api import sync_playwright
        import imageio_ffmpeg
    except ImportError:
        print("필요한 패키지가 없습니다:  python -m pip install -r requirements.txt")
        return 1

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    url = (ROOT / "index.html").resolve().as_uri() + "?capture"
    dt = 1.0 / args.fps
    out = Path(args.out).resolve()

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=args.browser, headless=True)
        page = browser.new_page(viewport={"width": args.width, "height": args.height},
                                device_scale_factor=1)
        page.goto(url)
        page.wait_for_function("window.__card !== undefined")
        page.evaluate("window.__card.ready()")
        cycle = page.evaluate("window.__card.cycle")
        intro = page.evaluate("window.__card.intro")

        loop_sec = 2 * cycle                       # 좌→우 + 우→좌
        loop_frames = round(loop_sec * args.fps)
        repeats = max(1, math.ceil(args.minutes * 60 / loop_sec))

        # 이전 비행의 별빛이 남아 있는 '정상 상태'에서 시작해야 반복 이음매가 보이지 않음
        warm = round((intro + loop_sec) * args.fps)
        page.evaluate("([dt, n]) => window.__card.step(dt, n)", [dt, warm])

        with tempfile.TemporaryDirectory() as tmp:
            unit = Path(tmp) / "unit.mp4"
            enc = subprocess.Popen(
                [ffmpeg, "-y", "-loglevel", "error",
                 "-f", "image2pipe", "-framerate", str(args.fps), "-c:v", "png", "-i", "-",
                 "-c:v", "libx264", "-preset", "slow", "-crf", str(args.crf),
                 "-tune", "film", "-pix_fmt", "yuv420p", "-r", str(args.fps),
                 "-movflags", "+faststart", str(unit)],
                stdin=subprocess.PIPE,
            )
            grab = """(dt) => { window.__card.step(dt);
                        return document.getElementById('c').toDataURL('image/png').split(',')[1]; }"""
            t0 = time.time()
            for i in range(loop_frames):
                png = base64.b64decode(page.evaluate(grab, dt))
                enc.stdin.write(png)
                if i % args.fps == 0 or i == loop_frames - 1:
                    pct = (i + 1) / loop_frames * 100
                    print(f"\r렌더링 {i + 1}/{loop_frames} 프레임 ({pct:5.1f}%)", end="", flush=True)
            enc.stdin.close()
            if enc.wait() != 0:
                print("\nffmpeg 인코딩 실패")
                return 1
            print(f"\n반복 단위 {loop_sec:.1f}초 완성 ({time.time() - t0:.0f}초 소요)")
            browser.close()

            # 반복 단위를 이어 붙여 최종 길이로 (재인코딩 없이)
            subprocess.run(
                [ffmpeg, "-y", "-loglevel", "error", "-stream_loop", str(repeats - 1),
                 "-i", str(unit), "-c", "copy", "-movflags", "+faststart", str(out)],
                check=True,
            )

    total = repeats * loop_sec
    print(f"완료: {out}  ({args.width}x{args.height}, {args.fps}fps, {total / 60:.1f}분, {repeats}회 반복)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
