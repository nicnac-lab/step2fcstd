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


# ------------------------------------------------------------------ phase 2
def test_small_hole_no_crash():
    # review H1: OCC offset of small circle faces used to segfault
    s = Part.makeBox(50, 40, 6).cut(Part.makeCylinder(1.0, 6, V(10, 10, 0)))
    rep, code, out = run(s, "d2hole")
    check_ok(rep, code, 2)


def test_top_edge_fillet_feature():
    b = Part.makeBox(60, 40, 15)
    s = b.makeFillet(2, [e for e in b.Edges if abs(e.BoundBox.ZMin - 15) < 1e-9 and abs(e.BoundBox.ZMax - 15) < 1e-9])
    rep, code, out = run(s, "topfillet")
    check_ok(rep, code)
    assert any(f["type"] == "Fillet" for f in rep["features"])
    assert any(abs(v - 2) < 1e-9 for k, v in rep["dims"].items() if k.startswith("Fillet"))
    reopen_check(out)


def test_chamfer_feature():
    b = Part.makeBox(50, 40, 20)
    s = b.makeChamfer(2, [e for e in b.Edges if abs(e.BoundBox.ZMin - 20) < 1e-9 and abs(e.BoundBox.ZMax - 20) < 1e-9])
    rep, code, out = run(s, "chamfer")
    check_ok(rep, code)
    assert any(f["type"] == "Chamfer" for f in rep["features"])
    reopen_check(out)


def test_turned_part_revolution():
    s = Part.makeCylinder(10, 20).fuse(Part.makeCylinder(6, 30, V(0, 0, 20))).removeSplitter()
    rep, code, out = run(s, "turned")
    check_ok(rep, code, 1)
    assert rep["features"][0]["type"] == "Revolution"
    vals = list(rep["dims"].values())
    # turned parts are sized by diameter (20, 12) and by section length (20, 30)
    assert any(abs(v - 20) < 1e-9 for v in vals) and any(abs(v - 12) < 1e-9 for v in vals)
    assert any(abs(v - 30) < 1e-9 for k, v in rep["dims"].items() if "Section" in k)
    reopen_check(out)


def test_sketch_health_flags_redundancy():
    # review H2: FullyConstrained stays True for redundant sketches; sketch_health must not
    import Sketcher
    from step2fcstd.build import sketch_health
    doc = App.newDocument("health")
    sk = doc.addObject("Sketcher::SketchObject", "S")
    g = sk.addGeometry(Part.LineSegment(V(0, 0, 0), V(10, 0, 0)))
    sk.addConstraint(Sketcher.Constraint("Horizontal", g))
    sk.addConstraint(Sketcher.Constraint("DistanceY", g, 1, g, 2, 0.0))
    info = sketch_health(sk)
    assert info["fully_constrained"] is False and info.get("problems")
    App.closeDocument(doc.Name)


def test_cli_exit_codes(tmp_path=None):
    import json
    import subprocess
    d = tempfile.mkdtemp(prefix="s2f_cli_")
    stp = os.path.join(d, "b.step")
    Part.makeBox(10, 10, 10).exportStep(stp)
    env = dict(os.environ)
    env["PYTHONPATH"] = os.path.join(HERE, "..", "..", "src")
    py = sys.executable
    r = subprocess.run([py, "-m", "step2fcstd", stp, "-o", os.path.join(d, "o.FCStd"), "--quiet",
                        "--report", os.path.join(d, "sub", "r.json")], env=env)
    assert r.returncode == 0
    assert json.load(open(os.path.join(d, "sub", "r.json")))["status"] == "ok"
    r = subprocess.run([py, "-m", "step2fcstd", stp], env=env, capture_output=True)
    assert r.returncode == 1           # usage error is not "partial"
    r = subprocess.run([py, "-m", "step2fcstd", stp, "-o", os.path.join(d, "x.FCStd"), "--tolerance", "-1"],
                       env=env, capture_output=True)
    assert r.returncode == 1


# ------------------------------------------------------------------ phase 3
def _sweep_ok(path):
    sys.path.insert(0, HERE)
    from param_sweep import sweep
    n, fails = sweep(path)
    assert not fails, fails


def test_param_sweep_pockets_and_holes():
    # every alias +-10 % must keep one valid solid (review H3 / M5)
    s = Part.makeBox(60, 40, 15)
    s = s.cut(Part.makeBox(20, 15, 6, V(5, 5, 9))).cut(Part.makeBox(10, 40, 4, V(45, 0, 11)))
    s = s.cut(Part.makeCylinder(3, 15, V(35, 30, 0)))
    rep, code, out = run(s, "sweep")
    check_ok(rep, code)
    _sweep_ok(out)


def test_disjoint_solids_flagged():
    comp = Part.makeCompound([Part.makeBox(10, 10, 10), Part.makeBox(5, 5, 5, V(30, 0, 0))])
    rep, code, out = run(comp, "disjoint")
    assert code == 2 and rep["status"] == "partial"
    assert any("separate solid" in f["note"] for f in rep["flagged"])
    assert rep["max_deviation_mm"] > 1      # honest: the second solid is not in the Body


def test_polar_hole_pattern_pcd():
    import math
    s = Part.makeCylinder(40, 8)
    for k in range(6):
        a = math.radians(15 + 60 * k)
        s = s.cut(Part.makeCylinder(3, 8, V(25 * math.cos(a), 25 * math.sin(a), 0)))
    rep, code, out = run(s, "pcd")
    check_ok(rep, code)
    assert any(abs(v - 50) < 1e-6 for k, v in rep["dims"].items() if "PCD" in k)
    _sweep_ok(out)


# ------------------------------------------------------------------ phase 4
def test_cli_version_and_dims_csv():
    import subprocess
    from step2fcstd import __version__
    d = tempfile.mkdtemp(prefix="s2f_cli4_")
    stp = os.path.join(d, "b.step")
    Part.makeBox(12, 8, 4).exportStep(stp)
    env = dict(os.environ)
    env["PYTHONPATH"] = os.path.join(HERE, "..", "..", "src")
    r = subprocess.run([sys.executable, "-m", "step2fcstd", "--version"], env=env, capture_output=True, text=True)
    assert r.returncode == 0 and __version__ in (r.stdout + r.stderr)
    csv_path = os.path.join(d, "dims.csv")
    r = subprocess.run([sys.executable, "-m", "step2fcstd", stp, "-o", os.path.join(d, "noext"), "-q",
                        "--no-approx", "--dims-csv", csv_path], env=env)
    assert r.returncode == 0
    assert os.path.exists(os.path.join(d, "noext.FCStd")) and os.path.exists(os.path.join(d, "noext.report.json"))
    rows = open(csv_path).read().splitlines()
    assert rows[0].startswith("alias,value") and any(r_.startswith("BaseWidth,12") for r_ in rows)


def test_freecad_finder_honours_env(monkeypatch=None):
    from step2fcstd import fc
    old = os.environ.get("FREECAD_LIB")
    os.environ["FREECAD_LIB"] = os.path.dirname(fc.App.__file__) if hasattr(fc.App, "__file__") else "/opt/fc/lib"
    try:
        assert os.environ["FREECAD_LIB"] in fc._candidates()
    finally:
        if old is None:
            os.environ.pop("FREECAD_LIB", None)
        else:
            os.environ["FREECAD_LIB"] = old


# ------------------------------------------------------------------ review 2
def test_options_reuse_does_not_leak_reference():
    # review N-M6: a multi-solid input must not leave its reference on a reused Options object
    opts = Options()
    d = tempfile.mkdtemp(prefix="s2f_reuse_")
    two = Part.makeCompound([Part.makeBox(10, 10, 10), Part.makeBox(5, 5, 5, V(30, 0, 0))])
    convert_shape(prepare_shape(two, []), os.path.join(d, "two.FCStd"), opts, input_label="two")
    rep, code = convert_shape(prepare_shape(Part.makeBox(20, 10, 10), []), os.path.join(d, "box.FCStd"), opts,
                              input_label="box")
    check_ok(rep, code)
    assert abs(rep["volume_ref"] - 2000) < 1e-6


def test_polar_pattern_with_gap_in_the_middle():
    # review N-M2: a missing hole must not stop pattern recognition, wherever the gap falls
    import math
    s = Part.makeCylinder(40, 8)
    for k in (0, 1, 2, 4, 5, 6):          # 7-hole pitch circle, hole 3 missing
        a = math.radians(10 + k * 360.0 / 7)
        s = s.cut(Part.makeCylinder(3, 8, V(28 * math.cos(a), 28 * math.sin(a), 0)))
    rep, code, out = run(s, "pcd_gap")
    check_ok(rep, code)
    assert any(abs(v - 56) < 1e-6 for k, v in rep["dims"].items() if "PCD" in k), rep["dims"]
    _sweep_ok(out)


def test_deviation_records_merge_neighbours():
    # review N-M4: faces over tolerance become flag records, neighbouring faces share one
    from step2fcstd.convert import deviation_records

    def face(x0, x1, dev):
        return {"bbox": [x0, 0, 0, x1, 1, 1], "area": 1.0, "dev": dev}
    recs = deviation_records([face(0, 1, 0.02), face(10, 11, 0.5), face(1.2, 2, 0.03)], 0.01)
    assert sorted(r["faces"] for r in recs) == [1, 2]
    assert all(r["kind"] == "deviation" for r in recs)
    assert deviation_records([], 0.01) == []


def test_child_exit_without_report_is_a_crash(monkeypatch):
    # review N-M5: exit 1 with no report (FreeCAD's signal handler) must still leave a failed report
    import json
    import subprocess
    from step2fcstd import cli
    d = tempfile.mkdtemp(prefix="s2f_norep_")
    out = os.path.join(d, "x.FCStd")
    monkeypatch.setattr(cli.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 1))
    assert cli.main(["missing.stp", "-o", out, "-q"]) == 1
    with open(os.path.join(d, "x.report.json")) as fh:
        rep = json.load(fh)
    assert rep["status"] == "failed" and any("crash" in w for w in rep["warnings"])


def test_slot_tangent_to_stock_edge_gives_output():
    # review N-H2: a through slot touching the stock edge used to fail with no FCStd
    s = Part.makeBox(60, 30, 10)
    slot = Part.makeBox(20, 12, 10, V(6, 9, 0))
    slot = slot.fuse([Part.makeCylinder(6, 10, V(6, 15, 0)), Part.makeCylinder(6, 10, V(26, 15, 0))])
    rep, code, out = run(s.cut(slot).removeSplitter(), "slot_tangent")
    assert code in (0, 2), (rep["status"], rep["warnings"])
    assert os.path.exists(out)
    if code == 0:
        check_ok(rep, code)


def test_hole_on_band_mid_plane_stays_editable():
    # review N-H3: a hole axis on a band mid-plane used to become two bosses and break under edits
    s = Part.makeBox(30, 50, 30).fuse([Part.makeBox(30, 50, 20, V(30, 0, 0)),
                                       Part.makeBox(20, 50, 10, V(60, 0, 0))]).removeSplitter()
    for x, top in ((50, 20), (70, 10)):
        s = s.cut(Part.makeCylinder(3, top, V(x, 25, 0)))
    for y in (12, 38):
        s = s.cut(Part.makeCylinder(2.5, 12, V(30, y, 25), V(-1, 0, 0)))
    rep, code, out = run(s.removeSplitter(), "three_bands")
    check_ok(rep, code)
    assert not [f for f in rep["features"] if f["name"].startswith("Boss")], rep["features"]
    _sweep_ok(out)
