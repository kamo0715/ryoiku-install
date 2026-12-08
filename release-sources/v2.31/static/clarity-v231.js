/* UI-only conveniences. No personal information is persisted or sent. */
(() => {
 'use strict';
 const form=document.getElementById('genform');
 const batch=document.getElementById('batch-generate-form');
 for(const input of [...(form?.querySelectorAll('input[name=duration]')||[]),...(batch?.querySelectorAll('[data-batch-duration]')||[])]){
   const bar=document.createElement('div');bar.className='duration-choices';bar.setAttribute('role','group');bar.setAttribute('aria-label','活動時間の候補');
   const choices=[15,30,45,60].map(n=>{const b=document.createElement('button');b.type='button';b.className='secondary';b.textContent=n+'分';b.setAttribute('aria-pressed','false');b.addEventListener('click',()=>{input.value=String(n);input.dispatchEvent(new Event('input',{bubbles:true}));input.dispatchEvent(new Event('change',{bubbles:true}));sync();});bar.append(b);return [b,n];});
   function sync(){for(const [b,n] of choices){b.setAttribute('aria-pressed',String(Number(input.value)===n));b.disabled=input.disabled;}}
   input.after(bar);input.addEventListener('input',sync);input.addEventListener('change',sync);sync();
   new MutationObserver(sync).observe(input,{attributes:true,attributeFilter:['disabled']});
 }
 // Error responses are shown where the user can continue; do not redirect.
 const error=document.querySelector('[data-server-error]');
 if(error&&!document.querySelector('[aria-invalid=true]'))error.scrollIntoView({block:'nearest',behavior:'auto'});
})();
