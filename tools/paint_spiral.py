"""Draw the oblique galaxy for the constellation view. Requires only NumPy and Pillow."""
from pathlib import Path

import numpy as np
from PIL import Image

W, H = 2800, 1800
OUTPUT = Path(__file__).resolve().parents[1] / 'frontend/src/art/spiral.webp'


def cloud(rng, size, persistence=.7, shape=(H, W)):
    """Band-limited turbulent field, normalized independently of octave count."""
    h, w = shape
    result = np.zeros(shape, np.float32)
    weight = 1.
    while size > 1:
        grid = (max(2, round(h/size)), max(2, round(w/size)))
        layer = Image.fromarray(rng.standard_normal(grid, np.float32))
        result += weight * np.asarray(layer.resize((w, h), Image.Resampling.BICUBIC))
        size *= .497
        weight *= persistence
    result -= result.mean()
    result /= result.std()
    return result


def advect(rng, u, v, size, persistence):
    """Bilinearly sample gas from an unwound disk without a polar seam."""
    x, y = u - u.min(), v - v.min()
    field = cloud(rng, size, persistence, (int(y.max())+2, int(x.max())+2))
    i, j = x.astype(np.int32), y.astype(np.int32)
    x -= i
    y -= j
    return ((1-x)*field[j, i] + x*field[j, i+1])*(1-y) + (
        (1-x)*field[j+1, i] + x*field[j+1, i+1])*y


def bell(x):
    return np.exp(-x*x)


def fade(x):
    t = x.clip(0, 1)
    return t*t*(3-2*t)


def disk(rng):
    y, x = np.ogrid[:H, :W]
    x, y = x.astype(np.float32)-(W-1)/2, y.astype(np.float32)-(H-1)/2
    c, s = np.float32(np.cos(np.deg2rad(16))), np.float32(np.sin(np.deg2rad(16)))
    a, b = x*c-y*s, (x*s+y*c)/.52
    r = np.hypot(a, b)
    bulge = np.hypot(a, b*.72)
    vortices, drift = cloud(rng, 310, .56), cloud(rng, 148, .59)
    eddies = cloud(rng, 38, .67)
    # Differential rotation stretches knots along the local tangent. Vary
    # the shear and the displacement between generations of gas and dust.
    twist = 1.76*np.log((r*r+183**2)/(893**2+183**2)) - .25
    theta = np.arctan2(b, a)
    bend = .12*np.sin(theta*3+r/135) + .08*np.sin(theta-r/231)
    phase = theta - twist + bend + .12*vortices + .059*drift
    angle = theta - twist*.81 + .052*vortices
    u, v = r*np.cos(angle)*.69, r*np.sin(angle)*.69
    gas = advect(rng, u+13*drift, v-15*drift, 156, .72)
    dust = advect(rng, u-12*drift+8*eddies, v+14*drift, 103, .75)
    fine = advect(rng, u+6*eddies, v+7*eddies, 32, .75)
    del u, v, angle, theta, bend
    grain = cloud(rng, 14, .81)
    tint = cloud(rng, 252, .57)
    # Spiral density waves and transient offshoots, with the dust shock
    # displaced toward the leading edge of each luminous arm.
    wave = phase + .10*gas + .053*eddies
    arm = bell(np.sin(wave)/.34)
    spread = bell(np.sin(phase+.07*drift)/.65)
    spur = bell(np.sin(wave+.95+.27*vortices-.00075*(r-690))/.25)
    spur *= fade(.53+.38*drift+.21*gas)
    outer = fade((1430-r+42*vortices)/635)
    inner = fade((r-130)/235)
    body = outer*(.31+.77*bell((r-465)/610))
    mass = body*(.11+.30*spread+.57*arm+.58*spur)*(.14+.86*inner)
    ridge = phase-.32+.15*dust+.059*eddies+.04*drift
    lanes = (1.25*bell(np.sin(ridge)/.17) + .58*bell(np.sin(ridge-.31+.06*gas)/.103)
             + .55*bell(np.sin(ridge+1.18+.2*drift)/.21))
    optical = (.23+lanes)*np.exp(.69*dust+.29*fine+.23*grain)
    optical *= fade((r-82)/190)*outer*(1.25+.44*np.tanh(b/200))
    through = .048+.952*np.exp(-optical)
    light = mass*np.exp(.43*gas+.28*drift+.17*fine+.19*grain)*through
    young = inner*light*fade(.38+.4*gas+.24*fine+.18*grain)
    violet = fade(.29+.47*tint-.24*vortices+.16*gas)
    clusters = cloud(rng, 60, .69)
    hydrogen = inner*light*fade((clusters+.32*gas+.37*grain-1.61)*.87)
    rose = hydrogen*(.6+1.5*fade((clusters+.4*fine-2.12)*1.3))
    # The spheroidal nucleus protrudes above the absorbing plane.
    old = (.22+.78*through)*np.exp(-bulge/247)
    core = np.exp(-bulge/104)*(.50+.50*through)
    point = np.exp(-np.hypot(a, b*.60)/31)
    rgb = np.zeros((H, W, 3), np.float32)

    def add(color, flux):
        for channel, power in enumerate(color):
            rgb[:, :, channel] += power*flux

    add((3, 5, 13), 1)
    add((2, 4, 9), np.exp(.43*vortices+.22*drift)*bell(r/1950))
    add((7, 11, 28), bell(r/1000)*(.41+.59*through))
    add((14, 22, 56), body*(.16+spread)*(.20+.80*through)*(.22+.78*inner))
    add((26, 58, 109), light)
    add((17, 27, 49), young)
    add((46, 2, 23), violet*(light+.3*inner*body*spread))
    add((4, 35, 23), fade(.5-.46*tint+.27*drift)*light)
    add((74, 74, 69), young*fade(.14+.31*fine+.20*grain))
    add((171, 16, 57), rose)
    add((39, 56, 98), inner*mass*bell((optical-.51)/.38)*fade(.34+.27*gas+.25*grain))
    add((49, 23, 12), bell((optical-.68)/.53)*body*(1-.64*inner))
    add((90, 68, 60), old)
    add((244, 146, 65), core)
    add((712, 530, 362), point)
    density = np.minimum(1., .046+.60*light+.32*young+.32*old+.038*body)
    rgb *= 1 + (.027+.04*inner*outer)[:, :, None]*rng.standard_normal((H,W,1),np.float32)
    return rgb, density, old


def stars(rng, rgb, density, old):
    """Resolve individual stars with subpixel PSFs and broad scattering wings."""
    for count, strength, sigma, radius in [(1600000, 99, .45, 1), (172000, 214, .57, 2),
                                           (16100, 368, .77, 3), (1210, 593, 1.08, 4)]:
        x = rng.integers(radius, W-radius, count)
        y = rng.integers(radius, H-radius, count)
        odds = density[y, x] if radius < 3 else .15+.32*density[y, x]
        keep = rng.random(count) < odds
        x, y = x[keep], y[keep]
        n = x.size
        warm = rng.random(n)**2 + .45*old[y, x]
        hue = np.stack([.47+.93*warm, .69+.50*warm-.64*np.maximum(warm-.59,0),
                        1.49-1.05*warm], axis=1).clip(.43, 1)
        power = strength*(.25+.9*rng.random(n)**2.7)
        if radius <= 2:
            power *= .95+.60*density[y, x]
        light = power[:, None]*hue
        width = sigma*rng.uniform(.8, 1.25, n)
        dx, dy = rng.uniform(-.5, .5, (2, n))
        for j in range(-radius, radius+1):
            for i in range(-radius, radius+1):
                profile = np.exp(-.5*((i-dx)**2+(j-dy)**2)/width**2)
                np.add.at(rgb, (y+j, x+i), light*profile[:, None])
        for k in np.flatnonzero(power > 200):
            scale = power[k]/96
            side = min(round(8*scale), x[k], y[k], W-1-x[k], H-1-y[k])
            yy, xx = np.ogrid[-side:side+1, -side:side+1]
            dist = np.hypot(xx-dx[k], yy-dy[k])/scale
            bloom = .18*np.exp(-dist*1.4) + .016*bell(dist/3.6)
            rgb[y[k]-side:y[k]+side+1, x[k]-side:x[k]+side+1] += bloom[:, :, None]*light[k]


def main():
    rng = np.random.default_rng(38750)
    rgb, density, old = disk(rng)
    stars(rng, rgb, density, old)
    rgb = 255*(1-np.exp(-rgb/255))
    rgb += rng.standard_normal((H,W,1), np.float32)*(.75+2.4*density[:, :, None])
    plate = Image.fromarray(np.clip(np.rint(rgb), 0, 255).astype(np.uint8))
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    plate.save(OUTPUT, format='WEBP', quality=89, method=6)
    with Image.open(OUTPUT) as stored:
        stored.load()
        assert stored.format == 'WEBP' and stored.size == (W, H)
        print(stored.format, stored.size, OUTPUT.stat().st_size, 'bytes')


if __name__ == '__main__':
    main()
