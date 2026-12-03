# Marine Litter on Northeast Atlantic Beaches (CS1090A, Group 49)

**Team:** Mary Guan, Tess Straw, Thara Noel

**Question:** Can we predict how much litter a beach's next survey will find more accurately than just guessing that beach's usual amount? A secondary goal is to identify which regions, seasons and beach types are hardest to predict.

**Data:** OSPAR Beach Litter surveys, 2001-2020, from <https://beachlitter.ospar.org/survey/export>. Volunteers walk the same 100 m stretch of a beach about 4 times a year and count every piece of litter by type.
- **1 row = 1 survey** (one beach, one date).
- Raw data: 4,313 surveys × 168 columns from 209 beaches in 13 countries (3.9 MB).

---

## What's in this folder

| Folder / file | What it is |
|---|---|
| `notebooks/01_data_cleaning.ipynb` | Turns the raw CSVs into the 3 processed datasets (all cleaning code is in the notebook). **Run once.** |
| `notebooks/02_exploratory_analysis.ipynb` | First analysis on the processed data (correlations, regression, k-means) |
| `data/raw/` | The 20 yearly CSV files exactly as exported from OSPAR |
| `data/processed/` | The 3 processed datasets made by notebook 01 |
| `reports/figures/` | All plots, saved as PNG |

## How to run it

1. **The data is already in `data/raw/`.** The last survey year in the database is 2020, so the data won't change. We downloaded each year (2001-2020) manually from https://beachlitter.ospar.org/survey/export and saved it as `data/raw/ospar_<year>.csv`.
2. **Install packages:** `pip install -r requirements.txt`
3. **Run `notebooks/01_data_cleaning.ipynb` once** (Kernel → Restart & Run All). It writes the 3 datasets into `data/processed/`. Because the raw data are fixed, you never need to run it again.
4. **Run `notebooks/02_exploratory_analysis.ipynb`** (and any later modelling notebooks). They only read `data/processed/`.

## The 3 processed datasets

| File | Size | What it is |
|---|---|---|
| `df_all_clean.csv` | 4,307 × 40 | **Main table.** One row per survey: beach, date, season, region, total litter (`total_items`), totals per material (`n_plastic`, `n_paper`…), data-quality flags |
| `df_items_clean.csv` | 4,307 × 112 | **Item detail.** One column per litter type with readable names (e.g. `plastic_rope`, `paper_cig_stubs`), same names for all years. Link to the main table with `survey_id` |
| `df_model.csv` | 4,098 × 29 | **For prediction.** Adds "clues from the past" (last survey's count, the beach's usual amount…). Drops each beach's first survey (no past to learn from) |

Note on item names: plastic pieces of all sizes are combined into one column, `plastic_pieces`.

---

## What we found while cleaning (plain-English version)

1. **There is no "total litter" column.** We add up the item columns ourselves. Since 2016-2018 some items are split into sub-types (e.g. "food containers" = plastic + foam). The main column already includes them, so we only count the main one, otherwise items would be counted twice.
2. **The survey form changed in 2010.** Before 2010, about a third of the items (mostly rope and plastic pieces) were recorded in old columns (`Survey: Old_*`). We merged them into the matching modern items, so every year uses the same names. Old plastic pieces had no size, so all plastic pieces (old and new, every size) are combined into one `plastic_pieces` column (TF suggestion).
3. **Early dates are fake.** Before about 2012, most surveys are dated "the 1st of the month". Only the month is real. Flagged as `date_approx`.
4. **A few huge numbers.** Most surveys find about 260 items, but one Swedish beach has over 200,000. Those volunteers counted a small strip and multiplied up to 100 m. We keep them, flag them as `extrapolated`, and use log(1 + items).
5. **Duplicates.** 6 surveys were exact copies of an earlier survey of the same beach, so we removed them.
6. **Zero surveys.** 21 surveys found 0 items. 11 have a note (Arctic beach, cleaned daily); the other 10 come from low-litter beaches where 0 is plausible. We keep all of them and flag the 10 as `suspect_empty`, so models can be checked with and without them.
7. **Missing values.** No litter count is missing. "Were plastic pellets seen?" is blank for 73% of surveys (whole years and countries never answer), so we don't fill it in; we flag it instead. 7 beaches have unreadable coordinates, so we use the region.
8. **Don't cheat (leakage).** To predict a survey, we only use *earlier* surveys of the same beach, and we test on later years than we train on.

## What the first analysis showed (notebook 02)

- **A beach's own history is the best clue.** The litter count correlates about 0.72-0.75 with the beach's past counts, but 0.15 or less with location, month or year.
- Trained on 2001-2016, tested on 2017-2020:

  | Prediction method | Average error (log scale, lower is better) |
  |---|---|
  | Same number for every beach | 1.25 |
  | Same as the beach's last survey | 0.85 |
  | Beach's usual (median) amount | 0.81 |
  | Simple linear regression | **0.72** |

- **k-means found 3 beach types:** fishing/plastic-heavy (most beaches, North Sea), sanitary/paper-heavy (Iberian Coast, most litter), glass/metal-heavy (Celtic Seas, least litter).

## Next (Milestone 3)
More exploratory plots, then better models (ridge/lasso, random forest, gradient boosting). Train on 2001-2014, tune on 2015-2016, test on 2017-2020, and check which regions, seasons and beach types are hardest to predict.

## Note on the raw data
The raw files are the public OSPAR exports, unchanged. They include the names and e-mails of the volunteers who entered each survey; notebook 01 drops these columns, so they are not in any processed dataset.
