from datetime import datetime, timedelta, timezone
from fastapi import HTTPException, status
import psycopg
from app.core.config import settings
from app.core.security import create_access_token, hash_password, verify_password
from app.repositories import security_repo, user_repo
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse

def register_user(conn: psycopg.Connection, body: RegisterRequest) -> dict:
    hashed = hash_password(body.password)
    try:
        return user_repo.create_user(conn, body.user_id.strip(), hashed, body.bind_email, body.role)
    except psycopg.errors.UniqueViolation:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="使用者名稱或 Email 已被註冊")

def login_user(conn: psycopg.Connection, body: LoginRequest, client_ip: str) -> TokenResponse:
    now = datetime.now(timezone.utc)

    # 1. IP 層級 Fail2ban 檢查
    ip_rec = security_repo.get_ip_record(conn, client_ip)
    if ip_rec and ip_rec["banned_until"] and ip_rec["banned_until"] > now:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="登入失敗次數過多，此 IP 已暫時封鎖",
        )

    def _record_ip_fail():
        attempts = (ip_rec["failed_attempts"] + 1) if ip_rec else 1
        ban_until = (
            now + timedelta(minutes=settings.BAN_DURATION_MINUTES)
            if attempts >= settings.MAX_FAILED_ATTEMPTS
            else None
        )
        security_repo.upsert_ip_failure(conn, client_ip, attempts, ban_until, now)
        conn.commit()  # 確保即使拋出 401，失敗紀錄仍會寫入資料庫

    # 2. 查詢使用者與帳號鎖定檢查
    user = user_repo.get_user_by_id(conn, body.user_id)
    if not user:
        _record_ip_fail()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="帳號或密碼錯誤")

    if user["locked_until"] and user["locked_until"] > now:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="此帳號失敗次數過多，已暫時鎖定",
        )

    # 3. bcrypt 密碼驗證
    if not verify_password(body.password, user["password_hashed"]):
        new_attempts = user["failed_login_attempts"] + 1
        locked_until = (
            now + timedelta(minutes=settings.BAN_DURATION_MINUTES)
            if new_attempts >= settings.MAX_FAILED_ATTEMPTS
            else None
        )
        user_repo.update_login_failure(conn, user["user_id"], new_attempts, locked_until)
        _record_ip_fail()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="帳號或密碼錯誤")

    # 4. 登入成功：重置失敗紀錄並簽發 JWT
    security_repo.clear_ip_failure(conn, client_ip)
    user_repo.reset_login_failure(conn, user["user_id"])
    token = create_access_token(user_id=user["user_id"], role=user["role"])
    return TokenResponse(access_token=token, user_id=user["user_id"], role=user["role"])