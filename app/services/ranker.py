from pathlib import Path
from numbers import Integral
import json

import numpy as np
import pandas as pd


ART = Path(__file__).resolve().parents[2] / "artifacts"


class Ranker:
    def __init__(self):
        with np.load(ART / "ranker_v1.npz", allow_pickle=False) as z:
            self.ids = z["movie_ids"].astype(np.int64)
            self.Y = z["film_factors"].astype(np.float64)
            self.idx = z["neighbour_idx"]
            self.w = z["weights"]

        movies = pd.read_parquet(ART / "incoming" / "movies.parquet")
        if "movieId" in movies.columns:
            movies = movies.set_index("movieId")

        self.movies = movies.loc[self.ids, ["title", "genres"]].fillna("")
        self.pos = {int(m): i for i, m in enumerate(self.ids)}

        # Shared part of the ALS calculation. Compute once at startup.
        self.base = self.Y.T @ self.Y + 0.1 * np.eye(self.Y.shape[1])

    @staticmethod
    def _ids(values):
        result = set()
        for m in values:
            if isinstance(m, bool) or not isinstance(m, Integral) or m <= 0:
                raise ValueError("Use positive integer movie IDs.")
            result.add(int(m))
        return result

    def _top(self, scores, eligible):
        rows = np.flatnonzero(eligible)
        # Higher score first; smaller movieId breaks ties.
        order = np.lexsort((self.ids[rows], -scores[rows]))
        return self.ids[rows[order[:10]]].tolist()

    def recommend(self, liked, seen=()):
        likes = self._ids(liked)
        blocked = likes | self._ids(seen)
        used = sorted(likes.intersection(self.pos))

        result = {
            "used_likes": used,
            "unsupported_likes": sorted(likes - set(used)),
            "films": [],
        }

        if not used:
            return dict(result, status="needs_supported_likes")

        rows = [self.pos[m] for m in used]
        eligible = ~np.isin(self.ids, list(blocked))

        if eligible.sum() < 10:
            return dict(result, status="too_few_unseen_films")

        # Keep the film factors fixed. Solve for one new user's taste
        # vector using confidence 20 for likes and regularization 0.1.
        liked_y = self.Y[rows]
        A = self.base + 19.0 * (liked_y.T @ liked_y)
        b = 20.0 * liked_y.sum(axis=0)
        user = np.linalg.solve(A, b)
        als = self._top(self.Y @ user, eligible)

        # ItemKNN: sum outgoing neighbour weights from liked films.
        # Ignore empty neighbour slots before indexing.
        idx, w = self.idx[rows], self.w[rows]
        valid = (idx >= 0) & (w > 0)
        scores = np.bincount(
            idx[valid], weights=w[valid], minlength=len(self.ids)
        )
        knn = self._top(scores, eligible & (scores > 0))

        if len(knn) == 10:
            # Frozen EqualRank rule: 10 points for rank 1 down to
            # 1 point for rank 10. Absent films receive zero.
            points, best = {}, {}
            for source in (als, knn):
                for rank, m in enumerate(source, 1):
                    points[m] = points.get(m, 0) + 11 - rank
                    best[m] = min(rank, best.get(m, 11))

            picks = sorted(
                points, key=lambda m: (-points[m], best[m], m)
            )[:10]
            method = "EqualRank"
        else:
            # Prototype fallback, distinct from Notebook 11's policy.
            picks, method = als, "ALS64_only"

        if len(set(picks)) != 10 or blocked.intersection(picks):
            raise RuntimeError("Duplicate, liked or seen film in results.")

        films = [
            {
                "rank": rank,
                "movieId": m,
                "title": self.movies.at[m, "title"],
                "genres": self.movies.at[m, "genres"],
            }
            for rank, m in enumerate(picks, 1)
        ]
        return dict(result, status="ok", method=method, films=films)


if __name__ == "__main__":
    engine = Ranker()

    # Example preferences only. You can change these after the first run.
    likes = [2571, 1198, 1270, 260, 318]
    seen = [296, 2959]

    answer = engine.recommend(likes, seen)
    assert answer["status"] == "ok", answer
    assert not answer["unsupported_likes"], answer["unsupported_likes"]

    # Check empty onboarding, repeated likes and input order.
    assert engine.recommend([])["status"] == "needs_supported_likes"
    assert engine.recommend(likes[::-1] + likes[:1], seen) == answer

    # Mark the first recommendation as watched and regenerate the list.
    first = answer["films"][0]["movieId"]
    updated = engine.recommend(likes, seen + [first])
    assert updated["status"] == "ok"
    assert first not in [film["movieId"] for film in updated["films"]]

    # Confirm Flask will be able to return the result as JSON.
    json.dumps(answer, allow_nan=False)

    print("Liked:", engine.movies.loc[likes, "title"].tolist())
    print("Already seen:", engine.movies.loc[seen, "title"].tolist())
    print("Method:", answer["method"])
    print()
    print(pd.DataFrame(answer["films"]).to_string(index=False))
    print("\nRemoved after marking watched:", engine.movies.at[first, "title"])
    print("New film entering the list:",
          [f["title"] for f in updated["films"]
           if f["movieId"] not in {x["movieId"] for x in answer["films"]}])
    print("\nCINEVERSE | NEW-PROFILE SMOKE TEST PASS")