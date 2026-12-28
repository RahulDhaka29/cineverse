"""Run with python -m flask --app cinema run. Reuses the existing app and ranker."""
import os, json, re, time, threading
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError

import pandas as pd
from flask import jsonify, render_template
from app import create_app

app = create_app()
root = Path(__file__).resolve().parent
art = root / "artifacts"
import numpy as np
with np.load(art / "ranker_v1.npz", allow_pickle=False) as bundle:
    supported = set(map(int, bundle["movie_ids"]))
directory = art / "incoming"
movies = pd.read_parquet(directory / "movies.parquet")
if "movieId" in movies:
    movies = movies.set_index("movieId")
movies = movies.loc[sorted(supported), ["title","genres"]].fillna("")
token = os.getenv("TMDB_READ_TOKEN", "").strip()
mapping = {}
if (directory / "links.parquet").exists():
    links = pd.read_parquet(directory / "links.parquet")
    if "movieId" in links:
        links = links.set_index("movieId")
    if "tmdbId" in links and links.index.is_unique:
        for mid, tid in pd.to_numeric(links["tmdbId"], errors="coerce").dropna().items():
            if mid in supported and 0 < tid < 2**31 and int(tid)==tid:
                mapping[int(mid)] = int(tid)
    else:
        print("Check links.parquet columns. Expected movieId and tmdbId.")
starters = {}
for line in (root / "app/static/cinema/starters.txt").read_text().splitlines():
    mid, path = line.split()
    if int(mid) in supported:
        starters[int(mid)] = "https://image.tmdb.org/t/p/w500/" + path + ".jpg"
print(f"Artwork: {len(starters)} starter posters, {len(mapping)} mapped IDs, token configured: {bool(token)}")
cache = {}
slots = threading.BoundedSemaphore(4)
pause = 0

def info(mid):
    return dict(movieId=mid,title=str(movies.at[mid,"title"]),genres=str(movies.at[mid,"genres"]),
                poster=starters.get(mid),mapped=bool(token and mid in mapping))

def cinema_home():
    return render_template("cinema.html", starters=[info(i) for i in starters],
                           enabled=bool(mapping and token))

app.view_functions["home"] = cinema_home

@app.get("/api/art/<int:mid>")
def artwork(mid):
    global pause
    tid = mapping.get(mid)
    if not tid or not token:
        return jsonify({})
    now = time.monotonic()
    if tid in cache and cache[tid][0] > now:
        return jsonify(cache[tid][1])
    if now < pause or not slots.acquire(timeout=3):
        return jsonify({}), 503
    try:
        req = Request(f"https://api.themoviedb.org/3/movie/{tid}?language=en-US",
                      headers={"Authorization":"Bearer " + token, "Accept":"application/json"})
        with urlopen(req, timeout=5) as response:
            data = json.load(response)
        if data.get("id") != tid:
            return jsonify({}), 502
        path = data.get("poster_path") or ""
        result = {"overview":str(data.get("overview") or "")[:900]}
        if re.fullmatch(r"/[A-Za-z0-9_-]+\.(jpg|png|webp)",path):
            result["poster"] = "https://image.tmdb.org/t/p/w500" + path
        cache[tid] = (now+21600,result)
        return jsonify(result)
    except HTTPError as exc:
        if exc.code == 404:
            cache[tid] = (now+3600,{})
            return jsonify({})
        if exc.code in (401,403,429):
            pause = time.monotonic()+30
        app.logger.warning("TMDB HTTP %s. Check access token or retry later.", exc.code)
        return jsonify({}), 502
    except (OSError, ValueError):
        return jsonify({}), 502
    finally:
        slots.release()

@app.get("/api/film/<int:mid>")
def film(mid):
    return jsonify(info(mid)) if mid in supported else (jsonify({}),404)
