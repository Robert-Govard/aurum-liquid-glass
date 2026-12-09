"""Income allocation: rule sets ("profiles") that split an incoming amount
across envelope accounts — either filling each account up to its monthly
plan in priority order (plan_fill) or by fixed percentages (percent) — plus
the preview/apply endpoints built on top of them."""
from httpx import AsyncClient

from tests.helpers import auth_headers, money, register_user


async def _account(client: AsyncClient, name: str, headers: dict | None = None) -> int:
    resp = await client.post(
        "/accounts", json={"name": name, "type": "savings", "currency": "RUB"}, headers=headers or {}
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


async def _goal(client: AsyncClient, name: str = "Reserve") -> int:
    resp = await client.post("/goals", json={"name": name, "target_amount": "1000"})
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def _plan_profile(rules: list[dict], **overrides) -> dict:
    payload = {"name": "Regular income", "kind": "plan_fill", "remainder_account_id": None, "rules": rules}
    payload.update(overrides)
    return payload


def _percent_profile(rules: list[dict], **overrides) -> dict:
    payload = {"name": "Side income", "kind": "percent", "remainder_account_id": None, "rules": rules}
    payload.update(overrides)
    return payload


# --- Profiles CRUD ---------------------------------------------------------


async def test_create_and_list_plan_fill_profile(client: AsyncClient):
    a = await _account(client, "Envelope A")
    b = await _account(client, "Envelope B")

    resp = await client.post(
        "/allocation/profiles",
        json=_plan_profile([{"account_id": a, "amount": "100"}, {"account_id": b, "amount": "50"}]),
    )
    assert resp.status_code == 201, resp.text

    profiles = (await client.get("/allocation/profiles")).json()
    assert len(profiles) == 1
    profile = profiles[0]
    assert profile["kind"] == "plan_fill"
    assert [r["account_id"] for r in profile["rules"]] == [a, b]
    assert [r["account_name"] for r in profile["rules"]] == ["Envelope A", "Envelope B"]
    assert [money(r["amount"]) for r in profile["rules"]] == [money(100), money(50)]


async def test_plan_fill_rule_requires_amount(client: AsyncClient):
    a = await _account(client, "Envelope A")

    resp = await client.post("/allocation/profiles", json=_plan_profile([{"account_id": a}]))

    assert resp.status_code == 400


async def test_percent_total_cannot_exceed_100(client: AsyncClient):
    a = await _account(client, "Envelope A")
    b = await _account(client, "Envelope B")

    too_much = await client.post(
        "/allocation/profiles",
        json=_percent_profile([{"account_id": a, "percent": "60"}, {"account_id": b, "percent": "50"}]),
    )
    exact = await client.post(
        "/allocation/profiles",
        json=_percent_profile([{"account_id": a, "percent": "60"}, {"account_id": b, "percent": "40"}]),
    )

    assert too_much.status_code == 400
    assert exact.status_code == 201, exact.text


async def test_duplicate_account_in_profile_rejected(client: AsyncClient):
    a = await _account(client, "Envelope A")

    resp = await client.post(
        "/allocation/profiles",
        json=_plan_profile([{"account_id": a, "amount": "100"}, {"account_id": a, "amount": "50"}]),
    )

    assert resp.status_code == 400


async def test_put_replaces_rules(client: AsyncClient):
    a = await _account(client, "Envelope A")
    b = await _account(client, "Envelope B")
    created = (
        await client.post(
            "/allocation/profiles",
            json=_plan_profile([{"account_id": a, "amount": "100"}, {"account_id": b, "amount": "50"}]),
        )
    ).json()

    resp = await client.put(
        f"/allocation/profiles/{created['id']}",
        json=_plan_profile([{"account_id": b, "amount": "70"}], name="Renamed"),
    )
    assert resp.status_code == 200, resp.text

    profile = (await client.get("/allocation/profiles")).json()[0]
    assert profile["name"] == "Renamed"
    assert [(r["account_id"], money(r["amount"])) for r in profile["rules"]] == [(b, money(70))]


async def test_delete_profile(client: AsyncClient):
    a = await _account(client, "Envelope A")
    created = (
        await client.post("/allocation/profiles", json=_plan_profile([{"account_id": a, "amount": "100"}]))
    ).json()

    resp = await client.delete(f"/allocation/profiles/{created['id']}")

    assert resp.status_code == 204
    assert (await client.get("/allocation/profiles")).json() == []


async def test_user_cannot_see_or_use_others_profile(client: AsyncClient):
    a = await _account(client, "Envelope A")
    created = (
        await client.post("/allocation/profiles", json=_plan_profile([{"account_id": a, "amount": "100"}]))
    ).json()
    other = auth_headers((await register_user(client, "other@example.com"))["access_token"])

    assert (await client.get("/allocation/profiles", headers=other)).json() == []
    put = await client.put(
        f"/allocation/profiles/{created['id']}", json=_plan_profile([], name="Hijack"), headers=other
    )
    assert put.status_code == 404
    assert (await client.delete(f"/allocation/profiles/{created['id']}", headers=other)).status_code == 404
    # Someone else's account can't be used inside your own profile either.
    foreign = await client.post(
        "/allocation/profiles", json=_plan_profile([{"account_id": a, "amount": "10"}]), headers=other
    )
    assert foreign.status_code == 404


async def test_deleting_goal_unlinks_rule(client: AsyncClient):
    a = await _account(client, "Envelope A")
    goal_id = await _goal(client)
    await client.post(
        "/allocation/profiles", json=_plan_profile([{"account_id": a, "amount": "100", "goal_id": goal_id}])
    )

    assert (await client.delete(f"/goals/{goal_id}")).status_code == 204

    rule = (await client.get("/allocation/profiles")).json()[0]["rules"][0]
    assert rule["goal_id"] is None
    assert rule["account_id"] == a


# --- Preview ---------------------------------------------------------------


async def _transfer(client: AsyncClient, source: int, target: int, amount: str, date: str = "2026-03-10") -> None:
    resp = await client.post(
        "/transactions",
        json={
            "account_id": source,
            "transfer_account_id": target,
            "type": "transfer",
            "amount": amount,
            "description": "move",
            "date": date,
        },
    )
    assert resp.status_code == 201, resp.text


async def _preview(client: AsyncClient, profile_id: int, amount: str, **extra) -> dict:
    resp = await client.post(
        "/allocation/preview", json={"profile_id": profile_id, "amount": amount, "year": 2026, "month": 3, **extra}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


async def test_plan_fill_fills_in_priority_order(client: AsyncClient):
    a, b, c = [await _account(client, n) for n in ("A", "B", "C")]
    profile = (
        await client.post(
            "/allocation/profiles",
            json=_plan_profile(
                [
                    {"account_id": a, "amount": "300"},
                    {"account_id": b, "amount": "200"},
                    {"account_id": c, "amount": "100"},
                ]
            ),
        )
    ).json()

    result = await _preview(client, profile["id"], "400")

    assert [money(line["suggested"]) for line in result["lines"]] == [money(300), money(100), money(0)]
    assert [money(line["planned"]) for line in result["lines"]] == [money(300), money(200), money(100)]
    assert money(result["unallocated"]) == money(0)
    assert money(result["remainder"]) == money(0)


async def test_plan_fill_counts_net_transfers(client: AsyncClient):
    source = await _account(client, "Source")
    a = await _account(client, "A")
    b = await _account(client, "B")
    await _transfer(client, source, a, "250")
    await _transfer(client, a, b, "100")
    # Outside the previewed month — must not count.
    await _transfer(client, source, a, "999", date="2026-02-28")
    # Spending from an envelope is not a transfer and must not count either.
    await client.post(
        "/transactions",
        json={"account_id": a, "type": "expense", "amount": "40", "description": "spend", "date": "2026-03-11"},
    )
    profile = (
        await client.post(
            "/allocation/profiles",
            json=_plan_profile([{"account_id": a, "amount": "300"}, {"account_id": b, "amount": "100"}]),
        )
    ).json()

    result = await _preview(client, profile["id"], "1000")

    line_a, line_b = result["lines"]
    assert money(line_a["already"]) == money(150)
    assert money(line_b["already"]) == money(100)
    assert money(line_a["suggested"]) == money(150)
    assert money(line_b["suggested"]) == money(0)
    assert money(result["unallocated"]) == money(850)


async def test_plan_fill_surplus_goes_to_remainder_account(client: AsyncClient):
    a = await _account(client, "A")
    with_remainder = (
        await client.post(
            "/allocation/profiles",
            json=_plan_profile([{"account_id": a, "amount": "100"}], remainder_account_id=a),
        )
    ).json()
    without = (
        await client.post("/allocation/profiles", json=_plan_profile([{"account_id": a, "amount": "100"}]))
    ).json()

    merged = await _preview(client, with_remainder["id"], "150")
    plain = await _preview(client, without["id"], "150")

    assert money(merged["lines"][0]["suggested"]) == money(150)
    assert money(merged["remainder"]) == money(0)
    assert money(merged["unallocated"]) == money(0)
    assert money(plain["lines"][0]["suggested"]) == money(100)
    assert money(plain["unallocated"]) == money(50)


async def test_remainder_account_outside_rules_gets_remainder(client: AsyncClient):
    a = await _account(client, "A")
    spare = await _account(client, "Spare")
    profile = (
        await client.post(
            "/allocation/profiles",
            json=_plan_profile([{"account_id": a, "amount": "100"}], remainder_account_id=spare),
        )
    ).json()

    result = await _preview(client, profile["id"], "130")

    [share] = result["remainder_lines"]
    assert share["account_id"] == spare
    assert share["account_name"] == "Spare"
    assert share["in_rules"] is False
    assert money(share["amount"]) == money(30)
    assert money(result["remainder"]) == money(30)
    assert money(result["unallocated"]) == money(0)


async def test_percent_split_floors_and_remainder(client: AsyncClient):
    a, b, c = [await _account(client, n) for n in ("A", "B", "C")]
    profile = (
        await client.post(
            "/allocation/profiles",
            json=_percent_profile(
                [
                    {"account_id": a, "percent": "65"},
                    {"account_id": b, "percent": "23"},
                    {"account_id": c, "percent": "12"},
                ]
            ),
        )
    ).json()

    result = await _preview(client, profile["id"], "1001")

    assert [money(line["suggested"]) for line in result["lines"]] == [money(650), money(230), money(120)]
    assert money(result["unallocated"]) == money(1)


async def test_preview_rejects_non_positive_amount(client: AsyncClient):
    a = await _account(client, "A")
    profile = (
        await client.post("/allocation/profiles", json=_plan_profile([{"account_id": a, "amount": "100"}]))
    ).json()

    for amount in ("0", "-5"):
        resp = await client.post("/allocation/preview", json={"profile_id": profile["id"], "amount": amount})
        assert resp.status_code == 422


async def test_preview_other_users_profile_404(client: AsyncClient):
    a = await _account(client, "A")
    profile = (
        await client.post("/allocation/profiles", json=_plan_profile([{"account_id": a, "amount": "100"}]))
    ).json()
    other = auth_headers((await register_user(client, "other@example.com"))["access_token"])

    resp = await client.post(
        "/allocation/preview", json={"profile_id": profile["id"], "amount": "100"}, headers=other
    )

    assert resp.status_code == 404


async def test_plan_fill_counts_transfer_on_last_day_of_month(client: AsyncClient):
    source = await _account(client, "Source")
    a = await _account(client, "A")
    await _transfer(client, source, a, "80", date="2026-03-31")
    profile = (
        await client.post("/allocation/profiles", json=_plan_profile([{"account_id": a, "amount": "100"}]))
    ).json()

    result = await _preview(client, profile["id"], "500")

    assert money(result["lines"][0]["already"]) == money(80)
    assert money(result["lines"][0]["suggested"]) == money(20)


# --- Apply -----------------------------------------------------------------


async def _balances(client: AsyncClient) -> dict[int, object]:
    return {acc["id"]: money(acc["balance"]) for acc in (await client.get("/accounts")).json()}


async def _transaction_count(client: AsyncClient) -> int:
    resp = await client.get("/transactions")
    body = resp.json()
    return body["total"] if isinstance(body, dict) else len(body)


async def test_apply_creates_transfers_and_goal_contribution(client: AsyncClient):
    # The test user is on the Free plan (3 accounts max), hence only three.
    source = await _account(client, "Source")
    a = await _account(client, "A")
    b = await _account(client, "B")
    goal_id = await _goal(client)

    resp = await client.post(
        "/allocation/apply",
        json={
            "source_account_id": source,
            "date": "2026-03-05",
            "lines": [{"account_id": a, "amount": "300", "goal_id": goal_id}, {"account_id": b, "amount": "120"}],
        },
    )

    assert resp.status_code == 201, resp.text
    assert resp.json() == {"transfers_created": 2, "contributions_created": 1}
    balances = await _balances(client)
    assert balances[source] == money(-420)
    assert balances[a] == money(300)
    assert balances[b] == money(120)
    goal = next(g for g in (await client.get("/goals")).json() if g["id"] == goal_id)
    assert money(goal["current_amount"]) == money(300)


async def test_apply_skips_zero_lines(client: AsyncClient):
    source = await _account(client, "Source")
    a = await _account(client, "A")
    b = await _account(client, "B")

    resp = await client.post(
        "/allocation/apply",
        json={
            "source_account_id": source,
            "date": "2026-03-05",
            "lines": [{"account_id": a, "amount": "50"}, {"account_id": b, "amount": "0"}],
        },
    )

    assert resp.status_code == 201, resp.text
    assert resp.json() == {"transfers_created": 1, "contributions_created": 0}
    assert await _transaction_count(client) == 1


async def test_apply_rejects_source_in_lines(client: AsyncClient):
    source = await _account(client, "Source")
    a = await _account(client, "A")

    resp = await client.post(
        "/allocation/apply",
        json={
            "source_account_id": source,
            "date": "2026-03-05",
            "lines": [{"account_id": a, "amount": "10"}, {"account_id": source, "amount": "5"}],
        },
    )

    assert resp.status_code == 400
    assert await _transaction_count(client) == 0


async def test_apply_rejects_foreign_account(client: AsyncClient):
    source = await _account(client, "Source")
    a = await _account(client, "A")
    other = auth_headers((await register_user(client, "other@example.com"))["access_token"])
    foreign = await _account(client, "Theirs", headers=other)

    resp = await client.post(
        "/allocation/apply",
        json={
            "source_account_id": source,
            "date": "2026-03-05",
            "lines": [{"account_id": a, "amount": "10"}, {"account_id": foreign, "amount": "5"}],
        },
    )

    assert resp.status_code == 404
    assert await _transaction_count(client) == 0


async def test_apply_rejects_archived_account(client: AsyncClient):
    source = await _account(client, "Source")
    a = await _account(client, "A")
    assert (await client.patch(f"/accounts/{a}", json={"is_archived": True})).status_code == 200

    resp = await client.post(
        "/allocation/apply",
        json={"source_account_id": source, "date": "2026-03-05", "lines": [{"account_id": a, "amount": "10"}]},
    )

    assert resp.status_code == 404


async def test_apply_all_zero_lines_rejected(client: AsyncClient):
    source = await _account(client, "Source")
    a = await _account(client, "A")

    resp = await client.post(
        "/allocation/apply",
        json={"source_account_id": source, "date": "2026-03-05", "lines": [{"account_id": a, "amount": "0"}]},
    )

    assert resp.status_code == 400


# --- Review fixes ----------------------------------------------------------


async def test_apply_rejects_sub_cent_amount(client: AsyncClient):
    """A 0.001 line used to be stored as a 0.00 transfer, which then broke
    GET /transactions (its schema requires amount > 0)."""
    source = await _account(client, "Source")
    a = await _account(client, "A")

    resp = await client.post(
        "/allocation/apply",
        json={"source_account_id": source, "date": "2026-03-05", "lines": [{"account_id": a, "amount": "0.001"}]},
    )

    assert resp.status_code == 422
    assert (await client.get("/transactions")).status_code == 200


async def test_preview_and_rules_reject_excess_precision(client: AsyncClient):
    a = await _account(client, "A")
    bad_percent = await client.post(
        "/allocation/profiles", json=_percent_profile([{"account_id": a, "percent": "50.005"}])
    )
    bad_plan = await client.post("/allocation/profiles", json=_plan_profile([{"account_id": a, "amount": "1.001"}]))
    profile = (
        await client.post("/allocation/profiles", json=_plan_profile([{"account_id": a, "amount": "100"}]))
    ).json()
    bad_amount = await client.post("/allocation/preview", json={"profile_id": profile["id"], "amount": "100.004"})

    assert bad_percent.status_code == 422
    assert bad_plan.status_code == 422
    assert bad_amount.status_code == 422


async def test_preview_skips_archived_rule_account(client: AsyncClient):
    a = await _account(client, "A")
    b = await _account(client, "B")
    spare = await _account(client, "Spare")
    profile = (
        await client.post(
            "/allocation/profiles",
            json=_plan_profile(
                [{"account_id": a, "amount": "100"}, {"account_id": b, "amount": "100"}], remainder_account_id=spare
            ),
        )
    ).json()
    assert (await client.patch(f"/accounts/{a}", json={"is_archived": True})).status_code == 200

    result = await _preview(client, profile["id"], "150")

    line_a, line_b = result["lines"]
    assert line_a["account_archived"] is True
    assert money(line_a["suggested"]) == money(0)
    assert line_b["account_archived"] is False
    assert money(line_b["suggested"]) == money(100)
    assert money(result["remainder"]) == money(50)


async def test_preview_ignores_archived_remainder_account(client: AsyncClient):
    a = await _account(client, "A")
    spare = await _account(client, "Spare")
    profile = (
        await client.post(
            "/allocation/profiles",
            json=_plan_profile([{"account_id": a, "amount": "100"}], remainder_account_id=spare),
        )
    ).json()
    assert (await client.patch(f"/accounts/{spare}", json={"is_archived": True})).status_code == 200

    result = await _preview(client, profile["id"], "130")

    assert result["remainder_lines"] == []
    assert money(result["remainder"]) == money(0)
    assert money(result["unallocated"]) == money(30)


# --- Plan taken from the account's budget (amount_from_budget) --------------


async def _budget(client: AsyncClient, category_id: int, account_id: int, **limit) -> int:
    resp = await client.post("/budgets", json={"category_id": category_id, "account_id": account_id, **limit})
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


async def _create(client: AsyncClient, payload: dict) -> int:
    resp = await client.post("/allocation/profiles", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


async def _preview_line(client: AsyncClient, profile_id: int, amount: str = "1000") -> dict:
    resp = await client.post("/allocation/preview", json={"profile_id": profile_id, "amount": amount})
    assert resp.status_code == 200, resp.text
    return resp.json()["lines"][0]


async def test_plan_fill_rule_takes_amount_from_budget(client: AsyncClient, categories):
    a = await _account(client, "Envelope A")
    await _budget(client, categories["Groceries"]["id"], a, monthly_limit="600.00")
    profile_id = await _create(client, _plan_profile([{"account_id": a, "amount_from_budget": True}]))

    line = await _preview_line(client, profile_id)

    assert money(line["planned"]) == money("600")
    assert money(line["suggested"]) == money("600")
    assert line["planned_from_budget"] is True
    rule = (await client.get("/allocation/profiles")).json()[0]["rules"][0]
    assert rule["amount_from_budget"] is True


async def test_budget_plan_follows_income(client: AsyncClient, categories):
    a = await _account(client, "Envelope A")
    await client.patch("/settings", json={"monthly_income": "1000.00"})
    await _budget(client, categories["Groceries"]["id"], a, percent="50")
    profile_id = await _create(client, _plan_profile([{"account_id": a, "amount_from_budget": True}]))
    assert money((await _preview_line(client, profile_id, "5000"))["planned"]) == money("500")

    await client.patch("/settings", json={"monthly_income": "2000.00"})

    assert money((await _preview_line(client, profile_id, "5000"))["planned"]) == money("1000")


async def test_budget_rule_falls_back_to_amount(client: AsyncClient):
    a = await _account(client, "Envelope A")
    profile_id = await _create(
        client, _plan_profile([{"account_id": a, "amount_from_budget": True, "amount": "300"}])
    )

    line = await _preview_line(client, profile_id)

    assert money(line["planned"]) == money("300")
    assert line["planned_from_budget"] is False


async def test_budget_rule_without_budget_or_amount_gets_nothing(client: AsyncClient):
    a = await _account(client, "Envelope A")
    b = await _account(client, "Envelope B")
    profile_id = await _create(
        client,
        _plan_profile([{"account_id": a, "amount_from_budget": True}, {"account_id": b, "amount": "200"}]),
    )

    resp = await client.post("/allocation/preview", json={"profile_id": profile_id, "amount": "1000"})

    assert resp.status_code == 200, resp.text
    first, second = resp.json()["lines"]
    assert money(first["suggested"]) == money("0")
    assert money(second["suggested"]) == money("200")
    # A plan_fill line always carries a plan: 0, never null (null means a
    # percent line to the UI and would get the percent caption).
    assert first["planned"] is not None
    assert money(first["planned"]) == money("0")
    assert first["planned_from_budget"] is False


async def test_budget_rule_two_budgets_same_account_uses_lowest_id(client: AsyncClient, categories):
    a = await _account(client, "Envelope A")
    await _budget(client, categories["Groceries"]["id"], a, monthly_limit="100.00")
    await _budget(client, categories["Dining Out"]["id"], a, monthly_limit="900.00")
    profile_id = await _create(client, _plan_profile([{"account_id": a, "amount_from_budget": True}]))

    assert money((await _preview_line(client, profile_id))["planned"]) == money("100")


async def test_plan_fill_rule_without_amount_still_rejected_unless_from_budget(client: AsyncClient):
    a = await _account(client, "Envelope A")

    resp = await client.post("/allocation/profiles", json=_plan_profile([{"account_id": a}]))

    assert resp.status_code == 400


async def test_budget_rule_ignores_another_users_budget(client: AsyncClient, categories):
    a = await _account(client, "Envelope A")
    profile_id = await _create(
        client, _plan_profile([{"account_id": a, "amount_from_budget": True, "amount": "300"}])
    )
    b_headers = auth_headers((await register_user(client, "allocbudget@example.com"))["access_token"])
    b_account = await _account(client, "B envelope", headers=b_headers)
    b_groceries = next(
        c for c in (await client.get("/categories", headers=b_headers)).json() if c["name"] == "Groceries"
    )["id"]
    await client.post(
        "/budgets", json={"category_id": b_groceries, "account_id": b_account, "monthly_limit": "999.00"},
        headers=b_headers,
    )

    assert money((await _preview_line(client, profile_id))["planned"]) == money("300")


# --- Budget-linked envelopes: covered = spent this month + account balance ---


async def _expense(client: AsyncClient, account_id: int, category_id: int, amount: str, date: str = "2026-03-05") -> None:
    resp = await client.post(
        "/transactions",
        json={
            "account_id": account_id,
            "category_id": category_id,
            "type": "expense",
            "amount": amount,
            "description": "bill",
            "date": date,
        },
    )
    assert resp.status_code == 201, resp.text


async def _income(client: AsyncClient, account_id: int, amount: str, date: str = "2026-03-01") -> None:
    resp = await client.post(
        "/transactions",
        json={"account_id": account_id, "type": "income", "amount": amount, "description": "in", "date": date},
    )
    assert resp.status_code == 201, resp.text


async def _budget_envelope_profile(client: AsyncClient, categories, limit: str = "1900.00") -> tuple[int, int, int]:
    """(main account, envelope, profile) — the envelope has a Health &
    Fitness budget and is the profile's only rule."""
    main = await _account(client, "Main")
    envelope = await _account(client, "Health")
    await _budget(client, categories["Health & Fitness"]["id"], envelope, monthly_limit=limit)
    profile_id = await _create(client, _plan_profile([{"account_id": envelope, "amount_from_budget": True}]))
    return main, envelope, profile_id


async def test_budget_paid_from_other_account_counts_as_covered(client: AsyncClient, categories):
    main, _, profile_id = await _budget_envelope_profile(client, categories)
    await _expense(client, main, categories["Health & Fitness"]["id"], "1900")

    line = (await _preview(client, profile_id, "5000"))["lines"][0]

    assert money(line["spent"]) == money(1900)
    assert money(line["balance"]) == money(0)
    assert money(line["covered"]) == money(1900)
    assert money(line["already"]) == money(0)
    assert money(line["suggested"]) == money(0)


async def test_budget_partly_paid_asks_for_the_rest(client: AsyncClient, categories):
    main, _, profile_id = await _budget_envelope_profile(client, categories)
    await _expense(client, main, categories["Health & Fitness"]["id"], "500")
    # Another month's payment must not count.
    await _expense(client, main, categories["Health & Fitness"]["id"], "1900", date="2026-02-27")

    line = (await _preview(client, profile_id, "5000"))["lines"][0]

    assert money(line["spent"]) == money(500)
    assert money(line["suggested"]) == money(1400)


async def test_budget_topped_up_then_paid_from_envelope_counts_once(client: AsyncClient, categories):
    main, envelope, profile_id = await _budget_envelope_profile(client, categories)
    await _transfer(client, main, envelope, "1000")
    await _expense(client, envelope, categories["Health & Fitness"]["id"], "1000")

    line = (await _preview(client, profile_id, "5000"))["lines"][0]

    # Spent 1000 + balance 0: the transfer and the payment are one payment.
    assert money(line["covered"]) == money(1000)
    assert money(line["suggested"]) == money(900)


async def test_money_already_on_the_envelope_counts(client: AsyncClient, categories):
    main, envelope, profile_id = await _budget_envelope_profile(client, categories)
    # Left over from last month: a balance, no transfer this month.
    await _transfer(client, main, envelope, "1200", date="2026-02-20")

    line = (await _preview(client, profile_id, "5000"))["lines"][0]

    assert money(line["already"]) == money(0)
    assert money(line["balance"]) == money(1200)
    assert money(line["suggested"]) == money(700)


async def test_budget_paid_in_subcategory_and_split_counts(client: AsyncClient, categories):
    main, _, profile_id = await _budget_envelope_profile(client, categories)
    sub = await client.post(
        "/categories",
        json={"name": "Gym", "kind": "expense", "color": "#3b82f6", "parent_id": categories["Health & Fitness"]["id"]},
    )
    assert sub.status_code == 201, sub.text
    gym = sub.json()["id"]
    await _expense(client, main, gym, "700")
    split = await client.post(
        "/transactions",
        json={
            "account_id": main,
            "type": "expense",
            "amount": "1000",
            "description": "receipt",
            "date": "2026-03-06",
            "splits": [
                {"category_id": categories["Health & Fitness"]["id"], "amount": "400"},
                {"category_id": gym, "amount": "600"},
            ],
        },
    )
    assert split.status_code == 201, split.text

    line = (await _preview(client, profile_id, "5000"))["lines"][0]

    # 700 in the subcategory + both split lines (400 + 600).
    assert money(line["spent"]) == money(1700)
    assert money(line["suggested"]) == money(200)


async def test_percent_budget_counts_spent_and_balance_too(client: AsyncClient, categories):
    main = await _account(client, "Main")
    envelope = await _account(client, "Life")
    await client.patch("/settings", json={"monthly_income": "1000.00"})
    await _budget(client, categories["Groceries"]["id"], envelope, percent="50")
    profile_id = await _create(client, _plan_profile([{"account_id": envelope, "amount_from_budget": True}]))
    await _expense(client, main, categories["Groceries"]["id"], "300")
    await _transfer(client, main, envelope, "100")

    line = (await _preview(client, profile_id, "5000"))["lines"][0]

    assert money(line["planned"]) == money(500)
    assert money(line["covered"]) == money(400)
    assert money(line["suggested"]) == money(100)


async def test_account_without_budget_keeps_net_transfers(client: AsyncClient):
    main = await _account(client, "Main")
    a = await _account(client, "A")
    await _transfer(client, main, a, "500", date="2026-02-20")
    await _transfer(client, main, a, "40")
    profile_id = await _create(client, _plan_profile([{"account_id": a, "amount": "100"}]))

    line = (await _preview(client, profile_id, "1000"))["lines"][0]

    assert line["spent"] is None
    assert line["balance"] is None
    assert money(line["covered"]) == money(40)
    assert money(line["suggested"]) == money(60)


async def test_budget_ignores_another_users_payments(client: AsyncClient, categories):
    _, _, profile_id = await _budget_envelope_profile(client, categories)
    b_headers = auth_headers((await register_user(client, "allocpaid@example.com"))["access_token"])
    b_account = await _account(client, "B main", headers=b_headers)
    b_health = next(
        c for c in (await client.get("/categories", headers=b_headers)).json() if c["name"] == "Health & Fitness"
    )["id"]
    resp = await client.post(
        "/transactions",
        json={"account_id": b_account, "category_id": b_health, "type": "expense", "amount": "1900",
              "description": "bill", "date": "2026-03-05"},
        headers=b_headers,
    )
    assert resp.status_code == 201, resp.text

    line = (await _preview(client, profile_id, "5000"))["lines"][0]

    assert money(line["spent"]) == money(0)
    assert money(line["suggested"]) == money(1900)


# --- Remainder shares: the leftover split by percent ------------------------


async def test_remainder_shares_split_the_surplus(client: AsyncClient):
    a = await _account(client, "A")
    invest = await _account(client, "Invest")
    life = await _account(client, "Life")
    profile_id = await _create(
        client,
        _plan_profile(
            [{"account_id": a, "amount": "100"}, {"account_id": life, "amount": "50"}],
            remainder_shares=[{"account_id": invest, "percent": "60"}, {"account_id": life, "percent": "40"}],
        ),
    )

    result = await _preview(client, profile_id, "1151")

    # Plans take 150; the surplus 1001 splits 600 (floored) / 401 (+ rounding).
    line_a, line_life = result["lines"]
    assert money(line_a["suggested"]) == money(100)
    assert money(line_a["surplus"]) == money(0)
    assert money(line_life["suggested"]) == money(50 + 401)
    assert money(line_life["surplus"]) == money(401)
    shares = {line["account_id"]: line for line in result["remainder_lines"]}
    assert money(shares[invest]["amount"]) == money(600)
    assert shares[invest]["in_rules"] is False
    assert money(shares[life]["amount"]) == money(401)
    assert shares[life]["in_rules"] is True
    assert money(result["remainder"]) == money(600)
    assert money(result["unallocated"]) == money(0)


async def test_no_surplus_no_remainder(client: AsyncClient):
    a = await _account(client, "A")
    invest = await _account(client, "Invest")
    profile_id = await _create(
        client,
        _plan_profile([{"account_id": a, "amount": "500"}], remainder_shares=[{"account_id": invest, "percent": "100"}]),
    )

    result = await _preview(client, profile_id, "300")

    assert money(result["lines"][0]["suggested"]) == money(300)
    assert money(result["remainder"]) == money(0)
    assert money(result["remainder_lines"][0]["amount"]) == money(0)


async def test_remainder_shares_must_total_100(client: AsyncClient):
    a = await _account(client, "A")
    b = await _account(client, "B")

    short = await client.post(
        "/allocation/profiles",
        json=_plan_profile(
            [{"account_id": a, "amount": "100"}],
            remainder_shares=[{"account_id": a, "percent": "60"}, {"account_id": b, "percent": "30"}],
        ),
    )
    duplicate = await client.post(
        "/allocation/profiles",
        json=_plan_profile(
            [{"account_id": a, "amount": "100"}],
            remainder_shares=[{"account_id": a, "percent": "50"}, {"account_id": a, "percent": "50"}],
        ),
    )

    assert short.status_code == 400
    assert duplicate.status_code == 400


async def test_profile_reads_back_shares_and_legacy_account(client: AsyncClient):
    a = await _account(client, "A")
    b = await _account(client, "B")
    split_id = await _create(
        client,
        _plan_profile(
            [{"account_id": a, "amount": "100"}],
            remainder_shares=[{"account_id": b, "percent": "60"}, {"account_id": a, "percent": "40"}],
        ),
    )
    single_id = await _create(client, _plan_profile([{"account_id": a, "amount": "100"}], remainder_account_id=b))

    profiles = {p["id"]: p for p in (await client.get("/allocation/profiles")).json()}

    assert [(s["account_id"], money(s["percent"])) for s in profiles[split_id]["remainder_shares"]] == [
        (b, money(60)),
        (a, money(40)),
    ]
    assert profiles[split_id]["remainder_account_id"] is None
    assert profiles[single_id]["remainder_account_id"] == b
    assert [s["account_name"] for s in profiles[single_id]["remainder_shares"]] == ["B"]
