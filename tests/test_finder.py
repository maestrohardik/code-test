"""Tests for find_spammers and the MessagingSystem oracle.

Test naming convention: ``test_<observed_behavior>_<scenario>``.
Each test docstring describes the messaging graph being constructed and the
property of the spammer definition that case is exercising.
"""

from __future__ import annotations

import pytest

from spammer import Account, MessagingSystem, find_spammers


def _system(n: int, edges: list[tuple[int, int]]) -> MessagingSystem:
    """Build a MessagingSystem with accounts 1..n and the given directed edges."""
    accounts = [Account(id=i) for i in range(1, n + 1)]
    return MessagingSystem(accounts, edges)


def _spammer_edges(spammer: int, n: int) -> list[tuple[int, int]]:
    """Return the edges a perfect spammer would create: messages to all but self."""
    return [(spammer, j) for j in range(1, n + 1) if j != spammer]


class TestFindSpammers:
    @pytest.mark.parametrize("n", [0, 1])
    def test_returns_empty_when_n_le_1(self, n: int) -> None:
        """A spammer must message at least one *other* account.

        With 0 or 1 accounts there is no "other", so the definition is
        vacuously unsatisfiable and the finder must short-circuit without
        ever calling has_messaged.
        """
        system = _system(n, [])
        assert find_spammers(n, system.has_messaged) == []

    def test_returns_empty_when_no_spammer(self) -> None:
        """Mutual-chatter graph: every account both sends and receives.

        No account can satisfy "messaged by no one", so the verification
        phase must reject whichever candidate elimination produces.
        """
        edges = [(1, 2), (2, 1), (2, 3), (3, 2), (1, 3)]
        system = _system(3, edges)
        assert find_spammers(3, system.has_messaged) == []

    @pytest.mark.parametrize("spammer", [1, 3, 5])
    def test_finds_single_spammer_at_various_positions(self, spammer: int) -> None:
        """Spammer placed at the start, middle, and end of the ID range.

        These positions exercise the three interesting elimination paths:
          - spammer=1 keeps the initial candidate the entire loop,
          - spammer=5 forces the candidate to switch on the very last step,
          - spammer=3 swaps mid-loop and then sticks.
        """
        n = 5
        system = _system(n, _spammer_edges(spammer, n))
        assert find_spammers(n, system.has_messaged) == [spammer]

    def test_excludes_candidate_that_misses_one_recipient(self) -> None:
        """Account 1 messages 2 and 3 but not 4 -> violates rule 1.

        Guards against a finder that returns the elimination survivor
        without actually verifying full coverage.
        """
        n = 4
        edges = [(1, 2), (1, 3)]
        system = _system(n, edges)
        assert find_spammers(n, system.has_messaged) == []

    def test_excludes_candidate_that_receives_a_message(self) -> None:
        """Account 2 messages everyone but is also messaged by 3 -> violates rule 2.

        Guards against a finder that only checks outgoing edges and forgets
        the "messaged by no one" half of the definition.
        """
        n = 4
        edges = _spammer_edges(2, n) + [(3, 2)]
        system = _system(n, edges)
        assert find_spammers(n, system.has_messaged) == []

    def test_uses_linear_number_of_calls(self) -> None:
        """Total has_messaged calls must stay within the proven O(N) bound.

        Bound: (n-1) elimination calls + up to 2(n-1) verification calls,
        giving 3(n-1) <= 3n. A regression to an O(N^2) brute-force
        implementation would blow this assertion at n=50.
        """
        n = 50
        system = _system(n, _spammer_edges(7, n))
        find_spammers(n, system.has_messaged)
        assert system.call_count <= 3 * n


class TestMessagingSystem:
    def test_has_messaged_reflects_edges_and_counts_calls(self) -> None:
        """Oracle returns the edge truth value and increments call_count per query.

        call_count is what the linear-bound test above relies on, so this
        pins down both behaviors in one place.
        """
        system = _system(3, [(1, 2)])
        assert system.has_messaged(1, 2) is True
        assert system.has_messaged(2, 1) is False
        assert system.call_count == 2

    def test_rejects_self_message_edge(self) -> None:
        """Self-edges are physically meaningless in this domain.

        Catching them at construction prevents silently planting data that
        could never appear in the real system.
        """
        with pytest.raises(ValueError, match="itself"):
            _system(2, [(1, 1)])

    def test_rejects_unknown_account_edge(self) -> None:
        """Edges referencing IDs outside 1..n indicate a malformed test setup."""
        with pytest.raises(ValueError, match="Unknown account"):
            _system(2, [(1, 99)])
