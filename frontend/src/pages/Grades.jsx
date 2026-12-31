import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../api'
import { useApp, errText, fmtRate } from '../ctx'
import Modal from '../components/Modal'

function todayStr() {
  const d = new Date()
  const p = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`
}

function parseTags(s) {
  return (s || '').split(/[，,;；\s]+/).map((x) => x.trim()).filter(Boolean)
}

function GradeForm({ initial, onClose, onSaved }) {
  const { toast } = useApp()
  const [f, setF] = useState(() => initial ? {
    subject: initial.subject, exam_name: initial.exam_name, exam_date: initial.exam_date,
    score: initial.score ?? '', full_score: initial.full_score ?? 100, status: initial.status,
    tags: (initial.tags || []).join(' '), note: initial.note || '',
  } : { subject: '', exam_name: '', exam_date: todayStr(), score: '', full_score: 100, status: 'normal', tags: '', note: '' })
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })

  const submit = async (e) => {
    e.preventDefault(); setBusy(true)
    try {
      const body = {
        subject: f.subject, exam_name: f.exam_name, exam_date: f.exam_date,
        full_score: Number(f.full_score), status: f.status,
        score: f.status === 'absent' ? null : Number(f.score),
        tags: parseTags(f.tags), note: f.note,
      }
      if (initial) await api.patchGrade(initial.id, body); else await api.createGrade(body)
      toast(initial ? '成绩已更新' : '成绩已录入')
      onSaved(); onClose()
    } catch (err) { toast(errText(err), 'err') }
    finally { setBusy(false) }
  }

  return (
    <Modal title={initial ? '编辑成绩' : '录入成绩'} onClose={onClose}>
      <form onSubmit={submit}>
        <div className="form-grid">
          <label className="field"><span>科目 *</span><input className="input" required value={f.subject} onChange={set('subject')} placeholder="如 数学" /></label>
          <label className="field"><span>测验名称 *</span><input className="input" required value={f.exam_name} onChange={set('exam_name')} placeholder="如 九月月考" /></label>
          <label className="field"><span>考试日期 *</span><input className="input" type="date" required value={f.exam_date} onChange={set('exam_date')} /></label>
          <label className="field"><span>状态</span>
            <select className="select" value={f.status} onChange={set('status')}>
              <option value="normal">正常参加</option><option value="absent">缺考（不计入得分率）</option>
            </select>
          </label>
          {f.status !== 'absent' && (
            <>
              <label className="field"><span>得分 *</span><input className="input" type="number" step="0.5" required value={f.score} onChange={set('score')} /></label>
              <label className="field"><span>满分 *</span><input className="input" type="number" step="0.5" required value={f.full_score} onChange={set('full_score')} /></label>
            </>
          )}
          {f.status === 'absent' && (
            <label className="field"><span>满分（缺考可不填）</span><input className="input" type="number" step="0.5" value={f.full_score} onChange={set('full_score')} /></label>
          )}
          <label className="field full"><span>知识点 / 标签（空格分隔）</span><input className="input" value={f.tags} onChange={set('tags')} placeholder="函数 导数" /></label>
          <label className="field full"><span>备注</span><textarea className="textarea" style={{ minHeight: 60 }} value={f.note} onChange={set('note')} /></label>
        </div>
        <div className="modal-foot">
          <button type="button" className="btn" onClick={onClose}>取消</button>
          <button className="btn btn-primary" disabled={busy}>{busy ? '保存中…' : '保存'}</button>
        </div>
      </form>
    </Modal>
  )
}

function ImportModal({ onClose, onDone }) {
  const { toast } = useApp()
  const [csv, setCsv] = useState('')
  const [prev, setPrev] = useState(null)
  const [sel, setSel] = useState(new Set())
  const [busy, setBusy] = useState(false)

  const example = () => setCsv(
    '日期,科目,测验名称,得分,满分,知识点,备注,状态\n' +
    '2026-09-18,数学,周测三,88,100,数列,,\n' +
    '2026-09-15,数学,月考一,86,100,函数,,重复已有\n' +
    '2026-09-18,数学,周测三,88,100,数列,,\n' +
    '2026-10-08,数学,月考二,132,150,解析几何,,\n' +
    '2026-10-20,数学,期中,0,150,,生病,缺考\n' +
    '2026-11-01,数学,周测五,abc,100,,\n'
  )

  const preview = async () => {
    setBusy(true)
    try {
      const p = await api.previewImport(csv)
      setPrev(p)
      setSel(new Set(p.rows.filter((r) => r.selected_by_default).map((r) => r.line)))
    } catch (e) { toast(errText(e), 'err') }
    finally { setBusy(false) }
  }
  const toggle = (line) => {
    const n = new Set(sel); n.has(line) ? n.delete(line) : n.add(line); setSel(n)
  }
  const commit = async () => {
    setBusy(true)
    try {
      const res = await api.commitImport(prev.batch_id, Array.from(sel))
      toast(`已导入 ${res.created.length} 条，跳过 ${res.skipped.length} 条`)
      onDone(); onClose()
    } catch (e) { toast(errText(e), 'err') }
    finally { setBusy(false) }
  }
  const vLabel = { ok: ['可导入', 'good'], absent: ['缺考', 'warn'], duplicate: ['重复 · 将跳过', 'bad'], invalid: ['格式有误', 'bad'] }

  return (
    <Modal title="CSV 批量导入 · 先预览，后确认" onClose={onClose} wide>
      {!prev ? (
        <div>
          <p className="muted small">表头：日期,科目,测验名称,得分,满分,知识点,备注,状态（状态填「缺考」）。每行先判定，只有确认的行才会写入。</p>
          <textarea className="textarea mt8" style={{ minHeight: 170 }} value={csv} onChange={(e) => setCsv(e.target.value)} placeholder="把 CSV 粘贴在这里…" />
          <div className="row mt8">
            <button className="btn btn-sm" onClick={example}>填入示例 CSV</button>
            <span className="faint small">同科目 + 同日期 + 同测验名 = 重复，自动去重</span>
          </div>
          <div className="modal-foot">
            <button className="btn" onClick={onClose}>取消</button>
            <button className="btn btn-primary" disabled={busy || !csv.trim()} onClick={preview}>{busy ? '解析中…' : '预览解析结果'}</button>
          </div>
        </div>
      ) : (
        <div>
          <div className="row">
            <span className="chip good">可导入 {prev.summary.ok}</span>
            <span className="chip warn">缺考 {prev.summary.absent}</span>
            <span className="chip bad">重复 {prev.summary.duplicate}</span>
            <span className="chip bad">格式有误 {prev.summary.invalid}</span>
            <span className="faint small">共 {prev.summary.total} 行 · 当前成绩 {prev.before_count} 条</span>
          </div>
          <div className="table-wrap mt8" style={{ maxHeight: 340, overflowY: 'auto' }}>
            <table className="tbl">
              <thead><tr><th></th><th>行</th><th>日期</th><th>科目 / 测验</th><th>得分</th><th>判定</th><th>说明</th></tr></thead>
              <tbody>
                {prev.rows.map((r) => {
                  const [lab, cls] = vLabel[r.verdict] || ['?', '']
                  const can = r.verdict === 'ok' || r.verdict === 'absent'
                  return (
                    <tr key={r.line}>
                      <td><input type="checkbox" checked={sel.has(r.line)} disabled={!can} onChange={() => toggle(r.line)} aria-label={'选择第 ' + r.line + ' 行'} /></td>
                      <td>{r.line}</td>
                      <td>{r.data.exam_date}</td>
                      <td>{r.data.subject} · {r.data.exam_name}</td>
                      <td>{r.verdict === 'absent' ? '缺考' : (r.raw.score || '—') + ' / ' + (r.raw.full_score || '—')}</td>
                      <td><span className={'chip ' + cls}>{lab}</span></td>
                      <td className="small muted">{r.reasons.join('；') || 'OK'}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
          <div className="modal-foot">
            <button className="btn" onClick={() => setPrev(null)}>← 修改 CSV</button>
            <button className="btn btn-primary" disabled={busy || sel.size === 0} onClick={commit}>{busy ? '导入中…' : `确认导入 ${sel.size} 行`}</button>
          </div>
        </div>
      )}
    </Modal>
  )
}

function TrendChart({ points, goal }) {
  const viewport = useRef(null)
  const [width, setWidth] = useState(540)
  const last = points.at(-1)?.id
  useEffect(() => {
    const el = viewport.current
    if (!el) return
    const observer = new ResizeObserver(() => setWidth(el.clientWidth))
    observer.observe(el)
    return () => observer.disconnect()
  }, [last])
  useEffect(() => {
    const el = viewport.current
    if (el) el.scrollLeft = el.scrollWidth
  }, [last, width])
  if (!points.length) return <div className="empty">还没有可画趋势的得分率（缺考不计入）。</div>
  const PL = 59, PR = 31, PT = 27, PB = 64
  const W = Math.max(width, PL + PR + 58 * (points.length - 1)), H = width < 460 ? 228 : 284
  const xs = (i) => PL + (points.length === 1 ? (W - PL - PR) / 2 : i * (W - PL - PR) / (points.length - 1))
  const ys = (v) => PT + (100 - Math.max(0, Math.min(100, v))) * (H - PT - PB) / 100
  const line = points.map((p, i) => `${i ? 'L' : 'M'}${xs(i).toFixed(1)},${ys(p.score_rate).toFixed(1)}`).join(' ')
  const area = `${line} L${xs(points.length - 1)},${H - PB} L${xs(0)},${H - PB} Z`
  return (
    <div className="trend-window" ref={viewport}>
    {goal && <div className="trend-key">目标 {goal.target_rate}%</div>}
    <svg key={line} className="trend-svg" style={{ width: W }} viewBox={`0 0 ${W} ${H}`} role="img" aria-label="得分率趋势图">
      <defs>
        <linearGradient id="tr-area" x1="0" x2="0" y1="0" y2="1">
          <stop offset="0%" stopColor="#8cc7fa" stopOpacity=".26" /><stop offset="100%" stopColor="#8cc7fa" stopOpacity="0" />
        </linearGradient>
      </defs>
      {[0, 25, 50, 75, 100].map((v) => (
        <g key={v}>
          <line x1={PL} x2={W - PR} y1={ys(v)} y2={ys(v)} stroke="rgba(147,183,230,.115)" />
          <text x={30} y={ys(v) + 4} textAnchor="end" fontSize="11" fill="#93a7c4">{v}%</text>
        </g>
      ))}
      {goal && <line x1={PL} x2={W - PR} y1={ys(goal.target_rate)} y2={ys(goal.target_rate)} stroke="#b5b5e8" strokeDasharray="4 5" strokeWidth="1.2" />}
      <path className="trend-mist" d={area} fill="url(#tr-area)" />
      <path className="trend-line" pathLength="1" d={line} fill="none" stroke="#8ccaff" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
      {points.map((p, i) => (
        <g key={p.id} className="trend-point" style={{ '--delay': `${i * 680 / Math.max(points.length - 1, 1)}ms` }}>
          <title>{p.exam_date} · {p.exam_name} · {p.score_rate}%</title>
          {i === points.length - 1 && <circle className="latest-pulse" cx={xs(i)} cy={ys(p.score_rate)} r="6" fill="none" stroke="#8ccaff" />}
          <circle cx={xs(i)} cy={ys(p.score_rate)} r="3.8" fill="#071629" stroke="#a1d4fb" strokeWidth="2" />
          <text x={xs(i)} y={ys(p.score_rate) - 11} textAnchor="middle" fontSize="11.5" fill="#e8f1fc">{p.score_rate}%</text>
          {p.delta_pp !== null && p.delta_pp !== undefined && (
            <text x={xs(i)} y={ys(p.score_rate) + 17} textAnchor="middle" fontSize="10.5" fill={p.delta_pp >= 0 ? '#8fd4c4' : '#df9fb7'}>{p.delta_pp >= 0 ? '+' : ''}{p.delta_pp}pp</text>
          )}
          <text x={xs(i)} y={H - PB + 36} textAnchor="middle" fontSize="11" fill="#c5d2e4">{p.exam_name.length > 5 ? p.exam_name.slice(0,4) + '…' : p.exam_name}</text>
          <text x={xs(i)} y={H - PB + 53} textAnchor="middle" fontSize="10.5" fill="#93a7c4">{p.exam_date.slice(5)}</text>
        </g>
      ))}
    </svg>
    </div>
  )
}

export default function Grades({query}) {
  const { scope, toast } = useApp()
  const [items, setItems] = useState([])
  const [ov, setOv] = useState(null)
  const [subjects, setSubjects] = useState([])
  const [subject, setSubject] = useState('')
  const [term, setTerm] = useState('')
  const [form, setForm] = useState(query.get('new') && scope === 'real' ? {mode:'new'} : null)
  const [importing, setImporting] = useState(false)
  const [goalVal, setGoalVal] = useState('')
  const [loading, setLoading] = useState(true)

  const load = useCallback(async () => {
    try {
      const [list, o, subs] = await Promise.all([
        api.listGrades({ scope, subject, term }),
        api.overview({ scope, subject, term }),
        api.subjects(scope),
      ])
      setItems(list.items); setOv(o); setSubjects(subs.subjects)
      setGoalVal(o.goal ? String(o.goal.target_rate) : '')
      setLoading(false)
    } catch (e) { toast(errText(e), 'err'); setLoading(false) }
  }, [scope, subject, term, toast])
  useEffect(() => { load() }, [load])

  const del = async (g) => {
    let affected
    try { affected = (await api.getGrade(g.id)).links.map(x=>x.other_title || x.other_id) }
    catch(e) { toast(errText(e),'err'); return }
    if (!window.confirm(`删除成绩「${g.subject} · ${g.exam_name}」？\n解除 ${affected.length} 项关联，保留对应记录。${affected.join('、')}\n成绩趋势将重算，已有复盘可能需要更新。`)) return
    try { await api.deleteGrade(g.id); toast('已删除'); load() } catch (e) { toast(errText(e), 'err') }
  }

  const saveGoal = async (e) => {
    e.preventDefault()
    if (!subject) { toast('请先选一个科目，再设目标', 'err'); return }
    try {
      await api.setGoal({ subject, term: ov?.term || '', target_rate: Number(goalVal) })
      toast('目标已保存'); load()
    } catch (err) { toast(errText(err), 'err') }
  }

  if (loading) return <div className="card"><p className="muted">正在读取学业数据…</p></div>

  const s = ov?.stats
  const pts = ov?.points || []
  const latest = ov?.latest

  return (
    <div>
      <div className="hero">
        <div className="eyebrow">ACADEMICS · 学业</div>
        <h1>学业星轨</h1>
        <p className="sub">每次考试的得分率、目标差距，以及与它关联的复习投入，连成一条看得见的轨迹。</p>
      </div>

      <div className="row">
        <button className={'subj-chip' + (subject === '' ? ' on' : '')} onClick={() => { setSubject(''); setTerm('') }}>全部科目</button>
        {subjects.map((sname) => (
          <button key={sname} className={'subj-chip' + (subject === sname ? ' on' : '')} onClick={() => { setSubject(sname); setTerm('') }}>{sname}</button>
        ))}
        <span style={{ flex: 1 }} />
        <select className="select" style={{ width: 'auto' }} value={term} onChange={(e) => setTerm(e.target.value)} aria-label="学期">
          <option value="">最新学期{ov?.term ? ' · ' + ov.term : ''}</option>
          {(ov?.terms || []).map((t) => <option key={t} value={t}>{t}</option>)}
        </select>
        {scope==='real' && <><button className="btn btn-primary" onClick={() => setForm({ mode: 'new' })}>＋ 录入成绩</button>
        <button className="btn" onClick={() => setImporting(true)}>CSV 导入</button></>}
      </div>

      <div className="grid grid-4 mt16">
        <div className="stat cyan"><div className="num">{latest ? fmtRate(latest.score_rate) : '—'}</div><div className="lbl">当前得分率 · {latest ? latest.exam_name : '暂无'}</div></div>
        <div className="stat gold"><div className="num">{ov?.goal ? fmtRate(ov.goal.target_rate) : '—'}</div><div className="lbl">目标得分率{ov?.term ? ' · ' + ov.term : ''}</div></div>
        <div className={'stat ' + (ov?.gap_to_goal_pp == null ? '' : ov.gap_to_goal_pp > 0 ? 'violet' : 'mint')}>
          <div className="num">{ov?.gap_to_goal_pp == null ? '—' : (ov.gap_to_goal_pp > 0 ? '+' : '') + ov.gap_to_goal_pp + 'pp'}</div>
          <div className="lbl">{ov?.gap_to_goal_pp == null ? '距目标' : ov.gap_to_goal_pp > 0 ? '距目标还差' : '已达成 / 超出目标'}</div>
        </div>
        <div className="stat mint"><div className="num">{s?.average_rate ?? '—'}%</div><div className="lbl">平均得分率 · {s?.normal_count ?? 0} 次有效 · 缺考 {s?.absent_count ?? 0}</div></div>
      </div>

      <div className="grid grid-2 mt16">
        <div className="card trend-card">
          <div className="card-head"><h3 className="card-title">得分率趋势</h3>
            <span className="small muted">{ov?.subject || '全部科目'} · {ov?.term || '—'}</span></div>
          <TrendChart points={pts} goal={ov?.goal} />
        </div>

        <div className="stack">
          <div className="card">
            <div className="card-head"><h3 className="card-title">目标</h3><span className="chip gold">得分率 %</span></div>
            <form onSubmit={saveGoal} className="row" style={{display:scope==='sample'?'none':undefined}}>
              <input className="input" type="number" min="1" max="100" step="0.5" style={{ width: 120 }}
                     value={goalVal} onChange={(e) => setGoalVal(e.target.value)} placeholder="如 85" disabled={!subject} />
              <span className="muted small">% · 科目：{subject || '（先在左侧选科目）'}</span>
              <button className="btn btn-primary btn-sm" disabled={!subject || !goalVal}>保存目标</button>
            </form>
            {!subject && <p className="faint small mt8">选择具体科目后，可以设该科目当前学期的目标得分率。</p>}
            {ov?.goal && <p className="small mt8">最新 {latest?.score_rate}% → 目标 {ov.goal.target_rate}%，还差 <b style={{ color: 'var(--gold)' }}>{ov.gap_to_goal_pp}pp</b>。</p>}
          </div>

          <div className="card">
            <div className="card-head"><h3 className="card-title">关联投入</h3>
              <span className="small muted">计划 {ov?.planned_minutes ?? 0} 分钟 · 实际 {ov?.actual_minutes ?? 0} 分钟</span></div>
            {(!ov?.linked_events?.length) ? <div className="empty">还没有日程关联到这些成绩。去日历把复习安排关联到一次考试 →</div>
              : ov.linked_events.map((e) => (
                <div key={e.id} className="row-between" style={{ padding: '4px 0' }}>
                  <span>{e.title} <span className="faint small">{e.date}</span></span>
                  <span className="small muted">{e.status === 'done' ? `实际 ${e.actual_minutes ?? 0} 分` : `计划 ${e.planned_minutes ?? 0} 分`} <span className={'chip ' + (e.status === 'done' ? 'good' : '')}>{e.status === 'done' ? '已完成' : '未完成'}</span></span>
                </div>
              ))}
          </div>
        </div>
      </div>

      <div className="section-title"><h2>成绩记录</h2><span className="hint">{items.length} 条 · 缺考不计入得分率</span></div>
      <div className="card" style={{ padding: 0 }}>
        <div className="table-wrap">
          <table className="tbl">
            <thead><tr><th>日期</th><th>科目</th><th>测验</th><th>得分</th><th>得分率</th><th>状态</th><th>标签</th><th></th></tr></thead>
            <tbody>
              {items.length === 0 && <tr><td colSpan="8"><div className="empty">还没有成绩记录。点「＋ 录入成绩」或 CSV 导入开始。</div></td></tr>}
              {[...items].reverse().map((g) => (
                <tr key={g.id}>
                  <td className="small">{g.exam_date}</td>
                  <td>{g.subject}</td>
                  <td><a href={'#/record?id='+g.id}>{g.exam_name}</a></td>
                  <td>{g.status === 'absent' ? <span className="chip warn">缺考</span> : `${g.score} / ${g.full_score}`}</td>
                  <td>
                    {g.status === 'absent' ? '—' : (
                      <div className="row" style={{ gap: 6 }}>
                        <div className="rate-bar" style={{ flex: 1 }}><i style={{ width: Math.max(0, Math.min(100, g.score_rate || 0)) + '%' }} /></div>
                        <span className="small">{g.score_rate}%</span>
                      </div>
                    )}
                  </td>
                  <td>{g.status === 'absent' ? '缺考' : '正常'}</td>
                  <td>{g.tags.map((t) => <span className="chip" key={t}>{t}</span>)}</td>
                  <td><div className="row" style={{ gap: 4 }}>
                    {scope==='real' && <><a className="btn btn-sm" href={'#/files?grade='+g.id}>上传错题</a><a className="btn btn-sm" href={'#/calendar?grade='+g.id}>安排复习</a></>}
                    <button className="btn btn-sm" onClick={() => setForm({ mode: 'edit', grade: g })}>编辑</button><button className="btn btn-sm btn-danger" onClick={() => del(g)}>删除</button></div></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {form && <GradeForm initial={form.mode === 'edit' ? form.grade : null} onClose={() => setForm(null)} onSaved={load} />}
      {importing && <ImportModal onClose={() => setImporting(false)} onDone={load} />}
    </div>
  )
}
