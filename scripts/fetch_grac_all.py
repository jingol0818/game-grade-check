# -*- coding: utf-8 -*-
"""게임물관리위원회 공개 검색 서비스에서 등급 기록 전체를 받아 data/grac_all/에 둔다.

1,000건씩 동시에 2개만 받는다. 제공처가 읽지 못하는 기록이 섞인 쪽은 404가 나므로
100건, 10건, 1건으로 좁혀 그 기록만 건너뛴다. 이미 받은 쪽은 다시 받지 않는다.
사용: python scripts/fetch_grac_all.py [--fresh]
"""
import concurrent.futures as cf
import pathlib
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET

import enrich

URL = ("https://www.grac.or.kr/WebService/GameSearchSvc.asmx/game"
       "?gametitle=&entname=&rateno=&display={}&pageno={}")
OUT = pathlib.Path(__file__).resolve().parent.parent / "data" / "grac_all"


def fetch(size, page):
    """(기록 수, 전체 수). 받지 못하면 None."""
    f = OUT / f"{size:04}_{page:05}.xml"
    if not f.exists():
        for wait in (1, 4):
            try:
                f.write_bytes(urllib.request.urlopen(URL.format(size, page), timeout=60).read())
                time.sleep(.3)
                break
            except OSError:
                time.sleep(wait)
        else:
            return None
    root = ET.parse(f).getroot()
    return len(root.findall("item")), int(root.findtext("tcount"))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    if "--fresh" in sys.argv:
        for f in OUT.glob("*_*.xml"):
            f.unlink()
    first = fetch(1000, 1)
    if not first:
        raise SystemExit("게임물관리위원회 검색 서비스에 연결하지 못했습니다.")
    total, got, todo, skipped = first[1], 0, [(1000, p) for p in range(1, first[1] // 1000 + 2)], 0
    with cf.ThreadPoolExecutor(2) as ex:
        while todo:
            nxt = []
            for (size, page), r in zip(todo, ex.map(lambda a: fetch(*a), todo)):
                if r:
                    got += r[0]
                elif size == 1:
                    skipped += 1
                else:
                    s = size // 10
                    nxt += [(s, (page - 1) * 10 + k) for k in range(1, 11)]
            todo = nxt
    print(f"전체 {total}건 중 {got}건 저장, 제공처 오류로 건너뜀 {skipped}건")
    n, _ = enrich.write_grac(OUT, OUT.parent / "grac")
    print(f"검색용 기록 {n}건을 data/grac/에 저장")


if __name__ == "__main__":
    main()
