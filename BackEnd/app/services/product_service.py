from typing import Optional
from fastapi import HTTPException, status
import psycopg
from app.core.config import settings
from app.repositories import product_repo, store_repo
from app.schemas.product import RatingRequest, StoreProductCreate, StoreProductUpdate


def _assert_store_owner(conn: psycopg.Connection, store_id: int, owner_id: str) -> str:
    store = store_repo.get_store_by_id(conn, store_id)
    if not store:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="找不到該店家")
    if store["owner_id"] != owner_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="無權限操作非您名下的店家")
    return store["brand_name"]


def add_product_to_store(
    conn: psycopg.Connection, store_id: int, owner_id: str, body: StoreProductCreate
) -> dict:
    brand_name = _assert_store_owner(conn, store_id, owner_id)
    product_id = product_repo.upsert_brand_product(conn, brand_name, body.product_name, body.sell_price)
    if body.categories:
        product_repo.attach_categories(conn, product_id, body.categories)
    item = product_repo.upsert_store_product(conn, store_id, product_id, body.sell_price, body.is_available)
    return {"message": "商品已上架至分店菜單", "item": item}


def update_store_product(
    conn: psycopg.Connection, store_id: int, product_id: int, owner_id: str, body: StoreProductUpdate
) -> dict:
    updates = body.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="未提供更新欄位")
    _assert_store_owner(conn, store_id, owner_id)
    item = product_repo.update_store_product(conn, store_id, product_id, updates)
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="此分店未販售該商品")
    return {"message": "商品更新成功", "item": item}


def rate_product(
    conn: psycopg.Connection, user_id: str, store_id: int, product_id: int, body: RatingRequest
) -> dict:
    try:
        rating = product_repo.upsert_rating(
            conn, user_id, store_id, product_id, body.score, body.comment
        )
        return {"message": "評分與評論已儲存", "rating": rating}
    except psycopg.errors.ForeignKeyViolation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="該分店未販售此飲品")


def delete_my_rating(
    conn: psycopg.Connection, user_id: str, store_id: int, product_id: int
) -> dict:
    deleted = product_repo.soft_delete_rating(conn, user_id, store_id, product_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="找不到可刪除的評分或評論",
        )
    return {"message": "評分與評論已刪除", "rating": deleted}


def get_product_ratings(
    conn: psycopg.Connection, store_id: int, product_id: int
) -> dict:
    ratings = product_repo.list_product_ratings(conn, store_id, product_id)
    return {"count": len(ratings), "ratings": ratings}


def get_my_ratings(
    conn: psycopg.Connection,
    user_id: str,
    *,
    only_with_comment: bool = False,
    store_id: Optional[int] = None,
    product_id: Optional[int] = None,
    limit: int = 50,
    offset: int = 0,
) -> dict:
    ratings = product_repo.list_user_ratings(
        conn,
        user_id=user_id,
        only_with_comment=only_with_comment,
        store_id=store_id,
        product_id=product_id,
        limit=limit,
        offset=offset,
    )
    return {"count": len(ratings), "ratings": ratings}


def get_monthly_top5_drinks(conn: psycopg.Connection) -> dict:
    drinks = product_repo.get_monthly_top5_drinks(
        conn,
        min_ratings=settings.TOP_DRINKS_MIN_RATINGS,
        tanh_k=settings.RATING_TANH_K,
    )
    return {
        "min_ratings_threshold": settings.TOP_DRINKS_MIN_RATINGS,
        "top_drinks": drinks,
    }