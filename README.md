# Welcount account

A tiny payment account for a newcomer: an API, one screen and its tests.
It never goes below zero, shows what a pending card payment blocks, and never
counts a retried payment twice.

## Run it

Requires Python 3.12+.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt

uvicorn app.main:app --reload     # → http://127.0.0.1:8000
```

The SQLite database (`welcount.db`) and its single EUR account are created at startup.
Set `WELCOUNT_DB=/path/to/file.db` to use another file.
Interactive API docs: http://127.0.0.1:8000/docs

## Run the tests

```bash
pytest
```

The two required tests are in `tests/test_accounts.py`:

- **FR8**, no balance below zero: `test_payment_out_above_available_is_refused`
- **FR9**, a duplicate is counted once: `test_duplicate_is_counted_once`

## How it works

```
app/
├── main.py            app + startup (creates the schema, seeds the account)
├── api.py             HTTP routes: status codes and error messages only
├── schemas.py         request / response models and input validation (Pydantic)
├── accounts.py        business rules: balances, "never below zero", duplicates
├── database.py        SQLite connection and atomic() transactions
├── schema.sql         2 tables and their constraints
└── static/index.html  the screen (plain HTML + fetch, no build step)
tests/                 database, business rules, concurrency and API tests
```

| Route | |
|---|---|
| `GET /` | The account screen |
| `GET /account` | Balance, available balance and transactions, newest first |
| `POST /transactions` | `201` recorded · `200` duplicate, already counted · `422` refused or invalid |

**The two figures**

- **Balance**: money that really moved, meaning transfers and settled card payments.
- **Available balance**: the balance minus card payments still pending (pending
  payments with no settlement for the same reference yet).

**Choices**

- **Amounts are integer cents.** No float rounding on money.
- **The balance is computed from the transactions, not stored.** There is one source of
  truth, so a stored figure can never drift away from the history.
- **Duplicates are blocked by the database.** `UNIQUE (account_id, reference, type)` means
  a retried message returns the transaction already recorded instead of adding it again.
- **ACID.** Recording a transaction (check for duplicate, check available, insert) runs in
  one `BEGIN IMMEDIATE` transaction. The write lock is taken *before* the balance is read,
  so two concurrent payments cannot both spend the same money. A test proves it.
  `GET /account` reads the figures and the list in a single read transaction, so they
  always agree.
- **A settlement must match a pending card payment** (same reference). Otherwise it is
  refused with *"No pending card payment with reference …"*, which catches a mistyped reference.
- **A matching settlement is always recorded**, even above the available balance. See
  [`DECISIONS.md`](DECISIONS.md).
- **FastAPI + plain `sqlite3`.** No ORM, so the SQL and the transaction boundaries stay
  visible and easy to review.

**The screen**

- Shows both figures, with a bar showing how much of the balance pending card payments hold.
- Lists transactions grouped by day, with a status for each: *Pending* (still blocking
  money), *Released* (a pending payment that has since been settled), *Settled* or *Done*.
- When settling a card payment, the reference field suggests the open pending payments and
  fills in their label and amount.
- A refused or invalid transaction shows the API's message under the form.

## What I left out

- No pagination on the transaction list.
- A settlement that arrives *before* its pending message is refused, not queued.
- References are case-sensitive (`c1` and `C1` are two different payments).

## What I would do next

- Move to PostgreSQL + SQLAlchemy + Alembic migrations, using `SELECT … FOR UPDATE` on
  the account row to serialize payments instead of SQLite's database-wide lock.
- Store the balances on the account row (updated in the same transaction) once the
  history grows, with a periodic check against the sum of the transactions.
- Return a `409 Conflict` when a reference is reused with a different amount (today it is
  treated as a retry and the first transaction is returned).
- Alert the newcomer when a settlement takes the account below zero (see `DECISIONS.md`).
- Add authentication, multiple accounts and pagination.

## Use of AI

I used Claude Code to write the code. I gave it what to build and how:

- the rules to follow: keep it simple, write tests first, clean structure;
- the architecture: FastAPI with separate layers (routes, validation, business rules, database);
- the database design: two tables, amounts in cents, a computed balance, and constraints
  in the database (`UNIQUE (reference, type)`, `CHECK`, foreign key);
- the ACID transactions: the check-then-insert must be atomic, with the write lock taken
  before reading the balance (`BEGIN IMMEDIATE`), and a single read transaction for the account.

Claude Code then wrote the code, tests and screen following these choices, step by step.

How I checked the result:

- Test-first: each test was written and seen failing before the code that makes it pass.
- I read the code, can explain every line, and changed what I did not agree with.
- I ran the app and went through the flows from the brief by hand in the browser: money in,
  pending, settled, a refused payment, a duplicate and a settlement above the available balance.
