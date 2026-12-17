import csv
import json
import os
import time
from datetime import datetime, timezone
import requests
from pytrends.request import TrendReq

OUTPUT_JSON = "trends_kr.json"
OUTPUT_CSV = "trends_kr.csv"
SEEN_FILE = "seen_kr_items.json"

SEARCH_KEYWORDS = [
    "AI 영상 템플릿",
    "AI 비디오 템플릿",
    "캡컷 템플릿 AI",
    "AI 이펙트",
    "AI 밈",
    "AI 합성 영상",
    "ai video template",
    "ai effect tiktok",
]

SERPER_API_KEY = os.getenv("SERPER_API_KEY", "")


def now_iso() -> str:
  return datetime.now(timezone.utc).isoformat()


def load_json_list(path: str) -> list:
  if not os.path.exists(path):
    return []
  with open(path, "r", encoding="utf-8") as f:
    return json.load(f)


def save_json_list(path: str, data: list) -> None:
  with open(path, "w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=2)


def load_seen() -> set:
  if not os.path.exists(SEEN_FILE):
    return set()
  with open(SEEN_FILE, "r", encoding="utf-8") as f:
    return set(json.load(f))


def save_seen(seen: set) -> None:
  with open(SEEN_FILE, "w", encoding="utf-8") as f:
    json.dump(sorted(seen), f, ensure_ascii=False, indent=2)


def fetch_google_trends_kr() -> list[dict]:
  results = []
  try:
    pytrends = TrendReq(hl="ko-KR", tz=540, retries=2, backoff_factor=1.0)
    trending_df = pytrends.trending_searches(pn="south_korea")
    if trending_df is not None and not trending_df.empty:
      for term in trending_df[0].tolist()[:20]:
        term_str = str(term).strip()
        if term_str:
          results.append({
              "id": f"gtrends_kr:{term_str}",
              "source": "google_trends_kr",
              "region": "KR",
              "keyword": term_str,
              "title": term_str,
              "snippet": "Google Trends 韩国区当日热门搜索词",
              "url": (
                  "https://trends.google.com/trends/explore?geo=KR&q="
                  + requests.utils.quote(term_str)
              ),
              "collected_at": now_iso(),
          })
    time.sleep(2)

    seed_kw = ["AI 템플릿", "AI 영상", "캡컷"]
    pytrends.build_payload(kw_list=seed_kw, timeframe="now 7-d", geo="KR")
    related = pytrends.related_queries()
    for kw, bundle in (related or {}).items():
      rising_df = bundle.get("rising")
      if rising_df is not None and not rising_df.empty:
        for _, row in rising_df.head(10).iterrows():
          q = str(row.get("query", "")).strip()
          val = str(row.get("value", ""))
          if q:
            results.append({
                "id": f"gtrends_rising:{q}",
                "source": "google_trends_rising_kr",
                "region": "KR",
                "keyword": kw,
                "title": f"{q} (飙升: {val})",
                "snippet": f"围绕「{kw}」近7天在韩国区搜索上升的相关词",
                "url": (
                    "https://trends.google.com/trends/explore?geo=KR&date=now"
                    " 7-d&q="
                    + requests.utils.quote(q)
                ),
                "collected_at": now_iso(),
            })
      time.sleep(1.5)
  except Exception as e:
    print(f"[WARN] Google Trends KR 抓取异常: {e}")
  return results


def fetch_keyword_search_kr() -> list[dict]:
  if not SERPER_API_KEY:
    print("[INFO] 未配置 SERPER_API_KEY，本次仅抓取 Google Trends KR。")
    return []

  results = []
  headers = {
      "X-API-KEY": SERPER_API_KEY,
      "Content-Type": "application/json",
  }
  for kw in SEARCH_KEYWORDS:
    try:
      payload = {
          "q": kw,
          "gl": "kr",
          "hl": "ko",
          "tbs": "qdr:d4",
          "num": 10,
      }
      resp = requests.post(
          "https://google.serper.dev/search",
          headers=headers,
          json=payload,
          timeout=20,
      )
      resp.raise_for_status()
      data = resp.json()
      for item in data.get("organic", []):
        link = item.get("link", "")
        title = item.get("title", "")
        snippet = item.get("snippet", "")
        uid = link or f"{kw}:{title}"
        results.append({
            "id": f"search_kr:{uid}",
            "source": "keyword_search_kr",
            "region": "KR",
            "keyword": kw,
            "title": title,
            "snippet": snippet,
            "url": link,
            "collected_at": now_iso(),
        })
      time.sleep(1)
    except Exception as e:
      print(f"[WARN] 关键词 '{kw}' 检索失败: {e}")
  return results


def save_csv(rows: list[dict]) -> None:
  fieldnames = [
      "collected_at",
      "source",
      "keyword",
      "title",
      "snippet",
      "url",
      "id",
  ]
  with open(OUTPUT_CSV, "w", newline="", encoding="utf-8-sig") as f:
    writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
      writer.writerow(row)


def main():
  seen = load_seen()
  all_records = load_json_list(OUTPUT_JSON)
  fetched = fetch_google_trends_kr() + fetch_keyword_search_kr()

  new_items = []
  for item in fetched:
    if item["id"] not in seen:
      seen.add(item["id"])
      new_items.append(item)

  if new_items:
    all_records = new_items + all_records
    save_json_list(OUTPUT_JSON, all_records)
    save_csv(all_records)
    save_seen(seen)

  print(
      f"本次抓取 {len(fetched)} 条，新增去重 {len(new_items)} 条，累计"
      f" {len(all_records)} 条。"
  )


if __name__ == "__main__":
  main()
