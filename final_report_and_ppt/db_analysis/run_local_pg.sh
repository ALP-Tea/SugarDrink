#!/usr/bin/env bash
# 在 Windows 已安裝的 PostgreSQL 17 上另開一個「臨時」cluster（port 55432、trust 驗證），
# 還原 supabase_backup.sql 的整理後複本，並執行分析與 EXPLAIN 腳本。
# 不會碰到既有的 postgresql-x64-17 服務，也不會連到 Supabase。
#
# 用法：
#   ./run_local_pg.sh init       # 建立並啟動臨時 cluster、還原備份
#   ./run_local_pg.sh run X.sql  # 執行 db_analysis/X.sql，輸出寫到 results/X.txt
#   ./run_local_pg.sh psql "SQL" # 執行一段 SQL
#   ./run_local_pg.sh stop       # 停止臨時 cluster
#   ./run_local_pg.sh destroy    # 停止並刪除臨時 cluster
#   DB=sugardrink_big ./run_local_pg.sh load_handoff
#                                # 用 data_collecting 交接包（334,370 筆 CSV）建立新資料庫，
#                                # 依序執行交接包的 import_supabase.sql、import_csv.psql、finish_import.sql
#   之後的 run／psql 加上 DB=sugardrink_big 就會在新資料庫上執行（預設 sugardrink 是舊的 3 家店資料）
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
PGBIN="/mnt/c/Program Files/PostgreSQL/17/bin"
WPGBIN='C:\Program Files\PostgreSQL\17\bin'
WORK="/mnt/c/Users/user/AppData/Local/Temp/sugardrink_pg"
WWORK='C:\Users\user\AppData\Local\Temp\sugardrink_pg'
PORT=55432
DB="${DB:-sugardrink}"

export PGCLIENTENCODING=UTF8
export WSLENV="${WSLENV:-}:PGCLIENTENCODING/u"

psqlw() { (cd "$WORK" && "$PGBIN/psql.exe" -X -q -p "$PORT" -U postgres "$@"); }
# initdb/pg_ctl 需要找到同目錄的 postgres.exe；從 WSL 直接執行時 argv[0] 是 Linux 路徑而找不到，
# 所以改由 PowerShell 以 Windows 路徑呼叫。啟動伺服器用 Start-Process，避免子行程佔住管線。
pwsh() { (cd "$WORK" && powershell.exe -NoProfile -Command "$1" | tr -d '\r'); }
is_up() { (cd "$WORK" && "$PGBIN/pg_isready.exe" -p "$PORT" -t "${1:-1}" >/dev/null 2>&1); }

start_server() {
  is_up && return 0
  pwsh "Start-Process -WindowStyle Hidden -FilePath '$WPGBIN\\pg_ctl.exe' -ArgumentList 'start','-D','\"$WWORK\\data\"','-o','\"-p $PORT\"','-l','\"$WWORK\\server.log\"'"
  is_up 60 || { echo "server did not start"; exit 1; }
}

case "${1:-}" in
  init)
    mkdir -p "$WORK"
    if [ ! -d "$WORK/data" ]; then
      pwsh "& '$WPGBIN\\initdb.exe' -D '$WWORK\\data' -U postgres -A trust -E UTF8 --locale=zh-TW" >"$WORK/initdb.log" 2>&1
    fi
    start_server
    # 整理後的備份複本：原檔不動，只在 CREATE SCHEMA public 之後補上 pg_trgm
    sed 's/^CREATE SCHEMA public;$/CREATE SCHEMA public;\nCREATE EXTENSION IF NOT EXISTS pg_trgm WITH SCHEMA public;/' \
      "$REPO/supabase_backup.sql" > "$WORK/supabase_backup_local.sql"
    psqlw -d postgres -c "DROP DATABASE IF EXISTS $DB;" -c "CREATE DATABASE $DB;"
    psqlw -d postgres -c "DO \$\$ BEGIN
        IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='anon') THEN CREATE ROLE anon NOLOGIN; END IF;
        IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='authenticated') THEN CREATE ROLE authenticated NOLOGIN; END IF;
        IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='service_role') THEN CREATE ROLE service_role NOLOGIN; END IF;
        IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='supabase_admin') THEN CREATE ROLE supabase_admin NOLOGIN; END IF;
      END \$\$;"
    psqlw -d "$DB" -v ON_ERROR_STOP=0 -f supabase_backup_local.sql >"$WORK/restore.log" 2>&1 || true
    psqlw -d "$DB" -c "VACUUM ANALYZE;"
    echo "restore errors: $(grep -c 'ERROR' "$WORK/restore.log" || true)"
    ;;
  start)
    start_server; echo "up"
    ;;
  load_handoff)
    start_server
    SRC="$REPO/data_collecting/抓小糖水資料/output"
    rm -rf "$WORK/handoff"; mkdir -p "$WORK/handoff"
    cp -r "$SRC/csv" "$SRC/sql" "$WORK/handoff/"      # 只複製，不改動 data_collecting
    psqlw -d postgres -c "DROP DATABASE IF EXISTS $DB;" -c "CREATE DATABASE $DB;"
    (cd "$WORK/handoff" && "$PGBIN/psql.exe" -X -q -p "$PORT" -U postgres -d "$DB" -v ON_ERROR_STOP=1 -1 \
        -f sql/import_supabase.sql -f sql/import_csv.psql -f sql/finish_import.sql) >"$WORK/handoff/import.log" 2>&1 \
      || { tr -d '\r' < "$WORK/handoff/import.log" | tail -20; exit 1; }
    tr -d '\r' < "$WORK/handoff/import.log" | tail -25
    ;;
  run)
    f="$2"; base="$(basename "$f" .sql)"
    cp "$HERE/$f" "$WORK/$base.sql"
    psqlw -d "$DB" -v ON_ERROR_STOP=1 -f "$base.sql" -o "$base.out" 2>"$WORK/$base.err" || { tr -d '\r' < "$WORK/$base.err"; exit 1; }
    tr -d '\r' < "$WORK/$base.out" > "$HERE/results/$base.txt"
    echo "wrote results/$base.txt"
    ;;
  psql)
    shift; psqlw -d "$DB" -c "$*" | tr -d '\r'
    ;;
  stop)
    pwsh "& '$WPGBIN\\pg_ctl.exe' stop -D '$WWORK\\data' -w" || true
    ;;
  destroy)
    pwsh "& '$WPGBIN\\pg_ctl.exe' stop -D '$WWORK\\data' -w" || true
    rm -rf "$WORK"
    ;;
  *)
    echo "usage: $0 {init|start|load_handoff|run file.sql|psql SQL|stop|destroy}"; exit 2;;
esac
