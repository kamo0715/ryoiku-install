/* Presentation only. No new drafts, localStorage, cookies, requests or auto submission. */
(() => {
 'use strict';
 function init(){
  const search=document.getElementById('filter'),clear=document.querySelector('[data-clear-roster]');
  if(search&&clear){const update=()=>{clear.hidden=!search.value;};search.addEventListener('input',update);clear.addEventListener('click',()=>{search.value='';search.dispatchEvent(new Event('input',{bubbles:true}));search.focus();});update();}
  for(const form of document.querySelectorAll('[data-guided-form]')){
    const stages=[...form.querySelectorAll(':scope > [data-guided-step]')];
    if(stages.length!==3)continue;
    let step=0,all=form.dataset.guidedRecovery==='yes'||!!document.querySelector('[data-server-error]'),handlingInvalid=false;
    const title=stages.map(x=>x.dataset.stepTitle);
    const toolbar=document.createElement('div');toolbar.className='guided-toolbar';
    const top=document.createElement('div');top.className='guided-top';
    const progress=document.createElement('p');progress.className='guided-progress';progress.setAttribute('aria-live','polite');
    const toggle=document.createElement('button');toggle.type='button';toggle.className='secondary';toggle.dataset.guidedToggle='';
    top.append(progress,toggle);toolbar.append(top);
    const trail=document.createElement('ol');trail.className='guided-progress-list';trail.setAttribute('aria-label','入力の進み具合');
    const dots=title.map((t,i)=>{const li=document.createElement('li'),n=document.createElement('span');n.className='guided-num';n.textContent=String(i+1);li.append(n,document.createTextNode(t));trail.append(li);return li;});toolbar.append(trail);
    const hint=document.createElement('p');hint.className='guided-hint';hint.textContent='「次へ」で進みます。「戻る」を押しても入力内容は消えません。';toolbar.append(hint);
    form.prepend(toolbar);
    const controls=document.createElement('div');controls.className='guided-controls';controls.dataset.guidedControls='';
    const back=document.createElement('button');back.type='button';back.className='secondary';back.dataset.back='';back.textContent='← 前の手順へ';
    const next=document.createElement('button');next.type='button';next.className='primary';next.dataset.next='';
    controls.append(back,next);form.append(controls);
    const value=name=>form.elements.namedItem(name)?.value||'';
    function summary(){
      const box=form.querySelector('[data-guided-summary]');if(!box)return;
      if(form.dataset.guidedForm==='activity'){
        const mode=value('activity_mode'),kind=form.querySelector('#kind_code');
        const activity=mode==='minecraft'?'Minecraft':(kind?.value==='other'?value('custom_activity'):kind?.selectedOptions[0]?.textContent)||'未選択';
        box.textContent='活動：'+activity+'\n時間：'+value('duration')+'分\nテーマ：'+(value('theme')||'指定なし');
      }else{
        box.textContent='実施日：'+(value('event_date')||'指定なし')+'\n開始時刻：'+value('start_time')+'\n'+(form.querySelector('#day-flow-preview')?.textContent||'');
      }box.hidden=false;
    }
    function render(focus=false){
      stages.forEach((s,i)=>s.hidden=!all&&i!==step);
      progress.textContent=all?'すべての入力項目を表示中':('手順 '+(step+1)+' / '+stages.length+'　'+title[step]);
      toggle.textContent=all?'順番に入力する':'すべての項目を表示';
      toggle.setAttribute('aria-pressed',String(all));
      dots.forEach((d,i)=>{if(!all&&i===step)d.setAttribute('aria-current','step');else d.removeAttribute('aria-current');d.toggleAttribute('data-done',!all&&i<step);});
      controls.hidden=all;back.hidden=step===0;next.hidden=step===stages.length-1;
      next.textContent='次へ：'+(title[step+1]||'');
      // On the last step the native submit buttons remain the only final action.
      if(!all&&step===stages.length-1)stages[step].prepend(controls);else form.append(controls);
      summary();
      if(focus&&!all){const h=stages[step].querySelector('h2');h?.focus({preventScroll:true});toolbar.scrollIntoView({block:'start',behavior:'auto'});}
    }
    function reveal(el){for(let d=el.closest('details');d;d=d.parentElement?.closest('details'))d.open=true;}
    function visibleForValidation(el){return !el.disabled&&el.willValidate&&!el.closest('[hidden]');}
    function validateStep(){
      const bad=[...stages[step].querySelectorAll('input,select,textarea')].find(el=>visibleForValidation(el)&&!el.validity.valid);
      if(bad){reveal(bad);bad.reportValidity();bad.focus();return false;}
      if(form.dataset.guidedForm==='day'&&step===1){
        const chosen=[...form.querySelectorAll('[data-day-include]:checked')];
        if(!chosen.length||!chosen.some(el=>el.name==='include_'+form.dataset.anchorId)){
          const p=form.querySelector('#day-flow-preview');if(p){p.textContent='開始元の活動を含め、1件以上選んでください。';p.setAttribute('tabindex','-1');p.focus();}return false;
        }
      }
      return true;
    }
    function advance(){if(!all&&step<2&&validateStep()){step++;render(true);}}
    next.addEventListener('click',advance);back.addEventListener('click',()=>{if(step>0){step--;render(true);}});
    toggle.addEventListener('click',()=>{all=!all;render(!all);});
    form.addEventListener('input',summary);form.addEventListener('change',summary);
    form.addEventListener('keydown',e=>{if(e.key==='Enter'&&!all&&step<2&&e.target.matches('input:not([type=button]):not([type=submit]):not([type=checkbox]):not([type=radio])')){e.preventDefault();advance();}});
    form.addEventListener('submit',e=>{if(!all&&step<2){e.preventDefault();e.stopImmediatePropagation();advance();}},true);
    // Native validation may find an earlier step; make that field visible without discarding any input.
    form.addEventListener('invalid',e=>{
      if(handlingInvalid)return;
      const i=stages.findIndex(s=>s.contains(e.target));if(i<0)return;
      handlingInvalid=true;reveal(e.target);
      if(!all){step=i;render(false);}
      requestAnimationFrame(()=>{e.target.focus({preventScroll:true});e.target.scrollIntoView({block:'center',behavior:'auto'});handlingInvalid=false;});
    },true);
    if(form.id==='day-flow-form'){const old=document.querySelector('.step-nav[aria-label="作成の手順"]');if(old)old.hidden=true;}
    render(false);
  }
 }
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init);else init();
})();
