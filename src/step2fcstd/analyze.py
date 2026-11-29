"""Shape analysis: band events along an axis, clean/dirty bands, 2.5D envelope (stock pads)."""
from __future__ import annotations

from typing import Callable, List, Optional, Tuple  # noqa: F401
from .fc import Part
from .geom import AXVEC, bbox_range, coord, face_role, section_faces, prism, face_at, fuse_all

from .constants import EVENT_TOL as EV_TOL


class Band:
    __slots__ = ("lo", "hi", "clean", "faces", "filled")

    def __init__(self, lo, hi, clean):
        self.lo, self.hi, self.clean = lo, hi, clean
        self.faces = []     # section faces at mid (actual regions)
        self.filled = None  # list of filled faces (outer wires only) at plane coord 0

    @property
    def mid(self):
        """Section level inside the band: off-centre (golden section) so that a feature placed
        symmetrically in the band (e.g. a hole axis on the mid-plane, review N-H3) is not cut
        exactly through its axis."""
        return self.lo + 0.381966011 * (self.hi - self.lo)

    def __repr__(self):
        return f"Band[{self.lo:.4f},{self.hi:.4f}{'' if self.clean else ' dirty'}]"


def face_roles(shape, axis):
    out = []
    for f in shape.Faces:
        out.append((f, face_role(f, axis)))
    return out


def cap_coord(face, axis):
    bb = face.BoundBox
    lo, hi = bbox_range(bb, axis)
    return 0.5 * (lo + hi)


def merge_values(vals, tol=EV_TOL):
    vals = sorted(vals)
    out = []
    for v in vals:
        if not out or v - out[-1] > tol:
            out.append(v)
    return out


def axis_events(shape, axis, roles=None):
    """Event coordinates: caps, extents of incompatible faces, bbox ends. Plus list of dirty intervals."""
    roles = roles if roles is not None else face_roles(shape, axis)
    lo, hi = bbox_range(shape.BoundBox, axis)
    ev = [lo, hi]
    dirty = []
    for f, r in roles:
        if r == "cap":
            ev.append(cap_coord(f, axis))
        elif r == "other":
            a, b = bbox_range(f.BoundBox, axis)
            # optimal (tight) bbox for curved faces
            a, b = bbox_range(opt_bbox(f), axis)
            if b - a > EV_TOL:
                ev += [a, b]
                dirty.append((a, b))
    ev = [min(max(e, lo), hi) for e in ev]
    return merge_values(ev), dirty


_OBB = {}


def opt_bbox(f):
    """Tight bounding box of a face, cached (review M15)."""
    k = f.hashCode()
    hit = _OBB.get(k)
    if hit is not None and hit[0].isSame(f):
        return hit[1]
    try:
        bb = f.optimalBoundingBox(False, False)
    except Exception:
        bb = f.BoundBox
    _OBB[k] = (f, bb)     # keep f alive so its hash is not reused
    return bb


def make_bands(shape, axis, roles=None, min_thick=1e-5):
    ev, dirty = axis_events(shape, axis, roles)
    bands = []
    for a, b in zip(ev[:-1], ev[1:]):
        if b - a < min_thick:
            continue
        clean = not any(d0 < b - 1e-7 and d1 > a + 1e-7 for d0, d1 in dirty)
        bands.append(Band(a, b, clean))
    return bands


def filled(faces):
    out = []
    for f in faces:
        try:
            out.append(Part.Face(f.OuterWire))
        except Exception:
            out.append(f)
    return out


def at_zero(faces, axis, c):
    return [face_at(f, axis, c, 0.0) for f in faces]


def _slabs(faces, axis):
    a = AXVEC[axis]
    out = []
    for f in faces:
        if f is None or f.Area <= 1e-12:
            continue
        try:
            out.append(f.extrude(a * 1.0))
        except Exception:
            pass
    return out


def _bottom_faces(solid_shape, axis, c=0.0):
    out = []
    for f in solid_shape.Faces:
        if face_role(f, axis) == "cap" and abs(coord(f.CenterOfMass, axis) - c) < 1e-6 and f.Area > 1e-10:
            out.append(f)
    return out


def _solid_of(faces, axis):
    sl = _slabs(faces, axis)
    if not sl:
        return None
    if len(sl) == 1:
        return sl[0]
    return sl[0].fuse(sl[1:])


def union2d(faces, axis):
    """Union of coplanar faces at plane coordinate 0 (done with unit slabs for robustness)."""
    faces = [f for f in faces if f is not None and f.Area > 1e-12]
    if len(faces) <= 1:
        return faces
    try:
        u = _solid_of(faces, axis).removeSplitter()
        return _bottom_faces(u, axis)
    except Exception:
        return faces


def common2d(fa, fb, axis):
    if not fa or not fb:
        return []
    try:
        A = _solid_of(fa, axis)
        B = _solid_of(fb, axis)
        return _bottom_faces(A.common(B).removeSplitter(), axis)
    except Exception:
        return []


def area(faces):
    return sum(f.Area for f in faces)


def symdiff_area(fa, fb, axis):
    """Area of the symmetric difference of two coplanar face lists (None on failure)."""
    try:
        A = _solid_of(fa, axis)
        B = _solid_of(fb, axis)
        if A is None and B is None:
            return 0.0
        if A is None:
            return B.Volume
        if B is None:
            return A.Volume
        return A.cut(B).Volume + B.cut(A).Volume
    except Exception:
        return None


def symdiff(fa, fb, axis):
    try:
        A = _solid_of(fa, axis)
        B = _solid_of(fb, axis)
        out = []
        if A is not None and B is not None:
            for s in (A.cut(B), B.cut(A)):
                out += _bottom_faces(s, axis)
        elif A is not None:
            out = _bottom_faces(A, axis)
        elif B is not None:
            out = _bottom_faces(B, axis)
        return out
    except Exception:
        return None


class PadGroup:
    """A stock pad: filled profile faces (at plane coordinate 0) extruded over [lo, hi] along axis."""

    def __init__(self, axis, lo, hi, faces):
        self.axis, self.lo, self.hi, self.faces = axis, lo, hi, faces

    def shape(self):
        return fuse_all([prism(f, self.axis, 0.0, self.lo, self.hi) for f in self.faces])

    def __repr__(self):
        return f"PadGroup({self.axis} [{self.lo:.4f},{self.hi:.4f}] area={area(self.faces):.3f})"


def envelope(shape: "Part.Shape", axis: str, log: Optional[Callable[[str], None]] = None) -> List["PadGroup"]:
    """2.5D stock decomposition of `shape` along `axis` -> list of PadGroup (bottom to top).

    Each band's section is filled (inner wires dropped), gaps enclosed on both sides along the
    axis are filled (column hull), and consecutive bands whose difference is not a real step
    (not covered by cap faces at the boundary) are merged with their union as profile.
    """
    roles = face_roles(shape, axis)
    lo, hi = bbox_range(shape.BoundBox, axis)
    levels = [lo, hi] + [cap_coord(f, axis) for f, r in roles if r == "cap"]
    levels = merge_values([min(max(v, lo), hi) for v in levels], 1e-5)
    bands = [Band(a, b, True) for a, b in zip(levels[:-1], levels[1:]) if b - a > 1e-5]
    if not bands:
        return []
    dirty = [bbox_range(opt_bbox(f), axis) for f, r in roles if r == "other"]
    for b in bands:
        fs = section_faces(shape, axis, b.mid)
        b.faces = fs
        fl = at_zero(filled(fs), axis, b.mid)
        if any(d0 < b.hi - 1e-7 and d1 > b.lo + 1e-7 for d0, d1 in dirty):
            # a cross feature (e.g. a hole perpendicular to the axis) may cut this section:
            # use the union of several sections so the stock is the band's full material
            for t in (0.08, 0.92):
                h = b.lo + t * (b.hi - b.lo)
                fl += at_zero(filled(section_faces(shape, axis, h)), axis, h)
        b.filled = union2d(fl, axis)
    bands = [b for b in bands if b.filled]
    n = len(bands)
    # column hull: fill regions that have material both below and above
    below = []
    acc = []
    for b in bands:
        below.append(acc)
        acc = union2d(acc + b.filled, axis)
    above = [None] * n
    acc = []
    for i in range(n - 1, -1, -1):
        above[i] = acc
        acc = union2d(acc + bands[i].filled, axis)
    hull = []
    for i, b in enumerate(bands):
        enclosed = common2d(below[i], above[i], axis)
        if enclosed and area(enclosed) > 1e-9:
            hull.append(union2d(b.filled + enclosed, axis))
        else:
            hull.append(b.filled)
    # caps by coordinate
    caps = {}
    for f, r in roles:
        if r == "cap":
            caps.setdefault(round(cap_coord(f, axis), 5), []).append(f)

    def is_step(i):
        """True if boundary between band i and i+1 is a genuine step (covered by cap faces)."""
        h = bands[i].hi
        D = symdiff(hull[i], hull[i + 1], axis)
        if D is None:
            return True
        aD = area(D)
        if aD < 1e-6:
            return False
        cf = []
        for k, fl in caps.items():
            if abs(k - h) < 1e-4:
                cf += [face_at(f, axis, coord(f.CenterOfMass, axis), 0.0) for f in fl]
        if not cf:
            return False
        cov = area(common2d(D, cf, axis))
        return cov >= 0.5 * aD

    groups = [[0]]
    for i in range(n - 1):
        if is_step(i):
            groups.append([i + 1])
        else:
            groups[-1].append(i + 1)
    out = []
    for g in groups:
        prof = union2d([f for i in g for f in hull[i]], axis)
        out.append(PadGroup(axis, bands[g[0]].lo, bands[g[-1]].hi, prof))
    # merge adjacent groups with identical profiles (can arise after union)
    merged = []
    for pg in out:
        if merged:
            d = symdiff_area(merged[-1].faces, pg.faces, axis)
            if d is not None and d < 1e-6:
                merged[-1].hi = pg.hi
                continue
        merged.append(pg)
    if log:
        log(f"envelope {axis}: {len(bands)} bands -> {len(merged)} pads")
    return merged


def incompatible_area(shape, axis):
    return sum(f.Area for f in shape.Faces if face_role(f, axis) == "other")


