# -*- coding: utf-8 -*-
"""RAWG API에서 게임 이미지 주소를 찾는다. 키는 환경변수 RAWG_API_KEY로만 읽는다.

data/rawg_titles.txt  한국어 이름 → 영문 제목(확인한 것만). '-'는 게임 하나가 아니라 찾지 않는 이름
data/rawg_match.json  찾은 결과: 제목이 같은 것만. 이미지 파일은 저장하지 않고 주소만 적는다
data/rawg_review.txt  제목이 달라 쓰지 않은 후보 (사람이 확인용)
"""
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
KEY = os.environ.get("RAWG_API_KEY", "").strip()
KO = re.compile("[가-힣]")


def norm(s):
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = unicodedata.normalize("NFC", s).replace("&", "and")
    return re.sub(r"[^a-z0-9가-힣]", "", s)


def titles():
    out = {}
    for line in (REPO / "data" / "rawg_titles.txt").read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            name, _, rest = line.partition("=")
            title, year = re.fullmatch(r"(.*?)(?:\|(\d{4}))?", rest).groups()
            out[name] = (title, year or "")
    return out


def search(title):
    q = urllib.parse.urlencode({"key": KEY, "search": title, "page_size": 10})
    req = urllib.request.Request("https://api.rawg.io/api/games?" + q, headers={"User-Agent": "game-grade-check"})
    for i in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)["results"]
        except (urllib.error.URLError, TimeoutError, ValueError) as e:
            err = e
            time.sleep(2 * (i + 1))
    raise RuntimeError(str(err).replace(KEY, "***"))


def pick(title, year, res):
    if not norm(title):
        return None
    same = [r for r in res if norm(r["name"]) == norm(title) or norm(r["slug"]) == norm(title)]
    if year:
        same = [r for r in same if (r.get("released") or "")[:4] == year] or []
    same = [r for r in same if r.get("background_image")]
    return max(same, key=lambda r: r.get("added") or 0) if same else None


def main():
    if not KEY:
        sys.exit("환경변수 RAWG_API_KEY가 없습니다.")
    sys.path.insert(0, str(REPO / "scripts"))
    import build_site as B
    names = [g["n"] for g in B.build_dataset(B.load_spike(REPO / "data" / "spike"))["games"]]
    table = titles()
    lost = [n for n in table if n not in names]
    if lost:
        print("대조표에만 있는 이름:", lost)

    # 이미 찾은 게임은 다시 조회하지 않는다. 전부 새로 찾으려면 rawg_match.json을 지운다.
    old_path = REPO / "data" / "rawg_match.json"
    old = json.loads(old_path.read_text(encoding="utf-8")) if old_path.exists() else {}

    def work(n):
        title, year = table.get(n, (n, ""))
        if n in old and old[n].get("query") == [title, year]:
            return n, title, year, old[n], "kept"
        if title == "-":
            return n, title, year, None, "skip"
        try:
            res = search(title)
        except RuntimeError as e:
            return n, title, year, None, f"error {e}"
        return n, title, year, pick(title, year, res), res

    t0 = time.time()
    with ThreadPoolExecutor(10) as ex:
        rows = list(ex.map(work, names))
    found, review, errors, skipped = {}, [], 0, 0
    for n, title, year, hit, res in rows:
        if res == "kept":
            found[n] = hit
        elif hit:
            found[n] = {"query": [title, year], "id": hit["id"], "slug": hit["slug"], "name": hit["name"], "released": hit.get("released"), "added": hit.get("added"),
                        "platforms": [p["platform"]["name"] for p in hit.get("platforms") or []],
                        "image": hit["background_image"]}
        elif res == "skip":
            skipped += 1
        elif isinstance(res, str):
            errors += 1
            review.append(f"{n}\t{title}\t{res}")
        else:
            review.append(f"{n}\t{title} {year}\t" + " / ".join(f'{r["name"]}({(r.get("released") or "?")[:4]},{r.get("added")}{"" if r.get("background_image") else ",그림없음"})' for r in res[:4]))
    if errors:
        print(f"조회 실패 {errors}개 — 결과를 저장하지 않습니다.")
        print("\n".join(review[:5]))
        sys.exit(1)
    (REPO / "data" / "rawg_match.json").write_text(json.dumps(found, ensure_ascii=False, indent=1), encoding="utf-8")
    (REPO / "data" / "rawg_review.txt").write_text("\n".join(review), encoding="utf-8")
    print(f"찾음 {len(found)} · 확인 필요 {len(review)} · 찾지 않음 {skipped} · {time.time()-t0:.0f}초")


if __name__ == "__main__":
    main()
