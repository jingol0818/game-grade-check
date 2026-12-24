# -*- coding: utf-8 -*-
"""국내 등급이 확인되지 않은 게임을 사람이 직접 확인해 적는 화면. (Google Play는 fetch_play_ratings.py가 먼저 채운다)

사용: python3 scripts/check_ratings.py  →  http://127.0.0.1:8139
이 프로그램은 다른 사이트에서 아무것도 가져오지 않는다. 링크를 열어 보고 적는 일은 사람이 한다.
적은 내용은 바로 data/checked_ratings.json에 저장되고, build_site.py를 다시 돌리면 사이트에 반영된다.
"""
import datetime
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_site as B  # noqa: E402

PORT = 8139
FILE = HERE.parent / "data" / "checked_ratings.json"
LOCK = threading.Lock()
DS = B.build_dataset(B.load_spike(HERE.parent / "data" / "spike"))
TODO = [{"n": g["n"], "m": g["m"], "s": g["s"], "sim": f'{g["gt"]} ({g["gr"]})' if g["gv"] == "similar" else "",
         "q": [x["short"] for x in DS["game_qs"][g["i"]]][:3]}
        for g in DS["games"] if g["gv"] != "exact"]
TODO.sort(key=lambda g: -g["m"])
NAMES = {g["n"] for g in TODO}

PAGE = r"""<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>등급 직접 확인</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f3f6f4;color:#1f2421;font:16px/1.55 "Pretendard Variable",Pretendard,"Malgun Gothic",sans-serif}
header{position:sticky;top:0;background:#dfe9e4;border-bottom:2px solid #9db3a9;padding:14px 20px;z-index:2}
header div,main{max-width:860px;margin:auto}h1{font-size:20px;margin:0}#prog{margin:2px 0 8px}progress{width:100%;height:10px;accent-color:#0a7050}
.how{background:#fff;border:1px solid #9db3a9;border-radius:12px;padding:14px 20px;margin:18px 0}.how ol{margin:0;padding-left:20px}
nav{display:flex;gap:8px;margin:0 0 12px;flex-wrap:wrap}button{font:inherit;min-height:42px;padding:6px 14px;border:1px solid #87998f;border-radius:10px;background:#fff;color:inherit;cursor:pointer}
button[aria-pressed=true]{background:#0a7050;border-color:#0a7050;color:#fff;font-weight:700}button:focus-visible,a:focus-visible,input:focus-visible{outline:3px solid #1f6feb;outline-offset:2px}
article{background:#fff;border:1px solid #9db3a9;border-radius:12px;padding:16px 20px;margin:0 0 12px}h2{font-size:19px;margin:0}small{color:#4d5a53;font-size:14px}
.row{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px;align-items:center}.row a{padding:8px 2px;margin-right:12px;color:#0a5c42;font-weight:600}
input{font:inherit;flex:1 1 280px;min-width:0;min-height:42px;padding:6px 12px;border:1px solid #87998f;border-radius:10px}.st{font-weight:700}.err{color:#b3261e}.ok{color:#0a7050}
</style><header><div><h1>등급 직접 확인</h1><p id="prog"></p><progress id="bar" max="1" value="0"></progress></div></header><main>
<section class="how"><ol><li>링크를 열어 <b>같은 게임인지</b> 회사 이름까지 봅니다.</li><li>화면에 적힌 <b>전체이용가 · 12세 · 15세 · 청소년이용불가</b>를 찾습니다. 게임사 공식 사이트는 보통 맨 아래에 있습니다.</li><li><b>12세 이상</b>처럼 적혀 있으면 바꾸지 말고 같은 버튼을 누르세요.</li><li>그 화면의 주소를 붙여 넣고 등급을 누르면 저장됩니다.</li><li>한국 화면이 아니거나 등급이 안 보이면 <b>못 찾음</b>을 누르세요. 짐작해서 적지 않습니다.</li></ol></section>
<nav id="tabs"></nav><div id="list"></div></main><script>
const T=__TODO__;let S=__SAVED__,tab='todo';const R=['전체이용가','12세이용가','15세이용가','청소년이용불가'],W=['3세 이상','7세 이상','12세 이상','15세 이상','16세 이상','17세 이상','18세 이상','19세 이상'];
const $=i=>document.getElementById(i),E=(t,p={},...k)=>{const e=document.createElement(t);for(const[a,b]of Object.entries(p))a in e&&a!=='list'?e[a]=b:e.setAttribute(a,b);e.append(...k);return e};
const link=(t,u)=>E('a',{href:u,target:'_blank',rel:'noopener noreferrer',textContent:t+' ↗'});
const isDone=g=>g.n in S.games||g.n in S.not_found;
function head(){const a=Object.keys(S.games).length,b=Object.keys(S.not_found).length;$('prog').textContent='전체 '+T.length+'개 중 등급 확인 '+a+'개, 못 찾음 '+b+'개, 남은 게임 '+(T.length-a-b)+'개';$('bar').value=(a+b)/T.length;
 $('tabs').replaceChildren(...[['todo','남은 게임'],['done','확인한 게임'],['none','못 찾은 게임']].map(([k,t])=>E('button',{textContent:t,ariaPressed:String(tab===k),onclick(){tab=k;draw()}})))}
async function save(g,rating,url,msg){const card=msg.closest('article');if(card.dataset.busy)return;card.dataset.busy='1';msg.className='st';msg.textContent='저장하는 중';try{const r=await fetch('/save',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:g.n,rating,url})});const j=await r.json();if(!r.ok)throw Error(j.error);S=j;head();msg.className='st ok';msg.textContent=rating==='none'?'못 찾음으로 저장했어요':rating===''?'지웠어요':'저장했어요: '+rating;return true}catch(e){msg.className='st err';msg.textContent=e.message==='Failed to fetch'?'저장하지 못했어요. 확인 프로그램이 꺼져 있습니다.':e.message}finally{delete card.dataset.busy}}
function card(g){const old=S.games[g.n],q=encodeURIComponent(g.n),msg=E('span',{className:'st',role:'status'});if(old)msg.textContent=old.rating+' · '+old.source+' · '+old.date;
 const inp=E('input',{type:'url',placeholder:'등급이 적힌 화면의 주소 붙여 넣기',value:old?old.url:''});inp.setAttribute('aria-label',g.n+' 확인한 주소');
 const bs=[...R,...W,'none'].map(r=>E('button',{textContent:r==='none'?'못 찾음':r,ariaPressed:String(r==='none'?g.n in S.not_found:!!old&&old.rating===r),async onclick(){if(await save(g,r,inp.value.trim(),msg))bs.forEach(b=>b.ariaPressed=String(b===this))}}));
 const undo=E('button',{textContent:'지우기',async onclick(){if(await save(g,'','',msg)){bs.forEach(b=>b.ariaPressed='false');inp.value=''}}});
 return E('article',{},E('h2',{textContent:g.n}),E('small',{textContent:'AI 답변 '+g.m+'번 추천 · '+g.q.join(', ')+(g.sim?' · 비슷한 국내 기록: '+g.sim:'')}),
 E('div',{className:'row'},link('공식 사이트 찾기','https://www.google.com/search?q='+encodeURIComponent('"'+g.n+'" 게임 공식 사이트 이용등급')),link('Google Play','https://play.google.com/store/search?c=apps&hl=ko&gl=KR&q='+q),link('Steam','https://store.steampowered.com/search/?l=koreana&cc=kr&term='+q),link('AI가 추천한 기록','https://www.genrank.com/ko-kr/e/'+encodeURIComponent(g.s))),
 E('div',{className:'row'},inp),E('div',{className:'row'},...bs,undo),msg)}
function draw(){head();const L=T.filter(g=>tab==='todo'?!isDone(g):tab==='done'?g.n in S.games:g.n in S.not_found);$('list').replaceChildren(...(L.length?L.map(card):[E('p',{textContent:tab==='todo'?'모두 확인했습니다.':'아직 없습니다.'})]))}
draw()</script></html>"""


def load():
    return json.loads(FILE.read_text(encoding="utf-8"))


def source_name(host):
    host = host.removeprefix("www.")
    return {"play.google.com": "Google Play", "store.steampowered.com": "Steam"}.get(host, host)


def record(name, rating, url):
    """한 건 저장. 잘못된 값이면 ValueError."""
    if name not in NAMES:
        raise ValueError("목록에 없는 게임입니다.")
    if rating not in ("", "none", *B.RATE_AGE):
        raise ValueError("알 수 없는 등급입니다.")
    today = datetime.date.today().isoformat()
    with LOCK:
        d = load()
        new = None
        if rating in B.RATE_AGE:
            u = urlsplit(url)
            if u.scheme != "https" or "." not in (u.hostname or "") or len(url) > 500:
                raise ValueError("등급이 적힌 화면의 주소(https://…)를 먼저 붙여 넣어 주세요.")
            if (u.hostname.endswith("google.com") and u.path == "/search") or u.path.rstrip("/").endswith("/search"):
                raise ValueError("검색 결과가 아니라 게임 화면의 주소를 넣어 주세요.")
            new = {"rating": rating, "source": source_name(u.hostname), "url": url, "date": today}
        d["games"].pop(name, None)
        d["not_found"].pop(name, None)
        if new:
            d["games"][name] = new
        elif rating == "none":
            d["not_found"][name] = today
        tmp = FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
        os.replace(tmp, FILE)
        return d


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"  # 연결을 이어 써서 저장이 바로 끝나게 한다

    def reply(self, code, body, kind="application/json"):
        b = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(b)

    def local(self):
        """다른 사이트가 이 화면에 값을 써넣지 못하게 막는다."""
        hosts = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
        o = self.headers.get("Origin")
        return self.headers.get("Host") in hosts and (o is None or o in {"http://" + h for h in hosts})

    def do_GET(self):
        if not self.local() or urlsplit(self.path).path != "/":
            return self.reply(404, "{}")
        js = lambda x: json.dumps(x, ensure_ascii=False).replace("</", "<\\/")
        self.reply(200, PAGE.replace("__TODO__", js(TODO)).replace("__SAVED__", js(load())), "text/html")

    def do_POST(self):
        if not self.local() or self.path != "/save" or self.headers.get("Content-Type") != "application/json":
            self.close_connection = True
            return self.reply(403, '{"error":"허용하지 않은 요청입니다."}')
        try:
            x = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 10000)))
            self.reply(200, json.dumps(record(str(x["name"]), str(x["rating"]), str(x["url"])), ensure_ascii=False))
        except (ValueError, KeyError, TypeError) as e:
            self.reply(400, json.dumps({"error": str(e)}, ensure_ascii=False))

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    print(f"확인할 게임 {len(TODO)}개 · http://127.0.0.1:{PORT}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
