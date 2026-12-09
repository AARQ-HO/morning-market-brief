"""
Prints a compact, LLM-friendly summary of data/latest_raw.json (omitting long chart arrays)
so the scheduled morning agent can quickly draft data/analysis_YYYY-MM-DD.json.
"""

import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_PATH = BASE_DIR / "data" / "latest_raw.json"


def main() -> None:
    d = json.loads(RAW_PATH.read_text(encoding="utf-8"))
    print(f"DATE: {d['date']} | GENERATED: {d['generated_at_tw']}\n")

    print("=== US INDICES ===")
    for x in d["us_market"]["indices"]:
        print(f"- {x['name_zh']} ({x['symbol']}): {x['price']} ({x['change']} / {x['change_pct']}%) 5d={x['change_5d_pct']}% date={x['last_date']}")

    print("\n=== US LEADERS ===")
    for x in d["us_market"]["leaders"]:
        print(f"- {x['name_zh']} ({x['symbol']}): {x['price']} (1d={x['change_pct']}%, 5d={x['change_5d_pct']}%)")

    print("\n=== MACRO ===")
    for x in d["us_market"]["macro"]:
        print(f"- {x['name_zh']}: {x['price']}{x.get('unit','')} ({x['change_pct']}%)")

    print("\n=== TAIFEX NIGHT SESSION ===")
    tn = d["taifex_night"]
    print(f"Session type: {tn.get('session_type')}")
    if tn.get("txf"):
        t = tn["txf"]
        print(f"- TXF {t['name']} ({t['symbol_id']}): {t['price']} (chg={t['change']} / {t['change_pct']}%, ref={t['ref_price']}, hi={t['high']}, lo={t['low']}, vol={t['volume']})")
    if tn.get("tsmc_fut"):
        t = tn["tsmc_fut"]
        print(f"- TSMC Fut {t['name']} ({t['symbol_id']}): {t['price']} (chg={t['change']} / {t['change_pct']}%, ref={t['ref_price']}, vol={t['volume']})")

    print("\n=== TW MARKET & 5 HEAVYWEIGHTS ===")
    twii = d["tw_market"]["twii"]
    print(f"- TWII: {twii['price']} ({twii['change']} / {twii['change_pct']}%) date={twii['last_date']}")
    if d["tw_market"].get("tsmc_adr_calc"):
        a = d["tw_market"]["tsmc_adr_calc"]
        print(f"- TSMC ADR Calc: USD {a['tsm_adr_usd']} ({a['tsm_adr_change_pct']}%) x FX {a['usd_twd']} / 5 = NT$ {a['implied_twd']} (vs spot {a['spot_twd']}, premium {a['premium_pct']}%)")
    for x in d["tw_market"]["heavyweights"]:
        print(f"- {x['code']} {x['name_zh']}: {x['price']} (1d={x['change_pct']}%, 5d={x['change_5d_pct']}%)")

    print("\n=== TRUMP TRUTH SOCIAL (TOP 8) ===")
    for i, p in enumerate(d["trump"]["direct_posts"][:8], 1):
        if p.get("error"):
            continue
        print(f"{i}. [{p.get('published_tw')}] {p.get('text','')[:260]} | {p.get('link','')}")

    print("\n=== TRUMP RELATED NEWS (ZH TOP 6) ===")
    for i, n in enumerate(d["trump"]["related_news_zh"][:6], 1):
        print(f"{i}. [{n.get('published_tw')}] {n.get('title')} | {n.get('link')}")

    print("\n=== TW FINANCE NEWS (TOP 22) ===")
    for i, n in enumerate(d["tw_news"][:22], 1):
        print(f"{i}. [{n.get('source')} | {n.get('published_tw')}] {n.get('title')} | {n.get('link')}")


if __name__ == "__main__":
    main()
