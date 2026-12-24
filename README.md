# 게임등급체크

AI가 추천한 게임을 우리 아이가 해도 되는지, 아이 나이로 다시 확인하는 웹사이트입니다.

**출처: GenRank.com** · 측정 주 2026-12-20 · 방법론 v7.2 · 조회 2026-12-24

여섯 AI가 게임 질문 28개에 추천한 게임 497개를 게임물관리위원회(GRAC) 등급과 한국 App Store 표시 등급에 대조합니다.
아이 나이를 고르면 **해도 되는 게임 · 아직 안 되는 게임 · 확인해야 하는 게임**으로 나뉩니다.

## 왜 만들었나

부모가 AI에게 "재밌는 게임 추천해 줘"라고 물으면 게임 이름은 나오지만 몇 살부터 할 수 있는지는 잘 나오지 않습니다.
게임을 추천한 답변 168개 중 아이 나이를 되물은 답변은 1개였습니다.

## 화면

| 화면 | 하는 일 |
|---|---|
| `index.html` | 아이 나이와 질문을 고르거나 게임 이름을 검색 |
| 게임 카드 | 누르면 등급, 내용 표시, 판정 이유, 대신 할 만한 게임, GenRank 원문 링크 |
| `q/<slug>.html` 28쪽 | 질문마다 따로 열리는 주소와 등급 기록 |
| `mismatch.html` | PC판·모바일판·개정판의 국내 등급이 서로 다른 게임 9개 |
| `questions.html` | 질문 28개 목록 |
| `method.html` | 자료 출처, 판정 규칙, 한계 |

첫 HTML에 결과가 들어 있어 JavaScript 없이도 읽을 수 있습니다. 고른 상태와 검색어는 `?q=<slug>&age=12&find=원신` 주소로 공유됩니다. 마지막에 고른 나이는 그 기기의 브라우저에만 저장합니다.

휴대폰에서는 검색창이 두 줄로 바뀌고, 나이와 질문을 고르는 창이 화면 아래에서 올라오며, 카드는 옆으로 밀어 봅니다. 확인 기록은 [docs/phone.md](docs/phone.md)에 있습니다.

## 판정 규칙

| 결과 | 조건 |
|---|---|
| 해도 돼요 | 국내 등급이 고른 나이 안이고, App Store 등급이 있으면 그것도 안에 있음 |
| 아직 안 돼요 | 국내 등급이 고른 나이보다 높음. 국내 등급이 없으면 App Store 등급이 더 높음 |
| 확인하세요 | 국내 등급을 못 찾음 · 비슷한 제목만 있음 · 국내 등급은 되는데 App Store 등급이 더 높음 |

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
| 게임물관리위원회 | 제목 일치 225개, 비슷한 제목 25개, 못 찾음 247개 | 공개 Open API |
| RAWG | 게임 이미지 360개의 주소 | 공개 API. 이미지 파일은 저장하지 않고 RAWG 주소에서 불러옴 |
| 한국 App Store | 모바일 상위 60개 중 57개의 표시 등급 | 앱 페이지. 앱을 찾을 때 iTunes Search API 사용 |

쓴 GenRank API v2 경로(모두 GET, 4회):

- `/api/v2/categories?language=ko&q=게임`
- `/api/v2/categories/content-gaming/questions?language=ko&limit=200`
- `/api/v2/questions/results?language=ko&slugs=<질문 38개>`
- `/api/v2/categories/products-baby-boardgames/questions?language=ko&limit=200` (질문 확인용, 판정에는 쓰지 않음)

응답을 `data/spike/`에 저장해 두고 빌드할 때 계산합니다. 키는 환경변수 `GENRANK_API_KEY`로만 읽고 저장소·화면·로그·빌드 산출물 어디에도 남기지 않습니다.

## 실행

Python 3만 있으면 됩니다. 공유 이미지를 만들 때만 Pillow와 fontTools가 필요하고, 없으면 그 단계만 건너뜁니다.

```bash
python3 scripts/build_site.py
python3 scripts/qa_audit.py
python3 -m http.server -d dist 8000
```

다른 주소에 배포할 때는 `SITE_URL=https://내-주소`를 앞에 붙입니다. 배포는 `dist/` 폴더를 그대로 올리면 되고, Vercel 설정은 `vercel.json`에 있습니다.

새 측정 주로 갱신:

```bash
GENRANK_API_KEY=... python3 scripts/fetch_genrank.py
python3 scripts/fetch_appstore_display.py
python3 scripts/build_site.py
```

게임 이미지를 다시 찾을 때는 [RAWG](https://rawg.io/apidocs) 키가 필요합니다. 키는 환경변수로만 읽습니다.

```bash
RAWG_API_KEY=... python3 scripts/fetch_rawg.py
```

한국어 이름은 `data/rawg_titles.txt`의 영문 제목으로 찾고, 제목이 같은 게임만 씁니다. 쓰지 않은 후보는 실행할 때 `data/rawg_review.txt`에 적히며 저장소에는 올리지 않습니다.

이름 검색은 줄임말과 한국어 이름도 알아듣습니다(롤, 배그, 원신). 목록은 `data/search_aliases.txt`이고, 판정에는 쓰지 않습니다.

새 게임이 들어오면 `scripts/upstream/`의 스크립트로 GRAC 연결도 다시 만들어야 합니다. 순서는 `method.html`의 "새 측정 주에 갱신하는 방법"에 있습니다.

## 폴더

```
data/spike/                  저장해 둔 응답
data/match_corrections.json  등급 연결 교정표
scripts/build_site.py        페이지·공유 이미지·미니앱 생성
scripts/match_rules.py       다른 게임을 거르는 규칙과 재발 방지 검사
data/rawg_match.json         게임 이미지 주소
scripts/fetch_rawg.py        게임 이미지 찾기
scripts/covers.py            이미지가 없는 게임의 그림
scripts/qa_audit.py          배포 전 검사
src/                         화면 스타일, 동작, 글꼴
dist/                        배포할 파일
miniapp-preview/             한 파일로 묶은 미니앱
```

## 한계

- Google Play 등급, 인앱결제, 광고 여부는 넣지 않았습니다.
- GRAC 전체 목록은 90.6%를 받았고, 못 찾은 게임은 제목으로 다시 검색했습니다. 그래도 놓친 게임이나 이름이 같은 다른 게임이 남아 있을 수 있습니다.
- 게임 이미지는 497개 중 360개에 있습니다. 나머지는 직접 그린 그림이고, 한국 모바일 게임이 많습니다.
- 등급은 참고용입니다. 설치 전에 스토어와 GRAC에서 한 번 더 확인하세요.

## AI 도구와 AI가 한 범위 (제출 전에 사실과 맞는지 확인)

- **사람(참가자)**: 문제와 서비스 이름 결정, 디자인 방향 선택과 시안 반려, 결과 확인과 수정 지시
- **Pickle**: 처음 버전의 자료 수집 스크립트, 웹앱 코드, 문구 초안
- **Claude Code**: 등급 연결 오류 검증과 교정, 재발 방지 검사, 화면 재설계와 코드, 카드 그림, 문구, 문서

글꼴은 Pretendard v1.3.9(SIL OFL 1.1)입니다. 게임 이미지는 [RAWG](https://rawg.io/)에서 불러오며 각 게임사의 것입니다. 이미지가 없는 게임의 그림, 공유 이미지, 미니앱의 그림은 이 프로젝트에서 새로 그렸습니다.
