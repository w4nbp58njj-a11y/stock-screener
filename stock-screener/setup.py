"""
Render 启动前准备 - 下载中文字体
buildCommand 跑这个
"""
import os
import sys
import urllib.request
from pathlib import Path

FONTS_DIR = Path(__file__).parent / "fonts"
SIMHEI_PATH = FONTS_DIR / "SimHei.ttf"

FONT_URLS = [
    # jsDelivr CDN (最快)
    "https://cdn.jsdelivr.net/gh/StellarCN/scp_zh@master/fonts/SimHei.ttf",
    # GitHub raw
    "https://raw.githubusercontent.com/StellarCN/scp_zh/master/fonts/SimHei.ttf",
    # GitHub 备用
    "https://github.com/StellarCN/scp_zh/raw/master/fonts/SimHei.ttf",
]


def main():
    FONTS_DIR.mkdir(exist_ok=True)

    if SIMHEI_PATH.exists() and SIMHEI_PATH.stat().st_size > 1_000_000:
        print(f"OK: SimHei.ttf already exists ({SIMHEI_PATH.stat().st_size / 1024:.0f}KB)")
        return

    print("Downloading SimHei.ttf...")
    for url in FONT_URLS:
        try:
            print(f"  Trying: {url[:60]}")
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = resp.read()
                if len(data) > 1_000_000:
                    SIMHEI_PATH.write_bytes(data)
                    print(f"  OK: {len(data)/1024:.0f}KB saved to {SIMHEI_PATH}")
                    return
                else:
                    print(f"  Too small: {len(data)} bytes")
        except Exception as e:
            print(f"  Failed: {e}")

    print("ERROR: Failed to download font from all sources")
    sys.exit(1)


if __name__ == "__main__":
    main()
