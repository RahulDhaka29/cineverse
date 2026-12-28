"use strict";
const $ = id => document.getElementById(id);
const state = new Map(), saved = 'cineverse.picks.v1';
const cache = new Map(starters.map(f => [f.movieId, Promise.resolve(f)]));
let page="home", list=[], method="", index=0, timer, serial=0, local=true, order=starters.slice();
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
// Community ratings are descriptive, not account feedback or model probabilities.
function showScore(parent,film,mode){
 const r=film.ml_score, short=mode==="card";
 if(!r){
  if(mode==="dialog")parent.append(node("div","No MovieLens ratings in this snapshot.","mlSource"));
  return;
 }
 const n=r.count;
 const count=n.toLocaleString("en-US")+" "+(n===1?"rating":"ratings");
 const stars=(r.tenths/10).toFixed(1)+"/5";
 const score=node("span",null,"mlScore");
 const caption="MovieLens · "+count+" through September 2022";
 const label=n>=5?stars+" · "+caption:caption+" · Too few ratings for an average";
 score.title=label; score.setAttribute("aria-label",label);
 if(n>=5){
  score.append(node("strong",stars));
  if(!short) score.append(node("span","MovieLens · "+count,"count"));
 }else{
  if(short)return;
  score.append(node("span","MovieLens · "+count+" · Too few for a score"));
 }
 if(short)parent.prepend(score);else parent.append(score);
 if(mode==="dialog")parent.append(node("div","Through September 2022 · Not a personal match score.","mlSource"));
}
function facts(f) {return [year(f),...genres(f),f.minutes?Math.floor(f.minutes/60)?Math.floor(f.minutes/60)+"h "+(f.minutes%60?f.minutes%60+"m":""):f.minutes+"m":""].filter(Boolean).join("  ·  ");}
// An optional catalogue comparison. Cards store only user choices, never match evidence.
let lensData=null,lensChoice=false,lensGenre="";
let varied=false,preferHindi=false;
function originalLanguage(code){
 return ({hi:"Hindi",en:"English",fr:"French",ko:"Korean",te:"Telugu",ta:"Tamil",bn:"Bengali",ml:"Malayalam",mr:"Marathi",kn:"Kannada",pa:"Punjabi",ja:"Japanese",es:"Spanish",zh:"Chinese",sv:"Swedish",tr:"Turkish",de:"German",it:"Italian",ru:"Russian",th:"Thai",pt:"Portuguese",id:"Indonesian",fa:"Persian",pl:"Polish",ar:"Arabic",da:"Danish",nl:"Dutch",cn:"Cantonese"})[code]||"";
}
function moodInfo(f){
 if(!f.evidence)return "";
 const matches=[f.action?"Action":"",f.thriller?"Thriller":""].filter(Boolean);
 const lang=originalLanguage(f.lang);
 return [lang?"Original language: "+lang+".":(f.lang?"Original language code: "+f.lang.toUpperCase()+".":"Original language unavailable."),matches.length?"Catalogue tags: "+matches.join(" + ")+".":"","Dub availability is not tracked."].filter(Boolean).join(" ");
}

function preview() {
 const films=lensData.mix;
 if(!varied||!lensData.variety)return films;
 const byId=new Map(films.map(item=>[item.movieId,item]));
 return lensData.variety.map((id,i)=>({...byId.get(id),rank:i+1}));
}
function datedLabel(s){const y=year({title:s});return title({title:s})+(y?" ("+y+")":"");}
function lensFacts(f){
 const e=f.evidence;
 if(!e)return "";
 if(e.fallback)return "Kept from your original list.";
 const pieces=[];
 if(e.genres.length)pieces.push("Shared genres: "+e.genres.join(", ")+".");
 if(e.terms.length)pieces.push("Words in both plots: "+e.terms.join(", ")+".");
 if(e.originalRank)pieces.push("Also #"+e.originalRank+" in your original list.");
 return "Closest liked film by genres and plot: "+e.seed+". "+pieces.join(" ");
}
function lensWhy(f){
 const e=f.evidence;
 if(e.fallback)return "From your top 10";
 const related=datedLabel(e.seed);
 if(e.genres.length)return e.genres.slice(0,2).join(" + ")+" · Like "+related;
 return "Plot overlap · "+related;
}
function displayLens(){
 const bar=$("lensBar");
 bar.hidden=page!=="personal"||!lensData||pending;
 if(bar.hidden)return;
 $("lensOriginal").textContent=lensData.method||"EqualRank";
 $("lensOriginal").setAttribute("aria-pressed",String(!lensChoice));
 $("lensTry").setAttribute("aria-pressed",String(lensChoice));
 $("lensTry").disabled=!!lensData.message;
 $("preferHindi").hidden=!lensChoice;
 $("preferHindi").setAttribute("aria-pressed",String(preferHindi));
 $("variety").hidden=!lensChoice||!lensData.variety||lensData.mix.length<2;
 $("variety").setAttribute("aria-pressed",String(varied));
 $("lensPicker").hidden=!lensChoice||!lensData.options?.length;
 const select=$("lensGenre");
 if(document.activeElement!==select||JSON.stringify(lensData.options)!==select.dataset.tags){
   const labels=["Any genre",...lensData.options];
   select.replaceChildren(...labels.map((name,i)=>{const opt=node("option",name);opt.value=i?name:"";return opt;}));
   select.dataset.tags=JSON.stringify(lensData.options);
 }
 select.value=lensGenre;
 $("lensDescription").textContent=lensData.message||(!lensChoice?
   "Your original rankings. Try More like these to compare genres and plots.":
   (lensData.mix.length?lensData.overlap+" of "+lensData.mix.length+" also in your original top 10. Open Details to see the connections.":"No other matching films. Try Any genre."));
 if(lensChoice&&varied&&lensData.mix.length>1){
  const changed=lensData.mix.some((item,i)=>item.movieId!==list[i].movieId);
  $("lensDescription").textContent=changed?"Same "+list.length+" films. Similar titles and repeated matches to one like are spaced out.":"Same films, same order. No change needed by the variety rule.";
 }
 if(lensChoice&&preferHindi&&lensData.mix.length){
  const n=lensData.mix.filter(x=>x.lang==="hi").length;
  const info=n?n+" of "+lensData.mix.length+" originally in Hindi. Other languages can still appear.":"No close Hindi matches in this list. Showing the best available matches across languages.";
  $("lensDescription").textContent=info+(varied&&lensData.mix.length>1?" "+$("lensDescription").textContent:"");
 }
 const how=$("lensExplanation");
 how.replaceChildren();
 how.append(node("p","The first list uses your installed ranker. More like these compares genres and plot words across the supported catalogue and gives a small boost to original picks. Audience scores do not affect the order."));
 if(lensChoice)how.append(node("p","More variety keeps your first pick, then favours different title openings and matches to different likes. It only changes the order. It guesses related titles from their names, not an official series list."));
 if(lensChoice){
  how.append(node("p","Prefer Hindi moves close Hindi originals up without excluding other languages. The first two slots of each three favour Hindi; the third uses the strongest remaining match in any language. The language comes from the original release, not dubbed audio."));
  if(lensGenre==="Thriller")how.append(node("p","Thriller requires the tag in MovieLens or the linked TMDB record. If you liked an action film, action thrillers get a small boost."));
 }
 if(lensData.thin?.length){
  how.append(node("p","Limited rating history for these likes (MovieLens through Sep 2022):"));
  for(const seed of lensData.thin.slice(0,5))how.append(node("div",seed.title+" · "+seed.count+" ratings of 4 or higher"));
 }
 how.append(node("p","These are starting points, not match percentages. Seen films stay out of both lists."));
}
function chooseLens(flag){
 if(page!=="personal"||!lensData||pending)return;
 lensChoice=flag;
 list=flag?preview():lensData.base;
 render();
}
$("lensOriginal").onclick=()=>chooseLens(false);
$("lensTry").onclick=()=>chooseLens(true);
$("variety").onclick=()=>{
 if(!lensData||pending||!lensChoice)return;
 varied=!varied;
 chooseLens(true);
};
$("preferHindi").onclick=()=>{
 if(!lensData||pending||!lensChoice)return;
 preferHindi=!preferHindi;
 openPage("personal",true);
};
$("lensGenre").onchange=()=>{
 lensGenre=$("lensGenre").value;
 openPage("personal",true);
};
function selected(kind) {return [...state.values()].filter(f=>f.kind===kind&&f.rankable!==false).map(f=>f.movieId);}
async function api(url,body) {
 const r=await fetch(url,body?{method:"POST",headers:{"Content-Type":"application/json","X-Cineverse":"studio"},body:JSON.stringify(body)}:{cache:"no-store"});
 const data=await r.json().catch(()=>({}));
 if(!r.ok)throw Error(data.error||"Could not load films. Please try again.");
 return data;
}
function film(f) {
 if(!cache.has(f.movieId)) {
   if(cache.size>=240)cache.delete(cache.keys().next().value);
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
  if(meta){meta.textContent=[year(f),genres(a)[0]].filter(Boolean).join(" · ");showScore(meta,a,"card");}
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
 if(page==="pair"&&f.rankable===false){
  t.append(node("span","Catalogue only","unranked"));
  if(kind)t.append(btn("Remove",()=>toggle(f,kind),"more"));
 }else if(page==="pair"&&!pairLists){
  for(const k of ["liked","seen"]){
   const active=friend.get(f.movieId)?.kind===k;
   const b=btn(k==="liked"?(active?"♥ Liked":"♡ Like"):(active?"✓ Seen":"Seen"),()=>friendToggle(f,k),active?"chosen":"");
   b.setAttribute("aria-pressed",String(active));t.append(b);
  }
 }else{
 for(const k of ["liked","seen"]){
  const on=kind===k;
  const b=btn(k==="liked"?(on?"♥ Liked":"♡ Like"):(on?"✓ Seen":"Seen"),()=>toggle(f,k),on?"chosen":"");
  b.setAttribute("aria-pressed",String(on));t.append(b);
 }
 }
 if(page!=="pair"||pairLists) t.append(saveButton(f,modal));
 if(!modal) t.append(btn("Details",()=>detail(f),"more"));
 return t;
}
let dialogId=0;
async function detail(f) {
 const id=++dialogId, box=$("detail"), body=$("body");
 const overview=node("p","Loading…","plot"), meta=node("div",facts(f),"meta"),
       copy=node("div",null,"copy"), titleNode=node("h2",title(f));
 titleNode.id="filmTitle";copy.append(titleNode,meta);
 if(f.alsoNamed)copy.append(node("p","Same title, different film. You liked "+datedLabel(f.alsoNamed)+".","lensSame"));
 if(f.evidence){
   copy.append(node("p",moodInfo(f),f.lang==="hi"?"lensHindi":"lensLang"));
   const why=node("div",null,"lensWhy");
   why.append(node("strong","Why this pick?"),node("p",lensFacts(f)));
   copy.append(why);
 }
 copy.append(overview,controls(f,true));
 if(page!=="pair"||pairLists)copy.append(starPanel(f));
 body.replaceChildren(cover(f,true),copy);
 if(!box.open)box.showModal();
 $("close").focus();box.scrollTop=0;
 const a=await film(f);
 if(id!==dialogId||!box.open)return;
 meta.textContent=facts(a);showScore(meta,a,"dialog");
 overview.textContent=a.overview||"No synopsis is available for this title.";
 if(a.rankable===false)copy.append(node("p","You can save this film. It won’t affect recommendations because it is outside the trained model.","meta"));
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
 $("headline").textContent=title(f);$("facts").textContent=facts(f);showScore($("facts"),f,"hero");$("summary").textContent=f.overview;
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

const friend=new Map(), guestPicks=new Map();
let user=null, revision=0, locked=true, pairLists=null, mode="alternate", creating=false;
let total=0, query="", pending=false, filters={}, suggestions=[];
const filterIds=["genre","exclude","first","last","minutes","only"];
const notice=msg=>{$("notice").textContent=msg;};
const sayError=msg=>{$("accountError").textContent=msg;};
function loadGuest(){
 try{
  for(const f of JSON.parse(localStorage.getItem(saved)||"[]")){
   if(Number.isInteger(f?.movieId)&&typeof f.title==="string"&&["liked","seen"].includes(f.kind))
    guestPicks.set(f.movieId,f);
  }
 }catch{local=false;}
}
function syncProfile(data){
 if(!plusReady||user!==data.user)loadExtras(data.user);
 user=data.user; revision=data.revision||0;
 state.clear();
 for(const f of user?data.films:guestPicks.values())state.set(f.movieId,f);
 $("avatar").textContent=user?user[0].toUpperCase():"G";
 $("who").textContent=user||"Guest";
 $("accountHint").textContent=user?"Account":"Sign in";
 $("profile").setAttribute("aria-label",user?"Account for "+user:"Guest · Sign in or create account");
}
function block(on){
 locked=on;
 for(const k of ["submitLogin","logout","copyPicks","exit","profile","createTab","signInTab","guest","skip"])$(k).disabled=on;
}
function tab(create){
 creating=create; sayError("");
 $("signInTab").classList.toggle("on",!create);
 $("createTab").classList.toggle("on",create);
 $("rules").hidden=!create;
 $("password").autocomplete=create?"new-password":"current-password";
 $("submitLogin").textContent=create?"Create account":"Sign in";
 $("accountTitle").textContent=create?"Create your account":"Save your films";
}
function unusedGuest(){
 return [...guestPicks.values()].filter(f=>!state.has(f.movieId)).map(({movieId,kind})=>({movieId,kind}));
}
function account(){
 if(locked)return;
 sayError("");$("loggedOut").hidden=!!user;$("loggedIn").hidden=!user;
 $("signedLabel").textContent=user?"LOCAL ACCOUNT":"GUEST MODE";
 if(!user){tab(false);$("access").reset();}
 else{
  $("accountTitle").textContent=user;
  $("accountStatus").textContent=state.size+" saved films on this computer. Sign out to return to your guest library.";
  const n=unusedGuest().length;
  $("offer").hidden=!n;
  $("importText").textContent="Copy "+n+" new guest "+(n===1?"film":"films")+" from this browser? Your existing account choices and the guest originals will stay as they are.";
 }
 if(!$("account").open)$("account").showModal();
}
async function enter(action){
 if(locked)return;
 block(true); sayError("");
 try{
  const data=await api("/api/profile/"+action,action==="logout"?{}:{name:$("username").value.trim(),password:$("password").value});
  $("access").reset(); $("account").close();
  syncProfile(data);friend.clear();pairLists=null;
  openPage("home");
  if(user&&unusedGuest().length){block(false);account();}
 }catch(e){sayError(e.message);}
 finally{block(false);}
}
async function update(changes){
 if(user){
  const data=await api("/api/profile/save",{user,revision,changes});
  syncProfile(data);
 }else{
  for(const {movieId,kind,film} of changes){
   if(kind==="remove")guestPicks.delete(movieId);
   else guestPicks.set(movieId,choice(film,kind));
  }
  try{localStorage.setItem(saved,JSON.stringify([...guestPicks.values()]));}catch{local=false;}
  syncProfile({user:null});
 }
 pairLists=null;
}
$("access").onsubmit=e=>{e.preventDefault();enter(creating?"register":"login");};
$("profile").onclick=account;
$("exit").onclick=$("skip").onclick=$("guest").onclick=()=>$("account").close();
$("logout").onclick=()=>enter("logout");
$("account").oncancel=e=>{if(locked)e.preventDefault();};
$("account").onclose=()=>{$("password").value="";};
$("createTab").onclick=()=>tab(true);$("signInTab").onclick=()=>tab(false);
$("copyPicks").onclick=async()=>{
 if(locked||!user)return;
 block(true);sayError("");
 try{
  await update(unusedGuest());
  $("account").close();openPage("library");
 }catch(e){sayError(e.message);}
 finally{block(false);}
};
function choice(f,kind){
 return {movieId:f.movieId,title:f.title,genres:f.genres||"",rankable:f.rankable!==false,kind};
}
function room(map,f,k){
 return map.get(f.movieId)?.kind===k||[...map.values()].filter(x=>x.kind===k).length<(k==="liked"?100:1000);
}
async function toggle(f,k){
 if(locked)return;
 if($("detail").open)$("detail").close();
 if(!room(state,f,k))return notice("Remove a film before adding another.");
 block(true);notice("");
 try{
  const kind=state.get(f.movieId)?.kind===k?"remove":k;
  await update([{movieId:f.movieId,kind,film:user?undefined:f}]);
  if(page==="personal"||page==="library"||page==="pair"||page==="similar")openPage(page,true);
  else if(page==="request"&&$("avoidPicks").checked)runRequest(false);
  else if(page==="watch"&&shelfMode==="plan")openPage("watch",true);
  else refresh();
 }catch(e){notice(e.message);}
 finally{block(false);}
}
function friendToggle(f,k){
 if($("detail").open)$("detail").close();
 if(!room(friend,f,k))return notice("Remove a friend pick first.");
 if(friend.get(f.movieId)?.kind===k)friend.delete(f.movieId);
 else friend.set(f.movieId,choice(f,k));
 pairLists=null; ++serial; clearTimeout(timer); pending=false; refresh();
}
function friendIds(k){return [...friend.values()].filter(f=>f.kind===k).map(f=>f.movieId);}
function seats(){
 if(!paired)return;
 const n=selected("liked").length,m=friendIds("liked").length;
 $("seatCount").textContent=n+" liked · "+selected("seen").length+" seen";
 $("mine").textContent=n?[...state.values()].filter(f=>f.kind==="liked"&&f.rankable!==false).slice(-4).map(title).join("  ·  "):"Add your own likes in Discover first.";
 const box=$("theirs");box.replaceChildren();
 if(!friend.size)box.textContent="Choose your friend’s favourites below.";
 for(const f of [...friend.values()].reverse()){
  const b=btn((f.kind==="liked"?"♥ ":"✓ ")+title(f)+" ×",()=>friendToggle(f,f.kind),"pill");
  b.title="Remove "+f.title; box.append(b);
 }
 $("pairGo").disabled=!n||!m;
 $("pairHint").textContent=!n?"Like a film in Discover to get started.":!m?"Add a like for your friend. Their choices stay separate and clear on reload.":"Films either person liked or saw are excluded. Your friend’s picks are temporary.";
 $("modes").hidden=!pairLists;
 for(const k of ["alternate","shared","compromise"])$(k).classList.toggle("on",mode===k);
}
async function scorePair(){
 if(!paired)return;
 clearTimeout(timer); const id=++serial;
 $("pairGo").disabled=true;notice("Comparing your two lists…");
 try{
  const result=await api("/api/pair",{likes:selected("liked"),partner:friendIds("liked"),seen:selected("seen"),partner_seen:friendIds("seen")});
  if(id!==serial)return;
  pairLists=result;mode="alternate";$("q").value="";openPage("pair",true);
 }catch(e){if(id===serial)notice(e.message);}
 finally{if(page==="pair")seats();}
}
function cards(films){
 const frag=document.createDocumentFragment();let position=$("grid").childElementCount;
 for(const f of films){
  const card=node("article",null,"film"),name=btn(title(f),()=>detail(f),"name");
  name.title=f.title;card.dataset.mid=f.movieId;card.dataset.index=position++;
  if(f.alsoNamed&&year(f))name.append(node("span"," ("+year(f)+")","lensYear"));
  const displayGenre=f.evidence&&lensGenre==="Thriller"&&f.thriller?(f.action?"Action thriller":"Thriller"):genres(f)[0];
  const summary=[f.alsoNamed?"":year(f),displayGenre].filter(Boolean).join(" · ");
  card.append(cover(f),name,node("small",summary));
  if(f.evidence){
    const label=originalLanguage(f.lang);
    if(label||preferHindi){
     const langLine=node("div",label?label+" original":(f.lang?"Original: "+f.lang.toUpperCase():"Language unknown"),f.lang==="hi"?"lensHindi":"lensLang");
     langLine.title=moodInfo(f);card.append(langLine);
    }
  }
  if(f.alsoNamed)card.append(node("div","Different film · You liked "+datedLabel(f.alsoNamed),"lensSame"));
  if(f.rankable===false)card.append(node("div","Library only · not scored","unranked"));
  if(f.evidence){
   const why=node("div",lensWhy(f),"lensNote");
   why.title=lensFacts(f);card.append(why);
  }
  if(f.note)card.append(node("div",f.note,"plusNote"));
  if(f.reserve&&page==="request")card.append(node("div",f.reserve+" min · "+(f.policy==="strict"?"audited":"upper estimate"),"plusNote"));
  if(f.lang&&!f.evidence&&page==="request")card.append(node("div",(originalLanguage(f.lang)||f.lang)+" original",f.lang==="hi"?"lensHindi":"lensLang"));
  if(f.seatA)card.append(node("div","Your rank #"+f.seatA+" · Friend #"+f.seatB,"ranks"));
  card.append(controls(f));frag.append(card);
 }
 $("grid").append(frag);
}
function searching(){return page==="search"||(page==="pair"&&paired&&!pairLists);}
function counts(){
 const count=list.length.toLocaleString("en-US")+" of "+total.toLocaleString("en-US");
 $("searchCount").textContent=searching()&&query?"Showing "+count:"";
 $("progress").textContent="Showing "+count;
 $("pager").hidden=!(searching()&&query&&list.length>0);
 $("loadMore").hidden=list.length>=total;
 $("loadMore").disabled=pending;
 $("loadMore").textContent=pending?"Loading…":"Load more";
}
function refresh(){
 const n=selected("liked").length,all=state.size;
 $("count").textContent=all||"";
 $("hero").hidden=page!=="home"||!order.length;
 if(page==="home")spotlight();
 for(const id of ["home","personal","library","pairNav"])$(id).classList.toggle("active",id===page||id==="pairNav"&&page==="pair");
 $("action").hidden=page==="pair";
 $("action").textContent=page==="personal"?"Edit my films":page==="library"&&!n?"Find films":"Get my top 10 →";
 $("action").disabled=!n&&page!=="library"&&page!=="personal";
 const likes=[...state.values()].filter(f=>f.kind==="liked").length;
 const ignored=all-n-selected("seen").length;
 const choices=likes+" liked · "+(all-likes)+" seen only"+(ignored?" · "+ignored+" outside the model":"");
 $("sub").textContent=page==="personal"?(n?method+" · Based on "+n+" liked "+(n===1?"film":"films"):"Like a film in Discover to see your recommendations."):
  page==="library"?choices+" · Tap a selected choice to remove it.":
  page==="pair"?(!paired?"":pairLists?(mode==="alternate"?"Take turns starting with you. Repeated films are skipped.":"Best average rank across both lists. Compare the choices together."):"Like and Seen below apply to your friend, not your own library."):
  page==="search"&&!list.length&&!pending?"No matches. Try another title or reset the filters.":
  n||all?choices:"Like a film to begin. Seen films stay out of your top 10.";
if(page==="personal"&&!pending&&n>0&&n<=2){
  $("sub").textContent+=" · Try liking a few more films that match what you want tonight.";
 }
 if(page==="personal"&&lensData&&!pending){
  $("heading").textContent=lensChoice?"More like these":"Your top 10";
  if(lensChoice)$("sub").textContent="Based on "+n+" liked "+(n===1?"film":"films")+(lensGenre?" · "+lensGenre+" films only":" · All genres")+(preferHindi?" · Hindi preferred":"");
 }
 if(page==="pair")seats();
 for(const el of $("grid").children){
  const f=list[Number(el.dataset.index)];
  if(f)el.querySelector(".tools").replaceWith(controls(f));
 }
 if(window.plusActive)plusRefresh();
 if(!local&&!user)notice("Guest storage unavailable. Choices last for this visit.");
}
function render(){
 displayLens();
 observer.disconnect();
 $("pairPanel").hidden=page!=="pair";
 $("heading").textContent=({home:"Pick your favourites",personal:"Your top 10",library:"My films",search:"Search results",pair:!paired?"":pairLists?(mode==="alternate"?"Options for both of you":"Shared shortlist"):"Your friend’s films"})[page];
 $("heading").hidden=page==="pair"&&!paired;
 $("filterBar").hidden=page!=="home"&&!searching();
 $("filters").hidden=$("filterBar").hidden||$("filtersBtn").getAttribute("aria-expanded")!=="true";
 $("only").disabled=page==="pair";
 $("only").checked=page==="pair"||!!filters.only;
 $("applied").textContent=Object.keys(filters).length||"";
 $("clearFilters").hidden=!Object.keys(filters).length;
 $("tips").replaceChildren();
 if(suggestions.length){
  $("tips").append(node("span","Did you mean"));
  for(const s of suggestions)$("tips").append(btn(s,()=>{$("q").value=s;searchNow();},"quiet"));
 }
 $("grid").replaceChildren();refresh();cards(list);counts();plusRender();
}


function params(){
 const options=new URLSearchParams(filters);
 if($("q").value.trim())options.set("q",$("q").value.trim());
 if(page==="pair")options.set("only","1");
 return String(options);
}
async function openPage(next,stay=false){
 clearTimeout(timer);
 const id=++serial;
 if(next!=="personal"||!stay)plusSummary=null;
 if(next!=="search"&&next!=="pair")$("q").value="";
 if(next==="search"&&!$("q").value.trim()&&!Object.keys(filters).length)next="home";
 if(next!=="pair")pairLists=null;
 if(next!=="request")requestFilms=[];
 if(next!=="search"&&next!=="pair")resetFields();
 if(next!=="personal"||page!=="personal"||!stay){
  lensChoice=false;varied=false;preferHindi=false;lensGenre="";$("lensHow").open=false;
 }
 lensData=null;
 page=next; pending=false;method=""; query=""; list=[]; total=0; suggestions=[];
 notice("");
 if(!stay)window.scrollTo(0,0);
 try{
  if(next==="home")list=starters.filter(f=>f.movieId!==order[index]?.movieId);
  if(next==="library")list=[...state.values()].reverse();
  if(searching()){
   if(next==="pair"&&!$("q").value.trim()&&!Object.keys(filters).length)list=starters;
   else{
    query=params();pending=true;render();
    const data=await api("/api/catalogue?"+query);
    if(id!==serial)return;
    pending=false;list=data.films;total=data.total;suggestions=data.suggestions;
   }
  }
  if(page==="pair"&&pairLists)list=pairLists[mode];
  if(page==="watch"){
   pending=true;render();
   await extrasLoaded;
   const movies=await getSavedFilms();
   if(id!==serial)return;
   savedMovies=movies;pending=false;list=watchFilms();
  }
  if(page==="similar"){
   pending=true;render();
   const out=await plus("similar",{movieId:similarFilm.movieId,blocked:[...state.keys()]});
   if(id!==serial)return;
   list=out.films;pending=false;
  }
  if(page==="request"){list=requestFilms.slice();total=requestTotal;}

  if(page==="personal"&&selected("liked").length){
   pending=true;render();notice("Finding your next film…");
   const payload={liked:selected("liked"),seen:selected("seen")};
   if(lensGenre&&lensGenre!=="Thriller"&&!payload.liked.some(m=>genres(state.get(m)).includes(lensGenre)))lensGenre="";
   let r;
   try{
    r=await api("/api/lens",{...payload,focus:lensGenre,preferHindi});
   }catch(e){
    if(id!==serial)return;
    const original=await api("/api/recommend",payload);
    r={...original,base:original.films||original.movies||original.recommendations||[],mix:[],options:[],message:"Preview unavailable. Showing your original recommendations."};
   }
   if(id!==serial)return;
   if(r.status!=="ok")throw Error("Choose another supported film.");
   lensData=r;if(r.message){lensChoice=false;preferHindi=false;}
   list=lensChoice?preview():r.base;method=r.method||"EqualRank";pending=false;
  }
  if(id!==serial)return;
  notice("");render();
 }catch(e){if(id===serial){pending=false;render();notice(e.message);}}
}
async function appendPage(){
 if(pending||!query||!searching()||list.length>=total)return;
 const id=serial, start=list.length;
 pending=true;counts();notice("");
 try{
  const data=await api("/api/catalogue?"+query+"&offset="+start);
  if(id!==serial)return;
  if(data.offset!==start||data.total!==total||!data.films.length)throw Error("Results changed. Please repeat this search.");
  list.push(...data.films);cards(data.films);
  // Retain previous rows and show the beginning of the new page, not the footer.
  const firstNew=$("grid").children[start];
  if(firstNew){
   firstNew.scrollIntoView({block:"start"});
   firstNew.querySelector(".cover").focus({preventScroll:true});
  }
 }catch(e){if(id===serial)notice(e.message);}
 finally{if(id===serial){pending=false;counts();}}
}
function resetFields(){
 filters={};
 for(const id of filterIds){
  if(id==="only")$(id).checked=false;
  else $(id).value="";
 }
 $("filtersBtn").setAttribute("aria-expanded","false");
}
function searchNow(){
 const pair=page==="pair"&&paired;
 if(pair)pairLists=null;
 openPage(pair?"pair":"search",true);
 window.scrollTo(0,0);
}
$("search").onsubmit=e=>{e.preventDefault();searchNow();};
$("q").oninput=()=>{++serial;$("loadMore").disabled=true;clearTimeout(timer);timer=setTimeout(searchNow,330);};
$("filtersBtn").onclick=()=>{
 $("filters").hidden=!$("filters").hidden;
 $("filtersBtn").setAttribute("aria-expanded",String(!$("filters").hidden));
};
$("apply").onclick=()=>{
 for(const id of ["first","last","minutes"])if(!$(id).reportValidity())return;
 filters={};
 for(const id of filterIds){
  if(id==="only"){if($(id).checked&&page!=="pair")filters.only="1";}
  else if($(id).value)filters[id]=$(id).value;
 }
 searchNow();
};
$("filters").onkeydown=e=>{if(e.key==="Enter"&&e.target.tagName==="INPUT"){e.preventDefault();$("apply").click();}};
$("clearFilters").onclick=()=>{resetFields();searchNow();};
$("loadMore").onclick=appendPage;
$("close").onclick=()=>$("detail").close();
$("detail").onclick=e=>{if(e.target===$("detail"))$("detail").close();};
$("prev").onclick=()=>{spotlight(-1);openPage("home",true);};
$("next").onclick=()=>{spotlight(1);openPage("home",true);};
$("like").onclick=()=>toggle(order[index],"liked");
$("seen").onclick=()=>toggle(order[index],"seen");
$("info").onclick=()=>detail(order[index]);
for(const k of ["home","personal","library"])$(k).onclick=()=>openPage(k);
$("action").onclick=()=>openPage(page==="personal"?(state.size?"library":"home"):selected("liked").length?"personal":"home");
$("pairNav").onclick=()=>{pairLists=null;$("q").value="";resetFields();openPage("pair");};
$("endPair").onclick=()=>{friend.clear();pairLists=null;openPage("home");};
if(paired){
 $("edit").onclick=()=>openPage("library");
 $("pickFriend").onclick=()=>{pairLists=null;$("q").value="";openPage("pair",true);$("q").focus();};
 $("pairGo").onclick=scorePair;
 for(const k of ["alternate","shared","compromise"])$(k).onclick=()=>{mode=k;openPage("pair",true);};
}
async function launch(){
 loadGuest();block(true);
 try{
  syncProfile(await api("/api/profile"));
  block(false);openPage("home");
 }catch(e){
  notice("Could not read your profile. Reload before making changes. "+e.message);
 }
}
window.addEventListener("pageshow",e=>{if(e.persisted)location.reload();});
// Launch after the Studio Plus controls are ready.

