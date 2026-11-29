# 架构治理任务池

状态：`DONE` 已落地并验证；`OPEN` 已确认但未实施；`PENDING` 需要产品/架构决策（当前无）。

## 治理项

| ID | 任务 | 状态 | 验证 |
|---|---|---|---|
| G-01 | 建立架构地图、依赖规则、状态所有权文档 | DONE | 文档评审 |
| G-02 | 启动配置校验单一实现（ADR-001） | DONE | pytest + API 测试 |
| G-03 | Service 写入所有权收敛到 Registry（ADR-002） | DONE | Discovery/API 测试 |
| G-04 | 端口归属单一实现（ADR-003） | DONE | 子进程端口测试 |
| G-05 | Dashboard 聚合下沉（ADR-004） | DONE | Dashboard API 测试 |
| G-06 | 实时事件契约集中（ADR-005） | DONE | 事件契约测试 |
| G-07 | 调度器移动到服务层（ADR-006） | DONE | 全量 pytest |
| G-08 | 前端派生状态集中（ADR-007） | DONE | tsc 构建 + E2E |
| G-09 | 脚本公共逻辑抽取（ADR-008） | DONE | bash -n + E2E |
| G-10 | 删除死代码与重复实现 | DONE | rg + pytest |
| G-11 | 建立后端分层 AST 检查与前端架构检查 | DONE | test_architecture / check:arch |
| G-12 | 修复重复配置 logging handler 泄漏 | DONE | 多 App 测试 |
| G-13 | Service JSON 字段统一安全解码 | DONE | 单元测试 |
| G-14 | ServiceCreate/ServiceUpdate 字段归一化复用同一实现 | DONE | pytest |
| G-15 | 服务详情抽屉与 Discovery 页面组件拆分 | DONE | build + E2E |
| G-16 | 状态字面量、Discovery/Scheduler 所有权防回归检查 | DONE | test_architecture |
| G-17 | Service 管理模式徽章统一为领域组件 | DONE | build |
| G-18 | 复审补齐：Scheduler/Discovery.sync 直测、Dashboard API、进程树 E2E | DONE | pytest / E2E |
| G-19 | 并发认领串行化 + 事务内身份二次检查（ADR-014） | DONE | 并发 pytest |
| G-20 | Managed 残留进程组识别与停止清理（ADR-016） | DONE | 生命周期 pytest |
| G-21 | 权限受限进入 UNKNOWN 并拒绝未校验操作（ADR-015） | DONE | 进程状态 + API pytest |
| G-22 | OpenAPI 路径/方法/DTO 契约测试；维持不引入代码生成（ADR-009） | DONE | test_openapi_contract |
| G-23 | Vitest 覆盖前端派生逻辑（ADR-017） | DONE | 9 项单测 |
| G-24 | ECharts 按需加载，拆分入口包（ADR-017） | DONE | build 453/495 KB |

## 待确认（需要产品决策）

当前无。P-01/P-02/P-03 已于 2026-11-30 完成或形成明确决策，见 G-20/G-21/G-22。

## 开放改进（安全、可后续实施）

| ID | 事项 | 价值 | 风险 |
|---|---|---|---|
| O-04 | 评估 log pump 生命周期登记，便于诊断孤儿泵进程 | 可观测性 | 需要新的运行时状态 |
| O-05 | 把后端 `Settings` 重命名为 `AppConfig`，避免与用户设置混淆 | 命名清晰 | 大范围 import 变更，收益有限 |
| O-06 | 跨进程/多实例共享数据库时的并发认领仍需唯一约束（单后端已由进程内锁覆盖） | 多实例数据一致性 | 当前运行方式不支持多后端；需要迁移与冲突错误映射 |
| O-07 | 健康检查（外部 HTTP GET）仍在 ServiceRegistry 内，可拆为独立服务 | 内聚性 | 低；当前实现稳定，拆分收益有限 |
| O-08 | 主进程 PID 被复用且旧进程组仍有成员时，identity_changed 路径会清除主身份而未清理记录 PGID；需要组级清理状态或二次确认 | 极端残留边界 | 低频；需要新的组级身份/清理语义，不能安全自动推断 |
