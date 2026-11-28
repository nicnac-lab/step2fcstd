"""MOCK step2fcstd used only to self-test the harness grading (not the real converter).

It models every input as its bounding box: one fully constrained rectangle sketch
padded to the bbox height, driven by a Dims spreadsheet.  So box parts convert
exactly and anything else is wrong geometry.  MOCK_MODE selects behaviour:
  honest     measure the real deviation and report ok/partial truthfully   (default)
  liar       always report status ok, deviation 0                         -> harness must FAIL
  underdef   drop the width dimension (sketch DoF 1), report truthfully    -> PARTIAL
  crash      raise before writing anything                                 -> FAIL (crash)
  redundant  extra duplicate Horizontal constraint, report truthfully      -> PARTIAL
  nodims     no Dims spreadsheet, literal values                           -> PARTIAL (dims/param)
"""
import argparse
import json
import os
import sys
import time

sys.path.append('/opt/fc/lib')
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))
import FreeCAD as App  # noqa: E402
import Part  # noqa: E402
import Sketcher  # noqa: E402
import geomcheck as G  # noqa: E402

V = App.Vector


def build(path, out, mode):
    raw, ref = G.load_step_fused(path)
    bb = ref.BoundBox
    doc = App.newDocument('mock')
    use_dims = mode != 'nodims'
    vals = {'Length': bb.XLength, 'Width': bb.YLength, 'Height': bb.ZLength,
            'PosX': bb.XMin, 'PosY': bb.YMin, 'PosZ': bb.ZMin}
    if use_dims:
        ss = doc.addObject('Spreadsheet::Sheet', 'Dims')
        for i, (k, v) in enumerate(vals.items(), start=1):
            ss.set('A%d' % i, k)
            ss.set('B%d' % i, '=%.12g mm' % v)
            ss.setAlias('B%d' % i, k)
        doc.recompute()
    body = doc.addObject('PartDesign::Body', 'Body')
    xy = [f for f in body.Origin.OriginFeatures if f.Role == 'XY_Plane'][0]
    sk = body.newObject('Sketcher::SketchObject', 'SkBase')
    sk.AttachmentSupport = [(xy, '')]
    sk.MapMode = 'FlatFace'
    x0, y0, L, W = bb.XMin, bb.YMin, bb.XLength, bb.YLength
    p = [V(x0, y0, 0), V(x0 + L, y0, 0), V(x0 + L, y0 + W, 0), V(x0, y0 + W, 0)]
    for i in range(4):
        sk.addGeometry(Part.LineSegment(p[i], p[(i + 1) % 4]), False)
    for i in range(4):
        sk.addConstraint(Sketcher.Constraint('Coincident', i, 2, (i + 1) % 4, 1))
    sk.addConstraint(Sketcher.Constraint('Horizontal', 0))
    sk.addConstraint(Sketcher.Constraint('Horizontal', 2))
    sk.addConstraint(Sketcher.Constraint('Vertical', 1))
    sk.addConstraint(Sketcher.Constraint('Vertical', 3))
    cx = sk.addConstraint(Sketcher.Constraint('DistanceX', -1, 1, 0, 1, x0))
    cy = sk.addConstraint(Sketcher.Constraint('DistanceY', -1, 1, 0, 1, y0))
    cl = sk.addConstraint(Sketcher.Constraint('DistanceX', 0, 1, 0, 2, L))
    cw = None if mode == 'underdef' else sk.addConstraint(Sketcher.Constraint('DistanceY', 1, 1, 1, 2, W))
    if use_dims:
        sk.setExpression('Constraints[%d]' % cx, 'Dims.PosX')
        sk.setExpression('Constraints[%d]' % cy, 'Dims.PosY')
        sk.setExpression('Constraints[%d]' % cl, 'Dims.Length')
        if cw is not None:
            sk.setExpression('Constraints[%d]' % cw, 'Dims.Width')
        sk.setExpression('.AttachmentOffset.Base.z', 'Dims.PosZ')
    else:
        sk.AttachmentOffset = App.Placement(V(0, 0, bb.ZMin), App.Rotation())
    if mode == 'redundant':
        sk.addConstraint(Sketcher.Constraint('Horizontal', 0))
    pad = body.newObject('PartDesign::Pad', 'Pad')
    pad.Profile = sk
    pad.Length = bb.ZLength
    if use_dims:
        pad.setExpression('Length', 'Dims.Height')
    doc.recompute()
    doc.saveAs(out)
    sk.solve()
    shp = body.Shape
    return doc, ref, shp, sk, vals


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('input')
    ap.add_argument('-o', '--output', required=True)
    ap.add_argument('--report')
    ap.add_argument('--snap', type=float, default=0.01)
    ap.add_argument('--tolerance', type=float, default=0.01)
    ap.add_argument('--quiet', action='store_true')
    a = ap.parse_args()
    mode = os.environ.get('MOCK_MODE', 'honest')
    t0 = time.time()
    if mode == 'crash':
        raise RuntimeError('mock crash')
    doc, ref, shp, sk, vals = build(a.input, a.output, mode)
    dev = G.surface_deviation(ref, shp, a.tolerance)['max']
    fc = bool(sk.FullyConstrained)
    if mode == 'liar':
        status, rdev, fc_claim = 'ok', 0.0, True
    else:
        status = 'ok' if (dev <= a.tolerance and fc) else 'partial'
        rdev, fc_claim = dev, fc
    rep = {'input': a.input, 'output': a.output, 'freecad_version': '.'.join(App.Version()[:3]),
           'status': status, 'volume_ref': ref.Volume, 'volume_out': shp.Volume,
           'volume_rel_error': abs(shp.Volume - ref.Volume) / ref.Volume, 'max_deviation_mm': rdev,
           'all_sketches_fully_constrained': fc_claim,
           'sketches': [{'name': sk.Name, 'fully_constrained': fc, 'dof': sk.DoF, 'constraints': len(sk.Constraints)}],
           'features': [{'name': 'Pad', 'type': 'Pad', 'sketch': 'SkBase', 'volume_delta': shp.Volume}],
           'dims': vals if mode != 'nodims' else {},
           'flagged': [] if status == 'ok' else [{'kind': 'unsupported', 'faces': 0, 'area': 0, 'bbox': [], 'note': 'mock: bbox only'}],
           'timings_s': {'total': time.time() - t0}, 'warnings': ['MOCK converter']}
    with open(a.report or a.output.replace('.FCStd', '.report.json'), 'w') as fh:
        json.dump(rep, fh, indent=1)
    sys.exit({'ok': 0, 'partial': 2}[status])


if __name__ == '__main__':
    main()
