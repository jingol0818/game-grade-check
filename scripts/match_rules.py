# -*- coding: utf-8 -*-
"""GRAC 매칭 교정 규칙.

이름만 같으면 연결하던 1차 매칭(grac_match_v4.json)에서 다른 게임의 레코드를 걸러 낸다.

자동 규칙
  1. 아케이드(오락실) 레코드 제외 — AI에게 물은 질문은 모바일·PC·콘솔·VR 게임이다.
  2. 2010년 이전 모바일(피처폰) 레코드 제외 — 지금의 스마트폰·콘솔 게임이 아니다.
  3. 등급취소 레코드 제외 — 유효한 등급이 아니다.
수동 교정
  4. data/match_corrections.json — 업체·출시 시기·줄거리를 보고 다른 게임으로 확인한 것.
등급 선택
  5. 남은 레코드의 등급이 갈리면 가장 높은 등급을 쓰고 '버전마다 다름'으로 표시한다.
"""
import json
from pathlib import Path

RATE_ORDER = {"전체이용가": 0, "12세이용가": 12, "15세이용가": 15, "청소년이용불가": 19}
FEATURE_PHONE_BEFORE = "2010"


def auto_drop_reason(rec):
    plat = rec.get("platform") or ""
    if "아케이드" in plat:
        return "아케이드(오락실) 게임"
    if "모바일" in plat and (rec.get("rateddate") or "") < FEATURE_PHONE_BEFORE:
        return "2010년 이전 피처폰 게임"
    if rec.get("givenrate") == "등급취소" or str(rec.get("cancelstatus", "")).lower() == "true":
        return "등급이 취소된 레코드"
    if rec.get("givenrate") not in RATE_ORDER:
        return "유효한 등급 없음"
    return ""


def load_corrections(path):
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    return d["drop"], d["use"]


def correct(matches, corrections_path):
    """이름 -> {verdict, rec, recs, mixed, removed[]}"""
    drop, use = load_corrections(corrections_path)
    by_name = {m["name"]: m for m in matches}
    for n in list(drop) + list(use):
        if n not in by_name:
            raise SystemExit(f"교정표의 게임 이름이 데이터에 없습니다: {n}")

    out = {}
    for m in matches:
        name, verdict, source = m["name"], m["verdict"], m["records"] or []
        notes = []
        if name in use:
            u = use[name]
            pool = by_name[u["from"]]["records"]
            source = [r for r in pool if u["records"] == ["*"] or r["rateno"] in u["records"]]
            if not source:
                raise SystemExit(f"교정표의 레코드를 찾지 못했습니다: {name}")
            verdict = "exact"
            notes.append(u["why"])
        kept, removed = [], []
        d = drop.get(name)
        for r in source:
            why = auto_drop_reason(r)
            if not why and d and (d["records"] == ["*"] or r["rateno"] in d["records"]):
                why = d["why"]
            if why:
                removed.append({"rateno": r["rateno"], "title": r["gametitle"], "why": why})
            else:
                kept.append(r)
        if verdict == "none" or not kept:
            out[name] = {"verdict": "none", "rec": None, "recs": [], "mixed": False, "removed": removed, "notes": notes}
            continue
        if verdict == "exact":
            top = max(RATE_ORDER[r["givenrate"]] for r in kept)
            cand = [r for r in kept if RATE_ORDER[r["givenrate"]] == top]
            rec = max(cand, key=lambda r: r["rateddate"])
            mixed = len({r["givenrate"] for r in kept}) > 1
        else:
            rec, mixed = kept[0], False
        out[name] = {"verdict": verdict, "rec": rec, "recs": kept, "mixed": mixed, "removed": removed, "notes": notes}
    return out


# 다시 들어오면 안 되는 것 — 빌드가 여기서 멈춘다.
GUARDS = {
    "퍼즐앤드래곤": lambda x: x["verdict"] == "none",
    "투 더 문": lambda x: x["verdict"] == "none",
    "스위치": lambda x: x["verdict"] == "none",
    "2048": lambda x: x["verdict"] == "none",
    "바이오하자드": lambda x: x["verdict"] == "exact" and x["rec"]["givenrate"] == "청소년이용불가",
    "Diablo II": lambda x: x["mixed"] and x["rec"]["givenrate"] == "청소년이용불가",
    "카발온라인": lambda x: x["mixed"] and x["rec"]["givenrate"] == "청소년이용불가",
    "오버워치": lambda x: x["mixed"] and x["rec"]["givenrate"] == "15세이용가",
    "배틀그라운드 모바일": lambda x: x["verdict"] == "exact" and "모바일" in x["rec"]["platform"],
}


def guard_checks(corrected):
    checks = []
    for name, fn in GUARDS.items():
        checks.append((f"오매칭 재발 방지: {name}", bool(fn(corrected[name])), corrected[name]["verdict"]))
    bad = [n for n, x in corrected.items() for r in x["recs"] if auto_drop_reason(r)]
    checks.append(("아케이드·피처폰·취소 레코드 0", not bad, bad[:3]))
    low = [n for n, x in corrected.items() if x["verdict"] == "exact"
           and RATE_ORDER[x["rec"]["givenrate"]] < max(RATE_ORDER[r["givenrate"]] for r in x["recs"])]
    checks.append(("등급이 갈리면 가장 높은 등급 사용", not low, low[:3]))
    return checks
