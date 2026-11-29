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

## ADR-010 保留后端 Dashboard 聚合接口

- 状态：已采纳
- 背景：前端为了 WebSocket 实时更新在客户端派生 Dashboard 数值，后端也提供聚合接口，
  存在跨进程的等价公式。
- 决策：保留 `/dashboard/summary` 与 `/dashboard/top-resources` 作为对外契约；前端派生逻辑集中在
  `lib/dashboard.ts`。两端公式必须一致，修改时同步更新并跑后端 API 测试与前端构建。
- 后果：接受一处有意重复，避免为了消除重复而引入额外轮询或破坏实时性。
