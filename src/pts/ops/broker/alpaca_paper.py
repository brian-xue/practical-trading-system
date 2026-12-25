"""Alpaca paper-trading adapter, isolated from live trading.

Construction fails unless every one of these holds:

1. ``LIVE_TRADING_ENABLED`` is ``False`` in this module. There is no code path that builds a
   live client; changing this constant is a code change that a review must see.
2. The process runs with ``PTS_ENV=paper``.
3. The caller passes ``enabled=True`` (the ops config's ``paper.enabled``, false by default).
4. ``APCA_API_BASE_URL``, if set in the environment, is exactly the paper URL.
5. The client alpaca-py builds points at exactly ``https://paper-api.alpaca.markets``.

Keys come from ``APCA_API_KEY_ID`` / ``APCA_API_SECRET_KEY`` in the environment (on the VM:
``/etc/pts/.env``, mode 0600), never from the config, the image or the repository.

This round does not construct it outside tests of the guards: no paper orders are sent.
"""

from __future__ import annotations

import os

from pts.ops.broker.base import BrokerError, BrokerTimeout, OrderRequest, OrderStatus, TradingDisabled

LIVE_TRADING_ENABLED = False
PAPER_URL = "https://paper-api.alpaca.markets"


def check_isolation(enabled: bool, env: dict | None = None) -> None:
    env = os.environ if env is None else env
    if LIVE_TRADING_ENABLED:
        raise TradingDisabled("live trading is enabled in code; refusing to start")
    if env.get("PTS_ENV") != "paper":
        raise TradingDisabled("PTS_ENV must be 'paper' for the Alpaca adapter")
    if not enabled:
        raise TradingDisabled("paper trading is not enabled in the ops config")
    url = env.get("APCA_API_BASE_URL")
    if url is not None and url.rstrip("/") != PAPER_URL:
        raise TradingDisabled(f"APCA_API_BASE_URL is not the paper endpoint: {url!r}")


class AlpacaPaperBroker:
    name = "alpaca_paper"

    def __init__(self, *, enabled: bool, env: dict | None = None, client=None) -> None:
        check_isolation(enabled, env)
        env = os.environ if env is None else env
        if client is None:
            from alpaca.trading.client import TradingClient

            client = TradingClient(env.get("APCA_API_KEY_ID"), env.get("APCA_API_SECRET_KEY"), paper=True)
        base = getattr(client, "_base_url", None)
        if str(getattr(base, "value", base)).rstrip("/") != PAPER_URL:
            raise TradingDisabled(f"client base URL {base!r} is not the paper endpoint")
        self.client = client

    def submit_order(self, req: OrderRequest) -> OrderStatus:
        from alpaca.trading.enums import OrderSide, TimeInForce
        from alpaca.trading.requests import MarketOrderRequest

        r = MarketOrderRequest(
            symbol=req.symbol,
            qty=req.qty,
            side=OrderSide.BUY if req.side == "buy" else OrderSide.SELL,
            time_in_force=TimeInForce.OPG if req.time_in_force == "opg" else TimeInForce.DAY,
            client_order_id=req.client_order_id,
        )
        try:
            return _status(self.client.submit_order(r))
        except Exception as exc:
            if "timeout" in type(exc).__name__.lower() or "timed out" in str(exc).lower():
                raise BrokerTimeout(str(exc)) from exc
            raise BrokerError(str(exc)) from exc

    def get_order_by_client_id(self, client_order_id: str) -> OrderStatus | None:
        try:
            return _status(self.client.get_order_by_client_id(client_order_id))
        except Exception as exc:
            if "404" in str(exc) or "not found" in str(exc).lower():
                return None
            raise BrokerError(str(exc)) from exc

    def get_positions(self) -> dict[str, int]:
        return {p.symbol: int(float(p.qty)) for p in self.client.get_all_positions()}

    def get_cash(self) -> float:
        return float(self.client.get_account().cash)

    def cancel_all_orders(self) -> int:
        return len(self.client.cancel_orders() or [])


def _status(o) -> OrderStatus:
    status = str(getattr(o.status, "value", o.status))
    return OrderStatus(
        client_order_id=o.client_order_id,
        broker_order_id=str(o.id),
        symbol=o.symbol,
        side=str(getattr(o.side, "value", o.side)),
        qty=int(float(o.qty)),
        status=status,
        filled_qty=int(float(o.filled_qty or 0)),
        filled_avg_price=float(o.filled_avg_price) if o.filled_avg_price else None,
    )
