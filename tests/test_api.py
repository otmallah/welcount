import pytest


def post(client, amount_cents, reference, type="transfer", label="label"):
    return client.post(
        "/transactions",
        json={"amount_cents": amount_cents, "label": label, "reference": reference, "type": type},
    )


def test_home_page_is_served(client):
    response = client.get("/")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "Available balance" in response.text


def test_new_account(client):
    response = client.get("/account")

    assert response.status_code == 200
    assert response.json() == {
        "currency": "EUR",
        "balance_cents": 0,
        "available_cents": 0,
        "transactions": [],
    }


def test_record_a_transaction(client):
    response = post(client, 100_000, "T1", label="Salary")

    assert response.status_code == 201
    body = response.json()
    assert body["amount_cents"] == 100_000
    assert body["label"] == "Salary"
    assert body["reference"] == "T1"
    assert body["type"] == "transfer"
    assert "received_at" in body


def test_account_shows_both_figures_and_newest_first(client):
    post(client, 100_000, "T1")
    post(client, -5_000, "C1", "card_pending")

    body = client.get("/account").json()

    assert body["balance_cents"] == 100_000
    assert body["available_cents"] == 95_000
    assert [t["reference"] for t in body["transactions"]] == ["C1", "T1"]


def test_refused_payment_returns_a_clear_error(client):
    post(client, 10_000, "T1")

    response = post(client, -20_000, "T2")

    assert response.status_code == 422
    assert response.json()["detail"] == (
        "Insufficient available balance: €100.00 available, payment of €200.00 refused."
    )
    assert client.get("/account").json()["balance_cents"] == 10_000


def test_settlement_without_a_pending_payment_returns_a_clear_error(client):
    post(client, 10_000, "T1")

    response = post(client, -5_000, "WED", "card_settled")

    assert response.status_code == 422
    assert response.json()["detail"] == "No pending card payment with reference WED."


def test_duplicate_returns_the_existing_transaction(client):
    first = post(client, 10_000, "T1")
    second = post(client, 10_000, "T1")

    assert second.status_code == 200
    assert second.json() == first.json()
    assert client.get("/account").json()["balance_cents"] == 10_000


@pytest.mark.parametrize(
    "payload",
    [
        {"amount_cents": 0, "label": "x", "reference": "T1", "type": "transfer"},
        {"amount_cents": 100, "label": "x", "reference": "T1", "type": "refund"},
        {"amount_cents": 100, "label": " ", "reference": "T1", "type": "transfer"},
        {"amount_cents": 100, "label": "x", "reference": "", "type": "transfer"},
        {"amount_cents": 500, "label": "x", "reference": "C1", "type": "card_pending"},
        {"amount_cents": 1.5, "label": "x", "reference": "T1", "type": "transfer"},
    ],
    ids=["zero", "unknown-type", "blank-label", "blank-reference", "positive-card", "float"],
)
def test_invalid_input_is_rejected(client, payload):
    response = client.post("/transactions", json=payload)

    assert response.status_code == 422
