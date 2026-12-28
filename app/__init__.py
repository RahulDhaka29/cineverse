import re
import unicodedata

from flask import Flask, jsonify, render_template, request
from .services.ranker import Ranker


def key(text):
    text = unicodedata.normalize("NFKD", str(text).casefold())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(re.findall(r"[^\W_]+", text))


def create_app():
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 64 * 1024
    engine = Ranker()

    # Search only films the recommendation models can score.
    # Keep the original movie ID and title for each release.
    catalogue = []
    for mid, title in engine.movies["title"].items():
        title = str(title)
        base = re.sub(r"\s*\(\d{4}\)\s*$", "", title)
        moved = re.sub(r"^(.+), (The|An|A)$", r"\2 \1", base)
        catalogue.append((int(mid), title, key(title), key(moved)))

    @app.get("/")
    def home():
        return render_template("index.html")

    @app.get("/api/search")
    def search():
        q = key(request.args.get("q", "")[:150])
        if not q:
            return jsonify([])

        terms = q.split()
        matches = []
        for mid, title, full, alias in catalogue:
            if all(t in full for t in terms):
                priority = (
                    0 if q in (full, alias)
                    else 1 if full.startswith(q) or alias.startswith(q)
                    else 2
                )
                matches.append((priority, len(full), mid, title))

        return jsonify([
            {"movieId": m, "title": title}
            for _, _, m, title in sorted(matches)[:12]
        ])

    @app.post("/api/recommend")
    def recommend():
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return jsonify(error="Expected a JSON object."), 400

        likes = body.get("liked", [])
        seen = body.get("seen", [])

        for ids, limit in ((likes, 100), (seen, 1000)):
            if (
                not isinstance(ids, list)
                or len(ids) > limit
                or any(type(m) is not int or m not in engine.pos for m in ids)
            ):
                return jsonify(
                    error=f"Use up to {limit} supported film IDs per list."
                ), 400

        return jsonify(engine.recommend(likes, seen))

    return app