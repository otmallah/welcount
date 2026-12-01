CREATE TABLE IF NOT EXISTS accounts (
    id          INTEGER PRIMARY KEY,
    currency    TEXT NOT NULL DEFAULT 'EUR',
    created_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE TABLE IF NOT EXISTS transactions (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id    INTEGER NOT NULL REFERENCES accounts (id),
    amount_cents  INTEGER NOT NULL CHECK (amount_cents <> 0),
    label         TEXT    NOT NULL,
    reference     TEXT    NOT NULL,
    type          TEXT    NOT NULL CHECK (type IN ('transfer', 'card_pending', 'card_settled')),
    received_at   TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    -- FR4: here we store only once the same message (reference + type)
    UNIQUE (account_id, reference, type)
);
