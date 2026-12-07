"""Savings plan: the mode that sets the shares of the business, cushion and
life budgets by itself — fixed presets, or a goal measured against the
cushion budget's envelope account. Shares are of what the fixed budgets
leave (see test_budgets.py for that base)."""
from datetime import date
from decimal import Decimal

import pytest
from httpx import AsyncClient

from app.services.savings_plan_service import compute_shares
from tests.helpers import money, txn_payload

TODAY = date(2026, 3, 10)


def _shares(mode, *, goal="10000", goal_date=None, saved="0", base="10000"):
    return compute_shares(
        mode,
        goal_amount=Decimal(goal) if goal is not None else None,
        goal_date=goal_date,
        saved=Decimal(saved),
        base=Decimal(base),
        today=TODAY,
    )


# --- compute_shares: (business, cushion, life) ---------------------------


def test_manual_mode_sets_no_shares():
    assert _shares("manual") is None


@pytest.mark.parametrize("mode,expected", [("no_cushion", (35, 45, 20)), ("has_cushion", (40, 25, 35))])
def test_presets(mode, expected):
    assert _shares(mode) == expected


@pytest.mark.parametrize(
    "saved,expected",
    [("0", (35, 45, 20)), ("5000", (38, 35, 27)), ("10000", (40, 25, 35)), ("15000", (40, 25, 35))],
)
def test_goal_without_date_moves_from_no_cushion_to_has_cushion(saved, expected):
    assert _shares("goal", saved=saved) == expected


def test_goal_without_date_treats_negative_balance_as_nothing_saved():
    assert _shares("goal", saved="-300") == (35, 45, 20)


def test_goal_with_date_saves_what_the_deadline_needs():
    # 12000 left over March..June = 4 months -> 3000 a month = 30% of 10000.
    shares = _shares("goal", goal="12000", goal_date=date(2026, 6, 1))
    assert shares == (37, 30, 33)


def test_goal_with_date_rounds_the_cushion_share_up():
    # 2501 due this month = 25.01% of 10000 -> 26.
    assert _shares("goal", goal="2501", goal_date=date(2026, 3, 31))[1] == 26


def test_goal_with_date_never_below_has_cushion_share():
    assert _shares("goal", goal="1000", goal_date=date(2026, 12, 1)) == (40, 25, 35)


def test_goal_with_date_never_above_sixty():
    shares = _shares("goal", goal="50000", goal_date=date(2026, 4, 1))
    assert shares[1] == 60
    assert sum(shares) == 100


def test_goal_with_past_date_counts_one_month():
    assert _shares("goal", goal="5000", goal_date=date(2025, 1, 1))[1] == 50


def test_goal_with_date_and_nothing_to_share_takes_the_cap():
    assert _shares("goal", goal="5000", goal_date=date(2026, 6, 1), base="0")[1] == 60


def test_reached_goal_with_date_falls_back_to_has_cushion():
    assert _shares("goal", goal="5000", goal_date=date(2026, 6, 1), saved="5000") == (40, 25, 35)


# --- API ------------------------------------------------------------------


async def _set_income(client: AsyncClient, value):
    resp = await client.patch("/settings", json={"monthly_income": value})
    assert resp.status_code == 200, resp.text


async def _budget(client: AsyncClient, category_id: int, **fields) -> int:
    resp = await client.post("/budgets", json={"category_id": category_id, **fields})
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


async def _limits(client: AsyncClient) -> dict[str, Decimal]:
    return {b["category_name"]: money(b["monthly_limit"]) for b in (await client.get("/budgets")).json()}


async def _account(client: AsyncClient, name: str) -> int:
    resp = await client.post("/accounts", json={"name": name, "type": "savings", "currency": "USD"})
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


async def _roles(client: AsyncClient, categories, *, cushion_account=None) -> dict[str, int]:
    """Income 10000, one fixed budget of 2000 (base 8000), and three fixed
    budgets the plan will turn into shares."""
    await _set_income(client, "10000.00")
    await _budget(client, categories["Housing & Utilities"]["id"], monthly_limit="2000.00")
    return {
        "business_budget_id": await _budget(client, categories["Shopping"]["id"], monthly_limit="100.00"),
        "cushion_budget_id": await _budget(
            client, categories["Entertainment"]["id"], monthly_limit="100.00", account_id=cushion_account
        ),
        "life_budget_id": await _budget(client, categories["Groceries"]["id"], monthly_limit="100.00"),
    }


async def test_plan_defaults_to_manual(client: AsyncClient):
    resp = await client.get("/savings-plan")
    assert resp.status_code == 200
    assert resp.json()["mode"] == "manual"
    assert resp.json()["shares"] is None


async def test_preset_sets_role_budgets_shares_of_what_fixed_leave(client: AsyncClient, categories):
    roles = await _roles(client, categories)

    resp = await client.put("/savings-plan", json={"mode": "no_cushion", **roles})

    assert resp.status_code == 200, resp.text
    assert resp.json()["shares"] == {"business": 35, "cushion": 45, "life": 20}
    limits = await _limits(client)
    assert limits["Shopping"] == Decimal("2800.00")
    assert limits["Entertainment"] == Decimal("3600.00")
    assert limits["Groceries"] == Decimal("1600.00")
    assert limits["Housing & Utilities"] == Decimal("2000.00")


async def test_switching_back_to_manual_keeps_the_last_percents(client: AsyncClient, categories):
    roles = await _roles(client, categories)
    await client.put("/savings-plan", json={"mode": "has_cushion", **roles})

    resp = await client.put("/savings-plan", json={"mode": "manual", **roles})

    assert resp.status_code == 200
    budget = next(b for b in (await client.get("/budgets")).json() if b["id"] == roles["cushion_budget_id"])
    assert money(budget["percent"]) == Decimal("25")
    # Manual again: the percent is editable.
    patched = await client.patch(f"/budgets/{roles['cushion_budget_id']}", json={"percent": "30"})
    assert patched.status_code == 200, patched.text


async def test_plan_needs_income(client: AsyncClient, categories):
    ids = [await _budget(client, categories[name]["id"], monthly_limit="10.00") for name in ("Shopping", "Groceries", "Entertainment")]
    resp = await client.put(
        "/savings-plan",
        json={"mode": "no_cushion", "business_budget_id": ids[0], "cushion_budget_id": ids[1], "life_budget_id": ids[2]},
    )
    assert resp.status_code == 400


async def test_plan_needs_three_different_roles(client: AsyncClient, categories):
    roles = await _roles(client, categories)

    missing = await client.put("/savings-plan", json={"mode": "no_cushion", "business_budget_id": roles["business_budget_id"]})
    same = await client.put("/savings-plan", json={"mode": "no_cushion", **roles, "life_budget_id": roles["business_budget_id"]})

    assert missing.status_code == 400
    assert same.status_code == 400


async def test_plan_rejects_someone_elses_budget(client: AsyncClient, categories):
    roles = await _roles(client, categories)
    resp = await client.put("/savings-plan", json={"mode": "no_cushion", **roles, "life_budget_id": 999999})
    assert resp.status_code == 404


async def test_goal_needs_amount_and_cushion_account(client: AsyncClient, categories):
    roles = await _roles(client, categories)

    no_amount = await client.put("/savings-plan", json={"mode": "goal", **roles})
    no_account = await client.put("/savings-plan", json={"mode": "goal", **roles, "goal_amount": "5000"})

    assert no_amount.status_code == 400
    assert no_account.status_code == 400


async def test_goal_follows_the_cushion_balance(client: AsyncClient, account_id, categories):
    cushion_account = await _account(client, "Envelope")
    roles = await _roles(client, categories, cushion_account=cushion_account)

    resp = await client.put("/savings-plan", json={"mode": "goal", **roles, "goal_amount": "4000"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["shares"] == {"business": 35, "cushion": 45, "life": 20}
    assert money(resp.json()["saved"]) == 0

    # Half the goal lands on the envelope: the status read re-derives the shares.
    await client.post(
        "/transactions",
        json=txn_payload(account_id, type="transfer", transfer_account_id=cushion_account, amount="2000.00"),
    )
    status = await client.get("/budgets/status", params={"year": 2026, "month": 1})
    by_id = {item["budget_id"]: item for item in status.json()["items"]}
    assert money(by_id[roles["cushion_budget_id"]]["percent_of_income"]) == Decimal("35")
    assert money(by_id[roles["cushion_budget_id"]]["monthly_limit"]) == Decimal("2800.00")

    plan = (await client.get("/savings-plan")).json()
    assert money(plan["saved"]) == Decimal("2000.00")
    assert plan["shares"] == {"business": 38, "cushion": 35, "life": 27}


async def test_goal_with_date_reports_the_monthly_need(client: AsyncClient, categories):
    cushion_account = await _account(client, "Envelope")
    roles = await _roles(client, categories, cushion_account=cushion_account)
    today = date.today()
    # The deadline's month is the next one: two months, this one included.
    next_month = date(today.year + (today.month == 12), today.month % 12 + 1, 1)

    resp = await client.put(
        "/savings-plan",
        json={"mode": "goal", **roles, "goal_amount": "6000", "goal_date": next_month.isoformat()},
    )

    assert resp.status_code == 200, resp.text
    assert money(resp.json()["monthly_to_cushion"]) == Decimal("3000.00")
    # 3000 of the 8000 base = 37.5% -> 38.
    assert resp.json()["shares"]["cushion"] == 38


async def test_role_budget_share_is_locked_while_a_plan_runs(client: AsyncClient, categories):
    roles = await _roles(client, categories)
    await client.put("/savings-plan", json={"mode": "no_cushion", **roles})

    percent = await client.patch(f"/budgets/{roles['life_budget_id']}", json={"percent": "50"})
    fixed = await client.patch(f"/budgets/{roles['life_budget_id']}", json={"monthly_limit": "500.00"})

    assert percent.status_code == 400
    assert fixed.status_code == 400


async def test_role_budget_account_stays_editable_while_a_plan_runs(client: AsyncClient, categories):
    roles = await _roles(client, categories)
    await client.put("/savings-plan", json={"mode": "no_cushion", **roles})
    envelope = await _account(client, "Envelope")

    resp = await client.patch(f"/budgets/{roles['life_budget_id']}", json={"account_id": envelope})

    assert resp.status_code == 200, resp.text


async def test_fixed_budget_change_redistributes_plan_shares(client: AsyncClient, categories):
    roles = await _roles(client, categories)
    await client.put("/savings-plan", json={"mode": "no_cushion", **roles})

    await _budget(client, categories["Transportation"]["id"], monthly_limit="2000.00")

    # Base 8000 -> 6000.
    assert (await _limits(client))["Entertainment"] == Decimal("2700.00")


async def test_deleting_a_role_budget_leaves_the_plan_idle(client: AsyncClient, categories):
    roles = await _roles(client, categories)
    await client.put("/savings-plan", json={"mode": "no_cushion", **roles})

    deleted = await client.delete(f"/budgets/{roles['life_budget_id']}")
    await _set_income(client, "20000.00")

    assert deleted.status_code == 204
    plan = (await client.get("/savings-plan")).json()
    assert plan["life_budget_id"] is None
    assert plan["shares"] is None
    # The remaining percent budgets still follow the income with their last shares.
    assert (await _limits(client))["Shopping"] == Decimal("6300.00")
    assert (await client.get("/budgets/status")).status_code == 200


async def test_plan_is_per_user(client: AsyncClient, categories):
    from tests.helpers import auth_headers, register_user

    roles = await _roles(client, categories)
    await client.put("/savings-plan", json={"mode": "no_cushion", **roles})

    other = await register_user(client, "other@example.com")
    resp = await client.get("/savings-plan", headers=auth_headers(other["access_token"]))

    assert resp.json()["mode"] == "manual"
    assert resp.json()["business_budget_id"] is None
