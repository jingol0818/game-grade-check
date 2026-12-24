#!/usr/bin/env python3
"""App Store 한국 앱 페이지(apps.apple.com/kr/app/id…)에 실제로 표시되는 '연령 등급'을 받아 저장한다.

apps.apple.com/robots.txt가 허용하는 앱 상세 페이지만 한 번씩, 간격을 두고 읽는다.
표시를 확인하지 못한 앱은 display를 null로 남긴다(추정하지 않음).

사용: python scripts/fetch_appstore_display.py [data/spike]
"""
import datetime, json, re, sys, time, urllib.error, urllib.request
from pathlib import Path

DELAY = 4.0
PAT = re.compile(r'"연령 등급","caption":"[^"]*","leadingValue":"[^"]*","accessibilityTitle":"([^"]+)"')


def main():
    d = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "data" / "spike"
    out_path = d / "apple_kr_display.json"
    out = json.loads(out_path.read_text(encoding="utf-8")) if out_path.exists() else {}
    for a in json.loads((d / "apple_match.json").read_text(encoding="utf-8")):
        name, app = a["name"], a.get("app") or {}
        if (out.get(name) or {}).get("display"):
            continue
        tid = app.get("trackId")
        rec = {"trackId": tid, "app": app.get("trackName"), "display": None,
               "checked": datetime.date.today().isoformat(), "note": ""}
        if not tid:
            rec["note"] = "앱 ID 없음"
        else:
            req = urllib.request.Request(f"https://apps.apple.com/kr/app/id{tid}",
                                         headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "ko-KR"})
            try:
                page = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "replace")
                m = PAT.search(page)
                rec["display"] = m.group(1).strip() if m else None
                rec["note"] = "" if m else "페이지에서 연령 등급을 찾지 못함"
            except urllib.error.HTTPError as e:
                rec["note"] = f"HTTP {e.code}"
                if e.code == 429:
                    time.sleep(20)
            except Exception as e:  # noqa: BLE001
                rec["note"] = type(e).__name__
            time.sleep(DELAY)
        out[name] = rec
        out_path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
        print(name, rec["display"], rec["note"], flush=True)


if __name__ == "__main__":
    main()
