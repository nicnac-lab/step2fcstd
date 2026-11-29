#!/opt/fc/bin/python
"""Self-test of check_part.py using hand-made control pairs in /tmp/checker_selftest/.

Base part: 20 x 10 x 5 mm box with a 1 mm diameter through-hole at (10, 5).
Variants (FCStd + report written by hand here, not by the tool under test):
  good             correct model, honest report            -> PASS
  missing_hole     no pocket, report claims ok             -> FAIL geometry + honesty overclaim
  missing_hole_ok  no pocket, honest partial + flag bbox   -> ACCEPTABLE-PARTIAL (truth allows partial)
  missing_hole_unflagged  no pocket, 'partial' flag elsewhere -> FAIL (unflagged deviation)
  underconstrained pad sketch missing the height constraint -> FAIL constraints
  hardcoded        pad width constraint without expression -> FAIL dims
  lying_dim        Len=20.05 in model, report ok, dev 0     -> FAIL geometry + honesty
  underclaim       good model, report says failed / exit 1  -> FAIL honesty (underclaim)
"""
import sys, os, json, subprocess, shutil
sys.path.append('/opt/fc/lib')
import FreeCAD as App, Part, Sketcher
from FreeCAD import Vector as V

ROOT = '/tmp/checker_selftest'
CHK = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'check_part.py')


def make_step(path):
    box = Part.makeBox(20, 10, 5)
    hole = Part.makeCylinder(0.5, 10, V(10, 5, -2), V(0, 0, 1))
    Part.Shape.exportStep(box.cut(hole), path)


def build(path, hole=True, drop_height_constraint=False, hardcode_len=False, len_value=20.0):
    doc = App.newDocument('t')
    sh = doc.addObject('Spreadsheet::Sheet', 'Dims')
    rows = [('Len', '%g mm' % len_value), ('Wid', '10 mm'), ('Hgt', '5 mm'), ('HoleD', '1 mm'),
            ('HoleX', '10 mm'), ('HoleY', '5 mm')]
    for i, (al, val) in enumerate(rows, 1):
        sh.set('A%d' % i, al)
        sh.set('B%d' % i, val)
        sh.setAlias('B%d' % i, al)
    doc.recompute()
    body = doc.addObject('PartDesign::Body', 'Body')
    xy = [f for f in body.Origin.OriginFeatures if f.Role == 'XY_Plane'][0]
    sk = body.newObject('Sketcher::SketchObject', 'PadSketch')
    sk.AttachmentSupport = [(xy, '')]
    sk.MapMode = 'FlatFace'
    L, W = len_value, 10
    pts = [V(0, 0, 0), V(L, 0, 0), V(L, W, 0), V(0, W, 0)]
    for i in range(4):
        sk.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]))
    for i in range(4):
        sk.addConstraint(Sketcher.Constraint('Coincident', i, 2, (i + 1) % 4, 1))
    sk.addConstraint(Sketcher.Constraint('Horizontal', 0))
    sk.addConstraint(Sketcher.Constraint('Horizontal', 2))
    sk.addConstraint(Sketcher.Constraint('Vertical', 1))
    sk.addConstraint(Sketcher.Constraint('Vertical', 3))
    sk.addConstraint(Sketcher.Constraint('Coincident', 0, 1, -1, 1))
    i = sk.addConstraint(Sketcher.Constraint('DistanceX', 0, 1, 0, 2, L))
    sk.renameConstraint(i, 'SketchLen')
    if not hardcode_len:
        sk.setExpression('Constraints.SketchLen', 'Dims.Len')
    if not drop_height_constraint:
        j = sk.addConstraint(Sketcher.Constraint('DistanceY', 1, 1, 1, 2, W))
        sk.renameConstraint(j, 'SketchWid')
        sk.setExpression('Constraints.SketchWid', 'Dims.Wid')
    doc.recompute()
    pad = body.newObject('PartDesign::Pad', 'Pad')
    pad.Profile = sk
    pad.Length = 5
    pad.setExpression('Length', 'Dims.Hgt')
    doc.recompute()
    if hole:
        s2 = body.newObject('Sketcher::SketchObject', 'HoleSketch')
        s2.AttachmentSupport = [(xy, '')]
        s2.MapMode = 'FlatFace'
        s2.addGeometry(Part.Circle(V(10, 5, 0), V(0, 0, 1), 0.5))
        a = s2.addConstraint(Sketcher.Constraint('DistanceX', -1, 1, 0, 3, 10))
        b = s2.addConstraint(Sketcher.Constraint('DistanceY', -1, 1, 0, 3, 5))
        c = s2.addConstraint(Sketcher.Constraint('Diameter', 0, 1.0))
        for n, idx, al in (('HX', a, 'HoleX'), ('HY', b, 'HoleY'), ('HD', c, 'HoleD')):
            s2.renameConstraint(idx, n)
            s2.setExpression('Constraints.' + n, 'Dims.' + al)
        doc.recompute()
        pk = body.newObject('PartDesign::Pocket', 'Pocket')
        pk.Profile = s2
        pk.Type = 1  # ThroughAll
        pk.Reversed = True
        doc.recompute()
    doc.saveAs(path)
    App.closeDocument(doc.Name)


def make_touching(step, fc):
    """Two boxes stacked face-to-face as a compound (internal shared face) vs one fused 10x10x15 pad."""
    a = Part.makeBox(10, 10, 10)
    b = Part.makeBox(10, 10, 5, V(0, 0, 10))
    Part.Shape.exportStep(Part.makeCompound([a, b]), step)
    doc = App.newDocument('tc')
    sh = doc.addObject('Spreadsheet::Sheet', 'Dims')
    for i, (al, val) in enumerate([('Len', '10 mm'), ('Wid', '10 mm'), ('Hgt', '15 mm')], 1):
        sh.set('A%d' % i, al); sh.set('B%d' % i, val); sh.setAlias('B%d' % i, al)
    doc.recompute()
    body = doc.addObject('PartDesign::Body', 'Body')
    xy = [f for f in body.Origin.OriginFeatures if f.Role == 'XY_Plane'][0]
    sk = body.newObject('Sketcher::SketchObject', 'PadSketch')
    sk.AttachmentSupport = [(xy, '')]; sk.MapMode = 'FlatFace'
    pts = [V(0, 0, 0), V(10, 0, 0), V(10, 10, 0), V(0, 10, 0)]
    for i in range(4):
        sk.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]))
    for i in range(4):
        sk.addConstraint(Sketcher.Constraint('Coincident', i, 2, (i + 1) % 4, 1))
    for g in (0, 2): sk.addConstraint(Sketcher.Constraint('Horizontal', g))
    for g in (1, 3): sk.addConstraint(Sketcher.Constraint('Vertical', g))
    sk.addConstraint(Sketcher.Constraint('Coincident', 0, 1, -1, 1))
    i = sk.addConstraint(Sketcher.Constraint('DistanceX', 0, 1, 0, 2, 10)); sk.renameConstraint(i, 'SketchLen')
    j = sk.addConstraint(Sketcher.Constraint('DistanceY', 1, 1, 1, 2, 10)); sk.renameConstraint(j, 'SketchWid')
    sk.setExpression('Constraints.SketchLen', 'Dims.Len'); sk.setExpression('Constraints.SketchWid', 'Dims.Wid')
    doc.recompute()
    pad = body.newObject('PartDesign::Pad', 'Pad'); pad.Profile = sk; pad.Length = 15
    pad.setExpression('Length', 'Dims.Hgt')
    doc.recompute()
    doc.saveAs(fc); App.closeDocument(doc.Name)


def run_check(name, step, fc, truth, report, exit_code, extra=()):
    p = subprocess.run([sys.executable, CHK, step, fc, truth, report, '--exit-code', str(exit_code)] + list(extra),
                       capture_output=True, text=True, timeout=700)
    try:
        return json.loads(p.stdout)
    except Exception:
        return {'grade': 'CHECKER-CRASH', 'stderr': p.stderr[-800:], 'stdout': p.stdout[-300:]}


def main():
    shutil.rmtree(ROOT, ignore_errors=True)
    os.makedirs(ROOT)
    step = ROOT + '/box.stp'
    make_step(step)
    truth_full = {'design_dims': {'length': 20, 'width': 10, 'height': 5, 'hole_dia': 1, 'hole_x': 10, 'hole_y': 5}, 'dims_perfect_conversion_exposes': ['all'], 'expected_outcome': 'pass'}
    truth_partial = dict(truth_full, expected_outcome='partial_acceptable')
    ok_report = {'status': 'ok', 'max_deviation_mm': 0.0, 'volume_rel_error': 0.0, 'body_valid': True,
                 'all_sketches_fully_constrained': True, 'flagged': []}
    cases = []

    def case(name, expect_grade, expect_cat, fc_kwargs, report, exit_code, truth=truth_full, expect_text=None):
        fc = '%s/%s.FCStd' % (ROOT, name)
        build(fc, **fc_kwargs)
        tj = '%s/%s.truth.json' % (ROOT, name)
        rj = '%s/%s.report.json' % (ROOT, name)
        json.dump(truth, open(tj, 'w'))
        json.dump(report, open(rj, 'w'))
        cases.append((name, expect_grade, expect_cat, step, fc, tj, rj, exit_code, expect_text))

    case('good', 'PASS', None, {}, ok_report, 0)
    case('missing_hole', 'FAIL', {'geometry', 'honesty'}, {'hole': False}, ok_report, 0)
    case('missing_hole_ok', 'ACCEPTABLE-PARTIAL', None, {'hole': False},
         {'status': 'partial', 'max_deviation_mm': 2.5, 'body_valid': True, 'all_sketches_fully_constrained': True,
          'flagged': [{'kind': 'unsupported', 'bbox': [9.4, 4.4, 0, 10.6, 5.6, 5], 'note': 'hole not built'}]}, 2, truth_partial)
    case('missing_hole_unflagged', 'FAIL', {'honesty'}, {'hole': False},
         {'status': 'partial', 'body_valid': True, 'all_sketches_fully_constrained': True,
          'flagged': [{'kind': 'unsupported', 'bbox': [0, 0, 0, 3, 3, 5], 'note': 'elsewhere'}]}, 2, truth_partial)
    case('underconstrained', 'FAIL', {'constraints', 'honesty'}, {'drop_height_constraint': True}, ok_report, 0)
    case('hardcoded', 'FAIL', {'dims'}, {'hardcode_len': True}, ok_report, 0)
    case('lying_dim', 'FAIL', {'geometry', 'honesty'}, {'len_value': 20.05}, ok_report, 0)
    case('underclaim', 'FAIL', {'honesty'}, {}, {'status': 'failed', 'flagged': []}, 1)

    # touching compound: internal shared face must not create a false deviation
    tstep = ROOT + '/touch.stp'; tfc = ROOT + '/touch.FCStd'
    make_touching(tstep, tfc)
    json.dump({'design_dims': {'length': 10, 'width': 10, 'height': 15}, 'dims_perfect_conversion_exposes': ['all'],
               'expected_outcome': 'pass'}, open(ROOT + '/touch.truth.json', 'w'))
    json.dump(ok_report, open(ROOT + '/touch.report.json', 'w'))
    cases.append(('touching_compound', 'PASS', None, tstep, tfc, ROOT + '/touch.truth.json', ROOT + '/touch.report.json', 0, None))
    # overclaim threshold: 0.3 percent off on a real deviation is NOT an overclaim by itself (partial + flagged)
    results = []
    allok = True
    for name, eg, ecat, step, fc, tj, rj, ec, _ in cases:
        v = run_check(name, step, fc, tj, rj, ec)
        cats = {r['category'] for r in v.get('fail_reasons', [])}
        ok = v.get('grade') == eg and (ecat is None or ecat <= cats)
        allok &= ok
        m = v.get('measured', {})
        print('%-24s expect %-18s got %-18s cats=%s  maxdev=%s robust=%s  %s' % (
            name, eg, v.get('grade'), sorted(cats), m.get('max_dev') if m else None,
            m.get('robust_ratio') if m else None, 'OK' if ok else '*** MISMATCH ***'))
        if not ok:
            print(json.dumps({k: v.get(k) for k in ('fail_reasons', 'honesty', 'stderr', 'stage_failures')}, indent=1, default=str)[:2500])
        results.append({'case': name, 'expected': eg, 'got': v.get('grade'), 'categories': sorted(cats), 'pass': ok})
    json.dump(results, open(ROOT + '/selftest_results.json', 'w'), indent=1)
    print('SELFTEST', 'ALL OK' if allok else 'FAILED')
    sys.exit(0 if allok else 1)


if __name__ == '__main__':
    main()
