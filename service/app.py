"""库存服务：商品查询、库存预留（事务 + 幂等）、记录查询、领用上限规则。

只由本服务访问 SQLite；Node-RED 通过 HTTP 调用，不直接改表。
"""

from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

from service.db import connect, get_rules_version, init_db

REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9_-]{4,40}$")

app = FastAPI(title="Inventory Service", version="1.0.0")


# ---------------------------------------------------------------- 模型


class ReserveRequest(BaseModel):
    request_id: str = Field(min_length=4, max_length=40)
    sku: str = Field(min_length=2, max_length=20)
    quantity: int = Field(ge=1, le=1000)

    @field_validator("request_id")
    @classmethod
    def check_request_id(cls, value: str) -> str:
        if not REQUEST_ID_RE.match(value):
            raise ValueError("request_id 只允许字母、数字、下划线和连字符，长度 4-40")
        return value

    @field_validator("sku")
    @classmethod
    def upper_sku(cls, value: str) -> str:
        return value.strip().upper()


class RuleUpdate(BaseModel):
    max_quantity: int = Field(ge=1, le=1000)


# ---------------------------------------------------------------- 错误格式


@app.exception_handler(HTTPException)
async def http_error_handler(_: Request, exc: HTTPException) -> JSONResponse:
    """统一为 {"error": {code, message, ...}}，便于 Node-RED 按状态码与 code 分支。"""
    detail = exc.detail
    if isinstance(detail, dict):
        body = detail
    else:
        body = {"code": "error", "message": str(detail)}
    return JSONResponse(status_code=exc.status_code, content={"error": body})


# ---------------------------------------------------------------- 基础


@app.on_event("startup")
def startup() -> None:
    connection = connect()
    try:
        init_db(connection)
    finally:
        connection.close()


@app.get("/health")
def health() -> dict:
    connection = connect()
    try:
        connection.execute("SELECT 1").fetchone()
        count = connection.execute("SELECT COUNT(*) AS n FROM products").fetchone()["n"]
    finally:
        connection.close()
    return {"status": "ok", "db": "ok", "products": count}


# ---------------------------------------------------------------- 商品


@app.get("/products")
def list_products() -> dict:
    connection = connect()
    try:
        rows = connection.execute(
            "SELECT sku, name, category, stock, price_cents FROM products ORDER BY sku"
        ).fetchall()
    finally:
        connection.close()
    return {"items": [dict(row) for row in rows]}


@app.get("/products/{sku}")
def get_product(sku: str) -> dict:
    key = sku.strip().upper()
    connection = connect()
    try:
        row = connection.execute(
            "SELECT sku, name, category, stock, price_cents FROM products WHERE sku = ?",
            (key,),
        ).fetchone()
    finally:
        connection.close()
    if row is None:
        raise HTTPException(
            status_code=404, detail={"code": "unknown_sku", "message": f"商品不存在：{key}"}
        )
    return dict(row)


# ---------------------------------------------------------------- 预留（核心）


@app.post("/reserve")
def reserve(payload: ReserveRequest) -> dict:
    """同一事务内：查既有请求 → 校验规则 → 条件扣减 → 写预留记录。

    影响行数为 0 表示库存不足，绝不返回成功。
    """
    connection = connect()
    try:
        connection.execute("BEGIN IMMEDIATE")

        existing = connection.execute(
            "SELECT * FROM reservations WHERE request_id = ?", (payload.request_id,)
        ).fetchone()
        if existing is not None:
            connection.execute("COMMIT")
            if existing["sku"] == payload.sku and existing["quantity"] == payload.quantity:
                return _reservation_payload(existing, idempotent_replay=True)
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "request_conflict",
                    "message": "同一 request_id 已用于不同的请求内容",
                    "request_id": payload.request_id,
                    "existing": {
                        "sku": existing["sku"],
                        "quantity": existing["quantity"],
                    },
                },
            )

        product = connection.execute(
            "SELECT * FROM products WHERE sku = ?", (payload.sku,)
        ).fetchone()
        if product is None:
            connection.execute("ROLLBACK")
            raise HTTPException(
                status_code=404,
                detail={"code": "unknown_sku", "message": f"商品不存在：{payload.sku}"},
            )

        rule_version = get_rules_version(connection)
        rule = connection.execute(
            "SELECT max_quantity FROM rules WHERE category = ?", (product["category"],)
        ).fetchone()
        limit = rule["max_quantity"] if rule else None
        if limit is not None and payload.quantity > limit:
            connection.execute("ROLLBACK")
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "quantity_limit_exceeded",
                    "message": f"超过类别 {product['category']} 的单次领用上限 {limit}",
                    "max_quantity": limit,
                    "rule_version": rule_version,
                },
            )

        cursor = connection.execute(
            "UPDATE products SET stock = stock - ? WHERE sku = ? AND stock >= ?",
            (payload.quantity, payload.sku, payload.quantity),
        )
        if cursor.rowcount == 0:
            connection.execute("ROLLBACK")
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "insufficient_stock",
                    "message": "库存不足",
                    "sku": payload.sku,
                    "available": product["stock"],
                    "requested": payload.quantity,
                },
            )

        remaining = connection.execute(
            "SELECT stock FROM products WHERE sku = ?", (payload.sku,)
        ).fetchone()["stock"]
        created_at = datetime.now(timezone.utc).isoformat()

        connection.execute(
            "INSERT INTO reservations "
            "(request_id, sku, quantity, status, remaining_after, rule_version, created_at) "
            "VALUES (?, ?, ?, 'reserved', ?, ?, ?)",
            (
                payload.request_id,
                payload.sku,
                payload.quantity,
                remaining,
                rule_version,
                created_at,
            ),
        )
        connection.execute("COMMIT")

        row = connection.execute(
            "SELECT * FROM reservations WHERE request_id = ?", (payload.request_id,)
        ).fetchone()
        return _reservation_payload(row, idempotent_replay=False)

    except HTTPException:
        raise
    except sqlite3.Error as exc:
        try:
            connection.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        raise HTTPException(
            status_code=503, detail={"code": "db_error", "message": str(exc)}
        ) from exc
    finally:
        connection.close()


def _reservation_payload(row: sqlite3.Row, idempotent_replay: bool) -> dict:
    return {
        "request_id": row["request_id"],
        "sku": row["sku"],
        "quantity": row["quantity"],
        "status": row["status"],
        "remaining_stock": row["remaining_after"],
        "rule_version": row["rule_version"],
        "created_at": row["created_at"],
        "idempotent_replay": idempotent_replay,
    }


# ---------------------------------------------------------------- 记录查询


@app.get("/reservations")
def list_reservations(
    status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict:
    connection = connect()
    try:
        if status:
            rows = connection.execute(
                "SELECT * FROM reservations WHERE status = ? "
                "ORDER BY created_at DESC LIMIT ?",
                (status, limit),
            ).fetchall()
        else:
            rows = connection.execute(
                "SELECT * FROM reservations ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
    finally:
        connection.close()
    return {"items": [_reservation_payload(row, False) for row in rows]}


@app.get("/reservations/{request_id}")
def get_reservation(request_id: str) -> dict:
    connection = connect()
    try:
        row = connection.execute(
            "SELECT * FROM reservations WHERE request_id = ?", (request_id,)
        ).fetchone()
    finally:
        connection.close()
    if row is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "unknown_request", "message": f"未找到记录：{request_id}"},
        )
    return _reservation_payload(row, False)


# ---------------------------------------------------------------- 自主扩展：领用上限规则


@app.get("/rules")
def list_rules() -> dict:
    connection = connect()
    try:
        version = get_rules_version(connection)
        rows = connection.execute(
            "SELECT category, max_quantity, updated_at FROM rules ORDER BY category"
        ).fetchall()
    finally:
        connection.close()
    return {"version": version, "items": [dict(row) for row in rows]}


@app.put("/rules/{category}")
def update_rule(category: str, payload: RuleUpdate) -> dict:
    """更新类别上限并递增全局规则版本；版本会记录到后续每条预留上。"""
    key = category.strip().lower()
    moment = datetime.now(timezone.utc).isoformat()
    connection = connect()
    try:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute(
            "INSERT INTO rules (category, max_quantity, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT(category) DO UPDATE SET "
            "max_quantity = excluded.max_quantity, updated_at = excluded.updated_at",
            (key, payload.max_quantity, moment),
        )
        new_version = get_rules_version(connection) + 1
        connection.execute(
            "UPDATE meta SET value = ? WHERE key = 'rules_version'", (str(new_version),)
        )
        connection.execute(
            "INSERT INTO rule_history (category, max_quantity, version, updated_at) "
            "VALUES (?, ?, ?, ?)",
            (key, payload.max_quantity, new_version, moment),
        )
        connection.execute("COMMIT")
    except sqlite3.Error as exc:
        try:
            connection.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        raise HTTPException(
            status_code=503, detail={"code": "db_error", "message": str(exc)}
        ) from exc
    finally:
        connection.close()
    return {"category": key, "max_quantity": payload.max_quantity, "version": new_version}
