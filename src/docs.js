'use strict';
const search=document.querySelector('.docsearch');
if(search){
  const status=document.createElement('p');
  status.setAttribute('role','status');
  search.after(status);
  const items=[...document.querySelectorAll('.allans tbody tr,.qsec li')];
  const norm=x=>x.toLowerCase().replace(/\s/g,'');
  search.oninput=()=>{
    for(const item of items)item.hidden=!norm(item.textContent).includes(norm(search.value));
    for(const group of document.querySelectorAll('.qsec'))group.hidden=!group.querySelector('li:not([hidden])');
    status.textContent='검색 결과 '+items.filter(x=>!x.hidden).length+'개';
  };
}
const headings=[...document.querySelectorAll('main h2')];
if(headings.length>4&&!document.querySelector('.qsec,.gp')){
 const nav=document.createElement('details');nav.className='contents';
 nav.innerHTML='<summary>목차 열기</summary>';
 headings.forEach((h,i)=>{h.id ||= 'part-'+i;const a=document.createElement('a');a.href='#'+h.id;a.textContent=h.textContent;nav.append(a)});
 document.querySelector('main h1').after(nav);
}
document.addEventListener('keydown',e=>{const m=document.querySelector('.menu[open]');if(e.key==='Escape'&&m){m.open=false;m.querySelector('summary').focus()}});
