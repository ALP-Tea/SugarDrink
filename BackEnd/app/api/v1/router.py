from fastapi import APIRouter
from app.api.v1 import auth, behaviors, favorites, products, stores

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(stores.router)
api_router.include_router(products.router)
api_router.include_router(products.public_router)
api_router.include_router(favorites.router)
api_router.include_router(behaviors.router)