import logging
import re

import pytest
from fastapi import Request
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError, OperationalError, ProgrammingError, TimeoutError
from starlette.exceptions import HTTPException

import main
from app.api.deps import get_current_user
from app.api.v1 import nodes
from app.core.config import Settings
from app.core.errors import ApiError
from app.schemas.auth import UserContext
from app.schemas.common import PageInfo, PageParams, success_response
from app.schemas.node import ClusterStatus


@pytest.fixture
def request_http(monkeypatch, request_asgi):
    """通过 ASGI 执行真实 FastAPI 路由，不依赖本机端口或 TiDB。"""
    monkeypatch.setattr(main, "settings", Settings.from_env({}))
    app = main.create_app()
    admin = UserContext(
        user_id="10000000-0000-4000-8000-000000000001",
        username="admin",
        role="SYS_ADMIN",
        home_campus_id="NORTH",
        campus_scope=["NORTH", "EAST", "SOUTH"],
        reader_id=None,
    )
    app.dependency_overrides[get_current_user] = lambda: admin

    class ExampleBody(BaseModel):
        number: int

    @app.post("/api/v1/test-contract")
    def example(request: Request, body: ExampleBody):
        return success_response(request, {"number": body.number})

    def request(method, path, **kwargs):
        return request_asgi(app, method, path, **kwargs)

    return request


def test_root_docs_and_openapi(request_http):
    assert request_http("GET", "/").json()["database"] == "TiDB"
    assert request_http("GET", "/docs").status_code == 200
    schema = request_http("GET", "/openapi.json").json()
    assert "get" in schema["paths"]["/api/v1/nodes"]
    assert "503" in schema["paths"]["/api/v1/nodes"]["get"]["responses"]
    assert "post" in schema["paths"]["/api/v1/auth/login"]
    assert [{"BearerAuth": []}] == schema["paths"]["/api/v1/nodes"]["get"]["security"]


@pytest.mark.parametrize("state, status_code", [("UP", 200), ("DEGRADED", 200), ("DOWN", 503)])
def test_nodes_uses_common_contract(request_http, monkeypatch, state, status_code):
    status = ClusterStatus(
        status=state,
        tidb_version="TiDB-test",
        store_count=0,
        region_count=0,
        stores=[],
        checked_at="2026-11-26T00:00:00Z",
    )
    monkeypatch.setattr(nodes, "get_cluster_status", lambda _session, **_: status)

    response = request_http("GET", "/api/v1/nodes", headers={"X-Request-ID": "check-01"})
    assert response.status_code == status_code
    assert response.headers["X-Request-ID"] == "check-01"
    body = response.json()
    assert body["meta"]["request_id"] == "check-01"
    assert body["meta"]["as_of"].startswith("2026-11-26T00:00:00")
    if state == "DOWN":
        assert body["error"]["code"] == "DB_UNAVAILABLE"
    else:
        assert body["data"] == status.model_dump(mode="json")


def test_validation_normalizes_bad_json_and_invalid_fields(request_http):
    malformed = request_http(
        "POST", "/api/v1/test-contract", content="{", headers={"Content-Type": "application/json"}
    )
    assert malformed.status_code == 400
    assert malformed.json()["error"]["code"] == "VALIDATION_ERROR"

    invalid_field = request_http("POST", "/api/v1/test-contract", json={"number": "private-value"})
    assert invalid_field.status_code == 422
    detail = invalid_field.json()["error"]
    assert detail["code"] == "VALIDATION_ERROR"
    assert detail["details"]["fields"][0]["loc"] == ["body", "number"]
    assert "private-value" not in invalid_field.text


def test_generated_request_id_and_success_time(request_http):
    response = request_http(
        "POST",
        "/api/v1/test-contract",
        json={"number": 4},
        headers={"X-Request-ID": "x" * 81},
    )
    assert response.status_code == 200
    assert response.json()["data"] == {"number": 4}
    assert re.fullmatch(r"[0-9a-f]{32}", response.headers["X-Request-ID"])
    assert response.json()["meta"]["request_id"] == response.headers["X-Request-ID"]
    assert response.json()["meta"]["as_of"]
    params = PageParams()
    assert not PageInfo.from_total(params, 20).has_more
    assert PageInfo.from_total(params, 21).has_more


def test_framework_errors_and_auth_challenge(request_http, monkeypatch):
    def require_token(_session, **_):
        raise HTTPException(401, headers={"WWW-Authenticate": "Bearer"})

    monkeypatch.setattr(nodes, "get_cluster_status", require_token)
    unauthorized = request_http("GET", "/api/v1/nodes")
    assert unauthorized.status_code == 401
    assert unauthorized.headers["WWW-Authenticate"] == "Bearer"
    assert unauthorized.json()["error"]["code"] == "UNAUTHENTICATED"
    assert request_http("GET", "/missing").json()["error"]["code"] == "RESOURCE_NOT_FOUND"
    wrong_method = request_http("PATCH", "/api/v1/nodes")
    assert wrong_method.status_code == 405
    assert "GET" in wrong_method.headers["Allow"]


@pytest.mark.parametrize(
    "exception, status, code",
    [
        (ApiError(403, "FORBIDDEN", "校区越权"), 403, "FORBIDDEN"),
        (ApiError(409, "VERSION_CONFLICT", "版本过期"), 409, "VERSION_CONFLICT"),
        (OperationalError(None, None, Exception(2003, "db-secret")), 503, "DB_UNAVAILABLE"),
        (OperationalError(None, None, Exception(1205, "db-secret")), 409, "DB_LOCK_TIMEOUT"),
        (OperationalError(None, None, Exception(1213, "db-secret")), 409, "DB_WRITE_CONFLICT"),
        (IntegrityError(None, None, Exception(1062, "db-secret")), 409, "DB_DUPLICATE_KEY"),
        (TimeoutError("db-secret"), 503, "DB_UNAVAILABLE"),
        (ProgrammingError(None, None, Exception(1054, "db-secret")), 500, "INTERNAL_ERROR"),
        (RuntimeError("db-secret"), 500, "INTERNAL_ERROR"),
    ],
)
def test_errors_and_logs_keep_the_trace_without_secrets(request_http, monkeypatch, caplog, exception, status, code):
    def fail(_session, **_):
        raise exception

    monkeypatch.setattr(nodes, "get_cluster_status", fail)
    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        response = request_http(
            "GET",
            "/api/v1/nodes?password=query-secret",
            headers={"X-Request-ID": "failure-42", "Authorization": "Bearer header-secret"},
        )
    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert response.json()["meta"]["request_id"] == "failure-42"
    assert response.headers["X-Request-ID"] == "failure-42"
    assert any("request_id=failure-42" in record.getMessage() for record in caplog.records)
    for secret in ("db-secret", "query-secret", "header-secret"):
        assert secret not in response.text
        assert secret not in caplog.text


def test_preflight_allows_bearer_idempotency_and_request_id(request_http):
    response = request_http(
        "OPTIONS",
        "/api/v1/nodes",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,idempotency-key,x-request-id",
        },
    )
    assert response.status_code == 200
    assert response.headers["Access-Control-Allow-Origin"] == "http://localhost:5173"
    visible = request_http("GET", "/", headers={"Origin": "http://localhost:5173"})
    assert visible.headers["Access-Control-Expose-Headers"] == "X-Request-ID"
