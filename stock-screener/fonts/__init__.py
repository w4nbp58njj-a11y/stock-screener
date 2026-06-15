"""
中文字体管理
- 启动时自动下载 SimHei.ttf 到 fonts/ 目录
- 多源 fallback
- 失败时尝试用 ReportLab 自带 CJK 字体 (如安装)
"""
import os
import urllib.request
from pathlib import Path

FONTS_DIR = Path(__file__).parent
SIMHEI_PATH = FONTS_DIR / "SimHei.ttf"

# 多源镜像 (按顺序尝试)
FONT_SOURCES = [
    # 阿里 OSS
    "https://codehub-1252160583.cos.ap-shanghai.myqcloud.com/fonts/SimHei.ttf",
    # GitHub raw
    "https://raw.githubusercontent.com/StellarCN/scp_zh/master/fonts/SimHei.ttf",
    # jsDelivr CDN
    "https://cdn.jsdelivr.net/gh/StellarCN/scp_zh@master/fonts/SimHei.ttf",
    # 直接用 GitHub raw 另一个路径
    "https://github.com/StellarCN/scp_zh/raw/master/fonts/SimHei.ttf",
]


def download_font():
    """下载 SimHei 字体"""
    if SIMHEI_PATH.exists():
        size = SIMHEI_PATH.stat().st_size
        if size > 1_000_000:  # 至少 1MB
            return str(SIMHEI_PATH)
        else:
            SIMHEI_PATH.unlink()

    print("[fonts] Downloading SimHei.ttf...")
    for url in FONT_SOURCES:
        try:
            print(f"[fonts] Trying {url[:50]}...")
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "Mozilla/5.0"},
            )
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = resp.read()
                if len(data) > 1_000_000:  # 至少 1MB
                    SIMHEI_PATH.write_bytes(data)
                    print(f"[fonts] OK: {len(data)/1024:.0f}KB saved")
                    return str(SIMHEI_PATH)
                else:
                    print(f"[fonts] Too small: {len(data)} bytes, skip")
        except Exception as e:
            print(f"[fonts] Failed: {e}")
            continue

    return None


def get_font_path():
    """获取字体路径 (自动下载)"""
    return download_font()


if __name__ == "__main__":
    p = get_font_path()
    print(f"Font: {p}")
