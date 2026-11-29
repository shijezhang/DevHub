# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 项目状态与基准

DevHub V1.0 已实现：macOS 本地 Web 应用，FastAPI + React，监听 `127.0.0.1:8765`。`docs/DevHub_V1.0_PRD_Technical_Design.md` 是产品需求、技术设计与验收的权威基准；实现冲突以其中的 V1.0 范围和安全约束为准。实际验证与限制见 `docs/VERIFICATION.md`，使用说明见 `README.md`，实施历史见 `IMPLEMENTATION_PLAN.md`，工程结构与决策见 `docs/architecture/`。

## 常用命令

仓库根目录使用 `.venv`（Python 3.12）；前端依赖在 `frontend/node_modules`。Node 若不在 PATH，脚本会尝试 `~/.local/bin`。

```bash
./scripts/setup.sh                 # 安装依赖、迁移数据库、构建前端
./start.sh                         # 生产模式：迁移 + uvicorn，打开浏览器
./scripts/dev.sh                   # Vite 5173 + FastAPI reload 8765
.venv/bin/python -m pytest backend/app/tests                 # 后端 61 项（含架构约束）
.venv/bin/python -m pytest "backend/app/tests/test_process_lifecycle.py::test_identity_mismatch_blocks_termination" -v
cd frontend && npm run check:arch  # 前端分层/事件/依赖方向检查
cd frontend && npm run test:unit   # 前端派生逻辑单测（9 项）
cd frontend && npm run build       # check:arch + tsc -b + Vite 构建
cd frontend && npm run test:e2e    # Playwright 5 项；自动构建 + 临时数据目录后端
cd frontend && npx playwright test e2e/devhub.spec.ts:35 --reporter=list  # 单条 E2E
uvx ruff check backend             # Python 静态检查（配置在 backend/pyproject.toml）
.venv/bin/python -m alembic -c backend/alembic.ini upgrade head
```

隔离运行（不碰真实应用数据）：`DEVHUB_DATA_DIR=$(mktemp -d) DEVHUB_NO_OPEN=1 ./start.sh`。`scripts/e2e-server.sh` 是 Playwright 的临时后端。

## 架构地图

后端入口 `backend/app/main.py`（`create_app` 工厂）与 `backend/app/container.py`（依赖装配）。请求层在 `api/routes/`，只做 HTTP 映射；业务在 `services/`：

- **PortScanner**：psutil TCP 扫描；macOS 无 root 时 `psutil.net_connections` 通常被拒，自动回退 `lsof`。扫描快照存内存，供 Discovery/Registry/Monitor 复用。进程元信息有短期缓存；扫描串行化。
- **DiscoveryEngine**：只读候选生产者：基于快照 + 开发目录 + 进程祖先（跳过 shell）+ 命令特征生成候选；不写数据库、不启停进程；忽略只存在内存；`sync()` 提供候选差异。认领由 ServiceRegistry 执行。
- **ProcessSupervisor**：唯一执行进程操作的模块。启动用 `Popen(argv, shell=False, start_new_session=True)`；stdout/stderr 接到独立 **log pump 进程**（`app/log_pump.py`），由泵完成轮转，DevHub 退出不会破坏服务管道。负责 PGID/UID/命令指纹记录、停止/重启、后端重启恢复、auto-start；`monitor_targets()` 提供采样身份；主进程退出但进程组仍存活时保留身份并要求停止清理；权限不足无法确认身份时进入 UNKNOWN 并拒绝未校验操作。
- **ResourceMonitor**：每轮聚合服务进程树 CPU（按逻辑核归一化为 0–100）、RSS、进程数、连接数；整机网络吞吐来自 `net_io_counters` 差值。指标只在内存。
- **ServiceRegistry**：Service 配置与登记的唯一写者（创建、认领、更新、软删除、事件），视图组装与 Keychain 协调；健康检查仍在此。端口归属委托 `port_attribution`。
- **DashboardService**：Dashboard summary/top-resources/最近事件聚合，路由只做 HTTP 映射。
- **Scheduler**（位于 `services/`）：异步扫描/采样循环（默认 3s/2s），调用 `DiscoveryEngine.sync`、`ProcessSupervisor.monitor_targets`、`ResourceMonitor`，通过 RealtimeHub 广播；不直接访问数据库。
- **AppSettingsService**：全局设置缓存，PATCH 后立即生效。
- **RealtimeHub**：WebSocket 连接集合，`/api/v1/ws` 推送；前端断线自动重连并重新拉取快照。
- **公共规则模块**：`app/domain.py`（状态/模式枚举与解析）、`services/start_config.py`（唯一启动配置校验）、`services/port_attribution.py`（进程树端口归属）、`services/service_views.py`（API 视图映射）、`services/realtime_events.py`（事件类型与 payload）、`services/event_log.py`（独立事件事务）。

前端 `frontend/src`：`context/DevHubContext.tsx` 是唯一创建 WebSocket 的地方，维护全局服务/指标/网络状态；页面只用其派生数据，不自行维护后端状态。`api/events.ts` 是实时事件名的唯一来源；`lib/service-state.ts` 集中运行态、按钮可用性与 uptime；`lib/dashboard.ts` 集中 Dashboard 派生；详情四 Tab 位于 `features/services/detail/`；`ServiceForm` 负责创建/编辑与 env/secret 编辑；`StopConfirmDialog` 负责 Adopted 二次确认与强制终止；`components/status-badge.tsx` 是领域组件，`components/ui/` 只放通用原语。ECharts 按需模块化引入。

数据路径：`~/Library/Application Support/DevHub/devhub.db` 与 `logs/`；`DEVHUB_DATA_DIR` 可覆盖。SQLite 只持久化 `services`（软删除）、`service_runtime`（每服务单实例）、`service_events`、`app_settings`；端口快照、候选、指标、吞吐不落库。

## 不可妥协的不变量

- 进程身份：终止前校验 PID + create_time；Managed 另校验记录的 PGID；Adopted 另校验 UID + 命令行指纹。校验失败拒绝操作。禁止 `pkill -f`、模糊匹配、未校验 PID。
- Managed 停止：SIGTERM 独立进程组 → 约 5 秒 → 身份复核 → SIGKILL；Adopted 默认只 SIGTERM 目标 PID，不自动升级；强制终止必须二次确认后直接 SIGKILL（不再等待 5 秒）。
- 启动命令一律 argv（`shell=False` + `shlex.split`）；不支持管道/重定向/变量展开；复杂逻辑要求写脚本。Discovery 命令只展示、不执行。
- 端口冲突只报告端口与占用 PID，绝不杀占用者；预期端口只用于识别，实际端口来自扫描。
- 仅监听 `127.0.0.1`，校验 Host；POST/PATCH/DELETE 校验 Origin；不提供远程、任意 Shell、通用文件读取或 URL 代理接口。
- 敏感环境变量只写 macOS Keychain，SQLite 只存变量名；API 不回显值，数据目录不得出现明文；Keychain 不可用必须失败，禁止降级。
- 运行状态以后端真实进程为准，前端不得伪造；界面按钮必须有真实行为；不使用静态假数据。
- 删除 Service 只软删除登记并移除 runtime，不终止进程；运行中服务拒绝删除。
- 日志只对 Managed 可靠采集；Adopted 显示无法读取原始终端输出的说明。
- 单一所有权：Service 配置只由 ServiceRegistry 写，进程操作只在 ProcessSupervisor，Discovery 只读，Scheduler 不直接访问存储；并发认领在单后端内串行化。
- 上述分层、状态字面量、进程 API 边界、前后端事件契约与 API 路径/方法由 `test_architecture.py`、`test_openapi_contract.py` 和 `frontend npm run check:arch` 强制执行。
- V1.0 不扩展：无 Docker/K8s、Project 多级管理、远程/账号/云同步、菜单栏/LaunchAgent、进程级网络字节、长期历史、插件系统。

## 测试约定

- 后端测试使用临时 `DEVHUB_DATA_DIR`、SQLite 建表、注入 Fake Keychain；**进程控制测试只能终止测试夹具自己启动的进程**。`conftest.py` 会在用例后清理测试运行记录对应的进程组。
- Playwright 用 `scripts/e2e-server.sh` 启动临时数据目录；`afterEach` 通过 API 停止测试服务，避免残留进程。
- 修改进程控制、端口归属、恢复逻辑时，先跑对应 pytest 再跑受影响 E2E；不要只记录失败。
- 当前测试无 mock 运行数据：测试通过真实子进程/临时 socket/真实 HTTP API 驱动。

## 已知环境事实

- macOS 26.6 上无 root 的 `psutil.net_connections` 返回 `AccessDenied`；lsof 回退是正常路径。其他用户进程信息可能不完整，连接数可能被标记受限。
- Keychain 真实写入可能触发系统弹窗；自动化测试使用 Fake Keychain 验证读写与失败路径。`keyring.backends.macOS.Keyring` 后端已确认存在。
- `start.sh` 的浏览器自动打开未在自动化中执行（测试用 `DEVHUB_NO_OPEN=1`）。
