#!/opt/fc/bin/python
"""Deterministic STEP test-corpus generator for step2fcstd.

Run:  /opt/fc/bin/python tests/corpus/generate.py [--only NAME[,NAME]] [--tier T1,T2]

Builds every part with FreeCAD Part (OpenCascade), exports it to
tests/corpus/step/<name>.stp through the Import module (real AP214 product
structure; multi-solid parts become several products, the way Plasticity
writes them), re-imports the file, checks the volume round-trips, and writes the
ground truth to tests/corpus/expected/<name>.json.

All randomness uses fixed seeds. STEP headers are scrubbed (fixed timestamp,
no author or path) so files are byte-reproducible and leak nothing local.
"""
import argparse
import json
import math
import os
import random
import re
import shutil
import sys
from collections import Counter

sys.path.append('/opt/fc/lib')
import FreeCAD as App  # noqa: E402
import Part  # noqa: E402
import Import  # noqa: E402

V = App.Vector
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
STEP_DIR = os.path.join(HERE, 'step')
EXP_DIR = os.path.join(HERE, 'expected')
KINDLE_SRC = os.path.join(REPO, 'proof_of_concept', 'kindlestand', 'KindleStand.stp')
FIXED_STAMP = '2026-01-01T00:00:00'

PARTS = []


def part(name, tier, desc, features, key_dims, optional_dims=None, **extra):
    """Decorator registering a builder.  key_dims: list of (name, value[, [alts]])."""
    def deco(fn):
        kd = []
        for k in key_dims:
            ent = {'name': k[0], 'value': float(k[1])}
            ent['alt'] = [float(a) for a in (k[2] if len(k) > 2 else [])]
            kd.append(ent)
        od = [{'name': k[0], 'value': float(k[1]),
               'alt': [float(a) for a in (k[2] if len(k) > 2 else [])]}
              for k in (optional_dims or [])]
        PARTS.append(dict(name=name, tier=tier, description=desc, features=features,
                          key_dims=kd, optional_dims=od, build=fn, **extra))
        return fn
    return deco


# Complementary dimensions (e.g. web height 32 instead of flange thickness 8 when the
# overall height 40 is also exposed) are listed as `alt`: both fully define the part.
# Design-intent dimensions (overall height of a channelled block, centre distance of a
# link, KindleStand slot width) deliberately have no derived alternative.


def dia(name, d):
    """Hole diameter key dim; the radius is accepted as an alternative."""
    return (name, d, [d / 2.0])


# ---------------------------------------------------------------- helpers
def box(l, w, h, x=0, y=0, z=0):
    return Part.makeBox(l, w, h, V(x, y, z))


def cyl(r, h, x=0, y=0, z=0, d=(0, 0, 1)):
    return Part.makeCylinder(r, h, V(x, y, z), V(*d))


def prism(pts, h, plane='XY', off=0.0):
    """Extrude a closed polygon.  pts are 2D in the given plane.
    XY: (x,y) extruded +Z from z=off.  XZ: (x,z) extruded +Y from y=off.
    YZ: (y,z) extruded +X from x=off."""
    if plane == 'XY':
        p3 = [V(a, b, off) for a, b in pts]
        d = V(0, 0, h)
    elif plane == 'XZ':
        p3 = [V(a, off, b) for a, b in pts]
        d = V(0, h, 0)
    elif plane == 'YZ':
        p3 = [V(off, a, b) for a, b in pts]
        d = V(h, 0, 0)
    else:
        raise ValueError(plane)
    w = Part.makePolygon(p3 + [p3[0]])
    return Part.Face(w).extrude(d)


def revolve_rz(prof, axis='Z'):
    """Revolve an (r, a) polygon (a = position along axis) 360 deg about the axis."""
    if axis == 'Z':
        p3 = [V(r, 0, a) for r, a in prof]
        ax = V(0, 0, 1)
    elif axis == 'X':
        p3 = [V(a, 0, r) for r, a in prof]
        ax = V(1, 0, 0)
    else:
        raise ValueError(axis)
    f = Part.Face(Part.makePolygon(p3 + [p3[0]]))
    return f.revolve(V(0, 0, 0), ax, 360)


def edges_where(shape, pred):
    return [e for e in shape.Edges if pred(e)]


def is_line(e):
    return isinstance(e.Curve, Part.Line)


def vertical(e):
    return is_line(e) and abs(abs(e.Curve.Direction.z) - 1) < 1e-9


def fuse(*shapes):
    s = shapes[0]
    for o in shapes[1:]:
        s = s.fuse(o)
    return s.removeSplitter()


def cut(base, *tools):
    s = base
    for t in tools:
        s = s.cut(t)
    return s.removeSplitter()


def obround(cx, cy, length, width, h, z=0):
    """Stadium-shaped prism, long axis along X, centred at (cx,cy)."""
    r = width / 2.0
    straight = length - width
    b = box(straight, width, h, cx - straight / 2, cy - r, z)
    return fuse(b, cyl(r, h, cx - straight / 2, cy, z), cyl(r, h, cx + straight / 2, cy, z))


# ================================================================ T1
@part('t1_box', 'T1', 'Plain 40x25x10 box at the origin',
      [{'type': 'Pad', 'profile': 'rect', 'dims': {'L': 40, 'W': 25, 'H': 10}}],
      [('Length', 40), ('Width', 25), ('Height', 10)])
def _():
    return box(40, 25, 10)


@part('t1_box_offset', 'T1', '30x20x15 box placed off-origin at (12.5,-7.25,3)',
      [{'type': 'Pad', 'profile': 'rect', 'dims': {'L': 30, 'W': 20, 'H': 15},
        'placement': [12.5, -7.25, 3]}],
      [('Length', 30), ('Width', 20), ('Height', 15)],
      [('PosX', 12.5), ('PosY', -7.25), ('PosZ', 3)])
def _():
    return box(30, 20, 15, 12.5, -7.25, 3)


@part('t1_disc', 'T1', 'Cylinder disc D40 x 6 on the origin',
      [{'type': 'Pad', 'profile': 'circle', 'dims': {'D': 40, 'H': 6}}],
      [dia('Diameter', 40), ('Height', 6)])
def _():
    return cyl(20, 6)


@part('t1_plate_unrounded', 'T1',
      'Plate with Plasticity-style unrounded dimensions, off origin',
      [{'type': 'Pad', 'profile': 'rect',
        'dims': {'L': 81.037936534, 'W': 51.38883428, 'H': 11.084575206}}],
      [('Length', 81.037936534), ('Width', 51.38883428), ('Height', 11.084575206)],
      [('PosX', -29.481), ('PosY', 3.70266)])
def _():
    return box(81.037936534, 51.38883428, 11.084575206, -29.481, 3.70266, 0)


# ================================================================ T2
@part('t2_through_hole', 'T2', '50x30x10 block with one D8 through hole',
      [{'type': 'Pad', 'profile': 'rect', 'dims': {'L': 50, 'W': 30, 'H': 10}},
       {'type': 'Pocket', 'profile': 'circle', 'dims': {'D': 8}, 'extent': 'through',
        'center': [15, 15]}],
      [('Length', 50), ('Width', 30), ('Height', 10), dia('HoleDia', 8)],
      [('HoleX', 15), ('HoleY', 15)])
def _():
    return cut(box(50, 30, 10), cyl(4, 10, 15, 15, 0))


@part('t2_blind_hole', 'T2', '50x30x12 block with D10 flat-bottom blind hole 7 deep',
      [{'type': 'Pad', 'profile': 'rect', 'dims': {'L': 50, 'W': 30, 'H': 12}},
       {'type': 'Pocket', 'profile': 'circle', 'dims': {'D': 10, 'depth': 7},
        'center': [30, 12]}],
      [('Length', 50), ('Width', 30), ('Height', 12), dia('HoleDia', 10),
       ('HoleDepth', 7, [5])],
      [('HoleX', 30), ('HoleY', 12)])
def _():
    return cut(box(50, 30, 12), cyl(5, 7, 30, 12, 5))


@part('t2_rect_pocket', 'T2', '60x40x15 block with 30x20x6 rectangular pocket',
      [{'type': 'Pad', 'profile': 'rect', 'dims': {'L': 60, 'W': 40, 'H': 15}},
       {'type': 'Pocket', 'profile': 'rect', 'dims': {'L': 30, 'W': 20, 'depth': 6},
        'corner': [12, 8]}],
      [('Length', 60), ('Width', 40), ('Height', 15), ('PocketL', 30), ('PocketW', 20),
       ('PocketDepth', 6, [9])],
      [('PocketX', 12), ('PocketY', 8)])
def _():
    return cut(box(60, 40, 15), box(30, 20, 6, 12, 8, 9))


@part('t2_through_slot', 'T2', '60x30x10 plate with a 25x6 obround through slot',
      [{'type': 'Pad', 'profile': 'rect', 'dims': {'L': 60, 'W': 30, 'H': 10}},
       {'type': 'Pocket', 'profile': 'obround', 'dims': {'L': 25, 'W': 6},
        'extent': 'through', 'center': [30, 15]}],
      [('Length', 60), ('Width', 30), ('Height', 10), ('SlotWidth', 6, [3]),
       ('SlotLength', 25, [19])])
def _():
    return cut(box(60, 30, 10), obround(30, 15, 25, 6, 10))


@part('t2_counterbore', 'T2', '40x40x15 block, D6.6 through hole with D11x6.4 counterbore',
      [{'type': 'Pad', 'profile': 'rect', 'dims': {'L': 40, 'W': 40, 'H': 15}},
       {'type': 'Pocket', 'profile': 'circle', 'dims': {'D': 11, 'depth': 6.4}},
       {'type': 'Pocket', 'profile': 'circle', 'dims': {'D': 6.6}, 'extent': 'through'}],
      [('Length', 40), ('Height', 15), dia('HoleDia', 6.6), dia('CboreDia', 11),
       ('CboreDepth', 6.4, [8.6])])
def _():
    return cut(box(40, 40, 15), cyl(3.3, 15, 20, 20, 0), cyl(5.5, 6.4, 20, 20, 15 - 6.4))


@part('t2_open_slot', 'T2', '60x30x12 block with an 8 wide, 4 deep channel across Y',
      [{'type': 'Pad', 'profile': 'rect', 'dims': {'L': 60, 'W': 30, 'H': 12}},
       {'type': 'Pocket', 'profile': 'rect', 'dims': {'W': 8, 'depth': 4}, 'extent': 'through'}],
      [('Length', 60), ('Width', 30), ('Height', 12), ('ChannelW', 8), ('ChannelDepth', 4, [8])],
      [('ChannelX', 26)])
def _():
    return cut(box(60, 30, 12), box(8, 30, 4, 26, 0, 8))


# ================================================================ T3
@part('t3_l_bracket', 'T3', 'L-section 50x35, 6 thick legs, extruded 30 in Z',
      [{'type': 'Pad', 'profile': 'polygon', 'dims': {'A': 50, 'B': 35, 't': 6, 'H': 30}}],
      [('LegA', 50, [44]), ('LegB', 35, [29]), ('Thick', 6), ('Extrude', 30)])
def _():
    return prism([(0, 0), (50, 0), (50, 6), (6, 6), (6, 35), (0, 35)], 30)


@part('t3_t_section', 'T3', 'T-section: flange 60x8, web 10 wide x 40 tall, extruded 25',
      [{'type': 'Pad', 'profile': 'polygon', 'dims': {'flange': 60, 'tf': 8, 'web': 10, 'H': 40, 'L': 25}}],
      [('FlangeW', 60), ('FlangeT', 8, [32]), ('WebT', 10), ('Height', 40), ('Extrude', 25)])
def _():
    return prism([(-5, 0), (5, 0), (5, 32), (30, 32), (30, 40), (-30, 40), (-30, 32), (-5, 32)], 25)


@part('t3_u_channel', 'T3', 'U-channel 50 wide, 30 tall, 4 thick, extruded 80',
      [{'type': 'Pad', 'profile': 'polygon', 'dims': {'W': 50, 'H': 30, 't': 4, 'L': 80}}],
      [('Width', 50), ('Height', 30, [26]), ('Thick', 4), ('Extrude', 80)])
def _():
    return prism([(0, 0), (50, 0), (50, 30), (46, 30), (46, 4), (4, 4), (4, 30), (0, 30)], 80)


@part('t3_rounded_plate', 'T3', '80x50x6 plate with R8 vertical corner radii (profile arcs)',
      [{'type': 'Pad', 'profile': 'rounded_rect', 'dims': {'L': 80, 'W': 50, 'R': 8, 'H': 6}}],
      [('Length', 80), ('Width', 50), ('Height', 6), ('CornerR', 8, [16])])
def _():
    b = box(80, 50, 6)
    return b.makeFillet(8, edges_where(b, vertical))


@part('t3_rounded_plate_mixed', 'T3', '90x60x8 plate, two R5 and two R15 corners',
      [{'type': 'Pad', 'profile': 'rounded_rect', 'dims': {'L': 90, 'W': 60, 'R1': 5, 'R2': 15, 'H': 8}}],
      [('Length', 90), ('Width', 60), ('Height', 8), ('R1', 5, [10]), ('R2', 15, [30])])
def _():
    b = box(90, 60, 8, -45, -30, 0)
    small = edges_where(b, lambda e: vertical(e) and e.Vertexes[0].Point.x < 0)
    b = b.makeFillet(5, small)
    big = edges_where(b, lambda e: vertical(e) and e.Vertexes[0].Point.x > 44.9)
    assert len(big) == 2, len(big)
    return b.makeFillet(15, big)


@part('t3_stepped_block_2', 'T3', '2 height bands: 60x40x10 base, 25 long rear riser to 22',
      [{'type': 'Pad', 'profile': 'rect', 'dims': {'L': 60, 'W': 40, 'H': 10}},
       {'type': 'Pad', 'profile': 'rect', 'dims': {'L': 25, 'W': 40, 'H': 12}}],
      [('Length', 60), ('Width', 40), ('H1', 10), ('H2', 22, [12]), ('StepL', 25, [35])])
def _():
    return fuse(box(60, 40, 10), box(25, 40, 12, 35, 0, 10))


@part('t3_stepped_block_3', 'T3', '3 terraces 30/20/10 long at 8/16/24 high, 30 deep',
      [{'type': 'Pad', 'profile': 'polygon', 'dims': {'terraces': [30, 20, 10], 'heights': [8, 16, 24]}}],
      [('Length', 60, [30]), ('Depth', 30), ('H1', 8), ('H2', 16, [8]), ('H3', 24, [8]),
       ('T1', 30, [60]), ('T2', 20, [30]), ('T3', 10)])
def _():
    return fuse(box(60, 30, 8), box(30, 30, 8, 30, 0, 8), box(10, 30, 8, 50, 0, 16))


@part('t3_polygon_notch', 'T3', 'Irregular hexagonal plate (seeded) with a 6 wide rectangular notch cut inward along a 35 deg ray',
      [{'type': 'Pad', 'profile': 'polygon', 'dims': {'H': 9}},
       {'type': 'Pocket', 'profile': 'rect', 'dims': {'W': 6, 'start_r': 18, 'angle': 35}, 'extent': 'through'}],
      [('Height', 9), ('NotchW', 6)], [('NotchAngle', 35)])
def _():
    rng = random.Random(3101)
    pts = []
    for i in range(6):
        a = math.radians(60 * i + rng.uniform(-8, 8))
        r = 30 + rng.uniform(-5, 5)
        pts.append((round(r * math.cos(a), 3), round(r * math.sin(a), 3)))
    base = prism(pts, 9)
    # notch: 6 wide, enters 10 from the outer boundary along a 35 deg ray
    a = math.radians(35)
    notch = box(40, 6, 9, 0, -3, 0)
    notch.translate(V(18, 0, 0))
    notch.rotate(V(0, 0, 0), V(0, 0, 1), 35)
    _ = a
    return cut(base, notch)


@part('t3_link', 'T3', 'Dog-bone link: R12 and R8 ends 50 apart joined by tangent lines, 7 thick',
      [{'type': 'Pad', 'profile': 'arcs_lines', 'dims': {'R1': 12, 'R2': 8, 'C': 50, 'H': 7}}],
      [('R1', 12, [24]), ('R2', 8, [16]), ('Centers', 50), ('Height', 7)])
def _():
    r1, r2, c = 12.0, 8.0, 50.0
    # external tangent lines between circles at (0,0) r1 and (c,0) r2
    phi = math.asin((r1 - r2) / c)
    a = math.pi / 2 + phi  # normal direction angle of upper tangent
    n_up = (math.cos(math.pi / 2 - phi), math.sin(math.pi / 2 - phi))
    p1u = V(r1 * n_up[0], r1 * n_up[1], 0)
    p2u = V(c + r2 * n_up[0], r2 * n_up[1], 0)
    p1d = V(p1u.x, -p1u.y, 0)
    p2d = V(p2u.x, -p2u.y, 0)
    _ = a
    arc1 = Part.Arc(p1u, V(-r1, 0, 0), p1d).toShape()
    arc2 = Part.Arc(p2d, V(c + r2, 0, 0), p2u).toShape()
    w = Part.Wire([arc1, Part.makeLine(p1d, p2d), arc2, Part.makeLine(p2u, p1u)])
    return Part.Face(w).extrude(V(0, 0, 7))


# ================================================================ T4
@part('t4_boss_holes_rect', 'T4', '100x70x8 plate, D30x12 centre boss, 4x D6 holes on 80x50 rectangle',
      [{'type': 'Pad', 'profile': 'rect', 'dims': {'L': 100, 'W': 70, 'H': 8}},
       {'type': 'Pad', 'profile': 'circle', 'dims': {'D': 30, 'H': 12}},
       {'type': 'Pocket', 'profile': 'circle', 'dims': {'D': 6}, 'pattern': 'rect 2x2 80x50', 'extent': 'through'}],
      [('Length', 100), ('Width', 70), ('Height', 8), dia('BossDia', 30), ('BossH', 12, [20]),
       dia('HoleDia', 6), ('PitchX', 80, [40]), ('PitchY', 50, [25])])
def _():
    p = box(100, 70, 8, -50, -35, 0)
    s = fuse(p, cyl(15, 12, 0, 0, 8))
    holes = [cyl(3, 8, sx * 40, sy * 25, 0) for sx in (-1, 1) for sy in (-1, 1)]
    return cut(s, *holes)


@part('t4_boss_holes_circle', 'T4', 'D100x10 disc, D40x8 boss with D16 bore, 6x D8 holes on PCD 70',
      [{'type': 'Pad', 'profile': 'circle', 'dims': {'D': 100, 'H': 10}},
       {'type': 'Pad', 'profile': 'circle', 'dims': {'D': 40, 'H': 8}},
       {'type': 'Pocket', 'profile': 'circle', 'dims': {'D': 16}, 'extent': 'through'},
       {'type': 'Pocket', 'profile': 'circle', 'dims': {'D': 8}, 'pattern': 'polar 6 PCD70', 'extent': 'through'}],
      [dia('Diameter', 100), ('Height', 10), dia('BossDia', 40), ('BossH', 8, [18]),
       dia('BoreDia', 16), dia('HoleDia', 8), dia('PCD', 70)], [('Count', 6)])
def _():
    s = fuse(cyl(50, 10), cyl(20, 8, 0, 0, 10))
    tools = [cyl(8, 18)]
    for i in range(6):
        a = math.radians(60 * i + 30)
        tools.append(cyl(4, 10, 35 * math.cos(a), 35 * math.sin(a), 0))
    return cut(s, *tools)


@part('t4_pocket_fillet_floor', 'T4', '70x50x20 block, 40x26x10 pocket with R3 fillet on all floor edges (3D fillet)',
      [{'type': 'Pad', 'profile': 'rect', 'dims': {'L': 70, 'W': 50, 'H': 20}},
       {'type': 'Pocket', 'profile': 'rect', 'dims': {'L': 40, 'W': 26, 'depth': 10}},
       {'type': 'Fillet', 'dims': {'R': 3}, 'edges': 'pocket floor'}],
      [('Length', 70), ('Width', 50), ('Height', 20), ('PocketL', 40), ('PocketW', 26),
       ('PocketDepth', 10), ('FloorR', 3, [6])])
def _():
    s = cut(box(70, 50, 20), box(40, 26, 10, 15, 12, 10))
    fl = edges_where(s, lambda e: is_line(e) and abs(e.Vertexes[0].Point.z - 10) < 1e-6
                     and abs(e.Vertexes[1].Point.z - 10) < 1e-6)
    return s.makeFillet(3, fl)


@part('t4_chamfered_box', 'T4', '50x40x20 block with 2 mm chamfer on all top edges',
      [{'type': 'Pad', 'profile': 'rect', 'dims': {'L': 50, 'W': 40, 'H': 20}},
       {'type': 'Chamfer', 'dims': {'size': 2}, 'edges': 'top perimeter'}],
      [('Length', 50), ('Width', 40), ('Height', 20), ('Chamfer', 2)])
def _():
    b = box(50, 40, 20)
    top = edges_where(b, lambda e: all(abs(v.Point.z - 20) < 1e-9 for v in e.Vertexes))
    return b.makeChamfer(2, top)


@part('t4_fillet_top_edges', 'T4', '60x40x15 block, R5 vertical corners and R2 fillet round the top',
      [{'type': 'Pad', 'profile': 'rounded_rect', 'dims': {'L': 60, 'W': 40, 'R': 5, 'H': 15}},
       {'type': 'Fillet', 'dims': {'R': 2}, 'edges': 'top perimeter'}],
      [('Length', 60), ('Width', 40), ('Height', 15), ('CornerR', 5, [10]), ('TopR', 2, [4])])
def _():
    b = box(60, 40, 15)
    b = b.makeFillet(5, edges_where(b, vertical))
    top = edges_where(b, lambda e: all(abs(v.Point.z - 15) < 1e-9 for v in e.Vertexes))
    return b.makeFillet(2, top)


@part('t4_extrude_x', 'T4', 'L-profile in YZ extruded 70 along X, two D6 through holes in the foot',
      [{'type': 'Pad', 'profile': 'polygon', 'plane': 'YZ', 'dims': {'A': 40, 'B': 30, 't': 8, 'L': 70}},
       {'type': 'Pocket', 'profile': 'circle', 'dims': {'D': 6}, 'pattern': '2 along X', 'extent': 'through'}],
      [('Extrude', 70), ('LegA', 40, [32]), ('LegB', 30, [22]), ('Thick', 8), dia('HoleDia', 6)],
      [('HoleX1', 15), ('HoleX2', 55)])
def _():
    s = prism([(0, 0), (40, 0), (40, 8), (8, 8), (8, 30), (0, 30)], 70, plane='YZ')
    return cut(s, cyl(3, 8, 15, 24, 0), cyl(3, 8, 55, 24, 0))


@part('t4_extrude_y', 'T4', 'Rounded-top profile in XZ (R15 arc) extruded 25 along Y, D12 bore along Y',
      [{'type': 'Pad', 'profile': 'arcs_lines', 'plane': 'XZ', 'dims': {'W': 30, 'H': 25, 'R': 15, 'L': 25}},
       {'type': 'Pocket', 'profile': 'circle', 'dims': {'D': 12}, 'extent': 'through'}],
      [('Width', 30, [15]), ('Extrude', 25), ('TopR', 15, [30]), dia('BoreDia', 12), ('AxisZ', 25)])
def _():
    # profile in XZ: rectangle 30 wide x 25 high topped with semicircle R15 centred (0, 25)
    w = Part.Wire([Part.makeLine(V(-15, 0, 0), V(15, 0, 0)),
                   Part.makeLine(V(15, 0, 0), V(15, 0, 25)),
                   Part.Arc(V(15, 0, 25), V(0, 0, 40), V(-15, 0, 25)).toShape(),
                   Part.makeLine(V(-15, 0, 25), V(-15, 0, 0))])
    s = Part.Face(w).extrude(V(0, 25, 0))
    return cut(s, cyl(6, 25, 0, 0, 25, (0, 1, 0)))


@part('t4_side_pockets', 'T4', '60x40x30 block: pocket from +X side, slot from -Y side, D8 hole from top',
      [{'type': 'Pad', 'profile': 'rect', 'dims': {'L': 60, 'W': 40, 'H': 30}},
       {'type': 'Pocket', 'face': '+X', 'profile': 'rect', 'dims': {'W': 20, 'H': 12, 'depth': 15}},
       {'type': 'Pocket', 'face': '-Y', 'profile': 'rect', 'dims': {'W': 10, 'H': 30, 'depth': 8}},
       {'type': 'Pocket', 'face': '+Z', 'profile': 'circle', 'dims': {'D': 8, 'depth': 20}}],
      [('Length', 60), ('Width', 40), ('Height', 30), ('SidePocketW', 20), ('SidePocketH', 12),
       ('SidePocketDepth', 15, [45]), ('SlotW', 10), ('SlotDepth', 8, [32]), dia('HoleDia', 8)])
def _():
    b = box(60, 40, 30)
    p1 = box(15, 20, 12, 45, 10, 9)          # from +X, 15 deep
    p2 = box(10, 8, 30, 10, 0, 0)            # full-height slot from -Y, 8 deep
    h = cyl(4, 20, 30, 25, 10)               # blind from top, 20 deep
    return cut(b, p1, p2, h)


# ================================================================ T5
@part('t5_stepped_shaft', 'T5', 'Revolved shaft along Z: D20x20, D15x30 with 2x1 groove, D10x20',
      [{'type': 'Revolution', 'profile': 'polygon', 'axis': 'Z',
        'dims': {'D1': 20, 'L1': 20, 'D2': 15, 'L2': 30, 'D3': 10, 'L3': 20, 'groove_w': 2, 'groove_d': 1}},
       {'type': 'Groove', 'dims': {'W': 2, 'depth': 1}}],
      [dia('D1', 20), dia('D2', 15), dia('D3', 10), ('L1', 20), ('L2', 30, [50]),
       ('L3', 20, [70]), ('GrooveW', 2), ('GrooveDia', 13, [6.5, 1])])
def _():
    prof = [(0, 0), (10, 0), (10, 20), (7.5, 20), (7.5, 34), (6.5, 34), (6.5, 36), (7.5, 36),
            (7.5, 50), (5, 50), (5, 70), (0, 70)]
    return revolve_rz(prof, 'Z')


@part('t5_shaft_x', 'T5', 'Revolved shaft along X with 1x45 end chamfers and a groove',
      [{'type': 'Revolution', 'profile': 'polygon', 'axis': 'X',
        'dims': {'D1': 24, 'L1': 30, 'D2': 16, 'L2': 40, 'chamfer': 1}}],
      [dia('D1', 24), dia('D2', 16), ('L1', 30), ('L2', 40, [70]), ('Chamfer', 1)])
def _():
    prof = [(0, 0), (11, 0), (12, 1), (12, 30), (8, 30), (8, 52), (7, 52), (7, 54), (8, 54),
            (8, 69), (7, 70), (0, 70)]
    return revolve_rz(prof, 'X')


@part('t5_flange', 'T5', 'Revolved flange (D80 disc + D36 hub, D20 bore) with 8x D7 holes on PCD 60',
      [{'type': 'Revolution', 'profile': 'polygon', 'axis': 'Z', 'dims': {'D': 80, 't': 10, 'hub': 36, 'hubH': 15, 'bore': 20}},
       {'type': 'Pocket', 'profile': 'circle', 'dims': {'D': 7}, 'pattern': 'polar 8 PCD60', 'extent': 'through'}],
      [dia('Diameter', 80), ('Thick', 10), dia('HubDia', 36), ('HubH', 15, [25]), dia('BoreDia', 20),
       dia('HoleDia', 7), dia('PCD', 60)], [('Count', 8)])
def _():
    s = revolve_rz([(10, 0), (40, 0), (40, 10), (18, 10), (18, 25), (10, 25)], 'Z')
    holes = [cyl(3.5, 10, 30 * math.cos(math.radians(45 * i)), 30 * math.sin(math.radians(45 * i)), 0)
             for i in range(8)]
    return cut(s, *holes)


@part('t5_rotated_30', 'T5', 'Plate 60x30x8 with pocket and 2 holes, rotated 30 deg about Z and moved',
      [{'type': 'Pad', 'profile': 'rect', 'dims': {'L': 60, 'W': 30, 'H': 8}, 'rotation_z_deg': 30},
       {'type': 'Pocket', 'profile': 'rect', 'dims': {'L': 20, 'W': 10, 'depth': 3}},
       {'type': 'Pocket', 'profile': 'circle', 'dims': {'D': 5}, 'pattern': '2', 'extent': 'through'}],
      [('Length', 60), ('Width', 30), ('Height', 8), ('Angle', 30, [60, -30, 150]),
       ('PocketL', 20), ('PocketW', 10), ('PocketDepth', 3, [5]), dia('HoleDia', 5)])
def _():
    s = cut(box(60, 30, 8), box(20, 10, 3, 20, 10, 5), cyl(2.5, 8, 8, 15, 0), cyl(2.5, 8, 52, 15, 0))
    s.rotate(V(0, 0, 0), V(0, 0, 1), 30)
    s.translate(V(10, 5, 0))
    return s


@part('t5_tilted_15x', 'T5', 'Block 40x30x10 with a hole, rotated 15 deg about X (no face is axis-aligned in YZ)',
      [{'type': 'Pad', 'profile': 'rect', 'dims': {'L': 40, 'W': 30, 'H': 10}, 'rotation_x_deg': 15},
       {'type': 'Pocket', 'profile': 'circle', 'dims': {'D': 10}, 'extent': 'through'}],
      [('Length', 40), ('Width', 30), ('Height', 10), dia('HoleDia', 10)], [('Angle', 15)])
def _():
    s = cut(box(40, 30, 10), cyl(5, 10, 20, 15, 0))
    s.rotate(V(0, 0, 0), V(1, 0, 0), 15)
    return s


@part('t5_mirror_pattern', 'T5', 'Plate symmetric about YZ: mirrored pockets and bosses, row of 5 holes',
      [{'type': 'Pad', 'profile': 'rect', 'dims': {'L': 120, 'W': 60, 'H': 10}},
       {'type': 'Pocket', 'profile': 'rect', 'dims': {'L': 20, 'W': 30, 'depth': 4}, 'mirror': 'YZ'},
       {'type': 'Pad', 'profile': 'circle', 'dims': {'D': 12, 'H': 6}, 'mirror': 'YZ'},
       {'type': 'Pocket', 'profile': 'circle', 'dims': {'D': 5}, 'pattern': 'linear 5 pitch 15', 'extent': 'through'}],
      [('Length', 120), ('Width', 60), ('Height', 10), ('PocketL', 20), ('PocketW', 30),
       ('PocketDepth', 4, [6]), dia('BossDia', 12), ('BossH', 6, [16]), dia('HoleDia', 5), ('Pitch', 15, [30])],
      [('Count', 5)])
def _():
    s = box(120, 60, 10, -60, -30, 0)
    adds = [cyl(6, 6, sx * 50, 20, 10) for sx in (-1, 1)]
    s = fuse(s, *adds)
    cuts = [box(20, 30, 4, sx * 35 - 10, -25, 6) for sx in (-1, 1)]
    cuts += [cyl(2.5, 10, 15 * i, 15, 0) for i in range(-2, 3)]
    return cut(s, *cuts)


# ================================================================ T6
@part('t6_multisolid_touching', 'T6', 'Three separate touching solids (base, upright, foot) like a Plasticity export; must be fused',
      [{'type': 'Pad', 'profile': 'polygon', 'dims': {}}],
      [('BaseL', 80), ('BaseW', 40), ('BaseH', 8), ('UprightH', 40, [48]), ('UprightT', 10)],
      multi_solid=True)
def _():
    base = box(80, 40, 8)
    upright = box(80, 10, 40, 0, 30, 8)
    foot = box(30, 20, 5, 25, 0, 8)
    return [base, upright, foot]


@part('t6_multisolid_coplanar', 'T6', 'Two touching boxes of equal height side by side: union is one 80x30x10 box',
      [{'type': 'Pad', 'profile': 'rect', 'dims': {'L': 80, 'W': 30, 'H': 10}}],
      [('Length', 80), ('Width', 30), ('Height', 10)], multi_solid=True)
def _():
    return [box(35, 30, 10), box(45, 30, 10, 35, 0, 0)]


@part('t6_tangent_hole', 'T6', 'D10 through hole exactly tangent (internally) to the x=0 wall',
      [{'type': 'Pad', 'profile': 'rect', 'dims': {'L': 40, 'W': 30, 'H': 10}},
       {'type': 'Pocket', 'profile': 'circle', 'dims': {'D': 10}, 'extent': 'through', 'tangent_to': 'x=0'}],
      [('Length', 40), ('Width', 30), ('Height', 10), dia('HoleDia', 10)])
def _():
    return cut(box(40, 30, 10), cyl(5, 10, 5, 15, 0))


@part('t6_tangent_boss', 'T6', 'D16 boss on a 50x30x6 plate, boss side tangent to the plate +X wall',
      [{'type': 'Pad', 'profile': 'rect', 'dims': {'L': 50, 'W': 30, 'H': 6}},
       {'type': 'Pad', 'profile': 'circle', 'dims': {'D': 16, 'H': 10}, 'tangent_to': 'x=50'}],
      [('Length', 50), ('Width', 30), ('Height', 6), dia('BossDia', 16), ('BossH', 10, [16])])
def _():
    return fuse(box(50, 30, 6), cyl(8, 10, 42, 15, 6))


@part('t6_slot_one_end_tangent', 'T6', 'Review N-H2: R6 through slot whose end is tangent to the x=0 wall',
      [{'type': 'Pad', 'profile': 'rect', 'dims': {'L': 60, 'W': 30, 'H': 10}},
       {'type': 'Pocket', 'profile': 'obround', 'dims': {'L': 32, 'W': 12}, 'extent': 'through', 'tangent_to': 'x=0'}],
      [('Length', 60), ('Width', 30), ('Height', 10), ('SlotWidth', 12, [6])])
def _():
    return cut(box(60, 30, 10), obround(16, 15, 32, 12, 10))


@part('t6_three_bands_two_axis_holes', 'T6',
      'Review N-H3: 3 stepped bands, Z holes (one on a band mid-plane) and X holes',
      [{'type': 'Pad', 'profile': 'stepped', 'dims': {'W': 50, 'H1': 30, 'H2': 20, 'H3': 10}},
       {'type': 'Pocket', 'profile': 'circle', 'dims': {'D': 6}, 'axis': 'Z', 'count': 2},
       {'type': 'Pocket', 'profile': 'circle', 'dims': {'D': 5, 'depth': 12}, 'axis': 'X', 'count': 2}],
      [('Width', 50), ('H1', 30), dia('HoleDiaZ', 6), dia('HoleDiaX', 5), ('HoleDepthX', 12)])
def _():
    s = fuse(box(30, 50, 30), box(30, 50, 20, 30, 0, 0), box(20, 50, 10, 60, 0, 0))
    tools = [cyl(3, 20, 50, 25, 0), cyl(3, 10, 70, 25, 0)]
    tools += [cyl(2.5, 12, 30, y, 25, (-1, 0, 0)) for y in (12, 38)]
    return cut(s, *tools)


@part('t6_coplanar_cutters', 'T6', 'Stepped block; pocket floor coplanar with step face and pocket open on the y=0 wall',
      [{'type': 'Pad', 'profile': 'rect', 'dims': {'L': 50, 'W': 30, 'H': 10}},
       {'type': 'Pad', 'profile': 'rect', 'dims': {'L': 30, 'W': 30, 'H': 10}},
       {'type': 'Pocket', 'profile': 'rect', 'dims': {'L': 10, 'W': 15, 'depth': 10}}],
      [('Length', 50), ('Width', 30), ('H1', 10), ('H2', 20, [10]), ('PocketL', 10), ('PocketW', 15)])
def _():
    s = fuse(box(50, 30, 10), box(30, 30, 10, 0, 0, 10))
    return cut(s, box(10, 15, 10, 10, 0, 10))


@part('t6_freeform_bump', 'T6', '60x40x10 block with a BSpline-lofted freeform bump on top; must be flagged, not crash',
      [{'type': 'Pad', 'profile': 'rect', 'dims': {'L': 60, 'W': 40, 'H': 10}},
       {'type': 'Freeform', 'note': 'lofted BSpline bump, expect flagged'}],
      [('Length', 60), ('Width', 40), ('Height', 10)], expect_flagged=True)
def _():
    rng = random.Random(6061)
    rings = []
    for z, r in ((10.0, 12.0), (13.5, 8.5), (16.0, 3.5)):
        pts = []
        for i in range(10):
            a = 2 * math.pi * i / 10
            rr = r * (1 + rng.uniform(-0.12, 0.12))
            pts.append(V(30 + rr * math.cos(a), 20 + 0.8 * rr * math.sin(a), z))
        c = Part.BSplineCurve()
        c.interpolate(pts, PeriodicFlag=True)
        rings.append(Part.Wire([c.toShape()]))
    bump = Part.makeLoft(rings, True, False)
    return fuse(box(60, 40, 10), bump)


@part('t6_thin_wall', 'T6', '30x20x10 box, two 6 deep pockets separated by a 0.2 mm rib, plus a 0.2 mm floor under a third pocket',
      [{'type': 'Pad', 'profile': 'rect', 'dims': {'L': 30, 'W': 20, 'H': 10}},
       {'type': 'Pocket', 'profile': 'rect', 'dims': {'L': 11.9, 'W': 16, 'depth': 6}},
       {'type': 'Pocket', 'profile': 'rect', 'dims': {'L': 11.9, 'W': 16, 'depth': 6}},
       {'type': 'Pocket', 'profile': 'rect', 'dims': {'L': 1.9, 'W': 16, 'depth': 9.8}}],
      [('Length', 30), ('Width', 20), ('Height', 10), ('Rib', 0.2), ('DeepPocket', 9.8, [0.2])])
def _():
    b = box(30, 20, 10)
    p1 = box(11.9, 16, 6, 2, 2, 4)
    p2 = box(11.9, 16, 6, 14.1, 2, 4)      # rib from 13.9 to 14.1 = 0.2 mm
    p3 = box(1.9, 16, 9.8, 26.1, 2, 0.2)   # floor 0.2 mm, wall to x=28
    return cut(b, p1, p2, p3)


# ---------------------------------------------------------------- export
def scrub_step_header(path, fname):
    """Replace FILE_NAME (path/time/author/org) with fixed neutral values."""
    with open(path, 'r', errors='replace') as fh:
        txt = fh.read()
    m = re.search(r'FILE_NAME\s*\(.*?\)\s*;', txt, re.S)
    if m:
        txt = (txt[:m.start()] +
               "FILE_NAME('%s','%s',('Unknown'),('Unknown'),'step2fcstd corpus','step2fcstd corpus','');" %
               (fname, FIXED_STAMP) + txt[m.end():])
    with open(path, 'w') as fh:
        fh.write(txt)


def export_step(shapes, path, name):
    doc = App.newDocument('gen_' + name)
    objs = []
    for i, s in enumerate(shapes):
        o = doc.addObject('Part::Feature', 'Solid%03d' % i if len(shapes) > 1 else 'Body')
        o.Label = name if len(shapes) == 1 else '%s_%d' % (name, i)
        o.Shape = s
        objs.append(o)
    Import.export(objs, path)
    App.closeDocument(doc.Name)
    scrub_step_header(path, os.path.basename(path))


def load_fused(path):
    s = Part.Shape()
    s.read(path)
    sols = s.Solids
    if not sols:
        raise RuntimeError('no solids in ' + path)
    f = sols[0] if len(sols) == 1 else sols[0].fuse(sols[1:])
    f = f.removeSplitter()
    if len(f.Solids) == 1:
        f = f.Solids[0]
    return s, f


def describe(fused, raw):
    bb = fused.BoundBox
    return {
        'n_solids_in_file': len(raw.Solids),
        'volume': fused.Volume,
        'area': fused.Area,
        'bbox': [bb.XMin, bb.YMin, bb.ZMin, bb.XMax, bb.YMax, bb.ZMax],
        'bbox_size': [bb.XLength, bb.YLength, bb.ZLength],
        'n_faces': len(fused.Faces),
        'n_edges': len(fused.Edges),
        'faces_by_type': dict(sorted(Counter(f.Surface.__class__.__name__ for f in fused.Faces).items())),
        'valid': fused.isValid(),
        'n_solids_fused': len(fused.Solids),
    }


def gen_part(p):
    name = p['name']
    out = p['shapes']() if 'shapes' in p else p['build']()
    if p.get('finalize'):
        p['finalize'](p)
    shapes = out if isinstance(out, list) else [out]
    for s in shapes:
        if not s.isValid():
            raise RuntimeError('%s: built shape invalid' % name)
    built = shapes[0] if len(shapes) == 1 else shapes[0].fuse(shapes[1:]).removeSplitter()
    scale = float(p.get('length_scale', 1.0))
    built_vol = built.Volume * scale ** 3
    if len(built.Solids) != 1 and not p.get('allow_multi_body'):
        raise RuntimeError('%s: built shape has %d solids' % (name, len(built.Solids)))
    path = os.path.join(STEP_DIR, name + '.stp')
    export_step(shapes, path, name)
    if p.get('post_export'):
        p['post_export'](path)
    raw, fused = load_fused(path)
    rel = abs(fused.Volume - built_vol) / built_vol
    if rel > 1e-6:
        raise RuntimeError('%s: STEP round-trip volume error %.3g' % (name, rel))
    extra = {'roundtrip_rel': rel, 'built_volume': built_vol}
    for k in ('seed', 'n_random_features', 'length_scale'):
        if k in p:
            extra[k] = p[k]
    if p.get('post_export'):
        extra['post_export'] = p['post_export'].__name__
    return write_expected(p, raw, fused, **extra)


def write_expected(p, raw, fused, **extra):
    exp = {
        'name': p['name'], 'tier': p['tier'], 'description': p['description'],
        'step': 'step/%s.stp' % p['name'],
        'features': p['features'], 'key_dims': p['key_dims'],
        'optional_dims': p.get('optional_dims', []),
        'expect_flagged': bool(p.get('expect_flagged', False)),
        'multi_solid': bool(p.get('multi_solid', False)),
        'allow_multi_body': bool(p.get('allow_multi_body', False)),
    }
    exp.update(describe(fused, raw))
    exp.update(extra)
    with open(os.path.join(EXP_DIR, p['name'] + '.json'), 'w') as fh:
        json.dump(exp, fh, indent=2, sort_keys=False)
    return exp


def gen_kindlestand():
    name = 't6_kindlestand'
    dst = os.path.join(STEP_DIR, name + '.stp')
    shutil.copyfile(KINDLE_SRC, dst)
    scrub_step_header(dst, 'KindleStand.stp')
    raw, fused = load_fused(dst)
    raw0, fused0 = load_fused(KINDLE_SRC)
    if abs(fused.Volume - fused0.Volume) > 1e-6 * fused0.Volume:
        raise RuntimeError('kindlestand scrub changed geometry')
    p = dict(name=name, tier='T6',
             description='Real Plasticity export (HOOPS): 3 touching solids, unrounded dims, '
                         'BSpline cable-bend bridge that must be flagged or approximated',
             features=[{'type': 'Pad', 'profile': 'rect', 'dims': {'L': 140, 'W': 30, 'H': 58}},
                       {'type': 'Pad', 'profile': 'rect', 'dims': {'L': 81.037936534, 'W': 51.38883428, 'H': 11.084575206}},
                       {'type': 'Pocket', 'profile': 'rounded_rect', 'dims': {'W': 119, 'T': 14, 'R': 8.058689739}},
                       {'type': 'Pocket', 'profile': 'rect', 'dims': {'W': 11.5, 'D': 6.6}},
                       {'type': 'Pocket', 'profile': 'circle', 'dims': {'D': 5.2}},
                       {'type': 'Pocket', 'profile': 'circle', 'dims': {'D': 3.7}},
                       {'type': 'Freeform', 'note': 'cable bend bridge (BSpline), flag or approximate'}],
             key_dims=[{'name': n, 'value': v, 'alt': a} for n, v, a in [
                 ('BaseWidth', 140.0, []), ('BaseDepth', 30.0, []), ('BaseHeight', 58.0, []),
                 ('FootWidth', 81.037936534, []), ('FootLength', 51.38883428, [66.38883428]),
                 ('FootHeight', 11.084575206, []), ('SlotWidth', 119.0, []), ('SlotThickness', 14.0, [7.0]),
                 ('SlotFloorZ', 38.0, [20.0]), ('SlotFilletR', 8.058689739, [16.117379478])]],
             optional_dims=[{'name': 'ReliefDia', 'value': 5.2, 'alt': [2.6]},
                            {'name': 'CableDia', 'value': 3.7, 'alt': [1.85]},
                            {'name': 'PlugWidth', 'value': 11.5, 'alt': []}],
             expect_flagged=True, multi_solid=True)
    return write_expected(p, raw, fused, source='proof_of_concept/kindlestand/KindleStand.stp (header scrubbed)')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', default='')
    ap.add_argument('--tier', default='')
    a = ap.parse_args()
    only = set(x for x in a.only.split(',') if x)
    tiers = set(x for x in a.tier.split(',') if x)
    os.makedirs(STEP_DIR, exist_ok=True)
    os.makedirs(EXP_DIR, exist_ok=True)
    sys.path.insert(0, HERE)
    import t7_fuzz
    allparts = PARTS + t7_fuzz.t7_parts()
    todo = [p for p in allparts if (not only or p['name'] in only) and (not tiers or p['tier'] in tiers)]
    index = []
    for p in todo:
        if p['tier'] == 'T7' and not any(e['name'] == 't6_kindlestand' for e in index) \
                and (not only or 't6_kindlestand' in only) and (not tiers or 'T6' in tiers):
            index.append(gen_kindlestand())
        e = gen_part(p)
        index.append(e)
        print('%-26s %s vol=%11.3f faces=%3d %s' % (e['name'], e['tier'], e['volume'], e['n_faces'],
                                                  e['faces_by_type']))
    if (not only or 't6_kindlestand' in only) and (not tiers or 'T6' in tiers) \
            and not any(x['name'] == 't6_kindlestand' for x in index):
        e = gen_kindlestand()
        index.append(e)
        print('%-26s %s vol=%11.3f faces=%3d %s' % (e['name'], e['tier'], e['volume'], e['n_faces'],
                                                  e['faces_by_type']))
    if not only and not tiers:
        with open(os.path.join(HERE, 'index.json'), 'w') as fh:
            json.dump([{'name': e['name'], 'tier': e['tier'], 'description': e['description']} for e in index],
                      fh, indent=2)
    print('%d parts generated' % len(index))


if __name__ == '__main__':
    main()
