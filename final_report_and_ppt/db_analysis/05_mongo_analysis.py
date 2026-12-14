"""NoSQL 分析（N1、N2）：在本機臨時 mongod 上載入 mongo_backup.json 後執行。

用法：
    MONGOD=/path/to/mongod ../.venv/bin/python 05_mongo_analysis.py

腳本會自己啟動一個只綁 127.0.0.1 的臨時 mongod（資料放在暫存資料夾），
跑完後關閉並刪除資料。不會連到 MongoDB Atlas。
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from bson import json_util
from pymongo import ASCENDING, MongoClient

HERE = Path(__file__).resolve().parent
BACKUP = HERE.parent.parent / "mongo_backup.json"
OUT = HERE / "results" / "05_mongo_analysis.txt"
PORT = 27117
TTL_DAYS = 90  # 與部署時 .env 的 BEHAVIOR_LOG_TTL_DAYS 相同
# 店名取自 PostgreSQL stores 表（見 results/02_user_functions.txt）
STORE_NAMES = {4: "鶴茶樓 鶴頂紅茶商店（新店七張店）", 8: "一沐日 公館羅斯福店", 9: "50嵐 公館店"}

lines: list[str] = []


def emit(text: str = "") -> None:
    print(text)
    lines.append(text)


def show_pipeline(name: str, pipeline: list) -> None:
    emit(f"--- {name} pipeline")
    emit(json_util.dumps(pipeline, indent=2, ensure_ascii=False))


def main() -> int:
    mongod = os.environ.get("MONGOD") or shutil.which("mongod")
    if not mongod:
        print("找不到 mongod，請用 MONGOD 環境變數指定路徑", file=sys.stderr)
        return 1

    workdir = Path(tempfile.mkdtemp(prefix="sugardrink_mongo_"))
    (workdir / "db").mkdir()
    proc = subprocess.Popen(
        [mongod, "--dbpath", str(workdir / "db"), "--port", str(PORT),
         "--bind_ip", "127.0.0.1", "--logpath", str(workdir / "mongod.log"), "--quiet"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        client = MongoClient("127.0.0.1", PORT, serverSelectionTimeoutMS=30000)
        client.admin.command("ping")
        coll = client["drink_app_logs"]["user_behaviors"]

        docs = json_util.loads(BACKUP.read_text(encoding="utf-8"))
        coll.insert_many(docs)
        # 與 BackEnd/app/db/mongodb.py 相同的兩個索引
        coll.create_index([("created_at", ASCENDING)], expireAfterSeconds=TTL_DAYS * 86400)
        coll.create_index([("event_type", ASCENDING), ("created_at", ASCENDING)])

        emit(f"=== 載入 {BACKUP.name}：{coll.count_documents({})} 筆 ===")
        emit("--- 依 event_type 計數")
        for row in coll.aggregate([{"$group": {"_id": "$event_type", "n": {"$sum": 1}}}, {"$sort": {"n": -1}}]):
            emit(f"{row['_id']}: {row['n']}")
        emit("--- 索引")
        for name, info in coll.index_information().items():
            extra = f", expireAfterSeconds={info['expireAfterSeconds']}" if "expireAfterSeconds" in info else ""
            emit(f"{name}: {info['key']}{extra}")

        # 以備份中最後一筆事件的時間為基準往前 30 天，讓結果可重現
        latest = coll.find_one(sort=[("created_at", -1)])["created_at"]
        since = latest - timedelta(days=30)

        emit("")
        emit("=== N1 各店家 × 來源頁面的點擊數、登入比例與不重複 session ===")
        n1 = [
            {"$match": {"event_type": "click", "created_at": {"$gte": since}}},
            {"$group": {
                "_id": {"store_id": "$store_id", "source_page": "$source_page"},
                "clicks": {"$sum": 1},
                "logged_in": {"$sum": {"$cond": [{"$ne": [{"$ifNull": ["$user_id", None]}, None]}, 1, 0]}},
                "sessions": {"$addToSet": "$session_id"},
                "first_click": {"$min": "$created_at"},
                "last_click": {"$max": "$created_at"},
            }},
            {"$project": {
                "_id": 0,
                "store_id": "$_id.store_id",
                "source_page": "$_id.source_page",
                "clicks": 1,
                "logged_in": 1,
                "anonymous": {"$subtract": ["$clicks", "$logged_in"]},
                "unique_sessions": {"$size": "$sessions"},
                "first_click": 1,
                "last_click": 1,
            }},
            {"$sort": {"clicks": -1, "store_id": 1}},
        ]
        show_pipeline("N1", n1)
        emit("--- N1 結果")
        emit("store_id | store | source_page | clicks | logged_in | anonymous | unique_sessions | first_click(UTC) | last_click(UTC)")
        for r in coll.aggregate(n1):
            emit(" | ".join(str(x) for x in [
                r["store_id"], STORE_NAMES.get(r["store_id"], "?"), r["source_page"], r["clicks"],
                r["logged_in"], r["anonymous"], r["unique_sessions"],
                r["first_click"].strftime("%Y-%m-%d %H:%M:%S"), r["last_click"].strftime("%Y-%m-%d %H:%M:%S"),
            ]))

        emit("--- N1 執行計畫（winning plan 的第一個 stage）")
        plan = client["drink_app_logs"].command(
            "explain", {"aggregate": "user_behaviors", "pipeline": n1, "cursor": {}}, verbosity="executionStats")
        stages = plan.get("stages") or []
        cursor_stage = stages[0]["$cursor"] if stages else plan
        qp = cursor_stage.get("queryPlanner", {})
        winning = qp.get("winningPlan", {})
        emit(json.dumps(winning, ensure_ascii=False, default=str, indent=2)[:1500])
        es = cursor_stage.get("executionStats", {})
        if es:
            emit(f"nReturned={es.get('nReturned')} totalKeysExamined={es.get('totalKeysExamined')} "
                 f"totalDocsExamined={es.get('totalDocsExamined')}")

        emit("")
        emit("=== N2 搜尋落空的關鍵字（result_count = 0） ===")
        n2 = [
            {"$match": {"event_type": "search", "created_at": {"$gte": since}, "result_count": 0}},
            {"$group": {
                "_id": {"$toLower": "$keyword"},
                "times": {"$sum": 1},
                "users": {"$addToSet": "$user_id"},
                "last_searched": {"$max": "$created_at"},
            }},
            {"$project": {"_id": 0, "keyword": "$_id", "times": 1,
                          "distinct_users": {"$size": "$users"}, "last_searched": 1}},
            {"$sort": {"times": -1, "keyword": 1}},
            {"$limit": 20},
        ]
        show_pipeline("N2", n2)
        result = list(coll.aggregate(n2))
        emit(f"--- N2 結果：{len(result)} 筆")
        for r in result:
            emit(str(r))
        emit(f"search 事件總數：{coll.count_documents({'event_type': 'search'})}")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            proc.kill()
        shutil.rmtree(workdir, ignore_errors=True)

    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {OUT.relative_to(HERE)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
