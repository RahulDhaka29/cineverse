"""CINEVERSE cloud WSGI target. Never start plus.py directly on a network host."""
import os
import cineverse as studio
import plus
from flask import jsonify
from cv_profiles import Offline, dbapi

scores=plus.read_scores()
if {m for m,(_,n,_) in scores.items() if n>=20}!=set(studio.supported):
    raise RuntimeError("Film ratings do not match the trained movie IDs.")
index=plus.Lens(studio.supported,studio.titles,studio.art)
app=plus.mount(studio,scores,index)
if 'cv_remote' not in app.extensions:
    raise RuntimeError("Cloud account layer not installed.")
@app.get("/healthz")
def health():
    return jsonify(status='ready')
@app.get("/readyz")
def ready():
    return jsonify(status='ready') if dbapi('ping').get('protocol')==1 else (jsonify(status='unavailable'),503)

