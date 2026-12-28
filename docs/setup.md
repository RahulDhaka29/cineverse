# Run CINEVERSE

[Overview](../README.md) · [Research workflow](../notebooks/README.md) · [Evaluation notes](evaluation.md)

## Choose a starting point

- **Try recommendations:** open the [hosted demo](https://cineverse-studio.vercel.app/) as a guest. No installation or personal account is needed to compare the two rankers.
- **Inspect the results:** run `python tools/check_results.py` with Python 3.10 or newer. It uses the standard library and reported aggregates only.
- **Rebuild or study the models:** see [notebooks 01–11](../notebooks/README.md). The research environment and the smaller web application have different dependencies. Replace any private storage paths with your own and inspect each notebook before running it.
- **Run a matching local installation:** follow the steps below. The runtime expects separately prepared data. This checkout does not include a complete public training-to-deployment bundle.

## Local Flask setup

The tested workstation used Python 3.12 on Windows. Run in PowerShell at the repository root:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### Runtime files that are deliberately absent

The original working installation includes these film resources. Recreate them from permitted inputs or restore your own trusted, matching copies. Do **not** copy personal accounts or sessions. A raw ratings file alone is not enough. Some enrichment, calibration and planner inputs were provided separately from the notebooks.

| Resource | Expected location (local only) |
| --- | --- |
| Film factors and neighbours | `artifacts/ranker_v1.npz` |
| Catalogue | `artifacts/incoming/movies.parquet` |
| Original languages | `app/cv_languages_v1.csv.gz` |
| Poster ID lookup | `gallery-data/ids.csv.gz` |
| Plot metadata | `instance/gallery/plots-v1.json.gz` |
| Historical ratings summary | `instance/ratings/movielens_2022.csv.gz` |
| Planner runtimes | `cvplus/12_runtime_catalogue_v2.parquet` |
| Taste features | `cvplus/taste.npz` |
| Calibration parameters | `cvplus/coefficients.json` |

Use the source in [scripts](../scripts/) for the local film export and [cloud preparation](../cloud_setup/prepare.py) to identify the filenames and layout expected by this release. Preserve movie IDs, ordering, cutoff and version checks. The ratings summary uses observations through September 2022, not future outcomes. Look at [the rating setup](../ratings.py) and [gallery import](../gallery.py) before running either: their setup modes can download large files. Training dependencies are notebook-specific; the root requirements file is for the application.

With the matching assets in place:

```powershell
.\.venv\Scripts\python.exe .\studio_check.py
.\.venv\Scripts\python.exe .\plus.py --check
.\.venv\Scripts\python.exe .\release_preview.py --check
.\.venv\Scripts\python.exe .\release_preview.py
```

Stop if a prerequisite or validation check fails. Open the printed localhost address. The last command serves the local Flask version; Ctrl+C stops it. Local signed-in profiles stay on that machine and do not transfer into the hosted database.

## Deployment boundary

The original project is not the Vercel upload directory. The [cloud preparation code](../cloud_setup/) builds a separate app with database-backed profiles; the [Vercel tools](../vercel_setup/) then prepare a runtime-only copy. The production deployment uses Flask's account endpoints and Supabase PostgreSQL, not a Supabase Auth login form. Never point a test schema or migration at someone else's database.

- Only configure `SUPABASE_URL` and `SUPABASE_SECRET_KEY` on the server for your own project. Do not put credentials in the browser, notebooks, terminal commands, screenshots or Git.
- Use the primary production hostname for sign-in and checks. The hosted version rejects other Host headers. The local development server is not the production entry point.
- The read-only [live check](../vercel_setup/check_live.py) tests the page, scripts, profile readiness and a clean guest session. It cannot verify persistence. To test that, sign up with a test account, save a like, seen film, watchlist item and rating, then sign in again in a second browser. Verify the guest cannot see the account's library.

Consult the included deployment notes before preparing an independent deployment. This source repository does not automatically deploy when a commit is made.

## Maintaining this repository

The initial `.gitignore` uses an explicit list. New files are ignored until a reviewed exception is added (including each parent directory). Do not use a blanket force-add. Add new notebooks only after checking source, clearing stored output and reviewing embedded links. Do not use a public repository as the deployment upload directory.
