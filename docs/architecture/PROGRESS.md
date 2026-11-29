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

> Commit 列在对应提交后填写；最终提交中保留本表。

## 独立复审（2026-11-30）

- 结论：未发现本次重构引入的高/中危行为回归；claim、端口归属、Dashboard、调度器、WebSocket
  payload、启停身份校验与设置持久化均与基线一致。
- 已修复：`GET /ports/listening` 不再由路由直接触发扫描，改由 `ServiceRegistry.refresh_ports_listing`
  承担；前端 Dashboard 的运行态判断改用 `service-state.isServiceRunning`。
- 已补测试：Scheduler 扫描/采样循环（事件序列与 payload）、`DiscoveryEngine.sync` 的 added/removed、
  Dashboard top-resources/events API、未知服务子资源 404、Processes Tab E2E。
- 保留事项：并发认领会话可能为同一候选创建重复 Adopted Service（既有竞态，O-06），
  本轮不改数据库约束；重复登记时端口归属只取最后一个服务。

## 每批闭环定义

1. 扫描并记录重复/偏离。
2. 先跑相关测试建立基线。
3. 迁移所有调用方，删除被替代实现。
4. 运行受影响后端测试与前端构建；涉及进程控制/端口归属时补跑 E2E。
5. 更新本文档、ADR 与任务池。
6. 独立提交（一个批次一个 commit）。
