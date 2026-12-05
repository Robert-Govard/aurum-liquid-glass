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


# --- Purchases --------------------------------------------------------------


async def _purchase(client, product_id: int, **overrides) -> dict:
    payload = {"product_id": product_id, "unit_code": "WID-001", "cost": "1000", "status": "paid"}
    payload.update(overrides)
    resp = await client.post("/turnover/purchases", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _turnover_transactions(client) -> list[dict]:
    items = (await client.get("/transactions", params={"page_size": 100})).json()["items"]
    return [t for t in items if t.get("turnover_source")]


async def _balance(client, account_id: int) -> object:
    accounts = (await client.get("/accounts")).json()
    return money(next(a["balance"] for a in accounts if a["id"] == account_id))


async def test_paid_purchase_creates_expense_on_business_account(client):
    account_id = await _setup_business(client)
    product = await _product(client)
    purchase = await _purchase(client, product["id"], paid_date="2026-11-07")

    assert purchase["payment_transaction_id"] is not None
    assert money(purchase["full_cost"]) == money("1000")
    txns = await _turnover_transactions(client)
    assert len(txns) == 1
    assert txns[0]["type"] == "expense"
    assert txns[0]["turnover_source"] == "purchase"
    assert txns[0]["date"] == "2026-11-07"
    assert txns[0]["account"]["id"] == account_id
    assert await _balance(client, account_id) == money("-1000")


async def test_adding_delivery_updates_same_transaction(client):
    await _setup_business(client)
    product = await _product(client)
    purchase = await _purchase(client, product["id"], paid_date="2026-11-07")

    patched = (await client.patch(f"/turnover/purchases/{purchase['id']}", json={"delivery_cost": "200"})).json()
    assert patched["payment_transaction_id"] == purchase["payment_transaction_id"]
    txns = await _turnover_transactions(client)
    assert len(txns) == 1
    assert money(txns[0]["amount"]) == money("1200")


async def test_paid_earlier_creates_no_transaction(client):
    await _setup_business(client)
    product = await _product(client)
    purchase = await _purchase(client, product["id"], paid_date="2026-11-07", paid_earlier=True)
    assert purchase["payment_transaction_id"] is None
    assert await _turnover_transactions(client) == []


async def test_switching_to_paid_earlier_removes_transaction(client):
    account_id = await _setup_business(client)
    product = await _product(client)
    purchase = await _purchase(client, product["id"], paid_date="2026-11-07")
    patched = (await client.patch(f"/turnover/purchases/{purchase['id']}", json={"paid_earlier": True})).json()
    assert patched["payment_transaction_id"] is None
    assert await _turnover_transactions(client) == []
    assert await _balance(client, account_id) == money("0")


async def test_clearing_paid_date_removes_transaction(client):
    await _setup_business(client)
    product = await _product(client)
    purchase = await _purchase(client, product["id"], paid_date="2026-11-07")
    patched = (await client.patch(f"/turnover/purchases/{purchase['id']}", json={"paid_date": None})).json()
    assert patched["payment_transaction_id"] is None
    assert await _turnover_transactions(client) == []


async def test_without_business_account_purchase_saves_without_money(client):
    product = await _product(client)
    purchase = await _purchase(client, product["id"], paid_date="2026-11-07")
    assert purchase["payment_transaction_id"] is None
    assert await _turnover_transactions(client) == []


async def test_refund_creates_income(client):
    await _setup_business(client)
    product = await _product(client)
    purchase = await _purchase(client, product["id"], paid_date="2026-11-07", status="lost", write_off_date="2026-11-30")
    patched = (
        await client.patch(
            f"/turnover/purchases/{purchase['id']}", json={"refund_amount": "300", "refund_date": "2026-12-01"}
        )
    ).json()
    assert patched["refund_transaction_id"] is not None
    refund = [t for t in await _turnover_transactions(client) if t["turnover_source"] == "refund"]
    assert len(refund) == 1
    assert refund[0]["type"] == "income"
    assert money(refund[0]["amount"]) == money("300")
    assert refund[0]["date"] == "2026-12-01"


async def test_delete_purchase_removes_its_transactions(client):
    account_id = await _setup_business(client)
    product = await _product(client)
    purchase = await _purchase(
        client, product["id"], paid_date="2026-11-07", status="lost", refund_amount="100", refund_date="2026-11-20"
    )
    assert (await client.delete(f"/turnover/purchases/{purchase['id']}")).status_code == 204
    assert await _turnover_transactions(client) == []
    assert await _balance(client, account_id) == money("0")
    assert (await client.get("/turnover/purchases")).json() == []


async def test_next_code_skips_codes_left_after_a_delete(client):
    await _setup_business(client)
    product = await _product(client)
    first = await _purchase(client, product["id"], unit_code="WID-001")
    await _purchase(client, product["id"], unit_code="WID-002")
    await client.delete(f"/turnover/purchases/{first['id']}")

    products = (await client.get("/turnover/products")).json()
    assert products[0]["next_unit_code"] == "WID-003"


async def test_duplicate_unit_code_race_is_409_not_500(client, monkeypatch):
    """Two saves racing past the pre-check: the DB unique index decides."""
    from app.services import turnover_service

    async def _skip_check(*args, **kwargs):
        return None

    await _setup_business(client)
    product = await _product(client)
    await _purchase(client, product["id"], unit_code="WID-001")
    monkeypatch.setattr(turnover_service, "_ensure_unit_code_free", _skip_check)
    resp = await client.post(
        "/turnover/purchases", json={"product_id": product["id"], "unit_code": "WID-001", "cost": "1"}
    )
    assert resp.status_code == 409


async def test_unit_code_unique_per_user(client):
    product = await _product(client)
    await _purchase(client, product["id"])
    resp = await client.post(
        "/turnover/purchases", json={"product_id": product["id"], "unit_code": "WID-001", "cost": "5"}
    )
    assert resp.status_code == 409


async def test_purchase_rejects_foreign_product(client):
    b_tokens = await register_user(client, "b3@example.com")
    b_product = (
        await client.post(
            "/turnover/products",
            json={"name": "Other", "code_prefix": "OTH"},
            headers=auth_headers(b_tokens["access_token"]),
        )
    ).json()
    resp = await client.post("/turnover/purchases", json={"product_id": b_product["id"], "unit_code": "X-1", "cost": "1"})
    assert resp.status_code == 404


# --- Sales ------------------------------------------------------------------


async def _sale(client, purchase_id: int, **overrides):
    payload = {"purchase_id": purchase_id, "sale_date": "2026-12-01", "price": "1700", "commission": "100"}
    payload.update(overrides)
    return await client.post("/turnover/sales", json=payload)


async def _purchase_status(client, purchase_id: int) -> str:
    purchases = (await client.get("/turnover/purchases")).json()
    return next(p["status"] for p in purchases if p["id"] == purchase_id)


async def test_completed_sale_creates_income_and_costs_and_marks_sold(client):
    account_id = await _setup_business(client)
    product = await _product(client)
    purchase = await _purchase(client, product["id"], paid_date="2026-11-07", delivery_cost="200")

    resp = await _sale(client, purchase["id"])
    assert resp.status_code == 201, resp.text
    sale = resp.json()
    assert money(sale["revenue"]) == money("1700")
    assert money(sale["full_cost"]) == money("1200")
    assert money(sale["net_profit"]) == money("400")  # 1700 − 100 − 1200
    assert sale["unit_code"] == "WID-001"

    by_source = {t["turnover_source"]: t for t in await _turnover_transactions(client)}
    assert by_source["sale"]["type"] == "income"
    assert money(by_source["sale"]["amount"]) == money("1700")
    assert by_source["sale_costs"]["type"] == "expense"
    assert money(by_source["sale_costs"]["amount"]) == money("100")
    assert await _purchase_status(client, purchase["id"]) == "sold"
    assert await _balance(client, account_id) == money("400")


async def test_sale_returned_removes_income_keeps_costs_and_restocks(client):
    await _setup_business(client)
    product = await _product(client)
    purchase = await _purchase(client, product["id"], paid_date="2026-11-07")
    sale = (await _sale(client, purchase["id"])).json()

    patched = await client.patch(f"/turnover/sales/{sale['id']}", json={"status": "returned"})
    assert patched.status_code == 200
    assert money(patched.json()["net_profit"]) == money("-100")
    sources = sorted(t["turnover_source"] for t in await _turnover_transactions(client))
    assert sources == ["purchase", "sale_costs"]
    assert await _purchase_status(client, purchase["id"]) == "in_stock"


async def test_editing_a_returned_sale_keeps_a_resold_unit_sold(client):
    await _setup_business(client)
    product = await _product(client)
    purchase = await _purchase(client, product["id"], paid_date="2026-11-07")
    returned = (await _sale(client, purchase["id"], status="returned")).json()
    assert (await _sale(client, purchase["id"], sale_date="2026-12-03")).status_code == 201

    resp = await client.patch(f"/turnover/sales/{returned['id']}", json={"notes": "buyer changed mind"})
    assert resp.status_code == 200, resp.text
    assert await _purchase_status(client, purchase["id"]) == "sold"


async def test_status_of_a_sold_unit_cannot_be_changed_by_hand(client):
    await _setup_business(client)
    product = await _product(client)
    purchase = await _purchase(client, product["id"], paid_date="2026-11-07")
    assert (await _sale(client, purchase["id"])).status_code == 201

    resp = await client.patch(f"/turnover/purchases/{purchase['id']}", json={"status": "lost"})
    assert resp.status_code == 409
    assert await _purchase_status(client, purchase["id"]) == "sold"
    # Other fields of a sold purchase stay editable.
    resp = await client.patch(f"/turnover/purchases/{purchase['id']}", json={"notes": "ok", "status": "sold"})
    assert resp.status_code == 200, resp.text


async def test_second_completed_sale_of_same_unit_rejected(client):
    product = await _product(client)
    purchase = await _purchase(client, product["id"])
    assert (await _sale(client, purchase["id"])).status_code == 201
    assert (await _sale(client, purchase["id"])).status_code == 409


async def test_selling_lost_unit_rejected(client):
    product = await _product(client)
    purchase = await _purchase(client, product["id"], status="lost")
    assert (await _sale(client, purchase["id"])).status_code == 409


async def test_delete_sale_restocks_and_removes_transactions(client):
    await _setup_business(client)
    product = await _product(client)
    purchase = await _purchase(client, product["id"], paid_date="2026-11-07")
    sale = (await _sale(client, purchase["id"])).json()

    assert (await client.delete(f"/turnover/sales/{sale['id']}")).status_code == 204
    sources = [t["turnover_source"] for t in await _turnover_transactions(client)]
    assert sources == ["purchase"]
    assert await _purchase_status(client, purchase["id"]) == "in_stock"


# --- Locked transactions ------------------------------------------------------


async def _paid_purchase_txn(client) -> dict:
    await _setup_business(client)
    product = await _product(client)
    await _purchase(client, product["id"], paid_date="2026-11-07")
    return (await _turnover_transactions(client))[0]


async def test_turnover_transaction_amount_edit_is_409(client):
    txn = await _paid_purchase_txn(client)
    for change in ({"amount": "5"}, {"date": "2026-01-01"}, {"type": "income"}):
        resp = await client.patch(f"/transactions/{txn['id']}", json=change)
        assert resp.status_code == 409, change
        assert "Оборот" in resp.json()["detail"]
    other = await _account(client, "Other")
    assert (await client.patch(f"/transactions/{txn['id']}", json={"account_id": other})).status_code == 409


async def test_turnover_transaction_note_and_category_editable(client):
    txn = await _paid_purchase_txn(client)
    resp = await client.patch(f"/transactions/{txn['id']}", json={"notes": "checked"})
    assert resp.status_code == 200
    assert resp.json()["notes"] == "checked"


async def test_turnover_transaction_delete_is_409(client):
    txn = await _paid_purchase_txn(client)
    assert (await client.delete(f"/transactions/{txn['id']}")).status_code == 409


async def test_transaction_read_exposes_turnover_source(client):
    txn = await _paid_purchase_txn(client)
    assert txn["turnover_source"] == "purchase"


# --- Backup -------------------------------------------------------------------


async def test_backup_roundtrip_keeps_turnover_and_links(client):
    await _setup_business(client)
    product = await _product(client)
    purchase = await _purchase(client, product["id"], paid_date="2026-11-07")
    sale = (await _sale(client, purchase["id"])).json()

    payload = (await client.get("/backup/export")).json()
    assert len(payload["turnover_purchases"]) == 1
    resp = await client.post("/backup/import", json=payload)
    assert resp.status_code == 200, resp.text

    purchases = (await client.get("/turnover/purchases")).json()
    assert purchases[0]["payment_transaction_id"] == purchase["payment_transaction_id"]
    assert purchases[0]["status"] == "sold"
    sales = (await client.get("/turnover/sales")).json()
    assert sales[0]["income_transaction_id"] == sale["income_transaction_id"]
    sources = sorted(t["turnover_source"] for t in await _turnover_transactions(client))
    assert sources == ["purchase", "sale", "sale_costs"]
    settings = (await client.get("/turnover/settings")).json()
    assert settings["business_account_id"] is not None
    # Sequences moved past restored ids: a new product still saves.
    assert (await client.post("/turnover/products", json={"name": "Next", "code_prefix": "NXT"})).status_code == 201


async def test_old_backup_without_turnover_restores(client):
    payload = (await client.get("/backup/export")).json()
    for key in ("turnover_settings", "turnover_products", "turnover_purchases", "turnover_sales"):
        payload.pop(key, None)
    resp = await client.post("/backup/import", json=payload)
    assert resp.status_code == 200, resp.text
