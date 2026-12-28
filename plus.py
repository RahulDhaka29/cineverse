"""CINEVERSE Studio Plus. Start here after extracting beside the working mood.py."""
import argparse
from pathlib import Path
from functools import lru_cache
from collections import Counter
import re, json, sys, tempfile
from flask import request, jsonify, render_template
from cvplus.plans import plan,CAT,integer
from cvplus.extras import library,validate
from cvplus.features import Tools,compromise,hybrid,interleave
from cvplus.find import build
from mood import mount as original, Lens, read_scores
from threading import Lock
import numpy as np

HEAD={'X-Cineverse':'studio'}

def mount(s,scores,index,check=False):
    app=original(s,scores,index)
    plug=Tools(s,scores,index)
    if check:
        # Exercise all additions, including login, against a throw-away profile DB.
        sandbox=tempfile.TemporaryDirectory()
        s.DB_HOME=Path(sandbox.name)
        from flask import Flask
        from cv_profiles import profiles
        # Original Studio has already registered its profile routes. Use a separate app in the isolation checks.
        tester=Flask("cvplus")
        profiles(tester,s.DB_HOME,s.titles,s.supported)
        library(tester,s)
        check_library(tester,s)
        s.DB_HOME=Path(__file__).resolve().parent/'instance'/'studio'
        sandbox.cleanup()
    else:library(app,s)

    def plus_home():
        return render_template("studio_plus.html",
            starters=[s.cineinfo(i) for i in s.gi.FEATURED if i in s.supported][:12],
            plots_ready=s.gi.PLOTS.is_file(),data_page=s.gi.DATA_PAGE,genres=sorted(s.all_genres),
            total=len(s.titles),duo=s.duo.ready)
    app.view_functions[s.endpoints('/')]=plus_home
    def post_view(path):
        return next(r.endpoint for r in app.url_map.iter_rules() if r.rule==path and 'POST' in r.methods)
    pair_key=post_view('/api/pair')
    existing_pair=app.view_functions[pair_key]
    def extended_pair():
        out=app.make_response(existing_pair())
        if out.status_code!=200:return out
        result=out.get_json()
        result['compromise']=compromise(s,request.get_json(),result)
        return jsonify(result)
    app.view_functions[pair_key]=extended_pair
    base_view=app.view_functions[post_view('/api/recommend')]
    def ids(p,key,cap=1100,only=False):
        group=p.get(key,[])
        if type(group)!=list or len(group)>cap or any(type(m)!=int or m not in (s.supported if only else s.titles) for m in group):
            raise ValueError("Check the selected films and list size.")
        return list(dict.fromkeys(group))
    @app.errorhandler(413)
    def big(_):return jsonify(error='Too much data. Try fewer films.'),413

    @app.after_request
    def no_store(resp):
        if request.path.startswith('/api/plus') or request.path.startswith('/api/profile/extras'):
            resp.headers['Cache-Control']='private, no-store'
        return resp
    initlock=Lock()
    @lru_cache(maxsize=1)
    def engine():return build(s,CAT)

    def find(p):
        raw=p.get('text')
        if type(raw)!=str or not raw.strip() or len(raw)>160:raise ValueError('Enter a film request up to 160 characters.')
        lang=p.get('lang','')
        if lang not in ('','hi','en','ta','te','ko','ja','ml','bn','mr','fr','es','kn'):raise ValueError("Select an original language.")
        quoted=re.split(r'("[^"]*")',raw.replace('“','"').replace('”','"'))
        def fix(m):
            if m[1]:return ' Thriller '
            if m[2]:return ' within '
            return ' '
        codes={'hindi':'hi','english':'en','tamil':'ta','telugu':'te','korean':'ko','japanese':'ja','malayalam':'ml','bengali':'bn','marathi':'mr','french':'fr','spanish':'es','kannada':'kn'}
        hs=set()
        for i in range(0,len(quoted),2):
            x=quoted[i]
            if re.search(r'\b(?:not|without|except|excluding|no)\b.*\b(?:'+'|'.join(codes)+r')\b',x,re.I):
                raise ValueError("Use the original-language selector for inclusion only.")
            def parse_lang(m):
                hs.add(codes[m[0].casefold()]);return " "
            x=re.sub(r'\b(?:'+'|'.join(codes)+r')\b',parse_lang,x,flags=re.I)
            x=re.sub(r'\b(thrillers?)\b|\b(within)\b',fix,x,flags=re.I)
            quoted[i]=x
        if lang:hs.add(lang)
        if len(hs)>1:raise ValueError("Choose one original language per request.")
        lang=next(iter(hs),'')
        q=''.join(quoted).strip()
        if not q and lang:q='supported only'
        if len(q)>180:raise ValueError("Shorten the request.")
        if type(p.get("estimates",False))!=bool:raise ValueError('Select a valid estimate option.')
        if p.get('estimates') and not re.search(r'\ballow estimates\b',q,re.I):q+=' allow estimates'
        with initlock:finder=engine()
        data=finder.review(q,limit=None,suggestions=True)
        df=data['results']; args=data['filters']
        if lang:
            df=df.loc[df.movieId.isin([m for m,v in plug.lang.items() if v==lang])]
        if p.get('unseen',True):
            blocked=set(ids(p,'blocked',1100))
            df=df.loc[~df.movieId.isin(blocked)]
        mids=[int(m) for m in df.movieId]
        if not args.get('query'):
            mids.sort(key=lambda m:(-int(scores.get(m,(0,0,0))[1]),m))
        offset=integer(p.get('offset',0),0,100000)
        if offset%20:raise ValueError("Choose a whole page of results.")
        return dict(status=data['status'],matched=len(mids),filters=args,lang=lang,excluded=data['excluded'],
                    unknown=data['unknown_genres'],films=[plug.row(m) for m in mids[offset:offset+20]])
    @app.post('/api/plus/<feature>')
    def plus_api(feature):
        if request.content_length and request.content_length>350000:return jsonify(error="Request too long."),413
        p=request.get_json(silent=True)
        if type(p)!=dict:return jsonify(error="Expected a JSON object."),400
        try:
            if feature=="plan":return jsonify(plan(p,s.titles))
            if feature=="ask":return jsonify(find(p))
            if feature=="library":
                chosen=ids(p,'ids',2000)
                return jsonify(films=[plug.row(m) for m in chosen])
            if feature=="similar":
                mid=p.get('movieId')
                if type(mid)!=int or mid not in index.pos:raise ValueError("Choose a model-supported title.")
                avoid={mid,*ids(p,'blocked')}
                picks=[]
                for m in plug.neighbours(mid):
                    if m in avoid:continue
                    shared=sorted(set(index.genres[index.pos[mid]])&set(index.genres[index.pos[m]]))
                    picks.append(plug.row(m,note=' · '.join(shared[:2]) or 'Similar plot words'))
                    if len(picks)>=10:break
                return jsonify(films=picks)
            if feature=="personal":
                liked=ids(p,'liked',100,True);seen=ids(p,'seen',1000,True)
                extra=validate(p.get('entries',[]),s.titles)
                if not liked:raise ValueError("Like a supported film in Discover first.")
                original_response=app.make_response(base_view())
                if original_response.status_code!=200:return original_response
                r=original_response.get_json()
                base=[int(f['movieId']) for f in (r.get('films') or r.get('movies') or r.get('recommendations') or [])]
                if not base or len(set(base))!=len(base) or not set(base)<=s.supported or set(base)&set(liked+seen):
                    raise ValueError("Cannot verify top 10. Try mood.py --check.")
                stars={m:stars for m,(_,stars) in extra.items() if stars}
                summary=plug.taste_summary(liked,seen+list(stars),base,stars)
                return jsonify(**summary,base=base,queue=[plug.row(m) for m in base if m not in stars])
        except (ValueError,OverflowError) as err:
            return jsonify(error=str(err)[:400]),400
        return jsonify(error="Unknown feature."),404
    app.plus=plug
    return app

def ensure(condition,label):
    if not condition:raise ValueError("Check failed: "+str(label))

def check_library(app,s):
    u=app.test_client()
    post=lambda path,data:u.post('/api/profile/'+path,json=data,headers=HEAD)
    creds=dict(name='plus_trial',password='temporary integration test phrase')
    r=post('register',creds)
    ensure(r.status_code==200,('temporary account',r.get_json()))
    entry=dict(movieId=int(min(s.supported)),watch=True,stars=5)
    data=dict(user=creds['name'],rev=0,entries=[entry])
    ensure(post('extras',data).status_code==200,'write extras')
    ensure(post('extras',data).status_code==409,'stale changes')
    ensure(post('logout',{}).status_code==200,'sign out')
    ensure(u.get('/api/profile/extras').status_code==401,'guest protection')
    ensure(post('login',creds).status_code==200,'sign back in')
    ensure(u.get('/api/profile/extras').get_json()['entries']==[entry],'account restore')
    ensure(post('extras',dict(data,rev=1,entries=[dict(entry,stars=9)])).status_code==400,'invalid stars')
    print("  PASS | Saved stars, watchlist, guest boundary and stale edits (temporary database)")

def audit_plus(s,app,idx):
    c=app.test_client()
    def post(op,p,expect=200):
        q=c.post('/api/plus/'+op,headers=HEAD,json=p)
        ensure(q.status_code==expect,(op,q.status_code,(q.get_json() or {}).get('error')))
        return q.get_json()
    def getids(films):return [int(x['movieId']) for x in films]
    def seed(t):
        return next(int(i) for i in sorted(s.supported) if s.titles[i]['title']==t)
    war=seed('War (2019)');toy=seed("Toy Story (1995)")
    ensure(c.get('/').status_code==200 and b'plusPanel' in c.get('/').data,'Plus installed')
    for path in ['style.css','ui.js','tools.js']:
        with c.get('/static/plus/'+path) as r:ensure(r.status_code==200,path)
    p=dict(liked=[war],seen=[toy])
    x=post('personal',p)
    lens=c.post('/api/lens',json=p,headers=HEAD).get_json()
    ensure(x['base']==getids(lens['base']),'original ranking changed')
    d=getids(x['explore'])
    ensure(len(d)==len(set(d))<=3 and not set(d)&set([war,toy]+x['base']),'discovery exclusions')
    ensure(all(20<=app.plus.scores[m][1]<=499 for m in d),'less rated range')
    ensure(interleave([4,4,7],[4,8,9],[])==[(4,'ALS64'),(8,'ItemKNN'),(7,'ALS64')],'duplicate skip')
    ensure(hybrid(np.array([21,22,23]),np.array([1,2,3]),np.array([3,2,1]),[21,23,22])==[22,21,23],"hybrid fixture")
    print("  PASS | Untouched EqualRank, separate discovery band & compromise fixture")
    near=getids(post("similar",dict(movieId=toy,blocked=[war]))['films'])
    ensure(near and not {toy,war}&set(near),'neighbours')
    basis=sorted(set(s.supported)&set(app.plus.taste.col))[:10]
    for n in (0,4,5,7):
        exp=app.plus.taste.compare({m:(2 if i%2 else 5) for i,m in enumerate(basis[:n])},basis)
        ensure(exp['used']==n and len(exp['estimates'])==10-n and all(0<=v<=100 for v in exp['estimates'].values()),'taste guard')
    print('  PASS | Similar titles, 0/4/5/7 explicit star histories and score bounds')
    if s.duo.ready:
        res=c.post('/api/pair',json=dict(likes=[war],partner=[toy],seen=x['base'][:2],partner_seen=[]),headers=HEAD)
        rows=res.get_json(); clips=getids(rows['compromise'])
        ensure(len(set(clips))==3 and not set(clips)&set([war,toy]+x['base'][:2]),'pair exclusions')
        ensure(clips[1:]==[m for m in getids(rows['alternate']) if m!=clips[0]][:2],'two distinct alternating')
        print('  PASS | Pair: no repeats across the three compromise picks; both histories excluded')
    q=['"Cinderella" from 1950','"The Matrx (1999)"','Thrillers without Horror','"War"']
    for text in q:
        v=post("ask",dict(text=text))
        ensure(v['matched']>0,text)
        if 'Matrx' in text:ensure(2571 in getids(v['films']) and v['status']=='suggestions',text)
        if 'Horror' in text:ensure(all('Horror' not in f['genres'] for f in v['films']),text)
        if 'War' in text:ensure(v['matched']>1,text)
    rr=post("ask",dict(text='Hindi thrillers',unseen=False))
    ensure(all(f['lang']=='hi' for f in rr['films']),'language filter')
    post('ask',dict(text='Thriller without Thriller'),400)
    post('ask',dict(text='Action under 0 minutes'),400)
    print('  PASS | Movie requests, exact year, remakes, spelling, exclusions and original language')
    win=dict(start='2026-12-27T23:30',minutes=125,count=1)
    r=post('plan',dict(windows=[win],queue=[dict(movieId=war,manual=120)]))
    ensure(r['steps'][0]['end'].endswith('28T01:30') and r['steps'][-1]['minutes']==5,'midnight boundary')
    a,b,d=map(int,basis[:3])
    queue=[dict(movieId=m,manual=mins,priority=pr) for m,mins,pr in [(a,80,5),(b,100,4),(d,115,3)]]
    r=post('plan',dict(windows=[win,dict(win,start='2026-12-28T18:00',minutes=85)],queue=queue))
    ensure([v['movieId'] for v in r['steps'] if v['movieId']]==[b,a],'two-window joint optimisation')
    r=post('plan',dict(windows=[dict(win,count=2,minutes=194)],queue=queue[:2]))
    ensure(not r['steps'],'break plus buffer')
    est=next(i for i,v in CAT.items() if v[0]=='estimated')
    obj=dict(windows=[dict(win,minutes=999)],queue=[dict(movieId=est)])
    ensure(not post('plan',obj)['steps'] and post('plan',dict(obj,estimates=True))['steps'],'opt in')
    post('plan',dict(obj,queue=obj['queue']*2),400)
    post('personal',dict(liked=[False]),400)
    print('  PASS | Exact fits, midnight, second window, no repeat, breaks, manual time, estimate opt-in')
    print('CINEVERSE | STUDIO PLUS CHECKS COMPLETE. Local functionality checks, not a new evaluation.')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--port',type=int,default=5000)
    p.add_argument('--check',action='store_true')
    opts=p.parse_args()
    import cineverse as s
    scores=read_scores()
    if {m for m,(_,n,_) in scores.items() if n>=20}!=set(s.supported):
        raise SystemExit('Check the current ratings.py installation; no refit or download needed.')
    idx=Lens(s.supported,s.titles,s.art)
    app=mount(s,scores,idx,check=opts.check)
    if opts.check:return audit_plus(s,app,idx)
    print(f"Open http://127.0.0.1:{opts.port}   |   Ctrl+C to quit")
    app.run(host='127.0.0.1',port=opts.port,debug=False,use_reloader=False)
if __name__=='__main__':main()

