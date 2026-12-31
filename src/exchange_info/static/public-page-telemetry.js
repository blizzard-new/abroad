/* UniWay public-page telemetry (zero deps, CSP-safe) */
(function(){"use strict";try{
var E="/analytics/events",K="uniway-analytics-",O="uniway-analytics-optout",V=K+"visitor",S=K+"session",J="application/json",
B=/bot|crawl|spider|slurp|facebook|embedly|preview|headless|lighthouse|phantom|python|curl\/|wget\/|playwright|puppeteer|selenium|scrapy|axios|node-fetch/i,
N=navigator,D=document,H=location,Q=new URLSearchParams(H.search),L,SS;
try{L=localStorage;SS=sessionStorage;}catch(_){}
function g(s,k){try{return s&&s.getItem(k);}catch(_){return null;}}
function w(s,k,v){try{s&&s.setItem(k,v);}catch(_){}}
function c(s,n){return(s||"").slice(0,n);}
function u(){try{return crypto.randomUUID().replace(/-/g,"");}catch(_){return c(Date.now().toString(16)+Math.random().toString(16).slice(2)+"00000000",24);}}
var fl=Q.get("analytics");
if(fl==="off")w(L,O,"1");
if(fl==="on")try{L&&L.removeItem(O);}catch(_){}
if(g(L,O)==="1"||1==N.doNotTrack||1==self.doNotTrack||1==N.msDoNotTrack||N.globalPrivacyControl)return;
if(g(L,K+"force")!=="1"&&(N.webdriver||B.test(N.userAgent||"")))return;
var vid=g(L,V),nw=!1;
if(!vid||!/^[A-Za-z0-9_-]{8,64}$/.test(vid)){vid=u();w(L,V,vid);nw=!0;}
var t=Date.now(),ses=null;
try{ses=JSON.parse(g(SS,S)||"null");}catch(_){}
if(!ses||t-ses.last>18e5)ses={id:u(),last:t};
ses.last=t;w(SS,S,JSON.stringify(ses));
var utm={};
"source,medium,campaign,term,content".split(",").forEach(function(k){var v=Q.get("utm_"+k);if(v)utm[k]=c(v,80);});
var rh="",rp="";
if(D.referrer)try{var r=new URL(D.referrer);if(r.hostname===H.hostname)rp=c(r.pathname,120);else rh=c(r.hostname,120);}catch(_){}
var iw=innerWidth||0,vp=iw<480?"xs<480":iw<768?"sm<768":iw<1024?"md<1024":iw<1440?"lg<1440":"xl>=1440",tz="";
try{tz=Intl.DateTimeFormat().resolvedOptions().timeZone||"";}catch(_){}
var p=c(H.pathname||"/",120),pr={path:p,title:c(D.title,100),surface:"public_seo"};
if(rp)pr.referrer_path=rp;
var body=JSON.stringify({v:1,context:{visitor_id:vid,session_id:ses.id,new_visitor:nw,language:c(N.language,24),timezone:c(tz,64),viewport:vp,referrer_host:rh,utm:utm,automated:!!N.webdriver},events:[{n:"page_view",r:p,a:0,p:pr}]});
function send(){try{if(N.sendBeacon&&N.sendBeacon(E,new Blob([body],{type:J})))return;}catch(_){}try{fetch(E,{method:"POST",headers:{"Content-Type":J},body:body,keepalive:!0,credentials:"omit"}).catch(function(){});}catch(_){}}
var ic=self.requestIdleCallback;ic?ic(send,{timeout:1500}):setTimeout(send,0);
}catch(_){}})();
