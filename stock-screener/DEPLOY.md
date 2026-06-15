# 🚀 部署到 Render (5 分钟)

## 准备工作

1. **GitHub 账号**（免费注册：https://github.com）
2. **Render 账号**（免费注册：https://render.com，用 GitHub 登录）

## 部署步骤

### Step 1: 推代码到 GitHub

1. 在 GitHub 创建一个**新仓库**：
   - 打开 https://github.com/new
   - Repository name: `stock-screener` (随便)
   - 选 **Public**（免费 Render 需要公开 repo）
   - **不要**勾选 "Add a README"
   - 点 **Create repository**

2. 把**整个 `stock-screener` 文件夹**上传到 GitHub：
   - **最简单方法**：用 GitHub Desktop
   - **或**用命令行（在你电脑上）：

     ```bash
     cd /path/to/stock-screener
     git init
     git add .
     git commit -m "init"
     git branch -M main
     git remote add origin https://github.com/你的用户名/stock-screener.git
     git push -u origin main
     ```

3. **重要**：确认 `fonts/SimHei.ttf` 在 GitHub 仓库里能看到

### Step 2: Render 部署

1. 打开 https://render.com → 用 GitHub 账号登录
2. 右上角点 **"New +"** → **"Blueprint"**
3. 选择你的 GitHub 仓库 `stock-screener`
4. Render 会**自动识别** `render.yaml` 文件
5. 点 **"Apply"**
6. 等待 3-5 分钟部署

### Step 3: 拿到网址

部署成功后，Render 会给一个地址：
```
https://stock-screener-XXXX.onrender.com
```

**这就是你的网址**！iPhone Safari 打开就能用。

### Step 4: iPhone 使用

1. iPhone Safari 打开 `https://stock-screener-XXXX.onrender.com`
2. **收藏到主屏**（分享按钮 → 添加到主屏幕）
3. 每天下午 2:30 左右打开 → 点 **"立即选股"** → 等 30 秒 → 下载 PDF
4. PDF 可以：
   - 直接在 Safari 里打开
   - 用 **"存储到文件"** 保存到 iPhone
   - 微信转发 / 邮件给自己

## 每天手动跑

打开网页 → 点 **"立即选股"** → 30-60 秒出 PDF

## 防冷启动（可选）

免费层闲置 15 分钟会休眠。**用 UptimeRobot 防止**：

1. 注册 https://uptimerobot.com （免费）
2. 添加监控：
   - Type: HTTP(s)
   - URL: `https://stock-screener-XXXX.onrender.com/health`
   - Interval: 5 minutes
3. 服务**永远热着**，30 秒延迟消失

## 故障排除

| 现象 | 解决 |
|------|------|
| 部署失败 | 看 Render 日志，最常见是 requirements.txt 包版本 |
| 中文显示 `?` | 字体没下载成功，访问 `/health` 看 startup 日志 |
| 选股 0 只 | 非交易时间 / 行情数据接口限流，工作日 14:30 后正常 |
| 收不到邮件 | 改 test_mode=true 手动测；检查 QQ 邮箱垃圾箱 |

## 升级路径

如果免费层不够用：
- **Starter Plan $7/月**：常驻运行，无冷启动
- 月用量足够的话免费层完全 OK
