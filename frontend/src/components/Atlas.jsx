import { memo, useEffect, useRef, useState } from 'react'
import { api } from '../api'
import { useApp } from '../ctx'
import StarField, { ObserveButton } from './StarField'
import { useBounds, useCamera } from './space'

const groups = { grades:'学习成绩', files:'资料库', people:'人际关系', calendar:'日程与复盘' }
const config = [
  // page, label, colour, relative size, wide and narrow screen positions
  ['today','今日总览','#ffe2ac',1.18,50,47,50,46],
  ['grades','学习成绩','#92caff',1,27,29,23,27],
  ['files','资料库','#75ead9',.94,24,63,21,60],
  ['people','人际关系','#ffab95',.98,71,65,73,64],
  ['calendar','日程','#ffd78e',1,68,25,73,24],
  ['reviews','日月复盘','#d5b6ff',.62,84,43,83,40],
  ['ai','AI 助手','#92f8d4',.46,47,20,47,15],
  ['search','全局检索','#e3efff',.43,10,44,14,43],
  ['mcp','MCP 授权','#acaeff',.44,46,75,41,76],
  ['settings','设置','#b1d1f8',.39,88,70,88,79],
]
export const stars = Object.fromEntries(config.map(([id,label,color,size,x,y,mx,my]) => [id,{id,label,color,size,x,y,mx,my}]))
const blank = {nodes:[],edges:[]}
export function useAtlas(scope, focus) {
  const [state,set] = useState(blank)
  useEffect(() => {
    let revision = 0, timer
    const load = async () => {
      const mine = ++revision
      try {
        const result = await api.atlas(scope,focus)
        if (mine === revision) set({...result,scope,focus})
      } catch (error) {
        if (mine === revision) set({...blank,scope,error:error.status === 404 ? '请重启星轨以启用星图数据' : '星图未连接，点击重试'})
      }
    }
    const refresh = () => { clearTimeout(timer); timer = setTimeout(load,100) }
    const tick = setInterval(() => { if (!document.hidden) load() },60000)
    window.addEventListener('startrail:change',refresh)
    window.addEventListener('focus',refresh)
    load()
    return () => {
      revision++; clearInterval(tick); clearTimeout(timer)
      window.removeEventListener('startrail:change',refresh)
      window.removeEventListener('focus',refresh)
    }
  },[scope,focus])
  return state.scope === scope ? state : blank
}

const href = n => n.page ? '#/record?id='+n.id : '#/'+n.id
// A small, stationary scatter of pinpricks gives each primary its own patch of sky.
const Stardust = memo(function Stardust({color,seed}) {
  const ref = useRef(null)
  useEffect(()=>{
    const ctx = ref.current.getContext('2d')
    if (!ctx) return
    let state = seed+347
    const rand = () => (state = state * 16807 % 2147483647) / 2147483647
    const bell = () => rand()+rand()+rand()-1.5
    ctx.clearRect(0,0,800,400)
    for(let i=0;i<1150;i++) {
      const x=bell()*255, y=bell()*(35+rand()*70)+Math.sin(x/85)*18
      const t=Math.max(0,1-Math.hypot(x/390,y/192))
      ctx.globalAlpha=t*(.14+rand()*.84)
      ctx.fillStyle=i%5===0?'#fff':color
      ctx.beginPath();ctx.arc(400+x,200+y,.54+rand()**5*1.7,0,Math.PI*2);ctx.fill()
    }
  },[color,seed])
  return <canvas ref={ref} className="local-dust" width="800" height="400" aria-hidden="true"/>
})

function Beacon({node, data, diameter, onHover, active, local=false}) {
  const {id,x,y,label,color} = node
  const count = data.counts?.[id]
  return <a className={'atlas-node world '+(groups[id]?'principal ':'')+(active?'lit':'')} data-star={id} aria-label={label} href={href(node)} draggable="false"
    style={{left:x,top:y,'--tone':color,'--d':diameter+'px','--delay':-(node.mx%7)+'s'}}
    onMouseEnter={()=>onHover(id)} onMouseLeave={()=>onHover('')} onFocus={()=>onHover(id)} onBlur={()=>onHover('')}>
    {!local && (groups[id] || id==='today') && <Stardust color={color} seed={node.mx}/>}
    <span className="star-light" aria-hidden="true"><i/><i/></span>
    <span className="planet-caption">{label}{count > 0 && <small>{count}</small>}
      {id==='today' && !local && data.date && <em>{data.total ? `已完成 ${data.done} / ${data.total}` : '今日暂无安排'}</em>}
    </span>
  </a>
}

function Point({node, onHover, active, named, center}) {
  return <a className={'atlas-node record-star'+(active?' lit':'')+(named?' named':'')+(center?' focus-star':'')}
    data-record={node.id} draggable="false" href={href(node)} aria-label={stars[node.page].label+' · '+node.title}
    onFocus={()=>onHover(node.id)} onBlur={()=>onHover('')} onMouseEnter={()=>onHover(node.id)} onMouseLeave={()=>onHover('')}
    style={{left:node.x,top:node.y,'--tone':stars[node.page].color,'--delay':-(node.x%7)+'s'}}>
    <i/><span>{node.title}</span>
  </a>
}

// Only draw edges touching the current record. Prefer shorter links and keep
// one trace per destination even when the API supplies several relation kinds.
function adjacent(origin, points, edges) {
  if (!origin) return []
  const ids = new Set()
  for (const {source,target} of edges) {
    if (source===origin.id) ids.add(target)
    if (target===origin.id) ids.add(source)
  }
  const distance = n=>Math.hypot(n.x-origin.x,n.y-origin.y)
  return points.filter(n=>ids.has(n.id) && n!==origin).sort((a,b)=>distance(a)-distance(b)).slice(0,3)
}

function Lines({origin, targets}) {
  if (!origin || !targets.length) return null
  return <svg width="100%" height="100%" className="atlas-lines" aria-hidden="true">
    {targets.map(n=>{
      const midX=(origin.x+n.x)/2, midY=(origin.y+n.y)/2
      const bend=Math.min(62,Math.abs(n.x-origin.x)*.105)
      return <g key={origin.id+n.id} data-source={origin.id} data-target={n.id} stroke={stars[n.page].color}>
        <path pathLength="1" d={`M${origin.x} ${origin.y} Q${midX} ${midY-bend} ${n.x} ${n.y}`}/>
      </g>
    })}
  </svg>
}

function Overview({data,w,h,zoom}) {
  const [hot,hover] = useState('')
  const narrow = w < 680 && h > w
  const diameter = Math.max(32, Math.min(88,w*.109,h*.086))
  const worlds = Object.values(stars).map(s => ({...s, x:w*(narrow?s.mx:s.x)/100, y:h*(narrow?s.my:s.y)/100,
    d: Math.max(narrow?19:24,diameter*s.size)}))
  const points = []
  // Leave the lower arc clear for the label. At closer range, the outer satellites appear.
  const limit = zoom > 1.55 ? 8 : narrow || h<540 ? 3 : 5
  for (const world of worlds) {
    const rows = data.nodes.filter(n=>n.page===world.id).slice(0,limit)
    for (const [i,row] of rows.entries()) {
      const angle = [193,333,258,150,19,224,299,171][i]*Math.PI/180
      const radius = Math.min(w*.135,h*.122,world.d*(i%3===1?1.44:1.14)+9)*(i>=6?1.42:1)
      const node = {...row,x:world.x+radius*Math.cos(angle),y:world.y+radius*Math.sin(angle)}
      points.push(node)
    }
  }
  const origin = points.find(n=>n.id===hot)
  const targets = adjacent(origin,points,data.edges)
  return <>
    <Lines origin={origin} targets={targets}/>
    {points.map(n=><Point key={n.id} node={n} onHover={hover} active={n===origin || targets.includes(n) || hot===n.page} named={zoom>1.75 && targets.includes(n)}/>)}
    {worlds.map(n=><Beacon key={n.id} node={n} data={data} diameter={n.d} onHover={hover} active={hot===n.id || origin?.page===n.id || (hot==='today' && groups[n.id])}/>)}
  </>
}

const shared = { ai:['reviews','settings'], mcp:['settings','search'], settings:['ai','mcp','files'],search:Object.keys(groups), today:Object.keys(groups), calendar:['reviews'],reviews:['calendar','ai'] }
const typePage = {E:'calendar',G:'grades',P:'people',F:'files',R:'reviews'}
function Cluster({page,id,data,w,h,embedded}) {
  const [hot,hover] = useState('')
  const [batch,setBatch] = useState(0)
  const record = page === 'record'
  const type = record ? typePage[id?.[0]] || 'today' : page
  const focus = record && data.nodes.find(n=>n.id===id)
  const center = {...(focus || stars[type]),x:w/2,y:h*(embedded ? .49 : .47)}
  const compact = embedded && h < 330
  const nearby = new Set(data.edges.flatMap(e=>e.source===id?[e.target]:e.target===id?[e.source]:[]))
  const related = record ? data.nodes.filter(n=>nearby.has(n.id)) : data.nodes.filter(n=>n.page===type || (!embedded && type==='calendar' && n.page==='reviews'))
  const extra = record ? (focus ? [type] : []) : shared[type] || []
  const items = record ? related : [...extra.map(k=>stars[k]), ...related]
  const limit = record ? (compact?3:4) : compact ? 4 : w<600 ? 6 : 8
  const count = Math.max(1,Math.ceil(items.length/limit))
  const index = batch % count
  const rows = items.slice(index*limit,index*limit+limit)
  if (record && focus) rows.unshift(stars[type])
  const satellites = rows.map((n,i)=>{
    const theta = Math.PI*2*i / rows.length + (rows.length%2 ? -Math.PI/2 : 0)
    const side = w<600 || compact
    const x = side ? (i%2 ? .806 : .194) : .5+.332*Math.cos(theta)
    const half = Math.ceil(rows.length/2)
    const y = side ? (.46 + (Math.floor(i/2)-(half-1)/2)*(compact ? .39 : .235)) : .45 + (embedded ? .29 : .245)*Math.sin(theta)
    return {...n,x:w*x,y:h*y}
  })
  const highlighted = satellites.find(n=>n.page && n.id===hot)
  const origin = record && focus ? center : highlighted
  const targets = record ? (highlighted ? [highlighted] : satellites.filter(n=>n.page).slice(0,4)) : adjacent(origin,satellites,data.edges)
  const d = Math.min(compact ? 48 : 106,w*.215,h*.24)
  return <div className={'atlas-cluster'+(compact?' compact':'')}>
    <Lines origin={origin} targets={targets}/>
    {[center,...satellites].map((n,i)=> n.page
      ? <Point key={n.id} node={n} center={!i} onHover={hover} named active={hot===n.id || (highlighted && targets.includes(n))}/>
      : <Beacon key={n.id} node={n} data={data} diameter={i?Math.min(d*.47,44):d} onHover={hover} local active={hot===n.id}/>)}
    <div className="atlas-actions">
      {count>1 && <button className="atlas-more" onClick={()=>setBatch((index+1)%count)}>换一组　{index+1} / {count}</button>}
      {!embedded && <a className="atlas-go" href={'#/'+type}>进入{type==='calendar'?'日历':groups[type]}　→</a>}
    </div>
  </div>
}

function Compass({zoom,reset,z}) {
  return <div className="atlas-compass">
    <button data-zoom="out" aria-label="缩小" onClick={()=>zoom(.8)}>−</button>
    <button data-reset="" aria-label="回到中心" title="回到中心 (0)" onClick={reset}>{Math.round(z*100)}%</button>
    <button data-zoom="in" aria-label="放大" onClick={()=>zoom(1.25)}>＋</button>
  </div>
}

export default function Atlas({route,data,wide}) {
  const {scope,setScope} = useApp()
  const [category,setCategory] = useState('all')
  const open = route.page !== 'atlas'
  const overview = !open && category==='all'
  const {map,camera,zoom,reset} = useCamera(overview)
  const {w,h} = useBounds(map)
  const {x,y,z} = overview ? camera : {x:0,y:0,z:1}
  const page = open ? route.page : category
  const id = route.query.get('id')
  useEffect(()=>{
    if (open || overview) return
    const escape = e => { if (e.key==='Escape' && !document.querySelector('dialog[open]')) setCategory('all') }
    window.addEventListener('keydown',escape)
    return () => window.removeEventListener('keydown',escape)
  },[open,overview])
  const now = data.date?.replaceAll('-',' . ')
  return <>
    <StarField/>
    {!open && <header className="atlas-branding">
      <a href="#/atlas" className="brand" onClick={()=>{setCategory('all');reset()}}>
        <svg className="insignia" viewBox="0 0 48 48" fill="currentColor" aria-hidden="true"><path d="M19 3Q20 23 36 24Q20 25 19 45Q18 25 2 24Q18 23 19 3M36 1Q37 11 45 12Q37 13 36 23Q35 13 27 12Q35 11 36 1"/><circle cx="34" cy="35" r="2"/></svg>
        <span>星轨<small>STARTRAIL</small></span>
      </a>
      <a href="#/today" className="atlas-date">{now}　{data.weekday}</a>
      <div className="scope-toggle" role="group" aria-label="数据范围">
        {['real','sample'].map((s,i)=><button key={s} aria-pressed={scope===s} className={scope===s?'on':''} onClick={()=>setScope(s)}>{i?'虚构示例':'我的数据'}</button>)}
      </div>
      <ObserveButton/>
    </header>}
    <nav className="atlas-map" ref={map} inert={wide} aria-label={overview?'全景星图':'局部星图'} data-overview={overview}>
      <div className="atlas-universe" style={{transform:`translate(${x}px,${y}px) scale(${z})`,'--inverse':1/z}}>
        {overview ? <Overview key={scope} data={data} w={w} h={h} zoom={z}/> : <Cluster key={scope+page+id} w={w} h={h} page={page} id={id} data={data} embedded={open}/>}
      </div>
      {open && <div className="atlas-orbit-title">{page==='record'?'关联记录':stars[page].label+'星群'}</div>}
    </nav>
    {!open && <>
      <div className="atlas-bottom">
        <div className="atlas-tip">{overview ? <span>{data.nodes.length?'悬停小星查看关联':'拖动探索　·　滚轮缩放'}</span> : <button onClick={()=>setCategory('all')}>← 全部星群</button>}</div>
        <div className="atlas-categories" role="group" aria-label="按四类查看">
          {Object.entries({all:'全景',...groups}).map(([key,name])=><button data-category={key} key={key} aria-pressed={key===category} onClick={()=>{setCategory(key); reset()}} style={{'--tone':stars[key]?.color || '#fff'}}>{name}</button>)}
        </div>
        {overview && <Compass zoom={zoom} reset={reset} z={z}/>}
      </div>
      {scope==='sample' && !data.nodes.length && data.counts && <a href="#/settings" className="atlas-warning">暂无示例，前往设置载入 →</a>}
    </>}
    {data.error && <button className="atlas-warning" onClick={()=>window.dispatchEvent(new Event('startrail:change'))}>{data.error}</button>}
  </>
}
