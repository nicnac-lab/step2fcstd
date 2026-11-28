"""Unit tests on small synthetic parts built from Part primitives.

Run:  PYTHONPATH=src /opt/fc/bin/python -m pytest tests/unit -q
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "src"))

from step2fcstd.fc import App, Part, V, quiet_console  # noqa: E402
from step2fcstd.geom import FRAMES  # noqa: E402
from step2fcstd.load import prepare_shape  # noqa: E402
from step2fcstd.convert import Options, convert_shape  # noqa: E402
from step2fcstd.naming import snap_value, Dims  # noqa: E402
from step2fcstd.profile import fit_circle  # noqa: E402

quiet_console()
TMP = tempfile.mkdtemp(prefix="s2f_unit_")


def run(shape, name, **kw):
    T = prepare_shape(shape, [])
    out = os.path.join(TMP, name + ".FCStd")
    rep, code = convert_shape(T, out, Options(**kw), input_label=name)
    return rep, code, out


def check_ok(rep, code, n_features=None, vol_tol=1e-6):
    assert code == 0, (rep["status"], rep["warnings"], rep.get("flagged"))
    assert rep["status"] == "ok"
    assert rep["all_sketches_fully_constrained"]
    assert rep["max_deviation_mm"] <= 0.01
    assert rep["volume_rel_error"] < vol_tol
    for s in rep["sketches"]:
        assert s["dof"] == 0 and s["fully_constrained"]
    if n_features is not None:
        assert len(rep["features"]) == n_features, rep["features"]


def reopen_check(path):
    """Saved file reopens, recomputes to one valid solid, every sketch fully constrained."""
    doc = App.openDocument(path)
    try:
        for o in doc.Objects:
            o.touch()
        doc.recompute()
        body = doc.getObject("Body")
        assert body is not None and body.Shape.isValid() and len(body.Shape.Solids) == 1
        for o in doc.Objects:
            if o.TypeId == "Sketcher::SketchObject":
                assert o.solve() == 0 and o.FullyConstrained, o.Name
                assert not o.RedundantConstraints and not o.ConflictingConstraints
        assert doc.getObject("Dims") is not None
    finally:
        App.closeDocument(doc.Name)


# ------------------------------------------------------------------ pure helpers
def test_frames_match_freecad():
    doc = App.newDocument("frames")
    body = doc.addObject("PartDesign::Body", "Body")
    planes = {f.Role: f for f in body.Origin.OriginFeatures}
    for axis, (role, u, v, n) in FRAMES.items():
        sk = body.newObject("Sketcher::SketchObject", "S" + axis)
        sk.AttachmentSupport = [(planes[role], "")]
        sk.MapMode = "FlatFace"
        doc.recompute()
        R = sk.Placement.Rotation
        assert (R.multVec(V(1, 0, 0)) - u).Length < 1e-9
        assert (R.multVec(V(0, 1, 0)) - v).Length < 1e-9
        assert (R.multVec(V(0, 0, 1)) - n).Length < 1e-9
    App.closeDocument(doc.Name)


def test_snap_value():
    assert snap_value(14.0000001, 0.01) == (14.0, True)
    assert snap_value(81.0333, 0.01, 0.0025)[0] == 81.0333
    assert snap_value(6.2004, 0.01, 0.0025) == (6.2, True)
    assert snap_value(5.0, None) == (5.0, False)


def test_dims_aliases_unique_and_valid():
    d = Dims()
    a = d.add("Hole1Dia", 3.0)
    b = d.add("Hole1Dia", 3.0)
    c = d.add("AB1", 1.0)        # looks like a cell address
    assert a != b and c != "AB1"


def test_fit_circle():
    import math
    pts = [(5 + 2 * math.cos(t / 10), -1 + 2 * math.sin(t / 10)) for t in range(20)]
    c, r, err = fit_circle(pts)
    assert abs(c[0] - 5) < 1e-9 and abs(c[1] + 1) < 1e-9 and abs(r - 2) < 1e-9 and err < 1e-9


# ------------------------------------------------------------------ conversions
def test_box():
    rep, code, out = run(Part.makeBox(40, 25, 10, V(3, -2, 1)), "box")
    check_ok(rep, code, 1)
    vals = sorted(rep["dims"].values())
    for v in (40, 25, 10):
        assert any(abs(x - v) < 1e-9 for x in vals)
    reopen_check(out)


def test_box_through_hole():
    s = Part.makeBox(50, 30, 10).cut(Part.makeCylinder(4, 10, V(15, 12, 0)))
    rep, code, out = run(s, "boxhole")
    check_ok(rep, code, 2)
    assert any(abs(v - 8) < 1e-9 for v in rep["dims"].values())
    reopen_check(out)


def test_blind_hole_and_pocket():
    s = Part.makeBox(60, 40, 15)
    s = s.cut(Part.makeCylinder(5, 7, V(10, 10, 8)))
    s = s.cut(Part.makeBox(20, 15, 6, V(30, 15, 9)))
    rep, code, out = run(s, "blind")
    check_ok(rep, code, 3)
    reopen_check(out)


def test_l_profile():
    s = Part.makeBox(40, 30, 6).fuse(Part.makeBox(6, 30, 25)).removeSplitter()
    rep, code, out = run(s, "lprof")
    check_ok(rep, code, 1)          # one pad of the L profile along Y
    reopen_check(out)


def test_rounded_corner_plate():
    b = Part.makeBox(80, 50, 5)
    s = b.makeFillet(6, [e for e in b.Edges if abs(e.Vertexes[0].Point.z - e.Vertexes[1].Point.z) > 1])
    rep, code, out = run(s, "rounded")
    check_ok(rep, code, 1)
    assert any(abs(v - 6) < 1e-9 for v in rep["dims"].values())
    reopen_check(out)


def test_stepped_block():
    s = Part.makeBox(50, 40, 10).fuse(Part.makeBox(30, 40, 8, V(0, 0, 10))).fuse(
        Part.makeBox(10, 40, 5, V(0, 0, 18))).removeSplitter()
    rep, code, out = run(s, "stepped")
    check_ok(rep, code)
    assert len(rep["features"]) <= 3
    reopen_check(out)


def test_y_axis_extrusion():
    # a T profile in XZ extruded along Y: one pad along Y is the best plan
    s = Part.makeBox(30, 70, 5, V(-15, 0, 15)).fuse(Part.makeBox(6, 70, 15, V(-3, 0, 0))).removeSplitter()
    rep, code, out = run(s, "yextr")
    check_ok(rep, code, 1)
    assert rep["primary_axis"] == "Y"
    reopen_check(out)


def test_side_hole_x_axis():
    s = Part.makeBox(40, 30, 20).cut(Part.makeCylinder(3, 40, V(0, 15, 10), V(1, 0, 0)))
    rep, code, out = run(s, "xhole")
    check_ok(rep, code, 2)
    reopen_check(out)


def test_two_solid_fused_input():
    a = Part.makeBox(30, 20, 10)
    b = Part.makeBox(10, 20, 10, V(30, 0, 0))     # touches a on a shared face
    comp = Part.makeCompound([a, b])
    rep, code, out = run(comp, "twosolid")
    check_ok(rep, code, 1)
    reopen_check(out)


def test_freeform_is_flagged_not_crash():
    b = Part.makeBox(40, 40, 10)
    sph = Part.makeSphere(8, V(20, 20, 10))
    s = b.fuse(sph).removeSplitter()
    rep, code, out = run(s, "freeform")
    assert code == 2 and rep["status"] == "partial"
    assert rep["flagged"]
    assert rep["all_sketches_fully_constrained"]


def test_snap_reported():
    s = Part.makeBox(40.0004, 25, 10)
    rep, code, out = run(s, "snap", snap=0.01)
    check_ok(rep, code, 1, vol_tol=1e-4)
    assert rep.get("snapped")
    assert any(v == 40.0 for v in rep["dims"].values())
