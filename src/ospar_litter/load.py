"""Read the raw OSPAR CSV exports in data/raw/ into one DataFrame."""
from pathlib import Path

import pandas as pd

from .config import RAW_DIR


def raw_files(raw_dir: Path = RAW_DIR) -> list[Path]:
    """All CSV exports in the raw folder, sorted by name."""
    return sorted(Path(raw_dir).glob("*.csv"))


def raw_size_mb(raw_dir: Path = RAW_DIR) -> float:
    """Total size of the raw CSV files on disk, in megabytes."""
    return sum(f.stat().st_size for f in raw_files(raw_dir)) / 1e6


def load_raw(raw_dir: Path = RAW_DIR) -> pd.DataFrame:
    """Concatenate every export in raw_dir.

    Everything is read as text so that nothing gets silently coerced; types
    are set during cleaning. A `source_file` column records where each row
    came from. Overlapping exports (e.g. one "all years" file plus per-year
    files) are de-duplicated on Survey ID.
    """
    files = raw_files(raw_dir)
    if not files:
        raise FileNotFoundError(
            f"No CSV files in {raw_dir}. Download each survey year manually "
            "from the OSPAR portal and save the files there as ospar_<year>.csv."
        )
    frames = []
    for f in files:
        df = pd.read_csv(f, dtype=str, encoding="utf-8-sig")
        df["source_file"] = f.name
        frames.append(df)
    df = pd.concat(frames, ignore_index=True)
    n_before = len(df)
    df = df.drop_duplicates(subset="Survey ID", keep="last").reset_index(drop=True)
    df.attrs["n_duplicate_rows_across_files"] = n_before - len(df)
    return df
