import { useEffect, useState } from 'react'
import { api } from '../api'
import { useApp, errText } from '../ctx'

const KIND_OF = (id) => ({ G: 'grade', E: 'event', P: 'person', F: 'file', R: 'review' }[String(id || '')[0]] || 'record')
const PAGE = { grade: 'grades', event: 'calendar', person: 'people', file: 'files', review: 'reviews' }
const LABEL = { grade: '成绩', event: '日程', person: '联系人', file: '资料', review: '复盘', record: '记录' }

async function loadRecord(id, scope) {
  if (!id) return null
  if (!/^[GEPFR]-\d+$/.test(id)) return null
  if (id.startsWith('G-')) return api.getGrade(id)
  if (id.startsWith('E-')) return api.getEvent(id)
  if (id.startsWith('P-')) return await api.getPerson(id)
  if (id.startsWith('F-')) return await api.getFile(id)
  if (id.startsWith('R-')) return await api.getReview(id)
  return null
}

export default function RecordDetail({ query }) {
  const { scope, toast, go } = useApp()
  const id = query?.get('id') || ''
  const [rec, setRec] = useState(null)
  const [err, setErr] = useState('')

  useEffect(() => {
    setRec(null); setErr('')
    if (!id) return
    loadRecord(id, scope).then((r) => { if (r && Boolean(r.is_sample)===(scope==='sample')) setRec(r); else setErr('没有找到编号为 ' + id + ' 的记录（可能在另一个数据范围）') })
      .catch((e) => { setErr(errText(e)); toast(errText(e), 'err') })
  }, [id, scope]) // eslint-disable-line

  const kind = KIND_OF(id)
  const unlink = async l=>{
    if(!window.confirm(`解除与「${l.other_title}」的关联？两条记录都将保留。`))return
    try{await api.deleteLink(l.id);setRec(await loadRecord(id,scope));toast('已解除关联')}catch(e){toast(errText(e),'err')}
  }
  return (
    <div>
      <div className="hero">
        <div className="eyebrow">RECORD · 同一条记录</div>
        <h1>记录 {id || '—'}</h1>
        <p className="sub">成绩、日程、人物、资料、复盘共享同一套编号：从任何检索结果都能回到这里。</p>
      </div>
      {!id && <div className="card"><div className="empty">缺少记录编号。</div></div>}
      {err && <div className="card"><div className="empty">{err}</div></div>}
      {!rec && !err && id && <p className="muted mt16">正在读取…</p>}
      {rec && (
        <div className="card">
          <div className="row-between"><h2 style={{ margin: 0 }}>{rec.title || rec.name || rec.exam_name || rec.title || rec.id}</h2><span className="chip cyan">{LABEL[kind]}</span></div>
          <div className="tl-meta mt8"><span>编号 {rec.id}</span><span>{rec.date || rec.exam_date || rec.period || rec.created_at || ''}</span></div>
          {rec.content && <div className="quote small mt8" style={{ whiteSpace: 'pre-wrap' }}>{rec.content}</div>}
          {kind==='grade' && <p>{rec.subject} · {rec.status==='absent'?'缺考':`${rec.score} / ${rec.full_score}　${rec.score_rate}%`}</p>}
          {kind==='event' && <p>{rec.subject} · 计划 {rec.planned_minutes??'—'} 分钟 · 实际 {rec.actual_minutes??'—'} 分钟</p>}
          {kind==='event' && scope==='real' && <a className="btn btn-sm" href={`#/calendar?date=${rec.date}&edit=${id}`}>编辑这条日程</a>}
          {kind==='file' && <a className="btn mt8" href={api.fileDownloadUrl(id)}>下载资料</a>}
          {kind==='review' && <a href={'#/reviews?id='+id}>打开复盘</a>}
          {rec.note && <p className="quote">{rec.note}</p>}
          {rec.links?.map(l=><div key={l.id} className="row-between mt12"><a href={'#/record?id='+l.other_id}>{l.other_id} · {l.other_title}</a><button className="btn btn-sm" onClick={()=>unlink(l)}>解除关联</button></div>)}
          <details className="mt16"><summary className="small">完整字段</summary><pre className="quote small" style={{ whiteSpace: 'pre-wrap', maxHeight: 520, overflow: 'auto' }}>{JSON.stringify(rec, null, 2)}</pre></details>
          <div className="row mt8"><a className="btn btn-ghost btn-sm" href={'#/' + (PAGE[kind] || 'today')}>回到{LABEL[kind]}页</a><button className="btn btn-ghost btn-sm" onClick={() => go('search?q=' + encodeURIComponent(rec.title || rec.name || rec.id))}>搜相关记录</button></div>
        </div>
      )}
    </div>
  )
}
