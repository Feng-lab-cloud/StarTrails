import { memo, useEffect, useRef, useState } from 'react'

// Render the faint stars once per viewport size. Only the brighter points twinkle.
function Night({ immersive }) {
  const canvas = useRef(null)
  useEffect(() => {
    const el = canvas.current
    const context = el.getContext('2d')
    if (!context) return
    const draw = () => {
      const w = el.clientWidth, h = el.clientHeight
      const scale = Math.min(devicePixelRatio || 1, 2)
      el.width = w * scale; el.height = h * scale
      context.setTransform(scale,0,0,scale,0,0)
      let seed = 91453
      const random = () => (seed = seed * 16807 % 2147483647) / 2147483647
      const count = Math.min(12500, Math.round(w*h / (immersive ? 245 : 413)))
      for (let i=0;i<count;i++) {
        const x = random()*w, y = random()*h
        const light = random() ** 4
        const r = .27 + .72*light
        const color = ['#e4efff','#fff','#abcfff','#fff0d8','#c5d1ed'][i%5]
        context.fillStyle = color
        context.globalAlpha = .3 + light*.62
        context.beginPath(); context.arc(x,y,r,0,Math.PI*2); context.fill()
        if (light>.78) {
          context.globalAlpha = .28
          const glow = context.createRadialGradient(x,y,0,x,y,5*r)
          glow.addColorStop(0,color); glow.addColorStop(1,'transparent')
          context.fillStyle = glow; context.fillRect(x-5*r,y-5*r,10*r,10*r)
        }
      }
    }
    const observer = new ResizeObserver(draw)
    observer.observe(el)
    return () => observer.disconnect()
  },[immersive])
  return <canvas ref={canvas} className="night-dust"/>
}

// One transform per depth plane, independent of the number of stars.
function makeStars() {
  let seed = 149
  const random = () => (seed = seed * 16807 % 2147483647) / 2147483647
  return Array.from({ length: 3 }, (_, layer) => Array.from({ length: 87 - 21 * layer }, (_, i) => ({
    left: `${random() * 100}%`, top: `${random() * 100}%`,
    width: `${(random() + 0.7) * (1 + layer * .41)}px`,
    opacity: .37 + random() * .63, animationDelay: `${-i * .71}s`, animationDuration:`${2+random()*5}s`,
    color: ['#ffebce', '#bcddff', '#fff', '#d8deff'][i % 4],
  })))
}
const stars = makeStars()

const StarField = memo(function StarField({ immersive = false }) {
  const root = useRef(null)
  useEffect(() => {
    const el = root.current
    const enabled = matchMedia('(pointer: fine) and (prefers-reduced-motion: no-preference)')
    function follow({ clientX, clientY }) {
      if (!enabled.matches || document.documentElement.dataset.reduce === '1' ||
          (!immersive && document.querySelector('.observatory[open]'))) return
      el.style.setProperty('--dx', `${(clientX / innerWidth - .5) * 38}px`)
      el.style.setProperty('--dy', `${(clientY / innerHeight - .5) * 24}px`)
    }
    window.addEventListener('pointermove', follow, { passive: true })
    return () => window.removeEventListener('pointermove', follow)
  }, [immersive])
  return <div className={'sky'+(immersive?' stargazing':'')} ref={root} aria-hidden="true">
    <Night immersive={immersive}/>
    {stars.map((plane, layer) => <div className="parallax" key={layer} style={{ '--depth': (layer + 1) / 3 }}>
      <div className="star-plane">{plane.map((s, i) => <i key={i} style={s} className={i % 7 === 0 ? 'star flare' : 'star'} />)}</div>
    </div>)}
    <i className="shoot" /><i className="shoot" /><i className="shoot" />
  </div>
})
export default StarField

export function ObserveButton() {
  const [open, setOpen] = useState(false)
  return <>
    <button data-observe="" className="observe" type="button" onClick={() => setOpen(true)} aria-haspopup="dialog">
      <svg width="16" height="16" viewBox="0 0 24 24" stroke="currentColor" strokeWidth="1.7" fill="none" aria-hidden="true"><path d="M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6"/></svg>观星
    </button>
    {open && <Observatory onClose={() => setOpen(false)} />}
  </>
}

function Observatory({ onClose }) {
  const dialog = useRef(null)
  const [showers, setShowers] = useState([])
  const counter = useRef(0)
  useEffect(() => {
    const el = dialog.current
    el.showModal()
    return () => el.close()
  }, [])
  const launch = (event) => {
    if (event.target.closest('button') || document.documentElement.dataset.reduce === '1' ||
        matchMedia('(prefers-reduced-motion: reduce)').matches) return
    const id = ++counter.current
    const { clientX: x, clientY: y } = event
    setShowers(prev => [...prev.slice(-4), { id, x, y }])
  }
  return <dialog className="observatory" ref={dialog} aria-label="观星" onClick={launch}
    onClose={e => { if (!e.currentTarget.open) onClose() }}>
    <StarField immersive />
    {showers.map(({ id, x, y }) => <div key={id} className="meteor-shower" style={{ left: x, top: y }} aria-hidden="true"
      onAnimationEnd={e => { if (e.target === e.currentTarget) setShowers(prev => prev.filter(s => s.id !== id)) }}>
      {[-84, -33, 0, 17, 54, 94].map((offset, i) => <i key={i} style={{ top: offset, '--i': i }} />)}
    </div>)}
    <button type="button" className="observe" onClick={() => dialog.current.close()}>✕　退出观星</button>
    <p>点击星空，唤起流星雨</p>
  </dialog>
}
