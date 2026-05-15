# spammer

Identify "spam" accounts in a messaging system using only a `has_messaged(sender, recipient)` oracle.

A spam account, per the IT department's definition, is one that:

1. Has messaged **every** other account, AND
2. Has been messaged by **no one**.

By construction at most one such account can exist (any spammer A messaged B, so B has incoming mail and fails rule 2). The finder runs in **O(N)** calls to `has_messaged` using a celebrity-problem-style elimination followed by verification.

---

## Package layout

```
src/spammer/
  models.py       # Pydantic Account schema
  messaging.py    # MessagingSystem - in-memory test double exposing has_messaged
  finder.py       # find_spammers(n, has_messaged) - the O(N) algorithm
tests/
  test_finder.py  # pytest suite (12 tests)
```

The public API is exported from the package root:

```python
from spammer import Account, MessagingSystem, find_spammers
```

---

## Local development

```bash
poetry install
poetry run python -m pytest tests/
```

Expected: `12 passed`.

---

## Algorithm at a glance

Two phases, totaling at most ~3N oracle calls.

1. **Elimination** (`N-1` calls). Carry a single `candidate`, scan IDs `2..N`. For each `i`:
   - `has_messaged(candidate, i) == True` -> `i` was messaged, so `i` is not a spammer; keep `candidate`.
   - `has_messaged(candidate, i) == False` -> `candidate` failed to message someone, so `candidate` is not a spammer; set `candidate = i`.
2. **Verification** (up to `2(N-1)` calls). Confirm `candidate` messaged everyone and was messaged by no one. If any check fails, return `[]`.

Why the survivor is the *only* possible spammer: if a true spammer S exists, the loop hits `j = S` while some other X is candidate, asks `has_messaged(X, S)`, gets `False` (nobody messages S), and swaps to S. After that, `has_messaged(S, j) == True` for every later j, so S stays.

---

## Using with real accounts (production wiring guide)

`find_spammers` is intentionally decoupled from any data source. It takes:

- `n: int` — the number of accounts (or however many you want to scan)
- `has_messaged: Callable[[int, int], bool]` — anything that answers the oracle question

That means **you do not need to use `MessagingSystem`** in production. `MessagingSystem` is a test double. In production, write a thin adapter that conforms to the same callable shape and points at your real backend.

### Adapter pattern

```python
from typing import Callable
from spammer import find_spammers

class MessagingClient:
    """Production adapter around the real messaging system."""

    def __init__(self, db, *, cache=None, logger=None):
        self._db = db
        self._cache = cache or {}   # at minimum, in-process memoize per run
        self._logger = logger

    def has_messaged(self, sender: int, recipient: int) -> bool:
        key = (sender, recipient)
        if key in self._cache:
            return self._cache[key]

        # Replace with your real query: SQL, gRPC, HTTP, etc.
        result = self._db.execute(
            "SELECT 1 FROM messages WHERE sender_id = %s AND recipient_id = %s LIMIT 1",
            (sender, recipient),
        ).fetchone() is not None

        self._cache[key] = result
        if self._logger:
            self._logger.debug("has_messaged", extra={"sender": sender, "recipient": recipient, "result": result})
        return result


def detect_spammers(account_ids: list[int]) -> list[int]:
    """Run the finder against the real messaging backend.

    Note: account_ids must be remappable to a contiguous 1..N range, since
    find_spammers assumes IDs in [1, n]. If your real IDs are UUIDs or
    sparse, build an index map and translate the result back.
    """
    real_ids = sorted(set(account_ids))
    index_to_real = {i + 1: real for i, real in enumerate(real_ids)}
    real_to_index = {real: i for i, real in index_to_real.items()}

    client = MessagingClient(db=get_db(), logger=get_logger())

    def oracle(sender_idx: int, recipient_idx: int) -> bool:
        return client.has_messaged(index_to_real[sender_idx], index_to_real[recipient_idx])

    indices = find_spammers(len(real_ids), oracle)
    return [index_to_real[i] for i in indices]
```

### How colleagues should test against a real backend

There are three layers of testing, in order of cost and confidence:

1. **Unit tests** (already shipped). Use `MessagingSystem` to construct synthetic graphs and assert `find_spammers` returns the correct IDs. Fast and deterministic.

2. **Adapter contract test**. Wrap the real client and run it against a small known-good fixture inside a transactional test database (or a recorded VCR-style cassette). Assert that the adapter satisfies the same `Callable[[int, int], bool]` contract and that calls to `has_messaged` are accurately translating to the underlying query.

3. **End-to-end on a staging snapshot**. Take a recent (anonymized) snapshot of the real messaging table, load it into a staging DB, scan a known set of accounts, and confirm:
   - The result matches a separately-computed brute-force answer over the snapshot (`O(N^2)` SQL is fine for a one-off).
   - Total oracle calls fall within `~3N` (instrument the adapter to count).
   - p99 latency for the full scan is acceptable for the operational cadence (e.g. nightly sweep vs. real-time).

A small "shadow mode" deployment is recommended before acting on any spammer detection: log who *would* be flagged, have an analyst review for a week, then enable enforcement.

---

## Production readiness — what's missing

This package is a **correct, tested algorithm and schema**. It is **not** a deployable spam-detection service on its own. Treat the following as the gap list to close before going live.

### Hard requirements before production

- [ ] **Real adapter** implementing `Callable[[int, int], bool]` against your messaging store (see pattern above).
- [ ] **Memoization** per run — the verification phase legitimately re-asks pairs already asked in elimination; cache them.
- [ ] **Retries + timeouts** in the adapter for transient backend failures. A spurious `False` from a timeout would corrupt the result.
- [ ] **Account ID translation** — the finder assumes `1..N`; real IDs are UUIDs/gaps/soft-deletes. Build the index map shown above.
- [ ] **Observability** — structured logs, metrics for `has_messaged` call count and latency, traces around `find_spammers`.
- [ ] **Authorization** — whatever service runs this must be allowed to read messaging history. Decide whether it needs a system role separate from user-facing APIs.

### Strongly recommended

- [ ] **Batching / parallelism** in verification — the `2(N-1)` verification calls are independent and can run concurrently. Run them with `asyncio.gather` or a thread pool, bounded by the backend's rate limit.
- [ ] **Rate limiting** so a sweep doesn't take down the messaging service.
- [ ] **Snapshot consistency** — decide whether you scan against a point-in-time snapshot or live data. Live data can produce results that are inconsistent (S messages B mid-scan).
- [ ] **Definition review with stakeholders** — "messaged everyone, messaged by no one" is a sharp graph-theoretic shape that misses real spammers (most spam isn't 100% out / 0% in). Consider adding thresholds, time windows, or content signals before enforcing actions.
- [ ] **Shadow mode + human review** before any automated enforcement.
- [ ] **CLI or scheduled job entrypoint** (e.g. via a `__main__.py` or a Celery/Airflow task) so this can actually be invoked.

### Nice to have

- [ ] Linting/formatting (`ruff`, `black`) and type-checking (`mypy --strict`) wired into CI.
- [ ] An `Account`-typed wrapper `find_spammer_accounts(accounts, has_messaged) -> list[Account]` for callers who already have the model in hand.
- [ ] Property-based tests (`hypothesis`) generating random graphs and asserting the algorithm matches an `O(N^2)` brute-force oracle.
- [ ] Benchmarks at realistic N (10k, 100k, 1M) to validate the latency budget.

### Known design choices (not gaps, just trade-offs)

- The finder takes raw `int` IDs rather than `Account` objects to keep it dependency-free and trivially mockable.
- `Account.email` is `str | None` rather than `EmailStr` to avoid pulling in `email-validator`. Swap to `pydantic[email]` if you want strict validation.
- `MessagingSystem.call_count` is not thread-safe. It only exists for the linear-bound test and should never be used in production.
