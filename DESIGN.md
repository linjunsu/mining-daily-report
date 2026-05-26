# 矿权日报 Agent 设计文档

## 1. 题目理解

本项目需要在 24 小时内基于 MCP（Model Context Protocol）协议实现一个 CLI 端的“矿权日报 Agent”。系统必须由至少 3 个 MCP server 和 1 个 Agent client 组成，Agent 输入自然语言需求，例如：

```text
给我生成一份关于 Pilbara 锂矿的今日简报
```

系统输出一份 Markdown 简报，内容必须包含：

- 新闻摘要
- 储量或资源量数据
- 价格走势
- 风险提示
- 引用源链接

题目明确要求的 MCP server 和工具如下：

| MCP server | 必须工具 | 作用 |
| --- | --- | --- |
| `mining-news-mcp` | `search(query, days)`, `fetch_article(url)` | 新闻聚合与正文抓取 |
| `mineral-pdf-mcp` | `extract_resources(pdf_url)` | 从矿业技术报告或公告 PDF 中提取 NI 43-101 资源量信息 |
| `lme-price-mcp` | `get_price(commodity, date)`, `get_trend(commodity, days)` | 查询金属或矿产品价格行情 |

除工具服务外，还需要交付：

- 1 个 Agent client，用于编排 MCP tools 并生成 Markdown 简报
- `mcp-config.json`，可接入 Claude Desktop 或 Cursor 验证
- `RUN.md`，保证评审者可以在 5 分钟内启动，包含一条 `docker-compose` 命令

本设计只聚焦这个题目，不扩展成通用新闻系统、通用投研平台、Web 后台或复杂多用户服务。

## 2. 设计目标

### 2.1 核心目标

1. **可运行**：评审者拉取项目后，可以通过 `docker-compose up` 启动全部 MCP server，并通过 CLI 生成一份示例日报。
2. **协议正确**：三个数据能力必须以 MCP server 形式暴露，Agent client 通过 MCP client 调用工具，而不是直接在主流程里写死所有逻辑。
3. **结果可信**：日报中每一类结论都要保留来源链接或数据来源说明，不能只输出无引用的自然语言总结。
4. **结构清晰**：新闻、PDF 资源量、行情价格、风险提示四部分在代码和文档中都要有明确边界。
5. **适合 24h 交付**：优先实现稳定的最小闭环，复杂数据源使用可替换 provider，避免被付费 API、网页反爬或 PDF 表格复杂度卡死。

### 2.2 非目标

以下内容不属于本项目第一版范围：

- 不做 Web UI。
- 不做用户登录、任务队列、权限系统。
- 不做完整矿业知识图谱。
- 不保证所有 NI 43-101 PDF 都能完美结构化解析。
- 不直接依赖必须付费才能访问的行情源作为默认运行路径。
- 不把 Agent 做成完全开放的聊天机器人；第一版以“生成矿权日报”为主流程。

## 3. 总体架构

系统由四个主要进程组成：

```text
用户命令
  |
  v
CLI Agent client
  |
  |-- MCP stdio/http client --> mining-news-mcp
  |                         |-- search(query, days)
  |                         `-- fetch_article(url)
  |
  |-- MCP stdio/http client --> mineral-pdf-mcp
  |                         `-- extract_resources(pdf_url)
  |
  `-- MCP stdio/http client --> lme-price-mcp
                            |-- get_price(commodity, date)
                            `-- get_trend(commodity, days)
```

推荐使用 Python 实现全部组件：

- MCP server：Python MCP SDK / FastMCP
- Agent client：Python CLI
- Agent 编排：优先使用 LangGraph；若时间不足，使用自写确定性 workflow + LLM 汇总
- CLI 框架：Typer
- HTTP 请求：httpx
- PDF 解析：PyMuPDF 或 pdfplumber
- Markdown 生成：模板 + LLM 总结

这种架构的重点是：**MCP server 负责把外部数据变成结构化工具结果，Agent client 负责决定调用顺序和生成最终日报。**

## 4. 推荐目录结构

```text
.
├─ agent/
│  ├─ __init__.py
│  ├─ cli.py
│  ├─ workflow.py
│  ├─ prompts.py
│  ├─ mcp_client.py
│  └─ report_renderer.py
├─ servers/
│  ├─ mining_news_mcp/
│  │  ├─ __init__.py
│  │  ├─ server.py
│  │  ├─ providers.py
│  │  └─ schemas.py
│  ├─ mineral_pdf_mcp/
│  │  ├─ __init__.py
│  │  ├─ server.py
│  │  ├─ extractor.py
│  │  └─ schemas.py
│  └─ lme_price_mcp/
│     ├─ __init__.py
│     ├─ server.py
│     ├─ providers.py
│     └─ schemas.py
├─ examples/
│  ├─ pilbara-input.txt
│  └─ pilbara-report.md
├─ tests/
│  ├─ test_news_mcp.py
│  ├─ test_pdf_extractor.py
│  ├─ test_price_mcp.py
│  └─ test_agent_workflow.py
├─ mcp-config.json
├─ docker-compose.yml
├─ Dockerfile
├─ pyproject.toml
├─ RUN.md
└─ DESIGN.md
```

## 5. MCP Server 设计

### 5.1 `mining-news-mcp`

#### 5.1.1 职责

`mining-news-mcp` 负责围绕指定矿业主题检索相关新闻，并在需要时抓取文章正文。它不负责生成最终摘要，只返回结构化新闻数据。

#### 5.1.2 工具一：`search(query, days)`

输入：

```json
{
  "query": "Pilbara lithium mine",
  "days": 1
}
```

输出：

```json
{
  "query": "Pilbara lithium mine",
  "days": 1,
  "items": [
    {
      "title": "Pilbara Minerals announces ...",
      "url": "https://example.com/article",
      "source": "Example News",
      "published_at": "2026-05-26T08:30:00Z",
      "snippet": "Short search result summary...",
      "relevance_score": 0.82
    }
  ]
}
```

实现策略：

1. 默认 provider 使用公开搜索 API 或可配置新闻 API。
2. 若没有 API key，则使用 mock fixture 或可访问的公开 RSS/搜索结果作为 fallback。
3. 搜索结果最多返回 5 到 8 条，避免 Agent 上下文过长。
4. 对结果按相关性和发布时间排序。

配置项：

```env
NEWS_PROVIDER=mock|tavily|newsapi|serpapi
NEWS_API_KEY=...
NEWS_MAX_RESULTS=8
```

失败处理：

- 搜索 API 超时：返回空 `items`，并在 `warnings` 中说明。
- API key 缺失：自动切换到 `mock` provider，保证 demo 可运行。
- 搜索结果无关：保留低分结果，但标记 `relevance_score`。

#### 5.1.3 工具二：`fetch_article(url)`

输入：

```json
{
  "url": "https://example.com/article"
}
```

输出：

```json
{
  "url": "https://example.com/article",
  "title": "Article title",
  "source": "Example News",
  "published_at": "2026-05-26T08:30:00Z",
  "author": "Reporter Name",
  "text": "Cleaned article body text...",
  "summary_hint": "Optional short extract...",
  "warnings": []
}
```

实现策略：

1. 使用 `httpx` 下载网页。
2. 使用正文提取库或简单 HTML 清洗提取正文。
3. 限制正文长度，例如最多 6000 字符，避免 Agent 上下文爆炸。
4. 保留 URL、标题、发布时间和来源字段，用于最终引用。

失败处理：

- 403 或反爬：返回标题、URL 和错误说明，不让主流程崩溃。
- 正文为空：返回搜索摘要作为 fallback。
- URL 非法：返回 MCP tool error，Agent 在报告中忽略该条。

### 5.2 `mineral-pdf-mcp`

#### 5.2.1 职责

`mineral-pdf-mcp` 负责从矿业 PDF 中提取资源量或储量相关信息，重点关注 NI 43-101 风格的：

- Measured
- Indicated
- Inferred
- Proven
- Probable
- Mineral Resource
- Mineral Reserve
- grade
- tonnage
- contained metal / contained Li2O

题目特别要求提取 `Indicated` 和 `Inferred` 储量或资源量，因此第一版优先保证这两个类别。

#### 5.2.2 工具：`extract_resources(pdf_url)`

输入：

```json
{
  "pdf_url": "https://example.com/technical-report.pdf"
}
```

输出：

```json
{
  "pdf_url": "https://example.com/technical-report.pdf",
  "document_title": "Pilgangoora Operation Mineral Resource Statement",
  "detected_standard": "NI 43-101 or unknown",
  "resources": [
    {
      "project": "Pilgangoora",
      "category": "Indicated",
      "ore_tonnage": 123.4,
      "ore_tonnage_unit": "Mt",
      "grade": 1.12,
      "grade_unit": "% Li2O",
      "contained": 1.38,
      "contained_unit": "Mt Li2O",
      "page": 42,
      "confidence": 0.78,
      "source_text": "Short extracted sentence or table row"
    },
    {
      "project": "Pilgangoora",
      "category": "Inferred",
      "ore_tonnage": 56.7,
      "ore_tonnage_unit": "Mt",
      "grade": 0.98,
      "grade_unit": "% Li2O",
      "contained": 0.56,
      "contained_unit": "Mt Li2O",
      "page": 42,
      "confidence": 0.72,
      "source_text": "Short extracted sentence or table row"
    }
  ],
  "warnings": []
}
```

实现策略：

1. 下载 PDF 到临时目录。
2. 使用 PyMuPDF 或 pdfplumber 提取每页文本。
3. 先用关键词定位候选页：
   - `Indicated`
   - `Inferred`
   - `Mineral Resource`
   - `Resource Statement`
   - `Li2O`
   - `Pilgangoora`
4. 对候选页执行规则解析：
   - 优先解析表格行。
   - 表格解析失败时，用正则从文本段落中提取数字和单位。
5. 输出结构化资源量数组，并记录页码、置信度和原始片段。

置信度规则：

| 条件 | 分数影响 |
| --- | --- |
| 同一行出现 `Indicated` 或 `Inferred` | 高 |
| 同一行出现 tonnage、grade、contained 三类数值 | 高 |
| 页附近出现 `Mineral Resource` | 中 |
| 单位明确为 `Mt`、`% Li2O` | 中 |
| 仅从自然段落中推断 | 低 |

失败处理：

- PDF 下载失败：返回错误，Agent 在报告中说明“未能自动读取技术报告”。
- PDF 可下载但不可解析：返回空 `resources` 和 warning。
- 只能提取部分字段：保留已提取字段，缺失字段为 `null`。
- 无法确认 NI 43-101：`detected_standard` 返回 `unknown`，不伪造标准。

重要边界：

第一版不承诺完整解析所有矿业 PDF。核心是能对示例 PDF 或公开技术报告稳定提取 `Indicated` / `Inferred`，并在无法确认时透明说明。

### 5.3 `lme-price-mcp`

#### 5.3.1 职责

`lme-price-mcp` 负责提供金属或矿产品价格点位和一段时间内的走势数据。题目写的是 LME price，但锂相关价格并不总是能通过免费 LME 接口直接获取，因此需要 provider 抽象，保证 demo 可运行。

#### 5.3.2 工具一：`get_price(commodity, date)`

输入：

```json
{
  "commodity": "lithium",
  "date": "2026-05-26"
}
```

输出：

```json
{
  "commodity": "lithium",
  "date": "2026-05-26",
  "price": 13250.0,
  "currency": "USD",
  "unit": "per tonne",
  "source": "mock",
  "source_url": "https://example.com/price-source",
  "as_of": "2026-05-26T00:00:00Z",
  "warnings": []
}
```

#### 5.3.3 工具二：`get_trend(commodity, days)`

输入：

```json
{
  "commodity": "lithium",
  "days": 30
}
```

输出：

```json
{
  "commodity": "lithium",
  "days": 30,
  "points": [
    {
      "date": "2026-04-27",
      "price": 12900.0
    },
    {
      "date": "2026-05-26",
      "price": 13250.0
    }
  ],
  "change_abs": 350.0,
  "change_pct": 2.71,
  "trend_label": "up",
  "currency": "USD",
  "unit": "per tonne",
  "source": "mock",
  "source_url": "https://example.com/price-source",
  "warnings": []
}
```

实现策略：

1. `mock` provider 作为默认 provider，提供稳定的示例数据，保证离线或无 key 状态可演示。
2. `public` provider 可接第三方公开行情接口。
3. `lme` provider 预留给 LME 官方或授权数据源。
4. `commodity` 支持别名映射：
   - `lithium`
   - `lithium carbonate`
   - `spodumene`
   - `copper`
   - `nickel`
5. 如果用户请求锂矿，但没有可靠锂价，则返回锂相关 proxy 数据并在 warning 中说明。

失败处理：

- 指定日期无交易数据：向前查找最近一个可用日期。
- 商品不支持：返回 MCP tool error，并列出支持商品。
- 数据源不可用：降级到 mock provider，并在输出中写清楚。

## 6. Agent Client 设计

### 6.1 职责

Agent client 是 CLI 入口，负责：

1. 接收用户自然语言输入。
2. 解析主题、时间范围、商品类型和项目名称。
3. 连接三个 MCP server。
4. 编排工具调用。
5. 合并新闻、资源量、价格和风险信息。
6. 生成 Markdown 简报。
7. 输出到终端或文件。

Agent client 不直接实现新闻搜索、PDF 解析或价格查询。这些能力必须通过 MCP tools 调用。

### 6.2 CLI 形式

基础命令：

```bash
python -m agent.cli "给我生成一份关于 Pilbara 锂矿的今日简报"
```

推荐支持的参数：

```bash
python -m agent.cli \
  "给我生成一份关于 Pilbara 锂矿的今日简报" \
  --days 1 \
  --trend-days 30 \
  --out reports/pilbara-lithium-2026-05-26.md \
  --format markdown
```

参数说明：

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `prompt` | 必填 | 用户自然语言需求 |
| `--days` | `1` | 新闻搜索天数 |
| `--trend-days` | `30` | 价格走势窗口 |
| `--out` | 空 | 若提供则写入文件，否则输出到 stdout |
| `--commodity` | 自动推断 | 手动指定商品，例如 `lithium` |
| `--pdf-url` | 自动发现或示例 PDF | 手动指定技术报告 PDF |
| `--dry-run` | `false` | 只展示将调用哪些工具，不生成日报 |

### 6.3 Agent 编排方式

推荐采用“确定性工作流 + LLM 写作”的方式，而不是完全开放式 ReAct。

原因：

- 题目输出结构固定。
- 三个 MCP server 的职责固定。
- 评审更看重可复现和可运行。
- 完全开放 ReAct 容易因为工具选择不稳定导致 demo 失败。

主流程如下：

```text
1. parse_user_intent(prompt)
   -> topic, project, commodity, news_days, trend_days

2. mining-news-mcp.search(query, days)
   -> news_items

3. mining-news-mcp.fetch_article(url) for top N
   -> article_texts

4. resolve_pdf_url(topic, news_items, optional user pdf_url)
   -> pdf_url

5. mineral-pdf-mcp.extract_resources(pdf_url)
   -> resource_data

6. lme-price-mcp.get_price(commodity, today)
   -> spot_price

7. lme-price-mcp.get_trend(commodity, trend_days)
   -> trend_data

8. generate_report(...)
   -> markdown
```

### 6.4 意图解析

对输入：

```text
给我生成一份关于 Pilbara 锂矿的今日简报
```

解析结果示例：

```json
{
  "topic": "Pilbara 锂矿",
  "project_keywords": ["Pilbara", "Pilgangoora", "lithium"],
  "company_keywords": ["Pilbara Minerals"],
  "commodity": "lithium",
  "news_query": "Pilbara Minerals Pilgangoora lithium mine",
  "news_days": 1,
  "trend_days": 30
}
```

实现上可用两层策略：

1. 规则优先：如果包含“锂矿”，commodity 设为 `lithium`。
2. LLM 补充：对复杂输入提取项目、地区、公司和商品。

### 6.5 PDF URL 获取策略

题目没有要求专门实现 PDF 搜索 MCP server，因此第一版不新增第四个 server。PDF 来源按如下优先级确定：

1. 用户通过 `--pdf-url` 显式传入。
2. 从新闻结果中寻找 PDF 链接。
3. 根据项目关键词从内置示例映射中选择公开报告 URL。
4. 找不到时，跳过 PDF 解析，并在报告中说明“未找到可解析的技术报告 PDF”。

内置示例映射可以包含：

```json
{
  "pilbara lithium": {
    "project": "Pilgangoora",
    "company": "Pilbara Minerals",
    "pdf_url": "https://example.com/pilgangoora-resource-report.pdf"
  }
}
```

注意：示例映射只是为了 5 分钟 demo 稳定，不应伪装成实时搜索结果。报告中必须显示实际使用的 PDF 链接。

## 7. Markdown 报告设计

最终输出 Markdown 固定结构如下：

```md
# Pilbara 锂矿今日简报

生成时间：2026-05-26
主题：Pilbara 锂矿
数据窗口：新闻 1 天，价格走势 30 天

## 1. 摘要

- ...
- ...
- ...

## 2. 新闻动态

### 2.1 新闻标题

简要说明新闻事件、涉及公司、项目、时间和潜在影响。

来源：[Source Name](https://example.com/article)

## 3. 资源量 / 储量信息

| 项目 | 分类 | 矿石量 | 品位 | 含量 | 页码 | 置信度 |
| --- | --- | --- | --- | --- | --- | --- |
| Pilgangoora | Indicated | 123.4 Mt | 1.12% Li2O | 1.38 Mt Li2O | 42 | 0.78 |
| Pilgangoora | Inferred | 56.7 Mt | 0.98% Li2O | 0.56 Mt Li2O | 42 | 0.72 |

PDF 来源：[Technical Report](https://example.com/report.pdf)

## 4. 价格走势

- 当前价格：13250 USD / tonne
- 30 日变化：+2.71%
- 趋势判断：上行

数据来源：[Price Source](https://example.com/price-source)

## 5. 风险提示

- 数据源风险：...
- 价格风险：...
- 项目执行风险：...
- 政策和审批风险：...
- 资源量不确定性：...

## 6. 引用来源

1. [News title](https://example.com/article)
2. [Technical report](https://example.com/report.pdf)
3. [Price source](https://example.com/price-source)
```

报告生成原则：

1. 所有数据型结论必须有来源。
2. 无法确认的信息不能写成确定事实。
3. PDF 解析失败时，不删除该章节，而是写明失败原因。
4. mock 数据必须明确标注为 mock，不能混作真实行情。
5. 风险提示必须根据新闻、资源量和价格共同生成，不能只有模板空话。

## 8. LLM 使用边界

LLM 适合做：

- 用户意图解析补充
- 多篇新闻摘要
- 风险提示归纳
- Markdown 语言组织

LLM 不应该做：

- 编造价格
- 编造资源量
- 编造 PDF 页码
- 编造引用链接
- 在工具失败时假装成功

Agent 传给 LLM 的上下文必须是结构化数据，例如：

```json
{
  "intent": {},
  "news": [],
  "resources": [],
  "price": {},
  "trend": {},
  "warnings": []
}
```

提示词中必须强调：

- 只能基于提供的数据生成报告。
- 不足信息写入“数据限制”或“风险提示”。
- 引用链接只能使用输入中存在的 URL。
- 输出必须为 Markdown。

## 9. `mcp-config.json` 设计

`mcp-config.json` 用于 Claude Desktop 或 Cursor 验证。推荐结构：

```json
{
  "mcpServers": {
    "mining-news-mcp": {
      "command": "python",
      "args": ["-m", "servers.mining_news_mcp.server"],
      "env": {
        "NEWS_PROVIDER": "mock"
      }
    },
    "mineral-pdf-mcp": {
      "command": "python",
      "args": ["-m", "servers.mineral_pdf_mcp.server"]
    },
    "lme-price-mcp": {
      "command": "python",
      "args": ["-m", "servers.lme_price_mcp.server"],
      "env": {
        "PRICE_PROVIDER": "mock"
      }
    }
  }
}
```

如果 Docker 环境中运行，也可以改成：

```json
{
  "mcpServers": {
    "mining-news-mcp": {
      "command": "docker",
      "args": ["compose", "exec", "-T", "app", "python", "-m", "servers.mining_news_mcp.server"]
    },
    "mineral-pdf-mcp": {
      "command": "docker",
      "args": ["compose", "exec", "-T", "app", "python", "-m", "servers.mineral_pdf_mcp.server"]
    },
    "lme-price-mcp": {
      "command": "docker",
      "args": ["compose", "exec", "-T", "app", "python", "-m", "servers.lme_price_mcp.server"]
    }
  }
}
```

第一版建议优先支持本地 Python stdio 方式，因为 Claude Desktop 和 Cursor 验证更直接。

## 10. Docker 与运行设计

### 10.1 `docker-compose.yml`

题目要求 `RUN.md` 中包含一条 `docker-compose` 命令。推荐设计为单容器模式：

```text
docker-compose up --build
```

容器启动后执行健康检查或保持服务可用。因为 MCP stdio server 通常是由 client 拉起，而不是像 HTTP server 一样长期监听端口，所以 Docker 方案可以提供两个路径：

1. `docker-compose run --rm app python -m agent.cli "..."`
2. `docker-compose run --rm app python -m servers.xxx.server` 用于单独验证 MCP server

`RUN.md` 中给出最短验证命令：

```bash
docker-compose run --rm app python -m agent.cli "给我生成一份关于 Pilbara 锂矿的今日简报"
```

### 10.2 5 分钟启动要求

为了满足 5 分钟内跑起来：

1. 默认使用 mock provider。
2. 不要求用户配置 API key。
3. 示例 PDF 可以使用本地 fixture 或稳定公开 URL。
4. 输出示例报告到 stdout。
5. `RUN.md` 明确写出预期输出位置。

## 11. 数据源策略

### 11.1 新闻数据

优先级：

1. 配置了 API key 时使用真实新闻搜索 provider。
2. 未配置时使用 mock provider。
3. mock 数据必须模拟真实结构，包括标题、来源、发布时间、URL 和摘要。

### 11.2 PDF 数据

优先级：

1. 用户传入 PDF URL。
2. 从新闻链接中发现 PDF。
3. 内置示例映射。
4. 无 PDF 时报告缺口。

PDF 解析结果应尽量结构化，但必须保留 `source_text` 和 `page`，便于人工核对。

### 11.3 价格数据

优先级：

1. 配置了官方或第三方行情 provider 时使用真实数据。
2. 未配置时使用 mock provider。
3. 如果商品为锂但 provider 不支持锂价，应返回明确 warning。

价格输出必须包含：

- 商品
- 日期
- 价格
- 币种
- 单位
- 数据源
- 来源链接或 provider 名称

## 12. 错误处理设计

Agent 不应因为某个数据源失败而整体失败。推荐错误等级如下：

| 等级 | 场景 | 处理 |
| --- | --- | --- |
| fatal | 三个 MCP server 均不可用 | CLI 返回非 0 状态码 |
| partial | 某一个 MCP server 不可用 | 继续生成报告，写入数据缺口 |
| warning | 数据缺少字段或 provider 降级 | 报告中写入说明 |
| ignored | 单篇新闻抓取失败 | 跳过该新闻或使用搜索摘要 |

最终报告需要包含“数据限制”或在风险提示中说明数据缺口，例如：

```md
数据限制：本次运行未能从 PDF 中自动确认 Inferred 资源量，报告未对该分类作确定性陈述。
```

## 13. 测试设计

### 13.1 单元测试

需要覆盖：

- `mining-news-mcp.search` 在 mock provider 下返回结构正确的新闻列表。
- `mining-news-mcp.fetch_article` 能返回正文或 fallback 摘要。
- `mineral-pdf-mcp.extract_resources` 能从 fixture PDF 或 fixture 文本中提取 `Indicated` 和 `Inferred`。
- `lme-price-mcp.get_price` 返回指定日期价格。
- `lme-price-mcp.get_trend` 正确计算涨跌幅。
- Agent workflow 在 mock 数据下能生成包含四个核心章节的 Markdown。

### 13.2 集成测试

需要覆盖：

```bash
python -m agent.cli "给我生成一份关于 Pilbara 锂矿的今日简报"
```

断言输出包含：

- `# Pilbara 锂矿今日简报`
- `新闻`
- `资源量`
- `价格走势`
- `风险提示`
- 至少 3 个引用链接或数据来源说明

### 13.3 MCP 配置验证

需要人工或脚本验证：

- `mcp-config.json` 能被 Claude Desktop / Cursor 识别。
- 三个 server 的工具名与题目一致。
- 工具参数名与题目一致：
  - `search(query, days)`
  - `fetch_article(url)`
  - `extract_resources(pdf_url)`
  - `get_price(commodity, date)`
  - `get_trend(commodity, days)`

## 14. 开发顺序

建议按下面顺序实现，避免最后只有 server 没有完整 demo：

1. 创建项目结构、`pyproject.toml`、Dockerfile、`docker-compose.yml`。
2. 实现三个 MCP server 的 mock provider。
3. 实现 CLI Agent，用 mock provider 跑通完整日报。
4. 实现 PDF 文本解析和 fixture 测试。
5. 接入真实或半真实新闻 provider。
6. 接入可选价格 provider。
7. 完成 `mcp-config.json`。
8. 完成 `RUN.md`。
9. 生成 `examples/pilbara-report.md`。
10. 做 5 分钟冷启动验证。

这个顺序的关键是先跑通端到端，再逐步提高数据真实性。

## 15. 验收标准

项目完成时，评审者应能执行：

```bash
docker-compose run --rm app python -m agent.cli "给我生成一份关于 Pilbara 锂矿的今日简报"
```

并得到一份 Markdown 简报。该简报必须满足：

1. 包含新闻摘要。
2. 包含 `Indicated` / `Inferred` 资源量信息，或明确说明未能从 PDF 自动确认。
3. 包含价格当前值和一段时间走势。
4. 包含风险提示。
5. 包含引用源链接。
6. 明确标注 mock 或 fallback 数据。

代码层面必须满足：

1. 存在 3 个 MCP server。
2. 每个 MCP server 暴露题目要求的工具。
3. 存在 1 个 CLI Agent client。
4. 存在 `mcp-config.json`。
5. 存在 `RUN.md`。
6. `RUN.md` 中有一条可直接运行的 `docker-compose` 命令。

## 16. 主要风险与应对

| 风险 | 影响 | 应对 |
| --- | --- | --- |
| LME 或真实价格 API 不开放 | 价格工具无法稳定运行 | 默认 mock provider，真实 provider 可配置 |
| PDF 表格复杂 | 资源量提取失败 | 使用 fixture 保证示例可跑，失败时透明说明 |
| 新闻网页反爬 | 正文抓取失败 | 使用搜索摘要 fallback |
| Agent 自由调用不稳定 | demo 输出不可控 | 使用确定性 workflow |
| 24h 时间紧 | 功能做不完 | 优先完成端到端和题目交付项 |

## 17. 参考资料

- MCP 官方文档：https://modelcontextprotocol.io/docs
- MCP Python SDK：https://github.com/modelcontextprotocol/python-sdk
- MCP TypeScript SDK：https://github.com/modelcontextprotocol/typescript-sdk
- LangGraph 文档：https://langchain-ai.github.io/langgraph/
- LangChain MCP Adapters：https://github.com/langchain-ai/langchain-mcp-adapters
- Claude Desktop MCP 快速开始：https://modelcontextprotocol.io/quickstart/user
- LME 市场数据：https://www.lme.com/en/Market-data
- PyMuPDF 文档：https://pymupdf.readthedocs.io/
- pdfplumber 项目：https://github.com/jsvine/pdfplumber

