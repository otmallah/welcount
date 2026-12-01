# Decisions

## Q1: What happens if the settled amount is higher than the available balance?

**Chosen: accept the settlement and record it, even if the account goes below zero.**

Example: €60 in, a card payment of €50 is pending (€10 available), and it settles at €70.
The settlement is recorded and both figures become -€10, shown in red on the screen.

**Rejected: refuse the settlement, like any other payment out.**

**Why:** A settlement is not something we can refuse. 
It says that a card payment has already been processed:
    - the merchant has been paid. Refusing it would not bring back the money.
    - The €50 pending hold would stay instead of the real -€70.
    - So the screen would display money the newcomer doesn’t have.
    - That breaks the only thing the account has to protect: believing the figure they see. 

we can refuse (the "never below zero" rule) - new card payments and transfers out  (`card_pending`).

**In the code:** `record_transaction` in `app/accounts.py` skips the available-balance
check for `card_settled`. The test is `test_settled_amount_above_available_is_accepted`
in `tests/test_accounts.py`. A settlement must still match a pending card payment with the
same reference, otherwise it is refused (`test_settlement_without_a_pending_payment_is_refused`).

we can add an alert when the account goes negative, and a rule for how
the newcomer covers it (next money in pays it back first).
