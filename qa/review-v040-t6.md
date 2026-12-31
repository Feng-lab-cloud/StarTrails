# 星轨 v0.4.0 t6 独立复核记录

2026-12-30。复核对象：[v0.4 复测记录](audit-v040.md)（未修改原报告），环境为 Windows、Python 3.12.10、Node 24.21.0、Vite 7.3.8、Chrome 159。全部使用隔离临时 SQLite、本机回环模拟端与虚构值；不部署、不导入个人资料、不调用外部服务。

结论：**通过**。v0.4 的 19 个编号有实测实际值，另外新增 88 条独立断言、真实 Windows 凭据管理器适配层验证、`start.py` 首次/既有数据目录启动验证，全部通过。复核中发现并修复 1 个真实凭据适配层缺陷（见下）。

## 一、命令与产物

| 命令 | 退出 | 复核产物 / 读数 |
|---|---:|---|
| `python -m pytest -q backend\tests` | 0 | **33 passed in 4.02s**（原 32 + 新增 `test_t6_review.py` 1 条） |
| `python qa\audit.py check` | 0 | [results-check/observations.json](results-check/observations.json)，45 个顶层键；SHA-256 `5780E674…F7DC96` 与 results-v040 完全相同 |
| `python qa\journey.py check-flow` | 0 | [results-check-flow/ui.json](results-check-flow/ui.json)，7 个截图（first-run / grades / calendar / today-1440 / today-360 / daily / monthly） |
| `python qa\browser_audit.py check-ui` | 0 | [results-check-ui/ui.json](results-check-ui/ui.json)，13 个截图（empty / today / grades / calendar-1440 / review-R-0001 / review-R-0002 / files-1440 / people-1440 / today-360 / calendar-360 / files-360 / people-360 / reviews-360） |
| `python qa\t6_review_check.py` | 0 | **88 checks; ALL PASS** → [results-check/review_assertions.json](results-check/review_assertions.json) |
| `python qa\credential_vault_check.py` | 0 | [results-check-creds/vault.json](results-check-creds/vault.json) |
| `python qa\t6_startup_check.py` | 0 | [results-check-startup/startup.json](results-check-startup/startup.json) + startup.log |
| `npm run build --prefix frontend` | 0 | vite 7.3.8，46 modules，dist `index.html` 0.59 kB / css 15.78 kB / js 346.85 kB |

`t6_review_check.py` 不是只看采集脚本退出码：它读取上述 JSON 的**实际观察值**逐项断言（A01–A06、B01–B05、X merge/atomic/concurrent/origin/422/scope/credentials/restore safe/disconnected-delete、C01–C03、M01–M04、浏览器 B06、键盘、动效、真实 vault），断言失败会 `sys.exit(1)`。核心读数如下：

- A01：示例载入后 personal 五类计数全 0；sample 为 grades 7 / events 6 / people 3（无 reviews/files）；search_real 0。
- A02：`[["G-0001",75.0,null],["G-0002",80.0,5.0]]`，目标 85 → gap 5.0。A04：links F-0001/G-0002/P-0001，planned 45，subject 数学，tags 函数，follow_up 2026-10-01，file_links 双向。A05：actual 40 / planned 45，day total 1 done 1，timeline 1，month/matches E-0001，negative []。
- A06：2026-09-30 与 2026-09 均 stats [1,40,45]，来源 completed/actual/planned 均含 E-0001，手写/导出/并列一致。
- B01：summary `{total:7, ok:1, absent:1, duplicate:2, invalid:3}`，average 78.33，trend 3 点。B02：E-0001 跨月编号 links 不变，旧月 0、新月 [1,40,45]，旧版历史一致。B03：dismiss 409/新增 0、monthly 200、事件 1→2、任务 10-01/40 分钟。B04/B05 状态链与回读通过。
- X merge 422 前后均 2；X atomic 全 400（缺资料 404）且原记录/标题/三项关联保留；8 并发全 confirmed 净增 1；origin 状态精确（同源 200、其他 403）；422 不回显 input；credentials 泄漏 0、外部 HTTP 保存 400；restore safe 不改凭证/仍 revoked；断连删 409 仍在；C01 失败后仍 [1,40,45]；C02 两种取消 0 外发/确认 1 次、隐私泄露 0；C03 明文 false/公开与备份 leak false；M01 protocol 2024-11-05、6 工具、E-0001 80%、日月 40；M02 撤权后 forbidden/not_found；M03/M04 状态与 37 行审计通过；MCP stdio exit 0、token_logged false。
- 浏览器：1440 与 360 各 11 路由 overflow 0；360 calendar min_cell 39.421875、stacked、selected 2026-09-30；360 graph labels 66 overlap 0 list_items 33；normal 三颗 shoot 1.5s/5.5s/7.5s，system/app motion none；keyboard focus_inside/escape/returned/saved 1/material_picker true；console errors []。

## 二、真实 Windows 凭据管理器适配层验证（t6 新增）

[credential_vault_check.py](credential_vault_check.py) 与 [vault.json](results-check-creds/vault.json)：只操作本轮新建的随机 `Startrail/<32hex>` 目标（`target_is_fresh_random=true`、`pre_existing_on_own_target=false`）。**不枚举、不读取、不改写任何既有凭据**；不使用真实账户。只向隔离临时库写虚构 `st6-vault-*` / `st6-ai-*` 值，`finally` 逐目标清理并回读为空（`cleanup_no_residue=true`，`all_own_targets_no_residue=true`；重复删除的 `cleanup_delete_name=error` 是已不存在的预期结果）。

- 适配层直测：`credentials.replace(ref, v1)` 返回同一 ref；同进程 `secret==v1`；**另一个 Python 子进程**读回 true；`CredentialBlob` 非空；换 v2 再跨进程读回 true；空值清除后 `secret==""`、raw_read 空。
- 应用路径（临时库 TestClient）：`POST /api/cloud/config` 200、password_set true、DB `/integration_config.vault_password` 是 `Startrail/` 引用而非 v1 明文、`credentials.secret` 同进程及跨进程相等、同 ref 更换 v2 200、DELETE 后无 secret；`POST /api/ai/config` 200、`ai_key` 同样为引用非明文、同进程及跨进程相等、`/api/ai/clear` 后无 secret。
- 实跑发现的真实缺陷（已修复）：初跑 `win32cred.CredWrite` 抛 `TypeError: Objects of type 'bytes' can not be converted to Unicode.`，根因 `backend/app/credentials.py` 的 `credentials.replace` 把 `CredentialBlob` 传成 `value.encode('utf-16-le')` 的 bytes，而本机 pywin32 要求 Unicode str（CredRead 返回的仍是 bytes）。已改 `CredentialBlob=value` 并让 `secret()` 同时接受 str/bytes；新增 `backend/tests/test_t6_review.py` 用严格 win32cred 模拟器锁住该行为（`33 passed`）。修复后上表全 true。
- 边界：这是**适配层**+隔离临时库+虚构值的验证；未使用任何真实账户/真实服务凭据，也未枚举。外部 WebDAV/AI 服务与第三方 MCP 客户端仍只经本机模拟端验证（同 v0.4 报告）。Python 3.11 未实跑。

## 三、启动入口与依赖

- `start.py`（63 行）是 `python start.py` 入口：argparse `--port/--data-dir/--no-browser`，插入 `backend` sys.path，加载 `app.main.create_app`，`uvicorn.run(127.0.0.1)`；有 `frontend/dist/index.html` 时托管。`STARTRAIL_DATA_DIR` 可覆盖数据目录。
- `backend/requirements.txt` 已在 `sys_platform == 'win32'` 条件声明 `pywin32>=306` 与 `tzdata`；本机 Python 3.12.10 能 `import win32cred` 且真实调用成功（上一节）。
- [t6_startup_check.py](t6_startup_check.py) 经**真实 subprocess `python -X utf8 start.py --port <临时> --no-browser --data-dir <临时>`**：首次空目录 → `/api/health` 200 `{status:ok, app:星轨, version:0.4.0}`、`/` 200 且含 `id="root"`（486 bytes）、`db_exists=true`、real 五类计数全 0；`POST /api/sample/load` 200 `{created:16, already:false, grades:7, people:3, events:6}`；停进程后再用同目录重启 → health 200、index 200、sample counts grades 7 / events 6 / people 3 仍在（既有数据目录持久化）。全部是临时目录，不碰仓库数据。
- 需如实说明：以上为自动化脚本启动，不是人工点击；截图证据见 results-check-flow / results-check-ui 的 PNG 路径。

## 四、本轮新增/改动

新增：`qa/t6_review_check.py`、`qa/credential_vault_check.py`、`qa/t6_startup_check.py`、`backend/tests/test_t6_review.py`、`qa/results-check*/`（保留证据）、本记录。修复：`backend/app/credentials.py`（pywin32 str 修复）、`qa/audit.py`（仅临时目录 `ignore_cleanup_errors=True`，消除 Windows 解释器退出时清理“已经关闭但仍被临时锁住”的 SQLite 文件产生的假 traceback；不是产品缺陷）。更新：`README.md`（33 项、t6 链接、真实凭据边界、JSON+blobs 配套）。重跑 `npm run build`。未修改 `qa/audit-v040.md` 原报告。
