"use strict";
const SeamLG=(()=>{
  const q=new URLSearchParams(location.search),ok=v=>typeof v==="string"&&/^[a-z0-9]{1,12}$/.test(v);
  const get=(k,d)=>{try{const v=localStorage.getItem(k);return v==null?d:JSON.parse(v)}catch(e){return d}};
  const set=(k,v)=>{try{v==null?localStorage.removeItem(k):localStorage.setItem(k,JSON.stringify(v))}catch(e){}};
  const fromUrl=ok(q.get("lg"))?q.get("lg"):null;
  let id=fromUrl||(ok(get("seam-lg",null))?get("seam-lg",null):null);
  const list=()=>get("seam-leagues",[]).filter(x=>ok(x.id));
  const nameOf=i=>(list().find(x=>x.id===i)||{}).name||"";
  function remember(i,name){const l=list().filter(x=>x.id!==i);l.unshift({id:i,name:name||nameOf(i)});set("seam-leagues",l.slice(0,30));set("seam-lg",i)}
  function forget(i){set("seam-leagues",list().filter(x=>x.id!==i));if(get("seam-lg",null)===i)set("seam-lg",null)}
  if(fromUrl)remember(fromUrl);
  const root=new URL(".",document.currentScript?document.currentScript.src:location.href).href;
  const dir=base=>(id&&id!=="main")?`${base}data/season/leagues/${id}/`:`${base}data/season/`;
  const invite=i=>`${root}draft/?lg=${i}`;
  function linkify(){
    if(!id)return;
    document.querySelectorAll(".subnav a,.appnav a,a[data-lg]").forEach(a=>{
      const u=new URL(a.getAttribute("href"),location.href);
      if(/\/(season\/(index\.html|owner\.html)?|draft\/(index\.html)?)$/.test(u.pathname)&&!u.searchParams.has("lg")){u.searchParams.set("lg",id);a.href=u.href}
    });
  }
  return {get id(){return id},list,remember,forget,nameOf,dir,invite,linkify,ok};
})();
