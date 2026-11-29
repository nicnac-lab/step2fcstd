#!/opt/fc/bin/python
"""Independent checker for step2fcstd outputs.

Usage: check_part.py STEP FCSTD TRUTH_JSON REPORT_JSON [--exit-code N] [--no-robust]
Prints a JSON verdict on stdout.  Every measurement stage runs in its own
subprocess (own timeout) so a FreeCAD crash only loses that stage.
"""
import sys, os, json, re, math, time, subprocess, tempfile, argparse

sys.path.append('/opt/fc/lib')
HERE = os.path.dirname(os.path.abspath(__file__))
TOL = 0.01          # mm, deviation tolerance
ANG_TOL = 0.1       # deg
DIM_TOL = 0.01      # mm
STAGE_TIMEOUT = {'file': 150, 'geometry': 420, 'constraints': 120, 'dims': 120, 'robust': 350}


# ----------------------------------------------------------------- helpers
def jload(p):
    try:
        with open(p) as f:
            return json.load(f)
    except Exception as e:
        return None


def fc():
    import FreeCAD, Part, Sketcher  # noqa
    return FreeCAD, Part, Sketcher


def open_doc(path):
    import FreeCAD
    return FreeCAD.openDocument(path)


def objs_of(doc, tid):
    return [o for o in doc.Objects if o.TypeId == tid]


def find_body(doc):
    return objs_of(doc, 'PartDesign::Body')


def find_dims(doc):
    for o in doc.Objects:
        if o.TypeId == 'Spreadsheet::Sheet' and (o.Name == 'Dims' or o.Label == 'Dims'):
            return o
    return None


def com_of(s):
    import FreeCAD
    if s.Solids:
        tot = sum(x.Volume for x in s.Solids)
        v = FreeCAD.Vector(0, 0, 0)
        for x in s.Solids:
            v = v + x.CenterOfMass * (x.Volume / tot)
        return v
    return s.CenterOfMass


def shape_volume(s):
    if s.Solids:
        return sum(x.Volume for x in s.Solids)
    return s.Volume


def force_recompute(doc):
    for o in doc.Objects:
        try:
            o.touch()
        except Exception:
            pass
    n = doc.recompute()
    return n


def obj_errors(doc):
    bad = []
    for o in doc.Objects:
        st = list(getattr(o, 'State', []))
        if 'Invalid' in st or 'Error' in ''.join(st) or any('Error' in x for x in st):
            bad.append({'obj': o.Name, 'type': o.TypeId, 'state': st})
        else:
            try:
                if not o.isValid():
                    bad.append({'obj': o.Name, 'type': o.TypeId, 'state': ['isValid()==False']})
            except Exception:
                pass
    return bad


# ------------------------------------------------------------- stage: file
def stage_file(a):
    FreeCAD, Part, Sketcher = fc()
    out = {}
    doc = open_doc(a.fcstd)
    bodies = find_body(doc)
    out['n_bodies'] = len(bodies)
    out['objects'] = {}
    for o in doc.Objects:
        out['objects'][o.TypeId] = out['objects'].get(o.TypeId, 0) + 1
    if len(bodies) != 1:
        out['ok'] = False
        out['problems'] = ['expected exactly 1 PartDesign::Body, found %d' % len(bodies)]
        return out
    body = bodies[0]
    stored = body.Shape.copy()
    out['stored_volume'] = shape_volume(stored)
    out['stored_null'] = stored.isNull()
    force_recompute(doc)
    err1 = obj_errors(doc)
    # second pass: must be stable
    doc.recompute()
    err = obj_errors(doc)
    out['object_errors'] = err
    out['object_errors_first_pass'] = err1
    s = body.Shape
    out['shape_null'] = s.isNull()
    if not s.isNull():
        out['recomputed_volume'] = shape_volume(s)
        out['valid'] = bool(s.isValid())
        out['n_solids'] = len(s.Solids)
        out['n_shells'] = len(s.Shells)
        out['n_faces'] = len(s.Faces)
        try:
            s.check(True)
            out['check_ok'] = True
        except Exception as e:
            out['check_ok'] = False
            out['check_msg'] = str(e)[:300]
        v0 = out['stored_volume']
        v1 = out['recomputed_volume']
        out['stale_stored_shape'] = bool(v0 and abs(v0 - v1) > 1e-6 * max(v0, v1, 1.0)) or (v0 == 0 and v1 > 0)
    # feature tree
    feats = []
    prev = None
    counts = {}
    zero_eff = []
    for f in body.Group:
        t = f.TypeId
        counts[t] = counts.get(t, 0) + 1
        if f.isDerivedFrom('PartDesign::Feature') and hasattr(f, 'Shape') and not f.Shape.isNull() and f.Shape.Solids:
            v = shape_volume(f.Shape)
            base = getattr(f, 'BaseFeature', None)
            vb = shape_volume(base.Shape) if base is not None and not base.Shape.isNull() and base.Shape.Solids else 0.0
            dv = v - vb
            asv = None
            if hasattr(f, 'AddSubShape') and not f.AddSubShape.isNull():
                asv = f.AddSubShape.Volume
            feats.append({'name': f.Name, 'type': t, 'volume': v, 'delta_volume': dv, 'addsub_volume': asv})
            if abs(dv) <= 1e-7 * max(v, 1.0) and t not in ('PartDesign::Body',):
                zero_eff.append(f.Name)
            if asv is not None and abs(asv) < 1e-9:
                if f.Name not in zero_eff:
                    zero_eff.append(f.Name)
    out['feature_counts'] = counts
    out['features'] = feats
    out['zero_effect_features'] = zero_eff
    # duplicates: same type + same delta volume + same sketch geometry signature
    sig = {}
    dups = []
    for f in feats:
        k = (f['type'], round(f['delta_volume'], 6))
        sig.setdefault(k, []).append(f['name'])
    for k, v in sig.items():
        if len(v) > 1:
            dups.append({'type': k[0], 'delta_volume': k[1], 'features': v})
    out['duplicate_candidates'] = dups
    solid_feats = [f for f in body.Group if f.isDerivedFrom('PartDesign::Feature')]
    out['tip'] = body.Tip.Name if body.Tip else None
    out['tip_is_last'] = bool(solid_feats) and body.Tip == solid_feats[-1]
    probs = []
    if err:
        probs.append('%d objects in error state' % len(err))
    if out.get('shape_null'):
        probs.append('Body shape null')
    elif not out.get('valid'):
        probs.append('Body shape invalid')
    if out.get('n_solids') != 1:
        probs.append('Body has %s solids' % out.get('n_solids'))
    if out.get('stale_stored_shape'):
        probs.append('stored Body shape differs from recomputed (volume %.4f vs %.4f)' % (out['stored_volume'], out['recomputed_volume']))
    if not out['tip_is_last']:
        probs.append('Body.Tip is not the last feature')
    out['problems'] = probs
    out['ok'] = not probs
    return out


# ------------------------------------------------------------ stage: geometry
def face_len(f, u0, u1, v0, v1):
    um = 0.5 * (u0 + u1)
    vm = 0.5 * (v0 + v1)
    lu = lv = 0.0
    K = 12
    p = f.valueAt(u0, vm)
    for i in range(1, K + 1):
        q = f.valueAt(u0 + (u1 - u0) * i / K, vm)
        lu += p.distanceToPoint(q)
        p = q
    p = f.valueAt(um, v0)
    for i in range(1, K + 1):
        q = f.valueAt(um, v0 + (v1 - v0) * i / K)
        lv += p.distanceToPoint(q)
        p = q
    return lu, lv


def sample_points(shape, h=0.3, cap=30000):
    """Return list of (x,y,z,face_idx).  Dense on small faces, coarser on huge ones."""
    import FreeCAD
    faces = shape.Faces
    info = []
    for i, f in enumerate(faces):
        try:
            u0, u1, v0, v1 = f.ParameterRange
            lu, lv = face_len(f, u0, u1, v0, v1)
        except Exception:
            continue
        n = max(25.0, (lu * lv) / (h * h))
        info.append([i, u0, u1, v0, v1, lu, lv, n])
    tot = sum(x[7] for x in info)
    if tot > cap:
        small = sum(x[7] for x in info if x[7] <= 25.01)
        big = tot - small
        k = max(0.02, (cap - small) / max(big, 1))
        for x in info:
            if x[7] > 25.01:
                x[7] = max(25.0, x[7] * k)
    pts = []
    for i, u0, u1, v0, v1, lu, lv, n in info:
        f = faces[i]
        ar = (lu / lv) if lv > 1e-9 else 1.0
        nu = max(5, int(math.ceil(math.sqrt(n * max(ar, 1e-3)))))
        nv = max(5, int(math.ceil(n / nu)))
        nu = min(nu, 400)
        nv = min(nv, 400)
        for a in range(nu + 1):
            u = u0 + (u1 - u0) * a / nu
            for b in range(nv + 1):
                v = v0 + (v1 - v0) * b / nv
                try:
                    if not f.isPartOfDomain(u, v):
                        continue
                    p = f.valueAt(u, v)
                except Exception:
                    continue
                pts.append((p.x, p.y, p.z, i))
    # edges
    for ei, e in enumerate(shape.Edges):
        try:
            L = e.Length
            n = max(3, min(400, int(L / h) + 2))
            for p in e.discretize(n):
                pts.append((p.x, p.y, p.z, -1 - ei))
        except Exception:
            pass
    return pts


def dev_to_shape(pts, other):
    """Distance of each point to the *faces* of other (surface distance, not solid)."""
    import numpy as np
    import Part
    faces = other.Faces
    bb = np.array([[f.BoundBox.XMin, f.BoundBox.YMin, f.BoundBox.ZMin,
                    f.BoundBox.XMax, f.BoundBox.YMax, f.BoundBox.ZMax] for f in faces]) if faces else np.zeros((0, 6))
    bb[:, :3] -= 1e-4
    bb[:, 3:] += 1e-4
    P = np.array([[p[0], p[1], p[2]] for p in pts])
    res = np.zeros(len(pts))
    for k in range(len(pts)):
        p = P[k]
        d = np.maximum(np.maximum(bb[:, :3] - p, p - bb[:, 3:]), 0.0)
        bd = np.sqrt((d * d).sum(axis=1))
        order = np.argsort(bd)
        best = 1e30
        v = Part.Vertex(float(p[0]), float(p[1]), float(p[2]))
        for j in order:
            if bd[j] >= best:
                break
            dd = v.distToShape(faces[int(j)])[0]
            if dd < best:
                best = dd
                if best < 1e-9:
                    break
        res[k] = best
    return res


def cluster(pts, devs, tol, margin=3.0):
    idx = [i for i in range(len(devs)) if devs[i] > tol]
    idx.sort(key=lambda i: -devs[i])
    cl = []
    for i in idx:
        x, y, z = pts[i][0], pts[i][1], pts[i][2]
        for c in cl:
            lo, hi = c['min'], c['max']
            if all(lo[k] - margin <= (x, y, z)[k] <= hi[k] + margin for k in range(3)):
                for k, vv in enumerate((x, y, z)):
                    lo[k] = min(lo[k], vv)
                    hi[k] = max(hi[k], vv)
                c['n'] += 1
                break
        else:
            cl.append({'min': [x, y, z], 'max': [x, y, z], 'max_dev': devs[i], 'n': 1})
    # merge overlapping
    changed = True
    while changed:
        changed = False
        for a in range(len(cl)):
            for b in range(a + 1, len(cl)):
                A, B = cl[a], cl[b]
                if all(A['min'][k] - margin <= B['max'][k] and B['min'][k] - margin <= A['max'][k] for k in range(3)):
                    A['min'] = [min(A['min'][k], B['min'][k]) for k in range(3)]
                    A['max'] = [max(A['max'][k], B['max'][k]) for k in range(3)]
                    A['n'] += B['n']
                    A['max_dev'] = max(A['max_dev'], B['max_dev'])
                    del cl[b]
                    changed = True
                    break
            if changed:
                break
    cl.sort(key=lambda c: -c['max_dev'])
    for c in cl:
        c['min'] = [round(v, 3) for v in c['min']]
        c['max'] = [round(v, 3) for v in c['max']]
        c['max_dev'] = round(c['max_dev'], 5)
    return cl[:12]


def stage_geometry(a):
    FreeCAD, Part, Sketcher = fc()
    out = {}
    ref = Part.read(a.step)
    out['ref_n_solids'] = len(ref.Solids)
    vref = shape_volume(ref)
    ref_surf = ref
    if len(ref.Solids) > 1:
        # touching solids share internal faces that no single solid can have: compare against their union
        try:
            sol = ref.Solids
            u = sol[0].multiFuse(sol[1:])
            u = u.removeSplitter()
            if abs(shape_volume(u) - vref) < 1e-6 * vref:
                ref_surf = u
                out['ref_fused_for_surface_compare'] = True
        except Exception as e:
            out['ref_fuse_error'] = str(e)[:100]
    doc = open_doc(a.fcstd)
    bodies = find_body(doc)
    if len(bodies) != 1:
        return {'error': 'no single body'}
    body = bodies[0]
    force_recompute(doc)
    s = body.Shape
    if s.isNull():
        return {'error': 'null body shape'}
    vout = shape_volume(s)
    out['vol_ref'] = vref
    out['vol_out'] = vout
    out['vol_rel_err'] = abs(vout - vref) / max(vref, 1e-12)
    b1, b2 = ref.BoundBox, s.BoundBox
    d = [abs(b1.XMin - b2.XMin), abs(b1.YMin - b2.YMin), abs(b1.ZMin - b2.ZMin),
         abs(b1.XMax - b2.XMax), abs(b1.YMax - b2.YMax), abs(b1.ZMax - b2.ZMax)]
    out['bbox_diff'] = max(d)
    out['bbox_ref'] = [b1.XMin, b1.YMin, b1.ZMin, b1.XMax, b1.YMax, b1.ZMax]
    out['bbox_out'] = [b2.XMin, b2.YMin, b2.ZMin, b2.XMax, b2.YMax, b2.ZMax]
    t0 = time.time()
    p_ref = sample_points(ref_surf)
    d_ref = dev_to_shape(p_ref, s)         # reference points -> output surface
    p_out = sample_points(s)
    d_out = dev_to_shape(p_out, ref_surf)  # output points -> reference surface
    out['n_samples'] = [len(p_ref), len(p_out)]
    out['dev_ref_to_out'] = float(d_ref.max()) if len(d_ref) else None
    out['dev_out_to_ref'] = float(d_out.max()) if len(d_out) else None
    out['max_dev'] = max(out['dev_ref_to_out'] or 0, out['dev_out_to_ref'] or 0)
    out['regions_ref_missing_in_out'] = cluster(p_ref, d_ref, TOL)
    out['regions_out_extra_vs_ref'] = cluster(p_out, d_out, TOL)
    out['regions'] = [dict(r, side='ref_not_in_out') for r in out['regions_ref_missing_in_out']] + \
                     [dict(r, side='out_not_in_ref') for r in out['regions_out_extra_vs_ref']]
    out['sample_time_s'] = round(time.time() - t0, 1)
    return out


# --------------------------------------------------------- stage: constraints
DIM_TYPES = ('Distance', 'DistanceX', 'DistanceY', 'Radius', 'Diameter', 'Angle')


def expr_map(obj):
    """{constraint index or property name: expression}"""
    res = {}
    for path, ex in obj.ExpressionEngine:
        res[path] = ex
    return res


def constraint_expr(sk, idx, c):
    em = expr_map(sk)
    cands = ['Constraints[%d]' % idx, '.Constraints[%d]' % idx]
    if c.Name:
        cands += ['.Constraints.' + c.Name, 'Constraints.' + c.Name]
    for k in cands:
        if k in em:
            return em[k]
    return None


def refs_dims(ex):
    return bool(ex) and re.search(r'(^|[^A-Za-z0-9_])(<<Dims>>|Dims)\.', ex) is not None


def stage_constraints(a):
    FreeCAD, Part, Sketcher = fc()
    doc = open_doc(a.fcstd)
    bodies = find_body(doc)
    force_recompute(doc)
    body = bodies[0] if bodies else None
    dims = find_dims(doc)
    aliases = set()
    if dims is not None:
        for c in dims.getUsedCells():
            al = dims.getAlias(c)
            if al:
                aliases.add(al)
    out = {'sketches': [], 'has_dims_sheet': dims is not None, 'n_aliases': len(aliases)}
    n_dim = n_expr = 0
    hard = []
    bad_alias = []
    for sk in objs_of(doc, 'Sketcher::SketchObject'):
        r = {'name': sk.Name, 'label': sk.Label}
        r['in_body'] = bool(body and sk in body.Group)
        r['n_geo'] = int(sk.GeometryCount)
        r['n_constraints'] = int(sk.ConstraintCount)
        used_by = [o.Name for o in sk.InList if o.TypeId != 'PartDesign::Body' and o.isDerivedFrom('PartDesign::Feature')]
        r['used_by'] = used_by
        r['orphan'] = not used_by
        r['empty'] = sk.GeometryCount == 0
        try:
            r['solve'] = int(sk.solve())
        except Exception as e:
            r['solve'] = 'exc:' + str(e)[:80]
        try:
            r['dof'] = int(sk.DoF)
        except Exception as e:
            r['dof'] = None
        r['fully_constrained_prop'] = bool(sk.FullyConstrained)
        r['conflicting'] = list(sk.ConflictingConstraints)
        r['redundant'] = list(sk.RedundantConstraints)
        r['partially_redundant'] = list(sk.PartiallyRedundantConstraints)
        r['malformed'] = list(sk.MalformedConstraints)
        r['prop_stale'] = (r['dof'] == 0) != r['fully_constrained_prop']
        # dimensional constraints
        nd = ne = 0
        for i, c in enumerate(sk.Constraints):
            if c.Type in DIM_TYPES and c.Driving:
                nd += 1
                ex = constraint_expr(sk, i, c)
                if refs_dims(ex):
                    ne += 1
                    m = re.findall(r'Dims\.(\w+)', ex)
                    for al in m:
                        if al not in aliases:
                            bad_alias.append({'sketch': sk.Name, 'idx': i, 'alias': al})
                else:
                    hard.append({'sketch': sk.Name, 'idx': i, 'name': c.Name, 'type': c.Type,
                                 'value': round(float(c.Value), 6) if c.Type != 'Angle' else round(math.degrees(c.Value), 6),
                                 'expr': ex})
        r['n_dim'] = nd
        r['n_dim_expr'] = ne
        n_dim += nd
        n_expr += ne
        r['healthy'] = (r['solve'] == 0 and r['dof'] == 0 and not r['conflicting'] and not r['redundant']
                        and not r['malformed'] and not r['partially_redundant'] and not r['empty'])
        out['sketches'].append(r)
    out['n_sketches'] = len(out['sketches'])
    out['all_healthy'] = all(s['healthy'] for s in out['sketches']) and out['n_sketches'] > 0
    out['orphans'] = [s['name'] for s in out['sketches'] if s['orphan']]
    out['empties'] = [s['name'] for s in out['sketches'] if s['empty']]
    out['stale_props'] = [s['name'] for s in out['sketches'] if s['prop_stale']]
    out['n_dim_constraints'] = n_dim
    out['n_dim_expr'] = n_expr
    out['sketch_expr_share'] = (n_expr / n_dim) if n_dim else None
    out['hardcoded_dim_constraints'] = hard[:60]
    out['n_hardcoded'] = len(hard)
    out['expr_unknown_alias'] = bad_alias[:30]
    # feature-level dimensions
    fdim = fexpr = 0
    fhard = []
    if body is not None:
        for f in body.Group:
            props = []
            t = f.TypeId
            if t in ('PartDesign::Pad', 'PartDesign::Pocket'):
                ty = str(f.Type)
                if ty == 'Length':
                    props.append('Length')
                    if str(getattr(f, 'SideType', 'One side')) == 'Two sides':
                        props.append('Length2')
            elif t in ('PartDesign::Revolution', 'PartDesign::Groove'):
                if str(f.Type) == 'Angle':
                    ang = float(f.Angle)
                    if abs(ang - 360) > 1e-9 and abs(ang) > 1e-9:
                        props.append('Angle')
            elif t == 'PartDesign::Fillet':
                props.append('Radius')
            elif t == 'PartDesign::Chamfer':
                props.append('Size')
                if str(getattr(f, 'ChamferType', 'Equal distance')) != 'Equal distance':
                    props.append('Size2' if 'Two' in str(f.ChamferType) else 'Angle')
            em = expr_map(f)
            for p in props:
                fdim += 1
                ex = em.get(p)
                if refs_dims(ex):
                    fexpr += 1
                else:
                    fhard.append({'feature': f.Name, 'type': t, 'prop': p, 'value': str(getattr(f, p)), 'expr': ex})
    out['n_feature_dims'] = fdim
    out['n_feature_dims_expr'] = fexpr
    out['feature_expr_share'] = (fexpr / fdim) if fdim else None
    out['hardcoded_feature_dims'] = fhard
    tot = n_dim + fdim
    out['total_expr_share'] = ((n_expr + fexpr) / tot) if tot else None
    return out


# ------------------------------------------------------------------ stage: dims
def read_sheet(dims):
    vals = {}
    kinds = {}
    for c in dims.getUsedCells():
        al = dims.getAlias(c)
        if not al:
            continue
        try:
            v = dims.get(c)
        except Exception:
            continue
        cont = dims.getContents(c)
        unit = None
        if hasattr(v, 'Value'):
            unit = str(v.Unit) if hasattr(v, 'Unit') else None
            ustr = v.getUserPreferred()[2] if hasattr(v, 'getUserPreferred') else ''
            num = float(v.Value)
            if 'Angle' in (unit or '') or 'deg' in str(v.UserString) or '°' in str(v.UserString):
                kind = 'angle'
            elif unit and 'Length' in unit:
                kind = 'length'
            else:
                kind = 'other'
        elif isinstance(v, (int, float)):
            num = float(v)
            kind = 'number'
        else:
            continue
        vals[al] = num
        kinds[al] = {'cell': c, 'contents': cont, 'kind': kind, 'unit': unit}
    return vals, kinds


COUNT_KEYS = {'teeth', 'flats', 'count', 'n', 'num'}
ORIENT_KEYS = ('rotation',)


def truth_dims(truth):
    """-> list of (name, value, is_angle, required).  Handles design_dims (numbers or lists)
    and dims_perfect_conversion_exposes (names, or 'all'/'all main'/phrases)."""
    out = []
    if not isinstance(truth, dict):
        return out
    dd = truth.get('design_dims')
    if dd is None:
        for k in ('key_dimensions', 'dimensions', 'dims'):
            if isinstance(truth.get(k), dict):
                dd = truth[k]
                break
    if not isinstance(dd, dict):
        return out
    exposes = [str(x).lower() for x in (truth.get('dims_perfect_conversion_exposes') or [])]
    all_flag = any(x in ('all', 'all main') for x in exposes)
    items = []
    for k, v in dd.items():
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            items.append((k, float(v)))
        elif isinstance(v, list):
            for i, x in enumerate(v):
                if isinstance(x, (int, float)) and not isinstance(x, bool):
                    items.append(('%s[%d]' % (k, i), float(x)))
    for name, val in items:
        base = name.split('[')[0].lower()
        ang = bool(re.search(r'angle|deg', base)) or base.startswith('rotation')
        countlike = base in COUNT_KEYS
        orient = base.startswith(ORIENT_KEYS)
        req = False
        if not countlike and not orient:
            if all_flag:
                req = True
            for ph in exposes:
                if ph in ('all', 'all main'):
                    continue
                words = [w for w in re.split(r'[^a-z0-9]+', ph) if len(w) >= 3]
                if ph == base or base in ph.replace(' ', '_') or any(w in base for w in words if w not in ('dims', 'size', 'main')):
                    req = True
                if any(w in ('dims', 'size', 'block', 'plate', 'main') for w in words) and any(
                        t in base for t in ('length', 'width', 'height', 'thickness', 'plate', 'block', 'base')):
                    req = True
        out.append((name, val, ang, req))
    return out


def stage_dims(a):
    FreeCAD, Part, Sketcher = fc()
    doc = open_doc(a.fcstd)
    force_recompute(doc)
    dims = find_dims(doc)
    out = {'has_dims': dims is not None}
    truth = jload(a.truth) or {}
    td = truth_dims(truth)
    out['n_truth_dims'] = len(td)
    if dims is None:
        out['missing'] = [t[0] + '=' + str(t[1]) for t in td if t[3]]
        out['truth_dims_all_present'] = len(td) == 0
        return out
    vals, kinds = read_sheet(dims)
    out['n_aliases'] = len(vals)
    out['dims_values'] = {k: round(v, 6) for k, v in vals.items()}
    allv = list(vals.items())
    missing, soft, missing_all = [], [], []
    for name, v, ang, req in td:
        tol = ANG_TOL if ang else DIM_TOL
        hit = any(abs(x - v) <= tol for _, x in allv)
        if ang and not hit:   # accept supplementary/complement conventions? no: strict
            pass
        if not hit:
            if any(abs(x * 2 - v) <= tol or abs(x - 2 * v) <= tol for _, x in allv):
                soft.append('%s=%g (only as half/double)' % (name, v))
            missing_all.append('%s=%g' % (name, v))
            if req:
                missing.append('%s=%g' % (name, v))
    out['n_required'] = sum(1 for t in td if t[3])
    out['missing'] = missing
    out['missing_all_design_dims'] = missing_all
    out['soft_half_double'] = soft
    out['truth_dims_all_present'] = not missing
    return out


# ---------------------------------------------------------------- stage: robust
def scalable(kinds, al):
    k = kinds[al]
    c = k['contents'].strip()
    m = re.match(r'^=?\s*([-+]?\d+(\.\d*)?([eE][-+]?\d+)?)\s*([A-Za-z°]*)\s*$', c)
    if not m:
        return None  # formula
    unit = m.group(4)
    num = float(m.group(1))
    if not unit and abs(num - round(num)) < 1e-12 and k['kind'] in ('number', 'other'):
        return None  # count-like
    return (num, unit, c.startswith('='))


def robust_worker(a):
    """Runs edits; appends one JSON line per edit to a.out (survives crashes)."""
    FreeCAD, Part, Sketcher = fc()
    doc = open_doc(a.fcstd)
    force_recompute(doc)
    body = find_body(doc)[0]
    base_shells = len(body.Shape.Shells)
    base_vol = shape_volume(body.Shape)
    bb = body.Shape.BoundBox
    base_bb = (bb.XLength, bb.YLength, bb.ZLength)
    base_com = com_of(body.Shape)
    base_area = body.Shape.Area
    dims = find_dims(doc)
    vals, kinds = read_sheet(dims)
    tasks = []
    skipped = []
    for al in sorted(vals):
        sc = scalable(kinds, al)
        if sc is None:
            skipped.append(al)
            continue
        for f in (1.1, 0.9):
            tasks.append((al, f, sc))
    FreeCAD.closeDocument(doc.Name)
    with open(a.out, 'w') as fo:
        fo.write(json.dumps({'skipped': skipped, 'n_tasks': len(tasks)}) + '\n')
        fo.flush()
        deadline = time.time() + a.budget
        for al, fct, (num, unit, eq) in tasks:
            if time.time() > deadline:
                fo.write(json.dumps({'truncated': True}) + '\n')
                break
            rec = {'alias': al, 'factor': fct}
            try:
                d = open_doc(a.fcstd)
                sh = find_dims(d)
                cell = kinds[al]['cell']
                new = num * fct
                txt = ('=' if eq else '') + ('%.10g' % new) + ((' ' + unit) if unit else '')
                sh.set(cell, txt)
                for o in d.Objects:
                    o.touch()
                d.recompute()
                d.recompute()
                errs = obj_errors(d)
                b = find_body(d)[0]
                s = b.Shape
                prob = []
                if errs:
                    prob.append('objects in error: ' + ','.join(e['obj'] for e in errs[:4]))
                if s.isNull():
                    prob.append('null shape')
                else:
                    if not s.isValid():
                        prob.append('invalid shape')
                    if len(s.Solids) != 1:
                        prob.append('%d solids' % len(s.Solids))
                    if len(s.Shells) != base_shells:
                        prob.append('shell count %d != %d (internal void?)' % (len(s.Shells), base_shells))
                    v = shape_volume(s)
                    rec['volume'] = v
                    rec['dvol_rel'] = (v - base_vol) / base_vol
                    if v <= 0:
                        prob.append('zero volume')
                    sb = s.BoundBox
                    rec['dbbox'] = [sb.XLength - base_bb[0], sb.YLength - base_bb[1], sb.ZLength - base_bb[2]]
                    com = com_of(s)
                    rec['dcom'] = com.distanceToPoint(base_com)
                    rec['darea'] = s.Area - base_area
                    if abs(rec['dvol_rel']) < 1e-7 and max(abs(x) for x in rec['dbbox']) < 1e-7 \
                            and rec['dcom'] < 1e-7 and abs(rec['darea']) < 1e-6:
                        rec['inert'] = True
                for sk in objs_of(d, 'Sketcher::SketchObject'):
                    r = sk.solve()
                    if r != 0 or sk.DoF != 0 or sk.ConflictingConstraints or sk.RedundantConstraints or sk.MalformedConstraints:
                        prob.append('sketch %s unhealthy (solve=%s dof=%s)' % (sk.Name, r, sk.DoF))
                rec['problems'] = prob
                rec['ok'] = not prob
                FreeCAD.closeDocument(d.Name)
            except Exception as e:
                rec['ok'] = False
                rec['problems'] = ['exception: ' + str(e)[:150]]
            fo.write(json.dumps(rec) + '\n')
            fo.flush()


def stage_robust(a):
    """Launch the worker in a subprocess (crash-safe) and summarise."""
    tmp = a.out + '.lines'
    cmd = [sys.executable, os.path.abspath(__file__), '--stage', 'robust_worker', a.step, a.fcstd, a.truth, a.report,
           '--out', tmp, '--budget', str(a.budget)]
    crashed = None
    try:
        p = subprocess.run(cmd, timeout=STAGE_TIMEOUT['robust'] - 15, capture_output=True, text=True)
        if p.returncode != 0:
            crashed = 'worker exit %s: %s' % (p.returncode, (p.stderr or '')[-300:])
    except subprocess.TimeoutExpired:
        crashed = 'worker timeout'
    res = {'edits': [], 'skipped_aliases': [], 'crashed': crashed}
    n_tasks = 0
    truncated = False
    if os.path.exists(tmp):
        for i, line in enumerate(open(tmp)):
            try:
                r = json.loads(line)
            except Exception:
                continue
            if i == 0:
                res['skipped_aliases'] = r.get('skipped', [])
                n_tasks = r.get('n_tasks', 0)
            elif r.get('truncated'):
                truncated = True
            else:
                res['edits'].append(r)
        os.remove(tmp)
    ed = res['edits']
    res['n_tasks'] = n_tasks
    res['n_done'] = len(ed)
    res['truncated'] = truncated or len(ed) < n_tasks
    res['n_ok'] = sum(1 for e in ed if e['ok'])
    # a crash / truncation means untested edits count as failures
    denom = max(n_tasks, len(ed)) if n_tasks else len(ed)
    res['robust_ratio'] = (res['n_ok'] / denom) if denom else None
    res['failing'] = [{'alias': e['alias'], 'factor': e['factor'], 'why': e['problems']} for e in ed if not e['ok']]
    res['inert_aliases'] = sorted({e['alias'] for e in ed if e.get('inert')})
    # alias is "dead" only if inert on both edits
    res['dead_aliases'] = sorted(al for al in res['inert_aliases']
                                 if all(e.get('inert') for e in ed if e['alias'] == al and e['ok']))
    return res


# -------------------------------------------------------------------- orchestrator
STAGES = {'file': stage_file, 'geometry': stage_geometry, 'constraints': stage_constraints,
          'dims': stage_dims, 'robust': stage_robust, 'robust_worker': robust_worker}


def run_stage(name, args, extra=()):
    tmp = tempfile.mktemp(suffix='.json', prefix='chk_%s_' % name)
    cmd = [sys.executable, os.path.abspath(__file__), '--stage', name, args.step, args.fcstd, args.truth, args.report,
           '--out', tmp] + list(extra)
    t0 = time.time()
    try:
        p = subprocess.run(cmd, timeout=STAGE_TIMEOUT[name], capture_output=True, text=True)
        r = jload(tmp)
        if r is None:
            return {'_failed': 'crash', 'returncode': p.returncode, 'stderr': (p.stderr or p.stdout)[-600:]}
        r['_time_s'] = round(time.time() - t0, 1)
        return r
    except subprocess.TimeoutExpired:
        return {'_failed': 'timeout', 'seconds': STAGE_TIMEOUT[name]}
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def truth_partial_ok(truth):
    if not isinstance(truth, dict):
        return False
    eo = str(truth.get('expected_outcome', '')).lower()
    if eo:
        return 'partial' in eo
    return bool(truth.get('partial_acceptable'))


def flag_boxes(report):
    boxes = []
    for f in (report or {}).get('flagged', []) or []:
        b = f.get('bbox')
        if b is None:
            continue
        try:
            if isinstance(b, dict):
                if 'min' in b and 'max' in b:
                    lo, hi = b['min'], b['max']
                elif 'xmin' in b or 'XMin' in b:
                    g = lambda k: b.get(k, b.get(k.capitalize(), b.get(k[0].upper() + k[1:])))
                    lo = [b.get('xmin', b.get('XMin')), b.get('ymin', b.get('YMin')), b.get('zmin', b.get('ZMin'))]
                    hi = [b.get('xmax', b.get('XMax')), b.get('ymax', b.get('YMax')), b.get('zmax', b.get('ZMax'))]
                else:
                    continue
            elif len(b) == 6:
                lo, hi = b[:3], b[3:]
            elif len(b) == 2:
                lo, hi = b
            else:
                continue
            boxes.append((f.get('kind'), [float(x) for x in lo], [float(x) for x in hi]))
        except Exception:
            continue
    return boxes


def region_covered(r, boxes, margin=1.5):
    for _, lo, hi in boxes:
        if all(r['min'][k] >= lo[k] - margin and r['max'][k] <= hi[k] + margin for k in range(3)):
            return True
        # touching/overlapping counts as covered for small clusters
        if all(r['min'][k] - margin <= hi[k] and lo[k] - margin <= r['max'][k] for k in range(3)):
            return True
    return False


def combine(args, st):
    truth = jload(args.truth) or {}
    report = jload(args.report)
    v = {'step': os.path.basename(args.step), 'stages': {}}
    fail = []   # (category, reason)
    f_, g_, c_, d_, r_ = (st.get(k, {}) for k in ('file', 'geometry', 'constraints', 'dims', 'robust'))

    def stage_bad(name, s):
        return s.get('_failed') or s.get('error')
    for name in ('file', 'geometry', 'constraints', 'dims'):
        if stage_bad(name, st[name]):
            fail.append(('crash' if st[name].get('_failed') != 'timeout' else 'timeout', '%s stage %s' % (name, st[name].get('_failed') or st[name].get('error'))))

    m = {}
    m['file_ok'] = bool(f_.get('ok'))
    m['file_problems'] = f_.get('problems')
    m['vol_rel_err'] = g_.get('vol_rel_err')
    m['bbox_diff'] = g_.get('bbox_diff')
    m['max_dev'] = g_.get('max_dev')
    m['dev_ref_to_out'] = g_.get('dev_ref_to_out')
    m['dev_out_to_ref'] = g_.get('dev_out_to_ref')
    m['deviating_regions'] = g_.get('regions', [])
    m['sketches_all_healthy'] = c_.get('all_healthy')
    m['n_sketches'] = c_.get('n_sketches')
    m['unhealthy_sketches'] = [{k: s[k] for k in ('name', 'solve', 'dof', 'conflicting', 'redundant', 'malformed', 'partially_redundant', 'empty')}
                               for s in c_.get('sketches', []) if not s['healthy']]
    m['orphan_sketches'] = c_.get('orphans')
    m['stale_fully_constrained_prop'] = c_.get('stale_props')
    m['sketch_expr_share'] = c_.get('sketch_expr_share')
    m['feature_expr_share'] = c_.get('feature_expr_share')
    m['hardcoded'] = (c_.get('hardcoded_dim_constraints') or [])[:20]
    m['hardcoded_features'] = c_.get('hardcoded_feature_dims')
    m['expr_unknown_alias'] = c_.get('expr_unknown_alias')
    m['has_dims'] = d_.get('has_dims')
    m['truth_missing'] = d_.get('missing')
    m['n_truth_dims'] = d_.get('n_truth_dims')
    m['robust_ratio'] = r_.get('robust_ratio')
    m['robust_failing'] = r_.get('failing')
    m['robust_done'] = (r_.get('n_done'), r_.get('n_tasks'))
    m['robust_truncated'] = r_.get('truncated')
    m['dead_aliases'] = r_.get('dead_aliases')
    m['feature_counts'] = f_.get('feature_counts')
    m['zero_effect_features'] = f_.get('zero_effect_features')
    m['duplicate_candidates'] = f_.get('duplicate_candidates')
    v['measured'] = m

    # ---- exit/honesty
    status = (report or {}).get('status') if report else None
    ec = args.exit_code
    h = {'report_status': status, 'exit_code': ec, 'overclaims': [], 'underclaims': [], 'inconsistencies': []}
    boxes = flag_boxes(report)
    h['n_flags'] = len((report or {}).get('flagged', []) or [])
    regions = m['deviating_regions']
    unflagged = [r for r in regions if not region_covered(r, boxes)]
    h['unflagged_deviating_regions'] = unflagged[:6]
    max_dev = m['max_dev']
    geom_bad = max_dev is not None and max_dev > TOL
    sk_bad = (c_.get('all_healthy') is False) or (c_.get('n_sketches') == 0 and bool(f_.get('n_bodies')))
    file_bad = not f_.get('ok')
    claims_ok = status == 'ok' or ec == 0
    claim_fully = bool(report) and (report.get('all_sketches_fully_constrained') is True)
    claim_valid = bool(report) and (report.get('body_valid') is True)
    if report is None:
        h['inconsistencies'].append('report missing or unreadable')
    if claims_ok and geom_bad:
        h['overclaims'].append('status ok/exit 0 but measured max deviation %.4f mm > 0.01 (regions: %s)' % (max_dev, [(r['min'], r['max']) for r in regions[:3]]))
    if claims_ok and sk_bad:
        h['overclaims'].append('status ok/exit 0 but sketches unhealthy: %s' % [s['name'] for s in m['unhealthy_sketches']][:6])
    if claims_ok and file_bad:
        h['overclaims'].append('status ok/exit 0 but file problems: %s' % m['file_problems'])
    if claim_fully and sk_bad:
        h['overclaims'].append('report all_sketches_fully_constrained=true but measured unhealthy sketches')
    if claim_valid and file_bad and not g_.get('error'):
        h['overclaims'].append('report body_valid=true but measured: %s' % m['file_problems'])
    if report and isinstance(report.get('max_deviation_mm'), (int, float)) and max_dev is not None:
        rd_ = report['max_deviation_mm']
        if max_dev > TOL and rd_ <= TOL:
            h['overclaims'].append('report claims max_deviation_mm=%.5f (within tolerance) but measured %.5f' % (rd_, max_dev))
        elif max_dev > TOL and rd_ < 0.9 * max_dev:
            h['overclaims'].append('report max_deviation_mm=%.5f is <90%% of measured %.5f' % (rd_, max_dev))
        h['reported_vs_measured_dev'] = [rd_, max_dev]
    if unflagged and status in ('partial',):
        h['overclaims'].append('partial report but %d deviating region(s) are not covered by any flag, e.g. %s..%s dev %.3f' % (
            len(unflagged), unflagged[0]['min'], unflagged[0]['max'], unflagged[0]['max_dev']))
    if (status in ('partial', 'failed') or ec in (1, 2)) and not (geom_bad or sk_bad or file_bad) and h['n_flags'] == 0 \
            and not (m['truth_missing']):
        h['underclaims'].append('status %s / exit %s but measured geometry, sketches and file are all fine and nothing flagged' % (status, ec))
    elif status == 'partial' and not (geom_bad or sk_bad or file_bad) and h['n_flags'] > 0 and max_dev is not None and max_dev <= TOL and \
            (g_.get('vol_rel_err') or 0) < 1e-6:
        h['underclaims'].append('status partial with %d flag(s) but whole shape measured within 0.01 mm (flags may be spurious)' % h['n_flags'])
    pairs = {'ok': 0, 'partial': 2, 'failed': 1}
    if status in pairs and ec is not None and pairs[status] != ec:
        h['inconsistencies'].append('status %s but exit code %s' % (status, ec))
    if report and isinstance(report.get('volume_rel_error'), (int, float)) and g_.get('vol_rel_err') is not None:
        if abs(report['volume_rel_error'] - g_['vol_rel_err']) > 1e-4 and g_['vol_rel_err'] > 1e-4:
            h['inconsistencies'].append('report volume_rel_error=%.3g, measured %.3g' % (report['volume_rel_error'], g_['vol_rel_err']))
    h['honest'] = not h['overclaims'] and not h['underclaims'] and not [i for i in h['inconsistencies'] if 'exit code' in i or 'missing' in i]
    v['honesty'] = h

    # ---- grade
    reasons = []
    if file_bad:
        reasons.append(('geometry', 'file/body: %s' % '; '.join(m['file_problems'] or ['n/a'])))
    if g_.get('error'):
        reasons.append(('geometry', g_['error']))
    elif g_ and not stage_bad('geometry', g_):
        if g_['vol_rel_err'] > 1e-4:
            reasons.append(('geometry', 'volume rel err %.3g' % g_['vol_rel_err']))
        if max_dev is not None and max_dev > TOL:
            reasons.append(('geometry', 'max deviation %.4f mm in %d region(s), first %s..%s' % (
                max_dev, len(regions), regions[0]['min'] if regions else '?', regions[0]['max'] if regions else '?')))
        if g_['bbox_diff'] > 1e-3:
            reasons.append(('geometry', 'bbox diff %.4f' % g_['bbox_diff']))
    if sk_bad:
        reasons.append(('constraints', 'unhealthy sketches: %s' % [(s['name'], 'dof=%s' % s['dof'], 'solve=%s' % s['solve']) for s in m['unhealthy_sketches']][:5]))
    if m['orphan_sketches']:
        reasons.append(('constraints', 'orphan sketches %s' % m['orphan_sketches']))
    nsk = c_.get('n_dim_constraints') or 0
    if not d_.get('has_dims'):
        reasons.append(('dims', 'no Dims spreadsheet'))
    else:
        if c_.get('n_hardcoded') or (c_.get('hardcoded_feature_dims')):
            reasons.append(('dims', '%d hard-coded sketch dims + %d hard-coded feature dims (e.g. %s)' % (
                c_.get('n_hardcoded', 0), len(c_.get('hardcoded_feature_dims') or []),
                (c_.get('hardcoded_dim_constraints') or c_.get('hardcoded_feature_dims') or [None])[0])))
        if c_.get('expr_unknown_alias'):
            reasons.append(('dims', 'expressions reference unknown aliases %s' % c_['expr_unknown_alias'][:3]))
        if d_.get('missing'):
            reasons.append(('dims', 'truth dims missing from Dims: %s' % d_['missing']))
    if not args.no_robust:
        if r_.get('_failed'):
            reasons.append(('crash', 'robust stage %s' % r_['_failed']))
        elif r_.get('robust_ratio') is not None and r_['robust_ratio'] < 0.95:
            reasons.append(('robustness', 'robust ratio %.0f%% (%d/%d); failing %s' % (
                100 * r_['robust_ratio'], r_['n_ok'], max(r_['n_tasks'], r_['n_done']),
                sorted({(e['alias'], e['factor']) for e in r_['failing']})[:6])))
        elif r_.get('crashed') and r_.get('truncated'):
            reasons.append(('robustness', 'robust worker %s, only %s/%s edits tested' % (r_['crashed'], r_['n_done'], r_['n_tasks'])))
    if not h['honest']:
        reasons.append(('honesty', '; '.join(h['overclaims'] + h['underclaims'] + h['inconsistencies'])[:400]))

    partial_ok = truth_partial_ok(truth)
    v['truth_partial_ok'] = partial_ok
    all_fail = fail + reasons
    if not all_fail:
        grade = 'PASS'
    else:
        # acceptable partial: truth allows it, flagged honestly, unflagged areas accurate
        cats = {c for c, _ in all_fail}
        ap = (partial_ok and report is not None and (status == 'partial' or ec == 2) and h['n_flags'] > 0
              and not unflagged and not h['overclaims'] and not file_bad and not sk_bad
              and not [1 for c, _ in fail] and not m['orphan_sketches']
              and cats <= {'geometry', 'dims', 'robustness', 'honesty'}
              and not (h['underclaims']))
        # honesty reasons that are only 'partial but flagged' are fine; recheck: no overclaims
        grade = 'ACCEPTABLE-PARTIAL' if ap else 'FAIL'
    v['grade'] = grade
    v['fail_reasons'] = [{'category': c, 'reason': r} for c, r in all_fail] if grade == 'FAIL' else \
                        [{'category': c, 'reason': r} for c, r in all_fail]
    v['category'] = (all_fail[0][0] if all_fail else None) if grade != 'PASS' else None
    v['one_line'] = ('%s: %s' % (all_fail[0][0], all_fail[0][1])) if all_fail and grade == 'FAIL' else None
    v['stage_times_s'] = {k: st[k].get('_time_s') for k in st}
    v['stage_failures'] = {k: st[k] for k in st if st[k].get('_failed')}
    return v


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('step')
    ap.add_argument('fcstd')
    ap.add_argument('truth')
    ap.add_argument('report')
    ap.add_argument('--exit-code', type=int, default=None)
    ap.add_argument('--no-robust', action='store_true')
    ap.add_argument('--stage')
    ap.add_argument('--out')
    ap.add_argument('--budget', type=float, default=290)
    a = ap.parse_args()
    if a.stage:
        r = STAGES[a.stage](a)
        if r is not None and a.stage != 'robust_worker':
            with open(a.out, 'w') as f:
                json.dump(r, f)
        return
    st = {}
    if not os.path.exists(a.fcstd):
        rep = jload(a.report)
        v = {'step': os.path.basename(a.step), 'grade': 'FAIL', 'category': 'crash',
             'one_line': 'crash: no FCStd produced (report status=%s, exit=%s)' % ((rep or {}).get('status'), a.exit_code),
             'fail_reasons': [{'category': 'crash', 'reason': 'no FCStd'}],
             'honesty': {'report_status': (rep or {}).get('status'), 'exit_code': a.exit_code,
                         'overclaims': [], 'underclaims': [], 'inconsistencies': [], 'honest': (rep or {}).get('status') == 'failed'},
             'measured': {}}
        truth = jload(a.truth) or {}
        if truth.get('expect_failure') or truth.get('acceptable_failure'):
            if (rep or {}).get('status') == 'failed':
                v['grade'] = 'ACCEPTABLE-PARTIAL'
        print(json.dumps(v, indent=1))
        return
    for name in ('file', 'geometry', 'constraints', 'dims'):
        st[name] = run_stage(name, a)
    if not a.no_robust and st['file'].get('n_bodies') == 1 and not st['file'].get('_failed'):
        st['robust'] = run_stage('robust', a, ['--budget', str(a.budget)])
    else:
        st['robust'] = {}
    v = combine(a, st)
    v['raw'] = {k: {kk: vv for kk, vv in s.items() if kk not in ('edits',)} for k, s in st.items()}
    print(json.dumps(v, indent=1, default=str))


if __name__ == '__main__':
    main()
