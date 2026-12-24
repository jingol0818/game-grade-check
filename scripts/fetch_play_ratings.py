# -*- coding: utf-8 -*-
"""게임물관리위원회 목록에 없는 모바일 게임의 한국 Google Play 표시 등급을 받는다.

사용: python3 scripts/fetch_play_ratings.py
- 앱 번호는 data/play_apps.json에 미리 적어 둔 것만 쓴다. 사람이 제목과 회사를 대조한 뒤 추가한다.
- robots.txt가 허용하는 게임 화면(/store/apps/details)만 게임마다 한 번, 간격을 두고 읽는다. 검색 화면은 쓰지 않는다.
- 제목이나 회사가 적어 둔 것과 달라지면 저장하지 않고 알려 준다.
- check_ratings.py로 사람이 적은 등급은 건드리지 않는다.
"""
import datetime
import html
import json
import re
import sys
import time
import urllib.request
import urllib.robotparser
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
AGENT = "game-grade-check/1.0"
RATINGS = {"전체이용가", "12세이용가", "15세이용가", "청소년이용불가"} | {f"{n}세 이상" for n in (3, 7, 12, 15, 16, 17, 18, 19)}


def pick(pattern, page):
    m = re.search(pattern, page, re.S)
    return html.unescape(m.group(1)).strip() if m else ""


def read(url):
    req = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept-Language": "ko-KR"})
    page = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "replace")
    return (pick(r"<title[^>]*>(.*?)</title>", page).replace(" - Google Play 앱", ""),
            pick(r'/store/apps/dev(?:eloper)?\?id=[^"]*"[^>]*><span>(.*?)</span>', page),
            pick(r'itemprop="contentRating"><span>(.*?)</span>', page))


def main():
    robots = urllib.robotparser.RobotFileParser("https://play.google.com/robots.txt")
    robots.read()
    apps = json.loads((DATA / "play_apps.json").read_text(encoding="utf-8"))
    path = DATA / "checked_ratings.json"
    out = json.loads(path.read_text(encoding="utf-8"))
    bad = []
    for name, a in apps.items():
        url = f'https://play.google.com/store/apps/details?id={a["id"]}&hl=ko&gl=KR'
        old = out["games"].get(name)
        if old and old["url"] != url:
            continue  # 사람이 다른 화면에서 확인한 등급
        if not robots.can_fetch(AGENT, url):
            sys.exit("robots.txt가 이 화면을 막고 있어 멈춥니다: " + url)
        try:
            title, company, rating = read(url)
        except OSError as e:
            bad.append(f"{name}: 화면을 열지 못함 ({e})")
            continue
        if company != a["company"]:
            bad.append(f'{name}: 회사가 다름 ({a["company"]} → {company or "없음"}, 제목 {title})')
        elif rating not in RATINGS:
            bad.append(f'{name}: 알 수 없는 등급 표시 ({rating or "없음"})')
        else:
            out["games"][name] = {"rating": rating, "source": "Google Play", "url": url, "date": datetime.date.today().isoformat()}
            out["not_found"].pop(name, None)
        time.sleep(0.8)
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f'표시 등급 {len(out["games"])}개 저장')
    for b in bad:
        print("  확인 필요:", b)


if __name__ == "__main__":
    main()
