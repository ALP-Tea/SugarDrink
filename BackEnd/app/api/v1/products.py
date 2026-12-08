from fastapi import APIRouter, Depends, status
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

@router.get("/{product_id}/ratings")
def get_product_ratings(
    store_id: int,
    product_id: int,
    conn: psycopg.Connection = Depends(get_db),
):
    return product_service.get_product_ratings(conn, store_id, product_id)

@public_router.get("/top5")
def get_monthly_top5_drinks(conn: psycopg.Connection = Depends(get_db)):
    return product_service.get_monthly_top5_drinks(conn)