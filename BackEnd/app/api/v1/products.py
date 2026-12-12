from typing import Optional
from fastapi import APIRouter, Depends, Query, status
import psycopg
from app.api.deps import get_current_user, get_db, require_store_owner
from app.schemas.product import RatingRequest, StoreProductCreate, StoreProductUpdate
from app.services import product_service

router = APIRouter(prefix="/stores/{store_id}/products", tags=["Products & Ratings"])
public_router = APIRouter(prefix="/products", tags=["Products & Ratings"])


@router.post("", status_code=status.HTTP_201_CREATED)
def add_store_product(
    store_id: int,
    body: StoreProductCreate,
    owner: dict = Depends(require_store_owner),
    conn: psycopg.Connection = Depends(get_db),
):
    return product_service.add_product_to_store(conn, store_id, owner["user_id"], body)


@router.patch("/{product_id}")
def update_store_product(
    store_id: int,
    product_id: int,
    body: StoreProductUpdate,
    owner: dict = Depends(require_store_owner),
    conn: psycopg.Connection = Depends(get_db),
):
    return product_service.update_store_product(conn, store_id, product_id, owner["user_id"], body)


@router.post("/{product_id}/rating")
def rate_product(
    store_id: int,
    product_id: int,
    body: RatingRequest,
    user: dict = Depends(get_current_user),
    conn: psycopg.Connection = Depends(get_db),
):
    return product_service.rate_product(conn, user["user_id"], store_id, product_id, body)


@router.put("/{product_id}/rating")
def edit_product_rating(
    store_id: int,
    product_id: int,
    body: RatingRequest,
    user: dict = Depends(get_current_user),
    conn: psycopg.Connection = Depends(get_db),
):
    return product_service.rate_product(conn, user["user_id"], store_id, product_id, body)


@router.delete("/{product_id}/rating")
def delete_product_rating(
    store_id: int,
    product_id: int,
    user: dict = Depends(get_current_user),
    conn: psycopg.Connection = Depends(get_db),
):
    return product_service.delete_my_rating(conn, user["user_id"], store_id, product_id)


@router.get("/{product_id}/ratings")
def get_product_ratings(
    store_id: int,
    product_id: int,
    conn: psycopg.Connection = Depends(get_db),
):
    return product_service.get_product_ratings(conn, store_id, product_id)


@public_router.get("/me/ratings")
def get_my_ratings(
    only_with_comment: bool = False,
    store_id: Optional[int] = None,
    product_id: Optional[int] = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: dict = Depends(get_current_user),
    conn: psycopg.Connection = Depends(get_db),
):
    return product_service.get_my_ratings(
        conn,
        user_id=user["user_id"],
        only_with_comment=only_with_comment,
        store_id=store_id,
        product_id=product_id,
        limit=limit,
        offset=offset,
    )


@public_router.get("/top5")
def get_monthly_top5_drinks(conn: psycopg.Connection = Depends(get_db)):
    return product_service.get_monthly_top5_drinks(conn)