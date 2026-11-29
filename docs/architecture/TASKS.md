# 架构治理任务池

状态：`DONE` 已落地并验证；`OPEN` 已确认但未实施；`PENDING` 需要产品/架构决策，暂不实施。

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

## 待确认（需要产品决策）

| ID | 事项 | 影响 | 默认建议 |
|---|---|---|---|
| P-01 | Managed 服务主进程退出但进程组成员仍存活时，停止操作当前标记为 STOPPED 而不清组。是否改为继续按记录的 PGID 清理残留组？ | 行为变更、可能误杀；需明确产品语义 | 先记录并保持现状；如需改变，应增加“服务组仍存活”状态与二次确认 |
| P-02 | `UNKNOWN` 状态目前仅在权限异常时理论上出现，但缺少强制构造路径。是否需要显式状态机与 UI 验收用例？ | 状态机扩展 | 保持现有计算逻辑，补充文档与测试基线后再扩展 |
| P-03 | 是否引入 OpenAPI → TypeScript 代码生成（ADR-009 的后续） | 构建链复杂度 | V1.0 不引入 |

## 开放改进（安全、可后续实施）

| ID | 事项 | 价值 | 风险 |
|---|---|---|---|
| O-01 | 为前端增加 Vitest 单元测试，覆盖 `lib/service-state.ts` / `lib/dashboard.ts` | 派生规则回归保护 | 新依赖与测试配置 |
| O-02 | Vite 手动分包，降低 947 KB 单 chunk | 首屏加载 | 构建配置变更，需 E2E 回归 |
| O-04 | 评估 log pump 生命周期登记，便于诊断孤儿泵进程 | 可观测性 | 需要新的运行时状态 |
| O-05 | 把后端 `Settings` 重命名为 `AppConfig`，避免与用户设置混淆 | 命名清晰 | 大范围 import 变更，收益有限 |
| O-06 | 两个并发认领请求可能为同一候选创建重复 Adopted Service；重复登记还会导致端口归属只取最后一个服务。可在事务内二次校验或加唯一约束 | 数据一致性 | 需要迁移与冲突错误映射；当前为既有竞态，未在治理中改变 |
| O-07 | 健康检查（外部 HTTP GET）仍在 ServiceRegistry 内，可拆为独立服务 | 内聚性 | 低；当前实现稳定，拆分收益有限 |
