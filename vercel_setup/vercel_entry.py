"""CINEVERSE: Flask entrypoint on Vercel. Environment is server-only."""
import os
import re
from flask import Flask, jsonify

for name in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","VECLIB_MAXIMUM_THREADS","NUMEXPR_NUM_THREADS","BLIS_NUM_THREADS"):
    os.environ[name]="1"
os.environ["MPLCONFIGDIR"]="/tmp/cineverse-mpl"

def locked_site(code):
    # No clockwork fallbacks: a preview, build probe or unconfigured project
    # must not start registration or use any local database.
    site=Flask("cv_setup",static_folder=None)
    @site.route("/",defaults={"path":""})
    @site.route("/<path:path>",methods=["GET","POST","PUT","PATCH","DELETE"])
    def closed(path):
        reply=jsonify(status="not configured" if code==503 else "preview disabled")
        reply.headers["Cache-Control"]="private, no-store"
        return reply,code
    return site

def load_site():
    if os.getenv("VERCEL_ENV")!="production":
        return locked_site(404)
    host=(os.getenv("CV_HOST") or os.getenv("VERCEL_PROJECT_PRODUCTION_URL") or "").strip().lower()
    if not host or not os.getenv("SUPABASE_URL","").strip() or not os.getenv("SUPABASE_SECRET_KEY","").strip():
        return locked_site(503)
    # Use a known configuration value, never an incoming Host or X-Forwarded-Host.
    os.environ["CV_HOST"]=host
    from cloud_entry import app as production
    # The exported profile module checks the canonical host and Origin itself.
    if production.debug or production.config.get('TRUSTED_HOSTS') != [host]:
        raise RuntimeError("Check the CINEVERSE production hostname configuration.")
    return production

app=load_site()

