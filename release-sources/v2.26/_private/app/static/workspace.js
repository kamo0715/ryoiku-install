/* Presentation only. No data writes; native links remain usable without JavaScript. */
(() => {
 'use strict';
 const nav=document.querySelector('[data-section-nav]');
 if(nav){
   const links=[...nav.querySelectorAll('[data-section-link]')], sections=[...document.querySelectorAll('[data-workspace-section]')], allowed=new Set(sections.map(x=>x.id));
   const activate=(key,focus=false)=>{
     if(!allowed.has(key))key='today';
     sections.forEach(x=>x.hidden=x.id!==key);
     links.forEach(x=>{if(x.dataset.sectionLink===key)x.setAttribute('aria-current','location');else x.removeAttribute('aria-current')});
     if(focus)document.getElementById(key)?.querySelector('h2')?.focus({preventScroll:true});
   };
   const sync=()=>activate(location.hash.slice(1));
   window.addEventListener('hashchange',sync);window.addEventListener('popstate',sync);
   [...links,...document.querySelectorAll('[data-section-jump]')].forEach(link=>link.addEventListener('click',event=>{
     if(event.ctrlKey||event.metaKey||event.shiftKey||event.altKey||event.button!==0)return;
     const key=link.dataset.sectionLink||link.dataset.sectionJump;
     if(!allowed.has(key))return;
     event.preventDefault();if(location.hash!=='#'+key)history.pushState(null,'','#'+key);activate(key,true);
   }));sync();
 }
 const search=document.querySelector('[data-record-search]');
 if(search){
   const items=[...document.querySelectorAll('[data-record-item]')],count=document.querySelector('[data-record-count]'),empty=document.querySelector('[data-record-empty]');
   const update=()=>{const q=search.value.trim().toLocaleLowerCase('ja-JP');let n=0;items.forEach(x=>{x.hidden=!x.dataset.search.toLocaleLowerCase('ja-JP').includes(q);if(!x.hidden)n++});if(count)count.textContent=n+'件の活動';if(empty)empty.hidden=n!==0};
   search.addEventListener('input',update);update();
 }
 const roster=document.querySelector('#filter');
 if(roster){const empty=document.querySelector('[data-empty-roster]');const update=()=>{if(empty)empty.hidden=[...document.querySelectorAll('.child[data-search]')].some(x=>!x.hidden)};roster.addEventListener('input',update);update()}
 document.querySelectorAll('.step-nav a[href^="#"]').forEach(link=>link.addEventListener('click',()=>{const target=document.getElementById(link.getAttribute('href').slice(1));const details=target?.closest('details');if(details)details.open=true}));
})();
