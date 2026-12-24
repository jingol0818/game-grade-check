# -*- coding: utf-8 -*-
"""게임 카드 그림. 게임 표지(저작권)를 쓰지 않고 장면을 직접 그린 SVG 한 벌을 사이트와 공유 이미지가 함께 쓴다.

- SCENES: 200×188 장면. @0~@4 자리에 팔레트 색이 들어간다.
- assign(): 게임 이름으로 어울리는 장면을 고르고, 같은 질문 안에서 그림이 겹치지 않게 색을 나눈다.
- sprite(): HTML에 한 번 넣는 <defs>.  svg(): 카드에서 쓰는 <use>.  raster(): 공유 이미지용 Pillow 그림.
"""
import math
import re
import xml.etree.ElementTree as ET

W, H = 200, 188
PALETTES = [
    ["#ffd9a8", "#ff7d4f", "#c9695b", "#7d3f56", "#3b2342"],
    ["#bfe3ea", "#fff3c9", "#7fb7a8", "#3f8571", "#1d4f48"],
    ["#22344f", "#f5d57a", "#3b5878", "#1a2740", "#0d1524"],
    ["#f7c9c0", "#fff0dc", "#e58c82", "#b0505c", "#5d2742"],
    ["#d8e7b4", "#ffb84d", "#94b862", "#567f3c", "#2c4a2a"],
    ["#f4e2b8", "#e8563f", "#d3a45a", "#8f6232", "#4b3220"],
    ["#0f4a52", "#ffcf6b", "#1f7277", "#0b3740", "#06232b"],
    ["#cfd9e6", "#ffffff", "#93a9c4", "#5a7396", "#2b3e5b"],
]


def _p(d, c, extra=""):
    return f'<path d="{d}" fill="{c}"{extra}/>'


def _s(d, c, w, extra=""):
    return f'<path d="{d}" fill="none" stroke="{c}" stroke-width="{w}"{extra}/>'


def _c(x, y, r, c):
    return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{c}"/>'


SCENES = {
    "farm": _c(150, 58, 24, "@1") + _p("M0 105Q55 72 110 100T200 90V188H0z", "@2") + _p("M0 124Q90 98 200 122V188H0z", "@3")
            + _p("M10 188 62 122h10L44 188zM74 188 92 118h10l-4 70zM128 188 122 118h10l24 70zM182 188 150 120h10l40 58v10z", "@4")
            + _p("M34 74 58 56 82 74v36H34z", "@1") + _s("M28 78 58 52 88 78", "@4", 7) + _p("M50 86h16v24H50z", "@4"),
    "space": _c(28, 36, 2.5, "@1") + _c(70, 20, 2, "@1") + _c(172, 34, 3, "@1") + _c(182, 104, 2, "@1") + _c(22, 112, 2, "@1")
             + _c(104, 84, 42, "@2") + _p("M66 66a42 42 0 0 0 76 36 60 60 0 0 1 -76 -36z", "@3")
             + _s("M52 104C20 126 60 124 112 96s74 -54 44 -48", "@1", 7) + _p("M0 166Q70 138 200 160v28H0z", "@4"),
    "city": _c(146, 48, 20, "@1") + _p("M0 92h24V66h26v36h22V48h30v54h20V74h28v26h24V60h26v128H0z", "@2")
            + _p("M0 128h34V98h32v32h28V84h34v52h26v-28h46v80H0z", "@4")
            + _p("M102 94h6v8h-6zM114 94h6v8h-6zM102 110h6v8h-6zM44 108h6v8h-6zM164 118h6v8h-6zM178 118h6v8h-6zM114 126h6v8h-6z", "@1"),
    "sea": _p("M0 62q17 -14 34 0t34 0 34 0 34 0 34 0 34 0v130H0z", "@2") + _p("M0 100q50 -18 100 0t100 0v88H0z", "@3")
           + _p("M54 104c20 -26 62 -26 82 -2l22 -16v36l-22 -14c-22 24 -62 22 -82 -4z", "@1") + _c(76, 100, 4.5, "@4")
           + _p("M0 166q28 -20 60 -6t70 -2 70 -4v34H0z", "@4") + _c(38, 82, 5, "@0") + _c(26, 66, 3, "@0"),
    "castle": _c(42, 46, 20, "@1") + _p("M0 120 48 78l40 36 46 -50 66 60v64H0z", "@2")
              + _p("M74 84h10v-8h8v8h14V56h8v8h8v-8h8v8h8v-8h8v28h14v-8h8v8h10v64H74z", "@4")
              + _p("M118 148v-24a10 10 0 0 1 20 0v24z", "@1") + _p("M130 56V34l22 8 -22 7z", "@1") + _p("M0 154Q100 124 200 150v38H0z", "@3"),
    "forest": _c(104, 54, 26, "@1") + _p("M0 128 22 70l20 48 22 -62 26 66 24 -54 22 50 22 -64 42 80v54H0z", "@2")
              + _p("M-10 160 24 92l32 62 30 -50 32 54 34 -72 58 76v26H-10z", "@3") + _p("M0 170q100 -26 200 0v18H0z", "@4"),
    "road": _c(100, 76, 36, "@1") + _p("M0 100 46 64l36 32 34 -22 84 32v82H0z", "@2") + _p("M0 108h200v80H0z", "@3")
            + _p("M92 108h16l66 80H26z", "@4") + _p("M98 116h4l1 12h-6zM96 136h8l2 16H94zM93 160h14l3 28H90z", "@1"),
    "cards": _p("M0 134h200v54H0z", "@3") + '<g transform="rotate(-14 80 100)">' + _p("M46 42h66v96H46z", "@4") + _p("m79 68 18 24 -18 24 -18 -24z", "@2")
             + '</g><g transform="rotate(11 120 100)">' + _p("M92 46h66v96H92z", "#fffdf8")
             + _p("M125 74c8 -14 26 -4 20 10 -3 8 -13 15 -20 22 -7 -7 -17 -14 -20 -22 -6 -14 12 -24 20 -10z", "@3") + "</g>",
    "blocks": _p("M30 118h33v33H30zM66 118h33v33H66zM66 82h33v33H66z", "@3") + _p("M102 118h33v33h-33zM138 118h33v33h-33zM138 82h33v33h-33zM138 46h33v33h-33z", "@4")
              + _p("M28 154h146v34H28z", "@2") + _p("M102 20h33v33h-33zM102 56h33v33h-33z", "@1"),
    "moon": _c(136, 56, 32, "@1") + _p("M0 134Q90 104 200 132v56H0z", "@3") + _p("M50 146V88l-10 4 40 -38 40 36 -10 -2v58z", "@4")
            + _p("M62 98h13v16H62zM88 98h13v16H88z", "@1") + _s("M164 146V94M164 118 182 100M164 106 150 90", "@4", 6),
    "cat": _p("M0 0h70v188H0z", "@2") + _p("M146 0h54v188h-54z", "@3") + _p("M84 28h48v34H84z", "@1") + _p("M0 154h200v34H0z", "@4")
           + _p("M72 156c-4 -34 8 -48 24 -50l-6 -24 14 9h12l13 -9 -3 26c12 10 14 28 12 48z", "@4") + _s("M136 150c22 2 24 -22 12 -34", "@4", 8)
           + _c(103, 101, 2.8, "@1") + _c(117, 101, 2.8, "@1"),
    "arena": _p("M0 108Q100 60 200 108v80H0z", "@2") + _p("M0 128Q100 84 200 128v60H0z", "@3") + _s("M28 108V30M172 108V30", "@4", 6)
             + _p("M10 18h38v18H10zM152 18h38v18h-38z", "@1") + _c(100, 132, 28, "#fffdf8") + _p("m100 118 13 9 -5 15H92l-5 -15z", "@4")
             + _s("M100 118v-14M113 127l13 -5M108 142l8 12M92 142l-8 12M87 127l-13 -5", "@4", 4),
    "gate": _p("M0 0h200v188H0z", "@3") + _p("M52 188V84a48 48 0 0 1 96 0v104z", "@4") + _p("M66 188V86a34 34 0 0 1 68 0v102z", "@1")
            + _p("M84 188l4 -52h24l4 52z", "@4") + _c(100, 124, 11, "@4") + _s("M28 110v26M172 110v26", "@4", 7)
            + _p("M28 82q13 16 0 28 -13 -12 0 -28zM172 82q13 16 0 28 -13 -12 0 -28z", "@1"),
    "peak": _c(46, 44, 18, "@1") + _p("M-10 158 58 74l34 40 44 -74 74 118z", "@2") + _p("M136 40 112 80l14 -6 10 12 12 -12 16 10z", "#fffdf8")
            + _p("M0 146 44 116l40 32 44 -26 72 34v32H0z", "@4") + _s("M96 142v-26", "@1", 4) + _p("M96 116l18 6 -18 7z", "@1"),
    "ship": _c(48, 50, 20, "@1") + _p("M0 122q25 -12 50 0t50 0 50 0 50 0v66H0z", "@2") + _s("M106 34v90", "@4", 6)
            + _p("M112 42q44 20 40 66h-40z", "@1") + _p("M100 52q-36 18 -40 56h40z", "@3") + _p("M50 120h116l-22 32H70z", "@4")
            + _p("M0 150q25 -12 50 0t50 0 50 0 50 0v38H0z", "@3"),
    "desert": _c(142, 60, 30, "@1") + _p("M0 116h30V84h34v32h22V96h30v20h84v72H0z", "@2") + _p("M0 136Q70 108 200 140v48H0z", "@3")
              + _s("M58 170V92M58 138H38v-22M58 126h20v-22", "@4", 12, ' stroke-linecap="round"') + _p("M0 168q100 -20 200 4v16H0z", "@4"),
    "robot": _p("M0 132h200v56H0z", "@2") + _s("M100 48V26", "@4", 6) + _c(100, 22, 8, "@1") + _p("M52 48h96v72H52z", "@4") + _p("M64 62h72v36H64z", "@3")
             + _c(84, 80, 9, "@1") + _c(116, 80, 9, "@1") + _p("M70 128h60v60H70z", "@4") + _p("M38 134h24v42H38zM138 134h24v42h-24z", "@3") + _c(100, 152, 10, "@1"),
    "rhythm": _p("M0 188 78 88h44l78 100z", "@3") + _p("M78 88h44l12 16H66z", "@2") + _s("M40 170 146 44", "@1", 9, ' stroke-linecap="round"')
              + _s("M160 170 54 44", "@4", 9, ' stroke-linecap="round"') + _p("M20 76h34v34H20z", "@4") + _p("M146 76h34v34h-34z", "@1")
              + _p("M28 86h18l-9 14zM154 86h18l-9 14z", "#fffdf8"),
    "gym": _p("M0 132h200v56H0z", "@3") + _p("M22 22h64v82H22z", "@2") + _p("M30 30h48v66H30z", "#fffdf8") + _s("M52 134h96", "@4", 12)
           + _p("M44 102h18v64H44zM138 102h18v64h-18z", "@4") + _p("M28 112h16v44H28zM156 112h16v44h-16z", "@1"),
    "kitchen": _p("M0 126h200v62H0z", "@3") + _p("M22 24h156v10H22z", "@4") + _p("M44 34h6v22h-6zM150 34h6v22h-6z", "@4") + _c(47, 66, 14, "@2") + _p("M141 54h24v26h-24z", "@2")
               + _p("M56 98h88v40a14 14 0 0 1 -14 14H70a14 14 0 0 1 -14 -14z", "@1") + _p("M48 90h104v12H48z", "@4") + _p("M92 80h16v10H92z", "@4")
               + _s("M84 72q-8 -10 0 -20M100 68q-8 -10 0 -20M116 72q-8 -10 0 -20", "#fffdf8", 4),
    "gems": _c(48, 48, 20, "@1") + _p("M100 26 122 48 100 70 78 48z", "@3") + _p("M132 30h38v38h-38z", "@2") + _p("M30 78h38v38H30z", "@4") + _c(100, 97, 20, "@2")
            + _p("M152 75 174 97 152 119 130 97z", "@1") + _p("M48 124 70 146 48 168 26 146z", "@2") + _p("M81 127h38v38H81z", "@1") + _c(151, 146, 20, "@4"),
    "island": _c(48, 48, 20, "@1") + _p("M0 112h200v76H0z", "@2") + _p("M28 138q72 -44 144 0z", "@1") + _s("M104 124q-10 -40 8 -72", "@4", 9)
              + _p("M112 54q-34 -26 -56 2 28 -8 56 -2zM112 54q14 -32 46 -16 -26 2 -46 16zM112 54q34 -6 44 26 -20 -20 -44 -26zM112 54q-32 4 -34 34 12 -22 34 -34z", "@3")
              + _p("M0 154q25 -10 50 0t50 0 50 0 50 0v34H0z", "@4"),
    "balloon": _p("M0 158q60 -26 110 -6t90 -8v44H0z", "@3") + _p("M100 22c34 0 50 24 50 46 0 26 -30 42 -40 62H90C80 110 50 94 50 68c0 -22 16 -46 50 -46z", "@1")
               + _p("M100 22c14 6 20 26 20 46 0 26 -10 42 -14 62H94c-4 -20 -14 -36 -14 -62 0 -20 6 -40 20 -46z", "@2") + _p("M88 138h24v18H88z", "@4")
               + _p("M14 62h34a9 9 0 0 0 -8 -12 13 13 0 0 0 -25 2 6 6 0 0 0 -1 10zM156 40h32a8 8 0 0 0 -8 -10 12 12 0 0 0 -22 2 5 5 0 0 0 -2 8z", "#fffdf8"),
    "book": _p("M0 146h200v42H0z", "@3") + _p("M100 80Q64 58 24 72v72q40 -12 76 8z", "#fffdf8") + _p("M100 80q36 -22 76 -8v72q-40 -12 -76 8z", "@2")
            + _s("M100 80v72", "@4", 4) + _s("M38 92q24 -6 48 4M38 108q24 -6 48 4", "@3", 4) + _p("M138 96l5 11 12 1 -9 8 3 12 -11 -6 -11 6 3 -12 -9 -8 12 -1z", "@1")
            + _p("M100 18l6 14 15 1 -11 10 3 15 -13 -8 -13 8 3 -15 -11 -10 15 -1z", "@1"),
    "hall": _p("M0 0h200v188H0z", "@2") + _p("M0 188 66 122h68l66 66z", "@3") + _p("M0 0 66 44v78L0 188z", "@3") + _p("M200 0 134 44v78l66 66z", "@4")
            + _p("M66 44h68v78H66z", "@4") + _p("M82 60h36v62H82z", "@1") + _p("M82 122h36l24 66H58z", "@1", ' opacity=".55"') + _c(100, 84, 7, "@4") + _p("M92 94h16l4 28H88z", "@4"),
    "swords": _c(100, 92, 62, "@2") + _p("M36 24l18 4 84 92 -12 12L40 44z", "#fffdf8") + _p("M164 24l-18 4 -84 92 12 12 86 -88z", "@1")
              + _s("M112 142l36 -34M88 142 52 108", "@4", 9) + _s("M136 132l24 28M64 132l-24 28", "@4", 11),
    "map": _p("M20 34 74 22v136L20 170z", "#fffdf8") + _p("M74 22 128 36v136L74 158z", "@2") + _p("M128 36 182 22v134l-54 16z", "#fffdf8")
           + _s("M36 140q20 -30 44 -22t40 -30 34 -34", "@4", 5, ' stroke-dasharray="9 7"') + _c(38, 140, 7, "@3")
           + _p("M154 34a16 16 0 0 1 16 16c0 12 -16 26 -16 26s-16 -14 -16 -26a16 16 0 0 1 16 -16z", "@1") + _c(154, 50, 6, "@4"),
    "golf": _c(48, 46, 20, "@1") + _p("M0 118Q80 74 200 108v80H0z", "@2") + _p("M0 150Q110 104 200 146v42H0z", "@3") + _s("M126 132V46", "@4", 5)
            + _p("M126 46l38 13 -38 14z", "@1") + _p("M108 132a18 5 0 0 0 36 0 18 5 0 0 0 -36 0z", "@4") + _c(62, 156, 9, "#fffdf8"),
    "train": _p("M0 112 40 82l34 24 40 -36 86 46v72H0z", "@2") + _p("M0 150h200v38H0z", "@4") + _p("M20 78h122q30 0 40 46v18H20z", "@1") + _p("M20 118h160l2 10H20z", "@3")
             + _p("M34 90h24v18H34zM68 90h24v18H68zM102 90h24v18h-24zM138 90h10q14 4 20 18h-30z", "@4") + _c(52, 146, 9, "@3") + _c(98, 146, 9, "@3") + _c(146, 146, 9, "@3"),
}

# 이름 → 어울리는 장면 후보. 위에서부터 먼저 맞는 줄을 쓴다.
RULES = [
    (r"마인크래프트|minecraft|로블록스|roblox", "blocks"),
    (r"beat saber|신스|라이더스|피스톨|오디오 트립|rhythm|just dance|저스트 댄스|라이트복서|hue|tetris effect|루미네스", "rhythm"),
    (r"fitxr|boxvr|thrill of|creed|바디콤뱃|supernatural|sports|스포츠 리조트|에브리바디|탁구|테이블 테니스|고릴라|bmx|서퍼", "gym arena"),
    (r"골프", "golf"),
    (r"overcook|plateup|피자|kitchen|헬로키티|쿠키런|flamecraft|에보니|수박|후르츠|fruit", "kitchen gems"),
    (r"stardew|헤이데이|palia|포테이토|slime rancher|달토끼|fluffytail|심즈", "farm"),
    (r"animal crossing|동물의 숲|pokopia|포코피아|^래프트|피셔|fish|언차티드|서퍼|파티랜드|타일 서바이벌", "island ship"),
    (r"데이브|subnautica|드렛지|스플래툰|bioshock|바이오쇼크|abzu|fall guys|demon tides", "sea ship"),
    (r"어몽어스|구스구스|star rail|스타레일|outer wilds|star|스타크|스타바이트|into the breach|eve |ftl|astro|헤일로|deep rock|helldivers|warframe|wuthering|saros|사로스|프라그마타|팩토리오|citizen", "space robot"),
    (r"포털|the lab|더 랩|control|모뉴먼트|monument|witness|the outer frame|인사이드|코쿤|hall|blue prince|edith|soma|ctrl|바바|thief|stanley|리썰|r\.e\.p\.o|관리|페이퍼|obra|미제|her story", "hall book"),
    (r"detroit|니케|robot|robo|메탈|메챠|기어즈|zenless|블루 아카|카운터사이드|gears|code vein|퍼핏|라쳇|삭보이", "robot city"),
    (r"grand theft|gta|테프트|사이버펑크|스파이더|오버워치|persona|배트맨|batman|시티|마피아|mafia|hotline|007|서울|산나비|쉔무|디스코|sunset overdrive|valorant|발로란트|잇 테이크|스플릿|데이트|vrchat|마이시크|killa|울버린", "city"),
    (r"레드 데드|red dead|폴아웃|desert|apex|데스 스트|death stranding|last war|서바이벌|검은사막|붉은사막|black desert|horizon forbidden|호라이즌 제로|kingdom come|연운", "desert peak"),
    (r"포르자|forza|mario kart|gran turismo|아세토|rocket league|로켓|data wing|레이싱|카트", "road"),
    (r"denshattack|metro|메트로|버스|bus|롤러코스터", "train"),
    (r"발라트로|슬레이 더|marvel snap|하스스톤|monopoly|tcg|포커|jackbox|잭박스|51 월드|보드|wingspan|party|파티|trick|라이브러리|돔황챠|운빨", "cards balloon"),
    (r"마인크래프트|terraria|block|tetris|테트리스|2048|퍼즐|언패킹|레고|lego|방 정리|뿌요|로블록스|roblox|minecraft|슈퍼 마리오|super mario|마리오|동키콩|바난자", "blocks"),
    (r"로얄 매치|candy|캔디|애니팡|two dots|flow free|가십|gossip|merge|one stroke|letter|몬스터 스트라이크|앵그리|tile", "gems"),
    (r"바이오|phasmo|vampire|뱀파|뱀피르|데드|dead|라스트 오브|last of us|좀비|zombie|l4d2|언틸|silent|사일런트|nightmares|coma|암네시아|다크에덴|darkphobia|don.t starve|p의|피의 거짓|둠|cryptid|던워커|돈워커|phantom|두근두근 경비|데드리", "moon"),
    (r"stray|mewgenics|\bcat|두더지|도깨비|동물|animals|카멜|햄스터|뚜까", "cat"),
    (r"리그 오브|브롤|배틀그라운드|call of duty|free fire|프리 파이어|smash|스매시|야구|fc |테니스|카운터|counter|서든|레인보우|legends|왕자|팀 포트|forefront|라이벌즈|tokon|gang beasts|전략적", "arena map"),
    (r"문명|civ|에이지|age of|삼국|워크래프트|화이트아웃|클래시|스타 크|전략|택틱스|triangle|파이어 엠블렘|fire emblem|풍화|세계수", "map castle"),
    (r"스카이|sky|donut|도넛|world of goo|big walk|휴먼|헤븐|moving out|무빙|pico|pummel|러브 앤|어몽|타이니|dressmaker|job sim|copy to|fine print|gossip", "balloon book"),
    (r"언더테일|disco|투 더 문|문예부|시리즈물|pentiment|crono|크로노|trails|영웅전설|책|북샵|파이널 판타지|final fantasy|드래곤 퀘스트|동굴|어나더|씨 오브", "book castle"),
    (r"genshin|원신|발레이름|valheim|팰월드|몬스터 헌터|monster hunter|hollow|firewatch|숲|하이크|ragnarok|라그나로크|메이플|maple|젤다|zelda|포켓몬|마녀|마비노기|몬길|서머너|톨람|albion|타워 오브|모스|창세기전|정령", "forest castle"),
    (r"celeste|peak|피크|cairn|skyrim|스카이림|엘더|god of war|갓 오브|쓰시마|yōtei|tomb|툼|명일|glaceired", "peak"),
    (r"hades|diablo|디아블로|던전|던그리드|binding|spelunky|path of|데몬즈|다크 소울|dark soul|가디언|moonlighter|문라이터|로보토미|divinity|광산|baldur|스컬|skul|데드 셀", "gate"),
    (r"nioh|인왕|귀무자|세키로|skyrim|블레이드|blade|검|화산파|협객|헌터|기사|스텔라|제우스|오딘|리니지|lineage|로드나인|쓰론|미르|witcher|엘든|클레르|클레어|hell|아스가르드|올림포스|legend|브레이드|cuphead|전사|rune|길드|나이츠", "swords castle"),
]
RULES = [(re.compile(rx, re.I), sc.split()) for rx, sc in RULES]
ANY = ["swords", "book", "map", "balloon", "castle", "forest", "gate", "peak", "ship", "train"]


def assign(games, qgames):
    """게임마다 (장면, 팔레트)를 정한다. 같은 질문에 이미 나온 조합일수록 벌점을 줘서 뒤로 미룬다."""
    of = {}
    for slug, items in qgames.items():
        for it in items:
            of.setdefault(it["gi"], []).append(slug)
    used = {s: [] for s in qgames}
    for g in sorted(games, key=lambda x: (-x["m"], x["i"])):
        cands = next((sc for rx, sc in RULES if rx.search(g["n"])), None)
        matched = cands is not None
        best = None
        h = sum(ord(c) * (i + 3) for i, c in enumerate(g["n"]))
        for k, sc in enumerate(cands or ANY):
            for p in range(len(PALETTES)):
                cost = k * 1.5 if matched else 0
                for s in of.get(g["i"], []):
                    for (sc2, p2) in used[s]:
                        cost += (40 if (sc2, p2) == (sc, p) else 2 if sc2 == sc else .6 if p2 == p else 0)
                key = (cost, (h + p * 5 + k * 3) % 11, p)
                if best is None or key < best[0]:
                    best = (key, sc, p)
        g["art"] = [best[1], best[2]]
        for s in of.get(g["i"], []):
            used[s].append((best[1], best[2]))


def svg(art):
    return (f'<svg class="art p{art[1]}" viewBox="0 0 {W} {H}" preserveAspectRatio="xMidYMid slice" aria-hidden="true">'
            f'<use href="#s-{art[0]}"></use></svg>')


def sprite(names):
    if not names:
        return ""
    body = "".join(f'<g id="s-{n}">' + re.sub(r"@(\d)", r"var(--p\1)", SCENES[n]) + "</g>" for n in sorted(names))
    return f'<svg class="sprite" width="0" height="0" aria-hidden="true"><defs>{body}</defs></svg>'


def palette_css():
    return "\n".join(f".p{i}{{" + ";".join(f"--p{j}:{c}" for j, c in enumerate(p)) + "}" for i, p in enumerate(PALETTES)) + "\n"


def raster(art, w, h, radius=0):
    """장면을 Pillow 이미지로 그린다(3배로 그린 뒤 축소)."""
    from fontTools.svgLib.path import parse_path
    from fontTools.pens.recordingPen import RecordingPen
    from PIL import Image, ImageDraw
    pal = PALETTES[art[1]]
    ss = 3
    k = max(w / W, h / H) * ss
    ox, oy = (w * ss - W * k) / 2, (h * ss - H * k) / 2
    img = Image.new("RGB", (w * ss, h * ss), pal[0])
    d = ImageDraw.Draw(img)

    def col(v):
        return pal[int(v[1])] if v and v.startswith("@") else v

    def polys(path):
        pen = RecordingPen()
        parse_path(path, pen)
        out, cur = [], []
        for op, a in pen.value:
            if op == "moveTo":
                if len(cur) > 1:
                    out.append(cur)
                cur = [a[0]]
            elif op == "lineTo":
                cur.append(a[0])
            elif op in ("curveTo", "qCurveTo"):
                pts = [cur[-1], *a]
                n = len(pts) - 1
                for t in (i / 14 for i in range(1, 15)):
                    cur.append(tuple(sum(math.comb(n, j) * (1 - t) ** (n - j) * t ** j * pts[j][ax] for j in range(n + 1)) for ax in (0, 1)))
            elif op == "closePath":
                out.append(cur)
                cur = [cur[0]]
        if len(cur) > 1:
            out.append(cur)
        return out

    def draw(el, rot):
        m = re.match(r"rotate\(([-\d.]+) ([\d.]+) ([\d.]+)\)", el.get("transform", ""))
        rot = tuple(map(float, m.groups())) if m else rot

        def tr(p):
            x, y = p
            if rot:
                t = math.radians(rot[0])
                dx, dy = x - rot[1], y - rot[2]
                x, y = rot[1] + dx * math.cos(t) - dy * math.sin(t), rot[2] + dx * math.sin(t) + dy * math.cos(t)
            return ox + x * k, oy + y * k
        fill, st = col(el.get("fill")), col(el.get("stroke"))
        if el.tag == "circle":
            x, y = tr((float(el.get("cx")), float(el.get("cy"))))
            r = float(el.get("r")) * k
            d.ellipse([x - r, y - r, x + r, y + r], fill=fill)
        elif el.tag == "path":
            for poly in polys(el.get("d")):
                pts = [tr(p) for p in poly]
                if st:
                    lw = float(el.get("stroke-width")) * k
                    d.line(pts, fill=st, width=round(lw), joint="curve")
                elif len(pts) > 2:
                    d.polygon(pts, fill=fill)
        for ch in el:
            draw(ch, rot)

    draw(ET.fromstring("<g>" + SCENES[art[0]] + "</g>"), None)
    img = img.resize((w, h), Image.LANCZOS)
    mask = Image.new("L", (w * ss, h * ss), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w * ss - 1, h * ss - 1], radius=radius * ss, fill=255)
    return img, mask.resize((w, h), Image.LANCZOS)
