// Run from the repository root with Node + Playwright.
const {chromium}=require('playwright'), assert=require('node:assert/strict'),path=require('node:path'),{pathToFileURL}=require('node:url');
(async()=>{
const b=await chromium.launch(process.env.CHROME_PATH?{executablePath:process.env.CHROME_PATH}:{});
const errors=[];
try {
const p=await b.newPage({viewport:{width:390,height:844}});
p.setDefaultTimeout(4000);
p.on('pageerror',e=>{console.error(e);errors.push(e.message)});
await p.route('https://**/*',r=>r.abort());
const base=pathToFileURL(path.resolve('dist/index.html')).href;
const go=q=>p.goto(base+q);
const check=async(sel,re)=>assert.match(await p.innerText(sel),re);
const click=sel=>p.locator(sel).first().click();
const device=(id,n)=>click(id+' [data-device="'+n+'"]');
await go('?age=12');
await device('#spot',0);await check('#spot .vd',/15세/);
await click('#spot .answer');await check('#c-reply',/15세/);
await device('#dlg',2);await check('#c-reply',/12세이용가/);await check('#dlg .evidence',/2020/);
await device('#dlg',1);await check('#dlg .vd',/없어요/);assert.equal(await p.locator('#dlg .evidence').count(),0);
await device('#dlg',-1);await check('#dlg .vd',/선택/);
await click('[data-edit-age]');await p.selectOption('#years','15');await device('#dlg',0);await check('#dlg .vd',/맞아요/);
await click('[data-close]');console.log('OK device, reply, missing, age change');
await go('?age=18&find=배그');assert.equal(await p.locator('#lanes .lane .card').count(),2);
await click('#lanes .card a');await device('#dlg',0);await check('#dlg .vd',/재학 여부/);
await p.selectOption('[data-school]','yes');await check('#c-reply',/이용할 수 없어/);
await p.selectOption('[data-school]','no');await check('#dlg .vd',/맞아요/);
await device('#dlg',1);await check('#c-reply',/15세이용가/);console.log('OK age 18, school, aliases');
await go('?age=12&game=마인크래프트');await device('#dlg',0);await check('#dlg .vd',/버전/);
const vals=await p.locator('#dlg [data-cert] option').evaluateAll(opts=>opts.slice(1).map(o=>o.value));
assert(vals.length>1);
for(const v of vals){await p.selectOption('[data-cert]',v);assert((await p.innerText('#dlg .evidence')).includes(v))}
console.log('OK multiple certificates');
await go('?age=12');await click('#seg-age');await click('#dates summary');
for(const [k,v] of [['y','2012'],['m','2'],['d','29']])await p.selectOption('[data-b="'+k+'"]',v);
assert.equal(await p.evaluate(()=>sessionStorage.getItem('gg-birth')),'2012-02-29');
assert.equal(await p.evaluate(()=>localStorage.getItem('gg-birth')),null);
assert(!p.url().includes('2012'));
await device('#spot',0);await click('#spot .answer');
if(await p.locator('[data-ics]').count()){await check('#dlg .vd',/2027년 3월 1일/);const [dl]=await Promise.all([p.waitForEvent('download',{timeout:10000}),click('[data-ics]')]);assert.equal(dl.suggestedFilename(),'game-day.ics')}
console.log('OK birthday privacy, leap date');
await go('?age=12&find=롤');await p.waitForSelector('#grac details');await click('#grac summary');await p.waitForFunction(()=>document.querySelector('#grac .gbody').innerText.includes('최근 기록'));
await go('?age=12&find=없는게임xyz');await check('#lanes',/결과가 없어요/);console.log('OK local GRAC, empty results');
for(const width of [320,390,768,1280]){
await p.setViewportSize({width,height:844});
for(const f of ['index','questions','method','unsaid','mismatch','g/stardew-valley-2','q/pc-games-newcomers-ko']){
await p.goto(new URL(f+'.html',base).href);
assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth && document.body.innerText.includes('출처: GenRank.com')),width+' '+f);
if(f==='questions'||f==='unsaid'){await p.fill('.docsearch','없는단어1234');await check('[role=status]',/0개/)}
}}
await p.goto(pathToFileURL(path.resolve('miniapp-preview/index.html')).href);await p.waitForSelector('#app',{state:'attached'});
assert.deepEqual(errors,[]);console.log('OK 28 layouts, filters, mini, no JS errors');
}finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
