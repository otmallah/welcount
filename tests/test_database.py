import sqlite3

import pytest

from app.database import ACCOUNT_ID, atomic, connect, init_db


@pytest.fixture
def conn(tmp_path):
    connection = connect(tmp_path / "test.db")
    init_db(connection)
    yield connection
    connection.close()


def insert_transaction(conn, amount_cents=1000, reference="T1", type="transfer"):
    conn.execute(
        "INSERT INTO transactions (account_id, amount_cents, label, reference, type) "
        "VALUES (?, ?, ?, ?, ?)",
        (ACCOUNT_ID, amount_cents, "Salary", reference, type),
    )


def test_init_db_seeds_one_account(conn):
    rows = conn.execute("SELECT id, currency FROM accounts").fetchall()

    assert [tuple(row) for row in rows] == [(ACCOUNT_ID, "EUR")]


def test_init_db_can_run_twice(conn):
    init_db(conn)

    assert conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0] == 1


def test_same_reference_and_type_is_rejected(conn):
    insert_transaction(conn, reference="C1", type="card_pending")

    with pytest.raises(sqlite3.IntegrityError):
        insert_transaction(conn, reference="C1", type="card_pending")


def test_same_reference_with_other_type_is_allowed(conn):
    insert_transaction(conn, amount_cents=-5000, reference="C1", type="card_pending")
    insert_transaction(conn, amount_cents=-4800, reference="C1", type="card_settled")

    assert conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] == 2


@pytest.mark.parametrize("amount_cents, type", [(0, "transfer"), (100, "refund")])
def test_invalid_rows_are_rejected(conn, amount_cents, type):
    with pytest.raises(sqlite3.IntegrityError):
        insert_transaction(conn, amount_cents=amount_cents, type=type)


def test_transaction_needs_an_existing_account(conn):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO transactions (account_id, amount_cents, label, reference, type) "
            "VALUES (999, 100, 'x', 'T1', 'transfer')"
        )


def count_transactions(conn):
    return conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]


def test_atomic_commits_on_success(conn):
    with atomic(conn):
        insert_transaction(conn)

    assert count_transactions(conn) == 1


def test_atomic_rolls_back_on_error(conn):
    with pytest.raises(ValueError):
        with atomic(conn):
            insert_transaction(conn)
            raise ValueError("refused")

    assert count_transactions(conn) == 0


def test_atomic_holds_the_write_lock(conn, tmp_path):
    other = sqlite3.connect(tmp_path / "test.db", isolation_level=None, timeout=0)

    with atomic(conn):
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            other.execute("BEGIN IMMEDIATE")

    other.execute("BEGIN IMMEDIATE")  # free again once atomic() is done
    other.execute("ROLLBACK")
    other.close()
