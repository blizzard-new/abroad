/*UniWay telemetry*/
(()=>{try{var E="/analytics/events",O="uniway-analytics-optout",K=O.slice(0,17),V=K+"visitor",S=K+"session",J="application/json",F="public_seo",
B=/bot|crawl|spider|slurp|facebook|embedly|preview|headless|lighthouse|phantom|python|curl\/|wget\/|playwright|puppeteer|selenium|scrapy|axios|node-fetch/i,
N=navigator,D=document,H=location,Q=new URLSearchParams(H.search),W=self,DE=D.documentElement,JS=JSON.stringify,M=Math,dn=Date.now,sT=setTimeout,cT=clearTimeout,L,SS;
try{L=localStorage;SS=sessionStorage}catch(_){}
var g=(s,k)=>s?.getItem(k),w=(s,k,v)=>{try{s?.setItem(k,v)}catch(_){}},c=(s,n)=>(s||"").slice(0,n),
u=()=>crypto.randomUUID?.().replace(/-/g,"")||c(dn().toString(36)+M.random().toString(36).slice(2)+"00000000",24),
fl=Q.get("analytics");fl==="off"?w(L,O,"1"):fl==="on"&&L?.removeItem(O);
if(g(L,O)==="1"||1==(N.doNotTrack||W.doNotTrack||N.msDoNotTrack)||N.globalPrivacyControl)return;
if(g(L,K+"force")!=="1"&&(N.webdriver||B.test(N.userAgent||"")))return;
var vid=g(L,V),nw=!1,ses,utm={},rh="",rp="",tz,iw=innerWidth||0;
if(!vid||!/^[\w-]{8,64}$/.test(vid)){vid=u();w(L,V,vid);nw=!0}
try{ses=JSON.parse(g(SS,S))}catch(_){}
if(!ses||dn()-ses.last>18e5)ses={id:u()};
var sv=()=>{ses.last=dn();w(SS,S,JS(ses))};sv();
"source,medium,campaign,term,content".split(",").map(k=>{var v=Q.get("utm_"+k);v&&(utm[k]=c(v,80))});
if(D.referrer)try{var r=new URL(D.referrer),h=r.hostname;h===H.hostname?rp=c(r.pathname,120):rh=c(h,120)}catch(_){}
try{tz=Intl.DateTimeFormat().resolvedOptions().timeZone}catch(_){}
var vp=iw<480?"xs<480":iw<768?"sm<768":iw<1024?"md<1024":iw<1440?"lg<1440":"xl>=1440",p=c(H.pathname||"/",120),pr={path:p,title:c(D.title,100)},
ctx={visitor_id:vid,session_id:ses.id,new_visitor:nw,language:c(N.language,24),timezone:c(tz,64),viewport:vp,referrer_host:rh,utm,automated:!!N.webdriver},
post=(n,ep)=>{try{ep.surface=F;var b=JS({v:1,context:ctx,events:[{n,r:p,a:0,p:ep}]});N.sendBeacon?.(E,new Blob([b],{type:J}))||fetch(E,{method:"POST",headers:{"Content-Type":J},body:b,keepalive:!0,credentials:"omit"}).catch(()=>{})}catch(_){}},
ok=!1,ms=0,vis=D.hidden?0:dn(),sc=0,st=0,tm=0,T=1e4,el=()=>ms+(vis?dn()-vis:0),
m=()=>{var y=scrollY||DE.scrollTop||0;if(y>0)sc=M.max(sc,M.min(100,(y+(innerHeight||0))/(DE.scrollHeight||1)*100|0));return y},
bi=x=>LS.map(a=>a[0][x+"EventListener"](a[1],a[2],a[3])),
fi=(n,ep)=>{if(ok||g(L,O)==="1")return;ok=!0;cT(tm);cT(st);bi("remove");sv();post(n,ep)},
en=tr=>fi("engagement",{active_ms:el()|0,max_scroll_pct:sc,trigger:tr}),
ar=()=>{if(!ok&&vis){var d=T-el();if(d<=0)return en("dwell");cT(tm);tm=sT(ar,d+20)}},
oS=()=>!ok&&!st&&(st=sT(()=>{st=0;!ok&&m()>0&&sc>=35&&en("scroll")},100)),
oC=e=>{var x=!ok&&e.target?.closest?.("a[href],button,summary,[role=button],[role=tab],select,label");if(!x||x.closest("[data-analytics-ignore]"))return;var hr=x.getAttribute("href")||"";if(/^(mailto|tel|javascript):/i.test(hr))return;var o=x.host&&x.host!==H.host;fi(o?"outbound_click":"click",o?{host:c(x.hostname,120),path:c(x.pathname,100)}:{target:c(x.id||hr.split(/[?#]/)[0]||x.localName,60),trigger:"click"})},
oV=e=>{if(D.hidden||e.type[0]==="p"){m();if(vis){ms+=dn()-vis;vis=0}cT(tm);!ok&&(ms>=T||sc>=35)&&en(ms>=T?"dwell":"scroll")}else if(!ok&&!vis){vis=dn();ar()}},
LS=[[W,"scroll",oS,{passive:!0}],[D,"click",oC,!0],[D,"visibilitychange",oV],[W,"pagehide",oV]];
rp&&(pr.referrer_path=rp);(W.requestIdleCallback||sT)(()=>post("page_view",pr),{timeout:1500});bi("add");ar();
}catch(_){}})();
