"""«Оборот» statistics: overview, per-product results, monthly report and
forecast. Made-up names and amounts only."""
from tests.helpers import money, txn_payload


async def _setup(client) -> int:
    resp = await client.post("/accounts", json={"name": "Business", "type": "checking", "currency": "USD"})
    account_id = resp.json()["id"]
    await client.put("/turnover/settings", json={"business_account_id": account_id})
    return account_id


async def _product(client) -> int:
    return (await client.post("/turnover/products", json={"name": "Widget", "code_prefix": "WID"})).json()["id"]


async def _purchase(client, product_id: int, code: str, **fields) -> dict:
    payload = {"product_id": product_id, "unit_code": code, "cost": "1000", "status": "in_transit"}
    payload.update(fields)
    resp = await client.post("/turnover/purchases", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _sell(client, purchase_id: int, date: str, price: str) -> None:
    resp = await client.post("/turnover/sales", json={"purchase_id": purchase_id, "sale_date": date, "price": price})
    assert resp.status_code == 201, resp.text


async def test_overview_capital_is_balance_plus_inventory(client):
    account_id = await _setup(client)
    product = await _product(client)
    await client.post("/transactions", json=txn_payload(account_id, type="income", amount="5000", date="2026-11-01"))
    await _purchase(client, product, "WID-001", paid_date="2026-11-07")

    body = (await client.get("/turnover/overview", params={"as_of": "2026-12-05"})).json()
    assert money(body["money"]) == money("4000")
    assert money(body["in_transit_value"]) == money("1000")
    assert money(body["capital"]) == money("5000")
    assert money(body["goal_progress"]) == money("0.05")
    assert body["in_transit"] == 1


async def test_lost_unit_counts_as_loss_minus_compensation(client):
    await _setup(client)
    product = await _product(client)
    await _purchase(
        client,
        product,
        "WID-001",
        cost="3000",
        status="lost",
        paid_earlier=True,
        write_off_date="2026-11-30",
        refund_amount="1000",
        refund_date="2026-12-01",
    )
    body = (await client.get("/turnover/overview", params={"as_of": "2026-12-05"})).json()
    assert body["lost_count"] == 1
    assert money(body["lost_cost"]) == money("3000")
    assert money(body["compensations"]) == money("1000")
    assert money(body["net_loss"]) == money("-2000")
    assert money(body["net_profit"]) == money("-2000")


async def test_overview_warns_without_business_account(client):
    body = (await client.get("/turnover/overview", params={"as_of": "2026-12-05"})).json()
    assert "no_business_account" in body["warnings"]


async def test_overview_warns_lost_without_date(client):
    await _setup(client)
    product = await _product(client)
    await _purchase(client, product, "WID-001", status="lost", paid_earlier=True)
    body = (await client.get("/turnover/overview", params={"as_of": "2026-12-05"})).json()
    assert "lost_without_date" in body["warnings"]


async def test_product_stats_counts(client):
    await _setup(client)
    product = await _product(client)
    sold = await _purchase(client, product, "WID-001", paid_date="2026-11-07")
    await _purchase(client, product, "WID-002", paid_date="2026-11-08", status="in_stock")
    await _sell(client, sold["id"], "2026-12-01", "1700")

    stats = (await client.get("/turnover/products")).json()[0]
    assert (stats["bought"], stats["sold"], stats["in_stock"], stats["in_transit"]) == (2, 1, 1, 0)
    assert money(stats["revenue"]) == money("1700")
    assert money(stats["profit"]) == money("700")
    assert money(stats["stock_value"]) == money("1000")
    assert stats["next_unit_code"] == "WID-003"


async def test_monthly_rows_book_sale_in_sale_month(client):
    await _setup(client)
    product = await _product(client)
    purchase = await _purchase(client, product, "WID-001", paid_date="2026-11-07", delivery_cost="100")
    await _sell(client, purchase["id"], "2026-12-02", "1500")

    rows = (await client.get("/turnover/monthly", params={"as_of": "2026-12-31"})).json()
    assert [r["month"] for r in rows] == ["2026-11-01", "2026-12-01"]
    nov, dec = rows
    assert (nov["bought_count"], money(nov["bought_sum"]), money(nov["delivery_sum"])) == (1, money("1000"), money("100"))
    assert money(nov["capital_end"]) == money("0")  # −1100 money + 1100 stock
    assert (dec["sold_count"], money(dec["revenue"]), money(dec["cogs"])) == (1, money("1500"), money("1100"))
    assert money(dec["net_profit"]) == money("400")
    assert money(dec["capital_end"]) == money("400")


async def test_forecast_reaches_goal_and_orders_scenarios(client):
    await client.put(
        "/turnover/settings",
        json={
            "capital_goal": "10000",
            "forecast_unit_cost": "1000",
            "forecast_sale_price": "1500",
            "forecast_delay_months": 1,
            "forecast_monthly_topup": "1000",
        },
    )
    scenarios = (await client.get("/turnover/forecast", params={"as_of": "2026-12-05"})).json()
    assert [s["sales_per_month"] for s in scenarios] == [1, 2, 3]
    months = [s["months_to_goal"] for s in scenarios]
    assert all(m is not None for m in months)
    assert months[2] <= months[1] <= months[0]
    assert scenarios[0]["reach_month"] is not None


async def test_profit_split_uses_selected_profile(client):
    account_id = await _setup(client)
    keep = (await client.post("/accounts", json={"name": "Keep", "type": "savings", "currency": "USD"})).json()["id"]
    profile = (
        await client.post(
            "/allocation/profiles",
            json={
                "name": "Profit",
                "kind": "percent",
                "rules": [{"account_id": keep, "percent": "65"}, {"account_id": account_id, "percent": "35"}],
            },
        )
    ).json()
    await client.put("/turnover/settings", json={"profit_profile_id": profile["id"]})
    product = await _product(client)
    purchase = await _purchase(client, product, "WID-001", paid_date="2026-11-07")
    await _sell(client, purchase["id"], "2026-12-02", "2000")

    split = (await client.get("/turnover/overview", params={"as_of": "2026-12-05"})).json()["profit_split"]
    assert [(s["account_name"], money(s["amount"])) for s in split] == [("Keep", money("650")), ("Business", money("350"))]
