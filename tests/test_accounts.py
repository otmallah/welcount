import threading
import time

import pytest

from app import accounts
from app.accounts import (
    InsufficientFunds,
    PendingPaymentNotFound,
    TransactionType,
    get_balances,
    list_transactions,
    record_transaction,
)
from app.database import connect

TRANSFER = TransactionType.TRANSFER
PENDING = TransactionType.CARD_PENDING
SETTLED = TransactionType.CARD_SETTLED


def record(conn, amount_cents, reference, type=TRANSFER, label="label"):
    return record_transaction(conn, amount_cents, label, reference, type)


def balances(conn):
    result = get_balances(conn)
    return result.balance_cents, result.available_cents


def test_new_account_is_empty(conn):
    assert balances(conn) == (0, 0)


def test_money_in_raises_both_figures(conn):
    record(conn, 100_000, "T1")

    assert balances(conn) == (100_000, 100_000)


def test_pending_card_payment_blocks_available_only(conn):
    record(conn, 100_000, "T1")
    record(conn, -5_000, "C1", PENDING)

    assert balances(conn) == (100_000, 95_000)


def test_settled_card_payment_replaces_the_pending_one(conn):
    record(conn, 100_000, "T1")
    record(conn, -5_000, "C1", PENDING)
    record(conn, -4_800, "C1", SETTLED)

    assert balances(conn) == (95_200, 95_200)


# FR8 — no balance below zero
def test_payment_out_above_available_is_refused(conn):
    record(conn, 10_000, "T1")

    with pytest.raises(InsufficientFunds):
        record(conn, -10_001, "T2")

    assert balances(conn) == (10_000, 10_000)
    assert len(list_transactions(conn)) == 1


def test_pending_hold_counts_when_checking_a_payment(conn):
    record(conn, 10_000, "T1")
    record(conn, -9_000, "C1", PENDING)

    with pytest.raises(InsufficientFunds):
        record(conn, -2_000, "T2")


def test_card_payment_above_available_is_refused(conn):
    record(conn, 10_000, "T1")

    with pytest.raises(InsufficientFunds):
        record(conn, -10_001, "C1", PENDING)


def test_payment_out_of_exactly_the_available_is_accepted(conn):
    record(conn, 10_000, "T1")
    record(conn, -10_000, "T2")

    assert balances(conn) == (0, 0)


# FR9 — a duplicate is counted once
def test_duplicate_is_counted_once(conn):
    first, created_first = record(conn, 10_000, "T1")
    second, created_second = record(conn, 10_000, "T1")

    assert (created_first, created_second) == (True, False)
    assert second["id"] == first["id"]
    assert balances(conn) == (10_000, 10_000)
    assert len(list_transactions(conn)) == 1


# Q1 — see DECISIONS.md: a settlement is a fact, it is never refused
def test_settled_amount_above_available_is_accepted(conn):
    record(conn, 6_000, "T1")
    record(conn, -5_000, "C1", PENDING)
    record(conn, -7_000, "C1", SETTLED)

    assert balances(conn) == (-1_000, -1_000)


def test_settlement_without_a_pending_payment_is_refused(conn):
    record(conn, 10_000, "T1")
    record(conn, -6_000, "C1", PENDING)

    with pytest.raises(PendingPaymentNotFound):
        record(conn, -7_000, "T1", SETTLED)  # wrong reference: T1 is a transfer

    assert balances(conn) == (10_000, 4_000)
    assert len(list_transactions(conn)) == 2


def test_concurrent_payments_cannot_spend_the_same_money(conn, tmp_path, monkeypatch):
    record(conn, 10_000, "T1")

    # Slow down the balance check so both payments would read €100 at the same
    # time if nothing serialized them: only the BEGIN IMMEDIATE lock prevents it.
    real_get_balances = accounts.get_balances

    def slow_get_balances(connection):
        result = real_get_balances(connection)
        time.sleep(0.2)
        return result

    monkeypatch.setattr(accounts, "get_balances", slow_get_balances)

    results = []
    start = threading.Barrier(2)

    def pay(reference):
        connection = connect(tmp_path / "test.db")  # one connection per "request"
        start.wait()
        try:
            record(connection, -8_000, reference)
            results.append("accepted")
        except InsufficientFunds:
            results.append("refused")
        finally:
            connection.close()

    threads = [threading.Thread(target=pay, args=(ref,)) for ref in ("P1", "P2")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert sorted(results) == ["accepted", "refused"]
    assert balances(conn) == (2_000, 2_000)


def test_transactions_are_listed_newest_first(conn):
    record(conn, 10_000, "T1")
    record(conn, -1_000, "C1", PENDING)
    record(conn, -1_000, "C1", SETTLED)

    references = [(row["reference"], row["type"]) for row in list_transactions(conn)]

    assert references == [("C1", SETTLED), ("C1", PENDING), ("T1", TRANSFER)]
