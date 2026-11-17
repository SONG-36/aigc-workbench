# TikTok 视频素材模块 V0.1 实施计划

状态为 **PROPOSED / REVIEW PENDING**。M0 已完成定向代码审查与现有离线回归，M1～M4 尚未开始。计划日期为 2026-11-17，代码基线为 `feat/listing-v1` 的 `4591ece713bf4e5085c98b7108dc740f47d03a92`。

## 1. 计划来源与当前能力

用户已确认没有单独的视频模块 V0.1 开发计划。本稿以本次六项功能要求、现有 `I03_DELIVERY_PLAN.md` V0.1 的纵向切片交付原则，以及 [M0 工程审查](VIDEO_DISCOVERY_INTEGRATION_AUDIT.md) 为依据。工程总计划仍保留早期未实施状态，当前本地已具备三种图片业务、FastAPI、SQLite V14 和 Pilot/Ubuntu 部署准备文件。

P01 已证明一次固定参数关键词请求能返回 19 条可解析视频元数据。P02 已证明 5 条详情抽样能与搜索结果对照。原链接播放和运营内容审核仍为 0/19 完成。产品页面、收藏持久化和 Ubuntu 服务运行尚待实现或验证。

## 2. V0.1 业务范围

独立的“视频素材”顶层入口，建议路径 `/video-discovery`。页面包含搜索与收藏库两个视图，首版按以下行为验收。

| 功能 | V0.1 行为与完成条件 |
|---|---|
| 搜索 | 用户输入非空关键词并提交，后端执行一次 TT-17 搜索，返回归一化结果。空关键词在本地和后端均拒绝 |
| 展示 | 显示实际 TikTok 原链接、作者、发布时间、播放/点赞/评论数、采集时间。缺失字段明确显示，0 值可见 |
| 收藏 | 对已获得的有效视频执行收藏，服务端持久保存，以字符串 video_id 去重。重复收藏产生一条记录 |
| 取消收藏 | 在结果或收藏视图取消，服务端成功后两个视图同步。重复取消保持未收藏状态 |
| 已收藏标记 | 搜索结果按服务端当前收藏集合标记，同视频再次搜索、刷新或重新打开后标记一致 |
| 隐藏已收藏 | 在当前搜索结果上切换过滤。收藏成功后即时隐藏，取消收藏后恢复可见，关闭过滤展示全部已有结果 |

首版范围集中在这些操作及其必要的错误、空结果、加载和持久恢复反馈。视频下载、内嵌播放器、转录、TT-06 自动补详情、AI 脚本分析、任务/图位绑定、推荐评分、批量操作和账号系统留在后续产品讨论中。

### 2.1 待确认的产品选择

以下为本稿的实施建议，尚无业务确认。

- 使用公司内网共享收藏库，收藏与取消对该共享集合生效。
- 关键词可由用户输入。请求先采用 PoC 已使用的 `region=US`、`date_posted=this-week`，先展示单次返回页。界面准确标示代理地区和供应商时间筛选值，保留缺失/未知字段。
- 搜索结果首版可采用信息卡片。封面作为可选显示字段，加载失败使用占位。其有效期和客户端访问条件需验证。时长展示待单位核实后接入。
- 收藏列表按收藏时间倒序。搜索结果保持供应商顺序，同一返回页按 video_id 合并，保留首条有效记录并报告跳过/重复数量。
- 隐藏已收藏开关默认关闭，仅作用于当前搜索结果。刷新后恢复收藏数据。搜索输入和筛选状态是否跨刷新保留待确认。
- 收藏界面展示最近一次成功搜索观测的元数据，采集时间可见。再次搜索同视频时可更新其元数据，收藏时间独立保留。

这些待确认项不妨碍准备离线凭证、协议解析、持久化和回归测试。涉及共享取消权限、筛选语义和实际付费验证的步骤依赖相应确认。

## 3. 最小工程方案

### 3.1 正常调用路径

```text
App 顶层导航 /video-discovery
  → VideoDiscovery 页面
  → api/videoDiscovery.ts
  → /api/video-discovery/*
  → 独立 VideoDiscovery 服务
      → 固定 TT-17 provider（仅搜索动作）
      → 独立 video store → 现有 SQLite connection / 增量迁移
```

生产模式由 `pilot_http.attach_frontend()` 显式返回新页面。新 router 在 `create_app()` 注册，沿用现有网络、Origin 和错误 envelope。新增视频 API 的类型与查询状态由独立文件维护。

### 3.2 建议接口契约

接口名称与状态码在 M1/M2 实施时通过测试固定，下表为提案。

| 接口 | 输入与结果 | 外部调用 |
|---|---|---|
| `POST /api/video-discovery/search` | query。返回 items、采集时间、实际筛选参数、跳过/重复计数和每条 is_favorited | 每次显式提交至多一次 TT-17 |
| `GET /api/video-discovery/favorites` | 返回收藏条目和收藏时间 | 0 |
| `PUT /api/video-discovery/favorites/{video_id}` | 从服务器已归一化保存的视频元数据建立收藏，返回当前收藏状态 | 0 |
| `DELETE /api/video-discovery/favorites/{video_id}` | 移除收藏关系，成功可返回 204 | 0 |

采用 PUT/DELETE 的幂等语义。未知 video_id 收藏返回明确拒绝，服务器以自己保存的元数据为来源。客户端只提交身份，减少第三方 URL 和统计字段被改写的入口。

供应商响应必须经过 HTTP 状态、JSON envelope、success 和结构校验。合法空列表展示空结果。错误结构返回可识别失败。单条缺失可选字段允许展示未知，缺少有效身份或原链接的记录跳过并计数，整个请求解析失败时保留原有页面内容与错误反馈。长 ID 保持字符串，计数 0 与 null 分开处理。

### 3.3 持久化提案

在现有 `workbench.sqlite3` 增加两个独立表，预计为下一增量 schema V15。

| 表 | 最小职责与字段 |
|---|---|
| `video_discovery_items` | video_id 主键、video_url、作者身份、发布时间、互动计数、可选标题/封面、observed_at、来源 query 与实际筛选参数。存服务器归一化的最近一次成功观测 |
| `video_discovery_favorites` | video_id 唯一且外键指向 items、saved_at。当前共享收藏集合 |

一次成功搜索先完成归一化，再用短事务保存有效 items 并读取当前收藏状态。收藏使用唯一约束和原子写入，重复收藏保留原收藏时间。取消只删除收藏关系，搜索元数据可继续供当前结果展示。供应商请求位于数据库事务之外。

迁移复用现有初始化流程和事务，覆盖空库、当前 V14 及实际需支持的历史库。代码实现时重新核对 schema 版本，遇到较新未知版本要明确报错。搜索元数据缓存的保留数量/清理周期在 M1 记录具体选择，优先保证被收藏条目可持续读取。

现有全 runtime 备份和通用表 inventory 可覆盖新表，M4 通过带视频数据的备份恢复测试验证。是否需要额外的视频语义 inventory，由实际测试暴露的缺口决定。

### 3.4 配置、请求与错误恢复

- 新增独立视频启用开关，默认关闭，和视频凭证私有路径。现有图片 AI 开关按当前调用者契约运行。
- 在现有凭证读取器中兼容支持 `SCRAPECREATORS_API_KEY`，建议通过可选私有路径参数保持既有调用行为。独立文件沿用当前 UID、0600、常规小文件和禁止符号链接校验。
- Pilot JSON 白名单、Settings 映射和 Ubuntu 只读挂载同步接入。凭证读取在明确需要供应商搜索时进行，列表、收藏、取消和健康检查可离线运行。
- 首版可沿用 Python 标准库 HTTP transport，固定 endpoint，限制请求参数、超时和响应体大小，覆盖 401/403、429、5xx、非 JSON、截断响应与 provider success=false。
- 搜索由表单提交触发，提交期间阻止同一页面重复发送。前端页面挂载、StrictMode、隐藏切换、收藏列表刷新均使用本地/数据库操作。
- 供应商请求采用零自动重试、零自动换区和零自动分页，超时或连接中断显示结果与消耗未确认。用户发起的新搜索是新的显式动作。
- 处理迟到响应和页面卸载，防止旧查询覆盖新查询。收藏写入返回结果未知时，先读取数据库当前集合并同步 UI。
- 收藏关系以服务器为权威，搜索响应附带当前标记。切换视图时重新读取，单页面操作成功后同步该页面的两个视图。跨浏览器实时推送不在首版实施清单中。

## 4. M1～M4 开发顺序与验收

### M1 配置、供应商解析与收藏存储基础

**交付目标**为独立服务、可注入 transport、凭证接入和增量 SQLite 表。

1. 固定最小字段、共享收藏语义、首屏参数和数据保留选择。
2. 编写 provider 解析与错误归一化，参考 P01 字段逻辑和真实脱敏样本。
3. 增量建表、独立 store 与服务方法，接入 composition root。
4. 通过离线测试验证凭证缺失/无效时零外部调用、启用组合、长 ID、0/null、错误 envelope、重复与缺失字段。
5. 验证空库、V14 和受支持旧库升级、重复初始化、事务失败回滚、并发重复收藏及旧图片数据保留。

验收时新服务可以通过离线 transport 完成搜索解析和持久查询，凭证内容不进入日志/响应，现有图片凭证与执行开关测试通过。此阶段使用现有测试入口与隔离临时库。

### M2 搜索 API 与独立页面展示

**交付目标**为从顶层导航到搜索结果的一条可运行路径。

1. 新 router、搜索 API、独立页面与 API 文件接通。
2. Pilot 注册显式页面路径，验证生产直接访问与刷新。
3. 用真实历史样本的白名单字段或明确标注的离线 fixture 驱动页面，验证输入、加载、空结果、错误、缺字段、外链和可选封面。
4. 验证一次显式提交对应一次 transport 调用，StrictMode/导航/刷新不会自动搜索，旧查询响应无法覆盖当前结果。
5. 在开发环境完成真实浏览器端到端离线交互，并检查桌面和窄屏导航。

验收时 UI → API → provider mock → SQLite → UI 路径有证据，原有任务入口和未知页均正常。真实供应商认证验证在明确次数与预算后单独执行，最多只执行该次授权范围。

### M3 收藏闭环、标记与隐藏

**交付目标**为六项首版功能闭环。

1. 实现收藏列表、PUT 收藏和 DELETE 取消 API。
2. 结果卡片和收藏列表共用服务端收藏身份，显示当前状态与操作反馈。
3. 隐藏已收藏仅过滤当前已获得结果，取消后即时恢复相应结果。
4. 验证重复点击、重试同一 PUT/DELETE、并发写入和网络响应丢失后的重读恢复。
5. 刷新、关闭页面、重新打开应用和服务重启后恢复收藏。同视频跨关键词命中仍按同一 ID 标记。

验收时收藏和取消均有真实 SQLite 持久记录，唯一性有效，零 provider 补请求。浏览器逐项完成搜索、展示、收藏、取消、标记与隐藏操作，失败操作有可理解反馈。

### M4 回归、恢复验证与 Ubuntu 交付准备

**交付目标**为可核验的版本、回归结果和服务器接入说明。

1. 运行全部后端、前端、类型检查和生产构建，记录相对 M0 的变化以及已有 strict xfail。
2. 在隔离临时目录建立含图片任务、版本/审核和视频收藏的数据，执行完整备份、verify、restore，对照表 inventory、收藏状态和图片文件身份。
3. 用生产入口验证新页面刷新、Host/Origin/网段、转发头、未知路径和敏感路径。
4. 在正式发布准备中解决 Ubuntu 文件未跟踪与源提交身份问题，确认新包包含新增源码、配置模板和构建产物。
5. 补齐 Compose 下新库初始化、私有文件挂载、停本应用备份、隔离恢复、代码更新和 schema 配套回滚说明。

本轮授权范围止于 M0 文档。M4 将现场部署作为后续独立执行事项，届时按实际部署授权执行镜像构建、初始化、启动及重启恢复验证。真实搜索/API 业务验收与离线工程结果分别记录。

## 5. 预计最小实施文件清单

下列路径为未来改动建议，新文件尚未创建。相同新文件会随阶段逐步补齐功能。

### 5.1 新增文件

| 路径 | 阶段 | 必要职责 |
|---|---|---|
| `backend/src/aigc_workbench/video_discovery.py` | M1～M3 | 视频字段与输入校验、搜索及收藏应用协调 |
| `backend/src/aigc_workbench/video_discovery_provider.py` | M1～M2 | 固定 TT-17 transport、响应解析和供应商错误 |
| `backend/src/aigc_workbench/video_discovery_store.py` | M1～M3 | 使用现有连接边界的独立视频/收藏查询与写入 |
| `backend/src/aigc_workbench/video_discovery_api.py` | M2～M3 | 请求响应校验与四个接口 |
| `backend/tests/test_video_discovery.py` | M1～M4 | provider、store、API、幂等/并发、迁移和收藏恢复回归 |
| `frontend/src/pages/VideoDiscovery.tsx` | M2～M3 | 搜索与收藏视图、卡片、过滤和状态同步 |
| `frontend/src/api/videoDiscovery.ts` | M2～M3 | 视频响应类型/解码、复用 request helper、四个 API 调用 |
| `frontend/src/styles/video-discovery.css` | M2～M3 | 复用 tokens 的模块页面布局与断点 |
| `frontend/src/test/videoDiscovery.test.tsx` | M2～M4 | 六项功能、错误/未知状态、并发响应和导航回归 |

### 5.2 现有文件的定点修改

| 路径 | 阶段 | 最小改动 |
|---|---|---|
| `backend/src/aigc_workbench/config.py` | M1 | 视频设置和兼容凭证读取 |
| `backend/src/aigc_workbench/persistence.py` | M1 | 下一版本的增量建表，复用现有事务 |
| `backend/src/aigc_workbench/app.py` | M1～M2 | 服务组合与 router 注册，必要的视频错误映射 |
| `backend/src/aigc_workbench/pilot_server.py` | M1～M2 | 新 JSON 字段白名单与 Settings 映射 |
| `backend/src/aigc_workbench/pilot_http.py` | M2 | 新页面显式生产路由 |
| `frontend/src/App.tsx` | M2 | 顶层导航与 Route |
| `backend/tests/test_credentials.py` | M1 | 第三供应商凭证扩展及旧调用兼容回归 |
| `backend/tests/test_deployment.py` | M1/M4 | 新配置解析、AI/搜索启用组合和 release 契约 |
| `backend/tests/test_pilot.py` | M2/M4 | 页面/网络边界回归，沿用隔离恢复 fixture |
| `deploy/ubuntu/compose.yaml` | M4 | 独立视频凭证的只读挂载 |
| `deploy/ubuntu/pilot.example.json` | M4 | 默认关闭的视频配置与容器私有文件路径 |
| `deploy/ubuntu/README.md` | M4 | Ubuntu 初始化、配置、备份恢复与验证步骤 |
| `.env.example` | M1 | 新的无值环境配置示例 |
| `README.md` | M4 | 视频模块开发/测试入口与 Ubuntu 说明链接 |

`frontend/src/styles/shell.css` 仅在新增导航的窄屏实测有溢出时定点修改。`pilot_backup.py`、`deploy/build_release.py`、`deploy/ubuntu/Dockerfile`、前后端依赖文件根据实际测试/构建缺口决定是否修改。现有递归源码打包、SQLite 全库备份和标准库 transport 已覆盖基本需要。

本方案可通过这些接入文件独立完成。Quick-A、Quick-B、Listing 的页面、Domain、上下文、生成、审核及现有 Task/Asset/Slot 表继续使用各自当前职责。

## 6. Ubuntu 接入与验收条件

M0 现场已确认目标为 `xliadmin@192.168.112.161`，Ubuntu 26.04.1 LTS、UID/GID 1000、Docker/Compose 可用，安装根为 `/home/xliadmin/apps/aigc-workbench`。8030 当前无监听，Nginx 8080 已有服务。安装目录中只有旧 release，当前缺少 Workbench 镜像和业务数据库。

部署准备依照以下顺序收束。

1. 选择包含视频改动和 Ubuntu 文件的可追溯提交，核对源包、manifest 和镜像身份。现存 `bfc47b51...` release 的 66 个文件哈希已核验。新版本需独立打包验证。
2. 核对配置中的 LAN bind、Host、网段、客户端来源和 8030 端口占用，沿用应用同源访问方案。
3. 以 UID/GID 1000 挂载完整 `shared/runtime`，私有配置/凭证为 0600，独立视频 Key 文件只读挂载。
4. 首次运行需要显式初始化全新空库和所需目录。已有安装先确认数据与版本身份，更新前完成可恢复备份。
5. 验证新容器内供应商 DNS/TLS/HTTP 条件以及浏览器对 TikTok/封面的访问。M0 只验证了宿主机 DNS/TCP/TLS，供应商认证和应用搜索仍待后续有预算的验证。
6. 使用 Compose 控制本应用，验证健康检查、正常关闭、重启后的数据恢复和 Docker 开机配置。涉及现场动作按后续部署授权执行。
7. 通过 `pilot_backup` 模块和新隔离目录验证恢复。回滚前核对新 schema 和目标旧代码的兼容性，并核对新版本运行期间产生的数据。

## 7. 验收矩阵与未决事项

| 层次 | 最少证据 | 当前状态 |
|---|---|---|
| 现有离线工程 | pytest、Vitest、tsc、PoC unittest | M0 已取得 470 passed / 1 xfailed、105 passed、typecheck 通过、18 tests OK |
| 视频模块离线工程 | provider/store/API/UI、迁移、并发、结果未知恢复 | M1～M3 待实施 |
| 实际产品路径 | 浏览器六项功能、刷新与服务重启、窄屏 | M2～M4 待验证 |
| 数据恢复 | 含新收藏的完整备份与隔离恢复 | M4 待验证 |
| Ubuntu 运行 | 新 release/镜像/初始化/启动/容器内连通性 | 现场基础条件已核查，应用运行待验证 |
| 真实数据与业务 | 明确预算下的搜索、人工观看和素材价值判断 | P01/P02 有历史接口证据，人工内容审核待完成 |

需要业务负责人确认共享收藏归属与取消权限、单页与固定筛选的首版选择、默认隐藏状态和元数据更新语义。封面/时长与原链接的用户端显示效果需实际验证。真实 API 验证的调用次数、费用预算和异常停止条件应在执行前明确，历史 credits 不作为当前价格承诺。

每个阶段交付记录实际修改文件、完整调用路径、测试命令及真实结果、浏览器/运行证据、失败与未验证部分、Git 分支和 HEAD。工程实现、测试通过、供应商数据验证和运营接受各自记录。

## 8. M0 本轮交付状态

只新增本计划和 `VIDEO_DISCOVERY_INTEGRATION_AUDIT.md`。两份文档均未暂存、未提交。现有分支 `feat/listing-v1`、HEAD `4591ece...` 与 origin 同名分支一致，原有未跟踪内容保留。下一步建议按 M1 → M2 → M3 → M4 纵向实施。
