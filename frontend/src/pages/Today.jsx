import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import { useApp, errText, mdLabel, fmtRate } from '../ctx'
import CompleteDialog from '../components/CompleteDialog'
import TaskBox, { Sparkle } from '../components/TaskBox'

const marks = {
  calendar: 'M5 5h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V7q0-2 2-2M7 3v4m10-4v4M3 10h18M8 15h1m4 0h3',
  book: 'M4 5.5A2.5 2.5 0 0 1 6.5 3H20v15H6.5A2.5 2.5 0 0 0 4 20.5zM4 20.5A2.5 2.5 0 0 1 6.5 18H20v3H6.5A2.5 2.5 0 0 1 4 20.5ZM8 7h7m-7 4h5',
  folder: 'M3 7a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2zM3 10h18',
  done: 'M21 11v1a9 9 0 1 1-5-8M8 11l4 4L22 4',
  clock: 'M12 3a9 9 0 1 0 .1 0M12 7v6l4 2',
  month: 'M3 20h18M5 16v-4m7 4V8m7 8V3',
  people: 'M2 20q0-6 7-6t7 6M9 3a4 4 0 1 0 .1 0M16 4q6 3 0 7m2 4q4 1 4 5',
  progress: 'M2 18l7-8 5 4 8-10m-7 0h7v7',
  aim: 'M12 4a8 8 0 1 0 .1 0M2 12h5m10 0h5M12 2v5m0 10v5M12 10v4m-2-2h4',
}
function Mark({ name }) {
  return <svg className="mark" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={marks[name]}/></svg>
}

const constellations = {
  grades: [[6,51],[26,28],[46,35],[72,12],[91,19]],
  files: [[6,23],[29,30],[45,50],[76,37],[89,15],[54,12],[29,30]],
  people: [[10,40],[30,13],[54,30],[84,17],[75,53],[54,30],[10,40]],
  calendar: [[9,30],[28,49],[47,20],[65,39],[89,10]],
}

function Constellation({ group }) {
  const points = constellations[group]
  const [cx, cy] = points[2]
  const tilt = { grades: -29, files: 18, people: -12, calendar: 34 }[group]
  return <svg className="module-stars" viewBox="-8 -6 116 76" aria-hidden="true">
    <g fill="none" stroke="currentColor" transform={`rotate(${tilt} 50 32)`}>
      <circle cx="50" cy="32" r="39" strokeOpacity=".19" strokeWidth=".65" />
      <circle cx="50" cy="32" r="42" strokeOpacity=".4" strokeDasharray=".6 3.4" strokeWidth="2.3" />
      <path d="M-34 32H134M50 -25V90" strokeOpacity=".15" strokeWidth=".65" />
      <path d="M5 32h8m74 0h8M50-13v8m0 74v8" strokeOpacity=".6" strokeWidth=".85" />
    </g>
    <polyline points={points.join(' ')} fill="none" stroke="currentColor" strokeOpacity=".76" strokeWidth=".85" />
    <g className="map-lights" fill="currentColor">
      {points.map(([x,y], i) => points.findIndex(([a,b]) => a === x && b === y) === i &&
        <circle key={i} cx={x} cy={y} r={i % 2 ? 2 : 1.45} />)}
      <path transform={`translate(${cx} ${cy})`} fill="white" d="M-10 0Q-.9-.65 0-11Q.9-.65 10 0Q.9.65 0 11Q-.9.65-10 0" />
    </g>
  </svg>
}

function Metric({ tone, label, icon, value, unit }) {
  return <div className={'stat ' + tone}>
    <span className="metric-symbol"><Mark name={icon} /></span>
    <div><div className="lbl">{label}</div><div className="num" key={value}>{value}<small>{unit}</small></div></div>
  </div>
}

export default function Today({ atlas }) {
  const { scope, toast, go } = useApp()
  const [data, setData] = useState(null)
  const [err, setErr] = useState('')
  const [completing, setCompleting] = useState(null)

  const load = useCallback(async () => {
    try { setData(await api.today(scope)); setErr('') }
    catch (e) { setErr(errText(e)) }
  }, [scope])
  useEffect(() => { load() }, [load])

  if (err) return <div className="card"><p className="muted">{err}</p></div>
  if (!data) return <div className="card"><p className="muted">正在连接星轨…</p></div>

  const s = data.summary
  const m = data.month_summary
  const pending = data.timeline.filter((e) => e.status === 'planned')

  return (
    <div className="today">
      <section className="today-hero">
        <div className="day-copy">
          <div className="eyebrow"><Sparkle size={14}/>今日行动 <span>/</span> {data.date.slice(0, 4)}</div>
          <h1 className="date-num"><time dateTime={data.date}>{Number(data.date.slice(5,7))}<small>月</small>{Number(data.date.slice(8))}<small>日</small></time><span>{data.weekday}</span></h1>
          <p className="sub">
            {s.total === 0 ? '先记一次测验，或给今天安排一项复习。'
              : (pending.length ? `今天有 ${s.total} 项安排，已完成 ${s.done} 项，下一项：${data.next_event ? data.next_event.title : pending[0].title}。`
                : `今天完成了 ${s.done} 项安排，实际投入 ${s.actual_minutes} 分钟。`)}
          </p>
        </div>
        <div className="row shortcuts">
          {data.is_test_clock && <span className="chip warn">测试时钟 · {data.now.replace('T', ' ').slice(0, 16)}</span>}
          {scope==='real' && <><button className="btn btn-sm btn-primary" onClick={() => go('grades?new=1')}>＋ 记成绩</button>
          <button className="btn btn-sm" onClick={() => go('calendar?new=1')}>＋ 加日程</button>
          <button className="btn btn-sm" onClick={() => go('people?new=1')}>＋ 联系人</button></>}
        </div>
      </section>

      {atlas.counts && <section className="c-modules" aria-label="四类汇总">
        {[
          ['grades', '学习成绩', 'book', 'blue', '条成绩', '从一次测验开始记录'],
          ['files', '云资料库', 'folder', 'teal', '份资料', '上传讲义、错题与笔记'],
          ['people', '人际关系', 'people', 'coral', '位联系人', '记录身边的人与联系'],
          ['calendar', '日程与复盘', 'calendar', 'violet', '项记录', '安排计划，定期回看'],
        ].map(([k, label, icon, tone, unit, placeholder]) => {
          const count = atlas.counts[k] + (k === 'calendar' ? atlas.counts.reviews : 0)
          const first = k === 'calendar' ? atlas.next || atlas.byPage.calendar?.[0] || atlas.byPage.reviews?.[0] : atlas.byPage[k]?.[0]
          const summary = k === 'calendar'
            ? `日程 ${atlas.counts.calendar} · 复盘 ${atlas.counts.reviews}`
            : first ? '最近 · ' + first.title : placeholder
          return <a className={'c-module tone-' + tone} key={k} href={'#/' + k}>
            <div className="c-module-top"><span className="c-module-icon"><Mark name={icon}/></span><span className="c-module-label">{label}</span><span className="c-module-arrow" aria-hidden="true">↗</span></div>
            <div className="module-middle">
              <div className="c-module-count">{count}<small>{unit}</small></div>
              <div className="module-sky" aria-hidden="true"><Constellation group={k} /></div>
            </div>
            <div className="c-module-detail" title={summary}>{summary}</div>
          </a>
        })}
      </section>}
      <div className="grid grid-4 metrics">
        <Metric icon="calendar" tone="cyan" label="今日安排" value={s.total} unit="项" />
        <Metric icon="done" tone="mint" label="已完成" value={s.done} unit={' / ' + s.total + ' 项'} />
        <Metric icon="clock" tone="gold" label="今日投入 · 实际 / 计划" value={s.actual_minutes} unit={' / ' + s.planned_minutes + ' 分钟'} />
        <Metric icon="month" tone="violet" label={`${m.month} 月累计投入`} value={m.actual_minutes} unit="分钟" />
      </div>

      <div className="grid mt16 dashboard">
        <div className="stack">
          <section className="task-box task-box--focus next-card" aria-labelledby="next-action-title">
            <div className="focus-head">
              <h3 className="focus-kicker" id="next-action-title"><span className="focus-kicker-icon"><Mark name="aim" /></span>下一项行动</h3>
              <span className="focus-badge"><Sparkle size={10} />今日焦点</span>
            </div>
            {scope==='real' && s.done>0 && !pending.length ? <div className="focus-offer">
              <p>今天投入了 <b>{s.actual_minutes} 分钟</b>。哪些题目还需要再练？</p>
              <a className="btn btn-primary focus-cta" href={'#/reviews?date='+data.date}>写今日复盘 <span aria-hidden="true">→</span></a>
            </div> : data.next_event ? (<>
              <div className="focus-body">
                <div className="focus-time" aria-label={`${mdLabel(data.next_event.date)} ${data.next_event.start_time || ''}${data.next_event.end_time ? ' 到 ' + data.next_event.end_time : ''}`}>
                  <span className="focus-date">{mdLabel(data.next_event.date)}</span>
                  <strong>{data.next_event.start_time || (data.next_event.kind === 'task' ? '随时' : '全天')}</strong>
                  {data.next_event.end_time && <span className="focus-end">{data.next_event.end_time}</span>}
                </div>
                <div className="focus-copy">
                  <div className="focus-title next-title">{data.next_event.title}</div>
                  <div className="focus-facts">
                    {data.next_event.planned_minutes != null && <span className="focus-fact">计划 <b>{data.next_event.planned_minutes} 分钟</b></span>}
                    {data.next_event.subject && <span className="task-tag">{data.next_event.subject}</span>}
                    {data.next_event.tags?.filter(t => t !== data.next_event.subject).map((t) => <span className="task-tag" key={t}>{t}</span>)}
                    {data.next_event.attendees?.length > 0 && <span className="focus-people"><span className="task-fact-label">同行</span>{data.next_event.attendees.map((a, i) => <span key={a.id}>{i > 0 && '、'}<a href={'#/record?id=' + a.id}>{a.name}</a></span>)}</span>}
                  </div>
                  {data.next_event.grade && <a className="focus-grade" href={'#/record?id=' + data.next_event.grade.id} title="查看关联的测验记录">
                    <span className="focus-grade-kind">关联成绩</span>
                    <span className="focus-grade-name">{data.next_event.grade.subject} · {data.next_event.grade.exam_name}</span>
                    <b>{fmtRate(data.next_event.grade.score_rate)}</b>
                    <span className="focus-grade-arrow" aria-hidden="true">↗</span>
                  </a>}
                </div>
              </div>
              {data.next_event.note && <p className="quote focus-note">{data.next_event.note}</p>}
              <div className="focus-actions">
                {data.next_event.date === data.date && data.next_event.status === 'planned' && (
                  <button className="btn btn-primary focus-cta" onClick={() => setCompleting(data.next_event)}>{data.next_event.kind === 'task' ? '✓ 完成这件事' : '✓ 完成并记录时长'}</button>
                )}
                <button className="btn btn-ghost focus-more" onClick={() => go('calendar')}>查看日历 →</button>
              </div>
            </>) : (
              <div className="focus-offer begin">{scope==='sample'?'暂无待办':<><p>从一次测验开始，给错题安排复习。</p><a className="btn btn-primary focus-cta" href="#/grades?new=1">记录一次测验</a></>}</div>
            )}
          </section>

          <div className="card task-panel">
            <div className="card-head">
              <h3 className="card-title"><Mark name="clock" />今日时间线</h3>
              <span className="muted small">{data.timeline.length} 项</span>
            </div>
            {data.timeline.length === 0 ? (
              <div className="empty">今天还没有安排。<br /><button className="btn btn-sm mt8" onClick={() => go('calendar')}>去日历添加</button></div>
            ) : <div className="task-list">{data.timeline.map((e) => <TaskBox key={e.id} event={e} onComplete={setCompleting} />)}</div>}
          </div>
        </div>

        <div className="stack">
          {data.overdue_tasks.length > 0 && (
            <div className="card overdue-card">
              <div className="card-head"><h3 className="card-title">逾期未完成</h3><span className="chip bad">{data.overdue_tasks.length}</span></div>
              <div className="overdue-list">
                {data.overdue_tasks.map((e, i) => (
                  <button type="button" key={e.id} className="task-box task-box--overdue task-missed" onClick={() => go('calendar?date=' + e.date)} title={`到日历处理「${e.title}」`}>
                    <span className="task-glyph" aria-hidden="true"><Sparkle size={13} /></span>
                    <span className="overdue-title">{e.title}</span>
                    <span className="overdue-date">{mdLabel(e.date)}</span>
                    <span className="overdue-arrow" aria-hidden="true">→</span>
                  </button>
                ))}
              </div>
              <button className="btn btn-sm mt8" onClick={() => go('calendar')}>去日历处理 →</button>
            </div>
          )}

          <div className="card digest-card tone-coral">
            <div className="card-head"><h3 className="card-title"><Mark name="people" />待跟进的人</h3><span className="chip gold">{data.follow_ups.length}</span></div>
            {data.follow_ups.length === 0 ? <div className="empty">没有到期的跟进</div> : data.follow_ups.map((p) => (
              <div key={p.id} className="row-between digest-contact">
                <span><b>{p.name}</b> <span className="muted small">{p.relation}</span></span>
                <span className="chip warn">{p.next_follow_up}</span>
              </div>
            ))}
            <button className="btn btn-sm mt8" onClick={() => go('people')}>查看人际关系 →</button>
          </div>

          <div className="card digest-card tone-blue">
            <div className="card-head"><h3 className="card-title"><Mark name="progress" />最近成绩</h3></div>
            {data.recent_grades.length === 0 ? <div className="empty">还没有成绩记录</div> : data.recent_grades.map((g) => (
              <div key={g.id} className="row-between digest-grade">
                <span><b>{g.subject}</b> · {g.exam_name}</span>
                <span aria-hidden="true" className="grade-track"><i style={{width: `${Math.max(0, Math.min(100, g.score_rate))}%`}} /></span>
                <span className={g.score_rate >= 80 ? 'chip good' : 'chip'}>{fmtRate(g.score_rate)}</span>
              </div>
            ))}
            <button className="btn btn-sm mt8" onClick={() => go('grades')}>看学业趋势 →</button>
          </div>

        </div>
      </div>

      {completing && <CompleteDialog event={completing} onClose={() => setCompleting(null)} onDone={load} />}
    </div>
  )
}
