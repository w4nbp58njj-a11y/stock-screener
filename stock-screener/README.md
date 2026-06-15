# 尾盘选股 2:30

按你给的 8 步策略,每天 14:30 自动筛选 A 股,产出不超过 10 只的清单,每只都有公司背景/财务/最新资讯详情页,支持微信推送。

## 📁 项目结构

```
stock-screener/
├── data_source.py      # 东方财富免费 API 拉数据
├── screener.py         # 8 步筛选核心逻辑
├── app.py              # FastAPI 后端
├── templates/
│   ├── index.html      # 主页(清单)
│   └── stock.html      # 股票详情页
├── requirements.txt
└── README.md
```

## 🚀 本地运行 (5 分钟)

### 1. 装依赖

```bash
cd stock-screener
pip install -r requirements.txt
```

### 2. 启动

```bash
python app.py
```

访问 `http://localhost:8000`

第一次跑会等 30-60 秒(全市场扫描),后续有 5 分钟缓存。

## 📱 部署到云端(iPhone 随时打开)

### 方案 A: Render 免费版(最简单,推荐)

1. 推代码到 GitHub 仓库
2. 打开 [render.com](https://render.com),注册并连接 GitHub
3. New → Web Service → 选你的仓库
4. 填入:
   - Build Command: `pip install -r requirements.txt`
   - Start Command: `uvicorn app:app --host 0.0.0.0 --port $PORT`
5. 部署完成会得到一个 `https://xxx.onrender.com` 的链接,iPhone Safari 打开收藏即可

### 方案 B: 阿里云/腾讯云 函数计算

把 `app.py` 包装成 Serverless 函数,免费额度足够每天跑几次。

### 方案 C: 自己 VPS

```bash
# 上传代码后
nohup uvicorn app:app --host 0.0.0.0 --port 8000 &
```

配 nginx + 域名,HTTPS 证书用 certbot 免费签。

## 📲 微信推送 (PushPlus)

1. 微信扫码关注公众号 **"pushplus 推送加"**
2. 公众号里点"个人中心"→ 复制你的 token (一串字符)
3. 浏览器打开 `https://你的域名/api/push?token=你的token`
4. 微信会立即收到推送的清单(Markdown 表格)

> 想每天 14:30 自动推? 用 [cron-job.org](https://cron-job.org) 免费定时调用这个 URL 即可,设置每天 14:30:00 触发。

## 📋 8 步策略 (代码里一一对应)

| 步骤 | 条件 | 函数 |
|------|------|------|
| 1 | 涨跌幅 3% ~ 5% | `step1_change_pct` |
| 2 | 量比 > 1 | `step2_volume_ratio` |
| 3 | 换手率 > 5% | `step3_turnover_rate` |
| 4 | 流通市值 50-500 亿 | `step4_circ_market_cap` |
| 5 | 成交量持续放大 (今日>昨日>前日) | `step5_volume_growing` |
| 6 | K线在 MA5/MA10 上方 | `step6_kline_healthy` |
| 7 | 分时强势 (价格>均价) | `step7_intraday_strong` |
| 8 | 2:30 创新高/回踩 | `step8_break_high` |

## ⚙️ 自定义调参

打开 `screener.py`,改最上面的阈值即可:

```python
# 比如想严格一点
MIN_CHANGE_PCT = 0.035   # 3.5%
MAX_CHANGE_PCT = 0.045   # 4.5%
MIN_VOLUME_RATIO = 1.5   # 量比 1.5 以上
MIN_TURNOVER = 0.08      # 换手 8% 以上
MIN_CIRC_CAP = 50_0000   # 50 亿
MAX_CIRC_CAP = 300_0000  # 300 亿(更严)
```

## ⚠️ 免责声明

- 本工具仅做技术演示,不构成任何投资建议
- A 股市场有风险,入市需谨慎
- 策略参数可根据自己回测结果调整
