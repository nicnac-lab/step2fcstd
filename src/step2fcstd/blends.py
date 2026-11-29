"""3D fillet / chamfer recognition, defeaturing and re-application.

A *blend* is a constant-radius fillet face (partial cylinder, torus or sphere that is G1-tangent
to its neighbours) or an equal-distance chamfer (oblique plane bevel between two planes).
Blends that are just profile corners of a prism (a fillet or bevel along axis A whose ends stop
on planes perpendicular to A) are left alone: the sketch reproduces them as arcs / lines.

The others are removed from the recognition target with OCC defeaturing; after the prismatic
features are built they are re-applied as PartDesign Fillet / Chamfer features whose edges are
chosen geometrically (sharp body edges that are off the target surface and nearest to the
group's blend faces) and whose Radius / Size are bound to Dims aliases.
"""
from __future__ import annotations

from typing import Callable, List, Optional, Tuple  # noqa: F401
import math

from .fc import Part
from .geom import AXES, AXVEC, is_parallel, surface_kind

TWO_PI = 2 * math.pi


class BlendGroup:
    def __init__(self, kind, size, faces):
        self.kind = kind            # 'fillet' | 'chamfer'
        self.size = size            # radius or chamfer distance
        self.faces = faces          # faces of T
        self.name = None
        self.applied = False
        self.note = ""

    def __repr__(self):
        return f"BlendGroup({self.kind} {self.size:.6g} faces={len(self.faces)})"


def _edge_faces(T):
    m = {}
    for e in T.Edges:
        try:
            m[e.hashCode()] = T.ancestorsOfType(e, Part.Face)
        except Exception:
            m[e.hashCode()] = []
    return m


def _neighbours(T, f, emap):
    out = []
    for e in f.Edges:
        for g in emap.get(e.hashCode(), []):
            if not g.isSame(f):
                out.append((e, g))
    return out


def _normal_at(face, p):
    try:
        u, v = face.Surface.parameter(p)
        return face.normalAt(u, v)
    except Exception:
        return None


def _tangent_edge(e, f, g):
    """G1 continuity of faces f and g along edge e (checked at the edge midpoint)."""
    try:
        p = e.valueAt(0.5 * (e.FirstParameter + e.LastParameter))
    except Exception:
        return False
    a, b = _normal_at(f, p), _normal_at(g, p)
    if a is None or b is None:
        return False
    return abs(abs(a.dot(b)) - 1.0) < 1e-6


def _u_span(f):
    u0, u1, _, _ = f.ParameterRange
    return abs(u1 - u0)


def _is_cap_for(g, d):
    return surface_kind(g) == "plane" and is_parallel(g.Surface.Axis, d, 1e-7)


def _axis_aligned(d):
    return any(is_parallel(d, AXVEC[a], 1e-7) for a in AXES)


def classify(T):
    """Return {face index: (kind, size)} for blend faces that should become 3D features."""
    emap = _edge_faces(T)
    out = {}
    for i, f in enumerate(T.Faces):
        k = surface_kind(f)
        nb = _neighbours(T, f, emap)
        if not nb:
            continue
        tang = [(e, g) for e, g in nb if _tangent_edge(e, f, g)]
        if k == "cylinder":
            s = f.Surface
            if _u_span(f) >= math.pi - 1e-6 or not _axis_aligned(s.Axis):
                continue
            sides = [(e, g) for e, g in nb if e.Curve.__class__.__name__ in ("Line", "LineSegment")
                     and is_parallel(e.Curve.Direction, s.Axis, 1e-7)]
            if len(sides) < 2 or not all(_tangent_edge(e, f, g) for e, g in sides):
                continue
            ends = [g for e, g in nb if not any(e.isSame(t) for t, _ in sides)]
            # profile corner: ends stop on planes perpendicular to the axis (or on other blends)
            caps = [g for g in ends if _is_cap_for(g, s.Axis)]
            blendlike = lambda g: (surface_kind(g) in ("toroid", "sphere", "cone") or
                                   (surface_kind(g) == "plane" and not _axis_aligned(g.Surface.Axis)))
            if caps and all(_is_cap_for(g, s.Axis) or blendlike(g) for g in ends):
                continue
            out[i] = ("fillet", s.Radius)
        elif k == "toroid":
            s = f.Surface
            if _u_span(f) >= TWO_PI - 1e-6:
                continue        # full revolution: a revolved profile arc, not a corner blend
            if len(tang) >= 2:
                out[i] = ("fillet", s.MinorRadius)
        elif k == "sphere":
            if len(tang) >= 2:
                out[i] = ("fillet", f.Surface.Radius)
        elif k == "plane":
            n = f.Surface.Axis
            if _axis_aligned(n):
                continue
            lines = [e for e in f.Edges if e.Curve.__class__.__name__ in ("Line", "LineSegment")]
            if len(lines) < 2:
                continue
            lines.sort(key=lambda e: -e.Length)
            e1, e2 = lines[0], lines[1]
            d1 = e1.Curve.Direction
            if not is_parallel(d1, e2.Curve.Direction, 1e-7) or not _axis_aligned(d1):
                continue
            n1 = [g for e, g in nb if e.isSame(e1)]
            n2 = [g for e, g in nb if e.isSame(e2)]
            if not n1 or not n2 or surface_kind(n1[0]) != "plane" or surface_kind(n2[0]) != "plane":
                continue
            ends = [g for e, g in nb if not (e.isSame(e1) or e.isSame(e2))]
            if ends and all(_is_cap_for(g, d1) for g in ends):
                continue
            s1 = _chamfer_dist(e1, n1[0], n2[0])
            s2 = _chamfer_dist(e2, n2[0], n1[0])
            if s1 is None or s2 is None or abs(s1 - s2) > 1e-6 * max(1.0, s1):
                continue        # unequal chamfers are not handled
            out[i] = ("chamfer", 0.5 * (s1 + s2))
    # cone patches that continue a chamfer round a profile corner belong to that chamfer
    for i, f in enumerate(T.Faces):
        if surface_kind(f) != "cone" or _u_span(f) >= math.pi - 1e-6 or not _axis_aligned(f.Surface.Axis):
            continue
        sizes = set()
        for e, g in _neighbours(T, f, emap):
            for j, h in enumerate(T.Faces):
                if j in out and out[j][0] == "chamfer" and h.isSame(g):
                    sizes.add(round(out[j][1], 9))
        if len(sizes) == 1:
            out[i] = ("chamfer", sizes.pop())
    return out


def _chamfer_dist(edge, own, other):
    """Distance, inside plane `own`, from `edge` to the sharp line own ∩ other."""
    a, b = own.Surface.Axis, other.Surface.Axis
    sin = a.cross(b).Length
    if sin < 1e-6:
        return None
    p = edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter))
    d = abs((p - other.Surface.Position).dot(b))
    return d / sin


def _freeform(g):
    from .geom import face_role
    return all(face_role(g, a) == "other" for a in AXES) and surface_kind(g) not in ("toroid", "sphere", "cone")


def find_groups(T: "Part.Shape") -> List["BlendGroup"]:
    """Blend groups (by kind and size) of T that should become PartDesign Fillet/Chamfer features."""
    cls = classify(T)
    # blends that touch freeform surfaces cannot be defeatured reliably: leave them alone
    emap = _edge_faces(T)
    for i in list(cls):
        if any(_freeform(g) for e, g in _neighbours(T, T.Faces[i], emap)):
            del cls[i]
    groups = {}
    for i, (kind, size) in cls.items():
        key = (kind, round(size, 6))
        groups.setdefault(key, []).append(T.Faces[i])
    return [BlendGroup(k[0], k[1], fs) for k, fs in sorted(groups.items(), key=lambda kv: (kv[0][0], -kv[0][1]))]


def defeature(T, groups, warnings):
    faces = [f for g in groups for f in g.faces]
    if not faces:
        return None
    try:
        D = T.defeaturing(faces)
    except Exception as e:
        warnings.append(f"defeaturing of {len(faces)} blend faces failed: {e!r}")
        return None
    try:
        if D.isNull() or not D.isValid() or len(D.Solids) != 1 or len(D.Faces) >= len(T.Faces):
            warnings.append("defeaturing gave an unusable solid; blends kept in the recognition target")
            return None
        D = D.Solids[0].removeSplitter()
    except Exception:
        return None
    return D


def select_edges(shape, T, group, tol):
    """Indices of edges of `shape` that the blend group should round / bevel."""
    Tc = Part.makeCompound(T.Faces)
    gc = Part.makeCompound(group.faces)
    out = []
    for i, e in enumerate(shape.Edges):
        ok = True
        for t in (0.25, 0.5, 0.75):
            try:
                p = e.valueAt(e.FirstParameter + t * (e.LastParameter - e.FirstParameter))
            except Exception:
                ok = False
                break
            v = Part.Vertex(p)
            dT = Tc.distToShape(v)[0]
            if dT < max(0.05 * group.size, 2 * tol):
                ok = False
                break
            dg = gc.distToShape(v)[0]
            if dg > dT + 1e-6:
                ok = False
                break
        if ok:
            out.append(i)
    return out
