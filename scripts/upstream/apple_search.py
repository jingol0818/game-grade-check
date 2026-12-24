#!/usr/bin/env python3
"""Apple iTunes Search API (KR App Store) lookup for a 60-title sample of mobile-game entities."""
import json, os, sys, time, urllib.parse, urllib.request

OUTDIR = 'apple_cache'
os.makedirs(OUTDIR, exist_ok=True)

def search(term, limit=8):
    qs = urllib.parse.urlencode({'term': term, 'country': 'kr', 'media': 'software', 'entity': 'software', 'limit': limit})
    url = 'https://itunes.apple.com/search?' + qs
    for att in range(3):
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                d = json.loads(r.read().decode('utf-8'))
            return {'term': term, 'resultCount': d.get('resultCount'), 'results': d.get('results', []), 'ts': time.strftime('%Y-%m-%d %H:%M:%S')}
        except Exception as e:
            if att == 2: return {'term': term, 'error': str(e), 'results': [], 'ts': time.strftime('%Y-%m-%d %H:%M:%S')}
            time.sleep(4)

def main():
    sample = json.load(open('apple_sample.json', encoding='utf-8'))
    sleep_s = float(sys.argv[1]) if len(sys.argv) > 1 else 3.2
    limit = int(sys.argv[2]) if len(sys.argv) > 2 else 60
    t0 = time.time()
    done = 0
    for e in sample:
        fn = os.path.join(OUTDIR, e['slug'] + '.json')
        if os.path.exists(fn): continue
        if done >= limit or time.time() - t0 > 250: break
        res = search(e['name'])
        res['entity'] = e['name']; res['slug'] = e['slug']
        json.dump(res, open(fn, 'w', encoding='utf-8'), ensure_ascii=False)
        done += 1
        names = [r.get('trackName') for r in res['results'][:2]]
        print(done, e['name'], '->', res.get('resultCount'), names, flush=True)
        time.sleep(sleep_s)
    print('done', done, 'files', len(os.listdir(OUTDIR)))

if __name__ == '__main__':
    main()
