# CINEVERSE

**[Try the live app](https://cineverse-studio.vercel.app/)** · [See the evaluation](docs/evaluation.md) · [Explore the 11 notebooks](notebooks/) · [Local setup](docs/setup.md)

What should I watch next? What if my friend likes completely different films, or we only have two hours?

CINEVERSE is a movie discovery app and a recommendation experiment built on MovieLens 32M. It separates two questions: **what did similar viewers like?** and **what resembles the films I picked tonight?** You can compare the answers without changing your profile.

| Searchable titles | Films supported by the ranker | Users in the 12-month evaluation |
| ---: | ---: | ---: |
| 87,585 | 22,274 | 5,401 |

## Try it in a minute

1. In guest mode, like **War (2019)**, **Dhoom (2004)** and **Don (2006)**. Check the years: *Don (1978)* is a different film.
2. Open **For you**. Switch between **More like these** and **EqualRank** and compare the first five films.
3. In the similarity view, focus on **Thriller** and turn on **Prefer Hindi**. It favours Hindi originals without excluding other languages. Open **Details** to inspect the connections.
4. Mark a result **Seen** and refresh the recommendations. Save something else to the watchlist: saving a film does not mean you watched it.

## What the two ranking modes do

| Mode | How it selects films | Where to start reading |
| --- | --- | --- |
| **More like these** · default | Compares genres and plot terms with liked films, with a small boost for the original picks. Language, genre and variety controls let the viewer refine the list. | [Comparison](compare.py) · [Language preference](mood.py) |
| **EqualRank** · original | Combines collaborative signals from a latent-factor model and item neighbours. Likes inform the ranking; seen-only films are excluded. Personal stars feed a separate taste preview. | [Ranking service](app/services/) · [Notebook 11](notebooks/) |

**Why keep both?** EqualRank beat ALS64 on the frozen 12-month test. But when starting with just a handful of likes, the original list could miss the requested genre. In a small personal pilot the similarity view fit the reviewer's immediate preferences better. That informed the default interface, not the offline result.

## Research result

On the 12-month supported test, EqualRank scored **11.523% NDCG@10** versus **10.826%** for ALS64. The paired difference was **+0.697 percentage points** (95% interval: +0.427 to +0.960). This is a ranking metric, not an accuracy percentage.

| Relative to ALS64 | Higher | Tied | Lower |
| --- | ---: | ---: | ---: |
| Users | 1,217 | 2,848 | 1,336 |

The mean rose even though more users lost than gained. The average gain among users who improved was larger than the average loss among users who declined. [See the breakdown and the separate personal pilot →](docs/evaluation.md)

## Beyond an individual top 10

- **Watch together:** compare shared choices with a list that takes turns between two viewers. Films either person already liked or saw stay out.
- **Ask for a film:** try `Action and Thriller without Horror` or a quoted title and year. This is a rule-based parser with title matching, not an LLM.
- **Movie-night planner:** fit a watchlist into one or two viewing windows, with breaks, buffers and optional estimates for missing runtimes.
- **Personal library:** keep likes, seen films, a watchlist and star ratings separate. Guest choices stay in the browser; signed-in choices persist in the hosted database.

## How the pieces fit

| Layer | Implementation |
| --- | --- |
| Research | [Notebooks 01–11](notebooks/README.md): data audit, temporal evaluation, recommendation models, group decisions and planning |
| Serving | Flask and [app services](app/services/) with a film-only ranking export; search covers a larger catalogue than the trained ranker |
| Interface | [Templates](app/templates/) and [JavaScript / CSS](app/static/) |
| Profiles | Local SQLite for development; Flask account routes backed by PostgreSQL on Supabase for the hosted app |
| Deployment | [Cloud export](cloud_setup/) → [Vercel preparation and checks](vercel_setup/). The published code and the generated deployment bundle are separate. |

## Run and inspect

This is a **source and research repository**, not a distribution of the dataset, release weights or user profiles. The [live demo](https://cineverse-studio.vercel.app/) is the quickest way to try it. A clone alone cannot start the inference server. [Setup and data requirements](docs/setup.md) explain which files the app reads and how to check an existing installation.

With Python 3.10+ you can inspect the reported results **without downloading any film data**:

```bash
python tools/check_results.py
```

## Data and credits

- [MovieLens 32M](https://grouplens.org/datasets/movielens/32m/) from GroupLens. F. Maxwell Harper and Joseph A. Konstan (2015), [The MovieLens Datasets: History and Context](https://doi.org/10.1145/2827872).
- [TMDB film metadata compiled by Asaniczka](https://www.kaggle.com/datasets/asaniczka/tmdb-movies-dataset-2023-930k-movies) and [TMDB](https://www.themoviedb.org/). This product uses the TMDB API but is not endorsed or certified by TMDB. Supplemental artwork via [TVmaze](https://www.tvmaze.com/).

Catalogue figures describe the tested build. Plot, language, poster and runtime coverage vary. Data providers retain their respective terms. For the demo, use a unique test passphrase rather than a password you use elsewhere.
