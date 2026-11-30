import hashlib
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from fastapi.encoders import jsonable_encoder
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import ApiError, is_duplicate_key
from app.core.time import utc_db_now
from app.db.session import write_transaction
from app.models.idempotency import IdempotencyRecord


@dataclass(frozen=True)
class WriteResult:
    data: Any
    status_code: int
    replayed: bool


def _request_hash(actor_id: str, target: Mapping[str, Any], payload: Any) -> str:
    request = {"actor_id": actor_id, "target": dict(target), "payload": payload}
    encoded = json.dumps(
        jsonable_encoder(request),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _get_record(session: Session, operation: str, key: str) -> IdempotencyRecord | None:
    return session.get(
        IdempotencyRecord,
        (operation, key),
        with_for_update=True,
        populate_existing=True,
    )


def _replay(record: IdempotencyRecord, request_hash: str) -> WriteResult:
    if record.request_hash != request_hash:
        raise ApiError(409, "IDEMPOTENCY_KEY_REUSED", "幂等键已用于其他请求")
    if record.status == "PROCESSING":
        raise ApiError(409, "IDEMPOTENCY_IN_PROGRESS", "同一请求正在处理，请稍后重试")

    response = record.response_json
    if record.status != "SUCCEEDED" or not response:
        raise ApiError(500, "INTERNAL_ERROR", "幂等记录缺少可重放的结果")
    if not isinstance(response.get("status_code"), int) or "data" not in response:
        raise ApiError(500, "INTERNAL_ERROR", "幂等记录的响应格式无效")
    return WriteResult(data=response["data"], status_code=response["status_code"], replayed=True)


def execute_idempotent(
    session: Session,
    *,
    operation: str,
    key: str | None,
    actor_id: str,
    target: Mapping[str, Any],
    payload: Any,
    status_code: int,
    action: Callable[[Session], Any],
) -> WriteResult:
    """调用方先鉴权。action 只做本事务中的数据库操作，由本函数提交。"""
    if key is None or not 8 <= len(key) <= 80 or key != key.strip() or not key.isprintable():
        raise ApiError(422, "VALIDATION_ERROR", "Idempotency-Key 必须为 8 至 80 个可打印字符")

    request_hash = _request_hash(actor_id, target, payload)
    attempted_insert = False
    try:
        with write_transaction(session):
            record = _get_record(session, operation, key)
            now = utc_db_now()
            if record is not None and record.expires_at > now:
                return _replay(record, request_hash)

            if record is None:
                attempted_insert = True
                record = IdempotencyRecord(operation=operation, idempotency_key=key)
                session.add(record)

            record.request_hash = request_hash
            record.status = "PROCESSING"
            record.response_json = None
            record.created_at = now
            record.expires_at = now + timedelta(hours=settings.idempotency_ttl_hours)
            # 尽早占用唯一键。迟到的唯一键检查也由外层事务回滚处理。
            session.flush()

            data = jsonable_encoder(action(session))
            record.status = "SUCCEEDED"
            record.response_json = {"data": data, "status_code": status_code}
            record.expires_at = utc_db_now() + timedelta(hours=settings.idempotency_ttl_hours)
            return WriteResult(data=data, status_code=status_code, replayed=False)
    except IntegrityError as error:
        if not attempted_insert or not is_duplicate_key(error):
            raise

        # 写事务已回滚，新的事务才能读取竞争中先提交的结果。
        with write_transaction(session):
            winner = _get_record(session, operation, key)
            if winner is None or winner.expires_at <= utc_db_now():
                raise
            return _replay(winner, request_hash)
