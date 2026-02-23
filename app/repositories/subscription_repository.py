from collections.abc import Callable
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Subscription
from app.services.subscription_store import StoredSubscription


class SubscriptionRepository:
    def __init__(self, session_factory: Callable[[], AsyncSession]) -> None:
        self._session_factory = session_factory

    async def upsert(self, subscription: StoredSubscription) -> StoredSubscription:
        now = datetime.now(timezone.utc)
        stmt = (
            insert(Subscription)
            .values(
                subscription_id=subscription.subscription_id,
                customer_id=subscription.customer_id,
                status=subscription.status,
                price_id=subscription.price_id,
                current_period_end=subscription.current_period_end,
                created_at=now,
                updated_at=now,
            )
            .on_conflict_do_update(
                index_elements=["subscription_id"],
                set_={
                    "customer_id": subscription.customer_id,
                    "status": subscription.status,
                    "price_id": subscription.price_id,
                    "current_period_end": subscription.current_period_end,
                    "updated_at": now,
                },
            )
        )
        async with self._session_factory() as session:
            await session.execute(stmt)
            await session.commit()
        return subscription

    async def get(self, subscription_id: str) -> StoredSubscription | None:
        stmt = select(Subscription).where(
            Subscription.subscription_id == subscription_id
        )
        async with self._session_factory() as session:
            result = await session.execute(stmt)
            row = result.scalar_one_or_none()
        if row is None:
            return None
        return _to_stored(row)

    async def get_by_customer(self, customer_id: str) -> list[StoredSubscription]:
        stmt = select(Subscription).where(Subscription.customer_id == customer_id)
        async with self._session_factory() as session:
            result = await session.execute(stmt)
            rows = result.scalars().all()
        return [_to_stored(r) for r in rows]

    async def delete(self, subscription_id: str) -> bool:
        existing = await self.get(subscription_id)
        if existing is None:
            return False
        await self.upsert(
            StoredSubscription(
                subscription_id=existing.subscription_id,
                customer_id=existing.customer_id,
                status="canceled",
                price_id=existing.price_id,
                current_period_end=existing.current_period_end,
            )
        )
        return True

    async def all(self) -> list[StoredSubscription]:
        stmt = select(Subscription)
        async with self._session_factory() as session:
            result = await session.execute(stmt)
            rows = result.scalars().all()
        return [_to_stored(r) for r in rows]


def _to_stored(row: Subscription) -> StoredSubscription:
    return StoredSubscription(
        subscription_id=row.subscription_id,
        customer_id=row.customer_id,
        status=row.status,
        price_id=row.price_id,
        current_period_end=row.current_period_end,
    )
