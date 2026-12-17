import csv
import json
import os
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from urllib.parse import quote
import requests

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
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    )
}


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


def parse_rss(xml_text: str, source: str, keyword: str) -> list[dict]:
  items = []
  try:
    root = ET.fromstring(xml_text)
    for node in root.findall(".//item")[:15]:
      title = (node.findtext("title") or "").strip()
      link = (node.findtext("link") or "").strip()
      pub_date = (node.findtext("pubDate") or "").strip()
      if not title:
        continue
      uid = link or f"{source}:{title}"
      items.append({
          "id": f"{source}:{uid}",
          "source": source,
          "region": "KR",
          "keyword": keyword,
          "title": title,
          "snippet": f"发布时间: {pub_date}" if pub_date else "韩国区实时抓取",
          "url": link,
          "collected_at": now_iso(),
      })
  except Exception as e:
    print(f"[WARN] 解析 RSS 失败 ({source}): {e}")
  return items


def fetch_kr_top_news() -> list[dict]:
  """抓取 Google News 韩国区（KR）实时热门条目"""
  url = "https://news.google.com/rss?hl=ko&gl=KR&ceid=KR:ko"
  try:
    resp = requests.get(url, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    return parse_rss(resp.text, "google_trends_kr", "KR 실시간 토픽")
  except Exception as e:
    print(f"[WARN] 韩国区热门 RSS 抓取异常: {e}")
    return []


def fetch_keyword_search_kr() -> list[dict]:
  """按关键词检索韩国区近期结果（优先 Serper，无 Key 时走 Google News KR 关键词 RSS）"""
  results = []
  if SERPER_API_KEY:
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
        for item in resp.json().get("organic", []):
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
        print(f"[WARN] Serper 关键词 '{kw}' 检索失败: {e}")
    return results

  print("[INFO] 未配置 SERPER_API_KEY，改用 Google News KR 关键词 RSS 检索。")
  for kw in SEARCH_KEYWORDS:
    try:
      rss_url = (
          f"https://news.google.com/rss/search?q={quote(kw)}"
          "&hl=ko&gl=KR&ceid=KR:ko"
      )
      resp = requests.get(rss_url, headers=HEADERS, timeout=20)
      resp.raise_for_status()
      results.extend(parse_rss(resp.text, "keyword_search_kr", kw))
      time.sleep(0.8)
    except Exception as e:
      print(f"[WARN] 关键词 '{kw}' RSS 检索失败: {e}")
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
  fetched = fetch_kr_top_news() + fetch_keyword_search_kr()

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
