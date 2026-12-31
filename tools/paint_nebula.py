"""Render the static Milky Way plate with NumPy and Pillow, entirely offline."""
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image

W, H = 2560, 1600
OUTPUT = Path(__file__).resolve().parents[1] / 'frontend/src/art/milky-way.webp'


def gaussian(t):
    return np.exp(-t * t)


def smooth(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def fractal(rng, scale, falloff=.65, stretch=1., shape=(H, W)):
    """Sum bicubic noise octaves down to individual grains of dust."""
    h, w = shape
    field = np.zeros(shape, np.float32)
    strength = 1.
    while scale >= 1.1:
        grid = (max(2, round(h / scale)), max(2, round(w / (stretch * scale))))
        layer = Image.fromarray(rng.standard_normal(grid, dtype=np.float32))
        field += strength * np.asarray(layer.resize((w, h), Image.Resampling.BICUBIC))
        strength *= falloff
        scale *= .504
    field -= field.mean()
    field /= field.std()
    return field


def warped(rng, u, v, scale, falloff=.65, stretch=1.5):
    # Sample in coordinates tangent and normal to the rift. Padding keeps
    # the visible dust continuous, even for strongly displaced coordinates.
    u = u - u.min() + 1
    v = v - v.min() + 1
    field = fractal(rng, scale, falloff, stretch, (int(v.max())+3, int(u.max())+3))
    i, j = u.astype(np.int32), v.astype(np.int32)
    u -= i
    v -= j
    return ((field[j, i]*(1-u) + field[j, i+1]*u)*(1-v)
            + (field[j+1, i]*(1-u) + field[j+1, i+1]*u)*v)


def clouds(rng):
    y, x = np.ogrid[:H, :W]
    y, x = y.astype(np.float32), x.astype(np.float32)
    t = x / W
    # A slight bow in the disc, plus separate turbulent displacements for
    # the distant star clouds and the cold absorbing dust in front of them.
    d = y - H*(.72 - .66*t) - 35*np.sin(2*np.pi*t)
    s = x - .36*d
    wind = fractal(rng, 450, .57)
    billows = fractal(rng, 200, .57)
    ripples = fractal(rng, 42, .59)
    u = s + 48*wind + 9*ripples
    v = d + 44*billows + 10*ripples
    far = warped(rng, u, v, 220, .72, 1.75)
    gas = warped(rng, s-23*billows, v*.65+.35*d, 96, .74, 1.95)
    dust = warped(rng, u, d+32*wind+9*ripples, 110, .68, 1.6)
    fine = warped(rng, s+11*billows, d+6*ripples, 27, .75, 1.55)
    color = fractal(rng, 310, .63)
    # Leave breathing room for the typography and the separately drawn planet.
    mask = 1 - .69*gaussian((t-.75)/.114)*gaussian((y/H-.23)/.154)
    mask *= 1 - .79*gaussian((t-.14)/.26)*gaussian((y/H-.165)/.22)
    center = gaussian((s/W-.565)/.146)
    arm = (.38 + 1.17*center + .35*gaussian((s/W-.19)/.131)
           + .21*gaussian((s/W-.92)/.12)) * mask
    halo = gaussian((d+55*wind)/(360+100*center))
    disc = gaussian((v+12)/(118+55*center+14*wind))
    core = gaussian((v+31+19*wind)/(54+38*center))
    veil = np.exp(.49*far+.21*gas)
    banks = np.exp(.35*gas+.22*fine+.18*far)
    # Split the dust lane into a wide shadow and narrow, branching filaments.
    rift = v - 16 - 31*wind + 31*np.sin(s/185)
    shadow = gaussian((rift+16*dust)/(37+14*center))
    spur = gaussian((d+71+17*billows+23*dust+41*np.sin(s/210))/19)
    depth = (.46*gaussian(v/194) + 1.86*shadow + .72*spur) * np.exp(.7*dust+.2*fine)
    transmission = np.exp(-depth)
    rim = gaussian((depth-.55)/.34)
    light = arm * transmission
    soft = halo*(.32+.55*veil) * mask
    broad = soft*arm*(.6+.4*transmission)
    pool = light*disc*(.3+.67*veil)
    bright = light*core*banks*(.56+.48*veil)
    hot = (bright + .25*pool) * smooth(.45+.43*color+.23*gas+.12*fine)
    glint = arm*disc*rim*banks
    rgb = np.zeros((H, W, 3), np.float32)

    def add(tint, amount):
        for c, value in enumerate(tint):
            rgb[:, :, c] += value * amount

    add((3, 7, 19), 1)
    add((2, 4, 10), np.exp(.28*wind+.27*far)*(.36+.64*mask))
    add((8, 15, 39), broad)
    add((13, 31, 59), pool)
    add((4, 35, 34), pool*smooth(.5-.65*color))
    add((24, 5, 25), (broad*.6+pool)*smooth(.62+.53*color))
    add((33, 44, 50), bright)
    add((20, 32, 58), glint)
    add((64, 31, 4), hot)
    add((93, 40, 6), glint*smooth(.11+.46*color+.24*gas))
    # Narrow pockets of backlit dust at the inner edge of the central rift.
    knots = center*glint*smooth(.45+.34*gas+.2*fine)
    add((59, 86, 108), knots)
    add((101, 52, 15), knots*smooth(.37+.42*color))
    add((6, 8, 19), soft*smooth(.22-.44*dust))
    # Filmic shoulder keeps highlights in the star clouds below stellar cores.
    rgb = 214 * (1-np.exp(-rgb/214))
    return rgb, np.clip(.06+.10*soft+.32*pool+.36*bright, 0, 1), mask


def stars(rng, rgb, density, mask):
    # Mixed temperatures, with cool blue-white stars in the majority.
    palette = np.array([[.56,.74,1], [.68,.85,1], [.85,.91,1], [1,.96,.91],
                        [1,.81,.59], [1,.65,.49]], dtype=np.float32)
    for count, flux, width, radius in [(600000, 61, .47, 1), (65000, 132, .57, 2),
                                       (6700, 232, .76, 3), (810, 370, 1.04, 4)]:
        x = rng.integers(radius, W-radius, count)
        y = rng.integers(radius, H-radius, count)
        chance = density[y, x] if radius < 3 else .15*mask[y,x]+.48*density[y,x]
        keep = rng.random(count) < chance
        x, y = x[keep], y[keep]
        n = len(x)
        hue = palette[rng.choice(len(palette), n, p=[.23,.24,.24,.14,.10,.05])]
        lum = flux*(.31+.69*rng.random(n)**2) * (.76+.24*mask[y,x])
        power = hue*lum[:, None]
        sigma = width*rng.uniform(.83, 1.25, n)
        dx, dy = rng.uniform(-.5, .5, (2, n))
        for j in range(-radius, radius+1):
            for i in range(-radius, radius+1):
                psf = np.exp(-.5*((i-dx)**2+(j-dy)**2)/sigma**2)
                np.add.at(rgb, (y+j, x+i), psf[:,None]*power)
        if radius >= 3:
            for k in np.flatnonzero(lum > 140):
                size = float(lum[k]/85)
                r = min(int(8*size), x[k], y[k], W-1-x[k], H-1-y[k])
                yy, xx = np.ogrid[-r:r+1, -r:r+1]
                dist = np.hypot(xx-dx[k], yy-dy[k])/size
                glow = .17*np.exp(-dist*1.15) + .022*gaussian(dist/3.7)
                rgb[y[k]-r:y[k]+r+1, x[k]-r:x[k]+r+1] += glow[:,:,None]*power[k]


def main():
    rng = np.random.default_rng(8254)
    rgb, density, mask = clouds(rng)
    stars(rng, rgb, density, mask)
    rgb += rng.standard_normal((H,W,1), dtype=np.float32)*(.75+4*density[:,:,None])
    plate = Image.fromarray(np.clip(np.round(rgb), 0, 255).astype(np.uint8))
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    for quality in (95, 92, 89, 86, 83, 80):
        buf = BytesIO()
        plate.save(buf, format='WEBP', quality=quality, method=6)
        if buf.tell() < 1_000_000:
            break
    OUTPUT.write_bytes(buf.getvalue())
    with Image.open(OUTPUT) as stored:
        stored.load()
        print(stored.format, stored.size, quality, OUTPUT.stat().st_size, 'bytes')


if __name__ == '__main__':
    main()
