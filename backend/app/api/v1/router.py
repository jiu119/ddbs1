from fastapi import APIRouter

from app.api.v1 import admin, auth, books, campuses, hot_ranks, inventory, loans, nodes, readers, reservations, stats, transfers

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(nodes.router)
api_router.include_router(readers.router)
api_router.include_router(books.router)
api_router.include_router(inventory.router)
api_router.include_router(campuses.router)
api_router.include_router(loans.router)
api_router.include_router(reservations.router)
api_router.include_router(transfers.router)
api_router.include_router(stats.router)
api_router.include_router(hot_ranks.router)
api_router.include_router(admin.router)
