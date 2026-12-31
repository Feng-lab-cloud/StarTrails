import { useCallback, useEffect, useMemo, useState } from 'react'
import { api } from '../api'
import { useApp, errText, fmtMinutes, mdLabel } from '../ctx'
import Modal from '../components/Modal'
import CompleteDialog from '../components/CompleteDialog'
import TaskBox from '../components/TaskBox'

const WK = ['日', '一', '二', '三', '四', '五', '六']

function EventForm({ initial, presetDate, people, grades, files, preset, onClose, onSaved }) {
  const { toast } = useApp()
  const [f, setF] = useState(() => initial ? {
    title: initial.title, kind: initial.kind || 'event', date: initial.date,
    start_time: initial.start_time || '', end_time: initial.end_time || '',
    planned_minutes: initial.planned_minutes ?? '', subject: initial.subject || '',
    tags: (initial.tags || []).join(' '), note: initial.note || '',
    attendee_ids: (initial.attendees || []).map((a) => a.id), grade_id: initial.grade?.id || '',
  } : {
    title: preset?.grade ? preset.grade.exam_name+'复习' : '', kind: 'event', date: presetDate || '', start_time: '', end_time: '',
    planned_minutes: '', subject: preset?.grade?.subject || '', tags: (preset?.grade?.tags || []).join(' '), note: '', attendee_ids: [], grade_id: preset?.grade?.id || '',
  })
  const [materials,setMaterials] = useState(initial ? initial.materials.map(m=>m.id) : preset?.files || [])
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })
  const toggleAtt = (id) => setF((old) => ({ ...old, attendee_ids: old.attendee_ids.includes(id) ? old.attendee_ids.filter((x) => x !== id) : [...old.attendee_ids, id] }))

  const submit = async (e) => {
    e.preventDefault(); setBusy(true)
    try {
      const body = {
        title: f.title, kind: f.kind, date: f.date,
        start_time: f.kind === 'task' ? null : (f.start_time || null),
        end_time: f.kind === 'task' ? null : (f.end_time || null),
        planned_minutes: f.planned_minutes === '' ? null : Number(f.planned_minutes),
        subject: f.subject, tags: f.tags.split(/[，,;；\s]+/).filter(Boolean), note: f.note,
        attendee_ids: f.attendee_ids, grade_id: f.grade_id || null, material_ids:materials,
      }
      if (initial) await api.patchEvent(initial.id, body); else await api.createEvent(body)
      toast(initial ? '日程已更新' : '日程已创建'); onSaved(f.date); onClose()
    } catch (err) { toast(errText(err), 'err') }
    finally { setBusy(false) }
  }

  return (
    <Modal title={initial ? '编辑日程' : '新建日程'} onClose={onClose} wide>
      <form onSubmit={submit}>
        <div className="form-grid">
          <label className="field full"><span>标题 *</span><input className="input" required value={f.title} onChange={set('title')} placeholder="如 数学·函数专题复习" /></label>
          <label className="field"><span>类型</span>
            <select className="select" value={f.kind} onChange={set('kind')}><option value="event">日程（时间段）</option><option value="task">待办（无具体时间）</option></select>
          </label>
          <label className="field"><span>日期 *</span><input className="input" type="date" required value={f.date} onChange={set('date')} /></label>
          {f.kind === 'event' && <>
            <label className="field"><span>开始时间</span><input className="input" type="time" value={f.start_time} onChange={set('start_time')} /></label>
            <label className="field"><span>结束时间</span><input className="input" type="time" value={f.end_time} onChange={set('end_time')} /></label>
          </>}
          <label className="field"><span>计划时长（分钟，留空则按起止时间自动算）</span><input className="input" type="number" min="0" value={f.planned_minutes} onChange={set('planned_minutes')} /></label>
          <label className="field"><span>科目</span><input className="input" value={f.subject} onChange={set('subject')} list="subj-list" /><datalist id="subj-list">{grades.map((g) => g.subject).filter((v, i, a) => a.indexOf(v) === i).map((s) => <option key={s} value={s} />)}</datalist></label>
          <label className="field"><span>标签（空格分隔）</span><input className="input" value={f.tags} onChange={set('tags')} placeholder="函数 周测" /></label>
          <label className="field"><span>关联成绩（可选）</span>
            <select className="select" value={f.grade_id} onChange={e=>{const g=grades.find(g=>g.id===e.target.value);setF({...f,grade_id:e.target.value,subject:g?.subject||f.subject,tags:g?g.tags.join(' '):f.tags})}}>
              <option value="">— 不关联 —</option>
              {grades.map((g) => <option key={g.id} value={g.id}>{g.subject} · {g.exam_name}（{g.exam_date}）</option>)}
            </select>
          </label>
          <div className="field full"><span>复习资料</span><div className="row">
            {files.length===0 && <span className="muted small">可先在资料库登记错题</span>}
            {files.map(m=><label className="chip" key={m.id}><input type="checkbox" checked={materials.includes(m.id)} onChange={e=>setMaterials(e.target.checked?[...materials,m.id]:materials.filter(id=>id!==m.id))}/>{m.name}</label>)}
          </div></div>
          <div className="field full"><span>同行联系人（可多选）</span>
            <div className="row">
              {people.length === 0 && <span className="faint small">还没有联系人</span>}
              {people.map((p) => (
                <label key={p.id} className={'chip ' + (f.attendee_ids.includes(p.id) ? 'cyan' : '')} style={{ cursor: 'pointer' }}>
                  <input type="checkbox" checked={f.attendee_ids.includes(p.id)} onChange={() => toggleAtt(p.id)} style={{ marginRight: 4 }} />{p.name} · {p.relation}
                </label>
              ))}
            </div>
          </div>
          <label className="field full"><span>备注</span><textarea className="textarea" style={{ minHeight: 60 }} value={f.note} onChange={set('note')} /></label>
        </div>
        <div className="modal-foot"><button type="button" className="btn" onClick={onClose}>取消</button><button className="btn btn-primary" disabled={busy}>{busy ? '保存中…' : '保存'}</button></div>
      </form>
    </Modal>
  )
}

function RescheduleDialog({ event, onClose, onDone }) {
  const { toast } = useApp()
  const [date, setDate] = useState(event.date)
  const [st, setSt] = useState(event.start_time || '')
  const [et, setEt] = useState(event.end_time || '')
  const [pm, setPm] = useState(event.planned_minutes ?? '')
  const submit = async (e) => {
    e.preventDefault()
    try {
      const r = await api.rescheduleEvent(event.id, { date, start_time: st || null, end_time: et || null, planned_minutes: pm === '' ? null : Number(pm) })
      toast(`已从 ${r.moved_from} 改到 ${r.moved_to}${r.kept_status === 'done' ? '（保留已完成与实际时长）' : ''}`)
      onDone(); onClose()
    } catch (err) { toast(errText(err), 'err') }
  }
  return (
    <Modal title="改期 / 移月" onClose={onClose}>
      <form onSubmit={submit}>
        <p className="muted small">「{event.title}」当前 {event.date} {event.start_time || ''}{event.end_time ? '–' + event.end_time : ''}。改到别的日期（可跨月），原有状态与已记录的实际时长都保留。</p>
        <div className="form-grid mt12">
          <label className="field"><span>新日期 *</span><input className="input" type="date" required value={date} onChange={(e) => setDate(e.target.value)} /></label>
          {event.kind !== 'task' && <>
            <label className="field"><span>开始时间</span><input className="input" type="time" value={st} onChange={(e) => setSt(e.target.value)} /></label>
            <label className="field"><span>结束时间</span><input className="input" type="time" value={et} onChange={(e) => setEt(e.target.value)} /></label>
          </>}
          <label className="field"><span>计划时长（分钟）</span><input className="input" type="number" min="0" value={pm} onChange={(e) => setPm(e.target.value)} /></label>
        </div>
        <div className="modal-foot"><button type="button" className="btn" onClick={onClose}>取消</button><button className="btn btn-primary">确认改期</button></div>
      </form>
    </Modal>
  )
}

export default function Calendar({ query }) {
  const { scope, toast } = useApp()
  const qd = query?.get?.('date') || ''
  const init = /^\d{4}-\d{2}-\d{2}$/.test(qd) ? qd : ''
  const [ym, setYm] = useState(() => {
    if (init) return { y: Number(init.slice(0, 4)), m: Number(init.slice(5, 7)) }
    const n = new Date(); return { y: n.getFullYear(), m: n.getMonth() + 1 }
  })
  const [selected, setSelected] = useState(init || '')
  const [data, setData] = useState(null)
  const [todayDate, setTodayDate] = useState('')
  const [people, setPeople] = useState([])
  const [grades, setGrades] = useState([])
  const [files, setFiles] = useState([])
  const [form, setForm] = useState(null)
  const [completing, setCompleting] = useState(null)
  const [resched, setResched] = useState(null)

  const load = useCallback(async () => {
    try { setData(await api.month(ym.y, ym.m, scope)) } catch (e) { toast(errText(e), 'err') }
  }, [ym.y, ym.m, scope, toast])

  useEffect(() => { load() }, [load])
  const selectDate = date => {setSelected(date);setYm({y:Number(date.slice(0,4)),m:Number(date.slice(5,7))})}
  useEffect(() => {
    Promise.all([api.today(scope),api.listPeople({scope}),api.listGrades({scope}),api.listFiles({scope})]).then(async ([d,p,g,f])=>{
      setTodayDate(d.date);selectDate(init||d.date);setPeople(p.items);setGrades(g.items);setFiles(f.items)
      if(scope==='real' && query.has('edit')){
        const initial=await api.getEvent(query.get('edit'))
        if(!initial.is_sample){selectDate(initial.date);setForm({initial})}
      }
      if(scope==='real' && (query.has('new')||query.has('grade')||query.has('file'))) {
        const grade=g.items.find(x=>x.id===query.get('grade'))
        const files=f.items.filter(x=>x.id===query.get('file')).map(x=>x.id)
        setForm({date:init||d.date,preset:{grade,files}})
      }
    }).catch(e=>toast(errText(e),'err'))
  },[scope])
  useEffect(() => { if (init) { setSelected(init); setYm({ y: Number(init.slice(0, 4)), m: Number(init.slice(5, 7)) }) } }, [init])

  const ymShift = (delta) => {
    const d = new Date(ym.y, ym.m - 1 + delta, 1)
    selectDate(`${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-01`)
  }
  const gotoToday = () => {
    if (!todayDate) return
    setSelected(todayDate); setYm({ y: Number(todayDate.slice(0, 4)), m: Number(todayDate.slice(5, 7)) })
  }
  const removeEvent = async (event) => {
    try {
      const info = await api.getEvent(event.id)
      if (window.confirm(`删除「${event.title}」？解除 ${info.links.length} 项关联，保留对应记录。已计入的 ${event.actual_minutes || 0} 分钟将从统计中移除。`)) {
        await api.deleteEvent(event.id)
        toast('已删除')
        load()
      }
    } catch (er) { toast(errText(er), 'err') }
  }

  if (!data) return <div className="card"><p className="muted">正在读取日历…</p></div>

  const lead = new Date(ym.y, ym.m - 1, 1).getDay()
  const tail = (7 - ((lead + data.days.length) % 7)) % 7
  const dayEvents = data.events.filter((e) => e.date === selected)
  const selDay = data.days.find((d) => d.date === selected)

  return (
    <div>
      <div className="hero">
        <div className="eyebrow">CALENDAR · 日历</div>
        <h1>日历与节奏</h1>
        <p className="sub">把安排放进日历，完成时记录真实投入的分钟数——计划与实际，都会回到同一条记录上。</p>
      </div>

      <div className="grid grid-4">
        <div className="stat cyan"><div className="num">{data.summary.total}</div><div className="lbl">{ym.y} 年 {ym.m} 月日程</div></div>
        <div className="stat mint"><div className="num">{data.summary.done}</div><div className="lbl">已完成</div></div>
        <div className="stat gold"><div className="num">{data.summary.planned_minutes}</div><div className="lbl">计划分钟</div></div>
        <div className="stat violet"><div className="num">{data.summary.actual_minutes}</div><div className="lbl">实际投入分钟</div></div>
      </div>

      <div className="grid mt16 calendar-layout">
        <div className="card month-card">
          <div className="card-head">
            <div className="row">
              <button className="btn btn-sm" onClick={() => ymShift(-1)} aria-label="上一月">←</button>
              <h3 className="card-title" style={{ fontSize: 18 }}>{ym.y} 年 {ym.m} 月</h3>
              <button className="btn btn-sm" onClick={() => ymShift(1)} aria-label="下一月">→</button>
              <button className="btn btn-sm btn-ghost" onClick={gotoToday}>回到今天</button>
            </div>
            {scope==='real' && <button className="btn btn-sm btn-primary" onClick={() => setForm({ date: selected || todayDate })}>＋ 新建日程</button>}
          </div>
          <div className="cal-grid">
            {WK.map((w) => <div key={w} className="cal-wk">{w}</div>)}
            {Array.from({ length: lead }).map((_, i) => <div key={'l' + i} className="cal-cell other" />)}
            {data.days.map((d) => (
              <button key={d.date} type="button" className={'cal-cell' + (d.date === selected ? ' sel' : '') + (d.date === todayDate ? ' today' : '')} onClick={() => setSelected(d.date)} aria-label={d.date} aria-pressed={d.date===selected} aria-current={d.date===todayDate?'date':undefined}>
                <span className="d">{d.day}</span>
                <span className="dots">
                  {Array.from({ length: d.done }).map((_, i) => <i className="dot done" key={'d' + i} />)}
                  {Array.from({ length: Math.max(0, d.total - d.done) }).map((_, i) => <i className="dot" key={'p' + i} />)}
                </span>
                {d.actual_minutes > 0 && <span className="mins">{d.actual_minutes} 分</span>}
              </button>
            ))}
            {Array.from({ length: tail }).map((_, i) => <div key={'t' + i} className="cal-cell other" />)}
          </div>
          <div className="legend mt12"><span><i style={{ background: '#8ab9e8' }} />未完成</span><span><i style={{ background: '#8fd3c4' }} />已完成</span><span><i style={{ background: '#b8b5e9' }} />今天</span></div>
        </div>

        <div className="card day-panel">
          <div className="card-head">
            <h3 className="card-title">{selected ? mdLabel(selected) : '选择一天'}</h3>
            {selDay && <span className="small muted">{selDay.total} 项 · 完成 {selDay.done} · {selDay.actual_minutes} 分钟</span>}
          </div>
          {dayEvents.length === 0 && <div className="empty">这一天还没有安排。<br />{scope==='real' && <button className="btn btn-sm mt8" onClick={() => setForm({ date: selected || todayDate })}>＋ 添加</button>}</div>}
          <div className="day-task-list">
            {dayEvents.map((e) => <TaskBox
              key={e.id}
              event={e}
              variant="day"
              onComplete={setCompleting}
              onReschedule={setResched}
              onEdit={(event) => setForm({ initial: event })}
              onDelete={removeEvent}
            />)}
          </div>
        </div>
      </div>

      {form && <EventForm initial={form.initial} presetDate={form.date} preset={form.preset} files={files} people={people} grades={grades} onClose={() => setForm(null)} onSaved={date=>{selectDate(date);if(date.slice(0,7)===`${ym.y}-${String(ym.m).padStart(2,'0')}`)load();window.history.replaceState(null,'','#/calendar?date='+date)}} />}
      {completing && <CompleteDialog event={completing} onClose={() => setCompleting(null)} onDone={load} />}
      {resched && <RescheduleDialog event={resched} onClose={() => setResched(null)} onDone={load} />}
    </div>
  )
}
