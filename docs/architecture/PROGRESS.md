# 架构治理进度

## 基线（2026-11-30）

- 后端：34 passed（`pytest backend/app/tests`）。
- 静态检查：`uvx ruff check backend` 通过。
- 前端：`npm run build` 通过（tsc + Vite）。
- E2E：待治理完成后执行基线对照（5 项 Playwright）。
- Git 起点：`main` @ `789b18f`，治理在 `worktree-arch-governance` 分支进行。

## 批次记录

| 批次 | 内容 | 状态 | 验证 | Commit |
|---|---|---|---|---|
| B0 | 治理文档骨架、基线记录 | DONE | pytest / ruff / build | 08dc993 |
| B1 | 领域枚举、启动配置、JSON 解码、日志初始化 | DONE | 39 passed / ruff | d3a7c81 |
| B2 | 视图映射、端口归属、Dashboard 服务、路由瘦身 | DONE | 40 passed / ruff | b2d4b39 |
| B3 | 实时事件契约、调度器迁移与职责收敛 | DONE | 40 passed / ruff | ba9ba62 |
| B4 | 认领所有权收敛、Repository.require | DONE | 40 passed / ruff | 20da23b |
| B5 | 前端状态与 Dashboard 派生集中、死代码清理 | DONE | build + pytest | 018fd26 |
| B6 | 架构防回归：AST 检查、前端 check:arch、事件契约测试 | DONE | 46 passed / build | abadbc1 |
| B7 | 脚本公共库抽取 | DONE | bash -n | d8b2cc0 |
| B8 | Schema 创建/更新校验归一化 | DONE | 46 passed / ruff | 2af8fb7 |
| B9 | 前端详情/发现组件拆分 | DONE | build + 5 E2E | 8d9fab0 |
| B10 | 文档同步与最终验证 | DONE | 54 pytest / ruff / build / 5 E2E / start.sh 冒烟 / 独立复审 | 49d8094 |
| B11 | 并发认领串行化与事务内二次检查 | DONE | 并发 pytest | 82b08f1 |
| B12 | Managed 残留进程组识别与停止清理 | DONE | 生命周期 pytest | 3d3ebd2 |
| B13 | 权限受限 UNKNOWN 状态与拒绝未校验操作 | DONE | 进程状态/API pytest | 64a0b63 |
| B14 | Vitest 前端派生逻辑单测 | DONE | 9 项单测 | eb07e4f |
| B15 | ECharts 按需加载与入口分包 | DONE | build 453/495 KB | 9ac016f |
| B16 | OpenAPI 路径/方法/DTO 契约测试 | DONE | 2 项契约测试 | 1d312d9 |
| B17 | 后续事项文档同步与最终验证 | DONE | 61 pytest / 9 单测 / 5 E2E / 冒烟 | 本次提交 |

> Commit 列在对应提交后填写；最终提交中保留本表。

## 独立复审（2026-11-30）

- 结论：未发现本次重构引入的高/中危行为回归；claim、端口归属、Dashboard、调度器、WebSocket
  payload、启停身份校验与设置持久化均与基线一致。
- 已修复：`GET /ports/listening` 不再由路由直接触发扫描，改由 `ServiceRegistry.refresh_ports_listing`
  承担；前端 Dashboard 的运行态判断改用 `service-state.isServiceRunning`。
- 已补测试：Scheduler 扫描/采样循环（事件序列与 payload）、`DiscoveryEngine.sync` 的 added/removed、
  Dashboard top-resources/events API、未知服务子资源 404、Processes Tab E2E。
- 保留事项：并发认领重复登记由 B11 的串行化与事务内二次检查修复；跨进程/多实例的数据库唯一约束
  仍记录为 O-06 残余边界。

## 后续事项完成（2026-11-30）

- O-06：认领在单后端内串行化，并在事务内二次检查 `(pid, create_time)`；并发请求只创建一条登记。
  跨进程/多实例仍需数据库唯一约束，保留为 O-06 残余边界。
- P-01：Managed 主进程退出但进程组有存活成员时，reconcile 保留身份并标记 ERROR，启动/删除被拒绝；
  停止按 PGID 先 SIGTERM、再按需 SIGKILL 清理残留组。
- P-02：`inspect_process` 区分 ALIVE/GONE/ACCESS_DENIED/IDENTITY_CHANGED；权限受限进入 UNKNOWN，
  启动/停止/删除拒绝未校验操作，UI 对 UNKNOWN 禁用删除。
- P-03：维持 V1.0 不引入 OpenAPI → TypeScript 代码生成；新增 API 路径/方法/关键 DTO 契约测试。
- O-01：Vitest 9 项覆盖 service-state 与 dashboard 派生。
- O-02：NetworkChart 改为 React.lazy；入口 453.86 KB，图表 chunk 495.28 KB。

最终验证：61 后端 pytest、ruff、9 前端单测、`check:arch` + build、5 E2E、start.sh 冒烟均通过。

## 每批闭环定义

1. 扫描并记录重复/偏离。
2. 先跑相关测试建立基线。
3. 迁移所有调用方，删除被替代实现。
4. 运行受影响后端测试与前端构建；涉及进程控制/端口归属时补跑 E2E。
5. 更新本文档、ADR 与任务池。
6. 独立提交（一个批次一个 commit）。
