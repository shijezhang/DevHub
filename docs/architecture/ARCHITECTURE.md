# DevHub 架构地图与工程规则

本文档描述 DevHub V1.0 的目标架构、模块所有权、依赖方向与可执行约束。产品需求以
`docs/DevHub_V1.0_PRD_Technical_Design.md` 为权威；本文档只解释工程结构，不扩大产品范围。

## 分层

```text
api/            HTTP / WebSocket 适配：参数解析、响应映射、广播触发
services/       业务编排：进程、扫描、发现、注册、监控、日志、指标、视图组装、调度
schemas/        API 契约（Pydantic）；不依赖业务实现
repositories/   SQL 访问；一个 repository 只读写自己的聚合
models/         SQLAlchemy ORM 模型
domain.py       领域枚举与状态解析（ServiceStatus / ManagementMode）
core/           基础设施：配置、数据库连接、错误、时间、日志、安全、WebSocket Hub
```

依赖方向只允许自上而下：

```text
api → services → { repositories, schemas, models, domain, core }
api → schemas, domain, core
repositories → models, core
models → domain, core
schemas → domain
core → 第三方库与标准库（不得导入 app.api / app.services / app.repositories / app.schemas / app.models）
```

`app/tests/test_architecture.py` 会用 AST 检查这些规则；违反规则时测试失败。

## 状态所有权

| 状态 / 能力 | 唯一所有者 | 说明 |
|---|---|---|
| TCP LISTEN 快照 | `PortScanner` | 只有它能创建 `ScanSnapshot`；其他模块通过 `latest()` / `snapshot_or_scan()` 读取 |
| Discovery 候选与本次忽略 | `DiscoveryEngine` | 只读生成候选；不写数据库、不启动进程 |
| Service 配置与登记 | `ServiceRegistry` | 服务创建、认领、更新、软删除、事件；唯一写 `services` 配置的模块 |
| 运行身份与生命周期 | `ProcessSupervisor` | 唯一执行 `Popen`、`os.kill*`、身份校验、恢复、auto-start、残留进程组清理的模块 |
| 进程状态判定 | `services/process_tree.py` | `inspect_process` 区分存活/退出/权限不足/PID 复用；不得把权限错误当作已退出 |
| 资源指标快照 | `ResourceMonitor` | 进程树 CPU/RSS/连接数与整机吞吐 |
| 全局设置 | `AppSettingsService` | 缓存 + `app_settings` 持久化 |
| 端口归属 | `services/port_attribution.py` | 基于服务进程树与 PID/create_time 计算；其他模块不得自行实现 |
| Dashboard 聚合 | `DashboardService` | 汇总注册表、指标、扫描快照 |
| 实时事件契约 | `services/realtime_events.py` | 事件类型常量与 payload 构造；调度器与路由共用 |
| 独立事件记录 | `services/event_log.py` | 调度器的候选事件事务边界；Registry/Supervisor 在自身事务内写事件 |
| 后端运行循环 | `services/scheduler.py` | 扫描/采样循环；只调用服务模块，不直接访问系统或 SQL |
| 前端服务端状态 | `frontend/src/context/DevHubContext.tsx` | 页面只读取派生数据，不自行维护后端状态的副本 |
| 前端状态/动作规则 | `frontend/src/lib/service-state.ts` | 运行态、可执行动作、uptime 的唯一前端实现 |

## 数据流

```text
Scheduler.scan_loop
  → PortScanner.scan()（唯一系统扫描）
  → DiscoveryEngine.sync()（候选差异）
  → ServiceRegistry.ports_listing()（端口归属）
  → RealtimeHub.broadcast(port.snapshot_updated / discovery.*)

Scheduler.sample_loop
  → ProcessSupervisor.reconcile()（以真实进程校正 runtime）
  → ProcessSupervisor.monitor_targets()（读取 runtime 身份）
  → ResourceMonitor.sample()（进程树指标）
  → RealtimeHub.broadcast(metrics.update / system.network_updated / service.status_changed)

REST 请求
  → route（仅 HTTP 映射）
  → services / repository
  → Pydantic schema
```

## 关键不变量

- 前端不维护与后端冲突的运行状态；`services` 列表是唯一权威，WebSocket 指标是覆盖层。
- 终止操作只存在于 `ProcessSupervisor`；PID 必须与 create_time 联合校验；Managed 另校验 PGID，
  Adopted 另校验 UID 与命令行指纹。权限不足、无法确认身份时状态为 UNKNOWN，禁止未校验的启动/停止/删除。
- Managed 主进程退出但记录的进程组仍有成员时，保留运行身份、标记 ERROR，并由停止操作按 PGID 清理残留组；
  删除与重新启动在该状态下被拒绝。
- 端口归属按服务进程树计算，并在扫描结果带 create_time 时校验一致性；不得只看主 PID。
- 启动命令校验只有 `services/start_config.py` 一个实现；API 校验只做输入形状，不做文件系统判断。
- 同一语义只有一份 JSON 编解码：`Service` 模型暴露只读属性，损坏数据回退为空集合。
- 并发认领在单后端进程内串行化并在事务内二次检查；跨进程/多实例需要数据库唯一约束（见 O-06）。
- 扫描快照、指标、候选不落库；SQLite 只存配置、运行身份、事件、设置。
- 敏感值只进 Keychain；任何日志、API 响应、数据文件不得出现明文。

## 前端边界

- `src/api/client.ts` 是唯一调用 `fetch` 的模块；`src/api/types.ts` 是唯一 API 类型来源。
- `src/api/events.ts` 是实时事件名的唯一前端来源，与后端 `EVENT_TYPES` 由契约测试比对。
- ECharts 图表通过 `React.lazy` 按需加载，入口包与图表包分离。
- `src/context/DevHubContext.tsx` 是唯一创建 WebSocket 的模块。
- `src/lib/` 不依赖 React 组件与 API 客户端；`src/components/ui/` 只放通用原语，不依赖业务 API。
- 领域组件放在 `src/components/`（例如 `status-badge.tsx`），不放入 `ui/`。
- 页面通过 `lib/service-state.ts` 与 `lib/dashboard.ts` 派生视图，避免同一规则多处复制。
- 详情抽屉的四个 Tab 拆在 `features/services/detail/`；Discovery 的卡片、其他端口表、认领弹窗拆在独立文件。
- `npm run check:arch` 执行上述静态约束；`npm run build` 会先运行该检查。

## 可执行检查

`backend/app/tests/test_architecture.py` 检查：

- 分层 import 方向（core/models/schemas/repositories/services/api）。
- `subprocess` / `psutil` / `signal` / `os.kill` 的允许文件边界。
- `ServiceStatus` / `ManagementMode` 只在 `domain.py` 定义，业务代码不得使用状态字符串字面量。
- 启动配置解析（`shlex.split`）只在 `start_config.py` 与 Discovery 的只读命令展示中。
- Discovery 不依赖持久化；Scheduler 不直接访问数据库/模型/仓库。
- 前端 `api/events.ts` 的事件集合与后端 `EVENT_TYPES` 完全一致。
- `test_openapi_contract.py` 锁定 V1.0 API 路径、HTTP 方法与关键 DTO 字段。

`frontend/scripts/check-architecture.mjs` 检查：

- `fetch` 只在 `api/client.ts`，`WebSocket` 只在 `context/DevHubContext.tsx`。
- `api/types.ts` 不依赖其他模块；`lib/` 不依赖 API 客户端、context、组件或 features。
- `components/ui/` 不依赖业务 API/context/features。
- 事件名字面量只允许出现在 `api/events.ts`；禁止 `@ts-ignore` / `@ts-nocheck`。

## 已批准的有意重复

- 前后端各自维护 API 类型（`backend/app/schemas` 与 `frontend/src/api/types.ts`）。这是进程边界上的契约，
  V1.0 不引入代码生成工具链；通过契约测试与 OpenAPI 保持同步。
- Dashboard 的后端聚合接口（`/dashboard/summary`、`/dashboard/top-resources`）属于对外 API 契约；
  前端为了 WebSocket 实时性在客户端做等价派生。两端的公式必须保持一致，前端实现集中在
  `frontend/src/lib/dashboard.ts`。
