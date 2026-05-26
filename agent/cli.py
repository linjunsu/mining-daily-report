"""CLI entry point for the Mining Daily Report Agent."""
from __future__ import annotations

import asyncio
from typing import Optional

import questionary
import typer

from . import config
from .workflow import run_workflow

app = typer.Typer(
    name="mining-daily-report",
    help="矿权日报 Agent - 基于 MCP 的矿业每日简报生成器",
)

_STYLE = questionary.Style([
    ("qmark", "fg:cyan bold"),
    ("question", "bold"),
    ("answer", "fg:yellow bold"),
    ("pointer", "fg:cyan bold"),
    ("highlighted", "fg:cyan bold"),
    ("selected", "fg:green"),
    ("separator", "fg:#666"),
    ("instruction", "fg:#888"),
    ("text", ""),
    ("disabled", "fg:#666 italic"),
])

_C = questionary.Choice
_S = questionary.Separator


@app.command()
def main(
    prompt: Optional[str] = typer.Argument(None, help="用户自然语言需求，例如：给我生成一份关于 Pilbara 锂矿的今日简报"),
    days: int = typer.Option(1, "--days", "-d", help="新闻搜索天数"),
    trend_days: int = typer.Option(30, "--trend-days", "-t", help="价格走势窗口（天）"),
    out: Optional[str] = typer.Option(None, "--out", "-o", help="输出文件路径，不指定则输出到 stdout"),
    commodity: Optional[str] = typer.Option(None, "--commodity", "-c", help="手动指定商品，例如 lithium"),
    pdf_url: Optional[str] = typer.Option(None, "--pdf-url", "-p", help="手动指定技术报告 PDF URL"),
    dry_run: bool = typer.Option(False, "--dry-run", help="只展示将调用哪些工具，不生成日报"),
):
    """生成矿权日报 Markdown 简报。

    不带参数时进入交互模式，带 prompt 时直接生成报告。
    """
    if prompt is None:
        interactive_main()
        return 0

    report = asyncio.run(run_workflow(
        prompt=prompt,
        days=days,
        trend_days=trend_days,
        commodity=commodity,
        pdf_url=pdf_url,
        out_path=out,
        dry_run=dry_run,
    ))

    if out:
        typer.echo(f"报告已保存到: {out}")
    else:
        typer.echo(report)

    return 0


# ── Main menu ──────────────────────────────────────────────

def interactive_main():
    """Menu-driven interactive mode."""
    while True:
        _print_banner()
        action = questionary.select(
            "选择操作:",
            choices=[
                _S("─" * 40),
                _C(title="生成日报", value="report"),
                _C(title="配置 API", value="config"),
                _C(title="查看示例报告", value="example"),
                _S("─" * 40),
                _C(title="退出", value="quit"),
            ],
            style=_STYLE,
        ).ask()

        if action is None or action == "quit":
            typer.echo("再见！")
            break

        if action == "report":
            _do_generate()
        elif action == "config":
            _do_config_menu()
        elif action == "example":
            _do_show_example()


def _print_banner():
    cfg = config.get_config()
    openai_set = bool(cfg.get("OPENAI_API_KEY") and cfg["OPENAI_API_KEY"] != "sk-placeholder")
    news_set = bool(cfg.get("NEWS_API_KEY"))
    llm_status = "LLM ✓" if openai_set else "LLM (模板)"
    news_status = "新闻 ✓" if news_set else "新闻 (Mock)"

    typer.echo()
    typer.echo("  ⛏  矿权日报 Agent")
    typer.echo(f"  ├  {llm_status}  │  {news_status}")
    typer.echo("  └  / 输入需求 → 自动生成 Markdown 简报")
    typer.echo()


# ── Generate report ───────────────────────────────────────

_CTX = {"days": 1, "trend_days": 30, "commodity": None, "out": None}


def _do_generate():
    """Prompt for a topic and generate the report."""
    topic = questionary.text(
        "请输入你的需求（例如：给我生成一份关于 Pilbara 锂矿的今日简报）:",
        style=_STYLE,
    ).ask()

    if not topic or not topic.strip():
        return

    topic = topic.strip()

    use_advanced = questionary.confirm(
        "是否自定义参数？（默认: 新闻1天 / 价格走势30天 / 自动推断商品）",
        default=False,
        style=_STYLE,
    ).ask()

    days = _CTX["days"]
    trend_days = _CTX["trend_days"]
    commodity = _CTX["commodity"]
    out_path = _CTX["out"]

    if use_advanced:
        days_str = questionary.text("新闻搜索天数:", default=str(days), style=_STYLE).ask()
        try:
            days = int(days_str)
        except (ValueError, TypeError):
            days = 1

        trend_str = questionary.text("价格走势窗口（天）:", default=str(trend_days), style=_STYLE).ask()
        try:
            trend_days = int(trend_str)
        except (ValueError, TypeError):
            trend_days = 30

        commodity = questionary.text(
            "商品（留空自动推断）:", default=commodity or "", style=_STYLE
        ).ask()
        commodity = commodity.strip() if commodity else None

        out_path = questionary.text(
            "输出文件路径（留空输出到终端）:", default=out_path or "", style=_STYLE
        ).ask()
        out_path = out_path.strip() if out_path else None

    typer.echo()
    typer.echo("... 正在生成报告 ...")
    typer.echo("-" * 50)

    try:
        report = asyncio.run(run_workflow(
            prompt=topic,
            days=days,
            trend_days=trend_days,
            commodity=commodity,
            out_path=out_path,
        ))
        typer.echo(report)
    except Exception as e:
        typer.echo(f"[错误] 报告生成失败: {e}", err=True)

    typer.echo()
    typer.echo("-" * 50)
    questionary.press_any_key_to_continue(style=_STYLE).ask()


# ── Config menu ───────────────────────────────────────────

def _do_config_menu():
    """Interactive config submenu."""
    while True:
        cfg = config.get_config()
        choices = _build_config_choices(cfg)
        choices.append(_S("─" * 40))
        choices.append(_C(title="返回主菜单", value="back"))

        selection = questionary.select(
            "选择要配置的项（当前值在右侧）:",
            choices=choices,
            style=_STYLE,
            use_shortcuts=True,
        ).ask()

        if selection is None or selection == "back":
            break

        _edit_config(selection, cfg.get(selection, ""))


def _build_config_choices(cfg: dict[str, str]) -> list:
    """Build config menu choices showing current values."""
    choices: list = [_S("─ API 配置 ─")]

    openai_key = cfg.get("OPENAI_API_KEY", "")
    if openai_key and openai_key != "sk-placeholder":
        display = openai_key[:10] + "..." + openai_key[-4:]
    elif openai_key == "sk-placeholder":
        display = "(placeholder)"
    else:
        display = "(未设置)"

    choices.append(_C(
        title=f"OpenAI / LLM API Key       → {display}",
        value="OPENAI_API_KEY",
    ))
    choices.append(_C(
        title=f"OpenAI / LLM Base URL      → {cfg.get('OPENAI_BASE_URL', '')}",
        value="OPENAI_BASE_URL",
    ))
    choices.append(_C(
        title=f"OpenAI / LLM 模型名         → {cfg.get('OPENAI_MODEL', 'gpt-4o-mini')}",
        value="OPENAI_MODEL",
    ))
    choices.append(_S("─ 新闻数据 ─"))
    choices.append(_C(
        title=f"新闻数据源 (mock/web)       → {cfg.get('NEWS_PROVIDER', 'mock')}",
        value="NEWS_PROVIDER",
    ))
    choices.append(_C(
        title=f"新闻搜索 API Key           → {'***' if cfg.get('NEWS_API_KEY') else '(未设置)'}",
        value="NEWS_API_KEY",
    ))
    choices.append(_C(
        title=f"新闻搜索 API 地址           → {cfg.get('NEWS_API_BASE_URL', '')}",
        value="NEWS_API_BASE_URL",
    ))
    choices.append(_S("─ 价格数据 ─"))
    choices.append(_C(
        title=f"价格数据源 (mock/public)    → {cfg.get('PRICE_PROVIDER', 'mock')}",
        value="PRICE_PROVIDER",
    ))
    choices.append(_C(
        title=f"价格行情 API Key           → {'***' if cfg.get('PRICE_API_KEY') else '(未设置)'}",
        value="PRICE_API_KEY",
    ))
    choices.append(_C(
        title=f"价格行情 API 地址           → {cfg.get('PRICE_API_BASE_URL', '(未设置)')}",
        value="PRICE_API_BASE_URL",
    ))
    return choices


def _edit_config(key: str, current: str):
    """Edit a single config value interactively."""
    label = config.CONFIG_LABELS.get(key, key)
    is_secret = key.endswith("_API_KEY")

    if key == "NEWS_PROVIDER":
        new_val = questionary.select(
            f"{label}:",
            choices=[
                _C(title="mock — 使用模拟数据（无需 API Key）", value="mock"),
                _C(title="web  — 使用真实新闻 API（需配置 NEWS_API_KEY）", value="web"),
            ],
            default="mock" if current == "mock" else "web",
            style=_STYLE,
        ).ask()
    elif key == "PRICE_PROVIDER":
        new_val = questionary.select(
            f"{label}:",
            choices=[
                _C(title="mock   — 使用模拟数据（无需 API Key）", value="mock"),
                _C(title="public — 使用公开价格 API", value="public"),
            ],
            default="mock" if current == "mock" else "public",
            style=_STYLE,
        ).ask()
    elif key in ("OPENAI_BASE_URL", "NEWS_API_BASE_URL", "PRICE_API_BASE_URL"):
        defaults: dict[str, str] = {
            "OPENAI_BASE_URL": "https://api.openai.com/v1",
            "NEWS_API_BASE_URL": "https://api.tavily.com",
            "PRICE_API_BASE_URL": "https://api.metalpriceapi.com/v1",
        }
        new_val = questionary.text(
            f"{label}:",
            default=current or defaults.get(key, ""),
            style=_STYLE,
        ).ask()
    elif is_secret:
        new_val = questionary.password(
            f"{label}:",
            style=_STYLE,
        ).ask()
    else:
        new_val = questionary.text(
            f"{label}:",
            default=current,
            style=_STYLE,
        ).ask()

    if new_val is not None and new_val != current:
        msg = config.set_config(key, new_val)
        typer.echo(f"  {msg}")
        if key == "OPENAI_API_KEY" and new_val and new_val != "sk-placeholder":
            typer.echo("  LLM 模式已启用，下次生成报告时将使用 AI 生成摘要。")
        if key == "NEWS_API_KEY" and new_val:
            typer.echo("  提示：还需将新闻数据源设为 'web' 才会使用真实 API。")
            if cfg_get("NEWS_PROVIDER") != "web":
                switch = questionary.confirm(
                    "  是否现在切换到 web 模式？",
                    default=True,
                    style=_STYLE,
                ).ask()
                if switch:
                    config.set_config("NEWS_PROVIDER", "web")
                    typer.echo("  新闻数据源已切换为 web。")
        if key == "PRICE_API_KEY" and new_val:
            typer.echo("  提示：还需将价格数据源设为 'public' 才会使用真实 API。")
            if cfg_get("PRICE_PROVIDER") != "public":
                switch = questionary.confirm(
                    "  是否现在切换到 public 模式？",
                    default=True,
                    style=_STYLE,
                ).ask()
                if switch:
                    config.set_config("PRICE_PROVIDER", "public")
                    typer.echo("  价格数据源已切换为 public。")


def cfg_get(key: str) -> str:
    return config.get_config().get(key, "")


# ── Show example ──────────────────────────────────────────

def _do_show_example():
    """Display a sample report structure."""
    typer.echo()
    typer.echo("  示例报告包含以下章节:")
    typer.echo()
    typer.echo("  1. 摘要          — 3-5条核心要点")
    typer.echo("  2. 新闻动态       — 最新矿业新闻 + 来源链接")
    typer.echo("  3. 资源量/储量     — Indicated / Inferred 数据表格")
    typer.echo("  4. 价格走势       — 当前价格 + 趋势 + 变化幅度")
    typer.echo("  5. 风险提示       — 数据源、价格、项目、政策等风险")
    typer.echo("  6. 引用来源       — 所有数据和新闻的原始链接")
    typer.echo()
    typer.echo("  完整示例见: examples/pilbara-report.md")
    typer.echo()
    questionary.press_any_key_to_continue(style=_STYLE).ask()


if __name__ == "__main__":
    app()
