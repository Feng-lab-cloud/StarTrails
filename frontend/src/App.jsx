import { useEffect, useMemo, useRef, useState } from 'react'
import { api } from './api'
import { AppCtx } from './ctx'
import { useAtlas } from './components/Atlas'
import useSidebar from './components/useSidebar'
import StarField, { ObserveButton } from './components/StarField'
import Today from './pages/Today'
import Grades from './pages/Grades'
import Calendar from './pages/Calendar'
import People from './pages/People'
import Settings from './pages/Settings'
import Search from './pages/Search'
import Files from './pages/Files'
import Archives from './pages/Archives'
import Reviews from './pages/Reviews'
import AiCenter from './pages/AiCenter'
import McpCenter from './pages/McpCenter'
import RecordDetail from './pages/RecordDetail'

const ALL = { overview: Today, today: Today, grades: Grades, calendar: Calendar, people: People, settings: Settings, search: Search,
  files: Files, archives: Archives, reviews: Reviews, ai: AiCenter, mcp: McpCenter, record: RecordDetail }

const PAGES = {
  overview: { name: '总览', eyebrow: 'OVERVIEW' },
  today: { name: '今日行动', eyebrow: 'TODAY' },
  grades: { name: '学习成绩', eyebrow: 'ACADEMICS' },
  files: { name: '云资料库', eyebrow: 'LIBRARY' },
  archives: { name: '私密档案馆', eyebrow: 'ARCHIVE' },
  people: { name: '人际关系', eyebrow: 'NETWORK' },
  calendar: { name: '日程计划', eyebrow: 'CALENDAR' },
  reviews: { name: '日月复盘', eyebrow: 'REVIEWS' },
  ai: { name: 'AI 助手', eyebrow: 'INTELLIGENCE' },
  mcp: { name: 'MCP 授权', eyebrow: 'CONNECTIONS' },
  search: { name: '全局检索', eyebrow: 'SEARCH' },
  settings: { name: '设置', eyebrow: 'SETTINGS' },
  record: { name: '记录详情', eyebrow: 'RECORD' },
}

const NAV = [
  { label: '工作台', items: [
    { id: 'overview', label: '总览', tone: 'gold', icon: 'grid' },
    { id: 'calendar', label: '日程计划', tone: 'amber', icon: 'calendar' },
    { id: 'reviews', label: '日月复盘', tone: 'violet', icon: 'review' },
  ] },
  { label: '个人数据', items: [
    { id: 'grades', label: '学习成绩', tone: 'blue', icon: 'book' },
    { id: 'files', label: '云资料库', tone: 'teal', icon: 'folder' },
    { id: 'archives', label: '私密档案馆', tone: 'violet', icon: 'archive' },
    { id: 'people', label: '人际关系', tone: 'coral', icon: 'people' },
  ] },
  { label: '智能与连接', items: [
    { id: 'ai', label: 'AI 助手', tone: 'mint', icon: 'spark' },
    { id: 'mcp', label: 'MCP 授权', tone: 'indigo', icon: 'plug' },
  ] },
  { label: '系统', items: [
    { id: 'search', label: '全局检索', tone: 'slate', icon: 'search' },
    { id: 'settings', label: '设置与备份', tone: 'slate', icon: 'settings' },
  ] },
]

const TABS = ['overview', 'grades', 'files', 'people', 'calendar']

const ICONS = {
  grid: <><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/></>,
  calendar: <><rect x="3" y="5" width="18" height="16" rx="2.5"/><path d="M7 3v4m10-4v4M3 10h18m-13 5h2m4 0h3"/></>,
  review: <><path d="M5 4h14a1.5 1.5 0 0 1 1.5 1.5v13A1.5 1.5 0 0 1 19 20H5a1.5 1.5 0 0 1-1.5-1.5v-13A1.5 1.5 0 0 1 5 4Z"/><path d="M8 9h8m-8 4h8m-8 4h5"/></>,
  book: <><path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v15H6.5A2.5 2.5 0 0 0 4 20.5z"/><path d="M4 20.5A2.5 2.5 0 0 1 6.5 18H20v3H6.5A2.5 2.5 0 0 1 4 20.5ZM8 7h7m-7 4h5"/></>,
  folder: <><path d="M3 7a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><path d="M3 10h18"/></>,
  archive: <><rect x="3" y="3.5" width="18" height="5" rx="1.4"/><path d="M5 8.5v10A2 2 0 0 0 7 20.5h10a2 2 0 0 0 2-2v-10M9.5 12.5h5"/><path d="m12 3.5.6 1.4 1.4.6-1.4.6-.6 1.4-.6-1.4-1.4-.6 1.4-.6z" fill="currentColor" stroke="none"/></>,
  people: <><circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0M16 4.8a3.5 3.5 0 0 1 0 6.4M18 14a5 5 0 0 1 3.5 6"/></>,
  spark: <><path d="m12 3 1.9 5.8L20 11l-6.1 2.2L12 19l-1.9-5.8L4 11l6.1-2.2z"/><path d="m19 3 .5 1.5L21 5l-1.5.5L19 7l-.5-1.5L17 5l1.5-.5z"/></>,
  plug: <><path d="M9 3v5m6-5v5M6 8h12v3a6 6 0 0 1-12 0zM12 17v4"/></>,
  search: <><circle cx="10.5" cy="10.5" r="7"/><path d="m16 16 5 5"/></>,
  settings: <><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1-2.8 2.8-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.5v.2h-4v-.2a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.9.3l-.1.1L4.1 17l.1-.1a1.7 1.7 0 0 0 .3-1.9 1.7 1.7 0 0 0-1.5-1H2.8v-4H3a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.9L4.1 7 7 4.1l.1.1a1.7 1.7 0 0 0 1.9.3A1.7 1.7 0 0 0 10 3V2.8h4V3a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.9-.3l.1-.1L19.9 7l-.1.1a1.7 1.7 0 0 0-.3 1.9 1.7 1.7 0 0 0 1.5 1h.2v4H21a1.7 1.7 0 0 0-1.6 1Z"/></>,
  menu: <path d="M4 7h16M4 12h16M4 17h16"/>,
  panel: <><rect x="2.5" y="4" width="19" height="16" rx="3"/><path d="M9 4v16m7-11-3 3 3 3"/></>,
  more: <><circle cx="5" cy="12" r="1.2" fill="currentColor" stroke="none"/><circle cx="12" cy="12" r="1.2" fill="currentColor" stroke="none"/><circle cx="19" cy="12" r="1.2" fill="currentColor" stroke="none"/></>,
  close: <path d="m6 6 12 12M18 6 6 18"/>,
}

function Icon({ name, size = 18 }) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{ICONS[name] || ICONS.grid}</svg>
}

function parseHash() {
  const [path, query = ''] = location.hash.replace(/^#\/?/, '').split('?')
  const page = (!path || path === 'atlas' || !Object.hasOwn(ALL, path)) ? 'overview' : path
  return { page, query: new URLSearchParams(query) }
}

const go = page => { location.hash = '#/' + page }
const home = () => go('overview')

export default function App({ username, logout }) {
  const [route, setRoute] = useState(parseHash)
  const [scope, setScope] = useState(() => localStorage.getItem('startrail-scope') === 'sample' ? 'sample' : 'real')
  const [settings, setSettings] = useState(null)
  const [toasts, setToasts] = useState([])
  const [menuOpen, setMenuOpen] = useState(false)
  const sidebar = useSidebar()
  const toggleLabel = sidebar.collapsed ? '展开侧边栏' : '收起侧边栏'
  useEffect(() => { if (!sidebar.mobile) setMenuOpen(false) }, [sidebar.mobile])
  const [query, setQuery] = useState('')
  const idRef = useRef(1)
  const mainRef = useRef(null)
  const Page = ALL[route.page] || Today
  const routeKey = route.page + scope + route.query.toString()
  const atlas = useAtlas(scope, route.page === 'record' ? route.query.get('id') : '')
  const toast = (msg, type = 'ok') => {
    const id = idRef.current++
    setToasts([{ id, msg, type }])
    setTimeout(() => setToasts(t => t.filter(x => x.id !== id)), type === 'err' ? 4600 : 2200)
  }
  const reloadSettings = async () => {
    try { setSettings(await api.getSettings()) }
    catch { toast('无法读取设置，请检查本地服务', 'err') }
  }
  useEffect(() => {
    reloadSettings()
    const onHash = () => setRoute(parseHash())
    const escape = e => {
      if (e.key === 'Escape' && !e.defaultPrevented && !e.repeat && !document.querySelector('.modal-back,dialog[open]') && route.page !== 'overview') home()
    }
    window.addEventListener('hashchange', onHash)
    window.addEventListener('keydown', escape)
    return () => { window.removeEventListener('hashchange', onHash); window.removeEventListener('keydown', escape) }
  }, [route.page])
  useEffect(() => {
    if (settings) document.documentElement.dataset.reduce = settings.reduce_motion ? '1' : '0'
  }, [settings])
  useEffect(() => { localStorage.setItem('startrail-scope', scope); setToasts([]) }, [scope])
  useEffect(() => {
    setMenuOpen(false)
    setQuery(route.page === 'search' ? route.query.get('q') || '' : '')
    window.scrollTo({ top: 0, behavior: 'instant' })
    document.title = `${PAGES[route.page]?.name || '控制台'} · 星轨`
  }, [routeKey])
  const ctx = useMemo(() => ({ scope, setScope, settings, reloadSettings, toast, go }), [scope, settings])
  const meta = PAGES[route.page] || PAGES.overview
  const submitSearch = e => {
    e.preventDefault()
    go('search' + (query.trim() ? '?q=' + encodeURIComponent(query.trim()) : ''))
  }
  const nav = (mobile = false) => <nav className={mobile ? 'c-mobile-sections' : 'c-sections'} aria-label="功能导航">
    {NAV.map(group => <div className="c-nav-group" key={group.label}>
      <div className="c-nav-label">{group.label}</div>
      {group.items.map(item => <a key={item.id} href={'#/' + item.id} aria-current={route.page === item.id ? 'page' : undefined}
        aria-label={item.label} title={sidebar.collapsed ? item.label : undefined}
        className={'c-nav-item tone-' + item.tone + (route.page === item.id ? ' active' : '')} onClick={() => setMenuOpen(false)}>
        <span className="c-nav-icon"><Icon name={item.icon}/></span><span>{item.label}</span>
        {route.page === item.id && <i className="c-nav-marker"/>}
      </a>)}
    </div>)}
  </nav>

  return <AppCtx.Provider value={ctx}>
    <div className="console" data-page={route.page} ref={sidebar.root} style={sidebar.style} data-collapsed={sidebar.collapsed || undefined}>
      <StarField />
      <div className="star-horizon" aria-hidden="true"><i /></div>
      <div className="c-layout">
        <aside id="sidebar" className={'c-sidebar' + (menuOpen ? ' open' : '')} aria-label="侧边导航" inert={sidebar.mobile && !menuOpen}>
          <div className="c-brand-row">
            <a className="c-brand" aria-label="星轨总览" href="#/overview" onClick={() => setMenuOpen(false)}>
              <span className="c-logo" aria-hidden="true"><svg viewBox="0 0 36 36" fill="none"><path d="M18 2.5 21.5 13 32 16.5 21.5 20 18 30.5 14.5 20 4 16.5l10.5-3.5z" fill="currentColor"/><path d="m28 4 .9 3.1L32 8l-3.1.9L28 12l-.9-3.1L24 8l3.1-.9z" fill="currentColor" opacity=".6"/></svg></span>
              <span>星轨<small>STARTRAIL</small></span>
            </a>
            {!sidebar.mobile && <button className="c-sidebar-toggle" type="button" title={toggleLabel} aria-label={toggleLabel}
              aria-expanded={!sidebar.collapsed} aria-controls="sidebar" onClick={sidebar.toggle}><Icon name="panel"/></button>}
            <button className="c-drawer-close" type="button" aria-label="关闭导航" onClick={() => setMenuOpen(false)}><Icon name="close"/></button>
          </div>
          {nav()}
          <div className="c-side-foot">
            <div className="c-account">
              <div><strong title={username}>{username}</strong><small>{scope === 'sample' ? '虚构示例' : '本地数据空间'}</small></div>
              <button type="button" aria-label="退出登录" title="退出登录" onClick={logout}>
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M10 4H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h5m0-8h11m-4-4 4 4-4 4"/></svg>
              </button>
            </div>
          </div>
        </aside>
        {!sidebar.mobile && !sidebar.collapsed && <div className="c-sidebar-resizer" {...sidebar.handle}/>}
        {menuOpen && <button type="button" className="c-drawer-scrim" aria-label="关闭导航" onClick={() => setMenuOpen(false)}/>}
        <div className="c-workspace">
          <header className="c-topbar">
            <button type="button" className="c-menu-btn" aria-label="打开全部功能" aria-expanded={menuOpen} onClick={() => setMenuOpen(true)}><Icon name="menu" size={20}/></button>
            <div className="c-crumb"><span>控制台</span><i>/</i><strong>{meta.name}</strong></div>
            <form className="c-search" role="search" onSubmit={submitSearch}>
              <Icon name="search" size={16}/>
              <input aria-label="全局搜索" value={query} onChange={e => setQuery(e.target.value)} placeholder="搜索成绩、资料、联系人…" />
              <kbd>↵</kbd>
            </form>
            <div className="c-top-actions">
              <span className="c-live-pill"><i/>本地运行</span>
              <div className="scope-toggle" role="group" aria-label="数据范围">
                <button type="button" className={scope === 'real' ? 'on' : ''} aria-pressed={scope === 'real'} onClick={() => setScope('real')}>我的数据</button>
                <button type="button" className={scope === 'sample' ? 'on' : ''} aria-pressed={scope === 'sample'} onClick={() => setScope('sample')}>虚构示例</button>
              </div>
              <ObserveButton />
            </div>
          </header>
          <main className="c-main" ref={mainRef} tabIndex={-1}>
            {scope === 'sample' && ['reviews','files','archives','ai','mcp'].includes(route.page)
              ? <section className="card console-notice"><h2>当前是虚构示例</h2><p>示例只包含成绩、日历与联系人。复盘、资料和授权仅在「我的数据」中可用。</p><button className="btn" onClick={() => setScope('real')}>切回我的数据</button></section>
              : <Page key={routeKey} query={route.query} atlas={Page === Today ? atlas : undefined} />}
          </main>
        </div>
        <nav className="c-tabbar" aria-label="快捷导航">
          {TABS.map(id => {
            const item = NAV.flatMap(g => g.items).find(x => x.id === id)
            return <a key={id} href={'#/' + id} aria-current={route.page === id ? 'page' : undefined} className={route.page === id ? 'active' : ''}><Icon name={item.icon} size={19}/><span>{id === 'overview' ? '总览' : item.label.replace('云资料库', '资料库')}</span></a>
          })}
          <button type="button" onClick={() => setMenuOpen(true)} aria-expanded={menuOpen}><Icon name="more" size={19}/><span>更多</span></button>
        </nav>
      </div>
      <div id="dialog-root" />
      <div className="toast-wrap" aria-live="polite">
        {toasts.map(t => <div key={t.id} className={'toast ' + t.type}>
          {t.type === 'complete' && <div className="nova" aria-hidden="true">{Array.from({ length: 22 }, (_, i) => <i key={i} style={{ '--angle': `${i * 137.5}deg`, '--reach': `${66 + i % 5 * 23}px` }} />)}</div>}
          {t.msg}
        </div>)}
      </div>
    </div>
  </AppCtx.Provider>
}
