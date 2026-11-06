# Predicting Marine Litter Accumulation on Northeast Atlantic Beaches

CS1090A (Harvard, Fall 2026) group project. Canvas project group `[GROUP NUMBER]`.

**Question (revised in Milestone 2).** For OSPAR reference beaches, using only information available before a survey, how accurately can we predict `log(1 + total litter items)` on a beach's next standard 100 m survey? Can a model beat the beach's own historical median on later, held-out survey years?

**Data.** OSPAR Beach Litter database, public export: <https://beachlitter.ospar.org/survey/export>. One row = one survey of a fixed 100 m beach section, with counts for about 120 litter item types.

## Repository layout

```
.
├── notebooks/
│   └── MS2_data_wrangling.ipynb   # Milestone 2: get, understand and clean the data, plus feasibility checks
├── scripts/
│   └── download_ospar.py          # downloads one CSV per survey year into data/raw/
├── src/ospar_litter/
│   ├── config.py                  # column rules (sub-codes, pollutants, material groups, seasons)
│   ├── load.py                    # read and combine raw exports
│   ├── clean.py                   # cleaning and target construction
│   └── features.py                # leak-free lag features and naive baselines
├── tests/test_pipeline.py         # unit tests (cleaning rules, no leakage, downloader)
├── data/
│   ├── raw/                       # OSPAR exports (git-ignored: they contain personal data)
│   └── processed/                 # outputs of the notebook
└── reports/figures/               # figures saved by the notebook (for the slides)
```

## Setup

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Getting the data

```bash
python scripts/download_ospar.py --years 2001-2025
```

The script reads the export form on the OSPAR portal, submits it once per survey year, and saves `data/raw/ospar_<year>.csv`. Years already on disk are skipped (use `--overwrite` to download them again).

The script could not be tested against the live site while it was written, so the first run may need a small fix. If it fails:

1. Run `python scripts/download_ospar.py --inspect` to print the form's fields. Check that the year field was detected.
2. Or open the export page, press F12 → **Network**, click export, copy the request URL, and run
   `python scripts/download_ospar.py --url-template "<that URL with {year} in place of the year>"`.
3. As a fallback, export by hand from the portal and save each file as `data/raw/ospar_<year>.csv`. Any CSV in `data/raw/` is loaded, and overlapping files are de-duplicated on `Survey ID`.

## Running

```bash
jupyter notebook notebooks/MS2_data_wrangling.ipynb   # Kernel → Restart & Run All
pytest -q                                             # 4 tests
```

The notebook writes `data/processed/surveys_clean.csv` (one row per survey), `survey_items_clean.csv` (item counts) and `model_table.csv` (surveys with lag features).

## Key cleaning decisions (details in the notebook)

| Issue | Decision |
|---|---|
| Volunteer names and e-mails in the export | Dropped first. Raw files are git-ignored |
| No total column; newer sub-codes (e.g. 610/620) repeat their parent item | Target = sum of base item codes only. If a parent < sum of its sub-codes, the sub-code sum is used |
| Wax/pollutant columns are fractional, with a `-99` placeholder | Excluded from the total. `-99` → missing |
| Extremely skewed totals; some surveys scaled up from transects (SE, DK) | Kept, flagged `extrapolated`. Target is `log1p(total)` and results are reported with and without them |
| Same-survey item counts, pellets, remarks | Leak the target. Only lagged values are used as features |
| Coordinates as free text in several formats | Parsed to decimal degrees. Gaps filled from the same beach |
| Repeated surveys of the same beach | Time-based split by survey year |
