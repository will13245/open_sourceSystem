"""库存与幂等测试（对应 PDF：≥5 项；重复、冲突、零库存、临界、并发）。"""

from __future__ import annotations

import uuid
from concurrent.futures import ThreadPoolExecutor

import httpx

from tests.conftest import ServiceProcess, make_client


def _rid(prefix: str = "idem") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}"


def _stock(api: httpx.Client, sku: str) -> int:
    return api.get(f"/products/{sku}").json()["stock"]


def test_duplicate_request_does_not_deduct_twice(api):
    request_id = _rid()
    before = _stock(api, "BOOK")
    payload = {"request_id": request_id, "sku": "BOOK", "quantity": 3}

    first = api.post("/reserve", json=payload)
    second = api.post("/reserve", json=payload)

    assert first.status_code == 200
    assert second.status_code == 200
    assert second.json()["idempotent_replay"] is True
    assert first.json()["remaining_stock"] == second.json()["remaining_stock"]
    assert _stock(api, "BOOK") == before - 3


def test_same_request_id_with_different_body_conflicts(api):
    request_id = _rid("conflict")
    before = _stock(api, "MOUSE")
    api.post("/reserve", json={"request_id": request_id, "sku": "MOUSE", "quantity": 1})

    conflicting = api.post(
        "/reserve", json={"request_id": request_id, "sku": "MOUSE", "quantity": 2}
    )

    assert conflicting.status_code == 409
    assert conflicting.json()["error"]["code"] == "request_conflict"
    assert _stock(api, "MOUSE") == before - 1


def test_zero_stock_returns_insufficient(api):
    assert _stock(api, "USBHUB") == 0

    response = api.post(
        "/reserve", json={"request_id": _rid("zero"), "sku": "USBHUB", "quantity": 1}
    )

    assert response.status_code == 409
    body = response.json()["error"]
    assert body["code"] == "insufficient_stock"
    assert body["available"] == 0


def test_boundary_request_exactly_depletes_stock(api):
    stock = _stock(api, "STAPLER")
    assert stock > 0

    response = api.post(
        "/reserve",
        json={"request_id": _rid("edge"), "sku": "STAPLER", "quantity": stock},
    )

    assert response.status_code == 200
    assert response.json()["remaining_stock"] == 0
    assert _stock(api, "STAPLER") == 0


def test_concurrent_requests_do_not_oversell(service: ServiceProcess):
    """库存只剩 2 时并发 6 条申请，应恰好成功 2 条且库存不为负。"""
    with make_client(service.base_url, 15.0) as client:
        stock = client.get("/products/BADGE").json()["stock"]
    assert stock == 2

    def submit(index: int) -> int:
        with make_client(service.base_url, 15.0) as client:
            response = client.post(
                "/reserve",
                json={
                    "request_id": f"conc-{index}-{uuid.uuid4().hex[:6]}",
                    "sku": "BADGE",
                    "quantity": 1,
                },
            )
            return response.status_code

    with ThreadPoolExecutor(max_workers=6) as pool:
        statuses = list(pool.map(submit, range(6)))

    assert statuses.count(200) == 2
    assert statuses.count(409) == 4

    with make_client(service.base_url, 10.0) as client:
        final_stock = client.get("/products/BADGE").json()["stock"]
    assert final_stock == 0
