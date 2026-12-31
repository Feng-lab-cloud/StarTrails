import { useEffect, useRef, useState } from 'react'

const STORAGE = 'startrail-sidebar'
const MIN = 192
const MAX = 360
const clamp = (value, max) => Math.min(max, Math.max(MIN, Math.round(value)))

function readPreferences() {
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE))
    return { collapsed: saved?.collapsed === true, width: Number.isFinite(saved?.width) ? clamp(saved.width, MAX) : null }
  } catch {
    return { collapsed: false, width: null }
  }
}

export default function useSidebar() {
  const [prefs, setPrefs] = useState(readPreferences)
  const [viewport, setViewport] = useState(() => window.innerWidth)
  const root = useRef(null)
  const drag = useRef(null)
  const mobile = viewport <= 980
  const collapsed = !mobile && prefs.collapsed
  // Keep the saved width when a smaller window temporarily limits the panel.
  const max = Math.max(MIN, Math.min(MAX, viewport - 760))
  const width = clamp(prefs.width ?? (viewport <= 1120 ? 218 : 236), max)
  const resize = value => setPrefs(prev => ({ ...prev, width: value }))

  useEffect(() => {
    try { localStorage.setItem(STORAGE, JSON.stringify(prefs)) } catch { /* Session-only preferences. */ }
  }, [prefs])

  function stopDrag() {
    const active = drag.current
    if (!active) return
    drag.current = null
    root.current.style.removeProperty('--drag-width')
    root.current.removeAttribute('data-resizing')
    if (active.handle.hasPointerCapture(active.id)) active.handle.releasePointerCapture(active.id)
  }

  useEffect(() => {
    const onResize = () => { stopDrag(); setViewport(window.innerWidth) }
    window.addEventListener('resize', onResize)
    window.addEventListener('blur', stopDrag)
    return () => {
      window.removeEventListener('resize', onResize)
      window.removeEventListener('blur', stopDrag)
    }
  }, [])

  const position = e => clamp(e.clientX - drag.current.offset, max)
  const handle = {
    role: 'separator', tabIndex: 0, 'aria-orientation': 'vertical', 'aria-label': '调整侧边栏宽度',
    'aria-controls': 'sidebar', 'aria-valuemin': MIN, 'aria-valuemax': max, 'aria-valuenow': width,
    title: '拖动或按左右方向键调宽，双击恢复默认宽度',
    onPointerDown(e) {
      if (!e.isPrimary || e.button !== 0 || drag.current) return
      e.currentTarget.setPointerCapture(e.pointerId)
      e.currentTarget.focus({ preventScroll: true })
      drag.current = { id: e.pointerId, handle: e.currentTarget, offset: e.clientX - width }
      root.current.dataset.resizing = 'true'
    },
    onPointerMove(e) {
      // Preview directly so the page and charts aren't re-rendered on every pointer event.
      if (drag.current?.id === e.pointerId) root.current.style.setProperty('--drag-width', `${position(e)}px`)
    },
    onPointerUp(e) {
      if (drag.current?.id !== e.pointerId) return
      const next = position(e)
      stopDrag()
      if (next !== width) resize(next)
    },
    onLostPointerCapture(e) { if (drag.current?.id === e.pointerId) stopDrag() },
    onDoubleClick() { resize(null) },
    onKeyDown(e) {
      if (e.key === 'Escape' && drag.current) { e.preventDefault(); stopDrag(); return }
      const step = e.shiftKey ? 32 : 8
      const next = { ArrowLeft: width - step, ArrowRight: width + step, Home: MIN, End: max }[e.key]
      if (next == null || drag.current) return
      e.preventDefault()
      resize(clamp(next, max))
    },
  }
  return {
    root, mobile, collapsed, handle,
    style: mobile ? undefined : { '--sidebar-w': collapsed ? '72px' : `var(--drag-width, ${width}px)` },
    toggle() { stopDrag(); setPrefs(prev => ({ ...prev, collapsed: !prev.collapsed })) },
  }
}
