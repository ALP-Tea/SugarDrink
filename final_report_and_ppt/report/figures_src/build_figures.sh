#!/usr/bin/env bash
# 編譯 figures_src/ 下的 TikZ 圖（Windows 端 MiKTeX XeLaTeX），
# 輸出 PDF 與 300 DPI PNG 到 report/figures/。
# 用法：./build_figures.sh [圖名 ...]   （不給圖名就全部編譯）
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
XELATEX="/mnt/c/Users/user/AppData/Local/Programs/MiKTeX/miktex/bin/x64/xelatex.exe"
BUILD="/mnt/c/Users/user/AppData/Local/Temp/sugardrink_build/figures"
OUT="$HERE/../figures"
mkdir -p "$BUILD" "$OUT"
cp "$HERE"/*.tex "$BUILD/"

targets=("$@")
[ ${#targets[@]} -eq 0 ] && targets=(er_diagram relational_schema architecture)
for t in "${targets[@]}"; do
  if ! (cd "$BUILD" && "$XELATEX" --enable-installer -interaction=nonstopmode -halt-on-error "$t.tex" >"$t.buildlog" 2>&1); then
    echo "== $t 編譯失敗，log 最後幾行："; tr -d '\r' < "$BUILD/$t.log" | grep -A4 '^!' | head -30; exit 1
  fi
  cp "$BUILD/$t.pdf" "$OUT/$t.pdf"
done

"$HERE/../../.venv/bin/python" -I - "$OUT" "${targets[@]}" <<'PY'
import sys
from pathlib import Path
import pymupdf
out = Path(sys.argv[1])
for t in sys.argv[2:]:
    doc = pymupdf.open(out / f"{t}.pdf")
    page = doc[0]
    pix = page.get_pixmap(dpi=300)
    pix.save(out / f"{t}.png")
    print(f"{t}: {page.rect.width/72*2.54:.1f} x {page.rect.height/72*2.54:.1f} cm, png {pix.width}x{pix.height}")
PY
