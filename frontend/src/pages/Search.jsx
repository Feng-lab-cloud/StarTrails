import { useEffect, useState } from 'react'
import { api } from '../api'
import { useApp, errText } from '../ctx'

const KIND = {
  grades: ['成绩', 'cyan'],
  events: ['日程', 'violet'],
  people: ['联系人', 'gold'],
  files: ['资料', 'cyan'],
  reviews: ['复盘', 'violet'],
}
const FILTER_KEYS = ['subject', 'tag', 'kind', 'date_from', 'date_to', 'person_id']

export default function Search({ query }) {
  const { scope, toast } = useApp()
  const q0 = query?.get?.('q') || ''
  const [q, setQ] = useState(q0)
  const [flt, setFlt] = useState({})
  const [res, setRes] = useState(null)
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    setQ(q0)
    const f = {}
    FILTER_KEYS.forEach((k) => { const v = query?.get?.(k); if (v) f[k] = v })
    setFlt(f)
  }, [query])

  const hasFilter = FILTER_KEYS.some((k) => (flt[k] || '').trim())
  const active = Boolean(q0.trim()) || hasFilter

  useEffect(() => {
    if (!active) { setRes(null); return }
    setLoading(true)
    api.search(q0, scope, flt).then(setRes).catch((e) => toast(errText(e), 'err')).finally(() => setLoading(false))
  }, [q0, scope, JSON.stringify(flt)]) // eslint-disable-line

  const buildHash = (nextQ, nextFlt) => {
    const p = new URLSearchParams()
    if (nextQ.trim()) p.set('q', nextQ.trim())
    FILTER_KEYS.forEach((k) => { if ((nextFlt[k] || '').trim()) p.set(k, nextFlt[k].trim()) })
    window.location.hash = '#/search' + (p.toString() ? '?' + p.toString() : '')
  }
  const submit = (e) => { e.preventDefault(); buildHash(q, flt) }
  const apply = (patch) => { const nf = { ...flt, ...patch }; setFlt(nf); buildHash(q, nf) }
  const goRecord = (id) => { window.location.hash = '#/record?id=' + encodeURIComponent(id) }

  return (
    <div>
      <div className="hero">
        <div className="eyebrow">SEARCH · 全局检索</div>
        <h1>全局检索</h1>
        <p className="sub">一次搜索，跨成绩、日程、联系人、资料与复盘。可叠加日期、科目、人物、标签筛选；每条结果按实际记录编号进入详情。</p>
      </div>
      <form className="row" onSubmit={submit}>
        <input className="input" style={{ maxWidth: 420 }} value={q} onChange={(e) => setQ(e.target.value)} placeholder="搜科目、测验、日程标题、联系人、资料、复盘…" autoFocus aria-label="搜索关键词" />
        <button className="btn btn-primary">搜索</button>
        <span className="faint small">范围：{scope === 'sample' ? '虚构示例' : '我的数据'}</span>
      </form>

      <div className="card mt16" style={{ padding: '10px 14px' }}>
        <div className="row">
          <select className="input" style={{ width: 110 }} value={flt.kind || ''} onChange={(e) => apply({ kind: e.target.value })} aria-label="类别">
            <option value="">全部类别</option><option value="grades">成绩</option><option value="events">日程</option>
            <option value="people">联系人</option><option value="files">资料</option><option value="reviews">复盘</option>
          </select>
          <input className="input" style={{ width: 110 }} value={flt.subject || ''} onChange={(e) => setFlt({ ...flt, subject: e.target.value })} placeholder="科目" aria-label="科目筛选" />
          <input className="input" style={{ width: 110 }} value={flt.tag || ''} onChange={(e) => setFlt({ ...flt, tag: e.target.value })} placeholder="标签" aria-label="标签筛选" />
          <input className="input" style={{ width: 130 }} value={flt.person_id || ''} onChange={(e) => setFlt({ ...flt, person_id: e.target.value })} placeholder="人物编号 P-0001" aria-label="人物筛选" />
          <label className="faint small">从 <input className="input" type="date" value={flt.date_from || ''} onChange={(e) => setFlt({ ...flt, date_from: e.target.value })} /></label>
          <label className="faint small">至 <input className="input" type="date" value={flt.date_to || ''} onChange={(e) => setFlt({ ...flt, date_to: e.target.value })} /></label>
          <button type="button" className="btn btn-primary btn-sm" onClick={() => buildHash(q, flt)}>应用筛选</button>
          {hasFilter && <button type="button" className="btn btn-ghost btn-sm" onClick={() => { const nf = {}; setFlt(nf); buildHash(q, nf) }}>清空筛选</button>}
        </div>
      </div>

      {loading && <p className="muted mt16">正在搜索…</p>}
      {!active && <div className="card mt16"><div className="empty"><div className="big" aria-hidden="true">✦</div>输入关键词或设置筛选条件开始搜索，例如「数学」「函数」「张老师」。</div></div>}
      {res && res.total === 0 && <div className="card mt16"><div className="empty">没有找到符合条件的记录{res.query ? '：' + res.query : ''}。</div></div>}
      {res && res.total > 0 && (
        <div className="mt16">
          <p className="muted small">共 {res.total} 条结果{res.query ? ' · 关键词「' + res.query + '」' : ''}</p>
          {Object.entries(res.groups).map(([k, items]) => !items || items.length === 0 ? null : (
            <div key={k} className="mt16">
              <div className="section-title"><h2>{KIND[k]?.[0] || k}</h2><span className="hint">{items.length} 条</span></div>
              <div className="stack">
                {items.map((it) => (
                  <a key={k+it.id} className="card" style={{padding:'12px 16px'}} href={'#/record?id='+encodeURIComponent(it.id)}>
                    <div className="row-between">
                      <b>{it.title}</b>
                      <span className={'chip ' + (KIND[k]?.[1] || '')}>{KIND[k]?.[0] || k}</span>
                    </div>
                    <div className="tl-meta"><span>{it.subtitle}</span>{(it.tags || []).map((t) => <span className="chip" key={t}>{t}</span>)}</div>
                    {it.snippet && <div className="quote small mt8">{it.snippet}</div>}
                    <div className="faint small mt8">编号 {it.id} · 点击查看记录详情</div>
                  </a>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
