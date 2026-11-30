from datetime import datetime, timezone


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def utc_db_now() -> datetime:
    """TiDB 的 DATETIME 不携带时区，应用统一存储 UTC。"""
    return utc_now().replace(tzinfo=None)
