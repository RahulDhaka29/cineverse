"""Local opt-in comparison. Existing model, profiles, EqualRank endpoint and ratings stay intact."""
import argparse
from pathlib import Path
from flask import jsonify, render_template, request
from ratings import attach
from cv_scores import OUT, read_scores
from cv_mood import Lens, tags, friendly, preferred

from variety import annotate, test_variety, variety_order

def mount(s, scores, index):
    app=attach(s,scores)
    original=next(rule for rule in app.url_map.iter_rules()
                  if rule.rule=='/api/recommend' and 'POST' in rule.methods)
    recommend=app.view_functions[original.endpoint]
    def main_page():
        return render_template("studio_mood.html",
            starters=[s.cineinfo(i) for i in s.gi.FEATURED if i in s.supported][:12],
            plots_ready=s.gi.PLOTS.is_file(),data_page=s.gi.DATA_PAGE,
            genres=sorted(s.all_genres),total=len(s.titles),duo=s.duo.ready)
    app.view_functions[s.endpoints('/')]=main_page

    @app.post('/api/lens')
    def two_lists():
        payload=request.get_json(silent=True)
        if not isinstance(payload,dict):
            return jsonify(error='Expected a list of liked films.'),400
        a,b=payload.get('liked',[]),payload.get('seen',[])
        for seq,cap in ((a,100),(b,1000)):
            if not isinstance(seq,list) or len(seq)>cap or any(type(x) is not int or x not in s.supported for x in seq):
                return jsonify(error='Use supported movie IDs within the profile limits.'),400
        if not a:return jsonify(error='Like at least one supported film first.'),400
        focus=payload.get('focus','')
        prefer=payload.get("preferHindi", False)
        if type(prefer) is not bool:return jsonify(error="Prefer Hindi must be true or false."),400
        opts=sorted({"Thriller"}|{g for m in a for g in tags(s.titles[m])})
        if not isinstance(focus,str) or (focus and focus not in opts):
            return jsonify(error='Choose a genre from your liked films.'),400
        # Use the normal personal handler on this same request, not a second model.
        response=app.make_response(recommend())
        if response.status_code!=200:return response
        obj=response.get_json()
        if obj.get("status")!="ok":return response
        films=obj.get('films') or obj.get('movies') or obj.get('recommendations') or []
        ids=[int(f['movieId']) for f in films]
        if not 0<len(ids)<=10 or len(set(ids))!=len(ids) or set(ids)&set(a+b) or not set(ids)<=s.supported:
            return jsonify(error='The base list failed integrity checks. Run taste_check.py.'),422
        try:
            mix=index.match(a,b,ids,focus,prefer)
            sparse=[dict(title=s.titles[m]['title'],count=scores[m][2]) for m in sorted(set(a)) if scores[m][2]<10]
            seed_counts=[dict(movieId=m,title=s.titles[m]['title'],positive=scores[m][2]) for m in sorted(set(a))]
            return jsonify(status='ok',method=obj.get('method') or 'EqualRank',base=films,
                           mix=mix,preferHindi=prefer,variety=annotate(mix,{m:s.titles[m]["title"] for m in sorted(set(a))}),focus=focus,options=opts,thin=sparse,seeds=seed_counts,
                           overlap=len(set(ids)&{v['movieId'] for v in mix}))
        except Exception:
            app.logger.exception("Preview failed; retaining the installed list")
            return jsonify(status='ok',method=obj.get('method') or 'EqualRank',base=films,
                           mix=[],options=[],thin=[],message='Comparison unavailable. Showing the original list.')

    return app

def test_order():
    ids=list(range(12))
    scores=[1-i*.04 for i in ids]
    hindi=[i in (3,5,7,8) for i in ids]
    out=preferred(ids,scores,hindi)
    assert out[:3]==[3,5,0] and sorted(out)==ids and len(set(out))==len(ids)
    assert preferred(ids,scores,[False]*len(ids))==ids
    assert preferred(ids,scores,[True]*len(ids))==ids
    assert preferred([],[],[])==[] and preferred([0],[.65],[True])==[0]
    assert preferred([0,1],[.8,.2],[False,True])==[0,1]
    print("PASS | Hindi priority, open slots, weak matches, short lists and no forced quota (synthetic)")

def audit(s,app,index):
    test_variety()
    test_order()
    if not index.meta or not index.hindi.any():raise ValueError("No verified Hindi IDs. Check app/cv_languages_v1.csv.gz and gallery-data/ids.csv.gz.")
    # Calls the real local endpoint with temporary inputs only. No database writes to profiles.
    import sys
    headers={'X-Cineverse':'studio'}
    client=app.test_client()
    def post(likes,seen=None,focus='',url='/api/lens',prefer=False):
        r=client.post(url,headers=headers,json={'liked':likes,'seen':seen or [],'focus':focus,'preferHindi':prefer})
        body=r.get_json() or {}
        if r.status_code!=200 or body.get('status')!='ok' or body.get('message'):
            raise RuntimeError(str(body.get('message') or body.get('error') or r.status_code))
        return body
    def seed(title):
        picks=[m for m in s.supported if s.titles[m]['title']==title]
        if len(picks)!=1:raise ValueError('Please verify support for '+title)
        return picks[0]
    def top(row):
        return [int(f['movieId']) for f in row]
    def check(body,avoid,focus=''):
        for key in ('base','mix'):
            mids=top(body[key])
            if len(set(mids))!=10 or len(mids)!=10 or set(avoid)&set(mids) or not set(mids)<=s.supported:
                raise ValueError('Unexpected list: '+key)
        varied=body['variety']
        if (sorted(varied)!=sorted(top(body['mix'])) or varied[:1]!=top(body['mix'])[:1]
            or varied!=variety_order(body['mix'])):raise ValueError("Variety must only reorder the preview.")
        for v in body['mix']:
            if focus=='Thriller':
                if not index.thrills[index.pos[v['movieId']]] or not v['thriller']:raise ValueError('Thriller rule ignored.')
            elif focus and focus not in tags(s.titles[v['movieId']]):raise ValueError('Genre selection ignored.')
            if v['lang']!=index.meta.get(v['movieId'],('',()))[0]:raise ValueError("Language label error.")
            d=v['evidence']
            if d.get('fallback'):continue
            if d['seedId'] not in [f['movieId'] for f in body['seeds']]:raise ValueError('Bad explanation anchor.')
            for k in ('seedId',):
                for m in (d[k],v['movieId']):
                    if not set(d['genres'])<=set(tags(s.titles[m])):raise ValueError('Wrong shared genres.')
            if d['originalRank'] and top(body['base'])[d['originalRank']-1]!=v['movieId']:
                raise ValueError('Wrong original position.')
    if client.get('/').status_code!=200 or b'/static/mood/ui.js' not in client.get('/').data:raise ValueError('Page not installed')
    for f in ['ui.js','style.css']:
        with client.get('/static/mood/'+f) as reply:
            if reply.status_code!=200:raise RuntimeError('Missing '+f)
    print('PASS | Comparison page and assets')
    def first_available(candidates,count):
        out=[]
        for t in candidates:
            try:out.append(seed(t))
            except ValueError:continue
            if len(out)==count:return out
        raise ValueError('Not enough test titles on this build.')
    war=seed('War (2019)')
    group=first_available(['Dhoom (2004)','Don (2006)','Mission: Impossible (1996)','John Wick (2014)'],2)
    ani=first_available(['Toy Story (1995)','Finding Nemo (2003)','Ratatouille (2007)','Shrek (2001)'],3)
    examples=[('A',[war],'Action'),('B',[war]+group,'Action'),('C',ani,'Animation')]
    for key,likes,genre in examples:
        standalone=post(likes,url='/api/recommend')
        baseline=standalone.get('films') or standalone.get('movies') or standalone.get('recommendations')
        r=post(likes)
        if top(baseline)!=top(r['base']):raise ValueError('Original order changed.')
        check(r,likes)
        direct=post(likes,focus=genre)
        check(direct,likes,genre)
        if top(direct['base'])!=top(baseline):raise ValueError('Filter changed baseline')
        print('\n'+key+' | '+' + '.join(s.titles[m]['title'] for m in likes))
        for label,films in [('Original',r['base']),('More like these',r['mix']),('Focus: '+genre,direct['mix'])]:
            n=sum(genre in tags(s.titles[m]) for m in top(films)[:5])
            print(f'  {label}: {genre} tag in {n}/5 | '+ ' ; '.join(friendly(s.titles[m]['title']) for m in top(films)[:5]))
        print('  Variety: '+' ; '.join(s.titles[m]['title'] for m in r['variety'][:5]))
        print('  Shared by original and unfiltered preview: '+str(r['overlap'])+'/10')
        if top(r['mix'])!=top(post(likes)['mix']):raise ValueError('Not repeatable')
        seen=list(dict.fromkeys([top(r['mix'])[0],top(r['base'])[0]]))
        check(post(likes,seen),likes+seen)
    print('\nHindi preference | local model | unknown language gets no Hindi bonus')
    for key,likes,_ in examples[:2]:
        direct=post(likes,focus='Thriller')
        soft=post(likes,focus='Thriller',prefer=True)
        check(direct,likes,'Thriller');check(soft,likes,'Thriller')
        if not soft.get("preferHindi") or top(direct["base"])!=top(soft["base"]):raise ValueError("Base list changed.")
        if top(soft['mix'])!=top(post(likes,focus="Thriller",prefer=True)['mix']):raise ValueError("Unstable preference.")
        if top(direct['mix'])!=top(post(likes,focus="Thriller")['mix']):raise ValueError("Preference was not reversible.")
        for label,picks in [('Any language',direct['mix']),('Prefer Hindi',soft['mix'])]:
            def name(x):return x['title']+" ["+(x['lang'] or '?')+"]"
            print(key+" | "+label+" | "+str(sum(x['lang']=='hi' for x in picks[:5]))+" Hindi in first "+str(len(picks[:5]))+" | "+" ; ".join(map(name,picks[:5])))
        marked=[int(soft['mix'][0]['movieId'])]
        check(post(likes,seen=marked,focus="Thriller",prefer=True),likes+marked,'Thriller')
        if top(post(likes,prefer=True)['base'])!=top(direct['base']):raise ValueError("Preference affected the installed ranking.")
    print("PASS | Thriller eligibility, original list, restoring the order, language labels and seen exclusions")
    for body in ({'liked':[war],'preferHindi':1},{'liked':[war],'preferHindi':'false'},{'liked':[]},{'liked':[True]},{'liked':[war],'focus':'Bad input'},{'liked':[war],'seen':[0]}):
        if client.post('/api/lens',json=body,headers=headers).status_code!=400:raise ValueError('Input check failed.')
    print('\nPASS | Original rankings preserved, like/seen exclusions, focus, explanations, repeats and invalid inputs')
    print('Genre counts describe this demo, not recommendation accuracy or satisfaction.')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--check',action='store_true')
    p.add_argument('--port',type=int,default=5000)
    args=p.parse_args()
    if not OUT.is_file():raise SystemExit('Use the working ratings.py build first; no dataset download in this launcher.')
    import cineverse as s
    scores=read_scores()
    if {k for k,(_,n,_) in scores.items() if n>=20}!=set(s.supported):
        raise SystemExit('Check supported movie IDs with ratings.py --check.')
    index=Lens(s.supported,s.titles,s.art)
    app=mount(s,scores,index)
    if args.check:return audit(s,app,index)
    print('Open http://127.0.0.1:'+str(args.port)+'   |   Ctrl+C to stop')
    app.run(host='127.0.0.1',port=args.port,debug=False,use_reloader=False)

if __name__=='__main__':main()
