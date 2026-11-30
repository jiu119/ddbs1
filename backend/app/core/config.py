import os
from collections.abc import Mapping
from dataclasses import dataclass, field


CAMPUSES = ("NORTH", "EAST", "SOUTH")
DEFAULT_DATABASE_URL = "mysql+pymysql://root@127.0.0.1:4000/library?charset=utf8mb4"
DEFAULT_CORS_ORIGINS = "http://localhost:5173,http://127.0.0.1:5173"
APP_NAME = "三校区分布式图书借阅与馆藏查询系统"


@dataclass(frozen=True)
class Settings:
    app_name: str
    database_url: str = field(repr=False)
    db_pool_size: int
    db_max_overflow: int
    db_pool_recycle: int
    db_connect_timeout: int
    jwt_secret: str | None = field(repr=False)
    jwt_expire_minutes: int
    cors_origins: tuple[str, ...]
    loan_days: int
    reservation_hold_hours: int
    idempotency_ttl_hours: int
    stats_max_days: int

    @classmethod
    def from_env(cls, environment: Mapping[str, str] | None = None) -> "Settings":
        env = os.environ if environment is None else environment

        def integer(name: str, default: int, minimum: int = 1) -> int:
            try:
                value = int(env.get(name, str(default)))
            except ValueError:
                raise ValueError(f"{name} 必须是整数") from None
            if value < minimum:
                raise ValueError(f"{name} 必须大于等于 {minimum}")
            return value

        origins = env.get("DDBS_CORS_ORIGINS", DEFAULT_CORS_ORIGINS)
        return cls(
            app_name=APP_NAME,
            database_url=env.get("DDBS_DATABASE_URL", DEFAULT_DATABASE_URL),
            db_pool_size=integer("DDBS_DB_POOL_SIZE", 5),
            db_max_overflow=integer("DDBS_DB_MAX_OVERFLOW", 10, minimum=0),
            db_pool_recycle=integer("DDBS_DB_POOL_RECYCLE", 1800),
            db_connect_timeout=integer("DDBS_DB_CONNECT_TIMEOUT", 3),
            jwt_secret=env.get("DDBS_JWT_SECRET") or None,
            jwt_expire_minutes=integer("DDBS_JWT_EXPIRE_MINUTES", 120),
            cors_origins=tuple(origin.strip().rstrip("/") for origin in origins.split(",") if origin.strip()),
            loan_days=integer("DDBS_LOAN_DAYS", 30),
            reservation_hold_hours=integer("DDBS_RESERVATION_HOLD_HOURS", 48),
            idempotency_ttl_hours=integer("DDBS_IDEMPOTENCY_TTL_HOURS", 24),
            stats_max_days=integer("DDBS_STATS_MAX_DAYS", 366),
        )


settings = Settings.from_env()
