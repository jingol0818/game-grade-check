#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GenRank API v2 주간 측정 결과를 받아 `data/spike/`에 저장한다.

- API 키는 환경변수 `GENRANK_API_KEY`로만 읽는다. (저장소·로그·화면에 남기지 않음)
- 호출 로그에는 경로·파라미터·바이트 수만 `data/spike/api_calls.jsonl`에 기록한다.
- 호출은 4회뿐:
    1) GET /api/v2/categories?language=ko&q=게임
    2) GET /api/v2/categories/content-gaming/questions?language=ko&limit=200
    3) GET /api/v2/questions/results?language=ko&slugs=<38개>
    4) GET /api/v2/categories/products-baby-boardgames/questions?language=ko&limit=200
- 받은 뒤 `python3 scripts/build_site.py` 를 다시 돌리면 dist/가 새 주로 갱신된다.

사용:
    GENRANK_API_KEY=grk_... python3 scripts/fetch_genrank.py
    python3 scripts/fetch_genrank.py --spike data/spike --force
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "https://www.genrank.com/api/v2"
REPO = Path(__file__).resolve().parent.parent
DEFAULT_SPIKE = REPO / "data" / "spike"


def call(path, params, key, call_log):
    qs = urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
    url = f"{BASE}{path}?{qs}"
    req = urllib.request.Request(url, headers={
        "Authorization": "Bearer " + key,
        "Accept": "application/json",
        "User-Agent": "genrank-game-guard/1.0 (weekly snapshot)",
    })
    last = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                status = r.status
                body = r.read().decode("utf-8")
            break
        except urllib.error.HTTPError as e:
            last = e
            status = e.code
            body = e.read().decode("utf-8", "replace")
            if status in (429, 503) and attempt < 3:
                wait = 20 * (attempt + 1)
                print(f"  HTTP {status} — {wait}s 뒤 재시도", file=sys.stderr)
                time.sleep(wait)
                continue
            raise SystemExit(f"HTTP {status} for {path}: {body[:300]}")
        except urllib.error.URLError as e:
            last = e
            if attempt < 3:
                time.sleep(10 * (attempt + 1))
                continue
            raise SystemExit(f"network error for {path}: {e}")
    data = json.loads(body)
    with open(call_log, "a", encoding="utf-8") as f:
        f.write(json.dumps({
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "path": path,
            "params": {k: (v if len(str(v)) < 120 else f"<{len(str(v))} chars>") for k, v in params.items()},
            "status": status,
            "bytes": len(body),
        }, ensure_ascii=False) + "\n")
    return data


def load_json(p):
    if Path(p).exists():
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    return None


def main():
    ap = argparse.ArgumentParser(description="GenRank API v2 주간 스냅샷 받기")
    ap.add_argument("--spike", default=str(DEFAULT_SPIKE), help="저장 폴더 (기본 data/spike)")
    ap.add_argument("--force", action="store_true", help="기존 캐시가 있어도 다시 받기")
    args = ap.parse_args()

    spike = Path(args.spike)
    spike.mkdir(parents=True, exist_ok=True)
    call_log = spike / "api_calls.jsonl"

    key = os.environ.get("GENRANK_API_KEY")
    if not key:
        print("GENRANK_API_KEY 환경변수가 없습니다. (예: GENRANK_API_KEY=grk_… python3 scripts/fetch_genrank.py)", file=sys.stderr)
        return 2

    def run(path, params, cache_name, force=False):
        cache = spike / cache_name
        if cache.exists() and not force and not args.force:
            print(f"= 캐시 사용 {cache_name}")
            return load_json(cache)
        print(f"+ GET {path}")
        data = call(path, params, key, call_log)
        with open(cache, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        print(f"  → {cache_name} ({cache.stat().st_size / 1024:.0f} KB)")
        time.sleep(1.2)
        return data

    # 1) 게임 카테고리 찾기
    cats = run("/categories", {"language": "ko", "q": "게임"}, "categories_q_game.json")
    # 2) 게임 카테고리 질문 목록
    qs = run("/categories/content-gaming/questions", {"language": "ko", "limit": "200"}, "gaming_questions.json")
    slugs = [q["slug"] for q in qs.get("questions", [])]
    if not slugs:
        raise SystemExit("질문이 비어 있습니다 — categories 응답 형식을 확인하세요.")
    print(f"  질문 {len(slugs)}개 (활성 {sum(1 for q in qs['questions'] if q.get('status') == 'active')})")

    # 3) 질문 일괄 결과 (한 번에)
    run("/questions/results", {"language": "ko", "slugs": ",".join(slugs)}, "gaming_results_bulk.json")

    # 4) 인접 보드게임 질문 (아이·가족 질문 존재 확인용)
    run("/categories/products-baby-boardgames/questions", {"language": "ko", "limit": "200"}, "boardgames_questions.json")

    print("완료 — 이제 `python3 scripts/build_site.py` 로 dist/를 다시 만드세요.")
    print("참고: GRAC·Apple 매칭 캐시(game_match_table.csv · apple_match.json)는 scripts/upstream/ 의 배치 스크립트로 갱신합니다. README 참조.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
