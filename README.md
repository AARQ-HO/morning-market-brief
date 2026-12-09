# 晨間市場戰報 (Morning Market Brief)

由本機 **Antigravity Scheduled Automation** 每日自動喚醒執行的晨間財經戰報系統，產出含互動走勢圖的靜態網頁並部署至 **GitHub Pages**。

## 追蹤內容
1. **川普社群動態（Truth Social）**：直接抓取 Truth Social 公開存檔與財經相關發言，整理對股市、關稅與聯準會的影響。
2. **台灣財經晨報**：彙整 Yahoo 股市、經濟日報、Google 財經焦點，去重並分類重點。
3. **台股夜盤與五大權值股**：
   - 臺灣期貨交易所（TAIFEX MIS）**台指期夜盤**與**台積電期貨夜盤** 1 分鐘即時走勢圖
   - **台積電 ADR（TSM）** 匯率換算與折溢價
   - 五大權值股追蹤：**台積電（2330）、鴻海（2317）、聯發科（2454）、台達電（2308）、廣達（2382）** 近一月走勢對比
4. **美股表現與走勢**：道瓊、標普 500、那斯達克、費城半導體四大指數分時／月線走勢圖，加上輝達、蘋果、博通、超微、微軟與 10 年期美債、美元指數、VIX。

## 手動執行方式

```powershell
cd D:\AI\GeminiAntigravity\morning-market-brief
.\.venv\Scripts\python.exe scripts\fetch_data.py
.\.venv\Scripts\python.exe scripts\build_site.py
```

## AI 晨間整理欄位格式（`data/analysis_YYYY-MM-DD.json`）

每日排程執行完 `fetch_data.py` 後，Antigravity 會讀取 `data/latest_raw.json`，產出繁體中文分析檔 `data/analysis_YYYY-MM-DD.json`：

```json
{
  "market_sentiment": "偏多",
  "headline_summary": "開盤前 2-3 句核心總結",
  "key_takeaways": ["看點 1", "看點 2", "看點 3"],
  "us_market_analysis": "美股四大指數與科技權值股解讀",
  "tw_night_and_heavyweights_analysis": "台指期夜盤、台積電期貨與五大權值股開盤前瞻",
  "trump_digest": [
    {
      "time_tw": "MM/DD HH:MM",
      "title": "繁中重點標題",
      "summary_zh": "貼文翻譯與市場影響簡評",
      "market_impact": "偏多 / 偏空 / 中性關注",
      "link": "https://..."
    }
  ],
  "tw_news_curated": [
    {
      "category": "大盤焦點 / 半導體與AI / 總經政策 / 權值股動態",
      "source": "來源名稱",
      "title": "新聞標題",
      "takeaway": "一句話重點與影響",
      "link": "https://..."
    }
  ]
}
```
