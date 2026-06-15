"""
回测数据加载器 (v3.3 干净版)
- 腾讯财经 K 线 (web.ifzq.gtimg.cn) - 主数据源
- 硬编码 100 只主流股票 (避开被拦的列表接口)
- 缓存到 SQLite
"""
import sqlite3
import os
import time
from typing import List, Dict, Any
import httpx


DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data.db")
BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _headers():
    return {
        "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15",
        "Referer": "https://gu.qq.com/",
    }


def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS stock_list (
            code TEXT PRIMARY KEY,
            name TEXT,
            circ_market_cap REAL
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS daily_kline (
            code TEXT,
            date TEXT,
            open REAL,
            close REAL,
            high REAL,
            low REAL,
            volume REAL,
            turnover REAL,
            turnover_rate REAL,
            amplitude REAL,
            change_pct REAL,
            PRIMARY KEY (code, date)
        )
    """)
    c.execute("CREATE INDEX IF NOT EXISTS idx_kline_date ON daily_kline(date)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_kline_code ON daily_kline(code)")
    conn.commit()
    conn.close()


# 100 只主流股票 (硬编码白名单)
# 涵盖沪深300/中证500 主要成分股
STOCK_WHITELIST = [
    ("600000", "浦发银行"), ("600036", "招商银行"), ("600519", "贵州茅台"),
    ("601318", "中国平安"), ("600276", "恒瑞医药"), ("600887", "伊利股份"),
    ("601398", "工商银行"), ("601939", "建设银行"), ("601288", "农业银行"),
    ("601988", "中国银行"), ("600030", "中信证券"), ("601166", "兴业银行"),
    ("600028", "中国石化"), ("601857", "中国石油"), ("600050", "中国联通"),
    ("601012", "隆基绿能"), ("600438", "通威股份"), ("601628", "中国人寿"),
    ("601888", "中国中免"), ("600900", "长江电力"), ("600690", "海尔智家"),
    ("600585", "海螺水泥"), ("600104", "上汽集团"), ("600196", "复星医药"),
    ("601633", "长城汽车"), ("600547", "山东黄金"), ("601088", "中国神华"),
    ("601138", "工业富联"), ("600031", "三一重工"),
    # 深市
    ("002594", "比亚迪"), ("300750", "宁德时代"), ("002475", "立讯精密"),
    ("300760", "迈瑞医疗"), ("002230", "科大讯飞"), ("300059", "东方财富"),
    ("002241", "歌尔股份"), ("300015", "爱尔眼科"), ("300124", "汇川技术"),
    ("300274", "阳光电源"), ("002714", "牧原股份"), ("300122", "智飞生物"),
    ("002460", "赣锋锂业"), ("300142", "沃森生物"), ("002371", "北方华创"),
    ("300347", "泰格医药"), ("002466", "天齐锂业"), ("300496", "中科创达"),
    ("300033", "同花顺"), ("300223", "北京君正"),
    ("000858", "五粮液"), ("000568", "泸州老窖"), ("000333", "美的集团"),
    ("000651", "格力电器"), ("000002", "万科A"), ("000001", "平安银行"),
    ("000063", "中兴通讯"), ("000725", "京东方A"), ("000100", "TCL科技"),
    ("000661", "长春高新"), ("000876", "新希望"), ("000538", "云南白药"),
    ("000895", "双汇发展"), ("000338", "潍柴动力"), ("000425", "徐工机械"),
    ("000776", "广发证券"), ("000166", "申万宏源"), ("000768", "中航西飞"),
    ("000625", "长安汽车"),
    ("601336", "新华保险"), ("601319", "中国人保"), ("601658", "邮储银行"),
    ("601128", "常熟银行"), ("601229", "上海银行"), ("601009", "南京银行"),
    ("601169", "北京银行"), ("601838", "成都银行"), ("601818", "光大银行"),
    ("002415", "海康威视"), ("002304", "洋河股份"), ("002142", "宁波银行"),
    ("002027", "分众传媒"), ("002812", "恩捷股份"), ("002311", "海大集团"),
    ("002648", "卫星化学"), ("002129", "TCL中环"), ("601100", "恒立液压"),
    ("600436", "片仔癀"),
    ("688981", "中芯国际"), ("688012", "中微公司"), ("688111", "金山办公"),
    ("688599", "天合光能"), ("688036", "传音控股"),
    ("601899", "紫金矿业"), ("601225", "陕西煤业"), ("601600", "中国铝业"),
    ("601898", "中煤能源"), ("601111", "中国国航"), ("600029", "南方航空"),
    ("600115", "东方航空"), ("601021", "春秋航空"),
]


def get_stock_list() -> List[Dict[str, Any]]:
    """用硬编码白名单 (100 只主流股)"""
    init_db()
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM stock_list")
    if c.fetchone()[0] > 0:
        c.execute("SELECT code, name, circ_market_cap FROM stock_list")
        rows = c.fetchall()
        conn.close()
        return [{"code": r[0], "name": r[1], "circ_market_cap": r[2]} for r in rows]

    print(f"📥 使用内置白名单: {len(STOCK_WHITELIST)} 只主流股")
    for code, name in STOCK_WHITELIST:
        c.execute("INSERT OR REPLACE INTO stock_list(code, name, circ_market_cap) VALUES (?, ?, ?)",
                  (code, name, 0))
    conn.commit()
    conn.close()
    return [{"code": c, "name": n, "circ_market_cap": 0} for c, n in STOCK_WHITELIST]


def get_kline_cached(code: str, start_date: str, end_date: str) -> List[Dict]:
    """用腾讯 K 线接口"""
    init_db()
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        SELECT date, open, close, high, low, volume, turnover, turnover_rate, amplitude, change_pct
        FROM daily_kline WHERE code = ? AND date >= ? AND date <= ?
        ORDER BY date
    """, (code, start_date, end_date))
    cached = c.fetchall()

    if len(cached) >= 200:
        conn.close()
        return [_row_to_dict(r) for r in cached]

    # 腾讯 K 线接口
    market = "sh" if code.startswith("6") or code.startswith("9") else "sz"
    url = "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get"
    params = {"param": f"{market}{code},day,,,500,qfq"}

    success = False
    for retry in range(3):
        try:
            r = httpx.get(url, params=params, headers=_headers(), timeout=20)
            if r.status_code == 200 and r.text:
                data = r.json()
                stock_data = data.get("data", {}).get(f"{market}{code}", {})
                klines_raw = stock_data.get("qfqday") or stock_data.get("day") or []
                new_rows = []
                for parts in klines_raw:
                    if len(parts) >= 6:
                        try:
                            new_rows.append((
                                code, parts[0],
                                float(parts[1]), float(parts[2]),
                                float(parts[3]), float(parts[4]),
                                float(parts[5]), 0, 0, 0, 0,
                            ))
                        except (ValueError, IndexError):
                            continue
                # 算 change_pct
                for i, row in enumerate(new_rows):
                    if i > 0:
                        prev_close = new_rows[i-1][3]
                        curr_close = row[3]
                        change_pct = (curr_close - prev_close) / prev_close if prev_close > 0 else 0
                    else:
                        change_pct = 0
                    new_rows[i] = (row[0], row[1], row[2], row[3], row[4], row[5],
                                   row[6], row[7], row[8], row[9], change_pct)
                if new_rows:
                    c.executemany("INSERT OR REPLACE INTO daily_kline VALUES (?,?,?,?,?,?,?,?,?,?,?)", new_rows)
                    conn.commit()
                success = True
                break
        except Exception as e:
            if retry < 2:
                time.sleep(0.5)
            else:
                print(f"  腾讯拉 {code} 3 次失败: {e}")

    c.execute("""
        SELECT date, open, close, high, low, volume, turnover, turnover_rate, amplitude, change_pct
        FROM daily_kline WHERE code = ? AND date >= ? AND date <= ?
        ORDER BY date
    """, (code, start_date, end_date))
    rows = c.fetchall()
    conn.close()
    return [_row_to_dict(r) for r in rows]


def _row_to_dict(r) -> Dict:
    return {
        "date": r[0], "open": r[1], "close": r[2], "high": r[3], "low": r[4],
        "volume": r[5], "turnover": r[6], "turnover_rate": r[7],
        "amplitude": r[8], "change_pct": r[9],
    }


if __name__ == "__main__":
    init_db()
    print("测腾讯 K 线 (贵州茅台 600519)...")
    klines = get_kline_cached("600519", "2025-01-01", "2026-06-07")
    print(f"  K线数: {len(klines)}")
    if klines:
        print(f"  最早: {klines[0]}")
        print(f"  最近: {klines[-1]}")
    else:
        print("  ⚠️ 没拿到数据")
