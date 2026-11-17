# TikTok 视频素材模块 M0 工程审查

审查日期为 2026-11-17，时区为 Asia/Shanghai。审查对象为 `/Users/andy/projects/aigc-workbench` 当前工作区。本文记录本轮观察、工程判断与验证缺口，后续实施建议见 [V0.1 实施计划](VIDEO_DISCOVERY_INTEGRATION_PLAN.md)。

## 1. 结论与依据

**工程适合以独立页面、独立 API 和独立收藏表增加视频素材模块。** React Router、FastAPI composition root、SQLite 事务与迁移、同源生产入口以及完整运行目录备份均已有实现。最小接入集中在应用注册、配置、迁移和生产页面路由。

当前工程具有以下边界。

- `Task.mode`、Task API 校验和 Workspace 均围绕 Quick-A、Quick-B、Listing 组织。视频素材库宜增加顶层导航入口和自己的页面状态。
- 当前仓库尚无 TikTok 搜索、视频收藏表或视频模块凭证接入。PoC 提供字段解析和有限真实请求证据，产品闭环仍需开发。
- Ubuntu 服务器可以通过现有 SSH 只读访问，且供应商域名 DNS、TCP 443、TLS 验证通过。Workbench 尚无运行容器、可用镜像或业务数据库，当前条件支持继续工程准备。
- 后端已有一项严格预期失败，涉及 Quick-A 读取兄弟图位要求元数据。视频模块应使用独立查询路径，回归时单独报告此项。

用户已确认没有独立的视频模块 V0.1 开发计划。可用工程基线为 `I03_DELIVERY_PLAN.md` V0.1，其切片交付、状态分维度、服务器持久化和真实浏览器验收原则可沿用。该文档仍写有 F01/S01 未实施，当前源码已包含三种图片业务、生成和审核实现。本审查以当前代码和本轮测试记录这些能力。新计划的 M1～M4 为本模块实施建议。

## 2. Git 与来源身份

### 2.1 Workbench

| 项目 | 本轮观察 |
|---|---|
| 实际目录 | `/Users/andy/projects/aigc-workbench`，`pwd -P` 一致 |
| Origin | `https://github.com/SONG-36/aigc-workbench.git` |
| 分支 | `feat/listing-v1` |
| HEAD | `4591ece713bf4e5085c98b7108dc740f47d03a92` |
| 最近提交 | `feat(listing): add listing-driven image generation workflow` |
| Upstream | `origin/feat/listing-v1` |
| 本地跟踪引用比较 | `git rev-list --left-right --count HEAD...@{upstream}` 为 `0 0` |
| 远端即时核对 | `git ls-remote --heads origin refs/heads/feat/listing-v1` 返回同一完整 SHA |
| 初始已跟踪修改 / 暂存 | 均为空 |
| 初始未跟踪内容 | `.obsidian/`、`1/`、`deploy/ubuntu/`、`logo.jpg` |
| 目录约束 | 未发现适用于这两个项目的 `AGENTS.md` |

`deploy/ubuntu/` 的四个文件全部尚未跟踪。`deploy/build_release.py:22` 从 HEAD 执行 `git archive`，其工作区检查排除未跟踪文件。因此直接打包当前 HEAD 会遗漏这套 Ubuntu 文件，发布时须先明确纳入哪个可追溯提交。

现有 `refs/deploy/ubuntu-20261112-v2` 指向 `bfc47b51e732c47cc86b019169c41cc2976b1652`。它与本次功能分支 HEAD 身份不同，服务器现存 release 同样使用该旧 SHA。

### 2.2 相邻 PoC

`/Users/andy/projects/tiktok-script-discovery-poc` 当前为 `main`、无提交、未配置 remote，代码、报告和脱敏证据均为未跟踪文件。来源只能绑定本地文件、Run ID 与哈希。只读检查覆盖 P01/P02 脚本、测试、报告、脱敏验证记录及核验所需的既有输出。

## 3. 前端最小接入位置

| 实际位置 | 当前实现 | 接入判断与回归点 |
|---|---|---|
| `frontend/src/main.tsx:7` | StrictMode + BrowserRouter，加载统一样式 | 保持现有入口，搜索由提交动作触发，避免页面挂载副作用重复调用 |
| `frontend/src/App.tsx:7` | 顶栏导航、`/`、`/workspace/new`、`/workspace/:taskId` 与未知页 | 在此增加“视频素材”导航和显式页面路由，建议 `/video-discovery` |
| `frontend/src/pages/TaskCenter.tsx:59` | 图片制作任务列表和三种新建按钮 | 视频收藏库使用自己的页面数据 |
| `frontend/src/pages/Workspace.tsx:19` | 任务恢复、图位、生成、Listing、审核组合 | 新页面直接置于现有 App main 区域 |
| `frontend/src/components/WorkspaceShell.tsx:6` | 图片 Task 模式选择与工作台布局 | 其 mode 契约仅含三种图片业务 |
| `frontend/src/components/StudioSidebar.tsx:7` | 单个 Task 的图位导航 | 顶层入口使用 App 导航 |
| `frontend/src/api/tasks.ts:8` | `request()` 处理 `/api`、错误 envelope、204 和结果未知 | 新 API 文件可直接导入该函数，单独校验视频响应。当前 helper 已支持 AbortSignal |
| `frontend/src/types.ts:44`、`api/tasks.ts:28` | Task 类型与 decoder 严格限制三种 mode | 视频响应类型放在独立 API 文件即可 |
| `frontend/vite.config.ts:5` | 开发与 preview 将 `/api` 转发至 8022 或 `AIGC_API_TARGET` | 新 `/api/video-discovery/*` 复用代理 |
| `frontend/src/styles.css:1` | tokens/base/shell/业务样式依次导入 | 新页面可直接导入自己的 CSS |
| `frontend/src/styles/tokens.css:1`、`styles/base.css:1` | 颜色、字体、间距、按钮、状态、焦点和减少动画支持 | 沿用这些基础样式，新增页面布局使用模块 class 前缀 |
| `frontend/src/styles/shell.css:1` | 顶栏、main、三栏工作台与断点 | 第四个导航入口需要检查窄屏宽度。按实测结果定点调整顶栏 |

建议单个页面包含搜索表单、搜索结果、收藏库两个视图及视频卡片。页内组件可留在该文件，随实际复杂度再拆分。首版展示原链接、作者、发布时间、互动计数和采集时间，使用收藏按钮及已收藏标记。隐藏已收藏应根据当前收藏集合即时过滤，切换开关使用已有结果，取消收藏后同步恢复对应结果。

卡片封面、标题、时长在真实 P01 body 中都有字段，但尚无产品解析和浏览器显示验证。若采用封面，需要缺图占位、加载失败处理和可访问性验证。外链使用经过验证的 HTTPS TikTok 原链接。计数 0 与缺失值、采集时间与发布时间应分别显示。

### 3.1 生产刷新缺口

`backend/src/aigc_workbench/pilot_http.py:42` 仅注册 `/`、`/workspace/{task_id}` 和静态 `/assets`。新增 React 路由还须在此注册相同的显式页面路径，否则生产直接打开或刷新会得到 404。当前代码限制了任意路径和私有文件访问，新增路由后需继续测试未知页与敏感路径。

## 4. 后端、配置、凭证与存储

### 4.1 FastAPI 组成与调用边界

`app.py:31` 的 `create_app()` 创建 Settings、SQLiteTaskStore 和 LocalImageFiles，lifespan 初始化数据库、文件目录、TaskService 和 GenerationApplication。`app.py:115` 注册现有 `api.py` 的 `/api` router，Pilot 模式随后附加生产前端。

现有 `api.py:17` 为 Task/Slot/Generation 路由，错误 envelope 为 `{"error":{"code":...,"message":...}}`。新增 `video_discovery_api.py` 可注册独立 router，服务由 composition root 注入 `app.state`，同步供应商请求可沿用 `api.py` 已使用的 `run_in_threadpool` 方式，收藏数据库事务应在网络等待之外执行。

`app.py:58` 有本机开发访问限制，Pilot 有 Host、对端网段、Origin 和转发头校验，所有新 router 会经过同一中间件。`pilot_http.py:1` 明确当前没有用户认证。收藏归属需确认，实施草案暂按公司内部共享收藏库设计。

### 4.2 配置和凭证缺口

| 实际位置 | 已实现事实 | 待实施内容 |
|---|---|---|
| `config.py:83` | Settings 包含数据目录、AI 开关、Pilot 网络和运行路径 | 视频搜索独立启用开关、私有凭证文件路径等必要设置 |
| `config.py:24` | `load_provider_credentials()` 只接受 OPENAI / DASHSCOPE 名称，文件行也仅允许两者 | 当前加入 `SCRAPECREATORS_API_KEY` 会被拒绝，需要兼容扩展 |
| `config.py:38` | 凭证文件禁止符号链接，要求当前 UID、0600、常规小文件 | 保留这些校验，新增视频供应商私有路径 |
| `pilot_server.py:21` | JSON 字段有严格白名单 | 视频配置必须加入解析白名单并映射到 Settings |
| `pilot_server.py:24` | `enable_real_ai` 控制图片真实执行，关闭时清除私有 AI Key 路径 | 视频搜索应具备自己的启用与凭证读取路径 |
| `deploy/ubuntu/compose.yaml:31` | 只读挂载 `shared/provider.env` | 独立视频凭证文件需有明确挂载与 UID/权限契约 |

本轮未打开任何 `.env` 或 `.env.local`，服务器 provider.env 只检查文件元数据。现有文件存在无法证明已配置 Scrape Creators Key。PoC 仅从进程环境读取 `SCRAPECREATORS_API_KEY`，其脚本未接入 Workbench 的凭证安全读取机制。

供应商适配宜继续使用 Python 标准库 HTTP 能力，当前 runtime lock 没有 requests/httpx 客户端依赖。固定供应商 endpoint、输入校验、有限超时、响应大小边界、协议错误归一化和日志脱敏需要产品实现。P01 的 90 秒为当次脚本设置，产品超时仍需与 UI 和关闭服务时限协调。

### 4.3 SQLite 与初始化

- `config.py:105` 将主库定位到 `data_dir/workbench.sqlite3`，开发默认目录为仓库 `.runtime/f01`。
- `persistence.py:242` 仅通过显式初始化入口建库，事务内逐级迁移，目前接受版本 0～14，并升级至 V14。`connection()` 使用 `mode=rw`、5 秒等待、外键和显式事务，写事务使用 `BEGIN IMMEDIATE`。
- 图片 Task、Asset、Slot、生成、Run、Review、Listing 已共用该库。视频采用独立表和 store，复用连接边界可获得同一备份覆盖。增量迁移建议采用下一版本 V15，执行前重新核对当时 HEAD 的 schema 版本。
- `pilot_http.py:24` 要求已有数据库和独立前端产物。`pilot_server` 普通启动不能完成首次空库引导。Ubuntu README 要求同 UID、同 runtime mount 的一次性容器初始化。当前服务器尚缺这一步。
- `file_storage.py:15` 仅接受 PNG/JPEG/WebP 静态图片。收藏元数据可存 SQLite，首版无需增加媒体文件持久化。

### 4.4 备份恢复

`pilot_backup.py:105` 检查执行锁，冻结数据库写入，复制整个 runtime 的常规文件并使用 SQLite backup API。`inventory():40` 动态枚举所有业务表，对内容、行数、完整性和外键进行校验，同时有图片、Snapshot、Run、Review 语义核验。`restore():173` 只写新目录，随后比对 inventory。

将新表置于现有数据库，便可利用通用表 inventory 和 SQLite backup 覆盖视频数据。M4 需加入含收藏数据的隔离恢复回归，验证 ID、已收藏标记和取消收藏结果。当前脚本尚无视频字段的专用语义检查。

`deploy/pilotctl.py` 是 launchd 控制工具。Ubuntu 使用 Compose 控制该应用和 `pilot_backup` 模块，补充对应命令与挂载路径说明即可。数据库从 V14 升级后，旧版初始化器会拒绝未知版本，回滚必须评估代码与 schema 配套关系及迁移后的新增数据。

## 5. Ubuntu 实际接入核查

### 5.1 本轮现场观察

2026-11-17 13:46～13:48（上海时间）使用 BatchMode、已知主机校验，通过 `xliadmin@192.168.112.161` 只读 SSH 核查。

| 条件 | 现场结果 |
|---|---|
| OS / 架构 / 用户 | Ubuntu 26.04.1 LTS，Linux x86_64，UID/GID 1000 |
| Docker / Compose | 29.9.3 / v5.7.0，当前用户可执行查询，Docker 开机启用 |
| 资源 | 根文件系统可用约 271.9 GiB，MemAvailable 约 12.9 GiB |
| 安装根目录 | `/home/xliadmin/apps/aigc-workbench`，0700，UID/GID 1000，非符号链接 |
| 配置与私有文件 | compose.yaml、`.env`、pilot.json、provider.env 存在且 0600，UID/GID 1000。两个 env 文件只查看元数据 |
| 服务器 Compose | SHA-256 `a69b4e6e89c663b2c4bf3128bb6858cfaf44667b98b64761b6ff7fa3d083501b`，与当前本地 Ubuntu compose.yaml 一致 |
| 已上传 release | `bfc47b51e732c47cc86b019169c41cc2976b1652`，release.json 的 66 个文件哈希全部匹配 |
| Workbench 服务 | docker ps 无对应运行容器，docker image ls 无对应镜像，8030 无监听，`current` 不存在 |
| 数据库 | `shared/runtime/f01/workbench.sqlite3` 不存在 |
| 服务端配置 | bind `192.168.112.161:8030`，允许内部 `192.168.112.0/24` 与 loopback，`enable_real_ai=false` |
| 容器路径 | runtime `/srv/aigc/runtime`，data `/srv/aigc/runtime/f01`，前端 `/app/frontend/dist` |
| 既有服务 | Nginx 8080 返回 HTTP 200。另有文件服务和 Temu 服务运行 |
| 供应商网络 | `api.scrapecreators.com` DNS、直接 TCP 443、CA 验证的 TLSv1.3 握手成功，无 HTTP API 请求 |

`.runtime/ubuntu-20261112/audit-result.json` 历史记录显示部署在构建镜像时由用户暂停，数据库和服务均未创建。本轮现场状态与该记录的这些部分一致。历史 OpenAI 网络超时仅属于当时供应商和网络条件，本轮 Scrape Creators 网络检查有独立记录。

### 5.2 工程判断与仍需验证的条件

当前 Ubuntu 方案使用单容器、host network、显式 LAN bind、只读 rootfs、可写完整 runtime bind mount 和 JSON 日志限额，能够承载现有 FastAPI + 前端同源结构。现有 Nginx 服务继续按当前端口运行。若未来接入其反向代理，需先处理当前应用拒绝 Forwarded / X-Forwarded-* 的协议约束。

待验证的实际条件包括新版本 release 与镜像、首次数据库初始化、视频凭证配置、容器内 TLS/HTTP 出站、客户端对 TikTok 原链接与封面的访问、浏览器同源操作、完整运行目录备份与恢复。宿主机 TLS 成功只覆盖本轮宿主机握手检查。

`deploy/README.md` 的目标 `192.168.112.37`、Mac mini launchd、GUI 会话和 SSH 转发属于另一套部署记录。本模块的部署准备依据应使用已核查的 Ubuntu 地址、目录、UID 和 Compose。

## 6. P01/P02 能力证据

| 能力 | 本轮检查到的证据 | 可支持的结论 |
|---|---|---|
| TT-17 关键词请求 | `scripts/p01_keyword_search.py:239`。Run `P01_20261116T082356_586962Z` 的脱敏 request/transport/verification | 2026-11-16 对 foam cannon、US、this-week 的一次请求返回 HTTP 200、success=true、19 条视频 |
| 视频字段归一化 | P01 `video_row():71`、`integer():38`、`observed_url():55` 与测试 | ID 按字符串，0 值有效，缺失单列，时间由 create_time 转换，实际链接去查询参数 |
| 原始证据完整性 | 本轮重算 P01 body SHA-256 为 `d8cbfba0a80115451f841bab92ff823754110057fcae0da66508152d7e9a874d`，18 项测试中的 source_rows 核对真实 19 行 | 本地原始数据仍能支持已记录的字段对照 |
| 可选卡片字段 | 本轮只读遍历 P01 body，desc、video.cover.url_list、video.duration、video.origin_cover.url_list 均为 19/19 非空 | 字段在样本中存在，封面访问和时长单位仍待产品验证 |
| TT-06 详情对照 | `scripts/p02_video_review.py:180`。Run `P02_20261116T083855_376704Z`，5 份 body 哈希与 verification 一致 | 5 次抽样返回同一视频，ID/发布时间一致，播放等指标存在变化 |
| 人工审核 | 当前 review.csv 19 行，SHA 与 P02 verification 一致，全部未审核 | 原链接播放、商品相关性和运营价值尚无人工验收结果 |
| 离线工程边界 | `tests/test_p01.py` 8 项、`tests/test_p02.py` 10 项，本轮 18 项通过 | 缺凭证、重复批次、错误协议、审核字段与分母等确定性逻辑可作为后续测试参考 |

本轮未发出 TT-17、TT-06、TT-07 请求。P01/P02 报告中的 1 credit 和 5 credits 为历史响应报告值，尚无独立账单差验证。PoC 中的固定查询、19 行断言、全局一次性 marker 和 P02 五次抽样是实验控制，产品需要适合重复人工搜索的执行方式。

可按来源复用字段校验、链接清理、原始数据与人工审核分离、请求错误处理和相关测试用例。首版搜索采用 TT-17 已观察的响应结构，TT-06 可作为后续研究证据。分页、任意筛选值、供应商长期稳定性、封面有效期、视频播放、市场归属、脚本分析和转化价值均缺乏本轮验证。`region=US` 在现有报告中解释为代理国家，UI 应准确展示其含义。`this-week` 周界语义同样待核实。

## 7. 本轮测试记录

复用现有依赖，未安装软件。Python 禁止字节码和 pytest cache，临时数据与日志写入仓库外的 `$AUDIT_TMP`。后端命令移除 OPENAI、DASHSCOPE、Scrape Creators Key 环境变量，PoC 命令移除 Scrape Creators Key。后端 conftest 自带真实连接拦截，前端使用现有 fetch mocks，PoC 测试使用 mock transport 和临时目录。

| 检查 | 实际命令概要 | 真实结果 |
|---|---|---|
| 后端全量离线回归 | backend 下 `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src .venv/bin/python -m pytest -p no:cacheprovider --basetemp="$AUDIT_TMP/pytest"` | **470 passed, 1 xfailed，43.20s，退出 0** |
| 前端全量离线回归 | frontend 下 `npm test -- --cache=false --configLoader runner --fsModuleCachePath "$AUDIT_TMP/vitest-cache"` | **15 files / 105 tests passed，6.52s，退出 0** |
| TypeScript | frontend 下 `npm run typecheck` | **通过，退出 0** |
| 相邻 PoC 离线回归 | PoC 下 `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v` | **18 tests，OK，0.113s，退出 0** |
| Git 空白检查 | `git diff --check` 与 `git diff --cached --check` | **通过**。新增文档另做逐文件空白检查 |

执行环境为 Python 3.12.13、Node v26.4.0、npm 11.17.0。后端 xfail 位于 `backend/tests/test_quick_a_context_isolation.py:309`，用例 `test_02_strict_no_sibling_requirement_metadata_read` 为 strict xfail，已记录 TaskService.get_draft 加载兄弟图位元数据的已知缺口。

上述测试覆盖现有产品回归，视频模块仍处于计划阶段。生产构建、真实浏览器交互、新表迁移与收藏恢复、新供应商认证请求均尚未执行。

本机临时证据目录为 `/var/folders/_x/33vhm5cj6nd59yc4fd45qvbm0000gn/T/video-discovery-m0-9bnoz9as`，包含 backend-tests.log、frontend-tests.log、typecheck.log、poc-tests.log、poc-evidence-check.log、ubuntu-readonly.log、ubuntu-conditions.log 和文件完整性核对记录。此目录属于本次本地临时证据，测试结果正文已保存在本文。

## 8. 主要回归风险与实施约束

| 风险 | 实际依据 | 实施验证 |
|---|---|---|
| 本地可用而生产刷新 404 | Pilot 显式注册页面路径 | 为新增页面测试直接 GET 和刷新，验证未知路径和私有路径 |
| 搜索被 AI 关闭连带关闭或凭证加载失败 | 现有 AI 总开关和两供应商白名单 | 独立视频开关、私有文件读取，覆盖 AI 关闭而搜索开启组合 |
| 当前库迁移与旧 release 不兼容 | 当前 V14，旧部署记录 V9。版本白名单严格 | 新库与旧版本升级测试，含旧 Task/Slot/Listing/Review 的保留校验 |
| SQLite 写锁影响图片操作 | 单库 BEGIN IMMEDIATE | 请求期间释放数据库连接，短事务、并发收藏唯一约束与错误反馈 |
| 重复请求与迟到结果 | React StrictMode、并发搜索、网络结果未知 | 人工提交、提交中锁定、取消/序号隔离，查询收藏状态后恢复 UI |
| 收藏标记和隐藏列表失配 | 两个页面视图共享同一收藏事实 | 服务端按 video_id 关联，成功响应后同步，失败/未知时重新读取 |
| 视频字段显示错误 | 长 ID、缺字段、零计数、时间和代理地区语义 | 字符串 ID、nullable 字段、字段来源说明、真实样本对照 |
| 多人收藏归属不清 | Pilot 当前没有账号 | 开发前明确共享收藏语义及取消收藏权限 |
| 发布包遗漏 Ubuntu 配置 | 文件未跟踪，builder 只打包 HEAD | 可追溯 source/release/镜像身份检查 |
| 收藏备份缺失或恢复误覆盖 | 当前备份尚无视频专项测试 | 同库增量表，隔离恢复，保留当前运行目录 |

最小修改文件清单与 M1～M4 验收详见计划第 4、5 节。

## 9. 本轮修改与终态核对

本轮交付新增本文和 `VIDEO_DISCOVERY_INTEGRATION_PLAN.md`。审查基线包含已跟踪文件及原有 15 个未跟踪文件，共 205 个。终态核对有 204 个文件的 SHA-256/符号链接记录与基线一致，全部已跟踪文件均在其中。原有未跟踪文件 `.obsidian/workspace.json` 的内容哈希在审查期间变化，来源尚未核实，本轮工具操作未写入该文件，该差异原样保留。相邻 PoC 的 63 个非 Git、非字节码文件，包括既有输出和私有配置文件的内容哈希，全部与基线一致。哈希核对未输出密钥内容。

结束时分支、HEAD、index 和远端关系与第 2 节一致。新增的两份文档处于未跟踪状态。原有 `.obsidian/`、`1/`、`deploy/ubuntu/`、`logo.jpg` 仍在。没有执行分支切换、重置、暂存、提交、部署或 Push。
