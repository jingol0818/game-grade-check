#!/usr/bin/env python3
"""GRAC keyword searches using manually curated cross-language aliases (documented as 보정)."""
import json, os, re, sys, time, urllib.parse, urllib.request, xml.etree.ElementTree as ET

BASE = "https://www.grac.or.kr/WebService/GameSearchSvc.asmx/game"
OUTDIR = "grac_kw_alias"
os.makedirs(OUTDIR, exist_ok=True)

def search(query, display=50):
    q = query.replace("'", "").replace("’", "").replace("‘", "").strip()
    url = f"{BASE}?op=game&gametitle={urllib.parse.quote(q)}&display={display}&pageno=1"
    last = None
    for att in range(3):
        try:
            with urllib.request.urlopen(url, timeout=45) as r:
                body = r.read().decode("utf-8", "replace")
            root = ET.fromstring(body)
            tcount = int(root.findtext("tcount") or 0)
            items = [{c.tag: (c.text or "").strip() for c in it} for it in root.findall("item")]
            return {"query": q, "tcount": tcount, "items": items, "ts": time.strftime("%Y-%m-%d %H:%M:%S")}
        except Exception as e:
            last = e; time.sleep(1.5 * (att + 1))
    return {"query": q, "error": str(last), "tcount": None, "items": [], "ts": time.strftime("%Y-%m-%d %H:%M:%S")}

def main():
    amap = json.load(open("alias_map.json", encoding="utf-8"))
    pool = {e["name"]: e for e in json.load(open("entity_pool.json", encoding="utf-8"))["entities"]}
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 80
    t0 = time.time(); done = 0
    for name, aliases in amap.items():
        e = pool.get(name)
        if not e: continue
        for i, a in enumerate(aliases):
            fn = os.path.join(OUTDIR, f"{e['slug']}__{i}.json")
            if os.path.exists(fn): continue
            if done >= limit or time.time() - t0 > 220: break
            res = search(a)
            res["entity"] = name; res["slug"] = e["slug"]; res["alias"] = a
            json.dump(res, open(fn, "w", encoding="utf-8"), ensure_ascii=False)
            done += 1
            print(f"{done} {name} [{a}] -> {res['tcount']}", flush=True)
            time.sleep(0.25)
        if done >= limit or time.time() - t0 > 220: break
    print("done this run", done, "files", len(os.listdir(OUTDIR)))

if __name__ == "__main__":
    main()
