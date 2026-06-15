"""
选股核心 - 严格按 8 步筛选 (纯 Python 版,无 pandas 依赖)
每天 14:30 跑一次,产出不超过 10 只的清单
"""
from typing import List, Dict, Any, Iterable
from data_source import (
    get_realtime_quotes,
    get_kline,
    get_minute_trend,
    get_company_info,
    get_news,
)


# ============== 8 步筛选逻辑 (操作字典列表) ==============

def _rows(items: Iterable[Dict]) -> List[Dict]:
    return list(items) if items else []


def step1_change_pct(rows: List[Dict]) -> List[Dict]:
    """第一步: 涨跌幅 3% ~ 5%"""
    if not rows:
        return []
    return [r for r in rows if 0.03 <= r.get("change_pct", 0) <= 0.05]


def step2_volume_ratio(rows: List[Dict]) -> List[Dict]:
    """第二步: 量比 > 1"""
    if not rows:
        return []
    return [r for r in rows if r.get("volume_ratio", 0) > 1]


def step3_turnover_rate(rows: List[Dict]) -> List[Dict]:
    """第三步: 换手率 > 5%"""
    if not rows:
        return []
    return [r for r in rows if r.get("turnover_rate", 0) > 0.05]


def step4_circ_market_cap(rows: List[Dict]) -> List[Dict]:
    """第四步: 流通市值 50-500 亿 (东财返回万元,1亿=10000万)"""
    if not rows:
        return []
    return [r for r in rows if 50_0000 <= r.get("circ_market_cap", 0) <= 500_0000]


def step5_volume_growing(rows: List[Dict]) -> List[Dict]:
    """
    第五步: 成交量持续放大
    近3日成交量: 今日 > 昨日 > 前日
    """
    if not rows:
        return []
    keep = []
    for r in rows:
        klines = get_kline(r["code"], days=5)
        if len(klines) >= 3:
            v_today = klines[-1]["volume"]
            v_yest = klines[-2]["volume"]
            v_dby = klines[-3]["volume"]
            if v_today > v_yest > v_dby:
                keep.append(r["code"])
    return [r for r in rows if r["code"] in set(keep)]


def step6_kline_healthy(rows: List[Dict]) -> List[Dict]:
    """
    第六步: K线形态健康 - 在重要均线上方
    今日收盘 > MA5 > MA10, MA5 > MA10
    """
    if not rows:
        return []
    keep = []
    for r in rows:
        klines = get_kline(r["code"], days=30)
        if len(klines) < 20:
            continue
        closes = [k["close"] for k in klines]
        ma5 = sum(closes[-5:]) / 5
        ma10 = sum(closes[-10:]) / 10
        today = closes[-1]
        if today > ma5 and ma5 > ma10:
            keep.append(r["code"])
    return [r for r in rows if r["code"] in set(keep)]


def step7_intraday_strong(rows: List[Dict]) -> List[Dict]:
    """
    第七步: 分时图强势 - 当前价站在分时均线上方
    """
    if not rows:
        return []
    keep = []
    for r in rows:
        trends = get_minute_trend(r["code"])
        if not trends:
            continue
        last_n = trends[-5:] if len(trends) >= 5 else trends
        strong_count = sum(1 for t in last_n if t["price"] > t["avg_price"])
        if strong_count / len(last_n) >= 0.6:
            keep.append(r["code"])
    return [r for r in rows if r["code"] in set(keep)]


def step8_break_high(rows: List[Dict]) -> List[Dict]:
    """
    第八步: 2:30 左右创新高 / 接近高点
    离今日最高价 < 3% (含 0)
    """
    if not rows:
        return []
    result = []
    for r in rows:
        high = r.get("high", 0)
        price = r.get("price", 0)
        if high <= 0:
            continue
        score = (high - price) / high
        if 0 <= score < 0.03:
            r["break_score"] = score
            result.append(r)
    return result


def calculate_price_range(code: str, current_price: float) -> Dict[str, float]:
    """
    计算推荐买入/卖出价格区间
    买入区间: 当前价 -1.5% ~ +0.5% (回踩企稳位)
    止盈: +3% / +6%
    止损: -3%
    """
    if current_price <= 0:
        current_price = 0.01
    return {
        "buy_low": round(current_price * 0.985, 2),
        "buy_high": round(current_price * 1.005, 2),
        "sell_t1": round(current_price * 1.03, 2),
        "sell_t2": round(current_price * 1.06, 2),
        "stop_loss": round(current_price * 0.97, 2),
    }


def screen_stocks(limit: int = 10) -> List[Dict[str, Any]]:
    """主入口: 跑全部 8 步筛选,返回清单"""
    print("📊 开始执行 8 步筛选...")
    rows = get_realtime_quotes()
    print(f"  全市场: {len(rows)} 只")
    if not rows:
        return []

    rows = step1_change_pct(rows)
    print(f"  Step1 涨幅 3-5%: {len(rows)} 只")
    if not rows: return []

    rows = step2_volume_ratio(rows)
    print(f"  Step2 量比>1: {len(rows)} 只")
    if not rows: return []

    rows = step3_turnover_rate(rows)
    print(f"  Step3 换手>5%: {len(rows)} 只")
    if not rows: return []

    rows = step4_circ_market_cap(rows)
    print(f"  Step4 流通市值 50-500亿: {len(rows)} 只")
    if not rows: return []

    # Step 5-7 比较慢(要拉K线和分时),只对前 30 只继续
    if len(rows) > 30:
        rows = rows[:30]

    rows = step5_volume_growing(rows)
    print(f"  Step5 成交持续放大: {len(rows)} 只")
    if not rows: return []

    rows = step6_kline_healthy(rows)
    print(f"  Step6 K线健康: {len(rows)} 只")
    if not rows: return []

    rows = step7_intraday_strong(rows)
    print(f"  Step7 分时强势: {len(rows)} 只")
    if not rows: return []

    rows = step8_break_high(rows)
    print(f"  Step8 创新高: {len(rows)} 只")
    if not rows: return []

    # 按量比+换手 排序,取前 limit 只
    rows = sorted(rows, key=lambda r: (r.get("volume_ratio", 0), r.get("turnover_rate", 0)), reverse=True)
    rows = rows[:limit]

    result = []
    for r in rows:
        pr = calculate_price_range(r["code"], r["price"])
        result.append({
            "code": r["code"],
            "name": r["name"],
            "price": r["price"],
            "change_pct": round(r["change_pct"] * 100, 2),
            "volume_ratio": round(r["volume_ratio"], 2),
            "turnover_rate": round(r["turnover_rate"] * 100, 2),
            "circ_market_cap": round(r["circ_market_cap"] / 10000, 2),
            "buy_low": pr["buy_low"],
            "buy_high": pr["buy_high"],
            "sell_t1": pr["sell_t1"],
            "sell_t2": pr["sell_t2"],
            "stop_loss": pr["stop_loss"],
        })
    return result


def get_stock_full_detail(code: str) -> Dict[str, Any]:
    """获取股票详情页所需全部数据"""
    company = get_company_info(code)
    klines = get_kline(code, days=60)
    trends = get_minute_trend(code)
    news = get_news(code, limit=10)
    finance = {
        "pe_ttm": company.get("pe", 0),
        "pb": 0,
        "roe": 0,
        "revenue_yoy": 0,
        "profit_yoy": 0,
        "gross_margin": 0,
    }
    return {
        "company": company,
        "klines": klines,
        "trends": trends,
        "news": news,
        "finance": finance,
    }
