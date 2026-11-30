from datetime import timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core.config import Settings
from app.core.errors import ApiError
from app.core.time import utc_db_now
from app.db import session as db
from app.models.idempotency import IdempotencyRecord
from app.services import idempotency_service as idem


def execute(session, action, **overrides):
    values = {
        "operation": "TEST_WRITE",
        "key": "test-key-01",
        "actor_id": "reader-1",
        "target": {"copy_id": "copy-1"},
        "payload": {"a": 1, "b": 2},
        "status_code": 201,
        "action": action,
    }
    return idem.execute_idempotent(session, **(values | overrides))


def effect(session, value="created"):
    session.execute(text("INSERT INTO test_effect (value) VALUES (:value)"), {"value": value})
    return {"value": value}


def count_effects(session):
    return session.scalar(text("SELECT COUNT(*) FROM test_effect"))


def test_settings_defaults_overrides_and_hidden_credentials():
    defaults = Settings.from_env({})
    assert (defaults.loan_days, defaults.reservation_hold_hours) == (30, 48)
    assert (defaults.jwt_expire_minutes, defaults.idempotency_ttl_hours, defaults.stats_max_days) == (120, 24, 366)
    changed = Settings.from_env(
        {
            "DDBS_CORS_ORIGINS": " https://frontend.example/ , http://localhost:9000 ",
            "DDBS_DB_MAX_OVERFLOW": "0",
            "DDBS_JWT_SECRET": "secret-test-value",
            "DDBS_DATABASE_URL": "mysql+pymysql://example:db-test-value@localhost/library",
        }
    )
    assert changed.cors_origins == ("https://frontend.example", "http://localhost:9000")
    assert changed.db_max_overflow == 0
    assert "secret-test-value" not in repr(changed)
    assert "db-test-value" not in repr(changed)
    with pytest.raises(ValueError, match="DDBS_DB_CONNECT_TIMEOUT"):
        Settings.from_env({"DDBS_DB_CONNECT_TIMEOUT": "0"})


def test_transaction_reuses_autobegun_session_and_rolls_back(sqlite_sessions):
    with sqlite_sessions() as session:
        session.execute(text("SELECT 1"))
        assert session.in_transaction()
        with db.write_transaction(session):
            effect(session, "committed")
        with pytest.raises(RuntimeError):
            with db.write_transaction(session):
                effect(session, "rolled-back")
                raise RuntimeError("test rollback")
        assert not session.in_transaction()
        assert count_effects(session) == 1


def test_closing_request_does_not_commit_implicit_writes(sqlite_sessions, monkeypatch):
    monkeypatch.setattr(db, "SessionLocal", sqlite_sessions)
    stream = db.get_db()
    effect(next(stream), "uncommitted")
    stream.close()
    with sqlite_sessions() as session:
        assert count_effects(session) == 0
    with db.session_scope() as session:
        effect(session, "committed")
    with sqlite_sessions() as session:
        assert count_effects(session) == 1


def test_replay_preserves_business_result_and_original_status(sqlite_sessions):
    with sqlite_sessions() as session:
        result = execute(session, effect)
        replay = execute(
            session, lambda _: pytest.fail("重复执行"), payload={"b": 2, "a": 1}, status_code=200
        )
        assert result.data == replay.data == {"value": "created"}
        assert result.status_code == replay.status_code == 201
        assert not result.replayed and replay.replayed
        assert count_effects(session) == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"actor_id": "reader-2"},
        {"target": {"copy_id": "copy-2"}},
        {"payload": {"a": 3, "b": 2}},
    ],
)
def test_key_reuse_conflicts_on_actor_target_or_payload(sqlite_sessions, changes):
    with sqlite_sessions() as session:
        execute(session, effect)
        with pytest.raises(ApiError) as failure:
            execute(session, lambda _: pytest.fail("重复执行"), **changes)
        assert failure.value.status_code == 409
        assert failure.value.code == "IDEMPOTENCY_KEY_REUSED"
        assert count_effects(session) == 1


@pytest.mark.parametrize("key", [None, "short", " " * 8, "bad\nvalue", "x" * 81])
def test_invalid_key_is_rejected_before_starting_transaction(sqlite_sessions, key):
    with sqlite_sessions() as session:
        with pytest.raises(ApiError) as failure:
            execute(session, lambda _: pytest.fail("执行了无效请求"), key=key)
        assert failure.value.status_code == 422
        assert not session.in_transaction()


def test_expired_record_can_be_replaced(sqlite_sessions):
    with sqlite_sessions() as session:
        execute(session, effect)
        record = session.get(IdempotencyRecord, ("TEST_WRITE", "test-key-01"))
        assert record is not None
        record.expires_at = utc_db_now() - timedelta(seconds=1)
        session.commit()

        fresh = execute(session, lambda s: effect(s, "replacement"), actor_id="reader-2")
        assert not fresh.replayed
        assert fresh.data == {"value": "replacement"}
        assert execute(session, effect, actor_id="reader-2").replayed
        assert count_effects(session) == 2


def test_callback_failure_rolls_back_both_writes_and_can_be_retried(sqlite_sessions):
    def fail(session):
        effect(session, "first-attempt")
        raise RuntimeError("after writing business data")

    with sqlite_sessions() as session:
        with pytest.raises(RuntimeError):
            execute(session, fail)
        assert session.get(IdempotencyRecord, ("TEST_WRITE", "test-key-01")) is None
        assert count_effects(session) == 0
        assert not execute(session, effect).replayed


def test_unique_collision_recovers_winner_in_new_transaction(sqlite_sessions, monkeypatch):
    with sqlite_sessions() as winner:
        execute(winner, effect)

    get_record = idem._get_record
    read_count = 0

    def read(session, operation, key):
        nonlocal read_count
        read_count += 1
        if read_count == 1:
            return None
        assert not session.in_transaction()
        return get_record(session, operation, key)

    monkeypatch.setattr(idem, "_get_record", read)
    with sqlite_sessions() as loser:
        result = execute(loser, lambda _: pytest.fail("已存在的操作不能再次执行"))
        assert result.replayed and result.data == {"value": "created"}
        assert read_count == 2


def test_business_unique_conflict_is_not_treated_as_idempotency_replay(sqlite_sessions):
    with sqlite_sessions() as session:
        execute(session, effect)
        with pytest.raises(IntegrityError):
            execute(session, effect, key="test-key-02")
        assert session.get(IdempotencyRecord, ("TEST_WRITE", "test-key-02")) is None
        assert count_effects(session) == 1
