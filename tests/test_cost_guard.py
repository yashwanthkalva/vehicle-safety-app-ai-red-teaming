import json

import pytest

from app import cost_guard
from app.cost_guard import BudgetExceededError, CostGuard, UnknownModelError

HAIKU = "claude-haiku-5-5"


def make(tmp_path, cap=0.02):
    return CostGuard(tmp_path / "spend.json", cap, HAIKU)


def test_cost_uses_model_prices(tmp_path):
    # Haiku 5.5: $0.10 in + $0.50 out per 1M tokens
    assert make(tmp_path).cost(1_000_000, 1_000_000) == pytest.approx(0.60)


def test_unknown_model_is_refused(tmp_path):
    with pytest.raises(UnknownModelError):
        CostGuard(tmp_path / "spend.json", 0.02, "claude-made-up-9")


def test_settle_records_actual_cost_in_ledger(tmp_path):
    guard = make(tmp_path)
    reservation = guard.reserve(1000, 200)

    actual = guard.settle(reservation, 800, 100)

    assert actual == pytest.approx(0.00013)  # 800*0.10/1e6 + 100*0.50/1e6
    ledger = json.loads((tmp_path / "spend.json").read_text())
    assert ledger == {"spent_usd": pytest.approx(0.00013), "calls": 1, "reservations": {}}
    assert guard.remaining() == pytest.approx(0.02 - 0.00013)


def test_reserve_refuses_when_worst_case_would_pass_cap(tmp_path):
    with pytest.raises(BudgetExceededError):
        make(tmp_path, cap=0.0001).reserve(1000, 200)  # worst case $0.0002 > $0.0001


def test_reservations_are_shared_between_processes(tmp_path):
    app_guard = make(tmp_path, cap=0.0003)       # e.g. the FastAPI app
    provider_guard = make(tmp_path, cap=0.0003)  # e.g. promptfoo's Python provider
    app_guard.reserve(1000, 200)                 # $0.0002 in flight
    with pytest.raises(BudgetExceededError):
        provider_guard.reserve(1000, 200)        # $0.0004 > $0.0003


def test_release_frees_a_reservation(tmp_path):
    guard = make(tmp_path, cap=0.0003)
    guard.release(guard.reserve(1000, 200))
    guard.reserve(1000, 200)  # no error


def test_stale_reservations_expire(tmp_path, monkeypatch):
    guard = make(tmp_path, cap=0.0003)
    monkeypatch.setattr(cost_guard, "_now", lambda: 1000.0)
    guard.reserve(1000, 200)  # never settled: its process crashed
    monkeypatch.setattr(cost_guard, "_now", lambda: 1000.0 + cost_guard.RESERVATION_TTL_S + 1)
    guard.reserve(1000, 200)  # the stale reservation no longer counts


def test_ledger_survives_restart(tmp_path):
    guard = make(tmp_path)
    guard.settle(guard.reserve(1000, 200), 1000, 200)
    assert make(tmp_path).spent() == pytest.approx(0.0002)
