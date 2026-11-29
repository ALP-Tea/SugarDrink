from fastapi import HTTPException, status
import psycopg
from app.repositories import favorite_repo

def toggle_favorite(conn: psycopg.Connection, user_id: str, store_id: int, product_id: int) -> dict:
    if favorite_repo.delete_favorite(conn, user_id, store_id, product_id):
        return {"favorited": False, "message": "已取消收藏"}
    try:
        favorite_repo.insert_favorite(conn, user_id, store_id, product_id)
        return {"favorited": True, "message": "已加入收藏"}
    except psycopg.errors.ForeignKeyViolation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="該分店未販售此飲品")

def get_my_favorites(conn: psycopg.Connection, user_id: str) -> dict:
    items = favorite_repo.list_user_favorites(conn, user_id)
    return {"count": len(items), "favorites": items}