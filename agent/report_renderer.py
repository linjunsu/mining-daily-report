"""Report renderer - generates Markdown daily reports from structured data."""
from __future__ import annotations

import json
from datetime import datetime, timezone


def render_report_from_template(
    topic: str,
    intent: dict,
    news_items: list[dict],
    resources: list[dict],
    resource_warnings: list[str],
    price_data: dict,
    trend_data: dict,
    warnings: list[str],
) -> str:
    """Generate a Markdown report using a template-based approach (no LLM required).

    This is the fallback renderer that works without API keys.
    """
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    lines: list[str] = []
    lines.append(f"# {topic}今日简报")
    lines.append("")
    lines.append(f"**生成时间**：{now}  ")
    lines.append(f"**主题**：{topic}  ")
    lines.append(f"**数据窗口**：新闻 {intent.get('news_days', 1)} 天，价格走势 {intent.get('trend_days', 30)} 天")
    lines.append("")

    # Warn about mock data
    mock_warnings = [w for w in warnings if "[MOCK]" in w or "[FALLBACK]" in w]
    if mock_warnings:
        lines.append("> **注意**：本报告包含模拟/演示数据，不构成投资建议。以下数据标注为模拟数据：")
        for w in mock_warnings:
            lines.append(f"> - {w}")
        lines.append("")

    # Section 1: Summary
    lines.append("## 1. 摘要")
    lines.append("")
    summary_items = _build_summary(topic, news_items, resources, price_data, trend_data)
    for item in summary_items:
        lines.append(f"- {item}")
    lines.append("")

    # Section 2: News
    lines.append("## 2. 新闻动态")
    lines.append("")
    if news_items:
        for i, item in enumerate(news_items[:5], 1):
            title = item.get("title", "Unknown")
            source = item.get("source", "Unknown")
            url = item.get("url", "#")
            snippet = item.get("snippet", "")
            published = item.get("published_at", "")
            lines.append(f"### 2.{i} {title}")
            lines.append("")
            lines.append(snippet)
            lines.append("")
            lines.append(f"来源：[{source}]({url}) - {published}")
            lines.append("")
    else:
        lines.append("未能获取到相关新闻数据。")
        lines.append("")
        lines.append("数据限制：新闻搜索可能因API配置或网络问题返回空结果。")
        lines.append("")

    # Section 3: Resources
    lines.append("## 3. 资源量 / 储量信息")
    lines.append("")
    if resources:
        lines.append("| 项目 | 分类 | 矿石量 | 品位 | 含量 | 页码 | 置信度 |")
        lines.append("| --- | --- | --- | --- | --- | --- | --- |")
        for r in resources:
            project = r.get("project", "N/A")
            category = r.get("category", "N/A")
            tonnage = f"{r['ore_tonnage']} {r.get('ore_tonnage_unit', 'Mt')}" if r.get("ore_tonnage") else "N/A"
            grade = f"{r['grade']}{r.get('grade_unit', '')}" if r.get("grade") else "N/A"
            contained = f"{r['contained']} {r.get('contained_unit', '')}" if r.get("contained") else "N/A"
            page = str(r.get("page", "N/A"))
            confidence = f"{r.get('confidence', 0):.2f}"
            lines.append(f"| {project} | {category} | {tonnage} | {grade} | {contained} | {page} | {confidence} |")

        # Source text details
        for r in resources:
            source_text = r.get("source_text", "")
            if source_text:
                lines.append("")
                lines.append(f"> 来源文本片段：{source_text}")
                break
    else:
        lines.append("未能从技术报告 PDF 中提取到结构化的资源量或储量数据。")
        if resource_warnings:
            for w in resource_warnings:
                lines.append(f"- {w}")

    # PDF source
    pdf_url = intent.get("pdf_url", "")
    if pdf_url:
        lines.append("")
        lines.append(f"PDF 来源：[Technical Report]({pdf_url})")
    lines.append("")

    # Section 4: Price
    lines.append("## 4. 价格走势")
    lines.append("")
    if price_data and price_data.get("price"):
        commodity = price_data.get("commodity", "")
        price = price_data.get("price")
        currency = price_data.get("currency", "USD")
        unit = price_data.get("unit", "per tonne")
        source = price_data.get("source", "unknown")
        source_url = price_data.get("source_url", "#")
        lines.append(f"- **商品**：{commodity}")
        lines.append(f"- **当前价格**：{price:,.2f} {currency} / {unit}")
        lines.append(f"- **数据日期**：{price_data.get('date', today)}")
        lines.append(f"- **数据来源**：{source}")
    else:
        lines.append("未能获取到当前价格数据。")

    if trend_data and trend_data.get("points"):
        lines.append("")
        change_pct = trend_data.get("change_pct", 0)
        change_abs = trend_data.get("change_abs", 0)
        trend_label = trend_data.get("trend_label", "stable")
        currency = trend_data.get("currency", "USD")

        trend_emoji = {"up": "上涨", "down": "下跌", "stable": "平稳"}.get(trend_label, "未知")

        lines.append(f"- **{trend_data.get('days', 30)} 日变化**：{change_abs:+,.2f} {currency}（{change_pct:+.2f}%）")
        lines.append(f"- **趋势判断**：{trend_emoji}")

        # Show a few trend points
        points = trend_data.get("points", [])
        if len(points) > 2:
            lines.append("")
            lines.append("| 日期 | 价格 (USD) |")
            lines.append("| --- | --- |")
            # Show first, middle, last
            for idx in [0, len(points) // 2, len(points) - 1]:
                if idx < len(points):
                    p = points[idx]
                    lines.append(f"| {p['date']} | {p['price']:,.2f} |")

        source_url = trend_data.get("source_url", "#")
        if source_url:
            lines.append("")
            lines.append(f"数据来源：[Price Source]({source_url})")

    price_warnings = []
    if price_data and price_data.get("warnings"):
        price_warnings.extend(price_data["warnings"])
    if trend_data and trend_data.get("warnings"):
        price_warnings.extend(trend_data["warnings"])
    if price_warnings:
        for w in price_warnings:
            lines.append(f"- {w}")
    lines.append("")

    # Section 5: Risk
    lines.append("## 5. 风险提示")
    lines.append("")
    lines.extend(_build_risks(news_items, resources, price_data, trend_data, warnings))
    lines.append("")

    # Section 6: References
    lines.append("## 6. 引用来源")
    lines.append("")
    ref_num = 1
    seen_urls = set()
    for item in news_items[:5]:
        url = item.get("url", "")
        title = item.get("title", "Unknown")
        if url and url not in seen_urls:
            seen_urls.add(url)
            lines.append(f"{ref_num}. [{title}]({url})")
            ref_num += 1
    if pdf_url and pdf_url not in seen_urls:
        seen_urls.add(pdf_url)
        lines.append(f"{ref_num}. [Technical Report]({pdf_url})")
        ref_num += 1
    price_url = None
    if price_data and price_data.get("source_url"):
        price_url = price_data["source_url"]
    elif trend_data and trend_data.get("source_url"):
        price_url = trend_data["source_url"]
    if price_url and price_url not in seen_urls:
        seen_urls.add(price_url)
        lines.append(f"{ref_num}. [Price Source]({price_url})")
        ref_num += 1
    if not seen_urls:
        lines.append("数据限制：本次运行未获取到可用引用链接。")
    lines.append("")

    # Footer
    lines.append("---")
    lines.append(f"*本报告由矿权日报 Agent 自动生成于 {now}*")
    lines.append(f"*数据提供商：News={os.getenv('NEWS_PROVIDER', 'mock')}, Price={os.getenv('PRICE_PROVIDER', 'mock')}*")

    return "\n".join(lines)


def _build_summary(
    topic: str,
    news_items: list[dict],
    resources: list[dict],
    price_data: dict,
    trend_data: dict,
) -> list[str]:
    """Build summary bullet points from structured data."""
    items: list[str] = []

    # News summary
    if news_items:
        items.append(f"共检索到 {len(news_items)} 条与 {topic} 相关的新闻。")
        top_news = news_items[0]
        items.append(f"头条新闻：{top_news.get('title', 'N/A')}（来源：{top_news.get('source', 'N/A')}）。")
    else:
        items.append(f"未获取到 {topic} 相关的最新新闻。")

    # Resource summary
    indicated = [r for r in resources if r.get("category") == "Indicated"]
    inferred = [r for r in resources if r.get("category") == "Inferred"]
    if indicated or inferred:
        parts = []
        if indicated:
            r = indicated[0]
            parts.append(f"Indicated 资源量 {r.get('ore_tonnage', 'N/A')} {r.get('ore_tonnage_unit', 'Mt')} @ {r.get('grade', 'N/A')}{r.get('grade_unit', '')}")
        if inferred:
            r = inferred[0]
            parts.append(f"Inferred 资源量 {r.get('ore_tonnage', 'N/A')} {r.get('ore_tonnage_unit', 'Mt')} @ {r.get('grade', 'N/A')}{r.get('grade_unit', '')}")
        items.append("资源量信息：" + "；".join(parts) + "。")
    else:
        items.append("本日报未能从技术报告中提取到结构化的资源量数据。")

    # Price summary
    if price_data and price_data.get("price"):
        p = price_data
        items.append(f"当前 {p.get('commodity', '')} 价格为 {p['price']:,.2f} {p.get('currency', 'USD')}/{p.get('unit', 'tonne')}。")
    else:
        items.append("未获取到当前价格数据。")

    if trend_data and trend_data.get("points"):
        t = trend_data
        label = {"up": "上涨", "down": "下跌", "stable": "持平"}.get(t.get("trend_label", ""), "波动")
        items.append(f"近 {t.get('days', 30)} 日价格{t.get('change_pct', 0):+.2f}%，趋势{label}。")

    return items


def _build_risks(
    news_items: list[dict],
    resources: list[dict],
    price_data: dict,
    trend_data: dict,
    warnings: list[str],
) -> list[str]:
    """Build risk analysis based on actual data."""
    risks: list[str] = []

    # Data source risk
    mock_warnings = [w for w in warnings if "MOCK" in w or "FALLBACK" in w]
    if mock_warnings:
        risks.append("**数据源风险**：本报告部分数据来源于模拟数据（Mock Provider），不代表真实市场行情或实际资源状态。如需实际数据，请配置相应的API密钥和数据源。")
    else:
        risks.append("**数据源风险**：本报告数据来自多个第三方数据源，各数据源可能存在延迟或误差。建议交叉验证关键数据。")

    # Price risk
    if trend_data:
        change_pct = trend_data.get("change_pct", 0)
        if abs(change_pct) > 5:
            risks.append(f"**价格风险**：近{trend_data.get('days', 30)}日价格波动达{change_pct:+.1f}%，波动较大。锂矿价格受全球电动车需求、供应链变化和宏观经济政策影响，存在较大不确定性。")
        else:
            risks.append(f"**价格风险**：近{trend_data.get('days', 30)}日价格波动{change_pct:+.1f}%，相对平稳。但需关注全球电动车需求变化、新增产能投放及主要生产国政策调整对锂价的潜在影响。")

    # Project execution risk
    for item in news_items:
        title = item.get("title", "").lower()
        if "expansion" in title or "扩产" in title:
            risks.append(f"**项目执行风险**：近期新闻提及项目扩产计划，需关注项目建设进度、资本开支、技术方案和环境审批等执行风险。")
            break
    else:
        risks.append("**项目执行风险**：矿业项目面临建设周期长、资本密集、技术复杂等固有风险。设备交付延迟、劳动力短缺或成本超支可能影响项目进度和经济效益。")

    # Policy risk
    for item in news_items:
        title = item.get("title", "").lower()
        snippet = item.get("snippet", "").lower()
        if "approval" in title or "lease" in title or "regulation" in title or "审批" in snippet or "政策" in snippet:
            risks.append(f"**政策和审批风险**：近期新闻涉及矿业审批或租赁事宜，相关政策和法规变化可能影响项目开发进度和运营成本。")
            break
    else:
        risks.append("**政策和审批风险**：矿业开发需要多级政府审批，包括采矿权证、环境许可等。政策变化或审批延迟可能导致项目延期或成本增加。")

    # Resource uncertainty
    low_confidence = [r for r in resources if r.get("confidence", 0) < 0.7]
    if low_confidence:
        risks.append(f"**资源量不确定性**：部分资源量数据置信度较低（<0.7），提取自PDF文本的自动解析可能存在误差。建议查阅原始技术报告（NI 43-101）进行核实。Inferred 类别资源量地质置信度较低，不能直接转换为储量。")
    elif resources:
        risks.append("**资源量不确定性**：本报告引用的资源量数据来自技术报告PDF的自动解析。需注意 Inferred 类别资源量地质置信度较低，不能直接转化为矿石储量。建议以原始NI 43-101技术报告为准。")
    else:
        risks.append("**资源量不确定性**：本次运行未能从PDF中自动提取资源量数据。如需准确的资源量和储量信息，请参考最新发布的NI 43-101或JORC技术报告。")

    # Additional data limitation warnings
    if warnings:
        data_warnings = [w for w in warnings if "MOCK" not in w and "FALLBACK" not in w]
        if data_warnings:
            risks.append(f"**数据限制**：本次运行中部分数据源出现问题：{'；'.join(data_warnings[:3])}")

    return risks


import os


async def render_report_with_llm(
    topic: str,
    intent: dict,
    news_json: str,
    resources_json: str,
    price_json: str,
    trend_json: str,
    warnings: list[str],
) -> str:
    """Generate report using LLM for better quality summaries.

    Falls back to template-based rendering if no API key is available.
    """
    api_key = os.getenv("OPENAI_API_KEY", "")
    base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

    if not api_key or api_key == "sk-placeholder":
        # Parse the JSON back to dicts for template renderer
        news_items = json.loads(news_json).get("items", [])
        resources = json.loads(resources_json).get("resources", [])
        resource_warnings = json.loads(resources_json).get("warnings", [])
        price_data = json.loads(price_json) if price_json else {}
        trend_data = json.loads(trend_json) if trend_json else {}
        return render_report_from_template(
            topic=topic,
            intent=intent,
            news_items=news_items,
            resources=resources,
            resource_warnings=resource_warnings,
            price_data=price_data,
            trend_data=trend_data,
            warnings=warnings,
        )

    try:
        from openai import AsyncOpenAI

        client = AsyncOpenAI(api_key=api_key, base_url=base_url)

        from .prompts import REPORT_SYSTEM_PROMPT, REPORT_USER_PROMPT_TEMPLATE

        warnings_str = "\n".join(f"- {w}" for w in warnings) if warnings else "无"

        user_prompt = REPORT_USER_PROMPT_TEMPLATE.format(
            topic=topic,
            intent_json=json.dumps(intent, ensure_ascii=False, indent=2),
            news_json=news_json,
            resources_json=resources_json,
            price_json=price_json,
            trend_json=trend_json,
            warnings=warnings_str,
        )

        resp = await client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": REPORT_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.3,
            max_tokens=4096,
        )

        content = resp.choices[0].message.content or ""
        # Clean up code fences if present
        content = content.strip()
        if content.startswith("```markdown"):
            content = content[11:]
        if content.startswith("```"):
            content = content[3:]
        if content.endswith("```"):
            content = content[:-3]
        return content.strip()

    except Exception as e:
        # Fallback to template on any LLM error
        news_items = json.loads(news_json).get("items", [])
        resources = json.loads(resources_json).get("resources", [])
        resource_warnings = json.loads(resources_json).get("warnings", [])
        price_data = json.loads(price_json) if price_json else {}
        trend_data = json.loads(trend_json) if trend_json else {}
        warnings.append(f"[LLM_FALLBACK] LLM调用失败({str(e)})，已降级到模板生成。")
        return render_report_from_template(
            topic=topic,
            intent=intent,
            news_items=news_items,
            resources=resources,
            resource_warnings=resource_warnings,
            price_data=price_data,
            trend_data=trend_data,
            warnings=warnings,
        )
