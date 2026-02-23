from dataclasses import dataclass


@dataclass(frozen=True)
class StoredSubscription:
    subscription_id: str
    customer_id: str
    status: str
    price_id: str
    current_period_end: int | None = None


class SubscriptionStore:
    def __init__(self) -> None:
        self._subscriptions: dict[str, StoredSubscription] = {}
        self._customer_index: dict[str, list[str]] = {}

    def upsert(self, subscription: StoredSubscription) -> StoredSubscription:
        self._subscriptions[subscription.subscription_id] = subscription

        customer_subs = self._customer_index.setdefault(
            subscription.customer_id, []
        )
        if subscription.subscription_id not in customer_subs:
            customer_subs.append(subscription.subscription_id)

        return subscription

    def get(self, subscription_id: str) -> StoredSubscription | None:
        return self._subscriptions.get(subscription_id)

    def get_by_customer(self, customer_id: str) -> list[StoredSubscription]:
        sub_ids = self._customer_index.get(customer_id, [])
        return [
            self._subscriptions[sid]
            for sid in sub_ids
            if sid in self._subscriptions
        ]

    def delete(self, subscription_id: str) -> bool:
        sub = self._subscriptions.pop(subscription_id, None)
        if sub is None:
            return False

        customer_subs = self._customer_index.get(sub.customer_id, [])
        if subscription_id in customer_subs:
            customer_subs.remove(subscription_id)
        return True

    def all(self) -> list[StoredSubscription]:
        return list(self._subscriptions.values())
