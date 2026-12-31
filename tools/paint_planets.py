"""Render the navigation planets offline. Requires NumPy and Pillow with WebP."""

from pathlib import Path

import numpy as np
from PIL import Image


OUT = Path(__file__).resolve().parents[1] / 'frontend' / 'src' / 'art' / 'planets'
SIZE, RADIUS, AA = 384, 120, 2
# Light direction in screen coordinates, atmospheric tint, surface seed.
WORLDS = {
    'grades': ((.75, .65, .54), '389aff', 55),
    'files': ((.77, -.62, .48), '63eaff', 21),
    'people': ((-.78, -.62, .48), 'ff633e', 71),
    'calendar': ((.98, -.2, .49), 'ffaf4e', 27),
    'reviews': ((-.8, .6, .44), 'b764ff', 13),
    'ai': ((-.67, .74, .51), '38ffc4', 49),
    'settings': ((-.78, -.62, .45), '9bbbef', 33),
    'search': ((.72, -.69, .54), 'ffe6ba', 66),
    'mcp': ((-.75, -.66, .5), '586dff', 17),
}


def rgb(code):
    return np.frombuffer(bytes.fromhex(code), np.uint8).astype(np.float32) / 255


def sat(a):
    return np.clip(a, 0, 1)


def smooth(a, b, x):
    t = sat((x - a) / (b - a))
    return t * t * (3 - 2 * t)


def mix(a, b, k):
    return a + (b - a) * k[..., None]


def ramp(t, *colors):
    p = sat(t) * (len(colors) - 1)
    table = np.array([rgb(c) for c in colors])
    i = np.minimum(p.astype(np.int32), len(colors) - 2)
    return mix(table[i], table[i + 1], p - i.astype(np.float32))


def rotate(x, y, angle):
    c, s = np.cos(np.float32(angle)), np.sin(np.float32(angle))
    return x * c - y * s, y * c + x * s


def vortex(x, y, cx, cy, width, height, strength):
    u, v = (x - cx) / width, (y - cy) / height
    r2 = u * u + v * v
    a, b = rotate(u, v, strength * np.exp(-r2))
    return a * width + cx, b * height + cy, np.sqrt(r2)


# The sample grid is periodic so even high octaves can cover a pole without seams.
GRID = np.random.default_rng(152).uniform(-1, 1, (512, 512)).astype(np.float32)


def noise(x, y):
    a, b = np.floor(x), np.floor(y)
    f, g = x - a, y - b
    f, g = f * f * (3 - 2 * f), g * g * (3 - 2 * g)
    i, j = a.astype(np.int32) & 511, b.astype(np.int32) & 511
    k, l = (i + 1) & 511, (j + 1) & 511
    return ((1 - g) * ((1 - f) * GRID[j, i] + f * GRID[j, k])
            + g * ((1 - f) * GRID[l, i] + f * GRID[l, k]))


def fbm(x, y, frequency, seed, octaves=6, decay=.55):
    x, y = x * frequency + seed * 17, y * frequency - seed * 3
    value, weight = 0., 1.
    for _ in range(octaves):
        value += weight * noise(x, y)
        x, y = 1.29 * x - 1.57 * y + 8, 1.57 * x + 1.29 * y - 5
        weight *= decay
    return value


def earth(x, y, seed):
    # A shallow shelf, a narrow strand of sand, then folded green land.
    land = fbm(x, y, 3.8, seed, 8, .62)
    relief = fbm(x, y, 12, seed + 5, 6, .68)
    sea = ramp(.52 + land * .55, '06267b', '0751b0', '0e81dd', '2cdbdf')
    ground = ramp(.7 * land + .15 * relief, 'e0cc8b', '63aa83', '267c66', '9aa880')
    surface = mix(sea, ground, smooth(.24, .29, land))
    u, v = rotate(x, y, .52)
    u, v, eye = vortex(u, v, .23, .32, .29, .23, 3.2)
    u, v, _ = vortex(u, v, -.43, -.42, .4, .36, -3.7)
    shear = fbm(u, v, 3.2, seed - 5, 5)
    cover = fbm(u, v * 2 + .27 * shear, 5, seed + 1, 7, .65)
    cloud = smooth(-.02, .96, cover + .24 * relief + .4 * np.exp(-eye**2 * 4))
    cloud *= smooth(.05, .14, eye)
    cloud = np.maximum(cloud, smooth(.8, 1.2, abs(y) + .095 * relief))
    return mix(surface, rgb('fffaff'), .98 * cloud), .35 * cloud + .04 * relief, .17


def giant(name, u, v, seed):
    # Latitude is measured on the sphere. Local vortices wind the bands around
    # storms before the fine cloud structures are sampled.
    if name == 'calendar':
        phase = v + .009 * fbm(u, v * 6, 2.9, seed)
        flow = (.54 + .14 * np.sin(14 * phase) + .11 * np.sin(31 * phase + 1)
                + .07 * np.sin(57 * phase) + .055 * np.sin(156 * phase)
                + .12 * fbm(u * .12, phase * 2, 7, seed + 8))
        return ramp(flow, '95392b', 'cf6229', 'ed9844', 'ffcb6e', 'fff6c2'), flow, .04
    if name == 'people':
        u, v, spot = vortex(u, v, -.27, .11, .36, .205, 5.2)
        u, v, _ = vortex(u, v, .34, -.48, .18, .11, -4.1)
        colors = ('a42742', 'd63632', 'ff6346', 'ff9f6b', 'fff2d3')
    else:
        u, v, spot = vortex(u, v, -.34, -.38, .28, .15, -5.8)
        u, v, _ = vortex(u, v, .14, .27, .38, .12, 3.6)
        colors = ('131057', '2227a4', '4242ef', '658aff', 'c4eaff')
    twist = fbm(u, v, 3, seed, 5, .57)
    v = v + .055 * twist + .016 * fbm(u, v, 8, seed + 1)
    streak = fbm(u * .6, v * 3, 4, seed + 2, 6, .63)
    phase = 19 * v + .57 * streak
    flow = (.48 + .16 * np.sin(phase) + .085 * np.sin(phase * 2.29 + 1.7)
            + .07 * np.sin(phase * 4.7) + .16 * streak + .08 * twist)
    if name == 'people':
        flow += .25 * np.exp(-((spot - .66) / .20)**2) - .34 * np.exp(-spot**2 * 6)
    else:
        flow = .8 * flow + .09 + .31 * np.exp(-((v + .2) / .047)**2)
    return ramp(flow, *colors), flow, .06


def lunar(x, y, z, seed):
    rock = fbm(x, y, 5, seed, 7, .67)
    detail = fbm(x, y, 33, seed + 3, 4, .64)
    height = .047 * rock + .023 * detail
    albedo = .5 + .32 * rock + .083 * detail
    rng = np.random.default_rng(seed)
    # Use chordal distances to foreshorten the impact basins at the limbs.
    craters = [(-.4, -.26, .19), (.25, -.55, .145), (-.65, .18, .1), (.18, .3, .11)]
    for _ in range(300):
        a, b = rng.uniform(-1, 1, 2)
        if a*a + b*b < 1:
            craters.append((a, b, .009 + .078 * rng.random()**3))
    for a, b, s in craters:
        d = np.sqrt((x - float(a))**2 + (y - float(b))**2
                    + (z - float(np.sqrt(1 - a*a - b*b)))**2) / s
        d += .046 * detail
        rim = np.exp(-((d - 1) / .135)**2)
        bowl = smooth(.93, .25, d)
        height += (rim * .44 - bowl) * (s * 4)
        albedo += .16 * rim - .12 * bowl
    return ramp(albedo, '334369', '62769b', '91a3b8', 'c2cede', 'f2f3ee'), height, .008


def surface(name, x, y, z, seed):
    # Azimuthal projection keeps the detail continuous over the visible hemisphere.
    scale = 1 + .17 * (1 - z) + .25 * (1 - z)**2
    u, v = x * scale, y * scale
    if name == 'grades':
        return earth(u, v, seed)
    if name == 'settings':
        return lunar(x, y, z, seed)
    if name in ('people', 'calendar', 'mcp'):
        angle = {'people': -.27, 'calendar': .36, 'mcp': .54}[name]
        a, b = rotate(x, y, angle)
        tilt = -.3 if name == 'calendar' else -.19
        latitude = b * np.sqrt(1 - tilt**2).astype(np.float32) + z * tilt
        return giant(name, a * scale, latitude, seed)
    warp = fbm(u, v, 2.4, seed, 6)
    grains = fbm(u, v, 15, seed + 2, 5, .71)
    if name == 'files':
        # Glacial shelves separated by deep crevasses and fine fractures.
        ice = fbm(u + .08 * warp, v + .1 * warp, 3.9, seed + 1, 7, .56)
        fault = np.exp(-abs(ice) * 13)
        field = .38 + .47 * abs(ice) + .1 * grains - .37 * fault + .17 * warp
        return ramp(field, '05528a', '169cc0', '57d5e6', 'a6f5fe', 'ffffff'), field, .19
    if name == 'reviews':
        a, b, r = vortex(u, v, -.36, .27, .68, .62, 5.6)
        wisps = fbm(a + .2 * warp, b, 3.2, seed + 5, 6, .6)
        threads = np.exp(-abs(wisps + .35 * warp) * 5)
        field = .4 + .32 * wisps + .31 * threads + .09 * grains + .12 * np.sin(11 * r)
        return ramp(field, '331184', '6525bb', '9b48ed', 'da83fc', 'ffedf8'), field, .09
    if name == 'ai':
        a, b = rotate(x, y, -.43)
        curtain = b + .55 * z + .085 * warp + .025 * grains
        rays = fbm(a * 12, b, 3.5, seed + 4, 5)
        glow = np.exp(-abs(curtain - .3) * 6) + .53 * np.exp(-abs(curtain + .11) * 13)
        field = .38 + .25 * warp + .10 * grains + glow * (.72 + .22 * rays)
        return ramp(field, '03415a', '007e82', '12c599', '75ffbd', 'edffea'), glow, .13
    a, b = rotate(u, v, -.85)
    b += .19 * warp + .035 * grains
    dunes = fbm(a * .6, b * 2, 3.5, seed + 7, 7, .58)
    field = .58 + .32 * dunes + .12 * np.sin(22 * b + dunes) + .07 * grains
    return ramp(field, '756469', 'beaa9a', 'e7daca', 'fcf6e9', 'ffffff'), field, .13


def rings(x, y, z, light):
    # Tilt the ring plane towards the camera. Intersect its rays with the
    # planet to cast a shadow both on the far ring and onto the globe.
    a, b = rotate(x, y, .36)
    la, lb = rotate(light[0], light[1], .36)
    slope = .3 / np.sqrt(1 - .3**2)
    depth = b / slope
    radius = np.sqrt(a*a + (b / .3)**2)
    t = -(la * a + lb * b + light[2] * depth)
    shadow = smooth(.89, 1.14, radius**2 - np.maximum(t, 0)**2)
    t = (slope * z - b) / (lb - slope * light[2])
    crossing = np.sqrt((a + la * t)**2 + ((b + lb * t) / .3)**2)
    stripe = smooth(1.09, 1.18, crossing) * smooth(1.63, 1.52, crossing) * (t > 0)
    grain = .12 * np.sin(389 * radius) + .09 * np.cos(179 * radius)
    density = (.82 + grain + .11 * np.cos(radius * 53)) * smooth(1.10, 1.24, radius)
    density *= smooth(1.62, 1.595, radius) * smooth(.013, .024, abs(radius - 1.462))
    density += .58 * np.exp(-((radius - 1.66) / .006)**2)
    color = ramp(.59 + .19 * a + grain, '99572d', 'e7a458', 'ffde93', 'fffada')
    return color * (.27 + .73 * shadow[..., None]), sat(density), depth > 0, stripe


def over(base, color, alpha):
    """Composite a straight layer onto premultiplied RGBA."""
    k = alpha[..., None]
    base *= 1 - k
    base[..., :3] += color * k
    base[..., 3:] += k


def render(name):
    direction, tint, seed = WORLDS[name]
    light = np.asarray(direction, np.float32) / np.float32(np.linalg.norm(direction))
    hue = rgb(tint)
    side = SIZE * AA
    axis = (np.arange(side, dtype=np.float32) + .5 - side / 2) / (RADIUS * AA)
    x, y = np.meshgrid(axis, axis)
    r = np.sqrt(x*x + y*y)
    z = np.sqrt(sat(1 - r*r))
    halo = np.zeros((side, side, 4), np.float32)
    if name == 'calendar':
        ring, density, near, stripe = rings(x, y, z, light)
        over(halo, ring, density * ~near)
    radial = (light[0] * x + light[1] * y) / np.maximum(r, .01)
    facing = smooth(-.55, .9, radial)
    distance = np.maximum(0, r - 1)
    glow = (.60 * np.exp(-57 * distance) + .18 * np.exp(-11 * distance))
    aura = (.12 + .88 * facing) * glow * smooth(.52, .29, distance)
    over(halo, hue * (aura / .78)[..., None]**.4, .78 * (aura / .78)**.6)
    margin = AA * (SIZE // 2 - RADIUS)
    area = np.s_[margin:-margin, margin:-margin]
    x, y, z, r, facing = (grid[area] for grid in (x, y, z, r, facing))
    albedo, relief, gloss = surface(name, x, y, z, seed)
    day = x * light[0] + y * light[1] + z * light[2]
    dy, dx = np.gradient(relief)
    bump = {'settings': 5., 'grades': .44, 'files': .8}.get(name, .24)
    slope = np.clip(-(dx * light[0] + dy * light[1]) * bump, -.48, .45)
    diffuse = sat((day + .085) / 1.085)**.58
    diffuse *= 1 + slope * smooth(-.1, .28, day)
    color = albedo * (diffuse[..., None] * .99 + rgb('171f34'))
    color += hue * (.08 * smooth(-.5, .42, day))[..., None]
    # Specular return on the day side and an illuminated sliver of atmosphere.
    half = (day + z) / np.sqrt(np.float32(2 + 2 * light[2]))
    color += (gloss * sat(half)**36)[..., None]
    if name == 'ai':
        color += rgb('77ffd2') * (relief * .36)[..., None]
    if name == 'calendar':
        color *= 1 - stripe[area][..., None] * .36
    limb = (.12 + .88 * facing) * (1 - z)**2.6
    color = mix(color, hue, .58 * limb)
    color += (.72 * hue + .39) * (limb * (.44 + .53 * np.exp(-135 * (1 - sat(r)))))[..., None]
    # Compress only the high end so the most reflective clouds stay textured.
    color = np.minimum(color, .83) + .17 * (1 - np.exp(-np.maximum(color - .83, 0) / .17))
    over(halo[area], sat(color), (r <= 1).astype(np.float32))
    if name == 'calendar':
        over(halo, ring, density * near)
    result = halo.reshape(SIZE, AA, SIZE, AA, 4).mean(axis=(1, 3))
    result[..., :3] /= np.maximum(result[..., 3:], 1e-6)
    pixels = np.rint(sat(result) * 255).astype(np.uint8)
    pixels[pixels[..., 3] == 0] = 0
    return Image.fromarray(pixels)


if __name__ == '__main__':
    OUT.mkdir(parents=True, exist_ok=True)
    for world in WORLDS:
        image = render(world)
        target = OUT / f'{world}.webp'
        image.save(target, lossless=True, method=6, exact=True)
        print(world, target.stat().st_size, flush=True)
