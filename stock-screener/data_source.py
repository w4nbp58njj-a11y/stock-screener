"""
数据源 - 从东方财富免费接口拉取 A 股实时行情
不依赖 AkShare，体积更小、更稳定
"""
import httpx
from typing import List, Dict, Any
import time


# 东方财富实时行情 API（A股全市场）
EAST_MONEY_QUOTE_URL = "https://push2.eastmoney.com/api/qt/clist/get"
# 个股详情
EAST_MONEY_STOCK_DETAIL_URL = "https://push2.eastmoney.com/api/qt/stock/get"
# K线数据
EAST_MONEY_KLINE_URL = "https://push2.eastmoney.com/api/qt/stock/kline/get"
# 公司基本信息
EAST_MONEY_COMPANY_INFO_URL = "https://push2.eastmoney.com/api/qt/stock/get"
# 分时图
EAST_MONEY_TRENDS_URL = "https://push2.eastmoney.com/api/qt/stock/trends2/get"
# 财务数据
EAST_MONEY_FINANCE_URL = "https://datacenter.eastmoney.com/securities/api/data/v1/get"
# 资讯
EAST_MONEY_NEWS_URL = "https://np-listapi.eastmoney.com/comm/web/getListInfo"


def _headers():
    return {
        "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1",
        "Referer": "https://quote.eastmoney.com/",
    }


def get_realtime_quotes() -> List[Dict[str, Any]]:
    """
    获取 A 股全市场实时行情
    返回 DataFrame,列: 代码,名称,最新价,涨跌幅,成交量,换手率,量比,流通市值
    """
    # 东财全市场快照 - 分页拉取
    all_stocks = []
    page_size = 100
    for page in range(1, 60):  # 最多拉60页，覆盖A+B股
        params = {
            "pn": page,
            "pz": page_size,
            "po": 1,
            "np": 1,
            "fltt": 2,
            "invt": 2,
            "fid": "f3",
            "fs": "m:0+t:6,m:0+t:80,m:1+t:2,m:1+t:23",  # A股沪深京
            "fields": "f12,f14,f2,f3,f5,f6,f8,f9,f10,f15,f20",
            "_": int(time.time() * 1000),
        }
        try:
            r = httpx.get(EAST_MONEY_QUOTE_URL, params=params, headers=_headers(), timeout=15)
            data = r.json()
            diff = data.get("data", {}).get("diff", [])
            if not diff:
                break
            for item in diff:
                # 字段: f12=代码 f14=名称 f2=最新价 f3=涨跌幅 f5=成交量(手) f6=成交额
                # f8=换手率 f9=动态市盈率 f10=量比 f15=最高 f20=流通市值
                all_stocks.append({
                    "code": item.get("f12", ""),
                    "name": item.get("f14", ""),
                    "price": item.get("f2", 0),
                    "change_pct": item.get("f3", 0) / 100 if item.get("f3") else 0,  # 转为小数
                    "volume": item.get("f5", 0),  # 手
                    "turnover_rate": item.get("f8", 0) / 100 if item.get("f8") else 0,
                    "volume_ratio": item.get("f10", 0) / 100 if item.get("f10") else 0,
                    "circ_market_cap": item.get("f20", 0),  # 万元
                    "high": item.get("f15", 0),
                })
            if len(diff) < page_size:
                break
        except Exception as e:
            print(f"拉取第 {page} 页失败: {e}")
            break
    return all_stocks


def get_stock_detail(code: str) -> Dict[str, Any]:
    """获取单只股票实时详情"""
    # 东财代码前缀: 沪市 1., 深市 0.
    secid = f"1.{code}" if code.startswith("6") else f"0.{code}"
    params = {
        "secid": secid,
        "fields": "f43,f44,f45,f46,f47,f48,f50,f51,f52,f57,f58,f60,f116,f117,f161,f162,f167,f168,f169,f170,f171,f173,f191,f192",
        "_": int(time.time() * 1000),
    }
    try:
        r = httpx.get(EAST_MONEY_STOCK_DETAIL_URL, params=params, headers=_headers(), timeout=10)
        data = r.json().get("data", {})
        return {
            "code": code,
            "name": data.get("f58", ""),
            "price": data.get("f43", 0) / 100,  # 最新价*100
            "high": data.get("f44", 0) / 100,
            "low": data.get("f45", 0) / 100,
            "open": data.get("f46", 0) / 100,
            "volume": data.get("f47", 0),
            "turnover": data.get("f48", 0),
            "change_pct": data.get("f170", 0) / 100 if data.get("f170") else 0,
            "change_amt": data.get("f169", 0) / 100,
            "pe": data.get("f161", 0) / 100,
            "pb": data.get("f167", 0) / 100,
            "total_market_cap": data.get("f116", 0),
            "circ_market_cap": data.get("f117", 0),
        }
    except Exception as e:
        print(f"获取 {code} 详情失败: {e}")
        return {"code": code}


def get_kline(code: str, days: int = 60) -> List[Dict]:
    """获取K线数据"""
    secid = f"1.{code}" if code.startswith("6") else f"0.{code}"
    params = {
        "secid": secid,
        "fields1": "f1,f2,f3,f4,f5,f6",
        "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61",
        "klt": 101,  # 日K
        "fqt": 1,  # 前复权
        "end": "20500101",
        "lmt": days,
    }
    try:
        r = httpx.get(EAST_MONEY_KLINE_URL, params=params, headers=_headers(), timeout=10)
        data = r.json()
        klines = data.get("data", {}).get("klines", [])
        result = []
        for line in klines:
            parts = line.split(",")
            result.append({
                "date": parts[0],
                "open": float(parts[1]),
                "close": float(parts[2]),
                "high": float(parts[3]),
                "low": float(parts[4]),
                "volume": int(parts[5]),
                "turnover": float(parts[6]),
                "amplitude": float(parts[7]),
                "change_pct": float(parts[8]) / 100,
                "turnover_rate": float(parts[10]) if len(parts) > 10 else 0,
            })
        return result
    except Exception as e:
        print(f"获取 {code} K线失败: {e}")
        return []


def get_minute_trend(code: str) -> List[Dict]:
    """获取分时图数据"""
    secid = f"1.{code}" if code.startswith("6") else f"0.{code}"
    params = {
        "secid": secid,
        "fields1": "f1,f2,f3,f4,f5,f6,f7,f8,f9,f10,f11,f12,f13",
        "fields2": "f51,f52,f53,f54,f55,f56,f57,f58",
        "iscr": 0,
    }
    try:
        r = httpx.get(EAST_MONEY_TRENDS_URL, params=params, headers=_headers(), timeout=10)
        data = r.json()
        trends = data.get("data", {}).get("trends", [])
        result = []
        for line in trends:
            parts = line.split(",")
            if len(parts) >= 8:
                result.append({
                    "time": parts[0],
                    "price": float(parts[1]),
                    "avg_price": float(parts[2]),
                    "volume": int(parts[3]),
                    "turnover": float(parts[4]),
                })
        return result
    except Exception as e:
        print(f"获取 {code} 分时失败: {e}")
        return []


def get_company_info(code: str) -> Dict[str, Any]:
    """获取公司基本信息(行业、地区、主营等)"""
    secid = f"1.{code}" if code.startswith("6") else f"0.{code}"
    params = {
        "secid": secid,
        "fields": "f57,f58,f60,f55,f56,f78,f84,f85,f86,f161,f167,f168,f169,f170,f171,f191,f192,f173",
    }
    try:
        r = httpx.get(EAST_MONEY_STOCK_DETAIL_URL, params=params, headers=_headers(), timeout=10)
        d = r.json().get("data", {})
        return {
            "code": d.get("f57", code),
            "name": d.get("f58", ""),
            "industry": d.get("f55", "-"),
            "area": d.get("f56", "-"),
            "list_date": d.get("f84", "-"),
            "total_shares": d.get("f85", 0),  # 万股
            "circ_shares": d.get("f86", 0),  # 万股
            "main_business": d.get("f78", "-"),
            "pe": d.get("f161", 0) / 100 if d.get("f161") else 0,
        }
    except Exception as e:
        print(f"获取 {code} 公司信息失败: {e}")
        return {"code": code}


def get_finance_data(code: str) -> Dict[str, Any]:
    """获取主要财务数据"""
    # 东财财务数据 - 简化版
    secid = f"1.{code}" if code.startswith("6") else f"0.{code}"
    # 用主指标接口
    finance_api = "https://push2.eastmoney.com/api/qt/stock/get"
    params = {
        "secid": secid,
        "fields": "f57,f58,f162,f167,f168,f169,f170,f171,f191,f192,f173,f57,f58",
    }
    # 这里简化,实际上需要从财务接口单独拉
    # 暂时返回基础值,后续可扩展
    return {
        "code": code,
        "pe_ttm": 0,  # 滚动市盈率
        "pb": 0,
        "roe": 0,
        "revenue_growth": 0,
        "profit_growth": 0,
    }


def get_news(code: str, limit: int = 10) -> List[Dict]:
    """获取股票相关新闻"""
    # 东财个股新闻
    api = "https://np-listapi.eastmoney.com/comm/web/getListInfo"
    params = {
        "client": "web",
        "biz": "web_news_col",
        "column": 1357,
        "order": 1,
        "needInteractData": 0,
        "page_index": 1,
        "page_size": limit,
        "types": "1,20",
        "flag": 0,
        "code": code,
    }
    try:
        r = httpx.get(api, params=params, headers=_headers(), timeout=10)
        data = r.json()
        items = data.get("data", {}).get("list", [])
        news = []
        for item in items:
            news.append({
                "title": item.get("Art_Title", ""),
                "url": item.get("Art_Url", ""),
                "time": item.get("Art_ShowTime", ""),
                "source": item.get("Art_SourceName", ""),
            })
        return news
    except Exception as e:
        print(f"获取 {code} 新闻失败: {e}")
        return []


if __name__ == "__main__":
    # 简单测试
    print("测试拉取全市场行情...")
    df = get_realtime_quotes()
    print(f"拉取到 {len(df)} 只股票")
    print(df.head())
    if len(df) > 0:
        sample_code = df.iloc[0]["code"]
        print(f"\n测试 {sample_code} 详情:")
        print(get_stock_detail(sample_code))
        print(f"\nK线数量: {len(get_kline(sample_code))}")
        print(f"分时数据点: {len(get_minute_trend(sample_code))}")
