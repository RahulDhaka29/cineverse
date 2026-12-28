"""CINEVERSE Studio: local add-on to the already-installed gallery. No refitting."""
import argparse
import unicodedata
import re
from pathlib import Path
from functools import lru_cache
from difflib import get_close_matches
from flask import request,jsonify,render_template,abort,send_from_directory
import pandas as pd
import gallery as old
import gallery_index as gi
from cv_profiles import profiles
from cv_pair import Pair

app=old.app
ROOT=Path(__file__).resolve().parent
DB_HOME=ROOT/'instance'/'studio'
supported=old.supported
all_movies=pd.read_parquet(old.catalogue)
if 'movieId' in all_movies:
    all_movies=all_movies.set_index("movieId")
all_movies = all_movies[["title","genres"]].fillna("")
if not all_movies.index.is_unique or not supported.issubset(set(all_movies.index)):
    raise ValueError("Check the movieId column of the existing movies.parquet.")
titles={int(m):dict(title=str(t),genres=str(g)) for m,t,g in all_movies.itertuples(name=None)}
del all_movies
art=old.cards
art.update(gi.load(set(titles)-supported))
duo=Pair(old.bundle)
print("Studio | {:,} searchable records | {:,} model-supported | page size 20".format(len(titles),len(supported)))
print("Pair mode |", "ALS64 · "+duo.key if duo.ready else duo.diagnostic)
profiles(app, DB_HOME, titles, supported)

def norm(text):
    s=unicodedata.normalize('NFKD',text.casefold())
    s=''.join(c for c in s if not unicodedata.combining(c))
    return ' '.join(re.findall(r'[^\W_]+',s))

def cineinfo(mid):
    return dict(movieId=mid,rankable=mid in supported,**titles[mid],**art.get(mid,{}))

def endpoints(path):
    return next(rule.endpoint for rule in app.url_map.iter_rules() if rule.rule==path and 'GET' in rule.methods)

def home():
    return render_template("studio.html",starters=[cineinfo(i) for i in gi.FEATURED if i in supported][:12],
        plots_ready=gi.PLOTS.is_file(),data_page=gi.DATA_PAGE,genres=sorted(all_genres),
        total=len(titles),duo=duo.ready)

app.view_functions[endpoints("/")]=home
def one(mid):
    if mid not in titles:abort(404)
    return jsonify(cineinfo(mid))
for rule in list(app.url_map.iter_rules()):
    if rule.rule.startswith(('/api/film/','/api/art/')):
        app.view_functions[rule.endpoint]=one

@app.get('/studio/local/<int:mid>.jpg')
def poster(mid):
    if mid not in titles:abort(404)
    return send_from_directory(gi.LOCAL/'posters',f'{mid}.jpg',mimetype='image/jpeg')
for code,card in art.items():
    if code not in supported and (card.get('poster') or '').startswith('/gallery/local/'):
        card['poster']=f'/studio/local/{code}.jpg'

all_genres=set()
index=[]
by_name={}
for mid,v in titles.items():
    title=v["title"]
    y=re.search(r'\((\d{4})\)\s*$',title)
    base=title[:y.start()].strip() if y else title
    moved=re.sub(r'^(.+), (The|A|An)$',r'\2 \1',base)
    keys=(norm(title),norm(base),norm(moved))
    tags=frozenset(g for g in v["genres"].split("|") if g and g!="(no genres listed)")
    all_genres.update(tags)
    index.append((mid,keys,int(y[1]) if y else 0,tags,(art.get(mid) or {}).get("minutes") or 0))
    if 4<=len(keys[2])<=60:
        by_name.setdefault(keys[2],moved)

@lru_cache(maxsize=20)
def results(q,genre,exclude,first,last,minutes,only):
    words=q.split()
    out=[]
    for mid,(full,base,alias),year,tags,mins in index:
        if only and mid not in supported:continue
        if genre and genre not in tags:continue
        if exclude and (not tags or exclude in tags):continue
        if first and not first<=year<=last:continue
        if minutes and (not mins or mins>minutes):continue
        if not all(t in full for t in words):continue
        tier=0 if not q or q in (base,alias,full) else 1 if base.startswith(q) or alias.startswith(q) else 2
        out.append((tier,mid not in supported,len(base) if q else 0,alias,year,mid))
    return tuple(v[-1] for v in sorted(out))

@lru_cache(maxsize=40)
def suggest(query):
    return [by_name[m] for m in get_close_matches(query,by_name.keys(),n=3,cutoff=.76)]

@app.get('/api/catalogue')
def browse():
    args=request.args
    q=norm(args.get('q','')[:150])
    genre=args.get('genre','')
    exc=args.get('exclude','')
    only=args.get('only','0')
    if (genre and genre not in all_genres) or (exc and exc not in all_genres) or only not in ('0','1'):
        return jsonify(error='Check the selected genres or filters.'),400
    if genre and genre==exc:return jsonify(error='A genre cannot be included and excluded.'),400
    try:
        def number(k,low,high):
            s=args.get(k,'')
            if not s:return 0
            if not s.isascii() or not s.isdigit() or len(s)>8 or not low<=int(s)<=high:raise ValueError()
            return int(s)
        first=number('first',1800,2100)
        last=number('last',1800,2100)
        minutes=number('minutes',1,1440)
        offset=number('offset',0,1000000)
        if (last and first>last) or offset%20: raise ValueError()
    except ValueError:
        return jsonify(error="Check your year range, time or page."),400
    # A 0 lower bound is not a known year; exclude unknown years on either bound.
    ids=results(q,genre,exc,first or (1 if last else 0),last or (2100 if first else 0),minutes,only=='1')
    films=[dict(movieId=m,rankable=m in supported,**titles[m]) for m in ids[offset:offset+20]]
    tips=[]
    if not ids and 4<=len(q)<=45 and not (genre or exc or first or last or minutes or only=='1'):
        tips=suggest(q)
    return jsonify(films=films,total=len(ids),offset=offset,suggestions=tips)

app.view_functions[endpoints("/api/search")]=browse

@app.post("/api/pair")
def pair():
    if not duo.ready:return jsonify(error="Film factors unavailable. Check the Pair mode line in your terminal."),503
    payload=request.get_json(silent=True)
    if not isinstance(payload,dict):abort(400)
    a,b,x,y=[payload.get(k,[]) for k in ("likes","partner","seen","partner_seen")]
    for lst,cap in [(a,100),(b,100),(x,1000),(y,1000)]:
        if not isinstance(lst,list) or len(lst)>cap or any(type(i) is not int or i not in supported for i in lst):
            return jsonify(error="Select supported films for each person."),400
    if not a or not b:return jsonify(error="Each person needs at least one liked film."),400
    ranked=duo.suggest(a,b,x+y)
    for group in ranked.values():
        for film in group:film.update(titles[film['movieId']],rankable=True)
    return jsonify(ranked)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port',type=int,default=5000)
    args=parser.parse_args()
    print("Saved accounts: instance/studio/profiles.sqlite3")
    app.run(host='127.0.0.1',port=args.port,debug=False,use_reloader=False)
