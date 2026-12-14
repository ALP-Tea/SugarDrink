#!/usr/bin/env bash
# 用 Windows 端 MiKTeX 的 XeLaTeX 編譯報告（編兩次，讓圖表編號與交叉參照正確），PDF 拷回 report/。
# 字型：新細明體（內文）、微軟正黑體（標題與粗體）、Times New Roman、Consolas。
# 用法：./build_report.sh
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
XELATEX="/mnt/c/Users/user/AppData/Local/Programs/MiKTeX/miktex/bin/x64/xelatex.exe"
WORK="/mnt/c/Users/user/AppData/Local/Temp/sugardrink_build/report"
NAME=SugarDrink_FinalReport
mkdir -p "$WORK"
rm -rf "$WORK/figures"
cp "$HERE/$NAME.tex" "$WORK/"
cp -r "$HERE/figures" "$WORK/figures"
for pass in 1 2; do
  if ! (cd "$WORK" && "$XELATEX" --enable-installer -interaction=nonstopmode -halt-on-error "$NAME.tex" >"pass$pass.buildlog" 2>&1); then
    echo "== 第 $pass 次編譯失敗，log 中的錯誤："; tr -d '\r' < "$WORK/$NAME.log" | grep -A6 '^!' | head -40; exit 1
  fi
done
cp "$WORK/$NAME.pdf" "$HERE/$NAME.pdf"
log=$(tr -d '\r' < "$WORK/$NAME.log")
echo "$log" | grep -E "undefined|Missing character" | sort | uniq -c | head -20 || true
echo "overfull hbox：$(echo "$log" | grep -c 'Overfull \\hbox' || true) 處"
"$HERE/../.venv/bin/python" -I -c "import pymupdf,sys; print('頁數：', pymupdf.open(sys.argv[1]).page_count)" "$HERE/$NAME.pdf"
