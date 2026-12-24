#!/usr/bin/env python3
"""GRAC keyword search API for entities not exactly matched locally.
Caches each response under grac_kw_search/ as JSON (no secrets involved)."""
import json, os, re, sys, time, urllib.parse, urllib.request, xml.etree.ElementTree as ET

BASE = "https://www.grac.or.kr/WebService/GameSearchSvc.asmx/game"
OUTDIR = "grac_kw_search"
os.makedirs(OUTDIR, exist_ok=True)
CALL_LOG = "grac_call_log.jsonl"

def clean_query(name):
    # strip parenthetical annotation like "(게임)", "(콘텐츠)", "(협동 등반 게임)" and keep inner alt
    t = name.strip()
    q = re.sub(r"[\(\（][^)\）]*[\)\）]", " ", t).strip()
    return q if q else t

def search(query, display=50):
    url = f"{BASE}?op=game&gametitle={urllib.parse.quote(query)}&display={display}&pageno=1"
    last = None
    for att in range(4):
        try:
            with urllib.request.urlopen(url, timeout=45) as r:
                body = r.read().decode("utf-8", "replace")
            root = ET.fromstring(body)
            tcount = int(root.findtext("tcount") or 0)
            items = []
            for it in root.findall("item"):
                items.append({c.tag: (c.text or "").strip() for c in it})
            return {"query": query, "tcount": tcount, "items": items, "ts": time.strftime("%Y-%m-%d %H:%M:%S")}
        except Exception as e:
            last = e
            time.sleep(1.5 * (att + 1))
    return {"query": query, "error": str(last), "tcount": None, "items": [], "ts": time.strftime("%Y-%m-%d %H:%M:%S")}

def main():
    targets = json.load(open("grac_search_targets.json", encoding="utf-8"))
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 100
    t0 = time.time()
    done = 0
    for e in targets:
        fn = os.path.join(OUTDIR, e["slug"] + ".json")
        if os.path.exists(fn):
            continue
        if done >= limit or time.time() - t0 > 230:
            break
        q = clean_query(e["name"])
        res = search(q)
        # also try slug-derived English name if query is Korean and tcount == 0?
        res["entity"] = e["name"]; res["slug"] = e["slug"]
        json.dump(res, open(fn, "w", encoding="utf-8"), ensure_ascii=False)
        with open(CALL_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": res["ts"], "slug": e["slug"], "query": q, "tcount": res["tcount"], "n": len(res["items"])}, ensure_ascii=False) + "\n")
        done += 1
        print(f"{done} {e['name']} -> tcount {res['tcount']}", flush=True)
        time.sleep(0.25)
    print("done this run:", done, "total files:", len(os.listdir(OUTDIR)))

if __name__ == "__main__":
    main()
