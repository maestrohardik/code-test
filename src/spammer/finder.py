"""Find spam accounts using only the ``has_messaged`` oracle.

A spam account, per the IT department's definition, satisfies BOTH:

    Rule 1 (sends to all):   has_messaged(s, j) == True  for every j != s
    Rule 2 (received by 0):  has_messaged(j, s) == False for every j != s

Lemma (at most one spammer): if S is a spammer then by Rule 1, S messaged
every other account B, so B has incoming mail and fails Rule 2. Hence no
other account can also be a spammer.

This lemma is what makes the problem solvable in O(N) instead of O(N^2):
we don't need to check every account, only the single account that *could*
be the spammer. The algorithm has two phases:

    1. Elimination (N-1 calls): one question per non-candidate, eliminating
       it from contention. The survivor is the only possible spammer.
    2. Verification (up to 2(N-1) calls): rigorously prove the survivor
       satisfies both rules. If it doesn't, no spammer exists.

Worst-case oracle calls: 3(N-1) <= 3N -> O(N).
"""

from __future__ import annotations

from collections.abc import Callable

HasMessaged = Callable[[int, int], bool]


def find_spammers(n: int, has_messaged: HasMessaged) -> list[int]:
    """Return the IDs of all spam accounts (at most one) in ``1..n``.

    Args:
        n: Number of accounts. IDs are 1-indexed.
        has_messaged: Oracle returning True iff sender ever messaged recipient.
            Assumed pure and deterministic; production callers should enforce
            this by snapshotting or memoizing (see README).

    Returns:
        A list containing the spammer's ID, or an empty list if none exists.
        By the lemma above, the list is never longer than one element.
    """
    # With <2 accounts there is no "other" account to message, so Rule 1 is
    # vacuously unsatisfiable. Answering here costs zero oracle calls.
    if n <= 1:
        return []

    # Phase 1 - elimination.
    #
    # Loop invariant: at the start of each iteration, every account already
    # scanned (other than `candidate`) has been proven NOT a spammer, and
    # `candidate` is still consistent with both rules given everything seen
    # so far. Each iteration asks one question that strictly eliminates one
    # of {candidate, other} - that is what bounds Phase 1 to N-1 calls.
    #
    # The starting candidate (id=1) is arbitrary; any starting account works
    # because the invariant doesn't depend on it.
    candidate = 1
    for other in range(2, n + 1):
        if has_messaged(candidate, other):
            # `other` has incoming mail -> violates Rule 2 -> not a spammer.
            # `candidate` is still consistent (it just satisfied Rule 1 for `other`).
            continue
        # `candidate` failed to message `other` -> violates Rule 1 -> not a
        # spammer. Promote `other`; nothing seen so far disproves it.
        candidate = other

    # Phase 2 - verification.
    #
    # The lemma + Phase 1 prove that everyone except `candidate` is NOT a
    # spammer. They do NOT prove `candidate` IS one (we asked at most one
    # question about it). We must now confirm both rules hold for it.
    if _is_spammer(candidate, n, has_messaged):
        return [candidate]
    return []


def _is_spammer(candidate: int, n: int, has_messaged: HasMessaged) -> bool:
    """Verify ``candidate`` satisfies both spam rules against every other ID.

    Short-circuits on the first violation, so a non-spammer typically costs
    far fewer than the worst-case ``2(N-1)`` oracle calls.
    """
    for other in range(1, n + 1):
        if other == candidate:
            continue
        # Rule 1: candidate must have messaged every other account.
        if not has_messaged(candidate, other):
            return False
        # Rule 2: no other account is allowed to have messaged candidate.
        if has_messaged(other, candidate):
            return False
    return True
