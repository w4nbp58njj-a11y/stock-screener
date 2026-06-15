"""
PPT 生成器
- 封面 + 清单页 + 每只股票详情页
- 用 python-pptx
- 内嵌 K 线 SVG
"""
import os
import io
import time
from datetime import datetime
from typing import List, Dict, Any
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN

from pptx_data import (
    get_finance_5y,
    get_dividend_history,
    get_concept_boards,
    get_kline_from_db,
    render_kline_svg,
)
from data_source import get_company_info, get_news


# 创建临时目录存 SVG
SVG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "backtest", "cache", "svg")
os.makedirs(SVG_DIR, exist_ok=True)


# 颜色常量
COLOR_BG = RGBColor(0x0F, 0x14, 0x19)
COLOR_CARD = RGBColor(0x1E, 0x29, 0x3B)
COLOR_TEXT = RGBColor(0xF1, 0xF5, 0xF9)
COLOR_SUB = RGBColor(0x94, 0xA3, 0xB8)
COLOR_RED = RGBColor(0xEF, 0x44, 0x4B)  # 涨
COLOR_GREEN = RGBColor(0x10, 0xB9, 0x81)  # 跌
COLOR_BLUE = RGBColor(0x3B, 0x82, 0xF6)
COLOR_GOLD = RGBColor(0xF5, 0x9E, 0x0B)


def create_presentation() -> Presentation:
    """建一个 16:9 的演示文稿"""
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    return prs


def add_blank_slide(prs: Presentation):
    """加一张空 slide"""
    blank_layout = prs.slide_layouts[6]
    return prs.slides.add_slide(blank_layout)


def set_bg(slide, color: RGBColor):
    """设整页背景色"""
    bg = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, 0, 0, prs.slide_width, prs.slide_height
    )
    bg.fill.solid()
    bg.fill.fore_color.rgb = color
    bg.line.fill.background()
    return bg


def add_text(slide, x, y, w, h, text, size=14, color=COLOR_TEXT, bold=False, align=PP_ALIGN.LEFT):
    """加一段文字"""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = align
    run = p.add_run()
    run.text = text
    run.font.size = Pt(size)
    run.font.color.rgb = color
    run.font.bold = bold
    return tb


def add_card(slide, x, y, w, h, fill=COLOR_CARD):
    """加一张卡片底色"""
    card = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    card.fill.solid()
    card.fill.fore_color.rgb = fill
    card.line.color.rgb = RGBColor(0x33, 0x41, 0x55)
    card.line.width = Pt(0.5)
    return card


def add_table(slide, x, y, w, h, data: List[List[str]],
              header_color=COLOR_BLUE, font_size=10):
    """加一个表格"""
    rows = len(data)
    cols = len(data[0]) if data else 0
    table_shape = slide.shapes.add_table(rows, cols, Inches(x), Inches(y), Inches(w), Inches(h))
    table = table_shape.table

    for i, row in enumerate(data):
        for j, val in enumerate(row):
            cell = table.cell(i, j)
            cell.text = str(val)
            for paragraph in cell.text_frame.paragraphs:
                paragraph.alignment = PP_ALIGN.CENTER
                for run in paragraph.runs:
                    run.font.size = Pt(font_size)
                    if i == 0:
                        run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
                        run.font.bold = True
                    else:
                        run.font.color.rgb = COLOR_TEXT
            if i == 0:
                cell.fill.solid()
                cell.fill.fore_color.rgb = header_color

    return table


def add_svg_to_slide(slide, svg_content: str, x, y, w, h):
    """把 SVG 转成 PNG 后嵌入 (python-pptx 不直接支持 SVG)"""
    # 用 cairosvg 转换 (如果不可用, 写一个简化版)
    try:
        import cairosvg
        png_bytes = io.BytesIO()
        cairosvg.svg2png(bytestring=svg_content.encode("utf-8"),
                         write_to=png_bytes, output_width=int(w * 100), output_height=int(h * 100))
        png_bytes.seek(0)
        slide.shapes.add_picture(png_bytes, Inches(x), Inches(y), Inches(w), Inches(h))
    except ImportError:
        # cairosvg 不可用, 用纯文本占位
        tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        tf = tb.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        run = p.add_run()
        run.text = "📊 K 线图 (略)"
        run.font.size = Pt(14)
        run.font.color.rgb = COLOR_SUB


# ============== 各种页面 ==============

def make_cover_slide(prs, stocks: List[Dict]):
    """封面页"""
    slide = add_blank_slide(prs)
    set_bg(slide, COLOR_BG)

    # 标题
    add_text(slide, 1, 1.5, 11.5, 1.2,
             "📈 尾盘选股日报", size=44, color=COLOR_GOLD, bold=True, align=PP_ALIGN.CENTER)

    add_text(slide, 1, 3.0, 11.5, 0.6,
             f"{datetime.now().strftime('%Y-%m-%d %A')}",
             size=24, color=COLOR_TEXT, align=PP_ALIGN.CENTER)

    add_text(slide, 1, 3.8, 11.5, 0.5,
             f"8 步策略筛选 · {len(stocks)} 只标的",
             size=18, color=COLOR_SUB, align=PP_ALIGN.CENTER)

    # 副信息
    add_text(slide, 1, 5.5, 11.5, 0.4,
             "8:30 涨幅 3-5%  →  量比>1  →  换手>5%  →  市值 50-500亿",
             size=12, color=COLOR_SUB, align=PP_ALIGN.CENTER)
    add_text(slide, 1, 5.9, 11.5, 0.4,
             "→  成交持续放大  →  K线健康  →  分时强势  →  2:30 创新高",
             size=12, color=COLOR_SUB, align=PP_ALIGN.CENTER)

    add_text(slide, 1, 6.8, 11.5, 0.3,
             "⚠️ 本报告仅供参考, 不构成投资建议",
             size=10, color=COLOR_SUB, align=PP_ALIGN.CENTER)


def make_summary_slide(prs, stocks: List[Dict]):
    """清单汇总页"""
    slide = add_blank_slide(prs)
    set_bg(slide, COLOR_BG)

    add_text(slide, 0.5, 0.3, 12.5, 0.6,
             f"📋 今日清单 ({len(stocks)} 只)",
             size=24, color=COLOR_GOLD, bold=True)

    # 表格数据
    headers = ["代码", "名称", "现价", "涨幅%", "买入区间", "止盈", "止损"]
    data = [headers]
    for s in stocks:
        data.append([
            s["code"],
            s["name"],
            f"{s['price']:.2f}",
            f"+{s['change_pct']:.2f}",
            f"{s['buy_low']}~{s['buy_high']}",
            f"{s['sell_t1']}/{s['sell_t2']}",
            f"{s['stop_loss']}",
        ])

    add_table(slide, 0.5, 1.2, 12.5, 5.5, data, font_size=12)

    add_text(slide, 0.5, 7.0, 12.5, 0.3,
             "💡 详细分析见后续各股票页",
             size=11, color=COLOR_SUB, align=PP_ALIGN.LEFT)


def make_stock_slide(prs, stock: Dict, slide_num: int, total: int):
    """单只股票详情页"""
    code = stock["code"]
    name = stock["name"]

    slide = add_blank_slide(prs)
    set_bg(slide, COLOR_BG)

    # 顶部标题栏
    add_card(slide, 0, 0, 13.333, 1.0, fill=COLOR_CARD)
    add_text(slide, 0.5, 0.15, 8, 0.5,
             f"{name} ({code})", size=22, color=COLOR_TEXT, bold=True)
    add_text(slide, 0.5, 0.55, 8, 0.4,
             f"现价 {stock['price']:.2f}  +{stock['change_pct']:.2f}%",
             size=14, color=COLOR_RED, bold=True)
    add_text(slide, 9.5, 0.3, 3.5, 0.5,
             f"第 {slide_num} / {total} 只",
             size=12, color=COLOR_SUB, align=PP_ALIGN.RIGHT)

    # === 左侧：基本信息 + 业务 + 财务 + 分红 ===
    add_text(slide, 0.5, 1.2, 6, 0.4, "🏢 公司基本信息",
             size=14, color=COLOR_GOLD, bold=True)

    # 拉公司信息
    company = get_company_info(code)
    info_lines = [
        ("所属行业", company.get("industry", "-")),
        ("所属地区", company.get("area", "-")),
        ("上市日期", company.get("list_date", "-")),
        ("总股本", f"{(company.get('total_shares', 0) / 10000):.2f} 亿股"),
        ("流通股本", f"{(company.get('circ_shares', 0) / 10000):.2f} 亿股"),
        ("市盈率", f"{company.get('pe', 0):.2f}"),
    ]
    for i, (k, v) in enumerate(info_lines):
        x = 0.5 + (i % 2) * 3
        y = 1.7 + (i // 2) * 0.35
        add_text(slide, x, y, 1.3, 0.3, k, size=10, color=COLOR_SUB)
        add_text(slide, x + 1.3, y, 1.5, 0.3, str(v), size=10, color=COLOR_TEXT)

    # 主营 + 板块
    if company.get("main_business") and company["main_business"] != "-":
        add_text(slide, 0.5, 3.0, 6, 0.4, "💼 主营业务", size=14, color=COLOR_GOLD, bold=True)
        # 截断到 200 字
        biz = company["main_business"][:200] + ("..." if len(company["main_business"]) > 200 else "")
        add_text(slide, 0.5, 3.4, 6, 0.8, biz, size=10, color=COLOR_TEXT)

    # 概念板块
    add_text(slide, 0.5, 4.3, 6, 0.4, "🏷️ 概念板块", size=14, color=COLOR_GOLD, bold=True)
    concepts = get_concept_boards(code)
    if concepts:
        # 横排展示, 一行最多 4 个
        concept_text = " | ".join(concepts[:12])
        add_text(slide, 0.5, 4.7, 6, 0.5, concept_text, size=10, color=COLOR_BLUE)
    else:
        add_text(slide, 0.5, 4.7, 6, 0.3, "暂无数据", size=10, color=COLOR_SUB)

    # 5 年财务
    add_text(slide, 0.5, 5.3, 6, 0.4, "📊 近 5 年财务 (亿元)",
             size=14, color=COLOR_GOLD, bold=True)
    finance = get_finance_5y(code)
    if finance["years"]:
        fin_data = [["年份", "营收", "净利润", "ROE%"]]
        for i in range(min(5, len(finance["years"]))):
            fin_data.append([
                finance["years"][i] or "-",
                f"{finance['revenue'][i] if i < len(finance['revenue']) else 0:.1f}",
                f"{finance['net_profit'][i] if i < len(finance['net_profit']) else 0:.1f}",
                f"{finance['roe'][i] if i < len(finance['roe']) else 0:.1f}",
            ])
        add_table(slide, 0.5, 5.7, 6, 1.4, fin_data, font_size=9)
    else:
        add_text(slide, 0.5, 5.7, 6, 0.3, "暂无数据", size=10, color=COLOR_SUB)

    # === 右侧：K 线 + 价格区间 + 分红 + 资讯 ===
    add_text(slide, 7, 1.2, 6, 0.4, "📈 K 线走势 (近 60 日)",
             size=14, color=COLOR_GOLD, bold=True)

    # K 线 SVG
    klines = get_kline_from_db(code, 60)
    if klines:
        svg = render_kline_svg(klines, width=580, height=240)
        add_svg_to_slide(slide, svg, 7, 1.6, 6, 2.0)
    else:
        add_text(slide, 7, 1.6, 6, 0.5, "暂无 K 线数据", size=12, color=COLOR_SUB)

    # 推荐价格区间
    add_text(slide, 7, 3.8, 6, 0.4, "💰 推荐价格区间",
             size=14, color=COLOR_GOLD, bold=True)
    add_card(slide, 7, 4.2, 2, 0.9, fill=COLOR_CARD)
    add_text(slide, 7, 4.3, 2, 0.3, "🟢 买入", size=10, color=COLOR_SUB, align=PP_ALIGN.CENTER)
    add_text(slide, 7, 4.6, 2, 0.4, f"{stock['buy_low']}~{stock['buy_high']}",
             size=14, color=COLOR_GREEN, bold=True, align=PP_ALIGN.CENTER)

    add_card(slide, 9, 4.2, 2, 0.9, fill=COLOR_CARD)
    add_text(slide, 9, 4.3, 2, 0.3, "🟡 止盈", size=10, color=COLOR_SUB, align=PP_ALIGN.CENTER)
    add_text(slide, 9, 4.6, 2, 0.4, f"{stock['sell_t1']}/{stock['sell_t2']}",
             size=14, color=COLOR_GOLD, bold=True, align=PP_ALIGN.CENTER)

    add_card(slide, 11, 4.2, 2, 0.9, fill=COLOR_CARD)
    add_text(slide, 11, 4.3, 2, 0.3, "🔴 止损", size=10, color=COLOR_SUB, align=PP_ALIGN.CENTER)
    add_text(slide, 11, 4.6, 2, 0.4, f"{stock['stop_loss']}",
             size=14, color=COLOR_RED, bold=True, align=PP_ALIGN.CENTER)

    # 分红历史
    add_text(slide, 7, 5.3, 6, 0.4, "💰 分红历史",
             size=14, color=COLOR_GOLD, bold=True)
    dividends = get_dividend_history(code)
    if dividends:
        div_data = [["年份", "分红方案"]]
        for d in dividends[:5]:
            div_data.append([
                d.get("year", "-"),
                str(d.get("plan", "-"))[:30],
            ])
        add_table(slide, 7, 5.7, 6, 1.0, div_data, font_size=8)
    else:
        add_text(slide, 7, 5.7, 6, 0.3, "暂无分红记录", size=10, color=COLOR_SUB)

    # 最新资讯
    add_text(slide, 0.5, 7.0, 12.5, 0.3,
             "📰 资讯: 详见 web 详情页 | 仅供参考, 不构成投资建议",
             size=9, color=COLOR_SUB, align=PP_ALIGN.LEFT)


def generate_pptx(stocks: List[Dict], output_path: str = None) -> str:
    """
    主入口
    stocks: 选股清单
    output_path: 输出路径 (None 则用默认)
    """
    if output_path is None:
        ts = datetime.now().strftime("%Y%m%d_%H%M")
        output_path = os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            f"尾盘选股_{ts}.pptx"
        )

    print(f"📊 生成 PPT: {output_path}")
    prs = create_presentation()

    # 封面
    make_cover_slide(prs, stocks)
    print("  ✓ 封面")

    # 清单页
    if stocks:
        make_summary_slide(prs, stocks)
        print("  ✓ 清单页")

    # 每只股票一页
    total = len(stocks)
    for i, s in enumerate(stocks, 1):
        print(f"  ✓ [{i}/{total}] {s['code']} {s['name']}")
        try:
            make_stock_slide(prs, s, i, total)
        except Exception as e:
            print(f"    ⚠️ 失败: {e}")

    prs.save(output_path)
    print(f"✅ 已保存: {output_path}")
    return output_path


if __name__ == "__main__":
    # 测一下
    sample = [{
        "code": "000001", "name": "平安银行", "price": 12.5, "change_pct": 4.2,
        "volume_ratio": 1.8, "turnover_rate": 5.5, "circ_market_cap": 250.0,
        "buy_low": 12.31, "buy_high": 12.56, "sell_t1": 12.88,
        "sell_t2": 13.25, "stop_loss": 12.13,
    }]
    out = generate_pptx(sample, "/tmp/test.pptx")
    print(f"\n文件大小: {os.path.getsize(out) / 1024:.1f} KB")
