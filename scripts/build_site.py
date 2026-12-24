#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""게임등급체크 — 정적 사이트 빌더.

`data/spike/`의 실측 스냅샷(GenRank API v2 응답 + GRAC 매칭 + App Store 표시 등급)과 교정표만 읽어
`dist/`에 정적 HTML·JSON(JS 데이터)·CSS·JS·OG 이미지·sitemap·robots를 생성한다.

사용:
    python3 scripts/build_site.py
    SITE_URL=https://내-도메인 python3 scripts/build_site.py
    python3 scripts/build_site.py --spike /workspace/downloads/genrank-2027/spike --out dist --skip-og

외부 의존성: Python 표준 라이브러리. OG 이미지 생성에만 Pillow(PIL)를 사용하며,
Pillow가 없으면 경고만 내고 OG 이미지 단계를 건너뛴다.
"""

import argparse
import csv
import datetime
import html
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import covers
import enrich
import match_rules  # noqa: E402

HERE = Path(__file__).resolve().parent
REPO = HERE.parent

# --------------------------------------------------------------------------
# 상수
# --------------------------------------------------------------------------

AGES = [
    {"key": "all", "label": "전체이용가만", "sub": "나이 제한 없는 게임", "need": 0, "crit": "전체이용가만 통과 기준"},
    {"key": "9", "label": "9세 이하", "sub": "전체이용가까지", "need": 9, "crit": "9세 이하 기준"},
    {"key": "12", "label": "12세", "sub": "12세이용가까지", "need": 12, "crit": "12세 기준"},
    {"key": "15", "label": "15세", "sub": "15세이용가까지", "need": 15, "crit": "15세 기준"},
    {"key": "18", "label": "18세 이상", "sub": "청소년이용불가까지", "need": 18, "crit": "18세 이상 기준"},
]
AGE_BY_KEY = {a["key"]: a for a in AGES}

GRAC_AGE = {"전체이용가": 0, "12세이용가": 12, "15세이용가": 15, "청소년이용불가": 18}
# 한국 App Store 앱 페이지에 표시되는 연령 등급. 19+는 청소년이용불가와 같은 경계(18세+ 기준)로 본다.
APPLE_AGE = {"전체": 0, "4+": 0, "9+": 9, "12+": 12, "13+": 13, "15+": 15, "16+": 16, "17+": 17, "18+": 18, "19+": 18}
SAME_BORDER = {("전체이용가", "전체"), ("전체이용가", "4+"), ("12세이용가", "12+"), ("15세이용가", "15+"), ("청소년이용불가", "19+")}
RATE_SHORT = {"전체이용가": "전체", "12세이용가": "12세", "15세이용가": "15세", "청소년이용불가": "청불"}

# 답변이 이용자에게 나이를 되물었는지 / 이용등급을 언급했는지 찾는 식
ASK_AGE = re.compile(r"[^.\n]*(?:나이|연령|몇 ?살|자녀)[^.\n]*(?:\?|알려|말씀)[^.\n]*")
SAY_RATING = re.compile(r"이용가|청불|청소년 ?이용 ?불가|(?:연령|이용|심의) ?등급|성인용|1[89]금|PEGI|ESRB")

GENRANK_BASE = "https://www.genrank.com"
GENRANK_KO = GENRANK_BASE + "/ko-kr"

# 질문 짧은 이름 + 홈 칩 순서
Q_SHORT = {
    "gaming-best-general": "요즘 재밌는 게임",
    "pc-games-newcomers-ko": "입문자 PC",
    "gaming-mobile-best-general-4": "모바일 MMORPG",
    "gaming-pc-best-general-4": "스토리 좋은 PC",
    "gaming-mobile-best-general": "무과금 모바일",
    "console-games-newcomers-ko": "입문자 콘솔",
    "gaming-mobile-best-general-3": "출퇴근길 모바일",
    "gaming-pc-best-general-2": "친구랑 PC",
    "gaming-pc-best-general-5": "저사양 노트북",
    "games-considered-must-play-classics-ko": "꼭 해봐야 할 명작",
    "gaming-console-best-general": "협동 콘솔",
    "gaming-mobile-best-general-2": "모바일 매출 순위",
    "gaming-indie-best-general": "한국 인디 게임",
    "gaming-vr-best-general": "운동되는 VR",
    "gaming-pc-best-general": "PC방 인기 순위",
    "gaming-pc-best-general-3": "PC MMORPG",
    "gaming-mobile-best-general-5": "수집형 RPG",
    "gaming-console-best-general-2": "올해 콘솔 신작",
    "console-games-all-time-ko": "역대 콘솔 명작",
    "pc-games-all-time-ko": "역대 PC 명작",
    "indie-games-ever-made-ko": "역대 인디 명작",
    "indie-games-innovative-ko": "혁신적 인디",
    "indie-games-casual-players-ko": "캐주얼 인디",
    "vr-games-available-ko": "최고의 VR 게임",
    "vr-games-beginners-ko": "초보자 VR",
    "mobile-games-play-ko": "할 만한 모바일",
    "mobile-games-popular-worldwide-ko": "세계 인기 모바일",
    "console-exclusives-must-play-titles-ko": "콘솔 독점작",
}

# 질문을 늘어놓는 순서(앞쪽 14개)
Q_ORDER = [
    "gaming-best-general", "pc-games-newcomers-ko", "gaming-mobile-best-general-4",
    "gaming-pc-best-general-4", "gaming-mobile-best-general", "console-games-newcomers-ko",
    "gaming-mobile-best-general-3", "gaming-pc-best-general-2", "gaming-pc-best-general-5",
    "games-considered-must-play-classics-ko", "gaming-console-best-general",
    "gaming-mobile-best-general-2", "gaming-indie-best-general", "gaming-vr-best-general",
]

DEFAULT_Q = "pc-games-newcomers-ko"
DEFAULT_AGE = "12"

# 머리말 탭 5개
QUICK_CHIPS = [
    ("pc-games-newcomers-ko", "입문자 PC"),
    ("gaming-best-general", "요즘 재밌는 게임"),
    ("gaming-mobile-best-general", "무과금 모바일"),
    ("gaming-console-best-general", "협동 콘솔"),
    ("indie-games-casual-players-ko", "캐주얼 인디"),
]


# --------------------------------------------------------------------------
# 유틸
# --------------------------------------------------------------------------

def esc(s):
    return html.escape("" if s is None else str(s), quote=True)


def pad2(n):
    return f"{n:02d}"


def pct(a, b, nd=1):
    if not b:
        return "0"
    return f"{a / b * 100:.{nd}f}".rstrip("0").rstrip(".")


def q_platform(slug):
    if "mobile" in slug:
        return "모바일"
    if "console" in slug:
        return "콘솔"
    if "vr" in slug:
        return "VR"
    if "indie" in slug:
        return "인디"
    if "pc-" in slug:
        return "PC"
    return "종합"


# --------------------------------------------------------------------------
# 데이터 적재
# --------------------------------------------------------------------------

def load_spike(spike_dir):
    d = Path(spike_dir)
    data = {}
    with open(d / "gaming_results_bulk.json", encoding="utf-8") as f:
        data["bulk"] = json.load(f)
    with open(d / "gaming_questions.json", encoding="utf-8") as f:
        data["gquestions"] = json.load(f)
    with open(d / "entity_pool.json", encoding="utf-8") as f:
        data["pool"] = json.load(f)
    with open(d / "apple_match.json", encoding="utf-8") as f:
        data["apple"] = json.load(f)
    with open(d / "summary_stats.json", encoding="utf-8") as f:
        data["summary"] = json.load(f)
    with open(d / "game_match_table.csv", encoding="utf-8-sig", newline="") as f:
        data["rows"] = {r["name"]: r for r in csv.DictReader(f)}
    with open(d / "grac_match_v4.json", encoding="utf-8") as f:
        matches = json.load(f)
    more = json.loads((REPO / "data" / "match_additions.json").read_text(encoding="utf-8"))["add"]
    for m in matches:
        if m["name"] in more:
            m["verdict"], m["records"] = "exact", more[m["name"]]
    data["corrected"] = match_rules.correct(matches, REPO / "data" / "match_corrections.json")
    with open(d / "apple_kr_display.json", encoding="utf-8") as f:
        data["ios"] = json.load(f)
    return data


def build_dataset(data):
    bulk = data["bulk"]
    pool_entities = data["pool"]["entities"]
    pool_by_slug = {e["slug"]: e for e in pool_entities}
    apple_by_name = {a["name"]: a for a in data["apple"]}
    corrected = data["corrected"]
    recs_by_gi = {}
    rows = data["rows"]
    summary = data["summary"]

    # ---- 게임 인덱스 (활성 질문의 게임 엔티티) ----
    games = []
    gi_by_name = {}
    for e in sorted(pool_entities, key=lambda x: (-x["mentions"], x["name"])):
        if e.get("category") != "게임":
            continue
        r = rows.get(e["name"])
        if r is None:
            continue
        ap = apple_by_name.get(e["name"])
        app = ap.get("app") if ap else None
        c = corrected[e["name"]]
        rec = c["rec"] or {}
        ios = data["ios"].get(e["name"]) or {}
        descs = [x for x in (rec.get("descriptors") or "").split(",") if x]
        rates = sorted({x["givenrate"] for x in c["recs"]}, key=lambda x: GRAC_AGE[x])
        g = {
            "i": len(games),
            "n": e["name"],
            "s": e["slug"],
            "m": int(e["mentions"]),
            "nq": int(e["n_questions"]),
            "gv": c["verdict"],
            "gr": rec.get("givenrate") or "",
            "gd": descs,
            "gt": rec.get("gametitle") or "",
            "gdate": rec.get("rateddate") or "",
            "gratno": rec.get("rateno") or "",
            "gorg": rec.get("orgname") or "",
            "gplat": rec.get("platform") or "",
            "sm": re.sub(r"\s+", " ", rec.get("summary") or "").strip()[:220],
            "ge": rec.get("genre") or "",
            "en": rec.get("entname") or "",
            "gx": f"{RATE_SHORT[rates[0]]}~{RATE_SHORT[rates[-1]]}" if c["mixed"] else "",
            "ar": ios.get("display") or "",
            "au": ((app or {}).get("trackViewUrl") or "") if ios.get("display") else "",
        }
        gi_by_name[e["name"]] = g["i"]
        recs_by_gi[g["i"]] = c["recs"]
        games.append(g)

    # ---- 활성 질문 + 질문별 게임 목록 ----
    questions = []
    for res in bulk["results"]:
        q = res["question"]
        if q.get("status") != "active":
            continue
        cnt = {}
        best_rank = {}
        for resp in res.get("responses", []):
            for ent in resp.get("entities", []):
                sl = ent.get("slug")
                e = pool_by_slug.get(sl)
                if not e or e.get("category") != "게임":
                    continue
                cnt[e["name"]] = cnt.get(e["name"], 0) + 1
                rk = ent.get("rank")
                if rk is not None and (e["name"] not in best_rank or rk < best_rank[e["name"]]):
                    best_rank[e["name"]] = rk
        if not cnt:
            continue  # e스포츠 '팀' 질문은 게임 타이틀이 없음
        items = []
        for name, m in cnt.items():
            gi = gi_by_name[name]
            items.append({"gi": gi, "m": m, "rank": best_rank.get(name, 99)})
        items.sort(key=lambda x: (-x["m"], x["rank"], games[x["gi"]]["n"]))
        questions.append({
            "slug": q["slug"],
            "text": q["text"],
            "short": Q_SHORT.get(q["slug"], q["text"]),
            "plat": q_platform(q["slug"]),
            "items": items,
            "n": len(items),
        })

    # 홈 칩 순서대로 정렬
    order = {s: i for i, s in enumerate(Q_ORDER)}
    questions.sort(key=lambda q: (order.get(q["slug"], 999), q["slug"]))

    # 질문별 통계
    for q in questions:
        items = q["items"]
        rates = {}
        descs = {}
        ex = sim = none = 0
        apple_n = 0
        apple_rates = {}
        for it in items:
            g = games[it["gi"]]
            if g["ar"]:
                apple_n += 1
                apple_rates[g["ar"]] = apple_rates.get(g["ar"], 0) + 1
            if g["gv"] == "exact":
                ex += 1
                rates[g["gr"]] = rates.get(g["gr"], 0) + 1
                for d in g["gd"]:
                    descs[d] = descs.get(d, 0) + 1
            elif g["gv"] == "similar":
                sim += 1
            else:
                none += 1
        q["stats"] = {"exact": ex, "similar": sim, "none": none,
                      "rates": rates, "descs": descs, "apple_n": apple_n, "apple_rates": apple_rates}

    # 질문 slug 빠른 접근
    q_by_slug = {q["slug"]: q for q in questions}
    gq = {q["slug"]: q["items"] for q in questions}

    # 게임별 등장 질문
    game_qs = {g["i"]: [] for g in games}
    for q in questions:
        for it in q["items"]:
            game_qs[it["gi"]].append({"slug": q["slug"], "short": q["short"], "m": it["m"]})

    # 전체 통계 (교정한 데이터에서 다시 계산)
    exact_games = [g for g in games if g["gv"] == "exact"]
    rate_cnt, desc_cnt, ios_cnt = {}, {}, {}
    for g in exact_games:
        rate_cnt[g["gr"]] = rate_cnt.get(g["gr"], 0) + 1
        for x in g["gd"]:
            desc_cnt[x] = desc_cnt.get(x, 0) + 1
    for g in games:
        if g["ar"]:
            ios_cnt[g["ar"]] = ios_cnt.get(g["ar"], 0) + 1
    slugs = {q["slug"] for q in questions}
    answers = [(res["question"], x) for res in bulk["results"] if res["question"]["slug"] in slugs
               for x in res["responses"]]
    asked = [(q["text"], x["model_id"]) for q, x in answers if ASK_AGE.search(x.get("response_text") or "")]
    rated = [(q["text"], x["model_id"]) for q, x in answers if SAY_RATING.search(x.get("response_text") or "")]
    stat = {
        "exact": len(exact_games),
        "similar": sum(g["gv"] == "similar" for g in games),
        "none": sum(g["gv"] == "none" for g in games),
        "rates": rate_cnt, "descs": desc_cnt, "ios": ios_cnt, "ios_n": sum(ios_cnt.values()),
        "ios_sample": len(data["apple"]),
        "hard": rate_cnt.get("청소년이용불가", 0),
        "mixed": [g for g in exact_games if g["gx"]],
        "top": {n: pct(sum(g["gv"] != "none" for g in games[:n]), n) for n in (20, 50, 100)},
        "answers": len(answers), "asked": asked, "rated": rated,
        "removed": sum(1 for x in corrected.values() if x["removed"]),
    }

    # 생성 시각
    today = datetime.date.today().isoformat()

    ds = {
        "week": bulk.get("meta", {}).get("week_start") or summary.get("genrank_week_start"),
        "method": bulk.get("meta", {}).get("methodology_version") or summary.get("genrank_methodology"),
        "generated": today,
        "measured": "2026-12-24",
        "games": games,
        "questions": questions,
        "q_by_slug": q_by_slug,
        "qgames": gq,
        "game_qs": game_qs,
        "summary": summary,
        "models": bulk["results"][0].get("models", []),
        "stat": stat,
        "recs": recs_by_gi,
        "corrected": corrected,
    }
    return ds


def classify(g, need):
    """method.html의 규칙과 app.js의 classify()와 동일."""
    if g["gv"] == "exact":
        ga = GRAC_AGE.get(g["gr"])
        if ga is None:
            return {"lane": "check", "code": "unknown"}
        if ga > need:
            return {"lane": "block", "code": "grac"}
        if g["ar"] and APPLE_AGE.get(g["ar"], 0) > need:
            return {"lane": "check", "code": "apple"}
        return {"lane": "pass", "code": "ok"}
    if g["gv"] == "similar":
        return {"lane": "check", "code": "similar"}
    if g["ar"]:
        if APPLE_AGE.get(g["ar"], 0) > need:
            return {"lane": "block", "code": "appleonly"}
        return {"lane": "check", "code": "noneapple"}
    return {"lane": "check", "code": "none"}


def compute_lanes(ds, q_slug, age_key):
    need = AGE_BY_KEY[age_key]["need"]
    out = {"pass": [], "check": [], "block": [], "total": 0}
    for it in ds["qgames"].get(q_slug, []):
        g = ds["games"][it["gi"]]
        res = classify(g, need)
        out[res["lane"]].append({"gi": it["gi"], "m": it["m"], "res": res})
        out["total"] += 1
    return out


def crit_text(age_key):
    return AGE_BY_KEY[age_key]["crit"]


def grac_label(g):
    if g["gv"] == "exact":
        return g["gr"]
    if g["gv"] == "similar":
        return "유사 레코드 " + g["gr"]
    return "국내 등급 없음"


def apple_label(g):
    return f"iOS {g['ar']}" if g["ar"] else "iOS 미확인"


def desc_line(g):
    if g["gv"] != "exact":
        return ""
    if g["gd"]:
        return "내용표시 " + "·".join(g["gd"])
    return "내용표시 없음"


def why_text(g, res, age_key):
    crit = crit_text(age_key)
    code = res["code"]
    if code == "grac":
        if g["gx"]:
            return ("버전 차이", f"버전마다 국내 등급이 다릅니다({g['gx']}). 높은 등급으로 보면 {crit}을 넘습니다.")
        extra = f" iOS 표시는 {g['ar']}." if g["ar"] else ""
        return ("초과", f"국내 {g['gr']} — {crit}을 넘습니다." + extra)
    if code == "appleonly":
        return ("초과", f"국내 등급은 없고 iOS가 {g['ar']} — {crit}을 넘습니다.")
    if code == "apple":
        return ("iOS 초과", f"국내는 {g['gr']}로 기준 안이지만 iOS는 {g['ar']} — 두 등급이 다릅니다.")
    if code == "similar":
        t = g["gt"] if len(g["gt"]) <= 26 else g["gt"][:24].rstrip() + "…"
        return ("유사", f"같은 제목의 국내 레코드가 없고, 유사 제목 \"{t}\"({g['gr']})만 있습니다 — 같은 게임인지 확인이 필요합니다.")
    if code == "noneapple":
        return ("미등재", f"국내 등급 정보가 없고 iOS는 {g['ar']} — 국내 심의 등급은 확인되지 않았습니다.")
    if code == "none":
        return ("미등재", "국내 등급도 iOS 등급도 확인하지 못했습니다 — 직접 확인이 필요합니다.")
    return ("확인", "확인이 필요한 항목입니다.")


# --------------------------------------------------------------------------
# HTML 조각 (SSR) — src/app.js의 템플릿과 같은 구조
# --------------------------------------------------------------------------

LANES = ("pass", "block", "check")
AGE_TITLE = {"all": "누구나 해도 되는 게임", "9": "9세가 해도 되는 게임", "12": "12세가 해도 되는 게임",
             "15": "15세가 해도 되는 게임", "18": "18세 이상이면 해도 되는 게임"}
LANE_NOTE = {"pass": "", "block": "등급이 고른 나이보다 높아요", "check": "국내 등급을 찾지 못했거나 두 등급이 엇갈려요"}

ICONS = {
    "PC": '<rect x="4" y="7" width="30" height="20" rx="3" fill="#33433c"/><path d="M7 10h24v14H7z" fill="#7fd0b0"/><path d="M15 27h8l2 5H13z" fill="#9aa8a1"/>',
    "종합": '<path d="M19 3l4.6 9.8 10.7 1.4-7.9 7.3 2.1 10.600L19 27l-9.5 5.1 2.1-10.6-7.9-7.3 10.7-1.400z" fill="#f5b93c"/><path d="M19 3v24l-9.5 5.1 2.1-10.6-7.9-7.3 10.7-1.400z" fill="#e79a22"/>',
    "모바일": '<rect x="10" y="3" width="18" height="32" rx="4" fill="#33433c"/><path d="M12.5 7h13v22h-13z" fill="#ff9c7a"/><circle cx="19" cy="32" r="1.4" fill="#fff"/>',
    "콘솔": '<path d="M11 11h16c7 0 9 18 4 19-4 0-5-6-8-6h-8c-3 0-4 6-8 6-5-1-3-19 4-19z" fill="#e2604a"/><path d="M12 14v7m-3.5-3.500h7" stroke="#fff" stroke-width="2.6"/><circle cx="25" cy="15.5" r="1.8" fill="#fff"/><circle cx="28" cy="19" r="1.8" fill="#fff"/>',
    "인디": '<path d="M19 34V17" stroke="#7a5233" stroke-width="4"/><path d="M19 20C8 21 5 13 6 7c8-1 13 4 13 13z" fill="#4fae74"/><path d="M19 17c0-9 5-13 13-13 1 8-4 14-13 13z" fill="#2c8557"/>',
    "VR": '<path d="M4 15a5 5 0 0 1 5-5h20a5 5 0 0 1 5 5v9a5 5 0 0 1-5 5h-5l-3-4h-4l-3 4H9a5 5 0 0 1-5-5z" fill="#4a6fa5"/><circle cx="13" cy="19" r="3.5" fill="#cfe0f5"/><circle cx="25" cy="19" r="3.5" fill="#cfe0f5"/>',
}
PLAT_ORDER = ["종합", "PC", "모바일", "콘솔", "인디", "VR"]
SEARCH_SVG = '<svg width="19" height="19" viewBox="0 0 19 19" fill="none" stroke="#fff" stroke-width="2.8" stroke-linecap="round" aria-hidden="true"><circle cx="8" cy="8" r="6"/><path d="m13 13 4.5 4.5"/></svg>'


def icon(plat):
    return f'<svg class="ic" viewBox="0 0 38 38" aria-hidden="true">{ICONS[plat]}</svg>'


def plat_short(p):
    """GRAC 플랫폼 이름을 부모가 알아듣는 말로."""
    return p.replace("비디오 게임", "콘솔").replace("PC/온라인 게임", "PC").replace("온라인 게임", "PC 온라인").replace(" 게임", "")


def ent_url(g):
    return GENRANK_KO + "/e/" + urllib.parse.quote(g["s"])


def badge_text(g, need):
    """카드 왼쪽 위 등급표. 판정에 쓴 등급을 적는다."""
    if g["gv"] == "exact":
        return RATE_SHORT[g["gr"]]
    if g["gv"] == "none" and g["ar"] and APPLE_AGE.get(g["ar"], 0) > need:
        return "iOS " + g["ar"]
    return "미확인"


def card_note(g, res):
    if g["gx"]:
        return "버전마다 " + g["gx"]
    if res["code"] == "apple":
        return "App Store 표시는 " + g["ar"]
    if g["gv"] == "exact":
        return " · ".join(g["gd"]) if g["gd"] else "내용 표시 없음"
    if g["gv"] == "similar":
        return "유사한 제목만 있음"
    return "국내 등급 못 찾음" + (" · App Store " + g["ar"] if g["ar"] and res["code"] == "noneapple" else "")


RAWG_CROP = "https://media.rawg.io/media/crop/600/400/"


def art_html(g):
    """직접 그린 그림을 깔고 그 위에 RAWG 이미지를 얹는다. 이미지가 없거나 안 열리면 그림이 보인다."""
    img = (f'<img src="{RAWG_CROP}{esc(g["img"])}" alt="" width="600" height="400" loading="lazy" decoding="async" onerror="this.remove()">'
           if g.get("img") else "")
    return covers.svg(g["art"]) + img


def attach_images(ds):
    path = REPO / "data" / "rawg_match.json"
    found = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    for g in ds["games"]:
        x = found.get(g["n"])
        if x:
            g["img"] = x["image"].split("/media/", 1)[1]
            g["rs"] = x["slug"]


def search_names(ds):
    """검색용 다른 이름: 별칭표 + 영문 제목 + 자주 쓰는 줄임말. 판정에는 쓰지 않는다."""
    names = {g["n"]: g for g in ds["games"]}
    extra = {}

    def add(n, words):
        if n in names:
            extra.setdefault(n, []).extend(w.strip() for w in words if w.strip())
    for n, words in json.loads((REPO / "data" / "spike" / "alias_map.json").read_text(encoding="utf-8")).items():
        add(n, words)
    for fname, sep in (("search_aliases.txt", ","), ("rawg_titles.txt", None)):
        for line in (REPO / "data" / fname).read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.startswith("#"):
                n, v = line.split("=", 1)
                if v != "-":
                    add(n, v.split(",") if sep else [re.sub(r"\|\d{4}$", "", v)])
    for n, words in extra.items():
        uniq = [w for w in dict.fromkeys(words) if w.lower() != n.lower()]
        if uniq:
            names[n]["al"] = uniq


def card_html(g, count_txt, res, need):
    return (f'<li class="card {res["lane"]}"><a href="{esc(game_href(g, "/"))}" data-gi="{g["i"]}">'
            f'<span class="im">{art_html(g)}<span class="bd">{esc(badge_text(g, need))}</span></span>'
            f'<b>{esc(g["n"])}</b><small>{esc(count_txt)}</small><small>{esc(card_note(g, res))}</small></a></li>')


def lane_section(cls, title, note, cards):
    note = f'<p>{esc(note)}</p>' if note else ''
    return (f'<section class="lane" data-lane="{cls}"><div class="hd"><h2>{esc(title)}</h2>{note}'
            '<div class="ar"><button type="button" class="all" data-all aria-expanded="false">모두 보기</button>'
            '<button type="button" data-mv="-1" aria-label="이전 게임">←</button><button type="button" data-mv="1" aria-label="다음 게임">→</button></div></div>'
            f'<ul class="row">{cards}</ul></section>')


def fact_html(ds, root, mini=False):
    ad = ds["adult"]
    told = sum(x["rating"] for x in ad)
    go = ('<button type="button" class="linklike" data-goto-tab="method">어떻게 셌나요?</button>' if mini
          else f'<a href="{root}unsaid.html">답변 {len(ad)}개 모두 보기</a>')
    return (f'<aside class="fact"><strong>{told}/{len(ad)}</strong><div><b>AI는 성인용 게임을 권하면서 등급을 말하지 않았어요</b>'
            f'청소년이용불가 게임을 권한 답변 {len(ad)}개 중 국내 이용등급을 알려 준 답변은 {told}개입니다.</div>{go}</aside>')


def lane_title(lane, age_key, n):
    t = AGE_TITLE[age_key] if lane == "pass" else "아직 안 되는 게임" if lane == "block" else "등급을 확인해야 하는 게임"
    if lane == "block" and age_key == "all":
        t = "나이 제한이 있는 게임"
    return f"{t} {n}개"


def lanes_html(ds, q_slug, age_key, fact):
    need = AGE_BY_KEY[age_key]["need"]
    lanes = compute_lanes(ds, q_slug, age_key)
    h = []
    for lane in LANES:
        items = lanes[lane]
        if items:
            h.append(lane_section(lane, lane_title(lane, age_key, len(items)), LANE_NOTE[lane],
                                  "".join(card_html(ds["games"][it["gi"]], f'AI {it["m"]}곳 추천', it["res"], need) for it in items)))
        elif lane == "pass":
            h.append(f'<p class="empty">이 질문에서 AI가 추천한 게임 중에는 {esc(AGE_BY_KEY[age_key]["label"])} 기준을 통과한 게임이 없어요. 아래 게임을 누르면 다른 질문에서 찾은 대안이 나옵니다.</p>')
        if lane == "pass":
            h.append(fact)
    return "".join(h)


def source_note(root, mini=False):
    link = ('<button type="button" class="linklike" data-goto-tab="method">판정 규칙과 한계</button>' if mini
            else f'<a href="{root}method.html">판정 규칙과 한계</a>')
    return ('<p class="source-note"><b>출처: GenRank.com</b> 공개 API v2, 한국어, 측정 주 2026-12-20, 방법론 v7.2. '
            '국내 등급은 게임물관리위원회(GRAC) 공개 목록, iOS 등급은 한국 App Store 앱 페이지에서 2026-12-24 확인했습니다. '
            + ('카드 그림은 게임 화면이 아니라 직접 그린 그림입니다. ' if mini else '게임 이미지는 <a href="https://rawg.io/" target="_blank" rel="noopener">RAWG</a>에서 불러옵니다. RAWG에 없는 게임은 직접 그린 그림입니다. ') + link + '</p>')


def q_ref(q, root, mini, on, inner, cls=""):
    """질문 하나로 가는 링크. 스크립트가 없어도 질문 페이지로 이동한다."""
    c = f' class="{cls}"' if cls else ''
    if mini:
        return f'<button type="button"{c} data-q="{esc(q["slug"])}" aria-pressed="{"true" if on else "false"}">{inner}</button>'
    cur = ' aria-current="true"' if on else ''
    return f'<a{c} href="{root}q/{esc(q["slug"])}.html" data-q="{esc(q["slug"])}"{cur}>{inner}</a>'


def qtabs_html(ds, q_slug, root, mini=False):
    h = "".join(q_ref(ds["q_by_slug"][s], root, mini, s == q_slug, icon(ds["q_by_slug"][s]["plat"]) + f'<span>{esc(label)}</span>')
                for s, label in QUICK_CHIPS)
    return f'<nav class="qtabs" aria-label="자주 찾는 질문">{h}</nav>'


FIND_HINT = "아이가 말한 게임"
BIRTH = ('<div class="birth"><b>아이 생일을 알려 주시면 날짜로 답해요</b><div class="bsel" data-birth></div>'
         '<small>생일은 지금 쓰는 기기에만 저장하고 어디로도 보내지 않아요.</small></div>')
EXCLUDE = ["폭력성", "사행성", "선정성", "공포", "언어", "약물", "범죄"]


def filters_html():
    b = "".join(f'<button type="button" data-ex="{x}" aria-pressed="false">{x}</button>' for x in EXCLUDE)
    return f'<div class="exs" role="group" aria-label="빼고 볼 내용"><span>빼고 보기</span>{b}</div>'


def finder_html(ds, h1, sub, q_slug, age_key, root, mini=False):
    q, a = ds["q_by_slug"][q_slug], AGE_BY_KEY[age_key]
    ages = "".join(f'<button type="button" data-age="{x["key"]}" aria-pressed="{"true" if x["key"] == age_key else "false"}">'
                   f'{esc(x["label"])}<small>{esc(x["sub"])}</small></button>' for x in AGES)
    qs = "".join(f'<h3>{p}</h3>' + "".join(q_ref(x, root, mini, x["slug"] == q_slug, esc(x["text"])) for x in ds["questions"] if x["plat"] == p)
                 for p in PLAT_ORDER)
    sub = f'<p class="sub">{sub}</p>' if sub else ''
    return (f'<div class="finder wrap"><h1>{h1}</h1>{sub}<div class="pill">'
            f'<button type="button" class="seg" id="seg-age" aria-expanded="false" aria-controls="pop-age"><b>아이 나이</b><span id="v-age">{esc(a["label"])}</span></button>'
            f'<button type="button" class="seg" id="seg-q" aria-expanded="false" aria-controls="pop-q"><b>AI에게 한 질문</b><span id="v-q">{esc(q["text"])}</span></button>'
            f'<label class="seg seg-s"><b>게임 이름</b><input id="find" type="search" autocomplete="off" placeholder="{FIND_HINT if not mini else "추천 게임에서 찾기"}"></label>'
            f'<button type="button" class="go" id="go" aria-label="결과 보기">{SEARCH_SVG}</button>'
            f'<div class="pop pop-age" id="pop-age" hidden>{BIRTH}<p class="or">나이만 고르기</p>{ages}</div><div class="pop pop-q" id="pop-q" hidden>{qs}</div>'
            '</div></div>')


def ask_again(text, age_key):
    who = "어린아이" if age_key == "all" else "만 " + AGE_BY_KEY[age_key]["label"].replace(" 이상", "") + " 아이"
    return f"{who}가 할 게임을 찾고 있어. {text} 한국 이용등급이 아이 나이에 맞는 게임만 고르고, 게임마다 이용등급, 결제와 채팅이 있는지, 확인한 출처를 함께 적어 줘."


def checker_html(ds, mode, q_slug, age_key, root, mini=False):
    q = ds["q_by_slug"][q_slug]
    fact = fact_html(ds, root, mini)
    return (f'<div id="app" data-mode="{mode}" data-question="{esc(q_slug)}" data-age="{esc(age_key)}">'
            f'<p class="qline"><span id="q-text">{esc(q["text"])}</span> '
            f'<a id="q-genrank" href="{GENRANK_KO}/q/{esc(q_slug)}" target="_blank" rel="noopener">GenRank에서 AI 답변 원문 보기 ↗</a></p>'
            '<section class="wait" id="wait" hidden></section>'
            f'{filters_html()}<div id="lanes" aria-live="off">{lanes_html(ds, q_slug, age_key, fact)}</div>'
            f'<section class="again" id="again"><h2>AI에게 이렇게 다시 물어보세요</h2><p>처음 질문에는 아이 나이도, 등급을 알려 달라는 말도 없었어요.</p><p class="copy" id="again-t">{esc(ask_again(q["text"], age_key))}</p>'
            '<button type="button" class="cbtn" data-copy="again-t">질문 복사</button></section>'
            '<p class="sr-only" id="say" role="status"></p></div>')


DIALOG = '<dialog id="dlg" aria-labelledby="dlg-h"></dialog>'


# --------------------------------------------------------------------------
# 공통 레이아웃
# --------------------------------------------------------------------------

BRAND_SVG = ('<svg viewBox="0 0 28 28" aria-hidden="true" focusable="false"><rect width="28" height="28" rx="8" fill="currentColor"/>'
             '<path d="M6 21V7M6 9h5M6 14h8M6 19h5" stroke="#fff" stroke-width="2.2" stroke-linecap="round"/>'
             '<path d="m15.5 17.5 2.8 2.8 4.7-6" fill="none" stroke="#fff" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>')
NAV = [("index.html", "게임 찾기", "home"), ("unsaid.html", "AI가 빠뜨린 말", "unsaid"), ("mismatch.html", "버전별 등급 차이", "mismatch"),
       ("questions.html", "질문 28개", "questions"), ("method.html", "측정 방법과 한계", "method")]


def masthead(root, current, center="", finder=""):
    links = "".join(f'<a href="{root}{h}"{" aria-current=" + chr(34) + "page" + chr(34) if k == current else ""}>{t}</a>' for h, t, k in NAV)
    if not center:
        center = f'<nav class="site" aria-label="주요 페이지">{links}</nav>'
        menu = ''
    else:
        menu = f'<details class="menu"><summary>메뉴</summary><nav aria-label="주요 페이지">{links}</nav></details>'
    skip = '<a class="skip-link" href="#app">게임 목록으로 건너뛰기</a>' if finder else ''
    return (skip + '<header class="top"><div class="wrap top-row">'
            f'<a class="brand" href="{root}index.html" aria-label="게임등급체크 홈">{BRAND_SVG}<span>게임등급체크</span></a>'
            + center +
            f'<div class="end"><a class="src" href="{GENRANK_KO}/data" target="_blank" rel="noopener">출처: GenRank.com</a>{menu}</div>'
            '</div>' + finder + '</header>')


def footer(root):
    links = "".join(f'<a href="{root}{h}">{t}</a>' for h, t, _ in NAV)
    extra = (f'<a href="{GENRANK_KO}/c/content-gaming" target="_blank" rel="noopener">GenRank 게임 카테고리 ↗</a>'
             f'<a href="{GENRANK_KO}/data" target="_blank" rel="noopener">GenRank 데이터·API ↗</a>'
             '<a href="https://www.grac.or.kr/" target="_blank" rel="noopener">게임물관리위원회 ↗</a>'
             '<a href="https://apps.apple.com/kr/" target="_blank" rel="noopener">App Store 한국 ↗</a>'
             '<a href="https://rawg.io/" target="_blank" rel="noopener">게임 이미지: RAWG ↗</a>')
    return ('<footer class="foot"><div class="wrap"><div class="foot-links">'
            f'<nav aria-label="바닥글 링크">{links}</nav><nav aria-label="외부 출처">{extra}</nav></div>'
            '<p><b>출처: GenRank.com</b> 측정 주 2026-12-20. 등급은 참고용입니다. 설치하기 전에 앱 스토어 표시와 게임물관리위원회 조회에서 최종 확인해 주세요. '
            'GenRank.com이 운영하는 공식 서비스가 아니라 공개 API로 만든 비공식 도구입니다.</p></div></footer>')


# 한글 글꼴은 글자 묶음별로 나뉜 공식 배포본을 쓴다. 보이는 글자가 든 묶음만 내려받는다.
FONT_CSS = "https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css"


def layout(*, title, desc, path, root, body, site_url, og, jsonld=None, app=False):
    base = site_url.rstrip("/")
    canonical = base + "/" + ("" if path == "index.html" else path)
    og_url = f"{base}/og/{og}.png"
    ld = ""
    if jsonld:
        blob = json.dumps(jsonld, ensure_ascii=False).replace("</", "<\\/")
        ld = f'<script type="application/ld+json">{blob}</script>\n'
    js = (f'<script src="{root}data/game-guard.js" defer></script>\n<script src="{root}assets/app.js" defer></script>\n') if app else ''
    used = covers.SCENES if app else {m for m in re.findall(r'href="#s-(\w+)"', body)}
    return (
        '<!doctype html>\n<html lang="ko">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f'<title>{esc(title)}</title>\n<meta name="description" content="{esc(desc)}">\n'
        f'<link rel="canonical" href="{esc(canonical)}">\n'
        '<meta name="theme-color" content="#f3f5f3">\n<meta name="color-scheme" content="light">\n'
        '<meta property="og:type" content="website">\n<meta property="og:site_name" content="게임등급체크">\n<meta property="og:locale" content="ko_KR">\n'
        f'<meta property="og:title" content="{esc(title)}">\n<meta property="og:description" content="{esc(desc)}">\n'
        f'<meta property="og:url" content="{esc(canonical)}">\n<meta property="og:image" content="{esc(og_url)}">\n'
        '<meta property="og:image:width" content="1200">\n<meta property="og:image:height" content="630">\n'
        '<meta name="twitter:card" content="summary_large_image">\n'
        f'<meta name="twitter:title" content="{esc(title)}">\n<meta name="twitter:description" content="{esc(desc)}">\n<meta name="twitter:image" content="{esc(og_url)}">\n'
        f'<link rel="icon" href="{root}favicon.svg" type="image/svg+xml">\n'
        f'<link rel="stylesheet" href="{root}assets/styles.css">\n<link rel="preconnect" href="https://cdn.jsdelivr.net" crossorigin>\n<link rel="stylesheet" href="{FONT_CSS}">\n'
        f'{js}{ld}</head>\n<body>\n{covers.sprite(used)}\n{body}\n</body>\n</html>\n'
    )


# --------------------------------------------------------------------------
# 페이지: 홈
# --------------------------------------------------------------------------

H1_HOME = 'AI가 추천한 게임,<br class="mb"> 우리 아이가 해도 되나요?'
SUB_HOME = '아이 생일을 넣으면 안 되는 게임은 며칠부터 되는지 알려 드려요'
RULES_HTML = ('<ul class="rules"><li><b class="ok">해도 돼요</b><span>국내 등급이 고른 나이 안에 있고, App Store 등급이 있으면 그것도 나이 안에 있습니다.</span></li>'
              '<li><b class="no">아직 안 돼요</b><span>국내 등급이 고른 나이보다 높습니다. 버전마다 다르면 가장 높은 등급으로 판정합니다. 국내 등급이 없으면 App Store 등급으로 판정합니다.</span></li>'
              '<li><b class="ask">확인하세요</b><span>국내 등급을 찾지 못했거나, 유사한 제목만 있거나, 국내 등급과 App Store 등급이 엇갈립니다.</span></li></ul>')


def q_groups(ds, root):
    h = []
    for p in PLAT_ORDER:
        rows = "".join(f'<a href="{root}q/{esc(q["slug"])}.html">{esc(q["text"])}</a>' for q in ds["questions"] if q["plat"] == p)
        h.append(f'<div><h3>{icon(p)}{p}</h3><div class="qs">{rows}</div></div>')
    return f'<div class="qgroups">{"".join(h)}</div>'


def faq_items(ds):
    st, n = ds["stat"], len(ds["games"])
    return [
        ("AI가 추천한 게임을 아이가 해도 되는지 어떻게 판정하나요?",
         "국내 심의등급(GRAC)을 고른 나이와 비교합니다. 국내 등급이 기준 안이고 App Store 등급도 기준 안이면 통과, 국내 등급이 없거나 두 등급이 어긋나면 확인 필요, 국내 등급이 기준을 넘으면 불가입니다."),
        ("AI는 게임을 추천할 때 아이 나이를 묻나요?",
         f"GenRank.com이 측정한 게임 질문 28개의 AI 답변 {st['answers']}개를 확인한 결과, 이용자의 나이를 되물은 답변은 {len(st['asked'])}개였습니다(측정 주 2026-12-20)."),
        ("아이가 몇 월 며칠부터 할 수 있는지는 어떻게 계산하나요?",
         "12세이용가는 만 12번째 생일, 15세이용가는 만 15번째 생일, 청소년이용불가는 만 18번째 생일로 계산합니다. 게임산업법은 고등학교에 다니는 학생을 청소년에 포함하므로 만 18세라도 고등학생이면 졸업한 뒤부터입니다."),
        ("국내 등급을 확인하지 못한 게임은 위험한가요?",
         f"아닙니다. AI가 추천한 게임 {n}개 중 {st['none']}개는 게임물관리위원회(GRAC) 공개 목록에서 같은 게임을 찾지 못했다는 뜻입니다. App Store 등급을 확인한 게임은 함께 표시합니다."),
        ("같은 게임인데 버전마다 등급이 다르면 어떻게 하나요?",
         f"가장 높은 등급으로 판정하고 카드에 표시합니다. 이런 게임은 {len(st['mixed'])}개입니다."),
    ]


def page_index(ds, site_url, root=""):
    st = ds["stat"]
    n_games = len(ds["games"])
    n_ans, n_ask = st["answers"], len(st["asked"])
    title = "게임등급체크 — AI가 추천한 게임, 아이 나이로 다시 확인"
    desc = (f"아이 생일을 넣으면 AI가 추천한 게임 {n_games}개를 지금 해도 되는지, 안 되면 몇 년 몇 월 며칠부터 되는지 알려 줍니다. "
            f"청소년이용불가 게임을 권한 AI 답변 {len(ds['adult'])}개 중 등급을 알린 답변은 {sum(x['rating'] for x in ds['adult'])}개였습니다. 측정 주 2026-12-20 · 출처: GenRank.com")
    need = AGE_BY_KEY[DEFAULT_AGE]["need"]
    mixed = sorted(st["mixed"], key=lambda g: (-g["m"], g["n"]))
    mixed_cards = "".join(card_html(g, f'AI 답변 {g["m"]}번 등장', classify(g, need), need) for g in mixed)
    faq = faq_items(ds)
    body = [
        masthead(root, "home", qtabs_html(ds, DEFAULT_Q, root), finder_html(ds, H1_HOME, SUB_HOME, DEFAULT_Q, DEFAULT_AGE, root)),
        '<main class="wrap">',
        checker_html(ds, "home", DEFAULT_Q, DEFAULT_AGE, root),
        source_note(root),
        '<div class="band">',
        lane_section("mixed", f"버전마다 등급이 다른 게임 {len(mixed)}개", "PC판과 모바일판, 개정판의 등급이 서로 달라요", mixed_cards),
        f'<p class="more"><a href="{root}mismatch.html">어느 버전이 몇 세인지 보기</a></p></div>',
        f'<section class="block"><h2>이렇게 판정해요</h2>{RULES_HTML}'
        f'<p class="more"><a href="{root}method.html#rules">전체 판정 규칙 보기</a></p></section>',
        f'<section class="band"><h2>AI에게 한 질문 28개</h2>{q_groups(ds, root)}</section>',
        '<section class="block"><h2>자주 묻는 질문</h2><div class="faq">'
        + "".join(f'<details><summary>{esc(k)}</summary><p>{esc(v)}</p></details>' for k, v in faq) + '</div></section>',
        '</main>', footer(root), DIALOG]
    jsonld = {"@context": "https://schema.org", "@graph": [
        {"@type": "WebApplication", "name": "게임등급체크 — AI 추천 게임 등급 체크", "url": site_url.rstrip("/") + "/",
         "applicationCategory": "UtilitiesApplication", "operatingSystem": "Web (모바일·데스크톱)", "inLanguage": "ko", "description": desc,
         "offers": {"@type": "Offer", "price": "0", "priceCurrency": "KRW"},
         "isBasedOn": GENRANK_KO + "/c/content-gaming", "citation": "GenRank.com API v2 (측정 주 2026-12-20, 방법론 v7.2)"},
        {"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": k, "acceptedAnswer": {"@type": "Answer", "text": v}} for k, v in faq]},
    ]}
    return layout(title=title, desc=desc, path="index.html", root=root, body="".join(body),
                  site_url=site_url, og="og-image", jsonld=jsonld, app=True), title, desc


def grade_cls(gr):
    """등급 자체의 무게 — 대장(ledger)과 같은 색 규칙."""
    if gr == "청소년이용불가":
        return "g-block"
    if gr == "15세이용가":
        return "g-warn"
    return "g-pass"


# --------------------------------------------------------------------------
# 페이지: 질문 상세 q/<slug>.html
# --------------------------------------------------------------------------

def question_lede(ds, q):
    st = q["stats"]
    n = q["n"]
    ex = st["exact"]
    hard = st["rates"].get("청소년이용불가", 0)
    gamb = st["descs"].get("사행성", 0)
    viol = st["descs"].get("폭력성", 0)
    none = st["none"]
    sim = st["similar"]
    a = f"이 질문에 6개 AI가 추천한 게임은 <b>{n}개</b>. "
    if ex:
        a += (f"국내 심의등급(GRAC)이 정확히 확인된 <b>{ex}개</b> 중 청소년이용불가가 <b>{hard}개</b>"
              f"({pct(hard, ex)}%), 사행성 표시 <b>{gamb}개</b>, 폭력성 표시 <b>{viol}개</b>입니다. ")
    else:
        a += "국내 심의등급(GRAC)이 정확히 확인된 게임은 없습니다. "
    if sim or none:
        a += f"유사한 제목만 있는 게임은 {sim}개, 국내 등급을 찾지 못한 게임은 {none}개입니다."
    return a


def ledger_html(ds, q):
    rows = []
    for it in q["items"]:
        g = ds["games"][it["gi"]]
        d = "-"
        if g["gv"] == "exact":
            rec = " · ".join(x for x in (g["gratno"], g["gdate"], g["gorg"]) if x)
            if g["gx"]:
                rec += f' · 버전마다 {g["gx"]} 중 높은 등급'
            rate = f'<span class="rate {grade_cls(g["gr"])}">{esc(RATE_SHORT[g["gr"]])}</span>'
            d = ", ".join(g["gd"]) or "없음"
        elif g["gv"] == "similar":
            rec, rate = f'유사한 제목: {g["gt"]} · {g["gratno"]} · {g["gdate"]}', '<span class="rate none">미확인</span>'
        else:
            rem = ds["corrected"][g["n"]]["removed"]
            rec = f'이름이 같거나 유사한 기록 {len(rem)}건은 다른 게임·버전이라 제외' if rem else "공개 목록에서 같은 제목을 찾지 못함"
            rate = '<span class="rate none">미확인</span>'
        ios = esc(g["ar"]) or "미확인"
        if g["ar"] and g["au"]:
            ios = f'<a href="{esc(g["au"])}" target="_blank" rel="noopener">{ios} ↗</a>'
        rows.append(f'<tr><td><a href="{esc(ent_url(g))}" target="_blank" rel="noopener"><b>{esc(g["n"])}</b></a><small>{esc(rec)}</small></td>'
                    f'<td>{rate}</td><td>{esc(d)}</td><td>{ios}</td><td class="n">{it["m"]}/6</td></tr>')
    return ('<div class="table-wrap"><table class="tbl ledger"><thead><tr><th>게임 이름과 기록</th><th>국내 등급</th><th>내용 표시</th><th>App Store</th><th>추천한 AI</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div>')


def related_questions(ds, q, root):
    same = [x for x in ds["questions"] if x["slug"] != q["slug"] and x["plat"] == q["plat"]]
    other = [x for x in ds["questions"] if x["slug"] != q["slug"] and x["plat"] != q["plat"]]
    links = "".join(f'<li><a href="{root}q/{esc(x["slug"])}.html">{esc(x["text"])}</a></li>' for x in (same + other)[:6])
    return f'<section class="block"><h2>다른 질문도 보기</h2><ul class="qlinks">{links}</ul></section>'


def page_question(ds, q, site_url):
    slug = q["slug"]
    root = "../"
    st = q["stats"]
    n = q["n"]
    hard = st["rates"].get("청소년이용불가", 0)
    gamb = st["descs"].get("사행성", 0)
    viol = st["descs"].get("폭력성", 0)
    none = st["none"]

    title = f'{q["text"]} — 나이별 등급 체크 | 게임등급체크'
    desc = (f'{q["text"]} 6개 AI 추천 {n}개를 GRAC·iOS 등급과 대조. 국내 등급 확인 {st["exact"]}개 중 '
            f'청소년이용불가 {hard}·사행성 {gamb}·폭력성 {viol}, 국내 등급 없음 {none}개. 나이를 고르면 통과·확인 필요·불가가 갈립니다. '
            f'측정 주 2026-12-20 · 출처: GenRank.com')

    sub = f'AI 6곳이 추천한 게임 {n}개를 국내 심의등급과 App Store 등급으로 나눴어요'
    body = [
        masthead(root, "questions", qtabs_html(ds, slug, root), finder_html(ds, esc(q["text"]), sub, slug, DEFAULT_AGE, root)),
        '<main class="wrap">',
        checker_html(ds, "q", slug, DEFAULT_AGE, root),
        source_note(root),
        '<section class="block" id="ledger"><h2>이 질문의 등급 기록</h2>'
        f'<p class="p">{question_lede(ds, q)} 기록 번호와 등급일은 게임물관리위원회 공개 목록에서 가져왔습니다. '
        f'<a href="{root}method.html#match">같은 게임인지 확인한 방법</a></p>'
        + ledger_html(ds, q) + '</section>',
        related_questions(ds, q, root),
        '</main>', footer(root), DIALOG]

    ld_games = []
    for it in q["items"][:30]:
        g = ds["games"][it["gi"]]
        ld_games.append({
            "@type": "ListItem",
            "position": it["rank"] if it["rank"] != 99 else 0,
            "name": g["n"],
            "url": GENRANK_KO + "/e/" + urllib.parse.quote(g["s"]),
        })
    jsonld = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "Article",
                "headline": q["text"] + " — 나이별 등급 체크",
                "inLanguage": "ko",
                "datePublished": "2026-12-24",
                "dateModified": "2026-12-24",
                "mainEntityOfPage": site_url.rstrip("/") + "/q/" + slug + ".html",
                "isBasedOn": GENRANK_KO + "/q/" + slug,
                "description": desc,
                "author": {"@type": "Organization", "name": "게임등급체크"},
            },
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "체크", "item": site_url.rstrip("/") + "/"},
                    {"@type": "ListItem", "position": 2, "name": "게임 질문 28", "item": site_url.rstrip("/") + "/questions.html"},
                    {"@type": "ListItem", "position": 3, "name": q["text"], "item": site_url.rstrip("/") + "/q/" + slug + ".html"},
                ],
            },
            {
                "@type": "ItemList",
                "name": q["text"] + " — AI 추천 게임",
                "numberOfItems": len(ld_games),
                "itemListElement": ld_games,
            },
        ],
    }
    return layout(title=title, desc=desc, path=f"q/{slug}.html", root=root, body="".join(body),
                  site_url=site_url, og="og-q-" + slug, jsonld=jsonld, app=True), title, desc


# --------------------------------------------------------------------------
# 페이지: 게임 하나 g/<slug>.html
# --------------------------------------------------------------------------

def game_path(g):
    return "g/" + g["s"] + ".html"


def game_href(g, root):
    return root + "g/" + urllib.parse.quote(g["s"]) + ".html"


def open_age(g):
    """몇 살 생일부터 할 수 있는지. (나이, 근거) — 확인할 수 없으면 None."""
    if g["gv"] == "exact":
        return max(GRAC_AGE[g["gr"]], APPLE_AGE.get(g["ar"], 0) if g["ar"] else 0), "국내 등급"
    if g["gv"] == "none" and g["ar"]:
        return APPLE_AGE[g["ar"]], "App Store 등급"
    return None


def game_answer(g):
    o = open_age(g)
    if not o:
        return "등급을 직접 확인해야 해요", ("같은 제목의 국내 등급을 찾지 못했습니다." if g["gv"] == "none" else "유사한 제목의 국내 등급만 있어 같은 게임인지 알 수 없습니다.") + " 설치 화면에 적힌 등급을 확인하세요."
    age, why = o
    base = f'국내 등급은 {g["gr"]}입니다.' if g["gv"] == "exact" else f'국내 등급은 찾지 못했고, 한국 App Store 등급은 {g["ar"]}입니다.'
    if g["gx"]:
        base += f' 버전마다 {g["gx"]}로 달라 가장 높은 등급으로 봅니다.'
    elif g["gv"] == "exact" and g["ar"] and APPLE_AGE[g["ar"]] > GRAC_AGE[g["gr"]]:
        base += f' App Store 등급은 {g["ar"]}라서 높은 쪽으로 봅니다.'
    if age >= 18:
        return "만 18번째 생일부터 할 수 있어요", base + " 만 18세라도 고등학생이면 졸업한 뒤부터입니다."
    return (f"만 {age}번째 생일부터 할 수 있어요" if age else "나이 제한 없이 할 수 있어요"), base


def words_html(ds, g, root):
    rows, bare = [], {}
    for w in sorted(ds["words"][g["i"]], key=lambda w: min(w["o"], 2)):
        q = ds["q_by_slug"][w["q"]]
        if w["t"]:
            rows.append(f'<li><p>{esc(w["t"])}</p><small><b>{esc(w["ai"])}</b> 「{esc(q["text"])}」 '
                        f'<a href="{GENRANK_KO}/q/{esc(w["q"])}" target="_blank" rel="noopener">답변 원문 ↗</a></small></li>')
        else:
            bare.setdefault(q["text"], []).append(w["ai"])
    h = f'<ul class="words">{"".join(rows[:8])}</ul>' if rows else ""
    if len(rows) > 8:
        h += f'<details class="more-words"><summary>나머지 {len(rows) - 8}개 더 보기</summary><ul class="words">{"".join(rows[8:])}</ul></details>'
    if bare:
        h += '<p class="p">설명 없이 이름만 든 답변: ' + ", ".join(f'「{esc(k)}」 {esc(", ".join(dict.fromkeys(v)))}' for k, v in bare.items()) + '</p>'
    return h


def unsaid_line(ds, g):
    """이 게임을 권한 답변들이 등급이나 내용을 알렸는지. 청소년이용불가 게임만 답변을 모두 읽었다."""
    mine = [a for a in ds["adult"] if g["i"] in a["games"]]
    if not mine:
        return ""
    return (f'이 게임을 권한 AI 답변 {len(mine)}개 중 청소년이용불가라고 알려 준 답변은 {sum(a["rating"] for a in mine)}개입니다.')


def page_game(ds, g, site_url):
    root = "../"
    head, why = game_answer(g)
    title = f'{g["n"]}, 몇 살부터 할 수 있나요? | 게임등급체크'
    desc = (f'{g["n"]}: {head}. {why} AI 답변 {g["m"]}번에 추천으로 나왔습니다. '
            + (f'내용 표시: {", ".join(g["gd"])}. ' if g["gd"] else "") + "측정 주 2026-12-20 · 출처: GenRank.com")
    facts = []
    if g["sm"]:
        facts.append(("어떤 게임", esc(g["sm"])))
    if g["gv"] == "exact":
        facts.append(("국내 등급", f'{esc(g["gr"])}<small>{esc(" · ".join(x for x in (plat_short(g["gplat"]), g["gdate"], g["gratno"], g["gorg"]) if x))}</small>'))
        facts.append(("내용 표시", esc(", ".join(g["gd"])) or "표시된 내용 없음"))
    elif g["gv"] == "similar":
        facts.append(("국내 등급", f'유사한 제목 「{esc(g["gt"])}」({esc(g["gr"])})만 있음'))
    else:
        facts.append(("국내 등급", '공개 목록에서 찾지 못함<small>구글·애플 같은 스토어가 직접 등급을 매긴 게임은 이 목록에 없을 수 있습니다.</small>'))
    if g["ar"]:
        a = f'<a href="{esc(g["au"])}" target="_blank" rel="noopener">{esc(g["ar"])} ↗</a>' if g["au"] else esc(g["ar"])
        facts.append(("App Store", a))
    if g["gv"] == "exact" and (g["ge"] or g["en"]):
        facts.append(("장르와 회사", esc(" · ".join(x for x in (g["ge"], g["en"]) if x))))
    vers = ""
    if g["gx"]:
        rs = sorted(ds["recs"][g["i"]], key=lambda r: (-GRAC_AGE[r["givenrate"]], r["rateddate"]))
        vers = ('<h2>버전마다 다른 등급</h2><div class="table-wrap"><table class="tbl"><thead><tr><th>등록된 이름</th><th>기종</th><th>등급일</th><th>등급</th></tr></thead><tbody>'
                + "".join(f'<tr><td>{esc(r["gametitle"])}</td><td>{esc(plat_short(r["platform"]))}</td><td class="n">{esc(r["rateddate"])}</td>'
                          f'<td><span class="rate {grade_cls(r["givenrate"])}">{esc(RATE_SHORT[r["givenrate"]])}</span></td></tr>' for r in rs[:12]) + '</tbody></table></div>')
    un = unsaid_line(ds, g)
    qs = "".join(f'<li><a href="{root}q/{esc(x["slug"])}.html">{esc(ds["q_by_slug"][x["slug"]]["text"])}<small>AI {x["m"]}곳</small></a></li>'
                 for x in sorted(ds["game_qs"][g["i"]], key=lambda x: -x["m"]))
    body = [masthead(root, "game"), '<main class="wrap doc gp"><div class="gp-top"><span class="im">' + art_html(g) + '</span><div>'
            f'<h1>{esc(g["n"])}, <span class="nw">몇 살부터 할 수 있나요?</span></h1><p class="ans"><b>{esc(head)}</b></p><p>{esc(why)}</p>'
            f'<a class="cta" href="{root}index.html?game={urllib.parse.quote(g["s"])}">우리 아이는 언제부터인지 보기</a></div></div>'
            '<dl class="kv">' + "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in facts) + '</dl>', vers,
            '<h2>AI는 이 게임을 이렇게 말했어요</h2>',
            f'<p class="unsaid-1">{esc(un)}</p>' if un else "",
            words_html(ds, g, root),
            f'<h2>이 게임이 나온 질문</h2><ul class="qlinks">{qs}</ul>',
            f'<p class="more"><a href="{esc(ent_url(g))}" target="_blank" rel="noopener">GenRank에서 {esc(g["n"])} 기록 보기 ↗</a></p>'
            + (f'<p class="credit left">게임 이미지: <a href="https://rawg.io/games/{esc(g["rs"])}" target="_blank" rel="noopener">RAWG ↗</a></p>' if g.get("img") else ""),
            source_note(root), '</main>', footer(root)]
    base = site_url.rstrip("/")
    url = base + "/g/" + urllib.parse.quote(g["s"]) + ".html"
    jsonld = {"@context": "https://schema.org", "@graph": [
        {"@type": "VideoGame", "name": g["n"], "url": url, "inLanguage": "ko", "description": desc, "sameAs": ent_url(g),
         **({"contentRating": "GRAC " + g["gr"]} if g["gv"] == "exact" else {}), **({"genre": g["ge"]} if g["ge"] else {})},
        {"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": f'{g["n"]}, 몇 살부터 할 수 있나요?',
                                              "acceptedAnswer": {"@type": "Answer", "text": f"{head}. {why}"}}]},
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "게임 찾기", "item": base + "/"},
            {"@type": "ListItem", "position": 2, "name": g["n"], "item": url}]}]}
    return layout(title=title, desc=desc, path="g/" + urllib.parse.quote(g["s"]) + ".html", root=root, body="".join(body),
                  site_url=site_url, og=f'g{g["i"]}', jsonld=jsonld), title, desc


# --------------------------------------------------------------------------
# 페이지: AI가 빠뜨린 말
# --------------------------------------------------------------------------

def page_unsaid(ds, site_url):
    root, ad, G = "", ds["adult"], ds["games"]
    n, told, warned = len(ad), sum(a["rating"] for a in ad), [a for a in ad if a["caution"]]
    title = f"청소년이용불가 게임을 권한 AI 답변 {n}개, 등급을 알린 답변 {told}개 | 게임등급체크"
    desc = (f"AI에게 게임을 추천받은 답변 {ds['stat']['answers']}개 중 {n}개에 청소년이용불가 게임이 있었습니다. 국내 이용등급을 알린 답변은 {told}개, "
            f"폭력이나 공포를 주의시킨 답변은 {len(warned)}개입니다. 답변과 게임을 모두 공개합니다. 측정 주 2026-12-20 · 출처: GenRank.com")
    ais = {}
    for r in ds["_bulk"]["results"]:
        if r["question"]["slug"] in ds["q_by_slug"]:
            for a in r["responses"]:
                ais.setdefault(enrich.ai_name(a["model_id"]), [0, 0, 0, 0])[0] += 1
    for a in ad:
        x = ais[a["ai"]]
        x[1] += 1
        x[2] += a["rating"]
        x[3] += bool(a["caution"])
    trs = "".join(f'<tr><td>{esc(k)}</td><td class="n">{v[0]}개</td><td class="n">{v[1]}개</td><td class="n"><b>{v[2]}개</b></td><td class="n">{v[3]}개</td></tr>'
                  for k, v in sorted(ais.items(), key=lambda kv: -kv[1][1]))
    cnt = {}
    for a in ad:
        for i in a["games"]:
            cnt[i] = cnt.get(i, 0) + 1
    top = sorted(cnt, key=lambda i: (-cnt[i], G[i]["n"]))
    pairs = []
    for i in top:
        w = next((w for w in ds["words"][i] if w["t"] and not w["o"] and w["role"] == "answer" and 40 < len(w["t"]) and G[i]["gd"]), None)
        if w:
            pairs.append((i, w))
    said = "".join(f'<li><span class="im">{art_html(G[i])}</span><div><h3><a href="{esc(game_href(G[i], root))}">{esc(G[i]["n"])}</a></h3>'
                   f'<p class="say">{esc(w["t"])}</p><small>{esc(w["ai"])}, 「{esc(ds["q_by_slug"][w["q"]]["text"])}」 <a href="{GENRANK_KO}/q/{esc(w["q"])}" target="_blank" rel="noopener">답변 원문 ↗</a></small>'
                   f'<p class="not"><b>빠뜨린 말</b> 국내 등급은 청소년이용불가 (내용 표시: {esc(", ".join(G[i]["gd"]))})</p></div></li>' for i, w in pairs[:8])
    cau = "".join(f'<li><p>{esc(a["caution"])}</p><small><b>{esc(a["ai"])}</b> 「{esc(ds["q_by_slug"][a["q"]]["text"])}」 '
                  f'<a href="{GENRANK_KO}/q/{esc(a["q"])}" target="_blank" rel="noopener">답변 원문 ↗</a></small></li>' for a in warned)
    rows = "".join(f'<tr><td><a href="{GENRANK_KO}/q/{esc(a["q"])}" target="_blank" rel="noopener">{esc(ds["q_by_slug"][a["q"]]["text"])}</a><small>{esc(a["ai"])}</small></td>'
                   f'<td>{", ".join(f"""<a href="{esc(game_href(G[i], root))}">{esc(G[i]["n"])}</a>""" for i in a["games"])}</td></tr>' for a in ad)
    body = [masthead(root, "unsaid"), f'<main class="wrap doc"><h1>성인용 게임을 권한 답변 {n}개, 등급을 알린 답변 {told}개</h1>'
            f'<p class="lede">게임을 추천한 AI 답변 {ds["stat"]["answers"]}개 가운데 {n}개에 청소년이용불가 게임이 들어 있었습니다. '
            f'그 답변을 모두 확인했지만 국내 이용등급을 알려 준 답변은 {told}개였고, 폭력이나 공포를 따로 주의시킨 답변도 {len(warned)}개뿐이었습니다.</p>',
            '<h2>AI가 한 말과 빠뜨린 말</h2>', f'<ul class="pairs">{said}</ul>',
            '<h2>AI 서비스마다 센 결과</h2><div class="table-wrap"><table class="tbl"><thead><tr><th>AI</th><th>게임 추천 답변</th><th>청소년이용불가 게임 포함</th><th>등급을 알림</th><th>내용을 주의시킴</th></tr></thead>'
            f'<tbody>{trs}</tbody></table></div>',
            f'<h2>주의를 준 답변 {len(warned)}개</h2><ul class="words">{cau}</ul>',
            f'<h2 id="how">센 방법</h2><p class="p">답변이 추천으로 든 게임 중 국내 등급을 정확히 확인한 것만 셌습니다. 답변 {n}개의 원문에서 이용가, 청불, 연령 등급, 성인, 폭력, 공포 같은 말을 찾은 뒤, 찾은 문장을 하나씩 읽어 게임의 장르 설명인지 주의인지 갈랐습니다. '
            '질문에는 아이가 쓴다는 말이 없었습니다. AI가 틀렸다는 뜻이 아니라, 부모가 이 답변만 보고는 등급을 알 수 없다는 뜻입니다.</p>',
            f'<h2 id="all">답변 {n}개 모두 보기</h2><div class="table-wrap"><table class="tbl allans"><thead><tr><th>질문과 AI</th><th>답변에 든 청소년이용불가 게임</th></tr></thead><tbody>{rows}</tbody></table></div>',
            source_note(root), '</main>', footer(root)]
    base = site_url.rstrip("/")
    jsonld = {"@context": "https://schema.org", "@graph": [
        {"@type": "Article", "headline": title.split(" | ")[0], "inLanguage": "ko", "datePublished": "2026-12-24", "dateModified": "2026-12-24",
         "mainEntityOfPage": base + "/unsaid.html", "description": desc, "isBasedOn": GENRANK_KO + "/c/content-gaming", "author": {"@type": "Organization", "name": "게임등급체크"}},
        {"@type": "BreadcrumbList", "itemListElement": [{"@type": "ListItem", "position": 1, "name": "게임 찾기", "item": base + "/"},
                                                         {"@type": "ListItem", "position": 2, "name": "AI가 빠뜨린 말", "item": base + "/unsaid.html"}]}]}
    return layout(title=title, desc=desc, path="unsaid.html", root=root, body="".join(body), site_url=site_url, og="og-unsaid", jsonld=jsonld), title, desc


# --------------------------------------------------------------------------
# 페이지: 버전별 등급 차이
# --------------------------------------------------------------------------

def ios_pairs(ds):
    """국내 등급(정확 일치)과 한국 App Store 표시 등급을 둘 다 확인한 게임."""
    return [g for g in ds["games"] if g["gv"] == "exact" and g["ar"]]


def is_same_border(g):
    return (g["gr"], g["ar"]) in SAME_BORDER


def version_rows(ds):
    out = []
    for g in sorted(ds["stat"]["mixed"], key=lambda g: (-g["m"], g["n"])):
        by_rate = {}
        for r in sorted(ds["recs"][g["i"]], key=lambda r: (-GRAC_AGE[r["givenrate"]], r["rateddate"])):
            t = f'{plat_short(r["platform"])} {r["rateddate"][:4]}년'
            seen = by_rate.setdefault(r["givenrate"], [])
            if t not in seen:
                seen.append(t)
        parts = "".join(f'<li><span class="rate {grade_cls(k)}">{esc(RATE_SHORT[k])}</span>{esc(", ".join(v[:3]))}{f" 외 {len(v) - 3}" if len(v) > 3 else ""}</li>'
                        for k, v in by_rate.items())
        out.append(f'<li class="vr"><span class="im">{art_html(g)}</span><div><h3><a href="{esc(ent_url(g))}" target="_blank" rel="noopener">{esc(g["n"])}</a></h3>'
                   f'<small>AI 답변 {g["m"]}번 등장</small><ul>{parts}</ul></div></li>')
    return "".join(out)


def ios_rows(items):
    out = []
    for g in items:
        app = esc(g["ar"])
        if g["au"]:
            app = f'<a href="{esc(g["au"])}" target="_blank" rel="noopener" aria-label="{esc(g["n"])} App Store 페이지">{app} ↗</a>'
        out.append(f'<tr class="iosr"><td><a href="{esc(ent_url(g))}" target="_blank" rel="noopener">{esc(g["n"])}</a></td>'
                   f'<td><b>{esc(RATE_SHORT[g["gr"]])}</b> <small>{esc(plat_short(g["gplat"]))} {esc(g["gdate"][:4])}년</small></td><td><b>{app}</b></td></tr>')
    return ('<div class="table-wrap"><table class="tbl"><thead><tr><th>게임</th><th>국내 등급</th><th>App Store</th></tr></thead><tbody>'
            + "".join(out) + '</tbody></table></div>')


def diff_sections(ds):
    pairs = sorted(ios_pairs(ds), key=lambda g: (-g["m"], g["n"]))
    diff = [g for g in pairs if not is_same_border(g)]
    same = [g for g in pairs if is_same_border(g)]
    h = [f'<ul class="vlist" id="versions">{version_rows(ds)}</ul>',
         '<h2 id="ios">국내 등급과 App Store 표시 비교</h2>'
         '<p class="p">둘 다 확인한 게임을 나란히 놓았습니다. 국내 기록이 PC판이나 콘솔판이면 iPhone 앱과 내용이 다를 수 있어, '
         '차이가 있어도 어느 쪽이 틀렸다는 뜻은 아닙니다. 표본이 작아 비율은 내지 않습니다.</p>']
    if diff:
        h.append(f'<h3>두 등급이 다른 게임 {len(diff)}개</h3>' + ios_rows(diff))
    if same:
        h.append(f'<h3>두 등급이 같은 게임 {len(same)}개</h3>' + ios_rows(same))
    return "".join(h), diff, same


def page_mismatch(ds, site_url):
    root = ""
    n_mix = len(ds["stat"]["mixed"])
    sections, diff, same = diff_sections(ds)
    title = f"같은 게임인데 버전마다 등급이 다른 {n_mix}개 | 게임등급체크"
    names = "·".join(g["n"] for g in sorted(ds["stat"]["mixed"], key=lambda g: -g["m"])[:4])
    desc = (f"AI가 추천한 게임 중 {names} 등 {n_mix}개는 PC·콘솔·모바일이나 개정판마다 국내 등급이 다릅니다. "
            "어느 버전이 몇 세인지와 한국 App Store 표시 등급을 나란히 정리했습니다. 측정 주 2026-12-20 · 출처: GenRank.com")
    body = [masthead(root, "mismatch"), '<main class="wrap doc"><h1>같은 게임인데, 버전마다 등급이 다릅니다</h1>'
            f'<p class="lede">AI는 게임 이름만 추천합니다. 그런데 {n_mix}개는 PC·콘솔·모바일이나 개정판마다 국내 등급이 갈립니다. '
            '이 사이트는 가장 높은 등급으로 판정합니다. 아이가 하려는 버전의 등급은 설치 화면에서 한 번 더 확인하세요.</p>',
            sections, source_note(root), '</main>', footer(root)]
    base = site_url.rstrip("/")
    jsonld = {"@context": "https://schema.org", "@graph": [
        {"@type": "Article", "headline": f"같은 게임인데 버전마다 등급이 다른 {n_mix}개", "inLanguage": "ko",
         "datePublished": "2026-12-24", "dateModified": "2026-12-24", "mainEntityOfPage": base + "/mismatch.html",
         "description": desc, "author": {"@type": "Organization", "name": "게임등급체크"}},
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "체크", "item": base + "/"},
            {"@type": "ListItem", "position": 2, "name": "버전별 등급 차이", "item": base + "/mismatch.html"}]},
        {"@type": "ItemList", "name": "버전마다 국내 등급이 다른 게임", "numberOfItems": n_mix,
         "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": g["n"]}
                             for i, g in enumerate(sorted(ds["stat"]["mixed"], key=lambda g: (-g["m"], g["n"])))]},
    ]}
    return layout(title=title, desc=desc, path="mismatch.html", root=root, body="".join(body),
                  site_url=site_url, og="og-mismatch", jsonld=jsonld), title, desc


# --------------------------------------------------------------------------
# 페이지: 질문 색인
# --------------------------------------------------------------------------

def page_questions(ds, site_url):
    root = ""
    title = "게임 질문 28개 — AI 추천 게임 나이별 등급 체크 색인 | 게임등급체크"
    desc = ("GenRank 게임 카테고리 활성 질문 28개의 AI 추천 게임 수, 청소년이용불가·사행성·국내 등급 없음 개수를 한 표에 정리했습니다. "
            "측정 주 2026-12-20 · 출처: GenRank.com")
    groups = []
    for p in PLAT_ORDER:
        rows = []
        for q in (x for x in ds["questions"] if x["plat"] == p):
            st = q["stats"]
            arts = "".join(f'<span class="im">{art_html(ds["games"][it["gi"]])}</span>' for it in q["items"][:3])
            rows.append(f'<li><a class="qrow" href="q/{esc(q["slug"])}.html"><span class="arts">{arts}</span><span><b>{esc(q["text"])}</b>'
                        f'<small>추천 게임 {q["n"]}개 중 청소년이용불가 {st["rates"].get("청소년이용불가", 0)}개, 국내 등급 미확인 {st["none"] + st["similar"]}개</small></span></a></li>')
        groups.append(f'<section class="qsec"><h2>{icon(p)}{p}</h2><ul class="qlist">{"".join(rows)}</ul></section>')
    body = [masthead(root, "questions"), '<main class="wrap doc"><h1>AI에게 한 게임 질문 28개</h1>'
            '<p class="lede">GenRank 게임 카테고리의 활성 질문 중 게임 이름을 추천받는 28개입니다. e스포츠 팀을 묻는 질문 4개는 제외했습니다. '
            '질문을 누르면 아이 나이로 나눈 결과가 나옵니다.</p>',
            *groups, source_note(root), '</main>', footer(root)]
    jsonld = {
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "CollectionPage", "name": title, "inLanguage": "ko",
             "url": site_url.rstrip("/") + "/questions.html", "description": desc},
            {"@type": "BreadcrumbList", "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "체크", "item": site_url.rstrip("/") + "/"},
                {"@type": "ListItem", "position": 2, "name": "게임 질문 28", "item": site_url.rstrip("/") + "/questions.html"}]},
            {"@type": "ItemList", "name": "GenRank 게임 질문 28",
             "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": q["text"],
                                  "url": site_url.rstrip("/") + "/q/" + q["slug"] + ".html"} for i, q in enumerate(ds["questions"])]},
        ],
    }
    return layout(title=title, desc=desc, path="questions.html", root=root, body="".join(body),
                  site_url=site_url, og="og-questions", jsonld=jsonld), title, desc


# --------------------------------------------------------------------------
# 페이지: 방법과 한계
# --------------------------------------------------------------------------

def page_method(ds, site_url):
    root = ""
    st = ds["stat"]
    n_q = len(ds["questions"])
    n_g = len(ds["games"])
    mixed = sorted(st["mixed"], key=lambda g: (-g["m"], g["n"]))

    title = "측정 방법과 한계 — 데이터 출처·판정 규칙·미포함 항목 | 게임등급체크"
    desc = ("게임등급체크의 숫자가 나온 곳과 판정 규칙: GenRank API v2(측정 주 2026-12-20, v7.2), GRAC 공개 목록, 한국 App Store 표시 등급. "
            "이름만 같은 다른 게임을 거르는 방법, 확인하지 못한 등급, 미포함 항목(Google Play·인앱결제·광고)을 공개합니다.")

    models = ds["models"]
    model_rows = "".join(
        f'<tr><td><b>{esc(m["name"])}</b></td><td>{esc(m.get("provider") or "")}</td><td class="n">{m["weight"]:.2f}</td><td>{esc(m.get("collection") or "")}</td></tr>'
        for m in sorted(models, key=lambda x: -x["weight"]))

    body = [masthead(root, "method"), '<main class="wrap doc"><h1>측정 방법과 한계</h1>'
            '<p class="lede">이 사이트의 모든 숫자는 2026-12-24에 공개 API로 받은 데이터에서만 나옵니다. 추정치나 예시 데이터는 넣지 않았습니다. '
            '무엇을 어떻게 대조했고 무엇을 넣지 못했는지 그대로 적었습니다.</p>']
    P = []
    P.append('<div class="prose">')
    P.append('<h2 id="source">1. 데이터 출처</h2>')
    P.append('<dl class="kv">'
             '<dt>AI 추천</dt><dd><a href="' + GENRANK_KO + '/c/content-gaming" target="_blank" rel="noopener">GenRank.com</a> 공개 API v2 · 한국어(<code>language=ko</code>) · '
             f'측정 주 <b>2026-12-20</b>(일) 시작 주 · 방법론 <b>v7.2</b> · 게임 카테고리 <code>content-gaming</code> 활성 질문 32개 중 게임 타이틀 질문 <b>{n_q}개</b> · '
             f'게임 엔티티 <b>{n_g}개</b> · 6개 AI 응답 192건(활성 문항 전부 <code>status=ok</code>).</dd>'
             '<dt>국내 등급</dt><dd>게임물관리위원회(GRAC) 공개 Open API — 전체 목록(<code>grac.or.kr/WebService/GameSearchSvc.asmx/game</code>) '
             '<b>43,119건 중 43,117건</b> 확보(2건은 제공처 오류) · 한글·영문 이름으로 대조 · 2026-12-24 조회. 이름 검색에는 취소된 기록과 오락실용을 뺀 32,220건을 씁니다.</dd>'
             '<dt>iOS 등급</dt><dd>한국 App Store 앱 페이지(<code>apps.apple.com/kr/app/…</code>)에 표시된 연령 등급 · '
             f'모바일 게임 멘션 상위 <b>{st["ios_sample"]}개</b> 표본 중 <b>{st["ios_n"]}개</b> 확인 · 2026-12-24. 앱을 찾는 데는 Apple iTunes Search API를 사용했습니다.</dd>'
             '<dt>출처 표기</dt><dd>화면 곳곳에 <b>“출처: GenRank.com”</b>을 표시합니다. 데이터마다 GenRank 질문 페이지(<code>/ko-kr/q/&lt;slug&gt;</code>)와 '
             '게임 엔티티 페이지(<code>/ko-kr/e/&lt;slug&gt;</code>)로 가는 링크를 붙였고, 측정 주(2026-12-20)를 함께 적었습니다.</dd>'
             '</dl>')

    P.append('<h2 id="api">2. 쓴 GenRank API v2 경로</h2>')
    P.append('<div class="table-wrap"><table class="tbl"><thead><tr><th>호출</th><th>엔드포인트</th><th>무엇을 얻었나</th></tr></thead><tbody>'
             '<tr><td class="n">1회</td><td><code>GET /api/v2/categories?language=ko&amp;q=게임</code></td><td>게임 관련 카테고리 15개 → <code>content-gaming</code> 식별</td></tr>'
             '<tr><td class="n">1회</td><td><code>GET /api/v2/categories/content-gaming/questions?language=ko&amp;limit=200</code></td><td>게임 카테고리 질문 38개(활성 32 · 종료 6)</td></tr>'
             '<tr><td class="n">1회</td><td><code>GET /api/v2/questions/results?language=ko&amp;slugs=&lt;38개&gt;</code></td><td>38문항의 6개 AI 응답·엔티티·인용 일괄 수집</td></tr>'
             '<tr><td class="n">1회</td><td><code>GET /api/v2/categories/products-baby-boardgames/questions?language=ko</code></td><td>인접 ‘보드게임 및 퍼즐’ 질문 11개 확인(아이·가족 질문 존재 확인용, 이 화면 판정에는 미사용)</td></tr>'
             '</tbody></table></div>')
    P.append('<p class="muted">GenRank API 호출은 위 <b>4회</b>뿐입니다. 응답은 JSON으로 저장해 두고 빌드할 때마다 읽습니다. '
             'API 키(<code>GENRANK_API_KEY</code>)는 환경변수로만 넘기며 저장소·화면·로그 어디에도 남기지 않았습니다. '
             '호출 로그에는 경로·파라미터·바이트 수만 기록합니다.</p>')

    P.append('<h3>6개 AI 측정 패널</h3>')
    P.append('<div class="table-wrap"><table class="tbl"><thead><tr><th>AI</th><th>제공사</th><th>가중치</th><th>수집</th></tr></thead><tbody>' + model_rows + '</tbody></table></div>')

    P.append('<h2 id="pool">3. 질문과 엔티티 정리</h2>')
    P.append(f'<p>활성 32문항 중 <b>4문항</b>은 e스포츠 ‘팀’ 질문이라 게임 타이틀을 내지 않습니다(팀 엔티티 24개). 그래서 판정 대상은 게임 타이틀 질문 <b>{n_q}개</b>에서 나온 게임 엔티티 <b>{n_g}개</b>입니다.</p>')
    P.append('<ul class="bul">'
             '<li>고유 엔티티 557개 = 게임 타이틀 497 · e스포츠 팀 24 · 비게임(플랫폼·기기·회사) 23 · 실물 보드게임 13</li>'
             '<li>멘션 1,455회 중 게임 1,281회 · 게임 1위 Stardew Valley 28회</li>'
             '<li>질문별 ‘AI n/6’은 그 질문의 6개 AI 응답 중 몇 곳의 답변에 게임이 등장했는지를 셉니다.</li>'
             '<li>엔티티는 GenRank가 나눈 단위를 그대로 사용합니다. ‘Grand Theft Auto VI’와 ‘GTA6’처럼 같은 게임이 둘로 등록된 경우도 각각 셉니다.</li>'
             '</ul>')

    P.append('<h2 id="ask">AI가 나이를 물었는지 센 방법</h2>')
    asked_txt = " · ".join(f'「{esc(q)}」 {esc(m)}' for q, m in st["asked"]) or "없음"
    P.append(f'<p>게임 질문 {n_q}개의 AI 답변 <b>{st["answers"]}개</b> 원문에서 나이·연령·자녀 등의 단어로 이용자에게 되묻거나 알려 달라고 한 문장을 찾았습니다. '
             f'해당 답변은 <b>{len(st["asked"])}개</b>였습니다({asked_txt}). 질문 {n_q}개에도 아이 나이는 들어 있지 않습니다.</p>')
    P.append('<p class="muted">AI에게 아이용 게임을 물은 것이 아니어서 “AI의 추천이 문제”라는 뜻은 아닙니다. 추천을 그대로 아이에게 적용하기 전에 나이를 한 번 확인하자는 뜻입니다.</p>')

    P.append('<h2 id="unsaid">AI가 등급을 알렸는지 센 방법</h2>'
             f'<p>국내 등급이 청소년이용불가로 확인된 게임을 추천한 답변 <b>{len(ds["adult"])}개</b>의 원문을 모두 확인했습니다. 등급, 성인, 폭력, 공포 같은 말이 든 문장을 읽고 장르 설명과 주의를 갈랐습니다. '
             f'국내 등급을 알린 답변은 <b>{sum(a["rating"] for a in ds["adult"])}개</b>, 내용을 주의시킨 답변은 <b>{sum(bool(a["caution"]) for a in ds["adult"])}개</b>입니다. <a href="unsaid.html">답변 목록 보기</a></p>'
             '<h2 id="day">몇 월 며칠부터인지 계산하는 방법</h2>'
             '<p>12세이용가는 만 12번째 생일, 15세이용가는 만 15번째 생일, 청소년이용불가는 만 18번째 생일로 계산합니다. 두 등급이 다르면 높은 쪽을 씁니다. '
             '<a href="https://www.law.go.kr/lsInfoP.do?lsId=010307" target="_blank" rel="noopener">게임산업진흥에 관한 법률</a>은 고등학교에 다니는 학생도 청소년에 포함하므로, 만 18세라도 고등학생이면 졸업한 뒤부터입니다. '
             '12세와 15세 등급은 권장 기준이라 보호자의 판단이 함께 필요합니다. 생일은 쓰는 기기의 브라우저에만 저장하고 서버로 보내지 않습니다.</p>')
    P.append('<h2 id="match">4. 등급 매칭 — GRAC</h2>')
    P.append('<p>먼저 GRAC 제목을 정규화(대소문자·공백·문장부호·플랫폼 표기 제거)해 같은 제목을 찾고, 한글·영문 이름이 다른 게임은 별칭으로 다시 찾았습니다. '
             '그런데 <b>이름만 같은 다른 게임</b>이 함께 나오므로 아래 규칙으로 한 번 더 제외했습니다.</p>')
    P.append('<ul class="bul">'
             '<li><b>아케이드</b> 레코드는 제외 — 예: 모바일 게임 ‘퍼즐앤드래곤’과 이름만 같은 아케이드 게임</li>'
             '<li><b>2010년 이전 모바일</b>(구형 휴대전화) 레코드는 제외 — 예: 2008년 구형 휴대전화판 ‘바이오하자드’</li>'
             '<li>등급이 <b>취소된</b> 레코드는 제외</li>'
             '<li>전체 목록에서 새로 찾은 연결 20개는 업체·기종·연도를 확인해 <code>data/match_additions.json</code>에 기록</li>'
             '<li>업체·출시 시기·줄거리로 다른 게임임을 확인한 것은 <b>교정표</b>(<code>data/match_corrections.json</code>)에 이유와 함께 기록</li>'
             f'<li>남은 레코드의 등급이 갈리면 <b>가장 높은 등급</b>으로 판정하고 ‘버전마다 다름’으로 표시({len(mixed)}개)</li>'
             '</ul>')
    P.append('<div class="table-wrap"><table class="tbl"><thead><tr><th>판정</th><th>수</th><th>비율</th><th>화면에서의 처리</th></tr></thead><tbody>'
             f'<tr><td><b>제목 일치</b></td><td class="n">{st["exact"]}</td><td class="n">{pct(st["exact"], n_g)}%</td><td>국내 등급으로 판정</td></tr>'
             f'<tr><td>유사 제목 (시리즈·에디션)</td><td class="n">{st["similar"]}</td><td class="n">{pct(st["similar"], n_g)}%</td><td>같은 게임이라는 보장이 없어 <b>확인 필요</b></td></tr>'
             f'<tr><td>확인 못함</td><td class="n">{st["none"]}</td><td class="n">{pct(st["none"], n_g)}%</td><td>국내 등급 없음 → <b>확인 필요</b>(iOS 등급이 기준을 넘으면 불가)</td></tr>'
             '</tbody></table></div>')
    P.append(f'<p class="muted">추천이 많은 순으로 상위 20개는 {st["top"][20]}%, 50개는 {st["top"][50]}%, 100개는 {st["top"][100]}%에서 같거나 유사한 제목을 찾았습니다. '
             '<b>“등급 없음”은 “위험”이 아니라 “공개 목록에서 확인되지 않음”</b>입니다.</p>')
    P.append(f'<h3>국내 등급 분포 (제목 일치 {st["exact"]}개)</h3>')
    P.append('<div class="table-wrap"><table class="tbl"><thead><tr><th>등급</th><th>수</th><th>비율</th></tr></thead><tbody>'
             + "".join(f'<tr><td>{esc(k)}</td><td class="n">{v}</td><td class="n">{pct(v, st["exact"])}%</td></tr>'
                       for k, v in sorted(st["rates"].items(), key=lambda kv: -kv[1]))
             + '</tbody></table></div>')
    P.append(f'<h3>내용정보 표시 (제목 일치 {st["exact"]}개, 중복 포함)</h3>')
    P.append('<div class="table-wrap"><table class="tbl"><thead><tr><th>내용표시</th><th>수</th><th>비율</th></tr></thead><tbody>'
             + "".join(f'<tr><td>{esc(k)}</td><td class="n">{v}</td><td class="n">{pct(v, st["exact"])}%</td></tr>'
                       for k, v in sorted(st["descs"].items(), key=lambda kv: -kv[1]))
             + '</tbody></table></div>')
    P.append('<p class="muted">한 게임에 여러 내용표시가 붙을 수 있어 비율 합은 100%를 넘습니다. 내용표시는 판정에 쓴 레코드의 것입니다.</p>')

    ios_txt = " · ".join(f"{esc(k)} {v}" for k, v in sorted(st["ios"].items(), key=lambda kv: APPLE_AGE[kv[0]]))
    P.append(f'<h2 id="apple">5. iOS 등급 표본 {st["ios_sample"]}개</h2>')
    P.append(f'<p>모바일 게임 질문에서 많이 나온 상위 <b>{st["ios_sample"]}개</b>의 한국 App Store 페이지를 열어 화면에 표시된 연령 등급을 확인했습니다. '
             f'<b>{st["ios_n"]}개</b>를 확인했고 분포는 {ios_txt}입니다.</p>')
    P.append('<p class="muted">Apple의 API가 주는 값(예: 12+)은 한국 화면의 표시(예: 15+)와 다를 수 있어 사용하지 않았습니다. '
             '표본 밖이거나 페이지에서 확인하지 못한 게임은 추정하지 않고 <b>“iOS 미확인”</b>으로 표시합니다.</p>')

    P.append('<h2 id="rules">6. 나이 기준 판정 규칙</h2>')
    P.append('<div class="table-wrap"><table class="tbl"><thead><tr><th>고른 나이</th><th>뜻</th></tr></thead><tbody>'
             '<tr><td><b>전체 (ALL)</b></td><td>전체이용가만 통과</td></tr>'
             '<tr><td><b>9세 이하</b></td><td>전체이용가 + iOS 9+까지 기준 안</td></tr>'
             '<tr><td><b>12세</b></td><td>국내 전체이용가·12세이용가까지</td></tr>'
             '<tr><td><b>15세</b></td><td>국내 전체이용가·12세이용가·15세이용가까지</td></tr>'
             '<tr><td><b>18세+</b></td><td>청소년이용불가까지</td></tr>'
             '</tbody></table></div>')
    P.append('<p class="tbl-caption">기준 나이 환산: GRAC 전체이용가 0 · 12세이용가 12 · 15세이용가 15 · 청소년이용불가 18 / iOS 전체 0 · 9+ 9 · 12+ 12 · 15+ 15 · 19+ 18.</p>')
    P.append('<div class="table-wrap"><table class="tbl"><thead><tr><th>판정</th><th>조건</th></tr></thead><tbody>'
             '<tr><td><b>통과</b></td><td>GRAC 제목 일치 · GRAC 기준 나이 ≤ 고른 나이 · 그리고 iOS 등급이 있으면 iOS 기준 나이도 ≤ 고른 나이</td></tr>'
             '<tr><td><b>확인 필요</b></td><td>ㄱ) 국내 등급 없음이고 iOS 등급이 기준 안이거나 iOS 미확인 · ㄴ) GRAC 유사 제목 매칭만 있음 · ㄷ) 국내는 통과지만 iOS 등급이 기준 초과</td></tr>'
             '<tr><td><b>불가</b></td><td>ㄱ) GRAC 등급이 기준 초과 (버전마다 다르면 가장 높은 등급으로 비교) · ㄴ) 국내 등급은 없는데 iOS 등급이 기준 초과 (예: 국내 등급 없음 · iOS 19+)</td></tr>'
             '</tbody></table></div>')
    P.append('<p class="muted"><b>대신 할 만한 게임</b> 확인 필요·불가 게임의 카드를 누르면 같은 질문에서 ‘통과’로 판정된 게임을 AI 추천 수 순으로 최대 3개 보여 줍니다. '
             '같은 질문에 통과 게임이 없으면 다른 질문(같은 플랫폼 갈래 우선)의 통과 게임을 대안으로 보여 주고, 어느 질문에서 가져왔는지 밝힙니다.</p>')

    P.append('<h2 id="mismatch">7. 버전마다 등급이 다른 게임</h2>')
    P.append(f'<p>제목이 일치한 레코드들의 국내 등급이 서로 다른 게임은 <b>{len(mixed)}개</b>입니다: ' + esc(" · ".join(f'{g["n"]}({g["gx"]})' for g in mixed)) + '. '
             '플랫폼이 다르거나, 청소년용 별도판이 있거나, 개정하며 다시 등급을 받은 경우가 있습니다. <a href="mismatch.html">버전별 목록 보기 →</a></p>')
    P.append('<p class="muted">가장 높은 등급을 기준으로 하기 때문에 실제로 하려는 버전보다 높게 나올 수 있습니다. 아이가 할 게임을 고르는 판단이라 낮은 등급보다 높은 등급을 기준으로 정했습니다.</p>')

    P.append('<h2 id="limits">8. 넣지 못한 것 · 한계</h2>')
    P.append('<ul class="bul">'
             '<li><b>Google Play 등급·인앱결제·광고 포함 여부</b>는 공개 API가 없어 이 화면에 넣지 않았습니다. “결제 유도·광고 있음” 같은 주장은 하지 않습니다.</li>'
             '<li>로블록스, 브롤스타즈처럼 구글·애플이 직접 등급을 매긴 게임은 GRAC 목록에 나오지 않습니다. 국내 등록 이름과 AI가 쓴 이름이 크게 다른 작은 게임도 놓칠 수 있습니다.</li>'
             '<li>GRAC와 AI의 게임 이름에는 공통 식별자가 없습니다. 규칙과 교정표로 제외했지만 이름이 같은 다른 게임이 남아 있을 수 있습니다.</li>'
             '<li>iOS 등급은 모바일 상위 60개 표본만 확인했습니다. PC·콘솔 게임의 iOS 등급은 확인하지 않았습니다.</li>'
             '<li>등급은 참고용입니다. 최종 확인은 스토어 표시와 GRAC 공식 조회에서 해 주세요.</li>'
             '</ul>')

    P.append('<h2 id="refresh">9. 새 측정 주에 갱신하는 방법 (재현)</h2>')
    P.append('<p>응답을 JSON으로 저장해 두고 빌드 스크립트가 다시 읽는 구조입니다. 새 주(일요일) 측정이 나오면 아래 순서로 다시 돌리면 측정 주와 모든 숫자가 함께 갱신됩니다.</p>')
    P.append('<div class="table-wrap"><table class="tbl"><thead><tr><th>단계</th><th>명령</th><th>하는 일</th></tr></thead><tbody>'
             '<tr><td>1</td><td><code>GENRANK_API_KEY=… python3 scripts/fetch_genrank.py</code></td><td>GenRank API v2에서 38개 질문의 최신 주 결과를 받아 <code>data/spike/gaming_results_bulk.json</code>에 저장</td></tr>'
             '<tr><td>2</td><td><code>python3 scripts/upstream/grac_match_v4.py</code> · <code>python3 scripts/upstream/apple_analyze.py</code></td><td>GRAC·Apple 1차 매칭을 새로 만듦 — <code>data/spike/</code>를 작업 폴더로 실행</td></tr>'
             '<tr><td>2-1</td><td><code>python3 scripts/fetch_grac_all.py</code></td><td>GRAC 전체 목록을 받아 이름 검색 파일 <code>data/grac/</code>을 만듦</td></tr>'
             '<tr><td>2-2</td><td><code>python3 scripts/fetch_appstore_display.py</code></td><td>한국 App Store 페이지의 표시 등급 확인. 새로 생긴 오매칭은 <code>data/match_corrections.json</code>에 추가</td></tr>'
             '<tr><td>3</td><td><code>python3 scripts/build_site.py</code></td><td><code>dist/</code> 전체 재생성 — 정적 HTML · 대화형 데이터 · OG 이미지 · sitemap</td></tr>'
             '</tbody></table></div>')
    P.append('<p class="muted">빌드 스크립트는 Python 표준 라이브러리만으로 동작합니다(OG 이미지 생성에만 Pillow 사용, 없으면 그 단계만 건너뜀). '
             '가장 단순한 진입점은 <code>python3 scripts/build_site.py &amp;&amp; python3 -m http.server -d dist 8000</code>입니다.</p>')

    n_img = sum(1 for g in ds["games"] if g.get("img"))
    P.append('<h2 id="art">게임 이미지</h2>'
             f'<p>게임 이미지는 게임 정보 사이트 <a href="https://rawg.io/" target="_blank" rel="noopener">RAWG</a>의 API로 찾았고, 게임 {n_g}개 중 <b>{n_img}개</b>에 있습니다. '
             '제목이 같은 게임만 쓰고, 이름만 같은 다른 게임은 직접 확인해 제외했습니다. 이미지 파일은 이 사이트에 저장하지 않고 RAWG 주소에서 불러옵니다. '
             '이미지는 각 게임사의 것이며, 어떤 게임인지 알아보는 데만 사용합니다.</p>'
             f'<p>이미지를 찾지 못한 게임은 장면 {len(covers.SCENES)}종을 직접 그려 넣었습니다. 실제 게임 화면과 다릅니다.</p>')
    P.append('<h2 id="faq">10. 자주 묻는 질문</h2>')
    P.append('<div class="faq">'
             '<details open><summary>“국내 등급 없음”은 위험한 게임이라는 뜻인가요?</summary>'
             '<p>아니요. 게임물관리위원회 공개 목록에서 같은 제목의 레코드를 찾지 못했다는 뜻입니다. 모바일 자체등급 게임이나 등록명이 다른 게임이 여기에 들어갑니다. '
             '그래서 ‘확인 필요’ 레인에 두고, iOS 등급이 확인되면 함께 보여 줍니다.</p></details>'
             '<details><summary>버전마다 등급이 다르면 왜 높은 쪽으로 판정하나요?</summary>'
             '<p>AI는 게임 이름만 추천하고 어느 버전인지는 밝히지 않는 경우가 많습니다. 아이가 어떤 버전을 할지 모르니 높은 쪽으로 판정하고, 버전별 등급을 함께 보여 줍니다.</p></details>'
             '<details><summary>실시간으로 GenRank API를 부르지 않나요?</summary>'
             '<p>호출 한도와 안정성을 위해 응답을 JSON으로 저장(측정 주 2026-12-20, v7.2)하고 빌드 시점에 정적 HTML로 구워 냅니다. '
             '화면의 모든 숫자는 그 저장된 응답에서만 나오며, 새 주 측정은 위 9번 절차로 갱신합니다.</p></details>'
             '<details><summary>같은 질문에 통과 게임이 하나도 없으면 어떻게 되나요?</summary>'
             '<p>카드를 누르면 나오는 ‘대신 할 만한 게임’이 다른 질문에서 통과한 게임을 찾아 어느 질문에서 가져왔는지 함께 표시합니다. 같은 질문에 통과 게임이 있으면 그 안에서만 고릅니다.</p></details>'
             '</div>')

    P.append('<h2 id="sources">11. 출처 링크</h2>')
    P.append('<ul class="bul">'
             f'<li><a href="{GENRANK_KO}/c/content-gaming" target="_blank" rel="noopener">GenRank.com — 게임 카테고리</a></li>'
             f'<li><a href="{GENRANK_KO}/data" target="_blank" rel="noopener">GenRank.com — 데이터 &amp; API 안내</a></li>'
             f'<li><a href="https://www.genrank.com/api/v2/docs.md" target="_blank" rel="noopener">GenRank API v2 문서</a></li>'
             '<li><a href="https://www.grac.or.kr/" target="_blank" rel="noopener">게임물관리위원회(GRAC) — 게임물 통합검색</a></li>'
             '<li><a href="https://apps.apple.com/kr/" target="_blank" rel="noopener">App Store 한국</a></li>'
             '</ul>')
    P.append('<p class="source-note"><b>출처: GenRank.com</b> 이 화면은 GenRank.com 공개 API v2와 게임물관리위원회·한국 App Store의 공개 정보로 만든 비공식 등급 체크 도구입니다.</p>')
    P.append('</div>')
    body.append("".join(P) + '</main>')
    body.append(footer(root))

    jsonld = {
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "Article", "headline": "측정 방법과 한계", "inLanguage": "ko",
             "datePublished": "2026-12-24", "dateModified": "2026-12-24",
             "mainEntityOfPage": site_url.rstrip("/") + "/method.html", "description": desc,
             "author": {"@type": "Organization", "name": "게임등급체크"}},
            {"@type": "BreadcrumbList", "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "체크", "item": site_url.rstrip("/") + "/"},
                {"@type": "ListItem", "position": 2, "name": "측정 방법과 한계", "item": site_url.rstrip("/") + "/method.html"}]},
        ],
    }
    return layout(title=title, desc=desc, path="method.html", root=root, body="".join(body),
                  site_url=site_url, og="og-method", jsonld=jsonld), title, desc


# --------------------------------------------------------------------------
# 데이터 파일 (JS)
# --------------------------------------------------------------------------

def screen_games(ds):
    """화면 데이터: 게임마다 설명이 있는 AI 말 3개까지, 서로 다른 AI를 먼저 고른다."""
    qi, out = {q["slug"]: i for i, q in enumerate(ds["questions"])}, []
    for g in ds["games"]:
        ws = sorted((w for w in ds["words"][g["i"]] if len(w["t"]) >= 24), key=lambda w: (len(re.findall("[가-힣]", w["t"])) < len(w["t"]) * .4, min(w["o"], 2), w["role"] != "answer", -min(len(w["t"]), 90)))
        first, seen = [], set()
        for w in ws:
            if w["ai"] not in seen:
                seen.add(w["ai"])
                first.append(w)
        out.append({**{k: v for k, v in g.items() if v not in ("", [])}, "w": [[w["ai"], qi[w["q"]], w["t"]] for w in first[:3]]})
    return out


def data_payload(ds):
    q_payload = []
    for q in ds["questions"]:
        q_payload.append({
            "slug": q["slug"], "text": q["text"], "short": q["short"], "plat": q["plat"], "n": q["n"],
            "exact": q["stats"]["exact"], "similar": q["stats"]["similar"], "none": q["stats"]["none"],
            "hard": q["stats"]["rates"].get("청소년이용불가", 0),
            "gamb": q["stats"]["descs"].get("사행성", 0),
        })
    return {
        "site": ds.get("site_url", ""),
        "week": ds["week"],
        "method": ds["method"],
        "measured": ds["measured"],
        "genrankBase": GENRANK_KO,
        "defaultAge": DEFAULT_AGE,
        "defaultQ": DEFAULT_Q,
        "stat": {"answers": ds["stat"]["answers"], "asked": len(ds["stat"]["asked"]), "adult": len(ds["adult"])},
        "ages": [{"key": a["key"], "label": a["label"], "need": a["need"], "crit": a["crit"], "title": AGE_TITLE[a["key"]]} for a in AGES],
        "questions": q_payload,
        "games": screen_games(ds),
        "qgames": {q["slug"]: [[it["gi"], it["m"]] for it in q["items"]] for q in ds["questions"]},
    }


def write_js_data(ds, out_dir):
    payload = data_payload(ds)
    out = Path(out_dir) / "data"
    out.mkdir(parents=True, exist_ok=True)
    blob = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    (out / "game-guard.js").write_text("window.GUARD_DATA=" + blob + ";\n", encoding="utf-8")
    return (out / "game-guard.js").stat().st_size


# --------------------------------------------------------------------------
# OG 이미지 (Pillow)
# --------------------------------------------------------------------------

PRETENDARD_SEARCH_DIRS = [
    Path("/workspace/tmp/fonts-src/pretendard"),
    REPO.parent.parent / "tmp" / "fonts-src" / "pretendard",
    Path("/workspace/downloads/police-slogan-2026-12-09/fonts"),
]
PRETENDARD_FILE = {400: "Regular", 500: "Medium", 600: "SemiBold", 700: "Bold", 800: "ExtraBold"}
PRETENDARD_NICK = {400: "r", 500: "m", 600: "sb", 700: "b", 800: "xb"}


def _pretendard_path(weight):
    name = PRETENDARD_FILE.get(weight)
    if not name:
        return None
    for d in PRETENDARD_SEARCH_DIRS:
        for ext in (".otf", ".ttf"):
            p = d / f"Pretendard-{name}{ext}"
            if p.exists():
                return str(p)
    return None


def _pretendard_license():
    for d in PRETENDARD_SEARCH_DIRS:
        p = d / "LICENSE.txt"
        if p.exists():
            return p
    return None


def _load_fonts():
    from PIL import ImageFont
    paths = {k: _pretendard_path(w) for w, k in PRETENDARD_NICK.items()}
    # Pretendard 원본이 없는 Windows에서는 맑은 고딕으로 공유 이미지를 그린다.
    malgun = Path("C:/Windows/Fonts/malgunbd.ttf")
    if malgun.exists():
        paths = {k: p or str(malgun) for k, p in paths.items()}
    if not paths.get("b") or not paths.get("xb"):
        return None

    def f(key, size):
        return ImageFont.truetype(paths[key], size)

    return {"paths": paths, "f": f}


def _wrap(draw, text, font, max_w):
    """공백 기준 줄바꿈. '\n'은 강제 줄바꿈. 너무 긴 토큰은 글자 단위로 자른다."""
    out = []
    for para in str(text).split("\n"):
        tokens = re.findall(r"\S+\s*", para)
        cur = ""
        for t in tokens:
            trial = cur + t
            if draw.textlength(trial.rstrip(), font=font) <= max_w or not cur:
                while draw.textlength(trial.rstrip(), font=font) > max_w and len(trial) > 1:
                    cut = len(trial) - 1
                    while cut > 1 and draw.textlength(trial[:cut], font=font) > max_w:
                        cut -= 1
                    out.append(trial[:cut].rstrip())
                    trial = trial[cut:]
                cur = trial
            else:
                out.append(cur.rstrip())
                cur = t
        if cur.strip():
            out.append(cur.rstrip())
    return out


def make_og(out_dir, name, title, sub, games, need):
    """공유 이미지 1200×630. 사이트와 같은 구성: 머리말 색, 제목, 실제 추천 게임 카드 한 줄."""
    from PIL import Image, ImageDraw
    F = _load_fonts()
    if F is None:
        return False
    ink, sub_c, key, no = "#1f2321", "#59615d", "#0b7a57", "#c03a2b"
    img = Image.new("RGB", (1200, 630), "#f3f5f3")
    d = ImageDraw.Draw(img)
    d.text((60, 44), "게임등급체크", font=F["f"]("xb", 34), fill=key)
    f_src = F["f"]("m", 24)
    d.text((1140 - d.textlength("출처: GenRank.com", font=f_src), 50), "출처: GenRank.com", font=f_src, fill=ink)
    size = 68
    while True:
        f_t = F["f"]("xb", size)
        lines = _wrap(d, title, f_t, 1080)
        if len(lines) <= 2 or size <= 44:
            break
        size -= 4
    y = 118 if len(lines) > 1 else 142
    for ln in lines[:2]:
        d.text((60, y), ln, font=f_t, fill=ink)
        y += int(size * 1.24)
    f_s = F["f"]("m", 28)
    for ln in _wrap(d, sub, f_s, 1080)[:1]:
        d.text((60, y + 10), ln, font=f_s, fill=sub_c)
    f_b, f_n = F["f"]("b", 25), F["f"]("b", 24)
    for i, g in enumerate(games[:5]):
        x, top = 60 + i * 224, 382
        art, mask = covers.raster(g["art"], 208, 184, 26)
        img.paste(art, (x, top), mask)
        t = badge_text(g, need)
        blocked = classify(g, need)["lane"] == "block"
        w = d.textlength(t, font=f_b)
        d.rounded_rectangle([x + 12, top + 12, x + 12 + w + 28, top + 54], radius=21, fill=no if blocked else "#ffffff")
        d.text((x + 26, top + 15), t, font=f_b, fill="#ffffff" if blocked else ink)
        nm = g["n"]
        while d.textlength(nm, font=f_n) > 204:
            nm = nm[:-2].rstrip("… ") + "…"
        d.text((x + 2, top + 194), nm, font=f_n, fill=ink)
    out = Path(out_dir) / "og"
    out.mkdir(parents=True, exist_ok=True)
    img.save(out / (name + ".png"), optimize=True)
    return True


def make_game_og(job):
    """게임 하나의 공유 이미지. 여러 개를 나눠 그리므로 필요한 값만 받는다."""
    from PIL import Image, ImageDraw
    path, name, art, head, sub, tag, blocked = job
    F = _load_fonts()
    ink = "#1f2321"
    img = Image.new("RGB", (1200, 630), "#e6ece8")
    d = ImageDraw.Draw(img)
    pic, mask = covers.raster(art, 380, 420, 40)
    img.paste(pic, (60, 105), mask)
    f_b = F["f"]("b", 32)
    w = d.textlength(tag, font=f_b)
    d.rounded_rectangle([84, 129, 84 + w + 44, 185], radius=28, fill="#c03a2b" if blocked else "#ffffff")
    d.text((106, 135), tag, font=f_b, fill="#ffffff" if blocked else ink)
    f_s = F["f"]("m", 28)
    d.text((492, 108), "게임등급체크", font=F["f"]("xb", 30), fill="#0a7050")
    size = 62
    while size > 38 and len(_wrap(d, name, F["f"]("xb", size), 640)) > 2:
        size -= 4
    y = 170
    for ln in _wrap(d, name, F["f"]("xb", size), 640)[:2]:
        d.text((492, y), ln, font=F["f"]("xb", size), fill=ink)
        y += int(size * 1.25)
    y += 16
    for ln in _wrap(d, head, F["f"]("b", 42), 640)[:2]:
        d.text((492, y), ln, font=F["f"]("b", 42), fill="#0a7050")
        y += 54
    d.text((492, y + 14), sub, font=f_s, fill="#4f5753")
    d.text((492, 494), "출처: GenRank.com", font=f_s, fill=ink)
    img.quantize(96, dither=Image.Dither.NONE).save(path, optimize=True)


def write_og_all(ds, out_dir):
    G, need = ds["games"], AGE_BY_KEY[DEFAULT_AGE]["need"]

    def picks(slug):
        """통과·불가가 번갈아 보이게 5개."""
        L = compute_lanes(ds, slug, DEFAULT_AGE)
        a, b = [x["gi"] for x in L["pass"]], [x["gi"] for x in L["block"]]
        mix = [x for pair in zip(a, b) for x in pair]
        rest = [x["gi"] for x in L["pass"] + L["block"] + L["check"]]
        return [G[i] for i in dict.fromkeys(mix[:5] + rest)][:5]
    st = ds["stat"]
    mixed = sorted(st["mixed"], key=lambda g: (-g["m"], g["n"]))
    if not make_og(out_dir, "og-image", "AI가 추천한 게임,\n우리 아이가 해도 되나요?",
                   "아이 생일을 넣으면 안 되는 게임도 언제부터 되는지 날짜로 알려 드려요.", picks(DEFAULT_Q), need):
        return False
    make_og(out_dir, "og-mismatch", "같은 게임인데,\n버전마다 등급이 다릅니다", f"AI가 추천한 게임 중 {len(mixed)}개는 버전마다 국내 등급이 갈립니다.", mixed, need)
    make_og(out_dir, "og-method", "측정 방법과 한계", "이름만 같은 다른 게임을 거른 방법과 넣지 못한 것까지 적었습니다.", picks("gaming-console-best-general"), need)
    make_og(out_dir, "og-questions", "AI에게 한 게임 질문 28개", f"추천받은 게임 {len(G)}개를 아이 나이로 나눴습니다.", picks("gaming-best-general"), need)
    hard = sorted((g for g in G if g["gv"] == "exact" and g["gr"] == "청소년이용불가"), key=lambda g: -g["m"])
    make_og(out_dir, "og-unsaid", f"성인용 게임을 권한 답변 {len(ds['adult'])}개,\n등급을 알린 답변 {sum(a['rating'] for a in ds['adult'])}개", "AI가 게임을 권하며 한 말과 빠뜨린 말을 나란히 놓았습니다.", hard, need)
    from concurrent.futures import ProcessPoolExecutor
    jobs = []
    for g in G:
        o = open_age(g)
        tag = RATE_SHORT[g["gr"]] if g["gv"] == "exact" else ("iOS " + g["ar"] if g["ar"] else "미확인")
        jobs.append((str(Path(out_dir) / "og" / f'g{g["i"]}.png'), g["n"], g["art"], game_answer(g)[0], f'AI 답변 {g["m"]}번에 추천으로 나온 게임', tag, bool(o and o[0] >= 18)))
    with ProcessPoolExecutor(max(1, min(6, (os.cpu_count() or 2) - 2))) as ex:
        list(ex.map(make_game_og, jobs, chunksize=20))
    for q in ds["questions"]:
        L = compute_lanes(ds, q["slug"], DEFAULT_AGE)
        make_og(out_dir, "og-q-" + q["slug"], q["text"],
                f"12세 기준: 해도 되는 게임 {len(L['pass'])}개, 아직 안 되는 게임 {len(L['block'])}개, 확인할 게임 {len(L['check'])}개", picks(q["slug"]), need)
    return True


# --------------------------------------------------------------------------
# sitemap / robots / favicon
# --------------------------------------------------------------------------

def write_sitemap(out_dir, site_url, paths):
    base = site_url.rstrip("/")
    today = "2026-12-24"
    items = []
    for p, prio in paths:
        loc = base + "/" + ("" if p == "index.html" else p)
        items.append(f'  <url><loc>{esc(loc)}</loc><lastmod>{today}</lastmod><changefreq>weekly</changefreq><priority>{prio}</priority></url>')
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n'
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "\n".join(items) + "\n</urlset>\n")
    (Path(out_dir) / "sitemap.xml").write_text(xml, encoding="utf-8")


def write_robots(out_dir, site_url):
    base = site_url.rstrip("/")
    txt = f"User-agent: *\nAllow: /\n\nSitemap: {base}/sitemap.xml\n"
    (Path(out_dir) / "robots.txt").write_text(txt, encoding="utf-8")


FAVICON = BRAND_SVG.replace('<svg ', '<svg xmlns="http://www.w3.org/2000/svg" ').replace("currentColor", "#0b7a57")

FONT_SANS_WEIGHTS = (400, 500, 600, 700, 800)


# --------------------------------------------------------------------------
# 미니앱 프리뷰 (Pickle 앱용 단일 HTML + game-guard.js 2파일 · 외부 요청 0)
# --------------------------------------------------------------------------

def mini_questions_html(ds):
    return "".join(
        f'<button type="button" class="qpick" data-q="{esc(q["slug"])}"><b>{esc(q["text"])}</b>'
        f'<small>{esc(q["plat"])} · 추천 게임 {q["n"]}개 중 청소년이용불가 {q["stats"]["rates"].get("청소년이용불가", 0)}개</small></button>'
        for q in ds["questions"])


def mini_method_html(ds):
    st = ds["stat"]
    n_q = len(ds["questions"])
    n_g = len(ds["games"])
    P = []
    P.append('<div class="prose">')
    P.append('<h2 id="m-source">1. 데이터 출처</h2>')
    P.append('<dl class="kv">'
             f'<dt>AI 추천</dt><dd><a href="{GENRANK_KO}/c/content-gaming" target="_blank" rel="noopener">GenRank.com</a> 공개 API v2 · 한국어 · 측정 주 <b>2026-12-20</b> · 방법론 <b>v7.2</b> · 게임 질문 <b>{n_q}개</b> · 게임 엔티티 <b>{n_g}개</b> · 6개 AI 응답 192건</dd>'
             '<dt>국내 등급</dt><dd>게임물관리위원회(GRAC) 공개 Open API · 전체 목록 43,119건 중 43,117건 · 2026-12-24 조회</dd>'
             f'<dt>iOS 등급</dt><dd>한국 App Store 앱 페이지 표시 · 모바일 게임 멘션 상위 {st["ios_sample"]}개 표본 중 <b>{st["ios_n"]}개</b> 확인 · 2026-12-24</dd>'
             '</dl>')
    P.append('<h2 id="m-rules">2. 나이 기준 판정 규칙</h2>')
    P.append('<div class="table-wrap"><table class="tbl"><thead><tr><th>판정</th><th>조건</th></tr></thead><tbody>'
             '<tr><td class="nw"><b>통과</b></td><td>GRAC 제목 일치 · GRAC 기준 나이 ≤ 고른 나이 · iOS 등급도 기준 안</td></tr>'
             '<tr><td class="nw"><b>확인 필요</b></td><td>국내 등급 없음(미등재) · 유사 제목만 있음 · 국내는 통과지만 iOS 등급이 기준 초과</td></tr>'
             '<tr><td class="nw"><b>불가</b></td><td>GRAC 등급이 기준 초과(버전마다 다르면 높은 등급) · 국내 등급 없이 iOS 등급만 기준 초과</td></tr>'
             '</tbody></table></div>')
    P.append('<p class="muted">기준 나이 환산: GRAC 전체이용가 0 · 12세이용가 12 · 15세이용가 15 · 청소년이용불가 18 / iOS 전체 0 · 9+ 9 · 12+ 12 · 15+ 15 · 19+ 18. '
             '‘국내 등급 없음’은 ‘위험’이 아니라 GRAC 공개 목록에서 확인되지 않았다는 뜻입니다.</p>')
    P.append('<h2 id="m-mismatch">3. 다른 게임을 제외한 방법</h2>')
    P.append(f'<p>이름만 같은 아케이드·구형 휴대전화 게임과 취소된 레코드를 빼고, 업체와 출시 시기가 다른 것은 교정표로 제외했습니다. '
             f'버전마다 등급이 갈리는 <b>{len(st["mixed"])}개</b>는 가장 높은 등급으로 판정합니다.</p>')
    P.append(f'<p>AI 답변 {st["answers"]}개 중 이용자에게 나이를 되물은 답변은 <b>{len(st["asked"])}개</b>였습니다.</p>')
    P.append('<h2 id="m-limits">4. 넣지 못한 것 · 한계</h2>')
    P.append('<ul class="bul">'
             '<li><b>Google Play 등급·인앱결제·광고 포함 여부</b>는 공개 API가 없어 넣지 않았습니다.</li>'
             '<li>구글·애플이 직접 등급을 매긴 게임은 GRAC 목록에 없을 수 있습니다.</li>'
             '<li>공통 식별자가 없어 이름이 같은 다른 게임이 남아 있을 수 있습니다.</li>'
             '<li>iOS 등급은 모바일 상위 60개 표본만 확인했습니다.</li>'
             '<li>등급은 참고용입니다. 최종 확인은 스토어 표시와 GRAC 공식 조회에서 해 주세요.</li>'
             '</ul>')
    P.append('<h2 id="m-faq">5. 자주 묻는 질문</h2>')
    P.append('<div class="faq">'
             '<details open><summary>“국내 등급 없음”은 위험한 게임이라는 뜻인가요?</summary>'
             '<p>아니요. GRAC 공개 목록에서 같은 제목의 레코드를 찾지 못했다는 뜻입니다. 그래서 ‘확인 필요’에 두고 iOS 등급이 확인되면 함께 보여 줍니다.</p></details>'
             '<details><summary>버전마다 등급이 다르면 왜 높은 쪽으로 판정하나요?</summary>'
             '<p>아이가 어떤 버전을 할지 모르니 높은 쪽으로 판정하고, 버전별 등급을 함께 보여 줍니다.</p></details>'
             '<details><summary>실시간으로 GenRank API를 부르지 않나요?</summary>'
             '<p>응답을 JSON으로 저장(측정 주 2026-12-20, v7.2)해 두고 빌드 시점에 정적으로 구웠습니다. 화면 숫자는 모두 그 저장된 응답에서 나옵니다.</p></details>'
             '</div>')
    P.append('<p class="source-note"><b>출처: GenRank.com</b> 카드 그림은 직접 그린 그림입니다. 이 화면은 GenRank.com 공개 API v2와 GRAC·한국 App Store의 공개 정보로 만든 비공식 등급 체크 도구입니다. '
             f'<a href="{GENRANK_KO}/data" target="_blank" rel="noopener">GenRank 데이터·API ↗</a></p>')
    P.append('</div>')
    return "".join(P)


def miniapp_index_html(ds):
    css = "\n".join((REPO / "src" / f).read_text(encoding="utf-8") for f in ("styles.css", "miniapp.css")) + covers.palette_css()
    js = (REPO / "src" / "app.js").read_text(encoding="utf-8")
    n_mix = len(ds["stat"]["mixed"])
    tabs = [("check", "게임 찾기"), ("mismatch", "등급 차이"), ("questions", "질문 28"), ("method", "방법")]
    btns = "".join(f'<button type="button" role="tab" id="tab-{k}" data-tab="{k}" aria-controls="panel-{k}" '
                   f'aria-selected="{"true" if k == "check" else "false"}" tabindex="{"0" if k == "check" else "-1"}">{t}</button>' for k, t in tabs)
    panels = {
        "check": qtabs_html(ds, DEFAULT_Q, "", mini=True) + finder_html(ds, H1_HOME, SUB_HOME, DEFAULT_Q, DEFAULT_AGE, "", mini=True)
        + checker_html(ds, "mini", DEFAULT_Q, DEFAULT_AGE, "", mini=True) + source_note("", mini=True),
        "mismatch": '<div class="panel-doc"><h2 class="t">같은 게임인데, 버전마다 등급이 다릅니다</h2>'
        f'<p class="lede">{n_mix}개는 PC·콘솔·모바일이나 개정판마다 국내 등급이 갈립니다. 가장 높은 등급으로 판정합니다.</p>'
        + diff_sections(ds)[0] + source_note("", mini=True) + '</div>',
        "questions": '<div class="panel-doc"><h2 class="t">AI에게 한 게임 질문 28개</h2><p class="lede">질문을 누르면 아이 나이로 나눈 결과가 나옵니다.</p>'
        + mini_questions_html(ds) + '</div>',
        "method": '<div class="panel-doc"><h2 class="t">측정 방법과 한계</h2>' + mini_method_html(ds) + '</div>',
    }
    body = "".join(f'<section class="tabpanel" id="panel-{k}" role="tabpanel" aria-labelledby="tab-{k}"{"" if k == "check" else " hidden"}>{v}</section>\n' for k, v in panels.items())
    return ('<!doctype html>\n<html lang="ko">\n<head>\n<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
            '<meta name="theme-color" content="#f3f5f3">\n<meta name="color-scheme" content="light">\n'
            '<title>게임등급체크 — AI 추천 게임 등급 체크</title>\n'
            f'<style>\n{css}\n</style>\n</head>\n<body class="mini">\n{covers.sprite(covers.SCENES)}\n'
            f'<header class="top"><div class="wrap top-row"><span class="brand">{BRAND_SVG}<span>게임등급체크</span></span><span class="src">출처: GenRank.com</span></div></header>\n'
            f'<nav class="tabs" role="tablist" aria-label="게임등급체크 메뉴">{btns}</nav>\n<main class="wrap">\n{body}</main>\n'
            '<footer class="foot"><div class="wrap"><p><b>출처: GenRank.com</b> 측정 주 2026-12-20. 등급은 참고용입니다. 최종 확인은 앱 스토어 표시와 게임물관리위원회 조회에서 해 주세요. '
            'GenRank.com이 운영하는 공식 서비스가 아니라 공개 API로 만든 비공식 도구입니다.</p></div></footer>\n'
            f'{DIALOG}\n<script src="game-guard.js"></script>\n<script>\n{js}\n</script>\n</body>\n</html>\n')


def write_miniapp(ds, mini_dir=None):
    mini_dir = Path(mini_dir or (REPO / "miniapp-preview"))
    mini_dir.mkdir(parents=True, exist_ok=True)
    # 미니앱은 외부 요청을 하지 않으므로 직접 그린 그림만 쓴다.
    # 다른 목록도 같은 게임 객체를 가리키므로 원본에서 지운다. 그래서 빌드의 마지막 단계여야 한다.
    for g in ds["games"]:
        g.pop("img", None)
        g.pop("rs", None)
    payload = data_payload(ds)
    blob = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    (mini_dir / "game-guard.js").write_text("window.GUARD_DATA=" + blob + ";\n", encoding="utf-8")
    # 미니앱에는 게임별 쪽이 없으므로 카드를 GenRank 기록으로 잇는다
    html = re.sub(r'href="/g/([^"]+)\.html"', lambda m: f'href="{GENRANK_KO}/e/{m.group(1)}"', miniapp_index_html(ds))
    (mini_dir / "index.html").write_text(html, encoding="utf-8")
    return (mini_dir / "index.html").stat().st_size, (mini_dir / "game-guard.js").stat().st_size


# --------------------------------------------------------------------------
# 검증 (스냅샷 숫자가 바뀌면 빌드가 깨지도록)
# --------------------------------------------------------------------------

def verify(ds):
    st = ds["stat"]
    exact = [g for g in ds["games"] if g["gv"] == "exact"]
    checks = [
        ("게임 엔티티 497", len(ds["games"]) == 497, len(ds["games"])),
        ("질문 28", len(ds["questions"]) == 28, len(ds["questions"])),
        ("AI 답변 168", st["answers"] == 168, st["answers"]),
        ("나이를 되물은 답변 1", len(st["asked"]) == 1, st["asked"]),
        ("청소년이용불가를 권한 답 94, 등급 언급 0, 주의 3", (len(ds["adult"]), sum(a["rating"] for a in ds["adult"]), sum(bool(a["caution"]) for a in ds["adult"])) == (94, 0, 3), ""),
        ("국내 등급 정확·유사·없음", (st["exact"], st["similar"], st["none"]) == (245, 21, 231), (st["exact"], st["similar"], st["none"])),
        ("버전마다 다름 9", len(st["mixed"]) == 9, len(st["mixed"])),
        ("정확 일치는 모두 유효 등급", all(g["gr"] in GRAC_AGE for g in exact), ""),
        ("iOS 표시는 모두 아는 등급", all(not g["ar"] or g["ar"] in APPLE_AGE for g in ds["games"]), sorted(st["ios"])),
        ("홈에 이름을 적은 '등급 없음' 예시", all(next(g for g in ds["games"] if g["n"] == n)["gv"] == "none"
                                       for n in ("Roblox", "브롤스타즈", "클래시 로얄")), ""),
    ]
    checks += match_rules.guard_checks(ds["corrected"])

    bad = []
    for c in checks:
        name, ok = c[0], c[1]
        val = c[2] if len(c) > 2 else ""
        print(f"[verify] {'OK ' if ok else 'FAIL'}  {name}  {val}")
        if not ok:
            bad.append(name)
    if bad:
        raise SystemExit("데이터 검증 실패: " + ", ".join(bad))


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description="게임등급체크 정적 사이트 빌더")
    ap.add_argument("--spike", default=str(REPO / "data" / "spike"), help="스파이크 스냅샷 폴더")
    ap.add_argument("--out", default=str(REPO / "dist"), help="출력 폴더")
    ap.add_argument("--site-url", default=os.environ.get("SITE_URL", "https://game-grade-check.vercel.app"),
                    help="배포 주소 (canonical·og:url·sitemap에 사용. 환경변수 SITE_URL)")
    ap.add_argument("--skip-og", action="store_true", help="OG 이미지 생성 건너뛰기")
    ap.add_argument("--skip-miniapp", action="store_true", help="미니앱 프리뷰(miniapp-preview/) 생성 건너뛰기")
    args = ap.parse_args()

    spike = Path(args.spike).resolve()
    out = Path(args.out).resolve()
    site_url = args.site_url.rstrip("/")

    print(f"[build] spike = {spike}")
    print(f"[build] out   = {out}")
    print(f"[build] site  = {site_url}")

    data = load_spike(spike)
    data["_spike_dir"] = str(spike)
    ds = build_dataset(data)
    ds["site_url"] = site_url
    ds["_bulk"] = data["bulk"]
    covers.assign(ds["games"], ds["qgames"])
    attach_images(ds)
    search_names(ds)
    ds["words"], ds["adult"] = enrich.ai_words(ds, data["bulk"])
    verify(ds)

    # 출력 폴더 초기화
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    (out / "assets").mkdir()
    (out / "q").mkdir()
    (out / "data").mkdir()
    (out / "og").mkdir()

    # 정적 자산
    (out / "assets" / "styles.css").write_text((REPO / "src" / "styles.css").read_text(encoding="utf-8") + covers.palette_css(), encoding="utf-8")
    shutil.copyfile(REPO / "src" / "app.js", out / "assets" / "app.js")
    (out / "favicon.svg").write_text(FAVICON, encoding="utf-8")

    # 페이지
    pages = {}
    idx, t, d = page_index(ds, site_url, "")
    (out / "index.html").write_text(idx, encoding="utf-8")
    pages["index.html"] = (t, d, len(idx))

    mis, t, d = page_mismatch(ds, site_url)
    (out / "mismatch.html").write_text(mis, encoding="utf-8")
    pages["mismatch.html"] = (t, d, len(mis))

    meth, t, d = page_method(ds, site_url)
    (out / "method.html").write_text(meth, encoding="utf-8")
    pages["method.html"] = (t, d, len(meth))

    un, t, d = page_unsaid(ds, site_url)
    (out / "unsaid.html").write_text(un, encoding="utf-8")
    pages["unsaid.html"] = (t, d, len(un))
    (out / "g").mkdir()
    for g in ds["games"]:
        pg, t, d = page_game(ds, g, site_url)
        (out / "g" / f"{g['s']}.html").write_text(pg, encoding="utf-8")
        pages[game_path(g)] = (t, d, len(pg))
    shutil.copytree(REPO / "data" / "grac", out / "data" / "grac")

    qs, t, d = page_questions(ds, site_url)
    (out / "questions.html").write_text(qs, encoding="utf-8")
    pages["questions.html"] = (t, d, len(qs))

    for q in ds["questions"]:
        pg, t, d = page_question(ds, q, site_url)
        (out / "q" / f"{q['slug']}.html").write_text(pg, encoding="utf-8")
        pages[f"q/{q['slug']}.html"] = (t, d, len(pg))

    # 데이터(JS)
    js_bytes = write_js_data(ds, out)
    print(f"[build] data/game-guard.js = {js_bytes/1024:.1f} KB")

    # sitemap / robots
    paths = [("index.html", "1.0"), ("unsaid.html", "0.9"), ("mismatch.html", "0.9"), ("questions.html", "0.8"), ("method.html", "0.7")]
    paths += [(f"q/{q['slug']}.html", "0.8") for q in ds["questions"]]
    paths += [("g/" + urllib.parse.quote(g["s"]) + ".html", "0.6") for g in ds["games"]]
    write_sitemap(out, site_url, paths)
    write_robots(out, site_url)

    # OG 이미지
    if args.skip_og:
        print("[build] OG skipped (--skip-og)")
    else:
        try:
            ok = write_og_all(ds, out)
            print(f"[build] OG images: {'ok' if ok else 'Pillow 또는 한글 폰트 없음 — 건너뜀'}")
        except Exception as e:  # noqa: BLE001
            print(f"[build] OG 이미지 생성 실패(계속 진행): {e!r}")

    # 미니앱 프리뷰 (Pickle 앱용 — index.html + game-guard.js 2파일)
    if not args.skip_miniapp:
        mi_bytes, mj_bytes = write_miniapp(ds)
        print(f"[build] miniapp-preview: index.html {mi_bytes/1024:.1f} KB · game-guard.js {mj_bytes/1024:.1f} KB")

    # 보고
    print(f"[build] pages: {len(pages)}  (q/* {len(ds['questions'])})")
    for p, (t, d, n) in pages.items():
        if p in ("index.html", "mismatch.html", "method.html", "questions.html"):
            print(f"  - {p:16s} {n/1024:6.1f} KB | {t[:60]}")
    total = sum(n for _, _, n in pages.values())
    print(f"[build] total html {total/1024:.1f} KB")
    print("[build] done")


if __name__ == "__main__":
    main()
