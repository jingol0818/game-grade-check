# 게임등급체크

아이가 AI에게 추천받은 게임을 말하면, 부모가 **지금 해도 되는지, 아직 안 된다면 언제부터 할 수 있는지** 확인하는 웹사이트입니다.

**https://game-grade-check.vercel.app** · 출처: GenRank.com · 측정 주 2026-12-20 · 방법론 v7.2

## 이 데이터로 알게 된 것

게임을 추천한 AI 답변 168개 중 **97개가 청소년이용불가 게임을 권했습니다. 그중 국내 이용등급을 알린 답변은 0개, 폭력이나 공포에 주의하라고 알린 답변은 3개**였습니다.
답변 97개의 목록과 세는 방법은 [unsaid.html](https://game-grade-check.vercel.app/unsaid.html)에 모두 공개했습니다.

GenRank 답변 원문과 게임물관리위원회(GRAC) 등급 기록을 게임마다 이어야 나오는 숫자입니다. 순위만으로는 알 수 없습니다.

## 쓰는 순서

1. 아이 생일을 넣습니다. 생일은 그 기기에만 저장하고 어디로도 보내지 않습니다.
2. AI가 추천한 게임이 **해도 되는 게임 · 아직 안 되는 게임 · 확인해야 하는 게임**으로 나뉘고, 안 되는 게임에는 가능한 날짜가 붙습니다.
3. 게임을 누르면 AI가 권한 말과 빠뜨린 등급, 대신 할 만한 게임이 나옵니다.
4. 이어서 할 일을 고릅니다: 기다리는 목록에 넣기, 달력에 넣기, 아이에게 보낼 답장 복사, AI에게 다시 물어볼 말 복사.
5. AI가 추천하지 않은 게임은 이름으로 찾습니다. 국내 등급 기록 32,220건에서 찾습니다.

## 화면과 코드

| 화면 | 하는 일 | 코드 |
|---|---|---|
| `index.html` | 생일·질문·게임 이름으로 찾기, 기다리는 게임, 내용 표시 빼고 보기 | `page_index`, `src/app.js` |
| `unsaid.html` | AI가 권한 말과 빠뜨린 등급, 답변 97개 목록 | `page_unsaid`, `scripts/enrich.py` |
| `g/<slug>.html` 497쪽 | 게임마다 몇 살부터인지, AI가 한 말, 등급 기록, GenRank 링크 | `page_game` |
| `q/<slug>.html` 28쪽 | 질문마다 결과와 등급 기록 | `page_question` |
| `mismatch.html` | 버전마다 국내 등급이 다른 게임 18개 | `page_mismatch` |
| `questions.html`, `method.html` | 질문 목록, 자료 출처와 한계 | `page_questions`, `page_method` |

모든 쪽은 첫 HTML에 내용이 들어 있고 제목, 설명, 공유 이미지가 따로 있습니다. 고른 상태는 `?q=<slug>&age=12&find=원신&ex=폭력성` 주소로 공유됩니다. 생일은 주소에 넣지 않습니다.

이름을 찾을 때 자료가 늦게 오거나, 받지 못하거나, 결과가 없으면 각각 다른 안내와 다음 행동이 나옵니다. 휴대폰 확인 기록은 [docs/phone.md](docs/phone.md)에 있습니다.

## 판정 규칙

| 결과 | 조건 |
|---|---|
| 해도 돼요 | 등급이 고른 나이에 맞음 |
| 아직 안 돼요 | 등급이 고른 나이보다 높음 |
| 확인하세요 | 국내 등급을 못 찾음 · 비슷한 제목만 있음 |

- 날짜는 12세이용가 만 12세, 15세이용가 만 15세, 청소년이용불가 만 18세 생일로 계산합니다. 만 18세라도 고등학생이면 졸업한 뒤부터 할 수 있습니다.
- 버전마다 등급이 다르면 가장 높은 등급으로 판정하고 그 사실을 표시합니다.
- "등급을 못 찾음"은 위험하다는 뜻이 아니라 공개 목록에서 확인하지 못했다는 뜻입니다.

## 이름만 같은 다른 게임 거르기

GRAC와 GenRank에는 공통 게임 번호가 없어 이름으로 연결합니다. 그러면 모바일 게임이 같은 이름의 오락실 게임과 연결될 수 있습니다.
`scripts/match_rules.py`가 아케이드, 2010년 이전 휴대전화, 등급이 취소된 기록을 제외하고, 직접 확인한 예외는 이유와 함께 `data/match_corrections.json`에 적습니다.
알려진 오류가 다시 들어오면 **빌드가 멈춥니다.**

## 자료

| 자료 | 내용 | 받은 방법 |
|---|---|---|
| GenRank.com | 게임 497개, 질문 28개, 여섯 AI의 답변 | API v2 |
| 게임물관리위원회 | 제목 일치 282개, 비슷한 제목 7개, 못 찾음 208개. 전체 기록 43,119건 중 43,117건 | 공개 Open API |
| RAWG | 게임 이미지 360개의 주소 | 공개 API. 이미지 파일은 저장하지 않고 RAWG 주소에서 불러옴 |
| 한국 Google Play | 게임물관리위원회 목록에 없는 모바일 게임 77개의 표시 등급. 게임마다 주소와 날짜 표시 | `scripts/fetch_play_ratings.py`로 게임 화면을 한 번씩 읽음. robots.txt가 허용하는 화면만 읽고 검색 화면은 쓰지 않음 |

쓴 GenRank API v2 경로(모두 GET, 4회):

- `/api/v2/categories?language=ko&q=게임`
- `/api/v2/categories/content-gaming/questions?language=ko&limit=200`
- `/api/v2/questions/results?language=ko&slugs=<질문 38개>`
- `/api/v2/categories/products-baby-boardgames/questions?language=ko&limit=200` (질문 확인용, 판정에는 쓰지 않음)

응답을 `data/spike/`에 저장해 두고 빌드할 때 계산합니다. 키는 환경변수 `GENRANK_API_KEY`로만 읽고 저장소·화면·로그·빌드 산출물 어디에도 남기지 않습니다.

## 실행

Python 3.8 이상만 있으면 됩니다. 공유 이미지를 만들 때만 Pillow가 필요하고, 없으면 그 단계만 건너뜁니다.

```bash
python3 scripts/build_site.py
python3 scripts/qa_audit.py
python3 -m http.server -d dist 8000
```

다른 주소에 배포할 때는 `SITE_URL=https://내-주소`를 앞에 붙입니다. 배포는 `dist/` 폴더를 그대로 올리면 되고, Vercel 설정은 `vercel.json`에 있습니다.

새 측정 주로 갱신:

```bash
GENRANK_API_KEY=... python3 scripts/fetch_genrank.py
python3 scripts/fetch_grac_all.py --fresh
python3 scripts/fetch_play_ratings.py
python3 scripts/build_site.py
```

게임 이미지를 다시 찾을 때는 [RAWG](https://rawg.io/apidocs) 키가 필요합니다. 키는 환경변수로만 읽습니다.

```bash
RAWG_API_KEY=... python3 scripts/fetch_rawg.py
```

한국어 이름은 `data/rawg_titles.txt`의 영문 제목으로 찾고, 제목이 같은 게임만 씁니다. 쓰지 않은 후보는 실행할 때 `data/rawg_review.txt`에 적히며 저장소에는 올리지 않습니다.

이름 검색은 줄임말과 한국어 이름도 알아듣습니다(롤, 배그, 원신). 목록은 `data/search_aliases.txt`이고, 판정에는 쓰지 않습니다.

새 게임이 들어오면 `scripts/upstream/`의 스크립트로 GRAC 연결도 다시 만들어야 합니다. 순서는 `method.html`의 "새 측정 결과로 갱신하는 방법"에 있습니다.

## 폴더

```
data/spike/                  저장해 둔 응답
data/match_corrections.json  등급 연결 교정표
data/match_additions.json    전체 기록에서 새로 확인한 연결
data/grac/                   국내 등급 기록 검색 파일
scripts/fetch_grac_all.py    국내 등급 기록 받기
data/play_apps.json          Google Play에서 대조한 앱 번호
data/checked_ratings.json    스토어 표시 등급, 출처, 날짜
scripts/fetch_play_ratings.py  Google Play 표시 등급 받기
scripts/check_ratings.py     남은 게임의 등급을 사람이 확인해 적는 화면
scripts/enrich.py            AI가 한 말 뽑기, 검색 파일 만들기
scripts/build_site.py        페이지·공유 이미지·미니앱 생성
scripts/match_rules.py       다른 게임을 거르는 규칙과 재발 방지 검사
data/rawg_match.json         게임 이미지 주소
scripts/fetch_rawg.py        게임 이미지 찾기
scripts/covers.py            이미지가 없는 게임의 그림
scripts/qa_audit.py          배포 전 검사
src/                         화면 스타일, 동작
dist/                        배포할 파일
miniapp-preview/             한 파일로 묶은 미니앱
```

## 한계

- 인앱 결제와 광고가 있는지는 넣지 않았습니다. Google Play에서는 표시 등급만 옮겼습니다.
- 로블록스, 브롤스타즈처럼 구글·애플이 직접 등급을 매긴 게임은 GRAC 기록에 없습니다. 모바일 게임은 Google Play에 적힌 등급을 쓰고, 그래도 없으면 설치 화면에서 확인하라고 안내합니다.
- App Store와 Steam은 약관이 자동 수집을 금지해 쓰지 않았습니다.
- 공통 게임 번호가 없어 이름이 같은 다른 게임이 남아 있을 수 있습니다.
- 측정 주는 자동으로 바뀌지 않습니다. 새 게임의 등급 연결을 사람이 확인해야 해서 위 명령으로 직접 갱신합니다. 두 주가 지나면 화면에 지난 측정이라고 알립니다.
- 게임 이미지는 497개 중 360개에 있습니다. 나머지는 직접 그린 그림이고, 한국 모바일 게임이 많습니다.
- 등급은 참고용입니다. 설치 전에 스토어와 GRAC에서 한 번 더 확인하세요.

## AI 도구와 AI가 한 범위 (제출 전에 사실과 맞는지 확인)

- **사람(참가자)**: 문제와 서비스 이름 결정, 디자인 방향 선택과 시안 반려, 결과 확인과 수정 지시
- **Pickle**: 처음 버전의 자료 수집 스크립트, 웹앱 코드, 문구 초안
- **Claude Code**: 등급 연결 오류 검증과 교정, 재발 방지 검사, 화면 재설계와 코드, AI 답변 문장 추출과 집계, 국내 등급 전체 검색, 카드 그림, 문구, 문서

글꼴은 Pretendard v1.3.9(SIL OFL 1.1)를 jsDelivr에서 불러옵니다. 게임 이미지는 [RAWG](https://rawg.io/)에서 불러오며 각 게임사의 것입니다. 이미지가 없는 게임의 그림, 공유 이미지, 미니앱의 그림은 이 프로젝트에서 새로 그렸습니다.
