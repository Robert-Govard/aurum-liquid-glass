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
