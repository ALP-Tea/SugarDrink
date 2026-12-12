from typing import Optional
from fastapi import APIRouter, Depends, Request, status
from pymongo.database import Database
from app.api.deps import get_client_ip, get_optional_current_user
from app.db.mongodb import get_mongo_db
from app.schemas.behavior import ClickEventCreate, SearchEventCreate
from app.services import behavior_service

router = APIRouter(prefix="/behaviors", tags=["Behaviors"])


@router.post("/click", status_code=status.HTTP_202_ACCEPTED)
def log_click_behavior(
    body: ClickEventCreate,
    request: Request,
    user: Optional[dict] = Depends(get_optional_current_user),
    mongo_db: Optional[Database] = Depends(get_mongo_db),
):
    return behavior_service.record_click(
        db=mongo_db,
        user_id=user["user_id"] if user else None,
        client_ip=get_client_ip(request),
        body=body,
    )


@router.post("/search", status_code=status.HTTP_202_ACCEPTED)
def log_search_behavior(
    body: SearchEventCreate,
    request: Request,
    user: Optional[dict] = Depends(get_optional_current_user),
    mongo_db: Optional[Database] = Depends(get_mongo_db),
):
    return behavior_service.record_search(
        db=mongo_db,
        user_id=user["user_id"] if user else None,
        client_ip=get_client_ip(request),
        body=body,
    )