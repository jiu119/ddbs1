from unittest.mock import Mock

import pytest
from sqlalchemy.exc import OperationalError, ProgrammingError

from app.services.node_service import REGION_COUNT_SQL, STORES_SQL, get_cluster_status


def store(store_id, name, region_count=9):
    return {"STORE_ID": store_id, "STORE_STATE": 0, "STORE_STATE_NAME": name, "REGION_COUNT": region_count}


def session_with_metadata(rows, region_count=9):
    session = Mock()
    version_result = Mock()
    version_result.scalar_one.return_value = "8.0.11-TiDB-v8.5.8"
    store_result = Mock()
    store_result.mappings.return_value.all.return_value = rows
    region_result = Mock()
    region_result.scalar_one.return_value = region_count
    session.execute.side_effect = [version_result, store_result, region_result]
    return session


def test_region_count_is_deduplicated_across_stores():
    session = session_with_metadata([store(1, "Up"), store(2, "Up"), store(3, "Up")])
    result = get_cluster_status(session, request_id="test-probe")
    assert result.status == "UP"
    assert (result.store_count, result.region_count) == (3, 9)
    assert sum(current.region_count for current in result.stores) == 27
    assert session.execute.call_args_list[1].args == (STORES_SQL,)
    assert session.execute.call_args_list[2].args == (REGION_COUNT_SQL,)
    assert "COUNT(DISTINCT REGION_ID)" in str(REGION_COUNT_SQL)


@pytest.mark.parametrize(
    "rows, status",
    [
        ([store(1, "Up"), store(2, "Disconnected")], "DEGRADED"),
        ([store(1, "Disconnected")], "DOWN"),
        ([], "DEGRADED"),
    ],
)
def test_health_uses_pd_state_name_and_handles_missing_stores(rows, status):
    session = session_with_metadata(rows)
    assert get_cluster_status(session, request_id="test-probe").status == status


def test_sql_failure_is_down(caplog):
    session = Mock()
    session.execute.side_effect = OperationalError(None, None, Exception(2003, "private-driver-message"))
    result = get_cluster_status(session, request_id="test-probe")
    assert result.status == "DOWN" and not result.tidb_version
    assert "node_probe=sql" in caplog.text
    assert "private-driver-message" not in caplog.text


@pytest.mark.parametrize("probe", ["stores", "regions"])
def test_metadata_permission_failure_is_degraded_and_preserves_available_information(probe, caplog):
    session = session_with_metadata([store(1, "Up")])
    outcomes = list(session.execute.side_effect)
    outcomes[1 if probe == "stores" else 2] = ProgrammingError(
        None, None, Exception(1227, "private-driver-message")
    )
    session.execute.side_effect = outcomes

    result = get_cluster_status(session, request_id="test-probe")
    assert result.status == "DEGRADED" and "TiDB" in result.tidb_version
    assert result.store_count == (0 if probe == "stores" else 1)
    assert result.region_count == 0
    assert f"request_id=test-probe node_probe={probe}" in caplog.text
    assert "private-driver-message" not in caplog.text


def test_sql_disconnect_during_metadata_query_is_down():
    session = session_with_metadata([store(1, "Up")])
    outcomes = list(session.execute.side_effect)
    outcomes[2] = OperationalError(None, None, Exception(2013, "connection lost"))
    session.execute.side_effect = outcomes
    assert get_cluster_status(session, request_id="test-probe").status == "DOWN"
