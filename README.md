# Predicting Marine Litter on Northeast Atlantic Beaches

**Group project for CS1090A (Introduction to Data Science), Harvard University, Fall 2026**
**Team (Canvas Group 49):** Mary Guan, Thara Noel

📄 **[Final report (PDF)](Marine_Litter_CS1090A_Group_49_Final_Report.pdf)** · 📒 **[Main notebook](notebooks/MS4_final.ipynb)**

---

## The question

Volunteers in the OSPAR monitoring programme walk the same 100 m of beach about four times a year and count every piece of litter. **Can we predict how much litter a beach's next survey will find, more accurately than guessing that beach's usual amount (the median of its earlier surveys)?** Only information from before each survey may be used.

- **Unit:** one survey of one fixed 100 m beach section
- **Target:** log(1 + total items), because counts are extremely skewed
- **Metric:** mean absolute error (MAE) on that log scale. An MAE of 0.7 means a typical prediction is off by a factor of about 2.

## The answer

**Yes.** Our final model, a Lasso regression, has a test MAE of **0.698** on four years it never saw (2017–2020). That is **13% lower** than the beach median (0.806), with almost no bias.

| Test years 2017–2020 | MAE | Bias (actual − predicted) |
|---|---|---|
| Beach median | 0.806 | −0.200 |
| Milestone 3 baseline (linear regression) | 0.700 | −0.061 |
| Random Forest | 0.711 | +0.016 |
| **Lasso (final)** | **0.698** | **−0.015** |

![Test results](reports/figures/ms4_test_lasso.png)

## Key findings

1. **A beach's own history is the main signal.** Its earlier counts correlate 0.72–0.75 with the next one, while region, season, year and latitude together explain only 9% of the variance.
2. **The data changed around 2013.** The network grew from 24–63 to 80–123 beaches a year, the survey form changed, and litter levels fell, also at the same beaches. We respond with **recency weights** (recent training years count more) and a **change target** (predict how far a survey lands from the beach's usual level).
3. **A simple linear model wins.** Lasso sets 6 of 17 inputs to exactly 0 and beats a tuned Random Forest on validation and test. The forest's problem was not overfitting: pruning closed the train–validation gap without lowering validation error.
4. **2018 was the hardest test year.** Litter rose at the same beaches after a stormy winter (2017/18). The surveys contain no weather data, so storms are a likely but unproven explanation, and a clear direction for future work.

![The data changed around 2013](reports/figures/ms4_data_change.png)

## Approach

| Step | What we did | Notebook |
|---|---|---|
| Cleaning | Combined 20 yearly OSPAR exports (4,313 surveys × 168 columns, 209 beaches, 13 countries). Built totals without double counting, merged the pre-2010 survey form, removed duplicates and personal data, flagged doubtful surveys. | `MS2_data_cleaning.ipynb` |
| EDA and baseline | Skew, history correlations, missing-data patterns, k-means beach types, and a linear-regression baseline. | `MS3_EDA_baseline_pipeline.ipynb` |
| Final modeling | Past-only features, a blended beach/region mean for short histories, expanding-window validation (2011–2016), Lasso vs Random Forest, calibration and beach-type checks, one final test on 2017–2020, and error analysis (by history length, by year, 2018). | `MS4_final.ipynb` |

**No leakage:** every feature uses only earlier surveys, and all model choices use 2001–2016 only. The test years are loaded once, at the end, with frozen settings.

## Repository structure

| Folder / file | What it is |
|---|---|
| `notebooks/MS4_final.ipynb` | **Main notebook.** Produces every result in the report. |
| `notebooks/MS3_EDA_baseline_pipeline.ipynb` | EDA and the baseline model |
| `notebooks/MS2_data_cleaning.ipynb` | Turns the raw OSPAR exports into the processed datasets |
| `data/processed/` | Processed datasets (included, about 3 MB) |
| `data/raw/` | Empty. Place the raw OSPAR exports here to re-run the cleaning (see below). |
| `reports/figures/` | All figures, saved by the notebooks |
| `Marine_Litter_CS1090A_Group_49_Final_Report.pdf` | Final report |
| `requirements.txt` | Python packages |

## How to run

1. Install the packages: `pip install -r requirements.txt` (Python 3.10 or newer, no GPU needed).
2. Open `notebooks/MS4_final.ipynb` and choose **Restart & Run All**. It takes about 2 minutes on a laptop and only reads `data/processed/`, which is included.
3. *(Optional)* To rebuild the processed data, download each survey year 2001–2020 as CSV from <https://beachlitter.ospar.org/survey/export>, save the files in `data/raw/`, and run `notebooks/MS2_data_cleaning.ipynb` once. The database ends in 2020, so the data are fixed.

All paths are relative, so the notebooks run from the `notebooks/` folder or the project root.

## Processed datasets

| File | Size | What it is |
|---|---|---|
| `df_all_clean.csv` | 4,307 × 40 | One row per survey: beach, date, season, region, total litter, totals per material, data-quality flags |
| `df_items_clean.csv` | 4,307 × 112 | One column per litter type, with the same readable names for all years. Links to the main table by `survey_id`. |
| `df_model.csv` | 4,098 × 29 | Modeling table with past-only features. Each beach's first survey is dropped, since it has no history. |
| `baseline_val_predictions.csv` | 582 rows | Milestone 3 baseline predictions on the 2015–2016 validation surveys |

## Data and privacy

The data come from the [OSPAR Beach Litter database](https://beachlitter.ospar.org/survey/export). The raw exports include the names and e-mail addresses of the volunteers who entered each survey. For that reason the raw files are **not** in this repository (`data/raw/` is in `.gitignore`), and the cleaning notebook drops these columns, so they appear in no processed file.

## References and AI use

- OSPAR Commission. Beach Litter database, survey export 2001–2020. <https://beachlitter.ospar.org/survey/export>
- Pedregosa, F. et al. (2011). Scikit-learn: Machine learning in Python. *JMLR* 12, 2825–2830. We also used pandas, NumPy and Matplotlib.
- The outside sources on storms and beach litter are listed in the report and in Section 8.2 of the main notebook.
- **Generative AI:** "Help debug and polish the Python code in our notebook and edit the text and slides of our final project" prompt. *Claude*, Anthropic, Nov.–Dec. 2026, claude.ai. Claude helped debug and polish code and edit text. All modeling choices are our own.
