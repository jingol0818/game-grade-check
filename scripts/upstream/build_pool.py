#!/usr/bin/env python3
"""Build the unique game-entity pool from GenRank 게임 category results and classify it."""
import json, re, collections, unicodedata

SPIKE = "."

def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s).lower()
    s = re.sub(r"[\s\u00a0]+", "", s)
    s = re.sub(r"[^\w가-힣]", "", s)
    return s

ESPORT_TEAMS = {
    'AG.AL','Alter Ego','Aurora Gaming PH','Bilibili Gaming','Cloud9','Dplus KIA','EDG','FURIA',
    'FaZe Clan','Fnatic','G2 Esports','Gen.G','Hanwha Life Esports','LOUD','Natus Vincere','OG',
    'T1','TSM','Team Falcons','Team Spirit','Team Vitality','젠지 e스포츠','카르민 코프','팀 리퀴드'
}
NON_GAME_SERVICES = {
    '플레이스테이션 5':'플랫폼/기기','Nintendo Switch':'플랫폼/기기','Xbox Series X and Xbox Series S':'플랫폼/기기',
    'Steam':'플랫폼/스토어','Xbox':'플랫폼/기기','Switch 2':'플랫폼/기기','Xbox Game Pass':'구독 서비스',
    '밸브':'회사','슈퍼셀':'회사','라이엇 게임즈':'회사','닌텐도 (게임기)':'플랫폼/기기','PS4':'플랫폼/기기',
    'Meta Quest series':'플랫폼/기기','Steam Frame':'플랫폼/기기','SteamVR':'플랫폼/스토어','퍼플':'앱/플랫폼',
    'iOS':'운영체제','Android':'운영체제','게임스낵스':'웹게임 포털','Y8 Games':'웹게임 포털',
    '플레이오':'앱테크 앱','미스트플레이':'앱테크 앱','Friend’s Pass':'기능(친구 패스)'
}
# Board games recommended by Naver AI Tab for "요즘 재밌는 게임 추천해 줘" (physical board games)
BOARDGAMES = {
    '꼬치의 달인','할리갈리','도블 포켓몬','스플렌더','탁상탐정단','숨겨진 이야기 H','캐치티니핑 캐치마블',
    '다빈치 코드','라쿠카라차','아빠놀이카드','류미큐브 클래식','루핑루이','프레즌트'
}
# Digital board-game adaptations still counted as games
DIGITAL_BOARDGAMES = {'WINGSPAN','Flamecraft: The Board Game'}

def classify(name):
    if name in ESPORT_TEAMS: return 'e스포츠 팀'
    if name in NON_GAME_SERVICES: return '비게임: ' + NON_GAME_SERVICES[name]
    if name in BOARDGAMES: return '보드게임(실물)'
    return '게임'

def main():
    res = json.load(open('gaming_results_bulk.json'))['results']
    act = [r for r in res if r['question']['status'] == 'active']
    ret = [r for r in res if r['question']['status'] != 'active']

    ent = {}
    for r in act:
        q = r['question']
        for resp in r['responses']:
            for e in resp.get('entities') or []:
                d = ent.setdefault(e['name'], {
                    'name': e['name'], 'slug': e['slug'], 'mentions': 0,
                    'models': collections.Counter(), 'questions': collections.Counter(),
                    'question_texts': {}, 'first_seen': None,
                })
                d['mentions'] += 1
                d['models'][resp['model_id']] += 1
                d['questions'][q['slug']] += 1
                d['question_texts'][q['slug']] = q['text']
    # entity-level question top garbage collection: also count distinct questions
    out = []
    for name, d in ent.items():
        out.append({
            'name': name, 'slug': d['slug'], 'mentions': d['mentions'],
            'n_questions': len(d['questions']),
            'models': dict(d['models']),
            'questions': list(d['questions'].keys()),
            'category': classify(name),
        })
    out.sort(key=lambda x: (-x['mentions'], x['name']))
    json.dump({'active_questions': len(act), 'retired_questions': len(ret),
               'entities': out}, open('entity_pool.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('entities', len(out), collections.Counter(x['category'] for x in out))

if __name__ == '__main__':
    main()
