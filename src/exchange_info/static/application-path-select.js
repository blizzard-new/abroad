/* React Bits Glide Select interaction, adapted to native forms without React.
 * https://reactbits.dev/micro/glide-select — assets/licenses/react-bits-LICENSE.md
 */
(() => {
  'use strict';
  let serial=0, opened=null, lastViewportWidth=innerWidth;
  const instances=new Set();
  const chevron='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="m6 9 6 6 6-6"/></svg>';
  const check='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" aria-hidden="true"><path d="m5 12 4 4 10-10"/></svg>';
  window.UniWayGlideSelect=class {
    constructor(select) {
      if(select.uniwayGlide)return select.uniwayGlide;
      select.uniwayGlide=this; instances.add(this); this.select=select;
      if(!select.id)select.id='uw-select-'+(++serial);
      this.id='uw-glide-'+(++serial);this.opened=false;this.openedAt=0;this.openedScrollY=0;this._suppressNextClick=false;this.active=0;this.typeBuffer='';
      this._cachedName=null;this._pendingDispatch=0;this.menuBuilt=false;this.rows=[];
      this.root=document.createElement('span');this.root.className='glide-select';
      select.before(this.root);this.root.append(select);
      // Keep the real control in the form for validation, FormData and existing event handlers.
      select.classList.add('glide-select__native');select.tabIndex=-1;select.setAttribute('aria-hidden','true');
      this.trigger=document.createElement('button');this.trigger.type='button';this.trigger.className='glide-select__trigger';
      this.trigger.setAttribute('role','combobox');this.trigger.setAttribute('aria-haspopup','listbox');
      this.trigger.setAttribute('aria-expanded','false');this.trigger.setAttribute('aria-controls',this.id);
      this.trigger.innerHTML='<span class="glide-select__label"></span><span class="glide-select__chevron">'+chevron+'</span>';
      this.label=this.trigger.firstElementChild;
      this.menu=document.createElement('div');this.menu.className='glide-select__menu';this.menu.setAttribute('popover','auto');
      this.list=document.createElement('div');this.list.className='glide-select__list';this.list.id=this.id;this.list.setAttribute('role','listbox');
      this.menu.append(this.list);
      this.feedback=document.createElement('span');this.feedback.className='glide-select__feedback';this.feedback.id=this.id+'-error';this.feedback.setAttribute('role','alert');
      this.root.append(this.trigger,this.menu,this.feedback);
      // Popover="auto" light-dismisses on pointerdown outside the menu (including on the trigger itself)
      // BEFORE click fires, which would otherwise immediately re-open a menu the user tried to close.
      this.trigger.addEventListener('pointerdown',()=>{this._suppressNextClick=this.opened;});
      this.trigger.addEventListener('click',()=>{
        const wasClosing=this._suppressNextClick;this._suppressNextClick=false;
        if(wasClosing){this.close();return;}
        this.opened?this.close():this.open();
      });
      for(const lbl of [...(select.labels||[])]){
        lbl.addEventListener('pointerdown',e=>{if(!this.root.contains(e.target))this._suppressNextClick=this.opened;});
        lbl.addEventListener('click',e=>{
          if(this.root.contains(e.target))return;
          e.preventDefault();
          const wasClosing=this._suppressNextClick;this._suppressNextClick=false;
          if(wasClosing){this.close(true);return;}
          this.opened?this.close(true):this.open();
        });
      }
      this.trigger.addEventListener('keydown',e=>this.onKey(e));
      this.menu.addEventListener('toggle',e=>{if(e.newState==='closed')this.closed();});
      this.list.addEventListener('pointerover',e=>{const row=e.target.closest('[data-index]');if(e.pointerType!=='touch'&&row)this.activate(+row.dataset.index);});
      this.list.addEventListener('click',e=>{const row=e.target.closest('[data-index]');if(row)this.pick(+row.dataset.index);});
      select.addEventListener('change',()=>{this.feedback.textContent='';this.trigger.removeAttribute('aria-invalid');this.sync();});
      select.addEventListener('focus',()=>this.trigger.focus());
      select.addEventListener('invalid',e=>{
        e.preventDefault();this.feedback.textContent=select.validationMessage;this.trigger.setAttribute('aria-invalid','true');
        for(let p=this.root.parentElement;p;p=p.parentElement)if(p.tagName==='DETAILS')p.open=true;
        requestAnimationFrame(()=>{const first=select.form?.querySelector('input:invalid,select:invalid,textarea:invalid');if(!first||first===select)this.trigger.focus();});
      });
      // Synchronize existing application code that assigns .value / .selectedIndex without firing change.
      for(const prop of ['value','selectedIndex']) {
        const descriptor=Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype,prop);
        Object.defineProperty(select,prop,{configurable:true,get:()=>descriptor.get.call(select),set:value=>{descriptor.set.call(select,value);queueMicrotask(()=>this.sync());}});
      }
      this.sync(true,false);
    }
    invalidateName(){this._cachedName=null;}
    name() {
      if(this._cachedName!==null)return this._cachedName;
      let resolved='';
      const ariaLabel=this.select.getAttribute('aria-label');
      if(ariaLabel){resolved=ariaLabel;}
      else{
        const ids=(this.select.getAttribute('aria-labelledby')||'').split(/\s+/).filter(Boolean);
        if(ids.length)resolved=ids.map(id=>document.getElementById(id)?.textContent||'').join(' ');
        else resolved=[...this.select.labels].map(label=>{const clone=label.cloneNode(true);clone.querySelectorAll('select,button,.glide-select').forEach(x=>x.remove());return clone.textContent.trim();}).join(' ')||this.select.name||'選擇選項';
      }
      this._cachedName=resolved;
      return resolved;
    }
    sync(forceName=false,buildMenu=false) {
      if(!this.select.isConnected)return;
      if(forceName)this._cachedName=null;
      const items=[...this.select.options];
      this.items=items;
      this.root.hidden=this.select.hidden;
      const isDisabled=this.select.disabled||!items.some((_,i)=>!this.disabled(i))||(this.select.closest('fieldset:disabled')!==null);
      this.trigger.disabled=isDisabled;
      if(this.opened&&(isDisabled||this.select.hidden))this.close();
      const labelName=this.name();
      if(this.trigger.getAttribute('aria-label')!==labelName){
        this.trigger.setAttribute('aria-label',labelName);
        this.list.setAttribute('aria-label',labelName);
      }
      const req=String(this.select.required);
      if(this.trigger.getAttribute('aria-required')!==req)this.trigger.setAttribute('aria-required',req);
      const described=[this.select.getAttribute('aria-describedby'),this.feedback.id].filter(Boolean).join(' ');
      if(this.trigger.getAttribute('aria-describedby')!==described)this.trigger.setAttribute('aria-describedby',described);
      const multi=String(this.select.multiple);
      if(this.list.getAttribute('aria-multiselectable')!==multi)this.list.setAttribute('aria-multiselectable',multi);
      const selectedText=[...this.select.selectedOptions].map(o=>o.textContent).join('、')||'選擇選項';
      if(this.label.textContent!==selectedText)this.label.textContent=selectedText;
      // Lazily build popover option rows only once the menu is opened (cuts DOMContentLoaded work across hidden pages).
      if(!buildMenu&&!this.opened&&!this.menuBuilt){this.signature=null;return;}
      let signature=String(items.length);
      for(let i=0;i<items.length;i++){
        const o=items[i], p=o.parentElement;
        signature+='\x1f'+o.label+'\x1e'+o.value+'\x1e'+(o.selected?1:0)+(o.disabled?1:0)+(o.hidden?1:0)+(p&&p.disabled?1:0)+(p&&p.tagName==='OPTGROUP'?p.label:'');
      }
      if(signature===this.signature)return;
      this.signature=signature;this.menuBuilt=true;this.rows=[];
      const frag=document.createDocumentFragment();
      this.pill=document.createElement('span');this.pill.className='glide-select__pill';this.pill.setAttribute('aria-hidden','true');frag.append(this.pill);
      let group=null;
      for(let index=0;index<items.length;index++){
        const item=items[index];
        if(item.parentElement.tagName==='OPTGROUP'&&item.parentElement!==group){
          group=item.parentElement;
          const heading=document.createElement('div');heading.className='glide-select__group';heading.textContent=group.label;heading.setAttribute('role','presentation');frag.append(heading);
        }
        const row=document.createElement('div');row.className='glide-select__option';row.id=this.id+'-'+index;row.dataset.index=index;
        row.hidden=item.hidden;
        row.setAttribute('role','option');row.setAttribute('aria-selected',String(item.selected));row.setAttribute('aria-disabled',String(this.disabled(index)));
        const label=document.createElement('span');label.className='glide-select__name';label.textContent=item.label;
        const tick=document.createElement('span');tick.className='glide-select__check';tick.setAttribute('aria-hidden','true');tick.innerHTML=check;
        row.append(label,tick);frag.append(row);this.rows.push(row);
      }
      this.list.replaceChildren(frag);
      if(this.opened)this.activate(this.active);
    }
    disabled(index){const item=this.items[index];return !item||item.disabled||item.hidden||!!item.parentElement.disabled;}
    open() {
      this.sync(false,true);if(this.trigger.disabled)return;
      if(opened&&opened!==this)opened.close();opened=this;
      this.active=Math.max(0,this.select.selectedIndex);
      if(this.disabled(this.active))this.active=this.items.findIndex((_,i)=>!this.disabled(i));
      const r=this.trigger.getBoundingClientRect(),width=Math.min(Math.max(280,r.width),innerWidth-24);
      const below=innerHeight-r.bottom-16,above=r.top-16,top=below<240&&above>below;
      Object.assign(this.menu.style,{width:width+'px',maxHeight:Math.min(360,Math.max(80,top?above:below))+'px',left:Math.min(Math.max(12,r.left),innerWidth-width-12)+'px',top:top?'auto':r.bottom+7+'px',bottom:top?innerHeight-r.top+7+'px':'auto','--gs-origin':top?'bottom left':'top left'});
      this.trigger.setAttribute('aria-expanded','true');
      try{if(typeof this.menu.showPopover==='function')this.menu.showPopover();else this.menu.hidden=false;}catch(_){this.menu.hidden=false;}
      this.opened=true;this.openedAt=performance.now();this.openedScrollY=window.scrollY;this.trigger.focus({preventScroll:true});
      this.activate(this.active,true);
    }
    closed(){this.opened=false;this.trigger.setAttribute('aria-expanded','false');this.trigger.removeAttribute('aria-activedescendant');if(opened===this)opened=null;}
    close(focus=false){try{if(this.menu.matches(':popover-open'))this.menu.hidePopover();}catch(_){this.menu.hidden=true;}this.closed();if(focus)this.trigger.focus({preventScroll:true});}
    activate(index,reveal=false){
      if(this.disabled(index))return;this.active=index;const row=this.rows[index];if(!row)return;
      const top=row.offsetTop,height=row.offsetHeight;
      this.pill.style.transform='translateY('+top+'px)';this.pill.style.height=height+'px';this.pill.style.opacity='1';
      for(let i=0;i<this.rows.length;i++)this.rows[i].classList.toggle('is-active',i===index);
      this.trigger.setAttribute('aria-activedescendant',row.id);
      if(reveal){if(top<this.menu.scrollTop)this.menu.scrollTop=top;else if(top+height>this.menu.scrollTop+this.menu.clientHeight-12)this.menu.scrollTop=top+height-this.menu.clientHeight+12;}
    }
    pick(index){
      if(this.disabled(index)||this.trigger.disabled)return;
      if(this.select.multiple)this.items[index].selected=!this.items[index].selected;else this.select.selectedIndex=index;
      // Paint updated trigger label and closed popover immediately before heavy downstream change handlers run (INP).
      const selectedText=[...this.select.selectedOptions].map(o=>o.textContent).join('、')||'選擇選項';
      this.label.textContent=selectedText;
      if(this.rows[index])this.rows[index].setAttribute('aria-selected',String(this.items[index].selected));
      if(!this.select.multiple){
        for(let i=0;i<this.rows.length;i++)this.rows[i].setAttribute('aria-selected',String(i===index));
        this.close(true);
      }
      if(this._pendingDispatch)cancelAnimationFrame(this._pendingDispatch);
      if(this._pendingDispatchTimer)clearTimeout(this._pendingDispatchTimer);
      // Paint updated trigger label and closed popover first (rAF -> setTimeout(0)), then run heavy downstream change handlers (INP).
      this._pendingDispatch=requestAnimationFrame(()=>{
        this._pendingDispatch=0;
        this._pendingDispatchTimer=setTimeout(()=>{
          this._pendingDispatchTimer=0;
          if(!this.select.isConnected)return;
          this.select.dispatchEvent(new Event('input',{bubbles:true}));
          this.select.dispatchEvent(new Event('change',{bubbles:true}));
          this.sync();
        },0);
      });
    }
    onKey(e){
      if(!this.opened){if(['Enter',' ','ArrowDown','ArrowUp'].includes(e.key)){e.preventDefault();this.open();}return;}
      if(['ArrowDown','ArrowUp','Home','End'].includes(e.key)){
        e.preventDefault();const indexes=this.items.map((_,i)=>i).filter(i=>!this.disabled(i)),pos=indexes.indexOf(this.active);
        this.activate(e.key==='Home'?indexes[0]:e.key==='End'?indexes.at(-1):indexes[Math.max(0,Math.min(indexes.length-1,pos+(e.key==='ArrowDown'?1:-1)))],true);
      }else if(e.key==='Enter'||e.key===' '){e.preventDefault();this.pick(this.active);}
      else if(e.key==='Escape'){e.preventDefault();this.close(true);}
      else if(e.key==='Tab')this.close();
      else if(e.key.length===1&&!e.ctrlKey&&!e.metaKey&&!e.altKey){
        clearTimeout(this.typeTimer);this.typeBuffer+=e.key.toLowerCase();
        const index=this.items.findIndex((x,i)=>!this.disabled(i)&&x.textContent.toLowerCase().includes(this.typeBuffer));
        if(index>=0){e.preventDefault();this.activate(index,true);}this.typeTimer=setTimeout(()=>this.typeBuffer='',700);
      }
    }
  };
  const deferredQueue=[];
  let deferredTimer=0;
  const flushDeferred=()=>{
    deferredTimer=0;
    const end=performance.now()+12;
    while(deferredQueue.length){
      const el=deferredQueue.shift();
      if(el.isConnected&&!el.uniwayGlide)new window.UniWayGlideSelect(el);
      if(deferredQueue.length&&performance.now()>=end){
        deferredTimer=setTimeout(flushDeferred,0);
        return;
      }
    }
  };
  const enhance=node=>{
    if(node.nodeType!==1)return;
    if(node.tagName==='SELECT'){if(!node.uniwayGlide)new window.UniWayGlideSelect(node);return;}
    if(!node.firstElementChild)return;
    const selects=node.querySelectorAll('select');
    if(selects.length<=4){
      for(let i=0;i<selects.length;i++)if(!selects[i].uniwayGlide)new window.UniWayGlideSelect(selects[i]);
      return;
    }
    for(let i=0;i<selects.length;i++){
      const s=selects[i];
      if(s.uniwayGlide)continue;
      if(s.closest('[hidden]')){
        deferredQueue.push(s);
      }else{
        new window.UniWayGlideSelect(s);
      }
    }
    if(deferredQueue.length&&!deferredTimer)deferredTimer=setTimeout(flushDeferred,0);
  };
  function start(){
    enhance(document.body);
    const dirty=new Set(), dirtyNames=new Set();
    let flushScheduled=false;
    const flush=()=>{
      flushScheduled=false;
      for(const x of dirty)x.sync(dirtyNames.has(x));
      dirty.clear();dirtyNames.clear();
      for(const item of instances)if(!item.select.isConnected){item.close();instances.delete(item);}
    };
    const scheduleFlush=()=>{if(!flushScheduled){flushScheduled=true;queueMicrotask(flush);}};
    new MutationObserver(records=>{
      let touched=false;
      for(let i=0;i<records.length;i++){
        const record=records[i], target=record.target;
        const select=target.nodeType===1?target.closest('select'):target.parentElement?.closest('select');
        if(select?.uniwayGlide){
          dirty.add(select.uniwayGlide);
          if(record.attributeName==='aria-label'||record.attributeName==='aria-labelledby')dirtyNames.add(select.uniwayGlide);
          touched=true;
        }
        if(record.addedNodes.length){
          for(let j=0;j<record.addedNodes.length;j++)enhance(record.addedNodes[j]);
          touched=true;
        }
        if(record.removedNodes.length)touched=true;
        if(target.nodeType===1&&target.tagName==='FIELDSET'){
          target.querySelectorAll('select').forEach(s=>{if(s.uniwayGlide){dirty.add(s.uniwayGlide);touched=true;}});
        }
      }
      if(touched)scheduleFlush();
    }).observe(document.body,{subtree:true,childList:true,attributes:true,attributeFilter:['disabled','hidden','required','multiple','selected','label','aria-label','aria-labelledby']});
    document.addEventListener('reset',e=>setTimeout(()=>e.target.querySelectorAll('select').forEach(s=>s.uniwayGlide?.sync()),0));
    // Mobile browser address-bar show/hide fires resize with unchanged width; only close when width actually changes.
    addEventListener('resize',()=>{
      if(Math.abs(innerWidth-lastViewportWidth)>2){
        lastViewportWidth=innerWidth;
        opened?.close();
      }
    });
    addEventListener('scroll',e=>{
      if(!opened||opened.menu.contains(e.target)||performance.now()-opened.openedAt<=280)return;
      if((e.target===document||e.target===window||e.target===document.scrollingElement)&&Math.abs(window.scrollY-opened.openedScrollY)<=6)return;
      opened.close();
    },{capture:true,passive:true});
  }
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start,{once:true});else start();
})();
