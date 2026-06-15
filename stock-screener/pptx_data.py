"""
PPT 数据增强层
- 5 年财务数据
- 分红历史
- K 线 SVG 生成 (替代 matplotlib, 避免依赖)
- 概念板块
"""
import httpx
import time
import os
from typing import List, Dict, Any
import sqlite3

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "backtest", "data.db")
CACHE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "backtest", "cache")
os.makedirs(CACHE_DIR, exist_ok=True)


def _headers():
    return {
        "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15",
        "Referer": "https://data.eastmoney.com/",
    }


def get_finance_5y(code: str) -> Dict[str, Any]:
    """
    5 年财务数据 (营收/净利润/ROE/资产负债率)
    来源: 东方财富 datacenter
    """
    secid = f"1.{code}" if code.startswith("6") or code.startswith("9") else f"0.{code}"

    # 东方财富主要财务指标接口
    url = "https://datacenter.eastmoney.com/securities/api/data/v1/get"
    result = {
        "revenue": [],      # 营收 (亿元)
        "net_profit": [],   # 净利润 (亿元)
        "roe": [],          # ROE %
        "debt_ratio": [],   # 资产负债率 %
        "years": [],
    }

    # 简化: 拉一次拿所有主要指标
    try:
        params = {
            "reportName": "RPT_F10_FINANCE_MAINFINADATA",
            "columns": "ALL",
            "filter": f'(SECUCODE="{code}")',
            "pageNumber": "1",
            "pageSize": "20",
        }
        r = httpx.get(url, params=params, headers=_headers(), timeout=15)
        if r.status_code == 200:
            data = r.json()
            rows = data.get("result", {}).get("data", [])
            # 取最近 5 年
            for row in rows[:5]:
                result["years"].append(row.get("REPORT_DATE", "")[:4] if row.get("REPORT_DATE") else "")
                # 字段名根据实际返回
                rev = row.get("TOTAL_OPERATE_INCOME") or row.get("OPERATE_INCOME") or 0
                result["revenue"].append(round(rev / 1e8, 2))  # 转亿
                np_val = row.get("NETPROFIT") or row.get("PARENT_NETPROFIT") or 0
                result["net_profit"].append(round(np_val / 1e8, 2))
                result["roe"].append(round(row.get("ROE_YOY") or row.get("ROE") or 0, 2))
                result["debt_ratio"].append(round(row.get("DEBT_ASSET_RATIO") or 0, 2))
    except Exception as e:
        print(f"  财务 {code} 失败: {e}")

    return result


def get_dividend_history(code: str) -> List[Dict[str, Any]]:
    """分红历史"""
    url = "https://datacenter.eastmoney.com/securities/api/data/v1/get"
    try:
        params = {
            "reportName": "RPT_F10_DIVIDENT",
            "columns": "ALL",
            "filter": f'(SECUCODE="{code}")',
            "pageNumber": "1",
            "pageSize": "10",
        }
        r = httpx.get(url, params=params, headers=_headers(), timeout=15)
        if r.status_code == 200:
            data = r.json()
            rows = data.get("result", {}).get("data", [])
            result = []
            for row in rows:
                result.append({
                    "year": row.get("REPORT_DATE", "")[:4] if row.get("REPORT_DATE") else "",
                    "plan": row.get("DIVIDENT_PLAN", ""),  # 分红方案
                    "amount": row.get("DIVIDENT_RATIO") or 0,  # 分红率
                })
            return result
    except Exception as e:
        print(f"  分红 {code} 失败: {e}")
    return []


def get_concept_boards(code: str) -> List[str]:
    """所属概念板块"""
    secid = f"1.{code}" if code.startswith("6") or code.startswith("9") else f"0.{code}"
    url = "https://push2.eastmoney.com/api/qt/stock/get"
    try:
        params = {
            "secid": secid,
            "fields": "f12,f14,f100",
        }
        r = httpx.get(url, params=params, headers=_headers(), timeout=10)
        if r.status_code == 200:
            data = r.json().get("data", {})
            concepts = data.get("f100", "")
            if concepts:
                return [c.strip() for c in concepts.split(",") if c.strip()]
    except Exception as e:
        print(f"  板块 {code} 失败: {e}")
    return []


def get_kline_from_db(code: str, days: int = 60) -> List[Dict]:
    """从已缓存的数据库读 K 线 (避免重新拉)"""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        SELECT date, open, close, high, low, volume
        FROM daily_kline WHERE code = ?
        ORDER BY date DESC LIMIT ?
    """, (code, days))
    rows = c.fetchall()
    conn.close()
    return [
        {"date": r[0], "open": r[1], "close": r[2], "high": r[3], "low": r[4], "volume": r[5]}
        for r in reversed(rows)
    ]


def render_kline_svg(klines: List[Dict], width: int = 600, height: int = 250) -> str:
    """
    渲染 K 线图成 SVG 字符串
    红涨绿跌 (中国习惯)
    """
    if not klines:
        return "<svg></svg>"

    closes = [k["close"] for k in klines]
    highs = [k["high"] for k in klines]
    lows = [k["low"] for k in klines]

    min_p = min(lows)
    max_p = max(highs)
    range_p = max_p - min_p or 1

    candle_w = width / len(klines) * 0.7
    gap = width / len(klines) * 0.3

    svg_parts = [
        f'<svg width="{width}" height="{height}" xmlns="http://www.w3.org/2000/svg" style="background:#fff;">',
        f'<rect width="{width}" height="{height}" fill="#fafafa"/>',
    ]

    for i, k in enumerate(klines):
        x = i * (candle_w + gap) + gap / 2
        is_up = k["close"] >= k["open"]
        color = "#e74c3c" if is_up else "#27ae60"  # 中国习惯: 红涨绿跌

        # 影线
        high_y = height - 20 - (k["high"] - min_p) / range_p * (height - 30)
        low_y = height - 20 - (k["low"] - min_p) / range_p * (height - 30)
        open_y = height - 20 - (k["open"] - min_p) / range_p * (height - 30)
        close_y = height - 20 - (k["close"] - min_p) / range_p * (height - 30)

        body_top = min(open_y, close_y)
        body_bottom = max(open_y, close_y)
        body_h = max(body_bottom - body_top, 1)

        svg_parts.append(
            f'<line x1="{x + candle_w/2}" y1="{high_y}" x2="{x + candle_w/2}" y2="{low_y}" stroke="{color}" stroke-width="1"/>'
        )
        svg_parts.append(
            f'<rect x="{x}" y="{body_top}" width="{candle_w}" height="{body_h}" fill="{color}"/>'
        )

    # 标题
    if klines:
        svg_parts.append(
            f'<text x="10" y="18" font-size="12" fill="#333">近 {len(klines)} 日 K线 (红涨绿跌)</text>'
        )

    svg_parts.append('</svg>')
    return "".join(svg_parts)


if __name__ == "__main__":
    # 测一下
    print("测财务 (000001 平安银行)...")
    f = get_finance_5y("000001")
    print(f"  年: {f['years']}")
    print(f"  营收: {f['revenue']}")
    print(f"  净利润: {f['net_profit']}")

    print("\n测分红...")
    d = get_dividend_history("000001")
    print(f"  记录数: {len(d)}")
    if d:
        print(f"  最新: {d[0]}")

    print("\n测板块...")
    b = get_concept_boards("000001")
    print(f"  板块: {b}")

    print("\n测 SVG...")
    klines = get_kline_from_db("000001", 30)
    svg = render_kline_svg(klines)
    print(f"  SVG 长度: {len(svg)} 字符")
