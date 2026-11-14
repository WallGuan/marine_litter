"""Small tests for the cleaning, features and download helpers.

Run from the repo root:  pytest -q
"""
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from ospar_litter import add_lag_features, clean_surveys, dms_to_decimal

ROOT = Path(__file__).resolve().parents[1]


def _raw_row(survey_id, beach, date, **items):
    row = {
        "RefNo": "1", "Beach ID": beach, "Beach name": beach, "Country": "X",
        "Region": "R", "100m Start N/S": "54°47'26.68\"N", "100m End N/S": "54°47'29.91\"N",
        "100m Start E/W": "8°16'57.66\"E", "100m End E/W": "8°16'57.89\"E",
        "1km Start N/S": None, "1km End N/S": None, "1km Start E/W": None, "1km End E/W": None,
        "Survey entered by": "Someone", "Email": "a@b.c", "Survey ID": str(survey_id),
        "Survey date": date, "Period": "1", "Divert from the predetermined 100 metres?": "No",
        "Divert specify": None,
        "Plastic: Bags [2]": "0", "Plastic: Food [6]": "0",
        "Plastic: Food_plastic [610]": "0", "Plastic: Food_eps [620]": "0",
        "Pollutants: Other [111]": "0", "Survey: Pellets [998]": "No",
        "Survey: Remarks [999]": None,
    }
    row.update({k: str(v) for k, v in items.items()})
    return row


def test_dms_formats():
    assert dms_to_decimal("54°47'26.68\"N") == pytest.approx(54.790744, abs=1e-5)
    assert dms_to_decimal("51°33'8.253''N") == pytest.approx(51.552293, abs=1e-5)
    assert dms_to_decimal("22°30,971''W") == pytest.approx(-22.516183, abs=1e-5)
    assert np.isnan(dms_to_decimal("73°39'73.90\"N"))     # seconds >= 60
    assert dms_to_decimal("-5.12") == -5.12


def test_subcodes_not_double_counted_and_pii_dropped():
    raw = pd.DataFrame([
        # parent 6 = 5 = 3 + 2 -> total 5 + bags 1 = 6
        _raw_row(1, "A", "01/01/2020", **{"Plastic: Bags [2]": 1, "Plastic: Food [6]": 5,
                                          "Plastic: Food_plastic [610]": 3,
                                          "Plastic: Food_eps [620]": 2}),
        # parent under-filled (2 < 4+1): use children -> total 5
        _raw_row(2, "A", "01/04/2020", **{"Plastic: Food [6]": 2,
                                          "Plastic: Food_plastic [610]": 4,
                                          "Plastic: Food_eps [620]": 1}),
        # -99 sentinel in a pollutant column must not reach the total
        _raw_row(3, "A", "01/07/2020", **{"Plastic: Bags [2]": 7,
                                          "Pollutants: Other [111]": -99}),
    ])
    clean, items, cat, log = clean_surveys(raw)
    assert clean["total_items"].tolist() == [6, 5, 7]
    assert log["rows_with_parent_lt_children"] == 1
    assert log["sentinel_cells"] == 1
    assert "Email" not in clean.columns and "Survey entered by" not in clean.columns


def test_lag_features_only_use_the_past():
    raw = pd.DataFrame([
        _raw_row(1, "A", "10/01/2020", **{"Plastic: Bags [2]": 10}),
        _raw_row(2, "A", "10/04/2020", **{"Plastic: Bags [2]": 30}),
        _raw_row(3, "A", "10/07/2020", **{"Plastic: Bags [2]": 20}),
        _raw_row(4, "B", "10/01/2020", **{"Plastic: Bags [2]": 99}),
    ])
    clean, *_ = clean_surveys(raw)
    f = add_lag_features(clean).set_index("survey_id")
    assert np.isnan(f.loc[1, "prev_total"]) and np.isnan(f.loc[4, "prev_total"])
    assert f.loc[2, "prev_total"] == 10 and f.loc[3, "prev_total"] == 30
    assert f.loc[3, "beach_hist_median"] == 20          # median(10, 30)
    assert f.loc[2, "days_since_prev"] == 91


def test_copied_duplicate_survey_is_dropped():
    raw = pd.DataFrame([
        _raw_row(1, "A", "01/01/2015", **{"Plastic: Bags [2]": 4, "Plastic: Food [6]": 9}),
        _raw_row(2, "A", "01/04/2015", **{"Plastic: Bags [2]": 5}),
        _raw_row(3, "A", "01/07/2016", **{"Plastic: Bags [2]": 4, "Plastic: Food [6]": 9}),  # copy of 1
        _raw_row(4, "B", "01/07/2016", **{"Plastic: Bags [2]": 4, "Plastic: Food [6]": 9}),  # other beach: keep
        _raw_row(5, "C", "01/01/2016"), _raw_row(6, "C", "01/04/2016"),                     # two zeros: keep
    ])
    clean, items, cat, log = clean_surveys(raw)
    assert log["copied_duplicate_surveys_dropped"] == 1
    assert sorted(clean["survey_id"].tolist()) == [1, 2, 4, 5, 6]
    assert len(items) == len(clean)


def test_old_codes_merged_and_pieces_split():
    rows = [
        # 2012 survey teaches beach A its size split: 30 small, 70 medium, 0 large
        _raw_row(1, "A", "01/04/2012", **{"Plastic: Plastic_small [117]": 30, "Plastic: Plastic_large [46]": 70}),
        # 2005 survey uses the old form: 10 old pieces + 4 old large rope
        _raw_row(2, "A", "01/04/2005", **{"Survey: Old_plastic_pieces [202]": 10, "Survey: Old_rope_large [201]": 4}),
    ]
    for r in rows:
        r.setdefault("Plastic: Plastic_small [117]", "0")
        r.setdefault("Plastic: Plastic_large [46]", "0")
        r.setdefault("Plastic: Plastic_vlarge [47]", "0")
        r.setdefault("Plastic: Rope [31]", "0")
        r.setdefault("Survey: Old_plastic_pieces [202]", "0")
        r.setdefault("Survey: Old_rope_large [201]", "0")
    clean, items, cat, log = clean_surveys(pd.DataFrame(rows))
    old = clean.index[clean["survey_id"] == 2][0]
    assert items.loc[old, "plastic_rope"] == 4                       # 201 -> rope
    assert items.loc[old, ["plastic_small", "plastic_large", "plastic_vlarge"]].tolist() == [3, 7, 0]
    assert clean.loc[old, "total_items"] == 14                       # total unchanged
    assert bool(clean.loc[old, "pieces_imputed"])
    assert not any(c.startswith("item_") for c in items.columns)
