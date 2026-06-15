"""
回测引擎
- 简化版 6 步策略 (跳过盘中维度的 2 步)
- 每日 14:30 模拟筛选, 次日开盘买入, 再次日开盘卖出
- 输出: 总收益, 胜率, 月度表现, 最大回撤, 交易明细
"""
import os
import json
import time
from typing import List, Dict, Any
from datetime import datetime, timedelta
from collections import defaultdict
import sqlite3

from data_loader import get_stock_list, get_kline_cached, init_db, DB_PATH


# ============== 简化版 6 步 (无 pandas) ==============

def step1_change_pct(rows: List[Dict]) -> List[Dict]:
    """1. 涨跌幅 3-5%"""
    return [r for r in rows if 0.03 <= r.get("change_pct", 0) <= 0.05]


def step2_volume_ratio(rows: List[Dict], all_data: Dict[str, List[Dict]], date: str) -> List[Dict]:
    """2. 量比 > 1 (用今日量 / 5日均量 近似)"""
    keep = []
    for r in rows:
        klines = all_data.get(r["code"], [])
        if len(klines) < 6:
            continue
        idx = next((i for i, k in enumerate(klines) if k["date"] == date), -1)
        if idx < 5:
            continue
        today_vol = klines[idx]["volume"]
        avg_5d = sum(klines[idx-5:idx]["volume"] if False else [k["volume"] for k in klines[idx-5:idx]]) / 5
        if avg_5d > 0 and today_vol / avg_5d > 1:
            r["volume_ratio"] = today_vol / avg_5d
            keep.append(r)
    return keep


def step3_turnover_rate(rows: List[Dict]) -> List[Dict]:
    """3. 换手率 > 5%"""
    return [r for r in rows if r.get("turnover_rate", 0) > 0.05]


def step4_circ_market_cap(rows: List[Dict]) -> List[Dict]:
    """4. 流通市值 50-500 亿 (如果没数据则跳过)"""
    # 白名单数据可能没市值, 不过滤
    has_cap = any(r.get("circ_market_cap", 0) > 0 for r in rows)
    if not has_cap:
        return rows
    return [r for r in rows if 50_0000 <= r.get("circ_market_cap", 0) <= 500_0000]


def step5_volume_growing(rows: List[Dict], all_data: Dict[str, List[Dict]], date: str) -> List[Dict]:
    """5. 成交量持续放大 (今日 > 昨日 > 前日)"""
    keep = []
    for r in rows:
        klines = all_data.get(r["code"], [])
        idx = next((i for i, k in enumerate(klines) if k["date"] == date), -1)
        if idx < 3:
            continue
        v_today = klines[idx]["volume"]
        v_yest = klines[idx-1]["volume"]
        v_dby = klines[idx-2]["volume"]
        if v_today > v_yest > v_dby:
            keep.append(r)
    return keep


def step6_kline_healthy(rows: List[Dict], all_data: Dict[str, List[Dict]], date: str) -> List[Dict]:
    """6. K线健康: 今日收盘 > MA5 > MA10"""
    keep = []
    for r in rows:
        klines = all_data.get(r["code"], [])
        idx = next((i for i, k in enumerate(klines) if k["date"] == date), -1)
        if idx < 10:
            continue
        closes = [k["close"] for k in klines[idx-9:idx+1]]
        ma5 = sum(closes[-5:]) / 5
        ma10 = sum(closes) / 10
        if closes[-1] > ma5 and ma5 > ma10:
            keep.append(r)
    return keep


# ============== 主回测引擎 ==============

def run_backtest(
    start_date: str = "2025-06-01",
    end_date: str = "2026-06-01",
    initial_capital: float = 100000.0,
    position_size: float = 0.1,  # 每只票用 10% 资金
    max_positions: int = 5,       # 最多同时持 5 只
    progress_callback=None,
) -> Dict[str, Any]:
    """
    主回测入口
    返回: 报告 dict
    """
    print(f"📊 回测区间: {start_date} ~ {end_date}")
    stocks_meta = get_stock_list()
    print(f"  全市场: {len(stocks_meta)} 只")

    # 预加载所有股票历史数据(走缓存, 只拉缺失的)
    print("📥 预加载历史数据...")
    all_data: Dict[str, List[Dict]] = {}
    code_to_name = {s["code"]: s["name"] for s in stocks_meta}
    code_to_cap = {s["code"]: s["circ_market_cap"] for s in stocks_meta}
    total = len(stocks_meta)
    for i, s in enumerate(stocks_meta):
        if progress_callback and i % 100 == 0:
            progress_callback(i, total, f"拉取 {s['code']} {s['name']}")
        kl = get_kline_cached(s["code"], start_date, end_date)
        if kl:
            all_data[s["code"]] = kl
    print(f"  ✅ 拿到 {len(all_data)} 只票的数据")

    # 拿到所有交易日
    all_dates = set()
    for klines in all_data.values():
        for k in klines:
            all_dates.add(k["date"])
    trade_dates = sorted([d for d in all_dates if start_date <= d <= end_date])
    print(f"  交易日数: {len(trade_dates)}")

    # 按日期索引 K 线 (加速查询)
    kline_index: Dict[str, Dict[str, Dict]] = {}
    for code, klines in all_data.items():
        kline_index[code] = {k["date"]: k for k in klines}

    # ========== 模拟交易 ==========
    capital = initial_capital
    positions: List[Dict] = []  # 当前持仓 [{code, name, buy_price, shares, buy_date}]
    trades: List[Dict] = []     # 已完成交易
    daily_pnl: List[Dict] = []  # 每日账户价值

    for date_idx, date in enumerate(trade_dates):
        if progress_callback and date_idx % 10 == 0:
            progress_callback(date_idx, len(trade_dates), f"回测 {date}")

        # 1. 先处理卖出: 持仓的票, T+1 开盘卖出 (用次日开盘价)
        if date_idx > 0:
            new_positions = []
            for p in positions:
                # 找下一日开盘价
                next_idx = date_idx + 1
                if next_idx < len(trade_dates):
                    next_date = trade_dates[next_idx]
                    next_k = kline_index.get(p["code"], {}).get(next_date)
                    if next_k:
                        sell_price = next_k["open"]
                        proceeds = sell_price * p["shares"]
                        pnl = proceeds - p["buy_price"] * p["shares"]
                        pnl_pct = pnl / (p["buy_price"] * p["shares"])
                        capital += proceeds
                        trades.append({
                            "buy_date": p["buy_date"],
                            "sell_date": next_date,
                            "code": p["code"],
                            "name": p["name"],
                            "buy_price": round(p["buy_price"], 2),
                            "sell_price": round(sell_price, 2),
                            "shares": p["shares"],
                            "pnl": round(pnl, 2),
                            "pnl_pct": round(pnl_pct * 100, 2),
                        })
                        # 不加回 new_positions, 已平仓
                        continue
                new_positions.append(p)  # 没找到下一天数据, 继续持有
            positions = new_positions

        # 2. 跑筛选: 找出今天符合 6 步的票
        # 准备今日所有票快照
        rows = []
        for code, daily_dict in kline_index.items():
            if date not in daily_dict:
                continue
            k = daily_dict[date]
            rows.append({
                "code": code,
                "name": code_to_name.get(code, ""),
                "circ_market_cap": code_to_cap.get(code, 0),
                "open": k["open"],
                "close": k["close"],
                "high": k["high"],
                "low": k["low"],
                "volume": k["volume"],
                "turnover_rate": k["turnover_rate"],
                "change_pct": k["change_pct"],
            })

        # 跑 6 步
        rows = step1_change_pct(rows)
        rows = step2_volume_ratio(rows, all_data, date)
        rows = step3_turnover_rate(rows)
        rows = step4_circ_market_cap(rows)
        rows = step5_volume_growing(rows, all_data, date)
        rows = step6_kline_healthy(rows, all_data, date)

        # 按涨幅排序
        rows = sorted(rows, key=lambda r: r.get("change_pct", 0), reverse=True)

        # 3. 模拟买入: 取前 N 只, 用次日开盘价买入
        if date_idx < len(trade_dates) - 1 and len(positions) < max_positions:
            slots = max_positions - len(positions)
            for r in rows[:slots]:
                if date_idx + 1 >= len(trade_dates):
                    break
                next_date = trade_dates[date_idx + 1]
                next_k = kline_index.get(r["code"], {}).get(next_date)
                if not next_k:
                    continue
                buy_price = next_k["open"]
                position_value = capital * position_size
                shares = int(position_value / buy_price / 100) * 100  # A 股 100 股一手
                if shares < 100:
                    continue
                cost = buy_price * shares
                if cost > capital:
                    continue
                capital -= cost
                positions.append({
                    "code": r["code"],
                    "name": r["name"],
                    "buy_price": buy_price,
                    "shares": shares,
                    "buy_date": next_date,
                })

        # 4. 记录当日账户价值
        holding_value = sum(
            kline_index.get(p["code"], {}).get(date, {}).get("close", p["buy_price"]) * p["shares"]
            for p in positions
        )
        daily_pnl.append({
            "date": date,
            "total_value": round(capital + holding_value, 2),
            "cash": round(capital, 2),
            "holding_value": round(holding_value, 2),
        })

    # ========== 收尾: 平掉所有持仓 ==========
    if positions and trade_dates:
        last_date = trade_dates[-1]
        for p in positions:
            last_k = kline_index.get(p["code"], {}).get(last_date)
            if last_k:
                sell_price = last_k["close"]
                proceeds = sell_price * p["shares"]
                pnl = proceeds - p["buy_price"] * p["shares"]
                pnl_pct = pnl / (p["buy_price"] * p["shares"])
                capital += proceeds
                trades.append({
                    "buy_date": p["buy_date"],
                    "sell_date": last_date + "(末日平仓)",
                    "code": p["code"],
                    "name": p["name"],
                    "buy_price": round(p["buy_price"], 2),
                    "sell_price": round(sell_price, 2),
                    "shares": p["shares"],
                    "pnl": round(pnl, 2),
                    "pnl_pct": round(pnl_pct * 100, 2),
                })

    # ========== 统计指标 ==========
    return _summarize(trades, daily_pnl, initial_capital, start_date, end_date)


def _summarize(trades: List[Dict], daily_pnl: List[Dict],
               initial_capital: float, start_date: str, end_date: str) -> Dict:
    """汇总报告"""
    if not trades:
        return {"error": "无交易记录", "start": start_date, "end": end_date}

    total_trades = len(trades)
    wins = [t for t in trades if t["pnl"] > 0]
    losses = [t for t in trades if t["pnl"] <= 0]
    win_rate = len(wins) / total_trades

    avg_win = sum(t["pnl_pct"] for t in wins) / len(wins) if wins else 0
    avg_loss = sum(t["pnl_pct"] for t in losses) / len(losses) if losses else 0
    profit_loss_ratio = abs(avg_win / avg_loss) if avg_loss != 0 else 0

    # 最终账户价值
    final_value = daily_pnl[-1]["total_value"] if daily_pnl else initial_capital
    total_return = (final_value - initial_capital) / initial_capital

    # 实际天数 → 年化
    days = (datetime.strptime(end_date, "%Y-%m-%d") - datetime.strptime(start_date, "%Y-%m-%d")).days
    annual_return = ((final_value / initial_capital) ** (365 / days) - 1) if days > 0 else 0

    # 最大回撤
    peak = daily_pnl[0]["total_value"] if daily_pnl else initial_capital
    max_drawdown = 0
    for d in daily_pnl:
        if d["total_value"] > peak:
            peak = d["total_value"]
        dd = (peak - d["total_value"]) / peak
        if dd > max_drawdown:
            max_drawdown = dd

    # 月度表现
    monthly: Dict[str, float] = defaultdict(float)
    monthly_trades: Dict[str, int] = defaultdict(int)
    for t in trades:
        month = t["sell_date"][:7]
        monthly[month] += t["pnl"]
        monthly_trades[month] += 1

    monthly_data = []
    for month in sorted(monthly.keys()):
        monthly_data.append({
            "month": month,
            "pnl": round(monthly[month], 2),
            "trades": monthly_trades[month],
        })

    # 单笔最大盈利/亏损
    max_win = max(t["pnl_pct"] for t in trades) if trades else 0
    max_loss = min(t["pnl_pct"] for t in trades) if trades else 0

    # 同期沪深300 (粗略: 用 4% 年化作为基准, 不准确但够对比)
    benchmark_annual = 0.04

    return {
        "ok": True,
        "start": start_date,
        "end": end_date,
        "initial_capital": initial_capital,
        "final_value": round(final_value, 2),
        "total_return": round(total_return * 100, 2),
        "annual_return": round(annual_return * 100, 2),
        "total_trades": total_trades,
        "win_count": len(wins),
        "loss_count": len(losses),
        "win_rate": round(win_rate * 100, 2),
        "avg_win_pct": round(avg_win, 2),
        "avg_loss_pct": round(avg_loss, 2),
        "profit_loss_ratio": round(profit_loss_ratio, 2),
        "max_single_win_pct": round(max_win, 2),
        "max_single_loss_pct": round(max_loss, 2),
        "max_drawdown": round(max_drawdown * 100, 2),
        "monthly": monthly_data,
        "trades": trades[-50:],  # 最近 50 笔
        "all_trades_count": total_trades,
        "daily_pnl": daily_pnl,
        "benchmark_annual_pct": round(benchmark_annual * 100, 2),
    }


if __name__ == "__main__":
    r = run_backtest()
    print(f"\n========== 报告 ==========")
    print(f"总收益:    {r['total_return']}%")
    print(f"年化:      {r['annual_return']}%")
    print(f"胜率:      {r['win_rate']}%")
    print(f"交易次数:  {r['total_trades']}")
    print(f"最大回撤:  {r['max_drawdown']}%")
