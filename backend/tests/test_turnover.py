"""«Оборот» (resale bookkeeping): settings, products, purchases, sales and
the business-account transactions they keep in sync. Made-up names only —
no real user data in tests (CLAUDE.md)."""
from tests.helpers import auth_headers, money, register_user


async def _account(client, name="Business", headers=None) -> int:
    resp = await client.post(
        "/accounts", json={"name": name, "type": "checking", "currency": "USD"}, headers=headers
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


async def _setup_business(client) -> int:
    account_id = await _account(client)
    resp = await client.put("/turnover/settings", json={"business_account_id": account_id})
    assert resp.status_code == 200, resp.text
    return account_id


async def _product(client, name="Widget", prefix="WID") -> dict:
    resp = await client.post("/turnover/products", json={"name": name, "code_prefix": prefix})
    assert resp.status_code == 201, resp.text
    return resp.json()


# --- Settings ---------------------------------------------------------------


async def test_settings_created_with_defaults(client):
    resp = await client.get("/turnover/settings")
    assert resp.status_code == 200
    body = resp.json()
    assert money(body["capital_goal"]) == money("100000")
    assert body["business_account_id"] is None
    assert body["forecast_delay_months"] == 1


async def test_saving_settings_creates_turnover_categories(client):
    account_id = await _account(client)
    first = (await client.put("/turnover/settings", json={"business_account_id": account_id})).json()
    for key in ("purchase_category_id", "sale_category_id", "sale_costs_category_id", "refund_category_id"):
        assert first[key] is not None

    await client.put("/turnover/settings", json={"capital_goal": "50000"})
    categories = (await client.get("/categories")).json()
    by_name = {}
    for c in categories:
        by_name.setdefault(c["name"], []).append(c["kind"])
    assert by_name["Закупка товара"] == ["expense"]
    assert by_name["Продажа товара"] == ["income"]
    assert by_name["Расходы на продажу"] == ["expense"]
    assert by_name["Возврат за товар"] == ["income"]


async def test_settings_reject_foreign_account(client):
    b_tokens = await register_user(client, "b@example.com")
    b_account = await _account(client, "B's", headers=auth_headers(b_tokens["access_token"]))
    resp = await client.put("/turnover/settings", json={"business_account_id": b_account})
    assert resp.status_code == 404


# --- Products ---------------------------------------------------------------


async def test_product_crud_and_next_code(client):
    product = await _product(client)
    assert product["next_unit_code"] == "WID-001"

    patched = await client.patch(f"/turnover/products/{product['id']}", json={"name": "Widget Pro"})
    assert patched.status_code == 200
    assert patched.json()["name"] == "Widget Pro"

    assert (await client.delete(f"/turnover/products/{product['id']}")).status_code == 204
    assert (await client.get("/turnover/products")).json() == []


async def test_duplicate_prefix_rejected(client):
    await _product(client)
    resp = await client.post("/turnover/products", json={"name": "Other", "code_prefix": "WID"})
    assert resp.status_code == 409


async def test_products_isolated_between_users(client):
    await _product(client)
    b_tokens = await register_user(client, "b2@example.com")
    listed = await client.get("/turnover/products", headers=auth_headers(b_tokens["access_token"]))
    assert listed.json() == []
