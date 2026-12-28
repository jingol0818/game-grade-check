/* 게임등급체크 화면 동작. 데이터는 window.GUARD_DATA(data/game-guard.js, build_site.py가 생성).
   판정과 카드 마크업은 build_site.py의 classify()·card_html()·lanes_html()과 같아야 한다. */
(function () {
  'use strict';
  var D = window.GUARD_DATA, APP = document.getElementById('app');
  if (!APP || !D || !D.games) return;

  function $(id) { return document.getElementById(id); }
  function all(sel, el) { return Array.prototype.slice.call((el || document).querySelectorAll(sel)); }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#x27;' }[c];
    });
  }

  D.games.forEach(function (g) { ['gr', 'gt', 'gdate', 'gratno', 'gplat', 'gx', 'ar', 'au', 'sm', 'ge', 'en'].forEach(function (k) { g[k] = g[k] || ''; }); g.gd = g.gd || []; });
  var MODE = APP.getAttribute('data-mode');
  var GRAC_AGE = { '전체이용가': 0, '12세이용가': 12, '15세이용가': 15, '청소년이용불가': 18 };
  var STORE = {};
  [3, 7, 12, 15, 16, 17, 18, 19].forEach(function (n) { GRAC_AGE[n + '세 이상'] = n; STORE[n + '세 이상'] = n + '세'; });
  var RATE = { '전체이용가': '전체', '12세이용가': '12세', '15세이용가': '15세', '청소년이용불가': '청불' };
  Object.keys(STORE).forEach(function (k) { RATE[k] = STORE[k]; });
  var LANES = ['pass', 'block', 'check'];
  var NOTE = { pass: '', block: '등급이 고른 나이보다 높아요', check: '기기·버전이나 등급을 확인해 주세요' };
  var AGE = Object.create(null), Q = Object.create(null);
  D.ages.forEach(function (a) { AGE[a.key] = a; });
  D.questions.forEach(function (q) { Q[q.slug] = q; });
  var FACT = document.querySelector('.fact').outerHTML;
  var state = { q: APP.getAttribute('data-question'), age: APP.getAttribute('data-age'), term: '', birth: '', ex: [] };
  var ROOT = MODE === 'q' ? '../' : '';

  // ---- 이 기기에만 저장 ----
  function load(k) { try { return (k==='gg-birth'?sessionStorage:localStorage).getItem(k); } catch (e) { return null; } }
  function save(k, v) { try { const store=k==='gg-birth'?sessionStorage:localStorage;if (v) store.setItem(k, v); else store.removeItem(k); return true; } catch (e) { return false; } }

  // ---- 생일과 날짜 ----
  function today() { var d = new Date(); return new Date(d.getFullYear(), d.getMonth(), d.getDate()); }
  function parse(b) {
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(b || '');
    if (!m) return null;
    var d = new Date(+m[1], m[2] - 1, +m[3]);
    return d.getMonth() === m[2] - 1 && d <= today() && d.getFullYear() > 1925 ? d : null;
  }
  function turns(n) { var b = parse(state.birth); return new Date(b.getFullYear() + n, b.getMonth(), b.getDate()); }
  function years() { var n = today().getFullYear() - parse(state.birth).getFullYear(); return turns(n) > today() ? n - 1 : n; }
  function ymd(d) { return d.getFullYear() + '년 ' + (d.getMonth() + 1) + '월 ' + d.getDate() + '일'; }
  function until(d) {
    var t = today(), days = Math.round((d - t) / 864e5);
    if (days <= 0) return '';
    if (days < 60) return days + '일 남음';
    var m = (d.getFullYear() - t.getFullYear()) * 12 + d.getMonth() - t.getMonth() - (d.getDate() < t.getDate() ? 1 : 0);
    return (m >= 12 ? Math.floor(m / 12) + '년 ' : '') + (m % 12 ? m % 12 + '개월 ' : '') + '남음';
  }
  // 고른 나이. 생일을 넣었으면 오늘의 만 나이로 센다.
  function who() {
    if (!state.birth) return AGE[state.age];
    var n = years();
    return { need: n, label: '만 ' + n + '세', crit: '만 ' + n + '세 기준', title: '만 ' + n + '세가 해도 되는 게임' };
  }
  // 몇 살 생일부터 할 수 있는지. 등급을 모르면 -1. build_site.py의 open_age()와 같다.
  // 등급을 어디서 봤는지 (문장용)
  function by(g) { return g.gv === 'exact' ? '국내 등급이 ' : g.hs + ' 등급이 '; }
  function so(g) { return known(g) + (/이상$/.test(known(g)) ? '이라서 ' : '라서 '); }
  // A device choice is local to a title. Never borrow evidence from another device.
  const choices = new Map(), devices = ['PC','모바일','콘솔'];
  let school = '', example = true;
  const initialAge = state.age;
  for (let n=0;n<=19;n++) AGE[n] = {key:String(n),need:n,label:'만 '+n+'세',crit:'만 '+n+'세 기준',title:'만 '+n+'세 등급 기준에 맞는 게임'};
  function rowsFor(g) { return g.versions || []; }
  function selected(g) {
    if (choices.has(g.i)) return choices.get(g.i);
    const types = [...new Set(rowsFor(g).map(r=>r.device))];
    return {device:g.hr ? 1 : types.length===1 && !g.gx && !g.series ? types[0] : -1, id:''};
  }
  function evidence(g) {
    const pick=selected(g), rows=rowsFor(g).filter(r=>r.device===pick.device);
    if (g.hr) return pick.device===1 ? g : null;
    if (!rows.length) return null;
    if (pick.id) return rows.find(r=>r.gratno===pick.id) || null;
    if (g.series || new Set(rows.map(r=>r.gr)).size>1) return null;
    return rows[0];
  }
  function known(g) {
    const r=evidence(g);
    if (r) return g.hr || r.gr;
    if (selected(g).device===-1 && !choices.has(g.i) && !g.series && !g.gx && g.gv==='exact') return g.gr;
    return '';
  }
  function openAge(g) { return GRAC_AGE[known(g)] ?? -1; }
  function classify(g,need) {
    const n=openAge(g);
    if(n<0) return {lane:'check',code:g.gv==='exact'||g.hr?'version':g.gv};
    if(n>need) return {lane:'block',code:'over'};
    if(known(g)==='청소년이용불가' && school!=='no') return {lane:'check',code:'school'};
    return {lane:'pass',code:'ok'};
  }
  function deviceTitle(g) {
    const pick=selected(g),r=evidence(g);
    return (devices[pick.device] || '기기 미선택')+(r?.gdate?' · '+r.gdate.slice(0,4)+'년':'');
  }
  function verdictText(g) {
    const res=classify(g,who().need),n=openAge(g);
    if(res.code==='school')return school==='yes'?'고등학교 재학 중에는 이용할 수 없어요':'고등학교 재학 여부를 확인해 주세요';
    if(res.code==='version')return selected(g).device<0?'기기와 버전을 선택해 주세요':rowsFor(g).some(r=>r.device===selected(g).device)?'등록된 버전을 골라 주세요':'이 기기의 등급 기록이 없어요';
    if(res.lane==='check')return '설치 화면에서 등급을 확인해 주세요';
    if(res.lane==='pass')return who().crit+'에 맞아요';
    if(n===18)return (state.birth?ymd(turns(18))+'에 재확인 · ':'만 18세 이상 · ')+'고등학교 재학 중 이용 불가';
    return (state.birth?ymd(turns(n)):'만 '+n+'세 생일')+'부터 기준에 맞아요';
  }
  function picker(g) {
    if(!g.hr && !rowsFor(g).length)return '';
    const pick=selected(g),rows=rowsFor(g).filter(r=>r.device===pick.device);
    let h='<div class="pick" data-pick="'+g.i+'"><div class="devices" role="group" aria-label="게임 기기">';
    devices.forEach((name,i)=>{
      const levels=[...new Set(rowsFor(g).filter(r=>r.device===i).map(r=>RATE[r.gr]))];
      if(g.hr && i===1)levels.push(RATE[g.hr]);
      h+='<button type="button" data-device="'+i+'" aria-pressed="'+(pick.device===i)+'">'+name+'<small>'+esc(levels.join(' / ')||'자료 없음')+'</small></button>';
    });
    h+='<button type="button" data-device="-1" aria-pressed="'+(pick.device===-1)+'">미정<small>기기 확인</small></button></div>';
    if(rows.length>1 || g.series && rows.length){
      const need=g.series || new Set(rows.map(r=>r.gr)).size>1;
      h+='<label class="record">등록 버전<select data-cert><option value="">'+(need?'작품명과 분류번호 선택':'같은 등급 · 최근 기록 보기')+'</option>'+rows.map(r=>'<option value="'+esc(r.gratno)+'" '+(r.gratno===pick.id?'selected':'')+'>'+esc([r.gt,r.gdate,RATE[r.gr],r.en,r.gratno].join(' · '))+'</option>').join('')+'</select></label>';
    }
    if(known(g)==='청소년이용불가' && who().need>=18){
      h+='<label class="record">고등학교에 다니고 있나요?<select data-school><option value="">선택해 주세요</option><option value="yes" '+(school==='yes'?'selected':'')+'>재학 중</option><option value="no" '+(school==='no'?'selected':'')+'>재학 중 아님</option></select></label>';
    }
    return h+'</div>';
  }
  function spotlight() {
    const box=$('spot');
    box.hidden=MODE!=='home'||!!state.term||state.q!==D.defaultQ;
    if(box.hidden)return;
    const g=D.games.find(x=>x.s==='stardew-valley-2');
    if(!g){box.hidden=true;return;}
    const m=D.qgames[state.q].find(p=>p[0]===g.i)?.[1],res=classify(g,who().need);
    box.innerHTML='<div class="spot-head"><span class="im">'+art(g)+'</span><div><small>기기별 등급 비교 · '+esc(D.week)+'</small><h2>스타듀 밸리</h2><a target="_blank" rel="noopener" href="'+D.genrankBase+'/q/'+D.defaultQ+'">입문자 PC · AI 6곳 중 '+m+'곳 추천 ↗</a></div></div><div>'+picker(g)+'<p role="status" class="vd '+res.lane+'"><b>'+esc(verdictText(g))+'</b></p></div><button type="button" class="answer" data-gi="'+g.i+'">아이에게 답장하기 →</button>';
  }
  function redrawChoice(g,focus){
    const modal=dlg.open;
    render(true);
    if(modal)show(g.i);
    (modal?dlg:$('spot')).querySelector(focus)?.focus({preventScroll:true});
  }
  document.addEventListener('change',function(e){
    const t=e.target;
    if(t.id==='years'&&t.value!==''){
      state.age=t.value;state.birth='';school='';example=false;save('gg-birth','');save('gg-age',t.value);
      drawBirth();pop();$('seg-age').focus();render();resumeGame();return;
    }
    if(!t.matches('[data-cert],[data-school]'))return;
    const g=D.games[+t.closest('[data-pick]').dataset.pick];
    if(t.hasAttribute('data-school'))school=t.value;
    else choices.set(g.i,{device:selected(g).device,id:t.value});
    redrawChoice(g,t.hasAttribute('data-school')?'[data-school]':'[data-cert]');
  });
  function unique(ids) {
    const seen=new Set();
    return ids.filter(i=>{const k=D.games[i].group;if(seen.has(k))return false;seen.add(k);return true;});
  }

  function lanesOf(slug, need) {
    var out = { pass: [], block: [], check: [] };
    const seen=new Set();
    (D.qgames[slug] || []).forEach(function (p) {
      if(seen.has(D.games[p[0]].group))return;
      seen.add(D.games[p[0]].group);
      var res = classify(D.games[p[0]], need);
      out[res.lane].push({ gi: p[0], m: p[1], res: res });
    });
    return out;
  }

  // ---- 카드 ----
  function art(g) {
    return '<svg class="art p' + g.art[1] + '" viewBox="0 0 200 188" preserveAspectRatio="xMidYMid slice" aria-hidden="true"><use href="#s-' + g.art[0] + '"></use></svg>' +
      (g.img ? '<img src="https://media.rawg.io/media/crop/600/400/' + esc(g.img) + '" alt="" width="600" height="400" loading="lazy" decoding="async" onerror="this.remove()">' : '');
  }
  function badge(g, need) {
    if (known(g)) return RATE[known(g)];
    return g.versions || g.hr ? '버전 확인' : '미확인';
  }
  function note(g, res) {
    if(res.code==='school')return '고등학교 재학 여부 확인';
    if(res.code==='version')return g.gx?'버전별 '+g.gx:'기기와 작품 확인';
    if(openAge(g)===18)return (state.birth&&res.lane==='block'?ymd(turns(18))+' 재확인':'고등학교 재학 중 이용 불가');
    if(state.birth && res.lane==='block')return ymd(turns(openAge(g)))+'부터';
    if(g.gv==='exact')return deviceTitle(g)+' · '+((evidence(g)||g).gd.join(' · ')||'내용 표시 없음');
    if (g.hr) return g.hs + ' 표시 등급';
    if (g.gv === 'similar') return '비슷한 제목만 있음';
    return '국내 등급 못 찾음';
  }
  function pageUrl(g) { return MODE === 'mini' ? entUrl(g) : ROOT + 'g/' + encodeURIComponent(g.s) + '.html'; }
  function entUrl(g) { return D.genrankBase + '/e/' + encodeURIComponent(g.s); }
  function card(gi, count, res, need) {
    var g = D.games[gi];
    return '<li class="card ' + res.lane + '"><a href="' + esc(pageUrl(g)) + '" data-gi="' + gi + '">' +
      '<span class="im">' + art(g) + '<span class="bd">' + esc(badge(g, need)) + '</span></span>' +
      '<b>' + esc(g.n) + '</b><small>' + esc(count) + '</small><small' + (state.birth && res.lane === 'block' ? ' class="when"' : '') + '>' + esc(note(g, res)) + '</small></a></li>';
  }
  function section(cls, title, txt, cards) {
    return '<section class="lane" data-lane="' + cls + '"><div class="hd"><h2>' + esc(title) + '</h2>' + (txt ? '<p>' + esc(txt) + '</p>' : '') +
      '<div class="ar"><button type="button" class="all" data-all aria-expanded="false">모두 보기</button>' +
      '<button type="button" data-mv="-1" aria-label="이전 게임">←</button><button type="button" data-mv="1" aria-label="다음 게임">→</button></div></div>' +
      '<ul class="row">' + cards + '</ul></section>';
  }
  function laneTitle(lane, n) {
    var t = lane === 'pass' ? who().title : lane === 'block' ? (!state.birth && state.age === 'all' ? '나이 제한이 있는 게임' : '아직 안 되는 게임') : '등급을 확인해야 하는 게임';
    return t + ' ' + n + '개';
  }
  function excluded(g) { return state.ex.length && (evidence(g)||g).gd.some(function (d) { return state.ex.indexOf(d) >= 0; }); }
  function lanesHTML(slug) {
    var need = who().need, L = lanesOf(slug, need), h = '', hid = 0;
    LANES.forEach(function (lane) {
      var n = L[lane].length;
      L[lane] = L[lane].filter(function (it) { return !excluded(D.games[it.gi]); });
      hid += n - L[lane].length;
    });
    if (state.ex.length) {
      h += '<p class="exnote">' + esc(state.ex.join(', ')) + ' 표시가 있는 게임 ' + hid + '개를 뺐어요. 국내 등급을 못 찾은 게임은 내용 표시를 알 수 없어서 그대로 뒀어요.</p>';
    }
    LANES.forEach(function (lane) {
      if (L[lane].length) {
        h += section(lane, laneTitle(lane, L[lane].length), lane === 'block' && state.birth ? '언제부터 할 수 있는지 날짜로 적었어요' : NOTE[lane], L[lane].map(function (it) {
          return card(it.gi, 'AI ' + it.m + '곳 추천', it.res, need);
        }).join(''));
      } else if (lane === 'pass') {
        h += '<p class="empty">이 질문에 AI가 추천한 게임 중에는 ' + esc(who().crit) + '으로 해도 되는 게임이 없어요. 아래 게임을 누르면 대신 할 만한 게임을 보여 드려요.</p>';
      }
      if (lane === 'pass') h += FACT;
    });
    return h;
  }

  // ---- 이름 찾기: 질문과 상관없이 전체 게임에서 ----
  function norm(s) { return String(s).toLowerCase().normalize('NFKD').replace(/[\u0300-\u036f]/g, '').normalize('NFC').replace(/[^0-9a-z가-힣ㄱ-ㅎ]/g, ''); }
  var INDEX = D.games.map(function (g) { return [g.n].concat(g.gv === 'exact' ? [g.gt] : [], g.al || []).map(norm); });
  // 이름이 똑같으면 3, 그 말로 시작하면 2, 안에 들어 있으면 1
  function score(names, t) {
    return names.reduce(function (s, n) { return Math.max(s, n === t ? 3 : n.indexOf(t) === 0 ? 2 : n.indexOf(t) > 0 ? 1 : 0); }, 0);
  }
  function find(term) {
    var t = norm(term), hits = [], pts = {};
    if (t) INDEX.forEach(function (n, i) { if ((pts[i] = score(n, t))) hits.push(i); });
    hits.sort(function (a, b) { return pts[b] - pts[a] || D.games[b].m - D.games[a].m || a - b; });
    hits=unique(hits);
    return { list: hits, best: hits.length && pts[hits[0]] === 3 ? hits[0] : -1 };
  }
  // 찾는 게임이 추천 목록에 없을 때: 고른 질문에서 기준을 통과한 게임을 많이 추천된 순서로 보여 준다
  function passed(a) { return a.need ? a.crit + '에 맞는 게임이에요' : '전체이용가 게임이에요'; }
  function insteadHTML() {
    var a = who(), ok = function (g) { return classify(g, a.need).lane === 'pass' && !excluded(g); };
    var list = (D.qgames[state.q] || []).filter(function (p) { return ok(D.games[p[0]]); }).map(function (p) { return { gi: p[0], n: 'AI ' + p[1] + '곳 추천' }; });
    var from = '「' + Q[state.q].text + '」에 AI가 추천한 게임 중 ';
    if (!list.length) {
      from = 'AI가 많이 추천한 게임 중 ';
      D.games.forEach(function (g, i) { if (ok(g)) list.push({ gi: i, n: 'AI 답변 ' + g.m + '개에 나옴' }); });
      list.sort(function (x, y) { return D.games[y.gi].m - D.games[x.gi].m || x.gi - y.gi; });
    }
    if (!list.length) return '';
    return section('instead', '대신 이런 게임은 어때요?', from + passed(a), list.slice(0, 12).map(function (it) {
      return card(it.gi, it.n, classify(D.games[it.gi], a.need), a.need);
    }).join(''));
  }
  function searchHTML(term) {
    var a = who(), hits = find(term).list, bar = '<button type="button" class="all" data-clear>검색 지우기</button>', h;
    if (!hits.length) {
      h = '<p class="empty">AI가 추천한 게임 ' + D.games.length + '개에는 ‘' + esc(term) + '’ 검색 결과가 없어요. <button type="button" class="linklike" data-clear>검색 지우기</button></p>';
    } else {
      var word = { pass: '해도 되는', block: '아직 안 되는', check: '확인이 필요한' }, c = { pass: 0, block: 0, check: 0 };
      var cards = hits.map(function (i) {
        var res = classify(D.games[i], a.need);
        c[res.lane]++;
        return card(i, 'AI 답변 ' + D.games[i].m + '개에 나옴', res, a.need);
      }).join('');
      var sum = LANES.filter(function (k) { return c[k]; }).map(function (k) { return word[k] + ' 게임 ' + c[k] + '개'; }).join(', ');
      h = section('find', 'AI가 추천한 게임 검색 결과 ' + hits.length + '개', a.crit + '으로 ' + sum, cards).replace('<div class="ar">', '<div class="ar">' + bar);
    }
    return h + '<section class="grac" id="grac" aria-live="polite"></section>' + (hits.length ? '' : insteadHTML());
  }

  // ---- 국내 등급 전체 기록 찾기: 이름을 칠 때만 불러온다 ----
  var GP = ['PC', '모바일', '콘솔'], GR = ['전체', '12세', '15세', '청불'], GA = [0, 12, 15, 18];
  var grac = { data: null, job: null, shard: {}, more: 0, term: '' };
  let offlineLoad;
  function getJSON(name) {
    if(location.protocol==='file:'){
      if(!offlineLoad)offlineLoad=new Promise((resolve,reject)=>{
        const file=document.createElement('script');
        file.src=ROOT+'data/offline.js';file.onload=resolve;
        file.onerror=()=>{offlineLoad=null;reject(new Error('offline'))};
        document.head.appendChild(file);
      });
      return offlineLoad.then(()=>window.OFFLINE_GRAC[name]);
    }
    return fetch(ROOT + 'data/grac/' + name).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); });
  }
  function gracLoad() {
    if (!grac.job) {
      grac.job = getJSON('index.json').then(function (j) {
        j.key = j.rows.map(function (r) { return norm(r[0]); });
        grac.data = j;
      });
      grac.job.catch(function () { grac.job = null; });
    }
    return grac.job;
  }
  var GRAC_LINK = '<a href="https://www.grac.or.kr/" target="_blank" rel="noopener">게임물관리위원회에서 직접 찾기 ↗</a>';
  function gracBox(html) { var b = $('grac'); if (b) b.innerHTML = '<h2>국내 등급 기록 검색 결과</h2>' + html; }
  function gracSearch(term) {
    if (MODE === 'mini') { gracBox('<p class="p">이 화면에서는 AI가 추천한 게임만 찾을 수 있어요. ' + GRAC_LINK + '</p>'); return; }
    if (norm(term).length < 2 && find(term).best<0) { gracBox('<p class="p">두 글자 이상 적으면 AI가 추천하지 않은 게임도 찾아 드려요.</p>'); return; }
    if (grac.data) { gracShow(term); return; }
    gracBox('<p class="p">등급 기록을 불러오고 있어요…</p>');
    var slow = setTimeout(function () { if (!grac.data) gracBox('<p class="p">불러오는 데 시간이 걸리고 있어요. 조금만 기다려 주세요.</p>'); }, 5000);
    gracLoad().then(function () { clearTimeout(slow); if (state.term) gracShow(state.term); }, function () {
      clearTimeout(slow);
      gracBox('<p class="p">등급 기록을 불러오지 못했어요. <button type="button" class="linklike" data-retry>다시 불러오기</button> ' + GRAC_LINK + '</p>');
    });
  }
  function gracGroups(term) {
    var ts = [norm(term)], best = find(term).best, by = Object.create(null), out = [];
    if(best>=0 && ts[0].length<2)ts=[norm(D.games[best].n)];
    // '배그', '마크'처럼 줄임말로 찾으면 정식 이름으로도 찾는다
    if (best >= 0) INDEX[best].forEach(function (n) { if (n.length > 3 && ts.indexOf(n) < 0) ts.push(n); });
    grac.data.key.forEach(function (k, i) {
      var p = Math.max.apply(null, ts.map(function (t) { return k === t ? 3 : k.indexOf(t) === 0 ? 2 : k.indexOf(t) > 0 ? 1 : 0; }));
      if (!p) return;
      if (!by[k]) { by[k] = { p: p, at: [] }; out.push(by[k]); }
      by[k].at.push(i);
    });
    return out.sort(function (a, b) { return b.p - a.p || b.at.length - a.at.length || a.at[0] - b.at[0]; });
  }
  function gracShow(term) {
    if (grac.term !== term) { grac.term = term; grac.more = 5; }
    var g = gracGroups(term), R = grac.data.rows, a = who();
    if (!g.length) {
      gracBox('<p class="empty">국내 등급 기록에서는 이 이름을 찾지 못했어요. 로블록스나 브롤스타즈처럼 구글·애플이 직접 등급을 매긴 게임은 여기에 나오지 않아요. 설치 화면에 적힌 등급을 확인하세요. ' + GRAC_LINK + '</p>');
      return;
    }
    gracBox('<p class="p">게임물관리위원회 기록에서 이름이 비슷한 게임 ' + g.length + '개를 찾았어요. 이름이 같아도 다른 게임일 수 있으니 회사와 기종을 확인하세요.</p><ul class="glist">' +
      g.slice(0, grac.more).map(function (x) {
        var rs = {}, first = R[x.at[0]];
        x.at.forEach(function (i) { rs[R[i][1]] = 1; });
        var ks = Object.keys(rs).map(Number).sort(), okN = x.at.filter(function (i) { return GA[R[i][1]] <= a.need; }).length;
        var say = ks.includes(3) && a.need>=18 && school!=='no' ? '청불 · 재학 여부 확인' : ks.length>1 ? '버전별 확인' : okN === x.at.length ? a.crit + ' 통과' : okN ? '버전마다 달라요' : a.crit + '보다 높음';
        return '<li><details data-rows="' + x.at.join(',') + '"><summary><span><b>' + esc(first[0]) + '</b><small>' + esc([GP[first[2]], first[3] + '년', grac.data.ent[first[4]]].join(' · ')) + (x.at.length > 1 ? ' 외 ' + (x.at.length - 1) + '건' : '') + '</small></span>' +
          '<span class="gsay">' + ks.map(function (k) { return '<span class="rate ' + ['', '', 'g-warn', 'g-block'][k] + '">' + GR[k] + '</span>'; }).join('') + '<small>' + esc(say) + '</small></span></summary><div class="gbody"></div></details></li>';
      }).join('') + '</ul>' + (g.length > grac.more ? '<p class="more"><button type="button" class="linklike" data-gmore>' + (g.length - grac.more > 50 ? '50' : '나머지 ' + (g.length - grac.more)) + '개 더 보기</button></p>' : ''));
  }
  function gracOpen(el) {
    var body = el.querySelector('.gbody'), at = el.getAttribute('data-rows').split(',').map(Number), J = grac.data, S = J.shard;
    if (body.innerHTML) return;
    var table = '<ul class="grecs">' + at.slice(0, 12).map(function (i) {
      var r = J.rows[i];
      return '<li><span class="rate ' + ['', '', 'g-warn', 'g-block'][r[1]] + '">' + GR[r[1]] + '</span> ' + esc([GP[r[2]], r[3] + '년', J.ent[r[4]], J.genre[r[5]], J.desc[r[6]]].filter(Boolean).join(' · ')) + '</li>';
    }).join('') + '</ul>' + (at.length > 12 ? '<p class="p">기록 ' + at.length + '건 중 최근 12건이에요.</p>' : '');
    body.innerHTML = '<p class="p">게임 설명을 불러오고 있어요…</p>' + table;
    var k = Math.floor(at[0] / S);
    (grac.shard[k] || (grac.shard[k] = getJSON(k + '.json'))).then(function (rows) {
      var d = rows[at[0] % S];
      body.innerHTML = '<p>' + esc(d[0] || '등록된 게임 설명이 없어요.') + '</p>' + table + '<p class="p">가장 최근 기록: ' + esc(d[2] + (d[1] ? ', ' + d[1] : '')) + '. 출처: 게임물관리위원회</p>';
    }, function () { grac.shard[k] = null; body.innerHTML = '<p class="p">게임 설명을 불러오지 못했어요. 등급 기록만 보여 드려요.</p>' + table; });
  }

  // ---- 기다리는 게임 ----
  function waits() { return (load('gg-wait') || '').split('|').map(function (s) { return D.games.filter(function (g) { return g.s === s; })[0]; }).filter(Boolean); }
  function toggleWait(g) {
    var l = waits().map(function (x) { return x.s; }), i = l.indexOf(g.s);
    if (i >= 0) l.splice(i, 1); else l.push(g.s);
    return save('gg-wait', l.join('|'));
  }
  function drawWait() {
    var w = waits(), box = $('wait');
    box.hidden = !w.length;
    if (!w.length) { box.innerHTML = ''; return; }
    w.sort(function (a, b) { return openAge(a) - openAge(b); });
    box.innerHTML = '<div class="hd"><h2>기다리는 게임 ' + w.length + '개</h2><p>이 기기에 저장돼 있어요</p></div><ul class="wlist">' + w.map(function (g) {
      var n = openAge(g), txt, sub = '';
      if(n<0 || n===18 || n===0)txt=verdictText(g); else if (state.birth) { var d = turns(n); sub = until(d); txt = sub ? ymd(d) : '이제 할 수 있어요'; } else txt = '만 ' + n + '세 생일부터';
      return '<li><button type="button" class="wn" data-gi="' + g.i + '"><span class="im">' + art(g) + '</span><span><b>' + esc(g.n) + '</b><small>' + esc(txt) + (sub ? ', ' + esc(sub) : '') + '</small></span></button>' +
        '<button type="button" class="x2" data-unwait="' + g.i + '" aria-label="' + esc(g.n) + ' 목록에서 빼기">×</button></li>';
    }).join('') + '</ul>' + (state.birth ? '' : '<p class="p"><button type="button" class="linklike" data-askbirth>아이 생일을 넣으면 정확한 날짜를 볼 수 있어요</button></p>');
  }
  function ics(g) {
    if(!state.birth || openAge(g)<=0 || classify(g,who().need).lane!=='block')return;
    function f(d) { return d.getFullYear() + ('0' + (d.getMonth() + 1)).slice(-2) + ('0' + d.getDate()).slice(-2); }
    var d = turns(openAge(g)), e = new Date(d.getFullYear(), d.getMonth(), d.getDate() + 1);
    var body = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//game-grade-check//KO', 'BEGIN:VEVENT', 'UID:' + g.i + '-' + f(d) + '@game-grade-check', 'DTSTAMP:' + f(today()) + 'T000000Z',
      'DTSTART;VALUE=DATE:' + f(d), 'DTEND;VALUE=DATE:' + f(e), 'SUMMARY:' + g.n.replace(/([,;\\])/g, '\\$1') + ' 등급 재확인', 'URL:' + D.site + '/g/' + encodeURIComponent(g.s) + '.html', 'END:VEVENT', 'END:VCALENDAR', ''].join('\r\n');
    var a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([body], { type: 'text/calendar;charset=utf-8' }));
    a.download = 'game-day.ics';
    (dlg.open?dlg:document.body).appendChild(a); a.click(); a.remove();
    setTimeout(function () { URL.revokeObjectURL(a.href); }, 5000);
  }

  // ---- 보낼 말 ----
  function replyText(g, res, alts) {
    var names = alts.slice(0, 2).map(function (i) { return '「' + D.games[i].n + '」'; }).join(', '), n = openAge(g);
    const t='「'+(selected(g).id && evidence(g)?evidence(g).gt:g.n)+'」 '+(devices[selected(g).device]||'')+' 등급을 찾아봤어. ';
    const more=names?' 그동안 '+names+' 어때?':'';
    if(example)return t+(known(g)?known(g)+' 등급이야. ':'')+'아직 나이를 고르지 않았어. 설치하기 전에 같이 확인하자.';
    if(res.code==='school')return t+(school==='yes'?'고등학교에 다니는 동안엔 이용할 수 없어.':'고등학교 재학 여부도 확인해야 해.')+more;
    if(res.lane==='check')return t+'기기와 버전에 따라 다를 수 있으니 설치 화면을 같이 보자.';
    if(n===18 && res.lane==='block')return t+'만 18세 이상이고 고등학교에 다니지 않아야 이용할 수 있어.'+more;
    if(res.lane==='pass')return t+known(g)+' 등급이라 네 나이에 맞아. 설치 전에 결제와 채팅 설정도 같이 보자.';
    return t+'만 '+n+'세 생일부터 기준에 맞아.'+more;
  }
  function kid() { return !state.birth && state.age === 'all' ? '어린아이' : who().label.replace(/^(\d)/, '만 $1').replace(' 이상', '') + ' 아이'; }
  function askGame(g) {
    return kid() + '가 「' + g.n + '」 게임을 하고 싶어 해. 한국 이용등급과 그 등급을 받은 이유, 게임 안에서 돈을 쓰게 되는 부분과 확률형 아이템, 모르는 사람과 채팅할 수 있는지를 출처와 함께 알려 줘. 이 나이에 맞지 않으면 비슷한 게임 3개를 한국 이용등급과 같이 추천해 줘.';
  }
  function askAgain() {
    return kid() + '가 할 게임을 찾고 있어. ' + Q[state.q].text + ' 한국 이용등급이 아이 나이에 맞는 게임만 고르고, 게임마다 이용등급, 결제와 채팅이 있는지, 확인한 출처를 함께 적어 줘.';
  }
  function copy(btn, text) {
    function done(ok) {
      var old = btn.getAttribute('data-t') || btn.textContent;
      btn.setAttribute('data-t', old);
      btn.textContent = ok ? '복사했어요' : '글을 길게 눌러 복사하세요';
      setTimeout(function () { btn.textContent = old; }, 2200);
    }
    if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(text).then(function () { done(true); }, function () { done(false); });
    else done(false);
  }

  // ---- 그리기 ----
  function arrows(row) {
    var b = all('[data-mv]', row.parentNode);
    // 한 줄에 다 보이면 넘기기·모두 보기 단추가 필요 없다
    var ar = row.parentNode.querySelector('.ar'), full = row.scrollWidth > row.clientWidth + 5 || row.parentNode.classList.contains('open');
    if (ar) ar.classList.toggle('few', !full);
    b[0].disabled = row.scrollLeft < 5;
    b[1].disabled = row.scrollLeft + row.clientWidth > row.scrollWidth - 5;
  }
  function wire() {
    all('.row').forEach(function (r) {
      if (!r.wired) { r.wired = 1; r.addEventListener('scroll', function () { arrows(r); }, { passive: true }); }
      arrows(r);
    });
  }
  // 홈 아래쪽 '버전마다 등급이 다른 게임' 줄도 고른 나이에 맞춘다
  function mixed(need) {
    all('.lane[data-lane="mixed"] .card').forEach(function (li) {
      const g=D.games[+li.querySelector('[data-gi]').dataset.gi], res=classify(g,need);
      li.className='card '+res.lane;
      li.querySelector('.bd').textContent=badge(g,need);
      li.querySelector('small:last-child').textContent=note(g,res);
    });
  }
  function clearFind() { state.term = ''; $('find').value = ''; render(); $('find').focus(); }
  function render(first) {
    var q = Q[state.q], a = who();
    $('v-age').textContent = (example?'예시 ':'')+a.label;
    $('years').value=state.birth||state.age==='all'?'':state.age;
    spotlight();
    $('insight').hidden=!!state.term;
    $('insight').textContent='응답 6개 중 '+q.adultAnswers+'개에 청불 게임 포함 · GRAC 최고 등급 기준 · '+D.week+' 주';
    $('v-q').textContent = q.short;
    $('seg-q').title=q.text;
    $('q-text').textContent = q.text;
    $('q-genrank').href = D.genrankBase + '/q/' + encodeURIComponent(q.slug);
    all('[data-age]').forEach(function (b) { if (b.tagName === 'BUTTON') b.setAttribute('aria-pressed', String(!state.birth && b.getAttribute('data-age') === state.age)); });
    all('[data-q]').forEach(function (b) {
      var on = b.getAttribute('data-q') === state.q;
      if (b.tagName === 'BUTTON') b.setAttribute('aria-pressed', String(on));
      else if (on) b.setAttribute('aria-current', 'true');
      else b.removeAttribute('aria-current');
    });
    var qline = document.querySelector('.qline');
    qline.hidden = !!state.term;
    $('lanes').innerHTML = state.term ? searchHTML(state.term) : lanesHTML(state.q);
    if (state.term) gracSearch(state.term);
    document.querySelector('.exs').hidden = $('again').hidden = !!state.term;
    $('again-t').textContent = askAgain();
    all('[data-ex]').forEach(function (b) { b.setAttribute('aria-pressed', String(state.ex.indexOf(b.getAttribute('data-ex')) >= 0)); });
    drawWait();
    mixed(a.need);
    wire();
    if (first) return;
    var h = $('lanes').querySelector('h2, .empty');
    $('say').textContent = h ? h.textContent : '';
    if (MODE !== 'mini' && window.history.replaceState) {
      var p = new URLSearchParams(location.search);
      if (MODE === 'home') p.set('q', state.q);
      if (state.birth||example) p.delete('age'); else p.set('age', state.age);
      if (state.term) p.set('find', state.term); else p.delete('find');
      if (state.ex.length) p.set('ex', state.ex.join(',')); else p.delete('ex');
      p.delete('game');
      try { history.replaceState(null, '', location.pathname + '?' + p + location.hash); } catch (e) { /* file:// */ }
    }
  }
  function pickQuestion(slug, href) {
    if (MODE === 'q' && slug !== state.q) {
      location.href = href + (state.birth||example?'':'?age='+encodeURIComponent(state.age));
      return;
    }
    state.q = slug; state.term = ''; $('find').value = '';
    render();
  }

  // ---- 생일 고르기 ----
  function drawBirth() {
    var box = document.querySelector('[data-birth]'), b = state.birth.split('-'), y = today().getFullYear();
    function sel(name, unit, from, to, v) {
      var o = '<option value="">' + unit + '</option>';
      for (var i = from; from < to ? i <= to : i >= to; i += from < to ? 1 : -1) o += '<option' + (+v === i ? ' selected' : '') + ' value="' + i + '">' + i + unit + '</option>';
      return '<select data-b="' + name + '" aria-label="태어난 ' + unit + '">' + o + '</select>';
    }
    box.innerHTML = sel('y', '년', y, y - 19, b[0]) + sel('m', '월', 1, 12, b[1]) + sel('d', '일', 1, 31, b[2]) + '<p class="berr" role="alert"></p>' +
      (state.birth ? '<button type="button" class="linklike" data-nobirth>생일 지우기</button>' : '');
  }
  function resumeGame(){if(dlg.back && dlg.gi!==undefined){dlg.back=0;show(dlg.gi);}}
  function onBirth() {
    var v = {};
    all('[data-b]').forEach(function (s) { v[s.getAttribute('data-b')] = s.value; });
    if (!v.y || !v.m || !v.d) return;
    var b = v.y + '-' + ('0' + v.m).slice(-2) + '-' + ('0' + v.d).slice(-2);
    if (!parse(b)) { document.querySelector('.berr').textContent = '없는 날짜이거나 아직 오지 않은 날짜예요. 다시 골라 주세요.'; return; }
    example=false; school=''; state.birth = b;
    save('gg-birth', b);
    pop(); drawBirth(); render(); $('seg-age').focus();
    if (dlg.gi !== undefined && dlg.back) { dlg.back = 0; show(dlg.gi); }
  }

  // ---- 고르기 창 ----
  function pop(k) {
    ['age', 'q'].forEach(function (c) {
      var open = c === k && $('pop-' + c).hidden;
      $('pop-' + c).hidden = !open;
      $('seg-' + c).setAttribute('aria-expanded', String(open));
      if (open) {
        var on = $('pop-' + c).querySelector('[aria-pressed="true"],[aria-current]');
        if (on) on.focus({ preventScroll: c === 'age' });
      }
    });
  }
  $('seg-age').addEventListener('click', function () { pop('age'); });
  $('seg-q').addEventListener('click', function () { pop('q'); });

  // ---- 게임 상세 ----
  var dlg = $('dlg');
  function why(g, res, crit) {
    switch (res.code) {
      case 'ok':case 'over':return (g.hr?g.hs:deviceTitle(g))+' · '+known(g)+'. 설치 화면과 같은 버전인지 확인하세요.';
      case 'school':return '나이만으로 청소년이용불가 게임을 허용할 수 없어요.';
      case 'version':return '등급이 다르거나 자료가 없는 경우 다른 판의 등급을 대신 적용하지 않아요.';
      case 'similar': return '같은 제목은 없고 비슷한 제목 「' + g.gt + '」(' + g.gr + ')만 있어요. 같은 게임인지 확인하세요.';
      default: return '국내 등급을 확인하지 못했어요. 설치 화면에서 직접 확인하세요.';
    }
  }
  function family(x) { return /mobile/.test(x) ? 'm' : /console/.test(x) ? 'c' : /pc-|indie/.test(x) ? 'p' : ''; }
  function gameFamily(g) { return /모바일/.test(g.gplat) ? 'm' : /비디오/.test(g.gplat) ? 'c' : /PC|온라인/.test(g.gplat) ? 'p' : ''; }
  function alternatives(gi, need) {
    // 고른 질문에 이 게임이 없으면(이름으로 찾은 경우) 이 게임이 가장 많이 추천된 질문에서 찾는다
    var has = function (s) { var p = (D.qgames[s] || []).filter(function (x) { return x[0] === gi; })[0]; return p ? p[1] : 0; };
    var here = has(state.q) > 0, slug = state.q;
    if (!here) slug = Object.keys(D.qgames).filter(has).sort(function (a, b) { return has(b) - has(a); })[0] || state.q;
    const current=D.games[gi],device=selected(current).device;
    function eligible(x){return current.group!==x.group && !excluded(x) && (device<0 || selected(x).device===device || selected(x).device<0 && rowsFor(x).some(r=>r.device===device));}
    var same = lanesOf(slug, need).pass.filter(function(it){return eligible(D.games[it.gi]);});
    if (same.length) return { from: here ? '같은 질문에서' : '「' + Q[slug].text + '」에서', list: same.slice(0, 3).map(function (it) { return it.gi; }) };
    var f = family(state.q), list = [];
    D.games.forEach(function (g, i) { if (eligible(g) && classify(g, need).lane === 'pass') list.push(i); });
    list.sort(function (a, b) {
      var A = D.games[a], B = D.games[b];
      return (gameFamily(B) === f) - (gameFamily(A) === f) || B.m - A.m || a - b;
    });
    return { from: '다른 질문에서', list: unique(list).slice(0, 3) };
  }
  function plat(p) { return p.replace('비디오 게임', '콘솔').replace('PC/온라인 게임', 'PC').replace('온라인 게임', 'PC 온라인').replace(' 게임', ''); }
  function fold(title, body) { return '<details class="fold"><summary>' + title + '</summary><div>' + body + '</div></details>'; }
  function show(gi) {
    dlg.back=0;
    var g = D.games[gi], a = who(), res = classify(g, a.need), n = openAge(g), h = '';
    var verdict=verdictText(g), left=state.birth && res.lane==='block' && n!==18 ? until(turns(n)) : '';
    const record=evidence(g);
    var inQ = (D.qgames[state.q] || []).filter(function (p) { return p[0] === gi; })[0];
    var alt = alternatives(gi, a.need), isAdult = known(g) === '청소년이용불가' && g.gv === 'exact';
    dlg.gi = gi;
    h += '<div class="im">' + art(g) + '<button type="button" class="x" data-close aria-label="닫기">×</button></div><div class="dt">';
    h += '<h2 id="dlg-h">' + esc(g.n) + '</h2><button class="editAge" type="button" data-edit-age>'+esc((example?'예시 ':'')+a.label)+' · 나이 변경</button>'+picker(g)+'<p role="status" class="vd ' + res.lane + '"><b>' + esc(verdict) + '</b>' + (left ? '<span class="left">' + esc(left) + '</span>' : '') + '</p>';
    h += '<p>' + esc(why(g, res, a.crit)) + (n === 18 ? ' 만 18세라도 고등학생이면 졸업한 뒤부터 할 수 있어요.' : '') + '</p>';
    if(example)h+='<p class="exampleNotice">예시 나이로 계산했어요. 위에서 실제 만 나이를 선택하세요.</p>';
    if(record && !g.hr)h+='<p class="evidence">'+esc([record.gt,record.gdate,record.gratno,record.en].join(' · '))+'</p>';
    h+='<div class="replybox"><b>아이에게 보낼 답장</b><p id="c-reply">'+esc(replyText(g,res,alt.list))+'</p><button class="answer" type="button" data-copy="c-reply">답장 복사</button>'+(navigator.share?' <button type="button" class="cbtn" data-share="c-reply">보내기</button>':'')+'</div>';
    if (res.lane === 'block') {
      var on = waits().indexOf(g) >= 0;
      h += '<div class="acts"><button type="button" data-wait="' + gi + '" aria-pressed="' + on + '">' + (on ? '기다리는 중' : '기다리는 목록에 넣기') + '</button>' +
        (state.birth ? '<button type="button" data-ics="' + gi + '">등급 재확인일 저장</button>' : '<button type="button" data-askbirth>생일 넣고 날짜 보기</button>') + '</div>';
    }
    h+='<dl>';
    if(record && g.hr)h+='<dt>스토어</dt><dd><a href="'+esc(g.hu)+'" target="_blank" rel="noopener">'+esc(g.hs+' · '+g.hr)+'</a></dd>';
    if(example)h+='<p class="exampleNotice">예시 나이로 계산했어요. 위에서 실제 만 나이를 선택하세요.</p>';
    if(record && !g.hr)h+='<dt>내용 표시</dt><dd>'+esc(record.gd.join(', ')||'없음')+'</dd>';
    h += '<dt>AI 추천</dt><dd>' + (inQ ? '이 질문에서 6곳 중 ' + inQ[1] + '곳' : 'AI 답변 168개 중 ' + g.m + '개에 나옴') + '</dd></dl>';
    if (g.w) {
      h += '<h3>AI는 이렇게 권했어요</h3><ul class="words">' + g.w.slice(0, 2).map(function (w) {
        var q = D.questions[w[1]];
        return '<li><p>' + esc(w[2]) + '</p><small><b>' + esc(w[0]) + '</b> <a href="' + D.genrankBase + '/q/' + encodeURIComponent(q.slug) + '" target="_blank" rel="noopener">「' + esc(q.text) + '」 답변 원문 ↗</a></small></li>';
      }).join('') + '</ul>';
      if (isAdult) h += '<p class="not"><b>빠뜨린 말</b> 국내 등급은 청소년이용불가' + ((record||g).gd.length ? ' (내용 표시: ' + esc((record||g).gd.join(', ')) + ')' : '') + '</p>';
    }
    if (res.lane !== 'pass' && alt.list.length) {
      h += '<h3>대신 할 만한 게임</h3><p class="alt-src">' + esc(alt.from) + ' AI가 추천한 게임 중 ' + esc(passed(a)) + '.</p><div class="alts">' +
        alt.list.map(function (i) {
          var x = D.games[i];
          return '<button type="button" data-gi="' + i + '"><span class="im">' + art(x) + '</span><b>' + esc(x.n) + '</b><small>' + RATE[known(x)] + '</small></button>';
        }).join('') + '</div>';
    }
    h += fold('AI에게 다시 물어볼 말', '<p class="copy" id="c-ask">' + esc(askGame(g)) + '</p><button type="button" class="cbtn" data-copy="c-ask">질문 복사</button>');
    h += fold('설치하기 전에 부모가 확인할 것', '<ul class="bul"><li>결제할 때마다 비밀번호를 입력하도록 설정했나요?</li><li>모르는 사람의 채팅과 친구 요청을 막을 수 있나요?</li><li>확률형 아이템이나 광고가 있나요?</li><li>하루에 얼마나 할지 아이와 정했나요?</li></ul>');
    h += '<a class="cta" href="' + esc(pageUrl(g)) + '"' + (MODE === 'mini' ? ' target="_blank" rel="noopener">GenRank에서 AI 추천 기록 보기 ↗' : '>이 게임 자세히 보기') + '</a>';
    h += '<p class="credit">' + (MODE === 'mini' ? '' : '<a href="' + esc(entUrl(g)) + '" target="_blank" rel="noopener">GenRank 추천 기록 ↗</a> ') + '측정 주 ' + D.week +
      (g.img ? ' · 이미지 <a href="https://rawg.io/games/' + esc(g.rs) + '" target="_blank" rel="noopener">RAWG ↗</a>' : '') + '</p></div>';
    dlg.innerHTML = h;
    if (!dlg.open) dlg.showModal();
    dlg.scrollTop = 0;
  }
  function askBirth() {
    if (dlg.open) { dlg.back = 1; dlg.close(); }
    $('seg-age').scrollIntoView({block:'center'});
    if (window.GG_TAB) window.GG_TAB('check');
    if ($('pop-age').hidden) pop('age');
    $('dates').open=true; $('pop-age').querySelector('[data-b]').focus();
  }

  // ---- 이벤트 ----
  document.addEventListener('click', function (e) {
    var t = e.target, el;
    if((el=t.closest('[data-device]'))){
      const g=D.games[+el.closest('[data-pick]').dataset.pick];
      choices.set(g.i,{device:+el.dataset.device,id:''});
      redrawChoice(g,'[data-device="'+el.dataset.device+'"]');return;
    }
    if(t.closest('[data-edit-age]')){dlg.back=1;dlg.close();$('seg-age').scrollIntoView({block:'center'});pop('age');$('years').focus();return;}
    if ((el = t.closest('[data-askbirth]'))) { askBirth(); return; }
    if (t === dlg || t.closest('[data-close]')) { dlg.close(); return; }
    if (!t.closest('.pill') && all('.pop').some(function (p) { return !p.hidden; })) {
      dlg.back=0;
      pop();
      if (matchMedia('(max-width:760px)').matches) { e.preventDefault(); return; }   // 어두운 바탕을 누른 것
    }
    var menu = document.querySelector('.menu[open]');
    if (menu && !t.closest('.menu')) menu.open = false;
    if (e.ctrlKey || e.metaKey || e.shiftKey) return;
    if ((el = t.closest('[data-unwait]'))) { toggleWait(D.games[+el.getAttribute('data-unwait')]); drawWait(); return; }
    if ((el = t.closest('[data-wait]'))) {
      if (!toggleWait(D.games[+el.getAttribute('data-wait')])) { el.textContent = '이 브라우저에는 저장할 수 없어요'; return; }
      var on = el.getAttribute('aria-pressed') !== 'true';
      el.setAttribute('aria-pressed', String(on));
      el.textContent = on ? '기다리는 중' : '기다리는 목록에 넣기';
      drawWait(); return;
    }
    if ((el = t.closest('[data-ics]'))) { ics(D.games[+el.getAttribute('data-ics')]); return; }
    if ((el = t.closest('[data-copy]'))) { copy(el, $(el.getAttribute('data-copy')).textContent); return; }
    if ((el = t.closest('[data-share]'))) { navigator.share({ text: $(el.getAttribute('data-share')).textContent }).catch(function () { /* 취소 */ }); return; }
    if ((el = t.closest('[data-ex]'))) {
      var x = el.getAttribute('data-ex'), k = state.ex.indexOf(x);
      if (k >= 0) state.ex.splice(k, 1); else state.ex.push(x);
      render(); return;
    }
    if (t.closest('[data-nobirth]')) { school='';example=true;state.age=initialAge;save('gg-age','');state.birth = ''; save('gg-birth', ''); drawBirth(); render(); return; }
    if (t.closest('[data-retry]')) { gracSearch(state.term); return; }
    if (t.closest('[data-gmore]')) { var seen = grac.more; grac.more += 50; gracShow(state.term); var nx = all('#grac summary')[seen]; if (nx) nx.focus(); return; }
    if ((el = t.closest('[data-gi]'))) { e.preventDefault(); show(+el.getAttribute('data-gi')); return; }
    if ((el = t.closest('button[data-age]'))) {
      example=false;school='';state.age = el.getAttribute('data-age');
      state.birth = ''; save('gg-birth', ''); drawBirth(); save('gg-age', state.age);
      pop(); $('seg-age').focus(); render();resumeGame();return; }
    if ((el = t.closest('[data-q]'))) {
      e.preventDefault();
      if (el.closest('.pop')) { pop(); $('seg-q').focus(); }
      if (window.GG_TAB) window.GG_TAB('check');
      pickQuestion(el.getAttribute('data-q'), el.getAttribute('href'));
      return;
    }
    if ((el = t.closest('[data-mv]'))) {
      var row = el.closest('.lane').querySelector('.row');
      row.scrollBy({ left: +el.getAttribute('data-mv') * row.clientWidth * 0.85, behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
      return;
    }
    if ((el = t.closest('[data-all]'))) {
      var open = el.closest('.lane').classList.toggle('open');
      el.setAttribute('aria-expanded', String(open));
      el.textContent = open ? '접기' : '모두 보기';
      return;
    }
    if (t.closest('[data-clear]')) {clearTimeout(typing); clearFind(); return; }
    if (t.closest('#go')) {clearTimeout(typing);state.term=$('find').value.trim();render();$('app').scrollIntoView();}
  });
  document.addEventListener('keydown', function (e) {
    if (e.key==='Tab'){
      const panel=document.querySelector('.pill .pop:not([hidden])');
      if(panel){
        const controls=all('button,select,summary,a[href]',panel).filter(x=>x.getClientRects().length);
        const edge=e.shiftKey?controls[0]:controls.at(-1);
        if(document.activeElement===edge){e.preventDefault();(e.shiftKey?controls.at(-1):controls[0]).focus();}
      }
    }
    if (e.key !== 'Escape') return;
    dlg.back=0;
    ['age', 'q'].forEach(function (c) { if (!$('pop-' + c).hidden) { pop(); $('seg-' + c).focus(); } });
    var menu = document.querySelector('.menu[open]');
    if (menu) { menu.open = false; menu.querySelector('summary').focus(); }
  });
  $('find').addEventListener('keydown', function (e) {
    if (e.key === 'Enter' && !e.isComposing) { e.target.blur(); $('app').scrollIntoView({ behavior: 'smooth' }); }
  });
  document.addEventListener('change', function (e) { if (e.target.closest('[data-birth]')) onBirth(); });
  document.addEventListener('toggle', function (e) { if (e.target.open && e.target.matches && e.target.matches('[data-rows]')) gracOpen(e.target); }, true);
  dlg.addEventListener('close', function () { var p = new URLSearchParams(location.search); if (p.has('game') && MODE !== 'mini') { p.delete('game'); try { history.replaceState(null, '', location.pathname + '?' + p); } catch (e) { /* file:// */ } } });
  $('find').addEventListener('focus', function () { pop(); });
  var typing;
  $('find').addEventListener('input', function (e) {
    clearTimeout(typing);
    typing = setTimeout(function () { state.term = e.target.value.trim(); render(); }, 180);
  });
  window.addEventListener('resize', function () { all('.row').forEach(arrows); });

  // ---- 처음 상태: 주소의 나이·질문 ----
  if (MODE !== 'mini') {
    var sp = new URLSearchParams(location.search), qa = sp.get('age'), qq = sp.get('q');

    if (!AGE[qa]) { qa = load('gg-age'); }
    try {localStorage.removeItem('gg-birth');}catch(e){}
    var sb = load('gg-birth');
    example=!(AGE[qa]||parse(sb));
    if (!AGE[sp.get('age')] && parse(sb)) { state.birth = sb; }
    var ex = (sp.get('ex') || '').split(',').filter(x=>all('[data-ex]').some(b=>b.dataset.ex===x));
    if (ex.length) { state.ex = ex; }
    var ft = (sp.get('find') || '').trim().slice(0, 60);
    if (ft) { state.term = ft; $('find').value = ft; }
    if (qa && AGE[qa] && qa !== state.age) { state.age = qa; }
    if (MODE === 'home' && qq && Q[qq] && qq !== state.q) { state.q = qq; }
    render(true);
    var gs = sp.get('game'), gg = gs && D.games.filter(function (g) { return g.s === gs; })[0];
    if (gg) show(gg.i);
  }
  if(MODE==='mini')render(true);
  drawBirth();
  if(state.birth)$('dates').open=true;
  drawWait();
  wire();
  // 새 측정 주가 지났으면 알린다 (GenRank는 매주 일요일에 새로 측정한다)
  if (new Date() - new Date(D.week + 'T00:00:00+09:00') > 14 * 864e5) {
    all('.source-note').forEach(function (n) { n.insertAdjacentHTML('beforeend', ' <b>이 화면은 ' + D.week + ' 주에 측정한 답변입니다. 그 뒤에 바뀐 추천은 질문 옆 GenRank 링크에서 볼 수 있습니다.</b>'); });
  }

  // ---- 미니앱 탭 ----
  const miniSearch=document.querySelector('.docsearch');
  if(miniSearch)miniSearch.oninput=()=>all('.qpick').forEach(b=>b.hidden=!norm(b.textContent).includes(norm(miniSearch.value)));
  var tabs = all('[role="tab"]');
  if (tabs.length) {
    window.GG_TAB = function (name) {
      tabs.forEach(function (t) {
        var on = t.getAttribute('data-tab') === name;
        t.setAttribute('aria-selected', String(on));
        t.tabIndex = on ? 0 : -1;
        $('panel-' + t.getAttribute('data-tab')).hidden = !on;
      });
      window.scrollTo(0, 0);
      wire();
    };
    tabs.forEach(function (t, i) {
      t.addEventListener('click', function () { window.GG_TAB(t.getAttribute('data-tab')); });
      t.addEventListener('keydown', function (e) {
        var d = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0;
        if (!d) return;
        var n = tabs[(i + d + tabs.length) % tabs.length];
        window.GG_TAB(n.getAttribute('data-tab'));
        n.focus();
      });
    });
    document.addEventListener('click', function (e) {
      var g = e.target.closest('[data-goto-tab]');
      if (g) window.GG_TAB(g.getAttribute('data-goto-tab'));
    });
  }
})();
