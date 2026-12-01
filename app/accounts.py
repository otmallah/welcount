import sqlite3
from dataclasses import dataclass
from enum import StrEnum

from app.database import ACCOUNT_ID, atomic


class TransactionType(StrEnum):
    TRANSFER = "transfer"
    CARD_PENDING = "card_pending"
    CARD_SETTLED = "card_settled"


class InsufficientFunds(Exception):
    def __init__(self, available_cents: int, amount_cents: int) -> None:
        self.available_cents = available_cents
        self.amount_cents = amount_cents
        super().__init__("Insufficient available balance")


class PendingPaymentNotFound(Exception):
    def __init__(self, reference: str) -> None:
        self.reference = reference
        super().__init__(f"No pending card payment with reference {reference}.")


@dataclass(frozen=True)
class Balances:
    balance_cents: int
    available_cents: int


def get_balances(conn: sqlite3.Connection) -> Balances:
    # balance:   money that really moved (transfers + settled card payments)
    # holds:     card payments still pending (no settlement with the same reference yet)
    # available: balance minus what the holds block
    row = conn.execute(
        """
        SELECT
            COALESCE(SUM(CASE WHEN type IN ('transfer', 'card_settled')
                              THEN amount_cents END), 0) AS balance,
            COALESCE(SUM(CASE WHEN type = 'card_pending' AND NOT EXISTS (
                                  SELECT 1 FROM transactions AS s
                                  WHERE s.account_id = t.account_id
                                    AND s.reference = t.reference
                                    AND s.type = 'card_settled')
                              THEN amount_cents END), 0) AS holds
        FROM transactions AS t
        WHERE account_id = ?
        """,
        (ACCOUNT_ID,),
    ).fetchone()
    return Balances(row["balance"], row["balance"] + row["holds"])


def list_transactions(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM transactions WHERE account_id = ? "
        "ORDER BY received_at DESC, id DESC",
        (ACCOUNT_ID,),
    ).fetchall()


def _find(conn: sqlite3.Connection, reference: str, type: TransactionType) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM transactions WHERE account_id = ? AND reference = ? AND type = ?",
        (ACCOUNT_ID, reference, type),
    ).fetchone()


def record_transaction(
    conn: sqlite3.Connection,
    amount_cents: int,
    label: str,
    reference: str,
    type: TransactionType,
) -> tuple[sqlite3.Row, bool]:
    """Record a transaction; returns (row, created).

    created is False when the same message (reference + type) was already
    recorded: it is returned as is and counted once (FR4).
    """
    with atomic(conn):
        existing = _find(conn, reference, type)
        if existing is not None:
            return existing, False

        # FR3: a settlement closes a pending card payment with the same reference.
        if type == TransactionType.CARD_SETTLED and _find(conn, reference, TransactionType.CARD_PENDING) is None:
            raise PendingPaymentNotFound(reference)

        # FR2: a payment out must not take the available balance below zero.
        # A settlement is not checked: the card payment already happened (Q1, DECISIONS.md).
        if amount_cents < 0 and type != TransactionType.CARD_SETTLED:
            available = get_balances(conn).available_cents
            if available + amount_cents < 0:
                raise InsufficientFunds(available, amount_cents)

        cursor = conn.execute(
            "INSERT INTO transactions (account_id, amount_cents, label, reference, type) "
            "VALUES (?, ?, ?, ?, ?)",
            (ACCOUNT_ID, amount_cents, label, reference, type),
        )
        row = conn.execute(
            "SELECT * FROM transactions WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()
        return row, True
