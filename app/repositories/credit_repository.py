from collections.abc import Callable
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CreditBalance


class CreditRepository:
    def __init__(self, session_factory: Callable[[], AsyncSession]) -> None:
        self._session_factory = session_factory

    async def get_balance(self, customer_id: str) -> int | None:
        async with self._session_factory() as session:
            result = await session.execute(
                select(CreditBalance).where(CreditBalance.customer_id == customer_id)
            )
            row = result.scalar_one_or_none()
        return row.balance if row is not None else None

    async def set_credits(
        self, customer_id: str, subscription_id: str, amount: int
    ) -> int:
        """Insert or overwrite the credit balance for a customer."""
        now = datetime.now(timezone.utc)
        stmt = (
            insert(CreditBalance)
            .values(
                customer_id=customer_id,
                balance=amount,
                subscription_id=subscription_id,
                updated_at=now,
            )
            .on_conflict_do_update(
                index_elements=["customer_id"],
                set_={
                    "balance": amount,
                    "subscription_id": subscription_id,
                    "updated_at": now,
                },
            )
            .returning(CreditBalance.balance)
        )
        async with self._session_factory() as session:
            result = await session.execute(stmt)
            await session.commit()
            return result.scalar_one()

    async def consume(self, customer_id: str) -> int | None:
        """Atomically deduct 1 credit. Returns new balance, or None if insufficient."""
        async with self._session_factory() as session:
            async with session.begin():
                result = await session.execute(
                    select(CreditBalance)
                    .where(CreditBalance.customer_id == customer_id)
                    .with_for_update()
                )
                row = result.scalar_one_or_none()
                if row is None or row.balance <= 0:
                    return None
                row.balance -= 1
                row.updated_at = datetime.now(timezone.utc)
            return row.balance
