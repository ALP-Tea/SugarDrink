from fastapi import APIRouter, Depends
import psycopg
from app.api.deps import get_current_user, get_db
from app.services import favorite_service

router = APIRouter(prefix="/favorites", tags=["Favorites"])

@router.get("")
def get_my_favorites(
    user: dict = Depends(get_current_user),
    conn: psycopg.Connection = Depends(get_db),
):
    return favorite_service.get_my_favorites(conn, user["user_id"])

@router.post("/{store_id}/{product_id}")
def toggle_favorite(
    store_id: int,
    product_id: int,
    user: dict = Depends(get_current_user),
    conn: psycopg.Connection = Depends(get_db),
):
    return favorite_service.toggle_favorite(conn, user["user_id"], store_id, product_id)