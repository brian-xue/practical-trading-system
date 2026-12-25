"""Broker adapter interface shared by the mock and the Alpaca paper adapter."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Protocol

TERMINAL = ("filled", "canceled", "expired", "rejected")


class BrokerError(RuntimeError):
    """The broker answered with an error (the order or request was refused)."""


class BrokerTimeout(RuntimeError):
    """No answer arrived; the request may or may not have reached the broker."""


class TradingDisabled(RuntimeError):
    """Refused by an isolation guard, the halt switch or a reconciliation block."""


@dataclass
class OrderRequest:
    client_order_id: str
    symbol: str
    side: str  # buy or sell
    qty: int
    time_in_force: str = "opg"  # opening auction
    order_type: str = "market"


@dataclass
class OrderStatus:
    client_order_id: str
    broker_order_id: str
    symbol: str
    side: str
    qty: int
    status: str  # new, accepted, partially_filled, filled, canceled, expired, rejected
    filled_qty: int = 0
    filled_avg_price: float | None = None
    reject_reason: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


class BrokerAdapter(Protocol):
    name: str

    def submit_order(self, req: OrderRequest) -> OrderStatus: ...

    def get_order_by_client_id(self, client_order_id: str) -> OrderStatus | None: ...

    def get_positions(self) -> dict[str, int]: ...

    def get_cash(self) -> float: ...

    def cancel_all_orders(self) -> int: ...
