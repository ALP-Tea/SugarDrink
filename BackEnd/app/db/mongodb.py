from typing import Optional
from pymongo import ASCENDING, MongoClient
from pymongo.database import Database
from app.core.config import settings
import certifi

_mongo_client: Optional[MongoClient] = None
_indexes_initialized: bool = False


def get_mongo_db() -> Optional[Database]:
    global _mongo_client, _indexes_initialized

    if not settings.MONGODB_URI:
        return None

    if _mongo_client is None:
        _mongo_client = MongoClient(
            settings.MONGODB_URI,
            tlsCAFile=certifi.where(),
            maxPoolSize=10,
            minPoolSize=0,
            serverSelectionTimeoutMS=3000,
            connectTimeoutMS=3000,
        )

    db = _mongo_client[settings.MONGODB_DB_NAME]

    if not _indexes_initialized:
        ttl_seconds = settings.BEHAVIOR_LOG_TTL_DAYS * 86400
        db["user_behaviors"].create_index(
            [("created_at", ASCENDING)],
            expireAfterSeconds=ttl_seconds,
        )
        db["user_behaviors"].create_index(
            [("event_type", ASCENDING), ("created_at", ASCENDING)]
        )
        _indexes_initialized = True

    return db