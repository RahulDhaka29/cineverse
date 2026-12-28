"""Local CINEVERSE launcher. Uses the existing Flask app and film-only ranker unchanged."""
from pathlib import Path
import argparse
from gallery_index import ROOT, PLOTS, LOCAL, load, import_plots, FEATURED, DATA_PAGE

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plots", action="store_true", help="Import the full metadata ZIP once before serving")
    parser.add_argument("--zip", type=Path, help="Import the original Kaggle ZIP from disk instead")
    parser.add_argument("--check", action="store_true", help="Print coverage and exit")
    parser.add_argument("--port", type=int, default=5000)
    args = parser.parse_args()
    if args.plots or args.zip:
        try:
            import_plots(args.zip)
        except Exception as exc:
            print(f"Overview import unavailable ({type(exc).__name__}). Keeping the currently installed metadata.")
            print(f"Manual option: download the ZIP from {DATA_PAGE}")
            print(r'Then run .\.venv\Scripts\python.exe .\gallery.py --zip "PATH_TO_THE_ZIP"')
            print("For now the built-in artwork index and starter summaries still work.")

import numpy as np
import pandas as pd
from flask import jsonify, render_template, send_from_directory, abort
from app import create_app

app = create_app()
art = ROOT/"artifacts"
bundle = art/"ranker_v1.npz"
if not bundle.is_file():
    candidates = list(art.glob("*ranker*.npz"))
    if len(candidates)!=1:
        raise FileNotFoundError("Run from the existing project containing artifacts and the film ranker.")
    bundle = candidates[0]
with np.load(bundle, allow_pickle=False) as model:
    key = next((k for k in ("movie_ids","film_ids","movieIds","movieId") if k in model),None)
    if not key:
        raise KeyError("The existing ranker needs a movie ID array.")
    supported = set(map(int,model[key]))
catalogue = art/"incoming"/"movies.parquet"
if not catalogue.is_file():
    files = list(art.rglob("movies.parquet"))
    if len(files)!=1:
        raise FileNotFoundError("Expected one movies.parquet under artifacts.")
    catalogue=files[0]
movies = pd.read_parquet(catalogue)
if "movieId" in movies:
    movies = movies.set_index("movieId")
movies = movies.loc[sorted(supported),["title","genres"]].fillna("")
cards = load(supported)
posters = sum(bool(c.get("poster")) for c in cards.values())
plots = sum(bool(c.get("overview")) for c in cards.values())
print(f"Gallery | {len(supported):,} rankable films | {posters:,} poster references | {plots:,} descriptions")
if not PLOTS.is_file():
    print("Starter synopses only. Run gallery.py --plots for the local overview index.")

def info(mid):
    return dict(movieId=mid,title=str(movies.at[mid,"title"]),genres=str(movies.at[mid,"genres"]),
                **cards.get(mid,{}))

def gallery_home():
    return render_template("gallery.html", starters=[info(i) for i in FEATURED if i in supported][:12],
                           plots_ready=PLOTS.is_file(), data_page=DATA_PAGE)
home_endpoint = next(rule.endpoint for rule in app.url_map.iter_rules() if rule.rule=="/" and "GET" in rule.methods)
app.view_functions[home_endpoint] = gallery_home

@app.get("/api/film/<int:mid>")
@app.get("/api/art/<int:mid>")
def gallery_card(mid):
    if mid not in supported:
        abort(404)
    return jsonify(info(mid))

@app.get("/gallery/local/<int:mid>.jpg")
def local_image(mid):
    if mid not in supported:
        abort(404)
    return send_from_directory(LOCAL/"posters",f"{mid}.jpg",mimetype="image/jpeg",conditional=True)

if __name__=="__main__":
    if args.check:
        for mid in (6371,108056,4241,3799,132650):
            if mid in supported:
                data=info(mid)
                print(mid,"poster:",bool(data.get("poster")),"plot:",bool(data.get("overview")))
        from urllib.request import Request, urlopen
        def test_image(url):
            if not url or not url.startswith("https://"):
                return "no remote poster"
            try:
                with urlopen(Request(url,headers={"User-Agent":"Cineverse/1.0"}),timeout=9) as r:
                    data = r.read(16)
                    return "OK" if data.startswith((b"\xff\xd8\xff",b"\x89PNG",b"RIFF")) else "not an image"
            except Exception as exc:
                return type(exc).__name__
        for host,start in [("TMDB image server",109487),("TVmaze image server",108056)]:
            if start in supported:
                print(host,test_image(info(start).get("poster")))
        print("Counts show metadata coverage. Only the two sample images are network probes.")
    else:
        app.run(host="127.0.0.1",port=args.port,debug=False,use_reloader=False)
