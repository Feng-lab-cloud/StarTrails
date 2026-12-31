"""Regenerate the offline header artwork with NumPy and Pillow."""
from pathlib import Path

import numpy as np
from PIL import Image


W, H = 2560, 900
rng = np.random.default_rng(1127)
y, x = np.mgrid[:H, :W].astype('f')
u, v = x / W, y / H


def field(scale, dx=0, dy=0):
    # Smooth value noise sampled along the warped galactic plane.
    grid = rng.standard_normal((256, 256), dtype='f')
    a, b = (x + dx) / scale, (y + dy) / scale
    i, j = np.floor(a).astype('i'), np.floor(b).astype('i')
    a, b = a - i.astype('f'), b - j.astype('f')
    a *= a * (3 - 2 * a)
    b *= b * (3 - 2 * b)
    return ((1-a) * ((1-b)*grid[j%256, i%256] + b*grid[(j+1)%256, i%256]) +
            a * ((1-b)*grid[j%256, (i+1)%256] + b*grid[(j+1)%256, (i+1)%256]))


def bell(d):
    return np.exp(-d*d)


warp = 58*field(270) + 20*field(97) + 8*field(40) + 3*field(17)
cloud = sum(.76**i * field(215 / 2**i, warp*.6, warp) for i in range(8))
d = y - H*(.34 - 1.14*(u-.70) + .2*(u-.70)**2) + .56*warp
envelope = bell((u-.72)/.255)
core = bell(d/118) * envelope
edge = bell(d/265) * envelope
veins = bell((d + 30 + 14*cloud + .4*warp)/48)
light = np.exp(.48*cloud) * (.62*edge + 1.25*core) * (1-.84*veins)
pink = bell((u-.59)/.115) * bell((d-32)/137)
fog = np.stack([12*edge + (16+25*pink)*light,
                20*edge + (22+6*pink)*light,
                49*edge + (46-6*pink)*light], axis=2)
fog += (bell((u-.89)/.135)*bell((v-.13)/.26))[...,None] * [3, 13, 21]
fog += (bell((u-.52)/.21)*bell((v-.48)/.25))[...,None] * [10, 4, 15]

# The faintest stars resolve into grains along the brightest folds.
for n, spread, intensity in [(188000, 110, 17), (38000, 220, 38), (4500, 335, 76)]:
    sx = rng.normal(.70, .20, n)
    sy = (.34 - 1.14*(sx-.7))*H + rng.normal(0, spread, n)
    i, j = (sx*W).astype(int), sy.astype(int)
    ok = (i>=0)&(i<W)&(j>=0)&(j<H)
    i, j = i[ok], j[ok]
    amp = rng.exponential(1, i.size)*intensity*(.14 + np.minimum(1.7,light[j,i]))
    np.add.at(fog,(j,i),amp[:,None] * [.78,.86,1])


def star(px, py, r, color, flare=False):
    radius = int(38*r)+2
    sl = np.s_[max(0,py-radius):py+radius+1, max(0,px-radius):px+radius+1]
    a, b = (x[sl]-px)/r, (y[sl]-py)/r
    dist = np.hypot(a,b)
    luminance = 340*bell(dist) + 81*bell(dist/2.2) + 25*bell(dist/5.5)
    if flare:
        luminance += 22*bell(dist/15) + 7*bell(dist/27)
        luminance += 190*(bell(a/.21)*np.exp(-abs(b)/5) + bell(b/.19)*np.exp(-abs(a)/6))
    fog[sl] += luminance[...,None]*color


colors = np.array([[.49,.72,1],[.89,.91,1],[1,.8,.6],[.75,.62,1]])
for i in range(1350):
    star(int(rng.uniform(.16,1)*W),int(rng.uniform(0,.84)*H),.34+1.43*rng.random()**5,colors[i%4])
for a,b,r,c in [(.714,.30,5.3,0),(.836,.166,2.9,1),(.578,.419,3.2,3),(.486,.19,2.1,1),
                (.892,.425,2.4,0),(.771,.465,1.9,2),(.649,.255,1.9,2),(.415,.565,1.7,0)]:
    star(round(a*W),round(b*H),r,colors[c],True)

fog *= (np.clip(u/.42,0,1)**2 * np.clip((1-v)*2,0,1)**2)[...,None]
path = Path(__file__).resolve().parents[1] / 'src' / 'assets' / 'night.webp'
path.parent.mkdir(exist_ok=True)
Image.fromarray(np.clip(fog, 0, 255).astype('uint8')).save(path, quality=93, method=6)
