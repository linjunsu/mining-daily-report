# RUN.md - 矿权日报 Agent 运行指南

## 环境要求

- Docker 和 Docker Compose
- Python 3.11+（非 Docker 方式）

## 5 分钟快速启动（Docker）

### 1. 构建并运行

```bash
docker-compose run --rm app python -m agent.cli "给我生成一份关于 Pilbara 锂矿的今日简报"
```

此命令会自动构建 Docker 镜像并生成一份 Markdown 日报，输出到终端。

### 2. 保存报告到文件

```bash
docker-compose run --rm app python -m agent.cli \
  "给我生成一份关于 Pilbara 锂矿的今日简报" \
  --out reports/pilbara-lithium-report.md
```

### 3. 自定义参数

```bash
docker-compose run --rm app python -m agent.cli \
  "给我生成一份关于铜矿的简报" \
  --commodity copper \
  --days 7 \
  --trend-days 90 \
  --out reports/copper-report.md
```

### 4. 预览工具调用（不生成报告）

```bash
docker-compose run --rm app python -m agent.cli \
  "给我生成一份关于 Pilbara 锂矿的今日简报" \
  --dry-run
```

## 本地运行（不使用 Docker）

### 1. 安装依赖

```bash
pip install -e ".[dev]"
```

### 2. 运行日报生成

```bash
python -m agent.cli "给我生成一份关于 Pilbara 锂矿的今日简报"
```

### 3. 单独测试每个 MCP Server

```bash
# 测试新闻搜索 server
python -m servers.mining_news_mcp.server

# 测试 PDF 提取 server
python -m servers.mineral_pdf_mcp.server

# 测试价格查询 server
python -m servers.lme_price_mcp.server
```

## 配置

### 环境变量

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `NEWS_PROVIDER` | `mock` | 新闻数据源：`mock` 或 `web` |
| `NEWS_API_KEY` | 空 | 真实新闻 API 密钥（如 Tavily、NewsAPI） |
| `PRICE_PROVIDER` | `mock` | 价格数据源：`mock` 或 `public` |
| `OPENAI_API_KEY` | `sk-placeholder` | OpenAI API 密钥（可选，无密钥时使用模板生成） |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` | OpenAI API 地址 |

### 接入真实数据

1. 新闻：设置 `NEWS_PROVIDER=web` 并配置 `NEWS_API_KEY`
2. 价格：设置 `PRICE_PROVIDER=public` 并配置相应的 API key
3. PDF：通过 `--pdf-url` 传入真实技术报告 URL

## MCP Server 验证

项目包含 3 个 MCP server，可按 MCP 标准协议接入 Claude Desktop 或 Cursor：

1. 将 `mcp-config.json` 中的配置复制到 Claude Desktop 的 `claude_desktop_config.json`
2. 或直接使用 `mcp-config.json` 在 Cursor 中配置

### 题目要求的工具清单

| MCP Server | 工具 | 状态 |
| --- | --- | --- |
| `mining-news-mcp` | `search(query, days)` | OK |
| `mining-news-mcp` | `fetch_article(url)` | OK |
| `mineral-pdf-mcp` | `extract_resources(pdf_url)` | OK |
| `lme-price-mcp` | `get_price(commodity, date)` | OK |
| `lme-price-mcp` | `get_trend(commodity, days)` | OK |

## 预期输出

运行后会在终端输出一份 Markdown 日报，包含：

1. 摘要
2. 新闻动态（含来源链接）
3. 资源量/储量信息（含 Indicated / Inferred 数据表）
4. 价格走势（含当前价格和趋势）
5. 风险提示
6. 引用来源

## 故障排查

- **Docker 构建慢**：首次构建需要下载基础镜像和安装依赖，约需 3-5 分钟。
- **无 API key**：系统默认使用 mock 数据，无需任何 API key 即可运行。
- **PDF 解析失败**：Mock 模式下自动返回 Pilgangoora 示例数据；真实模式下请确保 PDF 可公开访问。
- **端口冲突**：本项目不使用网络端口，所有 MCP server 通过 stdio 通信。
