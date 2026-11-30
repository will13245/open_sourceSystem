"""故障与恢复测试（对应 PDF：≥4 项；停止、依赖不可用、冲突不改库存、重启保留）。"""

from __future__ import annotations

import uuid

import httpx
import pytest

from tests.conftest import ServiceProcess, make_client


def _rid(prefix: str = "rec") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}"


def test_service_down_makes_dependency_unreachable(service: ServiceProcess):
    """服务停止后，调用方应收到连接错误，而不是伪造成功。"""
    service.stop()
    try:
        with make_client(service.base_url, 3.0) as client:
            with pytest.raises(httpx.HTTPError):
                client.post(
                    "/reserve",
                    json={"request_id": _rid("down"), "sku": "BOOK", "quantity": 1},
                )
    finally:
        service.start()


def test_restart_keeps_records(service: ServiceProcess):
    request_id = _rid("persist")
    with make_client(service.base_url, 10.0) as client:
        created = client.post(
            "/reserve",
            json={"request_id": request_id, "sku": "CABLE", "quantity": 2},
        )
        assert created.status_code == 200
        remaining = created.json()["remaining_stock"]

    service.stop()
    service.start()

    with make_client(service.base_url, 10.0) as client:
        detail = client.get(f"/reservations/{request_id}")
        product = client.get("/products/CABLE")

    assert detail.status_code == 200
    assert detail.json()["quantity"] == 2
    assert product.json()["stock"] == remaining


def test_repeat_after_restart_is_still_idempotent(service: ServiceProcess):
    request_id = _rid("persist2")
    payload = {"request_id": request_id, "sku": "MASK", "quantity": 1}

    with make_client(service.base_url, 10.0) as client:
        first = client.post("/reserve", json=payload)
        assert first.status_code == 200
        stock_before = client.get("/products/MASK").json()["stock"]

    service.stop()
    service.start()

    with make_client(service.base_url, 10.0) as client:
        again = client.post("/reserve", json=payload)
        stock_after = client.get("/products/MASK").json()["stock"]

    assert again.status_code == 200
    assert again.json()["idempotent_replay"] is True
    assert stock_after == stock_before


def test_failed_reservation_does_not_change_stock(service: ServiceProcess):
    request_id = _rid("fail")
    with make_client(service.base_url, 10.0) as client:
        before = client.get("/products/TONER").json()["stock"]
        failed = client.post(
            "/reserve",
            json={"request_id": request_id, "sku": "TONER", "quantity": before + 5},
        )
        after = client.get("/products/TONER").json()["stock"]
        record = client.get(f"/reservations/{request_id}")

    assert failed.status_code == 409
    assert failed.json()["error"]["code"] == "insufficient_stock"
    assert after == before
    assert record.status_code == 404
