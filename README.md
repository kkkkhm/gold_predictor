# 黄金未来两周趋势预测网站

一个可开源发布的 Python 黄金研究仪表盘：自动抓取公开新闻、黄金价格、美元指数、美债收益率、原油、白银、CPI 和 USD/CNY 汇率，结合技术指标、宏观因子、新闻情绪和蒙特卡洛路径，输出未来两周黄金走势、预测区间和置信度曲线。

> 免责声明：本项目仅用于研究和辅助判断，不构成任何投资建议，也不应用于自动交易。

## 在线运行方式

这是一个 Python 后端网站，不是纯静态页面，因此不能只靠 GitHub Pages 运行实时预测接口。推荐使用以下任一方式部署：

- Docker / Docker Compose
- Render、Railway、Fly.io 等支持 Python 或 Docker 的云平台
- 任意 VPS / 云服务器

## 功能

- Google News RSS 新闻采集
- Yahoo Finance 公开 chart 接口行情采集
- FRED CPI 数据采集
- 国际金价：美元/盎司
- 国内折算金价：人民币元/克
- USD/CNY 汇率显示
- 历史曲线：实时、近 1 月、近 60 天、近 3 月、近半年、近 1 年
- 未来两周每日预测中位数、P25/P75 误差带
- 置信度曲线和预测价格双轴图
- 鼠标悬停显示曲线数据
- 5 分钟缓存刷新，避免页面频繁卡顿
- 外部接口失败时保留主流程可运行，并提示使用备用数据

## 一键 Docker 运行

```bash
docker build -t gold-predictor .
docker run --rm -p 8000:8000 gold-predictor
```

打开：

```text
http://127.0.0.1:8000
```

也可以使用 Docker Compose：

```bash
docker compose up --build
```

## Python 本地运行

```bash
cd gold_predictor
python web_app.py --host 0.0.0.0 --port 8000
```

命令行报告：

```bash
cd gold_predictor
python main.py
```

## 云部署

### Render

仓库中已包含 `render.yaml` 和 `Dockerfile`。把本仓库推送到 GitHub 后，在 Render 里选择 Blueprint 或 Docker Web Service 即可。

健康检查地址：

```text
/health
```

### Railway / Fly.io / VPS

使用 Dockerfile 部署即可。服务监听环境变量：

```text
HOST=0.0.0.0
PORT=8000
```

## 项目结构

```text
.
├── Dockerfile
├── docker-compose.yml
├── render.yaml
├── Procfile
├── README.md
├── LICENSE
└── gold_predictor/
    ├── web_app.py
    ├── main.py
    ├── requirements.txt
    ├── static/
    │   ├── index.html
    │   ├── app.js
    │   └── styles.css
    └── modules/
        ├── market_data.py
        ├── news_collector.py
        ├── sentiment_analyzer.py
        ├── technical_indicators.py
        ├── predictor.py
        ├── pipeline.py
        └── report_generator.py
```

## 数据源

- 新闻：Google News RSS
- 黄金、美元指数、美债收益率、原油、白银、USD/CNY：Yahoo Finance chart 接口
- CPI：FRED CSV

如果接口不可用，系统会使用内置备用样例保证服务不崩溃。页面会提示“含备用数据”，历史曲线也会避免把备用样例误画成真实历史行情。

## 模型说明

综合评分范围为 `-1` 到 `1`：

- `> 0.2`：看涨黄金
- `< -0.2`：看跌黄金
- `-0.2` 到 `0.2`：震荡

模型因子：

- 技术面：MA5、MA10、MA20、MA50、MA60、RSI、MACD、布林带、ATR、动量、回撤
- 宏观面：美元指数、美债收益率、CPI、原油
- 新闻面：黄金、美元、美债、通胀、地缘政治、央行购金等关键词
- 跨资产：白银、金银比、原油联动
- 避险因子：战争、金融风险、地缘政治冲突等新闻密度

预测曲线使用“方向评分 + 历史收益率波动 + ATR 约束 + 蒙特卡洛模拟”生成，不使用固定斜率直线。

## 环境变量

当前版本无需 API Key。

```text
HOST=0.0.0.0
PORT=8000
```

未来接入 OpenAI API 或本地大模型时，可使用：

```text
OPENAI_API_KEY=
GOLD_PREDICTOR_USE_LLM=1
```

## 开源发布建议

1. 在 GitHub 新建仓库。
2. 把本项目根目录推送上去。
3. 确认 `README.md`、`LICENSE`、`Dockerfile`、`.gitignore` 已在仓库根目录。
4. 在 Releases 或 README 中再次声明：预测结果仅供研究，不构成投资建议。

