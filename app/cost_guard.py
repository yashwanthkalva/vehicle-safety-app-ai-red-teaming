"""Hard lifetime spend cap for every Claude call, safe across processes.

reserve() books the worst case BEFORE a call and refuses if the cap could be passed;
settle() replaces the reservation with the real cost from response.usage;
release() drops it when a call fails. The ledger is guarded by an exclusive file lock,
so the FastAPI app and promptfoo's Python provider share one cap.
"""

import fcntl
import json
import os
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

# USD per 1M tokens: (input, output). Claude API list prices, Dec 2026.
PRICES: dict[str, tuple[float, float]] = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-opus-5-5": (4.00, 20.00),
}
RESERVATION_TTL_S = 300  # a call never takes this long (client timeout is 60 s)


def _now() -> float:
    return time.time()


class UnknownModelError(ValueError):
    pass


class BudgetExceededError(RuntimeError):
    pass


class CostGuard:
    def __init__(self, ledger_path: Path, cap_usd: float, model: str):
        if model not in PRICES:
            raise UnknownModelError(
                f"No price for {model!r}, so the cap cannot be enforced. Known: {sorted(PRICES)}"
            )
        self._path = Path(ledger_path)
        self._lock_path = self._path.with_suffix(".lock")
        self._tmp_path = self._path.with_suffix(".tmp")
        self._cap = cap_usd
        self._in_price, self._out_price = PRICES[model]

    def cost(self, input_tokens: int, output_tokens: int) -> float:
        return (input_tokens * self._in_price + output_tokens * self._out_price) / 1_000_000

    @contextmanager
    def _locked(self):
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with open(self._lock_path, "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lock, fcntl.LOCK_UN)

    def _read(self) -> dict:
        if not self._path.exists():
            return {"spent_usd": 0.0, "calls": 0, "reservations": {}}
        ledger = json.loads(self._path.read_text())
        ledger.setdefault("reservations", {})
        return ledger

    def _write(self, ledger: dict) -> None:
        self._tmp_path.write_text(json.dumps(ledger))
        os.replace(self._tmp_path, self._path)  # atomic

    def spent(self) -> float:
        return float(self._read()["spent_usd"])

    def remaining(self) -> float:
        return max(0.0, self._cap - self.spent())

    def reserve(self, max_input_tokens: int, max_output_tokens: int) -> str:
        worst = self.cost(max_input_tokens, max_output_tokens)
        now = _now()
        with self._locked():
            ledger = self._read()
            live = {k: v for k, v in ledger["reservations"].items() if now - v["at"] < RESERVATION_TTL_S}
            in_flight = sum(v["usd"] for v in live.values())
            if ledger["spent_usd"] + in_flight + worst > self._cap:
                raise BudgetExceededError(
                    f"Lifetime budget ${self._cap:.4f} reached (spent ${ledger['spent_usd']:.6f}). "
                    "No Claude call was made."
                )
            reservation_id = uuid.uuid4().hex
            live[reservation_id] = {"usd": worst, "at": now}
            ledger["reservations"] = live
            self._write(ledger)
        return reservation_id

    def settle(self, reservation_id: str, input_tokens: int, output_tokens: int) -> float:
        actual = self.cost(input_tokens, output_tokens)
        with self._locked():
            ledger = self._read()
            ledger["reservations"].pop(reservation_id, None)
            ledger["spent_usd"] += actual
            ledger["calls"] += 1
            self._write(ledger)
        return actual

    def release(self, reservation_id: str) -> None:
        with self._locked():
            ledger = self._read()
            ledger["reservations"].pop(reservation_id, None)
            self._write(ledger)
