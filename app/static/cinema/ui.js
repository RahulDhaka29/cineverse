const $=id=>document.getElementById(id), state=new Map(), saved="cineverse.picks.v1";
const starter=new Map(starters.map(f=>[f.movieId,f])), pending=new Map();
let page="home", list=[], serial=0, timer, method="", local=true;
try{for(const f of JSON.parse(localStorage.getItem(saved)||"[]"))if(Number.isInteger(f.movieId))state.set(f.movieId,f)}
catch{local=false}
function node(tag,text,cls){
 const n=document.createElement(tag);n.className=cls||"";n.textContent=text||"";return n
}
function btn(label,fn,cls){const b=node("button",label,cls);b.onclick=fn;return b}
function label(f){return f.title.replace(/\s*\(\d{4}\)\s*$/,"").replace(/^(.*), (The|An|A)$/,"$2 $1")}
function year(f){return f.title.match(/\((\d{4})\)$/)?.[1]||""}
function selected(kind){return [...state.values()].filter(f=>f.kind===kind).map(f=>f.movieId)}
async function api(url,body){
 const r=await fetch(url,body?{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)}:{});
 if(!r.ok)throw Error("Could not load films. Check the Flask terminal and retry.");
 return r.json()
}
function art(f){
 if(!enabled||f.mapped===false)return Promise.resolve({});
 if(!pending.has(f.movieId))pending.set(f.movieId,api("/api/art/"+f.movieId).catch(()=>{
 pending.delete(f.movieId);$("notice").textContent="Artwork service unavailable. Recommendations still work.";return {}}))
 return pending.get(f.movieId)
}
const observer=new IntersectionObserver(entries=>{
 for(const e of entries)if(e.isIntersecting){observer.unobserve(e.target);e.target.loadArt()}
},{rootMargin:"150px"});
function cover(f,modal=false){
 const c=modal?node("div",null,"cover"):btn("",()=>detail(f),"cover");
 c.setAttribute("aria-label","Details for "+f.title);c.style.setProperty("--tone",(f.movieId*137)%360);
 c.append(node("strong",label(f)));
 function draw(src){
 if(!src||!c.isConnected)return;
 const img=new Image();img.alt="";img.onload=()=>c.querySelector("strong").after(img);img.src=src
 }
 c.loadArt=()=>{const src=starter.get(f.movieId)?.poster;if(src)draw(src);else art(f).then(a=>draw(a.poster))};
 observer.observe(c);
 if(f.rank&&!modal)c.append(node("em",String(f.rank)));
 return c
}
function controls(f){
 const t=node("div",null,"tools"), kind=state.get(f.movieId)?.kind;
 for(const k of ["liked","seen"]){
 const on=kind===k;
 const b=btn(k==="liked"?(on?"♥ Liked":"♡ Like"):(on?"✓ Seen":"Seen"),()=>toggle(f,k),on?"chosen":"");
 b.setAttribute("aria-pressed",String(on));t.append(b)
 }
 return t
}
async function detail(f){
 const body=$("body"), description=node("p",""),meta=node("small",year(f));
 body.replaceChildren(cover(f,true),node("h2",label(f)),meta,description,controls(f));
 $("detail").showModal();
 const [info,extra]=await Promise.all([api("/api/film/"+f.movieId).catch(()=>f),art(f)]);
 meta.textContent=[year(f),info.genres?.replaceAll("|"," · ")].filter(Boolean).join(" · ");
 description.textContent=extra.overview||""
}
function render(){
 observer.disconnect();
 const n=selected("liked").length, all=state.size;
 $("hero").hidden=page!=="home"||!starter.has(109487);
 $("count").textContent=all||"";
 for(const id of ["home","personal","library"])$(id).classList.toggle("active",id===page);
 $("like").textContent=state.get(109487)?.kind==="liked"?"♥ Liked":"♡ I liked this";
 $("seen").textContent=state.get(109487)?.kind==="seen"?"✓ Seen":"Mark seen";
 $("heading").textContent=({home:"Pick your favourites",personal:"Your top 10",library:"My films",search:"Search results"})[page];
 $("action").textContent=page==="personal"?"Edit my films":page==="library"&&!n?"Find films":"Get my top 10 →";
 $("action").disabled=!n&&page!=="library"&&page!=="personal";
 $("sub").textContent=page==="personal"?(n?method+" · Based on "+n+" liked film"+(n===1?"":"s"):"Like a film in Discover to see your recommendations."):
 page==="library"?n+" liked · "+(all-n)+" seen only. Tap an active choice to remove it.":
 page==="search"&&!list.length?"No matches. Try a shorter title or another year.":
 n?n+" liked · "+(all-n)+" seen only":"Like a film to start. Seen films stay out of your top 10.";
 $("grid").replaceChildren();
 for(const f of list){
 const card=node("article",null,"film"),name=btn(label(f),()=>detail(f),"name");
 name.title=f.title;
 card.append(cover(f),name,node("small",[year(f),f.genres?.split("|")[0]].filter(Boolean).join(" · ")),controls(f));
 $("grid").append(card)
 }
 if(!local)$("notice").textContent="Browser storage unavailable. Choices last for this visit."
}
function toggle(f,kind){
 $("detail").close();
 if(state.get(f.movieId)?.kind===kind)state.delete(f.movieId);
 else{
 if(selected(kind).length>=(kind==="liked"?100:1000)){$("notice").textContent="Remove a film before adding another.";return}
 state.set(f.movieId,{movieId:f.movieId,title:f.title,genres:f.genres,kind})
 }
 try{localStorage.setItem(saved,JSON.stringify([...state.values()]))}catch{local=false}
 if(page==="personal")return openPage("personal",true);
 if(page==="library")list=[...state.values()].reverse();
 render()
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
 if(next==="home")films=starters.filter(f=>f.movieId!==109487);
 if(next==="library")films=[...state.values()].reverse();
 if(next==="search")films=await api("/api/search?q="+encodeURIComponent(q));
 if(next==="personal"&&selected("liked").length){
 $("notice").textContent="Finding your next film…";
 const result=await api("/api/recommend",{liked:selected("liked"),seen:selected("seen")});
 if(result.status!=="ok")throw Error("Choose another supported film.");
 films=result.films;algorithm=result.method
 }
 if(id!==serial)return;
 $("notice").textContent="";page=next;list=films;method=algorithm;render()
 }catch(e){if(id===serial)$("notice").textContent=e.message}
}
$("close").onclick=()=>$("detail").close();
$("like").onclick=()=>toggle(starter.get(109487),"liked");
$("seen").onclick=()=>toggle(starter.get(109487),"seen");
for(const tab of ["home","personal","library"])$(tab).onclick=()=>openPage(tab);
$("action").onclick=()=>openPage(page==="personal"?(state.size?"library":"home"):selected("liked").length?"personal":"home");
$("search").onsubmit=e=>{e.preventDefault();openPage("search")};
$("q").oninput=()=>{serial++;clearTimeout(timer);timer=setTimeout(()=>openPage("search"),350)};
openPage(selected("liked").length?"personal":"home");
