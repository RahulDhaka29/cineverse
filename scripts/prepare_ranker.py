from pathlib import Path
import hashlib
import os

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / "artifacts"
SOURCE = ARTIFACTS / "incoming"
OUTPUT = ARTIFACTS / "ranker_v1.npz"

ALS = SOURCE / "10_als_iter_15.npz"
KNN = SOURCE / "09_item_neighbours.npz"
MOVIES = SOURCE / "movies.parquet"


def check(condition, message):
    if not condition:
        raise ValueError(message)


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def get_array(archive, *names):
    for name in names:
        if name in archive.files:
            return archive[name]
    raise KeyError(f"Expected one of {names}. Saved keys: {archive.files}")


def main():
    missing = [p.name for p in (ALS, KNN, MOVIES) if not p.is_file()]
    if missing:
        raise FileNotFoundError(f"Missing from {SOURCE}: {missing}")

    print("1. Checking Notebook 11 inputs")
    for path in (ALS, KNN, MOVIES):
        print(f"   {path.name}: {path.stat().st_size / 1024**2:.2f} MiB")

    check(
        sha256(ALS) ==
        "268fa9129ed00af675ce000d418ab3724f2fb4907f6e71ff4de6b652550f7427",
        "ALS file does not match the Notebook 11 Cell 10 hash."
    )
    print("   ALS checkpoint hash: PASS")
    print("   ItemKNN SHA-256:", sha256(KNN))

    # Load film factors only. Do not load user IDs or user factors.
    with np.load(ALS, allow_pickle=False) as z:
        print("   ALS keys:", z.files)
        movie_ids = get_array(z, "movie_ids", "movieIds", "film_ids")
        factors = get_array(z, "films", "item_factors", "V", "film_factors")

    with np.load(KNN, allow_pickle=False) as z:
        print("   ItemKNN keys:", z.files)
        knn_ids = get_array(z, "movie_ids", "movieIds", "film_ids")
        neighbours = get_array(z, "neighbour_idx", "neighbor_idx", "neighbour_indices")
        weights = get_array(z, "weights", "neighbour_weights", "neighbor_weights")

    print("\n2. Checking film alignment and model dimensions")
    check(movie_ids.shape == (22274,), f"Film IDs: {movie_ids.shape}")
    check(np.issubdtype(movie_ids.dtype, np.integer), "Invalid movie ID type.")
    check(len(np.unique(movie_ids)) == len(movie_ids), "Duplicate film IDs.")
    np.testing.assert_array_equal(movie_ids, knn_ids)

    check(factors.shape == (22274, 64), f"ALS factors: {factors.shape}")
    check(np.isfinite(factors).all(), "Non-finite ALS factors.")
    check(neighbours.shape == weights.shape == (22274, 100),
          f"Unexpected graph shapes: {neighbours.shape}, {weights.shape}")
    check(np.issubdtype(neighbours.dtype, np.integer), "Invalid neighbour indices.")
    check(np.isfinite(weights).all() and (weights >= 0).all(),
          "Invalid ItemKNN weights.")
    check(np.array_equal(neighbours == -1, weights == 0),
          "Empty neighbour slots do not match zero weights.")
    check((neighbours >= -1).all() and (neighbours < len(movie_ids)).all(),
          "Neighbour index outside the film catalogue.")
    check(not (neighbours == np.arange(len(movie_ids))[:, None]).any(),
          "ItemKNN contains a self-link.")
    check(np.count_nonzero(weights) == 2218153,
          "Positive link count differs from Notebook 11 Cell 9.")

    movies = pd.read_parquet(MOVIES)
    if "movieId" not in movies.columns and movies.index.name == "movieId":
        movies = movies.reset_index()

    check({"movieId", "title", "genres"} <= set(movies.columns),
          f"Unexpected catalogue fields: {movies.columns.tolist()}")
    check(len(movies) == 87585 and movies["movieId"].is_unique,
          "Catalogue size or movie ID uniqueness mismatch.")
    check(pd.Index(movie_ids).isin(movies["movieId"]).all(),
          "Some model films are missing from the catalogue.")

    print(f"   Catalogue films : {len(movies):,}")
    print(f"   Supported films : {len(movie_ids):,}")
    print(f"   ALS dimensions  : {factors.shape}")
    print(f"   ItemKNN links   : {np.count_nonzero(weights):,}")
    print("   Film ID alignment: PASS")

    arrays = {
        "movie_ids": movie_ids,
        "film_factors": factors,
        "neighbour_idx": neighbours,
        "weights": weights,
    }

    def verify_bundle(path):
        with np.load(path, allow_pickle=False) as saved:
            check(set(saved.files) == set(arrays), "Unexpected bundle fields.")
            for key, original in arrays.items():
                np.testing.assert_array_equal(saved[key], original)

    if OUTPUT.exists():
        verify_bundle(OUTPUT)
        print("\n3. Existing bundle verified; nothing overwritten.")
    else:
        temp = OUTPUT.with_suffix(".tmp.npz")
        np.savez_compressed(temp, **arrays)
        verify_bundle(temp)
        os.replace(temp, OUTPUT)
        verify_bundle(OUTPUT)
        print("\n3. Film-only model bundle saved and reloaded.")

    print("   File:", OUTPUT)
    print(f"   Size: {OUTPUT.stat().st_size / 1024**2:.2f} MiB")
    print("   SHA-256:", sha256(OUTPUT))
    print("   User IDs and user factors in bundle: none")
    print("\nCINEVERSE | FILM-ONLY MODEL BUNDLE PASS")


if __name__ == "__main__":
    main()