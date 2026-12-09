"""
Morning Market Brief - Data Fetcher
Fetches:
  1. US Market Indices (^DJI, ^GSPC, ^IXIC, ^SOX), key tech/AI stocks, and macro indicators (with intraday & daily chart series)
  2. TAIFEX Night Session (TXF 台指期夜盤, MXF 小臺指, CDF 台積電期貨夜盤) + 1-minute intraday chart ticks
  3. Taiwan Weighted Index (^TWII) & 5 Heavyweights (2330 台積電, 2317 鴻海, 2454 聯發科, 2308 台達電, 2382 廣達) + 1-month trend data & TSMC ADR premium/discount
  4. Taiwan Financial News from RSS feeds (Yahoo 股市, 經濟日報, Google News TW Finance)
  5. Donald Trump's latest Truth Social posts (trumpstruth.org RSS) + related market news
"""

import html
import json
import re
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

import feedparser
import requests
import yfinance as yf
from bs4 import BeautifulSoup

TZ_TW = timezone(timedelta(hours=8))
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
    )
}

US_INDICES = [
    ("^DJI", "道瓊工業", "Dow Jones"),
    ("^GSPC", "標普 500", "S&P 500"),
    ("^IXIC", "那斯達克", "NASDAQ"),
    ("^SOX", "費城半導體", "PHLX Semi"),
]

US_LEADERS = [
    ("TSM", "台積電 ADR", "晶圓代工指標"),
    ("NVDA", "輝達 NVIDIA", "AI 伺服器核心"),
    ("AAPL", "蘋果 Apple", "鴻海／台積供應鏈"),
    ("AMD", "超微 AMD", "半導體／AI GPU"),
    ("AVGO", "博通 Broadcom", "AI ASIC／網通"),
    ("MSFT", "微軟 Microsoft", "雲端資本支出"),
]

US_MACRO = [
    ("^TNX", "美國 10 年期公債殖利率", "%"),
    ("DX-Y.NYB", "美元指數 DXY", ""),
    ("^VIX", "VIX 恐慌指數", ""),
    ("TWD=X", "美元／台幣匯率", "TWD"),
]

TW_HEAVYWEIGHTS = [
    ("2330.TW", "2330", "台積電", "TSMC", "半導體晶圓代工龍頭，搭配夜盤期貨與 TSM ADR 觀察"),
    ("2317.TW", "2317", "鴻海", "Hon Hai", "AI 伺服器機櫃與蘋果最大代工夥伴"),
    ("2454.TW", "2454", "聯發科", "MediaTek", "手機晶片與 ASIC 指標，受費半情緒影響高"),
    ("2308.TW", "2308", "台達電", "Delta Elec", "AI 伺服器電源與散熱解決方案龍頭"),
    ("2382.TW", "2382", "廣達", "Quanta", "AI 伺服器主力組裝廠，連動 NVDA／微軟"),
]


def safe_float(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        v = float(str(val).replace(",", "").strip())
        if v != v:  # NaN check
            return None
        return round(v, 4)
    except (ValueError, TypeError):
        return None


def strip_html(raw: str) -> str:
    if not raw:
        return ""
    text = BeautifulSoup(raw, "lxml").get_text(" ", strip=True)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def fetch_yf_quote_and_series(
    symbol: str,
    daily_period: str = "1mo",
    include_intraday: bool = False,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "symbol": symbol,
        "price": None,
        "prev_close": None,
        "change": None,
        "change_pct": None,
        "day_high": None,
        "day_low": None,
        "volume": None,
        "last_date": None,
        "daily_series": [],
        "intraday_series": [],
        "change_5d_pct": None,
        "error": None,
    }
    try:
        ticker = yf.Ticker(symbol)
        hist = ticker.history(period=daily_period, interval="1d")
        if hist.empty:
            result["error"] = "empty daily history"
            return result

        hist = hist.dropna(subset=["Close"])
        if hist.empty:
            result["error"] = "no close data"
            return result

        last_row = hist.iloc[-1]
        price = safe_float(last_row["Close"])
        prev_close = safe_float(hist.iloc[-2]["Close"]) if len(hist) >= 2 else safe_float(last_row["Open"])
        change = round(price - prev_close, 4) if (price is not None and prev_close is not None) else None
        change_pct = round((change / prev_close) * 100, 2) if (change is not None and prev_close) else None

        result["price"] = round(price, 2) if price is not None else None
        result["prev_close"] = round(prev_close, 2) if prev_close is not None else None
        result["change"] = round(change, 2) if change is not None else None
        result["change_pct"] = change_pct
        result["day_high"] = round(safe_float(last_row["High"]), 2) if safe_float(last_row["High"]) is not None else None
        result["day_low"] = round(safe_float(last_row["Low"]), 2) if safe_float(last_row["Low"]) is not None else None
        result["volume"] = int(last_row["Volume"]) if safe_float(last_row["Volume"]) is not None else None
        result["last_date"] = hist.index[-1].strftime("%Y-%m-%d")

        if len(hist) >= 6:
            base5 = safe_float(hist.iloc[-6]["Close"])
            if base5 and price is not None:
                result["change_5d_pct"] = round(((price - base5) / base5) * 100, 2)

        daily_series = []
        for idx, row in hist.tail(22).iterrows():
            c = safe_float(row["Close"])
            if c is not None:
                daily_series.append({"t": idx.strftime("%m/%d"), "c": round(c, 2)})
        result["daily_series"] = daily_series

        if include_intraday:
            # Fetch 5d 15m and take the latest trading session (or 5d for rich chart)
            intra = ticker.history(period="5d", interval="15m")
            if not intra.empty:
                intra = intra.dropna(subset=["Close"])
                if not intra.empty:
                    # Keep the most recent 2 trading sessions or last 40 points for smooth trend
                    last_day = intra.index[-1].date()
                    day_slice = intra[intra.index.date == last_day]
                    # If session just opened (<8 bars), include previous session too so the chart looks rich
                    use_slice = day_slice if len(day_slice) >= 10 else intra.tail(35)
                    intra_pts = []
                    for idx, row in use_slice.iterrows():
                        c = safe_float(row["Close"])
                        if c is not None:
                            dt_tw = idx.tz_convert(TZ_TW) if idx.tzinfo else idx
                            intra_pts.append({
                                "t": dt_tw.strftime("%m/%d %H:%M") if len(use_slice) != len(day_slice) else dt_tw.strftime("%H:%M"),
                                "c": round(c, 2),
                            })
                    result["intraday_series"] = intra_pts
    except Exception as e:
        result["error"] = str(e)
    return result


def fetch_us_market() -> dict[str, Any]:
    indices = []
    for sym, zh, en in US_INDICES:
        d = fetch_yf_quote_and_series(sym, daily_period="1mo", include_intraday=True)
        d["name_zh"] = zh
        d["name_en"] = en
        indices.append(d)

    leaders = []
    for sym, zh, tag in US_LEADERS:
        d = fetch_yf_quote_and_series(sym, daily_period="1mo", include_intraday=False)
        d["name_zh"] = zh
        d["tag"] = tag
        leaders.append(d)

    macro = []
    for sym, zh, unit in US_MACRO:
        d = fetch_yf_quote_and_series(sym, daily_period="1mo", include_intraday=False)
        d["name_zh"] = zh
        d["unit"] = unit
        macro.append(d)

    return {"indices": indices, "leaders": leaders, "macro": macro}


def parse_taifex_chart_ticks(symbol_id: str, session_headers: dict[str, str]) -> list[dict[str, Any]]:
    try:
        r = requests.post(
            "https://mis.taifex.com.tw/futures/api/getChartData1M",
            json={"SymbolID": symbol_id},
            headers=session_headers,
            timeout=12,
        )
        ticks = r.json().get("RtData", {}).get("Ticks", [])
        # Downsample if huge (>180 pts) to keep JSON/HTML snappy while preserving shape + endpoints
        step = max(1, len(ticks) // 140)
        pts = []
        for i, row in enumerate(ticks):
            if i % step != 0 and i != len(ticks) - 1:
                continue
            if len(row) >= 5:
                t_raw = str(row[0]).zfill(6)
                t_fmt = f"{t_raw[:2]}:{t_raw[2:4]}"
                c = safe_float(row[4])
                if c is not None:
                    pts.append({"t": t_fmt, "c": round(c, 2)})
        return pts
    except Exception:
        return []


def fetch_taifex_night_session() -> dict[str, Any]:
    h = {**HEADERS, "Content-Type": "application/json"}
    res: dict[str, Any] = {
        "session_type": "night",
        "txf": None,
        "txf_chart": [],
        "tsmc_fut": None,
        "tsmc_fut_chart": [],
        "tsmc_mini_fut": None,
        "mxf": None,
        "error": None,
    }
    try:
        # Try Night session (MarketType="1") first; if empty (e.g., before 15:00 when MIS resets), note fallback
        r = requests.post(
            "https://mis.taifex.com.tw/futures/api/getQuoteList",
            json={
                "MarketType": "1",
                "SymbolType": "F",
                "KindID": "1",
                "CID": "TXF",
                "ExpireMonth": "",
                "RowSize": "全部",
                "PageNo": "",
                "SortColumn": "",
                "AscDesc": "A",
            },
            headers=h,
            timeout=12,
        )
        qlist = r.json().get("RtData", {}).get("QuoteList", []) or []
        near_txf = next(
            (q for q in qlist if q.get("SymbolID", "").endswith("-M") and "/" not in q.get("SymbolID", "")),
            None,
        )

        # If night session has no traded price (e.g. weekend/daytime reset), fall back to MarketType="0"
        if not near_txf or not safe_float(near_txf.get("CLastPrice")):
            r0 = requests.post(
                "https://mis.taifex.com.tw/futures/api/getQuoteList",
                json={
                    "MarketType": "0",
                    "SymbolType": "F",
                    "KindID": "1",
                    "CID": "TXF",
                    "ExpireMonth": "",
                    "RowSize": "全部",
                    "PageNo": "",
                    "SortColumn": "",
                    "AscDesc": "A",
                },
                headers=h,
                timeout=12,
            )
            qlist0 = r0.json().get("RtData", {}).get("QuoteList", []) or []
            near_day = next(
                (q for q in qlist0 if q.get("SymbolID", "").endswith("-F") and "/" not in q.get("SymbolID", "")),
                None,
            )
            if near_day and safe_float(near_day.get("CLastPrice")):
                near_txf = near_day
                res["session_type"] = "day_fallback"

        if near_txf:
            last_p = safe_float(near_txf.get("CLastPrice"))
            ref_p = safe_float(near_txf.get("CRefPrice"))
            diff = safe_float(near_txf.get("CDiff"))
            if diff is None and last_p is not None and ref_p is not None:
                diff = round(last_p - ref_p, 2)
            rate = safe_float(near_txf.get("CDiffRate"))
            if rate is None and diff is not None and ref_p:
                rate = round((diff / ref_p) * 100, 2)

            sym_id = near_txf.get("SymbolID", "")
            res["txf"] = {
                "symbol_id": sym_id,
                "name": near_txf.get("DispCName", "臺指期近月"),
                "price": round(last_p, 2) if last_p is not None else None,
                "ref_price": round(ref_p, 2) if ref_p is not None else None,
                "change": round(diff, 2) if diff is not None else None,
                "change_pct": round(rate, 2) if rate is not None else None,
                "high": safe_float(near_txf.get("CHighPrice")),
                "low": safe_float(near_txf.get("CLowPrice")),
                "open": safe_float(near_txf.get("COpenPrice")),
                "volume": int(safe_float(near_txf.get("CTotalVolume")) or 0),
                "time": near_txf.get("CTime", ""),
            }
            res["txf_chart"] = parse_taifex_chart_ticks(sym_id, h)

            # Derive contract suffix (e.g. "L6-M" from "TXFL6-M") to query TSMC futures & MXF
            if len(sym_id) > 3 and sym_id.startswith("TXF"):
                suffix = sym_id[3:]
                related_ids = [f"CDF{suffix}", f"QFF{suffix}", f"MXF{suffix}"]
                rd = requests.post(
                    "https://mis.taifex.com.tw/futures/api/getQuoteDetail",
                    json={"SymbolID": related_ids},
                    headers=h,
                    timeout=12,
                )
                details = rd.json().get("RtData", {}).get("QuoteList", []) or []
                for q in details:
                    sid = q.get("SymbolID", "")
                    if not sid:
                        continue
                    lp = safe_float(q.get("CLastPrice"))
                    rp = safe_float(q.get("CRefPrice"))
                    df = round(lp - rp, 2) if (lp is not None and rp is not None) else None
                    rt = round((df / rp) * 100, 2) if (df is not None and rp) else None
                    item = {
                        "symbol_id": sid,
                        "name": q.get("DispCName", sid),
                        "price": round(lp, 2) if lp is not None else None,
                        "ref_price": round(rp, 2) if rp is not None else None,
                        "change": df,
                        "change_pct": rt,
                        "high": safe_float(q.get("CHighPrice")),
                        "low": safe_float(q.get("CLowPrice")),
                        "volume": int(safe_float(q.get("CTotalVolume")) or 0),
                        "time": q.get("CTime", ""),
                    }
                    if sid.startswith("CDF"):
                        res["tsmc_fut"] = item
                        res["tsmc_fut_chart"] = parse_taifex_chart_ticks(sid, h)
                    elif sid.startswith("QFF"):
                        res["tsmc_mini_fut"] = item
                    elif sid.startswith("MXF"):
                        res["mxf"] = item
    except Exception as e:
        res["error"] = str(e)
    return res


def fetch_tw_market(us_market: dict[str, Any]) -> dict[str, Any]:
    twii = fetch_yf_quote_and_series("^TWII", daily_period="1mo", include_intraday=False)
    twii["name_zh"] = "台灣加權指數"

    heavyweights = []
    for sym, code, zh, en, desc in TW_HEAVYWEIGHTS:
        d = fetch_yf_quote_and_series(sym, daily_period="1mo", include_intraday=False)
        d["code"] = code
        d["name_zh"] = zh
        d["name_en"] = en
        d["desc"] = desc
        heavyweights.append(d)

    # Calculate TSMC ADR implied TWD price & premium/discount (1 ADR = 5 ordinary shares)
    tsm_adr = next((x for x in us_market["leaders"] if x["symbol"] == "TSM"), None)
    usd_twd = next((x for x in us_market["macro"] if x["symbol"] == "TWD=X"), None)
    tsmc_tw = next((x for x in heavyweights if x["code"] == "2330"), None)

    adr_calc = None
    if (
        tsm_adr and tsm_adr.get("price")
        and usd_twd and usd_twd.get("price")
        and tsmc_tw and tsmc_tw.get("price")
    ):
        implied_twd = round((tsm_adr["price"] * usd_twd["price"]) / 5.0, 2)
        premium_pct = round(((implied_twd - tsmc_tw["price"]) / tsmc_tw["price"]) * 100, 2)
        adr_calc = {
            "tsm_adr_usd": tsm_adr["price"],
            "tsm_adr_change_pct": tsm_adr["change_pct"],
            "usd_twd": usd_twd["price"],
            "implied_twd": implied_twd,
            "spot_twd": tsmc_tw["price"],
            "premium_pct": premium_pct,
        }

    return {
        "twii": twii,
        "heavyweights": heavyweights,
        "tsmc_adr_calc": adr_calc,
    }


def parse_rss_time(entry: Any) -> str:
    raw = entry.get("published") or entry.get("updated") or ""
    if not raw:
        return ""
    try:
        dt = parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(TZ_TW).strftime("%m/%d %H:%M")
    except Exception:
        return raw[:16]


def fetch_rss_items(url: str, source_name: str, limit: int = 12) -> list[dict[str, Any]]:
    items = []
    try:
        r = requests.get(url, headers=HEADERS, timeout=12)
        r.raise_for_status()
        feed = feedparser.parse(r.content)
        for e in feed.entries[:limit]:
            title = strip_html(e.get("title", ""))
            link = e.get("link", "")
            summary = strip_html(e.get("summary", ""))
            if len(summary) > 260:
                summary = summary[:257] + "..."
            if title:
                items.append({
                    "source": source_name,
                    "title": title,
                    "link": link,
                    "published_tw": parse_rss_time(e),
                    "summary": summary,
                })
    except Exception as e:
        items.append({"source": source_name, "error": str(e)})
    return items


def fetch_tw_finance_news() -> list[dict[str, Any]]:
    feeds = [
        ("Yahoo 股市・台股", "https://tw.stock.yahoo.com/rss?category=tw-market", 15),
        ("Yahoo 股市・國際", "https://tw.stock.yahoo.com/rss?category=intl-markets", 12),
        ("經濟日報・股市", "https://money.udn.com/rssfeed/news/1001/5590/5607?ch=money", 12),
        ("Google 財經焦點", "https://news.google.com/rss/headlines/section/topic/BUSINESS?hl=zh-TW&gl=TW&ceid=TW:zh-Hant", 15),
    ]
    all_items: list[dict[str, Any]] = []
    seen_titles: set[str] = set()
    for src, url, lim in feeds:
        for item in fetch_rss_items(url, src, lim):
            if "error" in item:
                continue
            norm = re.sub(r"[\s\W]+", "", item["title"])[:20]
            if norm in seen_titles:
                continue
            seen_titles.add(norm)
            all_items.append(item)
    return all_items


def fetch_trump_posts() -> dict[str, Any]:
    direct_posts: list[dict[str, Any]] = []
    try:
        r = requests.get("https://trumpstruth.org/feed", headers=HEADERS, timeout=15)
        r.raise_for_status()
        feed = feedparser.parse(r.content)
        for e in feed.entries[:20]:
            text = strip_html(e.get("summary", "") or e.get("title", ""))
            title = strip_html(e.get("title", ""))
            if not text:
                text = title
            # Skip empty pure-repost/media stubs only if completely blank
            if not text:
                continue
            direct_posts.append({
                "published_tw": parse_rss_time(e),
                "text": text[:600] + ("..." if len(text) > 600 else ""),
                "link": e.get("link", ""),
            })
    except Exception as e:
        direct_posts.append({"error": str(e)})

    related_zh = fetch_rss_items(
        "https://news.google.com/rss/search?q=%E5%B7%9D%E6%99%AE+(%E9%97%9C%E7%A8%85+OR+%E8%81%AF%E6%BA%96%E6%9C%83+OR+%E7%BE%8E%E8%82%A1+OR+%E5%8F%B0%E7%A9%8D%E9%9B%BB+OR+%E6%99%B6%E7%89%87)+when:2d&hl=zh-TW&gl=TW&ceid=TW:zh-Hant",
        "Google 新聞・川普財經",
        limit=10,
    )
    related_zh = [x for x in related_zh if "error" not in x]

    related_en = fetch_rss_items(
        "https://news.google.com/rss/search?q=Trump+%22Truth+Social%22+(tariff+OR+Fed+OR+stock+OR+China+OR+economy)+when:2d&hl=en-US&gl=US&ceid=US:en",
        "Google News US",
        limit=8,
    )
    related_en = [x for x in related_en if "error" not in x]

    return {
        "direct_posts": direct_posts[:12],
        "related_news_zh": related_zh,
        "related_news_en": related_en,
    }


def main() -> None:
    now_tw = datetime.now(TZ_TW)
    date_str = now_tw.strftime("%Y-%m-%d")

    print(f"[{now_tw.strftime('%Y-%m-%d %H:%M:%S')} TST] Fetching US market...")
    us_market = fetch_us_market()

    print("Fetching TAIFEX night session...")
    taifex_night = fetch_taifex_night_session()

    print("Fetching TW heavyweights & TWII...")
    tw_market = fetch_tw_market(us_market)

    print("Fetching TW financial news...")
    tw_news = fetch_tw_finance_news()

    print("Fetching Trump Truth Social posts & news...")
    trump = fetch_trump_posts()

    payload = {
        "date": date_str,
        "generated_at_tw": now_tw.strftime("%Y-%m-%d %H:%M TST"),
        "us_market": us_market,
        "taifex_night": taifex_night,
        "tw_market": tw_market,
        "tw_news": tw_news,
        "trump": trump,
    }

    dated_path = DATA_DIR / f"raw_{date_str}.json"
    latest_path = DATA_DIR / "latest_raw.json"
    with open(dated_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    with open(latest_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print(
        f"Saved {dated_path.name}: "
        f"US indices={len(us_market['indices'])}, "
        f"TXF ticks={len(taifex_night['txf_chart'])}, "
        f"TW heavyweights={len(tw_market['heavyweights'])}, "
        f"TW news={len(tw_news)}, "
        f"Trump posts={len(trump['direct_posts'])}"
    )


if __name__ == "__main__":
    main()
