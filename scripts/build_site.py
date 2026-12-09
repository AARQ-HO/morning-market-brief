"""
Morning Market Brief - Static Site Generator
Reads:
  - data/latest_raw.json (or specified --raw path)
  - data/analysis_<DATE>.json (optional AI editorial digest; falls back gracefully if absent)
Writes:
  - docs/index.html
  - docs/archive/<DATE>.html
  - docs/archive.json
"""

import argparse
import html
import json
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DOCS_DIR = BASE_DIR / "docs"
ARCHIVE_DIR = DOCS_DIR / "archive"
ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)


def esc(text: Any) -> str:
    if text is None:
        return ""
    return html.escape(str(text), quote=True)


def fmt_num(val: float | int | None, digits: int = 2) -> str:
    if val is None:
        return "—"
    try:
        return f"{float(val):,.{digits}f}"
    except (ValueError, TypeError):
        return "—"


def fmt_signed(val: float | None, suffix: str = "", digits: int = 2) -> str:
    if val is None:
        return "—"
    sign = "+" if val > 0 else ""
    return f"{sign}{val:,.{digits}f}{suffix}"


def delta_class(val: float | None) -> str:
    if val is None or val == 0:
        return "flat"
    return "up" if val > 0 else "down"


def sentiment_badge(label: str) -> tuple[str, str]:
    s = label or "中性觀望"
    if any(k in s for k in ["強多", "偏多", "樂觀", "多頭"]):
        return s, "badge-up"
    if any(k in s for k in ["偏空", "空頭", "警戒", "保守", "下跌"]):
        return s, "badge-down"
    return s, "badge-neutral"


def build_sparkline_svg(series: list[dict[str, Any]], is_up: bool | None) -> str:
    if not series or len(series) < 2:
        return ""
    vals = [p["c"] for p in series if p.get("c") is not None]
    if len(vals) < 2:
        return ""
    mn, mx = min(vals), max(vals)
    span = mx - mn if mx != mn else 1.0
    w, h = 110, 32
    pts = []
    for i, v in enumerate(vals):
        x = round((i / (len(vals) - 1)) * w, 1)
        y = round(h - 3 - ((v - mn) / span) * (h - 6), 1)
        pts.append(f"{x},{y}")
    color = "#f87171" if is_up else ("#34d399" if is_up is False else "#94a3b8")
    return (
        f'<svg class="spark" viewBox="0 0 {w} {h}" preserveAspectRatio="none">'
        f'<polyline fill="none" stroke="{color}" stroke-width="2" points="{" ".join(pts)}"/>'
        f"</svg>"
    )


def load_archive_dates(current_date: str) -> list[str]:
    dates = set()
    for p in ARCHIVE_DIR.glob("*.html"):
        if len(p.stem) == 10 and p.stem[4] == "-":
            dates.add(p.stem)
    dates.add(current_date)
    return sorted(dates, reverse=True)


def render_html(
    raw: dict[str, Any],
    analysis: dict[str, Any] | None,
    archive_dates: list[str],
    is_archive_page: bool = False,
) -> str:
    date_str = raw.get("date", "")
    gen_at = raw.get("generated_at_tw", "")
    us = raw.get("us_market", {})
    taifex = raw.get("taifex_night", {})
    tw = raw.get("tw_market", {})
    tw_news = raw.get("tw_news", [])
    trump = raw.get("trump", {})
    ai = analysis or {}

    root_prefix = "../" if is_archive_page else ""

    # Archive selector options
    archive_opts = []
    for d in archive_dates[:30]:
        href = f"{root_prefix}index.html" if d == archive_dates[0] else f"{root_prefix}archive/{d}.html"
        selected = "selected" if d == date_str else ""
        label = f"{d}（最新）" if d == archive_dates[0] else d
        archive_opts.append(f'<option value="{esc(href)}" {selected}>{esc(label)}</option>')
    archive_select_html = "\n".join(archive_opts)

    # AI Overview section
    sent_text, sent_cls = sentiment_badge(ai.get("market_sentiment", "即時行情彙整"))
    headline_summary = ai.get(
        "headline_summary",
        "本頁由本機 Antigravity 晨間系統自動抓取美股收盤、期交所台指期與台積電夜盤、台灣五大權值股、財經新聞與川普 Truth Social 貼文產生。",
    )
    takeaways = ai.get("key_takeaways") or []
    takeaways_html = ""
    if takeaways:
        items = "".join(f"<li>{esc(t)}</li>" for t in takeaways)
        takeaways_html = f'<ul class="takeaway-list">{items}</ul>'

    # US Indices Cards
    us_idx_cards = []
    for idx in us.get("indices", []):
        cls = delta_class(idx.get("change_pct"))
        is_up = (idx.get("change_pct") or 0) > 0 if idx.get("change_pct") is not None else None
        spark = build_sparkline_svg(idx.get("daily_series", [])[-12:], is_up)
        us_idx_cards.append(f"""
        <div class="metric-card">
          <div class="metric-top">
            <div>
              <div class="metric-title">{esc(idx.get('name_zh'))}</div>
              <div class="metric-sub">{esc(idx.get('symbol'))} · {esc(idx.get('last_date') or '')}</div>
            </div>
            {spark}
          </div>
          <div class="metric-val">{fmt_num(idx.get('price'))}</div>
          <div class="metric-delta {cls}">
            <span>{fmt_signed(idx.get('change'))}</span>
            <span class="pill {cls}">{fmt_signed(idx.get('change_pct'), '%')}</span>
          </div>
        </div>""")

    # US Leaders & Macro chips
    us_leader_rows = []
    for st in us.get("leaders", []):
        cls = delta_class(st.get("change_pct"))
        us_leader_rows.append(f"""
        <tr>
          <td><strong>{esc(st.get('name_zh'))}</strong> <span class="muted">{esc(st.get('symbol'))}</span></td>
          <td class="muted hide-sm">{esc(st.get('tag'))}</td>
          <td class="num">{fmt_num(st.get('price'))}</td>
          <td class="num {cls}">{fmt_signed(st.get('change_pct'), '%')}</td>
          <td class="num {delta_class(st.get('change_5d_pct'))} hide-sm">{fmt_signed(st.get('change_5d_pct'), '%')}</td>
        </tr>""")

    macro_chips = []
    for m in us.get("macro", []):
        cls = delta_class(m.get("change_pct"))
        unit = m.get("unit", "")
        macro_chips.append(f"""
        <div class="macro-chip">
          <span class="macro-name">{esc(m.get('name_zh'))}</span>
          <span class="macro-val">{fmt_num(m.get('price'))}{esc(unit)}</span>
          <span class="macro-chg {cls}">{fmt_signed(m.get('change_pct'), '%')}</span>
        </div>""")

    # TAIFEX Night Session cards
    txf = taifex.get("txf") or {}
    tsmc_fut = taifex.get("tsmc_fut") or {}
    mxf = taifex.get("mxf") or {}
    adr_calc = tw.get("tsmc_adr_calc") or {}
    twii = tw.get("twii") or {}

    session_badge = "台指期夜盤（盤後）" if taifex.get("session_type") == "night" else "台指期最近交易盤"

    night_cards = []
    if txf.get("price") is not None:
        cls = delta_class(txf.get("change_pct"))
        night_cards.append(f"""
        <div class="metric-card highlight">
          <div class="metric-top">
            <div>
              <div class="metric-title">{esc(txf.get('name', '臺指期近月'))}（{esc(session_badge)}）</div>
              <div class="metric-sub">{esc(txf.get('symbol_id'))} · 量 {fmt_num(txf.get('volume'), 0)} 口</div>
            </div>
          </div>
          <div class="metric-val">{fmt_num(txf.get('price'), 0)}</div>
          <div class="metric-delta {cls}">
            <span>{fmt_signed(txf.get('change'), ' 點', 0)}</span>
            <span class="pill {cls}">{fmt_signed(txf.get('change_pct'), '%')}</span>
          </div>
          <div class="metric-foot">參考價 {fmt_num(txf.get('ref_price'), 0)} · 高 {fmt_num(txf.get('high'), 0)} / 低 {fmt_num(txf.get('low'), 0)}</div>
        </div>""")

    if tsmc_fut.get("price") is not None:
        cls = delta_class(tsmc_fut.get("change_pct"))
        night_cards.append(f"""
        <div class="metric-card highlight">
          <div class="metric-top">
            <div>
              <div class="metric-title">{esc(tsmc_fut.get('name', '台積電期貨'))}（夜盤）</div>
              <div class="metric-sub">{esc(tsmc_fut.get('symbol_id'))} · 量 {fmt_num(tsmc_fut.get('volume'), 0)} 口</div>
            </div>
          </div>
          <div class="metric-val">{fmt_num(tsmc_fut.get('price'), 0)}</div>
          <div class="metric-delta {cls}">
            <span>{fmt_signed(tsmc_fut.get('change'), ' 元', 1)}</span>
            <span class="pill {cls}">{fmt_signed(tsmc_fut.get('change_pct'), '%')}</span>
          </div>
          <div class="metric-foot">參考價 {fmt_num(tsmc_fut.get('ref_price'), 0)} · 高 {fmt_num(tsmc_fut.get('high'), 0)} / 低 {fmt_num(tsmc_fut.get('low'), 0)}</div>
        </div>""")

    if adr_calc:
        cls = delta_class(adr_calc.get("tsm_adr_change_pct"))
        prem_cls = delta_class(adr_calc.get("premium_pct"))
        night_cards.append(f"""
        <div class="metric-card">
          <div class="metric-top">
            <div>
              <div class="metric-title">台積電 ADR 換算（TSM）</div>
              <div class="metric-sub">USD {fmt_num(adr_calc.get('tsm_adr_usd'))} · 匯率 {fmt_num(adr_calc.get('usd_twd'))}</div>
            </div>
          </div>
          <div class="metric-val">NT$ {fmt_num(adr_calc.get('implied_twd'), 1)}</div>
          <div class="metric-delta {cls}">
            <span>ADR {fmt_signed(adr_calc.get('tsm_adr_change_pct'), '%')}</span>
            <span class="pill {prem_cls}">較現貨溢價 {fmt_signed(adr_calc.get('premium_pct'), '%')}</span>
          </div>
          <div class="metric-foot">台積電現貨前收 {fmt_num(adr_calc.get('spot_twd'), 0)} 元（1 ADR = 5 股）</div>
        </div>""")

    if twii.get("price") is not None:
        cls = delta_class(twii.get("change_pct"))
        night_cards.append(f"""
        <div class="metric-card">
          <div class="metric-top">
            <div>
              <div class="metric-title">台灣加權指數（前日現貨）</div>
              <div class="metric-sub">^TWII · {esc(twii.get('last_date') or '')}</div>
            </div>
          </div>
          <div class="metric-val">{fmt_num(twii.get('price'))}</div>
          <div class="metric-delta {cls}">
            <span>{fmt_signed(twii.get('change'))}</span>
            <span class="pill {cls}">{fmt_signed(twii.get('change_pct'), '%')}</span>
          </div>
          <div class="metric-foot">小臺指夜盤：{fmt_num(mxf.get('price'), 0)} ({fmt_signed(mxf.get('change_pct'), '%')})</div>
        </div>""")

    # 5 Heavyweight Stocks cards
    hw_cards = []
    for hw in tw.get("heavyweights", []):
        cls = delta_class(hw.get("change_pct"))
        is_up = (hw.get("change_pct") or 0) > 0 if hw.get("change_pct") is not None else None
        spark = build_sparkline_svg(hw.get("daily_series", [])[-15:], is_up)
        extra_note = ""
        if hw.get("code") == "2330" and tsmc_fut.get("price") is not None:
            fcls = delta_class(tsmc_fut.get("change_pct"))
            extra_note = (
                f'<div class="hw-night {fcls}">期貨夜盤：{fmt_num(tsmc_fut.get("price"), 0)} '
                f'({fmt_signed(tsmc_fut.get("change_pct"), "%")})</div>'
            )
        hw_cards.append(f"""
        <div class="hw-card">
          <div class="metric-top">
            <div>
              <div class="hw-name">{esc(hw.get('name_zh'))} <span class="hw-code">{esc(hw.get('code'))}</span></div>
              <div class="metric-sub">收盤 {esc(hw.get('last_date') or '')}</div>
            </div>
            {spark}
          </div>
          <div class="hw-price">NT$ {fmt_num(hw.get('price'), 1)}</div>
          <div class="metric-delta {cls}">
            <span>單日 {fmt_signed(hw.get('change_pct'), '%')}</span>
            <span class="muted">｜ 5日 {fmt_signed(hw.get('change_5d_pct'), '%')}</span>
          </div>
          {extra_note}
          <div class="hw-desc">{esc(hw.get('desc'))}</div>
        </div>""")

    # AI analysis blocks
    us_analysis_html = (
        f'<div class="ai-note"><strong>AI 盤後解讀：</strong>{esc(ai.get("us_market_analysis"))}</div>'
        if ai.get("us_market_analysis")
        else ""
    )
    tw_analysis_html = (
        f'<div class="ai-note"><strong>AI 開盤前瞻：</strong>{esc(ai.get("tw_night_and_heavyweights_analysis"))}</div>'
        if ai.get("tw_night_and_heavyweights_analysis")
        else ""
    )

    # Trump section
    trump_digest = ai.get("trump_digest") or []
    trump_cards_html = []
    if trump_digest:
        for item in trump_digest:
            imp = item.get("market_impact", "中性關注")
            _, imp_cls = sentiment_badge(imp)
            link_html = (
                f'<a href="{esc(item.get("link"))}" target="_blank" rel="noopener">查看原文 ↗</a>'
                if item.get("link")
                else ""
            )
            trump_cards_html.append(f"""
            <article class="post-card">
              <div class="post-meta">
                <span class="pill {imp_cls}">{esc(imp)}</span>
                <span class="muted">{esc(item.get('time_tw', ''))}</span>
                {link_html}
              </div>
              <h4>{esc(item.get('title', ''))}</h4>
              <p>{esc(item.get('summary_zh', ''))}</p>
            </article>""")
    else:
        for p in trump.get("direct_posts", [])[:6]:
            if p.get("error"):
                continue
            link_html = (
                f'<a href="{esc(p.get("link"))}" target="_blank" rel="noopener">Truth Social 存檔 ↗</a>'
                if p.get("link")
                else ""
            )
            trump_cards_html.append(f"""
            <article class="post-card">
              <div class="post-meta">
                <span class="pill badge-neutral">Truth Social 原文</span>
                <span class="muted">{esc(p.get('published_tw', ''))}</span>
                {link_html}
              </div>
              <p>{esc(p.get('text', ''))}</p>
            </article>""")

    trump_raw_items = []
    for p in trump.get("direct_posts", [])[:10]:
        if p.get("error"):
            continue
        trump_raw_items.append(f"""
        <li>
          <span class="muted">[{esc(p.get('published_tw', ''))}]</span>
          {esc(p.get('text', '')[:240])}
          {' <a href="' + esc(p.get('link')) + '" target="_blank" rel="noopener">↗</a>' if p.get('link') else ''}
        </li>""")

    trump_related_html = ""
    if trump.get("related_news_zh"):
        rel_lis = "".join(
            f'<li><span class="muted">[{esc(n.get("published_tw", ""))}]</span> '
            f'<a href="{esc(n.get("link"))}" target="_blank" rel="noopener">{esc(n.get("title"))}</a></li>'
            for n in trump.get("related_news_zh", [])[:6]
        )
        trump_related_html = f'<div class="sub-box"><h4>相關財經快訊</h4><ul class="news-ul">{rel_lis}</ul></div>'

    # Taiwan Financial News section
    curated_news_html = ""
    if ai.get("tw_news_curated"):
        cards = []
        for c in ai["tw_news_curated"]:
            link_html = (
                f'<a href="{esc(c.get("link"))}" target="_blank" rel="noopener">{esc(c.get("title"))} ↗</a>'
                if c.get("link")
                else esc(c.get("title"))
            )
            cards.append(f"""
            <article class="news-card">
              <div class="post-meta">
                <span class="pill badge-cat">{esc(c.get('category', '財經焦點'))}</span>
                <span class="muted">{esc(c.get('source', ''))}</span>
              </div>
              <h4>{link_html}</h4>
              <p>{esc(c.get('takeaway', ''))}</p>
            </article>""")
        curated_news_html = f'<div class="news-grid">{"".join(cards)}</div>'

    # Raw RSS feed with client-side source filter
    rss_sources = sorted({n.get("source", "其他") for n in tw_news if n.get("title")})
    filter_btns = ['<button class="tab-btn active" data-src="ALL">全部焦點</button>']
    for s in rss_sources:
        filter_btns.append(f'<button class="tab-btn" data-src="{esc(s)}">{esc(s)}</button>')

    rss_list_items = []
    for n in tw_news[:40]:
        rss_list_items.append(f"""
        <li data-src="{esc(n.get('source', ''))}">
          <span class="src-tag">{esc(n.get('source', ''))}</span>
          <a href="{esc(n.get('link'))}" target="_blank" rel="noopener">{esc(n.get('title'))}</a>
          <span class="muted time-tag">{esc(n.get('published_tw', ''))}</span>
        </li>""")

    # Prepare chart JSON data safely
    chart_payload = {
        "us_indices": [
            {
                "symbol": x.get("symbol"),
                "name": x.get("name_zh"),
                "intraday": x.get("intraday_series", []),
                "daily": x.get("daily_series", []),
            }
            for x in us.get("indices", [])
        ],
        "txf": {
            "name": txf.get("name", "台指期夜盤"),
            "ref": txf.get("ref_price"),
            "points": taifex.get("txf_chart", []),
        },
        "tsmc_fut": {
            "name": tsmc_fut.get("name", "台積電期貨夜盤"),
            "ref": tsmc_fut.get("ref_price"),
            "points": taifex.get("tsmc_fut_chart", []),
        },
        "heavyweights": [
            {
                "code": x.get("code"),
                "name": f"{x.get('name_zh')} ({x.get('code')})",
                "daily": x.get("daily_series", []),
            }
            for x in tw.get("heavyweights", [])
        ],
    }
    chart_json = json.dumps(chart_payload, ensure_ascii=False).replace("</", "<\\/")

    return f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>晨間市場戰報 · {esc(date_str)}</title>
  <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.3/dist/chart.umd.min.js"></script>
  <style>
    :root {{
      --bg: #0b1120;
      --surface: #111827;
      --surface-2: #1a2337;
      --border: #243047;
      --text: #f1f5f9;
      --muted: #94a3b8;
      --accent: #38bdf8;
      --up: #f87171;
      --up-bg: rgba(248, 113, 113, 0.14);
      --down: #34d399;
      --down-bg: rgba(52, 211, 153, 0.14);
      --neutral-bg: rgba(148, 163, 184, 0.16);
      --radius: 14px;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans TC", "Microsoft JhengHei", sans-serif;
      background: radial-gradient(circle at top right, #172554 0%, var(--bg) 42%);
      color: var(--text);
      line-height: 1.6;
    }}
    a {{ color: var(--accent); text-decoration: none; }}
    a:hover {{ text-decoration: underline; }}
    .container {{ max-width: 1180px; margin: 0 auto; padding: 20px 16px 56px; }}
    header {{
      display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center;
      gap: 12px; padding-bottom: 18px; border-bottom: 1px solid var(--border); margin-bottom: 22px;
    }}
    .brand h1 {{ margin: 0; font-size: 1.55rem; letter-spacing: 0.02em; }}
    .brand .meta {{ font-size: 0.85rem; color: var(--muted); margin-top: 4px; }}
    .controls {{ display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }}
    select.archive-select {{
      background: var(--surface-2); color: var(--text); border: 1px solid var(--border);
      border-radius: 10px; padding: 7px 12px; font-size: 0.9rem; cursor: pointer;
    }}
    .legend-chip {{
      font-size: 0.78rem; color: var(--muted); background: var(--surface);
      border: 1px solid var(--border); border-radius: 999px; padding: 5px 10px;
    }}
    .legend-chip .up {{ color: var(--up); }}
    .legend-chip .down {{ color: var(--down); }}

    .hero {{
      background: linear-gradient(135deg, rgba(30, 41, 59, 0.95), rgba(15, 23, 42, 0.96));
      border: 1px solid #334155; border-radius: var(--radius); padding: 20px 22px; margin-bottom: 26px;
      box-shadow: 0 12px 32px rgba(0, 0, 0, 0.35);
    }}
    .hero-head {{ display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 10px; }}
    .hero h2 {{ margin: 0; font-size: 1.15rem; }}
    .hero p {{ margin: 0 0 10px; color: #e2e8f0; font-size: 0.98rem; }}
    .takeaway-list {{ margin: 10px 0 0; padding-left: 20px; color: #cbd5e1; }}
    .takeaway-list li {{ margin-bottom: 6px; }}

    section {{ margin-bottom: 32px; }}
    .sec-head {{
      display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap;
      gap: 10px; margin-bottom: 14px;
    }}
    .sec-head h2 {{ margin: 0; font-size: 1.25rem; display: flex; align-items: center; gap: 8px; }}
    .sec-sub {{ font-size: 0.85rem; color: var(--muted); }}

    .grid-4 {{ display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px; margin-bottom: 16px; }}
    .grid-5 {{ display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 12px; margin-top: 16px; }}
    @media (max-width: 1024px) {{
      .grid-4 {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
      .grid-5 {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
    }}
    @media (max-width: 560px) {{
      .grid-4, .grid-5 {{ grid-template-columns: 1fr; }}
      .hide-sm {{ display: none; }}
    }}

    .metric-card, .hw-card, .panel {{
      background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 15px 16px;
    }}
    .metric-card.highlight {{ border-color: rgba(56, 189, 248, 0.45); background: linear-gradient(180deg, #132036, var(--surface)); }}
    .metric-top {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 8px; }}
    .metric-title {{ font-weight: 700; font-size: 0.96rem; }}
    .metric-sub {{ font-size: 0.76rem; color: var(--muted); margin-top: 2px; }}
    .metric-val {{ font-size: 1.48rem; font-weight: 800; margin: 10px 0 4px; font-variant-numeric: tabular-nums; }}
    .metric-delta {{ display: flex; align-items: center; gap: 8px; font-size: 0.88rem; font-weight: 600; flex-wrap: wrap; }}
    .metric-foot {{ font-size: 0.76rem; color: var(--muted); margin-top: 8px; border-top: 1px dashed var(--border); padding-top: 6px; }}
    .spark {{ width: 92px; height: 28px; flex-shrink: 0; }}

    .hw-name {{ font-weight: 700; font-size: 1rem; }}
    .hw-code {{ font-size: 0.8rem; color: var(--accent); font-weight: 600; }}
    .hw-price {{ font-size: 1.32rem; font-weight: 800; margin: 8px 0 4px; font-variant-numeric: tabular-nums; }}
    .hw-night {{ font-size: 0.8rem; font-weight: 700; margin-top: 6px; }}
    .hw-desc {{ font-size: 0.76rem; color: var(--muted); margin-top: 6px; line-height: 1.45; }}

    .up {{ color: var(--up); }}
    .down {{ color: var(--down); }}
    .flat {{ color: var(--muted); }}
    .muted {{ color: var(--muted); }}

    .pill {{
      display: inline-block; padding: 2px 9px; border-radius: 999px; font-size: 0.76rem; font-weight: 700;
    }}
    .pill.up, .badge-up {{ background: var(--up-bg); color: var(--up); }}
    .pill.down, .badge-down {{ background: var(--down-bg); color: var(--down); }}
    .pill.flat, .badge-neutral {{ background: var(--neutral-bg); color: #cbd5e1; }}
    .badge-cat {{ background: rgba(56, 189, 248, 0.16); color: var(--accent); }}

    .chart-panel {{
      background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius);
      padding: 16px 18px; margin-bottom: 16px;
    }}
    .chart-header {{ display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px; margin-bottom: 12px; }}
    .chart-title {{ font-weight: 700; font-size: 0.98rem; }}
    .chart-wrap {{ position: relative; height: 290px; width: 100%; }}
    @media (max-width: 560px) {{ .chart-wrap {{ height: 240px; }} }}

    .tabs {{ display: flex; gap: 6px; flex-wrap: wrap; }}
    .tab-btn {{
      background: var(--surface-2); color: var(--muted); border: 1px solid var(--border);
      border-radius: 8px; padding: 5px 11px; font-size: 0.82rem; cursor: pointer; font-weight: 600;
    }}
    .tab-btn.active {{ background: rgba(56, 189, 248, 0.18); color: var(--accent); border-color: var(--accent); }}

    .macro-bar {{ display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 16px; }}
    .macro-chip {{
      background: var(--surface); border: 1px solid var(--border); border-radius: 10px;
      padding: 8px 12px; display: flex; align-items: center; gap: 8px; font-size: 0.85rem;
    }}
    .macro-name {{ color: var(--muted); }}
    .macro-val {{ font-weight: 700; font-variant-numeric: tabular-nums; }}

    table.data-table {{ width: 100%; border-collapse: collapse; font-size: 0.9rem; }}
    table.data-table th, table.data-table td {{ padding: 9px 10px; border-bottom: 1px solid var(--border); text-align: left; }}
    table.data-table th {{ color: var(--muted); font-weight: 600; font-size: 0.8rem; }}
    table.data-table td.num, table.data-table th.num {{ text-align: right; font-variant-numeric: tabular-nums; }}

    .ai-note {{
      background: rgba(56, 189, 248, 0.08); border-left: 3px solid var(--accent);
      border-radius: 8px; padding: 12px 14px; margin-bottom: 14px; font-size: 0.93rem; color: #e2e8f0;
    }}

    .post-grid, .news-grid {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; margin-bottom: 14px; }}
    @media (max-width: 768px) {{ .post-grid, .news-grid {{ grid-template-columns: 1fr; }} }}
    .post-card, .news-card {{
      background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 14px 16px;
    }}
    .post-card h4, .news-card h4 {{ margin: 8px 0 6px; font-size: 0.98rem; line-height: 1.45; }}
    .post-card p, .news-card p {{ margin: 0; font-size: 0.88rem; color: #cbd5e1; }}
    .post-meta {{ display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 0.78rem; }}

    .sub-box {{ background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 14px 16px; margin-top: 12px; }}
    .sub-box h4 {{ margin: 0 0 8px; font-size: 0.95rem; }}
    details.raw-toggle {{ margin-top: 12px; background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 12px 16px; }}
    details.raw-toggle summary {{ cursor: pointer; font-weight: 600; color: var(--accent); font-size: 0.9rem; }}

    ul.news-ul {{ list-style: none; padding: 0; margin: 10px 0 0; }}
    ul.news-ul li {{ padding: 8px 0; border-bottom: 1px solid rgba(36, 48, 71, 0.7); font-size: 0.9rem; display: flex; flex-wrap: wrap; gap: 6px; align-items: baseline; }}
    ul.news-ul li:last-child {{ border-bottom: none; }}
    .src-tag {{ font-size: 0.74rem; background: var(--surface-2); color: var(--muted); padding: 2px 7px; border-radius: 6px; flex-shrink: 0; }}
    .time-tag {{ font-size: 0.76rem; margin-left: auto; }}

    footer {{
      margin-top: 40px; padding-top: 16px; border-top: 1px solid var(--border);
      text-align: center; color: var(--muted); font-size: 0.8rem;
    }}
  </style>
</head>
<body>
  <div class="container">
    <header>
      <div class="brand">
        <h1>📊 晨間市場戰報 · {esc(date_str)}</h1>
        <div class="meta">更新時間：{esc(gen_at)} ｜ 自動化每日產出（Antigravity × GitHub Pages）</div>
      </div>
      <div class="controls">
        <span class="legend-chip"><span class="up">▲ 紅漲</span> / <span class="down">▼ 綠跌</span>（台灣慣例）</span>
        <select class="archive-select" aria-label="歷史早報" onchange="if(this.value) location.href=this.value">
          {archive_select_html}
        </select>
      </div>
    </header>

    <div class="hero">
      <div class="hero-head">
        <h2>⚡ 開盤前重點總結</h2>
        <span class="pill {sent_cls}">{esc(sent_text)}</span>
      </div>
      <p>{esc(headline_summary)}</p>
      {takeaways_html}
    </div>

    <!-- 1. 美股表現與走勢 -->
    <section id="us-market">
      <div class="sec-head">
        <h2>🇺🇸 美股表現與走勢</h2>
        <span class="sec-sub">四大指數、AI／半導體指標股與總經指標</span>
      </div>
      {us_analysis_html}
      <div class="grid-4">{"".join(us_idx_cards)}</div>
      <div class="macro-bar">{"".join(macro_chips)}</div>

      <div class="chart-panel">
        <div class="chart-header">
          <span class="chart-title">美股四大指數相對漲跌幅走勢圖（基準 = 0%）</span>
          <div class="tabs" id="usChartTabs">
            <button class="tab-btn active" data-mode="intraday">近期分時走勢</button>
            <button class="tab-btn" data-mode="daily">近 1 個月走勢</button>
          </div>
        </div>
        <div class="chart-wrap"><canvas id="usChart"></canvas></div>
      </div>

      <div class="panel">
        <table class="data-table">
          <thead>
            <tr>
              <th>美股關鍵指標股</th>
              <th class="hide-sm">台股關聯</th>
              <th class="num">最新價 (USD)</th>
              <th class="num">單日漲跌</th>
              <th class="num hide-sm">近 5 日</th>
            </tr>
          </thead>
          <tbody>{"".join(us_leader_rows)}</tbody>
        </table>
      </div>
    </section>

    <!-- 2. 台股夜盤與五大權值股 -->
    <section id="tw-night">
      <div class="sec-head">
        <h2>🇹🇼 台股夜盤與五大權值股</h2>
        <span class="sec-sub">台指期夜盤、台積電期貨夜盤／ADR、台積電・鴻海・聯發科・台達電・廣達</span>
      </div>
      {tw_analysis_html}
      <div class="grid-4">{"".join(night_cards)}</div>

      <div class="chart-panel">
        <div class="chart-header">
          <span class="chart-title" id="nightChartTitle">台指期夜盤 1 分鐘走勢圖（虛線 = 參考價）</span>
          <div class="tabs" id="nightChartTabs">
            <button class="tab-btn active" data-sym="txf">台指期夜盤</button>
            <button class="tab-btn" data-sym="tsmc_fut">台積電期貨夜盤</button>
          </div>
        </div>
        <div class="chart-wrap"><canvas id="nightChart"></canvas></div>
      </div>

      <div class="chart-panel">
        <div class="chart-header">
          <span class="chart-title">五大權值股近 1 個月相對走勢對比（%）</span>
          <span class="sec-sub">2330 台積電 · 2317 鴻海 · 2454 聯發科 · 2308 台達電 · 2382 廣達</span>
        </div>
        <div class="chart-wrap"><canvas id="hwChart"></canvas></div>
      </div>

      <div class="grid-5">{"".join(hw_cards)}</div>
    </section>

    <!-- 3. 川普社群發文 -->
    <section id="trump">
      <div class="sec-head">
        <h2>📣 川普社群最新動態（Truth Social）</h2>
        <span class="sec-sub">鎖定影響股市、關稅、聯準會與科技產業之發言</span>
      </div>
      <div class="post-grid">{"".join(trump_cards_html)}</div>
      {trump_related_html}
      <details class="raw-toggle">
        <summary>展開 Truth Social 原始貼文紀錄（近 10 則）</summary>
        <ul class="news-ul">{"".join(trump_raw_items)}</ul>
      </details>
    </section>

    <!-- 4. 台灣財經新聞 -->
    <section id="tw-news">
      <div class="sec-head">
        <h2>📰 台灣財經晨報精選</h2>
        <span class="sec-sub">彙整 Yahoo 股市、經濟日報、Google 財經焦點</span>
      </div>
      {curated_news_html}
      <div class="sub-box">
        <div class="chart-header" style="margin-bottom:8px;">
          <h4 style="margin:0;">即時新聞清單（依來源篩選）</h4>
          <div class="tabs" id="newsFilterTabs">{"".join(filter_btns)}</div>
        </div>
        <ul class="news-ul" id="rssNewsList">{"".join(rss_list_items)}</ul>
      </div>
    </section>

    <footer>
      本頁面由本機 Antigravity 自動化排程收集公開市場資訊整理而成，僅供個人資訊速讀參考，不構成任何投資建議。<br/>
      資料來源：Yahoo Finance、臺灣期貨交易所 MIS、Yahoo 奇摩股市、經濟日報、Google News、Truth Social 公開存檔。
    </footer>
  </div>

  <script>
    const DATA = {chart_json};
    const PALETTE = ['#38bdf8', '#f59e0b', '#a78bfa', '#f472b6', '#34d399'];

    const commonGrid = {{ color: 'rgba(148, 163, 184, 0.12)' }};
    const commonTick = {{ color: '#94a3b8', font: {{ size: 11 }} }};

    function normalizeSeries(pts) {{
      if (!pts || !pts.length) return [];
      const base = pts[0].c;
      if (!base) return pts.map(() => 0);
      return pts.map(p => +(((p.c - base) / base) * 100).toFixed(2));
    }}

    // 1. US Indices Chart
    let usChartInst = null;
    function renderUsChart(mode) {{
      const ctx = document.getElementById('usChart');
      if (!ctx) return;
      if (usChartInst) usChartInst.destroy();
      const seriesList = DATA.us_indices.map((idx, i) => {{
        const pts = (mode === 'intraday' && idx.intraday && idx.intraday.length >= 2) ? idx.intraday : idx.daily;
        return {{
          label: idx.name,
          pts,
          color: PALETTE[i % PALETTE.length]
        }};
      }});
      // Pick longest label axis
      const longest = seriesList.reduce((a, b) => (b.pts.length > a.pts.length ? b : a), seriesList[0]);
      const labels = (longest && longest.pts) ? longest.pts.map(p => p.t) : [];
      const datasets = seriesList.map(s => ({{
        label: s.label,
        data: normalizeSeries(s.pts),
        borderColor: s.color,
        backgroundColor: s.color,
        borderWidth: 2.2,
        pointRadius: 0,
        tension: 0.25
      }}));

      usChartInst = new Chart(ctx, {{
        type: 'line',
        data: {{ labels, datasets }},
        options: {{
          responsive: true,
          maintainAspectRatio: false,
          interaction: {{ mode: 'index', intersect: false }},
          plugins: {{
            legend: {{ labels: {{ color: '#e2e8f0', boxWidth: 12 }} }},
            tooltip: {{
              callbacks: {{
                label: (c) => `${{c.dataset.label}}: ${{c.parsed.y > 0 ? '+' : ''}}${{c.parsed.y}}%`
              }}
            }}
          }},
          scales: {{
            x: {{ grid: commonGrid, ticks: {{ ...commonTick, maxTicksLimit: 10 }} }},
            y: {{
              grid: commonGrid,
              ticks: {{ ...commonTick, callback: v => (v > 0 ? '+' : '') + v + '%' }}
            }}
          }}
        }}
      }});
    }}

    document.querySelectorAll('#usChartTabs .tab-btn').forEach(btn => {{
      btn.addEventListener('click', () => {{
        document.querySelectorAll('#usChartTabs .tab-btn').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        renderUsChart(btn.dataset.mode);
      }});
    }});
    renderUsChart('intraday');

    // 2. TAIFEX Night Session 1-min Chart
    let nightChartInst = null;
    function renderNightChart(key) {{
      const ctx = document.getElementById('nightChart');
      if (!ctx) return;
      if (nightChartInst) nightChartInst.destroy();
      const obj = DATA[key] || {{}};
      const pts = obj.points || [];
      const ref = obj.ref;
      document.getElementById('nightChartTitle').textContent =
        `${{obj.name || '夜盤'}} 1 分鐘走勢圖（虛線 = 參考價 ${{ref ?? '—'}}）`;

      const labels = pts.map(p => p.t);
      const values = pts.map(p => p.c);
      const lastVal = values.length ? values[values.length - 1] : ref;
      const isUp = (ref != null && lastVal != null) ? lastVal >= ref : true;
      const lineColor = isUp ? '#f87171' : '#34d399';
      const fillColor = isUp ? 'rgba(248, 113, 113, 0.14)' : 'rgba(52, 211, 153, 0.14)';

      const datasets = [{{
        label: obj.name || '成交價',
        data: values,
        borderColor: lineColor,
        backgroundColor: fillColor,
        fill: true,
        borderWidth: 2.2,
        pointRadius: 0,
        tension: 0.15
      }}];

      if (ref != null && labels.length) {{
        datasets.push({{
          label: '參考價',
          data: labels.map(() => ref),
          borderColor: 'rgba(148, 163, 184, 0.65)',
          borderDash: [5, 5],
          borderWidth: 1.4,
          pointRadius: 0,
          fill: false
        }});
      }}

      nightChartInst = new Chart(ctx, {{
        type: 'line',
        data: {{ labels, datasets }},
        options: {{
          responsive: true,
          maintainAspectRatio: false,
          interaction: {{ mode: 'index', intersect: false }},
          plugins: {{
            legend: {{ labels: {{ color: '#e2e8f0', boxWidth: 12 }} }},
            tooltip: {{
              callbacks: {{
                label: (c) => {{
                  const v = c.parsed.y;
                  if (c.datasetIndex === 0 && ref) {{
                    const d = +(v - ref).toFixed(1);
                    const pct = +(((v - ref) / ref) * 100).toFixed(2);
                    return `${{c.dataset.label}}: ${{v.toLocaleString()}} (${{d >= 0 ? '+' : ''}}${{d}} / ${{pct >= 0 ? '+' : ''}}${{pct}}%)`;
                  }}
                  return `${{c.dataset.label}}: ${{v.toLocaleString()}}`;
                }}
              }}
            }}
          }},
          scales: {{
            x: {{ grid: commonGrid, ticks: {{ ...commonTick, maxTicksLimit: 10 }} }},
            y: {{ grid: commonGrid, ticks: commonTick }}
          }}
        }}
      }});
    }}

    document.querySelectorAll('#nightChartTabs .tab-btn').forEach(btn => {{
      btn.addEventListener('click', () => {{
        document.querySelectorAll('#nightChartTabs .tab-btn').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        renderNightChart(btn.dataset.sym);
      }});
    }});
    renderNightChart('txf');

    // 3. Taiwan 5 Heavyweights 1-Month Comparison Chart
    (function renderHwChart() {{
      const ctx = document.getElementById('hwChart');
      if (!ctx || !DATA.heavyweights.length) return;
      const longest = DATA.heavyweights.reduce((a, b) => (b.daily.length > a.daily.length ? b : a), DATA.heavyweights[0]);
      const labels = longest.daily.map(p => p.t);
      const datasets = DATA.heavyweights.map((hw, i) => ({{
        label: hw.name,
        data: normalizeSeries(hw.daily),
        borderColor: PALETTE[i % PALETTE.length],
        backgroundColor: PALETTE[i % PALETTE.length],
        borderWidth: 2.2,
        pointRadius: 0,
        tension: 0.25
      }}));
      new Chart(ctx, {{
        type: 'line',
        data: {{ labels, datasets }},
        options: {{
          responsive: true,
          maintainAspectRatio: false,
          interaction: {{ mode: 'index', intersect: false }},
          plugins: {{
            legend: {{ labels: {{ color: '#e2e8f0', boxWidth: 12 }} }},
            tooltip: {{
              callbacks: {{
                label: (c) => `${{c.dataset.label}}: ${{c.parsed.y > 0 ? '+' : ''}}${{c.parsed.y}}%`
              }}
            }}
          }},
          scales: {{
            x: {{ grid: commonGrid, ticks: {{ ...commonTick, maxTicksLimit: 10 }} }},
            y: {{
              grid: commonGrid,
              ticks: {{ ...commonTick, callback: v => (v > 0 ? '+' : '') + v + '%' }}
            }}
          }}
        }}
      }});
    }})();

    // 4. News source filter
    document.querySelectorAll('#newsFilterTabs .tab-btn').forEach(btn => {{
      btn.addEventListener('click', () => {{
        document.querySelectorAll('#newsFilterTabs .tab-btn').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        const src = btn.dataset.src;
        document.querySelectorAll('#rssNewsList li').forEach(li => {{
          li.style.display = (src === 'ALL' || li.dataset.src === src) ? 'flex' : 'none';
        }});
      }});
    }});
  </script>
</body>
</html>
"""


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", default=str(DATA_DIR / "latest_raw.json"))
    parser.add_argument("--analysis", default="")
    args = parser.parse_args()

    raw_path = Path(args.raw)
    if not raw_path.exists():
        raise FileNotFoundError(f"Raw data file not found: {raw_path}")

    with open(raw_path, "r", encoding="utf-8") as f:
        raw = json.load(f)

    date_str = raw.get("date", "unknown")
    analysis_path = Path(args.analysis) if args.analysis else (DATA_DIR / f"analysis_{date_str}.json")
    analysis = None
    if analysis_path.exists():
        with open(analysis_path, "r", encoding="utf-8") as f:
            analysis = json.load(f)
        print(f"Loaded AI analysis: {analysis_path.name}")
    else:
        print(f"No AI analysis file found at {analysis_path.name}; rendering data-only fallback.")

    archive_dates = load_archive_dates(date_str)

    # Write main index.html and dated archive copy
    index_html = render_html(raw, analysis, archive_dates, is_archive_page=False)
    archive_html = render_html(raw, analysis, archive_dates, is_archive_page=True)

    (DOCS_DIR / "index.html").write_text(index_html, encoding="utf-8")
    (ARCHIVE_DIR / f"{date_str}.html").write_text(archive_html, encoding="utf-8")
    (DOCS_DIR / ".nojekyll").write_text("", encoding="utf-8")
    (DOCS_DIR / "archive.json").write_text(
        json.dumps({"latest": archive_dates[0], "dates": archive_dates}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(f"Built docs/index.html and docs/archive/{date_str}.html (total archived days: {len(archive_dates)})")


if __name__ == "__main__":
    main()
