"""CINEVERSE Studio Plus | personal relevance check. No installs; no profile writes.
Run with your local Plus server listening on 127.0.0.1:5000.
Creates a standalone scorecard, never modifies the app or its model.
"""
import json, random, sys, webbrowser
from pathlib import Path
from datetime import datetime
from urllib.request import build_opener, ProxyHandler, HTTPRedirectHandler, Request
from urllib.error import HTTPError, URLError
from http.client import HTTPException

ORIGIN='http://127.0.0.1:5000'
HEAD={'X-Cineverse':'studio','Content-Type':'application/json'}
PROFILES=[
 ('Hindi action thrillers','Action or suspense first. Prefer Hindi originals, but strong matches in other languages count.',[208433,107707,101640,83424,94969]),
 ('Family animation','Animated adventures with heart or humour for a family movie night.',[1,6377,50872,4886,3114]),
 ('Science fiction','Big sci-fi ideas, time travel or an adventure in space.',[2571,79132,109487,1270,260]),
 ('Crime and mystery','Dark crime, mysteries and psychological suspense.',[47,593,50,4226,1089]),
 ('Romantic comedy','A light, funny romance or an ensemble romantic comedy.',[1307,2572,2671,7293,6942]),
]
class Stop(Exception):pass
class LocalOnly(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):raise Stop("Unexpected redirect. Check your local port.")
client=build_opener(ProxyHandler({}),LocalOnly)

def fetch(path,data=None):
    req=Request(ORIGIN+path,headers=HEAD,data=None if data is None else json.dumps(data).encode())
    try:
        with client.open(req,timeout=120) as r:
            raw=r.read(3000000)
        if path=='/':return raw
        return json.loads(raw)
    except HTTPError as e:
        try:msg=json.loads(e.read(3200)).get('error','')
        except Exception:msg=''
        raise Stop(f'{path}: HTTP {e.code}. {msg} Check that plus.py is the running app.') from None
    except (HTTPException,URLError,TimeoutError,ValueError,OSError) as e:
        raise Stop(f'{path}: {e}. Start plus.py in another terminal. Leave it running.') from None

def require(b,t):
    if not b:raise Stop(t)

def collect():
    page=fetch('/')
    require(b'/static/plus/' in page,'This is not Studio Plus. Run plus.py rather than mood.py.')
    report=[]; tests=0; baseline={}; extra=[]; languages={}
    runkey=datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    rng=random.SystemRandom()
    def call(likes,seen=(),focus='',hi=False):
        nonlocal tests
        resp=fetch('/api/lens',dict(liked=likes,seen=list(seen),focus=focus,preferHindi=hi))
        require(isinstance(resp,dict) and resp.get('status')=='ok' and not resp.get('message'),
                'No complete comparison for '+str(likes)+'. Check the terminal and run mood.py --check.')
        for key in ['base','mix']:
            rows=resp.get(key)
            require(isinstance(rows,list) and len(rows)==10,key+' returned fewer or more than 10 for '+str(likes))
            ids=[]
            for row in rows:
                require(isinstance(row,dict) and type(row.get('movieId')) is int and isinstance(row.get('title'),str) and row['title'].strip(),'Missing ID or film title.')
                ids.append(row['movieId'])
                if row.get('lang'):languages[str(ids[-1])]=str(row['lang'])[:12]
            require(len(set(ids))==10,f'Duplicate movie ID in {key} for {likes}.')
            require(not (set(ids)&set(likes+list(seen))),f'Liked or Seen film returned by {key} for {likes}.')
        tests+=1
        return resp
    def mids(rows):return [v['movieId'] for v in rows]
    for k,(label,brief,seeds) in enumerate(PROFILES):
        print(f'{k+1}/5  {label}',flush=True)
        names=[]
        for j,mid in enumerate(seeds):
            f=fetch('/api/film/'+str(mid))
            require(f.get('movieId')==mid and isinstance(f.get('title'),str),f'Cannot confirm seed {mid}.')
            if any(f.get(key) is False for key in ('rankable','supported','recommendable','eligible')):
                raise Stop(f'This catalogue does not support {f["title"]} ({mid}). Replace only that seed ID in PROFILES with another supported choice of the same type.')
            names.append(f['title'])
        for n in (1,3,5):
            likes=seeds[:n]
            r=call(likes)
            row=dict(p=k,n=n,name=label,goal=brief,likes=names[:n])
            for key in ('base','mix'):
                row[key]=[dict(id=x['movieId'],t=x['title'],g=str(x.get('genres') or '').replace('|',' · ')) for x in r[key][:5]]
            report.append(row)
            if n==5:
                blocked=sorted({r[key][0]['movieId'] for key in ('base','mix')})
                call(likes,blocked)
                if k==0:
                    for prefer in (False,True):
                        trial=call(likes,focus='Thriller',hi=prefer)
                        require(mids(trial['base'])==mids(r['base']),'Original ranking changed in the focused comparison.')
                        require(all(f.get('thriller') for f in trial['mix']),'Thriller constraint failed.')
                        extra.append([dict(id=f['movieId'],t=f['title'],lang=f.get('lang','')) for f in trial['mix'][:5]])
    require(tests==22 and len(report)==15,'Incomplete run.')
    # Deduplicate judgments within each profile. The same film can fit different briefs differently.
    tasks=[]
    for i in range(5):
        group=[x for x in report if x['p']==i]
        rng.shuffle(group)
        for row in group:
            row['flip']=rng.randrange(2)
            tasks.append(row)
    return dict(run=runkey,rows=tasks,bonus=extra,languages=languages,tests=tests)

def launch():
    print('CINEVERSE  |  Local profile test. No account or cookies used.')
    data=collect()
    js=json.dumps(data,ensure_ascii=True,allow_nan=False).replace('<',r'\u003c').replace('>',r'\u003e').replace('&',r'\u0026')
    markup=HTML.replace('/*TEST-DATA*/',js)
    path=Path.cwd()/('cineverse_review_'+data['run']+'.html')
    with path.open('x',encoding='utf-8') as out:out.write(markup)
    print(f'PASS | {data["tests"]} paired requests: 15 comparisons, 5 Seen probes and 2 Hindi checks.')
    print('Technical checks only. Your judgement is next.')
    print('Open this report if it does not appear automatically:',path,sep='\n')
    try:webbrowser.open(path.resolve().as_uri())
    except Exception:pass

HTML=r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>CINEVERSE · Recommendation test</title>
<style>
:root{color-scheme:dark;--green:#c7fa74;--line:#30363d;--muted:#b3bdc7}
*{box-sizing:border-box}body{margin:0;background:#0d1014;color:#f2f4f6;font:15px/1.55 'Segoe UI',system-ui,sans-serif}main,header{width:min(1100px,93%);margin:auto}header{display:flex;justify-content:space-between;align-items:center;padding:19px 0;border-bottom:1px solid var(--line);letter-spacing:1.5px;font-size:14px}b.logo:before{content:"/// ";color:var(--green);font-style:italic;font-weight:1000}
h1,h2,h3,p{margin:0}h1{font-size:clamp(26px,3vw,36px);letter-spacing:-1.2px;line-height:1.12;margin:9px 0}h2{font-size:20px;letter-spacing:-.35px}h3{font-size:15px}strong,b{font-weight:680}.num,small{font-size:13px;color:var(--muted);font-variant-numeric:tabular-nums}.num{letter-spacing:0}.bar{height:4px;background:var(--line);border-radius:12px}#progress{height:100%;background:var(--green);border-radius:12px}
#stage{padding:25px 0 58px}.note{color:var(--muted);margin:9px 0 14px;max-width:83ch}.eyebrow{color:var(--green);font-weight:670;letter-spacing:1.4px;text-transform:uppercase;font-size:12px}
section{border-radius:17px;border:1px solid var(--line);background:#15191e;min-width:0}section>h2{padding:12px 17px}.duo{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}.item{border-top:1px solid var(--line);display:flex;align-items:center;justify-content:space-between;gap:12px;padding:14px 16px;min-height:83px}.item>div:first-child{min-width:0;overflow-wrap:anywhere}.item small{display:block;color:#a9b4c0;line-height:1.45;margin-top:3px}.rate{display:flex;gap:6px;flex-shrink:0}button{font:600 14px/1.3 inherit;font-family:inherit;font-size:14px;font-weight:650;cursor:pointer;background:#22292f;color:#f5f7fa;border-radius:24px;border:1px solid #39414a;padding:9px 15px;min-height:39px}button:focus-visible{outline:2px solid var(--green);outline-offset:3px}button:enabled:hover{border-color:#baeb71}button:disabled{opacity:.48;cursor:default}.go,.yes[aria-pressed=true]{background:var(--green);color:#102004;border-color:transparent}.no[aria-pressed=true]{background:#f9e1cf;color:#3a2011;border-color:transparent}.rate button{padding:8px 12px;font-size:13px}.watching h3{color:var(--green)}.foot{display:flex;gap:12px;flex-wrap:wrap;justify-content:space-between;align-items:center;margin-top:16px}.foot small{flex:1;text-align:center}.seeds{padding:11px 14px;background:#192027;border-left:3px solid var(--green);font-size:14px;margin:14px 0}.tip{margin:0 0 18px}table{width:100%;text-align:left;border-collapse:collapse;font-size:14px;font-variant-numeric:tabular-nums}td,th{padding:11px 13px;border-top:1px solid var(--line)}td:not(:first-child),th:not(:first-child){text-align:center}th{font-weight:600;color:var(--muted)}.sum{background:#24331c;color:var(--green);font-weight:700}textarea{width:100%;background:#101317;color:#eef4e8;border:1px solid var(--line);padding:14px;border-radius:12px;margin-top:10px;font:14px/1.48 Consolas,monospace}#save{letter-spacing:0;line-height:1.3}#clip{margin:18px 0 10px}#clip b{color:var(--green)}details{margin-top:18px}summary{cursor:pointer;color:var(--green)}
@media(max-width:950px){.item{align-items:flex-start;flex-direction:column;gap:8px}.duo{gap:10px}.item{padding:11px 12px}}
@media(max-width:680px){.duo{grid-template-columns:1fr}.item{flex-direction:row;align-items:center}.num,small{font-size:12px}td,th{padding:10px 5px;font-size:12px}.logo{font-size:12px}.foot small{order:3;flex-basis:100%}.foot button{padding-inline:12px}.rate button{font-size:12px;padding:8px 10px}.foot{gap:9px}h3{font-size:14px}}
@media(max-width:390px){.item{flex-direction:column;align-items:flex-start}}
</style></head>
<body><header><b class="logo">CINEVERSE</b><span id="save" class="num" role="status"></span></header>
<main><div class="bar"><div id="progress"></div></div><div id="stage"></div></main>
<script>
"use strict";
const data=/*TEST-DATA*/, sets=data.rows, id=x=>document.getElementById(x),host=id('stage'), cacheKey='cv-judge:'+data.run;
let votes={},pos=0,perm=true;
try{let obj=JSON.parse(localStorage.getItem(cacheKey)||'{}');if(obj.votes&&typeof obj.votes==='object')votes=obj.votes;if(Number.isInteger(obj.pos)&&obj.pos>=0&&obj.pos<=sets.length)pos=obj.pos}catch(e){perm=false}
const key=(r,f)=>r.p+':'+f.id;
const count=(r,k)=>r[k].reduce((n,f)=>n+(votes[key(r,f)]===1),0);
const unmarked=(r)=>new Set([...r.base,...r.mix].filter(f=>![0,1].includes(votes[key(r,f)])).map(f=>f.id)).size;
function part(tag,txt='',cls=''){let e=document.createElement(tag);if(cls)e.className=cls;e.textContent=txt;return e}
function button(t,click,cls=''){let b=part('button',t,cls);b.type='button';b.onclick=click;return b}
function save(){
 try{localStorage.setItem(cacheKey,JSON.stringify({votes,pos}))}catch{perm=false}
 id('save').textContent=perm?'Local progress saved':'Keep this tab open · memory only';
 id('progress').style.width=(100*pos/sets.length)+'%';
}
function go(n){pos=n;render();scrollTo(0,0)}
function render(){
 host.replaceChildren();save();
 if(pos===sets.length){if(sets.every(r=>!unmarked(r)))return results();return go(sets.findIndex(r=>unmarked(r)))}
 const r=sets[pos], panels=part('div','','duo');
 const status=part('small');status.setAttribute('role','status');
 const next=button(pos===14?'Show results →':'Next round →',()=>go(pos+1),'go');
 const previous=button('← Back',()=>go(pos-1));previous.disabled=pos===0;
 host.append(part('div','Round '+(pos+1)+' / 15   ·   '+r.n+(r.n===1?' like':' likes'),'eyebrow'),part('h1',r.name),
 part('p',r.goal,'note'),part('div','Liked: '+r.likes.join('   ·   '),'seeds'),
 part('p','Would you choose this film for this profile? Watch = yes, Skip = no. Judge fit, even if you personally saw it. Use a synopsis if unsure. Matching titles by ID share one vote per profile. List identities are hidden and sides can swap.','tip'));
 const items=[];
 function update(){
  let n=unmarked(r);next.disabled=n!==0;
  status.textContent=n?n+' film'+(n===1?'':'s')+' left to judge':'Scored · ready to continue';
  for(const [wrap,f,buttons] of items){
   const mark=votes[key(r,f)];wrap.classList.toggle('watching',mark===1);
   buttons.forEach((btn,i)=>btn.setAttribute('aria-pressed',String(mark===1-i)));
  }
  save();
 }
 for(const [side,k] of (r.flip?['mix','base']:['base','mix']).entries()){
  const column=part('section');column.append(part('h2',side?'List B':'List A'));
  for(const [i,f] of r[k].entries()){
   const entry=part('div','','item'), copy=part('div'), controls=part('div','','rate');
   copy.append(part('h3',f.t),part('small','#'+(i+1)+'   ·   '+f.g));
   const buttons=[1,0].map(v=>{
    const name=v?'Watch':'Skip', b=button(name,()=>{let j=key(r,f);if(votes[j]===v)delete votes[j];else votes[j]=v;update()},v?'yes':'no');
    b.setAttribute('aria-label',name+' · '+f.t);return b;
   });
   controls.append(...buttons);items.push([entry,f,buttons]);entry.append(copy,controls);column.append(entry)
  }
  panels.append(column);
 }
 const nav=part('div','','foot');nav.append(previous,status,next);
 host.append(panels,nav,part('p','Use the same browser and report to resume. Your votes never go back to the app.','note'));update();
}
function results(){
 host.append(part('div','Review complete   /   15 of 15 rounds','eyebrow'),part('h1','Would you watch the picks?'),
 part('p','The values below count how many of the first five recommendations you would choose. Lists were scored without their method names.','note'));
 const all=[0,0],warm=[0,0],wins=[0,0],lines=[],detail=[],t=part('table'),grp=part('section');
 function row(labels,header=false,css=''){let tr=part('tr','',css);labels.forEach(x=>tr.append(part(header?'th':'td',x)));t.append(tr)}
 row(['Taste profile','Likes','EqualRank','More like these'],true);
 const sorted=sets.slice().sort((x,y)=>x.p-y.p||x.n-y.n);
 let overlap=0,warmed=0;
 for(const r of sorted){
  let a=count(r,'base'),b=count(r,'mix');
  row([r.name,r.n,a+'/5',b+'/5']);
  all[0]+=a;all[1]+=b;
  if(a!==b)wins[+(b>a)]++;
  overlap+=r.base.filter(x=>r.mix.some(y=>x.id===y.id)).length;
  if(r.n===5){warm[0]+=a;warm[1]+=b;if(a>=3)warmed++}
  detail.push(r.name+' | '+r.n+(r.n===1?' like: ':' likes: ')+a+'/5 vs '+b+'/5');
 }
 row(['All rounds','1, 3, 5',all[0]+'/75',all[1]+'/75']);
 row(['Five likes only','5',warm[0]+'/25',warm[1]+'/25'],false,'sum');
 grp.append(t);host.append(grp);
 const demo=warm[0]>=15&&warmed>=4;
 host.append(part('h2',demo?'Your original ranking met the demo target.':'Review the weak profiles before a public launch.'),
 part('p','Demo target (a judgement call): EqualRank gets at least 15 of 25 Watch votes at five likes, with at least 3 of 5 in four profiles. More like these is scored separately.','note'));
 const stages=[1,3,5].map(n=>sorted.filter(r=>r.n===n).map(r=>r.base.filter(f=>votes[key(r,f)]===1).length).reduce((a,b)=>a+b,0));
 const hi=data.bonus.map(arr=>arr.filter(f=>f.lang==='hi').length);
 lines.push('CINEVERSE | Personal recommendation pilot','Technical checks: '+data.tests+'/22 paired requests passed','Main comparison: EqualRank vs More like these','Results by profile (Watch votes in top 5)',...detail,
 'At 5 likes: '+warm[0]+'/25 vs '+warm[1]+'/25 · EqualRank 3+ in '+warmed+'/5 profiles',
 'EqualRank by like count (1, 3, 5): '+stages.map(v=>v+'/25').join(' → '),
 'List wins: EqualRank '+wins[0]+', More like these '+wins[1]+', tied '+(15-wins[0]-wins[1]),
 'Top-five overlaps: '+overlap+' of 75 slots. A repeated title within a profile got the same vote.',
 'Hindi originals in focused thriller preview: preference off '+hi[0]+'/5 → on '+hi[1]+'/5',
 'Original-list demo target: '+(demo?'MET':'REVIEW')+' · subjective pilot, not a new benchmark.');
 host.append(part('p','EqualRank at 1 → 3 → 5 likes: '+stages.map(v=>v+'/25').join(' → ')+'. Compare where adding likes helped and where the list got worse. The language test below is separate.','note'));
 host.append(part('h2','Did Hindi priority help?'),part('p','Same five likes, Thriller focus. Hindi is a preference, not a quota. Check that the films actually fit your mood, not just their language. This comparison stays out of the main score.','note'));
 const extra=part('div','','duo');
 data.bonus.forEach((arr,i)=>{
  let panel=part('section');panel.append(part('h2',(i?'Prefer Hindi':'Any language')+' · '+hi[i]+'/5 Hindi'));
  arr.forEach((f,k)=>{let e=part('div','','item');e.append(part('h3',(k+1)+'. '+f.t),part('small',f.lang==='hi'?'Hindi':(f.lang||'Unknown')));panel.append(e)});
  extra.append(panel);
 });
 host.append(extra);
 const out=part('textarea');out.readOnly=true;out.rows=10;out.value=lines.join('\n');out.setAttribute('aria-label','Results to share');
 const pane=part('div');pane.id='clip';pane.append(part('h2','Results to share'),part('p','Copy this text and add one film that surprised you, good or bad. The numbers describe one reviewer, not the accuracy of the live service.','note'),out);
 const select=button('Select results',()=>{out.focus();out.select() },'go');
 const printOut=button('Print / Save PDF',()=>window.print());
 const back=button('Review votes',()=>go(14));const line=part('div','','foot');line.append(select,printOut,back);
 host.append(pane,line);
 let expand=part('details');expand.append(part('summary','Show the titles behind each score'));
 for(const r of sorted){expand.append(part('h2',r.name+' · '+r.n+' likes'));for(const [label,method] of [['EqualRank','base'],['More like these','mix']])expand.append(part('p',label+': '+r[method].map(f=>(votes[key(r,f)]?'✓ ':'× ')+f.t).join(' / '),'note'))}
 host.append(expand);
}
render();
</script></body></html>"""
if __name__=='__main__':
    try:launch()
    except (Stop,OSError,KeyError,AttributeError,ValueError,TypeError) as error:
        print('INCOMPLETE |',str(error)[:370])
        print('No quality verdict. Share the terminal message without personal data.')
        sys.exit(1)

