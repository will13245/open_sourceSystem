"""界面与自主扩展测试（对应 PDF：≥5 项；规则列表、版本递增、上限拦截、同商品两种数量、版本记录）。"""

from __future__ import annotations

import uuid

import httpx
import pytest


def _rid(prefix: str = "rule") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}"


@pytest.fixture()
def restore_misc_rule(api: httpx.Client):
    original = next(
        item for item in api.get("/rules").json()["items"] if item["category"] == "misc"
    )["max_quantity"]
    yield original
    api.put("/rules/misc", json={"max_quantity": original})


def test_rules_are_listed_with_version(api):
    response = api.get("/rules")

    assert response.status_code == 200
    body = response.json()
    assert isinstance(body["version"], int)
    assert body["version"] >= 1
    categories = {item["category"] for item in body["items"]}
    assert {"stationery", "electronics", "consumable", "misc"} <= categories


def test_update_rule_bumps_version(api, restore_misc_rule):
    before = api.get("/rules").json()["version"]

    updated = api.put("/rules/misc", json={"max_quantity": 4})

    assert updated.status_code == 200
    assert updated.json()["version"] == before + 1
    assert api.get("/rules").json()["version"] == before + 1


def test_quantity_above_limit_is_rejected(api, restore_misc_rule):
    api.put("/rules/misc", json={"max_quantity": 2})

    response = api.post(
        "/reserve", json={"request_id": _rid("over"), "sku": "MUG", "quantity": 3}
    )

    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "quantity_limit_exceeded"
    assert error["max_quantity"] == 2


def test_same_sku_two_quantities_prove_rule(api, restore_misc_rule):
    """同一商品、两种数量：允许范围内的成功，超限的被拒绝。"""
    api.put("/rules/misc", json={"max_quantity": 2})
    allowed = api.post(
        "/reserve", json={"request_id": _rid("ok"), "sku": "MUG", "quantity": 2}
    )
    denied = api.post(
        "/reserve", json={"request_id": _rid("no"), "sku": "MUG", "quantity": 3}
    )

    assert allowed.status_code == 200
    assert denied.status_code == 409
    assert denied.json()["error"]["code"] == "quantity_limit_exceeded"


def test_reservation_records_rule_version(api, restore_misc_rule):
    api.put("/rules/misc", json={"max_quantity": 5})
    current_version = api.get("/rules").json()["version"]

    created = api.post(
        "/reserve", json={"request_id": _rid("ver"), "sku": "MUG", "quantity": 1}
    )

    assert created.status_code == 200
    assert created.json()["rule_version"] == current_version
