# -*- coding: utf-8 -*-
"""AI 답변 원문에서 게임마다 '뭐라고 권했는지'를 뽑고, 국내 등급 전체 기록을 검색 파일로 만든다."""
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

AI_NAME = [("naver-ai-mode", "네이버 AI탭"), ("naver-ai-overview", "네이버 AI 브리핑"), ("google-ai", "구글 AI 개요"),
           ("claude", "Claude"), ("gpt", "ChatGPT"), ("gemini", "Gemini"), ("bing", "Copilot")]
# 청소년이용불가 게임을 권한 답 가운데 내용을 따로 주의시킨 답. 후보 단어 113건을 문장으로 읽고 고른 것이다.
CAUTION = re.compile(r"폭력적이거나 성인 취향의 표현이 포함|폭력적이고 성인용 소재가 많습니다|공포 요소가 있으니, 무서운 분위기가 부담스럽다면")


def ai_name(model_id):
    m = model_id.split("/")[-1]
    return next((n for k, n in AI_NAME if m.startswith(k)), m)


def norm(s):
    return re.sub(r"[^0-9a-z가-힣]", "", str(s).lower())


def clean(s):
    s = re.sub(r"\(\[[^\]]*\]\([^)]*\)\)?|\[\[[^\]]*\]\]\([^)]*\)", "", s)   # 출처 링크
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)
    s = re.sub(r"(?:\s*\[\d+(?:,\s*\d+)*\])+", "", s)                       # [1, 2]
    s = re.sub(r"^\s*(?:[-*•▪]|#{1,6}|\d+[.)])\s+", "", s)
    s = re.sub(r"\[강조 표시[^\]]*\]", "", s)
    s = re.sub(r"\*\*|__|`|^\s*\*\s*", "", s)
    return re.sub(r"\s+", " ", s).strip(" |·")


def cut(s, n=150):
    """문장 단위로 줄인다."""
    if len(s) <= n:
        return s
    ends = [m.end() for m in re.finditer(r"[.!?](?=\s|$)|다\.|요\.", s[:n])]
    return s[:ends[-1]].strip() if ends and ends[-1] > 45 else s[:n].rsplit(" ", 1)[0].rstrip(",") + "…"


HEAD = re.compile(r"^\s*(?:#{1,6}\s|\d+[.)]\s|[-*•]\s+\*\*|\*\*)")
SKIP = re.compile(r"^(?:플랫폼|장르|기종|출시|개발|가격|인원|플레이 ?타임)\s*[:：]")
LABEL = re.compile(r"^(?:특징|추천 ?이유|무과금 추천 이유|혁신 포인트|매력|한 줄 평|이런 분께|소개|이유|설명|포인트)\s*[:：]\s*")


def level(ln):
    """(들여쓰기, 목록 종류). 목록이 아니면 종류는 빈 문자열."""
    m = re.match(r"^(\s*)([-*•▪](?=\s)|\d+[.)](?=\s))?", ln)
    return len(m.group(1).expandtabs(4)), ("" if not m.group(2) else "n" if m.group(2)[0].isdigit() else "b")


def leaves(ln, nx):
    """nx가 ln의 설명이 아니라 다음 항목이나 다음 문단인지."""
    (a, ka), (b, kb) = level(ln), level(nx)
    if ka and kb == ka and b <= a:
        return True                                                         # 같은 단계의 다음 항목
    return bool(re.match(r"^\s*(?:#{1,6}\s.*|\*\*[^*]+\*\*:?\s*|-{3,}\s*)$", nx))  # 소제목, 구분선


def quote(text, names, others):
    """답변에서 이 게임을 설명한 문장. 못 찾으면 빈 문자열."""
    lines = [ln for ln in text.split("\n") if ln.strip() and not re.match(r"^\s*(?:[-|: ]+|https?://.*)$", ln)]
    best = ""
    for i, ln in enumerate(lines):
        n = norm(ln)
        hit = next((x for x in names if x in n), None)
        if not hit or re.match(r"^\s*\[\d+\]", ln):
            continue
        if "|" in ln and ln.count("|") >= 3:                                # 표: 이름 칸 다음 칸들
            cells = [clean(c) for c in ln.strip().strip("|").split("|")]
            k = next((k for k, c in enumerate(cells) if hit in norm(c)), 0)
            body = ". ".join(c.rstrip(".") for c in cells[k + 1:] if c)
        else:
            c = clean(ln)
            m = re.match(r"^(.{1,70}?)\s*(?::|—|–| - )\s*(.+)$", c)
            body = m.group(2) if m and hit in norm(m.group(1)) else c
            if len(norm(body)) < len(hit) + 14:                             # 제목 줄이면 아래 설명을 읽는다
                got = []
                for nx in lines[i + 1:i + 6]:
                    cn = clean(nx)
                    if leaves(ln, nx) and not SKIP.match(clean(ln)):   # 플랫폼 줄에 이름이 있으면 옆 줄이 설명이다
                        break
                    if any(o in norm(nx)[:40] for o in others) and HEAD.match(nx):
                        break
                    if SKIP.match(cn) or len(cn) < 12:
                        continue
                    if re.match(r"^\s*#{1,6}\s", nx):
                        break
                    got.append(LABEL.sub("", cn))
                    if len(" ".join(got)) > 60:
                        break
                body = " ".join(got)
        body = LABEL.sub("", body).strip()
        if len(body) >= 18 and (not best or (len(best) < 40 <= len(body))):
            best = body
    return cut(best)


def base_names(g):
    out = set()
    for n in [g["n"], *g.get("al", [])]:
        out |= {norm(n), norm(re.sub(r"\([^)]*\)", "", n))}
    return sorted((x for x in out if len(x) > 1), key=len, reverse=True)


def ai_words(ds, bulk):
    """게임 번호 → [질문, AI, 답 안의 순서, 한 말]. 그리고 청소년이용불가 게임을 권한 답 목록."""
    by_slug = {g["s"]: g for g in ds["games"]}
    names = {g["i"]: base_names(g) for g in ds["games"]}
    words, adult = {g["i"]: [] for g in ds["games"]}, []
    for r in bulk["results"]:
        slug = r["question"]["slug"]
        if slug not in ds["q_by_slug"]:
            continue
        for a in r["responses"]:
            text = a.get("response_text") or ""
            gs = [(by_slug[e["slug"]], e) for e in a["entities"] if e["slug"] in by_slug]
            for g, e in gs:
                me = sorted({*names[g["i"]], norm(e["name"])}, key=len, reverse=True)
                others = [x for h, _ in gs if h is not g for x in names[h["i"]][:3]]
                words[g["i"]].append({"q": slug, "ai": ai_name(a["model_id"]), "rank": e.get("rank"), "role": e.get("role"),
                                      "t": (t := quote(text, me, others)),
                                      "o": sum(any(x in norm(t) for x in names[h["i"]] if len(x) > 2) for h, _ in gs if h is not g)})
            hard = [g["i"] for g, e in gs if e.get("role") == "answer" and g["gv"] == "exact" and g["gr"] == "청소년이용불가"]
            if hard:
                m = CAUTION.search(text)
                adult.append({"q": slug, "ai": ai_name(a["model_id"]), "games": hard, "rating": bool(re.search(r"이용가|이용 ?불가|청불|심의 ?등급|이용 ?등급|연령 ?등급", text)),
                              "caution": cut(clean(text[text.rfind("\n", 0, m.start()) + 1:text.find("\n", m.end()) if "\n" in text[m.end():] else None]), 170) if m else ""})
    return words, adult


RATE = {"전체이용가": 0, "12세이용가": 1, "15세이용가": 2, "청소년이용불가": 3}
PLAT = {"PC/온라인 게임": 0, "온라인 게임": 0, "모바일 게임": 1, "비디오 게임": 2}
SHARD = 400


def grac_records(folder):
    """검색에 쓸 기록: 취소되지 않았고, 오락실용이 아닌 것."""
    out, total = {}, 0
    for p in sorted(Path(folder).glob("*.xml")):
        for i in ET.parse(p).getroot().findall("item"):
            total += 1
            x = {c.tag: re.sub(r"\s+", " ", c.text or "").strip() for c in i}
            if x["cancelstatus"] == "True" or x["givenrate"] not in RATE or x["platform"] not in PLAT:
                continue
            key = (norm(x["gametitle"]), x["givenrate"], x["platform"], norm(x["entname"]))
            if key not in out or x["rateddate"] > out[key]["rateddate"]:
                out[key] = x
    return sorted(out.values(), key=lambda x: x["rateddate"], reverse=True), total


def write_grac(folder, out_dir):
    """이름 목록 하나(찾을 때 한 번)와 설명 묶음(기록을 눌렀을 때 하나)으로 나눠 쓴다."""
    recs, total = grac_records(folder)
    ents, genres, descs = {}, {}, {}

    def idx(d, k):
        return d.setdefault(k, len(d))
    rows = [[x["gametitle"], RATE[x["givenrate"]], PLAT[x["platform"]], int(x["rateddate"][:4] or 0), idx(ents, x["entname"]),
             idx(genres, x["genre"]), idx(descs, x["descriptors"].replace(",", " · "))] for x in recs]
    d = Path(out_dir)
    d.mkdir(parents=True, exist_ok=True)

    def dump(name, o):
        (d / name).write_text(json.dumps(o, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    dump("index.json", {"total": total, "shard": SHARD, "ent": list(ents), "genre": list(genres), "desc": list(descs), "rows": rows})
    for k in range(0, len(recs), SHARD):
        dump(f"{k // SHARD}.json", [[x["summary"][:220], x["rateno"], x["rateddate"]] for x in recs[k:k + SHARD]])
    return len(recs), total
