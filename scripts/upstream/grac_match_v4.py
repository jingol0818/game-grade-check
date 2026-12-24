#!/usr/bin/env python3
"""Strict GRAC matching v4: recompute for all 497 game entities from dump + API results.
Rules: exact = normalized equality with a title alternative (no subtitle-head splitting);
similar = token overlap >= 0.75.

NOTE: 제목만 비교하므로 이름이 같은 다른 게임이 섞인다. 결과를 그대로 쓰지 말고
scripts/match_rules.py의 교정을 거친 값만 화면에 쓴다."""
import json, os, re, glob, unicodedata, collections

BRACKETS = r"[\(\（\[<＜\{][^\)\）\]>＞\}]*[\)\）\]>＞\}]"

def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s).lower()
    s = re.sub(r"[\s\u00a0]+", "", s)
    s = re.sub(r"[^\w가-힣]", "", s)
    return s

PLATFORM_SUFFIX = re.compile(
    r"\s*(nintendo\s*switch(\s*2)?(\s*edition)?.*|nintendo\s*switch\s*2|switch\s*2|switch|nsw|ns2|psvr\s*\d?|ps[345]|psvita|vita|xbox(\s*series\s*[xs])?.*|xb1|xb360|xboxone|pc|mobile|online|vr|arcade|steam)\s*$", re.I)

ROMAN = {'i':'1','ii':'2','iii':'3','iv':'4','v':'5','vi':'6','vii':'7','viii':'8','ix':'9','x':'10'}

def tokenize(s):
    s = unicodedata.normalize("NFKC", s).lower()
    toks = re.findall(r"[a-z0-9]+|[가-힣]+", s)
    return [ROMAN.get(t, t) if len(t) <= 4 else t for t in toks]

STOP = {'the','of','a','an','and','in','to','on','for','de','la','le','edition','game'}

def title_alts(gametitle):
    t = unicodedata.normalize("NFKC", gametitle).strip()
    alts = {t}
    for m in re.finditer(BRACKETS, t):
        inner = m.group(0)[1:-1].strip()
        if inner: alts.add(inner)
    outside = re.sub(BRACKETS, " ", t).strip()
    if outside: alts.add(outside)
    out = set()
    for a in alts:
        out.add(a)
        parts = a.split('_')
        out.add(parts[0]); out.add(parts[-1])
        out.add(re.sub(r"\[?(PC|NS|PS4|PS5|NSW|Switch|XBOX|XB1|Steam)\]?\s*", "", a, flags=re.I).strip())
        out.add(re.sub(r"^(PC|PS4|PS5|NS|NSW|Switch|XBOX|XB1|PS3|PSVITA)", "", a, flags=re.I).strip())
        b = a
        for _ in range(5):
            nb = PLATFORM_SUFFIX.sub("", b).strip()
            if nb == b: break
            b = nb
        out.add(b)
        # strip edition suffixes for alt comparison
        c = re.sub(r"\s*(remastered|remake|definitive edition|deluxe edition|anniversary edition|complete edition|gold edition|intergrade|vr)\s*$", "", b, flags=re.I).strip()
        out.add(c)
    return {x for x in out if norm(x)}

def entity_candidates(name):
    t = unicodedata.normalize("NFKC", name).strip()
    alts = {t}
    for m in re.finditer(BRACKETS, t):
        inner = m.group(0)[1:-1].strip()
        if inner: alts.add(inner)
    out = re.sub(BRACKETS, " ", t).strip()
    if out: alts.add(out)
    return {x for x in alts if norm(x)}

def tok_sim(a, b):
    ta = {x for x in tokenize(a) if x not in STOP}; tb = {x for x in tokenize(b) if x not in STOP}
    if not ta or not tb: return 0.0
    return len(ta & tb) / min(len(ta), len(tb))

def verdict_for(strs, items):
    cand_norms = {norm(c) for c in strs if norm(c)}
    exact, similar = [], []
    for it in items:
        gt = it.get('gametitle', '')
        alts = title_alts(gt)
        if {norm(a) for a in alts} & cand_norms:
            exact.append(it); continue
        best = max((tok_sim(c, a) for c in strs for a in alts), default=0)
        if best >= 0.75: similar.append(it)
    if exact: return 'exact', exact
    if similar: return 'similar', similar
    return 'none', []

def main():
    recs = json.load(open('grac_all_records.json', encoding='utf-8'))
    pool = json.load(open('entity_pool.json', encoding='utf-8'))['entities']
    games = [e for e in pool if e['category'] == '게임']
    amap = json.load(open('alias_map.json', encoding='utf-8'))

    # dump index
    idx = collections.defaultdict(list)
    for i, r in enumerate(recs):
        for a in title_alts(r['gametitle']):
            idx[norm(a)].append(i)

    out = []
    for e in games:
        name, slug = e['name'], e['slug']
        cands = entity_candidates(name)
        dump_hits = []
        for c in cands:
            for i in idx.get(norm(c), []):
                if i not in dump_hits: dump_hits.append(i)
        items = [recs[i] for i in dump_hits]
        api_hits = 0
        af = os.path.join('grac_kw_search', slug + '.json')
        if os.path.exists(af):
            api_hits += len(json.load(open(af, encoding='utf-8')).get('items', []))
            items += json.load(open(af, encoding='utf-8')).get('items', [])
        alias_files = sorted(glob.glob(os.path.join('grac_kw_alias', slug + '__*.json')))
        for f in alias_files:
            items += json.load(open(f, encoding='utf-8')).get('items', [])
        aliases = amap.get(name, [])
        strs = list(cands) + aliases
        v, matched = verdict_for(strs, items)
        v_orig, _ = verdict_for(list(cands), items)
        method = '원문명'
        if v != 'none' and v_orig == 'none': method = '한·영 별칭'
        elif v == 'none': method = '미매칭'
        out.append({'name': name, 'slug': slug, 'mentions': e['mentions'], 'n_questions': e['n_questions'],
                    'verdict': v, 'method': method, 'aliases': aliases if method == '한·영 별칭' else [],
                    'n_records': len(matched), 'records': matched[:15]})
    json.dump(out, open('grac_match_v4.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(collections.Counter(o['verdict'] for o in out))
    print('method for matched:', collections.Counter(o['method'] for o in out if o['verdict'] != 'none'))
    print('--- exact changed from local pass ---')
    loc = {x['name']: x['match'] for x in json.load(open('grac_match_local.json', encoding='utf-8'))}
    for o in out:
        if loc.get(o['name']) == 'exact' and o['verdict'] != 'exact':
            print('  demoted:', o['name'], '->', o['verdict'])
        if loc.get(o['name']) != 'exact' and o['verdict'] == 'exact':
            print('  promoted:', o['name'], '|', [(r['gametitle'], r['givenrate']) for r in o['records'][:2]])

if __name__ == '__main__':
    main()
