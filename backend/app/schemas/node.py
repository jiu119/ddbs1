from typing import Literal

from pydantic import AwareDatetime, BaseModel, NonNegativeInt


class StoreStatus(BaseModel):
    store_id: str
    status: Literal["UP", "DOWN"]
    region_count: NonNegativeInt


class ClusterStatus(BaseModel):
    status: Literal["UP", "DEGRADED", "DOWN"]
    tidb_version: str
    store_count: NonNegativeInt
    region_count: NonNegativeInt
    stores: list[StoreStatus]
    checked_at: AwareDatetime
