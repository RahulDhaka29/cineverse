"use strict";
// Studio Plus · separate guest and signed-in stores. Never send a guest's queue to a login.
const guestKey='cineverse.later.v1', extrasURL='/api/profile/extras';
let plusReady=false,extrasLoaded=Promise.resolve(),extraUser=null,extraRev=0,extras=new Map(),extraBusy=false,libraryEpoch=0;
let shelfMode="later",savedMovies=[],similarFilm=null,plusSummary=null,summaryId=0,liveNote="";
let requestFilms=[],requestTotal=0,requestPage=null,requestNo=0;
const plus=(url,body)=>api("/api/plus/"+url,body);
function watchRows(){return [...extras.values()].filter(e=>e.watch);}
function watchFilms(){
 if(shelfMode==="plan")return [];
 return savedMovies.filter(f=>shelfMode==="later"?extras.get(f.movieId)?.watch:extras.get(f.movieId)?.stars);
}
function safeEntries(rows){
 if(!Array.isArray(rows))throw Error('Reload to refresh saved films.');
 return new Map(rows.filter(v=>Number.isSafeInteger(v?.movieId)&&typeof v.watch==="boolean"&&Number.isInteger(v.stars)&&v.stars>=0&&v.stars<=5&&(v.watch||v.stars)).map(v=>[v.movieId,v]));
}
function hint(m){
 const t=$("plusToast");t.textContent=m;t.hidden=false;
 clearTimeout(hint.wait);hint.wait=setTimeout(()=>t.hidden=true,3200);
}
function loadExtras(account){
 const epoch=++libraryEpoch;
 extraUser=account;extras.clear();extraRev=0;plusReady=false;extraBusy=false;shelfMode='later';savedMovies=[];plusSummary=null;sessionEdits.clear();
 requestFilms=[];requestPage=null;requestTotal=0;requestNo++;similarFilm=null;
 $("plusPanel").replaceChildren();$("extraRow").replaceChildren();$("plusTop").replaceChildren();$("shelfBar").replaceChildren();
 if($("detail").open)$("detail").close();
 extrasLoaded=(async()=>{
  try{
   if(account){
    const a=await api(extrasURL);
    if(epoch!==libraryEpoch)return;
    if(a.user!==account)throw Error("Account changed. Reload this tab.");
    extras=safeEntries(a.entries);extraRev=a.rev;
   }else{
    try{extras=safeEntries(JSON.parse(localStorage.getItem(guestKey)||'[]'));}catch{local=false;extras=new Map();}
   }
   plusReady=true;
  }catch(e){if(epoch===libraryEpoch)hint(e.message);}
  if(epoch===libraryEpoch)syncExtras();
 })();
}
function syncExtras(){
 $("watchCount").textContent=watchRows().length||"";
 document.querySelectorAll("[data-watch]").forEach(b=>{
   const on=!!extras.get(+b.dataset.watch)?.watch;
   b.textContent=b.dataset.long?(on?"✓ Saved":"＋ Watchlist"):(on?"✓":"＋");
   b.title=(on?"Remove from watchlist":"Save to watchlist")+" · "+b.dataset.label;
   b.setAttribute("aria-label",b.title);b.setAttribute("aria-pressed",String(on));
   b.disabled=extraBusy||!plusReady;
 });
 document.querySelectorAll("[data-star]").forEach(b=>{
  let r=extras.get(+b.dataset.star)?.stars||0;
  b.setAttribute("aria-pressed",String(r===+b.dataset.value));
  b.classList.toggle("lit",Number(b.dataset.value)<=r);
  b.disabled=extraBusy||!plusReady;
 });
 for(const out of document.querySelectorAll('[data-mystar]')){
   let r=extras.get(+out.dataset.mystar)?.stars||0;
   out.textContent=r?"Your rating · "+r+"/5":"Your rating";
 }
}
async function editExtra(f,patch){
 if(locked||!plusReady||extraBusy||extraUser!==user)return;
 const owner=user, epoch=libraryEpoch, mid=f.movieId, next=new Map(extras);
 const row={movieId:mid,watch:false,stars:0,...next.get(mid),...patch};
 if(row.watch||row.stars)next.set(mid,row);else next.delete(mid);
 if(next.size>2000)return hint("Remove a saved item before adding another.");
 extraBusy=true;syncExtras();
 try{
  if(owner){
   const out=await api(extrasURL,{user:owner,rev:extraRev,entries:[...next.values()]});
   if(epoch!==libraryEpoch||owner!==user)return;
   if(out.user!==owner)throw Error("Account changed. Reload this tab.");
   extras=safeEntries(out.entries);extraRev=out.rev;
  }else{
   try{localStorage.setItem(guestKey,JSON.stringify([...next.values()]));}catch{local=false;}
   extras=next;
  }
  hint((patch.stars!=null?(patch.stars?"Your rating: "+patch.stars+"/5":"Rating cleared"):row.watch?"Saved to Watchlist":"Removed from Watchlist")+(!user&&!local?" · this visit only":""));
  if(page==="watch"){
   if(shelfMode!=="plan"){list=watchFilms();render();}
   else openPage("watch",true);
  }
  if(page==="personal"&&patch.stars!=null){plusSummary=null;personalTools();}
 }catch(e){hint(e.message);}
 finally{if(epoch===libraryEpoch){extraBusy=false;syncExtras();}}
}
function saveButton(f,modal=false){
 const m=f.movieId,on=!!extras.get(m)?.watch;
 const b=btn(modal?(on?"✓ Saved":"＋ Watchlist"):(on?"✓":"＋"),()=>editExtra(f,{watch:!extras.get(m)?.watch}),"saveWatch");
 b.dataset.watch=m;b.dataset.label=f.title;
 if(modal)b.dataset.long="true";
 b.title=(on?"Remove from watchlist":"Save to watchlist")+" · "+f.title;
 b.setAttribute("aria-label",b.title);b.setAttribute("aria-pressed",String(on));b.disabled=extraBusy||!plusReady;
 return b;
}
function starPanel(f){
 const box=node("div",null,"starPanel"),label=node("strong"),bar=node("div",null,"starBtns");
 label.dataset.mystar=f.movieId;
 const r=extras.get(f.movieId)?.stars||0;label.textContent=r?"Your rating · "+r+"/5":"Your rating";
 for(let j=1;j<=5;j++){
  const b=btn("★",()=>editExtra(f,{stars:j}),j<=r?"lit":"");
  b.dataset.star=f.movieId;b.dataset.value=j;b.setAttribute("aria-label",j+(j===1?" star":" stars"));b.setAttribute("aria-pressed",String(r===j));bar.append(b);
 }
 const clear=btn("Clear",()=>editExtra(f,{stars:0}),"plusText");clear.dataset.star=f.movieId;clear.dataset.value=0;bar.append(clear);
 box.append(label,bar,node("p","Stars inform a separate taste preview. Like and Seen control your top 10.","plusSmall"));
 if(f.rankable!==false)box.append(btn("Find similar films →",()=>{$("detail").close();similarFilm=f;openPage("similar");},"plusText"));
 return box;
}
async function getSavedFilms(){
 const ids=[...extras.keys()].reverse();
 if(!plusReady)throw Error("Reload to restore the watchlist.");
 return ids.length?(await plus("library",{ids})).films:[];
}
function shelf(which){
 if($("detail").open)$("detail").close();
 shelfMode=which;openPage("watch");
}
function tabButton(t,active,fn){
 const b=btn(t,fn,"plusPill");b.setAttribute("aria-pressed",String(!!active));return b;
}
function plusRefresh(){
 $("watchNav").classList.toggle("active",page==="watch");
 $("action").hidden=["pair","watch","request","similar"].includes(page);
 if(page==="pair"&&pairLists&&mode==="compromise"){
  $("heading").textContent="Meet halfway";
  $("sub").textContent="First, a film that ranks well for both of you. Then two different picks from the alternating list. You decide what to watch.";
 }
 if(page==="watch"){
  $("heading").textContent=({later:"Watchlist",stars:"My ratings",plan:"Plan a movie night"})[shelfMode];
  $("sub").textContent=pending?"Reading your films…":(user?"Saved to your account.":"Saved in this browser.")+" Adding a film here doesn’t mark it as liked or watched.";
 }
 if(page==="request"){
  $("heading").textContent="Ask for a film";$("sub").textContent="Use a title in quotes, genres, years or a time limit.";
 }
 if(page==="similar"){
  $("heading").textContent="Similar to "+title(similarFilm);
  $("sub").textContent=pending?"Comparing plots and genres…":"Shared genres and plot words · Excludes your liked and seen films.";
 }
 syncExtras();
}
function plusRender(){
 const top=$("plusTop"),bar=$("shelfBar"),extra=$("extraRow"),panel=$("plusPanel");
 top.replaceChildren();bar.replaceChildren();extra.replaceChildren();
 top.hidden=bar.hidden=extra.hidden=true;
 panel.hidden=page!=="request";
 if(page!=="request")panel.replaceChildren();
 $("askNav").hidden=page==="pair";
 plusRefresh();
 if(page==="request"){askView();return;}
 if(page==="library"){
  bar.hidden=false;bar.append(btn("Watchlist ("+watchRows().length+")",()=>shelf("later"),"plusPill"),btn("My ratings",()=>shelf("stars"),"plusPill"),btn("Plan a movie night →",()=>shelf("plan"),"plusPill"));
 }
 if(page==="watch"){
  bar.hidden=false;
  for(const [k,v] of [["later","Watchlist"],["stars","My ratings"],["plan","Plan a movie night"]])
   bar.append(tabButton(v,shelfMode===k,()=>shelf(k)));
  if(!pending){
   if(shelfMode==="plan"){top.hidden=false;planner(top);}
   else if(!list.length){
    top.hidden=false;
    top.append(node("p",shelfMode==="later"?"Add films with ＋ on a poster or in Film details.":"Open a film’s Details and select one to five stars.","plusMsg"),btn("Discover films →",()=>openPage("home"),"plusText"));
   }else if(shelfMode==="stars"){
    $("sub").textContent=list.length+(list.length===1?" film":" films")+" rated · Open Details to change a rating. EqualRank uses likes, not stars.";
    for(const card of $("grid").children){
     const value=extras.get(+card.dataset.mid)?.stars;
     card.querySelector(".tools").before(node("div","★ "+value+"/5 · Your rating","plusNote"));
    }
   }
  }
 }
 if(page==="personal"&&!pending)personalTools();
 if(page==="similar"&&!pending){
  bar.hidden=false;
  bar.append(btn("‹ Back to Discover",()=>openPage("home"),"plusText"),btn("View "+title(similarFilm),()=>detail(similarFilm),"plusPill"));
  if(!list.length)$("sub").textContent="No unseen close matches are available for this title.";
 }
 if(page==="pair"&&pairLists){
  const b=$("modes");
  if(mode==="compromise")b.title="Experimental shortlist: first minimise the worse rank, then add two non-repeated options.";
  else b.removeAttribute("title");
 }
}


// Personal tools never re-order either existing tab. Scores are optional details only.
async function personalTools(){
 const top=$("plusTop"),extra=$("extraRow"),token=++summaryId;
 const liked=selected("liked"),n=liked.length;
 if(!n){
  top.hidden=false;top.append(node("p","Pick a few different favourites to start your profile.","plusMsg"),btn("Choose favourites",()=>openPage("home"),"plusText"));
  return;
 }
 await extrasLoaded;
 if(page!=="personal"||token!==summaryId||pending||!lensData)return;
 const payload={liked,seen:selected("seen"),entries:[...extras.values()].filter(e=>e.stars)};
 const key=JSON.stringify(payload);
 try{
  if(plusSummary?.key!==key){
   const d=await plus("personal",payload);
   if(page!=="personal"||token!==summaryId||pending||!lensData)return;
   if(d.base.join()!=lensData.base.map(m=>m.movieId).join())throw Error("Personal lists changed. Reload to compare the same films.");
   plusSummary={...d,key};
  }
  const d=plusSummary;
  top.hidden=false;top.replaceChildren();
  const block=node("div",null,"plusProfile"),copy=node("div"),group=node("div",null,"tagSet");
  copy.append(node("strong",n<5?"Your taste so far":"Your taste"),node("p",n<5?"Like "+(5-n)+" more supported "+(n===4?"film":"films")+" to round out your starter profile.":"Most frequent in your "+n+" supported likes.","plusSmall"));
  for(const [k,name] of [["genres","Genre"],["languages","Original language"],["decades","Release decade"]]){
   const f=d[k]?.[0];if(!f)continue;
   const label=k==="languages"?(originalLanguage(f.label)||f.label):f.label;
   const chip=node("span",label+" · "+f.n);chip.title=name+" in "+f.n+" of "+n+" likes";group.append(chip);
  }
  block.append(copy,group);
  const exp=node("details",null,"tasteExplanation"),cap=node("summary","Taste preview · "+d.scores.used+(d.scores.used===1?" eligible rating":" eligible ratings"));
  exp.append(cap,node("p","Your stars are separate from Like and Seen. Select stars in Details. A four or five counts as positive for this preview. Only films with the older taste data count toward five."));
  if(d.scores.used>=5){
   exp.append(node("p",d.scores.kind+" · Among your original top 10, ordered as before. These exploratory estimates refer to a 4+ rating if rated, not the chance you’ll watch. They are not validated for self-selected app ratings."));
   const v=node("div",null,"estimateRows");
   for(const f of lensData.base){
    const val=d.scores.estimates[f.movieId];
    if(val==null)continue;
    const row=node("div");row.append(btn(title(f),()=>detail(f),"plusLink"),node("span",val.toFixed(1)+"%"));v.append(row);
   }
   if(!v.children.length)v.append(node("p","No unrated top-10 films with an estimate."));
   exp.append(v);
  }else exp.append(node("p","Rate "+(5-d.scores.used)+" more eligible films to try this preview. It leaves EqualRank unchanged."));
  exp.append(btn("My ratings →",()=>shelf("stars"),"plusText"));
  top.append(block,exp);
  if(!d.explore.length)return;
  extra.replaceChildren();extra.hidden=false;
  extra.append(node("h2","Less-rated picks for you"),node("p","20–499 historical ratings · "+d.sources+" · Separate from your original top 10.","plusSmall"));
  const grid=node("div",null,"smallPicks");
  for(const f of d.explore){
   const row=node("article",null,"smallCard"),copy=node("div");
   copy.append(btn(title(f),()=>detail(f),"plusLink"),node("p",[year(f),genres(f)[0]].filter(Boolean).join(" · "),"plusSmall"),node("p",f.note,"plusNote"),controls(f));
   row.append(cover(f),copy);grid.append(row);
  }
  extra.append(grid);
 }catch(e){if(page==="personal"&&token===summaryId)notice("Additional rows unavailable. "+e.message);}
}

let requestText="",requestLanguage="",removePicks=true,permitEstimates=false;
function askView(){
 const box=$("plusPanel");
 if(!$("askForm")){
  // The HTML is static. Search text, error messages, film data and user labels use textContent.
  box.innerHTML=`<div class="askWrap">
  <form id="askForm">
    <label for="words">What are you looking for?</label>
    <div class="askLine"><input type="text" id="words" placeholder="Hindi thrillers after 2000 without horror" maxlength="160" required autocomplete="off">
    <select id="askLang" aria-label="Original language"><option value="">All originals</option></select>
    <button class="accent" id="askGo" type="submit">Find films →</button></div>
    <div class="askExamples"></div>
    <div class="askChecks"><label><input type="checkbox" id="avoidPicks"> Skip liked and seen</label>
    <label><input type="checkbox" id="askEst"> Allow time estimates</label>
    <details><summary>What can I ask?</summary>
    <p>Quote a title. Combine genres with AND or OR. Add a release year, decade, duration or a trailing “without” list. Use a language for originals only. Dubbed versions aren’t tracked.</p>
    <p>“Under two hours” allows 119 minutes. “Within two hours” leaves a five-minute buffer. Only 205 records have audited times; 13 more have upper estimates. Other titles stay out of timed results.</p>
    <p>Requests use rules and title similarity, not a chatbot. Filters exclude unknown values where needed. Ordinary search is still in the header.</p></details></div>
  </form><p id="askStatus" role="status"></p></div>`;
  $("words").value=requestText;$("askLang").value="";
  for(const k of ["hi","en","ta","te","ml","kn","mr","bn","ko","ja","fr","es"]){const opt=node("option",originalLanguage(k));opt.value=k;$("askLang").append(opt);}
  $("askLang").value=requestLanguage;$("avoidPicks").checked=removePicks;$("askEst").checked=permitEstimates;
  for(const text of ['Hindi thrillers','Action and Thriller without Horror','Comedy or Drama within two hours','"The Matrx (1999)"']){
    const b=btn(text,()=>{$("words").value=text;$("askLang").value="";runRequest(false);},"plusPill");b.type="button";box.querySelector(".askExamples").append(b);
  }
  $("askForm").onsubmit=e=>{e.preventDefault();runRequest(false);};
  $("words").oninput=$("askLang").onchange=$("askEst").onchange=$("avoidPicks").onchange=()=>{
   ++requestNo;requestPage=null;requestFilms=[];requestTotal=0;list=[];$("grid").replaceChildren();$("pager").hidden=true;$("askStatus").textContent="";$("askGo").disabled=false;
  };
 }
 const out=$("askStatus");out.textContent=liveNote;
 $("pager").hidden=!requestPage||!list.length;
 $("loadMore").hidden=list.length>=requestTotal;
 $("loadMore").disabled=false;
 $("progress").textContent=list.length+" of "+requestTotal.toLocaleString('en-US')+" films";
 if(requestPage)$("sub").textContent=liveNote;
}
async function runRequest(more){
 if(page!=="request")return;
 const form=$("askForm"),stamp=++requestNo,view=serial;
 if(!form)return;
 requestText=$("words").value.trim();requestLanguage=$("askLang").value;
 removePicks=$("avoidPicks").checked;permitEstimates=$("askEst").checked;
 if(!requestText)return $("words").focus();
 const payload={text:requestText,offset:more?list.length:0,lang:requestLanguage,estimates:permitEstimates,unseen:removePicks,blocked:removePicks?[...state.keys()]:[]};
 $("askGo").disabled=true;$("loadMore").disabled=true;
 if(!more){$("grid").replaceChildren();list=[];requestFilms=[];requestTotal=0;requestPage=null;$("pager").hidden=true;}
 $("askStatus").textContent="Searching the local catalogue…";$("sub").textContent="";
 try{
  const result=await plus("ask",payload);
  if(stamp!==requestNo||page!=="request"||view!==serial)return;
  if(more&&(result.matched!==requestTotal||result.films.some(f=>requestFilms.some(g=>g.movieId===f.movieId))))throw Error("Results changed. Run the request again.");
  requestPage=result; requestTotal=result.matched;
  requestFilms=more?requestFilms.concat(result.films):result.films;list=requestFilms.slice();
  let label=({suggestions:"Spelling suggestions, not an exact match",choose_title:"Multiple versions · choose by year",exact:"Exact title",browse:"Matching films",no_match:"No match"})[result.status]||"Results";
  const f=result.filters;
  const limits=[result.lang?originalLanguage(result.lang)+" only":"",f.genres_in?.join(f.genre_mode==="any"?" or ":" + "),result.excluded.length?"No "+result.excluded.join(" or "):"",f.year,f.year_from?"From "+f.year_from:"",f.year_to?"To "+f.year_to:"",f.budget_min?(f.budget_min-f.buffer_min)+" min max":"",f.supported_only?"Supported only":""].filter(Boolean);
  liveNote=[result.matched?label+" · "+result.matched.toLocaleString('en-US'):"No films matched these filters",...limits].join(" · ");
  if(f.budget_min)liveNote+=" · Limited runtime coverage"+(f.allow_estimates?" incl. estimates":"");
  if(result.unknown)liveNote+=" · Unknown genres excluded";
  $("grid").replaceChildren();cards(list);$("askStatus").textContent=liveNote;$("sub").textContent="";
  $("pager").hidden=!requestTotal;$("progress").textContent=list.length+" of "+requestTotal.toLocaleString('en-US')+" films";$("loadMore").hidden=list.length>=requestTotal;
  if(more)$("grid").children[payload.offset]?.scrollIntoView({block:"start"});
 }catch(e){if(stamp===requestNo&&page==="request")$("askStatus").textContent=e.message;}
 finally{if(stamp===requestNo&&page==="request"){$("askGo").disabled=false;$("loadMore").disabled=false;}}
}


// The watchlist persists. Start times, priorities and version-specific overrides are session edits.
const sessionEdits=new Map();
function localStamp(offset){
 const d=new Date();d.setDate(d.getDate()+offset);d.setHours(20,0,0,0);
 return new Date(d.getTime()-60000*d.getTimezoneOffset()).toISOString().slice(0,16);
}
function planner(host){
 const queue=node("div",null,"planList"),out=node("div",null,"timeline"),form=node("form",null,"planForm");
 form.id="planForm";out.id="planOut";out.setAttribute("role","status");
 form.innerHTML=`<div class="planLine">
 <label>Start<input id="t1" type="datetime-local" required></label>
 <label>Minutes<input id="w1" value="180" type="number" min="1" max="1440" required></label>
 <label>Films<select id="n1"><option>1</option><option>2</option></select></label></div>
 <div class="planLine" id="nextWindow" hidden>
 <label>Second start<input id="t2" type="datetime-local"></label><label>Minutes<input id="w2" value="240" type="number" min="1" max="1440"></label>
 <label>Films<select id="n2"><option>1</option><option>2</option></select></label></div>
 <label class="checkLine"><input type="checkbox" id="twoWindows"> Add a second session</label>
 <div class="planLine overhead">
 <label>Break between films (min)<input id="gap" type="number" min="0" max="180" value="10" required></label>
 <label>Buffer per session (min)<input id="buffer" type="number" min="0" max="180" value="5" required></label></div>
 <label class="checkLine"><input id="allowBounds" type="checkbox"> Include upper runtime estimates</label>
 <button type="submit" class="accent" id="makePlan">Build my plan →</button>`;
 const side=node("div",null,"lineup"),main=node("div",null,"planLayout"),actions=node("div",null,"plusTabs");
 const help=node("p","Pick up to 30 unseen films. Choose a priority from 1 to 5. If there’s no audited time, enter your edition’s length. This plan uses local time.","plusSmall");
 side.append(node("h3","Choose your line-up"),help,actions,queue);
 form.prepend(node("h3","Your time"),node("p","Exactly one or two films per session. No repeats.","plusSmall"));
 main.append(side,form);host.append(main,out);
 const footer=node("details",null,"tasteExplanation");
 footer.append(node("summary","How time and priorities work"),node("p","Maximise total priority across both sessions. For ties prefer fewer estimates, then a shorter total time, then lower film IDs. Times include one buffer per session. A break is added only between films."),node("p","The project’s audited table has 205 strict times and 13 estimates, not full-catalogue coverage. Gallery times are not automatically trusted. Your entries override the table for this plan only. Start times, priorities and edits are cleared on reload. The planner does not alter your top 10."));
 host.append(footer);
 $("t1").value=localStamp(0);$("t2").value=localStamp(1);
 const clearPlan=()=>{out.replaceChildren();++iteration;};
 let iteration=0;
 form.oninput=clearPlan;
 $("twoWindows").onchange=()=>{
   const active=$("twoWindows").checked;$("nextWindow").hidden=!active;
   $("t2").required=$("w2").required=active;$("t2").disabled=$("w2").disabled=!active;
   clearPlan();
 };
 $("twoWindows").onchange();
 let selectedRows=new Map();
 function populate(films,source){
  if(!host.contains(queue))return;
  clearPlan();queue.replaceChildren();selectedRows=new Map();
  const filtered=films.filter(f=>!state.has(f.movieId)&&!extras.get(f.movieId)?.stars);
  for(const i of actions.children)i.setAttribute("aria-pressed",String(i.dataset.source===source));
  help.textContent=(filtered.length<films.length?(films.length-filtered.length)+" liked, seen or rated skipped. ":"")+(filtered.length?"Pick up to 30 films. Enter missing runtimes in minutes. Priority 5 is highest.":"No unwatched films here. Save a film with ＋ or switch sources.");
  for(const f of filtered){
   const id=f.movieId,opts=sessionEdits.get(id)||{};
   const row=node("div",null,"planPick"),pick=node("input"),a=node("div"),field=node("input"),priority=node("select");
   const minutes=f.reserve,provenance=minutes?(f.policy==="estimated"?"Estimate ≤ ":"Audited · ")+minutes+" min":"Needs runtime";
   pick.type="checkbox";pick.setAttribute("aria-label","Include "+f.title);pick.checked=selectedRows.size<30;
   a.append(btn(title(f)+(year(f)?" ("+year(f)+")":""),()=>detail(f),"plusLink"),
       node("p",provenance,minutes?"plusSmall":"plusWarning"));
   field.type="number";field.min="1";field.max="1440";field.placeholder=minutes?String(minutes):"Min";
   field.title="Override runtime for this plan";field.setAttribute("aria-label","Runtime in minutes for "+f.title);
   field.value=opts.manual||"";
   priority.setAttribute("aria-label","Priority for "+f.title);
   for(let i=1;i<=5;i++){const o=node("option",i+" / 5");o.value=i;priority.append(o);}
   priority.value=opts.priority||Math.max(1,5-Math.floor((f.rank||6)/2)+1);if(!opts.priority&&!f.rank)priority.value=3;
   const note=()=>{
    sessionEdits.set(id,{manual:field.value,priority:+priority.value});clearPlan();
   };
   field.oninput=priority.onchange=note;pick.onchange=clearPlan;
   row.append(pick,a,field,priority);queue.append(row);selectedRows.set(id,{pick,field,priority,f});
  }
  if(!filtered.length)queue.append(btn("Find a film →",()=>openPage("home"),"plusText"));
 }
 const first=tabButton("Watchlist",true,()=>populate(savedMovies.filter(f=>extras.get(f.movieId)?.watch),"saved"));
 first.dataset.source="saved";actions.append(first);
 const other=tabButton("My top 10",false,async()=>{
   if(!selected("liked").length)return hint("Like a supported film to use your top 10.");
   const stamp=++iteration;
   other.disabled=true;
   try{
    const data=await plus("personal",{liked:selected("liked"),seen:selected("seen"),entries:[]});
    if(stamp===iteration&&page==="watch"&&host.contains(queue)){
     populate(data.queue.map((f,i)=>({...f,rank:i+1})),"base");
    }
   }catch(e){hint(e.message);}finally{other.disabled=false;}
 });
 other.dataset.source="base";actions.append(other);
 actions.append(btn("Clear selection",()=>{for(const v of selectedRows.values())v.pick.checked=false;clearPlan();},"plusText"));
 first.click();
 form.onsubmit=async e=>{
  e.preventDefault();clearPlan();
  const stamp=iteration;
  const ids=$("twoWindows").checked?[1,2]:[1];
  const payload={windows:ids.map(i=>({start:$("t"+i).value,count:+$("n"+i).value,minutes:+$("w"+i).value})),gap:+$("gap").value,buffer:+$("buffer").value,estimates:$("allowBounds").checked,queue:[]};
  const labels=new Map();
  for(const [m,{pick,field,priority,f}] of selectedRows){
    if(!pick.checked)continue;
    if(!field.checkValidity()){field.reportValidity();return;}
    payload.queue.push({movieId:m,priority:+priority.value,manual:field.value?Number(field.value):null});labels.set(m,title(f));
  }
  if(!payload.queue.length){out.append(node("p","Select at least one film first.","plusWarning"));return;}
  const go=$("makePlan");go.disabled=true;
  try{
   const d=await plus("plan",payload);
   if(stamp!==iteration||page!=="watch"||!host.contains(out))return;
   out.append(node("h3",d.steps.length?"Your schedule":"No feasible schedule"));
   if(d.reason)out.append(node("p",d.reason,"plusMsg"));
   if(d.skipped.length)out.append(node("p","Missing or unapproved times: "+d.skipped.map(m=>labels.get(m)).join(", ")+". Enter minutes or enable estimates where available.","plusWarning"));
   let last=0;
   for(const step of d.steps){
    if(step.session!==last){
     last=step.session;out.append(node("h4","Session "+step.session+"  ·  "+step.begin.slice(0,10),"plusNote"));
    }
    const r=node("div",null,step.movieId?"timelineFilm":"timelineGap");
    r.append(node("time",step.begin.slice(-5)+" – "+step.end.slice(-5)+(step.begin.slice(0,10)!==step.end.slice(0,10)?" (+1d)":"")),node("strong",step.label),node("span",step.minutes+"m"+(step.policy?" · "+step.policy:"")));
    out.append(r);
   }
   out.scrollIntoView({block:"nearest"});
  }catch(e){if(stamp===iteration)out.append(node("p",e.message,"plusWarning"));}
  finally{go.disabled=false;}
 };
}
function startPlus(){
 const toast=node("div",null,"plusToast");toast.id="plusToast";toast.setAttribute("role","status");toast.hidden=true;document.body.append(toast);
 $("watchNav").onclick=()=>shelf("later");$("askNav").onclick=()=>{requestFilms=[];requestTotal=0;requestPage=null;liveNote="";openPage("request");$("words")?.focus();};
 const more=$("loadMore").onclick;$("loadMore").onclick=()=>page==="request"?runRequest(true):more();
 window.plusActive=true;
 launch();
}
startPlus();

