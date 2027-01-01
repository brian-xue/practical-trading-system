"""Research-only prototype: options as information for an equity investor (Phase 7, E7-1).

Offline. No network access, no collector, no orders, no brokerage code. Input is a table of option
quotes that someone already holds legally; output is a small record of what the option market
implies, how uncertain it is, and why a field is missing.

- ``pricing``    Black-76, implied volatility with a status, American binomial tree (fixtures)
- ``chain``      normalization, quote quality flags, point-in-time availability
- ``surface``    forward from several strikes, ATM volatility, 25-delta skew, tail probability
- ``events``     event variance from one or two expiries, with error propagation
- ``snapshot``   one record per name and day, with a data-quality grade
- ``synthetic``  chains with known truth, for tests and simulations
"""
