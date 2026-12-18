"""Pro additions for jb (runs inside Blender): forgiving arguments, loft surfaces and a detailed car builder."""
from __future__ import annotations

import difflib
import functools
import inspect
import math

import bpy

jb = None                                                     # the _blender_lib module, set by install()

_ALIASES = {"radius": ("r",), "height": ("h", "depth"), "sides": ("verts", "segments", "steps"), "vertices": ("verts",),
            "segments": ("verts", "steps", "major"), "position": ("loc",), "location": ("loc",), "rotation": ("rot",),
            "colour": ("color",), "thickness": ("depth", "radius")}
_PLACE = ("name", "loc", "rot", "scale", "color", "material", "metallic", "roughness", "smooth", "parent", "bottom",
          "emission", "emission_strength", "alpha", "glass", "ior")


def _forgiving(fn):
    """A generated script must never die on a keyword a helper doesn't know: map it, apply it afterwards, or skip it."""
    sig = inspect.signature(fn)
    own = {n for n, p in sig.parameters.items() if p.kind not in (p.VAR_KEYWORD, p.VAR_POSITIONAL)}
    forwards = any(p.kind == p.VAR_KEYWORD for p in sig.parameters.values())
    known = own | (set(_PLACE) if forwards else set())

    @functools.wraps(fn)
    def wrapper(*args, **kw):
        taken = set(list(sig.parameters)[:len(args)])
        for key in [k for k in kw if k not in known]:
            target = next((t for t in _ALIASES.get(key, ()) if t in known and t not in kw and t not in taken), None)
            if target:
                kw[target] = kw.pop(key)
        extra = {k: kw.pop(k) for k in [k for k in kw if k not in known]}
        out = fn(*args, **kw)
        if extra:
            _apply_extra(out, extra, args)
        return out

    return wrapper


def _apply_extra(out, extra, args):
    objs = out if isinstance(out, list) else [out]
    objs = [o for o in objs if isinstance(o, bpy.types.Object)]
    if not objs and args and "parent" in extra:                # e.g. jb.transform(obj, parent=car)
        objs = jb.find(args[0])
    look = {k: extra[k] for k in ("color", "metallic", "roughness", "emission", "emission_strength", "alpha") if k in extra}
    for o in objs:
        if "material" in extra:
            jb.assign(o, extra["material"])
        elif look and o.type != "EMPTY":
            jb.recolor(o, **look)
        if "loc" in extra:
            o.location = jb._v3(extra["loc"])
        if "rot" in extra:
            o.rotation_euler = tuple(math.radians(a) for a in jb._v3(extra["rot"]))
        if "scale" in extra:
            o.scale = jb._v3(extra["scale"], 1.0)
        if extra.get("parent") is not None:
            jb._parent(o, extra["parent"])
    used = {"material", "color", "metallic", "roughness", "emission", "emission_strength", "alpha", "loc", "rot", "scale", "parent"}
    skipped = sorted(set(extra) - used)
    if skipped:
        print("[jb] ignored unknown arguments:", ", ".join(skipped))


# ---------------------------------------------------------------- loft

def loft(sections, name="Loft", cap=True, materials=None, face_material=None, smooth=True, parent=None, material=None,
         color=None, metallic=0.0, roughness=0.5):
    """Skin a surface over cross-sections (each a list of (x,y,z) with the same length). face_material(i, k) -> slot."""
    n = len(sections[0])
    if len(sections) < 2 or any(len(s) != n for s in sections):
        raise ValueError("loft needs 2+ sections with the same number of points")
    verts = [tuple(p) for s in sections for p in s]
    faces, slots = [], []
    for i in range(len(sections) - 1):
        for k in range(n):
            a, b = i * n + k, i * n + (k + 1) % n
            faces.append((a, b, b + n, a + n))
            slots.append(face_material(i, k) if face_material else 0)
    if cap:
        last = (len(sections) - 1) * n
        faces += [tuple(range(n - 1, -1, -1)), tuple(range(last, last + n))]
        slots += [0, 0]
    ob = jb._pydata_obj(name, verts, faces)
    for m in materials or ([material] if material else [jb._auto_mat(color or "gray", metallic, roughness)]):
        ob.data.materials.append(m)
    for poly, slot in zip(ob.data.polygons, slots):
        poly.material_index, poly.use_smooth = slot, bool(smooth)
    if smooth:                                                  # keep creases sharp while the panels stay smooth
        try:
            ob.data.set_sharp_from_angle(angle=math.radians(60))
        except AttributeError:
            pass
    if parent is not None:
        jb._parent(ob, parent)
    return ob


def _chaikin(ring):
    """One round of corner cutting on a closed 2D ring: the panels come out rounded instead of faceted."""
    out = []
    for i, (a, b) in enumerate(zip(ring, ring[1:] + ring[:1])):
        out += [(a[0] * .75 + b[0] * .25, a[1] * .75 + b[1] * .25), (a[0] * .25 + b[0] * .75, a[1] * .25 + b[1] * .75)]
    return out


def _interp(table, t):
    """Smooth-ish lookup in [(t, value), ...]."""
    if t <= table[0][0]:
        return table[0][1]
    for (a, va), (b, vb) in zip(table, table[1:]):
        if t <= b:
            return va + (vb - va) * (t - a) / (b - a)
    return table[-1][1]


# ---------------------------------------------------------------- car
# t runs from the nose (0) to the tail (1); heights are fractions of the car's height, widths of its width.

_CARS = {
    "suv": dict(L=5.10, W=2.02, H=1.64, wb=3.00, R=0.41, clear=0.24, paint="#f2b705", spokes=5,
                top=[(0, .46), (.04, .55), (.28, .65), (.6, .67), (.9, .68), (1, .60)],
                roof=[(.29, .66), (.45, .985), (.58, 1.0), (.72, .93), (.93, .69)]),
    "sports": dict(L=4.80, W=2.03, H=1.16, wb=2.70, R=0.36, clear=0.12, paint="#e4520b", spokes=10,
                   top=[(0, .30), (.07, .46), (.30, .62), (.62, .72), (.88, .74), (1, .64)],
                   roof=[(.28, .61), (.46, .97), (.56, 1.0), (.68, .91), (.86, .74)]),
    "sedan": dict(L=4.85, W=1.88, H=1.45, wb=2.90, R=0.35, clear=0.17, paint="#1d3f8f", spokes=7,
                  top=[(0, .44), (.05, .53), (.28, .64), (.75, .68), (1, .60)],
                  roof=[(.29, .64), (.43, .97), (.56, 1.0), (.68, .94), (.81, .69)]),
    "hatch": dict(L=4.25, W=1.82, H=1.48, wb=2.65, R=0.34, clear=0.17, paint="#c1121f", spokes=5,
                  top=[(0, .45), (.05, .55), (.27, .65), (.8, .68), (1, .62)],
                  roof=[(.28, .65), (.43, .97), (.62, 1.0), (.82, .93), (.96, .67)]),
}


def car(name="Car", style="suv", paint=None, rim_color="#2b2d31", caliper="#f2b705", spokes=None, loc=(0, 0, 0), facing=0.0):
    """A detailed car standing on z=0, nose towards -Y. style: suv (Urus-like) | sports (supercar) | sedan | hatch."""
    c = _CARS.get(str(style).lower(), _CARS["suv"])
    L, W, H, R, clear = c["L"], c["W"], c["H"], c["R"], c["clear"]
    half, axles = W / 2, (-c["wb"] / 2, c["wb"] / 2)
    n_spokes = int(spokes or c["spokes"])

    def M(tag, color, metallic=0.0, roughness=0.5, **kw):
        return jb.mat(f"{name}_{tag}", color=color, metallic=metallic, roughness=roughness, **kw)

    body_m = M("Paint", paint or c["paint"], 0.55, 0.22)
    glass_m = M("Glass", "#0b1622", 0.6, 0.05)
    black_m = M("Trim", "#0c0d0f", 0.2, 0.45)
    tyre_m = M("Tyre", "#101010", 0.0, 0.85)
    rim_m = M("Rim", rim_color, 0.9, 0.28)
    chrome_m = M("Chrome", "#d8dce0", 1.0, 0.18)
    cal_m = M("Caliper", caliper, 0.4, 0.35)
    head_m = M("Headlight", "#eaf6ff", 0.0, 0.1, emission="#dff1ff", emission_strength=4.0)
    tail_m = M("Taillight", "#c4000c", 0.0, 0.2, emission="#ff0a14", emission_strength=3.0)

    root = jb.group(name)

    def Y(t):
        return -L / 2 + t * L

    def T(y):
        return (y + L / 2) / L

    def width(t):
        return half * _interp([(0, .76), (.06, .90), (.2, .99), (.34, .95), (.55, .96), (.78, 1.0), (.93, .93), (1, .84)], t)

    def top(t):
        return H * _interp(c["top"], t)

    def arch(y):
        z = clear
        for ay in axles:
            d, ra = abs(y - ay), R * 1.16
            if d < ra:
                z = max(z, R + math.sqrt(ra * ra - d * d))
        return z

    def bottom(t):
        lift = H * _interp([(0, .07), (.08, 0), (.9, 0), (1, .12)], t)
        return min(max(arch(Y(t)), clear + lift), top(t) - 0.07)

    def put(ob, part, material=None):
        ob.name = f"{name}_{part}"
        if material:
            jb.assign(ob, material)
        jb._parent(ob, root)
        return ob

    def box(part, size, at, material, bevel=0.012, rot=None):
        ob = jb.box(size, name=part, loc=at, rot=rot, material=material)
        if bevel:
            jb.bevel(ob, min(bevel, min(size) * 0.4), 2)
        return put(ob, part)

    def line(part, pts, r, material):
        return put(jb.tube(pts, radius=r, name=part, material=material), part)

    # -- painted body with real wheel arches
    ts = sorted({i / 90 for i in range(91)} | {T(a + s * R * 1.16 * k / 8) for a in axles for s in (-1, 1) for k in range(9)})
    sections = []
    for t in ts:
        y, w, zt, zb = Y(t), width(t), top(t), bottom(t)
        h = zt - zb
        side = [(w * .80, zb), (w * .97, zb + h * .10), (w, zb + h * .42), (w * .965, zb + h * .70),
                (w * .945, zb + h * .86), (w * .83, zt), (w * .45, zt + .025)]
        ring = [(0.0, zb)] + side + [(0.0, zt + .035)] + [(-x, z) for x, z in reversed(side)]
        sections.append([(x, y, z) for x, z in _chaikin(ring)])
    put(loft(sections, name="Body", material=body_m), "Body")

    # -- cabin: glass all round, painted roof
    t0, t1 = c["roof"][0][0], c["roof"][-1][0]
    cab, edge = [], []
    for i in range(41):
        t = t0 + (t1 - t0) * i / 40
        y, base = Y(t), top(t) - .02
        zr = max(H * _interp(c["roof"], t), base + .025)
        rise = (zr - base) / max(H - base, .05)
        wb_, wr = width(t) * .84, width(t) * (.84 - .24 * min(rise, 1))
        cab.append([(x, y, z) for x, z in ((wb_, base), (wr, zr - .035), (wr * .72, zr), (-wr * .72, zr), (-wr, zr - .035), (-wb_, base))])
        edge.append((wr, y, zr - .03, wb_, base))
    roof_from, roof_to = c["roof"][1][0], c["roof"][-2][0]
    put(loft(cab, name="Cabin", materials=[glass_m, body_m],
             face_material=lambda i, k: int(k in (1, 2, 3) and roof_from <= t0 + (t1 - t0) * (i + .5) / 40 <= roof_to)), "Cabin")

    for s, tag in ((1, "R"), (-1, "L")):
        line(f"RoofEdge_{tag}", [(s * e[0], e[1], e[2]) for e in edge], .028, body_m)
        line(f"BeltTrim_{tag}", [(s * e[3], e[1], e[4] + .025) for e in edge], .012, chrome_m)
        for part, frac in (("PillarB", .5), ("PillarC", .76)):
            e = edge[int(frac * 40)]
            line(f"{part}_{tag}", [(s * e[3], e[1], e[4]), (s * e[0], e[1], e[2])], .032, black_m)

        # shut lines, handles, skirts, arches, mirrors
        for part, t in (("DoorLineFront", .33), ("DoorLineMid", .51), ("DoorLineRear", .66)):
            zb, zt, w = bottom(t), top(t), width(t)
            h = zt - zb
            line(f"{part}_{tag}", [(s * w * k + s * .002, Y(t), zb + h * f) for k, f in ((.975, .12), (1, .42), (.966, .70), (.946, .86))], .006, black_m)
        for i, t in enumerate((.47, .62)):
            zb, zt = bottom(t), top(t)
            box(f"Handle{i + 1}_{tag}", (.025, .17, .032), (s * (width(t) * .965 + .006), Y(t), zb + (zt - zb) * .72), chrome_m)
        y0, y1 = axles[0] + R * 1.2, axles[1] - R * 1.2
        box(f"SideSkirt_{tag}", (.09, y1 - y0, .11), (s * (half * .93), (y0 + y1) / 2, clear + .03), black_m, .03)
        for i, ay in enumerate(axles):
            w = width(T(ay))
            pts = [(s * (w * .985), ay + R * 1.17 * math.cos(math.radians(a)), R + R * 1.17 * math.sin(math.radians(a))) for a in range(0, 181, 10)]
            line(f"ArchTrim{'F' if i == 0 else 'R'}_{tag}", pts, .042, black_m)
            box(f"WheelWell{'F' if i == 0 else 'R'}_{tag}", (.04, R * 2.3, R * 1.1), (s * (half - .44), ay, R * 1.45), black_m, 0)
        tm = .335
        e = edge[int((tm - t0) / (t1 - t0) * 40)]
        zm, xb = e[4] + .07, e[3]
        line(f"MirrorStem_{tag}", [(s * (xb - .05), e[1], zm - .06), (s * (xb + .06), e[1] + .03, zm)], .03, black_m)
        shell = jb.sphere(r=1.0, segments=24, rings=12, name="m", scale=(.07, .12, .065), loc=(s * (xb + .12), e[1] + .06, zm + .01), material=body_m)
        put(shell, f"Mirror_{tag}")
        box(f"MirrorGlass_{tag}", (.006, .15, .085), (s * (xb + .12 - s * .0), e[1] + .06, zm + .01), chrome_m, 0, (0, 0, 0))

        # lights
        zh = top(.035) - .07
        hx = width(.03) * .64
        box(f"HeadlightHousing_{tag}", (.46, .06, .12), (s * hx, Y(.012), zh), black_m, .02, (0, -s * 12, s * 14))
        for i in range(3):
            box(f"HeadlightLED{i + 1}_{tag}", (.09, .02, .028), (s * (hx - .12 + i * .12), Y(.012) - .034 + i * .028, zh + .012 + i * .012), head_m, .006, (0, -s * 12, s * 14))
        line(f"DRL_{tag}", [(s * (hx - .2), Y(0) - .03, zh - .05), (s * (hx + .02), Y(.008) - .03, zh - .045), (s * (hx + .2), Y(.035) - .02, zh)], .011, head_m)

        # exhausts
        for i in range(2):
            x = s * (half * .42 + i * .14)
            pipe = jb.torus(R=.052, r=.012, name="e", loc=(x, L / 2 + .02, clear + .17), rot=(90, 0, 0), material=chrome_m)
            put(pipe, f"Exhaust{i + 1}_{tag}")

    # -- front end
    ny, zc = -L / 2 - .005, (bottom(0) + top(0)) / 2
    box("Grille", (W * .34, .05, H * .11), (0, ny, zc - .02), black_m, .03)
    for i in range(4):
        box(f"GrilleSlat{i + 1}", (W * .31, .02, .008), (0, ny - .03, zc - .02 - H * .04 + i * H * .027), chrome_m, 0)
    for s, tag in ((1, "R"), (-1, "L")):
        box(f"AirIntake_{tag}", (W * .17, .07, H * .13), (s * W * .275, ny + .02, zc - .07), black_m, .045, (0, s * 10, s * 8))
    box("Splitter", (W * .76, .22, .045), (0, ny + .07, bottom(0) - .02), black_m, .02)
    badge = jb.extrude_poly([(-.06, .05), (.06, .05), (.045, -.025), (0, -.065), (-.045, -.025)], depth=.012, name="b",
                            rot=(90, 0, 0), loc=(0, ny - .002, top(0) - .035), material=M("Badge", "#d4a017", 0.9, 0.25))
    put(badge, "Badge")

    # -- hood creases, wipers
    for s, tag in ((1, "R"), (-1, "L")):
        line(f"HoodCrease_{tag}", [(s * width(t) * .45, Y(t), top(t) + .028) for t in (.04, .1, .16, .22, .28)], .009, body_m)
        e = edge[2]
        line(f"Wiper_{tag}", [(s * .08, e[1] - .02, e[4] + .05), (s * .08 + .48, e[1] + .02, e[4] + .085)], .009, black_m)

    # -- tail
    ty, zl = L / 2 + .004, top(1) - .08
    box("TailLightBar", (width(1) * 1.7, .03, .035), (0, ty, zl), tail_m, .008)
    for s, tag in ((1, "R"), (-1, "L")):
        box(f"TailLight_{tag}", (.34, .045, .085), (s * width(1) * .68, ty, zl), tail_m, .02)
    box("RearPlate", (.52, .012, .12), (0, ty + .006, zl - .17), M("Plate", "#f4f4f4"), .005)
    box("Diffuser", (W * .66, .2, .13), (0, L / 2 - .07, bottom(1) - .02), black_m, .03)
    for i in range(5):
        box(f"DiffuserFin{i + 1}", (.022, .2, .1), (-.4 + i * .2, L / 2 - .04, bottom(1) - .07), black_m, .006)
    spoiler_t = .93 if style == "sports" else t1 - .06
    zs = max(H * _interp(c["roof"], spoiler_t), top(spoiler_t)) + .05
    box("Spoiler", (width(spoiler_t) * 1.25, .2, .032), (0, Y(spoiler_t) + .05, zs), black_m if style == "sports" else body_m, .014, (-8, 0, 0))

    # -- wheels, built around the X axis
    tw = R * .74

    def spin(part, profile, x, ay, side, material, steps=48):
        secs = []
        for k in range(steps):
            a = 2 * math.pi * k / steps
            secs.append([(x + side * dx, ay + r * math.cos(a), R + r * math.sin(a)) for dx, r in profile])
        secs.append(secs[0])
        return put(loft(secs, name=part, cap=False, material=material), part)

    for i, ay in enumerate(axles):
        for s, tag in ((1, "R"), (-1, "L")):
            key = f"{'F' if i == 0 else 'R'}{tag}"
            x = s * (half - tw / 2 - .015)
            h = tw / 2
            spin(f"Tyre_{key}", [(-h, R * .70), (-h, R * .92), (-h * .72, R), (h * .72, R), (h, R * .92), (h, R * .70), (-h, R * .70)], x, ay, s, tyre_m)
            for j, dx in enumerate((-h * .35, 0, h * .35)):
                put(jb.torus(R=R * .998, r=.006, name="g", loc=(x + dx, ay, R), rot=(0, 90, 0), material=black_m), f"Tread{j + 1}_{key}")
            spin(f"RimBarrel_{key}", [(h * .95, R * .71), (h * 1.03, R * .68), (h * .8, R * .64), (-h * .8, R * .62), (-h * .8, R * .58)], x, ay, s, rim_m)
            spin(f"BrakeDisc_{key}", [(.0, R * .12), (.0, R * .52), (.03, R * .52), (.03, R * .12)], x, ay, s, chrome_m)
            box(f"Caliper_{key}", (.075, R * .22, R * .46), (x + s * .035, ay + R * .38, R), cal_m, .03)
            for k in range(n_spokes):
                a = 2 * math.pi * k / n_spokes + math.pi / 2
                for q, off in enumerate((-.09, .09)):
                    p0 = (x + s * h * .72, ay + math.cos(a) * R * .12, R + math.sin(a) * R * .12)
                    p1 = (x + s * h * .90, ay + math.cos(a + off) * R * .66, R + math.sin(a + off) * R * .66)
                    put(jb.limb(p0, p1, R * .042, R * .030, sides=6, name="s", material=rim_m), f"Spoke{k + 1}{'ab'[q]}_{key}")
            spin(f"Hub_{key}", [(h * .5, R * .17), (h * .86, R * .16), (h * .92, R * .08), (h * .92, .001)], x, ay, s, rim_m, 24)
            for k in range(5):
                a = 2 * math.pi * k / 5
                bolt = jb.sphere(r=.014, segments=10, rings=6, name="n", loc=(x + s * h * .92, ay + math.cos(a) * R * .12, R + math.sin(a) * R * .12), material=chrome_m)
                put(bolt, f"Bolt{k + 1}_{key}")

    root.location = jb._v3(loc)
    root.rotation_euler.z = math.radians(float(facing))
    return root


REFERENCE = """
PRO HELPERS
 jb.car(name="Car", style="suv"|"sports"|"sedan"|"hatch", paint="#f2b705", rim_color="#2b2d31", caliper="#f2b705", spokes=None,
        loc=(0,0,0), facing=0)   a COMPLETE detailed car (body, wheel arches, cabin glass, wheels with spokes and brakes, lights,
        grille, mirrors, handles, diffuser, exhausts), nose towards -Y, returned as one group. suv = Urus-like, sports = supercar.
        Parts are <name>_Body, <name>_Spoke1a_FR ... so jb.recolor / jb.transform work afterwards.
 jb.loft(sections, name="Hull", color="red", metallic=0.5, roughness=0.3, parent=None)   smooth surface over cross-sections,
        each a list of (x,y,z) with the SAME length: boat hulls, aircraft bodies, curved furniture, weapons, shoes.
"""


def install(lib):
    global jb
    jb = lib
    lib.loft, lib.car = loft, car
    for key, fn in list(vars(lib).items()):
        if not key.startswith("_") and inspect.isfunction(fn) and fn.__module__ in (lib.__name__, __name__) \
                and key not in ("run_op", "namespace", "col", "render", "export"):
            setattr(lib, key, _forgiving(fn))
    lib.OPS = {k: getattr(lib, v.__name__) for k, v in lib.OPS.items()}

    def _missing(attr):
        near = difflib.get_close_matches(attr, [k for k in vars(lib) if not k.startswith("_")], n=3, cutoff=0.4)
        raise AttributeError(f"jb has no '{attr}'. Closest helpers: {', '.join(near) or 'see the API reference'}")

    lib.__getattr__ = _missing

# by ASDcuber521
