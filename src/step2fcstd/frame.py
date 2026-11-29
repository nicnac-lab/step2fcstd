"""Part frame detection: parts modelled square and then rotated (about Z, or about an oblique axis).

A rotated part has no world axis along which it extrudes, so the planner falls back to stair-step
pockets (or fails) and the Dims read as rotated extents instead of the design values. The frame
of the part is found from its dominant plane normals and cylinder / cone axes; the part is
converted in that frame and the Body is given the rotation as its Placement, so every sketch is
square to the part and every dimension is the designer's.
"""
from __future__ import annotations

import math

from .fc import App, V

ALIGN = 1 - 1e-9        # |cos| for "the same direction"
PERP = 1e-7             # |cos| for "perpendicular"


def _directions(T):
    """[(unit vector, weight)] of plane normals and cylinder / cone axes."""
    out = []
    for f in T.Faces:
        s = f.Surface
        k = s.__class__.__name__
        try:
            if k == "Plane":
                n = V(s.Axis)
            elif k in ("Cylinder", "Cone"):
                n = V(s.Axis)
            else:
                continue
        except Exception:
            continue
        if n.Length < 1e-12:
            continue
        n.normalize()
        out.append((n, f.Area))
    return out


def _clusters(dirs):
    cl = []     # [vector, weight]
    for n, w in dirs:
        for c in cl:
            if abs(c[0].dot(n)) > ALIGN:
                c[1] += w
                break
        else:
            cl.append([n, w])
    cl.sort(key=lambda c: -c[1])
    return cl


def aligned_area(dirs, axes):
    return sum(w for n, w in dirs if any(abs(n.dot(a)) > ALIGN for a in axes))


def detect_frame(T):
    """Rotation (App.Placement, local -> world) of a part that is square in a rotated frame, or
    None when the world frame already fits as well."""
    dirs = _directions(T)
    if not dirs:
        return None
    total = sum(w for _, w in dirs)
    world = [V(1, 0, 0), V(0, 1, 0), V(0, 0, 1)]
    w_world = aligned_area(dirs, world)
    cl = _clusters(dirs)
    n1 = cl[0][0]
    n2 = None
    for c in cl[1:]:
        if abs(c[0].dot(n1)) < PERP:
            n2 = c[0]
            break
    if n2 is None:
        # one dominant direction only (a disc / a prism without side planes): turn just that one
        a = min(world, key=lambda x: abs(x.dot(n1)))
        n2 = a - n1 * a.dot(n1)
        if n2.Length < 1e-9:
            return None
        n2.normalize()
    n3 = n1.cross(n2)
    n3.normalize()
    frame = [n1, n2, n3]
    w_local = aligned_area(dirs, frame)
    if w_local <= w_world + 0.05 * total:
        return None
    if all(any(abs(f.dot(a)) > ALIGN for a in world) for f in frame):
        return None
    # assign the frame vectors to the world axes they are closest to (least rotation), det = +1
    import itertools
    best = None
    for perm in itertools.permutations(range(3)):
        for sg in itertools.product((1, -1), repeat=3):
            cols = [frame[perm[i]] * sg[i] for i in range(3)]
            if cols[0].cross(cols[1]).dot(cols[2]) < 0:
                continue
            score = sum(cols[i].dot(world[i]) for i in range(3))
            if best is None or score > best[0]:
                best = (score, cols)
    ex, ey, ez = best[1]
    m = App.Matrix(ex.x, ey.x, ez.x, 0,
                   ex.y, ey.y, ez.y, 0,
                   ex.z, ey.z, ez.z, 0,
                   0, 0, 0, 1)
    rot = App.Rotation(m)
    if abs(rot.Angle) < 1e-9:
        return None
    return App.Placement(V(0, 0, 0), rot)


def to_frame(shape, pl):
    """Copy of `shape` expressed in the frame `pl` (geometry transformed, no location left)."""
    s = shape.copy()
    s.transformShape(pl.inverse().toMatrix(), True)
    return s


def bbox_to_world(bb, pl):
    """Axis-aligned world bbox [xmin, ymin, zmin, xmax, ymax, zmax] of a local bbox list."""
    pts = [V(x, y, z) for x in (bb[0], bb[3]) for y in (bb[1], bb[4]) for z in (bb[2], bb[5])]
    w = [pl.multVec(p) for p in pts]
    return [min(p.x for p in w), min(p.y for p in w), min(p.z for p in w),
            max(p.x for p in w), max(p.y for p in w), max(p.z for p in w)]


def describe(pl):
    ax = pl.Rotation.Axis
    return {"rotation_axis": [round(ax.x, 9), round(ax.y, 9), round(ax.z, 9)],
            "rotation_angle_deg": round(math.degrees(pl.Rotation.Angle), 9)}
