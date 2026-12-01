import sqlite3
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import FileResponse

from app.accounts import (
    InsufficientFunds,
    PendingPaymentNotFound,
    get_balances,
    list_transactions,
    record_transaction,
)
from app.database import get_db
from app.schemas import AccountOut, TransactionIn, TransactionOut

router = APIRouter()

INDEX_PAGE = Path(__file__).parent / "static" / "index.html"


def euros(cents: int) -> str:
    sign = "-" if cents < 0 else ""
    return f"{sign}€{abs(cents) / 100:.2f}"


@router.get("/", include_in_schema=False)
def home() -> FileResponse:
    return FileResponse(INDEX_PAGE)


@router.get("/account")
def get_account(conn: sqlite3.Connection = Depends(get_db)) -> AccountOut:
    # Read both figures and the list from one snapshot.
    conn.execute("BEGIN")
    try:
        balances = get_balances(conn)
        rows = list_transactions(conn)
    finally:
        conn.execute("COMMIT")
    return AccountOut(
        currency="EUR",
        balance_cents=balances.balance_cents,
        available_cents=balances.available_cents,
        transactions=[TransactionOut.model_validate(dict(row)) for row in rows],
    )


@router.post("/transactions", status_code=status.HTTP_201_CREATED)
def create_transaction(
    payload: TransactionIn,
    response: Response,
    conn: sqlite3.Connection = Depends(get_db),
) -> TransactionOut:
    try:
        row, created = record_transaction(
            conn, payload.amount_cents, payload.label, payload.reference, payload.type
        )
    except InsufficientFunds as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                f"Insufficient available balance: {euros(error.available_cents)} available, "
                f"payment of {euros(-error.amount_cents)} refused."
            ),
        ) from error
    except PendingPaymentNotFound as error:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)) from error

    if not created:
        response.status_code = status.HTTP_200_OK  # duplicate: already counted
    return TransactionOut.model_validate(dict(row))
