import { useEffect, useState } from 'react'
import { api } from '../api'
import { useApp, errText } from '../ctx'
import {FieldChoice} from '../components/ReviewAI'

const ST = { pending: '待确认外发', sending:'发送中', sent: '已发送', failed: '发送失败', cancelled: '已取消' }

export default function AiCenter() {
  const { toast } = useApp()
  const [st, setSt] = useState(null)
  const [cfg, setCfg] = useState({ endpoint: '', model: '', api_key: '' })
  const [reviews, setReviews] = useState([])
  const [rid, setRid] = useState('')
  const [previews, setPreviews] = useState([])
  const [cur, setCur] = useState(null)
  const [busy, setBusy] = useState(false)
  const [fields,setFields]=useState(['stats','grade_changes'])

  const loadStatus = async () => {
    try { const s = await api.aiStatus(); setSt(s); setCfg({ endpoint: s.endpoint || '', model: s.model || '', api_key: '' }) }
    catch (e) { toast(errText(e), 'err') }
  }
  const loadPreviews = async () => { try { const r = await api.listAiPreviews(); setPreviews(r.items || []) } catch {} }
  useEffect(() => { loadStatus(); loadPreviews(); api.listReviews().then((r) => { const its = r.items || []; setReviews(its); if (its.length && !rid) setRid(its[0].id) }).catch(() => {}) }, []) // eslint-disable-line

  const save = async (e) => {
    e.preventDefault()
    try { const body = { endpoint: cfg.endpoint, model: cfg.model }; if (cfg.api_key) body.api_key = cfg.api_key; const s = await api.saveAiConfig(body); setSt(s); setCfg({ endpoint: s.endpoint || '', model: s.model || '', api_key: '' }); toast('AI 设置已保存（密钥不回显）') }
    catch (err) { toast(errText(err), 'err') }
  }
  const act = async (fn, okMsg) => { try { const r = await fn(); await loadStatus(); toast(r?.message || okMsg || '完成',r?.ok===false?'err':'ok') } catch (e) { toast(errText(e), 'err') } }
  const create = async () => {
    if (!rid) { toast('先选择一份复盘', 'err'); return }
    setBusy(true)
    try { const p = await api.createAiPreview(rid,fields); setCur(p); await loadPreviews(); toast('已生成逐字段预览，尚未外发') }
    catch (e) { toast(errText(e), 'err') } finally { setBusy(false) }
  }
  const show = async (pid) => { try { setCur(await api.getAiPreview(pid)) } catch (e) { toast(errText(e), 'err') } }
  const resolvePreview = async send => {
    setBusy(true)
    try {
      const p=await (send?api.confirmAiPreview(cur.id):api.cancelAiPreview(cur.id))
      setCur(p);await loadPreviews()
      toast(p.error||ST[p.status]||p.status,p.status==='failed'?'err':'ok')
    } catch(e) { toast(errText(e),'err') } finally { setBusy(false) }
  }

  return (
    <div>
      <div className="hero">
        <div className="eyebrow">CLOUD AI · 云端 AI 助手</div>
        <h1>云端 AI <span className="faint" style={{ fontSize: 16 }}>预览 → 确认 → 才外发</span></h1>
        <p className="sub">本地统计与手写复盘无需密钥。确认后才发送选中的统计。连通性测试会向已确认的地址单独发送 ping。</p>
      </div>

      {st && (
        <div className="card">
          <div className="card-head"><h3 className="card-title">连接状态</h3>
            <span className={'chip ' + (st.confirmed ? 'cyan' : 'gold')}>{st.confirmed ? '已确认' : st.configured ? '待确认凭据' : '未配置'}</span></div>
          <div className="tl-meta"><span>端点 {st.endpoint || '—'}</span><span>模型 {st.model || '—'}</span><span>密钥 {st.key_set ? '已保存（不回显）' : '未保存'}</span></div>
          {st.needs_confirmation && <div className="quote small mt8">端点已变更：旧密钥不会自动发给新地址。请点「确认当前凭据」明确同意，或清除密钥。</div>}
          <form className="form-grid mt8" onSubmit={save}>
            <div className="field"><label>AI 端点（OpenAI 兼容 /chat/completions）</label><input className="input" value={cfg.endpoint} onChange={(e) => setCfg({ ...cfg, endpoint: e.target.value })} placeholder="https://api.example.com/v1" /></div>
            <div className="field"><label>模型</label><input className="input" value={cfg.model} onChange={(e) => setCfg({ ...cfg, model: e.target.value })} /></div>
            <div className="field"><label>API 密钥（只写不读）</label><input className="input" type="password" value={cfg.api_key} onChange={(e) => setCfg({ ...cfg, api_key: e.target.value })} autoComplete="new-password" placeholder="填写后保存即视为确认该端点" /></div>
            <div className="row"><button className="btn btn-primary btn-sm">保存设置</button>
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => act(() => api.confirmAi(), '当前凭据已确认')}>确认当前凭据</button>
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => act(() => api.testAi(), '测试完成')}>连通性测试</button>
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => act(() => api.clearAi(), '已清除密钥')}>清除密钥</button></div>
          </form>
          <p className="faint small">{st.storage_note}</p>
        </div>
      )}

      <div className="card mt16">
        <div className="card-head"><h3 className="card-title">生成外发预览</h3><span className="hint">先预览，再确认，一次一确认</span></div>
        <div className="row">
          <select className="input" style={{ maxWidth: 360 }} value={rid} onChange={(e) => {setRid(e.target.value);setCur(null)}}>
            {reviews.length === 0 && <option value="">（还没有复盘，请先到「复盘」生成一份）</option>}
            {reviews.map((r) => <option key={r.id} value={r.id}>{r.title} · {r.id}</option>)}
          </select>
          <button className="btn btn-primary" onClick={create} disabled={busy || !rid || !fields.length}>{busy ? '生成预览中…' : '生成逐字段预览'}</button>
        </div>
        <FieldChoice value={fields} change={v=>{setFields(v);setCur(null)}}/>
        {cur && (
          <div className="mt16" style={{ borderTop: '1px solid rgba(148,163,255,.18)', paddingTop: 10 }}>
            <div className="row-between"><b>{cur.id}</b><span className={'chip ' + (cur.status === 'pending' ? 'gold' : 'cyan')}>{ST[cur.status] || cur.status}</span></div>
            <div className="tl-meta"><span>复盘 {cur.review_id}</span><span>{cur.endpoint}</span><span>{cur.model}</span></div>
            <details open className="mt8"><summary className="small">查看将外发的 JSON 正文</summary><pre className="quote small" style={{ whiteSpace: 'pre-wrap', overflow: 'auto', maxHeight: 320 }}>{JSON.stringify(cur.request_body, null, 2)}</pre></details>
            <details className="mt8"><summary className="small">隐私字段清单 / 已排除字段</summary><pre className="quote small" style={{ whiteSpace: 'pre-wrap' }}>{JSON.stringify(cur.privacy, null, 2)}</pre></details>
            {cur.status === 'pending' && <div className="row mt8"><button disabled={busy||cur.privacy?.leak_scan?.status!=='passed'} className="btn btn-primary btn-sm" onClick={()=>resolvePreview(true)}>确认发送这一份</button><button className="btn btn-ghost btn-sm" disabled={busy} onClick={()=>resolvePreview(false)}>取消</button></div>}
            {cur.status==='pending'&&cur.privacy?.leak_scan?.status!=='passed'&&<p role="alert">隐私检查未通过，已阻止发送。请取消后重新选择字段。</p>}
            {cur.error && <p className="small" style={{ color: '#fda4af' }}>⚠ {cur.error}</p>}
            {cur.result_text && <div className="quote small mt8" style={{ whiteSpace: 'pre-wrap' }}>{cur.result_text}<br/><a href={'#/reviews?id='+cur.review_id}>查看对应复盘</a></div>}
          </div>
        )}
      </div>

      <div className="section-title mt16"><h2>外发预览记录</h2><span className="hint">{previews.length} 条</span></div>
      <div className="stack">
        {previews.map((p) => (
          <div key={p.id} className="card" style={{ padding: '10px 14px', cursor: 'pointer' }} onClick={() => show(p.id)}>
            <div className="row-between"><b>{p.id}</b><span className="chip">{ST[p.status] || p.status}</span></div>
            <div className="tl-meta"><span>{p.review_id}</span><span>{p.model}</span><span>{p.created_at}</span></div>
          </div>
        ))}
        {previews.length === 0 && <p className="faint small">暂无外发预览。</p>}
      </div>
    </div>
  )
}
