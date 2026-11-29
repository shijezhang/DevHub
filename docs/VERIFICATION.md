# DevHub V1.0 实际验证报告

验证日期：2026-11-29  
验证环境：macOS 26.6（Build 25G72），Apple Silicon，10 个逻辑 CPU，16 GiB 内存。

## 工具链

| 工具 | 版本 |
|---|---|
| Python | 3.12.16（uv 受管 CPython） |
| Node.js | v26.13.1 |
| npm | 11.20.0 |
| uv | 0.13.10 |
| Chromium（Playwright） | 159.0.8154.6 headless |
| SQLite | 由 Python 标准库提供 |

Keychain 后端检测结果：`keyring.backends.macOS.Keyring`（macOS 原生 Keyring 后端存在）。

## 自动化测试结果

### 后端：34 passed（21.01s）

命令：

```bash
.venv/bin/python -m pytest backend/app/tests
```

覆盖：

- TCP LISTEN 扫描、端口与 PID 映射、端口关闭后消失。
- lsof 机器可读输出解析、开发目录最长前缀匹配。
- Discovery 候选分组、已登记去重、本次忽略、其他监听端口、认领 Adopted 服务。
- Managed 启动/停止/重启、日志实时采集、删除运行中服务被拒绝。
- PID + create_time 不匹配时拒绝终止且进程仍存活。
- 端口冲突时返回 409 且占用端口的测试进程仍可连接。
- 命令不存在、工作目录不存在等启动失败路径。
- 服务端口归属到子进程（进程树），Dashboard 活跃端口同步。
- 子进程资源聚合；子进程 `AccessDenied` 不导致采样崩溃。
- 默认 SIGTERM 超时后 Managed 服务组升级 SIGKILL。
- Adopted 服务停止二次确认；SIGTERM 超时后再次确认强制 SIGKILL。
- SQLite 配置持久化、后端重启后的 Managed 进程状态恢复、`auto_start` 每次启动只执行一次。
- Keychain 失败时返回 503、不会创建明文或半成品服务；常/敏感环境变量生命周期；敏感值不出现在 API 响应或数据目录任何文件中。
- 日志轮转（log pump 达到阈值生成 `.1/.2/...`）与按行读取。
- WebSocket `hello` 与 `ping/pong`。
- Host 校验、Origin 校验、Settings 校验。

### 前端：5 passed（10.5s）

命令：

```bash
cd frontend && npm run test:e2e
```

覆盖：

1. Dashboard 加载、实时连接、导航、无页面错误。
2. WebSocket 被主动关闭后自动重连（建立新连接并恢复“实时连接”）。
3. Settings 添加开发目录、保存、刷新后仍存在。
4. Discovery 页面触发“立即扫描”并看到完成反馈。
5. 通过 UI 完成 Managed 服务创建 → 启动 → 查看实时日志 → 停止 → 删除。

E2E 使用 `scripts/e2e-server.sh` 启动独立临时数据目录，`afterEach` 会停止所有测试服务，验证结束后未残留服务进程或监听端口。

### 构建与静态检查

- `cd frontend && npm run build`：成功。产物 `frontend/dist/`，JS gzip 约 309 KB（ECharts 模块化引入后从 1.57 MB 降至约 947 KB；仅有 Vite 的 >500 KB 提示）。
- `uvx ruff check backend`：通过（项目配置选择 E4/E7/E9/F/I）。
- `DEVHUB_DATA_DIR=<临时目录> alembic upgrade head`：在全新数据库创建 `services`、`service_runtime`、`service_events`、`app_settings`，`alembic_version = 0001_initial`。
- `bash -n` 检查 `start.sh`、`scripts/setup.sh`、`scripts/dev.sh`、`scripts/e2e-server.sh` 通过。

## 手动验证

- **首次安装**：`DEVHUB_DATA_DIR=<临时目录> ./scripts/setup.sh` 完整执行：uv 创建/复用 venv、安装后端依赖、迁移数据库、锁文件方式安装前端依赖并构建生产资源。
- **生产启动**：`DEVHUB_DATA_DIR=<临时目录> DEVHUB_NO_OPEN=1 ./start.sh` 成功执行迁移、启动 uvicorn；`/api/v1/health` 返回 200；`/` 返回构建后的前端；数据目录生成 `devhub.db` 与 `logs/`。
- **开发模式**：`DEVHUB_DATA_DIR=<临时目录> DEVHUB_NO_OPEN=1 ./scripts/dev.sh` 同时启动后端与 Vite；`http://127.0.0.1:5173` 可加载，`/api` 代理正常，WebSocket 经 Vite 代理连接成功，浏览器控制台无错误。
- **Ctrl+C / SIGINT**：向运行中的 uvicorn 发送 SIGINT，返回码 0，lifespan 打印 `DevHub backend stopped`，uvicorn 正常 shutdown。
- **真实服务流程**：创建 Managed 服务（bash 脚本启动子进程 HTTP 服务并持续输出日志），启动后：
  - 进程树显示主进程与子进程；
  - 服务端口列表与 Dashboard Active Ports 包含子进程监听端口；
  - CPU/RSS/进程数/连接数持续更新；
  - Logs 实时出现输出；
  - 停止后状态 `STOPPED`、PID 清空，子进程一并终止。
- **界面检查**：Dashboard、Services、Discovery、Settings、详情抽屉四个 Tab 在 Chromium 中实际渲染；空状态、权限提示、实时连接、图表均有数据；控制台无 error。
- **迁移回退**：初始迁移脚本包含 `downgrade()`（未在报告环境中执行回退验证）。

## macOS 权限与限制（实测）

- macOS 无 root 时 `psutil.net_connections(kind="tcp")` 返回 `AccessDenied`；DevHub 自动回退到 `lsof -nP -iTCP -sTCP:LISTEN`，并返回可见性提示。当前用户自己的监听进程可完整识别；其他用户的进程可能缺少 PID/命令行，被归入“其他监听端口”且标记信息受限，不会进入候选。
- 服务连接数在全局枚举被拒绝时按进程读取可见连接；受限时 API/UI 标记 `connections_limited`。该数值可能低于真实值。
- 整机网络吞吐来自 `psutil.net_io_counters()` 差值；V1.0 不做进程级流量统计。
- Keychain 后端存在，但真实 Keychain 写入可能触发系统授权弹窗，因此自动化测试使用注入的 Fake Keychain 验证逻辑与失败闭锁；未在无人值守环境执行真实 Keychain 写入。敏感值不进入 SQLite/日志已通过扫描数据目录字节验证。
- `start.sh` 的浏览器自动打开使用 macOS `open`；自动化验证使用 `DEVHUB_NO_OPEN=1`，页面本身通过同 URL 在 Chromium 中验证，`open` 调用未在自动化中执行。
- 本次验证未构造其他用户进程或 root 进程作为服务；由于 DevHub 只管理当前用户可访问的进程，未强制触发 `UNKNOWN` 状态的 UI 路径。
- 进程级 `SIGKILL` 升级、Adopted 强制终止已由测试覆盖；未覆盖极端场景：macOS 进程组残留、服务自行 daemonize 后脱离进程组。

## PRD Definition of Done 核对

### 服务发现

- [x] 扫描本机可见 TCP LISTEN（IPv4/IPv6，lsof 回退）。
- [x] 端口对应 PID、进程名、命令行、工作目录等。
- [x] 开发目录辅助识别候选。
- [x] 候选可认领、可本次忽略。
- [x] 已登记服务不重复生成候选。
- [x] 权限不足有明确提示。

### 服务管理

- [x] 手动创建、编辑、删除 Service。
- [x] Managed 启动、停止、重启。
- [x] 认领外部进程。
- [x] Adopted 停止二次确认（含强制终止二次确认）。
- [x] 无启动配置的 Adopted 服务不能重启/启动（UI 禁用并显示原因，后端校验）。
- [x] PID 身份校验失败拒绝终止。
- [x] 服务 Web 地址可打开。

### 资源监控

- [x] CPU 与 RSS 持续更新。
- [x] 进程树数量。
- [x] 可见网络连接数量（受限时有标记）。
- [x] 整机上传/下载吞吐。
- [x] 单个子进程读取失败不导致服务监控崩溃。

### 配置与日志

- [x] 服务配置重启后保留。
- [x] 普通环境变量保存并使用。
- [x] 敏感环境变量不以明文写入 SQLite/日志。
- [x] Managed stdout/stderr 可查看。
- [x] 日志大小限制与轮转。
- [x] 关键生命周期事件记录。

### 产品与安全

- [x] 仅监听 `127.0.0.1`。
- [x] 不需要 sudo/root。
- [x] `./start.sh` 启动后端并（代码路径）打开浏览器。
- [x] `Ctrl+C`（SIGINT）正常结束后端。
- [x] 无无效按钮和伪造运行数据。
- [x] 空状态、异常状态、加载状态完整。
- [x] README 覆盖干净环境安装与启动。

## 已知非阻塞问题

- ECharts 图表已改为按需加载：入口 JS 约 454 KB，图表独立 chunk 约 495 KB，Vite 不再提示超大 chunk。
- Discovery 候选识别包含命令行特征启发式：在未配置开发目录时，其他项目中的 node/python 监听进程也可能成为候选；用户可忽略或认领前核对。
- 服务健康检查仅支持简单 HTTP(S) GET，不提供自动重启。
- 前端未实现批量启停（PRD 非必需）。

## 2026-11-30 架构治理复核

验证环境沿用上文 macOS 26.6 / Apple Silicon。本轮重构未改变产品范围、API 路径、数据库结构或
安全边界；以下为当前工作树的复验结果。

- 后端：`pytest backend/app/tests` 共 61 项通过（原 34 项 + 领域规则、端口归属、调度器循环、
  Dashboard API、并发认领、残留进程组、UNKNOWN 状态、OpenAPI 契约与架构约束测试）。
- 静态检查：`uvx ruff check backend` 通过。
- 前端：`npm run check:arch` 通过；`npm run test:unit` 9 项通过（Vitest，覆盖 service-state/dashboard 派生）；
  `npm run build` 通过（入口 JS 453.86 KB / gzip 142.25 KB，NetworkChart 495.28 KB / gzip 168.06 KB，按需加载）。
- E2E：`npm run test:e2e` 5 项通过（10.9s），覆盖 Dashboard/导航/懒加载图表、WebSocket 重连、
  Settings 持久化、Discovery 扫描、Managed 服务创建→启动→进程树→日志→停止→删除。
- 启动脚本：`DEVHUB_DATA_DIR=<临时目录> DEVHUB_NO_OPEN=1 ./start.sh` 冒烟通过；健康检查 200、
  根路径返回构建后的前端、SQLite 与日志目录正确创建、SIGINT 退出码 0。
- 迁移：`devhub_migrate` 在全新临时数据目录执行成功。
- 脚本语法：`bash -n` 覆盖 `start.sh`、`scripts/setup.sh`、`scripts/dev.sh`、`scripts/e2e-server.sh`、
  `scripts/lib.sh`。
- 架构与契约：`test_architecture.py` 检查分层方向、进程 API 白名单、状态/模式字面量、启动配置解析、
  Discovery/Scheduler 存储边界与前后端事件契约；`test_openapi_contract.py` 检查 API 路径/方法与关键 DTO；
  `check:arch` 检查前端依赖方向、fetch/WebSocket 位置与事件字面量。
- 行为验证：并发认领只创建一条 Adopted 登记；Managed 主进程退出但子进程存活时，reconcile 标记 ERROR 并拒绝
  删除，停止后残留进程组被清理；模拟权限不足时状态进入 UNKNOWN，启动/停止/删除均拒绝未经身份校验的操作。

已知交互收敛（非功能缺失）：详情抽屉的 Processes/Logs 状态在切换 Tab 时重置，离开 Tab 即停止
后台轮询；日志行数选择与自动刷新开关不再跨 Tab 保留。

O-06 的残余边界：并发保护是进程内锁，适用于 DevHub 单后端/单数据目录的既定运行方式；若未来支持
多实例共享数据库，需要增加数据库唯一约束。
