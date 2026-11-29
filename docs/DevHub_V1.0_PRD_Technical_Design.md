# DevHub V1.0 — 产品需求文档（PRD）与技术设计（Technical Design）

> **产品名称：** DevHub  
> **版本：** V1.0  
> **文档状态：** 开发基准版  
> **目标平台：** macOS  
> **产品形态：** 本地 Web 应用  
> **文档日期：** 2026-11-29

---

## 0. 文档目的与决策基线

本文档是 DevHub V1.0 的产品需求、技术架构和验收基准。实现过程中如有冲突，以本文档中明确的 V1.0 范围和安全约束为准；不得为了追求架构完整性而擅自扩大范围。

### 0.1 已确认的产品决策

| 维度 | 最终决策 |
|---|---|
| 产品形态 | 本地 Web 应用，通过浏览器访问 |
| 操作系统 | 第一阶段仅支持 macOS |
| 端口扫描 | 扫描本机所有可见的 TCP LISTEN 端口；界面重点展示个人开发服务 |
| 服务发现 | 全局端口扫描 + 用户指定开发目录辅助识别；发现后由用户认领 |
| 服务管理 | 支持 DevHub 启动的服务，也支持认领外部进程；外部进程停止前二次确认 |
| 服务管理粒度 | 一个独立启动命令对应一个 Service；V1.0 不做 Project → Services 多级管理 |
| 资源监控 | CPU、内存、进程数量、服务网络连接数量；整机网络吞吐 |
| 自定义配置 | 名称、描述、分类、标签、项目路径、工作目录、启动命令、环境变量、预期端口、Web 地址、可选健康检查地址、自动启动开关 |
| 视觉风格 | 深色未来科技风，强调简洁、清晰和可读性，避免过度霓虹装饰 |
| 扩展范围 | V1.0 只管理本地开发服务与 Web 应用，不纳入 Docker 等扩展 |
| 安全策略 | 仅监听本机回环地址，不提供局域网或远程访问 |
| DevHub 启动方式 | 用户执行 `./start.sh` 手动启动；V1.0 不安装 LaunchAgent |

### 0.2 六项细化决策

1. **Service 粒度：** 每个独立启动命令对应一个 Service。一个项目有前端、后端两个启动命令时，登记为两个 Service。可通过项目路径、分类或标签关联，但不提供项目级联动启停。
2. **外部进程：** 认领后可以监控；停止前必须二次确认。若没有完整启动配置，停止后不能重启。若补齐并保存启动配置，可通过该配置重新启动。
3. **网络监控：** 每个服务展示当前网络连接数量；整机展示上传、下载吞吐。V1.0 不实现进程级网络字节统计。
4. **开发目录：** 只使用用户手动配置的目录作为项目路径识别依据，不自动遍历常见目录。端口扫描仍然是全局扫描，不受开发目录限制。
5. **服务自动启动：** 每个 Managed Service 可设置是否随 DevHub 启动，默认关闭；仅对配置完整的 Managed Service 生效。
6. **DevHub 启动：** 使用 `./start.sh`。脚本启动本地后端并打开浏览器；通过终端 `Ctrl+C` 结束 DevHub。V1.0 不做开机常驻和系统托盘。

---

# 第一部分：产品需求文档（PRD）

## 1. 产品概述

### 1.1 产品背景

个人开发过程中，用户会在本机运行多个 Web 应用、Agent 服务、API 服务和开发工具。这些应用可能通过 `npm run dev`、`python main.py`、`uvicorn` 等命令启动，并占用不同的本地端口。

随着项目数量增加，会出现以下问题：

- 不清楚当前有哪些个人开发服务正在运行。
- 不容易确认某个端口由哪个进程占用。
- 每个项目需要单独打开终端并执行启动命令。
- 停止服务时需要查找 PID 或手动结束进程。
- 多个服务同时运行时，难以判断 CPU、内存资源消耗来自哪里。
- 新启动的服务容易被遗忘，端口和启动方式缺少统一记录。
- 电脑重启或项目切换后，服务配置需要重新查找。

DevHub 通过一个本地 Web 控制台统一解决这些问题。

### 1.2 产品定位

DevHub 是一个面向个人开发者的 macOS 本地开发服务管理工具。

它以 **Service（服务）** 为核心管理对象，将服务配置、运行进程、端口占用和资源状态关联起来，提供统一发现、登记、启动、停止、监控和配置管理能力。

### 1.3 核心价值

- **统一查看：** 一处查看已登记服务、运行状态、端口和资源占用。
- **自动发现：** 扫描本机 TCP 监听端口，识别可能属于个人开发项目的新服务。
- **集中控制：** 对已配置服务执行启动、停止和重启。
- **资源可见：** 了解每个服务及其子进程的 CPU、内存和连接情况。
- **配置持久化：** 保存项目路径、启动命令和环境变量，避免反复查找。

### 1.4 目标用户

单机使用 DevHub 的个人开发者，尤其是同时维护多个本地 Web 应用、Python 服务、Node.js 项目和 AI Agent 项目的用户。

### 1.5 典型使用场景

**场景 A：查看本机开发环境**

打开 DevHub Dashboard，查看运行服务数量、占用端口、CPU 和内存总体情况，并快速找到资源消耗较高的服务。

**场景 B：发现新启动的服务**

用户在终端启动一个新的 FastAPI 服务。DevHub 扫描到其监听端口，结合进程命令和工作目录生成候选项。用户检查信息后点击认领，服务进入 Services 列表。

**场景 C：集中启动项目**

用户在 Services 页面点击某个已配置服务的启动按钮。DevHub 在指定工作目录下执行启动命令，并采集该服务的进程、端口和日志。

**场景 D：停止外部进程**

用户认领了一个此前在终端启动的服务。点击停止后，DevHub 展示进程名称、PID、命令和端口，用户二次确认后，DevHub 尝试向目标进程发送 SIGTERM。

**场景 E：查看资源占用**

用户发现电脑运行变慢，打开 Services 页面按内存排序，查看哪个服务及其子进程占用了较多内存。

---

## 2. V1.0 范围

### 2.1 必须实现（P0）

| 模块 | 功能 |
|---|---|
| Dashboard | 服务数量、端口数量、CPU、内存、资源排行、最近事件 |
| Services | 服务列表、搜索筛选、详情、创建、编辑、删除 |
| Process Control | 启动、停止、重启、进程树识别 |
| Port Scanner | 全局 TCP LISTEN 扫描、PID 和进程信息关联 |
| Discovery | 新服务候选识别、认领、忽略本次候选 |
| Monitoring | CPU、RSS 内存、进程数、网络连接数、整机网络吞吐 |
| Configuration | 项目路径、工作目录、启动命令、环境变量、预期端口、Web 地址、健康检查地址、自动启动 |
| Logs | Managed Service 标准输出和错误日志 |
| Persistence | SQLite 持久化服务配置和事件 |
| Safety | 本机监听、进程身份校验、危险操作确认、敏感环境变量保护 |

### 2.2 明确不做（Non-goals）

V1.0 不实现以下功能：

- Windows、Linux 跨平台支持。
- Docker、容器编排和 Kubernetes 管理。
- Project → Services 多级管理、服务依赖编排。
- 进程级网络上传/下载字节数统计。
- 远程访问、局域网访问、账号系统和云端同步。
- AI 自动诊断、自动修复或自动生成启动命令。
- 自动接管所有系统进程。
- 自动扫描整个用户目录或磁盘。
- macOS 菜单栏、系统托盘、LaunchAgent 和开机常驻。
- 长期历史资源分析和复杂告警系统。
- 自定义主题编辑器、复杂动画和可视化编排。

### 2.3 范围控制原则

- 优先完成端到端可用流程，不为未来可能性提前实现复杂抽象。
- 不引入 Redis、PostgreSQL、Docker 等非必要基础设施。
- 不把服务发现候选直接当作可信服务，不自动执行候选进程的命令。
- 不以 root 权限运行。
- 不将“进程可见”误认为“进程一定可控制”。
- 真实状态必须来自系统进程和端口信息，不允许用静态假数据冒充运行状态。

---

## 3. 核心概念与业务规则

### 3.1 Service

Service 是 DevHub 的核心持久化对象。

**定义：一个可独立识别、配置和管理的开发服务，通常对应一个独立启动命令。**

示例：

| Service | 启动命令 | 工作目录 |
|---|---|---|
| Agent Backend | `uvicorn main:app --reload` | `~/Projects/agent/backend` |
| Agent Frontend | `npm run dev` | `~/Projects/agent/frontend` |
| Knowledge API | `python main.py` | `~/Projects/knowledge/api` |

V1.0 不将上述服务自动合并为一个 Project，也不提供跨服务的整体启停。

一个 Service 可以对应：

- 一个主进程和多个子进程。
- 零个、一个或多个 TCP 监听端口。
- 一个可选的 Web 访问地址。

端口和 PID 是动态运行属性，不是 Service 的唯一身份。

### 3.2 Process Instance

Process Instance 表示某个 Service 当前对应的运行进程实例。

- Managed：由 DevHub 启动并记录进程身份。
- Adopted：由外部终端或其他工具启动，用户通过 Discovery 认领。
- Observed：扫描发现但尚未认领的监听进程，不属于已登记 Service。

进程身份至少由 `PID + create_time` 共同确认，不能仅凭 PID 判断进程身份，以防 PID 被系统复用。

### 3.3 Port Binding

Port Binding 是扫描得到的实时监听信息，包括：

- 协议：V1.0 只处理 TCP。
- 本地监听地址。
- 端口号。
- PID。
- 进程名称。
- 监听状态。

同一个 Service 可以关联多个 Port Binding。端口绑定由系统扫描结果决定，不能由用户填写的预期端口覆盖。

### 3.4 服务管理模式

| 模式 | 含义 | 启动 | 停止 | 重启 |
|---|---|---:|---:|---:|
| Managed | DevHub 启动并管理 | 支持 | 支持 | 支持 |
| Adopted | 用户认领的外部进程 | 仅有完整启动配置时支持 | 二次确认后支持 | 仅有完整启动配置时支持 |
| Observed | 尚未认领的扫描结果 | 不支持 | 不支持 | 不支持 |

Adopted 服务补齐启动命令、工作目录等配置后，用户可以选择通过保存的配置重新启动。重新启动后由 DevHub 作为 Managed 进程管理。

### 3.5 服务状态

建议统一以下状态：

| 状态 | 含义 |
|---|---|
| `RUNNING` | 能够验证对应进程仍然存在 |
| `STOPPED` | 当前没有对应运行实例 |
| `STARTING` | 启动操作进行中 |
| `STOPPING` | 停止操作进行中 |
| `ERROR` | 最近一次启动或运行出现错误 |
| `UNKNOWN` | 权限不足或进程信息无法确认，不能可靠判断状态 |

状态必须由后端根据真实进程状态计算，不允许前端自行维护一份与后端不一致的状态。

### 3.6 自动启动规则

- 每个 Service 有 `auto_start` 布尔配置，默认 `false`。
- 仅当 Service 为 Managed，且启动命令、工作目录等配置有效时，才允许开启。
- DevHub 每次启动时只执行一次自动启动检查。
- 自动启动失败时记录事件和错误，不反复无限重试。
- 不自动启动 Adopted 或未配置启动命令的服务。
- 用户可在 Services 页面手动启动服务。

### 3.7 删除规则

- 删除 Service 只删除 DevHub 的登记信息，不应隐式终止系统进程。
- 正在运行的 Service 不允许直接删除。用户需要先停止或明确解除登记。
- 删除前展示影响说明。
- 删除后保留与服务关联的审计事件时，应将服务外键设为可空或采用软删除策略；V1.0 可选择软删除以保留事件记录。

---

## 4. 功能需求

## 4.1 Dashboard

### 4.1.1 页面目标

用户打开 DevHub 后，快速了解本机开发服务的整体状态。

### 4.1.2 展示内容

**全局概览卡片：**

- Running Services：当前运行的已登记服务数量。
- Active Ports：已登记服务关联的唯一 TCP 监听端口数量。
- CPU Usage：所有已登记运行服务的 CPU 总占用。
- Memory Usage：所有已登记运行服务的 RSS 内存总量。

**资源排行：**

- CPU Top 5。
- Memory Top 5。
- 每项显示服务名称、CPU、内存和运行状态。

**最近活动：**

- 服务启动成功或失败。
- 服务停止。
- 发现新候选。
- 服务认领。
- 服务异常退出。

**整机网络：**

- 系统总上传吞吐。
- 系统总下载吞吐。

### 4.1.3 指标定义

- CPU：按逻辑 CPU 总数归一化为 0%–100%，即进程树 CPU 时间占整机总计算能力的比例。不要直接展示可能超过 100% 的单核累计口径。
- Memory：进程树所有可访问进程的 RSS 求和。
- Process Count：进程树中可确认的进程数量。
- Active Ports：按协议、地址和端口去重后的监听端点数量；Dashboard 应注明统计口径。
- Network Connections：与服务进程 PID 关联的当前 TCP 连接数量。
- System Network Throughput：通过 `psutil.net_io_counters()` 的采样差值计算 bytes/sec。它是整机指标，不归属到某个 Service。

### 4.1.4 空状态

没有登记服务时，Dashboard 应显示清晰的空状态，并引导用户前往 Discovery 或手动添加 Service。不能显示伪造的服务数据。

---

## 4.2 Services

### 4.2.1 服务列表

建议使用紧凑、可排序的表格。

| 字段 | 说明 |
|---|---|
| Name | 服务名称 |
| Status | 当前状态 |
| Mode | Managed / Adopted |
| Ports | 实际监听端口 |
| PID | 主进程 PID |
| CPU | 进程树 CPU |
| Memory | 进程树 RSS |
| Processes | 进程树数量 |
| Connections | 当前网络连接数量 |
| Uptime | 当前运行时长 |
| Actions | 启动、停止、重启、详情 |

### 4.2.2 列表操作

- 按名称搜索。
- 按状态筛选。
- 按分类筛选。
- 按 CPU、内存、端口排序。
- 打开服务 Web 地址。
- 进入服务详情。
- 启动、停止、重启。

批量启停不是 V1.0 的必要能力；若开发成本较高，明确不实现。

### 4.2.3 服务详情

详情页或侧边抽屉包含：

**Overview**
- 名称、描述、分类、标签。
- 管理模式和运行状态。
- 项目路径、工作目录。
- 当前端口、PID、运行时间。
- CPU、内存、进程数量、网络连接数量。
- Web 访问地址。

**Processes**
- 主进程及子进程树。
- PID、PPID、进程名称、命令行。
- 每个进程的 CPU 和 RSS（权限允许时）。
- 进程对应的监听端口。

**Configuration**
- 项目路径。
- 工作目录。
- 启动命令。
- 普通环境变量。
- 敏感环境变量（只展示变量名和已配置状态，不回显值）。
- 预期端口。
- Web 地址。
- 可选健康检查 URL。
- 是否随 DevHub 启动。

**Logs**
- Managed Service 的 stdout 和 stderr。
- 最近日志内容。
- 支持刷新和限制返回行数。
- Adopted 服务不承诺读取其原终端历史输出，应显示明确说明。

### 4.2.4 新建与编辑

必填：

- 服务名称。
- 工作目录（启动配置存在时必填）。
- 启动命令（Managed 启动能力必填）。

选填：

- 描述。
- 分类。
- 标签。
- 项目路径。
- 环境变量。
- 敏感环境变量。
- 预期端口。
- Web 地址。
- 健康检查 URL。
- 自动启动。

预期端口仅用于识别和展示，不代表 DevHub 能强制修改应用实际监听端口。实际端口始终来自系统扫描结果。

健康检查 URL 为可选项。V1.0 只做简单 HTTP(S) GET 状态检测，不做自动重启或复杂探活编排；如果实现会明显拖慢核心交付，可将该字段保留但将健康检查执行能力列为后续增强，不得影响核心功能。

---

## 4.3 Port Scanner

### 4.3.1 扫描范围

- 扫描本机可见的所有 TCP `LISTEN` 端口。
- 同时识别 IPv4 和 IPv6。
- 不扫描 UDP。
- 不使用 `sudo` 提权。
- 不将 DevHub 自身监听端口和进程列为个人开发服务。
- 对权限不足、信息缺失的条目保留部分信息，并标记 `UNKNOWN` 或权限提示。

### 4.3.2 扫描数据

每个监听端点尽可能获取：

- PID。
- 进程名称。
- 进程命令行。
- 父 PID。
- 可执行文件路径。
- 工作目录。
- 用户 UID。
- 进程创建时间。
- 本地 IP 和端口。

### 4.3.3 实现建议

优先使用 `psutil.net_connections(kind="tcp")` 获取连接信息；在 macOS 上遇到权限限制或信息不完整时，可使用 `lsof -nP -iTCP -sTCP:LISTEN` 作为补充或回退。

调用系统命令必须使用参数数组，不得通过拼接用户输入构造 Shell 命令。扫描失败应返回可理解的错误和部分结果，不得让整个后端崩溃。

---

## 4.4 Discovery

### 4.4.1 发现流程

1. 全局扫描 TCP LISTEN 端口。
2. 获取监听 PID 对应的进程元信息。
3. 检查进程是否属于当前用户。
4. 读取用户配置的开发目录。
5. 检查进程工作目录是否位于这些目录内。
6. 结合命令行特征、进程父子关系和监听端口，生成候选服务。
7. 与已登记 Service 的运行进程身份比对，避免重复展示。
8. 将候选展示给用户，由用户决定认领或忽略。

### 4.4.2 识别规则

可使用以下信号辅助判断：

- 进程 UID 与当前用户一致。
- 进程工作目录位于用户指定开发目录内。
- 命令行包含常见开发启动命令，如 `node`、`npm`、`pnpm`、`yarn`、`python`、`uvicorn`、`vite`、`next` 等。
- 监听端口属于常见开发端口范围。
- 父进程或祖先进程的工作目录和命令行能够关联到项目。

这些规则只能生成“候选”，不能直接认定进程属于个人项目。不得仅凭端口号判断服务身份。

### 4.4.3 候选分组

V1.0 采用简单策略：

- 优先将监听进程关联到最近的、工作目录位于配置开发目录中的合适祖先进程。
- 无法关联时，以监听进程自身作为候选。
- 候选身份使用 PID + create_time 等进程指纹，避免 PID 复用导致误匹配。
- 不做复杂的跨项目进程图推理。

### 4.4.4 认领

用户点击认领后：

- 创建一个 Adopted Service。
- 自动填入可获得的名称、PID、工作目录、项目路径、端口和命令行。
- 用户可以编辑服务名称、分类和描述。
- 默认不自动生成或执行启动命令。
- 若用户希望后续重启，需要自行确认并保存可执行的启动命令与工作目录。

### 4.4.5 忽略

用户可以忽略当前候选。V1.0 可先在当前运行会话内隐藏该候选；不要求实现复杂的永久忽略规则管理。

### 4.4.6 其他监听进程

提供“其他监听端口”折叠区域，用于查看未被判定为开发服务的监听进程。不要把所有系统进程塞入默认服务列表。

---

## 4.5 Process Manager

### 4.5.1 启动 Managed Service

启动前校验：

- 启动命令非空。
- 工作目录存在且为目录。
- 命令可解析。
- 服务当前没有已确认运行的实例。
- 预期端口（如填写）没有被其他进程占用；若被占用，提示冲突，不要自动杀掉占用进程。

执行要求：

- 使用 `subprocess.Popen`。
- 默认 `shell=False`。
- 使用 `shlex.split()` 将简单命令行解析为 argv。
- 不支持 Shell 管道、重定向、变量展开和复合命令；复杂启动逻辑应写入脚本，再使用 `bash ./start.sh` 或对应解释器执行。
- 指定 `cwd`。
- 合并系统环境变量与用户配置环境变量。
- 使用 `start_new_session=True` 创建独立进程组。
- stdout、stderr 写入服务日志文件。
- 记录 PID、create_time、PGID 和启动时间。

### 4.5.2 停止 Managed Service

- 先校验 PID 和 create_time。
- 校验记录的进程组身份。
- 向该 Managed Service 独立进程组发送 SIGTERM。
- 等待有限时间（建议 5 秒）。
- 超时后再次校验进程组身份，再发送 SIGKILL。
- 记录停止事件和最终状态。

不得通过 `pkill -f`、模糊进程名匹配或未验证的 PID 执行终止操作。

### 4.5.3 停止 Adopted Service

- 点击停止时展示二次确认弹窗。
- 弹窗展示服务名、PID、进程命令、端口和风险说明。
- 再次校验 PID、create_time、UID 和命令指纹。
- 默认只向确认的目标 PID 发送 SIGTERM。
- 不自动杀死整个外部进程组或不相关父进程。
- 超时后不自动升级为 SIGKILL；可提供再次确认的强制终止操作，或者保持为待处理状态。
- 进程已经退出时，只更新状态，不发送信号。

### 4.5.4 重启

- Managed：停止后按保存配置重新启动。
- Adopted：只有启动配置完整时才允许重启；重启前说明将终止当前外部进程，再使用 DevHub 保存的配置启动新实例。
- 没有启动配置时禁用重启按钮，并说明原因。

### 4.5.5 进程身份保护

至少使用 PID + create_time 验证身份；可额外比较 UID、命令行摘要和 PGID。任何身份校验失败都应拒绝终止操作并提示用户刷新状态。

---

## 4.6 Resource Monitor

### 4.6.1 采样指标

每个 Service：

- CPU 使用率。
- RSS 内存。
- 进程树数量。
- TCP 网络连接数量。

整台机器：

- 网络上传 bytes/sec。
- 网络下载 bytes/sec。

### 4.6.2 采样频率

建议默认：

- 端口扫描：3 秒。
- 资源采样：2 秒。
- 前端实时刷新：通过 WebSocket 推送，避免频繁无意义的全量 HTTP 轮询。

频率应集中配置，避免多个模块各自启动重复扫描任务。

### 4.6.3 子进程聚合

- Managed Service：从记录的主进程递归获取子进程。
- Adopted Service：从认领的进程 PID 获取可访问的子进程。
- 使用 `(pid, create_time)` 去重。
- 处理进程退出、权限不足和进程树变化。
- 不因单个子进程 AccessDenied 导致整个 Service 监控失败。

### 4.6.4 指标边界

- RSS 是物理内存驻留集估算，不等同于应用真实独占内存。
- CPU 按整机逻辑核心数归一化。
- 网络连接数按当前可见连接统计，可能受 macOS 权限影响。
- 整机网络吞吐由系统计数器差值计算。
- 不实现每个 Service 的精确网络字节数。
- 不持久化长期资源历史。V1.0 以实时监控为主；如实现短时间趋势，只保留内存环形缓冲区。

---

## 4.7 Logs

- 仅对 Managed Service 可靠采集 stdout 和 stderr。
- 每个 Service 使用独立日志文件。
- 建议单文件 10 MB，保留 3 个轮转文件。
- 日志读取支持限制行数，避免一次加载超大文件。
- 不记录敏感环境变量值。
- Adopted 服务显示“该进程由外部终端启动，DevHub 无法读取其启动前的终端输出”。
- 启动失败、停止失败和异常退出记录到 Service Events。

---

## 4.8 Settings

V1.0 只提供必要设置：

- 用户指定的开发目录列表。
- 端口扫描间隔。
- 资源采样间隔。
- 日志保留大小和数量（可先使用默认值）。
- 数据目录和版本信息。

开发目录只用于进程工作目录匹配和服务识别，不对目录进行无边界递归扫描。

---

# 第二部分：技术设计（Technical Design）

## 5. 总体架构

### 5.1 架构原则

采用 **单机本地部署的模块化单体架构（Modular Monolith）**。

- 前端：React SPA。
- 后端：FastAPI。
- 数据库：SQLite。
- 进程扫描、资源监控和生命周期管理均在本机后端完成。
- 前后端通过 REST API 和 WebSocket 通信。
- 生产模式下由 FastAPI 提供构建后的前端静态资源。
- 不需要独立消息队列、缓存服务或容器。

### 5.2 架构图

```mermaid
flowchart TB
    U[Browser: 127.0.0.1] --> FE[React + TypeScript]
    FE -->|REST / WebSocket| API[FastAPI]
    API --> SVC[Service Registry]
    API --> SCAN[Port Scanner & Discovery]
    API --> SUP[Process Supervisor]
    API --> MON[Resource Monitor]
    API --> LOG[Log Manager]
    SVC --> DB[(SQLite)]
    SUP --> PROC[macOS Processes]
    SCAN --> OS[macOS Process & Socket APIs]
    MON --> OS
    LOG --> FS[Local Log Files]
    SUP --> KC[macOS Keychain]
```

### 5.3 技术选型

| 层 | 技术 | 用途 |
|---|---|---|
| 前端 | React + TypeScript | 页面与交互 |
| 构建 | Vite | 前端构建和开发服务器 |
| UI | Tailwind CSS + shadcn/ui | 基础组件与样式 |
| 图表 | ECharts | CPU、内存等简洁图表 |
| 后端 | Python + FastAPI | API、任务调度和服务管理 |
| 进程信息 | psutil | 进程、资源和网络连接 |
| 端口扫描 | psutil + lsof fallback | TCP LISTEN 扫描 |
| ORM | SQLAlchemy 2.x | SQLite 数据访问 |
| Migration | Alembic | 数据库结构版本管理 |
| 实时通信 | WebSocket | 推送状态和指标 |
| 日志 | Python logging + 文件轮转 | 后端和服务日志 |
| 敏感配置 | macOS Keychain（keyring） | 保存敏感环境变量 |
| 测试 | Pytest + Playwright | 后端和关键前端流程测试 |

版本号应使用项目创建时相互兼容的稳定版本，并锁定依赖，不要盲目追逐最新版本。

---

## 6. 后端模块设计

建议后端按业务职责拆分，避免将所有逻辑写在 FastAPI Router 中。

```text
backend/
  app/
    main.py
    api/
      routes/
        health.py
        dashboard.py
        services.py
        discovery.py
        settings.py
        logs.py
      websocket.py
    core/
      config.py
      security.py
      database.py
      scheduler.py
      events.py
    models/
      service.py
      service_runtime.py
      service_event.py
      app_setting.py
    schemas/
      service.py
      discovery.py
      monitoring.py
      settings.py
    services/
      service_registry.py
      port_scanner.py
      discovery_engine.py
      process_supervisor.py
      resource_monitor.py
      log_manager.py
      keychain_manager.py
    repositories/
      service_repository.py
      event_repository.py
    tests/
```

### 6.1 Port Scanner

职责：

- 周期性扫描 TCP LISTEN 端口。
- 获取端口与 PID 的映射。
- 获取 PID 对应进程信息。
- 对权限异常做容错。
- 将扫描快照提供给 Discovery 和 Monitor。

接口示意：

```python
class PortScanner:
    def scan_listening_ports(self) -> list[PortBinding]:
        ...

    def get_process_metadata(self, pid: int) -> ProcessMetadata | None:
        ...
```

扫描结果应保存在内存快照中，供多个模块复用，避免 Discovery、Dashboard 和 Monitor 分别执行重复的系统扫描。

### 6.2 Discovery Engine

职责：

- 使用扫描快照识别候选服务。
- 读取用户配置的开发目录。
- 结合进程元信息和父子关系进行候选归并。
- 排除 DevHub 自身进程和已登记进程。
- 提供候选列表、认领和本次忽略能力。

候选不要求持久化到 SQLite。用户认领后才创建 Service 记录。

### 6.3 Process Supervisor

职责：

- 校验启动配置。
- 启动 Managed Service。
- 记录 PID、create_time、PGID。
- 停止和重启 Managed Service。
- 安全停止 Adopted Service。
- DevHub 重启后校验已有 Managed 进程。
- 管理自动启动任务。

不要在 API 路由中直接调用 `subprocess.Popen` 或 `os.kill`，统一通过 Supervisor 执行。

### 6.4 Resource Monitor

职责：

- 定时读取服务进程树。
- 计算 CPU、RSS、进程数量。
- 统计服务当前网络连接数。
- 计算整机网络吞吐。
- 将最新快照通过内存状态层提供给 API 和 WebSocket。

### 6.5 Service Registry

职责：

- 创建、读取、更新和删除 Service。
- 校验服务配置。
- 维护服务管理模式和运行信息。
- 记录关键生命周期事件。

### 6.6 Log Manager

职责：

- 为每个 Managed Service 建立 stdout/stderr 日志文件。
- 控制日志轮转。
- 安全读取最近 N 行。
- 避免将敏感配置写入日志。

---

## 7. 数据库设计

### 7.1 存储位置

建议使用 macOS 应用数据目录：

```text
~/Library/Application Support/DevHub/
  devhub.db
  logs/
    backend.log
    services/
      <service-id>.log
      <service-id>.log.1
      <service-id>.log.2
```

数据库和日志不放在项目源码目录中。

### 7.2 services

| 字段 | 类型 | 说明 |
|---|---|---|
| id | TEXT / UUID | 主键 |
| name | TEXT | 服务名称，必填 |
| description | TEXT | 描述 |
| category | TEXT | 分类 |
| tags_json | TEXT | 标签 JSON |
| project_path | TEXT | 项目根目录 |
| working_directory | TEXT | 启动工作目录 |
| command | TEXT | 启动命令 |
| expected_ports_json | TEXT | 预期端口列表 |
| web_url | TEXT | 快捷访问地址 |
| health_check_url | TEXT | 可选健康检查地址 |
| auto_start | BOOLEAN | 是否随 DevHub 启动，默认 false |
| management_mode | TEXT | MANAGED / ADOPTED |
| env_json | TEXT | 非敏感环境变量 |
| secret_env_keys_json | TEXT | Keychain 中敏感变量的键名映射 |
| is_deleted | BOOLEAN | 软删除标记 |
| created_at | DATETIME | 创建时间 |
| updated_at | DATETIME | 更新时间 |

敏感环境变量的值不得存入 `env_json` 或 SQLite。数据库只保存变量名及 Keychain 引用。

### 7.3 service_runtime

一个 Service 在 V1.0 中只允许有一个主运行实例。

| 字段 | 类型 | 说明 |
|---|---|---|
| service_id | TEXT | 主键及外键 |
| status | TEXT | 服务运行状态 |
| pid | INTEGER | 主进程 PID |
| process_create_time | REAL | 进程创建时间 |
| pgid | INTEGER | Managed 进程组 ID |
| started_at | DATETIME | 启动时间 |
| last_exit_code | INTEGER | 最近退出码 |
| last_error | TEXT | 最近错误 |
| last_seen_at | DATETIME | 最近确认时间 |
| updated_at | DATETIME | 更新时间 |

进程身份恢复必须校验 PID 和 create_time，不能只根据数据库中的 PID 发送信号。

### 7.4 service_events

| 字段 | 类型 | 说明 |
|---|---|---|
| id | INTEGER | 主键 |
| service_id | TEXT | 可空外键 |
| event_type | TEXT | 事件类型 |
| message | TEXT | 可读描述 |
| metadata_json | TEXT | 非敏感附加信息 |
| created_at | DATETIME | 事件时间 |

记录服务创建、认领、启动、停止、启动失败、异常退出、配置修改等事件。

### 7.5 app_settings

| 字段 | 类型 | 说明 |
|---|---|---|
| key | TEXT | 主键 |
| value_json | TEXT | 配置 JSON |
| updated_at | DATETIME | 更新时间 |

用于保存开发目录和扫描采样间隔等全局设置。

### 7.6 不持久化的数据

以下数据由后端运行时动态计算，不需要写入 SQLite：

- 当前 TCP 监听端口快照。
- 当前 Discovery 候选列表。
- 当前 CPU 和内存采样值。
- 当前网络连接数。
- 短时间资源趋势缓存。

---

## 8. API 设计

统一前缀：`/api/v1`

### 8.1 Health & Dashboard

| Method | Path | 说明 |
|---|---|---|
| GET | `/health` | 后端健康状态 |
| GET | `/dashboard/summary` | Dashboard 汇总 |
| GET | `/dashboard/top-resources` | CPU / Memory 排行 |
| GET | `/dashboard/events` | 最近事件 |

### 8.2 Services

| Method | Path | 说明 |
|---|---|---|
| GET | `/services` | 服务列表 |
| POST | `/services` | 新建服务 |
| GET | `/services/{id}` | 服务详情 |
| PATCH | `/services/{id}` | 更新配置 |
| DELETE | `/services/{id}` | 删除已停止服务 |
| POST | `/services/{id}/start` | 启动 |
| POST | `/services/{id}/stop` | 停止 |
| POST | `/services/{id}/restart` | 重启 |
| GET | `/services/{id}/processes` | 进程树 |
| GET | `/services/{id}/logs` | 最近日志 |
| GET | `/services/{id}/metrics` | 当前资源指标 |

### 8.3 Discovery & Ports

| Method | Path | 说明 |
|---|---|---|
| GET | `/discovery/candidates` | 候选服务 |
| POST | `/discovery/candidates/{id}/claim` | 认领候选 |
| POST | `/discovery/candidates/{id}/dismiss` | 忽略本次候选 |
| GET | `/ports/listening` | 当前可见 TCP LISTEN 端口 |
| POST | `/discovery/scan` | 请求立即扫描 |

### 8.4 Settings

| Method | Path | 说明 |
|---|---|---|
| GET | `/settings` | 读取全局设置 |
| PATCH | `/settings` | 更新全局设置 |

### 8.5 WebSocket

路径：`/api/v1/ws`

推送事件类型建议：

```json
{
  "type": "metrics.update",
  "timestamp": "2026-11-29T12:00:00Z",
  "data": {
    "service_id": "uuid",
    "cpu_percent": 4.2,
    "memory_rss_bytes": 123456789,
    "process_count": 3,
    "connection_count": 5
  }
}
```

其他事件：

- `service.status_changed`
- `discovery.candidate_added`
- `discovery.candidate_removed`
- `port.snapshot_updated`
- `system.network_updated`
- `service.event_created`

WebSocket 断开后，前端应自动重连，并在重连成功后重新请求一次完整快照。

### 8.6 API 约定

- 使用 Pydantic Schema 校验输入。
- 统一错误响应格式。
- 启停操作应返回明确的操作结果和错误原因。
- 对重复启动、重复停止进行幂等处理。
- 不向前端返回敏感环境变量值。
- 不通过 API 暴露任意 Shell 执行接口。

---

## 9. 前端页面与交互设计

### 9.1 信息架构

```text
DevHub
├── Dashboard
├── Services
│   ├── Service List
│   └── Service Detail Drawer
│       ├── Overview
│       ├── Processes
│       ├── Configuration
│       └── Logs
├── Discovery
│   ├── Potential Services
│   └── Other Listening Ports
└── Settings
    ├── Development Directories
    ├── Scan & Monitor Intervals
    └── About
```

### 9.2 视觉规范

**总体方向：** 未来科技感，但优先保证信息可读性和专业感。

- 默认深色主题。
- 深蓝黑或石墨色背景。
- 青蓝色作为主要强调色。
- 少量紫色用于辅助信息。
- 运行状态使用清晰的颜色和文字，不只依赖颜色表达。
- 卡片边框、阴影和发光效果克制使用。
- 图表线条简洁，避免大量装饰动画。
- 表格优先保证密度、对齐和可扫描性。
- 动效只用于状态切换、抽屉和加载反馈。

### 9.3 页面布局

侧边栏：

- Dashboard
- Services
- Discovery
- Settings

主内容区：

- 页面标题和简要说明。
- 关键指标或筛选操作。
- 主要表格、卡片和图表。

顶部状态区：

- DevHub 后端连接状态。
- 当前扫描状态。
- 最近一次扫描时间。

### 9.4 交互约束

- 所有按钮必须有真实功能。
- 启动、停止、重启必须显示执行中状态。
- 停止 Adopted 服务必须二次确认。
- 没有启动配置时，禁用启动或重启并说明原因。
- 空状态、加载状态、错误状态必须完整。
- 删除服务前说明不会自动终止外部进程。
- 不用静态假数据伪装真实系统指标。

---

## 10. 安全设计

DevHub 能够操作本机进程，因此安全设计是核心需求，不是后续优化项。

### 10.1 网络边界

- 后端只绑定 `127.0.0.1`，不绑定 `0.0.0.0`。
- 默认访问地址为 `http://127.0.0.1:8765`。
- 校验 Host Header，拒绝非预期 Host。
- 生产模式下前后端同源。
- 开发模式仅允许明确配置的本地 Vite Origin。
- 对会改变系统状态的请求校验 Origin，降低跨站请求伪造风险。
- 不提供远程管理接口。

### 10.2 最小权限

- 不以 root 或 sudo 启动 DevHub。
- 默认只管理当前用户有权访问的进程。
- 无权访问的进程显示为信息不完整或 UNKNOWN。
- 不为获取完整进程信息而自动请求管理员密码。

### 10.3 进程终止安全

- 终止前校验 PID + create_time。
- Managed 进程还要校验记录的 PGID。
- Adopted 进程必须二次确认。
- 不使用模糊进程名匹配。
- 不使用 `pkill -f`。
- 不因端口冲突自动杀死占用端口的进程。
- PID 身份不匹配时拒绝操作。

### 10.4 命令执行安全

- 默认 `shell=False`。
- 使用 argv 数组执行命令。
- 不提供任意命令执行 API。
- 只执行用户明确保存的启动配置。
- Discovery 候选命令只展示，不自动执行。
- 工作目录必须存在且为目录。
- 对命令解析失败、可执行文件不存在等情况返回明确错误。

### 10.5 敏感环境变量

- 普通环境变量可存入 SQLite。
- 敏感环境变量使用 macOS Keychain 保存。
- 前端只显示敏感变量名称和“已配置”状态，不回显值。
- 日志中必须过滤敏感变量。
- Keychain 不可用时，不允许静默降级为明文存储。

### 10.6 本地浏览器安全

- 不开放通用文件读取接口。
- 不开放任意 URL 代理接口。
- 打开 Web 地址时仅允许 `http` / `https`。
- 对配置修改和进程控制 API 做 Origin 校验。
- 不在前端持久化敏感环境变量值。

---

## 11. 异常处理与稳定性

| 场景 | 预期行为 |
|---|---|
| 端口扫描权限不足 | 展示可获取结果并提示部分信息不可见 |
| 进程已退出 | 更新状态，不重复发送信号 |
| PID 被复用 | 身份校验失败，拒绝终止 |
| 端口冲突 | 启动失败并指出占用端口和 PID（可见时） |
| 启动命令不存在 | 返回可读错误，不产生僵尸状态 |
| 工作目录不存在 | 启动前拦截 |
| 子进程提前退出 | 更新服务状态并记录事件 |
| 后端重启 | 根据 PID + create_time 恢复 Managed 服务状态 |
| WebSocket 断开 | 自动重连并重新获取快照 |
| Keychain 不可用 | 敏感变量无法保存或读取时明确报错 |
| 日志文件过大 | 轮转日志，不无限增长 |
| 删除运行中服务 | 阻止删除并提示先停止或解除登记 |

---

## 12. 项目目录建议

```text
devhub/
├── backend/
│   ├── app/
│   ├── tests/
│   ├── alembic/
│   ├── pyproject.toml
│   └── ...
├── frontend/
│   ├── src/
│   │   ├── api/
│   │   ├── components/
│   │   ├── features/
│   │   │   ├── dashboard/
│   │   │   ├── services/
│   │   │   ├── discovery/
│   │   │   └── settings/
│   │   ├── hooks/
│   │   ├── layouts/
│   │   ├── pages/
│   │   └── ...
│   ├── package.json
│   └── ...
├── scripts/
│   ├── setup.sh
│   └── dev.sh
├── docs/
│   ├── DevHub_V1.0_PRD_Technical_Design.md
│   └── Codex_Implementation_Prompt.md
├── data/                  # 仅开发测试使用；生产数据放用户目录
├── start.sh
├── .gitignore
└── README.md
```

允许根据实际工程需要微调目录，但必须保持前后端职责清晰，不要为了形式强行拆分大量小文件。

---

## 13. 分阶段实施计划

开发按可验证的纵向切片推进，每一阶段都应能运行和测试。

### Phase 0：工程初始化

- 初始化 React + TypeScript + Vite。
- 初始化 FastAPI。
- 建立前后端开发代理。
- 配置 SQLite 和应用数据目录。
- 配置日志。
- 建立 `setup.sh`、`start.sh`、开发启动脚本。
- 确保前端生产构建可由 FastAPI 提供。

**验收：** 本地执行启动脚本，能够打开 DevHub 页面并访问后端健康检查。

### Phase 1：端口扫描与进程识别

- 实现 TCP LISTEN 扫描。
- 获取 PID、进程名、命令行、工作目录和 create_time。
- 实现 macOS 权限异常处理。
- 过滤 DevHub 自身进程。
- 提供端口列表 API。

**验收：** 启动一个测试 HTTP 服务后，DevHub 能发现其端口和 PID；关闭测试服务后，列表能正确更新。

### Phase 2：服务注册与持久化

- 建立 Service 数据模型。
- 实现 SQLite CRUD。
- 实现服务列表和详情 API。
- 实现手动创建、编辑、删除。
- 实现服务配置校验。

**验收：** 新增服务后重启 DevHub，配置仍然存在。

### Phase 3：进程生命周期管理

- 实现 Managed Service 启动。
- 实现 stdout/stderr 日志采集。
- 实现 Managed 安全停止和重启。
- 实现 Adopted 服务认领和二次确认停止。
- 实现 PID 身份校验。
- 实现后端重启后的运行状态恢复。

**验收：** 能通过 DevHub 启动一个测试服务、查看日志、停止服务；不能误杀 PID 已变化的其他进程。

### Phase 4：Discovery 与资源监控

- 实现开发目录配置。
- 实现候选识别、认领和本次忽略。
- 实现进程树聚合。
- 实现 CPU、RSS、进程数量、连接数量采样。
- 实现整机网络吞吐。
- 实现 WebSocket 推送。

**验收：** 外部启动的测试服务能进入候选列表；认领后能展示运行信息；资源指标能持续更新。

### Phase 5：前端完整交付

- Dashboard。
- Services 列表和详情。
- Discovery。
- Settings。
- 配置编辑表单。
- 启停确认弹窗。
- 日志查看。
- 加载、空状态、错误状态。
- 深色未来科技风视觉统一。

**验收：** 用户不需要通过 API 或数据库手动操作，即可完成日常服务管理。

### Phase 6：稳定性与交付

- 完成后端单元测试和关键集成测试。
- 完成前端关键流程测试。
- 验证真实 macOS 环境。
- 验证服务异常退出、端口冲突、PID 复用等边界情况。
- 完善 README 和启动说明。
- 检查安全约束和日志敏感信息。

**验收：** DevHub 可重复启动、停止和使用，核心功能没有依赖假数据或手工修改数据库。

---

## 14. V1.0 验收标准（Definition of Done）

### 服务发现

- [ ] 能扫描本机可见的 TCP LISTEN 端口。
- [ ] 能获取端口对应的 PID 和进程基本信息。
- [ ] 能结合指定开发目录识别潜在开发服务。
- [ ] 候选可以认领或忽略。
- [ ] 不会把已登记服务重复生成候选。
- [ ] 权限不足时有明确提示。

### 服务管理

- [ ] 可以手动创建、编辑和删除 Service。
- [ ] 可以启动、停止和重启 Managed Service。
- [ ] 可以认领外部进程。
- [ ] Adopted 停止前必须二次确认。
- [ ] 无启动配置的 Adopted 服务不能重启。
- [ ] PID 身份校验失败时拒绝终止。
- [ ] 服务可以打开对应 Web 地址。

### 资源监控

- [ ] CPU 和 RSS 内存持续更新。
- [ ] 统计进程树数量。
- [ ] 统计可见网络连接数量。
- [ ] 展示整机网络上传和下载吞吐。
- [ ] 单个子进程读取失败不会导致整个服务监控崩溃。

### 配置与日志

- [ ] 服务配置重启后仍然存在。
- [ ] 普通环境变量可以保存和使用。
- [ ] 敏感环境变量不以明文写入 SQLite。
- [ ] Managed Service stdout/stderr 可以查看。
- [ ] 日志有大小限制和轮转。
- [ ] 关键生命周期事件有记录。

### 产品与安全

- [ ] 仅监听 `127.0.0.1`。
- [ ] 不需要 sudo/root。
- [ ] `./start.sh` 可以启动并打开浏览器。
- [ ] `Ctrl+C` 可以正常结束 DevHub 后端。
- [ ] 前端没有无效按钮和伪造运行数据。
- [ ] 空状态、异常状态和加载状态完整。
- [ ] README 能让用户从干净环境完成安装和启动。

---

## 15. 风险与实现注意事项

1. **macOS 进程可见性受权限影响。** 不要承诺无管理员权限时能够获取所有进程的完整信息。对不可见进程应展示部分信息或明确提示。
2. **外部进程不等于可完整接管。** 认领只代表建立管理记录，不代表能够恢复其原始终端、环境变量和启动方式。
3. **PID 不是稳定身份。** 所有进程控制操作必须额外校验 create_time。
4. **进程树边界并不总是完美。** 进程可能 daemonize、重新托管或由其他进程启动。V1.0 以可验证的进程关系为准，不做复杂追踪。
5. **网络吞吐口径必须明确。** 整机吞吐不能分摊成服务级流量。
6. **启动命令不使用 Shell 拼接。** 不支持复杂 Shell 表达式时，应通过脚本文件实现复杂启动逻辑。
7. **自动启动默认关闭。** 不要在用户首次运行 DevHub 时自动启动所有已登记服务。
8. **服务发现只提供候选。** 任何候选都必须由用户确认，不能自动执行扫描得到的命令。
9. **DevHub 自身端口需要排除。** 默认端口为 8765；如果端口被占用，应清晰提示，不要自动终止占用进程。
10. **避免过度工程化。** V1.0 不需要微服务、消息队列、复杂权限角色、插件系统或云端架构。

---

## 16. 最终交付物

V1.0 最终应包含：

1. 可运行的 React + FastAPI 本地 Web 应用。
2. SQLite 持久化和数据库迁移。
3. 端口扫描与服务发现。
4. 服务注册、启动、停止、重启。
5. CPU、内存、进程和网络连接监控。
6. 服务配置与日志管理。
7. 安全控制与异常处理。
8. `scripts/setup.sh`、`start.sh` 和开发启动脚本。
9. 完整 README。
10. 自动化测试及实际运行验证记录。

**最终判断标准：** 用户可以在日常开发中只打开 DevHub，就能知道个人开发服务运行情况，并完成常见的发现、登记、启动、停止和资源查看操作，不再需要频繁通过多个终端窗口管理这些服务。
