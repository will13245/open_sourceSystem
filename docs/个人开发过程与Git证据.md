# 个人开发过程与 Git 证据对照表

## 一、阶段与提交对照

| 阶段 | 内容 | 主要文件 | 提交信息 |
| --- | --- | --- | --- |
| 基线 | 仓库骨架、固定 Node-RED 5.0.7、依赖锁、许可证与第三方清单 | `.gitignore`、`package.json`、`package-lock.json`、`settings.js`、`service/requirements.txt`、`LICENSE`、`NOTICE.md` | `chore: initialize project scaffold with pinned node-red` |
| 核心服务 | 商品/库存/预留模型、SQLite 事务、幂等、类别上限与规则版本、种子数据 | `service/db.py`、`service/app.py`、`service/seed.py`、`service/seed.json` | `feat(service): add inventory service with transactions idempotency and limits` |
| 编排与页面 | Node-RED 流程生成、校验分支、状态码三分支、Catch 兜底 502、查询代理、操作页面 | `scripts/gen_flows.py`、`flows/orders.json`、`flows/baseline.json`、`web/orders.html` | `feat(workflow): add node-red orchestration page and generated flows` |
| 测试 | 契约 8、幂等 5、故障 4、编排 6、界面与自主 5，共 28 项 | `tests/` | `test: add 28 pytest cases covering contract idempotency fault and orchestration` |
| 脚本 | 初始化、启动服务、启动 Node-RED、一键测试 | `scripts/*.ps1` | `chore: add init start and test scripts` |
| 文档 | README、接口与状态说明、自主功能记录、实验报告、本证据表 | `README.md`、`docs/` | `docs: add readme api spec autonomy record and experiment report` |

## 二、提交数说明

- 要求：至少 5 个可解释的非合并 Commit。
- 实际：6 个非合并提交，覆盖基线、核心功能（含自主扩展）、编排、测试、脚本与文档。

## 三、Issue 与 PR

| 类型 | 说明 |
| --- | --- |
| Issue 1 | 服务契约与数据归属：请求字段、状态码、库存与预留归属 |
| Issue 2 | 幂等与事务边界：同号同体/同号异体判定、条件扣减、并发不超卖 |
| Issue 3 | 自主功能验收：类别上限、规则版本、同商品两数量证明 |
| PR | `feat: order workflow with inventory service and idempotent reservations`，关联上述 Issue，附 28 项测试与故障证据 |

## 四、可重复执行的验收命令

```powershell
git log --oneline --graph --decorate --all -n 30
git shortlog -sne HEAD
git remote -v
.\scripts\init.ps1
.\scripts\run-tests.ps1
```

## 五、证据文件位置

| 证据 | 位置 |
| --- | --- |
| 全量测试日志 | `artifacts/tests/pytest.log` |
| 仅服务层测试日志 | `artifacts/tests/pytest-service.log` |
| 流程文件 | `flows/orders.json`、`flows/baseline.json` |
| 数据库 Schema 与种子 | `service/db.py`、`service/seed.json` |
| Git 日志 | `artifacts/git/git-log.txt` |
| Git 贡献统计 | `artifacts/git/git-shortlog.txt` |
| 远程配置 | `artifacts/git/remotes.txt` |
