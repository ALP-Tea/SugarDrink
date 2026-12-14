from typing import Optional
from fastapi import APIRouter, Depends, Query
import psycopg
from app.api.deps import get_db
from app.services import store_service

router = APIRouter(prefix="/stores", tags=["Stores"])

@router.get("/search")
def search_stores(
    city: Optional[str] = Query(None, description="城市，如：台北市"),
    district: Optional[str] = Query(None, description="地區，如：中正區"),
    category: Optional[str] = Query(None, description="飲料種類，如：奶茶"),
    product_name: Optional[str] = Query(None, description="商品名稱關鍵字，如：珍珠"),
    conn: psycopg.Connection = Depends(get_db),
):
    return store_service.search_stores(conn, city, district, category, product_name)

@router.get("/regions")
def get_regions(conn: psycopg.Connection = Depends(get_db)):
    """所有城市與其行政區（篩選下拉選單用，不受搜尋結果 50 筆上限影響）"""
    return store_service.get_regions(conn)

@router.get("/top5")
def get_monthly_top5(conn: psycopg.Connection = Depends(get_db)):
    return store_service.get_monthly_top5(conn)

@router.get("/{store_id}/menu")
def get_store_menu(store_id: int, conn: psycopg.Connection = Depends(get_db)):
    return store_service.get_store_menu_and_track_view(conn, store_id)