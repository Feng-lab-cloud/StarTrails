# 星轨 t7 交付验证 · Windows 双击入口与可复制 MCP 配置

- 日期：2026-12-30
- 范围：仅交付入口与文档，不改业务逻辑、不安装、不部署
- 复核命令：`python -X utf8 qa\t7_delivery_check.py`（退出码 0，`ok: true`）
- 原始结果：`qa\results-t7-delivery\delivery.json`，启动日志：`qa\results-t7-delivery\launcher.log`，MCP 日志：`qa\results-t7-delivery\mcp_stdio.log`

## 交付物

| 文件 | 说明 |
|---|---|
| `mcp.example.json` | 可复制的 Windows MCP 客户端配置：`mcpServers.startrail`，`command` 为当前 Python 绝对路径，`args[0]` 为 `backend\mcp_server.py` 绝对路径，`--db` 指向 `data\startrail.db` 绝对路径，`env.STARTRAIL_MCP_TOKEN` 是占位符 `<YOUR_STARTRAIL_MCP_TOKEN>` |
| `启动星轨.cmd` | 双击入口：`cd /d "%~dp0"` 固定工作目录；原样透传 `%*`（`--no-browser`、`--data-dir`、`--port` 等）；缺 `start.py`/前端构建/PATH Python 有提示并 `pause`；非零退出显示 `[ERROR] Starrail exited with code N` 并等待按键（CRLF、纯 ASCII） |
| `README.md` | 「Windows 双击启动」；重写 MCP 段，说明用 `mcp.example.json`、新建令牌/权限选择/自定义目录/移动项目后怎么改；补 t7 链接与 33→33 回归记录 |

另：`start.py` 顶部 docstring 改 raw 字符串，只消除 Python 3.12 的 `SyntaxWarning: invalid escape sequence '\m'`（启动日志不再出现警告；无逻辑改动）。

## 实测读数（其他目录）

1. **配置结构与路径**：`json.loads(mcp.example.json)` 成功；`mcpServers.startrail.command`、`args[0]`、`--db` 均为绝对路径且存在；`STARTRAIL_MCP_TOKEN == "<YOUR_STARTRAIL_MCP_TOKEN>"`。
2. **cmd 无头启动**：cwd=`C:\Users\Bill\AppData\Local\Temp\startrail-t7-xxgzyp_c\other-cwd`（不在项目根内），执行
   `cmd.exe /d /c C:\Users\Bill\Desktop\个人数据助手\启动星轨.cmd --no-browser --port 53535 --data-dir <temp>`
   - `/api/health` → 200 `{"status":"ok","app":"星轨","version":"0.4.0"}`
   - `/` → 200，586 字节，含 `<div id="root">`；临时 `data\startrail.db` 已创建
3. **临时库与临时令牌**：`POST /api/sample/load` → `{created:16, already:false, grades:7, people:3, events:6}`；另建一条真实作用域临时成绩 `G-0008`（数学，2026-12-30，88/100）；`POST /api/mcp/clients` → `MCPC-7F1C226D`（scopes 五类只读），仅内存中把响应 token 替换进示例配置的 `STARTRAIL_MCP_TOKEN`。
4. **从其他目录走示例配置握手**：按 `mcp.example.json` 的 `command`，`args` 仅把 `--db` 改为临时库绝对路径，cwd 同一 other-cwd 启动 `mcp_server.py`：
   - `initialize` → `protocolVersion: 2024-11-05`，`serverInfo: {name: startrail-mcp, version: 1.0.0}`
   - `tools/list` → 6 个工具：search_records, get_record, grade_trends, get_summary, propose_event, propose_link
   - `tools/call search_records {"query":"数学","limit":3}` → `isError:false`, `total:1`, 命中 `G-0008`（88.0%）——证明不是空跑
5. **失败可见**：`cmd /c 启动星轨.cmd --port not-a-number` → 退出码 2，stdout 含 argparse 报错 + `[ERROR] Starrail exited with code 2. See the error above.` + `Press any key to close this window...`。
6. **清理**：MCP 子进程 exit 0；`taskkill /F /T` 后端口关闭 `port_closed_after:true`，临时目录已删 `temp_dir_removed:true`；无服务残留。
7. **回归**：`python -X utf8 -m pytest -q backend\tests` → `33 passed in 4.34s`；`py_compile qa\t7_delivery_check.py` 通过。

所有数据仅来自临时目录与虚构示例；没有读取或改动 `data\startrail.db` 既有内容，没有使用真实密钥。
