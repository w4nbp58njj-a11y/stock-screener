"""
PDF 生成器 (ASCII 模式 - 避开中文字体问题)
- 不用外部字体
- 关键内容用 ASCII (代码/价格/区间)
- 标题用英文 (Stock Report / Daily Picks)
- 数字 + 股票名 (Unicode) 也能显示
"""
import os
import time
from datetime import datetime
from typing import List, Dict, Any
from fpdf import FPDF

from pptx_data import (
    get_finance_5y,
    get_dividend_history,
    get_concept_boards,
    get_kline_from_db,
)
from data_source import get_company_info


# 颜色
C_BG = (15, 20, 25)
C_CARD = (30, 41, 59)
C_TEXT = (241, 245, 249)
C_SUB = (148, 163, 184)
C_RED = (239, 68, 75)
C_GREEN = (16, 185, 129)
C_BLUE = (59, 130, 246)
C_GOLD = (245, 158, 11)
C_WHITE = (255, 255, 255)


class StockPDF(FPDF):
    def __init__(self):
        super().__init__()
        self.set_auto_page_break(auto=False)
        self._register_chinese_font()

    def _register_chinese_font(self):
        """注册中文字体 (normal + bold + italic + bolditalic)"""
        # 优先用项目自带 fonts/ 目录
        from pathlib import Path
        candidates = [
            str(Path(__file__).parent / "fonts" / "SimHei.ttf"),  # 项目自带的
            "/volume1/homes/trucky1970/SimHei.ttf",  # 用户手动
            "/volume1/homes/trucky1970/zh.ttf",
            "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
            "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
        ]
        for path in candidates:
            if os.path.exists(path):
                try:
                    # 注册 normal
                    self.add_font("zh", "", path, uni=True)
                    # 注册 bold (用同一个文件)
                    self.add_font("zh", "B", path, uni=True)
                    # 注册 italic
                    self.add_font("zh", "I", path, uni=True)
                    # 注册 bold italic
                    self.add_font("zh", "BI", path, uni=True)
                    self.zh_font = "zh"
                    print(f"  使用中文字体: {path}")
                    return
                except Exception as e:
                    print(f"  加载字体 {path} 失败: {e}")
        self.zh_font = "Helvetica"
        print("  ⚠️ 未找到中文字体, 中文会乱码")


def safe_text(text: str, use_zh: bool = False) -> str:
    """
    转 ASCII 避错
    use_zh=False (默认): 转成 ? （兼容 Helvetica）
    use_zh=True: 保留中文 （依赖中文字体）
    """
    if not text:
        return ""
    if use_zh:
        return text  # 保留中文
    return text.encode("ascii", "replace").decode("ascii")


def make_cover(pdf: StockPDF, stocks: List[Dict]):
    pdf.add_page()
    pdf.set_fill_color(*C_BG)
    pdf.rect(0, 0, 210, 297, style="F")

    pdf.set_y(60)
    pdf.set_text_color(*C_GOLD)
    pdf.set_font(pdf.zh_font, "B", 32)
    pdf.cell(0, 14, "尾盘选股日报 STOCK PICKS REPORT", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    pdf.set_text_color(*C_TEXT)
    pdf.set_font(pdf.zh_font, "", 18)
    pdf.cell(0, 10, safe_text(datetime.now().strftime("%Y-%m-%d  %A"), use_zh=True), align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    pdf.set_text_color(*C_SUB)
    pdf.set_font(pdf.zh_font, "", 14)
    pdf.cell(0, 8, f"8-Step Strategy  |  {len(stocks)} stocks", align="C", new_x="LMARGIN", new_y="NEXT")

    pdf.ln(40)
    pdf.set_text_color(*C_SUB)
    pdf.set_font(pdf.zh_font, "", 10)
    pdf.cell(0, 6, "Change 3-5% -> Vol Ratio>1 -> Turnover>5% -> Cap 50-500B", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 6, "Volume Rising -> K-line Healthy -> Intraday Strong -> 2:30 High", align="C", new_x="LMARGIN", new_y="NEXT")

    pdf.ln(20)
    pdf.set_text_color(*C_SUB)
    pdf.set_font(pdf.zh_font, "I", 9)
    pdf.cell(0, 6, "仅供参考 不构成投资建议 / For research only", align="C", new_x="LMARGIN", new_y="NEXT")


def make_summary(pdf: StockPDF, stocks: List[Dict]):
    pdf.add_page()
    pdf.set_fill_color(*C_BG)
    pdf.rect(0, 0, 210, 297, style="F")

    pdf.set_y(10)
    pdf.set_text_color(*C_GOLD)
    pdf.set_font(pdf.zh_font, "B", 16)
    pdf.cell(0, 10, f"今日清单 ({len(stocks)} 只) Daily Watchlist", align="L", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)

    # 表头
    pdf.set_y(25)
    pdf.set_font(pdf.zh_font, "B", 9)
    pdf.set_fill_color(*C_BLUE)
    pdf.set_text_color(*C_WHITE)
    headers = ["Code", "Name", "Price", "Chg%", "Buy Zone", "TP", "Stop"]
    widths = [22, 36, 20, 20, 36, 30, 20]
    for i, h in enumerate(headers):
        pdf.cell(widths[i], 8, h, border=1, align="C", fill=True)
    pdf.ln()

    pdf.set_font(pdf.zh_font, "", 9)
    for s in stocks:
        pdf.set_text_color(*C_TEXT)
        pdf.cell(widths[0], 8, s["code"], border=1, align="C")
        pdf.cell(widths[1], 8, safe_text(s["name"], use_zh=True)[:8], border=1, align="C")
        pdf.set_text_color(*C_RED)
        pdf.cell(widths[2], 8, f"{s['price']:.2f}", border=1, align="C")
        pdf.cell(widths[3], 8, f"+{s['change_pct']:.1f}", border=1, align="C")
        pdf.set_text_color(*C_TEXT)
        pdf.cell(widths[4], 8, f"{s['buy_low']}~{s['buy_high']}", border=1, align="C")
        pdf.set_text_color(*C_GOLD)
        pdf.cell(widths[5], 8, f"{s['sell_t1']}/{s['sell_t2']}", border=1, align="C")
        pdf.set_text_color(*C_RED)
        pdf.cell(widths[6], 8, f"{s['stop_loss']}", border=1, align="C")
        pdf.ln()

    pdf.ln(5)
    pdf.set_text_color(*C_SUB)
    pdf.set_font(pdf.zh_font, "I", 9)
    pdf.cell(0, 6, "Details on following pages", align="L", new_x="LMARGIN", new_y="NEXT")


def draw_kline(pdf: StockPDF, klines: List[Dict], x, y, w, h):
    """绘制 K 线图"""
    if not klines or len(klines) < 2:
        return
    pdf.set_draw_color(*C_SUB)
    pdf.rect(x, y, w, h)
    highs = [k["high"] for k in klines]
    lows = [k["low"] for k in klines]
    min_p = min(lows)
    max_p = max(highs)
    range_p = max_p - min_p or 1
    candle_w = w / len(klines) * 0.7
    gap = w / len(klines) * 0.3

    for i, k in enumerate(klines):
        cx = x + i * (candle_w + gap) + gap / 2 + candle_w / 2
        is_up = k["close"] >= k["open"]
        color = C_RED if is_up else C_GREEN

        high_y = y + h - 5 - (k["high"] - min_p) / range_p * (h - 10)
        low_y = y + h - 5 - (k["low"] - min_p) / range_p * (h - 10)
        open_y = y + h - 5 - (k["open"] - min_p) / range_p * (h - 10)
        close_y = y + h - 5 - (k["close"] - min_p) / range_p * (h - 10)

        pdf.set_draw_color(*color)
        pdf.line(cx, high_y, cx, low_y)
        body_top = min(open_y, close_y)
        body_h = max(abs(close_y - open_y), 0.5)
        pdf.set_fill_color(*color)
        pdf.rect(x + i * (candle_w + gap) + gap / 2, body_top, candle_w, body_h, style="F")


def make_stock_page(pdf: StockPDF, stock: Dict, idx: int, total: int):
    code = stock["code"]
    name = safe_text(stock.get("name", ""), use_zh=True)
    pdf.add_page()
    pdf.set_fill_color(*C_BG)
    pdf.rect(0, 0, 210, 297, style="F")

    # 标题
    pdf.set_fill_color(*C_CARD)
    pdf.rect(0, 0, 210, 22, style="F")
    pdf.set_xy(5, 5)
    pdf.set_text_color(*C_TEXT)
    pdf.set_font(pdf.zh_font, "B", 16)
    pdf.cell(120, 7, f"#{idx}/{total}  {name}  ({code})", align="L")
    pdf.set_xy(5, 13)
    pdf.set_text_color(*C_RED)
    pdf.set_font(pdf.zh_font, "B", 11)
    pdf.cell(120, 6, f"Price {stock['price']:.2f}  +{stock['change_pct']:.2f}%", align="L")
    pdf.set_xy(150, 8)
    pdf.set_text_color(*C_SUB)
    pdf.set_font(pdf.zh_font, "", 10)
    pdf.cell(55, 6, f"{idx} / {total}", align="R")

    # 公司信息 (有中文字体才能显示)
    try:
        company = get_company_info(code)
        total_shares = company.get("total_shares", 0) / 10000
        float_shares = company.get("circ_shares", 0) / 10000
        pe = company.get("pe", 0)
        industry = company.get("industry", "-")
        area = company.get("area", "-")

        pdf.set_xy(5, 28)
        pdf.set_text_color(*C_GOLD)
        pdf.set_font(pdf.zh_font, "B", 12)
        pdf.cell(100, 7, "公司信息 Company Info", align="L")
        pdf.set_font(pdf.zh_font, "", 9)

        info_lines = [
            f"行业: {industry}",
            f"地区: {area}",
            f"总股本: {total_shares:.2f}亿股",
            f"流通股: {float_shares:.2f}亿股",
            f"市盈率: {pe:.2f}",
        ]
        for i, line in enumerate(info_lines):
            yy = 38 + i * 6
            pdf.set_xy(5, yy)
            pdf.set_text_color(*C_TEXT)
            pdf.cell(95, 5, line, align="L")
    except Exception as e:
        print(f"    company info fail: {e}")

    # 主营业务
    try:
        biz = company.get("main_business", "-")
        if biz and biz != "-":
            pdf.set_xy(5, 75)
            pdf.set_text_color(*C_GOLD)
            pdf.set_font(pdf.zh_font, "B", 12)
            pdf.cell(100, 7, "主营业务 Business", align="L")
            pdf.set_xy(5, 82)
            pdf.set_text_color(*C_TEXT)
            pdf.set_font(pdf.zh_font, "", 8)
            pdf.multi_cell(100, 4, biz[:250])
    except Exception as e:
        print(f"    business fail: {e}")

    # 概念板块
    try:
        concepts = get_concept_boards(code)
        if concepts:
            pdf.set_xy(5, 115)
            pdf.set_text_color(*C_GOLD)
            pdf.set_font(pdf.zh_font, "B", 12)
            pdf.cell(100, 7, "概念板块 Concepts", align="L")
            pdf.set_xy(5, 122)
            pdf.set_text_color(*C_BLUE)
            pdf.set_font(pdf.zh_font, "", 8)
            pdf.multi_cell(100, 4, " | ".join(concepts[:8]))
    except Exception as e:
        print(f"    concepts fail: {e}")

    # 2) 5 年财务 (数字 + 英文表头)
    try:
        finance = get_finance_5y(code)
        if finance.get("years"):
            # 5年财务 移到左下半边, 主营业务+概念上面
            pdf.set_xy(5, 145)
            pdf.set_text_color(*C_GOLD)
            pdf.set_font(pdf.zh_font, "B", 12)
            pdf.cell(100, 7, "近 5 年财务 (亿元)", align="L")
            pdf.set_xy(5, 152)
            pdf.set_font(pdf.zh_font, "B", 8)
            pdf.set_fill_color(*C_BLUE)
            pdf.set_text_color(*C_WHITE)
            col_w = [18, 22, 22, 22, 22]
            pdf.cell(col_w[0], 6, "年份", border=1, align="C", fill=True)
            pdf.cell(col_w[1], 6, "营收", border=1, align="C", fill=True)
            pdf.cell(col_w[2], 6, "净利润", border=1, align="C", fill=True)
            pdf.cell(col_w[3], 6, "ROE%", border=1, align="C", fill=True)
            pdf.cell(col_w[4], 6, "负债率%", border=1, align="C", fill=True)
            pdf.set_xy(5, 158)
            pdf.set_font(pdf.zh_font, "", 8)
            pdf.set_text_color(*C_TEXT)
            n = min(5, len(finance["years"]))
            for i in range(n):
                pdf.cell(col_w[0], 6, safe_text(finance["years"][i] or "-", use_zh=True), border=1, align="C")
                pdf.cell(col_w[1], 6, f"{finance['revenue'][i] if i < len(finance['revenue']) else 0:.1f}", border=1, align="C")
                pdf.cell(col_w[2], 6, f"{finance['net_profit'][i] if i < len(finance['net_profit']) else 0:.1f}", border=1, align="C")
                pdf.cell(col_w[3], 6, f"{finance['roe'][i] if i < len(finance['roe']) else 0:.1f}", border=1, align="C")
                dr = finance.get("debt_ratio", [0]*5)
                pdf.cell(col_w[4], 6, f"{dr[i] if i < len(dr) else 0:.1f}", border=1, align="C")
                pdf.set_xy(5, pdf.get_y())
        else:
            pdf.set_xy(5, 145)
            pdf.set_text_color(*C_SUB)
            pdf.set_font(pdf.zh_font, "", 9)
            pdf.cell(50, 6, "暂无 5 年财务数据", align="L")
    except Exception as e:
        print(f"    finance fail: {e}")

    # 5 年财务 (右半边, K线下方)
    try:
        finance = get_finance_5y(code)
        if finance.get("years"):
            pdf.set_xy(115, 200)
            pdf.set_text_color(*C_GOLD)
            pdf.set_font(pdf.zh_font, "B", 11)
            pdf.cell(90, 6, "5年财务 (亿元)", align="L")
            pdf.set_xy(115, 207)
            pdf.set_font(pdf.zh_font, "B", 7)
            pdf.set_fill_color(*C_BLUE)
            pdf.set_text_color(*C_WHITE)
            col_w = [15, 22, 25, 15, 18]
            pdf.cell(col_w[0], 5, "年份", border=1, align="C", fill=True)
            pdf.cell(col_w[1], 5, "营收", border=1, align="C", fill=True)
            pdf.cell(col_w[2], 5, "净利润", border=1, align="C", fill=True)
            pdf.cell(col_w[3], 5, "ROE%", border=1, align="C", fill=True)
            pdf.cell(col_w[4], 5, "负债率%", border=1, align="C", fill=True)
            pdf.set_xy(115, 212)
            pdf.set_font(pdf.zh_font, "", 7)
            pdf.set_text_color(*C_TEXT)
            n = min(5, len(finance["years"]))
            for i in range(n):
                pdf.cell(col_w[0], 5, safe_text(finance["years"][i] or "-", use_zh=True), border=1, align="C")
                pdf.cell(col_w[1], 5, f"{finance['revenue'][i] if i < len(finance['revenue']) else 0:.1f}", border=1, align="C")
                pdf.cell(col_w[2], 5, f"{finance['net_profit'][i] if i < len(finance['net_profit']) else 0:.1f}", border=1, align="C")
                pdf.cell(col_w[3], 5, f"{finance['roe'][i] if i < len(finance['roe']) else 0:.1f}", border=1, align="C")
                dr_list = finance.get('debt_ratio', [0]*5)
                pdf.cell(col_w[4], 5, f"{dr_list[i] if i < len(dr_list) else 0:.1f}", border=1, align="C")
                pdf.set_xy(115, pdf.get_y())
    except Exception as e:
        print(f"    finance fail: {e}")

    # 分红
    try:
        dividends = get_dividend_history(code)
        if dividends:
            pdf.set_xy(115, 245)
            pdf.set_text_color(*C_GOLD)
            pdf.set_font(pdf.zh_font, "B", 11)
            pdf.cell(90, 6, "分红历史", align="L")
            pdf.set_xy(115, 252)
            pdf.set_font(pdf.zh_font, "B", 7)
            pdf.set_fill_color(*C_BLUE)
            pdf.set_text_color(*C_WHITE)
            pdf.cell(18, 5, "年份", border=1, align="C", fill=True)
            pdf.cell(72, 5, "方案", border=1, align="C", fill=True)
            pdf.set_xy(115, 257)
            pdf.set_font(pdf.zh_font, "", 7)
            pdf.set_text_color(*C_TEXT)
            for d in dividends[:4]:
                pdf.cell(18, 5, safe_text(d.get("year", "-"), use_zh=True), border=1, align="C")
                plan = str(d.get("plan", "-"))[:30]
                pdf.cell(72, 5, plan, border=1, align="C")
                pdf.set_xy(115, pdf.get_y())
    except Exception as e:
        print(f"    dividend fail: {e}")

    # K 线
    try:
        pdf.set_xy(115, 28)
        pdf.set_text_color(*C_GOLD)
        pdf.set_font(pdf.zh_font, "B", 12)
        pdf.cell(90, 7, "K-Line (60D)", align="L")
        klines = get_kline_from_db(code, 60)
        if klines and len(klines) >= 2:
            draw_kline(pdf, klines, 115, 35, 90, 60)
        else:
            pdf.set_xy(115, 40)
            pdf.set_text_color(*C_SUB)
            pdf.set_font(pdf.zh_font, "I", 9)
            pdf.cell(80, 5, "K-line unavailable", align="L")
    except Exception as e:
        print(f"    kline fail: {e}")

    # 价格区间
    try:
        pdf.set_xy(115, 100)
        pdf.set_text_color(*C_GOLD)
        pdf.set_font(pdf.zh_font, "B", 12)
        pdf.cell(90, 7, "Price Zone", align="L")

        pdf.set_fill_color(*C_CARD)
        pdf.rect(115, 108, 30, 18, style="F")
        pdf.set_xy(115, 110)
        pdf.set_text_color(*C_SUB)
        pdf.set_font(pdf.zh_font, "", 8)
        pdf.cell(30, 4, "买入", align="C")
        pdf.set_xy(115, 116)
        pdf.set_text_color(*C_GREEN)
        pdf.set_font(pdf.zh_font, "B", 11)
        pdf.cell(30, 6, f"{stock['buy_low']}~{stock['buy_high']}", align="C")

        pdf.set_fill_color(*C_CARD)
        pdf.rect(146, 108, 30, 18, style="F")
        pdf.set_xy(146, 110)
        pdf.set_text_color(*C_SUB)
        pdf.set_font(pdf.zh_font, "", 8)
        pdf.cell(30, 4, "止盈", align="C")
        pdf.set_xy(146, 116)
        pdf.set_text_color(*C_GOLD)
        pdf.set_font(pdf.zh_font, "B", 11)
        pdf.cell(30, 6, f"{stock['sell_t1']}/{stock['sell_t2']}", align="C")

        pdf.set_fill_color(*C_CARD)
        pdf.rect(177, 108, 28, 18, style="F")
        pdf.set_xy(177, 110)
        pdf.set_text_color(*C_SUB)
        pdf.set_font(pdf.zh_font, "", 8)
        pdf.cell(28, 4, "止损", align="C")
        pdf.set_xy(177, 116)
        pdf.set_text_color(*C_RED)
        pdf.set_font(pdf.zh_font, "B", 11)
        pdf.cell(28, 6, f"{stock['stop_loss']}", align="C")
    except Exception as e:
        print(f"    price zone fail: {e}")

    # (分红移到上面)

    pdf.set_xy(5, 270)
    pdf.set_text_color(*C_SUB)
    pdf.set_font(pdf.zh_font, "I", 8)
    pdf.cell(0, 4, "仅供参考 不构成投资建议", align="L")


def generate_pdf(stocks: List[Dict], output_path: str = None) -> str:
    if output_path is None:
        ts = datetime.now().strftime("%Y%m%d_%H%M")
        output_path = os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            f"stock_picks_{ts}.pdf"
        )

    print(f"Generating PDF: {output_path}")
    pdf = StockPDF()
    make_cover(pdf, stocks)
    print("  Cover OK")
    if stocks:
        make_summary(pdf, stocks)
        print("  Summary OK")
        total = len(stocks)
        for i, s in enumerate(stocks, 1):
            print(f"  [{i}/{total}] {s['code']} {safe_text(s['name'], use_zh=True)}")
            try:
                make_stock_page(pdf, s, i, total)
                print(f"    Page OK")
            except Exception as e:
                import traceback
                print(f"    Failed: {e}")
                traceback.print_exc()
                # 添个简单占位页, 避免后面页错位
                pdf.add_page()
                pdf.set_fill_color(*C_BG)
                pdf.rect(0, 0, 210, 297, style="F")
                pdf.set_xy(10, 50)
                pdf.set_text_color(*C_RED)
                pdf.set_font(pdf.zh_font, "B", 14)
                pdf.cell(0, 10, f"#{i}/{total} {safe_text(s.get('name', ''))} ({s.get('code', '')})", align="L", new_x="LMARGIN", new_y="NEXT")
                pdf.set_text_color(*C_SUB)
                pdf.set_font(pdf.zh_font, "", 10)
                pdf.cell(0, 6, f"Detail unavailable: {str(e)[:80]}", align="L", new_x="LMARGIN", new_y="NEXT")
    pdf.output(output_path)
    size_kb = os.path.getsize(output_path) / 1024
    print(f"Saved: {output_path} ({size_kb:.1f} KB)")
    return output_path


if __name__ == "__main__":
    sample = [
        {"code": "000001", "name": "Ping An", "price": 12.5, "change_pct": 4.2,
         "buy_low": 12.31, "buy_high": 12.56, "sell_t1": 12.88, "sell_t2": 13.25, "stop_loss": 12.13},
        {"code": "600519", "name": "Kweichow", "price": 1680, "change_pct": 3.5,
         "buy_low": 1654.8, "buy_high": 1688.4, "sell_t1": 1730.4, "sell_t2": 1780.8, "stop_loss": 1629.6},
    ]
    out = generate_pdf(sample, "/tmp/test.pdf")
