#!/usr/bin/env python3
"""유튜브 채널(@i_roeum) RSS에서 최신 영상 3편을 받아 data/videos.json 을 갱신하고,
같은 피드의 최근 15편 중 게임 도감 게임과 일치하는 새 회차를 data/games.json 에 누적한다.
추가로, oEmbed 로 각 회차의 공개 여부를 확인해 명확히 비공개·삭제된 회차(HTTP 401/403/404)만
도감에서 제거한다. 타임아웃·429·5xx·네트워크 오류는 그대로 유지한다.

GitHub Actions(.github/workflows/update-videos.yml)에서 하루 1회 실행된다.
표준 라이브러리만 사용한다.
"""
from __future__ import annotations

import datetime as dt
import json
import pathlib
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

CHANNEL_ID = "UC0wMG0dP4a6dElABlhi6l6A"  # https://www.youtube.com/@i_roeum
FEED_URL = f"https://www.youtube.com/feeds/videos.xml?channel_id={CHANNEL_ID}"
KST = dt.timezone(dt.timedelta(hours=9))
LIMIT = 3
GAME_FEED_LIMIT = 15  # RSS 는 최근 15편까지 준다
ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "videos.json"
GAMES = ROOT / "data" / "games.json"

NS = {
    "a": "http://www.w3.org/2005/Atom",
    "yt": "http://www.youtube.com/xml/schemas/2015",
    "media": "http://search.yahoo.com/mrss/",
}
UA = "Mozilla/5.0 (compatible; iroeum-site-videos/1.0; +https://iroeum.github.io/)"
BRACKET_RE = re.compile(r"\[([^\[\]]+)\]")
# oEmbed 로 회차 공개 여부 확인 (API 키 불필요). 공개 200, 비공개·삭제는 보통 401/403/404
OEMBED_URL = "https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v={vid}&format=json"
GONE_STATUSES = frozenset({401, 403, 404})
PRUNE_DELAY = 0.2  # 회차별 확인 사이 대기(초)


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


def parse(feed: bytes) -> list[tuple[dt.datetime, str, str]]:
    """RSS 항목을 (KST 시각, 영상 ID, 제목) 최신순으로 반환."""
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
    return rows


def video_entry(when: dt.datetime, vid: str, title: str) -> dict:
    return {
        "id": vid,
        "title": title,
        "date": when.strftime("%Y-%m-%d"),
        "url": f"https://www.youtube.com/watch?v={vid}",
        "thumb": pick_thumb(vid),
    }


def check_episode_public(video_id: str, timeout: int = 15) -> str:
    """oEmbed 응답으로 회차 상태를 분류한다.
    'public'(200) | 'gone'(401/403/404 — 명확한 비공개·삭제) | 'unknown'(그 외 일시 오류)."""
    url = OEMBED_URL.format(vid=urllib.parse.quote(video_id, safe=""))
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            body = res.read()
            return "public" if body else "unknown"
    except urllib.error.HTTPError as exc:
        return "gone" if exc.code in GONE_STATUSES else "unknown"
    except Exception:  # noqa: BLE001 — 타임아웃·네트워크 오류 등은 절대 삭제 사유가 아니다
        return "unknown"


def prune_unavailable(data: dict, checker=None, delay: float = PRUNE_DELAY) -> bool:
    """게임 도감 회차 중 명확히 비공개·삭제된 것만 제거한다.
    - 'gone' 응답만 제거, 'unknown'은 유지.
    - 200이 아닌 응답이 전체의 과반수면 YouTube 차단·이상으로 보고 삭제를 전부 보류.
    - 회차가 전부 비면 게임 카드도 games 에서 뺀다(로그에 명시).
    반환값: data 가 실제로 바뀌었으면 True."""
    check = check_episode_public if checker is None else checker
    games = data["games"]
    ids: list[str] = []
    seen: set[str] = set()
    for g in games:
        if not isinstance(g, dict) or not isinstance(g.get("episodes"), list):
            continue
        for ep in g["episodes"]:
            if isinstance(ep, dict) and ep.get("id"):
                vid = str(ep["id"])
                if vid not in seen:
                    seen.add(vid)
                    ids.append(vid)
    if not ids:
        print("  회차 공개 여부 확인 생략 — 확인할 회차 없음")
        return False
    status: dict[str, str] = {}
    for i, vid in enumerate(ids):
        status[vid] = check(vid)
        if delay and i < len(ids) - 1:
            time.sleep(delay)
    gone = {vid for vid, s in status.items() if s == "gone"}
    failed = [vid for vid, s in status.items() if s != "public"]
    unknown = len(failed) - len(gone)
    print(f"  oEmbed 확인: 공개 {len(ids) - len(failed)} / 비공개·삭제 {len(gone)} / 일시 오류 {unknown} (전체 {len(ids)}회차)")
    if len(failed) * 2 > len(ids):
        print(f"  전체의 과반수({len(failed)}/{len(ids)})가 200이 아니어서 YouTube 차단·이상으로 간주 — 삭제 전부 보류", file=sys.stderr)
        return False
    if not gone:
        print("  비공개·삭제 회차 없음 — 도감 그대로")
        return False
    changed = False
    emptied: list[dict] = []
    for g in games:
        if not isinstance(g, dict) or not isinstance(g.get("episodes"), list):
            continue
        keep = []
        for ep in g["episodes"]:
            vid = str(ep.get("id")) if isinstance(ep, dict) and ep.get("id") else None
            if vid in gone:
                print(f"  - {g.get('name')} 회차 제거(비공개·삭제 응답): {vid} {ep.get('title', '')}")
                changed = True
            else:
                keep.append(ep)
        if len(keep) != len(g["episodes"]):
            g["episodes"] = keep
            if not keep:
                emptied.append(g)
    if emptied:
        for g in emptied:
            print(f"  - 게임 카드 제거(남은 회차 0개): {g.get('name')} ({g.get('id')})")
        gone_ids = {id(g) for g in emptied}
        games[:] = [g for g in games if id(g) not in gone_ids]
    return changed


def load_games() -> dict | None:
    if not GAMES.exists():
        return None
    try:
        data = json.loads(GAMES.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"data/games.json 읽기 실패: {exc}", file=sys.stderr)
        return None
    if not isinstance(data, dict) or not isinstance(data.get("games"), list):
        return None
    return data


def _tag_matches(tag: str, name: str) -> bool:
    """대괄호 태그가 게임 이름으로 시작하거나('어 리틀 투 더 레프트 DLC' 등),
    태그 안 괄호의 영문 이름('Go-Go Town!' 등)이 정확히 같을 때만 일치로 본다."""
    n = name.strip().lower()
    if not n:
        return False
    t = tag.strip().lower()
    if t == n:
        return True
    if t.startswith(n) and (len(t) == len(n) or t[len(n)] in " ("):
        # '고고-타운 2' 처럼 뒤에 숫자가 붙은 속편은 다른 게임으로 본다
        return not t[len(n):].strip()[:1].isdigit()
    for inner in re.findall(r"\(([^()]+)\)", tag):
        if inner.strip().lower() == n:
            return True
    return False


def match_games(title: str, games: list) -> list[dict]:
    """제목의 대괄호 태그 [게임명 ...] 안에서만 게임을 찾는다(잡담·생일 방송 오인 방지)."""
    tags = BRACKET_RE.findall(title or "")
    if not tags:
        return []
    hits = []
    for g in games:
        if not isinstance(g, dict):
            continue
        names = [str(g.get("name") or ""), str(g.get("en") or "")]
        if any(_tag_matches(tag, name) for tag in tags for name in names):
            hits.append(g)
    return hits


def update_games(rows: list[tuple[dt.datetime, str, str]]) -> bool:
    """최근 15편 중 기존 게임과 맞는 새 회차만 episodes 끝에 누적하고,
    명확히 비공개·삭제된 회차는 prune_unavailable 로 제거한다.
    그 외 기존 데이터는 덮어쓰거나 지우지 않는다."""
    data = load_games()
    if data is None:
        print("data/games.json 없음 — 게임 회차 갱신 생략")
        return False
    games = data["games"]
    known: dict[int, set[str]] = {}
    for g in games:
        if not isinstance(g, dict):
            continue
        eps = g.get("episodes")
        if not isinstance(eps, list):
            g["episodes"] = eps = []
        known[id(g)] = {str(ep.get("id")) for ep in eps if isinstance(ep, dict) and ep.get("id")}
    changed = False
    for when, vid, title in reversed(rows[:GAME_FEED_LIMIT]):  # 오래된 순으로 append
        for g in match_games(title, games):
            if vid in known[id(g)]:
                continue
            thumb = pick_thumb(vid)
            g["episodes"].append({
                "id": vid,
                "title": title,
                "date": when.strftime("%Y-%m-%d"),
                "url": f"https://www.youtube.com/watch?v={vid}",
                "thumb": thumb,
            })
            known[id(g)].add(vid)
            changed = True
            print(f"  + {g.get('name')} 회차 추가: {when.strftime('%Y-%m-%d')} {vid} {title}")
    if prune_unavailable(data):
        changed = True
    if not changed:
        print("변경 없음 — data/games.json 그대로")
        return False
    data["updatedAt"] = dt.datetime.now(KST).strftime("%Y-%m-%d")
    GAMES.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return True


def main() -> int:
    rows = parse(fetch_feed())
    if not rows:
        print("RSS 에서 영상을 찾지 못했습니다.", file=sys.stderr)
        return 1
    videos = [video_entry(when, vid, title) for when, vid, title in rows[:LIMIT]]
    text = json.dumps(videos, ensure_ascii=False, indent=2) + "\n"
    OUT.parent.mkdir(parents=True, exist_ok=True)
    old = OUT.read_text(encoding="utf-8") if OUT.exists() else None
    if old == text:
        print("변경 없음 — data/videos.json 그대로")
    else:
        OUT.write_text(text, encoding="utf-8")
        print("data/videos.json 갱신:")
        for v in videos:
            print(f"  - {v['date']} {v['id']} {v['title']}")
    update_games(rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
