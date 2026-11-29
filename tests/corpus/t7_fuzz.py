"""Tier T7 "fuzz / realistic" parts for tests/corpus/generate.py.

t7_parts() returns part dicts with a 'shapes' callable instead of a decorator
builder, so key dims can depend on the random draw.

* Fixed probe cases from the code review (docs/review-1.md): a 2 mm hole, a
  0.5 mm part with a 0.1 mm hole, a 1000 mm part, two disjoint solids, edge-touching
  boxes, an inch-unit STEP, and coaxial holes of two diameters.
* 20 seeded random compositions (t7_rand_NN, seed 7700+NN).  Each has 2-6
  features drawn from: rounded stock corners, a stepped band, a fillet/chamfer on
  the outer perimeter, top pockets (optionally with rounded corners), obround top
  slots, hole patterns (rect/row/polar, mixed diameters including <= 2 mm,
  through or blind), counterbores, and side pockets/windows from random side
  faces.  Values are unrounded (9 decimals, Plasticity-like) and the stock sits
  at random, often negative, coordinates.  Features are placed by rejection
  sampling with clearances, so no two cutters overlap or touch.  Every cut is
  checked to change the volume, and the result must be one valid solid.
"""
import math
import random
import re
import sys

sys.path.append('/opt/fc/lib')
import FreeCAD as App  # noqa: E402
import Part  # noqa: E402

V = App.Vector
CLR = 1.5          # clearance between cutters (mm)


def box(l, w, h, x=0, y=0, z=0):
    return Part.makeBox(l, w, h, V(x, y, z))


def cyl(r, h, x=0, y=0, z=0, d=(0, 0, 1)):
    return Part.makeCylinder(r, h, V(x, y, z), V(*d))


def kd(name, v, alt=()):
    return {'name': name, 'value': float(v), 'alt': [float(a) for a in alt]}


def dkd(name, d):
    return kd(name, d, [d / 2.0])


def _cut_checked(s, tool, what):
    v0 = s.Volume
    r = s.cut(tool).removeSplitter()
    if not (r.Volume < v0 - 1e-9):
        raise RuntimeError('%s removed nothing' % what)
    if len(r.Solids) != 1 or not r.isValid():
        raise RuntimeError('%s broke the solid' % what)
    return r.Solids[0]


# ------------------------------------------------------------------ inch STEP
def to_inch(path):
    """Rewrite the STEP length unit from mm to INCH (coordinates unchanged, so
    OCC reads the part 25.4x larger)."""
    txt = open(path).read()
    m = re.search(r'#(\d+)\s*=\s*\(\s*LENGTH_UNIT\(\)\s*NAMED_UNIT\(\*\)\s*SI_UNIT\(\.MILLI\.,\.METRE\.\)\s*\);', txt)
    if not m:
        raise RuntimeError('length unit entity not found')
    uid = m.group(1)
    k = max(int(x) for x in re.findall(r'^#(\d+)', txt, re.M)) + 1
    inch = ("#%s = ( CONVERSION_BASED_UNIT('INCH',#%d) LENGTH_UNIT() NAMED_UNIT(#%d) );\n"
            "#%d = LENGTH_MEASURE_WITH_UNIT(LENGTH_MEASURE(25.4),#%d);\n"
            "#%d = ( LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT(.MILLI.,.METRE.) );\n"
            "#%d = DIMENSIONAL_EXPONENTS(1.,0.,0.,0.,0.,0.,0.);" % (uid, k, k + 2, k, k + 1, k + 1, k + 2))
    txt = txt[:m.start()] + inch + txt[m.end():]
    open(path, 'w').write(txt)


# ------------------------------------------------------------------ fixed probes
def _fixed():
    P = []

    def add(name, desc, shapes, features, key_dims, optional=(), **flags):
        P.append(dict(name=name, tier='T7', description=desc, shapes=shapes, features=features,
                      key_dims=list(key_dims), optional_dims=list(optional), **flags))

    add('t7_d2_hole', 'Review probe: 50x40x6 plate with one D2 hole (OCC offset crash class, H1)',
        lambda: [box(50, 40, 6).cut(cyl(1, 6, 25, 20)).removeSplitter()],
        [{'type': 'Pad', 'profile': 'rect', 'dims': {'L': 50, 'W': 40, 'H': 6}},
         {'type': 'Pocket', 'profile': 'circle', 'dims': {'D': 2}, 'extent': 'through'}],
        [kd('Length', 50), kd('Width', 40), kd('Height', 6), dkd('HoleDia', 2)])
    add('t7_tiny_0p5mm', 'Review probe: 0.5x0.4x0.2 part with a D0.1 through hole',
        lambda: [box(0.5, 0.4, 0.2).cut(cyl(0.05, 0.2, 0.25, 0.2)).removeSplitter()],
        [{'type': 'Pad', 'profile': 'rect', 'dims': {'L': 0.5, 'W': 0.4, 'H': 0.2}},
         {'type': 'Pocket', 'profile': 'circle', 'dims': {'D': 0.1}, 'extent': 'through'}],
        [kd('Length', 0.5), kd('Width', 0.4), kd('Height', 0.2), dkd('HoleDia', 0.1)])
    add('t7_big_1000mm', 'Review probe: 1000x600x40 plate, D50 through hole, 300x200x15 open-top pocket (H3 param edit)',
        lambda: [box(1000, 600, 40).cut(cyl(25, 40, 200, 300)).cut(box(300, 200, 15, 500, 200, 25)).removeSplitter()],
        [{'type': 'Pad', 'profile': 'rect', 'dims': {'L': 1000, 'W': 600, 'H': 40}},
         {'type': 'Pocket', 'profile': 'circle', 'dims': {'D': 50}, 'extent': 'through'},
         {'type': 'Pocket', 'profile': 'rect', 'dims': {'L': 300, 'W': 200, 'depth': 15}}],
        [kd('Length', 1000), kd('Width', 600), kd('Height', 40), dkd('HoleDia', 50),
         kd('PocketL', 300), kd('PocketW', 200), kd('PocketDepth', 15, [25])])
    add('t7_two_disjoint', 'Review probe: two disjoint boxes in one STEP; one Body cannot hold both, so the tool must flag (partial)',
        lambda: [box(40, 30, 10), box(20, 20, 10, 60, 0, 0)],
        [{'type': 'Pad', 'profile': 'rect', 'dims': {'L': 40, 'W': 30, 'H': 10}},
         {'type': 'Unsupported', 'note': 'second disjoint solid, expect flagged'}],
        [kd('Length', 40), kd('Width', 30), kd('Height', 10)],
        multi_solid=True, allow_multi_body=True, expect_flagged=True)
    add('t7_edge_touch', 'Review probe: two 10 mm cubes sharing only an edge (non-manifold); expect clean partial',
        lambda: [box(10, 10, 10), box(10, 10, 10, 10, 10, 0)],
        [{'type': 'Pad', 'profile': 'rect', 'dims': {'L': 10, 'W': 10, 'H': 10}},
         {'type': 'Unsupported', 'note': 'edge-touching second solid, expect flagged'}],
        [kd('Size', 10)], multi_solid=True, allow_multi_body=True, expect_flagged=True)
    add('t7_inch_box', 'Review probe: STEP in INCH units, 2x1.5x0.5 in with a 0.25 in hole (50.8x38.1x12.7 mm, D6.35)',
        lambda: [box(2, 1.5, 0.5).cut(cyl(0.125, 0.5, 1, 0.75)).removeSplitter()],
        [{'type': 'Pad', 'profile': 'rect', 'dims': {'L': 50.8, 'W': 38.1, 'H': 12.7}},
         {'type': 'Pocket', 'profile': 'circle', 'dims': {'D': 6.35}, 'extent': 'through'}],
        [kd('Length', 50.8), kd('Width', 38.1), kd('Height', 12.7), dkd('HoleDia', 6.35)],
        post_export=to_inch, length_scale=25.4)
    add('t7_coaxial_two_dia', 'Review probe: 40x40x20 block, D20x8 blind hole from top and D10x8 blind hole from bottom, coaxial, 4 mm web',
        lambda: [box(40, 40, 20).cut(cyl(10, 8, 20, 20, 12)).cut(cyl(5, 8, 20, 20, 0)).removeSplitter()],
        [{'type': 'Pad', 'profile': 'rect', 'dims': {'L': 40, 'W': 40, 'H': 20}},
         {'type': 'Pocket', 'profile': 'circle', 'dims': {'D': 20, 'depth': 8}, 'face': '+Z'},
         {'type': 'Pocket', 'profile': 'circle', 'dims': {'D': 10, 'depth': 8}, 'face': '-Z'}],
        [kd('Length', 40), kd('Height', 20), dkd('TopDia', 20), dkd('BottomDia', 10),
         kd('TopDepth', 8, [12]), kd('BottomDepth', 8, [12])])
    return P


# ------------------------------------------------------------------ random compositions
HOLE_D = [1.6, 2.0, 2.4, 3.3, 4.2, 5.5, 6.6, 8.0, 10.0]


class _Comp:
    def __init__(self, seed):
        self.rng = random.Random(seed)
        self.feats, self.kds, self.opt = [], [], []
        self.boxes = []      # 3D keep-out boxes of cutters (x0,y0,z0,x1,y1,z1)

    def U(self, a, b):
        return round(self.rng.uniform(a, b), 9)

    def free(self, bb):
        for o in self.boxes:
            if all(bb[i] < o[i + 3] + CLR and o[i] < bb[i + 3] + CLR for i in range(3)):
                return False
        return True

    def take(self, bb):
        self.boxes.append(bb)

    def build(self):
        r = self.rng
        L, W, H = self.U(40, 160), self.U(30, 110), self.U(8, 35)
        ox, oy, oz = self.U(-250, 250), self.U(-250, 250), self.U(-60, 60)
        self.L, self.W, self.H, self.o = L, W, H, (ox, oy, oz)
        s = box(L, W, H, ox, oy, oz)
        self.feats.append({'type': 'Pad', 'profile': 'rect', 'dims': {'L': L, 'W': W, 'H': H}, 'origin': [ox, oy, oz]})
        self.kds += [kd('StockL', L), kd('StockW', W), kd('StockH', H)]
        n = r.randint(2, 6)
        kinds = []
        pool = ['corner_r', 'step', 'edge', 'pocket', 'pocket', 'slot', 'holes', 'holes', 'cbore', 'side']
        while len(kinds) < n:
            k = r.choice(pool)
            if k in ('corner_r', 'step', 'edge') and k in kinds:
                continue
            kinds.append(k)
        order = {'corner_r': 0, 'edge': 1, 'step': 2}
        kinds.sort(key=lambda k: order.get(k, 3))
        self.cr = 0.0
        self.edge = 0.0
        self.edge_top = False
        self.step = None
        self.small_hole_done = False
        done = []
        for k in kinds:
            try:
                s2 = getattr(self, 'f_' + k)(s)
            except Exception as e:  # deterministic: same seed, same skip
                self.feats.append({'type': 'skipped', 'kind': k, 'why': str(e)[:80]})
                continue
            if s2 is None:
                continue
            if len(s2.Solids) != 1 or not s2.isValid():
                raise RuntimeError('feature %s broke the solid' % k)
            s = s2.Solids[0]
            done.append(k)
        return s, done

    # -------- stock modifiers
    def f_corner_r(self, s):
        R = self.U(2, min(self.L, self.W) / 5)
        vs = [e for e in s.Edges if isinstance(e.Curve, Part.Line) and abs(abs(e.Curve.Direction.z) - 1) < 1e-9]
        s = s.makeFillet(R, vs)
        self.cr = R
        self.feats.append({'type': 'profile_arcs', 'dims': {'R': R}})
        self.kds.append(kd('CornerR', R, [2 * R]))
        return s

    def f_edge(self, s):
        ox, oy, oz = self.o
        top = self.rng.random() < 0.5
        e = self.U(0.5, min(2.5, self.H / 5))
        z = oz + self.H if top else oz
        es = [ed for ed in s.Edges if all(abs(v.Point.z - z) < 1e-7 for v in ed.Vertexes)]
        fillet = self.rng.random() < 0.5
        s = s.makeFillet(e, es) if fillet else s.makeChamfer(e, es)
        self.edge, self.edge_top = e, top
        self.feats.append({'type': 'Fillet' if fillet else 'Chamfer', 'dims': {'size': e},
                           'edges': 'top perimeter' if top else 'bottom perimeter'})
        self.kds.append(kd('EdgeR' if fillet else 'Chamfer', e, [2 * e] if fillet else []))
        if top:
            self.take((ox - 1, oy - 1, oz + self.H - e - 0.5, ox + self.L + 1, oy + self.W + 1, oz + self.H + 1))
        return s

    def f_step(self, s):
        if self.edge_top:
            raise RuntimeError('step with top edge treatment')
        ox, oy, oz = self.o
        sl, sd = self.U(self.L * 0.15, self.L * 0.35), self.U(self.H * 0.2, self.H * 0.5)
        t = box(sl, self.W + 2, sd, ox + self.L - sl, oy - 1, oz + self.H - sd)
        s = _cut_checked(s, t, 'step')
        self.step = (sl, sd)
        self.take((ox + self.L - sl, oy - 1, oz + self.H - sd, ox + self.L + 1, oy + self.W + 1, oz + self.H + 1))
        self.feats.append({'type': 'Pocket', 'profile': 'rect', 'note': 'stepped band on +X end',
                           'dims': {'L': sl, 'depth': sd}})
        self.kds += [kd('StepL', sl, [self.L - sl]), kd('StepDepth', sd, [self.H - sd])]
        # as in t3_stepped_block_*: with a step the overall height may be exposed as band thicknesses
        for k in self.kds:
            if k['name'] == 'StockH':
                k['alt'] = sorted(set(k['alt'] + [float(sd), float(self.H - sd)]))
        return s

    # -------- placement helpers
    def top_region(self, m):
        ox, oy, oz = self.o
        x1 = ox + self.L - (self.step[0] if self.step else 0)
        mm = max(m, self.cr + 2, (self.edge + 2) if self.edge_top else 0)
        return ox + mm, oy + mm, x1 - mm, oy + self.W - mm

    def place_top(self, w, h, depth, tries=60):
        x0, y0, x1, y1 = self.top_region(3)
        ztop = self.o[2] + self.H
        if x1 - x0 < w or y1 - y0 < h:
            return None
        for _ in range(tries):
            x = self.U(x0, x1 - w)
            y = self.U(y0, y1 - h)
            bb = (x, y, ztop - depth, x + w, y + h, ztop + 1)
            if self.free(bb):
                self.take(bb)
                return x, y
        return None

    # -------- cutting features
    def f_pocket(self, s):
        x0, y0, x1, y1 = self.top_region(3)
        pl = self.U(6, max(6.5, min(45, (x1 - x0) * 0.6)))
        pw = self.U(6, max(6.5, min(35, (y1 - y0) * 0.6)))
        depth = self.U(1.5, self.H * 0.6)
        p = self.place_top(pl, pw, depth)
        if p is None:
            raise RuntimeError('no room for pocket')
        t = box(pl, pw, depth + 1, p[0], p[1], self.o[2] + self.H - depth)
        pr = 0.0
        if self.rng.random() < 0.5:
            pr = self.U(0.8, min(pl, pw) / 4)
            t = t.makeFillet(pr, [e for e in t.Edges if isinstance(e.Curve, Part.Line)
                                  and abs(abs(e.Curve.Direction.z) - 1) < 1e-9])
        s = _cut_checked(s, t, 'pocket')
        i = sum(1 for f in self.feats if f.get('kind') == 'pocket') + 1
        self.feats.append({'type': 'Pocket', 'kind': 'pocket', 'profile': 'rounded_rect' if pr else 'rect',
                           'dims': {'L': pl, 'W': pw, 'depth': depth, 'R': pr}, 'corner': [p[0], p[1]]})
        self.kds += [kd('Pocket%dL' % i, pl), kd('Pocket%dW' % i, pw), kd('Pocket%dDepth' % i, depth, [self.H - depth])]
        if pr:
            self.kds.append(kd('Pocket%dR' % i, pr, [2 * pr]))
        self.opt += [kd('Pocket%dX' % i, p[0]), kd('Pocket%dY' % i, p[1])]
        return s

    def f_slot(self, s):
        sw = self.U(3, 10)
        sl = self.U(sw + 4, sw + 30)
        depth = self.U(1.5, self.H * 0.7) if self.rng.random() < 0.6 else self.H
        p = self.place_top(sl, sw, depth)
        if p is None:
            raise RuntimeError('no room for slot')
        r = sw / 2
        z = self.o[2] + self.H - depth
        cx, cy = p[0] + sl / 2, p[1] + r
        st = sl - sw
        t = box(st, sw, depth + 1, cx - st / 2, cy - r, z).fuse(cyl(r, depth + 1, cx - st / 2, cy, z)).fuse(
            cyl(r, depth + 1, cx + st / 2, cy, z)).removeSplitter()
        s = _cut_checked(s, t, 'slot')
        through = depth >= self.H
        self.feats.append({'type': 'Pocket', 'profile': 'obround', 'dims': {'L': sl, 'W': sw, 'depth': depth},
                           'extent': 'through' if through else 'blind', 'center': [cx, cy]})
        self.kds += [kd('SlotW', sw, [r]), kd('SlotL', sl, [st])]
        if not through:
            self.kds.append(kd('SlotDepth', depth, [self.H - depth]))
        return s

    def _hole_d(self, small_ok=True):
        if small_ok and not self.small_hole_done and self.rng.random() < 0.45:
            self.small_hole_done = True
            return self.rng.choice([1.6, 2.0])
        d = self.rng.choice(HOLE_D)
        if self.rng.random() < 0.4:
            d = self.U(d * 0.95, d * 1.05)   # unrounded diameter
        return d

    def f_holes(self, s):
        r = self.rng
        kind = r.choice(['rect', 'row', 'row_mixed', 'polar'])
        d = self._hole_d()
        d2 = self._hole_d(small_ok=False) if kind == 'row_mixed' else d
        if kind == 'row_mixed' and abs(d2 - d) < 0.3:
            d2 = d + 1.5
        through = r.random() < 0.6
        depth = self.H if through else self.U(min(1.5, self.H / 3), self.H * 0.8)
        dm = max(d, d2)
        x0, y0, x1, y1 = self.top_region(2 + dm / 2)
        pts = None
        for _ in range(40):
            if kind == 'rect':
                px, py = self.U(dm + 3, max(dm + 3.5, min(60, x1 - x0))), self.U(dm + 3, max(dm + 3.5, min(50, y1 - y0)))
                w, h = px + dm, py + dm
                c = (self.U(x0, x1 - w), self.U(y0, y1 - h)) if x1 - x0 > w and y1 - y0 > h else None
                if c is None:
                    continue
                pts = [(c[0] + dm / 2 + i * px, c[1] + dm / 2 + j * py) for i in (0, 1) for j in (0, 1)]
                meta = {'pattern': 'rect 2x2', 'pitch': [px, py]}
                extra = [kd('HolePitchX', px), kd('HolePitchY', py)]
            elif kind in ('row', 'row_mixed'):
                nn = r.randint(3, 5)
                pitch = self.U(dm + 2.5, dm + 12)
                w = pitch * (nn - 1) + dm
                if x1 - x0 <= w:
                    continue
                c = (self.U(x0, x1 - w), self.U(y0 + dm / 2, y1 - dm / 2) if y1 - y0 > dm else None)
                if c[1] is None:
                    continue
                pts = [(c[0] + dm / 2 + i * pitch, c[1]) for i in range(nn)]
                meta = {'pattern': 'linear %d' % nn, 'pitch': pitch}
                extra = [kd('HolePitch', pitch)]
            else:
                nn = r.randint(4, 8)
                pcd = self.U(max(2.2 * dm / math.sin(math.pi / nn), 12), 60)
                w = pcd + dm
                if x1 - x0 <= w or y1 - y0 <= w:
                    continue
                c = (self.U(x0 + w / 2, x1 - w / 2), self.U(y0 + w / 2, y1 - w / 2))
                a0 = r.uniform(0, 360 / nn)
                pts = [(c[0] + pcd / 2 * math.cos(math.radians(a0 + 360 * i / nn)),
                        c[1] + pcd / 2 * math.sin(math.radians(a0 + 360 * i / nn))) for i in range(nn)]
                meta = {'pattern': 'polar %d' % nn, 'pcd': pcd}
                extra = [kd('HolePCD', pcd, [pcd / 2])]
            ztop = self.o[2] + self.H
            bb = (min(p[0] for p in pts) - dm / 2, min(p[1] for p in pts) - dm / 2, ztop - depth,
                  max(p[0] for p in pts) + dm / 2, max(p[1] for p in pts) + dm / 2, ztop + 1)
            if self.free(bb):
                self.take(bb)
                break
            pts = None
        if pts is None:
            raise RuntimeError('no room for hole pattern')
        z = self.o[2] + self.H - depth
        for i, (x, y) in enumerate(pts):
            dd = d2 if (kind == 'row_mixed' and i % 2) else d
            s = _cut_checked(s, cyl(dd / 2, depth + 1, x, y, z), 'hole')
        meta.update({'type': 'Pocket', 'profile': 'circle', 'dims': {'D': d, 'D2': d2, 'depth': depth},
                     'extent': 'through' if through else 'blind', 'n': len(pts)})
        self.feats.append(meta)
        self.kds.append(dkd('HoleD%.3g' % d, d))
        if d2 != d:
            self.kds.append(dkd('HoleD%.3g' % d2, d2))
        if not through:
            self.kds.append(kd('HoleDepth', depth, [self.H - depth]))
        self.kds += extra
        return s

    def f_cbore(self, s):
        d = self.rng.choice([3.4, 4.5, 5.5, 6.6])
        cd = round(d * self.U(1.6, 2.0), 9)
        cdep = self.U(1.0, self.H / 2)
        p = self.place_top(cd, cd, self.H)
        if p is None:
            raise RuntimeError('no room for counterbore')
        x, y = p[0] + cd / 2, p[1] + cd / 2
        oz = self.o[2]
        s = _cut_checked(s, cyl(d / 2, self.H + 1, x, y, oz - 0.5), 'cbore hole')
        s = _cut_checked(s, cyl(cd / 2, cdep + 1, x, y, oz + self.H - cdep), 'cbore')
        self.feats.append({'type': 'Pocket', 'profile': 'circle', 'kind': 'counterbore',
                           'dims': {'D': d, 'CD': cd, 'cdepth': cdep}, 'center': [x, y]})
        self.kds += [dkd('CboreHole', d), dkd('CboreDia', cd), kd('CboreDepth', cdep, [self.H - cdep])]
        return s

    def f_side(self, s):
        r = self.rng
        faces = ['-X', '+Y', '-Y'] + ([] if self.step else ['+X'])
        face = r.choice(faces)
        ox, oy, oz = self.o
        along = self.W if 'X' in face else self.L
        depth = self.U(2.5, min(15, (self.L if 'X' in face else self.W) / 4))
        w = self.U(4, max(4.5, min(25, along / 3)))
        zlo_min = oz + (self.edge + 1.5 if (self.edge and not self.edge_top) else 1.5)
        hmax = self.H - (self.step[1] if self.step and face != '-X' else 0)
        open_top = r.random() < 0.5 and not self.edge_top and not (self.step and face != '-X')
        mrg = self.cr + 2 + w / 2
        for _ in range(50):
            c = self.U(mrg, along - mrg) if along - 2 * mrg > 0 else None
            if c is None:
                break
            if open_top:
                zl = self.U(zlo_min, oz + self.H * 0.6)
                zh = oz + self.H + 1
            else:
                zl = self.U(zlo_min, oz + hmax * 0.5)
                zh = self.U(zl + 2, oz + hmax - 1.5) if oz + hmax - 1.5 > zl + 2 else None
                if zh is None:
                    continue
            if face == '-X':
                bb = (ox - 1, oy + c - w / 2, zl, ox + depth, oy + c + w / 2, zh)
            elif face == '+X':
                bb = (ox + self.L - depth, oy + c - w / 2, zl, ox + self.L + 1, oy + c + w / 2, zh)
            elif face == '-Y':
                bb = (ox + c - w / 2, oy - 1, zl, ox + c + w / 2, oy + depth, zh)
            else:
                bb = (ox + c - w / 2, oy + self.W - depth, zl, ox + c + w / 2, oy + self.W + 1, zh)
            if self.free(bb):
                self.take(bb)
                t = box(bb[3] - bb[0], bb[4] - bb[1], bb[5] - bb[2], bb[0], bb[1], bb[2])
                s = _cut_checked(s, t, 'side pocket')
                ht = (oz + self.H - zl) if open_top else (zh - zl)
                self.feats.append({'type': 'Pocket', 'face': face, 'profile': 'rect',
                                   'dims': {'W': w, 'H': ht, 'depth': depth}, 'open_top': open_top})
                self.kds += [kd('SideW', w), kd('SideDepth', depth)]
                if not open_top:
                    self.kds.append(kd('SideH', ht))
                return s
        raise RuntimeError('no room for side pocket')


def _rand(i):
    name = 't7_rand_%02d' % i
    seed = 7700 + i
    cache = {}

    def shapes():
        c = _Comp(seed)
        s, done = c.build()
        cache.update(c=c, done=done)
        return [s]

    p = dict(name=name, tier='T7', shapes=shapes, description='', features=[], key_dims=[], optional_dims=[],
             seed=seed)

    def finalize(p):
        c, done = cache['c'], cache['done']
        p['description'] = 'Seeded random composition (seed %d): %s' % (seed, ', '.join(done) or 'stock only')
        p['features'] = c.feats
        p['key_dims'] = c.kds
        p['optional_dims'] = c.opt + [kd('OriginX', c.o[0]), kd('OriginY', c.o[1]), kd('OriginZ', c.o[2])]
        p['n_random_features'] = len(done)
    p['finalize'] = finalize
    return p


def t7_parts(n_random=20):
    return _fixed() + [_rand(i) for i in range(n_random)]
