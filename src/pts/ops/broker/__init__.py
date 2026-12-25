"""Paper-only broker path: an adapter interface, a mock broker and an Alpaca paper adapter.

Nothing in this package can reach a live trading endpoint: the Alpaca adapter refuses to start
unless every isolation check passes (see ``alpaca_paper``). In this preparation round only the
mock broker is exercised; no paper orders are sent.
"""
