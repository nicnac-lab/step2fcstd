#!/opt/fc/bin/python
"""Deterministic generator for the step2fcstd independent test corpus.

Run:  /opt/fc/bin/python step/generate_parts.py
Writes NN_name.stp and truth/NN_name.json next to this file.
No randomness is used (fixed constants only); seed is set anyway.
"""
import sys, os, json, math, random, traceback
sys.path.append('/opt/fc/lib')
import FreeCAD, Part
from FreeCAD import Vector as V

random.seed(12345)
HERE = os.path.dirname(os.path.abspath(__file__))
PARTS = []


def part(num, name, band):
    def deco(fn):
        PARTS.append((num, name, band, fn))
        return fn
    return deco


# ---------------------------------------------------------------- helpers
DIRS = {'x': V(1, 0, 0), 'y': V(0, 1, 0), 'z': V(0, 0, 1)}


def box(l, w, h, x=0, y=0, z=0):
    return Part.makeBox(l, w, h, V(x, y, z))


def cyl(d, h, x=0, y=0, z=0, ax='z'):
    return Part.makeCylinder(d / 2.0, h, V(x, y, z), DIRS[ax])


def fuse(*s):
    r = s[0]
    for o in s[1:]:
        r = r.fuse(o)
    return r.removeSplitter()


def cut(a, *bs):
    for b in bs:
        a = a.cut(b)
    return a.removeSplitter()


def edges_where(sh, f):
    return [e for e in sh.Edges if f(e)]


def is_vert(e):
    b = e.BoundBox
    return b.XLength < 1e-6 and b.YLength < 1e-6 and b.ZLength > 1e-6


def is_dir(e, ax):
    b = e.BoundBox
    L = {'x': b.XLength, 'y': b.YLength, 'z': b.ZLength}
    return L[ax] > 1e-6 and all(L[k] < 1e-6 for k in L if k != ax)


def at_z(e, z):
    b = e.BoundBox
    return abs(b.ZMin - z) < 1e-6 and abs(b.ZMax - z) < 1e-6


def fillet(sh, r, edges):
    return sh.makeFillet(r, edges)


def chamfer(sh, d, edges):
    return sh.makeChamfer(d, edges)


def prism(pts, h, z=0):
    """extrude polygon (list of (x,y)) in XY plane up by h."""
    w = Part.makePolygon([V(x, y, z) for x, y in pts] + [V(pts[0][0], pts[0][1], z)])
    return Part.Face(w).extrude(V(0, 0, h))


def prism_yz(pts, length, x=0):
    w = Part.makePolygon([V(x, y, z) for y, z in pts] + [V(x, pts[0][0], pts[0][1])])
    return Part.Face(w).extrude(V(length, 0, 0))


def prism_xz(pts, length, y=0):
    w = Part.makePolygon([V(px, y, pz) for px, pz in pts] + [V(pts[0][0], y, pts[0][1])])
    return Part.Face(w).extrude(V(0, length, 0))


def stadium(L, W, h, cx=0, cy=0, z=0):
    """obround along X, overall length L, width W."""
    r = W / 2.0
    return fuse(box(L - W, W, h, cx - (L - W) / 2, cy - r, z),
                cyl(W, h, cx - (L - W) / 2, cy, z), cyl(W, h, cx + (L - W) / 2, cy, z))


def rot(sh, axis, ang, center=(0, 0, 0)):
    s = sh.copy()
    s.rotate(V(*center), V(*axis), ang)
    return s


def rnd(x):
    return round(x, 6)


# ------------------------------------------------------------------- BAND A
@part(1, 'block', 'A')
def p01():
    s = box(40, 25, 10)
    return dict(shape=s, desc='Plain rectangular block, one corner at origin.',
                dims=dict(length=40, width=25, height=10),
                exposed=['length', 'width', 'height'], expect='pass',
                tests='Single pad, three dimensions.')


@part(2, 'plate_4holes', 'A')
def p02():
    s = box(80, 50, 5)
    for x, y in [(8, 8), (72, 8), (8, 42), (72, 42)]:
        s = cut(s, cyl(4, 5, x, y))
    return dict(shape=s, desc='80x50x5 plate with four d4 through holes inset 8 mm.',
                dims=dict(length=80, width=50, thickness=5, hole_dia=4, hole_inset=8),
                exposed=['length', 'width', 'thickness', 'hole_dia', 'hole_inset (or hole positions)'],
                expect='pass', tests='Through holes, symmetric rectangular pattern.')


@part(3, 'cylinder', 'A')
def p03():
    s = cyl(30, 20)
    return dict(shape=s, desc='Plain cylinder d30 h20 on XY.',
                dims=dict(diameter=30, height=20), exposed=['diameter', 'height'],
                expect='pass', tests='Circle pad; seam edge only.')


@part(4, 'tube', 'A')
def p04():
    s = cut(cyl(30, 25), cyl(20, 25))
    return dict(shape=s, desc='Tube od30 id20 length 25.',
                dims=dict(od=30, id=20, length=25), exposed=['od', 'id', 'length'],
                expect='pass', tests='Concentric circles pad or revolve.')


@part(5, 'block_center_hole', 'A')
def p05():
    s = cut(box(40, 40, 15), cyl(12, 15, 20, 20))
    return dict(shape=s, desc='40x40x15 block, centred d12 through hole.',
                dims=dict(side=40, height=15, hole_dia=12), exposed=['side', 'height', 'hole_dia'],
                expect='pass', tests='Centred hole; hole position equals half-size.')


@part(6, 'negative_coords_block', 'A')
def p06():
    s = cut(box(30, 20, 12, -50, -30, -5), cyl(5, 12, -35, -20, -5))
    return dict(shape=s, desc='30x20x12 block in negative XYZ with d5 hole at its centre.',
                dims=dict(length=30, width=20, height=12, hole_dia=5, x0=-50, y0=-30, z0=-5),
                exposed=['length', 'width', 'height', 'hole_dia'], expect='pass',
                tests='Part not at positive octant; sign handling.')


@part(7, 'hex_prism', 'A')
def p07():
    af = 20.0
    R = af / math.sqrt(3)
    pts = [(R * math.cos(math.radians(60 * i)), R * math.sin(math.radians(60 * i))) for i in range(6)]
    s = prism(pts, 12)
    return dict(shape=s, desc='Hexagonal prism, 20 across flats, 12 tall, centred at origin.',
                dims=dict(across_flats=20, height=12), exposed=['across_flats or circumradius', 'height'],
                expect='pass', tests='Regular polygon sketch constraints.')


@part(8, 'washer', 'A')
def p08():
    s = cut(cyl(24, 2.5), cyl(10, 2.5))
    return dict(shape=s, desc='Thin washer od24 id10 t2.5.',
                dims=dict(od=24, id=10, thickness=2.5), exposed=['od', 'id', 'thickness'],
                expect='pass', tests='Thin aspect ratio.')


# ------------------------------------------------------------------- BAND B
@part(9, 'pocket_block', 'B')
def p09():
    s = cut(box(50, 40, 20), box(30, 20, 12, 10, 10, 8))
    return dict(shape=s, desc='50x40x20 block with blind 30x20 rectangular pocket 12 deep, sharp corners.',
                dims=dict(length=50, width=40, height=20, pocket_l=30, pocket_w=20, pocket_depth=12),
                exposed=['all six', 'pocket offsets'], expect='pass', tests='Blind pocket from top.')


@part(10, 'slot_plate', 'B')
def p10():
    s = cut(box(70, 30, 6), stadium(40, 8, 6, 35, 15))
    return dict(shape=s, desc='70x30x6 plate with centred through slot 40 long, 8 wide (rounded ends).',
                dims=dict(length=70, width=30, thickness=6, slot_len=40, slot_w=8),
                exposed=['all five'], expect='pass', tests='Obround cut; arcs tangent to lines.')


@part(11, 'counterbore_plate', 'B')
def p11():
    s = box(60, 40, 10)
    for x, y in [(10, 10), (50, 10), (10, 30), (50, 30)]:
        s = cut(s, cyl(5.5, 10, x, y), cyl(10, 4, x, y, 6))
    return dict(shape=s, desc='60x40x10 plate, 4 counterbored holes d5.5 / cbore d10 depth 4 (from top).',
                dims=dict(length=60, width=40, thickness=10, hole_dia=5.5, cbore_dia=10, cbore_depth=4, inset=10),
                exposed=['all'], expect='pass', tests='Coaxial stepped holes.')


@part(12, 'rounded_plate', 'B')
def p12():
    s = box(70, 45, 5)
    s = fillet(s, 6, edges_where(s, is_vert))
    s = cut(s, cyl(5, 5, 12, 22.5), cyl(5, 5, 58, 22.5))
    return dict(shape=s, desc='70x45x5 plate, corner radius 6, two d5 holes.',
                dims=dict(length=70, width=45, thickness=5, corner_r=6, hole_dia=5, hole_x=12),
                exposed=['all'], expect='pass', tests='2D rounded rectangle profile.')


@part(13, 'boss_plate', 'B')
def p13():
    s = fuse(box(60, 40, 4), cyl(16, 10, 30, 20, 4))
    s = cut(s, cyl(6, 12, 30, 20, 2))
    return dict(shape=s, desc='60x40x4 plate with centred boss d16 h10 above it and d6 blind hole (12 deep from boss top).',
                dims=dict(length=60, width=40, plate_t=4, boss_dia=16, boss_h=10, hole_dia=6, hole_depth=12),
                exposed=['all'], expect='pass', tests='Pad on pad, blind hole into boss and plate.')


@part(14, 'ribbed_plate', 'B')
def p14():
    s = box(60, 40, 3)
    for x in (14, 29, 44):
        s = fuse(s, box(2, 40, 10, x, 0, 3))
    return dict(shape=s, desc='60x40x3 plate with three 2 mm ribs 10 tall, spaced 15.',
                dims=dict(length=60, width=40, plate_t=3, rib_t=2, rib_h=10, rib_pitch=15, rib_x0=14),
                exposed=['all', 'rib count'], expect='pass', tests='Thin ribs, pattern.')


@part(15, 'stepped_block', 'B')
def p15():
    s = fuse(box(20, 30, 5), box(20, 30, 10, 20, 0, 0), box(20, 30, 15, 40, 0, 0))
    return dict(shape=s, desc='Three 20 mm wide steps of height 5/10/15, depth 30.',
                dims=dict(step_w=20, depth=30, h1=5, h2=10, h3=15), exposed=['all'],
                expect='pass', tests='Stepped heights; staircase profile.')


@part(16, 'chamfer_block', 'B')
def p16():
    s = box(40, 30, 15)
    s = chamfer(s, 2, edges_where(s, lambda e: at_z(e, 15)))
    s = chamfer(s, 1, edges_where(s, lambda e: at_z(e, 0)))
    return dict(shape=s, desc='40x30x15 block, 2 mm chamfer on top edges, 1 mm on bottom edges.',
                dims=dict(length=40, width=30, height=15, top_chamfer=2, bottom_chamfer=1),
                exposed=['all'], expect='pass', tests='3D chamfers, two sizes.')


@part(17, 'fillet_top_block', 'B')
def p17():
    s = box(50, 30, 20)
    s = fillet(s, 5, edges_where(s, lambda e: at_z(e, 20)))
    return dict(shape=s, desc='50x30x20 block, top four edges filleted r5.',
                dims=dict(length=50, width=30, height=20, fillet_r=5), exposed=['all'],
                expect='pass', tests='3D fillet with corner patches (spherical).')


@part(18, 'shelf_peg', 'B')
def p18():
    s = fuse(cyl(14, 3), cyl(6, 30, 0, 0, 3))
    s = chamfer(s, 1, edges_where(s, lambda e: at_z(e, 33)))
    return dict(shape=s, desc='Shelf peg: d14x3 flange, d6x30 pin with 1 mm tip chamfer.',
                dims=dict(flange_d=14, flange_t=3, pin_d=6, pin_len=30, tip_chamfer=1),
                exposed=['all'], expect='pass', tests='Turned part with chamfer.')


@part(19, 'spacer_stepped', 'B')
def p19():
    s = fuse(cyl(20, 5), cyl(12, 10, 0, 0, 5))
    s = cut(s, cyl(4, 15))
    return dict(shape=s, desc='Stepped spacer d20x5 + d12x10 with d4 bore.',
                dims=dict(d1=20, h1=5, d2=12, h2=10, bore=4), exposed=['all'], expect='pass',
                tests='Revolve-like stepped profile or two pads.')


# ------------------------------------------------------------------- BAND C
@part(20, 'enclosure_base', 'C')
def p20():
    L, W, H, wall, r = 80, 50, 30, 2, 4
    outer = box(L, W, H)
    outer = fillet(outer, r, edges_where(outer, is_vert))
    inner = box(L - 2 * wall, W - 2 * wall, H, wall, wall, wall)
    inner = fillet(inner, r - wall, edges_where(inner, is_vert))
    s = cut(outer, inner)
    # lip: reduce wall to 1 mm for top 2 mm
    lipcut = box(L - 2, W - 2, 2, 1, 1, H - 2)
    lipcut = fillet(lipcut, r - 1, edges_where(lipcut, is_vert))
    s = cut(s, lipcut)
    for x, y in [(9, 9), (L - 9, 9), (9, W - 9), (L - 9, W - 9)]:
        boss = cut(cyl(7, H - wall - 8, x, y, wall), cyl(2.6, 14, x, y, H - 18))
        s = fuse(s, boss)
    return dict(shape=s, desc='80x50x30 open-top enclosure, wall 2, corner r4, 1 mm lip step at top, four d7 screw bosses with d2.6 pilot holes.',
                dims=dict(length=80, width=50, height=30, wall=2, corner_r=4, lip_h=2, boss_od=7, pilot_d=2.6, boss_inset=9, boss_h=20),
                exposed=['length', 'width', 'height', 'wall', 'corner_r', 'boss_od', 'pilot_d'],
                expect='partial_acceptable: internal fillets+bosses are hard; pass preferred',
                tests='Shell with cavity, lip, bosses, pilot holes.')


@part(21, 'enclosure_lid', 'C')
def p21():
    L, W, T, r = 80, 50, 2.5, 4
    s = box(L, W, T)
    s = fillet(s, r, edges_where(s, is_vert))
    ring_o = box(L - 4.4, W - 4.4, 2, 2.2, 2.2, T)
    ring_o = fillet(ring_o, 2, edges_where(ring_o, is_vert))
    ring_i = box(L - 8.4, W - 8.4, 2, 4.2, 4.2, T)
    s = fuse(s, cut(ring_o, ring_i))
    for x, y in [(9, 9), (L - 9, 9), (9, W - 9), (L - 9, W - 9)]:
        s = cut(s, cyl(3.4, T, x, y))
    return dict(shape=s, desc='80x50x2.5 lid with 2 mm tall inner lip ring and four d3.4 screw holes.',
                dims=dict(length=80, width=50, thickness=2.5, corner_r=4, lip_h=2, lip_wall=2, hole_dia=3.4, hole_inset=9),
                exposed=['all main'], expect='pass', tests='Rounded plate + ring pad + holes.')


@part(22, 'l_bracket', 'C')
def p22():
    t = 4
    s = fuse(box(60, 30, t), box(t, 30, 40, 0, 0, 0))
    s = fillet(s, 4, edges_where(s, lambda e: is_dir(e, 'y') and abs(e.BoundBox.XMin - t) < 1e-6 and abs(e.BoundBox.ZMin - t) < 1e-6))
    s = fillet(s, 8, edges_where(s, lambda e: is_dir(e, 'y') and abs(e.BoundBox.XMin) < 1e-6 and abs(e.BoundBox.ZMin) < 1e-6))
    for x in (25, 50):
        for y in (8, 22):
            s = cut(s, cyl(5, t, x, y))
    for z in (20, 32):
        for y in (8, 22):
            s = cut(s, cyl(5, t, 0, y, z, 'x'))
    return dict(shape=s, desc='L bracket t4, 60 base x 40 upright x 30 wide, inner bend r4, outer r8, 4 holes in base and 4 in upright (d5, 2x2 each).',
                dims=dict(base_len=60, height=40, width=30, thickness=4, inner_r=4, outer_r=8, hole_dia=5),
                exposed=['all main'], expect='pass', tests='Bend fillets (cylindrical), hole patterns on two orthogonal faces.')


@part(23, 'u_bracket', 'C')
def p23():
    t = 4
    s = fuse(box(60, 30, t), box(t, 30, 34, 0, 0, 0), box(t, 30, 34, 56, 0, 0))
    s = fillet(s, 6, edges_where(s, lambda e: is_dir(e, 'y') and e.BoundBox.ZMin < 1e-6 and (e.BoundBox.XMin < 1e-6 or abs(e.BoundBox.XMin - 60) < 1e-6)))
    s = cut(s, cyl(6, t, 30, 15))
    for y in (8, 22):
        s = cut(s, cyl(4.5, t, 0, y, 22, 'x'), cyl(4.5, t, 56, y, 22, 'x'))
    return dict(shape=s, desc='U bracket t4, 60 wide inside-to-outside, 34 tall legs, 30 deep, outer bend r6, base hole d6, 2 holes d4.5 per leg.',
                dims=dict(width=60, depth=30, height=34, thickness=4, outer_r=6, base_hole=6, leg_hole=4.5),
                exposed=['all main'], expect='pass', tests='Symmetric legs, bends, holes on opposite faces.')


@part(24, 'phone_stand', 'C')
def p24():
    prof = [(0, 0), (80, 0), (80, 12), (30, 70), (18, 62), (45, 12), (0, 12)]
    s = prism_yz(prof, 70)
    slot = rot(box(100, 5, 14, -10, 0, 0), (1, 0, 0), 20)
    slot.translate(V(0, 30, 14))
    s = cut(s, slot)
    s = cut(s, cyl(14, 12, 35, 12, 0))
    return dict(shape=s, desc='Phone stand: extruded wedge profile (YZ), back plate leaning ~58 deg, inclined 5 mm slot cut at 20 deg, d14 vertical hole through base front.',
                dims=dict(width=70, base_len=80, base_t=12, back_top_y=30, back_top_z=70, slot_w=5, slot_angle=20, cable_dia=14),
                exposed=['profile points', 'width', 'slot width'],
                expect='partial_acceptable: slot is not axis aligned', tests='Extruded profile + angled slot + cross hole.')


@part(25, 'hinge_leaf', 'C')
def p25():
    s = box(45, 30, 3, 8, 0, 0)
    for (y0, y1) in [(0, 10), (20, 30)]:
        pass
    k = cyl(8, 30, 4, 0, 4, 'y')
    s = fuse(s, k, box(4, 30, 4, 4, 0, 0))
    # gaps for mating knuckle
    s = cut(s, box(10, 10, 12, 0, 10, -2))
    s = cut(s, cyl(3.2, 30, 4, 0, 4, 'y'))
    for x in (22, 42):
        s = cut(s, cyl(3.5, 3, x, 15))
    return dict(shape=s, desc='Hinge leaf 45x30x3 with d8 knuckle (axis along Y) split by a 10 mm gap, d3.2 pin hole, two d3.5 screw holes.',
                dims=dict(leaf_l=45, leaf_w=30, leaf_t=3, knuckle_d=8, pin_d=3.2, gap_w=10, screw_d=3.5),
                exposed=['all main'], expect='partial_acceptable: knuckle tangent geometry', tests='Cylinder fused tangent to plate, cross hole through gap.')


@part(26, 'hexnut_trap', 'C')
def p26():
    af = 5.6
    R = af / math.sqrt(3)
    hexp = prism([(R * math.cos(math.radians(60 * i)), R * math.sin(math.radians(60 * i))) for i in range(6)], 2.6, 0)
    hexp.translate(V(15, 15, 5.4))
    slot = box(20, af, 2.6, 15, 15 - af / 2, 5.4)
    s = cut(box(30, 30, 8), cyl(3.4, 8, 15, 15), hexp, slot)
    return dict(shape=s, desc='30x30x8 block, d3.4 bolt hole, M3 hex nut trap (5.6 AF, 2.6 deep) with slide-in slot to +X edge.',
                dims=dict(side=30, height=8, bolt_d=3.4, nut_af=5.6, nut_depth=2.6, trap_z=5.4),
                exposed=['all'], expect='pass', tests='Hex pocket + slot blended, hole.')


@part(27, 'nameplate', 'C')
def p27():
    s = box(100, 30, 4)
    s = fillet(s, 3, edges_where(s, is_vert))
    rec = box(90, 20, 1, 5, 5, 3)
    rec = fillet(rec, 2, edges_where(rec, is_vert))
    s = cut(s, rec, cyl(3.5, 4, 5, 15), cyl(3.5, 4, 95, 15))
    s = cut(s, cyl(3.5, 4, 5, 15))
    return dict(shape=s, desc='100x30x4 plate r3 corners, 90x20x1 recess with r2 corners, two d3.5 end holes.',
                dims=dict(length=100, width=30, thickness=4, corner_r=3, rec_l=90, rec_w=20, rec_depth=1, rec_r=2, hole_d=3.5),
                exposed=['all'], expect='pass', tests='Shallow recess with corner radii, holes breaking into recess.')


@part(28, 'organiser_tray', 'C')
def p28():
    s = box(120, 80, 25)
    s = fillet(s, 5, edges_where(s, is_vert))
    def comp(x, y, l, w):
        t = box(l, w, 30, x, y, 2)
        t = fillet(t, 3, edges_where(t, is_vert))
        t = fillet(t, 1.5, edges_where(t, lambda e: at_z(e, 2)))
        return t
    s = cut(s, comp(4, 4, 50, 72), comp(58, 4, 58, 34), comp(58, 42, 58, 34))
    return dict(shape=s, desc='120x80x25 tray, r5 outer corners, three filleted compartments (one 50x72, two 58x34), floor 2, vertical r3 and floor r1.5.',
                dims=dict(length=120, width=80, height=25, floor=2, outer_r=5, comp_corner_r=3, floor_fillet=1.5, wall=4),
                exposed=['all main'], expect='partial_acceptable: floor fillets can be hard; pass preferred',
                tests='Multiple pockets with vertical and floor fillets.')


@part(29, 'cable_clip', 'C')
def p29():
    s = cut(cyl(14, 12, 0, 0, 3, 'y').translate(V(0, 0, 0)) if False else Part.makeCylinder(7, 12, V(0, 0, 10), V(0, 1, 0)),
            Part.makeCylinder(5, 12, V(0, 0, 10), V(0, 1, 0)))
    s = cut(s, box(7, 12, 8, -3.5, 0, 12))
    s = fuse(s, box(24, 12, 3, -12, 0, 0), box(10, 12, 6, -5, 0, 3))
    s = cut(s, cyl(3.5, 3, -9, 6), cyl(3.5, 3, 9, 6))
    return dict(shape=s, desc='Cable clip: C ring od14 id10 (7 mm gap at top, axis Y) on 24x12x3 base with two d3.5 screw holes.',
                dims=dict(ring_od=14, ring_id=10, gap=7, length=12, base_w=24, base_t=3, hole_d=3.5),
                exposed=['all main'], expect='partial_acceptable: ring/base tangent union', tests='Revolved/Y-axis circles, base fuse, gap slot.')


@part(30, 'wall_hook', 'C')
def p30():
    s = box(20, 4, 60, -10, 0, 0)
    ann = cut(Part.makeCylinder(15, 10, V(0, 19, 25), V(1, 0, 0)), Part.makeCylinder(9, 10, V(0, 19, 25), V(1, 0, 0)))
    ann.translate(V(-5, 0, 0))
    half = ann.common(box(10, 40, 40, -5, 4, 10).cut(box(10, 40, 40, -5, 19, 25)).fuse(box(10, 40, 15, -5, 4, 10)))
    arm = box(10, 15, 6, -5, 4, 10)
    s = fuse(s, ann.common(box(10, 40, 25, -5, 4, 0)), arm)
    s = cut(s, cyl(4.5, 4, 0, 0, 12, 'y'), cyl(4.5, 4, 0, 0, 48, 'y'))
    return dict(shape=s, desc='Wall hook: 20x4x60 backplate with 2 holes, J hook from a 10 wide half annulus (R15/9) fused at the base.',
                dims=dict(plate_w=20, plate_t=4, plate_h=60, hook_Ro=15, hook_Ri=9, hook_w=10, hole_d=4.5),
                exposed=['plate dims', 'hook radii'], expect='partial_acceptable: swept/revolved arc segment',
                tests='Arc extrusion with tangent joins.')


# ------------------------------------------------------------------- BAND D
@part(31, 'angled_hole', 'D')
def p31():
    s = box(50, 40, 20)
    s = cut(s, Part.makeCylinder(3, 60, V(10, 20, -5), rot(box(1, 1, 1), (0, 1, 0), 0).BoundBox and V(math.sin(math.radians(30)), 0, math.cos(math.radians(30)))))
    s = cut(s, cyl(8, 20, 35, 20))
    return dict(shape=s, desc='50x40x20 block with a d6 hole drilled 30 deg off vertical (in XZ) plus a normal d8 vertical hole.',
                dims=dict(length=50, width=40, height=20, hole_dia=6, hole_angle=30, vhole_d=8),
                exposed=['block dims', 'vertical hole'], expect='partial_acceptable: oblique hole',
                tests='Non axis-aligned cylindrical cut.')


@part(32, 'tapered_loft', 'D')
def p32():
    def rect(l, w, z):
        return Part.makePolygon([V(-l / 2, -w / 2, z), V(l / 2, -w / 2, z), V(l / 2, w / 2, z), V(-l / 2, w / 2, z), V(-l / 2, -w / 2, z)])
    s = Part.makeLoft([rect(40, 30, 0), rect(34, 24, 20)], True, True)
    s = cut(s, cyl(8, 20))
    return dict(shape=s, desc='Drafted block: ruled loft 40x30 at z0 to 34x24 at z20 (about 8.5 deg draft) with d8 through hole.',
                dims=dict(base_l=40, base_w=30, top_l=34, top_w=24, height=20, hole_d=8),
                exposed=['base size', 'height', 'draft angle or top size', 'hole_d'],
                expect='partial_acceptable: tapered faces are not axis aligned', tests='Slanted planar faces (draft).')


@part(33, 'knob_flats', 'D')
def p33():
    prof = Part.makePolygon([V(0, 0, 0), V(20, 0, 0), V(20, 0, 10), V(17, 0, 18), V(0, 0, 18), V(0, 0, 0)])
    s = Part.Face(prof).revolve(V(0, 0, 0), V(0, 0, 1), 360)
    for k in range(10):
        f = box(10, 40, 12, 18.8, -20, -1)
        f.rotate(V(0, 0, 0), V(0, 0, 1), 36 * k)
        s = s.cut(f)
    hole = cut(cyl(6, 12), box(3, 10, 12, 1.5, -5, 0))
    s = cut(s, hole)
    return dict(shape=s, desc='Revolved knob d40 skirt h10, cone to d34 top at h18, ten shallow knurl-like flats (chord depth ~1.2), d6 blind D-hole 12 deep.',
                dims=dict(dia=40, skirt_h=10, top_h=18, top_dia=34, flats=10, flat_inset=1.2, shaft_d=6, d_flat=1.5, hole_depth=12),
                exposed=['dia', 'heights', 'shaft_d'], expect='partial_acceptable: flats and D cut',
                tests='Revolve + polar pattern of flats + D-hole.')


@part(34, 'gear_polygon', 'D')
def p34():
    N, rr, rt = 12, 16.5, 20.0
    pts = []
    for i in range(N):
        a = i * 360.0 / N
        for da, r in [(-9, rr), (-5, rt), (5, rt), (9, rr)]:
            pts.append((r * math.cos(math.radians(a + da)), r * math.sin(math.radians(a + da))))
    s = prism(pts, 6)
    s = cut(s, cyl(8, 6), box(2.5, 3, 6, 3, -1.5, 0))
    return dict(shape=s, desc='Gear-like polygon: 12 trapezoid teeth (root r16.5, tip r20), 6 thick, d8 bore with keyway 3 x 2.5.',
                dims=dict(teeth=12, root_r=16.5, tip_r=20, thickness=6, bore_d=8, key_w=3),
                exposed=['teeth count', 'radii', 'thickness', 'bore'],
                expect='partial_acceptable: 48 side planes', tests='Large number of planar faces on a polar pattern.')


@part(35, 'shell_wall', 'D')
def p35():
    s = box(60, 40, 30)
    s = fillet(s, 5, edges_where(s, is_vert))
    top = [f for f in s.Faces if abs(f.CenterOfMass.z - 30) < 1e-6 and f.Surface.TypeId == 'Part::GeomPlane'][0]
    try:
        s = s.makeThickness([top], -2, 1e-3)
        how = 'makeThickness'
    except Exception:
        inner = box(56, 36, 30, 2, 2, 2)
        inner = fillet(inner, 3, edges_where(inner, is_vert))
        s = cut(s, inner)
        how = 'cut fallback'
    return dict(shape=s, desc='Open-top box 60x40x30, r5 vertical corners, uniform 2 mm wall via ' + how + '.',
                dims=dict(length=60, width=40, height=30, corner_r=5, wall=2),
                exposed=['all'], expect='pass or partial; offset surfaces (inner r3)', tests='Uniform-wall shell.')


@part(36, 'chamfer_fillet_mix', 'D')
def p36():
    s = box(50, 30, 20)
    s = fillet(s, 5, edges_where(s, is_vert))
    s = chamfer(s, 2, edges_where(s, lambda e: at_z(e, 20)))
    s = fillet(s, 1.5, edges_where(s, lambda e: at_z(e, 0)))
    return dict(shape=s, desc='50x30x20 block: vertical r5, top loop chamfer 2, bottom loop fillet 1.5.',
                dims=dict(length=50, width=30, height=20, vert_r=5, top_chamfer=2, bottom_fillet=1.5),
                exposed=['all'], expect='partial_acceptable (blend order)', tests='Blends meeting at corners.')


@part(37, 'rot_z_plate', 'D')
def p37():
    s = box(60, 30, 6)
    s = cut(s, box(20, 10, 3, 20, 10, 3), cyl(5, 6, 8, 15), cyl(5, 6, 52, 15))
    s = rot(s, (0, 0, 1), 30)
    return dict(shape=s, desc='60x30x6 plate with pocket 20x10x3 and two d5 holes, whole part rotated 30 deg about Z.',
                dims=dict(length=60, width=30, thickness=6, pocket=(20, 10, 3), hole_d=5, rotation_z=30),
                exposed=['plate dims', 'pocket dims', 'hole_d'], expect='pass preferred (README: whole part rotated about one axis)',
                tests='Orientation recovery.')


@part(38, 'tilted_part', 'D')
def p38():
    s = box(50, 30, 8)
    s = cut(s, cyl(6, 8, 15, 15), box(14, 10, 4, 28, 10, 4))
    s = rot(s, (1, 2, 0.5), 33, (25, 15, 4))
    return dict(shape=s, desc='50x30x8 plate with d6 hole and pocket, rotated 33 deg about oblique axis (1,2,0.5).',
                dims=dict(length=50, width=30, thickness=8, hole_d=6, pocket=(14, 10, 4), rotation=33),
                exposed=['plate dims', 'hole_d', 'pocket'], expect='partial_acceptable: arbitrary orientation',
                tests='General rotation, no axis alignment.')


@part(39, 'ramp_slot', 'D')
def p39():
    s = box(50, 40, 20)
    s = cut(s, prism_xz([(0, 20), (0, 8), (30, 20)], 40))
    sl = rot(box(60, 6, 4, -5, 17, -2), (0, 1, 0), -30)
    sl.translate(V(20, 0, 14))
    s = cut(s, sl)
    return dict(shape=s, desc='50x40x20 block with a 30 deg ramp (XZ wedge cut, run 30 rise 12) and an inclined 6 wide groove cut into it.',
                dims=dict(length=50, width=40, height=20, ramp_run=30, ramp_rise=12, groove_w=6),
                exposed=['block', 'ramp', 'groove width'], expect='partial_acceptable', tests='Inclined plane + inclined cut.')


@part(40, 'dome_button', 'D')
def p40():
    sph = Part.makeSphere(25, V(0, 0, -11))
    s = sph.common(cyl(30, 20))
    s = fillet(s, 1, edges_where(s, lambda e: at_z(e, 0)))
    s = cut(s, Part.makeTorus(15, 0.8, V(0, 0, 4)))
    return dict(shape=s, desc='Button: d30 cylinder capped by R25 sphere (cap top z=14), bottom edge r1, shallow toroidal groove.',
                dims=dict(dia=30, sphere_R=25, sphere_z=-11, bottom_r=1, groove_r=0.8),
                exposed=['dia', 'sphere radius/height'], expect='partial_acceptable', tests='Spherical and toroidal faces.')


@part(41, 'drawer_pull', 'D')
def p41():
    bar = cyl(10, 80, -40, 0, 25, 'x')
    posts = fuse(cyl(8, 25, -30, 0, 0), cyl(8, 25, 30, 0, 0))
    s = fuse(bar, posts)
    try:
        ed = [e for e in s.Edges if e.Curve.TypeId == 'Part::GeomCircle' and abs(e.Curve.Radius - 4) < 1e-6 and 20 < e.BoundBox.ZMin < 30]
        s = fillet(s, 2, ed)
    except Exception:
        pass
    s = cut(s, cyl(3.3, 12, -30, 0, 0), cyl(3.3, 12, 30, 0, 0))
    return dict(shape=s, desc='Drawer pull: d10x80 bar on two d8 posts (spacing 60, height 25), post/bar junction fillets r2, M4 tapped holes d3.3x12.',
                dims=dict(bar_d=10, bar_len=80, post_d=8, post_pitch=60, height=25, hole_d=3.3, junction_r=2),
                exposed=['all main'], expect='partial_acceptable: cylinder-cylinder intersection curves',
                tests='Intersecting cylinders with fillets.')


@part(42, 'countersink_plate', 'D')
def p42():
    s = box(60, 40, 6)
    for x, y in [(10, 10), (50, 10), (10, 30), (50, 30)]:
        s = cut(s, cyl(4.5, 6, x, y), Part.makeCone(0, 4.5, 4.5, V(x, y, 6 - 4.5)).fuse(Part.makeCone(4.5, 4.5, 0.001, V(x, y, 6))) if False else Part.makeCone(4.5, 0, 4.5, V(x, y, 6 - 4.5), V(0, 0, 1)).mirror(V(0, 0, 0), V(0, 0, 1)) if False else Part.makeCone(0.0, 4.5, 4.5, V(x, y, 1.5)))
    return dict(shape=s, desc='60x40x6 plate, four 90-degree countersunk holes (d4.5 shank, head d9 at top).',
                dims=dict(length=60, width=40, thickness=6, shank_d=4.5, head_d=9, angle=90),
                exposed=['all'], expect='partial_acceptable: conical cuts', tests='Conical hole faces.')


# ------------------------------------------------------------------- BAND E
@part(43, 'compound_touching', 'E')
def p43():
    a = box(30, 20, 10)
    b = box(30, 20, 10, 30, 0, 0)
    c = cyl(10, 12, 15, 10, 10)
    s = Part.makeCompound([a, b, c])
    return dict(shape=s, desc='Compound of three touching solids: two 30x20x10 blocks side by side and a d10x12 cylinder on top of the first.',
                dims=dict(block=(30, 20, 10), cyl_d=10, cyl_h=12), exposed=['dims of whole'],
                expect='partial_acceptable (README says only largest solid is built; flagging the rest is honest). exit 0 only if all three represented',
                tests='Multi-solid compound with shared faces.')


@part(44, 'unrounded_values', 'E')
def p44():
    L, W, H = 37.284619302, 21.907340211, 8.318273614
    s = box(L, W, H)
    s = fillet(s, 2.718281828, edges_where(s, is_vert))
    hd, hx, hy = 5.123456789, 11.3141592653, 10.9540311
    s = cut(s, cyl(hd, H, hx, hy))
    return dict(shape=s, desc='Block 37.284619302 x 21.907340211 x 8.318273614, vertical fillets r2.718281828, hole d5.123456789 at (11.3141592653, 10.9540311).',
                dims=dict(length=L, width=W, height=H, fillet_r=2.718281828, hole_d=hd, hole_x=hx, hole_y=hy),
                exposed=['all with unrounded values (snapping optional)'], expect='pass', tests='Tolerance tolerance; no snapping to round numbers required.')


@part(45, 'sliver_faces', 'E')
def p45():
    s = box(40, 30, 10)
    s = fuse(s, box(20, 15, 0.03, 10, 7.5, 10))
    s = cut(s, box(0.08, 30, 3, 30, 0, 7))
    s = chamfer(s, 0.05, [e for e in s.Edges if at_z(e, 0) and abs(e.BoundBox.YMin) < 1e-9 and abs(e.BoundBox.YMax - 0) < 1e-9 or False] or [])
    return dict(shape=s, desc='40x30x10 block with 0.03 mm raised pad on top and a 0.08 mm wide slit 3 mm deep through full Y.',
                dims=dict(length=40, width=30, height=10, pad_h=0.03, slit_w=0.08, slit_depth=3),
                exposed=['block dims'], expect='partial_acceptable (slivers); must not crash or lose the body',
                tests='Tiny faces below default tolerance 0.01-ish.')


@part(46, 'tangent_stadium', 'E')
def p46():
    s = stadium(60, 20, 6, 30, 10)
    s = cut(s, stadium(40, 10, 3, 30, 10, 3), cyl(6, 6, 10, 10))
    s = fuse(s, cyl(6, 4, 50, 10, 6))
    return dict(shape=s, desc='Obround plate 60x20x6 (fully round ends, lines tangent to arcs), obround recess 40x10x3 and d6 hole at one end, small d6 boss at other.',
                dims=dict(length=60, width=20, thickness=6, rec_l=40, rec_w=10, rec_depth=3, hole_d=6, boss_d=6, boss_h=4),
                exposed=['all'], expect='pass', tests='Tangent line-arc chains, hole in tangent-arc region.')


@part(47, 'coplanar_fuse_unrefined', 'E')
def p47():
    a, b, c = box(30, 20, 10), box(30, 20, 10, 30, 0, 0), box(30, 20, 10, 60, 0, 0)
    s = a.fuse(b).fuse(c).fuse(cyl(8, 5, 15, 10, 10))   # deliberately not refined
    return dict(shape=s, desc='Three abutting 30x20x10 blocks fused WITHOUT removeSplitter (coplanar split faces) plus a d8x5 boss on top.',
                dims=dict(total_length=90, width=20, height=10, boss_d=8, boss_h=5),
                exposed=['length 90', 'width', 'height', 'boss'], expect='pass', tests='Coplanar faces from booleans must merge.')


@part(48, 'bspline_extrude', 'E')
def p48():
    top = Part.BSplineCurve()
    top.interpolate([V(60, 0, 12), V(45, 0, 18), V(30, 0, 10), V(15, 0, 17), V(0, 0, 12)])
    w = Part.Wire([Part.makeLine(V(0, 0, 0), V(60, 0, 0)), Part.makeLine(V(60, 0, 0), V(60, 0, 12)), top.toShape(), Part.makeLine(V(0, 0, 12), V(0, 0, 0))])
    s = Part.Face(w).extrude(V(0, 40, 0))
    s = cut(s, cyl(5, 20, 30, 20, 0))
    return dict(shape=s, desc='Block 60x40 with a wavy BSpline-profile top (z 10..18) extruded along Y, d5 hole bottom-up blind 20 high.',
                dims=dict(length=60, width=40, side_h=12), exposed=['length', 'width', 'hole'],
                expect='partial_acceptable: freeform flagged honestly (expected), rest of body should still be parametric',
                tests='Freeform extrusion.')


@part(49, 'bspline_loft', 'E')
def p49():
    def wire(y, hs):
        top = Part.BSplineCurve()
        top.interpolate([V(50, y, hs[0]), V(37, y, hs[1]), V(25, y, hs[2]), V(12, y, hs[3]), V(0, y, hs[4])])
        return Part.Wire([Part.makeLine(V(0, y, 0), V(50, y, 0)), Part.makeLine(V(50, y, 0), V(50, y, hs[0])), top.toShape(), Part.makeLine(V(0, y, hs[4]), V(0, y, 0))])
    s = Part.makeLoft([wire(0, [10, 13, 16, 13, 10]), wire(20, [12, 17, 21, 17, 12]), wire(40, [10, 13, 16, 13, 10])], True, False)
    return dict(shape=s, desc='Doubly curved lofted pillow-top block 50x40, base flat, top BSpline surface 10..21 high.',
                dims=dict(length=50, width=40), exposed=['length', 'width'],
                expect='partial_acceptable: freeform; must flag it, not silently drop', tests='Doubly curved BSpline face.')


@part(50, 'far_from_origin', 'E')
def p50():
    s = fuse(box(60, 40, 4), cyl(16, 10, 30, 20, 4))
    s = cut(s, cyl(6, 12, 30, 20, 2), cyl(4, 4, 8, 8), cyl(4, 4, 52, 32))
    s.translate(V(12345.678, -8765.4, 2500.1))
    return dict(shape=s, desc='Boss plate (60x40x4, boss d16 h10, d6 hole, two d4 holes) translated to (12345.678, -8765.4, 2500.1).',
                dims=dict(length=60, width=40, plate_t=4, boss_dia=16, boss_h=10, hole_dia=6),
                exposed=['all'], expect='pass', tests='Large coordinates; precision and snapping.')


@part(51, 'separate_compound', 'E')
def p51():
    a = cut(box(40, 30, 4), cyl(5, 4, 20, 15))
    b = cyl(12, 20, 70, 15, 0)
    c = box(10, 10, 10, 100, 5, 0)
    s = Part.makeCompound([a, b, c])
    return dict(shape=s, desc='Compound of three disjoint solids (plate with hole, cylinder, cube) 30 mm apart.',
                dims=dict(plate=(40, 30, 4), cyl_d=12, cyl_h=20, cube=10), exposed=['per-solid dims'],
                expect='partial_acceptable: README says only the largest is built; others must be listed',
                tests='Disjoint multi-solid input.')


@part(52, 'micro_holes', 'E')
def p52():
    s = box(40, 40, 3)
    for i in range(3):
        for j in range(3):
            s = cut(s, cyl(0.6, 3, 12 + 8 * i, 12 + 8 * j))
    s = cut(s, box(0.5, 30, 2, 4, 5, 1))
    return dict(shape=s, desc='40x40x3 plate with 3x3 grid of d0.6 holes (pitch 8) and a 0.5 mm wide, 2 deep groove.',
                dims=dict(side=40, thickness=3, hole_d=0.6, pitch=8, groove_w=0.5, groove_depth=2),
                exposed=['plate dims', 'holes'], expect='partial_acceptable: features near tolerance',
                tests='Features at ~tolerance scale.')


# ---------------------------------------------------------------- driver
def main():
    os.makedirs(os.path.join(HERE, 'truth'), exist_ok=True)
    only = set(int(a) for a in sys.argv[1:])
    summary = []
    for num, name, band, fn in PARTS:
        if only and num not in only:
            continue
        fname = '%02d_%s' % (num, name)
        try:
            r = fn()
            sh = r['shape']
            stp = os.path.join(HERE, fname + '.stp')
            sh.exportStep(stp)
            back = Part.read(stp)
            vol, volb = sh.Volume, back.Volume
            nsol = len(sh.Solids)
            ok = abs(vol - volb) <= 1e-4 * max(1, abs(vol)) and back.isValid() and len(back.Solids) == nsol
            bb = sh.BoundBox
            truth = dict(name=fname, band=band, description=r['desc'], tests=r['tests'],
                         design_dims=r['dims'], dims_perfect_conversion_exposes=r['exposed'],
                         expected_outcome=r['expect'],
                         volume=vol, area=sh.Area, solids=nsol, faces=len(sh.Faces),
                         bbox=dict(xmin=bb.XMin, ymin=bb.YMin, zmin=bb.ZMin, xmax=bb.XMax, ymax=bb.YMax, zmax=bb.ZMax),
                         shape_valid=sh.isValid(), reimport_ok=ok, reimport_volume=volb)
            with open(os.path.join(HERE, 'truth', fname + '.json'), 'w') as f:
                json.dump(truth, f, indent=2, default=str)
            summary.append((fname, band, nsol, round(vol, 3), sh.isValid(), ok))
            print('OK  ', fname, 'solids', nsol, 'vol %.3f' % vol, 'valid', sh.isValid(), 'reimport', ok)
        except Exception as e:
            print('FAIL', fname, repr(e))
            traceback.print_exc()
    return summary


if __name__ == '__main__':
    main()
