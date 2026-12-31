import { Fragment } from 'react'

const STATUS = {
  planned: { tone: 'planned', label: '待进行' },
  done: { tone: 'done', label: '已完成' },
  missed: { tone: 'missed', label: '未完成' },
  cancelled: { tone: 'cancelled', label: '已取消' },
}

export function Sparkle({ size = 14 }) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" focusable="false">
    <path d="M11.8 1.9c.5 6.2 2.7 8.7 8.9 9.8-6.1 1-8.4 3.6-8.9 9.9-.5-6.2-2.7-8.8-8.9-9.9 6.2-1.1 8.4-3.6 8.9-9.8Z"/>
    <path d="M19 2.1c.14 1.55.76 2.25 2.3 2.6-1.54.33-2.16 1.03-2.3 2.6-.15-1.57-.77-2.27-2.3-2.6 1.53-.35 2.15-1.05 2.3-2.6Z" opacity=".7"/>
  </svg>
}

function tagsOf(event) {
  return [...new Set([event.subject, ...(event.tags || [])].filter(Boolean))]
}

function timeOf(event) {
  if (event.kind === 'task') return '待办 · 随时'
  if (!event.start_time) return '全天'
  return event.end_time ? `${event.start_time}–${event.end_time}` : event.start_time
}

function GradeLink({ grade, kind = true }) {
  return <a className="task-ref task-ref--grade" href={'#/record?id=' + grade.id} title={`查看成绩：${grade.subject} · ${grade.exam_name}`}>
    {kind && <span className="task-ref-kind">成绩</span>}
    <span className="task-ref-text">{grade.subject} · {grade.exam_name}</span>
  </a>
}

function People({ people }) {
  return <span className="task-people">
    <span className="task-fact-label">同行</span>
    {people.map((person, i) => <Fragment key={person.id}>
      {i > 0 && <span className="task-people-sep">、</span>}
      <a href={'#/record?id=' + person.id} title={`查看 ${person.name} 的联系人档案`}>{person.name}</a>
    </Fragment>)}
  </span>
}

function Facts({ event, variant }) {
  const tags = tagsOf(event)
  return <div className="task-facts">
    {variant === 'day' && <span className="task-fact task-when">{timeOf(event)}</span>}
    {event.status === 'done' && <span className="task-fact task-actual">实际 <b>{event.actual_minutes ?? 0} 分钟</b></span>}
    {event.planned_minutes != null && <span className="task-fact">计划 <b>{event.planned_minutes} 分钟</b></span>}
    {tags.length > 0 && <span className="task-tags">{tags.map((tag) => <span className="task-tag" key={tag}>{tag}</span>)}</span>}
    {variant === 'stream' && event.grade && <GradeLink grade={event.grade} />}
    {event.attendees?.length > 0 && <People people={event.attendees} />}
  </div>
}

/*
 * One task, two densities. `stream` is the agenda row on Today;
 * `day` is the richer box used beside the month calendar.
 * Links keep every related record one click away.
 */
export default function TaskBox({ event, variant = 'stream', onComplete, onReschedule, onEdit, onDelete }) {
  const state = STATUS[event.status] || STATUS.planned
  const rootClass = `task-box task-box--${variant}${variant === 'stream' ? ' timeline-item' : ''} task-${state.tone}`
  const record = '#/record?id=' + event.id

  if (variant === 'day') {
    return (
      <article className={rootClass} data-task-id={event.id} data-status={event.status}>
        <div className="task-heading">
          <span className="task-glyph" aria-hidden="true"><Sparkle /></span>
          <a className="task-title" href={record}>{event.title}</a>
          <span className="task-state">{state.label}</span>
        </div>
        <Facts event={event} variant="day" />
        {event.note && <p className="task-note">{event.note}</p>}
        <div className="task-foot">
          <div className="task-refs">
            <a className="task-detail" href={record}>日程详情 <span aria-hidden="true">↗</span></a>
            {event.grade && <GradeLink grade={event.grade} />}
            {event.materials?.map((file) => <a className="task-ref task-ref--file" key={file.id} href={'#/record?id=' + file.id} title={`查看资料：${file.name}`}>
              <span className="task-ref-kind">资料</span><span className="task-ref-text">{file.name}</span>
            </a>)}
          </div>
          <div className="task-tools">
            {event.status === 'planned' && <button type="button" className="task-tool task-tool--primary" onClick={() => onComplete(event)}>完成并记时长</button>}
            <button type="button" className="task-tool" onClick={() => onReschedule(event)}>改期</button>
            <button type="button" className="task-tool" onClick={() => onEdit(event)}>编辑</button>
            <button type="button" className="task-tool task-tool--danger" onClick={() => onDelete(event)}>删除</button>
          </div>
        </div>
      </article>
    )
  }

  return (
    <article className={rootClass} data-task-id={event.id} data-status={event.status}>
      <div className="task-clock" aria-label={timeOf(event)}>
        <span className="task-clock-start">{event.start_time || (event.kind === 'task' ? '待办' : '全天')}</span>
        {event.end_time && <span className="task-clock-end">{event.end_time}</span>}
      </div>
      <div className="task-core">
        <div className="task-heading">
          <span className="task-glyph" aria-hidden="true"><Sparkle /></span>
          <div className="tl-title"><a className="task-title" href={record}>{event.title}</a></div>
        </div>
        <div className="task-facts task-facts--stream">
          <span className="task-state">{state.label}</span>
          <Facts event={event} variant="stream" />
        </div>
      </div>
      {event.status === 'planned' && <div className="task-tail">
        <button type="button" className="task-tool task-tool--primary" onClick={() => onComplete(event)}>完成</button>
      </div>}
    </article>
  )
}
