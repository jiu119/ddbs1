import argparse

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.time import utc_db_now
from app.db.session import SessionLocal, dispose_engine, write_transaction
from app.models.reservation import Reservation
from app.services.reservation_expiry import expire_reservation_if_due, expired_ready


def expire_due_reservations(sessions: sessionmaker[Session], batch_size: int = 100) -> int:
    if batch_size < 1:
        raise ValueError("batch_size 必须大于 0")
    cutoff = utc_db_now()
    expired = 0
    while True:
        with sessions() as session:
            ids = session.scalars(
                select(Reservation.reservation_id)
                .where(expired_ready(cutoff))
                .order_by(Reservation.expires_at, Reservation.reservation_id)
                .limit(batch_size)
            ).all()
        if not ids:
            return expired

        for reservation_id in ids:
            with sessions() as session, write_transaction(session):
                expired += expire_reservation_if_due(session, reservation_id, cutoff)


def main() -> None:
    parser = argparse.ArgumentParser(description="回收已到期的就绪预约并释放馆藏副本")
    parser.add_argument("--batch-size", type=int, default=100, help="每批读取的预约数量，默认 100")
    args = parser.parse_args()
    if args.batch_size < 1:
        parser.error("--batch-size 必须大于 0")
    try:
        expired = expire_due_reservations(SessionLocal, args.batch_size)
        print(f"expired_reservations={expired}")
    finally:
        dispose_engine()


if __name__ == "__main__":
    main()
