# 开源工作流自动化与服务集成系统

用 **Node-RED 5.0.7** 编排订单处理，调用**独立 FastAPI 库存服务**完成库存预留与记录查询：两个进程通过 HTTP 契约连接，库存与预留记录由服务端 **SQLite 事务**持久化，同一 `request_id` 不重复扣减，依赖不可用时不会伪造成功。

> 课程实验06 交付物。按本人要求**未制作 PPT**。

## 目标用户与问题场景

- 面向实验室/行政的**物资领用**场景：申请人填写商品与数量，系统校验后调用库存服务扣减并留下可查询记录。
- 痛点：把校验、分支、外部服务调用、持久化和异常反馈串起来时，容易出现"重复提交扣两次""服务挂了还返回成功""记录查不到"。
- 本系统把这些约束落到代码与测试里：事务 + 幂等 + 状态码契约 + 异常分支。

## 技术栈与版本

| 组件 | 版本 | 许可证 |
| --- | --- | --- |
| Node.js | 22.23.2（要求 ≥ 22.9） | MIT |
| Node-RED | 5.0.7（固定） | Apache-2.0 |
| Python | 3.12.7 | PSF |
| FastAPI | 0.115.12 | MIT |
| Uvicorn | 0.34.3 | BSD-3-Clause |
| Pydantic | 2.x（FastAPI 依赖） | MIT |
| SQLite | Python 内置 sqlite3 | Public Domain |
| httpx / pytest | 0.28.1 / 8.3.5 | BSD-3-Clause / MIT |

## 系统架构

```mermaid
flowchart LR
  U[用户浏览器] -->|GET /orders| P[Node-RED 页面]
  P -->|POST /api/orders| W[Node-RED 工作流]
  W --> V[Function 校验]
  V -->|非法| R400[400 invalid_request]
  V -->|合法| H[HTTP Request 5s 超时]
  H --> S[FastAPI 库存服务 :8001]
  S --> DB[(SQLite: products / reservations / rules)]
  H -->|200| OK[成功]
  H -->|409| C[业务拒绝]
  H -->|404 / 5xx| E[依赖失败]
  H -.网络异常/超时.-> CATCH[Catch → 502]
  P -->|GET /api/products /api/reservations| W
  W --> S
```

**边界与数据归属**

| 职责 | 归属 |
| --- | --- |
| 输入校验、分支、错误反馈、页面 | Node-RED |
| 商品、库存、预留记录、领用上限规则 | FastAPI 库存服务 |
| SQLite 读写 | 仅库存服务；Node-RED 不跨服务改表 |
| `request_id` | 贯通页面、流程、服务与日志，但**不作为登录凭据** |

## 目录结构

```
open_sourceSystem/
├─ flows/
│  ├─ baseline.json      # 最小 HTTP 输入/响应流程（GET /health）
│  └─ orders.json        # 订单编排 + 查询代理 + 页面（由 scripts/gen_flows.py 生成）
├─ web/orders.html       # 操作页面源码（构建时嵌入 Template 节点）
├─ service/
│  ├─ app.py             # FastAPI 路由：商品 / 预留 / 记录 / 规则
│  ├─ db.py              # SQLite 连接、建表、规则版本
│  ├─ seed.py            # 种子数据写入
│  ├─ seed.json          # 12 种商品 + 4 条类别上限
│  └─ requirements.txt
├─ tests/                # 28 项 pytest（契约/幂等/故障/编排/规则）
├─ scripts/              # 初始化、启动、测试、流程生成
├─ settings.js           # Node-RED 配置（回环监听、文件 Context）
├─ package.json          # node-red 5.0.7 固定依赖
├─ docs/                 # 实验报告、接口说明、自主功能记录、Git 证据
└─ README.md / NOTICE.md / LICENSE
```

## 环境要求

```powershell
node --version     # >= 22.9（实测 22.23.2）
npm --version      # 10.9.8
python --version   # 3.12.7
git --version      # 2.49
```

无需 Docker、GPU、云账号或收费 API。

## 安装与初始化

```powershell
# 一键初始化：建虚拟环境、装 Python 依赖、npm ci、生成流程、写入种子
.\scripts\init.ps1
```

等价手动步骤：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r service\requirements.txt
npm ci
.\.venv\Scripts\python.exe -m scripts.gen_flows
.\.venv\Scripts\python.exe -m service.seed --reset
```

## 启动（两个进程，注意顺序）

```powershell
# 终端 1：先启动库存服务
.\scripts\start-service.ps1          # http://127.0.0.1:8001

# 终端 2：再启动 Node-RED
.\scripts\start-nodered.ps1          # http://127.0.0.1:1880
```

打开 **http://127.0.0.1:1880/orders** 即可操作页面。

| 服务 | 端口 | 健康检查 |
| --- | --- | --- |
| 库存服务 | 8001 | `GET /health`、`GET /docs` |
| Node-RED | 1880 | `GET /api/products`、`GET /orders` |
| 编辑器（不对最终用户开放） | 1880 | `/editor` |

停止：两个终端各按 `Ctrl+C`；或 `Stop-Process` 结束对应 `node` / `python` 进程。

## 演示数据

`service/seed.json` 含 12 种商品，覆盖三种库存状态：

| 状态 | 示例 |
| --- | --- |
| 充足 | BOOK 50、PEN 200、MASK 120 |
| 低库存 | GLOVE 3、BADGE 2、KEYBOARD 6 |
| 零库存 | USBHUB 0 |

类别领用上限（自主功能）：stationery 10、electronics 5、consumable 20、misc 10。

## 完整 Demo 流程

1. 打开 `/orders`，页面顶部显示当前**规则版本**与各类上限。
2. 选 `BOOK`、数量 2，点「提交申请」→ 绿色提示"申请成功…剩余库存 xx"。
3. 再点一次（编号不变）→ 提示"重复请求，未重复扣减"，库存不再减少。
4. 选 `USBHUB`（零库存）→ 黄色提示"业务拒绝（409）insufficient_stock"。
5. 把数量改成 0 → 红色提示 400 `invalid_request`（工作流内校验，未调用服务）。
6. 手动改编号为同一个但把数量改成 3 → 409 `request_conflict`。
7. 底部列表按状态筛选、点击任意行查看详情。
8. 停掉库存服务后再提交 → 502 `workflow_error`，不会显示成功。

## 测试

```powershell
# 推荐：脚本会自动拉起库存服务与 Node-RED，跑完再关掉
.\scripts\run-tests.ps1
```

| 文件 | 项数 | 覆盖 |
| --- | --- | --- |
| `tests/test_service_contract.py` | 8 | 健康、商品列表/详情、未知 SKU、预留成功后字段、非法数量 422、非法编号 422、记录列表/详情/未知、状态筛选 |
| `tests/test_inventory_idempotency.py` | 5 | 重复不重复扣减、同号异体冲突、零库存、临界清空、6 并发不超卖 |
| `tests/test_fault_recovery.py` | 4 | 服务停止不可用、重启记录保留、重启后仍幂等、失败不改库存 |
| `tests/test_orchestration.py` | 6 | 成功链路、工作流 400、409 透传、404 透传、商品代理、页面服务 |
| `tests/test_ui_and_rules.py` | 5 | 规则列表与版本、更新递增版本、超限拦截、同商品两数量、记录规则版本 |

**实测结果（2026-11-30）**：`28 passed in 18.23s`（Node-RED 未启动时编排 6 项自动跳过）。

手工故障证据：

```
# 停掉库存服务后经 Node-RED 提交
status=502
{"error":{"code":"workflow_error","message":"工作流节点异常：RequestError: connect ECONNREFUSED 127.0.0.1:8001"}}
```

## 接口与状态码

完整说明见 `docs/接口与状态说明.md`。

| 接口 | 说明 |
| --- | --- |
| `GET /health` | 服务与数据库健康 |
| `GET /products`、`GET /products/{sku}` | 商品与库存 |
| `POST /reserve` | 预留库存（事务 + 幂等 + 上限校验） |
| `GET /reservations`、`GET /reservations/{request_id}` | 记录查询 |
| `GET /rules`、`PUT /rules/{category}` | 自主功能：类别上限与版本 |

| 状态码 | 含义 |
| --- | --- |
| 200 | 成功（重复请求返回 `idempotent_replay: true`） |
| 400 | 工作流层参数错误 `invalid_request` |
| 404 | 未知商品 `unknown_sku` / 未知记录 `unknown_request` |
| 409 | `insufficient_stock` / `request_conflict` / `quantity_limit_exceeded` |
| 422 | 请求体不符合 Schema（FastAPI 校验） |
| 502 | Node-RED 捕获网络异常或超时 `workflow_error` |
| 503 | 服务端数据库错误 `db_error` |

## 二次开发内容（与上游基线的差异）

Node-RED 与 FastAPI 本身只提供节点和框架能力，本人实现的部分：

1. **商品/库存/预留数据模型与事务**：`BEGIN IMMEDIATE` + 条件更新 `stock >= ?`，影响行数为 0 即判库存不足，杜绝负库存。
2. **服务端幂等**：`request_id` 唯一约束 + 同事务内先查后写；同号同体返回 `idempotent_replay`，同号异体返回 409。
3. **类别领用上限（自主扩展）**：`rules` 表 + 全局 `rules_version`，每次预留记录所用版本，更新规则即递增版本并留 `rule_history`。
4. **编排分支与异常分类**：Function 校验 → Switch 按状态码三分支 → 统一 HTTP Response；Catch 兜底 502，HTTP Request 节点 `reqTimeout=5000`。
5. **真实操作页面**：同源调用，提交中禁用按钮，`textContent` 渲染避免注入，筛选与详情齐全。
6. **可复现流程**：`scripts/gen_flows.py` 由 HTML 源码生成流程 JSON，避免手改连线。

> 未把 Node-RED 内置节点或 FastAPI 框架能力写成本人成果。

## 关键设计说明

- **Context 与 SQLite 的区别**：Node-RED 文件 Context 有缓存与定期刷盘窗口，适合流程内临时状态，**不能替代库存一致性**；库存与预留一律写 SQLite 事务，事务成功后才返回。
- **超时语义**：超时意味着结果未知，不等于对方没有执行。系统不自动重试库存操作；先按 `request_id` 查询再决定，这是不返回无依据结论的前提。
- **流程导入导出**：`npm run gen:flows` 重新生成；也可以在编辑器里「导入」`flows/orders.json` 后 Deploy。
- **userDir**：`data/node-red`（已忽略入库），流程文件通过命令行显式指定，避免误用全局配置。
- **数据库路径**：默认 `service/data/inventory.db`，可用环境变量 `INVENTORY_DB` 覆盖（测试即用此方式隔离）。
- **备份**：停服务后复制 `service/data/inventory.db` 即可；WAL 模式下同时复制 `-wal`、`-shm`。
- **凭据管理**：本项目无需外部凭据；`settings.js` 未保存任何密钥，流程 JSON 不含凭据。若后续接入认证，使用 `credentialSecret` 与 Node-RED 凭据存储。

## 个人开发记录

见 `docs/个人开发过程与Git证据.md`（提交与 Issue/PR 对照）。

## 上游与第三方

见 `NOTICE.md`。

## 已知限制

- SQLite 适合课程单机场景，**不等于**已解决分布式事务；并发测试仅针对本机单实例。
- 未实现鉴权、限流与审计日志；页面假设内网可信环境。
- `data/` 与数据库不入库，需按 README 重新初始化。
- 自动重试、批量申请、释放库存等拓展功能未实现（本次只做类别上限一项）。
