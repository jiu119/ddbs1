from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.errors import is_database_unavailable, logger
from app.core.time import utc_now
from app.schemas.node import ClusterStatus, StoreStatus


STORES_SQL = text(
    """
    SELECT STORE_ID, STORE_STATE, STORE_STATE_NAME, REGION_COUNT
    FROM information_schema.tikv_store_status
    WHERE STORE_STATE_NAME IS NULL OR STORE_STATE_NAME <> 'Tombstone'
    ORDER BY STORE_ID
    """
)
REGION_COUNT_SQL = text("SELECT COUNT(DISTINCT REGION_ID) FROM information_schema.tikv_region_status")


def get_cluster_status(session: Session, *, request_id: str) -> ClusterStatus:
    checked_at = utc_now()
    try:
        version = str(session.execute(text("SELECT VERSION()")).scalar_one())
    except SQLAlchemyError as error:
        logger.warning("request_id=%s node_probe=sql error=%s", request_id, type(error).__name__)
        return ClusterStatus(
            status="DOWN", tidb_version="", store_count=0, region_count=0, stores=[], checked_at=checked_at
        )

    stores: list[StoreStatus] = []
    region_count = 0
    metadata_query = "stores"
    try:
        rows = session.execute(STORES_SQL).mappings().all()
        stores = [
            StoreStatus(
                store_id=str(row["STORE_ID"]),
                status="UP" if row["STORE_STATE"] == 0 and row["STORE_STATE_NAME"] == "Up" else "DOWN",
                region_count=row["REGION_COUNT"] or 0,
            )
            for row in rows
        ]
        metadata_query = "regions"
        region_count = session.execute(REGION_COUNT_SQL).scalar_one()
    except SQLAlchemyError as error:
        logger.warning(
            "request_id=%s node_probe=%s error=%s", request_id, metadata_query, type(error).__name__
        )
        status = "DOWN" if is_database_unavailable(error) else "DEGRADED"
    else:
        up_count = sum(store.status == "UP" for store in stores)
        if not stores:
            status = "DEGRADED"
            logger.warning("request_id=%s node_probe=stores result=empty", request_id)
        elif up_count == 0:
            status = "DOWN"
        elif up_count < len(stores):
            status = "DEGRADED"
        else:
            status = "UP"

    return ClusterStatus(
        status=status,
        tidb_version=version,
        store_count=len(stores),
        region_count=region_count,
        stores=stores,
        checked_at=checked_at,
    )
