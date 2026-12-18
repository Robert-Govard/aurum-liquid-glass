"""Quick entry: an expense from an iPhone shortcut with a personal key —
key lifecycle, amount/text parsing, category/account guessing from
history, and per-user isolation."""
from decimal import Decimal

import pytest
from fastapi import HTTPException

from app.services.quick_entry_service import parse_amount, split_text
from tests.helpers import auth_headers, money, register_user, txn_payload


async def _issue(client) -> str:
    resp = await client.post("/quick/token")
    assert resp.status_code == 201, resp.text
    token = resp.json()["token"]
    assert token.startswith("aq_")
    return token


def _key(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("350", "350.00"),
        ("350,5", "350.50"),
        ("1 079.08", "1079.08"),
        ("1 079,08", "1079.08"),
        ("350₽", "350.00"),
        ("350 руб", "350.00"),
        ("350р.", "350.00"),
    ],
)
def test_parse_amount_accepts_what_a_keyboard_produces(raw, expected):
    assert parse_amount(raw) == Decimal(expected)


@pytest.mark.parametrize("raw", ["", "abc", "0", "-5", "1e400"])
def test_parse_amount_rejects_garbage_and_non_positive(raw):
    with pytest.raises(HTTPException):
        parse_amount(raw)


def test_split_text_takes_the_trailing_number_as_the_amount():
    assert split_text("Магнит 350") == ("Магнит", "350")
    assert split_text("Кофе с собой 249,90 ₽") == ("Кофе с собой", "249,90")
    assert split_text("Продукты 1 079,08") == ("Продукты", "1 079,08")
    assert split_text("iPhone 15 1000") == ("iPhone 15", "1000")
    with pytest.raises(HTTPException):
        split_text("350")
    with pytest.raises(HTTPException):
        split_text("Магнит")


async def test_expense_needs_a_valid_key(client, account_id):
    no_key = await client.post("/quick/expense", json={"description": "x", "amount": "1"}, headers={"Authorization": ""})
    assert no_key.status_code == 401
    # A normal login token is not a quick-entry key.
    assert (await client.post("/quick/expense", json={"description": "x", "amount": "1"})).status_code == 401
    bad = await client.post("/quick/expense", json={"description": "x", "amount": "1"}, headers=_key("aq_nope"))
    assert bad.status_code == 401


async def test_status_reports_whether_a_key_exists(client):
    assert (await client.get("/quick/token")).json()["has_token"] is False
    await _issue(client)
    assert (await client.get("/quick/token")).json()["has_token"] is True


async def test_new_key_replaces_the_old_and_revoke_disables_it(client, account_id):
    old = await _issue(client)
    new = await _issue(client)
    body = {"description": "Кофе", "amount": "100"}
    assert (await client.post("/quick/expense", json=body, headers=_key(old))).status_code == 401
    assert (await client.post("/quick/expense", json=body, headers=_key(new))).status_code == 201

    assert (await client.delete("/quick/token")).status_code == 204
    assert (await client.post("/quick/expense", json=body, headers=_key(new))).status_code == 401


async def test_unknown_name_goes_to_the_checking_account_without_category(client, categories):
    savings = await client.post("/accounts", json={"name": "Копилка", "type": "savings", "currency": "USD"})
    checking = await client.post("/accounts", json={"name": "Карта", "type": "checking", "currency": "USD"})
    token = await _issue(client)

    resp = await client.post(
        "/quick/expense", json={"description": "Новое место", "amount": "250,50", "date": "2026-12-18"}, headers=_key(token)
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["account_id"] == checking.json()["id"] != savings.json()["id"]
    assert body["category_id"] is None
    assert money(body["amount"]) == Decimal("250.50")
    assert body["date"] == "2026-12-18"
    assert body["message"].startswith("Записано: Новое место — 250,50 $")

    listed = await client.get("/transactions", params={"search": "Новое место"})
    item = next(t for t in listed.json()["items"] if t["id"] == body["id"])
    assert item["type"] == "expense"


async def test_name_seen_before_reuses_its_category_and_account(client, categories):
    main = (await client.post("/accounts", json={"name": "Карта", "type": "checking", "currency": "USD"})).json()["id"]
    envelope = (await client.post("/accounts", json={"name": "Конверт", "type": "savings", "currency": "USD"})).json()["id"]
    groceries = categories["Groceries"]["id"]
    dining = categories["Dining Out"]["id"]
    await client.post("/transactions", json=txn_payload(main, description="магнит", category_id=dining, date="2026-11-01"))
    # The newest one wins.
    await client.post("/transactions", json=txn_payload(envelope, description="Магнит", category_id=groceries, date="2026-12-01"))
    token = await _issue(client)

    exact = await client.post("/quick/expense", json={"description": "МАГНИТ", "amount": "99"}, headers=_key(token))
    assert exact.json()["category_id"] == groceries
    assert exact.json()["account_id"] == envelope

    longer = await client.post("/quick/expense", json={"text": "Магнит у дома 120"}, headers=_key(token))
    assert longer.status_code == 201, longer.text
    assert longer.json()["description"] == "Магнит у дома"
    assert longer.json()["category_id"] == groceries


async def test_archived_account_from_history_falls_back(client, categories):
    main = (await client.post("/accounts", json={"name": "Карта", "type": "checking", "currency": "USD"})).json()["id"]
    old = (await client.post("/accounts", json={"name": "Старый", "type": "savings", "currency": "USD"})).json()["id"]
    await client.post("/transactions", json=txn_payload(old, description="Зал", category_id=categories["Groceries"]["id"]))
    await client.patch(f"/accounts/{old}", json={"is_archived": True})
    token = await _issue(client)

    resp = await client.post("/quick/expense", json={"description": "Зал", "amount": "10"}, headers=_key(token))
    assert resp.json()["account_id"] == main
    assert resp.json()["category_id"] == categories["Groceries"]["id"]


async def test_fallback_account_setting_is_used_and_must_be_owned(client):
    await client.post("/accounts", json={"name": "Карта", "type": "checking", "currency": "USD"})
    cash = (await client.post("/accounts", json={"name": "Наличные", "type": "cash", "currency": "USD"})).json()["id"]
    resp = await client.patch("/quick/settings", json={"quick_account_id": cash})
    assert resp.status_code == 200 and resp.json()["quick_account_id"] == cash
    token = await _issue(client)

    spent = await client.post("/quick/expense", json={"description": "Шаурма", "amount": "300"}, headers=_key(token))
    assert spent.json()["account_id"] == cash

    b_tokens = await register_user(client, "quickb@example.com")
    b_acc = await client.post(
        "/accounts", json={"name": "B", "type": "checking", "currency": "USD"}, headers=auth_headers(b_tokens["access_token"])
    )
    stolen = await client.patch("/quick/settings", json={"quick_account_id": b_acc.json()["id"]})
    assert stolen.status_code == 404


async def test_bad_input_is_a_400_with_a_readable_reason(client, account_id):
    token = await _issue(client)
    for body in ({"description": "", "amount": "10"}, {"description": "Кофе", "amount": "abc"}, {"text": "просто текст"}):
        resp = await client.post("/quick/expense", json=body, headers=_key(token))
        assert resp.status_code == 400, body
        assert resp.json()["detail"]


async def test_no_account_yet_is_a_400(client):
    token = await _issue(client)
    resp = await client.post("/quick/expense", json={"description": "Кофе", "amount": "10"}, headers=_key(token))
    assert resp.status_code == 400


async def test_keys_are_per_user(client, categories):
    a_acc = (await client.post("/accounts", json={"name": "A", "type": "checking", "currency": "USD"})).json()["id"]
    await client.post("/transactions", json=txn_payload(a_acc, description="Кофе", category_id=categories["Groceries"]["id"]))

    b_tokens = await register_user(client, "quickiso@example.com")
    b_headers = auth_headers(b_tokens["access_token"])
    b_acc = (await client.post("/accounts", json={"name": "B", "type": "checking", "currency": "USD"}, headers=b_headers)).json()["id"]
    b_key = (await client.post("/quick/token", headers=b_headers)).json()["token"]

    resp = await client.post("/quick/expense", json={"description": "Кофе", "amount": "5"}, headers=_key(b_key))
    assert resp.status_code == 201
    # B's expense lands on B's account and doesn't borrow A's history.
    assert resp.json()["account_id"] == b_acc
    assert resp.json()["category_id"] is None


async def test_options_put_the_last_same_name_pick_first(client, categories):
    main = (await client.post("/accounts", json={"name": "Карта", "type": "checking", "currency": "USD"})).json()["id"]
    envelope = (await client.post("/accounts", json={"name": "Конверт", "type": "savings", "currency": "USD"})).json()["id"]
    await client.post("/accounts", json={"name": "Старый", "type": "savings", "currency": "USD"})
    await client.post("/transactions", json=txn_payload(main, description="Такси", category_id=categories["Transportation"]["id"]))
    await client.post("/transactions", json=txn_payload(envelope, description="Магнит", category_id=categories["Groceries"]["id"]))
    token = await _issue(client)

    resp = await client.post("/quick/options", json={"description": "магнит"}, headers=_key(token))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    # Seeded names in Russian; the guess first, «Без категории» last.
    assert body["suggested_category"] == "Продукты" == body["categories"][0]
    assert body["categories"][-1] == "Без категории"
    assert "Транспорт" in body["categories"] and "Groceries" not in body["categories"]
    assert body["suggested_account"] == "Конверт" == body["accounts"][0]
    assert set(body["accounts"]) == {"Карта", "Конверт", "Старый"}

    new_name = (await client.post("/quick/options", json={"description": "Что-то новое"}, headers=_key(token))).json()
    assert new_name["suggested_category"] is None
    assert new_name["suggested_account"] == "Карта" == new_name["accounts"][0]

    assert (await client.post("/quick/options", json={}, headers=_key("aq_nope"))).status_code == 401


async def test_picked_labels_win_over_the_guess(client, categories):
    main = (await client.post("/accounts", json={"name": "Карта", "type": "checking", "currency": "USD"})).json()["id"]
    envelope = (await client.post("/accounts", json={"name": "Конверт", "type": "savings", "currency": "USD"})).json()["id"]
    await client.post("/transactions", json=txn_payload(main, description="Магнит", category_id=categories["Groceries"]["id"]))
    token = await _issue(client)

    resp = await client.post(
        "/quick/expense",
        json={"description": "Магнит", "amount": "50", "category": "Кафе и рестораны", "account": "Конверт"},
        headers=_key(token),
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["category_id"] == categories["Dining Out"]["id"]
    assert resp.json()["account_id"] == envelope
    assert "Кафе и рестораны · Конверт" in resp.json()["message"]

    none = await client.post(
        "/quick/expense", json={"description": "Магнит", "amount": "5", "category": "Без категории"}, headers=_key(token)
    )
    # No account picked: the newest «Магнит» (the one just recorded) decides.
    assert none.json()["category_id"] is None and none.json()["account_id"] == envelope

    for bad in ({"category": "Нет такой"}, {"account": "Нет такого"}):
        r = await client.post("/quick/expense", json={"description": "x", "amount": "1", **bad}, headers=_key(token))
        assert r.status_code == 400 and "не найден" in r.json()["detail"]


async def test_same_label_twice_gets_the_parent(client, categories):
    await client.post("/accounts", json={"name": "Карта", "type": "checking", "currency": "USD"})
    parent = (await client.post("/categories", json={"name": "Дом", "kind": "expense", "color": "#123456"})).json()["id"]
    child = await client.post(
        "/categories", json={"name": "Продукты", "kind": "expense", "color": "#123456", "parent_id": parent}
    )
    assert child.status_code == 201, child.text
    token = await _issue(client)

    labels = (await client.post("/quick/options", json={}, headers=_key(token))).json()["categories"]
    assert "Продукты (Дом)" in labels
    resp = await client.post(
        "/quick/expense", json={"description": "x", "amount": "1", "category": "Продукты (Дом)"}, headers=_key(token)
    )
    assert resp.json()["category_id"] == child.json()["id"]


async def test_labels_ignore_stray_spaces_in_names(client):
    acc = (await client.post("/accounts", json={"name": "Бизнес ", "type": "checking", "currency": "USD"})).json()["id"]
    cat = (await client.post("/categories", json={"name": "Сервер ", "kind": "expense", "color": "#123456"})).json()["id"]
    token = await _issue(client)

    opts = (await client.post("/quick/options", json={}, headers=_key(token))).json()
    assert "Бизнес" in opts["accounts"] and "Сервер" in opts["categories"]
    resp = await client.post(
        "/quick/expense", json={"description": "x", "amount": "1", "category": "Сервер", "account": "Бизнес"},
        headers=_key(token),
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["account_id"] == acc and resp.json()["category_id"] == cat
