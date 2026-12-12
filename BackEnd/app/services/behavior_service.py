from datetime import datetime, timezone
import logging
from typing import Optional
from pymongo.database import Database
from pymongo.errors import PyMongoError
from app.repositories import behavior_repo
from app.schemas.behavior import ClickEventCreate, SearchEventCreate

logger = logging.getLogger(__name__)


def record_click(
    db: Optional[Database],
    user_id: Optional[str],
    client_ip: str,
    body: ClickEventCreate,
) -> dict:
    if db is None:
        return {"recorded": False, "reason": "MONGODB_URI 未設定"}

    doc = {
        "event_type": "click",
        "user_id": user_id,
        "session_id": body.session_id,
        "client_ip": client_ip,
        "target_type": body.target_type,
        "target_id": body.target_id,
        "store_id": body.store_id,
        "product_id": body.product_id,
        "source_page": body.source_page,
        "metadata": body.metadata or {},
        "created_at": datetime.now(timezone.utc),
    }
    try:
        event_id = behavior_repo.insert_behavior_event(db, doc)
        return {"recorded": True, "event_id": event_id}
    except PyMongoError as exc:
        logger.warning("寫入 click 行為失敗: %s", exc)
        return {"recorded": False}


def record_search(
    db: Optional[Database],
    user_id: Optional[str],
    client_ip: str,
    body: SearchEventCreate,
) -> dict:
    if db is None:
        return {"recorded": False, "reason": "MONGODB_URI 未設定"}

    doc = {
        "event_type": "search",
        "user_id": user_id,
        "session_id": body.session_id,
        "client_ip": client_ip,
        "keyword": body.keyword.strip(),
        "filters": body.filters or {},
        "result_count": body.result_count,
        "created_at": datetime.now(timezone.utc),
    }
    try:
        event_id = behavior_repo.insert_behavior_event(db, doc)
        return {"recorded": True, "event_id": event_id}
    except PyMongoError as exc:
        logger.warning("寫入 search 行為失敗: %s", exc)
        return {"recorded": False}