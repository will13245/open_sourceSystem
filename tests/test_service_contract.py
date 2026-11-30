"""服务与契约测试（对应 PDF：≥6 项；健康、商品、预留、列表、详情、未知编号）。"""

from __future__ import annotations

import uuid


def _rid(prefix: str = "c") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}"


def test_health_reports_db_and_products(api):
    response = api.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["db"] == "ok"
    assert body["products"] >= 10


def test_products_list_has_required_fields(api):
    response = api.get("/products")

    assert response.status_code == 200
    items = response.json()["items"]
    assert len(items) >= 10
    sample = items[0]
    for field in ("sku", "name", "category", "stock", "price_cents"):
        assert field in sample
    assert all(item["stock"] >= 0 for item in items)


def test_product_detail_and_unknown_sku(api):
    ok = api.get("/products/BOOK")
    assert ok.status_code == 200
    assert ok.json()["sku"] == "BOOK"

    missing = api.get("/products/NOT-EXIST")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "unknown_sku"


def test_reserve_success_returns_contract_fields(api):
    request_id = _rid()
    response = api.post(
        "/reserve", json={"request_id": request_id, "sku": "BOOK", "quantity": 2}
    )

    assert response.status_code == 200
    body = response.json()
    for field in (
        "request_id",
        "sku",
        "quantity",
        "status",
        "remaining_stock",
        "rule_version",
        "created_at",
    ):
        assert field in body
    assert body["status"] == "reserved"
    assert body["idempotent_replay"] is False
    assert body["remaining_stock"] >= 0


def test_reserve_invalid_quantity_is_rejected_by_schema(api):
    response = api.post(
        "/reserve", json={"request_id": _rid(), "sku": "BOOK", "quantity": 0}
    )

    assert response.status_code == 422
    assert isinstance(response.json()["detail"], list)


def test_reserve_invalid_request_id_is_rejected(api):
    response = api.post(
        "/reserve", json={"request_id": "bad id!", "sku": "BOOK", "quantity": 1}
    )

    assert response.status_code == 422


def test_reservations_list_and_detail_and_unknown(api):
    request_id = _rid("d")
    api.post("/reserve", json={"request_id": request_id, "sku": "PEN", "quantity": 1})

    listing = api.get("/reservations", params={"limit": 5})
    assert listing.status_code == 200
    assert len(listing.json()["items"]) >= 1

    detail = api.get(f"/reservations/{request_id}")
    assert detail.status_code == 200
    assert detail.json()["request_id"] == request_id

    missing = api.get("/reservations/not-exist-id")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "unknown_request"


def test_filter_by_status(api):
    response = api.get("/reservations", params={"status": "reserved", "limit": 50})

    assert response.status_code == 200
    assert all(item["status"] == "reserved" for item in response.json()["items"])
