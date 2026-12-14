#!/usr/bin/env bash
# 用 Windows 端的 LibreOffice 把 pptx/docx 轉成 PDF（輸出在原檔旁邊）。
# 用法：./office_to_pdf.sh slides/SugarDrink_Presentation.pptx [更多檔案…]
set -euo pipefail
SOFFICE="/mnt/c/Program Files/LibreOffice/program/soffice.exe"
WORK=/mnt/c/Users/user/AppData/Local/Temp/sugardrink_office
PROFILE="file:///C:/Users/user/AppData/Local/Temp/sugardrink_office/profile"
mkdir -p "$WORK/in" "$WORK/out"
for src in "$@"; do
  src=$(realpath "$src")
  name=$(basename "$src")
  cp "$src" "$WORK/in/$name"
  rm -f "$WORK/out/${name%.*}.pdf"
  "$SOFFICE" "-env:UserInstallation=$PROFILE" --headless --norestore \
    --convert-to pdf --outdir "$(wslpath -w "$WORK/out")" "$(wslpath -w "$WORK/in/$name")" >/dev/null 2>&1 || true
  if [[ ! -s "$WORK/out/${name%.*}.pdf" ]]; then
    echo "轉檔失敗：$name" >&2; exit 1
  fi
  cp "$WORK/out/${name%.*}.pdf" "$(dirname "$src")/${name%.*}.pdf"
  echo "wrote $(dirname "$src")/${name%.*}.pdf"
done
