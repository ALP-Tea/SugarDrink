from typing import Optional
from pymongo.database import Database


def insert_behavior_event(db: Database, event_doc: dict) -> Optional[str]:
    result = db["user_behaviors"].insert_one(event_doc)
    return str(result.inserted_id)