# DevHub — Personal Local Development Service Manager

DevHub 是 macOS 上的本地开发服务管理器。它以 **Service（一个独立启动命令）** 为核心，统一发现、登记、启动、停止和监控本机开发服务。产品形态是仅监听 `127.0.0.1` 的本地 Web 应用，浏览器访问 `http://127.0.0.1:8765`。

V1.0 的目标：日常开发中只打开 DevHub，就能知道本机开发服务运行情况，并完成发现、登记、启动、停止和资源查看，不再需要频繁切换多个终端窗口。

## 功能

- **Dashboard**：运行服务数、实际监听端口数、CPU/内存合计、CPU/内存 Top 5、最近事件、整机上传/下载吞吐。
- **Services**：服务列表、搜索筛选排序、详情抽屉（Overview / Processes / Configuration / Logs）、创建、编辑、删除、启动、停止、重启。
- **Discovery**：全局 TCP LISTEN 扫描，结合命令行、进程树和开发目录生成候选；候选必须手动认领或忽略。
- **Monitoring**：进程树 CPU（按逻辑核归一化）、RSS、进程数、当前 TCP 连接数；整机网络吞吐。
- **Logs**：Managed 服务的 stdout/stderr 采集、大小轮转、按行读取。
- **Safety**：PID + create_time 身份校验、独立进程组、外部进程二次确认、敏感变量存 Keychain、不执行扫描到的命令。

## 环境要求

- macOS（V1.0 仅支持 macOS）
- Python 3.10+（推荐 3.12）
- Node.js 20+ 与 npm
- 不需要 root / sudo；不使用 Docker、Redis、PostgreSQL 或消息队列

`scripts/setup.sh` 会优先使用 [uv](https://docs.astral.sh/uv/) 创建 Python 3.12 虚拟环境；没有 uv 时回退到系统 `python3`（要求 3.10+）。

## 安装与启动

```bash
# 首次安装：创建 .venv、安装后端依赖、执行数据库迁移、安装并构建前端
./scripts/setup.sh

# 启动：执行迁移，启动后端并打开浏览器
./start.sh
```

浏览器访问 `http://127.0.0.1:8765`，终端 `Ctrl+C` 结束 DevHub。

开发模式（Vite HMR + FastAPI reload）：

```bash
./scripts/dev.sh   # Vite http://127.0.0.1:5173，API 代理到 8765
```

可选环境变量：

| 变量 | 作用 |
|---|---|
| `DEVHUB_DATA_DIR` | 覆盖应用数据目录（默认 `~/Library/Application Support/DevHub`），测试/多实例时使用 |
| `DEVHUB_PORT` | 覆盖后端端口，默认 `8765` |
| `DEVHUB_DEV_ORIGINS` | 逗号分隔的开发模式 Origin 白名单，默认本机 5173 |
| `DEVHUB_NO_OPEN=1` | 启动时不自动打开浏览器（自动化/服务器环境） |

## 数据与日志

```text
~/Library/Application Support/DevHub/
├── devhub.db              # SQLite：服务配置、运行记录、事件、全局设置
└── logs/
    ├── backend.log        # 后端日志（5 MB 轮转，保留 3 个）
    └── services/
        └── <service-id>.log[.1..3]   # Managed 服务 stdout/stderr
```

- 数据库和日志不写入源码目录；仓库内 `data/` 仅用于开发测试。
- 敏感环境变量只存 macOS Keychain，SQLite 仅保存变量名。
- 每个 Managed 服务启动时会拉起一个独立 **log pump** 进程接收 stdout/stderr。它独立于 DevHub 后端，因此 DevHub 退出不会因管道断开影响服务，并能在服务运行期间持续做日志轮转。
- 服务日志默认单文件 10 MB、保留 3 个轮转文件；可在 Settings 修改，下一次服务启动时生效。

## 服务管理模型

| 模式 | 含义 | 启动 | 停止 | 重启 |
|---|---|---:|---:|---:|
| Managed | 由 DevHub 启动并记录进程身份 | 支持 | 支持 | 支持 |
| Adopted | 外部启动、用户认领的进程 | 需完整启动配置 | 二次确认 | 需完整启动配置 |
| Observed | 扫描到但未认领 | 不适用 | 不适用 | 不适用 |

- 一个独立启动命令对应一个 Service；项目前后端请分别登记。
- Adopted 服务补齐启动命令与工作目录后，通过 DevHub 启动会转为 Managed。
- 删除只移除登记信息，不会终止系统进程；运行中的服务必须先停止。
- `auto_start` 默认关闭，只对配置完整的 Managed 服务生效，DevHub 每次启动只检查一次。

## 安全边界

- 后端只绑定 `127.0.0.1`，校验 Host；状态变更请求校验 Origin。
- 不提供远程访问、任意 Shell 执行、通用文件读取或 URL 代理接口。
- 启动命令使用 `subprocess.Popen` + `shell=False` + `shlex.split()`；不支持管道、重定向和 `&&`，复杂逻辑请写成脚本后执行。
- Managed 服务在独立进程组中运行。停止先 `SIGTERM` 进程组，5 秒后重新校验身份再决定是否 `SIGKILL`。
- Adopted 停止默认只向已校验的目标 PID 发送 `SIGTERM`，不自动杀进程组，不自动升级 `SIGKILL`；可再次确认后强制终止。
- 终止前校验 PID + create_time（Managed 另校验 PGID，Adopted 另校验 UID/命令行指纹）；校验失败拒绝操作。
- 不使用 `pkill -f` 或模糊进程名匹配；端口冲突只提示，不杀占用者。
- Discovery 候选命令只展示、不自动执行。

## 测试

```bash
# 后端单元/集成测试（61 项，含架构约束与 API 契约）
.venv/bin/python -m pytest backend/app/tests

# 前端架构检查、派生逻辑单测与生产构建
cd frontend && npm run check:arch
cd frontend && npm run test:unit   # 9 项
cd frontend && npm run build

# 关键前端流程 Playwright 测试（5 项；自动构建并启动临时后端）
cd frontend && npm run test:e2e

# Python 静态检查
.venv/bin/python -m ruff check backend   # 若未安装 ruff，可用 uvx ruff check backend
```

Playwright 的 `webServer` 使用 `scripts/e2e-server.sh` 启动一个临时数据目录的 DevHub；测试结束不会留下服务进程。

实际验证结果与系统权限限制见 [`docs/VERIFICATION.md`](docs/VERIFICATION.md)。

## 架构

```text
Browser (127.0.0.1)
   │ REST + WebSocket
   ▼
FastAPI (app/main.py)
   ├── API routes (app/api/)           HTTP/WebSocket 适配层
   ├── ServiceRegistry                Service 配置与认领的唯一写者
   ├── PortScanner                    psutil + lsof 回退，共享内存快照
   ├── DiscoveryEngine                只读候选识别与本次忽略
   ├── ProcessSupervisor              启停/重启/恢复、PID 身份校验、log pump
   ├── ResourceMonitor                进程树 CPU/RSS/连接数、整机吞吐
   ├── DashboardService               Dashboard 聚合
   ├── Scheduler (services/)          扫描与采样循环、WebSocket 广播
   └── SQLite (SQLAlchemy)            服务、运行记录、事件、设置
```

关键设计：

- 扫描快照、资源指标、Discovery 候选都是内存状态，由 Scheduler 周期更新；SQLite 只持久化配置、运行身份和事件。Discovery 只读生成候选，认领与配置写入统一由 ServiceRegistry 执行。
- 服务运行状态由后端根据真实进程计算，前端不维护独立状态。
- WebSocket 推送指标、端口快照（含各服务进程树端口归属）、状态变化与事件；前端断线自动重连并重新拉取快照。端口每 3 秒扫描，资源每 2 秒采样，频率集中配置。
- Managed 服务通过独立进程组管理；stdout/stderr 交给 detached log pump，避免 DevHub 退出破坏服务输出管道。
- 端口归属按服务**进程树**计算（主进程及可确认子进程），并校验扫描到的 create_time；实现集中在 `services/port_attribution.py`。
- Managed 主进程退出但进程组仍有成员时，保留运行身份并标记 ERROR，停止操作会先 SIGTERM、再按需 SIGKILL 清理残留组；权限不足无法确认进程身份时进入 UNKNOWN，启动/停止/删除均拒绝未校验操作。
- 分层、状态字面量、进程 API 边界、前后端事件契约和 API 路径/方法由架构测试、OpenAPI 契约测试与 `npm run check:arch` 强制执行。

工程结构与决策见 [`docs/architecture/`](docs/architecture/)，更多实现约定见 [`CLAUDE.md`](CLAUDE.md)，产品基准见 [`docs/DevHub_V1.0_PRD_Technical_Design.md`](docs/DevHub_V1.0_PRD_Technical_Design.md)。

## API

统一前缀 `/api/v1`，完整 OpenAPI 文档在运行后访问 `/docs`。

- `GET /health`
- `GET /dashboard/summary | top-resources | events`
- `GET|POST /services`，`GET|PATCH|DELETE /services/{id}`
- `POST /services/{id}/start | stop | restart`
- `GET /services/{id}/processes | logs | metrics`
- `POST /services/{id}/health-check`
- `GET /discovery/candidates`，`POST /discovery/candidates/{id}/claim | dismiss`
- `POST /discovery/scan`，`GET /ports/listening`
- `GET|PATCH /settings`
- `WS /ws`：`metrics.update`、`service.status_changed`、`service.event_created`、`port.snapshot_updated`、`system.network_updated`、`discovery.candidate_added/removed`

## 目录结构

```text
backend/
  app/
    api/routes/        HTTP 路由（薄层）
    core/              配置、数据库、安全、实时推送、日志
    domain.py          状态/模式枚举与解析
    models/            SQLAlchemy 模型
    schemas/           Pydantic 输入输出
    services/          扫描、发现、注册、进程、监控、Dashboard、调度
    repositories/      数据访问
    tests/             pytest（含架构约束）
    log_pump.py        独立日志泵进程
  alembic/             数据库迁移
frontend/
  src/                 React 应用（features / components / context / api / lib）
  scripts/             check-architecture.mjs
  e2e/                 Playwright
scripts/               setup.sh / dev.sh / e2e-server.sh / lib.sh
start.sh               生产模式启动
docs/                  PRD、验证报告
```

## 故障排查

**端口 8765 被占用**：`start.sh` / `dev.sh` 会列出占用进程并退出，不会自动终止它。停止占用进程或设置 `DEVHUB_PORT` 后重试。

**Discovery 显示“受 macOS 权限限制”**：macOS 不允许无 root 的 psutil 全局 socket 枚举，DevHub 自动回退到 `lsof`。当前用户自己的进程通常可见；其他用户的进程可能缺少 PID/命令行，不会进入候选。

**连接数显示受限**：全局连接枚举被拒绝时，DevHub 按进程读取可见连接并标记 `connections_limited`；不影响 CPU/内存/进程数。

**Keychain 保存失败**：DevHub 不会降级为明文存储。请确认“钥匙串访问”可用/已登录；修复后重新保存。

**找不到 Python / Node**：运行 `./scripts/setup.sh` 查看缺失项；脚本会优先使用 uv 与 PATH 中的 Node（也识别 `~/.local/bin`）。

**DevHub 退出后服务还在运行**：这是设计行为，Managed 服务与 DevHub 解耦；重新打开 DevHub 会按 PID + create_time 恢复状态。不再需要时请在服务列表中停止。

**重置数据**：先停止 DevHub 和所有 Managed 服务，然后备份并删除 `~/Library/Application Support/DevHub/devhub.db*`（或整个 DevHub 目录），重新执行迁移/启动。

**查看后端错误**：`~/Library/Application Support/DevHub/logs/backend.log`。

## V1.0 范围

仅 macOS 本地 Web；不支持 Windows/Linux、Docker/K8s、Project 多级管理、远程/云同步、进程级网络字节统计、AI 自动诊断、菜单栏/系统托盘/LaunchAgent、长期历史与复杂告警、插件系统、批量启停。完整清单见 PRD 第 2.2 节。
