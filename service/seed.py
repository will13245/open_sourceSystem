"""种子数据：12 种商品（含充足、低库存、零库存）+ 类别领用上限。

用法：
    python -m service.seed            # 幂等写入，不覆盖已有库存
    python -m service.seed --reset    # 清空业务表后重建（仅用于测试库）
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from service.db import connect, init_db

SEED_FILE = Path(__file__).resolve().parent / "seed.json"


def seed(reset: bool = False) -> dict:
    data = json.loads(SEED_FILE.read_text(encoding="utf-8"))
    moment = datetime.now(timezone.utc).isoformat()
    connection = connect()
    try:
        init_db(connection)
        connection.execute("BEGIN IMMEDIATE")
        if reset:
            for table in ("reservations", "rule_history", "rules", "products"):
                connection.execute(f"DELETE FROM {table}")
            connection.execute("UPDATE meta SET value = '1' WHERE key = 'rules_version'")

        for product in data["products"]:
            connection.execute(
                "INSERT OR IGNORE INTO products (sku, name, category, stock, price_cents) "
                "VALUES (?, ?, ?, ?, ?)",
                (
                    product["sku"],
                    product["name"],
                    product["category"],
                    product["stock"],
                    product["price_cents"],
                ),
            )

        for rule in data["rules"]:
            connection.execute(
                "INSERT OR IGNORE INTO rules (category, max_quantity, updated_at) "
                "VALUES (?, ?, ?)",
                (rule["category"], rule["max_quantity"], moment),
            )

        connection.execute("COMMIT")
        products = connection.execute("SELECT COUNT(*) AS n FROM products").fetchone()["n"]
        rules = connection.execute("SELECT COUNT(*) AS n FROM rules").fetchone()["n"]
    finally:
        connection.close()
    return {"products": products, "rules": rules}


def main() -> int:
    parser = argparse.ArgumentParser(description="写入库存种子数据")
    parser.add_argument("--reset", action="store_true", help="先清空业务表")
    args = parser.parse_args()
    result = seed(reset=args.reset)
    print(f"种子完成：商品 {result['products']} 个，类别规则 {result['rules']} 条")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
