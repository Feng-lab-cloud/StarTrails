import { memo } from 'react'

// Keep each orbit stable when the login phase changes. Staggering the start
// times puts some stars near the core even during a very fast local launch.
function makeDust() {
  let seed = 713
  const random = () => (seed = seed * 16807 % 2147483647) / 2147483647
  return Array.from({ length: 112 }, (_, index) => {
    const duration = 1.55 + random() * 2.1
    const depth = random()
    return {
      '--angle': `${(index * 137.508) % 360}deg`,
      '--sweep': `${18 + random() * 44}deg`,
      '--reach': .5 + random() * .6,
      '--size': `${1.65 + depth ** 2 * 2.15}px`,
      '--light': .54 + depth * .46,
      '--tail': `${5 + depth ** 3 * 24}px`,
      '--period': `${duration}s`, '--delay': `${-random() * duration}s`,
      color: ['#bbdfff', '#e3f1ff', '#91bbff', '#b5c4ff', '#fff5e4'][index % 5],
    }
  })
}

const dust = makeDust()

export default memo(function StarBeacon({ active }) {
  return <div className="access-beacon" aria-hidden="true">
    {active && <div className="access-infall">
      {dust.map((style, index) => <i key={index} style={style}/>)}
    </div>}
    <div className="access-track"><i/></div>
    <div className="access-track"><i/></div>
    <svg className="access-crest" viewBox="-100 -100 200 200" fill="none">
      <defs>
        <linearGradient id="crest-light" x1="0" y1="0" x2=".6" y2="1">
          <stop stopColor="#fff"/><stop offset=".58" stopColor="#cce9ff"/><stop offset="1" stopColor="#75aaf5"/>
        </linearGradient>
        <linearGradient id="crest-dark" x1="0" y1="1" x2="1" y2="0">
          <stop stopColor="#234380"/><stop offset=".5" stopColor="#5387d3"/><stop offset="1" stopColor="#e1faff"/>
        </linearGradient>
        <linearGradient id="crest-orbit">
          <stop stopColor="#92beff"/><stop offset=".27" stopColor="#fff"/><stop offset=".49" stopColor="#bcdaff"/>
          <stop offset=".83" stopColor="#719dde"/><stop offset="1" stopColor="#e5f7ff"/>
        </linearGradient>
        <radialGradient id="crest-glow">
          <stop stopColor="#fff"/><stop offset=".17" stopColor="#e6f9ff"/>
          <stop offset=".42" stopColor="#8cdcff" stopOpacity=".7"/><stop offset="1" stopColor="#529dff" stopOpacity="0"/>
        </radialGradient>
        <g id="crest-ray">
          <path d="M0 -84L17 -17L0 0Z" fill="url(#crest-dark)"/>
          <path d="M0 -84L-17 -17L0 0Z" fill="url(#crest-light)"/>
          <path d="M-17 -17L0 -84L17 -17M0 -84V-9" stroke="#f0fbff" strokeWidth="1.2"/>
        </g>
      </defs>
      <g transform="rotate(-29)">
        <ellipse rx="91" ry="24" stroke="#93c7ff" strokeWidth="1.6" opacity=".7"/>
        <path d="M-91 0C-91 -27 55 -33 86 -8C51 -29 -87 -22 -91 0" fill="url(#crest-orbit)"/>
      </g>
      <g transform="rotate(12)">
        <path d="M-36 -36L0 -17L36 -36L17 0L36 36L0 17L-36 36L-17 0Z" fill="url(#crest-dark)"/>
        <use href="#crest-ray"/><use href="#crest-ray" transform="rotate(180)"/>
        <path d="M-65 0L-17 -17L0 0L17 17L65 0Z" fill="url(#crest-dark)"/>
        <path d="M-65 0L-17 17L0 0L17 -17L65 0Z" fill="url(#crest-light)"/>
        <path d="M-17 -17L-65 0L-17 17M17 -17L65 0L17 17M-65 0H65" stroke="#d4eeff"/>
        <path d="M0 -23L6 -6L23 0L6 6L0 23L-6 6L-23 0L-6 -6Z" fill="#183867" stroke="#eefaff"/>
      </g>
      <g transform="rotate(-29)">
        <path d="M-91 0C-91 38 91 26 91 0C91 34 -91 45 -91 0Z" fill="#0b204a" opacity=".86"/>
        <path d="M-91 -1C-90 32 88 24 91 -1C93 32 -95 44 -91 -1Z" fill="url(#crest-orbit)"/>
        <path d="M-84 9Q-65 25 -8 21" stroke="white" strokeWidth="1.2"/>
      </g>
      <path d="M-44 -58Q-43 -46 -33 -45Q-43 -44 -44 -32Q-45 -44 -55 -45Q-45 -46 -44 -58Z" fill="#f6fcff"/>
      <g className="access-core">
        <circle r="27" fill="url(#crest-glow)"/>
        <path d="M0 -15L3 -3L13 0L3 3L0 15L-3 3L-13 0L-3 -3Z" transform="rotate(12)" fill="white"/>
      </g>
    </svg>
  </div>
})
