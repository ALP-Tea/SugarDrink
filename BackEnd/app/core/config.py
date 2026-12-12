import os


class Settings:
    DATABASE_URL: str = os.environ["DATABASE_URL"]
    JWT_SECRET_KEY: str = os.environ["JWT_SECRET_KEY"]
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 60 * 24  # 24 小時

    CORS_ORIGINS: list[str] = [
        origin.strip()
        for origin in os.getenv(
            "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
        ).split(",")
        if origin.strip()
    ]

    # Serverless Fail2ban 參數
    MAX_FAILED_ATTEMPTS: int = 5
    BAN_DURATION_MINUTES: int = 15

    # 本月熱門飲品 Top 5 參數（阻尼 tanh + 門檻）
    TOP_DRINKS_MIN_RATINGS: int = int(os.getenv("TOP_DRINKS_MIN_RATINGS", "5"))
    RATING_TANH_K: float = 0.35

    # MongoDB Atlas（記錄 click / search 行為）
    MONGODB_URI: str = os.getenv("MONGODB_URI", "")
    MONGODB_DB_NAME: str = os.getenv("MONGODB_DB_NAME", "drink_app_logs")
    BEHAVIOR_LOG_TTL_DAYS: int = int(os.getenv("BEHAVIOR_LOG_TTL_DAYS", "30"))


settings = Settings()