# 第三方来源与许可证说明

## 上游开源项目

| 项目 | 仓库 | 固定版本 | 许可证 | 本项目的使用方式 |
| --- | --- | --- | --- | --- |
| Node-RED | https://github.com/node-red/node-red | 5.0.7（`package.json` 固定） | Apache-2.0 | 作为工作流运行时，使用其 HTTP In / Function / Switch / HTTP Request / HTTP Response / Catch / Template 节点 |
| FastAPI | https://github.com/fastapi/fastapi | 0.115.12 | MIT | 作为库存服务的 HTTP 框架 |
| Uvicorn | https://github.com/encode/uvicorn | 0.34.3 | BSD-3-Clause | ASGI 服务器 |

## 依赖清单

Python 依赖见 `requirements.txt`（由 `pip freeze` 生成），Node 依赖见 `package.json` 与 `package-lock.json`。

主要间接依赖：

- Pydantic（MIT）—— 请求体校验
- Starlette（BSD-3-Clause）—— FastAPI 底层
- httpx（BSD-3-Clause）、pytest（MIT）—— 测试

## 数据与文档

- `service/seed.json` 中的 12 种商品、库存与类别上限，以及 `tests/` 中的测试用例，均为本项目作者为课程演示编写的**虚构数据**，不含真实库存、真实人员或商业信息。
- `data/` 下的 SQLite 数据库与 Node-RED userDir 属于运行时产物，不随仓库分发。

## 个人实现范围

- `service/app.py`、`service/db.py`、`service/seed.py`：数据模型、事务、幂等、规则版本；
- `web/orders.html`：操作页面；
- `scripts/gen_flows.py` 与生成的 `flows/*.json`：流程编排、分支与错误处理；
- `tests/`：28 项自动化测试；
- `scripts/*.ps1`：初始化、启动与一键测试。

未修改 Node-RED 或 FastAPI 上游源码，未把框架或节点自带能力声称为本人开发成果。
