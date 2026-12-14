"""Project-wide filesystem locations."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = ROOT / "src"
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"            # untouched responses (HTML / XML / JSON / CSV)
INTERIM_DIR = DATA_DIR / "interim"    # parsed-but-not-cleaned rows, one file per source
PROCESSED_DIR = DATA_DIR / "processed"  # cleaned tables aligned to the target schema
LOG_DIR = ROOT / "logs"
OUTPUT_DIR = ROOT / "output"

for _d in (RAW_DIR, INTERIM_DIR, PROCESSED_DIR, LOG_DIR):
    _d.mkdir(parents=True, exist_ok=True)
