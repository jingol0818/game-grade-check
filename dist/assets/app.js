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

  var MODE = APP.getAttribute('data-mode');
  var GRAC_AGE = { '전체이용가': 0, '12세이용가': 12, '15세이용가': 15, '청소년이용불가': 18 };
  var APPLE_AGE = { '전체': 0, '4+': 0, '9+': 9, '12+': 12, '13+': 13, '15+': 15, '16+': 16, '17+': 17, '18+': 18, '19+': 18 };
  var RATE = { '전체이용가': '전체', '12세이용가': '12세', '15세이용가': '15세', '청소년이용불가': '청불' };
  var LANES = ['pass', 'block', 'check'];
  var NOTE = { pass: '', block: '등급이 고른 나이보다 높아요', check: '국내 등급을 찾지 못했거나 두 등급이 엇갈려요' };
  var AGE = {}, Q = {};
  D.ages.forEach(function (a) { AGE[a.key] = a; });
  D.questions.forEach(function (q) { Q[q.slug] = q; });
  var FACT = document.querySelector('.fact').outerHTML;
  var state = { q: APP.getAttribute('data-question'), age: APP.getAttribute('data-age'), term: '' };

  // ---- 판정 ----
  function classify(g, need) {
    if (g.gv === 'exact') {
      var a = GRAC_AGE[g.gr];
      if (a === undefined) return { lane: 'check', code: 'unknown' };
      if (a > need) return { lane: 'block', code: 'grac' };
      if (g.ar && APPLE_AGE[g.ar] > need) return { lane: 'check', code: 'apple' };
      return { lane: 'pass', code: 'ok' };
    }
    if (g.gv === 'similar') return { lane: 'check', code: 'similar' };
    if (g.ar) return APPLE_AGE[g.ar] > need ? { lane: 'block', code: 'appleonly' } : { lane: 'check', code: 'noneapple' };
    return { lane: 'check', code: 'none' };
  }
  function lanesOf(slug, need) {
    var out = { pass: [], block: [], check: [] };
    (D.qgames[slug] || []).forEach(function (p) {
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
    if (g.gv === 'exact') return RATE[g.gr];
    if (g.gv === 'none' && g.ar && APPLE_AGE[g.ar] > need) return 'iOS ' + g.ar;
    return '미확인';
  }
  function note(g, res) {
    if (g.gx) return '버전마다 ' + g.gx;
    if (res.code === 'apple') return 'App Store 표시는 ' + g.ar;
    if (g.gv === 'exact') return g.gd.length ? g.gd.join(' · ') : '내용 표시 없음';
    if (g.gv === 'similar') return '유사한 제목만 있음';
    return '국내 등급 못 찾음' + (g.ar && res.code === 'noneapple' ? ' · App Store ' + g.ar : '');
  }
  function entUrl(g) { return D.genrankBase + '/e/' + encodeURIComponent(g.s); }
  function card(gi, count, res, need) {
    var g = D.games[gi];
    return '<li class="card ' + res.lane + '"><a href="' + esc(entUrl(g)) + '" data-gi="' + gi + '" target="_blank" rel="noopener">' +
      '<span class="im">' + art(g) + '<span class="bd">' + esc(badge(g, need)) + '</span></span>' +
      '<b>' + esc(g.n) + '</b><small>' + esc(count) + '</small><small>' + esc(note(g, res)) + '</small></a></li>';
  }
  function section(cls, title, txt, cards) {
    return '<section class="lane" data-lane="' + cls + '"><div class="hd"><h2>' + esc(title) + '</h2>' + (txt ? '<p>' + esc(txt) + '</p>' : '') +
      '<div class="ar"><button type="button" class="all" data-all aria-expanded="false">모두 보기</button>' +
      '<button type="button" data-mv="-1" aria-label="이전 게임">←</button><button type="button" data-mv="1" aria-label="다음 게임">→</button></div></div>' +
      '<ul class="row">' + cards + '</ul></section>';
  }
  function laneTitle(lane, age, n) {
    var t = lane === 'pass' ? AGE[age].title : lane === 'block' ? (age === 'all' ? '나이 제한이 있는 게임' : '아직 안 되는 게임') : '등급을 확인해야 하는 게임';
    return t + ' ' + n + '개';
  }
  function lanesHTML(slug, age) {
    var need = AGE[age].need, L = lanesOf(slug, need), h = '';
    LANES.forEach(function (lane) {
      if (L[lane].length) {
        h += section(lane, laneTitle(lane, age, L[lane].length), NOTE[lane], L[lane].map(function (it) {
          return card(it.gi, 'AI ' + it.m + '곳 추천', it.res, need);
        }).join(''));
      } else if (lane === 'pass') {
        h += '<p class="empty">이 질문에서 AI가 추천한 게임 중에는 ' + esc(AGE[age].label) + ' 기준을 통과한 게임이 없어요. 아래 게임을 누르면 다른 질문에서 찾은 대안이 나옵니다.</p>';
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
  function searchHTML(term, age) {
    var need = AGE[age].need, t = norm(term), hits = [], pts = {};
    if (t) INDEX.forEach(function (n, i) { if ((pts[i] = score(n, t))) hits.push(i); });
    if (!hits.length) {
      return '<p class="empty">‘' + esc(term) + '’은(는) AI가 추천한 게임 ' + D.games.length + '개에 없어요. ' +
        '<a href="https://www.grac.or.kr/" target="_blank" rel="noopener">게임물관리위원회에서 직접 찾아보기 ↗</a> <button type="button" class="linklike" data-clear>검색 지우기</button></p>';
    }
    hits.sort(function (a, b) { return pts[b] - pts[a] || D.games[b].m - D.games[a].m || a - b; });
    var rank = { pass: '해도 되는', block: '아직 안 되는', check: '확인할' }, c = { pass: 0, block: 0, check: 0 };
    var cards = hits.map(function (i) {
      var res = classify(D.games[i], need);
      c[res.lane]++;
      return card(i, 'AI 답변 ' + D.games[i].m + '번 등장', res, need);
    }).join('');
    var sum = LANES.filter(function (k) { return c[k]; }).map(function (k) { return rank[k] + ' 게임 ' + c[k] + '개'; }).join(', ');
    return section('find', '‘' + term + '’ 검색 결과 ' + hits.length + '개', AGE[age].crit + '으로 ' + sum, cards).replace('<div class="ar">', '<div class="ar"><button type="button" class="all" data-clear>검색 지우기</button>');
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
      li.className = 'card ' + classify(D.games[+li.querySelector('[data-gi]').getAttribute('data-gi')], need).lane;
    });
  }
  function clearFind() { state.term = ''; $('find').value = ''; render(); $('find').focus(); }
  function render(first) {
    var q = Q[state.q], a = AGE[state.age];
    $('v-age').textContent = a.label;
    $('v-q').textContent = q.text;
    $('q-text').textContent = q.text;
    $('q-genrank').href = D.genrankBase + '/q/' + encodeURIComponent(q.slug);
    all('[data-age]').forEach(function (b) { if (b.tagName === 'BUTTON') b.setAttribute('aria-pressed', String(b.getAttribute('data-age') === state.age)); });
    all('[data-q]').forEach(function (b) {
      var on = b.getAttribute('data-q') === state.q;
      if (b.tagName === 'BUTTON') b.setAttribute('aria-pressed', String(on));
      else if (on) b.setAttribute('aria-current', 'true');
      else b.removeAttribute('aria-current');
    });
    var qline = document.querySelector('.qline');
    qline.hidden = !!state.term;
    $('lanes').innerHTML = state.term ? searchHTML(state.term, state.age) : lanesHTML(state.q, state.age);
    mixed(a.need);
    wire();
    if (first) return;
    var h = $('lanes').querySelector('h2, .empty');
    $('say').textContent = h ? h.textContent : '';
    if (MODE !== 'mini' && window.history.replaceState) {
      var p = new URLSearchParams(location.search);
      if (MODE === 'home') p.set('q', state.q);
      p.set('age', state.age);
      if (state.term) p.set('find', state.term); else p.delete('find');
      try { history.replaceState(null, '', location.pathname + '?' + p + location.hash); } catch (e) { /* file:// */ }
    }
  }
  function pickQuestion(slug, href) {
    if (MODE === 'q' && slug !== state.q) {
      location.href = href + '?age=' + encodeURIComponent(state.age);
      return;
    }
    state.q = slug; state.term = ''; $('find').value = '';
    render();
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
      case 'ok': return '국내 등급이 ' + crit + ' 안에 있어요.' + (g.gx ? ' 버전마다 달라서 가장 높은 등급으로 봤습니다.' : '');
      case 'grac': return g.gx ? '버전마다 국내 등급이 달라서(' + g.gx + ') 가장 높은 등급으로 보면 ' + crit + '을 넘어요.' : '국내 등급이 ' + crit + '을 넘어요.';
      case 'appleonly': return '국내 등급은 찾지 못했고, App Store 등급이 ' + crit + '을 넘어요.';
      case 'apple': return '국내 등급은 기준 안이지만 App Store 등급은 ' + g.ar + '입니다. 두 등급이 달라요.';
      case 'similar': return '같은 제목이 없고 유사한 제목 「' + g.gt + '」(' + g.gr + ')만 있어요. 같은 게임인지 확인하세요.';
      case 'noneapple': return '국내 등급을 찾지 못했어요. App Store 등급은 ' + g.ar + '입니다.';
      default: return '국내 등급도 App Store 등급도 확인하지 못했어요. 설치 화면에서 직접 확인하세요.';
    }
  }
  function family(x) { return /mobile/.test(x) ? 'm' : /console/.test(x) ? 'c' : /pc-|indie/.test(x) ? 'p' : ''; }
  function gameFamily(g) { return g.ar || /모바일/.test(g.gplat) ? 'm' : /비디오/.test(g.gplat) ? 'c' : /PC|온라인/.test(g.gplat) ? 'p' : ''; }
  function alternatives(gi, need) {
    // 고른 질문에 이 게임이 없으면(이름으로 찾은 경우) 이 게임이 가장 많이 추천된 질문에서 찾는다
    var has = function (s) { var p = (D.qgames[s] || []).filter(function (x) { return x[0] === gi; })[0]; return p ? p[1] : 0; };
    var here = has(state.q) > 0, slug = state.q;
    if (!here) slug = Object.keys(D.qgames).filter(has).sort(function (a, b) { return has(b) - has(a); })[0] || state.q;
    var same = lanesOf(slug, need).pass.filter(function (it) { return it.gi !== gi; });
    if (same.length) return { from: here ? '같은 질문에서' : '「' + Q[slug].text + '」에서', list: same.slice(0, 3).map(function (it) { return it.gi; }) };
    var f = family(state.q), list = [];
    D.games.forEach(function (g, i) { if (i !== gi && classify(g, need).lane === 'pass') list.push(i); });
    list.sort(function (a, b) {
      var A = D.games[a], B = D.games[b];
      return (gameFamily(B) === f) - (gameFamily(A) === f) || B.m - A.m || a - b;
    });
    return { from: '다른 질문에서', list: list.slice(0, 3) };
  }
  function plat(p) { return p.replace('비디오 게임', '콘솔').replace('PC/온라인 게임', 'PC').replace('온라인 게임', 'PC 온라인').replace(' 게임', ''); }
  function show(gi) {
    var g = D.games[gi], a = AGE[state.age], res = classify(g, a.need), h = '';
    var verdict = { pass: '해도 돼요', block: '아직 안 돼요', check: '설치 전에 확인하세요' }[res.lane];
    var inQ = (D.qgames[state.q] || []).filter(function (p) { return p[0] === gi; })[0];
    h += '<div class="im">' + art(g) + '<button type="button" class="x" data-close aria-label="닫기">×</button></div><div class="dt">';
    h += '<h2 id="dlg-h">' + esc(g.n) + '</h2><p class="vd ' + res.lane + '"><b>' + verdict + '</b> ' + esc(why(g, res, a.crit)) + '</p><dl>';
    h += '<dt>국내 등급</dt><dd>' + (g.gv === 'exact' ? esc(g.gr) + '<small>' + esc([plat(g.gplat), g.gdate, g.gratno].filter(Boolean).join(' · ')) + '</small>' : g.gv === 'similar' ? '유사한 제목만 있음' : '찾지 못함') + '</dd>';
    if (g.gv === 'exact') h += '<dt>내용 표시</dt><dd>' + esc(g.gd.join(', ') || '없음') + '</dd>';
    h += '<dt>App Store</dt><dd>' + (g.ar ? (g.au ? '<a href="' + esc(g.au) + '" target="_blank" rel="noopener">' + esc(g.ar) + ' ↗</a>' : esc(g.ar)) : '미확인') + '</dd>';
    h += '<dt>AI 추천</dt><dd>' + (inQ ? '이 질문에서 6곳 중 ' + inQ[1] + '곳' : '질문 28개의 답변에서 ' + g.m + '번 등장') + '</dd></dl>';
    if (res.lane !== 'pass') {
      var alt = alternatives(gi, a.need);
      if (alt.list.length) {
        h += '<h3>대신 할 만한 게임</h3><p class="alt-src">' + esc(alt.from) + ' AI가 추천했고 ' + esc(a.crit) + '을 통과했어요.</p><div class="alts">' +
          alt.list.map(function (i) {
            var x = D.games[i];
            return '<button type="button" data-gi="' + i + '"><span class="im">' + art(x) + '</span><b>' + esc(x.n) + '</b><small>' + RATE[x.gr] + '</small></button>';
          }).join('') + '</div>';
      }
    }
    h += '<a class="cta" href="' + esc(entUrl(g)) + '" target="_blank" rel="noopener">GenRank에서 AI 추천 기록 보기 ↗</a>';
    if (g.img) h += '<p class="credit">게임 이미지: <a href="https://rawg.io/games/' + esc(g.rs) + '" target="_blank" rel="noopener">RAWG ↗</a></p>';
    h += '</div>';
    dlg.innerHTML = h;
    if (!dlg.open) dlg.showModal();
    dlg.scrollTop = 0;
  }

  // ---- 이벤트 ----
  document.addEventListener('click', function (e) {
    var t = e.target, el;
    if (t === dlg || t.closest('[data-close]')) { dlg.close(); return; }
    if (!t.closest('.pill') && all('.pop').some(function (p) { return !p.hidden; })) {
      pop();
      if (matchMedia('(max-width:760px)').matches) { e.preventDefault(); return; }   // 어두운 바탕을 누른 것
    }
    var menu = document.querySelector('.menu[open]');
    if (menu && !t.closest('.menu')) menu.open = false;
    if (e.ctrlKey || e.metaKey || e.shiftKey) return;
    if ((el = t.closest('[data-gi]'))) { e.preventDefault(); show(+el.getAttribute('data-gi')); return; }
    if ((el = t.closest('button[data-age]'))) {
      state.age = el.getAttribute('data-age');
      try { localStorage.setItem('gg-age', state.age); } catch (err) { /* 저장 불가 */ }
      pop(); $('seg-age').focus(); render(); return; }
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
      el.textContent = open ? '한 줄로' : '모두 보기';
      return;
    }
    if (t.closest('[data-clear]')) { clearFind(); return; }
    if (t.closest('#go')) $('app').scrollIntoView({ behavior: 'smooth' });
  });
  document.addEventListener('keydown', function (e) {
    if (e.key !== 'Escape') return;
    ['age', 'q'].forEach(function (c) { if (!$('pop-' + c).hidden) { pop(); $('seg-' + c).focus(); } });
    var menu = document.querySelector('.menu[open]');
    if (menu) { menu.open = false; menu.querySelector('summary').focus(); }
  });
  $('find').addEventListener('keydown', function (e) {
    if (e.key === 'Enter' && !e.isComposing) { e.target.blur(); $('app').scrollIntoView({ behavior: 'smooth' }); }
  });
  $('find').addEventListener('focus', function () { pop(); });
  $('find').addEventListener('input', function (e) { state.term = e.target.value.trim(); render(); });
  window.addEventListener('resize', function () { all('.row').forEach(arrows); });

  // ---- 처음 상태: 주소의 나이·질문 ----
  if (MODE !== 'mini') {
    var sp = new URLSearchParams(location.search), qa = sp.get('age'), qq = sp.get('q');
    var changed = false, saved = null;
    try { saved = localStorage.getItem('gg-age'); } catch (e) { /* 저장 불가 */ }
    if (!AGE[qa]) qa = saved;
    var ft = (sp.get('find') || '').trim().slice(0, 40);
    if (ft) { state.term = ft; $('find').value = ft; changed = true; }
    if (qa && AGE[qa] && qa !== state.age) { state.age = qa; changed = true; }
    if (MODE === 'home' && qq && Q[qq] && qq !== state.q) { state.q = qq; changed = true; }
    if (changed) render(true);
  }
  wire();

  // ---- 미니앱 탭 ----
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
