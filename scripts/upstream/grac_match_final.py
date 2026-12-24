#!/usr/bin/env python3
"""Combine local GRAC dump matching with GRAC keyword search API results."""
import json, os, re, unicodedata, collections

def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s).lower()
    s = re.sub(r"[\s\u00a0]+", "", s)
    s = re.sub(r"[^\w가-힣]", "", s)
    return s

PLATFORM_SUFFIX = re.compile(
    r"\s*(nintendo\s*switch(\s*2)?\s*edition.*|nintendo\s*switch\s*2|nintendo\s*switch|switch\s*2|switch|nsw|psvr\s*\d?|ps[345]|psvita|vita|xbox(\s*series\s*[xs])?.*|pc|mobile|online|vr|arcade)\s*$", re.I)

def title_alts(gametitle: str):
    t = unicodedata.normalize("NFKC", gametitle).strip()
    alts = {t}
    for m in re.finditer(r"[\(\（]([^)\）]+)[\)\）]", t):
        alts.add(m.group(1).strip())
    outside = re.sub(r"[\(\（][^)\）]*[\)\）]", " ", t).strip()
    if outside: alts.add(outside)
    out = set()
    for a in alts:
        out.add(a)
        out.add(re.split(r"_", a)[0])
        b = a
        for _ in range(4):
            nb = PLATFORM_SUFFIX.sub("", b).strip()
            if nb == b: break
            b = nb
        out.add(b)
        # prefix tags like "PC xxx", "NS xxx", "[XB360]xxx"
        out.add(re.sub(r"^(PC|NS|PS4|PS5|NSW|Switch|XBOX|XB1|\[.*?\])\s+", "", a).strip())
    return {norm(x) for x in out if norm(x)}

def main():
    recs = json.load(open('grac_all_records.json', encoding='utf-8'))
    loc = json.load(open('grac_match_local.json', encoding='utf-8'))
    out = []
    for x in loc:
        slug = x['slug']; name = x['name']
        cand = {norm(y) for y in [name]}
        for m in re.finditer(r"[\(\（]([^)\）]+)[\)\）]", name):
            cand.add(norm(m.group(1)))
        cand.add(norm(re.sub(r"[\(\（][^)\）]*[\)\）]", " ", name)))
        for a in list(cand):
            if ':' in a or '：' in a:
                pass
        # add ':' head as candidate too? keep full only for exact
        if x['match'] == 'exact':
            out.append({'name': name, 'slug': slug, 'mentions': x['mentions'], 'n_questions': x['n_questions'],
                        'source': 'grac_dump', 'verdict': 'exact', 'n_records': x['n_grac_records'], 'records': x['records']})
            continue
        fn = os.path.join('grac_kw_search', slug + '.json')
        api = json.load(open(fn, encoding='utf-8')) if os.path.exists(fn) else {'items': [], 'tcount': None}
        items = api.get('items', [])
        exact, similar = [], []
        for it in items:
            alts = title_alts(it.get('gametitle', ''))
            if cand & alts:
                exact.append(it)
            elif any(len(c) >= 4 and len(a) >= 4 and (c in a or a in c) and min(len(c), len(a))/max(len(c), len(a)) >= 0.6 for c in cand for a in alts):
                similar.append(it)
        verdict = 'exact' if exact else ('similar' if similar else 'none')
        out.append({'name': name, 'slug': slug, 'mentions': x['mentions'], 'n_questions': x['n_questions'],
                    'source': 'grac_api_search', 'query': api.get('query'), 'api_tcount': api.get('tcount'),
                    'verdict': verdict, 'n_records': len(exact) if exact else len(similar),
                    'records': exact if exact else similar[:5],
                    'kwargs': {'local_match': x['match'], 'sim_candidates': [it.get('gametitle') for it in similar[:5]] if not exact else []},
                    })
    json.dump(out, open('grac_match_final.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(collections.Counter(o['verdict'] for o in out))
    print('by source/verdict', collections.Counter((o['source'], o['verdict']) for o in out))

if __name__ == '__main__':
    main()
