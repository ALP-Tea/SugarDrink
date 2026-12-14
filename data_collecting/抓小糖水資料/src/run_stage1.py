"""Stage 1 pipeline: real data -> data/processed/ (rerunnable; every page is read from data/raw/ when cached).

    python src/run_stage1.py            # whole pipeline
    python src/run_stage1.py --no-crawl # skip regions + scrapers, rebuild tables from data/interim/

Steps
  1. build_regions.py       cities / districts from NLSC open data
  2. run_scrapers.py        every brand scraper in src/scrapers/brands/ -> data/interim/
  3. build_menu_tables.py   brands / categories / products / product_categories
  4. build_store_table.py   stores (addresses aligned to districts)
  5. check_processed.py     integrity checks (must pass)
  6. write_scrape_report.py data/processed/SCRAPE_REPORT.md
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent


def run(script: str, *args: str) -> None:
    print(f"\n=== {script} {' '.join(args)}".rstrip(), flush=True)
    r = subprocess.run([sys.executable, str(SRC / script), *args], cwd=SRC)
    if r.returncode != 0:
        sys.exit(f"{script} failed with exit code {r.returncode}")


def main() -> None:
    if "--no-crawl" not in sys.argv:
        run("build_regions.py")
        run("run_scrapers.py")
    run("build_menu_tables.py")
    run("build_store_table.py")
    run("check_processed.py")
    run("write_scrape_report.py")


if __name__ == "__main__":
    main()
