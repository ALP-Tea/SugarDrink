from datetime import datetime, timedelta, timezone
from typing import Optional
from fastapi import HTTPException, status
import psycopg
from app.repositories import store_repo

def search_stores(
    conn: psycopg.Connection,
    city: Optional[str],
    district: Optional[str],
    category: Optional[str],
    product_name: Optional[str],
) -> dict:
    stores = store_repo.search_stores(conn, city, district, category, product_name)
    return {"count": len(stores), "stores": stores}

def get_regions(conn: psycopg.Connection) -> dict:
    return {"regions": store_repo.get_regions(conn)}

def get_monthly_top5(conn: psycopg.Connection) -> dict:
    taipei_tz = timezone(timedelta(hours=8))
    current_ym = datetime.now(taipei_tz).strftime("%Y-%m")
    top_stores = store_repo.get_top5_by_month(conn, current_ym)
    return {"year_month": current_ym, "top_stores": top_stores}

def get_store_menu_and_track_view(conn: psycopg.Connection, store_id: int) -> dict:
    store = store_repo.get_store_by_id(conn, store_id)
    if not store:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="找不到此店家")

    store_repo.increment_store_view(conn, store_id)
    menu = store_repo.get_store_menu(conn, store_id)
    store.pop("owner_id", None)
    return {"store": store, "menu": menu}