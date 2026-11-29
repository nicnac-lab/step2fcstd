"""Independent geometry / model checks for the step2fcstd harness.

Requires FreeCAD (run under /opt/fc/bin/python).  Nothing here trusts the
converter's report: everything is re-measured from the STEP and the FCStd.

Main entry points
-----------------
load_step_fused(path)              -> (raw_shape, fused_single_solid)
sample_shape(shape, spacing)       -> (points Nx3 ndarray, face_index N ndarray)
directed_deviation(pts, fidx, A, B, tol)   distance stats of A's samples to B
surface_deviation(A, B, tol)       -> bidirectional max deviation dict
sketch_report(doc)                 -> per-sketch constraint health
dims_report(doc)                   -> Dims spreadsheet aliases/values
match_key_dims(dims, key_dims, snap)
parametric_edit(doc, body, alias, factor)
"""
import math
import sys
import time

sys.path.append('/opt/fc/lib')
import FreeCAD as App  # noqa: E402
import Part  # noqa: E402
import numpy as np  # noqa: E402

V = App.Vector


# ------------------------------------------------------------------ loading
def load_step_fused(path):
    raw = Part.Shape()
    raw.read(path)
    sols = raw.Solids
    if not sols:
        raise RuntimeError('no solids in %s' % path)
    f = sols[0] if len(sols) == 1 else sols[0].fuse(sols[1:])
    f = f.removeSplitter()
    if len(f.Solids) == 1:
        f = f.Solids[0]
    return raw, f


# ------------------------------------------------------------------ sampling
def _face_grid(face, n):
    u0, u1, v0, v1 = face.ParameterRange
    out = []
    for a in range(n + 1):
        u = u0 + (u1 - u0) * a / n
        for b in range(n + 1):
            v = v0 + (v1 - v0) * b / n
            try:
                if face.isPartOfDomain(u, v):
                    p = face.valueAt(u, v)
                    out.append((p.x, p.y, p.z))
            except Exception:
                pass
    return out


def sample_shape(shape, spacing=1.5, nmin=6, nmax=40, edge_pts=True):
    """Points lying on the surface of `shape`.

    Per face: an (n+1)^2 parameter grid filtered to the trimmed domain, with n
    scaled to sqrt(area)/spacing (clamped to [nmin, nmax]); faces whose grid
    hits almost nothing (slivers) get their tessellation vertices instead.
    Optionally all edges are discretised at `spacing` (so trimmed boundaries,
    where wrong features show first, are covered).
    Returns (pts[N,3], face_index[N]); edge points get face index -1.
    """
    pts, fid = [], []
    for i, f in enumerate(shape.Faces):
        n = int(min(nmax, max(nmin, math.ceil(math.sqrt(max(f.Area, 1e-9)) / spacing))))
        g = _face_grid(f, n)
        if len(g) < 6:
            try:
                verts, _ = f.tessellate(max(spacing / 4, 0.05))
                g += [(p.x, p.y, p.z) for p in verts]
            except Exception:
                pass
            if not g:
                c = f.CenterOfMass
                g = [(c.x, c.y, c.z)]
        pts += g
        fid += [i] * len(g)
    if edge_pts:
        for e in shape.Edges:
            if e.Length < 1e-7:
                continue
            k = max(3, int(math.ceil(e.Length / spacing)) + 1)
            try:
                for p in e.discretize(Number=k):
                    pts.append((p.x, p.y, p.z))
                    fid.append(-1)
            except Exception:
                pass
    return np.asarray(pts, dtype=float).reshape(-1, 3), np.asarray(fid, dtype=int)


# ------------------------------------------------------------------ distance
class _Target:
    """Shape prepared for many point-distance queries."""

    def __init__(self, shape):
        self.shape = shape
        self.faces = list(shape.Faces)
        bbs = [f.BoundBox for f in self.faces]
        self.lo = np.array([[b.XMin, b.YMin, b.ZMin] for b in bbs])
        self.hi = np.array([[b.XMax, b.YMax, b.ZMax] for b in bbs])
        self.surf = []
        for f in self.faces:
            try:
                self.surf.append(f.Surface)
            except Exception:
                self.surf.append(None)
        self.n_exact = 0
        self.n_fast = 0

    def bbox_dist(self, p):
        d = np.maximum(np.maximum(self.lo - p, p - self.hi), 0.0)
        return np.sqrt((d * d).sum(axis=1))

    def _proj(self, j, p, pv):
        """Upper bound of distance p->face j via surface projection (inf if the
        foot point is outside the trimmed face)."""
        s = self.surf[j]
        if s is None:
            return math.inf
        f = self.faces[j]
        try:
            u, v = s.parameter(pv)
        except Exception:
            return math.inf
        u0, u1, v0, v1 = f.ParameterRange
        cands = [(u, v)]
        # periodic surfaces: try shifting into the face's parameter window
        for per_u in ([2 * math.pi] if getattr(s, 'isUPeriodic', lambda: False)() else []):
            for k in (-1, 1):
                cands.append((u + k * per_u, v))
        if getattr(s, 'isVPeriodic', lambda: False)():
            cands += [(c[0], c[1] + k * 2 * math.pi) for c in list(cands) for k in (-1, 1)]
        best = math.inf
        for (uu, vv) in cands:
            if not (u0 - 1e-9 <= uu <= u1 + 1e-9 and v0 - 1e-9 <= vv <= v1 + 1e-9):
                continue
            try:
                if not f.isPartOfDomain(uu, vv):
                    continue
                q = f.valueAt(uu, vv)
            except Exception:
                continue
            d = (q - pv).Length
            if d < best:
                best = d
        return best

    def dist(self, p, fast_accept):
        pv = V(*p)
        bd = self.bbox_dist(p)
        order = np.argsort(bd)
        best = math.inf
        # fast path: projection onto faces whose box (nearly) contains p
        for j in order:
            if bd[j] > fast_accept:
                break
            d = self._proj(int(j), p, pv)
            if d < best:
                best = d
            if best <= fast_accept:
                self.n_fast += 1
                return best, int(j)
        # exact path with bbox pruning
        self.n_exact += 1
        vx = Part.Vertex(pv)
        bj = -1
        for j in order:
            if bd[j] >= best:
                break
            try:
                d = self.faces[int(j)].distToShape(vx)[0]
            except Exception:
                continue
            if d < best:
                best, bj = d, int(j)
        if not math.isfinite(best):
            best = self.shape.distToShape(vx)[0]
        return best, bj


def directed_deviation(pts, fidx, A, B, tol=0.01, fast_accept=None):
    """Distance of each sample of A (pts/fidx from sample_shape(A)) to B."""
    if fast_accept is None:
        fast_accept = min(1e-3, tol / 10.0)
    T = _Target(B)
    d = np.empty(len(pts))
    for i, p in enumerate(pts):
        d[i] = T.dist(p, fast_accept)[0]
    out = {'n': int(len(pts)), 'max': float(d.max()) if len(d) else 0.0,
           'mean': float(d.mean()) if len(d) else 0.0,
           'p99': float(np.percentile(d, 99)) if len(d) else 0.0,
           'n_above_tol': int((d > tol).sum()), 'exact_queries': T.n_exact}
    if len(d):
        k = int(d.argmax())
        out['worst_point'] = [round(float(c), 4) for c in pts[k]]
        fi = int(fidx[k])
        out['worst_face'] = fi
        out['worst_face_type'] = A.Faces[fi].Surface.__class__.__name__ if fi >= 0 else 'edge'
    # per-face summary of faces with deviation above tolerance
    bad = {}
    for i in np.nonzero(d > tol)[0]:
        fi = int(fidx[i])
        if fi < 0:
            continue
        bad[fi] = max(bad.get(fi, 0.0), float(d[i]))
    faces = []
    for fi, m in sorted(bad.items(), key=lambda kv: -kv[1]):
        f = A.Faces[fi]
        bb = f.BoundBox
        faces.append({'face': fi, 'type': f.Surface.__class__.__name__, 'area': round(f.Area, 3),
                      'max': round(m, 4),
                      'bbox': [round(x, 2) for x in (bb.XMin, bb.YMin, bb.ZMin, bb.XMax, bb.YMax, bb.ZMax)]})
    out['faces_above_tol'] = faces[:15]
    out['area_above_tol'] = round(sum(x['area'] for x in faces), 3)
    out['_d'] = d
    return out


def surface_deviation(ref, out, tol=0.01, spacing=None, refine_n=32):
    """Bidirectional point-sampled surface deviation between two shapes.

    Spacing defaults to a value giving roughly 4-12k samples per shape.  Faces
    whose coarse samples exceed tol/2 are re-sampled on a refine_n x refine_n
    grid, so the reported maximum converges on small features (KindleStand
    cable channel: coarse 0.37 -> refined 0.47 mm, brute force 0.469)."""
    t0 = time.time()
    if ref.isNull() or out.isNull() or not ref.Faces or not out.Faces:
        empty = {'n': 0, 'max': math.inf, 'mean': math.inf, 'p99': math.inf, 'n_above_tol': 0,
                 'exact_queries': 0, 'faces_above_tol': [], 'area_above_tol': 0.0,
                 'worst_point': None, 'worst_face_type': 'empty shape'}
        return {'max': math.inf, 'ref_to_out': dict(empty), 'out_to_ref': dict(empty),
                'spacing': spacing, 'seconds': 0.0, 'empty': True}
    if spacing is None:
        spacing = max(0.5, min(3.0, math.sqrt(ref.Area / 6000.0)))
    pa, fa = sample_shape(ref, spacing)
    pb, fb = sample_shape(out, spacing)
    ab = _refine(directed_deviation(pa, fa, ref, out, tol), pa, fa, ref, out, tol, refine_n)
    ba = _refine(directed_deviation(pb, fb, out, ref, tol), pb, fb, out, ref, tol, refine_n)
    return {'max': max(ab['max'], ba['max']), 'ref_to_out': ab, 'out_to_ref': ba,
            'spacing': spacing, 'seconds': round(time.time() - t0, 2)}


def _refine(res, pts, fidx, A, B, tol, n, max_faces=6):
    d = res.pop('_d')
    fmax = {}
    for i in np.nonzero(d > tol / 2.0)[0]:
        fi = int(fidx[i])
        if fi >= 0:
            fmax[fi] = max(fmax.get(fi, 0.0), float(d[i]))
    gmax = float(d.max()) if len(d) else 0.0
    # only the faces that can hold the global maximum are worth refining
    hot = [fi for fi, m in sorted(fmax.items(), key=lambda kv: -kv[1]) if m >= 0.5 * gmax][:max_faces]
    if not hot or n <= 0:
        res['refined_faces'] = 0
        return res
    # edge samples next to hot faces are already in pts; add dense grids on hot faces
    extra, efid = [], []
    for fi in hot:
        g = _face_grid(A.Faces[fi], n)
        extra += g
        efid += [fi] * len(g)
    if not extra:
        res['refined_faces'] = 0
        return res
    P = np.vstack([pts, np.asarray(extra)])
    F = np.concatenate([fidx, np.asarray(efid, dtype=int)])
    r2 = directed_deviation(np.asarray(extra), np.asarray(efid, dtype=int), A, B, tol)
    d2 = np.concatenate([d, r2.pop('_d')])
    # rebuild the summary from the union of samples
    out ={'n': int(len(P)), 'max': float(d2.max()), 'mean': float(d2.mean()),
           'p99': float(np.percentile(d2, 99)), 'n_above_tol': int((d2 > tol).sum()),
           'exact_queries': res['exact_queries'] + r2['exact_queries'], 'refined_faces': len(hot)}
    out['refined'] = True
    k = int(d2.argmax())
    out['worst_point'] = [round(float(c), 4) for c in P[k]]
    out['worst_face'] = int(F[k])
    out['worst_face_type'] = A.Faces[int(F[k])].Surface.__class__.__name__ if F[k] >= 0 else 'edge'
    bad = {}
    for i in np.nonzero(d2 > tol)[0]:
        fi = int(F[i])
        if fi >= 0:
            bad[fi] = max(bad.get(fi, 0.0), float(d2[i]))
    faces = []
    for fi, m in sorted(bad.items(), key=lambda kv: -kv[1]):
        f = A.Faces[fi]
        bb = f.BoundBox
        faces.append({'face': fi, 'type': f.Surface.__class__.__name__, 'area': round(f.Area, 3),
                      'max': round(m, 4),
                      'bbox': [round(x, 2) for x in (bb.XMin, bb.YMin, bb.ZMin, bb.XMax, bb.YMax, bb.ZMax)]})
    out['faces_above_tol'] = faces[:15]
    out['area_above_tol'] = round(sum(x['area'] for x in faces), 3)
    return out


# ------------------------------------------------------------------ model
def find_body(doc):
    bodies = [o for o in doc.Objects if o.TypeId == 'PartDesign::Body']
    if not bodies:
        return None, 0
    named = [b for b in bodies if b.Name == 'Body']
    return (named[0] if named else bodies[0]), len(bodies)


DIM_TYPES = {'Distance', 'DistanceX', 'DistanceY', 'Radius', 'Diameter', 'Angle'}


def sketch_report(doc):
    out = []
    for sk in doc.Objects:
        if sk.TypeId != 'Sketcher::SketchObject':
            continue
        r = {'name': sk.Name, 'label': sk.Label}
        try:
            r['solve'] = int(sk.solve())
        except Exception as e:
            r['solve'] = -99
            r['error'] = str(e)
        try:
            r['fully_constrained'] = bool(sk.FullyConstrained)
            r['dof'] = int(getattr(sk, 'DoF', -1))
            r['conflicting'] = list(sk.ConflictingConstraints)
            r['redundant'] = list(sk.RedundantConstraints)
            r['partially_redundant'] = list(sk.PartiallyRedundantConstraints)
            r['malformed'] = list(sk.MalformedConstraints)
        except Exception as e:
            r['fully_constrained'] = False
            r['error'] = str(e)
        r['n_geometry'] = len(sk.Geometry)
        r['n_constraints'] = len(sk.Constraints)
        exprs = {p for p, _ in sk.ExpressionEngine}
        dims, driven = 0, 0
        for i, c in enumerate(sk.Constraints):
            if c.Type in DIM_TYPES and c.Driving:
                dims += 1
                keys = {'.Constraints[%d]' % i, 'Constraints[%d]' % i}
                if c.Name:
                    keys |= {'.Constraints.' + c.Name, 'Constraints.' + c.Name}
                if keys & exprs:
                    driven += 1
        r['n_dimensions'] = dims
        r['n_dimensions_expr'] = driven
        r['ok'] = (r.get('solve') == 0 and r.get('fully_constrained') and not r.get('conflicting')
                   and not r.get('redundant') and not r.get('partially_redundant')
                   and not r.get('malformed') and r['n_geometry'] > 0 and 'error' not in r)
        out.append(r)
    return out


def find_dims(doc):
    for o in doc.Objects:
        if o.TypeId == 'Spreadsheet::Sheet' and (o.Name == 'Dims' or o.Label == 'Dims'):
            return o
    return None


def dims_report(doc):
    """{alias: {'cell', 'value', 'unit', 'contents'}} for every aliased numeric cell."""
    ss = find_dims(doc)
    if ss is None:
        return None, {}
    res = {}
    try:
        cells = ss.getUsedCells()
    except Exception:
        cells = ss.getNonEmptyCells()
    for c in cells:
        a = ss.getAlias(c)
        if not a:
            continue
        try:
            v = ss.get(c)
        except Exception:
            continue
        unit = ''
        if hasattr(v, 'Value') and hasattr(v, 'Unit'):
            if v.Unit == App.Units.Length:
                unit = 'mm'
            elif v.Unit == App.Units.Angle:
                unit = 'deg'
            elif str(v.Unit).strip() not in ('', 'Unit: ', 'Unit:  (0,0,0,0,0,0,0,0)'):
                unit = '?'
            val = float(v.Value)
        elif isinstance(v, (int, float)):
            val = float(v)
        else:
            continue
        res[a] = {'cell': c, 'value': val, 'unit': unit, 'contents': ss.getContents(c)}
    return ss, res


def match_key_dims(dims, key_dims, snap=0.01):
    vals = [(a, abs(d['value'])) for a, d in dims.items()]
    found, missing = {}, []
    for kd in key_dims:
        targets = [kd['value']] + list(kd.get('alt', []))
        hit = None
        for a, v in vals:
            if any(abs(v - abs(t)) <= snap + 1e-9 for t in targets):
                hit = a
                break
        if hit:
            found[kd['name']] = hit
        else:
            missing.append(kd['name'])
    return found, missing


def shape_summary(s):
    if s is None or s.isNull():
        return {'null': True}
    bb = s.BoundBox
    r = {'valid': bool(s.isValid()), 'n_solids': len(s.Solids), 'volume': s.Volume, 'area': s.Area,
         'bbox': [bb.XMin, bb.YMin, bb.ZMin, bb.XMax, bb.YMax, bb.ZMax]}
    try:
        c = s.CenterOfMass if len(s.Solids) != 1 else s.Solids[0].CenterOfMass
        r['com'] = [c.x, c.y, c.z]
    except Exception:
        r['com'] = None
    return r


def doc_errors(doc):
    bad = []
    for o in doc.Objects:
        st = list(o.State)
        if any(x in st for x in ('Invalid', 'Error')) or (hasattr(o, 'isValid') and not o.isValid()):
            bad.append('%s:%s' % (o.Name, ','.join(st)))
    return bad


def full_recompute(doc):
    for o in doc.Objects:
        try:
            o.touch()
        except Exception:
            pass
    doc.recompute()
    return doc_errors(doc)


def parametric_edit(doc, body, alias, cell, value, unit, factor=1.1):
    """Scale one Dims value, recompute, and report whether the Body is still a
    valid single solid and whether the geometry actually changed."""
    ss = find_dims(doc)
    before = shape_summary(body.Shape)
    newv = value * factor
    ss.set(cell, '=%.12g%s' % (newv, ' ' + unit if unit in ('mm', 'deg') else ''))
    doc.recompute()
    errs = doc_errors(doc)
    after = shape_summary(body.Shape)
    changed = False
    if not after.get('null') and not before.get('null'):
        if abs(after['volume'] - before['volume']) > 1e-6 * max(1.0, before['volume']):
            changed = True
        if any(abs(a - b) > 1e-6 for a, b in zip(after['bbox'], before['bbox'])):
            changed = True
        if after.get('com') and before.get('com') and any(abs(a - b) > 1e-6 for a, b in zip(after['com'], before['com'])):
            changed = True
    ok = (not after.get('null') and after.get('valid') and after.get('n_solids') == 1 and not errs)
    return {'alias': alias, 'old': value, 'new': newv, 'unit': unit, 'valid_single_solid': bool(ok),
            'geometry_changed': changed, 'errors': errs, 'after': after,
            'ok': bool(ok and changed)}


# ------------------------------------------------------------------ parametric robustness sweep
def _is_constant(contents):
    """True when a cell holds a literal ('=140 mm', '12.5', '=30 deg'), not a formula."""
    c = contents.strip()
    if c.startswith('='):
        c = c[1:]
    try:
        App.Units.Quantity(c)
        return True
    except Exception:
        return False


def _model_state(doc, body, base_shells=1):
    errs = doc_errors(doc)
    why = []
    shp = body.Shape
    if shp.isNull() or not shp.Solids:
        why.append('empty body')
    else:
        if not shp.isValid():
            why.append('invalid shape')
        if len(shp.Solids) != 1:
            why.append('%d solids' % len(shp.Solids))
        elif len(shp.Solids[0].Shells) > base_shells:
            why.append('%d shells (sealed void)' % len(shp.Solids[0].Shells))
    if errs:
        why.append('errors: ' + ','.join(e.split(':')[0] for e in errs[:4]))
    for sk in doc.Objects:
        if sk.TypeId == 'Sketcher::SketchObject':
            rc = sk.solve()
            if rc != 0 or sk.ConflictingConstraints or sk.RedundantConstraints:
                why.append('%s rc=%d' % (sk.Name, rc))
    return (not why), why, (None if shp.isNull() else shp)


def param_sweep(path, factors=(1.1, 0.9), time_budget=300.0):
    """Edit every constant Dims alias by each factor, one at a time, recompute and
    require one valid solid (one shell), no invalid objects and solvable sketches.
    The original value is restored after each edit (the restore and the next edit
    share one recompute); after a failed edit the model must come back to its
    baseline, otherwise the file is reopened as a fresh copy."""
    t0 = time.time()

    def opendoc():
        d = App.openDocument(path)
        full_recompute(d)
        b, _ = find_body(d)
        return d, b, find_dims(d)

    doc, body, ss = opendoc()
    if body is None or ss is None:
        App.closeDocument(doc.Name)
        return {'ok': False, 'why': 'no Body or Dims', 'n_edits': 0, 'n_robust': 0, 'ratio': 0.0}
    _, dims = dims_report(doc)
    base = shape_summary(body.Shape)
    base_shells = len(body.Shape.Solids[0].Shells) if body.Shape.Solids else 1
    ok0, why0, _ = _model_state(doc, body, base_shells)
    edits, failing, no_effect, derived, skipped = [], [], [], [], []
    reloads, truncated = 0, False
    for alias, d in dims.items():
        if not _is_constant(d['contents']):
            derived.append(alias)
            continue
        if abs(d['value']) < 1e-12 or d['unit'] == '?':
            skipped.append(alias)
            continue
        for f in factors:
            if time.time() - t0 > time_budget:
                truncated = True
                break
            unit = (' ' + d['unit']) if d['unit'] in ('mm', 'deg') else ''
            ss.set(d['cell'], '=%.12g%s' % (d['value'] * f, unit))
            doc.recompute()
            ok, why, shp = _model_state(doc, body, base_shells)
            changed = False
            if shp is not None and shp.Solids:
                bb = shp.BoundBox
                changed = (abs(shp.Volume - base['volume']) > 1e-7 * max(1.0, base['volume']) or
                           any(abs(a - b) > 1e-7 for a, b in zip((bb.XMin, bb.YMin, bb.ZMin, bb.XMax, bb.YMax, bb.ZMax), base['bbox'])))
            edits.append({'alias': alias, 'factor': f, 'ok': ok, 'changed': changed})
            ss.set(d['cell'], d['contents'])
            if not ok:
                failing.append({'alias': alias, 'factor': f, 'why': '; '.join(why)[:160]})
                doc.recompute()
                okb, _, shb = _model_state(doc, body, base_shells)
                if not okb or shb is None or abs(shb.Volume - base['volume']) > 1e-6 * max(1.0, base['volume']):
                    App.closeDocument(doc.Name)
                    doc, body, ss = opendoc()
                    reloads += 1
            elif not changed:
                no_effect.append('%s%+d%%' % (alias, round((f - 1) * 100)))
        if truncated:
            break
    App.closeDocument(doc.Name)
    n = len(edits)
    nr = sum(1 for e in edits if e['ok'])
    return {'ok': bool(ok0 and n > 0 and nr == n and not truncated), 'baseline_ok': ok0, 'baseline_why': why0,
            'n_aliases': len(dims), 'n_constant': len(dims) - len(derived) - len(skipped),
            'n_derived': len(derived), 'n_edits': n, 'n_robust': nr,
            'ratio': (nr / n) if n else 0.0, 'failing': failing[:40], 'no_effect': no_effect[:40],
            'reloads': reloads, 'truncated': truncated, 'seconds': round(time.time() - t0, 2)}
