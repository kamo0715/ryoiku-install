/* Presentation only. No localStorage, sessionStorage, service worker or personal data caching. */
(() => {
 'use strict';
 const main=document.getElementById('main-content'), dock=document.querySelector('[data-mobile-dock]');
 if(!main)return;
 const shown=el=>!!(el&&el.getClientRects().length&&!el.closest('[hidden]'));
 const bars=[...main.querySelectorAll('form .workflow-submit')];
 bars.forEach(bar=>{if(bar.querySelector('button[type=submit],button:not([type])'))bar.setAttribute('data-mobile-sticky','');});
 const action=dock?.querySelector('[data-mobile-action]'), actionLabel=dock?.querySelector('[data-mobile-action-label]');
 const activeBar=()=>bars.find(bar=>shown(bar)&&bar.hasAttribute('data-mobile-sticky'));
 const refresh=()=>{if(!action)return;const bar=activeBar();action.hidden=!bar;if(bar)actionLabel.textContent=bar.classList.contains('export-actions')?'出力へ':bar.classList.contains('support-save-actions')?'保存へ':'確認・操作へ';};
 action?.addEventListener('click',()=>{const bar=activeBar();if(!bar)return;
   // Jump to the real native form actions, never send or save automatically.
   const previous=bar.previousElementSibling;
   (previous||bar).scrollIntoView({block:'start',behavior:'auto'});
   bar.querySelector('button:not(:disabled)')?.focus({preventScroll:true});
 });
 const observer=new MutationObserver(refresh);observer.observe(main,{subtree:true,attributes:true,attributeFilter:['hidden','class','aria-pressed']});
 refresh();
 // Keep controls visible when the on-screen keyboard shrinks the visual viewport.
 const touch=matchMedia('(pointer: coarse)');const editing=()=>document.activeElement?.matches('textarea,input:not([type=checkbox]):not([type=radio]):not([type=button]):not([type=submit]):not([type=hidden]):not([type=file]),[contenteditable=true]');
 let fullHeight=window.visualViewport?.height||innerHeight;
 function adjust(){
   const height=window.visualViewport?.height||innerHeight;
   if(!editing())fullHeight=height;
   const keyboard=touch.matches&&editing()&&(!window.visualViewport||fullHeight-height>90||innerHeight-height>90);
   document.documentElement.classList.toggle('mobile-keyboard',!!keyboard);
 }
 window.visualViewport?.addEventListener('resize',adjust);
 window.addEventListener('resize',adjust);document.addEventListener('focusin',adjust);document.addEventListener('focusout',()=>setTimeout(adjust,50));
 // Native invalid events: open collapsed ancestors, bring the first visible invalid field into view.
 let invalidQueued=false;
 main.addEventListener('invalid',event=>{
   const el=event.target;if(!(el instanceof HTMLElement)||el.closest('[hidden]')||el.disabled)return;
   for(let d=el.closest('details');d;d=d.parentElement?.closest('details'))d.open=true;
   if(invalidQueued)return;invalidQueued=true;
   requestAnimationFrame(()=>{invalidQueued=false;if(shown(el)){el.focus({preventScroll:true});el.scrollIntoView({block:'center',behavior:'auto'});}});
 },true);
 // Small section links are progressive enhancement; actual form structure is unchanged.
 for(const form of main.querySelectorAll('#genform,#day-flow-form')){
   const headings=[...form.querySelectorAll(':scope > .form-heading h2,:scope > section > h2')];
   if(headings.length<2)continue;
   const nav=document.createElement('nav');nav.className='mobile-step-links';nav.setAttribute('aria-label','入力手順');
   headings.forEach((h,i)=>{const target=h.closest('section')||h;target.id ||= 'mobile-step-'+form.id+'-'+i;
     const a=document.createElement('a');a.href='#'+target.id;a.textContent=h.textContent.trim();nav.append(a);});
   form.prepend(nav);
 }
 for(const el of main.querySelectorAll('.plan-export-menu,.export-actions')){
   const p=document.createElement('p');p.className='mobile-export-help';p.textContent='PDFは端末のブラウザまたはダウンロード一覧から確認できます。共有・保存先は事業所の情報管理ルールに従ってください。';
   if(el.matches('details'))el.append(p);else el.before(p);
 }
 const install=document.querySelector('[data-install-shortcut]'), help=document.querySelector('[data-install-help]');
 let promptEvent=null;
 if(install&&window.isSecureContext&&location.protocol==='https:'){
   install.hidden=false;
   window.addEventListener('beforeinstallprompt',e=>{e.preventDefault();promptEvent=e;});
   install.addEventListener('click',async()=>{if(promptEvent){const p=promptEvent;promptEvent=null;try{await p.prompt();}catch(_){help.hidden=false;}}else help.hidden=!help.hidden;});
   window.addEventListener('appinstalled',()=>{install.hidden=true;help.hidden=true;});
 }
})();
