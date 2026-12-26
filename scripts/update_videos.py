#!/usr/bin/env python3
"""유튜브 채널(@i_roeum) RSS에서 최신 영상 3편을 받아 data/videos.json 을 갱신한다.

GitHub Actions(.github/workflows/update-videos.yml)에서 하루 1회 실행된다.
표준 라이브러리만 사용한다.
"""
from __future__ import annotations

import datetime as dt
import json
import pathlib
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET

CHANNEL_ID = "UC0wMG0dP4a6dElABlhi6l6A"  # https://www.youtube.com/@i_roeum
FEED_URL = f"https://www.youtube.com/feeds/videos.xml?channel_id={CHANNEL_ID}"
KST = dt.timezone(dt.timedelta(hours=9))
LIMIT = 3
ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "videos.json"

NS = {
    "a": "http://www.w3.org/2005/Atom",
    "yt": "http://www.youtube.com/xml/schemas/2015",
    "media": "http://search.yahoo.com/mrss/",
}
UA = "Mozilla/5.0 (compatible; iroeum-site-videos/1.0; +https://iroeum.github.io/)"


def fetch(url: str, method: str = "GET", timeout: int = 20) -> bytes:
    req = urllib.request.Request(url, method=method, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as res:
        return res.read() if method == "GET" else b""


def fetch_feed() -> bytes:
    last = None
    for attempt in range(3):
        try:
            return fetch(FEED_URL)
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"RSS 요청 실패: {last}")


def pick_thumb(video_id: str) -> str:
    """고화질(1280x720) 우선, 없으면 기본 썸네일(480x360)로 """
    maxres = f"https://i.ytimg.com/vi/{video_id}/maxresdefault.jpg"
    try:
        fetch(maxres, method="HEAD", timeout=10)
        return maxres
    except Exception:  # noqa: BLE001
        return f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"


def parse(feed: bytes) -> list[dict]:
    root = ET.fromstring(feed)
    rows = []
    for entry in root.findall("a:entry", NS):
        vid = entry.findtext("yt:videoId", default="", namespaces=NS).strip()
        if not vid:
            continue
        title = (entry.findtext("a:title", default="", namespaces=NS) or entry.findtext("media:group/media:title", default="", namespaces=NS) or "").strip()
        published = entry.findtext("a:published", default="", namespaces=NS).strip()
        try:
            when = dt.datetime.fromisoformat(published.replace("Z", "+00:00")).astimezone(KST)
        except ValueError:
            continue
        rows.append((when, vid, title))
    rows.sort(key=lambda r: r[0], reverse=True)
    out = []
    for when, vid, title in rows[:LIMIT]:
        out.append({
            "id": vid,
            "title": title,
            "date": when.strftime("%Y-%m-%d"),
            "url": f"https://www.youtube.com/watch?v={vid}",
            "thumb": pick_thumb(vid),
        })
    return out


def main() -> int:
    videos = parse(fetch_feed())
    if not videos:
        print("RSS 에서 영상을 찾지 못했습니다.", file=sys.stderr)
        return 1
    text = json.dumps(videos, ensure_ascii=False, indent=2) + "\n"
    OUT.parent.mkdir(parents=True, exist_ok=True)
    old = OUT.read_text(encoding="utf-8") if OUT.exists() else None
    if old == text:
        print("변경 없음 — data/videos.json 그대로")
        return 0
    OUT.write_text(text, encoding="utf-8")
    print("data/videos.json 갱신:")
    for v in videos:
        print(f"  - {v['date']} {v['id']} {v['title']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
