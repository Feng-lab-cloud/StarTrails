import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../api'
import StarField from './StarField'
import StarBeacon from './StarBeacon'
import saturn from '../assets/saturn.webp'

const glyphs = {
  user: <><circle cx="12" cy="8" r="4"/><path d="M4.5 21a7.5 7.5 0 0 1 15 0"/></>,
  lock: <><rect x="4.5" y="10" width="15" height="11" rx="3"/><path d="M7.5 10V7a4.5 4.5 0 0 1 9 0v3M12 14v3"/></>,
  shield: <path d="m12 2 8 3v6q0 7-8 11-8-4-8-11V5zM8.5 12l2.5 2.5 5-5"/>,
  eye: <><path d="M2 12Q12-3 22 12 12 27 2 12Z"/><circle cx="12" cy="12" r="3"/></>,
  hidden: <path d="m3 3 18 18M9 5.5q7-2 13 6.5l-3 3.5M5 8l-3 4q6 8.5 13.5 6.4M10 10a3 3 0 0 0 4 4"/>,
  arrow: <path d="M3 12h17m-6-6 6 6-6 6"/>,
  play: <path d="M7 4.5v15L19 12Z"/>,
  pause: <path d="M8 5v14M16 5v14" strokeWidth="2.5"/>,
}

function Glyph({ id, size = 18 }) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{glyphs[id]}</svg>
}

function SkyScene({ children, loading }) {
  const [paused, setPaused] = useState(false)
  return <div className="access" data-paused={paused || undefined}>
    <StarField />
    <header className="access-bar">
      <div className="access-brand">
        <svg viewBox="0 0 48 48" aria-hidden="true">
          <ellipse cx="23" cy="24" rx="23" ry="9" fill="none" stroke="currentColor" strokeWidth="1.4" transform="rotate(-34 23 24)"/>
          <path fill="currentColor" d="M23 3Q25 22 39 24Q25 26 23 45Q21 26 7 24Q21 22 23 3M37 3l1.4 5L43 9.5 38.4 11 37 16l-1.5-5L31 9.5 35.5 8Z"/>
        </svg>
        星轨<span>个人数据助手</span>
      </div>
      <button className="access-pause" type="button" onClick={() => setPaused(!paused)}>
        <Glyph id={paused ? 'play' : 'pause'} size={15}/>{paused ? '恢复动效' : '暂停动效'}
      </button>
    </header>
    {loading ? children : <main className="access-stage">
      <div className="access-art" aria-hidden="true">
        <div className="access-planet">
          <div className="access-orbit"><i/><i/></div>
          <img src={saturn} alt="" draggable="false"/>
          <span className="access-sun"/><span className="access-moon"/>
        </div>
        <div className="access-wordmark">STARTRAIL</div>
      </div>
      <section className="access-panel">{children}</section>
    </main>}
  </div>
}

function Password({ confirm, register }) {
  const [visible, setVisible] = useState(false)
  const id = confirm ? 'confirm' : 'password'
  const label = confirm ? '确认密码' : '密码'
  return <div className="access-field">
    <label htmlFor={id}>{label}</label>
    <div><Glyph id={confirm ? 'shield' : 'lock'}/>
      <input id={id} name={id} type={visible ? 'text' : 'password'} required
        autoComplete={register ? 'new-password' : 'current-password'}
        placeholder={confirm ? '再次输入密码' : register ? '设置 8–128 位密码' : '请输入密码'} />
      <button type="button" aria-label={(visible ? '隐藏' : '显示') + label} onClick={() => setVisible(!visible)}>
        <Glyph id={visible ? 'hidden' : 'eye'} size={19}/>
      </button>
    </div>
  </div>
}

function Credentials({ registered, refresh, notice }) {
  const [created, setCreated] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [caps, setCaps] = useState(false)
  const register = !registered && !created
  const form = useRef(null)
  useEffect(() => {
    document.title = (register ? '注册' : '登录') + ' · 星轨'
    if (created) form.current.elements.password.focus()
  }, [register, created])

  async function submit(event) {
    event.preventDefault()
    if (busy) return
    const fields = event.currentTarget.elements
    const username = fields.username.value.trim(), password = fields.password.value
    if (register) {
      if (!/^[A-Za-z0-9\u4e00-\u9fff._-]{2,32}$/.test(username)) {
        fields.username.focus()
        return setError('账号需为 2–32 位，可用汉字、字母、数字、点、下划线或短横线。')
      }
      if (!password.trim() || [...password].length < 8 || [...password].length > 128) {
        fields.password.focus()
        return setError('密码需要 8–128 个字符，不能全为空格。')
      }
      if (password !== fields.confirm.value) {
        fields.confirm.focus()
        return setError('两次输入的密码不一致，请重新确认。')
      }
    }
    setError('')
    setBusy(true)
    try {
      if (register) {
        await api.register({ username, password })
        setCreated(username)
      } else {
        await api.login({ username, password })
        // Require a working session cookie before mounting any console component.
        await refresh('没有检测到有效会话，请允许本机 Cookie 后重新登录。', 'login')
      }
    } catch (err) {
      if (err.status === 409) return refresh('本机已注册，请用已有账号登录。')
      setError(err.message)
    } finally { setBusy(false) }
  }
  function checkCaps(e) { setCaps(e.getModifierState('CapsLock')) }
  return <form ref={form} key={register ? 'register' : 'login'} className="access-form" onSubmit={submit}
    onKeyUp={checkCaps} onKeyDown={checkCaps} onChange={() => setError('')}>
    <div className="access-kicker" aria-hidden="true"><i/>{register ? 'CREATE ACCOUNT' : 'SIGN IN'}</div>
    <h1>{register ? '注册本机账号' : '欢迎回来'}</h1>
    <p className="access-intro" role="status">{register ? '本机限一个账号，已有数据将保留。' :
      created ? '注册成功，请输入刚设置的密码登录。' : notice || '登录星轨，进入你的个人控制台。'}</p>
    <div className="access-field">
      <label htmlFor="username">账号</label>
      <div><Glyph id="user"/><input id="username" name="username" autoComplete="username" spellCheck="false" autoCapitalize="none"
        required defaultValue={created} placeholder={register ? '设置 2–32 位账号' : '请输入账号'}/></div>
    </div>
    <Password register={register}/>
    {register && <Password confirm register/>}
    {caps && <p className="access-caps" role="status">大写锁定已开启</p>}
    {error && <p className="access-error" role="alert">{error}</p>}
    <button className="access-submit" disabled={busy} type="submit">
      {busy ? (register ? '正在注册…' : '正在登录…') : (register ? '注册账号' : '登录控制台')}<Glyph id="arrow" />
    </button>
    <p className="access-foot"><Glyph id="shield" size={15}/>{register ? '请妥善保存密码，本机不提供云端找回。' : '账号和密码仅在本机验证'}</p>
  </form>
}

const loggedOut = { registered: true, authenticated: false }
const steps = ['连接本机服务', '确认登录状态', '准备页面', '准备就绪']

function Loading({ step, failure, retry, signingOut }) {
  const [slow, setSlow] = useState(false)
  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), 3500)
    return () => clearTimeout(timer)
  }, [])
  const label = signingOut ? '正在退出登录' : steps[step]
  return <main className="access-loading" data-error={!!failure || undefined}>
    <StarBeacon active={!failure && !signingOut}/>
    <h1>{failure ? (signingOut ? '退出尚未完成' : '暂时无法接入星轨') : signingOut ? '正在退出登录' : '正在接入星轨，请稍后'}</h1>
    {failure ? <><p role="alert">{failure}</p><button type="button" className="access-submit" onClick={retry}>重试</button></> : !signingOut && <>
      <div className="access-progress" role="progressbar" aria-label="接入进度" aria-valuemin={0} aria-valuemax={3} aria-valuenow={step} aria-valuetext={label}>
        <i style={{width: `${step/3*100}%`}}/>
      </div>
      <div className="access-phase" role="status">
        <span>{label}{slow && step < 3 ? '，比平时稍久…' : ''}</span><small>已完成 {step} / 3</small>
      </div>
    </>}
  </main>
}

function loadTarget(authenticated) {
  if (authenticated) return import('../App').then(module => module.default)
  const image = new Image()
  image.src = saturn
  // The form still works if its decorative artwork cannot be decoded.
  return image.decode().catch(() => undefined)
}

export default function Access() {
  const [session, setSession] = useState(null)
  const [step, setStep] = useState(0)
  const generation = useRef(0)
  const channel = useRef(null)

  const lock = useCallback(notice => {
    ++generation.current
    window.history.replaceState(null, '', location.pathname)
    window.scrollTo({ top: 0, behavior: 'instant' })
    setSession({ ...loggedOut, notice })
  }, [])

  const refresh = useCallback(async (notice = '', mode = 'quiet') => {
    const current = ++generation.current
    const start = performance.now()
    const loading = mode !== 'quiet'
    const controller = new AbortController()
    const timer = setTimeout(() => controller.abort(), 10000)
    let preparing = false
    function advance(value) {
      if (loading && current === generation.current) setStep(value)
    }
    if (loading) {
      advance(mode === 'login' ? 1 : 0)
      setSession(null)
    }
    try {
      if (mode === 'start') {
        if ((await api.health(controller.signal))?.status !== 'ok') throw new Error()
        if (current !== generation.current) return
        advance(1)
      }
      const data = await api.session(controller.signal)
      if (current !== generation.current) return
      if (typeof data?.authenticated !== 'boolean' || typeof data.registered !== 'boolean') throw new Error()
      if (data.authenticated && (!data.registered || !data.username || !Number.isFinite(data.expires_at))) throw new Error()
      preparing = true
      advance(2)
      const Console = await Promise.race([
        loadTarget(data.authenticated),
        new Promise((_, reject) => controller.signal.addEventListener('abort', () => reject(new Error()), { once: true })),
      ])
      if (current !== generation.current) return
      advance(3)
      if (loading && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
        // Let the completed bar settle for one transition; do not delay background checks.
        const minimum = mode === 'start' ? 850 : 480
        await new Promise(resolve => setTimeout(resolve, Math.max(240, minimum - (performance.now() - start))))
      }
      if (current === generation.current) setSession({ ...data, Console, notice })
    } catch (err) {
      if (current !== generation.current) return
      const failure = preparing ? '页面资源加载失败，请刷新后重试。' : err.status === 404 ?
        '请重启星轨服务，启用新版登录功能。' : '无法验证登录状态，请检查本机服务。'
      setSession({ failure, reload: preparing })
    } finally { clearTimeout(timer) }
  }, [])

  useEffect(() => {
    refresh('', 'start')
    function expire() { lock('登录已失效，请重新登录。') }
    if ('BroadcastChannel' in window) {
      channel.current = new BroadcastChannel('startrail-session')
      channel.current.onmessage = e => { if (e.data === 'logout') lock('已在其他页面退出登录。') }
    }
    window.addEventListener('startrail:unauthorized', expire)
    return () => {
      ++generation.current
      channel.current?.close()
      window.removeEventListener('startrail:unauthorized', expire)
    }
  }, [refresh, lock])

  const expiry = session?.expires_at
  useEffect(() => {
    if (!expiry) return
    const timer = setTimeout(() => lock('登录已到期，请重新登录。'), Math.max(0, expiry*1000 - Date.now()))
    function check() { if (!document.hidden) refresh('登录已失效，请重新登录。') }
    function restore(e) { if (e.persisted) check() }
    window.addEventListener('pageshow', restore)
    document.addEventListener('visibilitychange', check)
    return () => {
      clearTimeout(timer)
      window.removeEventListener('pageshow', restore)
      document.removeEventListener('visibilitychange', check)
    }
  }, [expiry, lock, refresh])

  async function logout() {
    ++generation.current
    setSession({ signingOut: true })
    try {
      await api.logout()
      channel.current?.postMessage('logout')
      lock('已安全退出，请登录后继续。')
    } catch {
      setSession({ failure: '未能确认退出，请恢复本机服务后重试。', signingOut: true })
    }
  }

  if (session?.authenticated === true) return <session.Console username={session.username} logout={logout}/>
  const loading = !session || !!session.failure || !!session.signingOut
  return <SkyScene loading={loading}>
    {loading ? <Loading step={step} failure={session?.failure} signingOut={session?.signingOut}
      retry={session?.signingOut ? logout : session?.reload ? () => location.reload() : () => refresh('', 'start')}/> :
      <Credentials registered={session.registered} notice={session.notice} refresh={refresh}/>}
  </SkyScene>
}
