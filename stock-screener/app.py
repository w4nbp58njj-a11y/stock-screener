"""
FastAPI 后端
- GET  /             主页(清单)
- POST /api/screen   执行筛选
- GET  /stock/{code} 股票详情页
- GET  /api/stock/{code} 股票详情数据
- POST /api/push     推送到微信 (PushPlus)
- POST /api/send_pptx  生成 PPTX + 发送邮件
- GET  /backtest     回测报告页
- POST /api/backtest 执行回测
"""
import os
import json
import time
from datetime import datetime
from typing import Optional
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.requests import Request
import httpx

# 启动时下载中文字体
from fonts import get_font_path
_zh_font = get_font_path()
print(f"[startup] Chinese font: {_zh_font}")

from screener import screen_stocks, get_stock_full_detail, calculate_price_range
from data_source import get_stock_detail

app = FastAPI(title="尾盘选股 2:30")

# 回测结果缓存
BACKTEST_CACHE = {"result": None, "updated_at": 0}

# 模板
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
templates = Jinja2Templates(directory=os.path.join(BASE_DIR, "templates"))

# 内存缓存 (避免重复筛选)
SCREEN_CACHE = {
    "result": None,
    "updated_at": 0,
}
CACHE_TTL = 300  # 5分钟


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    """主页 - 选股清单"""
    return templates.TemplateResponse("index.html", {
        "request": request,
        "stocks": SCREEN_CACHE.get("result") or [],
        "updated_at": SCREEN_CACHE.get("updated_at", 0),
    })


@app.post("/api/screen")
async def api_screen(limit: int = 10, force: bool = False):
    """
    执行筛选
    - 默认带5分钟缓存
    - force=True 强制重新跑
    """
    now = time.time()
    if not force and SCREEN_CACHE["result"] and (now - SCREEN_CACHE["updated_at"]) < CACHE_TTL:
        return {
            "ok": True,
            "cached": True,
            "stocks": SCREEN_CACHE["result"],
            "updated_at": SCREEN_CACHE["updated_at"],
        }

    try:
        result = screen_stocks(limit=limit)
        SCREEN_CACHE["result"] = result
        SCREEN_CACHE["updated_at"] = now
        return {
            "ok": True,
            "cached": False,
            "stocks": result,
            "updated_at": now,
            "count": len(result),
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/stock/{code}")
async def api_stock_detail(code: str):
    """获取股票详情数据"""
    try:
        # 基础信息
        stock = get_stock_detail(code)
        # 价格区间
        if stock.get("price", 0) > 0:
            price_range = calculate_price_range(code, stock["price"])
        else:
            price_range = calculate_price_range(code, 10.0)
        # 详情 (K线/分时/资讯)
        full = get_stock_full_detail(code)
        return {
            "ok": True,
            "stock": stock,
            "price_range": price_range,
            **full,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/stock/{code}", response_class=HTMLResponse)
async def stock_page(request: Request, code: str):
    """股票详情页"""
    return templates.TemplateResponse("stock.html", {
        "request": request,
        "code": code,
    })


@app.post("/api/push")
async def api_push(token: Optional[str] = None, title: str = "尾盘选股清单"):
    """
    推送到微信 (PushPlus)
    用户在 PushPlus 公众号获取 token, 通过 query/header 传入
    """
    token = token or os.environ.get("PUSHPLUS_TOKEN", "")
    if not token:
        raise HTTPException(
            status_code=400,
            detail="未配置 PushPlus token, 请访问 pushplus.plus 关注公众号获取"
        )

    stocks = SCREEN_CACHE.get("result") or []
    if not stocks:
        # 没缓存就先跑一次
        stocks = screen_stocks(limit=10)
        SCREEN_CACHE["result"] = stocks
        SCREEN_CACHE["updated_at"] = time.time()

    # 拼装 Markdown 内容
    md_lines = [f"## 📈 {title}\n"]
    md_lines.append(f"更新时间: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
    md_lines.append("| 代码 | 名称 | 现价 | 涨幅 | 量比 | 换手率 | 买入区间 | 止盈 | 止损 |")
    md_lines.append("|------|------|------|------|------|--------|----------|------|------|")
    for s in stocks:
        md_lines.append(
            f"| {s['code']} | {s['name']} | {s['price']} | "
            f"{s['change_pct']}% | {s['volume_ratio']} | {s['turnover_rate']}% | "
            f"{s['buy_low']}-{s['buy_high']} | {s['sell_t1']}/{s['sell_t2']} | {s['stop_loss']} |"
        )

    content = "\n".join(md_lines)

    # 调 PushPlus 接口
    push_url = "https://www.pushplus.plus/send"
    payload = {
        "token": token,
        "title": title,
        "content": content,
        "template": "markdown",
    }
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.post(push_url, json=payload)
            result = r.json()
        return {"ok": True, "pushplus": result, "stock_count": len(stocks)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"推送失败: {e}")


@app.get("/health")
async def health():
    return {"ok": True, "ts": time.time()}


@app.post("/api/send_pptx")
async def api_send_pptx(
    token: Optional[str] = None,  # PushPlus token (微信推送通知用)
    title: str = "尾盘选股日报",
    receiver: str = "ryantang2031@qq.com",
    auth_code: str = "dzpgfekjfbscbjge",  # QQ 邮箱授权码
    use_cache: bool = True,
    test_mode: bool = False,  # 测试模式: 没数据也能生成示例 PDF
):
    """
    生成 PDF 并通过邮件发送
    - 默认带筛选结果缓存
    - test_mode=True: 没数据时生成示例 PDF
    - 同时发微信推送通知
    """
    global SCREEN_CACHE

    # 1. 拿到股票清单
    now = time.time()
    if not use_cache or not SCREEN_CACHE["result"] or (now - SCREEN_CACHE["updated_at"]) > CACHE_TTL:
        try:
            result = screen_stocks(limit=10)
            SCREEN_CACHE["result"] = result
            SCREEN_CACHE["updated_at"] = now
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"筛选失败: {e}")

    stocks = SCREEN_CACHE["result"]
    if not stocks:
        if not test_mode:
            return {"ok": False, "error": "清单为空, 跳过发送"}
        # 测试模式: 用示例数据
        print("⚠️ 清单为空, 使用测试数据生成 PDF")
        stocks = [
            {
                "code": "000001", "name": "平安银行", "price": 12.50, "change_pct": 4.2,
                "volume_ratio": 1.85, "turnover_rate": 5.6, "circ_market_cap": 250.0,
                "buy_low": 12.31, "buy_high": 12.56,
                "sell_t1": 12.88, "sell_t2": 13.25, "stop_loss": 12.13,
            },
            {
                "code": "600519", "name": "贵州茅台", "price": 1680.00, "change_pct": 3.5,
                "volume_ratio": 1.42, "turnover_rate": 5.2, "circ_market_cap": 2100.0,
                "buy_low": 1654.80, "buy_high": 1688.40,
                "sell_t1": 1730.40, "sell_t2": 1780.80, "stop_loss": 1629.60,
            },
            {
                "code": "300750", "name": "宁德时代", "price": 240.00, "change_pct": 4.8,
                "volume_ratio": 2.15, "turnover_rate": 6.8, "circ_market_cap": 1050.0,
                "buy_low": 236.40, "buy_high": 241.20,
                "sell_t1": 247.20, "sell_t2": 254.40, "stop_loss": 232.80,
            },
        ]

    # 2. 生成 PDF
    try:
        from pdf_generator import generate_pdf
        ts = datetime.now().strftime("%Y%m%d_%H%M")
        output_path = os.path.join(
            BASE_DIR, f"尾盘选股_{ts}.pdf"
        )
        generate_pdf(stocks, output_path)
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"生成 PDF 失败: {e}")

    # 3. 发送邮件
    try:
        from email_sender import send_email_with_attachment
        body_html = f"""
        <h2>📈 尾盘选股日报</h2>
        <p>报告时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
        <p>本次筛选出 <strong>{len(stocks)}</strong> 只符合 8 步策略的标的, 详见附件 PDF。</p>
        <h3>清单速览:</h3>
        <table border="1" cellpadding="6" style="border-collapse:collapse;">
            <tr style="background:#3b82f6;color:white;">
                <th>代码</th><th>名称</th><th>现价</th><th>涨幅%</th><th>买入区间</th><th>止盈</th><th>止损</th>
            </tr>
            {''.join([f'<tr><td>{s["code"]}</td><td>{s["name"]}</td><td>{s["price"]}</td><td>+{s["change_pct"]}%</td><td>{s["buy_low"]}~{s["buy_high"]}</td><td>{s["sell_t1"]}/{s["sell_t2"]}</td><td>{s["stop_loss"]}</td></tr>' for s in stocks])}
        </table>
        <p style="color:#888;font-size:12px;margin-top:20px;">⚠️ 本报告仅供参考, 不构成投资建议</p>
        """
        email_result = send_email_with_attachment(
            smtp_host="smtp.qq.com",
            smtp_port=465,
            sender="ryantang2031@qq.com",
            sender_name="尾盘选股系统",
            auth_code=auth_code,
            receiver=receiver,
            subject=f"{title} - {datetime.now().strftime('%Y-%m-%d')}",
            body=body_html,
            attachment_path=output_path,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"邮件发送失败: {e}")

    # 4. 微信通知 (如果有 token)
    pushplus_result = None
    if token:
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                r = await client.post(
                    "https://www.pushplus.plus/send",
                    json={
                        "token": token,
                        "title": "📧 选股 PDF 已发送",
                        "content": f"今日 {len(stocks)} 只标的 PDF 已发送到 {receiver}\n文件: {os.path.basename(output_path)}",
                        "template": "markdown",
                    }
                )
                pushplus_result = r.json()
        except Exception as e:
            pushplus_result = {"error": str(e)}

    return {
        "ok": True,
        "pdf_path": output_path,
        "pdf_size_kb": round(os.path.getsize(output_path) / 1024, 1),
        "email": email_result,
        "pushplus": pushplus_result,
        "stock_count": len(stocks),
    }


from fastapi.responses import FileResponse

@app.post("/api/generate_pdf")
async def api_generate_pdf(test_mode: bool = False):
    """
    直接生成 PDF (不走邮件/微信)
    返回 FileResponse, 浏览器直接下载
    适合 iPhone Safari 点一下直接拿到 PDF
    """
    global SCREEN_CACHE
    now = time.time()
    if not SCREEN_CACHE["result"] or (now - SCREEN_CACHE["updated_at"]) > CACHE_TTL:
        try:
            result = screen_stocks(limit=10)
            SCREEN_CACHE["result"] = result
            SCREEN_CACHE["updated_at"] = now
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"筛选失败: {e}")

    stocks = SCREEN_CACHE["result"]
    if not stocks:
        if not test_mode:
            raise HTTPException(status_code=400, detail="清单为空, 请在交易时间内试")
        # 测试模式用示例数据
        stocks = [
            {"code": "000001", "name": "平安银行", "price": 12.50, "change_pct": 4.2,
             "volume_ratio": 1.85, "turnover_rate": 5.6, "circ_market_cap": 250.0,
             "buy_low": 12.31, "buy_high": 12.56, "sell_t1": 12.88, "sell_t2": 13.25, "stop_loss": 12.13},
            {"code": "600519", "name": "贵州茅台", "price": 1680.00, "change_pct": 3.5,
             "volume_ratio": 1.42, "turnover_rate": 5.2, "circ_market_cap": 2100.0,
             "buy_low": 1654.80, "buy_high": 1688.40, "sell_t1": 1730.40, "sell_t2": 1780.80, "stop_loss": 1629.60},
            {"code": "300750", "name": "宁德时代", "price": 240.00, "change_pct": 4.8,
             "volume_ratio": 2.15, "turnover_rate": 6.8, "circ_market_cap": 1050.0,
             "buy_low": 236.40, "buy_high": 241.20, "sell_t1": 247.20, "sell_t2": 254.40, "stop_loss": 232.80},
        ]

    try:
        from pdf_generator import generate_pdf
        ts = datetime.now().strftime("%Y%m%d_%H%M")
        output_path = os.path.join(BASE_DIR, f"尾盘选股_{ts}.pdf")
        generate_pdf(stocks, output_path)
        return FileResponse(
            output_path,
            media_type="application/pdf",
            filename=f"stock_picks_{ts}.pdf",
        )
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"PDF 失败: {e}")


@app.get("/backtest", response_class=HTMLResponse)
async def backtest_page(request: Request):
    """回测报告页"""
    return templates.TemplateResponse("backtest.html", {"request": request})


@app.post("/api/backtest")
async def api_backtest(start: str = "2025-06-01", end: str = "2026-06-01",
                       use_cache: bool = True):
    """
    执行回测
    - use_cache=True (默认): 有结果直接返回, 不重跑
    - use_cache=False: 强制重跑
    """
    if use_cache and BACKTEST_CACHE["result"]:
        return BACKTEST_CACHE["result"]

    # 把 backtest 目录加到 sys.path
    import sys
    bt_dir = os.path.join(BASE_DIR, "backtest")
    if bt_dir not in sys.path:
        sys.path.insert(0, bt_dir)

    from engine import run_backtest

    try:
        result = run_backtest(start_date=start, end_date=end)
        BACKTEST_CACHE["result"] = result
        BACKTEST_CACHE["updated_at"] = time.time()
        return result
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
