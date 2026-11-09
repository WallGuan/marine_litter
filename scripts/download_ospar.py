#!/usr/bin/env python3
"""Download OSPAR beach-litter survey exports, one CSV per survey year.

Source: https://beachlitter.ospar.org/survey/export

The portal builds the CSV from a web form. This script reads that form,
fills it in the way a browser would (keeping hidden fields such as CSRF
tokens), sets the year, submits it, and saves each year to
data/raw/ospar_<year>.csv.

NOTE: this was written without access to the live page (it was blocked from
the environment the script was written in), so the form-handling is generic.
If it does not work first time:

  1. Run with --inspect to print the form's fields and options.
  2. Or, in your browser, open the export page, press F12 -> Network, click
     Export, copy the request URL, and pass it with --url-template, putting
     {year} where the year goes, e.g.
       --url-template "https://beachlitter.ospar.org/survey/export?year={year}&format=csv"

Usage:
  python scripts/download_ospar.py --years 2001-2020
  python scripts/download_ospar.py --years 2019 2020 --overwrite
  python scripts/download_ospar.py --inspect
"""
from __future__ import annotations

import argparse
import io
import re
import sys
import time
import zipfile
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

EXPORT_PAGE = "https://beachlitter.ospar.org/survey/export"
REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = REPO_ROOT / "data" / "raw"
HEADERS = {"User-Agent": "Mozilla/5.0 (academic course project; OSPAR beach litter)"}
EXPECTED_HEADER = '"RefNo"'          # first column of every export seen so far
YEAR_RE = re.compile(r"^(19|20)\d{2}$")


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def parse_years(tokens: list[str]) -> list[int]:
    """'2001-2003 2010' -> [2001, 2002, 2003, 2010]."""
    years: set[int] = set()
    for t in tokens:
        if "-" in t:
            a, b = t.split("-", 1)
            years.update(range(int(a), int(b) + 1))
        else:
            years.add(int(t))
    return sorted(years)


def extract_csv(content: bytes) -> bytes | None:
    """Return CSV bytes if `content` is an OSPAR export (plain or zipped)."""
    if content[:2] == b"PK":                       # zip archive
        with zipfile.ZipFile(io.BytesIO(content)) as zf:
            names = [n for n in zf.namelist() if n.lower().endswith(".csv")]
            if not names:
                return None
            return zf.read(names[0])
    text = content[:200].decode("utf-8-sig", errors="ignore").lstrip()
    if text.startswith(EXPECTED_HEADER) or text.startswith("RefNo"):
        return content
    return None


def n_data_rows(csv_bytes: bytes) -> int:
    import pandas as pd
    return len(pd.read_csv(io.BytesIO(csv_bytes), dtype=str))


# ---------------------------------------------------------------------------
# form discovery
# ---------------------------------------------------------------------------
def get_form(session: requests.Session) -> dict:
    """Fetch the export page and describe its export form."""
    r = session.get(EXPORT_PAGE, timeout=60)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")
    forms = soup.find_all("form")
    if not forms:
        raise RuntimeError("No <form> found on the export page (it may be built "
                           "by JavaScript). Use --url-template instead.")

    # Prefer the form that mentions export/csv/year.
    def score(f):
        t = str(f).lower()
        return sum(k in t for k in ("export", "csv", "year", "survey"))
    form = max(forms, key=score)

    fields, selects, submits = {}, {}, []
    for inp in form.find_all("input"):
        name, typ = inp.get("name"), (inp.get("type") or "text").lower()
        if not name:
            continue
        if typ in ("submit", "button", "image"):
            submits.append((name, inp.get("value", "")))
        elif typ in ("checkbox", "radio"):
            if inp.has_attr("checked"):
                fields.setdefault(name, []).append(inp.get("value", "on"))
        else:
            fields[name] = inp.get("value", "")
    for sel in form.find_all("select"):
        name = sel.get("name")
        if not name:
            continue
        opts = [(o.get("value", o.text.strip()), o.text.strip()) for o in sel.find_all("option")]
        selects[name] = opts
        chosen = [o.get("value", o.text.strip()) for o in sel.find_all("option") if o.has_attr("selected")]
        if chosen:
            fields[name] = chosen if sel.has_attr("multiple") else chosen[0]
        elif opts and not sel.has_attr("multiple"):
            fields[name] = opts[0][0]
    for btn in form.find_all("button"):
        if btn.get("name"):
            submits.append((btn["name"], btn.get("value", btn.text.strip())))

    return {
        "action": urljoin(EXPORT_PAGE, form.get("action") or EXPORT_PAGE),
        "method": (form.get("method") or "get").lower(),
        "fields": fields, "selects": selects, "submits": submits,
    }


def year_fields(form: dict) -> list[str]:
    """Names of the form fields that take a year."""
    names = [n for n, opts in form["selects"].items()
             if opts and sum(bool(YEAR_RE.match(str(v))) for v, _ in opts) >= len(opts) / 2]
    names += [n for n in form["fields"] if "year" in n.lower() and n not in names]
    return names


def choose_option(form: dict, keywords: tuple[str, ...]) -> None:
    """For non-year selects (e.g. survey type, format), pick the option whose
    label contains one of the keywords, if any (e.g. '100', 'csv')."""
    for name, opts in form["selects"].items():
        for value, label in opts:
            if any(k in f"{value} {label}".lower() for k in keywords):
                form["fields"][name] = value
                break


def print_form(form: dict) -> None:
    print(f"action: {form['action']}\nmethod: {form['method'].upper()}")
    print("fields (default values):")
    for k, v in form["fields"].items():
        print(f"  {k} = {v!r}")
    print("select options:")
    for k, opts in form["selects"].items():
        shown = ", ".join(f"{v!r}:{l!r}" for v, l in opts[:15])
        more = f" ... (+{len(opts) - 15})" if len(opts) > 15 else ""
        print(f"  {k}: {shown}{more}")
    print("submit buttons:", form["submits"])
    print("detected year field(s):", year_fields(form))


# ---------------------------------------------------------------------------
# download
# ---------------------------------------------------------------------------
def download_year_form(session, form, year: int) -> bytes | None:
    yfields = year_fields(form)
    if not yfields:
        raise RuntimeError("Could not find a year field in the form. Run with "
                           "--inspect, or use --url-template.")
    data = dict(form["fields"])
    for name in yfields:                 # handles single year or from/to pair
        data[name] = str(year)
    # Pick an export/CSV submit button if there is one.
    for name, value in form["submits"]:
        if any(k in f"{name} {value}".lower() for k in ("csv", "export", "download")):
            data[name] = value
            break
    if form["method"] == "post":
        r = session.post(form["action"], data=data, timeout=300,
                         headers={"Referer": EXPORT_PAGE})
    else:
        r = session.get(form["action"], params=data, timeout=300)
    r.raise_for_status()
    return extract_csv(r.content)


def download_year_template(session, template: str, year: int) -> bytes | None:
    r = session.get(template.format(year=year), timeout=300)
    r.raise_for_status()
    return extract_csv(r.content)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--years", nargs="+", default=["2001-2020"],
                    help="years or ranges, e.g. 2001-2025 or 2019 2020")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--url-template", help="direct export URL with {year}")
    ap.add_argument("--inspect", action="store_true", help="print the form and exit")
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--sleep", type=float, default=2.0, help="seconds between requests")
    args = ap.parse_args(argv)

    args.out.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers.update(HEADERS)

    form = None
    if not args.url_template:
        form = get_form(session)
        choose_option(form, ("100", "csv"))
        if args.inspect:
            print_form(form)
            return 0

    ok, failed = [], []
    for year in parse_years(args.years):
        dest = args.out / f"ospar_{year}.csv"
        if dest.exists() and not args.overwrite:
            print(f"{year}: {dest.name} exists, skipping")
            ok.append(year)
            continue
        try:
            csv = (download_year_template(session, args.url_template, year)
                   if args.url_template else download_year_form(session, form, year))
        except Exception as e:  # keep going with the other years
            print(f"{year}: FAILED ({e})")
            failed.append(year)
            continue
        if csv is None:
            print(f"{year}: response was not an OSPAR CSV export")
            failed.append(year)
        elif n_data_rows(csv) == 0:
            print(f"{year}: export is empty, not saved")
        else:
            dest.write_bytes(csv)
            print(f"{year}: saved {dest.name} ({n_data_rows(csv)} surveys, "
                  f"{len(csv) / 1e6:.2f} MB)")
            ok.append(year)
        time.sleep(args.sleep)

    print(f"\nDone: {len(ok)} year(s) available, {len(failed)} failed.")
    if failed:
        print("For failed years, run with --inspect, or export them by hand from "
              f"{EXPORT_PAGE} and save as data/raw/ospar_<year>.csv.")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
