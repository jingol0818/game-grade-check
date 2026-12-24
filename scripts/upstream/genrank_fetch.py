#!/usr/bin/env python3
"""GenRank API v2 fetch helper. Reads GENRANK_API_KEY from env only; never logs it."""
import json, os, sys, time, urllib.parse, urllib.request

BASE = "https://www.genrank.com/api/v2"
SPIKE = os.path.dirname(os.path.abspath(__file__))
CALL_LOG = os.path.join(SPIKE, "api_calls.jsonl")


def fetch(path, params, cache_name, force=False):
    cache_path = os.path.join(SPIKE, cache_name)
    if os.path.exists(cache_path) and not force:
        with open(cache_path, encoding="utf-8") as f:
            return json.load(f)
    key = os.environ.get("GENRANK_API_KEY")
    if not key:
        raise SystemExit("GENRANK_API_KEY not set")
    qs = urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
    url = f"{BASE}{path}?{qs}"
    req = urllib.request.Request(url, headers={
        "Authorization": "Bearer " + key,
        "Accept": "application/json",
        "User-Agent": "genrank-spike-research/1.0",
    })
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                status = r.status
                body = r.read().decode("utf-8")
            break
        except urllib.error.HTTPError as e:
            status = e.code
            body = e.read().decode("utf-8", "replace")
            if status in (429, 503) and attempt < 3:
                wait = 20 * (attempt + 1)
                print(f"HTTP {status}; sleeping {wait}s", file=sys.stderr)
                time.sleep(wait)
                continue
            raise SystemExit(f"HTTP {status} for {path}: {body[:300]}")
    data = json.loads(body)
    with open(cache_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    # log call metadata (no key, no URL query secrets)
    with open(CALL_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps({
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "path": path,
            "params": params,
            "status": status,
            "bytes": len(body),
            "cache": cache_name,
        }, ensure_ascii=False) + "\n")
    return data


if __name__ == "__main__":
    # usage: genrank_fetch.py <path> <cache_name> [k=v ...]
    path = sys.argv[1]
    cache_name = sys.argv[2]
    params = dict(a.split("=", 1) for a in sys.argv[3:])
    d = fetch(path, params, cache_name)
    print("ok", cache_name, "keys:", list(d.keys())[:12] if isinstance(d, dict) else type(d))
