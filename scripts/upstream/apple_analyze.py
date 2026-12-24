#!/usr/bin/env python3
"""Analyze Apple iTunes Search results for the 60-title mobile sample."""
import json, os, re, unicodedata, collections

APP_ALIAS = {
    'Genshin Impact': ['원신'],
    'Honkai: Star Rail': ['붕괴: 스타레일'],
    'Wuthering Waves': ['명조:워더링 웨이브'],
    'Zenless Zone Zero': ['젠레스 존 제로'],
    '로열 매치': ['로얄 매치'],
    'Block Blast!': ['블록 블라스트'],
    'Roblox': ['로블록스'],
    '리니지 M': ['리니지M'],
    '도깨비의 세계': ['도깨비의세계'],
    '왕자영요': ['아너 오브 킹즈'],
    'Marvel Snap': ['마블스냅'],
    '화이트아웃 서바이벌': ['WOS: 화이트아웃 서바이벌'],
    'AFK 새로운 여정': ['AFK: 새로운 여정'],
    '배틀그라운드 모바일': ['배틀그라운드'],
    'Monopoly Go': ['MONOPOLY GO!'],
    '클래시 로얄': ['클래시 로얄'],
    'Call of Duty: Mobile': ['콜 오브 듀티: 모바일'],
    'Black Desert Mobile': ['검은사막 모바일'],
    'Data Wing': ['DATA WING'],
    '발라트로': ['Balatro'],
    'Candy Crush Saga': ['캔디크러쉬사가'],
    'Last War: Survival Game': ['라스트 워: 서바이벌'],
    'MapleStory M': ['메이플스토리M'],
    '디아블로 이모르탈(Diablo Immortal)': ['디아블로 이모탈'],
    'Legend of YMIR': ['레전드 오브 이미르'],
    'Albion Online': ['알비온 온라인'],
    '모뉴먼트 밸리': ['Monument Valley'],
    '스카이 (게임)': ['SKY - 빛의 아이들'],
    'One Stroke': ['One Stroke'],
    'Free Fire': ['Free Fire'],
    'Monument Valley 3': ['Monument Valley 3'],
    '2048': ['2048'],
    '헤이데이': ['헤이데이'],
    '클래시 오브 클랜': ['클래시 오브 클랜'],
    'Mini Metro': ['Mini Metro'],
    '좋은 피자, 위대한 피자': ['좋은 피자, 위대한 피자'],
    'Flow Free': ['Flow Free'],
    'Two Dots': ['Two Dots'],
}

def norm(s):
    s = unicodedata.normalize('NFKC', s).lower()
    return re.sub(r'[^a-z0-9가-힣]', '', s)

def main():
    sample = json.load(open('apple_sample.json', encoding='utf-8'))
    extra = {}
    for term in ['검은사막 모바일', '디아블로 이모탈', 'Sky: Children of the Light']:
        pass
    # manual extra results for 2 titles (saved from direct calls)
    extra_results = {
        'Black Desert Mobile': {'results': [{'trackName': '검은사막 모바일', 'contentAdvisoryRating': '12+', 'formattedPrice': '무료', 'genres': ['게임', '롤플레잉'], 'averageUserRating': None, 'userRatingCount': None, 'trackId': None, 'trackViewUrl': None, 'sellerName': 'Pearl Abyss Corp.'}], 'source': 'manual_search_검은사막모바일'},
        '디아블로 이모르탈(Diablo Immortal)': {'results': [{'trackName': '디아블로 이모탈', 'contentAdvisoryRating': '17+', 'formattedPrice': '무료', 'genres': ['게임', '액션', '롤플레잉'], 'averageUserRating': 4.81044, 'userRatingCount': 78085, 'trackId': None, 'trackViewUrl': None, 'sellerName': 'Blizzard Entertainment, Inc.'}], 'source': 'manual_search_디아블로이모탈'},
        '스카이 (게임)': {'results': [{'trackName': 'SKY - 빛의 아이들', 'contentAdvisoryRating': '9+', 'formattedPrice': '무료', 'genres': ['게임', '어드벤처'], 'averageUserRating': None, 'userRatingCount': None, 'trackId': None, 'trackViewUrl': None, 'sellerName': 'thatgamecompany'}], 'source': 'manual_search_Sky'},
    }
    out = []
    for s in sample:
        name, slug = s['name'], s['slug']
        d = json.load(open(f'apple_cache/{slug}.json', encoding='utf-8'))
        results = list(d.get('results', []))
        if name in extra_results:
            results = extra_results[name]['results'] + results
        cands = {norm(name)} | {norm(a) for a in APP_ALIAS.get(name, [])}
        matched = None; verdict = 'none'
        for r in results:
            tn = r.get('trackName', '')
            # ignore obvious non-games
            genres = r.get('genres') or []
            if '게임' not in genres: continue
            if norm(tn) in cands:
                matched = r; verdict = 'exact'; break
            if any(c and (norm(tn).startswith(c) or c.startswith(norm(tn))) and min(len(norm(tn)), len(c)) >= 4 for c in cands):
                if matched is None: matched = r; verdict = 'similar'
        out.append({
            'name': name, 'slug': slug, 'mobile_mentions': s['mobile_mentions'], 'total_mentions': s['total_mentions'],
            'verdict': verdict,
            'app': None if not matched else {
                'trackName': matched.get('trackName'), 'contentAdvisoryRating': matched.get('contentAdvisoryRating'),
                'formattedPrice': matched.get('formattedPrice'), 'price': matched.get('price'),
                'genres': matched.get('genres'), 'averageUserRating': matched.get('averageUserRating'),
                'userRatingCount': matched.get('userRatingCount'), 'trackId': matched.get('trackId'),
                'trackViewUrl': matched.get('trackViewUrl'), 'sellerName': matched.get('sellerName'),
                'releaseDate': matched.get('releaseDate'),
            }
        })
    json.dump(out, open('apple_match.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(collections.Counter(o['verdict'] for o in out))
    print(collections.Counter((o['app'] or {}).get('contentAdvisoryRating') for o in out if o['verdict'] != 'none'))
    print(collections.Counter('무료' if (o['app'] or {}).get('formattedPrice') == '무료' else '유료' for o in out if o['verdict'] != 'none'))
    for o in out:
        a = o['app']
        print(f"{o['verdict']:7s} | {o['name']} -> {a['trackName'] if a else '-'} | {a['contentAdvisoryRating'] if a else '-'} | {a['formattedPrice'] if a else '-'}")
    # unmatched
    print('unmatched:', [o['name'] for o in out if o['verdict'] == 'none'])

if __name__ == '__main__':
    main()
