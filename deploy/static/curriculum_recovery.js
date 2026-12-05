/* Form errors are kept in the current authenticated page only. No storage or cookies. */
(() => {
  'use strict';
  const root=document.getElementById('curriculum-recovery');
  if(!root)return;
  const forms=[document.getElementById('genform'),document.getElementById('batch-generate-form')].filter(Boolean);
  const reveal=field=>{let node=field.closest('details');while(node){node.open=true;node=node.parentElement?.closest('details');}};
  const clear=field=>{
    if(!field.hasAttribute('data-curriculum-invalid'))return;
    field.removeAttribute('data-curriculum-invalid');
    field.removeAttribute('aria-invalid');
    const id=field.dataset.curriculumErrorId;
    if(id){document.getElementById(id)?.remove();const rest=(field.getAttribute('aria-describedby')||'').split(/\s+/).filter(x=>x&&x!==id);if(rest.length)field.setAttribute('aria-describedby',rest.join(' '));else field.removeAttribute('aria-describedby');}
  };
  let serial=0;
  const mark=(field,message)=>{
    reveal(field);field.setAttribute('data-curriculum-invalid','');field.setAttribute('aria-invalid','true');
    let id=field.dataset.curriculumErrorId;
    if(!id){id='curriculum-error-'+(++serial);field.dataset.curriculumErrorId=id;}
    let text=document.getElementById(id);
    if(!text){text=document.createElement('span');text.id=id;text.className='curriculum-error-message';(field.closest('label')||field.parentElement).append(text);}
    text.textContent=message;
    const refs=new Set((field.getAttribute('aria-describedby')||'').split(/\s+/).filter(Boolean));refs.add(id);field.setAttribute('aria-describedby',[...refs].join(' '));
  };
  let errors={},failed=[];
  try{errors=JSON.parse(root.dataset.fieldErrors||'{}');failed=JSON.parse(root.dataset.failedRows||'[]');}catch(_){}
  const active=root.dataset.recoveryMode==='batch'?document.getElementById('batch-generate-form'):document.getElementById('genform');
  let first=null;
  if(active)Object.entries(errors).forEach(([name,message])=>{
    const field=active.elements.namedItem(name);
    if(field instanceof HTMLElement){mark(field,message);if(!first&&!field.disabled)first=field;}
    else if(name==='batch-selection-status'){document.getElementById(name)?.setAttribute('data-curriculum-invalid','');}
  });
  failed.forEach(n=>{
    const row=document.querySelector('[name="batch_enabled_'+Number(n)+'"]')?.closest('[data-batch-row]');
    if(row){row.open=true;row.setAttribute('data-generation-failed','');const msg=document.createElement('p');msg.className='curriculum-retry-message';msg.textContent='この活動のAI生成に失敗しました。入力ミスとは限りません。';row.querySelector('summary').after(msg);}
  });
  for(const form of forms){
    form.addEventListener('invalid',event=>{const field=event.target;if(field instanceof HTMLElement&&!field.disabled)mark(field,field.validationMessage||'入力内容を確認してください。');},true);
    const change=event=>{
      const field=event.target;
      if(field instanceof HTMLElement&&field.hasAttribute('data-curriculum-invalid')&&field.validity?.valid)clear(field);
      // A change can fix a related field, such as category/custom input.
      if(field.matches('[data-batch-enabled],[data-batch-mode],[name^="batch_kind_"],#activity_mode,#kind_code,#kind_group')){
        form.querySelectorAll('[data-curriculum-invalid]').forEach(x=>{if(x.disabled||x.closest('[hidden]'))clear(x);});
      }
      if(field.matches('[data-batch-enabled],[data-batch-duration]'))document.getElementById('batch-selection-status')?.removeAttribute('data-curriculum-invalid');
    };
    form.addEventListener('input',change);form.addEventListener('change',change);
  }
  // Re-open optional areas containing previously entered values for easy correction.
  if(root.dataset.recoveryMode&&active)active.querySelectorAll('details.advanced-options').forEach(d=>{
    if([...d.querySelectorAll('input:not([type=checkbox]):not([type=radio]),textarea')].some(x=>x.value&&!x.disabled))d.open=true;
    if(d.querySelector('input[type=checkbox]:checked'))d.open=true;
  });
  if(first){reveal(first);first.focus();first.scrollIntoView({block:'center',behavior:'auto'});}
  // bfcache navigation must not leave the original submit button permanently disabled.
  window.addEventListener('pageshow',event=>{if(event.persisted){const b=document.getElementById('generateButton');if(b){b.disabled=false;b.textContent='この活動を生成して次へ';}}});
})();
