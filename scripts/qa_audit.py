# -*- coding: utf-8 -*-
"""배포 전 정적 감사. 사용: python3 scripts/qa_audit.py [--site-url 주소]

dist/ 32쪽과 miniapp-preview/를 읽어 데이터·판정·링크·메타 정보를 검사한다.
기대값은 손으로 적지 않고 빌드와 같은 데이터·규칙에서 계산한다.
화면 배치와 조작은 브라우저에서 따로 확인한다(docs/phone.md).
"""
import html
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

REPO = Path(__file__).resolve().parent.parent
DIST, MINI = REPO / "dist", REPO / "miniapp-preview"
sys.path.insert(0, str(REPO / "scripts"))
import build_site as B  # noqa: E402
import match_rules  # noqa: E402

passes, fails = 0, []


def ok(cond, msg):
    global passes
    if cond:
        passes += 1
    else:
        fails.append(msg)


DS = B.build_dataset(B.load_spike(REPO / "data" / "spike"))
QS = [q["slug"] for q in DS["questions"]]

# 1. 등급 연결: 이름만 같은 다른 게임이 다시 들어오지 않았는지
for name, good, val in match_rules.guard_checks(DS["corrected"]):
    ok(good, f"{name}: {val}")

# 2. 화면 데이터가 원본과 같은지
blob = (DIST / "data" / "game-guard.js").read_text(encoding="utf-8")
site = json.loads(blob[blob.index("=") + 1:].strip().rstrip(";"))
ok(len(site["games"]) == len(DS["games"]), "데이터의 게임 수")
ok("grk_" not in blob, "데이터에 API 키 없음")

# 3. 페이지
pages = sorted(DIST.rglob("*.html"))
text = {p: p.read_text(encoding="utf-8") for p in pages}
ids = {p: set(re.findall(r'\sid="([^"]+)"', s)) for p, s in text.items()}
ok(len(pages) == 4 + len(QS), f"페이지 수 {len(pages)}")
titles, descs = {}, {}


def one(pat, s):
    m = re.findall(pat, s)
    return html.unescape(m[0]) if len(m) == 1 else None


for p, s in text.items():
    rel = p.relative_to(DIST).as_posix()
    t, d = one(r"<title>([^<]+)</title>", s), one(r'<meta name="description" content="([^"]+)"', s)
    ok(t, f"{rel}: title"), ok(d, f"{rel}: description")
    ok(t not in titles, f"{rel}: title 중복"), ok(d not in descs, f"{rel}: description 중복")
    titles[t], descs[d] = rel, rel
    ok(len(re.findall(r"<h1[\s>]", s)) == 1, f"{rel}: h1 하나")
    ok("noindex" not in s, f"{rel}: noindex 없음")
    ok("출처: GenRank.com" in s, f"{rel}: 출처 표기")
    ok("2026-12-20" in s, f"{rel}: 측정 주")
    ok("genrank.com/ko-kr/" in s, f"{rel}: GenRank 링크")
    ok(one(r'<link rel="canonical" href="([^"]+)"', s), f"{rel}: canonical")
    og = one(r'<meta property="og:image" content="([^"]+)"', s)
    ok(og and (DIST / "og" / og.rsplit("/", 1)[1]).is_file(), f"{rel}: og:image 파일")
    for j in re.findall(r'<script type="application/ld\+json">(.*?)</script>', s, re.S):
        try:
            json.loads(j)
            ok(True, "")
        except ValueError as e:
            ok(False, f"{rel}: JSON-LD {e}")
    symbols = set(re.findall(r'<symbol[^>]* id="([^"]+)"', s))
    for ref in set(re.findall(r'<use href="#([^"]+)"', s)):
        ok(ref in symbols or ref in ids[p], f"{rel}: 그림 {ref}")
    for ref in set(re.findall(r'\s(?:href|src)="([^"]+)"', s)):
        u = urlsplit(html.unescape(ref))
        if u.scheme or ref.startswith("//"):
            if re.search(r'\ssrc="' + re.escape(ref) + '"', s):
                ok(ref.startswith(B.RAWG_CROP), f"{rel}: 허용하지 않은 외부 파일 {ref}")
            continue
        target = (p.parent / unquote(u.path)).resolve() if u.path else p
        if target.is_dir():
            target = target / "index.html"
        ok(target.is_file(), f"{rel}: 링크 {ref}")
        if u.fragment and target in ids and not ref.startswith("#s-"):
            ok(unquote(u.fragment) in ids[target], f"{rel}: 이동 위치 {ref}")

# RAWG: 이미지를 쓰는 쪽마다 출처 링크, 키는 어디에도 없음
B.attach_images(DS)
ok(sum(1 for g in DS["games"] if g.get("img")) == sum(1 for g in site["games"] if g.get("img")), "이미지 수")
for p, s in text.items():
    if B.RAWG_CROP in s:
        ok('href="https://rawg.io/"' in s, f"{p.name}: RAWG 출처 링크")
key = os.environ.get("RAWG_API_KEY", "").strip()
for f in [*DIST.rglob("*"), *(REPO / "data").rglob("*"), *(REPO / "scripts").rglob("*"), *(REPO / "src").rglob("*"), *MINI.rglob("*")]:
    if key and f.is_file():
        ok(key.encode() not in f.read_bytes(), f"{f.name}: API 키 노출")

# 4. 첫 HTML의 판정 결과가 계산과 같은지
for slug in QS:
    s = text[DIST / "q" / f"{slug}.html"]
    want = B.compute_lanes(DS, slug, B.DEFAULT_AGE)
    parts = re.split(r'<section class="lane" data-lane="(\w+)">', s)
    got = {k: v.split("</section>")[0] for k, v in zip(parts[1::2], parts[2::2])}
    for lane in ("pass", "block", "check"):
        have = [int(x) for x in re.findall(r'data-gi="(\d+)"', got.get(lane, ""))]
        ok(sorted(have) == sorted(x["gi"] for x in want[lane]), f"{slug}: {lane} {len(have)}/{len(want[lane])}")
    arts = re.findall(r'data-gi="\d+"[^>]*href="([^"]+)"|href="([^"]+)"[^>]*data-gi="\d+"', s)
    ok(arts and all("genrank.com/" in (a or b) for a, b in arts), f"{slug}: 카드의 GenRank 링크")

# 5. sitemap·robots
sm = re.findall(r"<loc>([^<]+)</loc>", (DIST / "sitemap.xml").read_text(encoding="utf-8"))
ok(len(sm) == len(pages) and len(set(sm)) == len(sm), f"sitemap {len(sm)}개")
rb = (DIST / "robots.txt").read_text(encoding="utf-8")
ok("Allow: /" in rb and "Sitemap:" in rb and "Disallow: /" not in rb, "robots.txt")

# 6. 미니앱
files = sorted(f.name for f in MINI.iterdir())
ok(files == ["game-guard.js", "index.html"], f"미니앱 파일 {files}")
m = (MINI / "index.html").read_text(encoding="utf-8")
ok(len(re.findall(r'<button type="button" role="tab"', m)) == 4, "미니앱 탭 4개")
ok(not re.search(r'href="(?!https?:)[^"]*\.html', m), "미니앱 내부 .html 링크 없음")
ok(not re.search(r'\ssrc="https?:', re.sub(r"<script>.*?</script>", "", m, flags=re.S)) and '"img":' not in (MINI / "game-guard.js").read_text(encoding="utf-8"), "미니앱 외부 파일 없음")

warn = ["배포 주소가 아직 예시(game-guard.example)입니다. SITE_URL을 넣고 다시 빌드하세요."] if "game-guard.example" in sm[0] else []
(REPO / "docs" / "audit_result.json").write_text(
    json.dumps({"pass": passes, "fail": len(fails), "fails": fails, "warn": warn}, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"통과 {passes} · 실패 {len(fails)} · 경고 {len(warn)}")
for f in fails[:40]:
    print("  실패:", f)
for w in warn:
    print("  경고:", w)
sys.exit(1 if fails else 0)
