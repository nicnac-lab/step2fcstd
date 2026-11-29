"""Low-level geometry helpers: axes/frames, face classification, sections, prisms."""
from .fc import Part, V

AXES = ("X", "Y", "Z")
AXVEC = {"X": V(1, 0, 0), "Y": V(0, 1, 0), "Z": V(0, 0, 1)}

# Sketch frames of the PartDesign origin planes in FreeCAD 1.1 (verified empirically,
# see tests/unit/test_converter.py::test_frames_match_freecad): plane role, local u, local v, sketch normal n.
FRAMES = {
    "Z": ("XY_Plane", V(1, 0, 0), V(0, 1, 0), V(0, 0, 1)),
    "Y": ("XZ_Plane", V(1, 0, 0), V(0, 0, 1), V(0, -1, 0)),
    "X": ("YZ_Plane", V(0, 1, 0), V(0, 0, 1), V(1, 0, 0)),
}
# which global axis the local u / v of each frame correspond to
FRAME_UV_AXES = {"Z": ("X", "Y"), "Y": ("X", "Z"), "X": ("Y", "Z")}

from .constants import ANG_TOL


def coord(p, axis):
    return getattr(p, axis.lower())


def frame_sign(axis):
    """+1 if the sketch normal points along +axis, -1 otherwise."""
    n = FRAMES[axis][3]
    return 1 if coord(n, axis) > 0 else -1


def to_local(p, axis):
    _, u, v, n = FRAMES[axis]
    return (p.dot(u), p.dot(v))


def to_global(uv, axis, w_coord):
    """Local (u, v) plus a coordinate along the *global* axis -> global Vector."""
    _, u, v, _ = FRAMES[axis]
    p = u * uv[0] + v * uv[1]
    a = AXVEC[axis]
    return p + a * w_coord


def bbox_range(bb, axis):
    return {"X": (bb.XMin, bb.XMax), "Y": (bb.YMin, bb.YMax), "Z": (bb.ZMin, bb.ZMax)}[axis]


# ---------------------------------------------------------------- face classification
def surface_kind(face):
    s = face.Surface
    n = s.__class__.__name__
    if n == "Plane":
        return "plane"
    if n == "Cylinder":
        return "cylinder"
    if n in ("Cone", "Sphere", "Toroid"):
        return n.lower()
    if n == "SurfaceOfExtrusion":
        return "extrusion"
    if n in ("BSplineSurface", "BezierSurface"):
        return "bspline"
    return "other"


def face_normal(face):
    """Outward normal of a planar face (orientation aware)."""
    try:
        u0, u1, v0, v1 = face.ParameterRange
        return face.normalAt(0.5 * (u0 + u1), 0.5 * (v0 + v1))
    except Exception:
        return face.Surface.Axis


def is_parallel(a, b, tol=ANG_TOL):
    return abs(abs(a.dot(b)) - 1.0) < tol


def is_perp(a, b, tol=ANG_TOL):
    return abs(a.dot(b)) < tol


def face_role(face, axis):
    """Role of a face w.r.t. extrusion along `axis`.

    'cap'   - plane perpendicular to the axis
    'wall'  - plane parallel to the axis, or cylinder / extrusion surface along it
    'other' - anything else (incompatible with a prism along this axis)
    """
    a = AXVEC[axis]
    k = surface_kind(face)
    if k == "plane":
        n = face.Surface.Axis
        if is_parallel(n, a, 1e-7):
            return "cap"
        if is_perp(n, a, 1e-7):
            return "wall"
        return "other"
    if k == "cylinder":
        return "wall" if is_parallel(face.Surface.Axis, a, 1e-7) else "other"
    if k == "extrusion":
        try:
            return "wall" if is_parallel(face.Surface.Direction, a, 1e-7) else "other"
        except Exception:
            return "other"
    return "other"


# ---------------------------------------------------------------- sections & prisms
_SECTION_CACHE = {}


def clear_caches():
    """Drop all per-conversion geometry caches (sections, offsets, bounding boxes, contacts)."""
    _SECTION_CACHE.clear()
    from . import analyze, decompose, approx
    analyze._OBB.clear()
    decompose._OFFSET_CACHE.clear()
    approx._TOUCH.clear()


def section_faces(shape, axis, c):
    """Planar cross-section faces of `shape` at coordinate c along `axis` (cached per shape;
    callers must not modify the returned faces in place)."""
    key = (shape.hashCode(), axis, round(c, 9))
    hit = _SECTION_CACHE.get(key)
    # the cache keeps a reference to the shape, so its hash can't be reused by a new shape;
    # isSame() guards against collisions anyway
    if hit is not None and hit[0].isSame(shape):
        return list(hit[1])
    res = _section_faces(shape, axis, c)
    _SECTION_CACHE[key] = (shape, res)
    return list(res)


def _section_faces(shape, axis, c):
    a = AXVEC[axis]
    try:
        wires = shape.slice(a, c)
    except Exception:
        wires = []
    faces = []
    if wires:
        try:
            f = Part.makeFace(wires, "Part::FaceMakerBullseye")
            faces = [x for x in f.Faces if x.Area > 1e-9]
        except Exception:
            faces = []
    if not faces:
        # fallback: common with a large planar face
        bb = shape.BoundBox
        pl = plane_face_covering(bb, axis, c, 1.0)
        try:
            com = shape.common(pl)
            faces = [x for x in com.Faces if x.Area > 1e-9]
        except Exception:
            faces = []
        # the common of a solid with a plane it does not reach can come back as (a piece of) the
        # covering plane itself; such a face would be taken for a region of the residual and cut
        # away material of the part (30_wall_hook). Keep only faces inside the shape.
        faces = [x for x in faces if _face_in_shape(x, shape, bb)]
    return faces


def _face_in_shape(face, shape, bb):
    fb = face.BoundBox
    eps = 1e-6 * max(1.0, bb.DiagonalLength)
    if fb.XMin < bb.XMin - eps or fb.YMin < bb.YMin - eps or fb.ZMin < bb.ZMin - eps or \
            fb.XMax > bb.XMax + eps or fb.YMax > bb.YMax + eps or fb.ZMax > bb.ZMax + eps:
        return False
    try:
        u0, u1, v0, v1 = face.ParameterRange
        for k in range(1, 8):
            for m in range(1, 8):
                u = u0 + (u1 - u0) * k / 8.0
                v = v0 + (v1 - v0) * m / 8.0
                if face.isPartOfDomain(u, v):
                    return shape.isInside(face.valueAt(u, v), 1e-7, True)
    except Exception:
        return False
    return False


def plane_face_covering(bb, axis, c, margin):
    """Rectangular planar face perpendicular to axis at coordinate c covering bbox bb."""
    ua, va = FRAME_UV_AXES[axis]
    u0, u1 = bbox_range(bb, ua)
    v0, v1 = bbox_range(bb, va)
    u0 -= margin; v0 -= margin; u1 += margin; v1 += margin

    def P(u, v):
        p = {ua: u, va: v, axis: c}
        return V(p["X"], p["Y"], p["Z"])
    w = Part.makePolygon([P(u0, v0), P(u1, v0), P(u1, v1), P(u0, v1), P(u0, v0)])
    return Part.Face(w)


def prism(face, axis, c_face, lo, hi):
    """Extrude a planar face lying at coordinate c_face along axis to span [lo, hi]."""
    a = AXVEC[axis]
    f = face.copy()
    f.translate(a * (lo - c_face))
    return f.extrude(a * (hi - lo))


def face_at(face, axis, c_from, c_to):
    f = face.copy()
    f.translate(AXVEC[axis] * (c_to - c_from))
    return f


def safe_vol(shape):
    try:
        return shape.Volume
    except Exception:
        return 0.0


def big_box(bb, margin):
    return Part.makeBox(bb.XLength + 2 * margin, bb.YLength + 2 * margin, bb.ZLength + 2 * margin,
                        V(bb.XMin - margin, bb.YMin - margin, bb.ZMin - margin))


def fuse_all(shapes):
    shapes = [s for s in shapes if s is not None]
    if not shapes:
        return None
    if len(shapes) == 1:
        return shapes[0]
    try:
        return shapes[0].fuse(shapes[1:])
    except Exception:
        r = shapes[0]
        for s in shapes[1:]:
            r = r.fuse(s)
        return r


