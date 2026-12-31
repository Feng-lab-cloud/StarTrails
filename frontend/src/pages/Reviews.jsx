import { useEffect, useState } from 'react'
import { api } from '../api'
import { useApp, errText } from '../ctx'
import ReviewAI from '../components/ReviewAI'

function localDate() {
  const d = new Date()
  const p = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`
}
const SUG_STATUS = { pending: '待确认', accepted: '已转日程', dismissed: '已忽略', stale: '来源已变化' }

export default function Reviews({query}) {
  const { toast, go } = useApp()
  const [kind, setKind] = useState('daily')
  const [period, setPeriod] = useState(query.get('date')||'')
  const [today,setToday] = useState(localDate())
  const [items, setItems] = useState([])
  const [detail, setDetail] = useState(null)
  const [content, setContent] = useState('')
  const [userText, setUserText] = useState('')
  const [busy, setBusy] = useState(false)

  const load = async () => {
    try { const r = await api.listReviews(); setItems(r.items || []) } catch (e) { toast(errText(e), 'err') }
  }
  useEffect(() => {
    load()
    api.today().then(d=>{setToday(d.date);setPeriod(x=>x||d.date)}).catch(e=>toast(errText(e),'err'))
    if(query.get('id'))pick(query.get('id'))
  }, [])

  const show = (rev) => {
    setKind(rev.report_kind);setPeriod(rev.period)
    setDetail(rev); setContent(rev.content || ''); setUserText(rev.user_text || '')
  }
  const unsaved=()=>{
    if(!detail || (userText===(detail.user_text||'') && content===(detail.content||'')))return false
    toast('请先保存当前复盘的修改','err');return true
  }
  const pick = async (id) => { if(unsaved())return;try { show(await api.getReview(id)) } catch (e) { toast(errText(e), 'err') } }
  const generate = async () => {
    if(unsaved())return
    if (!period) { toast('请先填写日期或月份', 'err'); return }
    setBusy(true)
    try { const r = await api.generateReview(kind, period); toast(r.created ? '已生成复盘 ' + r.review.id : '本期复盘已存在，已打开'); show(r.review); await load() }
    catch (e) { toast(errText(e), 'err') } finally { setBusy(false) }
  }
  const saveText = async () => {
    if (!detail) return
    try { const r = await api.patchReview(detail.id, { content, user_text: userText, version:detail.version }); show(r.review || r); toast('已保存手写复盘'); await load() }
    catch (e) { toast(errText(e), 'err') }
  }
  const regenerate = async () => {
    if (!detail||unsaved()) return
    try { const r = await api.regenerateReview(detail.id); if (r.review) show(r.review); toast(r.changed ? '已生成新版本，旧版本保留' : '数据未变，未生成新版本'); await load() }
    catch (e) { toast(errText(e), 'err') }
  }
  const viewVersion = async (v) => { if(unsaved())return;try { show(await api.getReview(detail.id, v)) } catch (e) { toast(errText(e), 'err') } }
  const sugAction = async (s, doConfirm) => {
    if(doConfirm){
      const next=new Date(detail.snapshot.period_to+'T00:00:00Z');next.setUTCDate(next.getUTCDate()+1)
      if(!window.confirm(`将「${s.text}」加入 ${next.toISOString().slice(0,10)} 的待办？`))return
    }
    try {
      const r = doConfirm ? await api.confirmReviewSuggestion(detail.id, s.id) : await api.dismissReviewSuggestion(detail.id, s.id)
      toast(doConfirm ? ('已转为日程 ' + (r.event?.id || r.event_id || '') + (r.already ? '（已存在）' : '')) : '已忽略')
      const fresh = await api.getReview(detail.id);setDetail(fresh);await load()
    } catch (e) { toast(errText(e), 'err') }
  }

  return (
    <div>
      <div className="hero">
        <div className="eyebrow">REVIEW · 日月复盘</div>
        <h1>日月复盘</h1>
        <p className="sub">从本地记录生成日报和月报，写下自己的思考。确认建议后，待办会排在本期结束的第二天。</p>
      </div>

      <div className="card">
        <div className="row">
          <select aria-label="复盘类型" className="input" style={{ width: 110 }} value={kind} onChange={(e) => { setKind(e.target.value); setPeriod(e.target.value === 'monthly' ? (period||today).slice(0,7) : period===today.slice(0,7)?today:period+'-01') }}>
            <option value="daily">日报</option><option value="monthly">月报</option>
          </select>
          <input className="input" style={{ width: 150 }} type={kind === 'monthly' ? 'month' : 'date'} value={period} onChange={(e) => setPeriod(e.target.value)} />
          <button className="btn btn-primary" onClick={generate} disabled={busy}>{busy ? '生成中…' : '生成复盘'}</button>
          <span className="faint small">同一期间重复生成不会覆盖手写内容。</span>
        </div>
      </div>

      <div className="grid review-grid mt16">
        <div>
          <div className="section-title"><h2>复盘列表</h2><span className="hint">{items.length} 份</span></div>
          {items.length === 0 && <div className="card"><div className="empty">还没有复盘。先选日期点「生成复盘」。</div></div>}
          <div className="stack">
            {items.map((r) => (
              <div role="button" tabIndex={0} onKeyDown={e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();pick(r.id)}}} key={r.id} className={'card' + (detail?.id === r.id ? ' selected-card' : '')} style={{ padding: '10px 14px', cursor: 'pointer' }} onClick={() => pick(r.id)}>
                <div className="row-between"><b>{r.title}</b><span className="chip cyan">{r.report_kind === 'monthly' ? '月' : '日'}报</span></div>
                <div className="tl-meta"><span>{r.id}</span><span>{r.period}</span>{r.stale && <span className="chip gold">待更新</span>}</div>
              </div>
            ))}
          </div>
        </div>
        <div>
          {!detail && <div className="card"><div className="empty"><div className="big">✦</div>选一份复盘查看内容与建议。</div></div>}
          {detail && (
            <div className="card">
              <div className="card-head"><h3 className="card-title">{detail.title} <span className="faint small">{detail.id} · v{detail.version}</span></h3>
                {detail.historical?<button className="btn btn-sm" onClick={()=>pick(detail.id)}>返回当前版本</button>:<a className="btn btn-ghost btn-sm" href={api.reviewExportUrl(detail.id)} target="_blank" rel="noreferrer">导出 Markdown</a>}</div>
              {detail.stale && <div className="quote small">⚠ {detail.stale_hint || '关联记录已变化，请重新生成。'}</div>}
              <div className="tl-meta mt8">
                <span>完成 {detail.snapshot?.completed_count ?? 0}</span><span>实际 {detail.snapshot?.actual_minutes ?? 0} 分钟</span>
                <span>计划 {detail.snapshot?.planned_minutes ?? 0} 分钟</span><span>缺考 {detail.snapshot?.absent_count ?? 0}</span>
              </div>
              <div className="row mt8">{[...new Set([...(detail.snapshot?.metrics||[]).flatMap(m=>m.record_ids),...(detail.snapshot?.people||[]).map(p=>p.id)])].map(id=><a className="chip cyan" key={id} href={'#/record?id='+id}>来源 {id}</a>)}</div>
              {!detail.historical && <ReviewAI key={detail.id+'-'+detail.version} id={detail.id} stale={detail.stale}/>}
              <div className="quote small mt8" style={{ whiteSpace: 'pre-wrap' }}>{detail.content.split('\n## 统计来源\n')[0].replace(/^#+ /gm,'')}</div>
              {!detail.historical && <>
              <div className="field mt16"><label>我的复盘（手写，不会被统计覆盖）</label>
                <textarea className="textarea" rows={4} value={userText} onChange={(e) => setUserText(e.target.value)} placeholder="今天最想记住的是什么？" /></div>
              <details className="small mt8"><summary>查看/修订生成的正文</summary>
                <textarea className="textarea mt8" rows={8} value={content} onChange={(e) => setContent(e.target.value)} /></details>
              <div className="row mt8">
                <button className="btn btn-primary btn-sm" onClick={saveText}>保存手写复盘</button>
                <button className="btn btn-ghost btn-sm" onClick={regenerate}>重新生成（保留旧版）</button>
                {detail.versions?.length > 1 && detail.versions.map((v) => <button key={v.version_no} className="btn btn-ghost btn-sm" onClick={() => viewVersion(v.version_no)}>v{v.version_no}</button>)}
              </div>

              <div className="section-title mt16"><h2>建议 → 日程</h2></div>
              {(!detail.suggestions || detail.suggestions.length === 0) && <p className="faint small">本期暂无建议。</p>}
              {detail.suggestions?.map((s) => (
                <div key={s.id} className="row-between" style={{ padding: '6px 0', borderTop: '1px solid rgba(148,163,255,.15)' }}>
                  <span className="small">{s.text} <span className="chip">{SUG_STATUS[s.status] || s.status}</span></span>
                  {s.status === 'pending' && <span className="row">
                    <button className="btn btn-primary btn-sm" disabled={detail.stale} onClick={() => sugAction(s, true)}>确认转日程</button>
                    <button className="btn btn-ghost btn-sm" onClick={() => sugAction(s, false)}>忽略</button>
                  </span>}
                </div>
              ))}
              <button className="btn btn-ghost btn-sm mt16" onClick={() => go('record?id=' + detail.id)}>看记录详情 →</button>
              </>}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
