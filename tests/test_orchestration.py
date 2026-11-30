"""编排功能测试（对应 PDF：≥6 项；需 Node-RED 已启动，否则自动跳过）。

Node-RED 未就绪时跳过，避免在纯服务环境误报失败；启动方式见 README。
"""

from __future__ import annotations

import uuid

import httpx
import pytest

from tests.conftest import NODE_RED_URL, make_client


@pytest.fixture(autouse=True)
def require_node_red(node_red_up):
    if not node_red_up:
        pytest.skip("Node-RED 未启动（127.0.0.1:1880），跳过编排测试")


@pytest.fixture()
def workflow() -> httpx.Client:
    with make_client(NODE_RED_URL, 20.0) as client:
        yield client


def _rid(prefix: str = "flow") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}"


def test_order_success_basic(workflow):
    response = workflow.post(
        "/api/orders",
        json={"request_id": _rid(), "sku": "BOOK", "quantity": 1},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["handled_by"] == "node-red"
    assert body["status"] == "reserved"
    assert body["remaining_stock"] >= 0


def test_invalid_quantity_rejected_by_workflow(workflow):
    response = workflow.post(
        "/api/orders",
        json={"request_id": _rid(), "sku": "BOOK", "quantity": 0},
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_request"


def test_insufficient_stock_passes_through_as_409(workflow):
    response = workflow.post(
        "/api/orders",
        json={"request_id": _rid(), "sku": "USBHUB", "quantity": 1},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "insufficient_stock"
    assert response.json()["business_reject"] is True


def test_unknown_sku_passes_through_as_404(workflow):
    response = workflow.post(
        "/api/orders",
        json={"request_id": _rid(), "sku": "ZZZ", "quantity": 1},
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "unknown_sku"


def test_products_proxy_returns_items(workflow):
    response = workflow.get("/api/products")

    assert response.status_code == 200
    assert len(response.json()["items"]) >= 10


def test_page_is_served_by_node_red(workflow):
    response = workflow.get("/orders")

    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "物资领用申请" in response.text
    assert "提交申请" in response.text
