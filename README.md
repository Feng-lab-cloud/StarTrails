# 星轨 · 个人数据助手

> 同一条记录，贯通学习成绩、云端资料、人际网络、每日日程与日月复盘。

**首次使用请本人注册。** 每个本机数据库只允许一个账号，先完成注册，再用刚设置的密码登录。首次注册的账号可访问这份数据库中已有的记录。用户名支持 2–32 位汉字、英文字母、数字、点、下划线和短横线。密码为 8–128 个字符，请妥善保存，当前没有云端找回功能。

打开星轨后，加载页会显示连接本机、确认登录状态、准备页面三个阶段。登录后从侧边栏底部的退出图标注销，手机上先点「更多」。同一浏览器的其他星轨标签页会同步退出。会话最长有效 12 小时，关闭页面不会立即注销。共用电脑时请主动退出并保护好系统账户。

[加载页](qa/results-auth/loading-1440.png) · [本机注册](qa/results-auth/register-390.png) · [登录页](qa/results-auth/login-1440.png)

加载时，星点沿弧线汇入银蓝星徽。进度条显示已完成的阶段数，若连接失败可以重试。右上角可暂停动效，页面也会遵循系统的减少动态效果设置。

登录后进入**个人数据控制台**。左侧导航打开成绩、资料、联系人、日历与复盘，主区集中展示数据卡片、今日安排与待办。右上角的「观星」可以隐藏工作界面，单独欣赏星空和流星。

![使用临时数据演示的星轨控制台](qa/results-auth/console.png)

[查看手机布局](qa/results-materials/overview-390.png) · [查看日历](qa/results-materials/calendar-1440.png) · [查看观星模式](qa/results-console/observatory-1440.png)

**v0.4.0** 以本机记录为基础。从学业页面上传错题、安排复习、选择同行人。完成后填入实际分钟，日报和月报都能回到同一条日程。可选用 WebDAV 同步资料、用 AI 解读所选统计，或给 MCP 客户端授予分类权限。

- 默认技术栈：React + Vite（前端）→ FastAPI（后端）→ SQLite（单文件，默认 `data/startrail.db`）
- 启动器只监听 `127.0.0.1`。配置 WebDAV 后，登记或重试会上传文件原件并回读校验。AI 解读先预览再确认，连通性测试单独发送 `ping`。获授权的 MCP 客户端可读取对应类别的数据。
- **从旧版升级前**请确保能重新输入密码和密钥。升级会清除旧版连接表中的明文凭据和相关待发送预览，原有副本或备份仍需单独保护。新凭据依赖 Windows 凭据管理器；其适配层已用一个随机 Startrail 测试目标和虚构值实测（见 [t6 复核记录](qa/review-v040-t6.md)），不代表真实账户验证。
- **备份必须成对保留**：JSON 含个人记录和私密备注，文件原件需另存 `data/blobs/`，二者需配套保留、缺一不可。请先备份现有记录，再在新的空数据目录恢复并复制原件，逐版本下载核对后保留原库至确认无误。
- 示例数据均为虚构，只用于演示。顶栏可切换「我的数据 / 虚构示例」，进入工作区后示例会显示单独标记。

---

## 一、快速开始

### 环境

| 组件 | 要求 | 本机验证 |
|---|---|---|
| Python | 3.11+ | 3.12.10 |
| Node.js / npm | Node 20.19+ 或 22.12+ | Node 24.21.0 / npm 11.19.0 |

Windows 凭据管理器写入依赖 `pywin32`（`backend/requirements.txt` 已按 `win32` 条件声明）；本机已验证可导入 `win32cred` 并完成适配层读写。

### 三步启动

```powershell
# 在仓库根目录（本文件所在目录）
python -m pip install -r backend\requirements.txt
cd frontend; npm install; npm run build; cd ..
python start.py
```

`start.py` 会启动后端并托管 `frontend/dist`，自动打开 <http://127.0.0.1:8000>。

```powershell
python start.py --port 8765          # 换端口
python start.py --no-browser         # 不自动开浏览器
python start.py --data-dir D:\my-data
```

- `STARTRAIL_DATA_DIR`：数据目录（默认 `./data`，首次启动自动建库）
- `STARTRAIL_PORT`：端口（默认 8000）
- [本机 OpenAPI 接口定义](http://127.0.0.1:8000/openapi.json)　｜　健康检查 `GET /api/health`

旧版服务需要重启并刷新浏览器。新版启动时自动增加账号表和会话表，保留原有业务数据。登录后可在顶栏切到「虚构示例」，或前往「设置」载入示例数据，会载入 **7 条成绩、6 条日程、3 位联系人**（16 条记录）。「我的数据 / 虚构示例」两种作用域互不混淆。

### Windows 双击启动

已构建的本机版可直接双击仓库根目录的 `启动星轨.cmd`。脚本先用 `cd /d "%~dp0"` 把工作目录固定为脚本所在目录，再调用 `python start.py`，所以从资源管理器、其他当前目录或快捷方式启动都可以；默认会打开 <http://127.0.0.1:8000>。

- 脚本把收到的参数原样传给 `start.py`，例如 `启动星轨.cmd --no-browser --data-dir D:\my-data --port 8765`（`--no-browser`、`--data-dir`、`--port` 等都可透传；路径有空格时请用引号括起来）。
- 找不到 `start.py` / 前端构建 / PATH 里的 `python`，或 `start.py` 以非零退出码结束时，窗口会停留并显示错误与退出码，不会闪退。请按提示修复后再双击。
- 双击入口使用系统 PATH 中的 `python`（本机为 `C:\Users\Bill\AppData\Local\Programs\Python\Python312\python.exe`）。若 `where python` 找不到，请按上面的环境步骤安装 Python 3.11+ 并勾选 Add python.exe to PATH。
- 退出正在运行的星轨：在控制台窗口按 Ctrl+C，然后关闭窗口。

### 开发模式

```powershell
# 终端 1：后端（带热重载）
python -m uvicorn app.main:app --app-dir backend --port 8000 --reload

# 终端 2：前端（Vite 5173，/api 自动代理到 8000）
cd frontend; npm run dev
```

### 测试

```powershell
# 1) 后端自动化测试（独立临时 SQLite；默认模拟凭据库，含 1 条真实 win32cred 回归）
python -m pytest -q backend\tests
# 登录、注册、加载进度、退出、权限与多尺寸页面检查（需 Playwright、Pillow 和 Chrome）
python -X utf8 qa\auth_check.py
# 控制台界面与导航复测（独立临时库 + 无头 Chrome；先构建前端）：
python -X utf8 qa\console_check.py

# 登录后侧边栏与移动导航复测
python -X utf8 qa\sidebar_check.py
```

以下保留 v0.4 初版的验收命令。旧脚本中直接请求业务接口或打开控制台的步骤未接入登录，当前版本请使用上面的测试。

```powershell
# 历史验收环境
python -m pip install playwright reportlab
python qa\audit.py rerun
python qa\journey.py rerun-flow
python qa\browser_audit.py rerun-ui

# 2) 浏览器 UI 冒烟（可选：先 pip install playwright；需要本机 Chrome）
python tools\ui_smoke.py http://127.0.0.1:8000
#   验证 10 个路由渲染文案、1440px + 390px 无横向溢出、减少动效开关、0 console/page error
#   set STARTRAIL_UI_SHOTS=<目录> 可保存每页 full-page 截图
#   set STARTRAIL_CHROME=<chrome.exe 路径> 可指定浏览器

# 3) 快速手工冒烟脚本（打印一条贯穿链路的读数，可选）
python tools\smoke_t2.py

# 4) t6 独立复核（真实凭据管理器随机测试目标、启动入口、断言与结果）
python qa\credential_vault_check.py
python qa\t6_startup_check.py
python qa\t6_review_check.py

# 5) t7 交付入口 + MCP 示例配置（其他目录 cmd 无头启动、临时库 stdio 握手/列工具/调用）
python qa\t7_delivery_check.py
```

> `tools/ui_smoke.py` 依赖 `playwright`（`python -m pip install playwright`），
> 不装也不影响应用本身与后端测试。默认用 `C:\Program Files\Google\Chrome\Application\chrome.exe`。

---

## 二、功能地图

| 路由 | 页面 | 你能做什么 |
|---|---|---|
| `#/atlas` | 星空观景入口 | 直接打开全屏观星；兼容旧书签，工作入口现在位于左侧控制台导航 |
| `#/today` | 今日总览 | 汇总四类记录，查看今日投入、下一步、逾期提示、待跟进联系人和最近成绩 |
| `#/grades` | 学业星轨 | 成绩录入/改/删、**CSV 导入（预览 → 去重 → 确认）**、得分率趋势、目标得分率与差距、关联投入时长 |
| `#/calendar` | 日历与节奏 | 月历、新建/编辑/删除日程、**完成并记实际时长**、改期（同一条记录换日期）、月统计 |
| `#/people` | 人际关系 | 联系人、关系标签、关系图（显式关系 + 共同日程虚线）、下次跟进、关系增删 |
| `#/settings` | 设置 | 时区、减少动效、测试时钟、示例数据、备份导出/列表/恢复、清空、关于 |
| `#/search?q=…` | 全局检索 | 跨成绩 / 日程 / 联系人一个输入框搜索，结果带类型、编号、摘要 |
| `#/files` | 资料库 | 资料记录 F-0001、上传/新版本、WebDAV 同步状态、校验下载、关联日程/联系人 |
| `#/reviews` | 日月复盘 | 日报/月报快照与来源、手写、版本、建议 → 创建待办 |
| `#/ai` | 云端 AI | 配置（密钥只显示状态）、字段清单预览、逐字段确认后外发、外发记录 |
| `#/mcp` | MCP 授权 | 客户端令牌与分类授权、只读工具、待确认写入候选、审计 |

### 学业 · 成绩与趋势

- 得分率 = `score / full_score * 100`（两位小数）；`status='absent'` 的**缺考不参与得分率、平均分与趋势**。
- 趋势按科目/学期查看：每个考试日一个点（同日多次取平均），鼠标悬停有 **相对上一点 ±百分点**。
- 目标：按「科目 + 学期」保存目标得分率（0–100）；概览返回 `gap_to_goal_pp`（>0 或 <0 都直说）。
- 学期由考试日期推导：9–1 月 = 当年 `YYYY-YYYY 学年 秋季学期`，2–8 月 = 春季学期。
- **关联投入**：给成绩挂上复习/考试日程；完成日程后的实际分钟数反哺该成绩的「投入」视图；
  在成绩详情里能看关联日程、在日历日程里能看关联成绩（同一 `grade` 链接的两个方向）。
- CSV 导入：`POST /api/grades/import/preview` 只解析不改数据 → 返回 `rows[]` + `summary`
  (`total / valid / invalid / duplicate / importable`)；重复判定（同科目+同考试名+同日期）
  在预览里标出；确认 `POST /api/grades/import/commit` 才入库，导入结果 `skipped_duplicates`。
  支持列名：日期/科目/考试/得分/满分/备注（也认常见英文表头）；全角标点、空行可容错。
- 全部分数合法性校验：0≤score≤full_score>0；错误返回 `{"error":{code,message}}`，不破坏当前数据。

### 日程 · 日历与节奏

- 事件字段：`title, date, start_time, end_time, planned_minutes, actual_minutes, status,
  subject, tags, note, completed_at`。
- `planned_minutes` 自动由起止时间推导（**19:00–19:45 → 45 分钟**，含 `--` 与 `:` 两种写法）；
  也可手填 minutes。
- **完成并记实际时长**：`POST /api/events/{id}/complete` 传 `actual_minutes`
  只改 `actual_minutes/status/completed_at`，**不改 planned_minutes**（B05：计划 45 实际 40 都保留）。
  之后可重新编辑实际分钟。
- **改期**：`POST /api/events/{id}/reschedule` → `{event, moved_from, moved_to, kept_status, kept_actual_minutes}`：
  同一条记录 id 不变、`links`/`status`/`actual_minutes` 全保留，只换日期时间并重算月份统计（B02：跨月同一条）。
- 月视图 `GET /api/calendar/month?year&month`：`days[]`（有行程、完成数、actual 合计）与 `events[]`；
  月摘要 `total/done/planned_minutes/actual_minutes`。
- 关联字段有 `grade_id`、`attendee_ids[]` 和 `material_ids[]`，分别指向成绩、同行人和资料。跨示例关联或引用无效记录时，整次操作取消。
- 组合筛选：`GET /api/events?subject=&from=&to=&status=&scope=`。

### 人际关系

- 联系人：`name, relation, relations[], next_follow_up, contact, private_note, tags`。
- **多对多**：`POST /api/people/link {a_id,b_id,kind:'peer'|'related',label}` 建显式关系；
  `DELETE /api/people/links/{link_id}` 删除。`POST /api/people/{pid}/follow-up` 快速设下次跟进。
- `GET /api/people/graph`：节点（带 relation/relations）+ 边：
  - `kind='peer'` 显式关系（实线，带 label）；
  - `kind='shared_event'` **共同日程自动推导**（虚线，weight=共同事件数）。
- 选中一人后只显示与这个人直接相关的连线，每组最多四位，点击「换一组关系」切换。两人既有显式关系又有共同日程时，图上合并成一条实线，顶部的关系总数仍计两条。
- 关系图和列表都读取实时 `links` 表。删除联系人或事件时会清理相关连线。
- 列表 `only_due=true` 只看已到期待跟进；`GET /api/people/{pid}` 给详情与参与过的日程时间线。
- 关系/联系人/日程/成绩 count 都可 `scope=real|sample`。

### 控制台、四类汇总与观星

登录验证通过后即可进入[个人数据控制台](qa/results-auth/console.png)。桌面左侧导航可拖动调整宽度、收起或展开，手机上点「更多」打开导航。顶部可切换数据范围、打开全局检索或进入观星。首页的[四类汇总、今日进度和下一项安排](qa/results-console/overview-real-1440x960.png)与各业务模块共用同一批记录。

| 左侧分组 | 入口与关联 |
| --- | --- |
| 今日 | 今日总览、日历与节奏；查看日程、日月复盘和下一步行动 |
| 学业成长 | 学习成绩、云资料库；成绩可挂复习日程，资料可关联日程或人物 |
| 关系网络 | 人际关系；显式关系与共同日程共同构成关系图 |
| 智能与设置 | 日月复盘、AI 助手、全局检索、MCP 授权、系统设置 |

控制台共用顶栏检索与数据范围。示例范围内的资料、复盘、AI、MCP 会提示切回个人范围；首次使用「我的数据」时显示空状态引导，不伪造个人记录。

`GET /api/atlas?scope=real&focus=E-0001` 继续作为首页汇总接口，返回当前范围内的计数、近期记录摘要和关联。`focus` 可省略，每种记录通常最多取 8 项，聚焦时优先显示最多 24 个直接邻居。旧的全景节点交互已由控制台导航取代。

### 今日总览与观星

- `GET /api/today?date=YYYY-MM-DD&scope=` 是聚合视图：`date/weekday/now/timezone/is_test_clock/
  summary/month_summary/timeline(时间轴)/next_event/overdue_tasks/follow_ups/recent_grades/counts`。
- 今日摘要：`total, done, planned_minutes, actual_minutes, planned_count, overdue`。
- `scope=real` 空白起点时呈现空状态引导（不是报错），切「虚构示例」有内容。
- 点击顶栏的「观星」（或访问 `#/atlas`）可隐去全部控制台入口，欣赏黑色夜空中的闪烁星点。点击或轻触星空会触发一场流星雨，可连续触发。按 `Esc` 或点「退出观星」回到控制台。
- 应用的「设置 → 减少动效」和系统的减少动态效果偏好均可关闭闪烁、视差和流星雨，保留静态星点与可用数据。
- 二维夜空由浏览器在本地绘制，不依赖外部图片服务：Canvas 绘制星尘，CSS 控制亮星的闪烁，流星由叠加的夜空图层绘制。关系图仍用 SVG 连线。
- 构建前端后，可在仓库根目录运行 `python -X utf8 qa/console_check.py`。脚本使用独立临时数据库、无头 Chrome 和 Playwright，复测首页、10 个路由、数据范围、跨模块导航、移动端抽屉与快捷栏、星空动画及观星退出；29 种布局无溢出或遮挡错误。最新读数见 [控制台复测记录](qa/results-console/console.json)，截图见 [复测截图目录](qa/results-console/)。
- 控制台材质集中在 `frontend/src/materials.css`，任务卡材质在 `frontend/src/tasks.css`。页面使用暖墨与炭黑颗粒表面、低对比暖灰描边、克制的内缘高光与短柔影；香槟金只用于主操作和当前选择，鼠尾草绿与陶土褐用于完成、提醒等语义。以往常驻的彩虹流光、呼吸霓虹和发光滤镜不再用于控制台，观星与关系图的独立星空保持可见。
- 各模块的材质保持一致：成绩趋势使用低饱和鼠尾草线与暖金参考线；关系图用暖象牙星点、香槟实线和雾青细线区分关系；联系人头像为暖石墨印章，不采用蓝紫渐变；日历状态、表单、开关、单选框、标签、诊断卡片和数字读数共用同一套材质与字色。宽屏、手机、减少动效与键盘焦点均保留。
- 今日安排与日历里的任务共用 `TaskBox`。待办、已完成与逾期只通过轻柔的边色、状态标记与文字区分；当前推荐行动以更亮的暖色主按钮和细边线强调，不再叠加旋转光环、卡通流星或大幅缩放。今日时间线把时间、状态、计划/实际、科目标签、同行人与成绩收在紧凑的行内，只保留「完成」直达操作；日历日卡展开备注、关联资料和「完成并记时长／改期／编辑／删除」。两处将实际投入分钟数写回同一条日程，继续参与每日、每月复盘。宽屏日历的月历与日卡齐底，窄屏恢复单列。
- 材质与可读性检查：`python -X utf8 qa/material_check.py` 使用临时数据库和无头 Chrome 检查桌面与手机各主要页面，记录表面、文字、控件和高饱和冷色的抽样读数，并保存截图；读数见 [材质检查记录](qa/results-materials/materials.json)，预览见 [总览](qa/results-materials/overview-1440.png)、[成绩](qa/results-materials/grades-1440.png)、[关系](qa/results-materials/people-1440.png)、[资料库](qa/results-materials/files-1440.png)、[复盘](qa/results-materials/reviews-1440.png) 与 [设置](qa/results-materials/settings-1440.png)。任务卡另用 `python -X utf8 qa/taskbox_check.py` 专项复测 1440、1280、390、360 四种宽度，覆盖逾期项跳转、无具体时间待办、备注与成绩关联、今日和日历两处完成写回及最小正文可读性。

### 设置 · 数据主权

- 时区（默认 `Asia/Shanghai`）、`reduce_motion` 开关持久化、**测试时钟**（仅本机调试用）。
- 统计概览 `GET /api/stats`；`scope=real|sample`。
- 示例数据：`POST /api/sample/load`（已存在不重复）、`/api/sample/clear`、`/api/sample/status`；
  示例记录 `is_sample=1`，与我的数据物理同表但所有查询可用 scope 分离。
- 备份：`GET /api/backup/export` 下载 JSON（`format:"startrail.backup"`, `version:1`，含 tables/counts）；
  `POST /api/backup/file` 在本机 `data/backups/` 保存一份，`GET /api/backup/list` 列出备份。
  `POST /api/backup/restore` 接收 `{payload, mode:"replace"}`，省略 mode 时也会覆盖。只支持覆盖。合并和未知模式返回 422。备份版本、表清单、行数不符时拒绝恢复。
- 恢复会覆盖个人和示例记录、偏好、编号计数，清除 AI 预览及解读，取消待确认 MCP 候选。本机连接配置、MCP 客户端和审计保留。恢复到新库须重新配置并核对原云库。JSON 没有原件，未同步的文件只能靠另存的 `blobs` 目录恢复。
- `POST /api/reset {scope:"real"|"sample"|"all",confirm:true}` 清空所选记录。清除个人记录会同时清除目标和 AI 预览、解读并取消待确认候选，保留本机原件、云端文件、设置、授权与审计。

### 全局搜索

`GET /api/search?q=…&scope=all&date=&date_from=&date_to=&subject=&person=&tag=&kind=&limit=40`
→ `{query, scope, filters, groups:{grades[],events[],people[],files[],reviews[]}, total}`。
对科目/考试名/标签/备注、日程标题/备注、联系人姓名/关系/标签/联系备注、资料名称/说明、复盘标题/正文一起匹配；
点击结果按记录编号跳转，例如 `#/record?id=E-0001`。日期、科目、人物、标签可组合筛选。`scope=sample` 排除个人复盘。

### 资料库 · 云端资料（t3）

- 资料 `F-0001`（`records.kind='file'`）字段：`name, mime, size, subject, tags, description`；
  字节存 `data/blobs/F-0001/v1.bin`。`POST /api/files` 接受 `content_base64`（≤20MB），
  `POST /api/files/{fid}/versions` 追加新版本；每个 `file_versions` 有 `version_no, sha256, size, state, attempts, error, uploaded_at, verified_at`。
- 状态：`pending → uploading → synced`，失败 `failed`（保留 attempts/error）。
  `POST .../versions/{vid}/retry` 重试上传不新增版本；`POST .../verify` 下载后比 sha256，不一致不得称已同步；
  `DELETE .../versions/{vid}/remote` 只删远端。网页会先确认版本和影响。未连接或本机缺少校验一致的副本时返回 409。云库未确认删除时返回 502。
- `GET /api/cloud/config` 返回 configured/url/username/password_set。密码由 Windows 凭据管理器托管，`integration_config` 仅保存其引用。更换地址或用户名需重新输入密码。
  `POST|PUT /api/cloud/config` 保存、`DELETE /api/cloud/config` 清除、`POST /api/cloud/probe` 手动测试。
  已同步版本下载时会尝试读取云端，连接失败可回退至校验一致的本机副本。`GET /api/files/{fid}/download?version_id=` 返回
  `X-Content-SHA256 / X-File-Version / X-File-Source(local|cloud)`。
- 资料可和成绩、日程、联系人发生 `material` 等关联（`links`），`GET /api/files?scope=&subject=&tag=&q=&linked_id=` 可筛。
  备份含资料/版本元数据但**不打包原始二进制**（`data/blobs/` 需随数据目录一并保留）。

### 日月复盘（t3）

- `kind='daily'|'monthly'` + `period='YYYY-MM-DD'|'YYYY-MM'`；`POST /api/reviews/generate` 从原始记录
  去重统计生成快照（完成次数、实际/计划分钟、成绩变化、缺考、漏做任务），来源带 `source_kind/source_id` 可点回记录。
  并列呈现成绩与投入，不写因果。
- `GET /api/reviews`、`GET /api/reviews/{rid}`、`PATCH /api/reviews/{rid}`（手写 `user_text` 保留）、
  `POST /api/reviews/{rid}/regenerate`（旧版入 `review_versions` 可查 `GET .../versions/{n}`）、`GET .../export`。
- 建议 `GET /api/reviews/{rid}` 返回 `suggestions`（如“第 3 题” → 待办）：`confirm` 才新建日程并回链，
  `dismiss` 取消；源快照变化后旧建议 `stale` 不可直接确认（`POST /api/reviews/{rid}/suggestions/{sid}/confirm|dismiss`）。
- `POST /api/reviews/suggestions/{sid}/confirm|dismiss` 也可用；生成后如历史记录变动，`stale` 标记提醒重新生成。

### 云端 AI（t3，默认关闭：预览 → 确认 → 才外发）

- `GET /api/ai/status` 只回 `configured/endpoint/model/key_set/confirmed/needs_confirmation`，**永不回密钥**。
  `POST|PUT|PATCH /api/ai/config` 保存端点、模型和 Windows 凭据引用。提交新密钥即授权当前地址。更改地址后旧密钥暂停使用，需重新输入或调用 `POST /api/ai/confirm` 确认当前地址。
  `POST /api/ai/test`、`POST /api/ai/clear`、`POST /api/ai/clear-all`。
- `POST /api/ai/previews {review_id,fields}` 生成本机预览，返回 `request_body`、`preview_fields` 和 `privacy`。可选 `stats`、`grade_changes`、`people_count`、`material_count` 四组数值。网页默认勾选前两项，接口省略 fields 时包含四组。正文、手写、标题、姓名、联系方式、备注和原件均排除。隐私检查失败时拒绝发送。
  `GET /api/ai/previews`、`GET /api/ai/previews/{pid}`、`POST .../{pid}/cancel`（取消=外发零次）、
  `POST /api/ai/previews/{pid}/confirm`（对预览里实际 request_body 逐字段确认后才用 urllib 发送）。
- 超时、拒绝、无有效解读时标为失败。本地统计和手写内容保留。重试需新建预览再确认。同一预览重复确认不会再次发送。解读单独展示，历史版本只读。

### MCP 授权中心（t3）

- 标准输入输出 stdio MCP 服务：`backend/mcp_server.py`（换行分隔 JSON-RPC，协议版本 `2024-11-05`）。
  **可直接复制的 Windows MCP 客户端配置见根目录 [mcp.example.json](mcp.example.json)**。它已填好本机当前可用的
  Python 解释器 `C:\Users\Bill\AppData\Local\Programs\Python\Python312\python.exe`、本项目
  `C:\Users\Bill\Desktop\个人数据助手\backend\mcp_server.py` 与 `C:\Users\Bill\Desktop\个人数据助手\data\startrail.db`
  的 Windows 绝对路径，以及 `STARTRAIL_MCP_TOKEN` 占位符。全部用绝对路径，不依赖 MCP 客户端启动时的工作目录：

  ```json
  {
    "mcpServers": {
      "startrail": {
        "command": "C:\\Users\\Bill\\AppData\\Local\\Programs\\Python\\Python312\\python.exe",
        "args": ["C:\\Users\\Bill\\Desktop\\个人数据助手\\backend\\mcp_server.py", "--db", "C:\\Users\\Bill\\Desktop\\个人数据助手\\data\\startrail.db"],
        "env": {"STARTRAIL_MCP_TOKEN": "<YOUR_STARTRAIL_MCP_TOKEN>"}
      }
    }
  }
  ```

  1. **新建令牌**：启动星轨后打开 <http://127.0.0.1:8000/#/mcp> 的「MCP 授权」→「新建 MCP 客户端」→ 填名称 →「创建并显示令牌」。明文 token 只显示这一次（服务端只存 SHA-256 哈希），复制后立刻替换配置里的 `<YOUR_STARTRAIL_MCP_TOKEN>`（不要保留尖括号）。之后可在同页「轮换令牌」；也可用 `POST /api/mcp/clients {"name":"...","scopes":[...]}` 创建。换电脑/换解释器时，把 `command` 改成那台机器 `(Get-Command python).Source` 的绝对路径。
  2. **权限选择**：新建时默认只读五类 `grades, events, people, files, reviews`；需要让助手提议写入时才加 `write`（`propose_event` / `propose_link` 仅生成待确认候选，仍要回「MCP 授权」页面确认）。同页「调整范围」可按需加减，建议只授予需要的类别。
  3. **自定义目录**：把 `args` 里 `--db` 的绝对路径改成你实际使用的数据文件（例如 `D:\my-data\startrail.db`，和星轨启动时 `--data-dir D:\my-data` 对应）。也可设 `STARTRAIL_DB_PATH` / `STARTRAIL_MCP_TOKEN` 环境变量（命令行 `--db` / `--token` 优先）。
  4. **移动项目或换机器后**：同时改 `command`（Python 绝对路径）、`args[0]`（`mcp_server.py` 的绝对路径）与 `--db` 的绝对路径，并确认文件存在；然后重复上面的「新建令牌」并把新令牌填入 `env`。可先验证样例 JSON 能被解析：`python -c "import json; json.load(open('mcp.example.json', encoding='utf-8'))"`。

  支持 `initialize` / `notifications/initialized` / `ping` / `tools/list` / `tools/call`；6 个工具：
  `search_records`, `get_record`, `grade_trends`, `get_summary`, `propose_event`, `propose_link`。
- 授权类别 `grades, events, people, files, reviews`（读）+ `write`（写）。客户端在 `POST /api/mcp/clients` 创建时**只显示一次明文 token**
  （库内存 sha256）；`GET /api/mcp/clients` 只列 mask；`PATCH` 改 scopes/expires_at/revoked、`POST .../rotate` 换令牌、
  `POST .../revoke` 撤销。未授权查询可返回 `not_found`、`forbidden` 或空列表。结果不包含联系方式、私密备注和文件原件。
- `propose_event` / `propose_link` 只在 `mcp_pending` 生成**待确认候选**（默认需 `write`，有 TTL，过期自动 expired）；
  星轨网页 `#/mcp` 上 `POST /api/mcp/pending/{pid}/confirm|reject` 才落库；重复确认不重复新增，撤权后确认被拒。
- `GET /api/mcp/audit` 记每次调用、结果、时间（含脱敏摘要，无密钥/私密备注）；`GET /api/mcp/tools` 列工具契约。

### 安全边界（t3）

- 服务只接受 `127.0.0.1`、`localhost`、`[::1]` 主机。请求若携带 Origin，协议、主机、端口均须一致，写请求也校验 Referer 和 Sec-Fetch-Site。所有业务 API 都需要有效会话，未登录返回 401。独立运行的 MCP stdio 客户端仍按令牌和已授权范围访问，退出网页不会撤销 MCP 授权。
  静态文件只从 `frontend/dist` 构建目录提供，不跟 `data_dir` 的任意文件。
- `RequestValidationError` 的 422 只回 `type/loc/msg`，**不回显 input**（避免刚输入的密钥/密码出现在错误里）。
- 备份白名单 `BACKUP_TABLES`，`PROTECTED_TABLES = integration_config, mcp_clients, mcp_pending, mcp_audit, ai_previews, auth_owner, auth_sessions`
  均排除在备份外，带这些表的备份会被拒绝。恢复会取消待确认候选并清除 AI 预览记录。
- `create_link` 拒绝示例/真实记录混连（400 `sample_mismatch`）；单事务，不半成功。
- 密码使用独立随机盐和 60 万轮 PBKDF2-HMAC-SHA256 保存摘要，连续快速输错 5 次后暂停登录 60 秒。会话使用 HttpOnly、SameSite=Strict Cookie，数据库只保存令牌摘要。业务数据重置与 JSON 备份恢复均保留当前账号。SQLite、资料原件和 JSON 备份仍未加密，共享电脑请使用独立的系统账户并保护数据目录。
  AI 和 WebDAV 仅允许外部 HTTPS 或本机回环 HTTP，不跟随重定向。系统凭据管理器不可用时保存密钥会返回 503，可继续本地记录。

### t3 测试对应（`backend/tests/test_t3.py` 8 条）

| 验收 | 自动化证据 |
|---|---|
| A03/B04 资料上传、版本、同步状态、校验、关联 | `test_files_webdav_sync_versions_links` |
| A06/B02/B03 复盘快照、来源、手写保留、改期陈旧、建议转待办 | `test_review_lifecycle_snapshot_suggestion_and_staleness`, `test_review_marks_absent_and_missing_tasks` |
| C01–C03 无密钥、预览取消/确认、隐私脱敏、端点确认、清洗 | `test_ai_privacy_snapshot_preview_confirm` |
| M01–M02 MCP 初始化/工具清单/授权与脱敏/审计 | `test_mcp_scopes_redaction_and_audit`, `test_mcp_stdio_server_initialize_tools` |
| M03–M04 写候选、确认、重复确认、撤销、过期 | `test_mcp_pending_write_confirmation_only` |
| 同源守卫、422 不回显输入 | `test_local_origin_guard_and_validation_redaction` |
| B06 10 路由 1440/390 无溢出、减少动效 | `tools/ui_smoke.py`（`OK: UI smoke passed`，0 console error） |

---

## 三、数据层设计（稳定编号与双向关联）

```
records (id PK, kind, is_sample, created_at, updated_at)     ← 全实体注册表
   ├─ grades (id PK/FK→records, subject, exam_name, exam_date, score, full_score,
   │           status, tags, note, ...)
   ├─ events (id PK/FK→records, title, date, start_time, end_time, planned_minutes,
   │           actual_minutes, status, subject, tags, note, completed_at, ...)
   └─ people (id PK/FK→records, name, relation, relations, next_follow_up,
               contact, private_note, tags, ...)
links (id PK, a_id, b_id, kind, label, is_sample, created_at)  ← 任意两条记录的有向归一关联
grade_goals (subject, term, target_rate, updated_at)         ← 目标得分率
settings (key, value) ; meta (schema_version) ; counters (prefix → next) ← 编号永不复用
```

- **稳定编号**：`G-0001` 成绩、`E-0001` 日程、`P-0001` 联系人（`counters` 只增不减）。
  正常删除后新记录继续向后编号。跨页签、跨月移动、改期时编号不变。恢复较早快照会回到当时的编号进度，原件版本号冲突时会另存带摘要的副本。
- **双向关联**统一走 `links`（a_id、b_id 归一化排序 + kind 唯一约束）：
  `grade` 日程↔成绩、`attendee` 日程↔人、`material` 日程↔资料（t3 接）、`peer` 人↔人显式关系、
  `related` 通用弱关系。`shared_event` 是图视图按共同日程**实时聚合**的虚边，不落库。
- 「成绩↔日程」：`GET /api/grades/{gid}` 带 linked events，`GET /api/events/{eid}` 带 `grade`。
- **同一事件跨月移动**：改期只改 date/time；id、关联、状态、实际分钟一并保留。
- **缺考**：`status='absent'` 时 `score` 必须为空（不接受 0 分冒充）；`score_rate=null`，不参与平均与趋势点。
  `GET /api/grades/overview` 返回 `points`（每点含 `delta_pp`）、`latest`、`stats{average_rate, best_rate, count,
  normal_count, absent_count}`、`goal` 与 `gap_to_goal_pp`、`linked_events` / `planned_minutes` / `actual_minutes`、`terms`。
- **实际时长**：`actual_minutes` 与 `planned_minutes` 分开保留；今日/月度汇总分别返回。
- 所有写操作在单个 SQLite 事务提交；异常返回 `{"error":{"code","message"}}`（404/400/422）。
- 迁移：`db.MIGRATIONS` 只追加，`schema_version` 记录在 `meta`；`init_db` 可重复调用。
- `startrail.db` 开启 WAL；每个请求独立 connection（`api/deps.py: get_db`）。

### 主要 API 一览（完整见 `/openapi.json`）

| 组 | 端点 |
|---|---|
| 本机账号 | `GET /api/auth/status`, `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/logout` |
| 系统 | `GET /api/health`, `GET /api/stats`, `GET/PATCH /api/settings`, `POST /api/reset` |
| 成绩 | `GET/POST /api/grades`, `GET/PATCH/DELETE /api/grades/{gid}`, `GET /api/grades/overview`, `GET /api/grades/subjects`, `GET/POST /api/grades/goals`, `POST /api/grades/import/{preview,commit}` |
| 日程 | `GET/POST /api/events`, `GET/PATCH/DELETE /api/events/{eid}`, `POST /api/events/{eid}/{complete,reschedule}`, `GET /api/calendar/month`, `GET /api/today`, `GET /api/dashboard` |
| 人脉 | `GET/POST /api/people`, `GET/PATCH/DELETE /api/people/{pid}`, `POST /api/people/{pid}/follow-up`, `GET /api/people/graph`, `POST /api/people/link`, `DELETE /api/people/links/{link_id}` |
| 检索/备份/示例 | `GET /api/search`, `GET /api/backup/{export,list}`, `POST /api/backup/{file,restore}`, `/api/sample/{load,clear,status}` |
| 资料 | `GET/POST /api/files`, `GET /api/files/{fid}`, `GET /api/files/{fid}/download`, `POST /api/files/{fid}/versions`, `POST /api/files/{fid}/versions/{vid}/{retry,verify}`, `DELETE /api/files/{fid}/versions/{vid}/remote`, `GET|POST|PUT|DELETE /api/cloud/config`, `POST /api/cloud/probe` |
| 复盘 | `GET /api/reviews`, `POST /api/reviews/generate`, `GET/PATCH /api/reviews/{rid}`, `POST /api/reviews/{rid}/regenerate`, `GET /api/reviews/{rid}/versions/{n}`, `GET /api/reviews/{rid}/export`, `POST /api/reviews/{rid}/suggestions/{sid}/{confirm,dismiss}` |
| AI | `GET /api/ai/status`, `POST|PUT|PATCH /api/ai/config`, `POST /api/ai/{confirm,clear,clear-all,test}`, `GET/POST /api/ai/previews`, `GET /api/ai/previews/{pid}`, `POST /api/ai/previews/{pid}/{cancel,confirm}` |
| MCP | `GET /api/mcp/tools`, `GET/POST /api/mcp/clients`, `PATCH /api/mcp/clients/{cid}`, `POST /api/mcp/clients/{cid}/{rotate,revoke}`, `GET /api/mcp/pending`, `POST /api/mcp/pending/{pid}/{confirm,reject}`, `GET /api/mcp/audit` |

---

## 四、目录结构

```
start.py                      # 一条命令启动（uvicorn + 自动打开浏览器）
启动星轨.cmd                  # Windows 双击启动入口（固定脚本目录，透传参数，失败可见）
mcp.example.json              # 可直接复制的 Windows MCP 客户端配置（绝对路径 + 令牌占位符）
README.md                     # 本文件
backend/
  requirements.txt
  app/
    main.py                   # create_app 工厂；静态托管 SPA fallback；CORS/本地同源守卫；错误格式
    db.py                     # 连接、MIGRATIONS、编号 counters、settings、counts
    core.py                   # 日期/学期/验证/异常 AppError
    schemas.py                # Pydantic 请求模型
    serializers.py            # 输出字典、links 创建/删除
    cloud_store.py            # WebDAV 连接和传输
    credentials.py            # Windows 凭据管理器与外发地址校验
    api/                      # grades.py events.py people.py calendar.py system.py deps.py
                              # files.py reviews.py ai.py mcp.py
    services/                 # grades.py events.py people.py search.py backup.py sample.py
                              # files.py reviews.py ai.py mcp.py
  mcp_server.py               # stdio MCP 服务（--db + STARTRAIL_MCP_TOKEN）
  tests/test_api.py           # 14 条 t2 API 自动化测试（pytest + TestClient）
  tests/test_t3.py            # 8 条 t3 自动化测试（云盘/复盘/AI/MCP/同源守卫）
  tests/test_polish.py        # 10 条回归测试（覆盖恢复、授权、隐私、凭据、版本和并发）
  tests/test_t6_review.py     # 1 条真实 pywin32 CredentialBlob 必须是 str 的回归
frontend/
  package.json  vite.config.js  index.html
  src/  api.js ctx.js App.jsx main.jsx styles.css
        components/ StarField.jsx Modal.jsx CompleteDialog.jsx
        pages/ Today.jsx Grades.jsx Calendar.jsx People.jsx Settings.jsx Search.jsx
               Files.jsx Reviews.jsx AiCenter.jsx McpCenter.jsx RecordDetail.jsx
  dist/                       # npm run build 的产物（已构建；改前端后重跑）
tools/
  smoke_t2.py                 # 一条龙输出关键读数的冒烟脚本
  ui_smoke.py                 # Playwright 页面渲染/溢出/减少动效/控制台检查
  extract_plan.py             # 从策划案地址提取正文（调研用，可选）
data/startrail.db             # 运行时自动生成
data/blobs/                   # 资料库原始字节（按 F-xxxx/vN.bin 存放）
```

---

## 五、验收覆盖（对应 `qa/acceptance.md`）

t2 核心用例（`backend/tests/test_api.py`，14 条）：

| 用例 | 覆盖 | 自动化证据 |
|---|---|---|
| A02 得分率趋势、目标差距 | 75→96/120… 见 `test_grades_trend_goal_and_absent` | `test_api.py` |
| A04 日程继承成绩科目、标签、双向 | `test_event_inherits_grade_subject_tags_and_bidirectional` | 同上 |
| A05 完成记实际时长 | `test_event_complete_actual_minutes`（planned 45, actual 40 保留） | 同上 |
| B01 CSV 预览、去重、确认入库 | `test_csv_preview_unique_and_commit` | 同上 |
| B02 同一事件跨月移动 | `test_event_reschedule_keeps_identity` | 同上 |
| B05 实际时长与计划时长 | 同上 A05 | 同上 |
| C 搜索 / 备份恢复 / 示例隔离 / ID 不复用 | `test_*` | 同上 |
| 视觉 1440/390、减少动效 | `tools/ui_smoke.py` | 手动运行记录 |

本轮后端合计 33 条通过。独立回归的 19 条用例、模拟范围、观察值与截图见 [v0.4 复测记录](qa/audit-v040.md)。

t7 交付入口（2026-12-30）：根目录 `启动星轨.cmd` 已从其他工作目录经 cmd 无头启动并核对临时库 health 与首页；`mcp.example.json` 是可直接复制的 Windows MCP 配置，替换占位符令牌后可从其他目录完成 `initialize` → `tools/list` → `tools/call`。复核命令与实测证据见 [t7 交付验证](qa/t7-delivery.md)。

t6 独立复核（2026-12-30）：`t6_review_check.py` 对复测实际值做 88 条断言全部通过；`credential_vault_check.py` 用随机 `Startrail/` 测试目标验证真实 Windows 凭据管理器的写入、跨进程读回、更换、清除和无残留；`t6_startup_check.py` 用 `start.py` 验证首次空目录启动和既有数据目录重启。证据见 [t6 复核记录](qa/review-v040-t6.md)。

---

## 六、边界与已知限制

- t3 已实现：云端资料库（WebDAV 多版本）、日月复盘、云端 AI 字段级隐私预览、MCP stdio 授权中心与同源守卫。
- **单机个人应用**，使用本机账号登录，只监听 127.0.0.1。能直接读取磁盘文件的用户仍可能看到业务数据，请用系统账户和磁盘加密保护本地文件。
- 凭据接口大部分用内存替身测试；另在 t6 用随机 `Startrail/` 测试目标与虚构值实测 Windows 凭据管理器适配层的写入、跨进程读回、更换、清除与无残留。外部 AI/WebDAV 服务与第三方 MCP 客户端均未验证。Python 实测为 3.12.10，3.11 未实跑。
- 示例数据为虚构演示（林知夏、周予安、陈老师等），不代表真人。**请勿在示例外填入真实个人敏感资料**。
- 本机验证版本：FastAPI 0.143.3 / Uvicorn 0.54.0 / Pydantic 2.13.5 / pytest 9.2.0 / Vite 7.3.8。
- 若 8000 端口被占用：`python start.py --port 8787`。
- 前端构建后若样式未更新：强刷（Ctrl+F5）或重跑 `npm run build`。
- 重置演示：设置 → 清空示例，再载入示例；或 `POST /api/sample/clear` → `/api/sample/load`。
