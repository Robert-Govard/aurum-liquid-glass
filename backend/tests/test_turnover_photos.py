"""«Оборот»: unit details — the clothing flag on a product, the size on a
purchase, and photos of a purchased unit. Made-up names and bytes only."""
import base64

from tests.helpers import auth_headers, register_user

JPEG = b"\xff\xd8\xff\xe0" + b"fake-jpeg-body" * 10
PNG = b"\x89PNG\r\n\x1a\n" + b"fake-png-body" * 10


def _photo(raw: bytes = JPEG, content_type: str = "image/jpeg") -> dict:
    return {"content_type": content_type, "data": base64.b64encode(raw).decode()}


async def _product(client, **fields) -> dict:
    payload = {"name": "Hoodie", "code_prefix": "HOD"}
    payload.update(fields)
    resp = await client.post("/turnover/products", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _purchase(client, product_id: int, **fields) -> dict:
    payload = {"product_id": product_id, "unit_code": "HOD-001", "cost": "100", "status": "in_stock"}
    payload.update(fields)
    resp = await client.post("/turnover/purchases", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def test_product_clothing_flag_defaults_off_and_can_be_set(client):
    plain = await _product(client)
    assert plain["is_clothing"] is False
    patched = await client.patch(f"/turnover/products/{plain['id']}", json={"is_clothing": True})
    assert patched.json()["is_clothing"] is True


async def test_purchase_keeps_size_and_shows_product_clothing_flag(client):
    product = await _product(client, is_clothing=True)
    purchase = await _purchase(client, product["id"], size="M", notes="small stain on the sleeve")
    assert (purchase["size"], purchase["product_is_clothing"]) == ("M", True)
    patched = await client.patch(f"/turnover/purchases/{purchase['id']}", json={"size": "L"})
    assert patched.json()["size"] == "L"
    assert patched.json()["photo_ids"] == []


async def test_photo_upload_download_and_delete(client):
    purchase = await _purchase(client, (await _product(client))["id"])

    created = await client.post(f"/turnover/purchases/{purchase['id']}/photos", json=_photo())
    assert created.status_code == 201, created.text
    photo_id = created.json()["id"]

    listed = (await client.get("/turnover/purchases")).json()[0]
    assert listed["photo_ids"] == [photo_id]

    raw = await client.get(f"/turnover/photos/{photo_id}")
    assert raw.status_code == 200
    assert raw.headers["content-type"] == "image/jpeg"
    assert raw.headers["x-content-type-options"] == "nosniff"
    assert raw.content == JPEG

    assert (await client.delete(f"/turnover/photos/{photo_id}")).status_code == 204
    assert (await client.get("/turnover/purchases")).json()[0]["photo_ids"] == []


async def test_photo_must_really_be_an_image(client):
    purchase = await _purchase(client, (await _product(client))["id"])
    url = f"/turnover/purchases/{purchase['id']}/photos"
    # Declared JPEG, but the bytes are not one.
    assert (await client.post(url, json=_photo(b"<html>not an image</html>"))).status_code == 400
    # A type outside the allowed list.
    assert (await client.post(url, json=_photo(JPEG, "image/svg+xml"))).status_code == 422
    # Bytes and declared type disagree.
    assert (await client.post(url, json=_photo(PNG, "image/jpeg"))).status_code == 400
    assert (await client.post(url, json={"content_type": "image/jpeg", "data": "%%%not-base64"})).status_code == 400
    assert (await client.post(url, json=_photo(PNG, "image/png"))).status_code == 201


async def test_photo_size_limit(client):
    purchase = await _purchase(client, (await _product(client))["id"])
    too_big = b"\xff\xd8\xff\xe0" + b"0" * (3 * 1024 * 1024)
    resp = await client.post(f"/turnover/purchases/{purchase['id']}/photos", json=_photo(too_big))
    assert resp.status_code == 413


async def test_at_most_ten_photos_per_unit(client):
    purchase = await _purchase(client, (await _product(client))["id"])
    url = f"/turnover/purchases/{purchase['id']}/photos"
    for _ in range(10):
        assert (await client.post(url, json=_photo())).status_code == 201
    assert (await client.post(url, json=_photo())).status_code == 409


async def test_deleting_a_purchase_deletes_its_photos(client):
    purchase = await _purchase(client, (await _product(client))["id"])
    photo_id = (await client.post(f"/turnover/purchases/{purchase['id']}/photos", json=_photo())).json()["id"]
    assert (await client.delete(f"/turnover/purchases/{purchase['id']}")).status_code == 204
    assert (await client.get(f"/turnover/photos/{photo_id}")).status_code == 404


async def test_other_user_cannot_see_add_or_delete_photos(client):
    purchase = await _purchase(client, (await _product(client))["id"])
    photo_id = (await client.post(f"/turnover/purchases/{purchase['id']}/photos", json=_photo())).json()["id"]
    other = auth_headers((await register_user(client, "photos-b@example.com"))["access_token"])

    assert (await client.get(f"/turnover/photos/{photo_id}", headers=other)).status_code == 404
    assert (await client.delete(f"/turnover/photos/{photo_id}", headers=other)).status_code == 404
    added = await client.post(f"/turnover/purchases/{purchase['id']}/photos", json=_photo(), headers=other)
    assert added.status_code == 404


async def test_backup_roundtrip_keeps_size_flag_and_photos(client):
    product = await _product(client, is_clothing=True)
    purchase = await _purchase(client, product["id"], size="XL")
    await client.post(f"/turnover/purchases/{purchase['id']}/photos", json=_photo(PNG, "image/png"))
    payload = (await client.get("/backup/export")).json()

    resp = await client.post("/backup/import", json=payload)

    assert resp.status_code == 200, resp.text
    restored = (await client.get("/turnover/purchases")).json()[0]
    assert (restored["size"], restored["product_is_clothing"], len(restored["photo_ids"])) == ("XL", True, 1)
    raw = await client.get(f"/turnover/photos/{restored['photo_ids'][0]}")
    assert (raw.headers["content-type"], raw.content) == ("image/png", PNG)
    # The photo sequence was reset past the restored id: a new upload saves.
    again = await client.post(f"/turnover/purchases/{restored['id']}/photos", json=_photo())
    assert again.status_code == 201, again.text


async def test_backup_without_photos_section_still_imports(client):
    await _purchase(client, (await _product(client))["id"])
    payload = (await client.get("/backup/export")).json()
    payload.pop("turnover_photos", None)
    for purchase in payload["turnover_purchases"]:
        purchase.pop("size", None)
    for product in payload["turnover_products"]:
        product.pop("is_clothing", None)

    resp = await client.post("/backup/import", json=payload)

    assert resp.status_code == 200, resp.text


# --- Quantity and supplier link (informational; one row is still one unit) ---


async def test_quantity_defaults_to_one_and_supplier_link_is_kept(client):
    product = await _product(client)
    plain = await _purchase(client, product["id"])
    assert (plain["quantity"], plain["supplier_url"]) == (1, None)

    linked = await _purchase(
        client, product["id"], unit_code="HOD-002", quantity=3, supplier_url="  https://shop.example.com/item/42?ref=x  "
    )
    assert (linked["quantity"], linked["supplier_url"]) == (3, "https://shop.example.com/item/42?ref=x")

    cleared = await client.patch(f"/turnover/purchases/{linked['id']}", json={"supplier_url": ""})
    assert cleared.json()["supplier_url"] is None


async def test_supplier_link_must_be_a_web_address(client):
    product = await _product(client)
    for bad in ("javascript:alert(1)", "ftp://shop.example.com", "shop example.com", "https://"):
        resp = await client.post(
            "/turnover/purchases",
            json={"product_id": product["id"], "unit_code": "HOD-009", "cost": "1", "supplier_url": bad},
        )
        assert resp.status_code == 422, bad


async def test_quantity_must_be_positive(client):
    product = await _product(client)
    resp = await client.post(
        "/turnover/purchases", json={"product_id": product["id"], "unit_code": "HOD-009", "cost": "1", "quantity": 0}
    )
    assert resp.status_code == 422


async def test_quantity_does_not_change_stock_counts(client):
    product = await _product(client)
    await _purchase(client, product["id"], quantity=5)
    stats = (await client.get("/turnover/products")).json()[0]
    assert stats["in_stock"] == 1


async def test_backup_roundtrip_keeps_quantity_and_supplier_link(client):
    product = await _product(client)
    await _purchase(client, product["id"], quantity=2, supplier_url="https://shop.example.com/a")
    payload = (await client.get("/backup/export")).json()

    resp = await client.post("/backup/import", json=payload)

    assert resp.status_code == 200, resp.text
    restored = (await client.get("/turnover/purchases")).json()[0]
    assert (restored["quantity"], restored["supplier_url"]) == (2, "https://shop.example.com/a")
