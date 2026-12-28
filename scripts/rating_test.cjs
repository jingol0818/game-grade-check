// Test production decision functions against all exported certificates without a browser.
const fs=require('node:fs'),assert=require('node:assert/strict');
global.window={};
require('../dist/data/game-guard.js');
const src=fs.readFileSync(__dirname+'/../src/app.js','utf8');
const data=window.GUARD_DATA;
const rules=src.slice(src.indexOf('  const choices'),src.indexOf('  function deviceTitle'));
const api=Function('GRAC_AGE','state','AGE',rules+';return {choices,classify,known,evidence,setSchool:v=>{school=v}}')(
 {'전체이용가':0,'12세이용가':12,'15세이용가':15,'청소년이용불가':18,...Object.fromEntries([3,7,12,15,16,17,18,19].map(n=>[n+'세 이상',n]))},{age:'12'},{});
let rows=0,cases=0;
for(const g of data.games){
  if(g.gx||g.series)assert.equal(api.classify(g,19).lane,'check',g.n);
  for(const device of [0,1,2]){
    const rec=(g.versions||[]).filter(r=>r.device===device);
    api.choices.set(g.i,{device,id:''});
    if(!rec.length&&!(g.hr&&device===1))assert.equal(api.classify(g,19).lane,'check',g.n);
    if(new Set(rec.map(r=>r.gr)).size>1)assert.equal(api.classify(g,19).lane,'check',g.n);
    for(const r of rec){
      rows++;api.choices.set(g.i,{device,id:r.gratno});
      assert.equal(api.known(g),r.gr,g.n);
      for(const school of ['','yes','no']){
        api.setSchool(school);
        for(let age=0;age<=19;age++){
          const adult=r.gr==='청소년이용불가',min=adult?18:parseInt(r.gr,10)||0;
          assert.equal(api.classify(g,age).lane,age<min?'block':adult&&school!=='no'?'check':'pass',g.n);
          cases++;
        }
      }
    }
  }
}
console.log('Validated',rows,'record links and',cases,'age / enrollment cases');
