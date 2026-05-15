"""Test double simulating the IT department's internal messaging system.

This module supports unit-testing ``find_spammers`` without a live database.
The detection algorithm only ever calls ``has_messaged``; everything else on
this class - construction, validation, ``call_count`` - is test scaffolding.

For production use, replace ``MessagingSystem`` with a real adapter that
implements the same ``Callable[[int, int], bool]`` shape against your actual
backend (see README -> "Using with real accounts").
"""

from __future__ import annotations

from collections.abc import Iterable

from .models import Account


class MessagingSystem:
    """In-memory directed messaging graph used as the oracle in tests.

    Each edge ``(sender_id, recipient_id)`` means ``sender`` has messaged
    ``recipient`` at least once. The graph is the *ground truth* the
    spammer-detection algorithm probes via ``has_messaged``.

    Storage choice: ``find_spammers`` makes ~3N calls to ``has_messaged``,
    so each call must answer in O(1) for the linear-call bound to translate
    into linear runtime. We back the graph with a hash set of edges rather
    than per-account adjacency lists, since the only query we ever serve is
    "does this exact edge exist?".
    """

    def __init__(
        self,
        accounts: Iterable[Account],
        edges: Iterable[tuple[int, int]] = (),
    ) -> None:
        self._account_ids: set[int] = {a.id for a in accounts}
        self._edges: set[tuple[int, int]] = set()
        for sender, recipient in edges:
            self._add_edge(sender, recipient)
        # Test-only counter the suite uses to assert the O(N) call bound.
        # Not thread-safe on purpose - production should not rely on it.
        self.call_count: int = 0

    def _add_edge(self, sender: int, recipient: int) -> None:
        # Reject malformed edges at construction so a typo in a fixture fails
        # loudly rather than silently planting a graph state that could never
        # exist in the real system (and producing a misleading test result).
        if sender == recipient:
            raise ValueError("An account cannot message itself.")
        if sender not in self._account_ids or recipient not in self._account_ids:
            raise ValueError(f"Unknown account in edge ({sender}, {recipient}).")
        self._edges.add((sender, recipient))

    def has_messaged(self, sender: int, recipient: int) -> bool:
        """The only method ``find_spammers`` is allowed to use.

        Returns True iff ``sender`` ever messaged ``recipient``. Each call
        increments ``call_count`` so the test suite can assert the algorithm
        stays within its O(N) oracle-call budget.

        The contract the algorithm relies on:
          * Pure and deterministic for a given graph (same inputs -> same output).
          * Constant-time lookup (set membership).
          * Never raises for IDs that were registered at construction.
        """
        self.call_count += 1
        return (sender, recipient) in self._edges

    def reset_calls(self) -> None:
        """Zero ``call_count``; useful when reusing one system across tests."""
        self.call_count = 0
