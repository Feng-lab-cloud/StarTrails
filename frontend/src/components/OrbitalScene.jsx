import { useEffect, useRef } from 'react'
import './orbital.css'

// Local coordinates in equatorial radii, before the whole system is tilted.
const TAU = Math.PI * 2
const OPEN = 0.226
const DEPTH = Math.sqrt(1 - OPEN * OPEN)
const POLAR = 0.956
const LIGHT = [-0.756, -0.65, -0.078]
const SUN_ANGLE = Math.atan2(-(LIGHT[1] * OPEN + LIGHT[2] * DEPTH), -LIGHT[0])
const SUN_PLANE = -LIGHT[0] / Math.cos(SUN_ANGLE)
const clamp = x => Math.min(1, Math.max(0, x))
const mix = (a, b, t) => a + (b - a) * t

function randomSource(seed) {
  return () => {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0
    return seed / 4294967296
  }
}

function cloudNoise(random) {
  const grid = Float32Array.from({ length: 256 * 256 }, () => random() * 2 - 1)
  return (x, y) => {
    const i = Math.floor(x), j = Math.floor(y)
    const a = x - i, b = y - j
    const u = a * a * (3 - 2 * a), v = b * b * (3 - 2 * b)
    const p = i & 255, q = (i + 1) & 255
    const s = (j & 255) << 8, t = ((j + 1) & 255) << 8
    return mix(mix(grid[s + p], grid[s + q], u), mix(grid[t + p], grid[t + q], u), v)
  }
}

function glow(ctx, x, y, radius, color, intensity) {
  const g = ctx.createRadialGradient(x, y, 0, x, y, radius)
  for (const [stop, strength] of [[0, 1], [0.16, 0.62], [0.45, 0.19], [1, 0]]) {
    g.addColorStop(stop, `rgba(${color},${strength * intensity})`)
  }
  ctx.fillStyle = g
  ctx.fillRect(x - radius, y - radius, radius * 2, radius * 2)
}

// Shared radial profile for the lit rings and their shadow on the clouds.
function density(r) {
  if (r < 1.19 || r > 3.28) return 0
  if (r < 1.58) return (r - 1.19) * 0.58
  if (r < 1.64) return 0.055
  if (r < 2.16) return 0.43 + 0.48 * (r - 1.64) + 0.16 * Math.sin(39 * r)
  if (r < 2.26) return 0.035
  if (r < 2.68) return r > 2.54 && r < 2.57 ? 0.02 : 0.37 + 0.12 * Math.sin(32 * r)
  if (r > 2.78 && r < 2.81) return 0.31
  return 0.049 * (3.28 - r)
}

// Angular half-width of the planet's umbra at a given orbital radius.
function umbra(r) {
  const limit = Math.sqrt(1 - 1 / (r * r)) / SUN_PLANE
  return limit >= 1 ? 0 : Math.acos(limit)
}

function inShadow(r, angle) {
  return r < 1.7 && Math.cos(angle - SUN_ANGLE) * SUN_PLANE > Math.sqrt(1 - 1 / (r * r))
}

function paintGlobe(ctx, random) {
  const size = 512
  const texture = document.createElement('canvas')
  texture.width = texture.height = size
  const surface = texture.getContext('2d')
  const image = surface.createImageData(size, size)
  const noise = cloudNoise(random)
  const [lx, ly, lz] = LIGHT
  const sunHeight = OPEN * lz - DEPTH * ly

  for (let row = 0; row < size; row++) {
    const y = (row + 0.5) * 2 / size - 1
    for (let col = 0; col < size; col++) {
      const x = (col + 0.5) * 2 / size - 1
      const d = 1 - x * x - y * y
      if (d <= 0) continue
      const z = Math.sqrt(d)
      const h = OPEN * z - DEPTH * y
      const sun = x * lx + y * ly + z * lz

      // Project a sun ray onto the ring plane on the winter hemisphere.
      let shadow = 1
      if (h < 0) {
        const t = -h / sunHeight
        const dx = x + lx * t, dz = (z + lz * t) / DEPTH
        const r = Math.sqrt(dx * dx + dz * dz)
        shadow -= 0.71 * density(r)
      }

      // Perturb latitude at several scales before sampling the zonal winds.
      const u = Math.atan2(x, z * DEPTH + y * OPEN)
      const curl = noise(u * 4, h * 21) + 0.5 * noise(u * 13, h * 43)
      const w = h + 0.013 * curl + 0.004 * noise(u * 37 + curl, h * 94)
      const belt = 0.56 * noise(3, w * 9) + 0.32 * noise(9, w * 33) + 0.18 * noise(17, w * 102)
      const wisps = noise(u * 12 + curl, w * 60) + 0.6 * noise(u * 62, w * 185)
      const cloud = clamp(0.56 + belt * 0.68 + wisps * 0.1 + 0.09 * noise(2, w * 240))
      const grain = (random() - 0.5) * 9
      const day = Math.pow(clamp(sun + 0.053), 0.65) * shadow
      const dusk = clamp(0.51 + 1.45 * sun) * (0.59 + cloud * 0.6)
      const limb = 1 - z
      const edge = limb ** 4
      const gold = clamp(sun * 1.55)
      const haze = edge * (0.6 + 0.4 * gold) + limb ** 15 * 0.67
      const cold = (0.24 + 0.76 * clamp(x - y * 0.38)) * (limb ** 2 + edge)
      const k = (row * size + col) * 4
      image.data[k] = 5 + cloud * 7 + dusk * 28 + day * (99 + 166 * cloud) + haze * (27 + 193 * gold) + cold * 19 + grain
      image.data[k + 1] = 12 + cloud * 13 + dusk * 47 + day * (68 + 139 * cloud) + haze * (54 + 127 * gold) + cold * 71 + grain
      image.data[k + 2] = 27 + cloud * 19 + dusk * 64 + day * (42 + 91 * cloud) + haze * (90 + 38 * gold) + cold * 118 + grain
      image.data[k + 3] = 255 * clamp(d * size / 4)
    }
  }
  surface.putImageData(image, 0, 0)
  ctx.drawImage(texture, -1, -POLAR, 2, 2 * POLAR)
}

function paintRings(ctx, random, near) {
  ctx.save()
  ctx.scale(1, OPEN)
  const tint = ctx.createLinearGradient(-3, 0, 3, 0)
  for (const [position, color] of [[0, '#79aed4'], [0.12, '#fbdfb1'], [0.26, '#fff4d4'],
    [0.47, '#decbb2'], [0.65, '#94afc7'], [0.82, '#4985ae'], [1, '#b2edff']]) {
    tint.addColorStop(position, color)
  }
  const start = near ? 0 : -Math.PI
  const arc = (r, width, opacity, color) => {
    const half = umbra(r)
    const from = near && half ? SUN_ANGLE + half : start
    const to = near ? Math.PI : Math.min(0, SUN_ANGLE - half)
    ctx.beginPath()
    if (near && half > 0 && half < SUN_ANGLE) {
      ctx.arc(0, 0, r, 0, SUN_ANGLE - half)
      ctx.moveTo(r * Math.cos(from), r * Math.sin(from))
    }
    ctx.arc(0, 0, r, from, to)
    ctx.lineWidth = width
    ctx.strokeStyle = color
    ctx.globalAlpha = clamp(opacity)
    ctx.stroke()
  }
  for (let r = 1.19; r < 3.28; r += 0.0035) {
    const ripples = 0.84 + 0.22 * Math.sin(r * 151) + 0.38 * Math.sin(r * 72)
    const alpha = density(r) * ripples * (0.36 + random())
    arc(r, 0.0046, alpha * (near ? 1 : 0.81), random() < 0.15 ? '#7093b4' : tint)
  }
  for (const r of [1.27, 1.51, 1.64, 1.69, 1.94, 2.15, 2.23, 2.27, 2.59, 2.68, 2.8, 3.04]) {
    arc(r, 0.009, r > 2.8 ? 0.26 : 0.83, tint)
  }
  ctx.restore()

  // Fine static grains retain the texture even in the motion-free scene.
  ctx.save()
  const colors = ['#ffce8d', '#fff6d6', '#b4dcff', '#fffefa', '#90bbdc']
  for (let i = 0; i < 9800; i++) {
    const a = start + random() * Math.PI
    const r = i < 7200 ? 1.48 + random() * 1.34 : 1.23 + random() * 2.22
    if (random() > 0.32 + density(r) || inShadow(r, a)) continue
    const s = 0.002 + random() ** 4 * 0.012
    const y = r * OPEN * Math.sin(a) + (random() - 0.5) * (i < 7200 ? 0.025 : 0.16)
    ctx.globalAlpha = 0.19 + random() * 0.72
    ctx.fillStyle = colors[Math.floor(random() * colors.length)]
    ctx.fillRect(r * Math.cos(a), y, s, s * 0.76)
  }
  ctx.restore()
}

function paintMoon(ctx, x, y, r) {
  glow(ctx, x, y, r * 1.86, '91,158,218', 0.32)
  const g = ctx.createRadialGradient(x + r * 0.44, y + r * 0.38, 0, x + r * 0.44, y + r * 0.38, r * 1.6)
  for (const [stop, color] of [[0, '#04091b'], [0.51, '#0e1e35'], [0.74, '#355977'], [0.91, '#c1b199'], [1, '#fff1ca']]) {
    g.addColorStop(stop, color)
  }
  ctx.fillStyle = g
  ctx.beginPath()
  ctx.arc(x, y, r, 0, TAU)
  ctx.fill()
}

function paintScene(ctx) {
  const random = randomSource(3471)
  ctx.setTransform(250, 0, 0, 250, 900, 425)
  ctx.clearRect(-3.6, -1.7, 7.2, 3.4)
  glow(ctx, 0, 0, 1.63, '34,129,233', 0.52)
  glow(ctx, -0.78, -0.62, 1.26, '255,162,68', 0.47)
  glow(ctx, 0.79, -0.36, 0.58, '81,203,255', 0.34)
  paintMoon(ctx, -1.78, -1.24, 0.104)
  paintMoon(ctx, 1.27, 1.28, 0.054)
  paintRings(ctx, random, false)
  paintGlobe(ctx, random)
  paintRings(ctx, random, true)

  // A grazing sunrise, with a narrow optical streak parallel to the screen.
  ctx.save()
  ctx.translate(-0.76, -0.625)
  ctx.rotate(Math.PI / 10)
  ctx.globalCompositeOperation = 'lighter'
  glow(ctx, 0, 0, 0.5, '255,158,57', 0.37)
  glow(ctx, 0, 0, 0.165, '255,202,113', 0.84)
  glow(ctx, 0, 0, 0.045, '255,252,218', 1)
  ctx.scale(1, 0.017)
  glow(ctx, 0, 0, 0.88, '255,203,137', 0.56)
  ctx.restore()
}

function createOrbiters() {
  const random = randomSource(599114)
  return Array.from({ length: 440 }, (_, i) => {
    const r = 1.35 + random() * 1.97
    return {
      r, phase: random() * TAU, speed: 0.58 / r ** 1.5,
      height: (random() - 0.5) * (i % 4 ? 0.036 : 0.17),
      size: 0.003 + random() ** 4 * 0.009,
      color: ['#ffdb9b', '#fff6dc', '#acf0ff', '#ffffff'][i % 4],
    }
  })
}

function paintOrbiters(ctx, particles, time) {
  ctx.setTransform(150, 0, 0, 150, 540, 150)
  ctx.clearRect(-3.6, -1, 7.2, 2)
  ctx.globalCompositeOperation = 'lighter'
  for (const p of particles) {
    const a = p.phase - time * p.speed
    const x = p.r * Math.cos(a), y = p.r * OPEN * Math.sin(a) + p.height
    if ((y < 0 && x * x + (y / POLAR) ** 2 < 1) || inShadow(p.r, a)) continue
    const glint = 0.5 + 0.5 * Math.cos(p.phase * 13 + p.r * time)
    ctx.globalAlpha = 0.39 + 0.61 * glint
    ctx.fillStyle = p.color
    ctx.beginPath()
    ctx.arc(x, y, p.size, 0, TAU)
    ctx.fill()
    if (glint > 0.82 && p.size > 0.008) {
      ctx.globalAlpha = (glint - 0.82) * 4
      glow(ctx, x, y, p.size * 5.8, '197,232,255', 0.56)
    }
  }
}

// Both views use the same high-resolution plate. Only the dust needs repainting.
let plateCache
function renderPlate(ctx) {
  if (!plateCache) {
    plateCache = document.createElement('canvas')
    plateCache.width = 1800
    plateCache.height = 850
    paintScene(plateCache.getContext('2d'))
  }
  ctx.drawImage(plateCache, 0, 0)
}

export default function OrbitalScene({ immersive = false } = {}) {
  const root = useRef(null)
  const scene = useRef(null)
  const dust = useRef(null)

  useEffect(() => {
    const host = root.current
    const hero = immersive ? null : host.closest('.today-hero')
    const plate = scene.current.getContext('2d')
    const layer = dust.current.getContext('2d')
    if (!plate || !layer) return
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)')
    const particles = createOrbiters()
    let visible = false, ready = false, disposed = false
    let frame = 0, last = 0, time = 0
    function tick(now) {
      if (now - last >= 1000 / 30) {
        time += Math.min(0.08, (now - last) / 1000)
        last = now
        paintOrbiters(layer, particles, time)
      }
      frame = requestAnimationFrame(tick)
    }
    function sync() {
      if (!ready || disposed) return
      const animate = visible && !document.hidden && !reduced.matches && document.documentElement.dataset.reduce !== '1' && !hero?.hasAttribute('data-observing')
      host.toggleAttribute('data-moving', animate)
      if (animate && !frame) {
        last = performance.now()
        frame = requestAnimationFrame(tick)
      } else if (!animate && frame) {
        cancelAnimationFrame(frame)
        frame = 0
      }
    }
    const observer = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting
      sync()
    })
    observer.observe(host)
    const settings = new MutationObserver(sync)
    settings.observe(document.documentElement, { attributes: true, attributeFilter: ['data-reduce'] })
    if (hero) settings.observe(hero, { attributes: true, attributeFilter: ['data-observing'] })
    reduced.addEventListener('change', sync)
    document.addEventListener('visibilitychange', sync)
    // Skip the discarded first mount under React StrictMode.
    queueMicrotask(() => {
      if (disposed) return
      renderPlate(plate)
      paintOrbiters(layer, particles, time)
      ready = true
      sync()
    })
    return () => {
      disposed = true
      cancelAnimationFrame(frame)
      observer.disconnect()
      settings.disconnect()
      reduced.removeEventListener('change', sync)
      document.removeEventListener('visibilitychange', sync)
    }
  }, [immersive])

  return (
    <div ref={root} className={immersive ? 'orbital-scene orbital-scene--immersive' : 'orbital-scene'} aria-hidden="true">
      <div className="orbital-scene__system">
        <canvas ref={scene} width="1800" height="850" />
        <canvas ref={dust} width="1080" height="300" />
      </div>
    </div>
  )
}
