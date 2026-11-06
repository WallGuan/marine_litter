"""Lag features and quick feasibility baselines.

Every feature here uses only surveys of the same beach that happened BEFORE
the survey being predicted, so nothing leaks from the target survey.
"""
import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, median_absolute_error, r2_score


def add_lag_features(clean: pd.DataFrame) -> pd.DataFrame:
    """Add per-beach lag features to the cleaned survey table."""
    df = clean.sort_values(["beach_id", "survey_date"]).reset_index(drop=True).copy()
    g = df.groupby("beach_id", sort=False)

    df["log_total"] = np.log1p(df["total_items"])
    df["n_prior_surveys"] = g.cumcount()
    df["prev_total"] = g["total_items"].shift(1)
    df["prev2_total"] = g["total_items"].shift(2)
    df["log_prev_total"] = np.log1p(df["prev_total"])
    df["days_since_prev"] = (df["survey_date"] - g["survey_date"].shift(1)).dt.days

    share = lambda col: df[col] / df["total_items"].replace(0, np.nan)
    df["_plastic_share"] = share("n_plastic")
    df["_fishing_share"] = share("n_fishing")
    df["prev_plastic_share"] = g["_plastic_share"].shift(1)
    df["prev_fishing_share"] = g["_fishing_share"].shift(1)
    df["prev_pellets_seen"] = g["pellets_seen"].shift(1)
    df = df.drop(columns=["_plastic_share", "_fishing_share"])

    # Expanding statistics of earlier surveys only (shift before expanding).
    df["beach_hist_median"] = g["total_items"].transform(
        lambda s: s.shift(1).expanding().median())
    df["beach_hist_mean_log"] = g["log_total"].transform(
        lambda s: s.shift(1).expanding().mean())

    # Same beach, same season, previous survey year.
    seasonal = (df.groupby(["beach_id", "season", "survey_year"])["total_items"]
                  .mean().rename("same_season_last_year").reset_index())
    seasonal["survey_year"] += 1
    df = df.merge(seasonal, on=["beach_id", "season", "survey_year"], how="left")
    return df


def _metrics(y_true, y_pred) -> dict:
    y_true = np.asarray(y_true, float)
    y_pred = np.asarray(y_pred, float)
    return {
        "n": len(y_true),
        "MAE (items)": mean_absolute_error(y_true, y_pred),
        "MedAE (items)": median_absolute_error(y_true, y_pred),
        "MAE log1p": mean_absolute_error(np.log1p(y_true), np.log1p(y_pred)),
        "R2 log1p": r2_score(np.log1p(y_true), np.log1p(y_pred)),
    }


def feasibility_baselines(df: pd.DataFrame, test_year: int) -> pd.DataFrame:
    """Score naive predictors on surveys in `test_year`.

    Training information = everything before `test_year`. All predictors only
    look backward. The comparison uses the test rows where every predictor is
    available, so the numbers are comparable across rows of the table.
    """
    train = df[df["survey_year"] < test_year]
    test = df[(df["survey_year"] == test_year) & df["prev_total"].notna()].copy()
    test["global_train_median"] = train["total_items"].median()

    preds = {
        "Global median of earlier years": "global_train_median",
        "Previous survey (lag-1)": "prev_total",
        "Beach historical median": "beach_hist_median",
        "Same season last year": "same_season_last_year",
    }
    common = test.dropna(subset=list(preds.values()) + ["total_items"])
    rows = []
    for name, col in preds.items():
        rows.append({"predictor": name, **_metrics(common["total_items"], common[col])})
    return pd.DataFrame(rows).set_index("predictor").round(3)
