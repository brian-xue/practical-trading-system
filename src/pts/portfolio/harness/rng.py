"""Named, independent random-number streams for synthetic experiments.

Every random draw in the harness comes from a stream named by a path such as
``("path", 17, "market")``. The stream for a name depends only on the root seed and the
name, so:

- adding, removing or reordering policies cannot change any market path;
- path 17 can be regenerated alone, without generating paths 0-16 (replay);
- a policy that needs randomness gets its own stream and cannot disturb the market.

Names are mapped to integers with SHA-256, not Python's ``hash`` (which is salted per
process), so streams are stable across runs, machines and Python versions. The integers
become the ``spawn_key`` of a NumPy ``SeedSequence``, which is NumPy's documented way to
derive statistically independent child streams.
"""

from __future__ import annotations

import hashlib

import numpy as np

_MASK = (1 << 32) - 1


def _word(part: str | int) -> int:
    if isinstance(part, bool):  # bool is an int; refuse it to avoid silent collisions
        raise TypeError("stream names may not contain booleans")
    if isinstance(part, int):
        if part < 0:
            raise ValueError("integer stream name parts must be >= 0")
        return part if part < (1 << 31) else _word(str(part))
    digest = hashlib.sha256(str(part).encode()).digest()
    # Strings and integers share the key space; tag strings so "3" and 3 differ.
    return (int.from_bytes(digest[:4], "little") | (1 << 31)) & _MASK


def spawn_key(*name: str | int) -> tuple[int, ...]:
    """The integer key for a stream name (exposed for tests and metadata)."""
    if not name:
        raise ValueError("a stream needs a name")
    return tuple(_word(p) for p in name)


def stream(seed: int, *name: str | int) -> np.random.Generator:
    """An independent generator for ``name`` under root ``seed``."""
    if seed < 0:
        raise ValueError("seed must be >= 0")
    return np.random.Generator(np.random.PCG64(np.random.SeedSequence(seed, spawn_key=spawn_key(*name))))
