#!/opt/fc/bin/python
"""Independently verify one converted part.

/opt/fc/bin/python tests/harness/verify_part.py --step IN.stp --fcstd OUT.FCStd
        [--expected EXP.json] [--tol 0.01] [--snap 0.01] [--json result.json]

Checks (none rely on the converter's report):
  open        FCStd opens; exactly one PartDesign Body
  body        Body shape valid, exactly one solid (as stored, and after a full forced recompute)
  volume      relative volume error vs the fused input STEP
  deviation   bidirectional point-sampled surface deviation vs the input STEP
  sketches    every Sketcher object solves, FullyConstrained, no conflicting/redundant/malformed
  dims        Dims spreadsheet exists and exposes the expected key dimensions (within snap)
  param       scaling one key Dims value by 1.1 recomputes to a valid single solid that changed
  param_sweep every constant Dims alias x1.1 and x0.9, one at a time: one valid solid (one shell),
              no invalid objects, all sketches solve; robust ratio = robust edits / edits
Run in its own process: FreeCAD documents are not isolated and a crash must not take the harness down.
"""
import argparse
import json
import os
import sys
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geomcheck as G  # noqa: E402
import FreeCAD as App  # noqa: E402


def vol_tolerance(volume, area, tol):
    # A uniform surface offset of tol/2 changes the volume by about area*tol/2.
    return max(1e-5, 0.5 * tol * area / max(volume, 1e-9))


def verify(step, fcstd, expected=None, tol=0.01, snap=0.01, do_param=True, sweep_budget=300.0):
    R = {'step': step, 'fcstd': fcstd, 'checks': {}, 'timings': {}}
    C = R['checks']
    t0 = time.time()
    raw, ref = G.load_step_fused(step)
    R['ref'] = {'volume': ref.Volume, 'area': ref.Area, 'n_solids_file': len(raw.Solids)}
    if expected and abs(expected['volume'] - ref.Volume) > 1e-6 * expected['volume']:
        R['warnings'] = ['expected volume differs from STEP volume (corpus stale?)']

    # ---- open
    if not os.path.exists(fcstd):
        C['open'] = {'ok': False, 'why': 'output file missing'}
        return R
    try:
        doc = App.openDocument(fcstd)
    except Exception as e:
        C['open'] = {'ok': False, 'why': 'openDocument failed: %s' % e}
        return R
    body, nb = G.find_body(doc)
    C['open'] = {'ok': body is not None and nb == 1, 'n_bodies': nb,
                 'why': '' if body is not None and nb == 1 else ('no Body' if body is None else '%d Bodies' % nb)}
    if body is None:
        return R
    others = [o.Name for o in doc.Objects if o.TypeId.startswith('Part::') and o.TypeId != 'Part::Part2DObjectPython'
              and body not in o.InListRecursive and o not in body.Group]
    R['reference_objects_outside_body'] = others[:20]
    R['features'] = [{'name': o.Name, 'type': o.TypeId.split('::')[-1]} for o in body.Group
                     if o.TypeId.startswith('PartDesign::') and o.TypeId not in ('PartDesign::Plane', 'PartDesign::Line', 'PartDesign::Point', 'PartDesign::CoordinateSystem')]

    # ---- body as stored
    stored = G.shape_summary(body.Shape)
    R['timings']['open'] = round(time.time() - t0, 2)
    t1 = time.time()
    errs = G.full_recompute(doc)
    R['timings']['recompute'] = round(time.time() - t1, 2)
    shp = body.Shape
    cur = G.shape_summary(shp)
    body_ok = (not cur.get('null') and cur['valid'] and cur['n_solids'] == 1 and not errs)
    drift = None
    if not stored.get('null') and not cur.get('null'):
        drift = abs(stored['volume'] - cur['volume']) / max(stored['volume'], 1e-9)
    C['body'] = {'ok': bool(body_ok), 'valid': cur.get('valid'), 'n_solids': cur.get('n_solids'),
                 'recompute_errors': errs[:10], 'stored_vs_recomputed_rel': drift,
                 'stored_valid': stored.get('valid'), 'stored_n_solids': stored.get('n_solids')}
    if drift is not None and drift > 1e-6:
        C['body']['ok'] = False
        C['body']['why'] = 'stored shape differs from full recompute (rel %.3g)' % drift
    t2 = time.time()
    vt = vol_tolerance(ref.Volume, ref.Area, tol)
    if cur.get('null') or not shp.Faces:
        C['volume'] = {'ok': False, 'ref': ref.Volume, 'out': 0.0, 'rel_error': 1.0, 'tol': vt, 'why': 'empty Body shape'}
        dev = G.surface_deviation(ref, shp, tol)
    else:
        rel = abs(cur['volume'] - ref.Volume) / ref.Volume
        C['volume'] = {'ok': rel <= vt, 'ref': ref.Volume, 'out': cur['volume'], 'rel_error': rel, 'tol': vt}
        test_shape = shp.Solids[0] if len(shp.Solids) == 1 else shp
        dev = G.surface_deviation(ref, test_shape, tol)
    R['timings']['deviation'] = round(time.time() - t2, 2)
    C['deviation'] = {'ok': dev['max'] <= tol, 'max': dev['max'] if dev['max'] != float('inf') else 1e9, 'tol': tol,
                      'ref_to_out': dev['ref_to_out'], 'out_to_ref': dev['out_to_ref'],
                      'spacing': dev['spacing']}

    # ---- sketches
    sks = G.sketch_report(doc)
    nd = sum(s['n_dimensions'] for s in sks)
    ne = sum(s['n_dimensions_expr'] for s in sks)
    C['sketches'] = {'ok': bool(sks) and all(s['ok'] for s in sks), 'n': len(sks),
                     'bad': [s for s in sks if not s['ok']][:10],
                     'n_dimensions': nd, 'n_dimensions_expr_driven': ne}
    if not sks:
        C['sketches']['why'] = 'no sketches'
    C['dims_drive_sketches'] = {'ok': nd == ne, 'n_dimensions': nd, 'n_expr': ne}

    # ---- dims
    ss, dims = G.dims_report(doc)
    if ss is None:
        C['dims'] = {'ok': False, 'why': 'no Dims spreadsheet'}
    else:
        found, missing = G.match_key_dims(dims, (expected or {}).get('key_dims', []), snap)
        ofound, omissing = G.match_key_dims(dims, (expected or {}).get('optional_dims', []), snap)
        C['dims'] = {'ok': bool(dims) and not missing, 'n_aliases': len(dims), 'found': found,
                     'missing': missing, 'optional_missing': omissing,
                     'values': {a: d['value'] for a, d in list(dims.items())[:60]}}
    R['timings']['checks'] = round(time.time() - t2, 2)

    # ---- param edit
    if do_param and ss is not None and dims:
        cand = None
        for kd in (expected or {}).get('key_dims', []):
            a = C['dims']['found'].get(kd['name'])
            if a and dims[a]['unit'] in ('mm', '') and abs(dims[a]['value']) > 1e-6:
                cand = a
                break
        if cand is None:
            for a, d in dims.items():
                if d['unit'] in ('mm', '') and abs(d['value']) > 1e-6:
                    cand = a
                    break
        if cand is None:
            C['param'] = {'ok': False, 'why': 'no numeric length alias to edit'}
        else:
            d = dims[cand]
            try:
                C['param'] = G.parametric_edit(doc, body, cand, d['cell'], d['value'], d['unit'], 1.1)
            except Exception as e:
                C['param'] = {'ok': False, 'alias': cand, 'why': 'exception: %s' % e}
            if not C['param'].get('ok') and 'why' not in C['param']:
                C['param']['why'] = ('no geometry change' if C['param'].get('valid_single_solid')
                                     else 'body invalid after edit')
    elif do_param:
        C['param'] = {'ok': False, 'why': 'no Dims aliases'}
    App.closeDocument(doc.Name)
    # ---- parametric robustness: every constant alias +-10 %, one at a time
    if do_param and ss is not None and dims:
        t3 = time.time()
        try:
            C['param_sweep'] = G.param_sweep(fcstd, (1.1, 0.9), time_budget=sweep_budget)
        except Exception as e:
            C['param_sweep'] = {'ok': False, 'why': 'exception: %s' % e, 'ratio': 0.0, 'n_edits': 0, 'n_robust': 0}
        R['timings']['param_sweep'] = round(time.time() - t3, 2)
    R['timings']['total'] = round(time.time() - t0, 2)
    return R


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--step', required=True)
    ap.add_argument('--fcstd', required=True)
    ap.add_argument('--expected')
    ap.add_argument('--tol', type=float, default=0.01)
    ap.add_argument('--snap', type=float, default=0.01)
    ap.add_argument('--no-param', action='store_true')
    ap.add_argument('--sweep-budget', type=float, default=300.0)
    ap.add_argument('--json')
    a = ap.parse_args()
    exp = json.load(open(a.expected)) if a.expected else None
    try:
        R = verify(a.step, a.fcstd, exp, a.tol, a.snap, not a.no_param, a.sweep_budget)
    except Exception:
        R = {'step': a.step, 'fcstd': a.fcstd, 'checks': {}, 'verifier_exception': traceback.format_exc()}
    txt = json.dumps(R, indent=2, default=str)
    if a.json:
        with open(a.json, 'w') as fh:
            fh.write(txt)
    else:
        print(txt)


if __name__ == '__main__':
    main()
