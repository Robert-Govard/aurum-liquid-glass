"""Budgets: category-kind restriction, one-budget-per-category, and the
spent/remaining/over-budget math behind the Budget page's progress bars.
"""
from decimal import Decimal

from httpx import AsyncClient

from tests.helpers import auth_headers, money, register_user, txn_payload


async def test_budget_rejects_income_category(client: AsyncClient, categories):
    resp = await client.post(
        "/budgets", json={"category_id": categories["Salary"]["id"], "monthly_limit": "500.00"}
    )
    assert resp.status_code == 400


async def test_budget_rejects_duplicate_category(client: AsyncClient, categories):
    category_id = categories["Groceries"]["id"]
    first = await client.post("/budgets", json={"category_id": category_id, "monthly_limit": "300.00"})
    assert first.status_code == 201

    second = await client.post("/budgets", json={"category_id": category_id, "monthly_limit": "400.00"})
    assert second.status_code == 400


async def test_status_reports_spent_remaining_and_over_budget(client: AsyncClient, account_id, categories):
    category_id = categories["Groceries"]["id"]
    await client.post("/budgets", json={"category_id": category_id, "monthly_limit": "100.00"})

    for amount in ["60.00", "60.00"]:  # 120.00 total, over a 100.00 limit
        await client.post(
            "/transactions",
            json=txn_payload(account_id, amount=amount, category_id=category_id, date="2026-08-10"),
        )

    resp = await client.get("/budgets/status", params={"year": 2026, "month": 8})
    item = resp.json()["items"][0]
    assert money(item["spent"]) == Decimal("120.00")
    assert money(item["remaining"]) == Decimal("-20.00")
    assert item["percent"] == 120.0
    assert item["is_over_budget"] is True


async def test_status_only_counts_the_selected_month(client: AsyncClient, account_id, categories):
    category_id = categories["Groceries"]["id"]
    await client.post("/budgets", json={"category_id": category_id, "monthly_limit": "100.00"})
    await client.post(
        "/transactions", json=txn_payload(account_id, amount="90.00", category_id=category_id, date="2026-07-15")
    )

    resp = await client.get("/budgets/status", params={"year": 2026, "month": 8})
    item = resp.json()["items"][0]
    assert money(item["spent"]) == 0
    assert item["is_over_budget"] is False


async def test_status_is_empty_list_when_no_budgets_exist(client: AsyncClient):
    resp = await client.get("/budgets/status", params={"year": 2026, "month": 8})
    assert resp.json()["items"] == []


async def test_update_budget_changes_the_limit(client: AsyncClient, categories):
    category_id = categories["Groceries"]["id"]
    created = await client.post("/budgets", json={"category_id": category_id, "monthly_limit": "100.00"})
    budget_id = created.json()["id"]

    resp = await client.patch(f"/budgets/{budget_id}", json={"monthly_limit": "250.00"})
    assert resp.status_code == 200
    assert money(resp.json()["monthly_limit"]) == Decimal("250.00")


async def test_delete_budget_removes_it_from_status(client: AsyncClient, account_id, categories):
    category_id = categories["Groceries"]["id"]
    created = await client.post("/budgets", json={"category_id": category_id, "monthly_limit": "100.00"})
    budget_id = created.json()["id"]

    delete_resp = await client.delete(f"/budgets/{budget_id}")
    assert delete_resp.status_code == 204

    status = await client.get("/budgets/status", params={"year": 2026, "month": 8})
    assert status.json()["items"] == []


async def _subcategory(client: AsyncClient, parent_id: int, name: str = "Rent") -> int:
    resp = await client.post(
        "/categories",
        json={"name": name, "kind": "expense", "color": "#7a869a", "parent_id": parent_id},
    )
    return resp.json()["id"]


async def test_budget_on_a_parent_category_counts_spending_in_its_subcategories(
    client: AsyncClient, account_id, categories
):
    """The Dashboard breakdown and the category report both roll a
    subcategory's spending up into its parent (coalesce(parent_id, id)). A
    budget set on the parent has to agree with them, or the same month reads
    as 900 spent on one screen and 0 on the other."""
    parent_id = categories["Housing & Utilities"]["id"]
    child_id = await _subcategory(client, parent_id)
    await client.post("/budgets", json={"category_id": parent_id, "monthly_limit": "1000.00"})
    await client.post(
        "/transactions", json=txn_payload(account_id, category_id=child_id, amount="900.00", date="2026-03-10")
    )

    status = (await client.get("/budgets/status?year=2026&month=3")).json()["items"][0]
    dashboard = (await client.get("/dashboard/summary?year=2026&month=3")).json()

    assert money(status["spent"]) == money("900.00")
    assert money(status["remaining"]) == money("100.00")
    # The two screens must show the same number for the same category.
    parent_slice = next(s for s in dashboard["spending_by_category"] if s["category_id"] == parent_id)
    assert money(parent_slice["amount"]) == money(status["spent"])


async def test_a_subcategory_keeps_its_own_budget_separate(client: AsyncClient, account_id, categories):
    """Rolling children into a parent's budget must not swallow a budget set
    on the child itself — both bars track the same spending, each against its
    own limit."""
    parent_id = categories["Housing & Utilities"]["id"]
    child_id = await _subcategory(client, parent_id)
    await client.post("/budgets", json={"category_id": parent_id, "monthly_limit": "1000.00"})
    await client.post("/budgets", json={"category_id": child_id, "monthly_limit": "800.00"})
    await client.post(
        "/transactions", json=txn_payload(account_id, category_id=child_id, amount="900.00", date="2026-03-10")
    )

    items = {item["category_id"]: item for item in (await client.get("/budgets/status?year=2026&month=3")).json()["items"]}

    assert money(items[child_id]["spent"]) == money("900.00")
    assert items[child_id]["is_over_budget"] is True
    assert money(items[parent_id]["spent"]) == money("900.00")
    assert items[parent_id]["is_over_budget"] is False


async def test_budget_status_counts_a_split_transactions_share(client: AsyncClient, account_id, categories):
    """A receipt split between Groceries and one of its own subcategories
    (Sweets) must count each line toward the right budget: the full 100.00
    rolls up into the Groceries budget, but only the 30.00 Sweets line
    counts toward a budget set on Sweets itself."""
    groceries = categories["Groceries"]["id"]
    sweets_resp = await client.post(
        "/categories", json={"name": "Sweets", "kind": "expense", "color": "#7a869a", "parent_id": groceries}
    )
    sweets = sweets_resp.json()["id"]
    await client.post("/budgets", json={"category_id": groceries, "monthly_limit": "100.00"})
    await client.post("/budgets", json={"category_id": sweets, "monthly_limit": "50.00"})
    await client.post(
        "/transactions",
        json=txn_payload(
            account_id,
            amount="100.00",
            category_id=None,
            date="2026-08-10",
            splits=[
                {"category_id": groceries, "amount": "70.00"},
                {"category_id": sweets, "amount": "30.00"},
            ],
        ),
    )

    resp = await client.get("/budgets/status", params={"year": 2026, "month": 8})
    items = {item["category_id"]: item for item in resp.json()["items"]}
    assert money(items[groceries]["spent"]) == Decimal("100.00")
    assert money(items[sweets]["spent"]) == Decimal("30.00")


async def test_user_a_cannot_see_user_bs_budget(client, categories):
    b_tokens = await register_user(client, "budgetb@example.com")
    b_categories = (await client.get("/categories", headers=auth_headers(b_tokens["access_token"]))).json()
    b_groceries = next(c["id"] for c in b_categories if c["name"] == "Groceries")

    await client.post(
        "/budgets",
        json={"category_id": b_groceries, "monthly_limit": "500.00"},
        headers=auth_headers(b_tokens["access_token"]),
    )

    a_budgets = (await client.get("/budgets")).json()
    assert a_budgets == []


async def test_user_a_cannot_update_user_bs_budget(client):
    b_tokens = await register_user(client, "budgetb2@example.com")
    b_categories = (await client.get("/categories", headers=auth_headers(b_tokens["access_token"]))).json()
    b_groceries = next(c["id"] for c in b_categories if c["name"] == "Groceries")
    b_budget = (
        await client.post(
            "/budgets",
            json={"category_id": b_groceries, "monthly_limit": "500.00"},
            headers=auth_headers(b_tokens["access_token"]),
        )
    ).json()

    resp = await client.patch(f"/budgets/{b_budget['id']}", json={"monthly_limit": "1.00"})
    assert resp.status_code == 404


async def test_user_a_and_b_can_each_budget_their_own_groceries_category(client):
    """Budget.category_id is globally unique (one budget per category
    row), and each user has their own Groceries category row after the
    per-user seeding change — so this must not collide."""
    b_tokens = await register_user(client, "budgetb3@example.com")
    a_categories = (await client.get("/categories")).json()
    a_groceries = next(c["id"] for c in a_categories if c["name"] == "Groceries")
    b_categories = (await client.get("/categories", headers=auth_headers(b_tokens["access_token"]))).json()
    b_groceries = next(c["id"] for c in b_categories if c["name"] == "Groceries")

    a_resp = await client.post("/budgets", json={"category_id": a_groceries, "monthly_limit": "300.00"})
    b_resp = await client.post(
        "/budgets",
        json={"category_id": b_groceries, "monthly_limit": "400.00"},
        headers=auth_headers(b_tokens["access_token"]),
    )
    assert a_resp.status_code == 201
    assert b_resp.status_code == 201


# --- Envelope budgets: a budget linked to an account fills from its balance ---


async def _envelope(client: AsyncClient, name: str = "Envelope") -> int:
    resp = await client.post("/accounts", json={"name": name, "type": "savings", "currency": "USD"})
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


async def _fund(client: AsyncClient, source: int, envelope: int, amount: str, date: str) -> None:
    resp = await client.post(
        "/transactions",
        json=txn_payload(source, type="transfer", transfer_account_id=envelope, amount=amount, date=date),
    )
    assert resp.status_code == 201, resp.text


async def test_budget_linked_to_an_account_reports_its_balance(client: AsyncClient, account_id, categories):
    """Money moved into an envelope account by a transfer is not an expense,
    so the spent bar alone stays empty. A linked budget reports the
    account's balance, which the page fills the bar from."""
    envelope = await _envelope(client)
    await _fund(client, account_id, envelope, "300.00", "2026-08-05")
    category_id = categories["Groceries"]["id"]
    created = await client.post(
        "/budgets", json={"category_id": category_id, "monthly_limit": "1000.00", "account_id": envelope}
    )
    assert created.status_code == 201, created.text
    assert (created.json()["account_id"], created.json()["account_name"]) == (envelope, "Envelope")

    item = (await client.get("/budgets/status", params={"year": 2026, "month": 8})).json()["items"][0]
    assert (item["account_id"], item["account_name"]) == (envelope, "Envelope")
    assert money(item["account_balance"]) == Decimal("300.00")
    # Spending keeps its own meaning, so the over-budget alert is unchanged.
    assert money(item["spent"]) == 0
    assert item["is_over_budget"] is False


async def test_linked_balance_is_taken_at_the_end_of_the_viewed_month(client: AsyncClient, account_id, categories):
    envelope = await _envelope(client)
    await _fund(client, account_id, envelope, "300.00", "2026-08-05")
    await _fund(client, account_id, envelope, "200.00", "2026-09-03")
    await client.post(
        "/transactions",
        json=txn_payload(envelope, amount="50.00", category_id=categories["Groceries"]["id"], date="2026-08-20"),
    )
    await client.post(
        "/budgets",
        json={"category_id": categories["Groceries"]["id"], "monthly_limit": "1000.00", "account_id": envelope},
    )

    august = (await client.get("/budgets/status", params={"year": 2026, "month": 8})).json()["items"][0]
    september = (await client.get("/budgets/status", params={"year": 2026, "month": 9})).json()["items"][0]
    assert money(august["account_balance"]) == Decimal("250.00")
    assert money(september["account_balance"]) == Decimal("450.00")


async def test_unlinked_budget_has_no_account_balance(client: AsyncClient, categories):
    await client.post("/budgets", json={"category_id": categories["Groceries"]["id"], "monthly_limit": "100.00"})
    item = (await client.get("/budgets/status", params={"year": 2026, "month": 8})).json()["items"][0]
    assert (item["account_id"], item["account_name"], item["account_balance"]) == (None, None, None)


async def test_patch_links_and_unlinks_an_account_and_keeps_it_when_omitted(client: AsyncClient, categories):
    envelope = await _envelope(client)
    budget_id = (
        await client.post("/budgets", json={"category_id": categories["Groceries"]["id"], "monthly_limit": "100.00"})
    ).json()["id"]

    linked = await client.patch(f"/budgets/{budget_id}", json={"monthly_limit": "100.00", "account_id": envelope})
    assert linked.json()["account_id"] == envelope
    # Changing only the limit must not drop the link.
    kept = await client.patch(f"/budgets/{budget_id}", json={"monthly_limit": "150.00"})
    assert kept.json()["account_id"] == envelope
    unlinked = await client.patch(f"/budgets/{budget_id}", json={"monthly_limit": "150.00", "account_id": None})
    assert unlinked.json()["account_id"] is None


async def test_budget_cannot_link_another_users_account(client: AsyncClient, categories):
    b_tokens = await register_user(client, "budgetacc@example.com")
    b_account = (
        await client.post(
            "/accounts",
            json={"name": "B", "type": "checking", "currency": "USD"},
            headers=auth_headers(b_tokens["access_token"]),
        )
    ).json()["id"]

    created = await client.post(
        "/budgets", json={"category_id": categories["Groceries"]["id"], "monthly_limit": "100.00", "account_id": b_account}
    )
    assert created.status_code == 404
    budget_id = (
        await client.post("/budgets", json={"category_id": categories["Groceries"]["id"], "monthly_limit": "100.00"})
    ).json()["id"]
    patched = await client.patch(f"/budgets/{budget_id}", json={"monthly_limit": "100.00", "account_id": b_account})
    assert patched.status_code == 404


async def test_deleting_the_linked_account_keeps_the_budget(client: AsyncClient, categories):
    envelope = await _envelope(client)
    await client.post(
        "/budgets", json={"category_id": categories["Groceries"]["id"], "monthly_limit": "100.00", "account_id": envelope}
    )
    assert (await client.delete(f"/accounts/{envelope}")).status_code == 204

    budgets = (await client.get("/budgets")).json()
    assert len(budgets) == 1
    assert budgets[0]["account_id"] is None


# --- Income-based budgets: percent of AppSettings.monthly_income ---------------


async def _set_income(client: AsyncClient, value, headers=None):
    resp = await client.patch("/settings", json={"monthly_income": value}, headers=headers)
    assert resp.status_code == 200, resp.text
    return resp


async def test_percent_budget_limit_follows_income(client: AsyncClient, categories):
    await _set_income(client, "10000.00")
    created = await client.post("/budgets", json={"category_id": categories["Groceries"]["id"], "percent": "25"})
    assert created.status_code == 201, created.text
    assert money(created.json()["monthly_limit"]) == Decimal("2500.00")
    assert money(created.json()["percent"]) == Decimal("25")

    await _set_income(client, "30000.00")

    assert money((await client.get("/budgets")).json()[0]["monthly_limit"]) == Decimal("7500.00")


async def test_percent_budget_requires_income(client: AsyncClient, categories):
    resp = await client.post("/budgets", json={"category_id": categories["Groceries"]["id"], "percent": "10"})
    assert resp.status_code == 400


async def test_budget_requires_limit_or_percent(client: AsyncClient, categories):
    resp = await client.post("/budgets", json={"category_id": categories["Groceries"]["id"]})
    assert resp.status_code in (400, 422)


async def test_budget_percent_over_100_rejected(client: AsyncClient, categories):
    await _set_income(client, "1000.00")
    resp = await client.post("/budgets", json={"category_id": categories["Groceries"]["id"], "percent": "100.01"})
    assert resp.status_code == 422


async def test_percent_rounding(client: AsyncClient, categories):
    await _set_income(client, "10000.00")
    third = await client.post("/budgets", json={"category_id": categories["Groceries"]["id"], "percent": "33.33"})
    assert money(third.json()["monthly_limit"]) == Decimal("3333.00")

    await _set_income(client, "10001.00")
    half = await client.post("/budgets", json={"category_id": categories["Dining Out"]["id"], "percent": "50"})
    assert money(half.json()["monthly_limit"]) == Decimal("5000.50")


async def test_switch_percent_budget_to_fixed(client: AsyncClient, categories):
    await _set_income(client, "1000.00")
    budget_id = (
        await client.post("/budgets", json={"category_id": categories["Groceries"]["id"], "percent": "10"})
    ).json()["id"]

    patched = await client.patch(f"/budgets/{budget_id}", json={"percent": None, "monthly_limit": "500.00"})
    assert patched.status_code == 200, patched.text
    assert patched.json()["percent"] is None
    assert money(patched.json()["monthly_limit"]) == Decimal("500.00")

    await _set_income(client, "5000.00")
    assert money((await client.get("/budgets")).json()[0]["monthly_limit"]) == Decimal("500.00")


async def test_patch_percent_recomputes_limit(client: AsyncClient, categories):
    await _set_income(client, "2000.00")
    budget_id = (
        await client.post("/budgets", json={"category_id": categories["Groceries"]["id"], "monthly_limit": "100.00"})
    ).json()["id"]

    patched = await client.patch(f"/budgets/{budget_id}", json={"percent": "15"})

    assert patched.status_code == 200, patched.text
    assert money(patched.json()["monthly_limit"]) == Decimal("300.00")


async def test_clearing_income_keeps_last_limits(client: AsyncClient, categories):
    await _set_income(client, "10000.00")
    await client.post("/budgets", json={"category_id": categories["Groceries"]["id"], "percent": "10"})

    await _set_income(client, None)

    budget = (await client.get("/budgets")).json()[0]
    assert money(budget["monthly_limit"]) == Decimal("1000.00")
    assert money(budget["percent"]) == Decimal("10")
    status = await client.get("/budgets/status", params={"year": 2026, "month": 8})
    assert status.status_code == 200
    assert status.json()["monthly_income"] is None


async def test_status_reports_income_and_planned_total(client: AsyncClient, categories):
    await _set_income(client, "2000.00")
    await client.post("/budgets", json={"category_id": categories["Groceries"]["id"], "percent": "25"})
    await client.post("/budgets", json={"category_id": categories["Dining Out"]["id"], "monthly_limit": "1000.00"})

    body = (await client.get("/budgets/status", params={"year": 2026, "month": 8})).json()

    assert money(body["monthly_income"]) == Decimal("2000.00")
    # 25% of what the fixed 1000 leaves (1000) = 250; 1000 + 250.
    assert money(body["planned_total"]) == Decimal("1250.00")
    assert money(body["fixed_total"]) == Decimal("1000.00")
    assert money(body["percent_base"]) == Decimal("1000.00")
    by_name = {item["category_name"]: item for item in body["items"]}
    assert money(by_name["Groceries"]["percent_of_income"]) == Decimal("25")
    assert by_name["Dining Out"]["percent_of_income"] is None


async def test_income_change_does_not_touch_other_users(client: AsyncClient, categories):
    b_headers = auth_headers((await register_user(client, "incomeb@example.com"))["access_token"])
    b_categories = (await client.get("/categories", headers=b_headers)).json()
    b_groceries = next(c for c in b_categories if c["name"] == "Groceries")["id"]
    await _set_income(client, "1000.00", headers=b_headers)
    await client.post("/budgets", json={"category_id": b_groceries, "percent": "10"}, headers=b_headers)

    await _set_income(client, "99999.00")

    b_budget = (await client.get("/budgets", headers=b_headers)).json()[0]
    assert money(b_budget["monthly_limit"]) == Decimal("100.00")


# --- Percent budgets share what the fixed budgets leave of the income -------


async def _limits(client: AsyncClient) -> dict[str, Decimal]:
    return {b["category_name"]: money(b["monthly_limit"]) for b in (await client.get("/budgets")).json()}


async def test_percent_budgets_share_income_left_after_fixed(client: AsyncClient, categories):
    await _set_income(client, "10000.00")
    await client.post("/budgets", json={"category_id": categories["Dining Out"]["id"], "monthly_limit": "3000.00"})
    await client.post("/budgets", json={"category_id": categories["Transportation"]["id"], "monthly_limit": "1000.00"})

    created = await client.post("/budgets", json={"category_id": categories["Groceries"]["id"], "percent": "40"})

    assert created.status_code == 201, created.text
    # 10000 - 3000 - 1000 = 6000; 40% of it.
    assert money(created.json()["monthly_limit"]) == Decimal("2400.00")


async def test_fixed_budget_changes_redistribute_percent_budgets(client: AsyncClient, categories):
    await _set_income(client, "10000.00")
    await client.post("/budgets", json={"category_id": categories["Groceries"]["id"], "percent": "40"})
    assert (await _limits(client))["Groceries"] == Decimal("4000.00")

    # A new fixed budget shrinks what the percents share.
    dining = (
        await client.post("/budgets", json={"category_id": categories["Dining Out"]["id"], "monthly_limit": "2000.00"})
    ).json()["id"]
    assert (await _limits(client))["Groceries"] == Decimal("3200.00")

    # Changing its amount re-derives them again.
    await client.patch(f"/budgets/{dining}", json={"monthly_limit": "3000.00"})
    assert (await _limits(client))["Groceries"] == Decimal("2800.00")

    # A percent budget turned fixed leaves the share too.
    await client.post("/budgets", json={"category_id": categories["Transportation"]["id"], "percent": "10"})
    transport = next(b for b in (await client.get("/budgets")).json() if b["category_name"] == "Transportation")
    assert money(transport["monthly_limit"]) == Decimal("700.00")
    await client.patch(f"/budgets/{transport['id']}", json={"monthly_limit": "500.00"})
    assert (await _limits(client))["Groceries"] == Decimal("2600.00")

    # Deleting a fixed budget gives its amount back to the share.
    await client.delete(f"/budgets/{dining}")
    assert (await _limits(client))["Groceries"] == Decimal("3800.00")


async def test_income_change_shares_what_fixed_leave(client: AsyncClient, categories):
    await _set_income(client, "10000.00")
    await client.post("/budgets", json={"category_id": categories["Dining Out"]["id"], "monthly_limit": "4000.00"})
    await client.post("/budgets", json={"category_id": categories["Groceries"]["id"], "percent": "25"})

    await _set_income(client, "40000.00")

    limits = await _limits(client)
    assert limits["Dining Out"] == Decimal("4000.00")
    assert limits["Groceries"] == Decimal("9000.00")  # 25% of 36000


async def test_fixed_over_income_leaves_percent_budgets_at_zero(client: AsyncClient, categories):
    await _set_income(client, "1000.00")
    await client.post("/budgets", json={"category_id": categories["Dining Out"]["id"], "monthly_limit": "1500.00"})

    created = await client.post("/budgets", json={"category_id": categories["Groceries"]["id"], "percent": "50"})

    assert created.status_code == 201, created.text
    assert money(created.json()["monthly_limit"]) == Decimal("0")
    status = (await client.get("/budgets/status", params={"year": 2026, "month": 8})).json()
    assert money(status["percent_base"]) == Decimal("0")


async def test_fixed_budgets_without_income_do_not_recalc(client: AsyncClient, categories):
    await _set_income(client, "10000.00")
    await client.post("/budgets", json={"category_id": categories["Groceries"]["id"], "percent": "10"})
    await _set_income(client, None)

    await client.post("/budgets", json={"category_id": categories["Dining Out"]["id"], "monthly_limit": "5000.00"})

    assert (await _limits(client))["Groceries"] == Decimal("1000.00")
