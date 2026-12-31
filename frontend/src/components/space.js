import { useEffect, useRef, useState } from 'react'

const origin = { x: 0, y: 0, z: 1 }
const clamp = (v, max) => Math.min(max, Math.max(-max, v))
const midpoint = pts => ({ x: (pts[0].x + pts[1].x) / 2, y: (pts[0].y + pts[1].y) / 2 })
const span = pts => Math.max(1, Math.hypot(pts[0].x-pts[1].x, pts[0].y-pts[1].y))

// Coordinates are relative to the middle of the viewport. Keep the point under the cursor fixed.
export function useCamera(enabled) {
  const map = useRef(null)
  const view = useRef(origin)
  const [camera, setCamera] = useState(origin)
  function move(x, y, z) {
    const next = { x: clamp(x, innerWidth * (z - .38) / 2), y: clamp(y, innerHeight * (z - .38) / 2), z }
    view.current = next
    setCamera(next)
  }
  function zoom(factor, pivot = origin, to = pivot) {
    const { x, y, z } = view.current
    const size = Math.min(3.8, Math.max(.78, z * factor))
    move(to.x + (x-pivot.x)*size/z, to.y + (y-pivot.y)*size/z, size)
  }
  function reset() { move(0,0,1) }
  useEffect(() => {
    const el = map.current
    if (!enabled) return
    const points = new Map()
    let start, dragging = false
    const coord = e => ({ x:e.clientX - innerWidth/2, y:e.clientY - innerHeight/2 })
    const wheel = e => {
      e.preventDefault()
      zoom(Math.exp(-clamp(e.deltaY * (e.deltaMode ? 15 : 1), 160) * .0018), coord(e))
    }
    function down(e) {
      if (e.button !== 0 || points.size >= 2) return
      if (!points.size) { start = coord(e); dragging = false }
      points.set(e.pointerId, coord(e))
      if (points.size === 2) dragging = true
    }
    function drag(e) {
      if (!points.has(e.pointerId)) return
      const a = points.get(e.pointerId), b = coord(e)
      if (!dragging && Math.hypot(b.x-start.x,b.y-start.y) < 6) return
      dragging = true
      el.setPointerCapture(e.pointerId)
      el.dataset.dragging = 'true'
      const prev = [...points.values()]
      points.set(e.pointerId, b)
      const next = [...points.values()]
      if (next.length === 2) zoom(span(next) / span(prev), midpoint(prev), midpoint(next))
      else move(view.current.x+b.x-a.x,view.current.y+b.y-a.y,view.current.z)
    }
    function up(e) {
      points.delete(e.pointerId)
      if (!points.size) delete el.dataset.dragging
    }
    function click(e) {
      if (dragging && e.detail) { e.stopPropagation(); e.preventDefault() }
    }
    function keyboard(e) {
      if (e.altKey || e.ctrlKey || e.metaKey || document.querySelector('dialog[open]')) return
      const {x,y,z} = view.current
      if (e.key === '+' || e.key === '=') zoom(1.24)
      else if (e.key === '-') zoom(.8)
      else if (e.key === '0' || e.key === 'Escape') reset()
      else if (e.key.startsWith('Arrow')) move(x+(e.key==='ArrowLeft'?65:e.key==='ArrowRight'?-65:0), y+(e.key==='ArrowUp'?65:e.key==='ArrowDown'?-65:0),z)
      else return
      e.preventDefault()
    }
    const bindings = [[el,'pointerdown',down],[window,'pointermove',drag],[window,'pointerup',up],[window,'pointercancel',up],[el,'click',click,true],[el,'wheel',wheel,{passive:false}],[window,'keydown',keyboard],[window,'resize',reset]]
    for (const [target,...args] of bindings) target.addEventListener(...args)
    return () => { for (const [target,...args] of bindings) target.removeEventListener(...args); delete el.dataset.dragging }
  }, [enabled])
  return {map, camera, zoom, reset}
}

export function useBounds(ref) {
  const [size,set] = useState({w:innerWidth,h:innerHeight})
  useEffect(() => {
    const observer = new ResizeObserver(([{contentRect:r}]) => set({w:r.width,h:r.height}))
    observer.observe(ref.current)
    return () => observer.disconnect()
  }, [ref])
  return size
}
