"""生成 Node-RED 流程 JSON（把 web/orders.html 嵌入 Template 节点）。

手写大段流程 JSON 容易出错，改用本脚本生成，保证可重复：
    python -m scripts.gen_flows
输出：
    flows/baseline.json  最小 HTTP 输入/响应流程
    flows/orders.json    订单编排 + 查询代理 + 页面
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB_DIR = ROOT / "web"
FLOW_DIR = ROOT / "flows"

SERVICE = "http://127.0.0.1:8001"
TAB = "tab-orders"

VALIDATE_JS = r"""
const p = msg.payload || {};
const order = {
    request_id: typeof p.request_id === "string" ? p.request_id.trim() : "",
    sku: typeof p.sku === "string" ? p.sku.trim().toUpperCase() : "",
    quantity: p.quantity
};
const errors = [];
if (!/^[A-Za-z0-9_-]{4,40}$/.test(order.request_id)) {
    errors.push("request_id 只允许字母/数字/下划线/连字符，长度 4-40");
}
if (!/^[A-Z]{2,20}$/.test(order.sku)) {
    errors.push("sku 必须是 2-20 位大写字母");
}
if (!Number.isInteger(order.quantity) || order.quantity < 1 || order.quantity > 1000) {
    errors.push("quantity 必须是 1-1000 的整数");
}
msg.headers = { "content-type": "application/json; charset=utf-8" };
if (errors.length) {
    msg.statusCode = 400;
    msg.payload = { error: { code: "invalid_request", message: errors.join("; ") } };
    return [null, msg];
}
msg.order = order;
return [msg, null];
"""

PREPARE_RESERVE_JS = r"""
const order = msg.order;
msg.method = "POST";
msg.url = "http://127.0.0.1:8001/reserve";
msg.headers = { "content-type": "application/json" };
msg.payload = JSON.stringify(order);
return msg;
"""

BRANCH_OK_JS = r"""
msg.headers = { "content-type": "application/json; charset=utf-8" };
msg.payload = Object.assign({ handled_by: "node-red" }, msg.payload);
return msg;
"""

BRANCH_CONFLICT_JS = r"""
msg.headers = { "content-type": "application/json; charset=utf-8" };
msg.payload = Object.assign({ handled_by: "node-red", business_reject: true }, msg.payload);
return msg;
"""

BRANCH_FAIL_JS = r"""
msg.headers = { "content-type": "application/json; charset=utf-8" };
if (!msg.payload || !msg.payload.error) {
    msg.payload = {
        error: {
            code: "upstream_failure",
            message: "库存服务返回异常状态 " + msg.statusCode
        }
    };
}
msg.payload.dependency = "inventory-service";
return msg;
"""

CATCH_JS = r"""
msg.statusCode = 502;
msg.headers = { "content-type": "application/json; charset=utf-8" };
msg.payload = {
    error: {
        code: "workflow_error",
        message: "工作流节点异常：" + String((msg.error && msg.error.message) || "unknown")
    }
};
return msg;
"""

BUILD_URL_JS = r"""
const query = msg.req.query || {};
const qs = new URLSearchParams(query).toString();
const target = msg.req.path.replace(/^\/api/, "");
msg.url = "http://127.0.0.1:8001" + target + (qs ? "?" + qs : "");
msg.method = "GET";
msg.headers = {};
return msg;
"""

PASS_THROUGH_JS = r"""
msg.headers = { "content-type": "application/json; charset=utf-8" };
if (msg.payload === undefined || msg.payload === null || msg.payload === "") {
    msg.payload = { error: { code: "empty_response", message: "库存服务返回空响应" } };
}
return msg;
"""


def http_in(node_id: str, name: str, url: str, method: str, x: int, y: int, target: str) -> dict:
    return {
        "id": node_id,
        "type": "http in",
        "z": TAB,
        "name": name,
        "url": url,
        "method": method,
        "upload": False,
        "swaggerDoc": "",
        "x": x,
        "y": y,
        "wires": [[target]],
    }


def function(node_id: str, name: str, code: str, x: int, y: int, targets: list[list[str]], outputs: int = 1) -> dict:
    return {
        "id": node_id,
        "type": "function",
        "z": TAB,
        "name": name,
        "func": code.strip() + "\n",
        "outputs": outputs,
        "timeout": 10,
        "noerr": 0,
        "initialize": "",
        "finalize": "",
        "libs": [],
        "x": x,
        "y": y,
        "wires": targets,
    }


def http_response(node_id: str, name: str, x: int, y: int) -> dict:
    return {
        "id": node_id,
        "type": "http response",
        "z": TAB,
        "name": name,
        "statusCode": "",
        "headers": {},
        "x": x,
        "y": y,
        "wires": [],
    }


def build_orders_flow(page_html: str) -> list[dict]:
    nodes: list[dict] = [
        {"id": TAB, "type": "tab", "label": "订单工作流", "disabled": False, "info": ""},
        # ---- 主链路 ----
        http_in("n-in-orders", "POST /api/orders", "/api/orders", "post", 140, 120, "n-validate"),
        function(
            "n-validate", "校验订单", VALIDATE_JS, 340, 120,
            [["n-prepare-reserve"], ["n-bad"]], outputs=2,
        ),
        function(
            "n-prepare-reserve", "准备调用库存服务", PREPARE_RESERVE_JS, 560, 100,
            [["n-req-reserve"]],
        ),
        {
            "id": "n-req-reserve",
            "type": "http request",
            "z": TAB,
            "name": "POST /reserve（5s 超时）",
            "method": "use",
            "ret": "obj",
            "paytoqs": "ignore",
            "url": "",
            "tls": "",
            "persist": False,
            "proxy": "",
            "insecureHTTPParser": False,
            "authType": "",
            "senderr": False,
            "headers": [],
            "reqTimeout": 5000,
            "x": 800,
            "y": 100,
            "wires": [["n-switch"]],
        },
        {
            "id": "n-switch",
            "type": "switch",
            "z": TAB,
            "name": "按状态码分支",
            "property": "statusCode",
            "propertyType": "msg",
            "rules": [
                {"t": "eq", "v": "200", "vt": "num"},
                {"t": "eq", "v": "409", "vt": "num"},
                {"t": "else"},
            ],
            "checkall": "false",
            "repair": False,
            "outputs": 3,
            "x": 1040,
            "y": 100,
            "wires": [["n-branch-ok"], ["n-branch-conflict"], ["n-branch-fail"]],
        },
        function("n-branch-ok", "成功响应", BRANCH_OK_JS, 1240, 40, [["n-res-orders"]]),
        function("n-branch-conflict", "业务拒绝（409）", BRANCH_CONFLICT_JS, 1240, 120, [["n-res-orders"]]),
        function("n-branch-fail", "依赖/其他失败", BRANCH_FAIL_JS, 1240, 200, [["n-res-orders"]]),
        http_response("n-res-orders", "返回订单结果", 1440, 120),
        # ---- 校验失败 ----
        function("n-bad", "参数错误（400）", "return msg;", 560, 300, [["n-res-bad"]]),
        http_response("n-res-bad", "返回参数错误", 800, 300),
        # ---- 异常捕获 ----
        {
            "id": "n-catch",
            "type": "catch",
            "z": TAB,
            "name": "捕获节点异常",
            "scope": None,
            "uncaught": False,
            "x": 140,
            "y": 400,
            "wires": [["n-catch-fn"]],
        },
        function("n-catch-fn", "异常分类（502）", CATCH_JS, 380, 400, [["n-res-catch"]]),
        http_response("n-res-catch", "返回依赖错误", 620, 400),
        # ---- 操作页面 ----
        http_in("n-in-page", "GET /orders", "/orders", "get", 140, 520, "n-page"),
        {
            "id": "n-page",
            "type": "template",
            "z": TAB,
            "name": "订单页面",
            "field": "payload",
            "fieldType": "msg",
            "format": "handlebars",
            "syntax": "mustache",
            "template": page_html,
            "output": "str",
            "x": 360,
            "y": 520,
            "wires": [["n-res-page"]],
        },
        {
            "id": "n-res-page",
            "type": "http response",
            "z": TAB,
            "name": "返回页面",
            "statusCode": "",
            "headers": {"content-type": "text/html; charset=utf-8"},
            "x": 600,
            "y": 520,
            "wires": [],
        },
        # ---- 查询代理：/api/:resource ----
        http_in("n-in-api1", "GET /api/:resource", "/api/:resource", "get", 140, 660, "n-build1"),
        function("n-build1", "构造上游 URL", BUILD_URL_JS, 380, 660, [["n-req-api"]]),
        # ---- 查询代理：/api/:resource/:id ----
        http_in("n-in-api2", "GET /api/:resource/:id", "/api/:resource/:id", "get", 140, 760, "n-build2"),
        function("n-build2", "构造上游 URL（带 id）", BUILD_URL_JS, 380, 760, [["n-req-api"]]),
        {
            "id": "n-req-api",
            "type": "http request",
            "z": TAB,
            "name": "GET 库存服务",
            "method": "use",
            "ret": "obj",
            "paytoqs": "ignore",
            "url": "",
            "tls": "",
            "persist": False,
            "proxy": "",
            "insecureHTTPParser": False,
            "authType": "",
            "senderr": False,
            "headers": [],
            "x": 640,
            "y": 700,
            "wires": [["n-pass-api"]],
        },
        function("n-pass-api", "透传响应", PASS_THROUGH_JS, 860, 700, [["n-res-api"]]),
        http_response("n-res-api", "返回查询结果", 1080, 700),
    ]
    return nodes


def build_baseline_flow() -> list[dict]:
    return [
        {"id": "tab-baseline", "type": "tab", "label": "基线", "disabled": False, "info": ""},
        {
            "id": "b-in-health",
            "type": "http in",
            "z": "tab-baseline",
            "name": "GET /health",
            "url": "/health",
            "method": "get",
            "upload": False,
            "swaggerDoc": "",
            "x": 160,
            "y": 120,
            "wires": [["b-change"]],
        },
        {
            "id": "b-change",
            "type": "change",
            "z": "tab-baseline",
            "name": "设置 status=ok",
            "rules": [
                {
                    "t": "set",
                    "p": "payload",
                    "pt": "msg",
                    "to": '{"status":"ok","flow":"baseline"}',
                    "tot": "json",
                }
            ],
            "action": "",
            "property": "",
            "from": "",
            "to": "",
            "reg": False,
            "x": 380,
            "y": 120,
            "wires": [["b-res"]],
        },
        {
            "id": "b-res",
            "type": "http response",
            "z": "tab-baseline",
            "name": "返回 JSON",
            "statusCode": "",
            "headers": {},
            "x": 600,
            "y": 120,
            "wires": [],
        },
    ]


def main() -> int:
    page = (WEB_DIR / "orders.html").read_text(encoding="utf-8")
    FLOW_DIR.mkdir(parents=True, exist_ok=True)

    orders_path = FLOW_DIR / "orders.json"
    orders_path.write_text(
        json.dumps(build_orders_flow(page), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    baseline_path = FLOW_DIR / "baseline.json"
    baseline_path.write_text(
        json.dumps(build_baseline_flow(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"已生成：{orders_path}（{len(build_orders_flow(page))} 个节点）")
    print(f"已生成：{baseline_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
