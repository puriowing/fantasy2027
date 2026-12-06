"use strict";
const $=id=>document.getElementById(id);
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const f1=v=>(+v||0).toLocaleString("ja-JP",{minimumFractionDigits:1,maximumFractionDigits:1});
const f0=v=>Math.round(+v||0).toLocaleString("ja-JP");
const sg=v=>(v>0?"+":"")+f1(v);
const load=u=>fetch(u+(u.includes("?")?"&":"?")+"t="+Date.now()).then(r=>{if(!r.ok)throw 0;return r.json()});
const Q=new URLSearchParams(location.search);
const DEMO=Q.get("demo")==="1"||!window.API_URL;
const LOCK=Date.parse("2027-03-24T15:00:00Z");
const CN={B:"野手",SP:"先発",RP:"救援"};
const nm=p=>p?(p.jp||p.kana||p.name):"";
let PH={},POOL={},POOLS=[];
const ls={get(k,d){try{const v=localStorage.getItem(k);return v==null?d:JSON.parse(v)}catch(e){return d}},set(k,v){try{localStorage.setItem(k,JSON.stringify(v))}catch(e){}}};

function photo(p,w=160){const f=p&&PH[String(p.mlbId)];return f?"https://commons.wikimedia.org/wiki/Special:FilePath/"+encodeURIComponent(f)+"?width="+w:null}
function initials(p){const n=(p.jp||p.kana||p.name||"").replace(/（.*?）/g,"").split(/[・\s]/).filter(Boolean);const l=n[n.length-1]||"?";return p.jp?l.slice(0,2):(/^[ァ-ヶー]/.test(l)?l.replace(/ー/g,"").slice(0,2):l.slice(0,1))}
function avatar(p,cls="av",w=160){
  if(!p)return `<span class="${cls} empty"></span>`;
  const u=photo(p,w);
  return `<span class="${cls} c-${p.cat}">${u?`<img src="${u}" alt="" loading="lazy" onerror="this.remove()">`:""}<i>${esc(initials(p))}</i></span>`;
}
async function loadBase(){
  const [pool,ph]=await Promise.all([load("../draft/players.json"),load("../data/photos.json").catch(()=>({}))]);
  PH=ph;POOLS=pool;pool.forEach(p=>POOL[p.id]=p);
}
async function loadSeason(){
  try{return {fallback:false,...await load("../data/season/rankings.json")}}
  catch(e){try{return {fallback:true,...await load("../data/season2025/rankings.json")}}catch(e2){return null}}
}
function genRoster(rnd=Math.random){
  const target=6000+rnd()*2800,roster=[],used={};
  let left=target;
  PubCore.SLOT_LIST.forEach((s,i)=>{
    const rem=PubCore.SLOT_LIST.length-i,aim=left/rem*(0.5+rnd()*1.1);
    const c=POOLS.filter(p=>!used[p.id]&&PubCore.fits(p,s));
    c.sort((a,b)=>Math.abs(a.ref-aim)-Math.abs(b.ref-aim));
    const p=c[Math.floor(rnd()*Math.min(6,c.length))];
    used[p.id]=1;roster.push(p.id);left-=p.ref;
  });
  return roster;
}
const DEMO_NAMES=["ホームラン太郎","ビッグフライ","代打の神様","ナックル姫","エンゼル推し","シカゴの風","ブルペン番長","バント職人","二刀流ファン","満塁男","スイーパー","ノーノー狙い","ドジャブル","カブス党","9回裏2死","スタットキャスト","打球速度110","WAR信者","掘り出し屋","ぜいたく王","節約家","ヤンキース命","メッツ魂","ガーディアン","マリナーズ","ロイヤルブルー","レッドバード","ツインズ北","タイガー","オリオール","アストロ","パドレス砂","ジャイアン","レンジャー","アスレチ","ナショナル","マーリン","ロッキー山","Dバック","ブリュワー"];
function demoEntries(){
  let e=ls.get("seam-demo-entries",null);
  if(!e){let x=7;const rnd=()=>(x=(x*16807)%2147483647)/2147483647;
    e=DEMO_NAMES.map((n,i)=>({id:"d"+i,name:n,roster:genRoster(rnd),updated:new Date().toISOString()}));ls.set("seam-demo-entries",e)}
  return e;
}
async function apiList(){
  if(DEMO)return {entries:demoEntries(),lock:new Date(LOCK).toISOString(),now:Date.now(),demo:true};
  if(Date.now()>=LOCK){try{const s=await load("../data/season/pub_entries.json");return {...s,now:Date.now(),snapshot:true}}catch(e){}}
  return load(window.API_URL+"?pub=1");
}
async function apiPost(body){
  if(DEMO){
    const err=body.action==="pub_save"?PubCore.validate(body.roster,POOL):null;if(err)return {error:err};
    const es=demoEntries();let me=es.find(x=>x.name.toLowerCase()===String(body.name).toLowerCase());
    const pins=ls.get("seam-demo-pins",{});
    if(me&&pins[me.id]&&pins[me.id]!==body.pin)return {error:"このニックネームは使われています（暗証番号が違います）"};
    if(body.action==="pub_login")return me?{entry:me}:{error:"エントリーが見つかりません"};
    if(body.action==="pub_swap"){if(!me)return {error:"エントリーが見つかりません"};if(me.swap)return {error:"入れ替えはシーズン中1回までです"};
      me.swap={slot:body.slot,out:me.roster[body.slot],in:body.in,from:PubCore.swapFrom(Date.now()),at:new Date().toISOString()};ls.set("seam-demo-entries",es);return {entry:me}}
    if(!me){me={id:"m"+Date.now().toString(36),name:String(body.name).slice(0,16)};es.push(me)}
    me.roster=body.roster;me.updated=new Date().toISOString();pins[me.id]=body.pin;ls.set("seam-demo-pins",pins);ls.set("seam-demo-entries",es);
    return {entry:me};
  }
  const r=await fetch(window.API_URL,{method:"POST",headers:{"Content-Type":"text/plain;charset=utf-8"},body:JSON.stringify(body)});
  return r.json();
}
function toast(m){let t=$("toast");if(!t){t=document.createElement("div");t.id="toast";document.body.appendChild(t)}t.textContent=m;t.classList.add("on");clearTimeout(t._h);t._h=setTimeout(()=>t.classList.remove("on"),2600)}
function daysLeft(){const d=LOCK-Date.now();return d<=0?0:Math.ceil(d/864e5)}
function md(d){const [y,m,dd]=d.split("-");return `${+m}/${+dd}`}
