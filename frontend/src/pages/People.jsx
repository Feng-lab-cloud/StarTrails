import { useCallback, useEffect, useMemo, useState } from 'react'
import { api } from '../api'
import { useApp, errText } from '../ctx'
import Modal from '../components/Modal'

function PersonForm({ initial, onClose, onSaved }) {
  const { toast } = useApp()
  const [f, setF] = useState(() => initial ? {
    name: initial.name, relation: initial.relation || '', relations: (initial.relations || []).join(' '),
    next_follow_up: initial.next_follow_up || '', contact: initial.contact || '',
    private_note: initial.private_note || '', tags: (initial.tags || []).join(' '),
  } : { name: '', relation: '', relations: '', next_follow_up: '', contact: '', private_note: '', tags: '' })
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })
  const split = (s) => s.split(/[，,;；\s]+/).map((x) => x.trim()).filter(Boolean)

  const submit = async (e) => {
    e.preventDefault(); setBusy(true)
    try {
      const body = {
        name: f.name, relation: f.relation, relations: split(f.relations),
        next_follow_up: f.next_follow_up || null, contact: f.contact,
        private_note: f.private_note, tags: split(f.tags),
      }
      if (initial) await api.patchPerson(initial.id, body); else await api.createPerson(body)
      toast(initial ? '联系人已更新' : '联系人已添加'); onSaved(); onClose()
    } catch (err) { toast(errText(err), 'err') }
    finally { setBusy(false) }
  }

  return (
    <Modal title={initial ? '编辑联系人' : '添加联系人'} onClose={onClose}>
      <form onSubmit={submit}>
        <div className="form-grid">
          <label className="field"><span>姓名 *</span><input className="input" required value={f.name} onChange={set('name')} /></label>
          <label className="field"><span>关系</span><input className="input" value={f.relation} onChange={set('relation')} placeholder="如 数学老师 / 同班同学" /></label>
          <label className="field"><span>关系标签（空格分隔）</span><input className="input" value={f.relations} onChange={set('relations')} placeholder="师生 数学" /></label>
          <label className="field"><span>下次跟进</span><input className="input" type="date" value={f.next_follow_up} onChange={set('next_follow_up')} /></label>
          <label className="field"><span>联系方式</span><input className="input" value={f.contact} onChange={set('contact')} placeholder="虚构即可，如 校园邮箱" /></label>
          <label className="field"><span>标签</span><input className="input" value={f.tags} onChange={set('tags')} /></label>
          <label className="field full"><span>私人备注（仅本机可见）</span><textarea className="textarea" style={{ minHeight: 60 }} value={f.private_note} onChange={set('private_note')} /></label>
        </div>
        <div className="modal-foot"><button type="button" className="btn" onClick={onClose}>取消</button><button className="btn btn-primary" disabled={busy}>{busy ? '保存中…' : '保存'}</button></div>
      </form>
    </Modal>
  )
}

function LinkForm({ people, presetA, onClose, onDone }) {
  const { toast } = useApp()
  const [a, setA] = useState(presetA || '')
  const [b, setB] = useState('')
  const [label, setLabel] = useState('')
  const submit = async (e) => {
    e.preventDefault()
    if (a === b) { toast('不能把自己关联到自己', 'err'); return }
    try { await api.linkPeople({ a_id: a, b_id: b, label, kind: 'peer' }); toast('关系已建立'); onDone(); onClose() }
    catch (err) { toast(errText(err), 'err') }
  }
  return (
    <Modal title="添加联系人之间的关系" onClose={onClose}>
      <form onSubmit={submit}>
        <p className="muted small">把两位联系人连起来（例如：同班同学、同一社团）。共同参加过日程的人会自动以虚线出现在星图上。</p>
        <div className="form-grid mt12">
          <label className="field"><span>联系人 A *</span><select className="select" required value={a} onChange={(e) => setA(e.target.value)}><option value="">选择…</option>{people.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></label>
          <label className="field"><span>联系人 B *</span><select className="select" required value={b} onChange={(e) => setB(e.target.value)}><option value="">选择…</option>{people.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></label>
          <label className="field full"><span>关系说明</span><input className="input" value={label} onChange={(e) => setLabel(e.target.value)} placeholder="如 同班同学 / 学习搭子" /></label>
        </div>
        <div className="modal-foot"><button type="button" className="btn" onClick={onClose}>取消</button><button className="btn btn-primary" disabled={!a || !b}>建立关系</button></div>
      </form>
    </Modal>
  )
}

function Graph({ graph, selectedId, onSelect }) {
  const nodes = graph?.nodes || []
  const [batch,setBatch] = useState(0)
  useEffect(()=>setBatch(0),[selectedId])
  const peers = new Map()
  for (const edge of graph.edges) {
    if (edge.source!==selectedId && edge.target!==selectedId) continue
    const other = edge.source===selectedId ? edge.target : edge.source
    const link = peers.get(other) || {id:other, labels:[], shared:false}
    if (edge.kind==='shared_event') link.shared = true
    else link.labels.push(edge.label || '已关联')
    peers.set(other,link)
  }
  const count = Math.max(1,Math.ceil(peers.size/4))
  const index = batch % count
  const visible = [...peers.values()].sort((a,b)=>Number(!!b.labels.length)-Number(!!a.labels.length)).slice(index*4,index*4+4)
  const dense = nodes.length > 7
  const W = 640, H = dense ? Math.ceil(nodes.length/5)*86+24 : 400, CX = W / 2, CY = H / 2 + 4
  const pos = useMemo(() => {
    const map = {}
    const n = nodes.length
    nodes.forEach((nd, i) => {
      if (dense) map[nd.id]=[65+(i%5)*127,38+Math.floor(i/5)*86]
      else if (n === 1) map[nd.id] = [CX, CY]
      else if (n === 2) map[nd.id] = [CX + (i ? 130 : -130), CY]
      else { const ang = -Math.PI / 2 + i * 2 * Math.PI / n; map[nd.id] = [CX + Math.cos(ang) * 150, CY + Math.sin(ang) * 130] }
    })
    return map
  }, [nodes])
  if (!nodes.length) return <div className="empty"><div className="big" aria-hidden="true">✦</div>还没有联系人。添加第一位同学或老师，星图就会亮起。</div>
  return (
    <>
    <svg className="graph-wrap" data-sparse={!dense || undefined} viewBox={`0 0 ${W} ${H}`} role="group" aria-label="人际星图">
      <defs>
        <pattern id="contact-sky" width="183" height="137" patternUnits="userSpaceOnUse">
          {Array.from({length:22},(_,i)=><circle key={i} cx={3+(i*73)%177} cy={2+(i*i*19)%132} r={i%4===0?.9:.55} fill="#b5d4f5" opacity={.07+.06*(i%5)}/>)}
        </pattern>
      </defs>
      <rect width="100%" height="100%" fill="url(#contact-sky)" pointerEvents="none"/>
      {visible.map(({id,labels,shared}) => {
        if (!pos[selectedId] || !pos[id]) return null
        const [x1, y1] = pos[selectedId], [x2, y2] = pos[id]
        const label = labels[0]
        return (
          <g key={selectedId+id} data-relation="" data-source={selectedId} data-target={id}>
            <title>{[...labels,shared && '共同日程'].filter(Boolean).join(' · ')}</title>
            <line x1={x1} y1={y1} x2={x2} y2={y2} stroke={label ? '#b3d2f4' : '#78b9d0'} opacity={label ? .64 : .42} strokeWidth="1.15" strokeDasharray={label ? undefined : '3 6'} />
            {label && !dense && <text x={(x1+x2)/2} y={(y1+y2)/2-7} textAnchor="middle">{label.length>6?label.slice(0,5)+'…':label}</text>}
          </g>
        )
      })}
      {nodes.map((nd) => {
        const [x, y] = pos[nd.id] || [0, 0]
        const on = nd.id === selectedId
        const r = on ? 7 : 4 + Math.min(2,nd.degree*.5)
        return (
          <g key={nd.id} tabIndex={0} role="button" aria-label={nd.name} aria-pressed={on} onKeyDown={e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();onSelect(nd.id)}}} onClick={() => onSelect(nd.id)} style={{ cursor: 'pointer', color:on?'#b9dcff':'#98b6d4', opacity:on || visible.some(n=>n.id===nd.id) || !visible.length ? 1 : .62 }}>
            <circle cx={x} cy={y} r={dense?29:36} fill="transparent" />
            {on && <path className="selected-orbit" transform={`translate(${x} ${y})`} fill="currentColor" d="M0 -26L2 -2 29 0 2 2 0 26 -2 2 -29 0 -2 -2Z" />}
            <circle className="node" cx={x} cy={y} r={r} fill="#eef6ff" stroke="currentColor" />
            <text x={x} y={y+32} textAnchor="middle">{nd.name.length>7?nd.name.slice(0,6)+'…':nd.name}</text>
          </g>
        )
      })}
    </svg>
    {count>1 && <button className="btn btn-sm mt8" onClick={()=>setBatch((index+1)%count)}>换一组关系　{index+1} / {count}</button>}
    </>
  )
}

export default function People({query}) {
  const { scope, toast } = useApp()
  const [people, setPeople] = useState([])
  const [graph, setGraph] = useState(null)
  const [selected, setSelected] = useState('')
  const [detail, setDetail] = useState(null)
  const [todayDate, setTodayDate] = useState('')
  const [dueOnly, setDueOnly] = useState(false)
  const [form, setForm] = useState(query.get('new')&&scope==='real'?{}:null)
  const [linking, setLinking] = useState(false)
  const [fuDate, setFuDate] = useState('')

  const load = useCallback(async () => {
    try {
      const [l, g] = await Promise.all([api.listPeople({ scope, due: dueOnly }), api.graph(scope)])
      setPeople(l.items || []); setGraph(g)
      setSelected((s) => (s && (l.items || []).some((p) => p.id === s)) ? s : ((l.items || [])[0]?.id || ''))
    } catch (e) { toast(errText(e), 'err') }
  }, [scope, dueOnly, toast])
  useEffect(() => { load() }, [load])
  useEffect(() => { api.today(scope).then((d) => setTodayDate(d.date)).catch(() => {}) }, [scope])

  const loadDetail = useCallback(async () => {
    if (!selected) { setDetail(null); return }
    try { const d = await api.getPerson(selected); setDetail(d); setFuDate(d.next_follow_up || '') } catch (e) { setDetail(null) }
  }, [selected])
  useEffect(() => { loadDetail() }, [loadDetail])

  const saveFollow = async () => {
    try { await api.setFollowUp(selected, fuDate || null); toast(fuDate ? '跟进日期已设' : '已清除跟进日期'); loadDetail(); load() }
    catch (e) { toast(errText(e), 'err') }
  }

  const afterChange = () => { load(); loadDetail() }

  if (!graph) return <div className="card"><p className="muted">正在点亮人际星图…</p></div>

  const overdue = people.filter((p) => p.next_follow_up && p.next_follow_up <= todayDate)

  return (
    <div>
      <div className="hero">
        <div className="eyebrow">NETWORK · 人际关系</div>
        <h1>人际关系</h1>
        <p className="sub">同学、老师、朋友，以及你们共同参加过的日程。每个人都是关系网络中的一个节点，关系是连线。</p>
      </div>

      <div className="grid grid-4">
        <div className="stat cyan"><div className="num">{graph.people_count}</div><div className="lbl">联系人</div></div>
        <div className="stat gold"><div className="num">{graph.edge_count}</div><div className="lbl">关系连线</div></div>
        <div className="stat violet"><div className="num">{graph.edges.filter((e) => e.kind === 'peer').length}</div><div className="lbl">显式关系</div></div>
        <div className="stat mint"><div className="num">{overdue.length}</div><div className="lbl">到期待跟进</div></div>
      </div>

      <div className="row mt16">
        {scope==='real' && <button className="btn btn-primary" onClick={() => setForm({})}>＋ 添加联系人</button>}
        <button className="btn" onClick={() => setLinking(true)} disabled={people.length < 2}>＋ 添加关系</button>
        <label className="row small muted" style={{ marginLeft: 'auto', cursor: 'pointer' }}>
          <input type="checkbox" checked={dueOnly} onChange={(e) => setDueOnly(e.target.checked)} /> 只看到期待跟进
        </label>
      </div>

      <div className="grid mt16 people-grid">
        <div className="card">
          <div className="card-head"><h3 className="card-title">关系网络</h3>
            <div className="legend"><span><i style={{ background: '#b3d2f4' }} />显式关系</span><span><i style={{ background: '#78b9d0', opacity: .72 }} />共同日程</span></div></div>
          <div className="graph-scroll"><Graph graph={graph} selectedId={selected} onSelect={setSelected} /></div>
          <p className="faint small mt8">点一颗星，查看这个人的关系。两人也有共同日程时，图上只画一条实线。</p>
        </div>

        <div className="stack">
          <div className="card">
            <div className="card-head"><h3 className="card-title">联系人</h3><span className="small muted">{people.length} 位</span></div>
            {people.length === 0 && <div className="empty">还没有联系人</div>}
            {people.map((p) => (
              <div key={p.id} role="button" tabIndex={0} onKeyDown={e=>{if(e.key==='Enter')setSelected(p.id)}} className={'card flat person-card' + (p.id === selected ? ' active' : '')} style={{ padding: 10, marginBottom: 8 }} onClick={() => setSelected(p.id)}>
                <div className="row" style={{ flexWrap: 'nowrap' }}>
                  <span className="avatar">{p.name.slice(0, 1)}</span>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <b>{p.name}</b> <span className="muted small">{p.relation}</span>
                    <div className="tl-meta">{p.relations.map((r) => <span className="chip" key={r}>{r}</span>)}{p.next_follow_up && <span className={'chip ' + (p.next_follow_up <= todayDate ? 'warn' : '')}>跟进 {p.next_follow_up}</span>}</div>
                  </div>
                </div>
              </div>
            ))}
          </div>

          {detail && (
            <div className="card" style={{ borderColor: 'var(--line-strong)' }}>
              <div className="card-head">
                <div className="row"><span className="avatar">{detail.name.slice(0, 1)}</span><div><h3 className="card-title">{detail.name}</h3><div className="muted small">{detail.relation} {detail.relations.join(' · ')}</div></div></div>
                <div className="row"><button className="btn btn-sm" onClick={() => setForm({ initial: detail })}>编辑</button><button className="btn btn-sm btn-danger" onClick={async () => { if (window.confirm(`删除联系人「${detail.name}」？将移除 ${detail.links.length} 个关联及跟进提醒，保留日程与资料。`)) { try { await api.deletePerson(detail.id); toast('已删除'); setSelected(''); load() } catch (e) { toast(errText(e), 'err') } } }}>删除</button></div>
              </div>
              {detail.contact && <div className="small muted">联系方式：{detail.contact}</div>}
              {detail.private_note && <div className="quote mt8">📝 {detail.private_note}</div>}
              <div className="row mt12">
                <label className="small muted">下次跟进</label>
                <input className="input" type="date" style={{ width: 150 }} value={fuDate} onChange={(e) => setFuDate(e.target.value)} />
                <button className="btn btn-sm btn-primary" onClick={saveFollow}>保存</button>
                {detail.next_follow_up && <button className="btn btn-sm btn-ghost" onClick={() => { setFuDate(''); }}>清空</button>}
              </div>
              {detail.links?.length > 0 && (
                <div className="mt12">
                  <div className="small muted">关系与关联</div>
                  {detail.links.map((l) => (
                    <div key={l.id} className="row-between small" style={{ padding: '4px 0' }}>
                      <span><span className="chip">{l.kind === 'peer' ? '关系' : l.kind === 'attendee' ? '共同日程' : l.kind}</span> {l.other_title} <span className="faint">{l.label}</span></span>
                      {l.kind === 'peer' && <button className="btn btn-sm btn-ghost" onClick={async () => { try { await api.deleteLink(l.id); toast('已删除关系'); afterChange() } catch (e) { toast(errText(e), 'err') } }}>解除</button>}
                    </div>
                  ))}
                </div>
              )}
              <div className="mt12">
                <div className="small muted">参与过的日程（{detail.timeline?.length || 0}）</div>
                {(!detail.timeline || detail.timeline.length === 0) ? <div className="faint small mt8">还没有共同日程。去日历里新建日程并选择同行人。</div>
                  : detail.timeline.map((e) => (
                    <div key={e.id} className="row-between small" style={{ padding: '4px 0' }}>
                      <a href={'#/record?id='+e.id}>{e.title} <span className="faint">{e.date}</span></a>
                      <span className="muted">{e.status === 'done' ? `完成 ${e.actual_minutes ?? 0} 分` : '未完成'}</span>
                    </div>
                  ))}
              </div>
            </div>
          )}
        </div>
      </div>

      {form && <PersonForm initial={form.initial} onClose={() => setForm(null)} onSaved={() => { load(); if (form.initial) loadDetail() }} />}
      {linking && <LinkForm people={people} presetA={selected} onClose={() => setLinking(false)} onDone={() => { load(); loadDetail() }} />}
    </div>
  )
}
