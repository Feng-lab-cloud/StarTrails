import { useEffect, useState } from 'react'
import { api } from '../api'
import { useApp, errText } from '../ctx'

const ALL_SCOPES = ['grades', 'events', 'people', 'files', 'reviews', 'write']
const SCOPES_LABEL = { grades: '成绩', events: '日程', people: '联系人', files: '资料', reviews: '复盘', write: '写入（仅候选）' }
const PEND = { pending: '待确认', confirmed: '已确认', rejected: '已拒绝', expired: '已过期', cancelled: '已取消' }

export default function McpCenter() {
  const { toast } = useApp()
  const [tools, setTools] = useState([])
  const [clients, setClients] = useState([])
  const [pending, setPending] = useState([])
  const [audit, setAudit] = useState([])
  const [name, setName] = useState('')
  const [scopes, setScopes] = useState(['grades', 'events', 'people', 'files', 'reviews'])
  const [token, setToken] = useState(null)

  const load = async () => {
    try {
      const [t, c, p, a] = await Promise.all([api.mcpTools(), api.mcpClients(), api.mcpPending(), api.mcpAudit(60)])
      setTools(t.tools || []); setClients(c.items || []); setPending(p.items || []); setAudit(a.items || [])
    } catch (e) { toast(errText(e), 'err') }
  }
  useEffect(() => { load() }, []) // eslint-disable-line

  const toggleScope = (s) => setScopes((x) => x.includes(s) ? x.filter((v) => v !== s) : [...x, s])
  const create = async (e) => {
    e.preventDefault()
    if (!name.trim()) { toast('请填写客户端名称', 'err'); return }
    try { const r = await api.createMcpClient({ name: name.trim(), scopes }); setToken({ id: r.id, token: r.token }); setName(''); toast('客户端已创建：' + r.id); await load() }
    catch (err) { toast(errText(err), 'err') }
  }
  const rotate = async (c) => { if (!window.confirm('轮换后将立即作废旧令牌，继续？')) return; try { const r = await api.rotateMcpToken(c.id); setToken({ id: c.id, token: r.token }); toast('已轮换令牌（旧令牌立即失效）'); await load() } catch (e) { toast(errText(e), 'err') } }
  const revoke = async (c) => { if (!window.confirm('撤销后该客户端的所有调用都会被拒绝，继续？')) return; try { await api.revokeMcpClient(c.id); toast('已撤销 ' + c.id); await load() } catch (e) { toast(errText(e), 'err') } }
  const reScope = async (c) => { const s = window.prompt('输入授权范围（逗号分隔）：grades,events,people,files,reviews,write', (c.scopes || []).join(',')); if (s === null) return; try { await api.updateMcpClient(c.id, { scopes: s.split(',').map((x) => x.trim()).filter(Boolean) }); toast('已更新授权'); await load() } catch (e) { toast(errText(e), 'err') } }
  const decide = async (p, ok) => { try { const r=ok ? await api.confirmMcpPending(p.id) : await api.rejectMcpPending(p.id); toast(r.ok ? (ok?'已确认写入':'已拒绝') : (r.message||'未写入'),r.ok?'ok':'err'); await load() } catch (e) { toast(errText(e), 'err') } }

  return (
    <div>
      <div className="hero">
        <div className="eyebrow">MCP · 授权与审计</div>
        <h1>MCP 授权</h1>
        <p className="sub">给外部助手的是按类别受限的只读令牌。写入只能提议候选，必须回到这个页面逐条确认；每次调用留审计。</p>
      </div>

      <div className="card">
        <div className="card-head"><h3 className="card-title">本机 MCP 启动方式</h3><span className="hint">stdio · JSON-RPC</span></div>
        <pre className="quote small" style={{ whiteSpace: 'pre-wrap' }}>{`$env:STARTRAIL_MCP_TOKEN = "<上一步只显示一次的令牌>"
python backend/mcp_server.py --db data/startrail.db`}</pre>
        <p className="faint small">客户端以 stdio 方式启动该进程。六件工具：{tools.map((t) => t.name).join(' · ')}。所有调用实时回查授权，撤销立即生效。</p>
      </div>

      <div className="card mt16">
        <div className="card-head"><h3 className="card-title">新建 MCP 客户端</h3></div>
        <form className="row" onSubmit={create}>
          <input className="input" style={{ maxWidth: 220 }} value={name} onChange={(e) => setName(e.target.value)} placeholder="客户端名称，如 Claude Desktop" />
          <div className="row">{ALL_SCOPES.map((s) => <label key={s} className="small"><input type="checkbox" checked={scopes.includes(s)} onChange={() => toggleScope(s)} /> {SCOPES_LABEL[s]}</label>)}</div>
          <button className="btn btn-primary">创建并显示令牌</button>
        </form>
        {token && <div className="quote small mt8">令牌只显示这一次，请立即保存：<br /><code style={{ wordBreak: 'break-all' }}>{token.token}</code> <button className="btn btn-ghost btn-sm" onClick={() => { navigator.clipboard?.writeText(token.token); toast('已复制') }}>复制</button><div className="faint">客户端 {token.id}</div></div>}
      </div>

      <div className="section-title mt16"><h2>已授权客户端</h2><span className="hint">{clients.length} 个</span></div>
      <div className="stack">
        {clients.map((c) => (
          <div key={c.id} className="card" style={{ padding: '10px 14px' }}>
            <div className="row-between"><b>{c.name} <span className="faint small">{c.id}</span></b><span className="chip">{c.revoked ? '已撤销' : c.write ? '可提议写入' : '只读'}</span></div>
            <div className="tl-meta">{(c.scopes || []).map((s) => <span className="chip cyan" key={s}>{SCOPES_LABEL[s] || s}</span>)}<span>上次使用 {c.last_used_at || '—'}</span>{c.expires_at && <span>到期 {c.expires_at}</span>}</div>
            <div className="row mt8"><button className="btn btn-ghost btn-sm" onClick={() => rotate(c)}>轮换令牌</button><button className="btn btn-ghost btn-sm" onClick={() => reScope(c)}>调整范围</button>{!c.revoked && <button className="btn btn-danger btn-sm" onClick={() => revoke(c)}>撤销</button>}</div>
          </div>
        ))}
        {clients.length === 0 && <p className="faint small">还没有客户端。新建后会显示一次令牌。</p>}
      </div>

      <div className="section-title mt16"><h2>待确认写入候选</h2><span className="hint">{pending.filter((p) => p.status === 'pending').length} 条待确认</span></div>
      <div className="stack">
        {pending.map((p) => (
          <div key={p.id} className="card" style={{ padding: '10px 14px' }}>
            <div className="row-between"><b>{p.tool} <span className="faint small">{p.id}</span></b><span className="chip">{PEND[p.status] || p.status}</span></div>
            <div className="tl-meta"><span>来自 {p.client_name || p.client_id}</span><span>到期 {p.expires_at || '—'}</span></div>
            <pre className="quote small" style={{ whiteSpace: 'pre-wrap' }}>{JSON.stringify(p.args, null, 2)}</pre>
            {p.status === 'pending' && !p.is_expired && <div className="row"><button className="btn btn-primary btn-sm" onClick={() => decide(p, true)}>确认写入</button><button className="btn btn-ghost btn-sm" onClick={() => decide(p, false)}>拒绝</button></div>}
          </div>
        ))}
        {pending.length === 0 && <p className="faint small">暂无候选。MCP 客户端的 propose_event / propose_link 只会出现在这里，不会直接写入。</p>}
      </div>

      <div className="section-title mt16"><h2>最近审计</h2><span className="hint">最近 {audit.length} 条</span></div>
      <div className="card"><div className="stack">
        {audit.slice(0, 30).map((a) => <div key={a.id} className="small"><span className="faint">{a.at}</span> · <b>{a.tool}</b> · {a.result} · {a.summary}</div>)}
        {audit.length === 0 && <span className="faint small">还没有调用记录。</span>}
      </div></div>
    </div>
  )
}
