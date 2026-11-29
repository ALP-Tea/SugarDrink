from fastapi import APIRouter, Depends, status
import psycopg
from app.api.deps import get_client_ip, get_db
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["Auth"])

@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(body: RegisterRequest, conn: psycopg.Connection = Depends(get_db)):
    user = auth_service.register_user(conn, body)
    return {"message": "註冊成功", "user": user}

@router.post("/login", response_model=TokenResponse)
def login(
    body: LoginRequest,
    client_ip: str = Depends(get_client_ip),
    conn: psycopg.Connection = Depends(get_db),
):
    return auth_service.login_user(conn, body, client_ip)