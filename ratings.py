"""CINEVERSE Studio + MovieLens historical ratings. Local demo, not a new ranker."""
import argparse
from cv_scores import OUT, read_scores, setup, SOURCE
from flask import render_template


def attach(s, scores):
    # Scores join on movieId, never on title, poster, row number, or a person's profile.
    for mid, (tenths,count,_) in scores.items():
        if mid in s.titles:
            s.art.setdefault(mid,{})['ml_score']={'tenths':tenths,'count':count}
    def rated_home():
        return render_template('studio_rated.html',
            starters=[s.cineinfo(i) for i in s.gi.FEATURED if i in s.supported][:12],
            plots_ready=s.gi.PLOTS.is_file(),data_page=s.gi.DATA_PAGE,
            genres=sorted(s.all_genres),total=len(s.titles),duo=s.duo.ready)
    s.app.view_functions[s.endpoints('/')]=rated_home
    return s.app


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--setup',action='store_true',help='Build/verify the pre-Oct-2022 aggregate. Downloads MovieLens 32M only if no local source/cache is available.')
    p.add_argument('--input',type=str,nargs='+',help='Use a local ml-32m.zip or ratings.csv, or train + validation parquet.')
    p.add_argument('--port',type=int,default=5000)
    p.add_argument('--check',action='store_true',help='Check aggregate and web integration; do not start a server.')
    args=p.parse_args()
    if args.input and not args.setup: p.error('Use --setup with --input.')
    if args.setup:
        try:setup(args.input)
        except Exception as e:
            print('Ratings setup stopped:',type(e).__name__,str(e)[:280])
            print('Offline: supply your existing ml-32m.zip with --setup --input "path\\ml-32m.zip".')
            print('Source:',SOURCE)
            print('Original Studio is unchanged. See RATINGS-START.txt for the Drive option.')
            raise SystemExit(1)
    if not OUT.is_file():
        raise SystemExit('Missing local ratings. First run: .\\.venv\\Scripts\\python.exe .\\ratings.py --setup')
    scores=read_scores()
    import cineverse as s
    if set(mid for mid,(_,n,_) in scores.items() if n>=20)!=set(s.supported):
        raise SystemExit('Film ID mismatch. Check the Notebook 11 bundle and the MovieLens 32M source.')
    app=attach(s,scores)
    print('Ratings | MovieLens 32M through Sep 2022 | 22,274 supported films matched | no rank changes')
    if args.check:
        with app.test_client() as client:
            home=client.get('/')
            if home.status_code!=200 or b'/static/score/main.js' not in home.data:
                raise RuntimeError('Check the studio_rated.html template.')
            for url in ['/static/score/main.js','/static/score/rating.css']:
                with client.get(url) as response:
                    if response.status_code!=200: raise RuntimeError('Missing '+url)
            shown=[i for i in s.gi.FEATURED if i in s.supported][:12]
            if len(shown)!=12:raise RuntimeError('Expected the original twelve featured films.')
            for mid in shown:
                record=client.get('/api/film/'+str(mid)).get_json()
                if record.get('ml_score')!={'count':scores[mid][1],'tenths':scores[mid][0]}:
                    raise RuntimeError('Score mismatch on film '+str(mid))
            print('PASS | 12 spotlight records and local score display files')
            for mid in [318,208433,171763]:
                if mid not in scores or mid not in s.titles:continue
                x,n,pos=scores[mid]
                print(f'  {s.titles[mid]["title"]}: {x/10:.1f}/5 | {n:,} ratings | {pos:,} at 4+')
        return
    print('Open http://127.0.0.1:'+str(args.port)+'   |   Ctrl+C to stop')
    app.run(host='127.0.0.1',port=args.port,debug=False,use_reloader=False)


if __name__=='__main__':
    main()
