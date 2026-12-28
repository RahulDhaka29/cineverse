"use strict";
const $ = id => document.getElementById(id);
const state = new Map(), saved = 'cineverse.picks.v1';
const cache = new Map(starters.map(f => [f.movieId, Promise.resolve(f)]));
let page="home", list=[], method="", index=0, timer, serial=0, local=true, order=starters.slice();
try {
 for(const f of JSON.parse(localStorage.getItem(saved)||"[]")) if(Number.isInteger(f?.movieId) && typeof f.title==="string" && ["liked","seen"].includes(f.kind)) state.set(f.movieId,f);
} catch { local=false; }

function node(tag,text,cls) {
 const n=document.createElement(tag); n.className=cls||""; n.textContent=text||""; return n;
}
function btn(label,fn,cls) {
 const b=node("button",label,cls); b.onclick=fn; return b;
}
function title(f) {
 return f.title.replace(/\s*\(\d{4}\)\s*$/,"").replace(/^(.*), (The|An|A)$/,"$2 $1")||f.title;
}
function year(f) {return f.title.match(/\((\d{4})\)\s*$/)?.[1]||"";}
function genres(f) {return (f.genres||"").split("|").filter(g=>g&&g!=="(no genres listed)");}
function facts(f) {return [year(f),...genres(f),f.minutes?Math.floor(f.minutes/60)?Math.floor(f.minutes/60)+"h "+(f.minutes%60?f.minutes%60+"m":""):f.minutes+"m":""].filter(Boolean).join("  ·  ");}
function selected(kind) {return [...state.values()].filter(f=>f.kind===kind).map(f=>f.movieId);}
async function api(url,body) {
 const r=await fetch(url,body?{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)}:{});
 if(!r.ok) throw Error("Could not load films. Please retry.");
 return r.json();
}
function film(f) {
 if(!cache.has(f.movieId)) {
   if("overview" in f) cache.set(f.movieId,Promise.resolve(f));
   else cache.set(f.movieId,api("/api/film/"+f.movieId).catch(()=>{cache.delete(f.movieId);return f;}));
 }
 return cache.get(f.movieId);
}
function photo(urls,cls,ok,fail) {
 const pool=[...new Set(urls.filter(Boolean))];
 function load(){
  if(!pool.length){fail?.();return;}
  const img=new Image(); img.alt="";img.referrerPolicy="no-referrer";img.decoding="async";img.className=cls;
  img.onload=()=>{if(img.naturalWidth) ok(img); else load();};
  img.onerror=load; img.src=pool.shift();
 }
 load();
}
function alternatives(url) {
 if(!url?.startsWith("https://image.tmdb.org/t/p/w500/"))return [url];
 return [url,url.replace("/w500/","/w342/")];
}
const observer=new IntersectionObserver(entries=>{
 for(const e of entries) if(e.isIntersecting && e.target.isConnected) {
  observer.unobserve(e.target);e.target.loadArt();
 }
},{rootMargin:"140px"});
function cover(f,modal=false) {
 const c=modal?node("div",null,"cover"):btn("",()=>detail(f),"cover");
 c.setAttribute("aria-label","Details for "+f.title); c.style.setProperty("--tone",(f.movieId*137)%360);
 const name=node("strong",title(f)); c.append(name);
 c.loadArt=()=>film(f).then(a=>{
  if(!c.isConnected)return;
  const meta=c.closest("article")?.querySelector("small");
  if(meta)meta.textContent=[year(f),genres(a)[0]].filter(Boolean).join(" · ");
  photo(alternatives(a.poster),"",img=>{if(c.isConnected)name.after(img);},()=>{
    if(!c.isConnected)return;
    c.dataset.fallback = a.poster?"unreachable":"unlisted";
    c.append(node("span",a.poster?"Image unavailable":"No poster listed","unavailable"));
    if(a.backdrop)photo([a.backdrop],"still",img=>{if(c.isConnected)c.prepend(img);});
  });
 });
 observer.observe(c);
 if(f.rank&&!modal)c.append(node("em",String(f.rank)));
 return c;
}
function controls(f,modal=false) {
 const t=node("div",null,"tools"), kind=state.get(f.movieId)?.kind;
 for(const k of ["liked","seen"]){
  const on=kind===k;
  const b=btn(k==="liked"?(on?"♥ Liked":"♡ Like"):(on?"✓ Seen":"Seen"),()=>toggle(f,k),on?"chosen":"");
  b.setAttribute("aria-pressed",String(on));t.append(b);
 }
 if(!modal) t.append(btn("Details",()=>detail(f),"more"));
 return t;
}
let dialogId=0;
async function detail(f) {
 const id=++dialogId, box=$("detail"), body=$("body");
 const overview=node("p","Loading…","plot"), meta=node("div",facts(f),"meta"),
       copy=node("div",null,"copy"), titleNode=node("h2",title(f));
 titleNode.id="filmTitle";copy.append(titleNode,meta,overview,controls(f,true));
 body.replaceChildren(cover(f,true),copy);
 if(!box.open)box.showModal();
 $("close").focus();box.scrollTop=0;
 const a=await film(f);
 if(id!==dialogId||!box.open)return;
 meta.textContent=facts(a);
 overview.textContent=a.overview||"No synopsis is available for this title.";
 if(a.imdb){
  const link=node("a","View on IMDb ↗","external"); link.href=a.imdb;link.target="_blank";link.rel="noopener noreferrer";
  copy.append(link);
 }
 if(a.credit)copy.append(node("small","Poster via "+a.credit,"credit"));
}
function spotlight(offset=0) {
 const h=$("hero");
 if(!order.length){h.hidden=true;return;}
 index=(index+offset+order.length)%order.length;
 const f=order[index], kind=state.get(f.movieId)?.kind;
 $("headline").textContent=title(f);$("facts").textContent=facts(f);$("summary").textContent=f.overview;
 $("headline").classList.toggle("long",title(f).length>18);
 $("like").textContent=kind==="liked"?"♥ Liked":"♡ Like";$("seen").textContent=kind==="seen"?"✓ Seen":"Mark seen";
 $("like").setAttribute("aria-pressed",String(kind==="liked"));
 $("seen").setAttribute("aria-pressed",String(kind==="seen"));
 $("slide").textContent=String(index+1).padStart(2,"0")+" / "+String(order.length).padStart(2,"0");
 h.querySelector(".steps").hidden=order.length===1;
 if(h.dataset.mid===String(f.movieId))return;
 h.dataset.mid=f.movieId;
 h.querySelector(".scene")?.remove();
 h.classList.remove("artwork");
 photo([f.backdrop,...alternatives(f.poster)],"scene",img=>{
   if(h.dataset.mid===String(f.movieId)){h.classList.add("artwork");h.prepend(img);}
 });
}
function render(){
 observer.disconnect();
 const n=selected("liked").length, all=state.size;
 $("hero").hidden=page!=="home"||!order.length;
 if(page==="home")spotlight();
 $("count").textContent=all||"";
 for(const id of ["home","personal","library"])$(id).classList.toggle("active",id===page);
 $("heading").textContent=({home:"Pick your favourites",personal:"Your top 10",library:"My films",search:"Search results"})[page];
 $("action").textContent=page==="personal"?"Edit my films":page==="library"&&!n?"Find films":"Get my top 10 →";
 $("action").disabled=!n&&page!=="library"&&page!=="personal";
 $("sub").textContent=page==="personal"?(n?method+" · Based on "+n+" liked film"+(n===1?"":"s"):"Like a film in Discover to see your recommendations."):
 page==="library"?n+" liked · "+(all-n)+" seen only. Tap an active choice to remove it.":
 page==="search"&&!list.length?"No matches. Try a shorter title or a different year.":
 n?n+" liked · "+(all-n)+" seen only":"Like a film to start. Seen films stay out of your top 10.";
 const grid=$("grid");grid.replaceChildren();
 for(const f of list){
  const card=node("article",null,"film"),name=btn(title(f),()=>detail(f),"name");
  name.title=f.title;
  card.append(cover(f),name,node("small",[year(f),genres(f)[0]].filter(Boolean).join(" · ")),controls(f));
  grid.append(card);
 }
 if(!local)$("notice").textContent="Browser storage unavailable. Choices last for this visit.";
}
function toggle(f,kind){
 if($("detail").open)$("detail").close();
 if(state.get(f.movieId)?.kind===kind)state.delete(f.movieId);
 else{
  if(selected(kind).length>=(kind==="liked"?100:1000)){$("notice").textContent="Remove a film before adding another.";return;}
  state.set(f.movieId,{movieId:f.movieId,title:f.title,genres:f.genres,kind});
 }
 try{localStorage.setItem(saved,JSON.stringify([...state.values()]));}catch{local=false;}
 if(page==="personal")return openPage("personal",true);
 if(page==="library")list=[...state.values()].reverse();
 render();
}
async function openPage(next,stay=false){
 clearTimeout(timer);
 const id=++serial,q=$("q").value.trim();
 if(next==="search"&&!q)next="home";
 if(next!=="search")$("q").value="";
 $("notice").textContent="";
 if(!stay)window.scrollTo(0,0);
 try{
 let films=[],algorithm="";
 if(next==="home"){
  if(page==="home"&&list.length&&order.length)index=(index+1)%order.length;
  films=starters.filter(f=>f.movieId!==order[index]?.movieId);
 }
 if(next==="library")films=[...state.values()].reverse();
 if(next==="search")films=await api("/api/search?q="+encodeURIComponent(q));
 if(next==="personal"&&selected("liked").length){
  $("notice").textContent="Finding your next film…";
  const result=await api("/api/recommend",{liked:selected("liked"),seen:selected("seen")});
  if(result.status!=="ok")throw Error("Choose another supported film.");
  films=result.films||result.movies||result.recommendations||[];algorithm=result.method||"EqualRank";
 }
 if(id!==serial)return;
 $("notice").textContent="";page=next;list=films;method=algorithm;render();
 }catch(e){if(id===serial)$("notice").textContent=e.message;}
}
function turn(amount) {
 if(!order.length)return;
 spotlight(amount);
 list=starters.filter(f=>f.movieId!==order[index].movieId);
 render();
}
$("close").onclick=()=>$("detail").close();
$("detail").onclick=e=>{if(e.target===$("detail"))$("detail").close();};
$("prev").onclick=()=>turn(-1);$("next").onclick=()=>turn(1);
$("like").onclick=()=>toggle(order[index],"liked");
$("seen").onclick=()=>toggle(order[index],"seen");
$("info").onclick=()=>detail(order[index]);
for(const tab of ["home","personal","library"])$(tab).onclick=()=>openPage(tab);
$("action").onclick=()=>openPage(page==="personal"?(state.size?"library":"home"):selected("liked").length?"personal":"home");
$("search").onsubmit=e=>{e.preventDefault();openPage("search");};
$("q").oninput=()=>{serial++;clearTimeout(timer);timer=setTimeout(()=>openPage("search"),320);};
openPage(selected("liked").length?"personal":"home");
