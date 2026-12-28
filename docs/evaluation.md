# Which recommendations helped, and for whom?

[Back to the app overview](../README.md) · [Notebook index](../notebooks/README.md) · [Check the arithmetic](../tools/check_results.py)

## Frozen ranking experiment

The reserved interval starts at **2022-10-01 00:00 UTC** and ends just before **2023-10-01 00:00 UTC**. The four ranked lists were fixed before scoring. A later observed rating of at least 4 stars counts as a positive. Unrated films are not recorded dislikes. Earlier history contained 30,986,648 rows; the reserved year contained 979,752 rows.

Supported NDCG@10 measures how high the later positive films appeared in the top ten, giving earlier positions more credit. These are user averages on a 0–100 scale. Each horizon starts at the same cutoff; the three groups are not independent experiments.

| Horizon | Supported users | Popularity | ItemKNN | ALS64 | EqualRank |
| --- | ---: | ---: | ---: | ---: | ---: |
| 3 months | 2,991 | 3.180870 | 5.654496 | 6.115521 | **6.460576** |
| 6 months | 4,214 | 4.303555 | 7.291647 | 7.968215 | **8.288600** |
| 12 months | 5,401 | 5.873178 | 10.249083 | 10.825993 | **11.522608** |

The primary comparison is **EqualRank minus ALS64 at 12 months**. The gain was +0.696615 percentage points, with a paired 95% interval of [+0.426798, +0.960355]. This interval applies to the frozen ranking comparison, not to the similarity view, new sign-ups or group decisions.

### What the average hides

| Per-user change | Users | Mean absolute change (pp) | Contribution to the overall difference (pp) |
| --- | ---: | ---: | ---: |
| Higher | 1,217 | 13.246192 | +2.984747 |
| Tied | 2,848 | 0 | 0 |
| Lower | 1,336 | 9.250148 | −2.288131 |

The median change was zero. Rounding explains the last decimal in the contribution sum. In a descriptive sensitivity check, dropping 55 users from each extreme left a mean gain of +0.564065 points. This was not the primary analysis.

At least one supported positive appeared in the top ten for **2,293** users with EqualRank and **2,272** with ALS64. EqualRank alone hit for 361 users, ALS64 alone for 340, both for 1,932 and neither for 2,768. The net difference was just 21 users. A ranking change can matter even if both lists contain a hit.

| Recall@10 at 12 months | ALS64 | EqualRank |
| --- | ---: | ---: |
| Supported set (5,401 users) | 6.627723% | 6.978269% |
| All observed (5,547 users) | 5.715316% | 5.977273% |

## Separate personal pilot: would I watch these?

One reviewer judged the top five for five taste profiles at 1, 3 and 5 likes. Method names were hidden. Repeated films within a profile kept their original vote. The 75 slots per method are **not** 75 independent people or a new held-out benchmark.

| Watch votes by profile at 5 likes | EqualRank | More like these |
| --- | ---: | ---: |
| Hindi action thrillers | 0/5 | 5/5 |
| Family animation | 5/5 | 5/5 |
| Science fiction | 2/5 | 5/5 |
| Crime and mystery | 4/5 | 5/5 |
| Romantic comedy | 5/5 | 5/5 |
| **Total at 5 likes** | **16/25** | **25/25** |
| All three rounds | 46/75 | 75/75 |

At five likes, the original list missed the target of at least three Watch votes in four profiles: it achieved that in three. In a **separate** thriller example the Hindi preference moved the count of Hindi originals from zero to four in the first five. Language alignment alone is not proof of relevance.

This pilot motivated making content similarity easier to reach and keeping the original list available for comparison. It does not establish that the similarity view is preferable for everyone. The two evaluations use different inputs, outcomes and populations. A useful follow-up would be a multi-user, blinded comparison with new profiles.

## Provenance

The numbers above are transcribed from the frozen Notebook 11 outputs (Cells 15–17) and the separate personal pilot. No individual histories are published. The [arithmetic check](../tools/check_results.py) uses rounded aggregates; it cannot recover a confidence interval, re-score recommendations or verify the original data.
