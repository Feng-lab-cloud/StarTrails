"""Build the login illustration locally with NumPy and Pillow. No runtime dependencies."""
from pathlib import Path

import numpy as np
from PIL import Image


rng = np.random.default_rng(313)
W, H = 1920, 1280
y, x = np.mgrid[:H, :W].astype('f')
x, y = (x-W/2)/379, (y-H/2)/379
radius = np.hypot(x, y)
z = np.sqrt(np.maximum(0, 1-radius**2))
u, v = .92718*x - .37461*y, .37461*x + .92718*y
tilt = .24
cs = np.sqrt(1 - tilt**2)
latitude = v*cs - z*tilt
longitude = np.arctan2(u, v*tilt + z*cs)
sun = (-.48, -.73, -.485)


def noise(a, b):
    table = rng.standard_normal((256, 256), dtype='f')
    i, j = np.floor(a).astype('i'), np.floor(b).astype('i')
    a, b = a - i.astype('f'), b - j.astype('f')
    a *= a*(3-2*a)
    b *= b*(3-2*b)
    return ((1-a)*((1-b)*table[j%256,i%256]+b*table[(j+1)%256,i%256]) +
            a*((1-b)*table[j%256,(i+1)%256]+b*table[(j+1)%256,(i+1)%256]))


def tint(value, color):
    return value[..., None] * np.array(color, 'f')


def bell(a):
    return np.exp(-a*a)


# Swirling bands follow the projected latitude, even at the limb.
a, b = longitude*2.4, latitude*17
warp = noise(a,b*.64) + .36*noise(2*a,1.4*b) + .17*noise(6*a,4*b)
b = b + .21*warp
vapor = sum(.8**i * noise(a*2**i+.7*warp, b*2**i) for i in range(7))
bands = sum(.69**i * noise(a*.08, b*1.4*2**i) for i in range(6))
clouds = np.clip(.46 + .12*bands + .06*vapor, 0, 1)
incidence = sun[0]*u + sun[1]*v + sun[2]*z
diffuse = np.clip(incidence+.10, 0, 1)**.74
face = tint(1+clouds, [3,6,13]) + tint(clouds, [3,6,10])
face += tint(diffuse, [30,72,139]) + tint(diffuse*clouds**1.6, [195,185,142])
edge = np.clip(.43 + .69*incidence, .03, 1)
face += tint(edge**1.65 * np.exp(-z*5), [80,142,226])
face += tint(edge * np.exp(-z*14), [164,185,200])
halo = tint(edge**2 * (np.exp(-abs(radius-1)*7)*.5 + np.exp(-abs(radius-1)*50)), [69,137,230])
rgb = np.where((radius <= 1)[..., None], face, halo)
alpha = np.where(radius <= 1, 1., np.clip(halo[...,2]/255, 0, 1)).astype('f')

# Rings intersect the equatorial plane. The night side casts a shadow behind it.
r = np.hypot(u, v/tilt)
rz = v * cs/tilt
ray = u*sun[0] + v*sun[1] + rz*sun[2]
shadow = np.where(ray < 0, np.clip((r*r-ray*ray-.9)*6, .075, 1), 1)
grain = sum(noise(r*(40*2**i), r*0)*.86**i for i in range(5))
density = (.16*bell((r-1.35)/.17) + .68*bell((r-1.68)/.17) + .38*bell((r-1.83)/.06)
           + .34*bell((r-2.05)/.101) + .27*bell((r-2.14)/.033) + .22*bell((r-2.27)/.006))
density *= (1-.95*bell((r-1.924)/.035)) * (1-.8*bell((r-1.73)/.016))
density = np.clip(density*(.89+.18*grain), 0, .94) * ((radius>1) | (rz>z))
ice = tint(shadow, [169,201,255]) + tint(shadow * bell((r-1.805)/.088), [74,36,-10])
rgb = rgb * (1-density[...,None]) + ice*density[...,None]
alpha += (1-alpha)*density
rgb += rng.normal(0, 1.25, radius.shape)[...,None]*alpha[...,None]
rgba = np.dstack((rgb/np.maximum(alpha[...,None],.0001),alpha*255))
image = Image.fromarray(np.clip(rgba, 0, 255).astype('uint8'))
image.save(Path(__file__).resolve().parents[1]/'src/assets/saturn.webp', quality=94, method=6)
