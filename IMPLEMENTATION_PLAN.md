# DevHub V1.0 实施计划

> 2026-11-30 架构治理：V1.0 完成后进行了系统性降熵与规范化（所有权收敛、端口归属、
> 事件契约、前端派生状态、可执行架构检查）。当前结构以 `docs/architecture/` 为准；
> 本文保留原始分阶段实施记录。

对应基准：`docs/DevHub_V1.0_PRD_Technical_Design.md`。按可运行、可验证的纵向切片推进；真实功能与稳定性优先，其次安全、可读性、视觉效果。

**状态：全部阶段完成。** 实际验证见 `docs/VERIFICATION.md`。

## 技术基线

- 前端：React 19 + TypeScript + Vite + Tailwind CSS + shadcn 风格 Radix 组件 + ECharts（模块化，仅网络吞吐图）。
- 后端：FastAPI + psutil + SQLAlchemy 2.x + Alembic + SQLite + WebSocket。
- macOS 集成：psutil 为主、`lsof -F` 回退；`subprocess` 管理进程；Keychain 保存敏感环境变量。
- 运行：`./start.sh` 启动 `127.0.0.1:8765`；`scripts/dev.sh` 启动 Vite + 后端 reload。

## Phase 0：工程初始化 ✅

- 已初始化 React/TypeScript/Vite 与 FastAPI；依赖锁定（`frontend/package-lock.json`、`backend/pyproject.toml`）。
- 已建立数据目录、数据库、日志、`setup.sh`/`start.sh`/`dev.sh`、前端生产静态服务。
- 验收：`start.sh` 启动后 `/api/v1/health` 与首页均可用（已实测）。

## Phase 1：端口扫描 ✅

- psutil TCP 扫描；macOS 全局枚举被拒时回退 `lsof -nP -iTCP -sTCP:LISTEN -Fpcn`；进程元信息缓存；权限异常容错；排除 DevHub 自身。
- `GET /api/v1/ports/listening`。
- 验收：测试监听 socket 可发现，关闭后消失；lsof 解析有单测。

## Phase 2：Service 数据与 CRUD ✅

- SQLAlchemy 模型：services / service_runtime / service_events / app_settings；Alembic 初始迁移。
- 创建/查询/更新/软删除/校验；运行中禁止删除；事件记录。
- 验收：后端重启配置保留；测试覆盖。

## Phase 3：进程生命周期管理 ✅

- Managed：`shell=False` + shlex argv、独立会话、PID/create_time/PGID/UID/命令指纹记录。
- stdout/stderr 交给 detached log pump 进程，支持轮转且 DevHub 退出不破坏服务管道。
- 停止：SIGTERM 进程组 → 5 秒 → 身份复核 → SIGKILL；Adopted 二次确认、只杀目标 PID、超时后再次确认强制 SIGKILL。
- 重启、后端重启恢复、`auto_start`（默认关闭，每次启动一次）。
- 验收：测试覆盖 PID 身份不匹配拒绝、端口冲突不杀占用者、SIGKILL 升级、Adopted 强制终止。

## Phase 4：Discovery 与资源监控 ✅

- 开发目录匹配、候选分组/认领/本次忽略、已登记去重、其他监听端口。
- 进程树 CPU（逻辑核归一化）/RSS/进程数/连接数；整机网络吞吐；端口归属按进程树。
- WebSocket 推送；断线重连；异常退出状态更新。
- 验收：外部进程可发现并认领；指标持续更新；前端重连测试通过。

## Phase 5：完整前端 ✅

- Dashboard、Services 列表/详情四 Tab/创建编辑、Discovery、Settings。
- 启停重启删除确认、日志、健康检查、加载/空/错误状态、深色未来科技风。
- 验收：Playwright 覆盖创建→启动→日志→停止→删除全流程，无控制台错误。

## Phase 6：稳定性与交付 ✅

- 后端 34 项 pytest、前端 5 项 Playwright、ruff、迁移与构建验证。
- `scripts/setup.sh`、`start.sh`、`scripts/dev.sh`、`scripts/e2e-server.sh`。
- README、验证报告、架构说明。
- 验收：PRD Definition of Done 逐项核对见 `docs/VERIFICATION.md`。

## 关键决策与风险

- **日志泵进程**：避免 DevHub 退出时 PIPE 断开影响 Managed 服务；轮转由泵自身完成。
- **进程身份**：所有终止操作先校验 PID + create_time；Managed 另校验 PGID，Adopted 另校验 UID + 命令行指纹。
- **端口归属**：按服务进程树匹配，覆盖主进程和可确认子进程。
- **运行时数据不落库**：端口快照、候选、指标、吞吐均在内存；SQLite 只存配置、运行身份、事件、设置。
- **macOS 权限**：全局 socket 枚举被拒即回退 lsof；其他用户信息可能不完整并标记受限；不请求 root。
- **Keychain**：真实写入可能触发系统授权；自动化使用注入 Fake 验证失败闭锁，真实后端存在性已检测。
- **未覆盖的极端场景**：进程 daemonize/重托管、极端的进程组残留、其他用户进程作为服务；`UNKNOWN` 状态 UI 路径未强制构造。
- **V1.0 范围**：不引入 Docker/Redis/PostgreSQL/消息队列；不做项目级联动、远程访问、菜单栏/LaunchAgent、长期历史。
