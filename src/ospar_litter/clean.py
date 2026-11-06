"""Cleaning for the OSPAR beach-litter export.

The main entry point is `clean_surveys(raw)`. It returns one row per 100 m
survey with typed columns, the target `total_items`, and per-material totals.
It also returns a log of what each step changed, which the notebook prints.
"""
import re

import numpy as np
import pandas as pd

from .config import (
    FISHING_CODES, LEGACY_CODES, MATERIAL_GROUPS, MONTH_TO_SEASON,
    PELLETS_COL, PERIOD_TO_SEASON, PII_COLS, POLLUTANT_CODES, REMARKS_COL,
    SENTINEL_VALUES, SUBCODE_PARENT,
)

ITEM_RE = re.compile(r"^(?P<material>[^:]+):\s*(?P<name>.+?)\s*\[(?P<code>\d+)\]$")
DMS_RE = re.compile(
    r"""^\s*(?P<deg>\d+(?:\.\d+)?)\s*°\s*(?P<min>\d+(?:\.\d+)?)?\s*'?\s*
        (?P<sec>\d+(?:\.\d+)?)?\s*(?:"|''|′′|″)?\s*(?P<hem>[NSEWnsew])\s*$""",
    re.VERBOSE,
)
DDM_RE = re.compile(
    r"^\s*(?P<deg>\d+)\s*°\s*(?P<min>\d+)[,.](?P<frac>\d+)\s*(?:''|\"|′′|″)?\s*(?P<hem>[NSEWnsew])\s*$"
)


# --------------------------------------------------------------------------
# Column catalogue
# --------------------------------------------------------------------------
def item_catalogue(columns) -> pd.DataFrame:
    """One row per litter column with its material, OSPAR code and role.

    role is one of:
      base      - counted in the survey total
      subcode   - split of a parent item (already included in the parent)
      pollutant - wax / other pollutants (not an item count)
      legacy    - old protocol fields (Survey: Old_*)
      pellets   - Yes/No flag
      remarks   - free text
    """
    rows = []
    for col in columns:
        m = ITEM_RE.match(col)
        if not m:
            continue
        code = int(m["code"])
        material = m["material"].strip()
        if col == PELLETS_COL:
            role = "pellets"
        elif col == REMARKS_COL:
            role = "remarks"
        elif code in SUBCODE_PARENT:
            role = "subcode"
        elif code in POLLUTANT_CODES:
            role = "pollutant"
        elif code in LEGACY_CODES:
            role = "legacy"
        elif material in MATERIAL_GROUPS:
            role = "base"
        else:
            role = "unknown"
        rows.append({
            "column": col, "material": material, "name": m["name"], "code": code,
            "role": role, "material_group": MATERIAL_GROUPS.get(material),
            "parent_code": SUBCODE_PARENT.get(code),
        })
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------
# Small parsers
# --------------------------------------------------------------------------
def dms_to_decimal(value) -> float:
    """Convert a coordinate like 54°47'26.68"N (or 51°33'8.253''N) to decimal
    degrees. Plain decimal numbers are passed through. Returns NaN if the
    string cannot be parsed."""
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return np.nan
    s = str(value).strip()
    try:
        return float(s.replace(",", "."))
    except ValueError:
        pass
    m = DMS_RE.match(s)
    if not m:
        # Degrees + decimal minutes written with a comma, e.g. 66°25,872''N
        m2 = DDM_RE.match(s)
        if not m2:
            return np.nan
        deg = float(m2["deg"])
        minutes = float(f"{m2['min']}.{m2['frac']}")
        if minutes >= 60:
            return np.nan
        dec = deg + minutes / 60
        return -dec if m2["hem"].upper() in ("S", "W") else dec
    deg = float(m["deg"])
    minutes = float(m["min"] or 0)
    seconds = float(m["sec"] or 0)
    if minutes >= 60 or seconds >= 60:
        return np.nan
    dec = deg + minutes / 60 + seconds / 3600
    return -dec if m["hem"].upper() in ("S", "W") else dec


def survey_year(dates: pd.Series) -> pd.Series:
    """OSPAR survey year: December surveys count toward the next year."""
    return dates.dt.year + (dates.dt.month == 12).astype(int)


# --------------------------------------------------------------------------
# Main cleaning function
# --------------------------------------------------------------------------
def clean_surveys(raw: pd.DataFrame):
    """Return (clean_df, item_df, catalogue, log).

    clean_df  - one row per survey: metadata, target, material totals, flags
    item_df   - the base item counts (one column per OSPAR code), same index
    catalogue - output of item_catalogue()
    log       - dict of counts describing what each step changed
    """
    log = {}
    df = raw.copy()
    log["rows_raw"] = len(df)

    # 1. Drop personal data about volunteers.
    df = df.drop(columns=[c for c in PII_COLS if c in df.columns])

    # 2. Item columns -> numbers; sentinel codes -> NaN.
    cat = item_catalogue(df.columns)
    numeric_cols = cat.loc[cat.role.isin(["base", "subcode", "pollutant", "legacy"]), "column"]
    items = df[numeric_cols].apply(pd.to_numeric, errors="coerce")
    log["non_numeric_item_cells"] = int((items.isna() & df[numeric_cols].notna()).sum().sum())
    sentinel_mask = items.isin(SENTINEL_VALUES)
    log["sentinel_cells"] = int(sentinel_mask.sum().sum())
    items = items.mask(sentinel_mask)
    log["negative_cells_after_sentinels"] = int((items < 0).sum().sum())
    items = items.mask(items < 0)

    by_code = {r.code: r.column for r in cat.itertuples()}
    base = cat[cat.role == "base"]

    # 3. Sub-code consistency. The parent should equal the sum of its
    #    children. When the children add up to more, the parent was
    #    under-filled, so we use the children's sum.
    base_counts = items[base.column].copy()
    children = cat[cat.role == "subcode"].groupby("parent_code")["column"].apply(list)
    n_fixed = pd.Series(0, index=df.index)
    for parent_code, child_cols in children.items():
        pcol = by_code.get(parent_code)
        if pcol is None:
            continue
        child_sum = items[child_cols].sum(axis=1, min_count=1)
        fix = child_sum.notna() & (child_sum > base_counts[pcol].fillna(0))
        base_counts.loc[fix, pcol] = child_sum[fix]
        n_fixed += fix.astype(int)
    log["rows_with_parent_lt_children"] = int((n_fixed > 0).sum())
    log["missing_base_item_cells"] = int(base_counts.isna().sum().sum())

    # 4. Build the survey-level table.
    out = pd.DataFrame(index=df.index)
    out["survey_id"] = pd.to_numeric(df["Survey ID"], errors="coerce").astype("Int64")
    out["beach_id"] = df["Beach ID"].str.strip()
    out["beach_name"] = df["Beach name"].str.strip()
    out["country"] = df["Country"].str.strip()
    out["region"] = df["Region"].str.strip()

    lat = pd.concat([df["100m Start N/S"].map(dms_to_decimal),
                     df["100m End N/S"].map(dms_to_decimal)], axis=1)
    lon = pd.concat([df["100m Start E/W"].map(dms_to_decimal),
                     df["100m End E/W"].map(dms_to_decimal)], axis=1)
    out["lat"] = lat.mean(axis=1)
    out["lon"] = lon.mean(axis=1)
    log["rows_unparseable_coordinates"] = int(out[["lat", "lon"]].isna().any(axis=1).sum())
    # A beach's 100 m section is fixed, so a coordinate that could not be
    # parsed in one survey is filled from the same beach's other surveys.
    for c in ["lat", "lon"]:
        out[c] = out[c].fillna(out.groupby("beach_id")[c].transform("median"))
    log["rows_missing_coordinates_after_fill"] = int(out[["lat", "lon"]].isna().any(axis=1).sum())

    out["survey_date"] = pd.to_datetime(df["Survey date"], format="%d/%m/%Y", errors="coerce")
    log["unparseable_dates"] = int(out["survey_date"].isna().sum())
    out["survey_year"] = survey_year(out["survey_date"])
    out["month"] = out["survey_date"].dt.month
    out["period"] = pd.to_numeric(df["Period"], errors="coerce").astype("Int64")
    # Season from the scheduled period; extra surveys (period -1) use the month.
    out["season"] = out["period"].map(PERIOD_TO_SEASON)
    out["season"] = out["season"].fillna(out["month"].map(MONTH_TO_SEASON))
    out["extra_survey"] = out["period"].eq(-1)

    out["diverted"] = df["Divert from the predetermined 100 metres?"].str.strip().eq("Yes")
    remarks = df.get(REMARKS_COL, pd.Series("", index=df.index)).fillna("")
    divert_note = df["Divert specify"].fillna("")
    notes = remarks + " | " + divert_note
    # Surveys where the count was scaled up from a sub-sample or from a
    # section that was not 100 m long. These are real but less precise.
    out["extrapolated"] = notes.str.contains(
        r"recalculat|multipl|replica|transect|extrapolat", case=False, regex=True)
    out["remark_no_litter"] = remarks.str.contains("no litter", case=False)
    pellets = df.get(PELLETS_COL, pd.Series(np.nan, index=df.index)).str.strip()
    out["pellets_seen"] = pellets.map({"Yes": 1.0, "No": 0.0})

    # Target and composition.
    out["total_items"] = base_counts.sum(axis=1, min_count=1)
    for group in sorted(base.material_group.unique()):
        cols = base.loc[base.material_group == group, "column"]
        out[f"n_{group}"] = base_counts[cols].sum(axis=1)
    fishing_cols = base.loc[base.code.isin(FISHING_CODES), "column"]
    out["n_fishing"] = base_counts[fishing_cols].sum(axis=1)

    pol = cat[cat.role == "pollutant"]
    for r in pol.itertuples():
        out[f"pollutant_{r.code}"] = items[r.column]

    out["remarks"] = remarks          # kept for auditing only, never a feature
    out["divert_note"] = divert_note  # kept for auditing only, never a feature

    item_df = base_counts.rename(columns={r.column: f"item_{r.code}" for r in base.itertuples()})

    # 5. Duplicates (same beach surveyed twice on the same day).
    dup = out.duplicated(["beach_id", "survey_date"], keep=False)
    log["duplicate_beach_date_rows"] = int(dup.sum())

    order = out.sort_values(["beach_id", "survey_date"]).index
    out = out.loc[order].reset_index(drop=True)
    item_df = item_df.loc[order].reset_index(drop=True)
    log["rows_clean"] = len(out)
    return out, item_df, cat, log
