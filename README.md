# Predicting Marine Litter on Northeast Atlantic Beaches

**CS1090A Final Project · Canvas Group 49 · Mary Guan, Thara Noel, Tess Straw**

**Question:** Can we predict how much litter a beach's next survey will find more accurately than guessing that beach's usual amount (the median of its earlier surveys)?

**Answer:** Yes. Our final model, a Lasso regression, has a test MAE of 0.698 on log(1 + items) for 2017–2020. That is 13% lower than the beach median (0.806).

**Data:** OSPAR Beach Litter surveys, 2001–2020, from <https://beachlitter.ospar.org/survey/export>. Volunteers walk the same 100 m stretch of beach about 4 times a year and count every item by type. One row is one survey of one beach. The raw data is 4,313 surveys × 168 columns from 209 beaches in 13 countries (3.9 MB).

---

## What's in this folder

| Folder / file | What it is |
|---|---|
| `notebooks/MS4_final.ipynb` | **Main notebook (Milestone 4).** Features, validation, Lasso and Random Forest, test results (2017–2020, scored once), and error analysis. Produces every result in the report. |
| `notebooks/MS3_EDA_baseline_pipeline.ipynb` | Milestone 3: EDA, MS3 baseline (linear regression) and pipeline plan. |
| `notebooks/MS2_data_cleaning.ipynb` | Milestone 2: turns the raw CSVs into the processed datasets. **Run once.** |
| `data/processed/` | The processed datasets made by the cleaning notebook (included, about 3 MB). |
| `data/raw/` | The 20 yearly OSPAR CSV files (only needed to re-run the cleaning notebook; see below). |
| `reports/figures/` | All plots, saved as PNG by the notebooks. |
| `requirements.txt` | Python packages. |

## How to run it

1. **Install packages:** `pip install -r requirements.txt` (Python 3.10 or newer; no GPU needed).
2. **Run `notebooks/MS4_final.ipynb`** (Kernel → Restart & Run All, about 2 minutes on a laptop). It only reads `data/processed/`, which is included, so steps 3–4 are not needed to reproduce the results.
3. *(Optional)* **To rebuild the processed data from scratch:** download each survey year 2001–2020 as CSV from <https://beachlitter.ospar.org/survey/export> and save the 20 files in `data/raw/` (any file names ending in `.csv`). The database ends in 2020, so the data are fixed.
4. *(Optional)* **Run `notebooks/MS2_data_cleaning.ipynb` once.** It writes the processed datasets into `data/processed/`.

All paths are relative, so the notebooks work from the `notebooks/` folder or the project root.

## The processed datasets

| File | Size | What it is |
|---|---|---|
| `df_all_clean.csv` | 4,307 × 40 | **Main table.** One row per survey: beach, date, season, region, total litter (`total_items`), totals per material (`n_plastic`, `n_paper`…), data-quality flags |
| `df_items_clean.csv` | 4,307 × 112 | **Item detail.** One column per litter type with readable names (e.g. `plastic_rope`, `paper_cig_stubs`), same names for all years. Link to the main table with `survey_id` |
| `df_model.csv` | 4,098 × 29 | **For prediction.** Adds "clues from the past" (last survey's count, the beach's usual amount…). Drops each beach's first survey (no past to learn from) |
| `baseline_val_predictions.csv` | 582 rows | Milestone 3 baseline predictions on the 2015–2016 validation surveys. |

Note on item names: plastic pieces of all sizes are combined into one column, `plastic_pieces`.

---

## Cleaning, in brief (Milestone 2)

1. **There is no "total litter" column.** We add up the item columns ourselves. Since 2016-2018 some items are split into sub-types (e.g. "food containers" = plastic + foam). The main column already includes them, so we only count the main one, otherwise items would be counted twice.
2. **The survey form changed in 2010.** Before 2010, about a third of the items (mostly rope and plastic pieces) were recorded in old columns (`Survey: Old_*`). We merged them into the matching modern items, so every year uses the same names. Old plastic pieces had no size, so all plastic pieces (old and new, every size) are combined into one `plastic_pieces` column (TF suggestion).
3. **Early dates are fake.** Before about 2012, most surveys are dated "the 1st of the month". Only the month is real. Flagged as `date_approx`.
4. **A few huge numbers.** Most surveys find about 260 items, but one Swedish beach has over 200,000. Those volunteers counted a small strip and multiplied up to 100 m. We keep them, flag them as `extrapolated`, and use log(1 + items).
5. **Duplicates.** 6 surveys were exact copies of an earlier survey of the same beach, so we removed them.
6. **Zero surveys.** 21 surveys found 0 items. 11 have a note (Arctic beach, cleaned daily); the other 10 come from low-litter beaches where 0 is plausible. We keep all of them and flag the 10 as `suspect_empty`, so models can be checked with and without them.
7. **Missing values.** No litter count is missing. "Were plastic pellets seen?" is blank for 73% of surveys (whole years and countries never answer), so we don't fill it in; we flag it instead. 7 beaches have unreadable coordinates, so we use the region.
8. **Don't cheat (no leakage).** To predict a survey, we only use *earlier* surveys of the same beach, and we test on later years than we train on.

## Modeling, in brief (Milestone 4)

- **Split by year:** train 2001–2014, validate 2015–2016, test 2017–2020. Models are tuned with an expanding window (train on years ≤ Y, validate on Y + 1, for Y = 2010–2015). Sections 1–6 of `MS4_final.ipynb` only load surveys up to 2016. Section 7 scores the test years once, with frozen settings.
- **Changing data:** the monitoring network grew and litter levels dropped after 2012. We use recency weights on training years and predict the *change* from each beach's usual level (`blend_mean`: the beach's mean pulled toward its region's mean).
- **Models:** Lasso (final) and Random Forest, compared with the beach median and the MS3 baseline. Beach type (k-means, rebuilt from training years only) was tested and left out because it did not lower the validation error.

| Test 2017–2020 | MAE, log(1 + items) |
|---|---|
| Beach median | 0.806 |
| MS3 baseline (linear regression) | 0.700 |
| Random Forest | 0.711 |
| **Lasso (final)** | **0.698** |

## Notes
The raw files are the public OSPAR exports, unchanged. They include the names and e-mails of the volunteers who entered each survey; the cleaning notebook drops these columns, so they are not in any processed dataset. Generative AI. Claude (Anthropic) was used to help polish and debug the code in our notebooks and to help edit the text of this report. All modelling choices were made by the authors, and all numbers come from our notebooks.