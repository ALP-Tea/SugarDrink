#!/usr/bin/env bash
# 06_concurrency.sh：在本機副本的複製資料庫 sugardrink_cc 上做併行測試，跑完即刪除。
# 新資料版：以 sugardrink_big（data_collecting 交接包）為範本複製。
# 每個測試同時開 N 個 psql 連線，用 pg_sleep_until() 讓所有連線在同一時刻開始，
# 確保交易真的重疊。不會連到 Supabase。
# 前置：./run_local_pg.sh init（或 start）已讓臨時 cluster 在 55432 埠執行。
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
PGBIN="/mnt/c/Program Files/PostgreSQL/17/bin"
WORK="/mnt/c/Users/user/AppData/Local/Temp/sugardrink_pg"
PORT=55432
DB=sugardrink_cc
OUT="$HERE/results/06_concurrency.txt"
export PGCLIENTENCODING=UTF8
export WSLENV="${WSLENV:-}:PGCLIENTENCODING/u"

psqlw() { (cd "$WORK" && "$PGBIN/psql.exe" -X -q -p "$PORT" -U postgres "$@" 2> >(grep -v 'could not find' >&2)); }
q() { psqlw -d "$DB" -At -c "$1" | tr -d '\r'; }
log() { echo "$*" | tee -a "$OUT"; }
YM="to_char(NOW() AT TIME ZONE 'Asia/Taipei', 'YYYY-MM')"

# 同時啟動 n 個連線執行 $WORK/$sqlfile，結果寫到 $WORK/cc_<tag>_<i>.out
fire() {
  local tag="$1" sqlfile="$2" n="$3" t i
  t="$(date -d '+15 seconds' '+%Y-%m-%d %H:%M:%S%:z')"
  for i in $(seq 1 "$n"); do
    psqlw -d "$DB" -v t="$t" -v i="$i" -f "$sqlfile" -o "cc_${tag}_${i}.out" >/dev/null 2>&1 &
  done
  wait
}
count_errors() { cat "$WORK"/cc_"$1"_*.out | tr -d '\r' | grep -c "^ERR 23505" || true; }

: > "$OUT"
psqlw -d postgres -c "DROP DATABASE IF EXISTS $DB;" >/dev/null
psqlw -d postgres -c "CREATE DATABASE $DB TEMPLATE ${TEMPLATE_DB:-sugardrink_big};" >/dev/null
rm -f "$WORK"/cc_*.out
log "併行測試｜PostgreSQL $(q 'SHOW server_version')｜default_transaction_isolation=$(q 'SHOW default_transaction_isolation')"
log ""

# ---------- T1 increment_store_view：50 個連線同時 +1 ----------
cat > "$WORK/cc_t1.sql" <<'SQL'
SELECT pg_sleep_until(:'t');
SELECT increment_store_view(1);
SQL
before=$(q "SELECT view_count FROM store_monthly_views WHERE store_id = 1 AND year_month = $YM")
fire t1 cc_t1.sql 50
after=$(q "SELECT view_count FROM store_monthly_views WHERE store_id = 1 AND year_month = $YM")
log "T1 原子累加 increment_store_view(1)｜50 個連線同時呼叫"
log "   before=$before after=$after 增加=$((after - before))（預期 50）"
log ""

# ---------- T2 對照組：先讀再寫（read-modify-write） ----------
cat > "$WORK/cc_t2.sql" <<'SQL'
SELECT pg_sleep_until(:'t');
BEGIN;
SELECT view_count AS v FROM store_monthly_views
WHERE store_id = 2 AND year_month = to_char(NOW() AT TIME ZONE 'Asia/Taipei', 'YYYY-MM') \gset
SELECT pg_sleep(0.1);
UPDATE store_monthly_views SET view_count = :v + 1
WHERE store_id = 2 AND year_month = to_char(NOW() AT TIME ZONE 'Asia/Taipei', 'YYYY-MM');
COMMIT;
SQL
before=$(q "SELECT view_count FROM store_monthly_views WHERE store_id = 2 AND year_month = $YM")
fire t2 cc_t2.sql 50
after=$(q "SELECT view_count FROM store_monthly_views WHERE store_id = 2 AND year_month = $YM")
log "T2 對照組：SELECT 後在應用端 +1 再 UPDATE｜50 個連線同時執行"
log "   before=$before after=$after 增加=$((after - before))（遺失 $((50 - (after - before))) 次更新）"
log ""

# ---------- T3 登入失敗計數：與 auth_service.login_user 相同的先讀再寫 ----------
q "UPDATE users SET failed_login_attempts = 0, locked_until = NULL WHERE user_id = 'demo_user_3'" >/dev/null
cat > "$WORK/cc_t3.sql" <<'SQL'
SELECT pg_sleep_until(:'t');
BEGIN;
SELECT failed_login_attempts AS a, (locked_until IS NOT NULL AND locked_until > NOW()) AS locked
FROM users WHERE user_id = 'demo_user_3' \gset
\qecho 'SAW_LOCKED' :locked
SELECT pg_sleep(0.2);
UPDATE users
SET failed_login_attempts = :a + 1,
    locked_until = CASE WHEN :a + 1 >= 5 THEN NOW() + INTERVAL '15 minutes' END
WHERE user_id = 'demo_user_3';
COMMIT;
SQL
fire t3 cc_t3.sql 20
final=$(q "SELECT failed_login_attempts FROM users WHERE user_id = 'demo_user_3'")
locked=$(q "SELECT locked_until IS NOT NULL FROM users WHERE user_id = 'demo_user_3'")
saw_unlocked=$(cat "$WORK"/cc_t3_*.out | tr -d '\r' | grep -c "^SAW_LOCKED f" || true)
log "T3 登入失敗計數（現行寫法：讀出次數，驗證密碼約 0.2 秒，再寫回 次數+1）｜同一帳號 20 次錯誤密碼同時送出"
log "   最終 failed_login_attempts=$final（實際失敗 20 次）；被鎖定=$locked；讀到「未鎖定」而得以驗證密碼的請求=$saw_unlocked"
log ""

# ---------- T3-fix 改成單一原子 UPDATE ----------
q "UPDATE users SET failed_login_attempts = 0, locked_until = NULL WHERE user_id = 'demo_user_3'" >/dev/null
cat > "$WORK/cc_t3fix.sql" <<'SQL'
SELECT pg_sleep_until(:'t');
UPDATE users
SET failed_login_attempts = failed_login_attempts + 1,
    locked_until = CASE WHEN failed_login_attempts + 1 >= 5
                        THEN NOW() + INTERVAL '15 minutes' ELSE locked_until END
WHERE user_id = 'demo_user_3'
  AND (locked_until IS NULL OR locked_until <= NOW())
RETURNING failed_login_attempts;
SQL
fire t3fix cc_t3fix.sql 20
final=$(q "SELECT failed_login_attempts FROM users WHERE user_id = 'demo_user_3'")
accepted=$(cat "$WORK"/cc_t3fix_*.out | tr -d '\r' | grep -cE '^ *[0-9]+ *$' || true)
log "T3-fix 改寫：UPDATE ... SET failed_login_attempts = failed_login_attempts + 1 ... WHERE 未鎖定 RETURNING"
log "   最終 failed_login_attempts=$final；拿到計數（可繼續驗證密碼）的請求=$accepted（預期 5）"
log ""

# ---------- T4 同一使用者同時評同一杯飲料（upsert_rating） ----------
cat > "$WORK/cc_t4.sql" <<'SQL'
SELECT pg_sleep_until(:'t');
INSERT INTO product_ratings (
    user_id, store_id, product_id, score, comment, is_edited, is_deleted, updated_at
)
VALUES ('demo_user_3', 1, 2, (:i % 10) + 1, '', FALSE, FALSE, NOW())
ON CONFLICT (user_id, store_id, product_id)
DO UPDATE SET
    score = EXCLUDED.score,
    comment = EXCLUDED.comment,
    is_edited = CASE
        WHEN product_ratings.is_deleted THEN FALSE
        ELSE TRUE
    END,
    is_deleted = FALSE,
    updated_at = NOW()
RETURNING score;
\qecho 'ERR' :LAST_ERROR_SQLSTATE
SQL
fire t4 cc_t4.sql 20
rows=$(q "SELECT count(*) FROM product_ratings WHERE user_id = 'demo_user_3' AND store_id = 1 AND product_id = 2")
state=$(q "SELECT score || ' / is_edited=' || is_edited FROM product_ratings WHERE user_id = 'demo_user_3' AND store_id = 1 AND product_id = 2")
errs=$(cat "$WORK"/cc_t4_*.out | tr -d '\r' | grep "^ERR" | grep -vc "^ERR 00000" || true)
log "T4 同一使用者對同一飲品同時送出 20 次評分（INSERT ... ON CONFLICT DO UPDATE）"
log "   該使用者對此飲品的列數=$rows（預期 1）；最後狀態 score=$state；錯誤數=$errs"
log ""

# ---------- T5 收藏切換：先 DELETE，沒刪到才 INSERT ----------
cat > "$WORK/cc_t5.sql" <<'SQL'
SELECT pg_sleep_until(:'t');
BEGIN;
DELETE FROM user_favorites
WHERE user_id = 'demo_user_3' AND store_id = 1 AND product_id = 5
RETURNING product_id;
\if :ROW_COUNT
\else
SELECT pg_sleep(0.1);
INSERT INTO user_favorites (user_id, store_id, product_id)
VALUES ('demo_user_3', 1, 5);
\endif
COMMIT;
\qecho 'ERR' :LAST_ERROR_SQLSTATE
SQL
fire t5 cc_t5.sql 10
rows=$(q "SELECT count(*) FROM user_favorites WHERE user_id = 'demo_user_3' AND store_id = 1 AND product_id = 5")
errs=$(count_errors t5)
log "T5 同一使用者對同一飲品同時按 10 次收藏（toggle_favorite 的 DELETE→INSERT）"
log "   最後收藏列數=$rows；因主鍵衝突失敗（SQLSTATE 23505，API 會回 500）的請求=$errs"
log ""

psqlw -d postgres -c "DROP DATABASE $DB;" >/dev/null
rm -f "$WORK"/cc_*.out "$WORK"/cc_*.sql
log "（測試資料庫 $DB 已刪除）"
