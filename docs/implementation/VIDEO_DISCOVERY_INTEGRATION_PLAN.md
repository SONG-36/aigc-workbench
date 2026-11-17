# TikTok 视频素材模块 V0.1 实施计划

**M6 当前部署状态：PASS — MacBook 已通过局域网直接访问并完成应用重启验收。** 当前仍运行 Release `cb699741d5f66ad8077f8ec2d65437e7c158c0d2`，首选入口为 `http://192.168.112.37:8031/`，视频入口为 `/video-discovery`，无需 SSH 隧道。本轮只调整服务端私有运行配置；M5 的真实 MP4 下载验收仍为 PARTIAL。下面 M5/M4 状态段落保留交付时的历史快照，当前访问和恢复步骤见末尾 M6。

当前最新阶段为 **M5：已部署 / REAL DOWNLOAD PARTIAL**。地区选择已通过真实 JP/MY 搜索验收；下载链路已实现且离线文件保存验证通过，但本次真实来源均返回不允许下载，尚未取得真实 TikTok MP4 下载成功证据。当前运行 Release 为 `cb699741d5f66ad8077f8ec2d65437e7c158c0d2`。下段及 M0～M4 节保留历史交付时的结论，当前进展以末尾 M5 记录为准。

状态为 **M4 PASS / MAC MINI DEPLOYED / REAL BUSINESS LOOP VERIFIED**。M0～M3 已完成，M4 已于 2026-11-17 在 Mac mini 实际部署并完成一次真实搜索与收藏闭环。Ubuntu 保留为后续事项，本轮未连接或修改。M0 基线为 `4591ece713bf4e5085c98b7108dc740f47d03a92`；M0 文档提交 `4b6932d7cc5494f5feb6b0c36569e91efc0a3d23`；M1/M2 合并提交 `cab9b348f91d3b562a9d5cc2aabe13b278be60ac`；M3 提交 `7d8f25ae4019a49de95961b7ba62d0d3790e86f6`。实际运行 Release 为 `930e17acddea187a1eb26d3c0ba46e6fe63dd23e`。后续验收文档更新不改变该 Release 的源身份。

## 1. 计划来源与当前能力

用户已确认没有单独的视频模块 V0.1 开发计划。本稿以本次六项功能要求、现有 `I03_DELIVERY_PLAN.md` V0.1 的纵向切片交付原则，以及 [M0 工程审查](VIDEO_DISCOVERY_INTEGRATION_AUDIT.md) 为依据。工程总计划仍保留早期未实施状态，M0 基线已具备三种图片业务、FastAPI、SQLite V14 和 Pilot/Ubuntu 部署准备文件，M1 已将源码迁移上限升级至 V15。

P01 已证明一次固定参数关键词请求能返回 19 条可解析视频元数据。P02 已证明 5 条详情抽样能与搜索结果对照。P01/P02 当时的原链接播放和运营内容审核为 0/19；本轮 M4 已打开并播放其中同一 video_id 的真实原视频，仍不代表其余视频已经内容审核。M1 已实现视频 Provider、Service、Store、V15 迁移和独立凭证配置。M2 已接通搜索 HTTP API、独立页面和生产页面路由，M3 已完成共享收藏 HTTP/UI、取消、隐藏与状态重读恢复。本轮 M4 在 Mac mini 实际部署；Ubuntu 新版本运行保留为后续事项。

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

### 2.1 已确认的 V0.1 产品决策

2026-11-17 由业务负责人确认以下规则，本轮按这些规则实现服务层。

- 公司内部共享收藏库，收藏和取消作用于团队共享集合。
- 收藏代表视频已进入团队参考库，不代表实际已经拍摄。
- 使用 TikTok video_id 精确去重，ID 按字符串保存。首版不进行 AI 脚本相似性判断。
- 搜索默认使用 US 代理、`this-week`、单页返回。
- 视频元数据按最近一次成功搜索更新，已收藏时间保持不变。
- 首版保存视频链接和元数据，不下载 MP4。

### 2.2 后续页面选择与验证事项

- M2 已接入结果卡片、原视频外链与封面占位。封面从 TT-17 的 video.cover.url_list / origin_cover.url_list 选择 HTTPS 地址，仅随当次搜索响应返回。SQLite 继续保持 V15，收藏查询的 cover_url 为 null，封面有效期及真实 CDN 加载效果待后续验证。时长尚未接入。
- M1 收藏列表按收藏时间倒序，同时间按 video_id 排序。搜索结果保持供应商顺序，重复 ID 保留首条有效记录，并返回跳过/重复计数。
- M3 已按确认规则将隐藏已收藏默认设为关闭，开关仅过滤当前结果。收藏库视图使用 `?view=favorites`，刷新后恢复该视图及服务端收藏数据。搜索输入、结果与隐藏开关保留在当前页面内，刷新后回到初始值，搜索仍需显式提交。
- 代理地区、供应商时间筛选语义及真实数据质量沿用 M0 的证据边界。真实付费验证的调用预算在对应任务中明确。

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

M2 已实现上述搜索调用路径。`create_app(..., video_discovery_transport=...)` 在 lifespan 中组合 `app.state.video_discovery_service`，独立 router 通过线程池调用 search()。生产入口显式返回 `/video-discovery`。M3 已接入收藏 HTTP 操作，三个收藏接口调用既有 Service/Store，前端以 GET 收藏集合统一两个视图。

### 3.2 建议接口契约

POST 搜索接口已在 M2 实现，三个收藏接口已在 M3 实现。

| 接口 | 输入与结果 | 外部调用 |
|---|---|---|
| `POST /api/video-discovery/search`（M2 已实现） | query。返回 items、采集时间、实际筛选参数、跳过/重复计数和每条 is_favorited | 每次显式提交至多一次 TT-17 |
| `GET /api/video-discovery/favorites` | 返回收藏条目和收藏时间 | 0 |
| `PUT /api/video-discovery/favorites/{video_id}` | 从服务器已归一化保存的视频元数据建立收藏，返回当前收藏状态 | 0 |
| `DELETE /api/video-discovery/favorites/{video_id}` | 移除收藏关系，成功可返回 204 | 0 |

M3 采用 PUT/DELETE 的幂等语义。未知 video_id 收藏返回明确拒绝，服务器以自己保存的元数据为来源。客户端只提交身份，减少第三方 URL 和统计字段被改写的入口。

供应商响应必须经过 HTTP 状态、JSON envelope、success 和结构校验。合法空列表展示空结果。错误结构返回可识别失败。单条缺失可选字段允许展示未知，缺少有效身份或原链接的记录跳过并计数，整个请求解析失败时保留原有页面内容与错误反馈。长 ID 保持字符串，计数 0 与 null 分开处理。

### 3.3 M1/M2 持久化实现

源码基线支持 V14，本轮增量迁移至 V15，仅增加以下两个表。初始本地开发库实际为 V10，本轮没有对该库执行迁移，验证使用隔离临时库。

| 表 | 最小职责与字段 |
|---|---|
| `video_discovery_items` | video_id 主键、video_url、作者身份、发布时间、互动计数、可选标题、observed_at、来源 query 与实际筛选参数。存服务器归一化的最近一次成功观测 |
| `video_discovery_favorites` | video_id 唯一且外键指向 items、saved_at。当前共享收藏集合 |

一次成功搜索先完成归一化，再用短事务保存有效 items 并读取当前收藏状态。收藏使用唯一约束和原子写入，重复收藏保留原收藏时间。取消只删除收藏关系，搜索元数据可继续供当前结果展示。供应商请求位于数据库事务之外。

迁移复用现有初始化事务，当前版本上限为 V15。M1 增加 V14 升级与失败回滚测试，既有历史版本升级回归继续执行。写入按 UTC observed_at 比较，较早观测的迟到写入不会覆盖较新元数据。M1 保留全部归一化条目和收藏元数据，采用显式取消收藏，尚无自动缓存清理任务。

现有全 runtime 备份和通用表 inventory 可覆盖新表，M4 已通过带图片与视频数据的隔离备份恢复测试，并完成服务器真实收藏备份恢复。是否需要额外的视频语义 inventory，由实际测试暴露的缺口决定。

### 3.4 配置、请求与错误恢复

- 新增独立视频启用开关，默认关闭，和视频凭证私有路径。现有图片 AI 开关按当前调用者契约运行。
- 新增 `load_video_discovery_credentials()` 读取 `SCRAPECREATORS_API_KEY`，与图片入口共用私有文件安全读取逻辑。视频文件只允许该供应商 Key 和注释，沿用 UID、0600、常规小文件、禁止符号链接校验。文件读取结果不写回进程环境。
- M1 已接入 Settings 的 `enable_video_search` / `video_discovery_key_file` 和同名 Pilot JSON 字段。环境变量为 `AIGC_ENABLE_VIDEO_SEARCH` / `AIGC_VIDEO_DISCOVERY_KEY_FILE`，默认关闭搜索。视频进程 Key 优先，否则读取独立文件，缺省路径为 `backend/.env.video-discovery.local`。Mac mini 已使用独立私有文件；Ubuntu 挂载留待后续。仅搜索读取 Key，收藏方法可在关闭搜索或缺少 Key 时运行。
- M1 使用 Python 标准库 HTTP transport，固定 TT-17 endpoint、90 秒 socket 超时和 8 MiB 响应体上限。只请求一页，拒绝重定向，处理 HTTP 错误、非 JSON、截断响应和 provider success=false，异常正文与凭证不进入服务错误。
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

本轮 M1 已实现上述基础，通过可注入 Transport 在服务层完成搜索解析、元数据更新和收藏操作。代码与测试证据见第 8 节。API、前端和运行实例接入属于后续阶段。

### M2 搜索 API 与独立页面展示

**交付目标**为从顶层导航到搜索结果的一条可运行路径。

1. 新 router、搜索 API、独立页面与 API 文件接通。
2. Pilot 注册显式页面路径，验证生产直接访问与刷新。
3. 用真实历史样本的白名单字段或明确标注的离线 fixture 驱动页面，验证输入、加载、空结果、错误、缺字段、外链和可选封面。
4. 验证一次显式提交对应一次 transport 调用，StrictMode/导航/刷新不会自动搜索，旧查询响应无法覆盖当前结果。
5. 在开发环境完成真实浏览器端到端离线交互，并检查桌面和窄屏导航。

M2 已通过生产构建页面在 Edge 实际运行 UI → HTTP API → Service → Provider 历史 Transport → Store/SQLite → API → UI 路径。桌面与 390px 页面、原视频跳转、空/错/缺失/0 值、封面失败、刷新与未知路径均有检查记录。真实供应商认证验证仍待后续明确预算的任务。

### M3 收藏闭环、标记与隐藏

**当前状态为已实现并完成离线工程与真实浏览器验证。** 具体证据见第 8 节 M3 记录。交付目标为六项首版功能闭环。

1. 实现收藏列表、PUT 收藏和 DELETE 取消 API。
2. 结果卡片和收藏列表共用服务端收藏身份，显示当前状态与操作反馈。
3. 隐藏已收藏仅过滤当前已获得结果，取消后即时恢复相应结果。
4. 验证重复点击、重试同一 PUT/DELETE、并发写入和网络响应丢失后的重读恢复。
5. 刷新、关闭页面、重新打开应用和服务重启后恢复收藏。同视频跨关键词命中仍按同一 ID 标记。

验收时收藏和取消均有真实 SQLite 持久记录，唯一性有效，零 provider 补请求。浏览器逐项完成搜索、展示、收藏、取消、标记与隐藏操作，失败操作有可理解反馈。

### M4 完整工程验收与 Mac mini 实际部署

**当前状态为已完成，详细证据见第 8 节 M4 记录。** 本轮已获授权范围包括完整回归、V15 混合数据备份恢复、构建已提交 HEAD 的 release，
通过 `andy_server@192.168.112.37` 实际安装/启动/必要重启；不 Push，不操作 Ubuntu。

1. 归档 M3，仅暂存已验收相关文件，保留无关未跟踪内容。
2. 全量 pytest、Vitest、TypeScript、生产构建及视频核心测试，单列已有 strict xfail。
3. 隔离 V15 库含图片任务、素材、版本/审核及收藏，完整 backup/verify/restore，比较所有表和文件。
4. SSH 核实 Mac mini 当前 release、实际 runtime、服务/端口、依赖、LaunchAgent、代理和 TLS。
5. 旧 8030 正承载图片业务，使用自定义 V14 runtime 且有历史结果未知执行，本轮建立
   `~/apps/aigc-workbench-video-pilot` 独立实例，loopback 8031，独立 Label 和空 V15 库。
   旧实例、8444、系统代理、网络和防火墙不变，不复制开发库。
6. 私有视频 Key 独立配置；先验证未加载 Key 的离线收藏查询和明确搜索失败，再启用视频搜索。
   图片真实 AI 保持关闭。用户本轮授权从本地私有 `.env.local` 安全传输视频 Key。
7. 成功部署与有效 Key 配置后，仅执行一次 `foam cannon` / US / this-week 真实 TT-17 请求，
   无重试/翻页。记录 HTTP、条数、供应商本次 credits，真实浏览器收藏/取消/隐藏/刷新/重启证据。
   原链接访问受限、网络或凭证失败按实际记 PARTIAL，不用 Mock 代替。
8. 启停本实例验证持久化，校验服务器备份和隔离恢复；保留可操作恢复路径。

M4 只定点扩展 `pilotctl --label` 以隔离服务，增加混合恢复测试和部署控制测试。
为记录单次真实调用消耗，HTTP 搜索响应增加可空 `provider_usage` 数值白名单
（`credits_charged` / `credits_remaining`，来源是已观察 P01 字段）；不透传原始响应或 Key，
不增加付费请求、不改变前端搜索触发规则。实际 release 和 PASS 验收终态见 M4 进展记录。

## 5. 预计最小实施文件清单

下表列出当前文件与后续接入文件。M1/M2 已新增 Provider、Service、Store、搜索 API、页面、API 客户端、样式及专项测试，M3 已增加收藏接口、页面交互、服务端状态恢复与专项验证。

### 5.1 新增文件

| 路径 | 阶段 | 必要职责 |
|---|---|---|
| `backend/src/aigc_workbench/video_discovery.py` | M1～M3 | 视频字段与输入校验、搜索及收藏应用协调 |
| `backend/src/aigc_workbench/video_discovery_provider.py` | M1～M2 | 固定 TT-17 transport、响应解析和供应商错误 |
| `backend/src/aigc_workbench/video_discovery_store.py` | M1～M3 | 使用现有连接边界的独立视频/收藏查询与写入 |
| `backend/src/aigc_workbench/video_discovery_api.py` | M2～M3 | 请求响应校验与四个接口 |
| `backend/tests/test_video_discovery.py` | M1～M4 | Provider、Store、组合配置、幂等/并发和迁移；API 与恢复分别由以下专项文件验证 |
| `backend/tests/fixtures/tt17_p01.sanitized.json` | M1 | P01 真实响应的字段白名单投影，供离线测试使用 |
| `backend/tests/test_video_discovery_api.py` | M2～M4 | 搜索/收藏 API、字段对照、错误映射、生产路由、V10→V15 升级/回滚及数值 credits 白名单 |
| `backend/tests/test_video_discovery_backup.py` | M4 | V15 图片任务、素材、版本/审核/交付与视频收藏的完整备份恢复 |
| `backend/tests/run_video_discovery_test_server.py` | M2 | 仓库外 TEST_ONLY runtime 的历史数据浏览器验收服务，固定注入 Transport |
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
| `backend/tests/test_credentials.py` | M1 | 既有测试原样执行，视频专项凭证验证集中于 test_video_discovery.py |
| `backend/tests/test_deployment.py` | M1/M4 | 既有部署回归，新增独立 Label、默认 Label 兼容与只控制选定实例的验证 |
| `deploy/pilotctl.py`、`deploy/README.md` | M4 | 可选独立 Label、Mac mini 实例边界、私有配置和操作命令 |
| `backend/tests/test_pilot.py` | M2/M4 | 页面/网络边界回归，沿用隔离恢复 fixture |
| `deploy/ubuntu/compose.yaml` | 后续 Ubuntu | 独立视频凭证的只读挂载 |
| `deploy/ubuntu/pilot.example.json` | 后续 Ubuntu | 默认关闭的视频配置与容器私有文件路径 |
| `deploy/ubuntu/README.md` | 后续 Ubuntu | Ubuntu 初始化、配置、备份恢复与验证步骤 |
| `.env.example` | M1 | 新的无值环境配置示例 |
| `README.md` | 后续文档整理 | 入口说明可后续补充；本轮实际部署与访问步骤集中在 deploy/README.md 和本计划 |

M2 已定点调整 `frontend/src/styles/shell.css` 的 600px 断点，使顶栏导航换行。`pilot_backup.py`、`deploy/build_release.py`、`deploy/ubuntu/Dockerfile`、前后端依赖文件根据实际测试/构建缺口决定是否修改。现有递归源码打包、SQLite 全库备份和标准库 transport 已覆盖基本需要。

本方案可通过这些接入文件独立完成。Quick-A、Quick-B、Listing 的页面、Domain、上下文、生成、审核及现有 Task/Asset/Slot 表继续使用各自当前职责。

## 6. Ubuntu 接入与验收条件（后续事项，本轮不操作）

M0 的 2026-11-17 现场快照确认目标为 `xliadmin@192.168.112.161`，Ubuntu 26.04.1 LTS、UID/GID 1000、Docker/Compose 可用，安装根为 `/home/xliadmin/apps/aigc-workbench`。当时 8030 无监听，Nginx 8080 已有服务，安装目录只有旧 release，尚缺 Workbench 镜像和业务数据库。M1 未连接或更改服务器，该快照仍标记为 M0 证据。

以下保留原 Ubuntu 研究与准备顺序，不作为本轮 Mac mini 操作方案。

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
| 视频模块后端基础 | Provider/Store/Service、迁移、并发、凭证组合 | M1 已实现并完成离线验证 |
| 视频搜索 API/UI | 页面调用、HTTP 错误映射、迟到响应和生产路由 | M2 已验证 |
| 收藏 API/UI | 收藏、取消、隐藏、跨视图同步及结果未知恢复 | M3 已验证 |
| 实际产品路径 | 浏览器六项功能、刷新与服务重启、窄屏 | M3 离线/窄屏已验证；M4 MacBook→Mac mini 真实闭环通过 |
| 数据恢复 | 图片与收藏混合数据、服务器真实收藏的备份与隔离恢复 | M4 通过；逐表 inventory、图片字节、收藏 ID/时间一致 |
| Mac mini 运行 | 已提交 Release、arm64 venv、LaunchAgent、HTTP/生产路由 | M4 实际运行通过，loopback 8031，SSH 本地转发 18031 |
| Ubuntu 运行 | 新 release/镜像/初始化/启动/容器内连通性 | M0 基础条件快照保留，后续部署，本轮未操作 |
| 真实数据与业务 | 明确预算下的搜索、原链接与收藏闭环 | M4 一次真实搜索 200/30 条/1 credit，原视频可播放；内容价值仍由运营判断 |

共享收藏、精确 ID 去重、默认筛选、元数据更新和收藏时间规则已确认。隐藏默认关闭，输入/结果不跨整页刷新保留，收藏从服务器恢复。M4 已验证真实封面、原链接与一次真实 API 调用的消耗；时长未接入。后续真实调用仍需明确次数、预算与异常停止条件，本轮一次消耗不作为未来价格承诺。

每个阶段交付记录实际修改文件、完整调用路径、测试命令及真实结果、浏览器/运行证据、失败与未验证部分、Git 分支和 HEAD。工程实现、测试通过、供应商数据验证和运营接受各自记录。

## 8. 开发进展记录

M0～M5 以下记录保留各阶段交付时的事实与待办。M6 只调整 Video Pilot 的局域网运行配置；最新部署/访问结论见末尾 M6。M5 真实下载的 PARTIAL 不因网络部署而改变。

### M0

已完成定向审查，新增本计划及审查报告。M0 结束时两份文件尚未提交，后续已归档为 `4b6932d7cc5494f5feb6b0c36569e91efc0a3d23`，本轮从该提交继续。

### M1 — 2026-11-17

业务目的为建立团队视频参考库后端基础，支撑后续搜索页面与收藏闭环。收藏只记录参考库关系。当前可通过 `app.state.video_discovery_service` 调用 `search(query)`、`favorite(video_id)`、`list_favorites()`、`remove_favorite(video_id)`。

搜索输入为 1～200 字符关键词，固定 US / this-week / 单页。输出包含归一化 items、query、筛选参数、observed_at、skipped_count、duplicate_count。条目含字符串 ID、原链接、作者、UTC 发布时间、可空互动计数、可选标题、来源及收藏标记/时间。收藏输入为服务器已保存的 video_id，重复收藏保留 saved_at，重复取消幂等。未知视频拒绝收藏，收藏查询和取消可离线完成。

M1 修改位置如下。

- 新增 `video_discovery.py`、`video_discovery_provider.py`、`video_discovery_store.py`，共用现有 SQLite connection。
- 定点修改 `app.py`、`config.py`、`persistence.py`、`pilot_server.py` 和 `.env.example`。
- 新增 `test_video_discovery.py` 与 `fixtures/tt17_p01.sanitized.json`。11 个已有测试文件仅将“升级后的当前版本”断言从 14 更新到 15，原有历史版本与失败回滚断言保留。
- 更新本计划中的产品确认、阶段状态和进展记录。M0 审查报告作为历史记录保留。

历史样本来自 `tiktok-script-discovery-poc/outputs/P01_20261116T082356_586962Z/response.body`，原文件 SHA-256 为 `d8cbfba0a80115451f841bab92ff823754110057fcae0da66508152d7e9a874d`。fixture 保留 success、分页元数据及 19 条 aweme_info 中的 ID、原链接、create_time、作者 uid/handle、三种计数和 region。省略 Key、余额、响应头、昵称、sec_uid 和媒体链接，沿用真实字段结构。fixture SHA-256 为 `f85d413fd3de41f96ce4b83fb77b3401dcdd6b2b2bde8898f0380ce613ef6be5`。验证使用这些真实历史字段及明确的故障/边界变体。

离线测试复用 Python 3.12 环境与现有依赖。测试命令移除 OPENAI_API_KEY、DASHSCOPE_API_KEY、SCRAPECREATORS_API_KEY，设置 PYTHONDONTWRITEBYTECODE=1 和 PYTHONPATH=src，关闭 pytest cache，并将 basetemp 写到仓库外。现有 conftest 拦截真实 socket 连接，新增搜索只使用注入 Transport 或 urllib mock。

```sh
# 在 backend/ 下，$M1_EVIDENCE 为仓库外的本轮证据目录
.venv/bin/python -m pytest -p no:cacheprovider --basetemp="$M1_EVIDENCE/final-focused" \
  tests/test_video_discovery.py tests/test_credentials.py tests/test_deployment.py -ra
.venv/bin/python -m pytest -p no:cacheprovider --basetemp="$M1_EVIDENCE/final-full" -ra
```

定向验证结果为 **104 passed，0.95s，退出 0**。完整后端回归结果为 **534 passed、1 xfailed，42.31s，退出 0**。M1 新增 64 项用例，既有测试数量保留，仅更新 schema 版本断言。

第一次定向测试为 101 passed、1 failed，原因是新迁移测试将上传 API 的 Task envelope 当成单个 Asset 读取，修正夹具取值后通过。该失败属于新测试构造问题。初轮完整回归为 532 passed、1 xfailed，39.19s，随后补充两项私有凭证文件/路径测试。

原有 `test_quick_a_context_isolation.py::test_02_strict_no_sibling_requirement_metadata_read` 保持 strict xfail，原因仍为读取整个 Task 时包含兄弟图位要求元数据。前端和 Ubuntu 运行实例接入尚未执行。既有本地开发库仍为 V10。

临时日志目录为 `/var/folders/_x/33vhm5cj6nd59yc4fd45qvbm0000gn/T/video-discovery-m1-55lb5gwi`，最终记录包括 final-focused.log、final-backend.log 和 integrity-check.json。主要测试范围包括 19 行真实样本、精确 ID、零值/缺失/异常字段、HTTP/JSON/传输错误、单页请求、共享收藏幂等/并发/重启、元数据更新与迟到写入、事务回滚、三种旧图片 Task/Asset/Slot/Listing 保存和迁移回滚、搜索关闭/缺 Key 及 AI 禁用组合。

M1 交付时服务尚无 HTTP 路由。M2 已复用此 app.state 服务接通搜索，具体证据见后续 M2 记录，收藏 HTTP/UI 后续已按 M3 完成。

本轮执行起点为 `feat/video-discovery-v01` / `4b6932d...`，未配置 upstream。远端同名分支查询无结果。原有未跟踪 `.obsidian/`、`1/`、`deploy/ubuntu/`、`logo.jpg` 保留。审查期间 `.obsidian/workspace.json` 的内容哈希变化，来源尚未核实，工具写入范围未包含该文件。源码提交、index 和远端均未修改。

既有测试文件改动仅涉及最新版本断言，完整列表为 `test_c01.py`、`test_c06.py`、`test_listing.py`、`test_overall_requirements.py`、`test_quick_a_creation.py`、`test_quick_a_parallel.py`、`test_quick_b.py`、`test_s01.py`、`test_slot_reference.py`、`test_task_management.py`、`test_tasks.py`。

M1 当时建议提交范围为本节列出的 3 个新模块、1 个新测试、1 个 fixture、4 个共享后端接入文件、11 个版本断言测试，以及 `.env.example` 和本计划，共 22 个文件。核对这些文件的 diff 与暂存内容后，建议使用以下 commit message。

```text
feat(video): add M1 TT-17 provider and shared favorites storage
```

M1 结束时改动未暂存、未提交。M2 开始时实际复核仍为相同状态，本轮在该工作区增量实现。


### M2 — 2026-11-17

**业务目的**为让运营在 Workbench 输入关键词，查看 TikTok 元数据并打开原视频。

**输入输出与当前能力**如下。

- `POST /api/video-discovery/search` 只接受 query，去除两端空白后限制 1～200 字符，拒绝额外参数。响应按显式 Pydantic 字段白名单序列化，Cache-Control 为 no-store。
- 输入错误为 422，搜索关闭或凭证缺失/无效为 503，上游 HTTP/协议/截断错误为 502，传输错误为 504，响应错误 envelope 保留 code、message、outcome_unknown。供应商正文和 Key 不返回前端。
- ID 保持字符串。可空计数保留 0/null，超过 JavaScript 安全整数上限的计数序列化为十进制字符串，前端用 BigInt 格式化。发布时间与采集时间按 Asia/Shanghai 展示。
- `/video-discovery` 有独立导航、关键词、显式提交、加载、结果、空/错反馈、原链接和可选封面。保留 is_favorited 的“已进入团队参考库”标记，M2 交付时收藏写操作与隐藏开关尚未接入，后续由 M3 完成。
- 搜索提交期间通过同步 ref 阻止连续点击，按钮/输入锁定。StrictMode 页面挂载不搜索，卸载时 abort 并清除活动请求身份，迟到响应无法覆盖新页面状态。旧成功结果在下一次失败时保留其原关键词标题。
- 封面为搜索响应字段，从实际 TT-17 嵌套结构解析，按 URL 变化重建图片状态，onError 显示“暂无封面”。历史原始数据离线读取验证 19/19 条有可解析封面 URL，未将签名媒体地址写入 fixture 或数据库。

**本轮代码位置**包括以下文件。

- 新增 `backend/src/aigc_workbench/video_discovery_api.py`，定点注册于 `app.py`，生产页面注册于 `pilot_http.py`。
- 增量扩展 M1 的 `video_discovery.py`、`video_discovery_provider.py`、`video_discovery_store.py` 的可选封面响应字段，持久 schema 仍为 V15。
- 新增 `frontend/src/pages/VideoDiscovery.tsx`、`frontend/src/api/videoDiscovery.ts`、`frontend/src/styles/video-discovery.css`，定点调整 `App.tsx` 和 `styles/shell.css`。
- 新增 `backend/tests/test_video_discovery_api.py`、`backend/tests/run_video_discovery_test_server.py` 和 `frontend/src/test/videoDiscovery.test.tsx`。

**真实测试证据**如下。

| 检查 | 本轮结果 |
|---|---|
| 后端 M1/M2 定向 | 83 passed，1.40s |
| API 最终字段对照复核 | 19 passed，完整历史样本 19 条逐项对照 |
| 前端 M2 专项 | 12 passed，1.14s |
| 完整后端回归 | 553 passed、1 xfailed，49.37s，退出 0 |
| 完整前端回归 | 16 files / 117 passed，7.10s，退出 0 |
| 类型检查与生产构建 | npm run build 含 tsc --noEmit 和 Vite，成功，构建至仓库外目录 |
| 隔离 V10→V15 | 使用既有 V1～V10 建表/迁移定义建立临时 V10，注入最终迁移失败后完整回滚至 V10，再成功升级并重复初始化至 V15；旧 Task/Asset/Slot 的 ID、要求、图片内容与新 version=0 正确恢复 |
| Git 与语法检查 | diff --check 和新增 Python 编译检查通过 |

后端运行命令在 backend 目录下使用 `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src .venv/bin/python -m pytest -p no:cacheprovider --basetemp="$M2_EVIDENCE/full" -ra`。前端在 frontend 目录执行 `npm test -- --cache=false --configLoader runner --fsModuleCachePath "$M2_EVIDENCE/vitest-cache"`。测试进程移除真实供应商 Key。构建移除 VITE_* 与供应商 Key 环境变量，已确认 frontend 目录无 env 文件，产物置于 `$M2_EVIDENCE/dist`。

首次定向测试有一项夹具错误，将合成前端目录放入 Pilot runtime 范围，已改为独立目录并通过复核。类型检查发现一个未使用的测试 import，已移除。原有 Quick-A strict xfail 仍为 `test_02_strict_no_sibling_requirement_metadata_read`，本轮无新增失败。

**实际浏览器调用链**通过 Edge 与本地生产构建验证。验收服务只绑定 127.0.0.1:8058，使用仓库外新 TEST_ONLY runtime、M1 历史 fixture 和固定注入 Transport，真实 urllib Transport 在验收进程中被显式拦截。页面从真实 HTTP API 获取数据，服务通过 Store 写入真实隔离 SQLite。现场记录如下。

1. 首次打开与页面刷新后，provider trace 均无自动新增搜索。
2. 手工提交 foam cannon 展示 19 条，首条 ID 为 7708541981353348383，作者 @mariaswash，发布时间北京时间 2026/11/16 08:30:00，播放/点赞/评论为 1,612 / 83 / 16。浏览器 runtime 的 19 行 ID、原链接、作者、发布时间及三种计数全部与历史 fixture 一致。
3. 点击“打开原视频”新开标签，地址为原始 TikTok URL 且视频 ID 一致。此项验证链接跳转，视频实际播放尚未验收。
4. empty 展示 0 条及“未找到视频”，error 显示供应商 HTTP 429 对应错误，missing 展示作者/发布时间未知、播放 0、点赞/评论未知，失效封面显示占位。
5. slow 连续双击仅记录一次历史 Transport 调用。React StrictMode 的零挂载请求、提交锁与离开/重新进入后的迟到响应隔离另外由前端专项测试覆盖。
6. 刷新 `/video-discovery` 返回 200 并显示初始表单，`/video-discovery/unknown` 返回 HTTP_404。自动化测试还核对了未知 API、私有路径、Origin 与转发头限制。
7. 390px 页面导航、表单与单列卡片可见，DevTools Network 显示该次搜索只有一个 /api/video-discovery/search 请求且为 200。

浏览器历史请求顺序共 6 次，为 foam cannon、empty、error、missing、slow、foam cannon，全部使用本地历史 Transport，真实付费 TT-17 请求为 0。浏览器数据与构建保存在仓库外 `/var/folders/_x/33vhm5cj6nd59yc4fd45qvbm0000gn/T/video-discovery-m2-5t51vwuk`，本地验收服务完成后已停止。主要证据为 backend-focused-2.log、api-final.log、backend-full.log、frontend-focused.log、frontend-full.log、browser-server.log、browser-runtime/requests.jsonl、browser-verification.json、integrity-check.json。浏览器 AX 与桌面/390px 截图亦已在本轮工具记录中检查。

**边界与进展**方面，M1 的 22 个文件在本轮开始时尚未提交，HEAD 仍为 `4b6932d...`，分支 `feat/video-discovery-v01` 无 upstream，远端无同名分支。M2 在既有工作区增加上述代码，旧业务逻辑、实际开发库和原有 Ubuntu 文件不在本轮写入范围。结束核对确认真实开发库内容哈希与本轮初始值一致，schema 仍为 V10。M2 相对本轮起点有 8 个既有文件的定向增量修改和 7 个新增文件，所有基线文件仍存在。另观察到原有 `.obsidian/workspace.json` 哈希变化，来源尚未核实，该文件不在工具写入范围。

M2 结束时下一阶段为 M3，后续已完成收藏 HTTP/UI、取消、隐藏与跨视图状态同步。真实供应商认证、真实 CDN 封面成功加载、视频播放与运营内容验收仍待后续任务。M4 继续负责完整视频收藏备份恢复与 Ubuntu 新版本交付准备。

本地提交建议分两步审阅。M1 建议使用既有 message `feat(video): add M1 TT-17 provider and shared favorites storage`，M2 建议使用 `feat(video): add keyword search API and discovery page`。当前 M1/M2 在 app.py、三个视频模块和计划中存在叠加改动，可用交互式暂存拆分，或确认合并为一个本地提交，建议 message 为 `feat(video): add shared video discovery backend and search UI`。原有无关未跟踪文件排除在本次提交范围之外，M2 结束时尚未暂存或提交。本轮前置检查后已完成 M1/M2 本地合并提交，未 Push。


### M3 — 2026-11-17

**前置归档**已完成。检查分支 `feat/video-discovery-v01`、M1/M2 源码、既有测试日志和 M2 内容哈希后，只暂存 32 个已验收相关文件。暂存清单、diff --cached --check、实际进程 Key 值扫描、疑似硬编码 Key 扫描以及历史 fixture 字段白名单检查均通过，提交中没有 env 私有文件、原始响应、runtime 或无关未跟踪目录。M0 文档已在父提交中。M1/M2 合并提交为 `cab9b348f91d3b562a9d5cc2aabe13b278be60ac`，message 为 `feat(video): add shared video discovery backend and search UI`，共 32 files、2112 insertions、65 deletions。提交后暂存区清空。

**业务目的与实际能力**为公司内部共享视频参考库闭环。页面提供“发现视频 / 收藏库”，搜索卡片可以收藏/取消并显示已收藏标记，收藏库按 saved_at 倒序显示并能打开原链接。隐藏已收藏默认关闭，只过滤当前搜索结果，收藏成功后可即时隐藏，取消后恢复。收藏表示进入团队参考库，所有操作复用 V15 中的 video_id 身份。

**输入输出与状态恢复**如下。

- `GET /api/video-discovery/favorites` 返回 `VideoResponse[]`，含当前元数据、is_favorited、saved_at，按收藏时间倒序。列表为空和读取失败分别反馈。
- `PUT /api/video-discovery/favorites/{video_id}` 返回当前已收藏记录，重复调用保留首次 saved_at。未知视频为 404，无效 ID 为 422。
- `DELETE /api/video-discovery/favorites/{video_id}` 成功返回 204，重复取消保持未收藏。三个接口都设置 no-store，并经过现有 Host/Origin/网络边界。
- 收藏读取与写入可在搜索关闭、缺少供应商 Key 时执行，整个收藏路径外部请求数为 0。Service、Store 和 schema 均复用 M1 实现，M3 未修改 V15 表或图片业务模型。
- 页面挂载、视图切换和每次写入后读取 GET 收藏集合，搜索完成后也重读，显示标记与过滤使用该集合。写入期间同步 ref 防重入并锁定收藏按钮，搜索和收藏可并发。
- 写入失败、响应无法解析或连接中断，均发起一次状态重读并显示错误反馈。若重读也失败，继续显示未确认状态并禁用写入，只提供显式重试读取。读取请求使用 AbortController 与活动身份，旧响应无法覆盖新集合。没有乐观成功或自动重发 PUT/DELETE。
- 刷新、重新打开收藏视图及真实进程重启后，从 SQLite 恢复记录与 saved_at。跨关键词同一 video_id 共享一条收藏关系。GET 收藏封面可为空，页面使用占位图。

**代码位置**如下。

| 文件 | M3 变更 |
|---|---|
| `backend/src/aigc_workbench/video_discovery_api.py` | GET/PUT/DELETE 收藏接口及视频错误映射复用 |
| `frontend/src/api/videoDiscovery.ts` | 收藏客户端、saved_at 字段及统一视频响应校验 |
| `frontend/src/hooks/useVideoFavorites.ts` | 新增专用收藏读写状态、重读恢复与迟到请求保护 |
| `frontend/src/pages/VideoDiscovery.tsx` | 两个视图、收藏按钮、收藏时间、标记与隐藏过滤 |
| `frontend/src/styles/video-discovery.css` | 视图导航、复选框和卡片操作布局 |
| `backend/tests/test_video_discovery_api.py` | 6 项新增 HTTP/持久/并发/异常用例 |
| `frontend/src/test/videoFavorites.test.tsx` | 9 项新增同步、恢复和竞争用例 |
| `frontend/src/test/videoDiscovery.test.tsx` | 适配当前收藏读取与 saved_at 契约，保留原搜索测试 |
| `backend/tests/run_video_discovery_test_server.py` | TEST_ONLY 进程重启与一次性写入前/后故障注入 |
| 本计划 | 产品实现状态、归档记录、测试与浏览器证据 |

**测试证据**如下。

| 检查 | 真实结果 |
|---|---|
| 后端视频定向 | 89 passed，1.52s |
| 前端视频定向 | 21 passed，1.53s |
| 完整后端回归 | 559 passed、1 xfailed，42.49s，退出 0 |
| 完整前端回归 | 17 files / 126 passed，6.38s，退出 0 |
| TypeScript 与生产构建 | npm run build 包含 tsc --noEmit，通过，产物输出到仓库外 |
| 新增测试数量 | 后端 6 项，前端 9 项，共 15 项 |

后端使用隔离 `--basetemp`、`PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src`、`-p no:cacheprovider -ra`，前端使用 `--cache=false --configLoader runner` 和仓库外 fsModuleCachePath。沿用 M2 的真实历史字段 fixture 与测试网络拦截，构建移除 VITE_* 和真实供应商 Key 环境变量。首次类型检查发现旧测试 helper 的 Mock 类型包含构造器分支，改为明确的可调用签名后构建通过。

自动化覆盖收藏列表排序、精确 ID 唯一性、重复 PUT/DELETE、首次收藏时间、六线程并发、服务重启、跨关键词、慢搜索期间的收藏/取消、写入后响应失败的重读。前端覆盖隐藏过滤、两个视图同步、刷新视图恢复、重复点击、已提交响应丢失、写入未成功、重读失败锁定、旧 GET 迟到及旧搜索响应与新收藏竞争。原有 Quick-A strict xfail 仍为 `test_02_strict_no_sibling_requirement_metadata_read`，本轮无新增失败。

**真实浏览器操作**使用 Edge、生产构建、127.0.0.1:8058、仓库外新 TEST_ONLY runtime 和历史 Transport。

1. 手工搜索 foam cannon 获得 19 条，隐藏开关默认为关闭。对首条连续双击只有一次 PUT，收藏库计数变为 1，首次收藏时间可见。
2. 再收藏第二条，隐藏后显示 17/19。切换收藏库按第二条、第一条的收藏时间倒序显示，原视频链接实际新开相同 TikTok URL。
3. 在收藏库取消首条，回到发现视图后，在仍开启隐藏时显示 18/19，首条重新可见。关闭隐藏恢复 19/19，provider trace 没有因过滤或收藏操作增加请求。
4. 搜索 car detailing 再次命中同一 ID，第二条仍已收藏，其 saved_at 保持不变。重新收藏首条后，刷新收藏视图恢复两条记录。
5. 停止第一个进程，使用 `--resume` 启动新进程。刷新仍恢复两条，重启前后的 video_id/saved_at 逐项一致，GET 恢复没有发起 TT-17。
6. 第二个 TEST_ONLY 进程设置 `--fail-next-write after`，收藏第三条时先落库再返回 503。页面显示明确错误并自动 GET，收藏库计数变为 3，标记反映实际已落库状态。随后正常取消该条，恢复为 2。
7. 手工触发 slow 搜索并同时收藏第三条，收藏时间 `2026-11-17T07:15:25.351802+00:00` 早于搜索完成观测时间 `2026-11-17T07:15:27.263590+00:00`，迟到搜索返回后标记仍正确。取消该条收束后，原两条身份和时间仍与重启前一致。

浏览器共 4 次显式历史搜索，顺序为 foam cannon、car detailing、foam cannon、slow，真实付费 TT-17 为 0。第一进程 PUT 为 3 次，重启后 PUT 为 2 次，其中仅故障注入一次为 503，其余为 200。DELETE 共 3 次，均为 204。浏览器截图、AX、HTTP 日志和数据库对照支持上述范围，视频内容播放及业务素材价值仍待运营判断。

证据目录为 `/var/folders/_x/33vhm5cj6nd59yc4fd45qvbm0000gn/T/video-discovery-m3-1s5sx803`，包含 m1-m2-commit-files.json、backend-focused.log、frontend-focused.log、backend-full.log、frontend-full.log、build.log、browser-server-1.log、browser-server-2.log、before-restart.json、browser-concurrency.json、browser-verification.json 和 integrity-check.json。本地验收进程完成后已停止，数据和证据保留在该目录。

**未完成事项与 Git**方面，M4 的完整视频收藏备份恢复、Ubuntu 新版本交付、真实供应商认证、真实 CDN 成功加载及运营视频质量验收仍待后续任务。本轮没有操作 Ubuntu 或执行真实付费 API。M3 完成后保留为未暂存、未提交的增量修改，HEAD 为本轮已授权的 M1/M2 合并提交 cab9b34，分支无 upstream，未 Push。原有 `.obsidian/`、`1/`、`deploy/ubuntu/`、`logo.jpg` 保留，终态核对确认真实开发库内容哈希与本轮开始时一致，schema 仍为 V10。原有 `.obsidian/workspace.json` 哈希在审查期间变化，来源尚未核实，该文件不在工具写入范围，已原样保留。

建议 M3 本地 commit message 为 `feat(video): complete shared favorites workflow`，范围限定上述 10 个 M3 文件。M1/M2 已完成归档，无需重复暂存。


### M4 — 2026-11-17：Mac mini 实际部署与完整验收

**最终状态：PASS。** 服务已在 Mac mini 实际运行，MacBook 浏览器完成真实搜索、打开播放、共享收藏、隐藏、取消、刷新和应用重启恢复。此次没有操作 Ubuntu，也没有 Push。

#### 业务能力与交付范围

运营可从独立“视频素材”入口输入关键词，得到 TikTok 链接与元数据并加入公司内部参考库。收藏身份仍为字符串 video_id，收藏不等于拍摄完成，不进行脚本相似性判断。首版不保存 MP4；本轮没有调用真实图片模型。图片服务开关关闭与视频搜索启用已在服务器同时生效。

本轮先检查分支 `feat/video-discovery-v01`、HEAD 和 M3 文件，按精确 10 文件清单完成要求的提交 `7d8f25a feat(video): complete shared favorites workflow`，没有使用 `git add .`。M4 为独立实例补充部署控制和验收证据，提交 `930e17a chore(video): prepare isolated Mac mini release and recovery checks`，共 9 文件：

- `deploy/pilotctl.py`：新增可选 `--label`，旧默认 Label 不变，独立实例的 activate/start/stop/restart/status/backup 只控制所选服务；不覆盖不同内容的既有 plist。
- `backend/tests/test_deployment.py`：3 个用例覆盖独立/默认 Label、路径隔离与重启目标。
- `backend/tests/test_video_discovery_backup.py`：1 个完整 V15 混合恢复用例，复用既有图片 fixture，不修改图片业务代码。
- `backend/src/aigc_workbench/video_discovery_provider.py`、`video_discovery.py`、`video_discovery_api.py`：从已知历史响应白名单提取可空 credits 数值，搜索响应增加 `provider_usage`；不增加供应商请求或原始响应持久化。
- `backend/tests/test_video_discovery_api.py`：4 个 credits 缺失/无效/0 值及敏感额外字段不透传用例。
- `deploy/README.md`、本实施计划：独立 Mac mini 运行、访问、恢复边界与验收记录。

#### 服务器事实、实例选择与运行方式

| 项目 | 本轮实际观察 |
|---|---|
| 目标 | `andy_server@192.168.112.37`，macOS 26.4.1 / Apple M4 / arm64 |
| 依赖 | Homebrew Python 3.12.13；Node 26.4.0。新建 release 专属 venv，服务器下载 16 个锁定依赖 wheels，使用 `--no-index --find-links` 安装，pip check 通过 |
| 原 8030 | `~/apps/aigc-workbench-pilot/current` → `4591ece713bf4e5085c98b7108dc740f47d03a92`，65 个 manifest 文件哈希匹配；PID 23597，LAN 192.168.112.37:8030 |
| 原实际数据 | `shared/runtime-quick-a-20261113/f01`，V14，14 任务、46 素材、40 图位、16 图片版本；20 model runs/17 dispatches 中各有 1 条历史 OUTCOME_UNKNOWN。另有旧标准 runtime V10，不能混淆为活动数据库 |
| 选择 | 原实例启用真实图片 AI 且承载现有业务，本轮独立安装，不停止、迁移或切换原实例，不复制任何 MacBook 开发数据库 |
| 新实例根 | `/Users/andy_server/apps/aigc-workbench-video-pilot` |
| 实际 Release | `releases/930e17acddea187a1eb26d3c0ba46e6fe63dd23e`，current 指向该目录；构建时 tracked worktree 干净，源取该提交 HEAD |
| 包身份 | SHA-256 `4684387e206fa3e2ff99db8b1a9ed5f4eb2c281f3e23cb122c6f8ffc9ca57b8b`；326369 bytes，69 个 manifest 文件，传输/安装/运行后逐文件哈希一致 |
| 数据与配置 | `shared/runtime/f01/workbench.sqlite3`、`shared/pilot.json` 独立于 release；新空库显式初始化为 V15，最终 30 条元数据、0 条收藏（已按验收取消），图片任务为 0 |
| 受控启动 | `~/Library/LaunchAgents/com.song36.aigc-workbench-video-pilot.plist`，Label 同名；RunAtLoad/KeepAlive，仅 GUI 用户会话。末次核验 running，PID 43646，健康检查 200 |
| 端口 | 新实例仅监听 `127.0.0.1:8031`；8444 legacy 原 PID 4118/4119 保留，8030 原 PID 保留；未修改防火墙、LAN bind 或其他服务 |
| 日志/空间 | 新实例 `shared/logs/stdout.log`、`stderr.log`；剩余磁盘约 72.2 GiB；保留所有既有 releases/backups/业务文件 |
| 网络与代理 | 直接 TLSv1.3 成功；系统既有 HTTP/HTTPS/SOCKS 代理为 127.0.0.1:7897。无 Key 的供应商根路径通过系统代理及直连均返回 404，证明 TLS/HTTP 连通，不是 TT-17 付费调用。未调整系统代理 |

旧实例的 release/current、配置与 LaunchAgent 内容哈希均与部署前一致。另通过只读 inventory 校验其真实 46 个素材、21 个 snapshot、20 个 model run 和 16 个图片版本，数据库 integrity ok、无外键错误。没有复制旧业务库到新运行实例。

MacBook 已实际通过 SSH 本地转发访问 `http://127.0.0.1:18031`。本机 SSH 配置含额外 RemoteForward，验收隧道已改为忽略该配置，只转发本次所需端口，不改写 SSH 文件或代理。可用命令为：

```bash
ssh -F /dev/null -N -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 \
  -L 127.0.0.1:18031:127.0.0.1:8031 andy_server@192.168.112.37
```

隧道运行时访问首页或 `/video-discovery`；18031 已被现有验收隧道占用时复用它，不重复启动。关闭隧道不停止 Mac mini LaunchAgent。日常状态与重启：

```bash
VIDEO_ROOT=/Users/andy_server/apps/aigc-workbench-video-pilot
"$VIDEO_ROOT/current/backend/.venv/bin/python" "$VIDEO_ROOT/current/deploy/pilotctl.py" \
  --root "$VIDEO_ROOT" --label com.song36.aigc-workbench-video-pilot status
"$VIDEO_ROOT/current/backend/.venv/bin/python" "$VIDEO_ROOT/current/deploy/pilotctl.py" \
  --root "$VIDEO_ROOT" --label com.song36.aigc-workbench-video-pilot restart
```

#### 私有配置与真实调用

用户明确授权从本地 `backend/.env.local` 复制视频 Key。只提取 `SCRAPECREATORS_API_KEY`，以 SSH stdin 传入新实例 `shared/video-provider.env`，owner andy_server / 0600；不复制图片 Key、开发库或其他 env 内容，不使用历史聊天 Key。服务复用现有 owner-only 凭证读取，私有 JSON 指向此路径，`enable_real_ai=false`、`enable_video_search=true`。发布包及服务器 stdout/stderr 经实际 Key 内容比对无命中，Key 未输出到工具结果或 Git。

首次启动先指向不存在的独立 Key 文件，实际 GET 收藏返回 200/[]，POST 搜索返回 503/VIDEO_KEY_MISSING，未触达 Provider。之后仅停止/启动本视频实例加载私有路径，再由浏览器明确点击一次真实搜索。没有自动搜索、重试、翻页或切换地区。

| 真实验收项 | 证据与结果 |
|---|---|
| 请求 | MacBook Edge → SSH → Mac mini HTTP API → Service → 真实 TT-17 → Store → 页面；2026-11-17 15:40:48 北京时间，关键词 `foam cannon`，固定 US / this-week / 单页 |
| 响应 | HTTP 200，约 4.977 秒，30 条，跳过 0、重复 0。Provider 成功路径要求供应商 HTTP 200 且 success=true；实际 HTTP 响应与 credits 已由浏览器 Network 记录 |
| 消耗 | 同一次响应 `credits_charged=1`、`credits_remaining=23603`；未为核对余额额外搜索，不推测现金费用 |
| 字段对照 | 首条 `7708541981353348383` / @mariaswash，发布时间 UTC 2026-11-16T00:30:00+00:00（页面 11/16 08:30）；播放 2251、点赞 120、评论 22；采集 UTC 2026-11-17T07:40:53.489105+00:00。与 P01 同 ID 的 1612/83/16 对照，当前显示本次真实更新值 |
| 0 值/封面 | 当前 1 条点赞 0、11 条评论 0 正常显示；首屏真实 CDN 封面成功显示。收藏库没有持久封面，使用“暂无封面”占位仍可操作 |
| 原链接 | 点击首条 `https://www.tiktok.com/@mariaswash/video/7708541981353348383`，MacBook Edge 成功打开并看到泡沫壶视频播放，不是仅验证 href |
| 收藏与隐藏 | 收藏后标记与收藏库为 1；开启隐藏由 30/30 变为 29/30；收藏库取消后结果恢复 30/30、标记未收藏，没有补发搜索 |
| 刷新/重启 | 再收藏该真实视频作为恢复样本，整页刷新保留 1 条；备份/隔离恢复后重启本服务，HTTP 与浏览器收藏 ID/时间完全一致；最终取消并再次重启，页面仍为收藏 0、数据库元数据 30 |
| 页面与路由 | 首页、Quick-A、Quick-B、Listing 新建页均经真实浏览器打开；`/video-discovery` 与 `?view=favorites` 直接访问/整页刷新 200，未知路径及敏感路径 404 |
| 调用次数 | 服务器验收快照：POST search 503×1（无 Key，零外部调用）、200×1（本轮唯一真实请求）；PUT 200×2、DELETE 204×2，GET favorites 200×18。后续只读核验会增加 GET 计数，不增加搜索 |

浏览器 HAR 只保留在本地被忽略的私有验收目录，未提交 Git；SHA-256 为 `292fab4633be1cc6accb7e756b28c34ba10cc96b5c7c77d640232c244389a02c`。里面包含本服务归一化响应和临时 CDN URL，不作为公开附件。服务端脱敏数值摘要为 `shared/m4-real-search-evidence.json`。

#### 数据备份、恢复与原业务保护

1. 本地 `test_v15_full_backup_restores_favorites_and_original_image_business` 使用隔离测试数据：1 图片任务、2 素材、5 snapshot、4 model run、1 图片版本、1 审核、1 交付、19 视频、1 收藏。完整 archive 共 17 文件；create/verify/restore 后所有表 rows/hash 相同、图片字节相同、收藏身份和时间相同；恢复库取消操作不改变源库。没有在真实开发库做破坏性测试。
2. Mac mini 新实例首次启动前备份 `backups/m4-before-first-start-20261117`，已恢复到 `recovery-checks/m4-before-first-start-20261117`，V15 空库 inventory 一致。
3. 真实搜索与再次收藏后，停止本视频服务，备份 `backups/m4-real-favorite-20261117` 并恢复到 `recovery-checks/m4-real-favorite-20261117`。包含 30 元数据、1 真实收藏；manifest SHA-256 `6b998b7f94143a0d93d39f4d2f91825ba90467e3ff90ed274b4e906335d69505`。逐文件/逐表 verify 与恢复 inventory 一致，恢复 Store 返回与备份前 HTTP 完全相同的收藏：video_id `7708541981353348383`、saved_at `2026-11-17T07:45:23.137371+00:00`。
4. 新实例没有历史图片数据，因此服务器该备份中的图片记录为 0；图片与收藏混合恢复由第 1 项验证，旧服务器真实图片完整性由只读 inventory 独立验证。没有声称新实例包含旧图片任务或迁移了旧库。
5. 本地真实 `.runtime/f01/workbench.sqlite3` 仍为 V10，前后 SHA-256 均为 `538628e8827b9c35dbf4e2cf58af6733713ea52d309c0a3997a25d40e6b2598c`。原 Mac mini V14 保留，不曾用开发数据库覆盖。

可操作的恢复路径（在 Mac mini 执行，仅写新目录）：

```bash
VIDEO_ROOT=/Users/andy_server/apps/aigc-workbench-video-pilot
"$VIDEO_ROOT/current/backend/.venv/bin/python" -m aigc_workbench.pilot_backup verify \
  --archive "$VIDEO_ROOT/backups/m4-real-favorite-20261117"
# 目标必须不存在；替换 NEW_UNIQUE_NAME。不要覆盖 shared/runtime 或已恢复目录。
"$VIDEO_ROOT/current/backend/.venv/bin/python" -m aigc_workbench.pilot_backup restore \
  --archive "$VIDEO_ROOT/backups/m4-real-favorite-20261117" \
  --destination "$VIDEO_ROOT/recovery-checks/NEW_UNIQUE_NAME"
```

上述 archive 记录的是取消前的 1 条收藏，实际运行最终已取消为 0。备份保留配置和 release 元信息；私有视频 Key 位于 runtime 外，未纳入备份。正式切换到恢复库须先停止本实例、校验所选备份业务时间点，设置 data_dir/runtime_root/archived_runtime_root 为匹配路径，并使用支持 V15 的该 Release。只回退到不支持 V15 的旧代码不能当作数据回滚。已验证恢复路径不需要覆盖现有库。

#### 完整工程回归与证据位置

| 检查 | 本轮真实结果 |
|---|---|
| 后端全量 | `567 passed, 1 xfailed in 44.90s`；比已验收 M3 增加 8 个通过用例，0 新失败 |
| 视频/恢复/部署核心 | 4 个专项测试文件，108 个通过用例 |
| 前端全量 | 17 文件 / 126 passed，无新增失败 |
| TypeScript | `npm run typecheck` exit 0 |
| 生产构建 | 提交 HEAD 导出构建（内含 typecheck）exit 0；56 modules，CSS `index-61y9RnGz.css`、JS `index-DL_ubopm.js` |
| 部署依赖 | arm64/Python 3.12 专属 venv、16 个锁定依赖，pip check exit 0 |
| 既有 xfail | `test_quick_a_context_isolation.py::test_02_strict_no_sibling_requirement_metadata_read`，TaskService 读取整 Task 仍包含兄弟要求元数据，strict xfail 单列；不是 M4 新增失败 |
| 原图片业务 | Quick-A/Quick-B/Listing 全套后端/前端回归通过；三种生产页面实际可打开；原真实图片数据完整，未执行付费图片生成 |

后端命令在 backend 下执行：`env -u OPENAI_API_KEY -u DASHSCOPE_API_KEY -u SCRAPECREATORS_API_KEY PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src .venv/bin/python -m pytest -p no:cacheprovider --basetemp=独立目录 -ra`。
前端命令为 `npm test -- --cache=false --configLoader runner --fsModuleCachePath 独立目录`、`npm run typecheck`；生产构建由 `deploy/build_release.py --output 独立文件` 从已提交 HEAD 执行。测试网络被 conftest 禁止，全部回归均离线；一次真实搜索仅发生在已部署应用的显式浏览器点击。

本地持久证据为被 Git 忽略的 `.runtime/video-discovery-m4-20261117-930e17a/`（目录 0700、验收日志 0600），包含测试日志、构建/传输/运行摘要、HAR、`isolated-mixed-v15-backup/` 测试归档及证据 SHA 清单。服务器 `shared/m4-acceptance-record.json` 为最终 PASS 数值记录；`shared/m4-recovery-evidence.json`、`m4-restart-evidence.json`、`m4-original-image-integrity.json` 与 `m4-local-evidence/` 保留对应证据。来源临时目录为 `/var/folders/_x/33vhm5cj6nd59yc4fd45qvbm0000gn/T/video-discovery-m4-m_tj7q1e`，不把临时目录视为生产数据目录。

#### 未完成事项与 Git 边界

M4 要求的 Mac mini 实际部署与真实业务闭环已完成。Ubuntu Docker/Compose 文件、M0 研究成果及现有 Ubuntu 实例均未更改，后续部署另行执行。LaunchAgent 当前 GUI 会话运行与必要重启已验证，退出登录/断电重启后的无人值守运行未验收。本轮原链接只抽查 1 条；视频相关性、内容质量、其余原链接可播放性和后续 CDN 有效期仍需运营逐条判断。新实例没有迁入旧图片任务，原 8030 继续承载它们。

分支仍为 `feat/video-discovery-v01`、无 upstream，origin 不变，未 Push。M3 与 M4 源码已经分别本地提交；本验收文档作为后续独立文档提交记录，运行 Release 保持 `930e17a`。原有 `.obsidian/`、`1/`、`deploy/ubuntu/`、`logo.jpg` 均保留，基线 15 个无关未跟踪文件无删除；其中 `.obsidian/workspace.json` 内容哈希在执行期间被外部更改，该文件不在工具写入或暂存范围，没有回退覆盖。


### M5 — 2026-11-17：地区选择与受控 MP4 下载（已部署，真实下载验收 PARTIAL）

本轮从 `42a70c5` 开始，分支 `feat/video-discovery-v01`；生产初始 Release `930e17a`，实际 V15 库已有 39 条视频、0 收藏，不能按 M4 收尾的 30 条推断当前数据。

- 地区：默认 US，US/JP/MY/GB 与其他两位 ASCII 字母代码，前后端去空白并统一大写；query 与 region 一同到 TT-17。结果显示本次实际代理地区；this-week/单页不变。供应商说明 region 是代理国家，不按视频来源严格过滤：[TT-17 文档](https://docs.scrapecreators.com/v1/tiktok/search/keyword/)。
- 数据：V15 的视频表 CHECK 限定 US，V16 只重建该视频表的地区 CHECK 并新增 `video_discovery_media`；旧图片表不变、全局 video_id/收藏主键/首次收藏时间不变。测试中的 schema 断言随新上限改为 16，不改变图片业务逻辑。
- 下载：搜索和收藏卡片均有“下载 MP4”，POST `/api/video-discovery/videos/{video_id}/download`；只使用服务器已保存的来源，不接收 URL。明确允许下载且 prevent_download=false 才可用；未知许可、私有/付费/预览/DRM 不下载。历史 P01 19 条和 P02 5 条均 allow_download=false，媒体地址的存在不能代替许可。
- 来源控制：HTTPS/精确 CDN 域后缀白名单，所有 DNS 结果必须为公网 IP，连接固定一次解析选定 IP 并验证原主机 TLS；不经代理重新解析，不发送 Cookie/Key。每跳重新校验，最多 2 次跳转，单连接不重试。媒体下载可用性与系统代理不同，必须现场单列。
- 文件控制：最多 100 MiB/120 秒、最多 2 个并行下载；使用临时且已 unlink 的 spool，完整读取、长度/可用 MD5/MP4 容器视频轨/加密标记校验后才发 attachment。前端完整接收 Blob、验证类型/大小/ftyp 后，保存 `tiktok_<video_id>.mp4` 到浏览器下载目录。空/HTML/截断/失败不保存文件，不改变收藏。
- 媒体签名：MP4 签名只保存在服务器私有 SQLite 中，不进入 HTTP JSON、前端或日志。带 sign/token/auth 等参数或 fragment 的封面地址也不再透传，使用已有占位图；无签名封面继续显示，未扩展封面代理平台。有效期不超过观察后 1 小时和来源过期时间中较早者；保存链接元数据，不持久保存 MP4，不创建图片/素材记录。过期不会自动调用供应商。
- 刷新：独立 POST `/api/video-discovery/videos/{video_id}/refresh-media`，仅用户点击调用 TT-06；URL 来自已知 ID 的服务器原链接，固定 get_transcript=false、trim=false、download_media=false，校验 aweme_id 后仅更新下载信息，不重写搜索元数据和收藏。[TT-06 文档](https://docs.scrapecreators.com/v2/tiktok/video/)说明 download_media=true 会产生媒体持久化费用，本轮不启用。
- 预算：现场最多 2 次 TT-17（JP/MY）与 1 次明确点击的 TT-06；零重试、零自动翻页，按实际返回 credits 记录。用户没有指定允许下载的真实视频；若来源限制下载，按实际权限记录未完成真实下载，不放宽规则。

最终工程验证：后端全量 629 passed / 1 既有 strict xfail，前端 18 文件 / 147 passed，TypeScript 和生产构建通过。新增 62 个后端 M5 用例、21 个前端用例；V15→V16 失败回滚、跨地区收藏、媒体权限、DNS 固定/私网拒绝、跳转、大小/完整性/格式/中断及临时文件释放均通过。图片业务代码未改，仅相关测试 schema 期望升级。

本地离线真实浏览器已在 TEST_ONLY 8059 页面从注入 Transport 下载 CC0 花朵 MP4，文件在 MacBook Downloads，18729 bytes，SHA-256 `9b693235ef7f299b9c68d93fd0e3aa16d4a206bc333cbe004fc841137fcd0e3c`。该证据只证明浏览器保存链路，不是 TikTok 实际下载成功。以下为服务器备份、Release、真实地区/权限/credits 和最终结论。


#### M5 最终能力与调用链

| 能力 | 实际交付 |
|---|---|
| 地区选择 | 默认 US；US/JP/MY/GB 及其他两位代码，前后端校验字母格式并统一大写，不保证供应商支持每一个代码。变更控件不会发请求，点击搜索后携带新 region；实际结果地区保持本次响应值，不随控件后改而误标 |
| 收藏身份 | 仍是全局 video_id，地区/关键词不加入唯一键；跨地区搜索不重复收藏、不改首次 saved_at |
| 下载 | 搜索和收藏卡片均提供下载 MP4；同源 POST → 已知 ID / Store 私有来源 → 权限/有效期 → 公网固定 IP/TLS/CDN/跳转校验 → 临时完整读取与 MP4 校验 → attachment → 浏览器 Blob 保存。下载不写收藏、不创建永久素材，不向浏览器给出 MP4 签名 URL |
| 主动刷新 | 单独点击 → POST refresh-media → 已知原链接/最近搜索 region → TT-06 固定 download_media=false → 身份/权限校验 → 更新私有下载来源。不会自动下载、自动再搜索或批量刷新 |
| 错误表现 | 不允许 403、缺失/不可确认 409、过期/来源拒绝 410、繁忙 429、网络中断 504、错误格式/体积/不完整响应 502；保留打开原视频入口，不将 JSON/HTML/空体保存为 MP4 |
| 封面签名边界 | 最后安全补丁过滤带签名/token/auth 参数或 fragment 的封面，显示原有占位图；无签名封面照常显示。未扩展新封面代理服务。首次 M5 地区请求取得的私有 HAR 仍含旧封面响应，仅私有保留，不纳入 Git；最终 Release 的该响应边界由新增用例验证 |

主要代码为以下最小增量；Quick-A、Quick-B、Listing 业务逻辑没有修改。

| 文件 | M5 职责 |
|---|---|
| `backend/src/aigc_workbench/video_discovery.py` | 地区归一化、私有 VideoMedia、搜索/下载/主动刷新协调 |
| `backend/src/aigc_workbench/video_discovery_provider.py` | region 传递、历史字段提取、TT-06 固定参数与身份校验、签名封面过滤 |
| `backend/src/aigc_workbench/video_discovery_download.py` | 许可、来源/DNS/TLS/跳转、限时/限量、临时文件、内容校验和清理 |
| `backend/src/aigc_workbench/video_discovery_store.py` | 全局身份、私有媒体来源存取、过期状态；不输出来源 URL |
| `backend/src/aigc_workbench/video_discovery_api.py` | region 输入、下载状态输出、两个新增 POST 接口及附件响应 |
| `backend/src/aigc_workbench/persistence.py`、`app.py` | 仅视频 V16 迁移与可注入媒体 Transport 组合 |
| `frontend/src/api/videoDiscovery.ts`、`pages/VideoDiscovery.tsx`、`styles/video-discovery.css` | 地区控件、实际地区标记、两个视图下载、显式刷新、错误/重复点击/取消与 Blob 文件保存 |
| `backend/tests/test_video_discovery_m5.py`、`frontend/src/test/videoDiscoveryM5.test.tsx` | 62 个后端 / 21 个前端新增测试 |
| `backend/tests/fixtures/`、`run_video_discovery_test_server.py` | 历史权限白名单与明确 TEST_ONLY 的 CC0 MP4 / 离线浏览器 Transport，绝不进入生产发布包 |
| 既有后端测试与 `test_video_discovery*.py` | schema 上限断言 15→16、旧迁移模拟与新增响应参数适配；原图片业务行为断言仍执行 |

#### M5 真实请求与下载证据

以下请求均由 MacBook Edge 明确点击发起，经现有 SSH 转发进入 Mac mini；无自动重试/翻页。计时为浏览器 HTTP 耗时，时间为北京时间。

| 请求 | 实际输入 | 结果 | credits |
|---|---|---|---|
| TT-17，16:29:32 | foam cannon / JP / this-week / 单页 | HTTP 200，30 条，约 6.278 秒，跳过/重复均 0；30 条 download_status=restricted | charged=1，remaining=23601 |
| TT-17，16:30:58 | foam cannon / MY / this-week / 单页 | HTTP 200，28 条，约 5.550 秒，跳过/重复均 0；28 条 restricted | charged=1，remaining=23600 |
| TT-06，16:31:50 | video_id 7707214312070204692，服务器已知 MY 原链接；get_transcript=false / trim=false / download_media=false | HTTP 200，约 5.345 秒；刷新后仍 restricted，没有自动下载 | charged=1，remaining=23599 |

**本轮供应商调用共 3 次、消耗合计 3 credits。** 未用余额差额推算其他用户调用；没有 download_media=true，没有 10 credits 媒体持久化请求。实际地区请求在 M5 功能 Release `4813f68` 完成；最终 `cb69974` 只进一步收紧封面签名边界，没有再次付费搜索。

- US/JP/MY/GB/自定义 SG、大小写、空值和非法格式在离线 HTTP/前端测试中验证；生产实际请求为 JP/MY，没有把离线结果当作 US/SG 新付费证据。
- JP 与 MY 共返回 58 个结果位置，按全局 ID 合并为 43 个本轮观察身份，全部被供应商标为不允许下载。下载尝试没有请求这些视频的 CDN 媒体。
- 搜索卡片 `7706854258682940703` 下载返回 HTTP 403 / VIDEO_DOWNLOAD_DENIED；收藏库 `7707214312070204692` 下载也返回 403。两处均显示“此视频未允许下载；仍可打开原视频。”，无 attachment、无 MP4 文件、无下载引起的收藏写入。为检验收藏库入口曾显式收藏 1 条，下载后仍是 1 条，再显式取消恢复原有 0 条；不是自动收藏。
- 本地 TEST_ONLY 页面以注入 Transport 将 CC0 花朵测试文件真正保存为 `/Users/andy/Downloads/tiktok_7708541981353348383.mp4`，18729 bytes，SHA-256 `9b693235ef7f299b9c68d93fd0e3aa16d4a206bc333cbe004fc841137fcd0e3c`。与测试源逐字节一致，下载后经系统 avconvert 解码/转换成功。其 video_id 是测试映射，**文件不是 TikTok 视频**，只证明浏览器保存/文件完整性链路。真实 TikTok 内容、体积及 video_id 对应的成功 MP4 仍未验收。
- 过期、未知许可、下载拒绝、超时、中断、HTML/空体/截断、MD5 不符、过大、DRM、私网 DNS、重绑定防护及跳转边界为离线 Mock/单元证据。真实媒体 CDN 连接与可播放 TikTok MP4 成功下载未验证；没有绕过限制继续尝试。

私有 HAR 的 SHA-256 为 `25d21b2f4d503fbe03f6d286dd9470c11d4baada31cb38c88905b484c3dec3f8`。数值白名单摘要为本地 `real-evidence.json` / 服务器 `shared/m5-real-request-evidence.json`，不含 Key 或 MP4 签名 URL。

#### M5 Mac mini 实际升级、备份与恢复

- 最终 Release：`cb699741d5f66ad8077f8ec2d65437e7c158c0d2`，包 SHA-256 `f0ccc98dffcc81bad5155e870497a2bf81e0d94e4966b38b743ce2de183d1f82`，332843 bytes，70 个 manifest 文件逐文件核验一致。功能提交为 `4813f6838767a7ed56caaec5420c9633a69da2c7`；安全补丁提交为 `cb69974`。均从提交时干净 tracked HEAD 导出构建，未复制开发工作区或测试服务。
- 安装根、私有配置、Key、数据路径、Label、监听及访问不变：`/Users/andy_server/apps/aigc-workbench-video-pilot`；`shared/runtime/f01`；`com.song36.aigc-workbench-video-pilot`；127.0.0.1:8031 / MacBook 127.0.0.1:18031。沿用锁定 arm64/Python 3.12 venv/wheels，pip check 通过，图片真实 AI=false，视频=true，Key 仍为服务端私有 0600。
- V15 备份：`backups/m5-before-4813f68-v15` → `recovery-checks/m5-before-4813f68-v15`；manifest SHA-256 `384ee89e5efa8a23572923df5fcd4d16ddd2daf0f47098a2337e8962134a2514`。停止本实例后 create/verify/restore，原 Release 的 Store 读取恢复副本通过。该快照为 39 视频/0 收藏；原图片实例数据未复制进来。
- V16 增量迁移：首次启动迁移后 39 视频/0 收藏与 V15 所有旧表 rows/hash 完全一致；只新增空媒体表、放宽视频地区 CHECK，没有重置已有库。之后真实搜索更新/增加数据，最终为 70 视频/0 收藏、43 个 restricted 媒体记录，原有 39 个 ID 全保留；27 条旧记录未观察新下载许可，不能据此宣称可下载。
- V16 备份：`backups/m5-verified-v16-20261117` → `recovery-checks/m5-verified-v16-20261117`；manifest SHA-256 `24a40b266a54c95e8448593fd14443063a9d58f7cf212c5e4001f709d2df4e11`。create/verify/restore inventory 全等，最终安全补丁启动后实际 inventory 仍与此备份全等。
- 当前 LaunchAgent running，最终核验 PID 41780，health 200；生产 `/video-discovery` 与收藏视图整页刷新 200，默认 US/空输入、不自动搜索。首页和 Quick-A/Quick-B/Listing 生产页面路由 200，未知/凭证路径 404。
- 原 8030 的 release/current、配置与 LaunchAgent 哈希未变，原 PID 23597；8444 PID 4118/4119 不变。未操作 Ubuntu、系统代理、网络或防火墙。未删除任何既有 releases/backups/业务记录。生产永久 runtime 中没有 MP4，最终私有媒体来源 URL 记录数为 0（本次样本均拒绝下载）。发布包与 stdout/stderr 经真实 Key 比对无命中。

V16 数据不能直接交给只支持 V15 的 `930e17a` 启动。可操作的旧版恢复路径为：停止此 Label，保留当前 V16 runtime；用 `pilot_backup restore` 将 V15 archive 恢复到另一个**全新、不存在**的目录，校验 schema/inventory，按返回的 runtime_root/data_dir/archived_runtime_root 更新私有 pilot.json，再切回保留的 `930e17a` 并启动。已存在的验证副本可只读检查，不覆盖写入。该回滚回到升级前 39 条时间点，M5 新产生的数据仍保存在当前 V16 runtime/backup，不能直接覆盖或静默合并；原 8030/8444 不参与。V16→V16 的代码切换也只控制本 Label，保留数据。

```bash
VIDEO_ROOT=/Users/andy_server/apps/aigc-workbench-video-pilot
"$VIDEO_ROOT/current/backend/.venv/bin/python" -m aigc_workbench.pilot_backup verify \
  --archive "$VIDEO_ROOT/backups/m5-verified-v16-20261117"
# 需要恢复时，使用不存在的 NEW_UNIQUE_NAME；不覆盖 shared/runtime。
"$VIDEO_ROOT/current/backend/.venv/bin/python" -m aigc_workbench.pilot_backup restore \
  --archive "$VIDEO_ROOT/backups/m5-verified-v16-20261117" \
  --destination "$VIDEO_ROOT/recovery-checks/NEW_UNIQUE_NAME"
```

访问方式沿用 M4；当前隧道已可用，重建命令：

```bash
ssh -F /dev/null -N -o ExitOnForwardFailure=yes \
  -L 127.0.0.1:18031:127.0.0.1:8031 andy_server@192.168.112.37
```

#### M5 回归、证据与 Git 收尾

最终后端全量 `629 passed, 1 xfailed in 45.77s`；前端 18 文件 / 147 passed；TypeScript 和生产构建 exit 0，产物 CSS `index-CMsS0Ewg.css`、JS `index-CyvpYOy_.js`。原 strict xfail 仍为 `test_quick_a_context_isolation.py::test_02_strict_no_sibling_requirement_metadata_read`，不是 M5 新失败。没有新增 Quick-A、Quick-B、Listing 回归或真实图片调用。本地真实开发库内容哈希与本轮开始一致，未做破坏性迁移。

本地持久证据为被 Git 忽略的 `.runtime/video-discovery-m5-20261117-cb69974/`（目录 0700，验收日志/HAR 0600）：全量日志、构建/运行摘要、备份/恢复证据、浏览器 HAR、Mock 下载 hash/解码记录及 SHA 清单；含 `isolated-mixed-v16-backup/` 隔离测试归档。服务器 `shared/m5-acceptance-record.json`、`m5-migration-evidence.json`、`m5-v15-backup-evidence.json`、`m5-v16-backup-evidence.json` 和 `m5-real-request-evidence.json` 保留现场证据。原临时目录 `/var/folders/_x/33vhm5cj6nd59yc4fd45qvbm0000gn/T/video-discovery-m5-yk3vjbgv` 保留，本轮 TEST_ONLY 8059 服务已停止，未停止其他本地实例。

**最终状态为 PARTIAL：工程与部署完成，地区真实验收通过，真实下载成功受样本许可限制尚未验证。** 没有指定允许下载的真实样本，不能以 Mock 成功替代 TikTok 下载验收。后续需在明确授权/预算下，对允许下载且媒体可用的视频完成 CDN 实际传输、文件内容/大小/ID 对照与播放验证；不通过修改权限解释或启用昂贵媒体持久化来补证据。

分支仍为 `feat/video-discovery-v01`，无 upstream，origin 未变，未 Push。M5 功能和安全补丁分别已本地提交；最终验收文档另行归档，运行 Release 身份保持 `cb69974`。已跟踪工作区将以文档提交收口；原 `.obsidian/`、`1/`、`deploy/ubuntu/`、`logo.jpg` 全保留，15 个原无关未跟踪文件未删除；`.obsidian/workspace.json` 存在外部内容变化，没有暂存、回退或覆盖。


### M6 — 2026-11-17：Mac mini Video Pilot 局域网直接访问

**最终状态：PASS（局域网部署）。** MacBook `192.168.112.171` 的 en0 通过真实 TCP 和 Edge 浏览器直接访问 Mac mini `192.168.112.37:8031`，页面/资源/收藏只读 API 及应用重启验证通过。本轮没有付费供应商请求、业务数据写入或新业务代码。M5 的 MP4 真实下载限制保留，第二台运营电脑尚未验收。

#### M6 现场基线与实际配置差异

本地起点为 `feat/video-discovery-v01` / `fae67771ebd504b4001e0ebcd4ceee7fbe240222`，tracked worktree 干净，无 upstream，origin 不变。Mac mini 仍为 macOS 26.4.1 / arm64；en0 实际持有 `192.168.112.37/24`、状态 active；MacBook 持有 `192.168.112.171/24`，到服务器的路由为 en0。

修改前 Video Pilot Label 为 `com.song36.aigc-workbench-video-pilot`，PID 41780，监听 127.0.0.1:8031。活动 Release 为 `cb69974`，70 个 manifest 文件哈希全匹配，私有 pilot.json 为 owner-only 0600。V16 数据库 integrity ok、外键错误 0，70 视频、0 收藏、43 媒体记录。MacBook 直接连接 LAN 8031 在变更前实际得到 ConnectionRefusedError。

仅修改服务器 `/Users/andy_server/apps/aigc-workbench-video-pilot/shared/pilot.json` 以下三个字段。原 JSON 由实际文件读取、只更改这三个值后原子替换；不是套模板覆盖其他设置。

| 配置 | 修改前 | 修改后 |
|---|---|---|
| bind_host | `127.0.0.1` | `192.168.112.37` |
| port | `8031` | `8031`（未变） |
| hosts | `127.0.0.1`, `localhost` | 保留原值，增加 `192.168.112.37` |
| networks | `127.0.0.1/32`, `::1/128` | 保留原值，增加 `192.168.112.0/24` |

配置语义已核对 `pilot_server.settings_from_file()`、`pilot_http.pilot_boundary()` 和 app 的 Host/Origin/TCP 对端中间件。没有使用 0.0.0.0，没有取消边界检查或启用转发头信任。图片真实 AI 仍 false，视频搜索仍 true，Key 路径/文件内容/0600 权限和所有数据目录设置未变。实际私有配置 SHA-256 由 `ee9159f24cd3b1fe7b5fcf0152d5c1cee42b7ba592e2ab41e6b8c3e9d1c2fac5` 变为 `216d7b3123707030185089b388edd25855e5a2d0dd7a917da6e8751ee396dc57`。

本轮**没有修改应用源码、LaunchAgent plist、依赖、构建产物或 Release 指向，没有重新构建或产生新 Release**。仓库内仅新增本节验收记录；实际服务继续使用 `releases/cb699741d5f66ad8077f8ec2d65437e7c158c0d2`。

应用防火墙现场读数为 disabled / State=0，block-all disabled、stealth off，均为本轮开始前状态，未作修改。PF 查询返回 `/dev/pf: Permission denied`，没有提权或调整规则。没有新增 Nginx、Cloudflare、全局代理、路由器映射或防火墙设置，也未进行公网开放操作或修改 Ubuntu。这里只确认指定内网地址和可信网段部署，不声称已审计路由器全部既有公网映射。

#### M6 配置备份、数据库保护与服务控制

1. 原配置逐字节备份为服务器 `shared/m6-evidence/pilot.before.json`（0600）；变更前完整快照为该目录的 `server-before.json`，不包含 Key 值。
2. 核验 M5 的 `backups/m5-verified-v16-20261117` 成功，inventory 与本轮当前数据库一致。
3. 只停止 Video Pilot Label，生成新备份 `backups/m6-before-lan-20261117-4ahkzf`；manifest SHA-256 为 `2a492a059d58eb4d0fb1d5911a68c6f1c0a985c61cb2da0fc48f2fbe19b34e17`。已 verify 并恢复到全新目录 `recovery-checks/m6-before-lan-20261117-4ahkzf`，恢复 inventory 与源逐表一致，保留原库和全部历史备份。
4. 应用新配置前用现有解析器和边界构建检查配置，随后只启动本 Label。脚本配置或启动检查失败时会恢复原配置并重新启动原 loopback 服务；本次未触发失败回退，不把“预置回退”说成已实操回滚。
5. LAN 首次启动成功后再次执行本 Label 的受控 restart。最终 PID **76615**、LaunchAgent running，实际监听仅 `192.168.112.37:8031`；服务器 health 200，MacBook 的直接 HTTP 与浏览器刷新也再次成功。
6. 最终 Video Pilot 的全部业务表 inventory 和 SQLite 文件字节 SHA 均与本轮基线一致，仍为 V16 / 70 视频 / 0 收藏 / 43 媒体记录。逐条只读 Store.get() 可读取全部 70 个精确字符串 ID，收藏标记与空收藏关系一致，Service.list_favorites() 为 []。不初始化替代库、不写测试收藏或新搜索结果。

旧服务保护证据：8030 Label running、PID 23597，仍监听 192.168.112.37:8030；其 release/current、配置、V14 数据库全部表/文件 SHA 与变更前一致。8444 legacy Label running、PID 4118/4119，原 LAN/loopback/IPv6 监听不变；该服务使用 JSON/图片文件目录而非检测到的 SQLite，`commerce-image-poc-pilot/data` 中 1,417 个持久业务文件（排除 1 个锁文件）逐文件哈希与基线一致，配置文件也一致。三个 Pilot plist 的哈希全未变。没有只凭端口存活就宣称旧数据完整。

#### M6 MacBook 真实访问与边界验收

| 验收项 | 本轮实际证据 |
|---|---|
| 首页 | MacBook en0 `192.168.112.171` → `http://192.168.112.37:8031/`，真实 HTTP 200，Edge 显示任务中心 |
| 视频直达/刷新 | `/video-discovery` 与 `?view=favorites` 直接访问、整页刷新均 200；搜索控件/默认 US/空关键词和收藏库空态正常 |
| JS/CSS | `index-CyvpYOy_.js`、`index-CMsS0Ewg.css` 从同一 LAN 地址返回 200，字节身份与该 Release 一致，没有资源 404 |
| 同源 API | Edge `/api/tasks`、`/api/video-discovery/favorites` 返回 200；收藏实际为 []，没有伪造非空数据。Network 的 Remote Address 为 `192.168.112.37:8031` |
| 浏览器 HAR | 14 次 GET 全部 200，origin 全为 `http://192.168.112.37:8031`，serverIPAddress 为 192.168.112.37；没有 127.0.0.1:18031/18032、search 或 refresh-media 请求 |
| 非法 Host | MacBook 真实 TCP 请求 Host=untrusted.invalid，HTTP 403 / PILOT_NETWORK_DENIED |
| 非法写 Origin | MacBook 对空关键词请求使用外部 Origin 或 Sec-Fetch-Site=cross-site，HTTP 403 / ORIGIN_DENIED；空关键词确保即使守卫失败也不会变成付费搜索 |
| 正常写入边界 | 同源 Origin 加空关键词得到 422 / INVALID_REQUEST，证明未被错误地按外部 Origin 拒绝；未进入供应商调用 |
| 转发头 | MacBook 携带 X-Forwarded-For 的请求返回 403 / PILOT_PROXY_DENIED，未接受伪造对端 |
| 非允许源地址 | 从 MacBook/Mac mini 的现有 Tailscale 地址绑定源地址探测，真实 TCP 连接超时，未得到应用 HTTP 响应。另用**实际部署配置**执行无 lifespan、无数据库写入的 ASGI 对端探针，10.10.1.2、100.103.244.73、192.168.113.171 均明确 403；192.168.112.171、127.0.0.1 为 200。这是模拟源 IP 的中间件证据，不冒充另一台真实外网电脑 |
| 重启恢复 | 再次重启 Video Pilot 后，MacBook 直接 health 200、收藏视图刷新 200，存储和配置不变 |
| 敏感/未知路径 | MacBook 实测 `/unknown`、`/backend/.env.local`、`/.runtime/f01/workbench.sqlite3` 均 404 |

浏览器 HAR SHA-256 为 `7879976f1d46c407eb6a3e351bfa9971c21ee5dcfe9d23f9b418a1f47459826e`。本轮 0 次供应商请求、0 credits；没有点击搜索或刷新媒体，也未查询供应商余额。

为保持数据库完全不变，现场只读验证的是当前空收藏库；未在生产中制造非空收藏/已收藏标记或搜索结果。收藏标记、隐藏已收藏、跨视图同步和不补发搜索由同版本前端离线测试覆盖；这与真实 LAN 只读验收分别记录，不说成生产非空场景已重新实操。

本轮前端首轮全量为 **146 passed / 1 failed**：`batchGeneration.test.tsx` 的版本冲突/未保存要求用例期望 MY_UNSAVED_REQUIREMENT，读到 SLOT_0。未修改任何代码，随后该文件定向 **11 passed**，全量复测 **18 文件 / 147 passed**。初次失败日志保留，根因未定，不声称修复了该既有问题。后端 Pilot/部署/视频 HTTP 专项 **66 passed in 3.46s**；均在隔离数据中执行。本轮没有重新构建或重跑全部 629 后端测试，M5 全量结果继续作为历史证据。

#### M6 首选地址、SSH 备用与配置回退

首选（同公司 192.168.112.0/24 客户端）：

- 首页：`http://192.168.112.37:8031/`
- 视频模块：`http://192.168.112.37:8031/video-discovery`

旧 SSH 转发目标 127.0.0.1:8031 已不再监听，服务器 connect errno=61（拒绝连接），因此旧 18031 命令不再适用。没有停止原有 18031 SSH 进程。新备用目标必须指向 LAN 监听；为避免与旧本机 18031 端口冲突，推荐使用 18032：

```bash
ssh -F /dev/null -N -o ExitOnForwardFailure=yes \
  -L 127.0.0.1:18032:192.168.112.37:8031 andy_server@192.168.112.37
```

本轮已用此命令实测 `http://127.0.0.1:18032/api/health` 为 200；验证后仅关闭本轮临时备用隧道，18032 当前可供重新启动。局域网直连不依赖它，服务由 Mac mini LaunchAgent 保持运行。需要保留 18031 作为备用本机端口时，应由操作者先结束旧转发，再将命令左端端口改成 18031；右端仍须是 192.168.112.37:8031。

运行配置回退仅限本服务，不回滚或覆盖数据库。在 Mac mini 执行：

```bash
VIDEO_ROOT=/Users/andy_server/apps/aigc-workbench-video-pilot
"$VIDEO_ROOT/current/backend/.venv/bin/python" "$VIDEO_ROOT/current/deploy/pilotctl.py" \
  --root "$VIDEO_ROOT" --label com.song36.aigc-workbench-video-pilot stop
cp -p "$VIDEO_ROOT/shared/m6-evidence/pilot.before.json" "$VIDEO_ROOT/shared/pilot.json"
"$VIDEO_ROOT/current/backend/.venv/bin/python" "$VIDEO_ROOT/current/deploy/pilotctl.py" \
  --root "$VIDEO_ROOT" --label com.song36.aigc-workbench-video-pilot start
```

回退后从服务器检查 `http://127.0.0.1:8031/api/health`，原转发到 loopback 的 SSH 访问方式可恢复。数据库恢复工具只写全新隔离目录，不把它用于覆盖当前 runtime。

#### M6 证据、未完成事项与 Git

本地持久证据目录为被 Git 忽略的 `.runtime/video-discovery-m6-20261117-cb69974/`，包含变更前后快照、MacBook HTTP、HAR、重启/备用隧道、源地址边界探针和真实测试日志。服务器 `shared/m6-evidence/` 保留原配置、配置变更、全量前后基线、fresh backup/恢复及 `acceptance-record.json`。原临时证据目录为 `/var/folders/_x/33vhm5cj6nd59yc4fd45qvbm0000gn/T/video-discovery-m6-4ahkzf_j`，不删历史失败或探测超时记录。

M6 的 MacBook LAN 目标及核心只读/重启验收已完成。未验收第二台运营电脑、未取得非办公实际电脑的 HTTP 403、未读取 PF 规则、未重跑生产非空收藏标记/隐藏场景，也没有操作路由器或承诺已验证断电/退出登录后的无人值守启动。M5 的真实 TikTok MP4 下载仍为 PARTIAL；上述事项没有被 Mock 或服务器本机 curl 冒充为真实客户端证据。

本轮仓库只修改本实施计划，业务/测试/部署源码均无改动。记录以独立 M6 文档提交收口，分支仍为 `feat/video-discovery-v01`，运行 Release 保持 cb69974，无 upstream、无 Push。原 `.obsidian/`、`1/`、`deploy/ubuntu/`、`logo.jpg` 保留；本轮起点的 15 个无关未跟踪文件均存在且哈希一致，真实本地开发数据库也未变。Ubuntu 服务器未连接或修改。
