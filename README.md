# Marine Litter on Northeast Atlantic Beaches (CS1090A, Group 49)

**Team:** Mary Guan, Tess Straw, Thara Noel

**Question:** Can we predict how much litter will be found on a beach's *next* survey, using only what we knew before that survey? And can we do better than just guessing "the same as this beach usually has"?

**Data:** OSPAR Beach Litter surveys, 2001-2020, from <https://beachlitter.ospar.org/survey/export>. Volunteers walk the same 100 m stretch of a beach about 4 times a year and count every piece of litter by type.
- **1 row = 1 survey** (one beach, one date).
- Raw data: 4,313 surveys × 168 columns from 209 beaches in 13 countries (3.9 MB).
- After cleaning: 4,307 surveys × 42 columns.

---

## What's in this folder

| Folder / file | What it is |
|---|---|
| `notebooks/MS2_Group49_data_wrangling.ipynb` | **The main notebook for MS2.** Start here. |
| `data/raw/` | The 20 yearly CSV files exactly as downloaded (not uploaded to GitHub, see below) |
| `data/processed/` | Clean tables the notebook saves (`df_all_clean.csv`, `df_model.csv`) |
| `src/ospar_litter/` | Helper code the notebook uses (loading, cleaning, features) |
| `scripts/download_ospar.py` | Downloads the yearly CSVs from the OSPAR website automatically |
| `reports/figures/` | All plots, saved as PNG (used in the slides) |
| `tests/` | Small automatic checks that the cleaning works |

## How to run it

```bash
pip install -r requirements.txt
jupyter notebook notebooks/MS2_Group49_data_wrangling.ipynb
```
Then choose **Kernel → Restart & Run All**. It takes under a minute.

To re-download the data instead of using the files in `data/raw/`:
```bash
python scripts/download_ospar.py --years 2001-2020
```
(If the download script fails, export each year by hand from the OSPAR site and save it as `data/raw/ospar_<year>.csv`.)

---

## What we found while cleaning (plain-English version)

1. **There is no "total litter" column.** We add up the item columns ourselves. Since 2016-2018 some items are split into sub-types (e.g. "food containers" = plastic + foam). The parent column already includes the sub-types, so we only count the parent. Otherwise we would count the same items twice.
2. **The survey form changed in 2010.** Before 2010, about a third of the items (mostly rope and plastic pieces) were recorded in columns called `Survey: Old_*`. They look like junk columns, but they are real counts. If we skip them, the totals before 2010 are too low.
3. **Early dates are fake.** Before about 2012, most surveys are dated "the 1st of the month". Only the month is real. We flag these as `date_approx`.
4. **A few huge numbers.** Most surveys find about 260 items, but one Swedish beach has over 200,000. Those volunteers counted a small strip and multiplied up to 100 m. We keep these surveys, flag them as `extrapolated`, and use log(1 + items) so they don't dominate.
5. **Duplicates.** 6 surveys were exact copies of an earlier survey of the same beach (all ~120 counts identical), so we removed them.
6. **Missing values.** No litter count is missing. The "were plastic pellets seen?" field is blank for 57% of surveys, mostly in certain years and countries, so we don't fill it in. We flag it instead. 10 beaches have unreadable coordinates, which we also flag.
7. **Don't cheat (leakage).** To predict a survey, we may only use *earlier* surveys of the same beach. The current survey's item counts add up to the answer, so they can never be used as inputs.

## What the first quick models showed

- **A beach's own history is the best clue.** The litter count correlates about 0.7 with the beach's past counts, but 0.15 or less with location, month or year.
- We trained on 2001-2016 and tested on 2017-2020:

  | Prediction method | Average error (log scale, lower is better) |
  |---|---|
  | Same number for every beach | 1.23 |
  | Same as the beach's last survey | 0.84 |
  | Beach's usual (median) amount | 0.79 |
  | Simple linear regression | **0.71** |

- **k-means found 3 beach types:**
  1. fishing/plastic-heavy beaches (most beaches, North Sea);
  2. sanitary/paper-heavy beaches (Iberian coast, the most litter);
  3. glass/metal-heavy beaches (Celtic Seas, the least litter).

## Next (Milestone 3)
More exploratory plots, then better models (ridge/lasso, random forest, gradient boosting). We split by year: train on 2001-2014, tune on 2015-2016, test on 2017-2020. Then we check which regions, seasons and beach types are hardest to predict.

## Note on privacy
The raw OSPAR files contain volunteers' names and e-mails. `.gitignore` keeps `data/raw/` and `data/processed/` off GitHub. Anyone cloning the repo must put the CSVs in `data/raw/` themselves (or run the download script).
