# 架构决策记录（ADR）

记录已经落地的结构性决策。新决策追加在末尾；推翻旧决策时保留原文并标注取代关系。

## ADR-001 启动配置校验单一实现

- 状态：已采纳
- 背景：`ServiceRegistry`（创建/更新/视图）与 `ProcessSupervisor`（启动）各自实现了命令、
  工作目录、`shlex` 解析校验，错误消息与判定顺序不一致。
- 决策：新增 `app/services/start_config.py`，提供 `parse_start_command`、
  `start_config_problem`、`auto_start_problem`。Registry 用它生成 `start_configuration_error`，
  Supervisor 用它决定是否允许启动；Schema 只保留“auto_start 必须携带命令和工作目录”的输入形状规则。
- 后果：新增文件系统校验（目录存在）只改一处；API 错误消息统一；不改变对外状态码语义。

## ADR-002 Service 写入所有权收敛

- 状态：已采纳
- 背景：`ServiceRegistry` 与 `DiscoveryEngine` 都直接构造 `Service`、`ServiceRuntime` 并写事件；
  认领路径绕开了 Registry 的配置校验与事件约定。
- 决策：DiscoveryEngine 变为只读候选生产者（扫描快照 + 设置 + 内存忽略集合）。
  认领由 `ServiceRegistry.adopt(candidate, request)` 执行，Registry 是 `services` 配置的唯一写者；
  `ProcessSupervisor` 是 `service_runtime` 生命周期字段的唯一写者（Registry 只创建初始 runtime）。
- 后果：认领逻辑可复用 Registry 的不变量；Discovery 不再依赖数据库、模型与事件仓库。

## ADR-003 端口归属唯一实现

- 状态：已采纳
- 背景：Registry 的 `_ports_for`、Supervisor 的 `service_ports`、调度器的端口分组各自实现
  “哪些端口属于哪个服务”，且部分只看主 PID。
- 决策：新增 `app/services/port_attribution.py`。它接收服务列表与扫描快照，一次性解析每个服务的
  进程树，建立 PID → 服务映射；绑定带 create_time 时要求与进程树记录一致。Registry 的列表、详情、
  `ports_listing` 与 Supervisor 的进程视图都使用它；删除 Supervisor 的重复实现。
- 后果：端口归属规则只改一处；消除只看主 PID 的平行语义；一次视图组装只收集一次进程树。

## ADR-004 Dashboard 聚合下沉到服务层

- 状态：已采纳
- 背景：`api/routes/dashboard.py` 直接组合 Registry、Monitor、Scanner，并持有活跃端口去重与
  Top 资源排序逻辑；路由不再是薄层。
- 决策：新增 `app/services/dashboard_service.py`，包含 `summary()`、`top_resources()`、
  `recent_events()`；路由只做依赖注入与响应返回。
- 后果：聚合规则可被 WebSocket 或其他入口复用；路由文件显著缩小。

## ADR-005 实时事件契约集中

- 状态：已采纳
- 背景：事件类型字符串与 `{type, timestamp, data}` 外壳在调度器、服务路由、发现路由、
  WebSocket 握手处重复构造，容易漂移。
- 决策：新增 `app/services/realtime_events.py`，暴露 `EVENT_TYPES` 常量和 payload 构造函数；
  调度器、路由、WebSocket 只使用这些构造函数。前端新增 `src/api/events.ts` 作为唯一事件名来源，
  后端架构测试解析该文件并比对事件集合。
- 后果：新增事件必须同时更新两端常量，否则测试失败；payload 形状有单一实现。

## ADR-006 调度器归入服务层

- 状态：已采纳
- 背景：`app/core/scheduler.py` 依赖所有服务模块与 schemas，违反“core 是基础设施”的方向。
- 决策：移动到 `app/services/scheduler.py`；构造函数不再直接接收 `Database`，监控目标读取改由
  `ProcessSupervisor.monitor_targets()` 提供。core 禁止依赖 services。
- 后果：依赖方向可机器检查；调度器只编排服务接口。

## ADR-007 前端派生状态集中

- 状态：已采纳
- 背景：运行态判断（RUNNING/STARTING/STOPPING/UNKNOWN）、可执行动作、uptime、Dashboard 合计
  在页面、详情抽屉、动作按钮之间重复，且语义有细微差异。
- 决策：`src/lib/service-state.ts` 提供状态集合、`serviceUptimeSeconds`、`canStart/canStop/canRestart/canDelete`；
  `src/lib/dashboard.ts` 提供 Dashboard 派生函数。页面只消费这些函数。
- 后果：修改按钮可用规则只改一处；前后端状态语义通过 `ServiceStatus` 联合类型保持显式。

## ADR-008 脚本公共逻辑抽取

- 状态：已采纳
- 背景：`start.sh`、`scripts/dev.sh`、`scripts/e2e-server.sh` 重复实现 venv 检查、端口检查、
  Alembic 迁移、Node PATH 探测。
- 决策：新增 `scripts/lib.sh`，以 shell 函数提供 `devhub_require_venv`、`devhub_port_in_use`、
  `devhub_migrate`、`devhub_add_node_to_path`；脚本只保留模式差异。
- 后果：迁移命令或端口诊断逻辑只改一处；脚本仍可用 `bash -n` 静态检查。

## ADR-009 保留前后端类型双份，不引入代码生成

- 状态：已采纳（V1.0 范围）
- 背景：OpenAPI → TypeScript 代码生成会增加构建链、版本与 CI 成本；当前契约规模小且稳定。
- 决策：`frontend/src/api/types.ts` 手工维护，作为前端唯一契约来源；后端 schemas 为权威。
  通过契约测试校验事件名与关键响应字段，减少漂移。
- 后果：新增字段需要同步两处；换取零额外工具链。若未来契约扩大，再单独立项引入生成。
- 2026-11-30 复核（P-03）：维持不引入代码生成。新增 `test_openapi_contract.py` 锁定 API 路径、方法与
  关键 DTO 字段；避免生成类型对 Pydantic 可选字段的语义偏差和额外构建链。

## ADR-010 保留后端 Dashboard 聚合接口

- 状态：已采纳
- 背景：前端为了 WebSocket 实时更新在客户端派生 Dashboard 数值，后端也提供聚合接口，
  存在跨进程的等价公式。
- 决策：保留 `/dashboard/summary` 与 `/dashboard/top-resources` 作为对外契约；前端派生逻辑集中在
  `lib/dashboard.ts`。两端公式必须一致，修改时同步更新并跑后端 API 测试与前端构建。
- 后果：接受一处有意重复，避免为了消除重复而引入额外轮询或破坏实时性。

## ADR-011 创建与更新共享字段归一化

- 状态：已采纳
- 背景：`ServiceCreate` 与 `ServiceUpdate` 各自实现名称、路径、URL、标签、端口、环境变量校验，
  规则容易在两端漂移。
- 决策：在 `schemas/service.py` 用 `Annotated` + `AfterValidator` 定义字段类型
  （`ServiceName`、`OptionalPath`、`Ports` 等），两个模型复用同一类型；Schema 只校验请求形状，
  文件系统与 argv 校验仍由 `start_config.py` 负责。
- 后果：新增或修改字段规则只改一个类型；创建/更新 API 的 422 语义保持一致。

## ADR-012 前端页面按业务表面拆分

- 状态：已采纳
- 背景：`ServiceDetailDrawer` 同时管理四类数据与四段 UI；`DiscoveryPage` 内含卡片、表格和弹窗，
  单文件接近 700 行，修改一个 Tab 需要理解全部状态。
- 决策：详情抽屉拆为 `features/services/detail/` 下的 Overview/Processes/Logs/Configuration/DeleteDialog；
  Discovery 拆为 CandidateCard、OtherPortsTable、ClaimDialog。Tab 自己持有轮询/日志状态，
  切换 Tab 即停止后台请求。
- 后果：每个文件只负责一个界面表面；Logs 的行数与自动刷新在离开 Tab 时重置（可接受的交互收敛）。

## ADR-013 状态字面量与模块所有权可机器检查

- 状态：已采纳
- 背景：即使枚举存在，代码仍可能重新写 `"RUNNING"` 或在 Scheduler 中直接查数据库；
  仅靠约定无法阻止回归。
- 决策：架构测试扫描 AST：状态/模式字符串只允许出现在 `domain.py`；Discovery 与 Scheduler
  禁止导入数据库/模型/仓库；进程 API 文件白名单；前端事件集合与后端比对。前端检查同时限制
  `fetch`/`WebSocket`/事件字面量位置。
- 后果：违规改动会在 pytest 或 `npm run build` 阶段失败；新增基础设施需要显式更新白名单。

## ADR-014 认领在单后端内串行化

- 状态：已采纳
- 背景：两个并发认领请求可能同时通过“进程仍存活”检查，为同一进程创建两条 Adopted Service 登记；
  重复登记还会让端口归属只落到最后一个服务。
- 决策：`ServiceRegistry` 使用进程内锁串行化认领，并在写入事务内用 `registered_processes()` 二次检查
  目标 `(pid, create_time)` 身份。DevHub 的既定运行方式是单后端/单数据目录。
- 后果：同一进程不会被并发登记两次；跨进程或多实例共享数据库仍需数据库唯一约束，记录为 O-06 残余项。

## ADR-015 进程状态显式区分权限不足与退出

- 状态：已采纳
- 背景：`get_process()` 把 `AccessDenied` 折叠为 `None`，reconcile 会把无权读取的进程当成已退出，
  从而错误地清除运行身份并允许删除/重启。
- 决策：`process_tree.inspect_process()` 返回 `ALIVE` / `GONE` / `ACCESS_DENIED` / `IDENTITY_CHANGED`。
  reconcile 遇到 `ACCESS_DENIED` 时进入 UNKNOWN 并保留身份；启动、停止、删除遇到无法校验的身份时拒绝操作；
  UI 对 UNKNOWN 禁用删除。
- 后果：macOS 权限受限时用户看到 UNKNOWN 而不是伪造的 STOPPED；需要重新获得权限后刷新状态。

## ADR-016 Managed 残留进程组由停止操作清理

- 状态：已采纳
- 背景：Managed 主进程退出后，子进程可能留在同一独立进程组；原实现直接标记 STOPPED 并清除 PGID，
  导致残留进程失去管理。
- 决策：reconcile 检测到主进程退出但记录 PGID 仍有非僵尸成员时，保留身份并标记 ERROR；
  启动/删除在该状态被拒绝；停止操作按记录 PGID 先 SIGTERM、等待后再按需 SIGKILL，成功后清除身份。
  进程组存活期间内核不会复用该 PGID。
- 后果：残留组可见且可清理，不再静默遗留；用户必须显式停止服务完成清理。

## ADR-017 前端派生逻辑单测与图表按需加载

- 状态：已采纳
- 背景：`service-state`/`dashboard` 规则此前只靠 E2E 间接覆盖；ECharts 让入口包接近 950 KB。
- 决策：引入 Vitest（固定版本）覆盖运行态、按钮可用性、uptime、端口去重、合计与排行；
  `NetworkChart` 通过 `React.lazy` 独立成 chunk。
- 后果：派生规则可在毫秒级回归；入口 JS 降至约 454 KB，图表 chunk 约 495 KB 按需加载。
